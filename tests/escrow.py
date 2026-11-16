"""Crash-safe multisig escrow helpers: the fixes for the two Phase 3 findings.

These are the rules the exchange's trade wallet code must follow. Phase 4
must carry them into Haveno's Trade wallet handling, which today saves BEFORE
importing, retries the import, and rescans spent outputs afterwards.

Finding 1 (run 1, interrupt case): imported multisig info lives in memory
until the wallet is stored. A crash before `store` loses it, and the next
signature is refused as stale.
  Fix: `sync()` stores every participant's wallet straight after its import,
  before anything else can happen.

Finding 2 (run 1, restore case): after restoring an older backup, one
export/import round left the balance right but the next proposal still
failed with "No transaction created". A second round fixed it.
  Fix: `sync()` repeats rounds until no participant reports
  `multisig_import_needed` and every participant has rescanned spent outputs.
  `propose()` retries through a fresh sync round when the wallet reports
  stale or missing multisig data, up to a fixed limit, and never loops
  without bound.
"""
import vey

STALE_MARKERS = ("No transaction created", "stale data", "Not enough multisig data", "multisig import")


def _import_needed(p, wallet):
    vey.use(p, wallet)
    return bool(vey.w(p, "get_balance").get("multisig_import_needed"))


def sync_round(wallet, who):
    exported = {}
    for p in who:
        vey.use(p, wallet)
        exported[p] = vey.w(p, "export_multisig_info")["info"]
    imported = {}
    for p in who:
        vey.use(p, wallet)
        others = [exported[o] for o in who if o != p]
        imported[p] = vey.w(p, "import_multisig_info", {"info": others})["n_outputs"] if others else 0
        vey.w(p, "store")                 # finding 1: persist imported info immediately
    for p in who:
        vey.use(p, wallet)
        vey.w(p, "refresh")
        vey.w(p, "rescan_spent")          # update spent status of imported outputs (as Haveno does)
        vey.w(p, "store")
    return imported


def sync(wallet, who, max_rounds=3):
    """Run sync rounds until nobody reports multisig_import_needed. Returns
    the number of rounds used. Raises if still not clean after max_rounds."""
    for r in range(1, max_rounds + 1):
        sync_round(wallet, who)
        if not any(_import_needed(p, wallet) for p in who):
            return r
    raise RuntimeError(f"multisig info still needed after {max_rounds} rounds")


def propose(wallet, proposer, who, dests, subtract=None, max_retries=2):
    """Create a multisig payout proposal. If the wallet reports stale or
    missing multisig data, run one more sync round and retry, up to
    max_retries. Returns (txset, extra_rounds_used)."""
    params = {"destinations": dests, "priority": 0}
    if subtract is not None:
        params["subtract_fee_from_outputs"] = subtract
    for attempt in range(max_retries + 1):
        try:
            vey.use(proposer, wallet)
            return vey.w(proposer, "transfer", params)["multisig_txset"], attempt
        except vey.RpcError as e:
            if attempt == max_retries or not any(m in str(e) for m in STALE_MARKERS):
                raise
            sync_round(wallet, who)


def sign(wallet, signer, who, txset, max_retries=1):
    """Sign; a 'stale data' refusal means the proposal itself must be rebuilt,
    so this never retries the same txset blindly. Callers re-propose."""
    vey.use(signer, wallet)
    signed = vey.w(signer, "sign_multisig", {"tx_data_hex": txset})
    vey.w(signer, "store")                # nonces used by this signature are persisted
    return signed
