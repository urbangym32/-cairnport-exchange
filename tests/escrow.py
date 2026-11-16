"""Crash-safe multisig escrow helpers: the rules the exchange's trade wallet
code must follow. Phase 4 must carry them into Haveno's Trade wallet handling,
which today saves BEFORE importing, retries the import, and rescans spent
outputs afterwards.

Rules
-----
R1 (Phase 3 finding 1) Store the wallet straight after every
   import_multisig_info. Imported info lives in memory until `store`; a crash
   before it loses the info and the next signature is refused as stale.
R2 (Phase 3 finding 2) Sync until no participant reports
   `multisig_import_needed` (bounded), and rescan spent outputs. One round is
   not always enough after restoring an older backup.
R3 Retries are bounded. `propose()` retries through one more sync round on
   stale or missing multisig data, up to a fixed limit.
R4 Verify before signing. A wrong payout signed by two parties is valid
   on-chain (Phase 3), so `sign()` refuses any tx set that does not match the
   signer's own agreed terms exactly: recipients, exact amounts (including the
   wallet's fee split), no change, no unlock time, no extra dummy outputs, no
   payment id, only standard tx_extra fields, and a bounded fee.
R5 Never sign without a fresh sync. Each signature needs a sync round
   (export/import + store) since the signer's last signature or since its
   wallet file was restored from a backup. A restored backup taken between a sync and a
   signature still holds the nonces it already used; signing a different
   payout from it reuses a nonce on a different message, which can expose the
   signer's key share, and produces a conflicting payout (Phase 3c).
   `sign()` enforces this within one process. The exchange must persist the
   same flag, and clear it whenever a wallet file is restored from a backup.
   (Reopening after a crash is safe because of R1 and R6: the file on disk
   always reflects every nonce that was used and handed out.)
R6 Store after signing, and only then hand the signed set to anyone.
R7 Never re-sign a tx set built before a crash or restore. Re-propose.
"""
import vey

STALE_MARKERS = ("No transaction created", "stale data", "Not enough multisig data", "multisig import")
MAX_FEE = vey.ATOMIC // 100          # absolute cap: 0.01 VEY (observed payout fee ~0.0018)
FEE_TOLERANCE = 0.25                 # relative to daemon estimate x tx weight

_fresh = set()                       # (participant, wallet) synced since its last signature (R5)


class PayoutRefused(Exception):
    pass


def _import_needed(p, wallet):
    vey.use(p, wallet)
    return bool(vey.w(p, "get_balance").get("multisig_import_needed"))


def mark_stale(p, wallet):
    """Call whenever a wallet file is restored from a backup."""
    _fresh.discard((p, wallet))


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
        vey.w(p, "store")                 # R1
    for p in who:
        vey.use(p, wallet)
        vey.w(p, "refresh")
        vey.w(p, "rescan_spent")          # R2
        vey.w(p, "store")
        _fresh.add((p, wallet))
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
            txset = vey.w(proposer, "transfer", params)["multisig_txset"]
            vey.w(proposer, "store")
            _fresh.discard((proposer, wallet))   # the proposer has used its nonces too
            return txset, attempt
        except vey.RpcError as e:
            if attempt == max_retries or not any(m in str(e) for m in STALE_MARKERS):
                raise
            sync_round(wallet, who)


def terms(escrow_amount, dests, subtract=None):
    """The signer's own record of the agreed payout."""
    return {"escrow": escrow_amount, "recipients": [(d["address"], d["amount"]) for d in dests],
            "subtract": sorted(subtract or [])}


def fee_split(amounts, subtract, fee):
    """Exact amounts wallet2 pays when the fee is subtracted from outputs
    (wallet2.cpp get_adjusted_dsts): equal shares rounded down, then 1 atomic
    unit at a time from the first subtractable output onwards."""
    res = list(amounts)
    if not subtract:
        return res
    remaining, i, step = fee, 0, 0
    while remaining:
        if i == 0:
            step = max(remaining // len(subtract), 1)
        res[subtract[i]] -= step
        remaining -= step
        i = (i + 1) % len(subtract)
    return res


def _read_varint(b, i):
    v = s = 0
    while True:
        c = b[i]
        i += 1
        v |= (c & 0x7f) << s
        s += 7
        if not c & 0x80:
            return v, i


def extra_ok(extra_hex):
    """Allow only standard fields: 0x00 padding to the end, 0x01 tx pubkey,
    0x02 nonce holding an 8-byte encrypted payment id (wallet2 adds a dummy
    one), 0x04 additional pubkeys."""
    b = bytes.fromhex(extra_hex or "")
    i = 0
    try:
        while i < len(b):
            tag = b[i]
            i += 1
            if tag == 0x00:
                return all(x == 0 for x in b[i:])
            if tag == 0x01:
                i += 32
            elif tag == 0x02:
                n = b[i]
                if n != 9 or b[i + 1] != 0x01:
                    return False
                i += 1 + n
            elif tag == 0x04:
                n, i = _read_varint(b, i)
                i += 32 * n
            else:
                return False
        return i == len(b)
    except IndexError:
        return False


def verify_payout(wallet, checker, txset, agreed):
    """R4. Returns the decoded tx description or raises PayoutRefused."""
    vey.use(checker, wallet)
    desc = vey.w(checker, "describe_transfer", {"multisig_txset": txset})["desc"]
    if len(desc) != 1:
        raise PayoutRefused(f"expected 1 tx, got {len(desc)}")
    d = desc[0]
    if d.get("unlock_time", 0) != 0:
        raise PayoutRefused(f"unlock_time {d['unlock_time']}")
    # wallet2 pads a one-recipient, no-change tx with one zero-amount dummy
    # output, because transactions need at least two outputs. Allow exactly that.
    allowed_dummies = max(0, 2 - len(d["recipients"]) - (1 if d["change_amount"] else 0))
    if d.get("dummy_outputs", 0) != allowed_dummies:
        raise PayoutRefused(f"dummy_outputs {d['dummy_outputs']} (expected {allowed_dummies})")
    if d.get("payment_id", "").strip("0"):
        raise PayoutRefused("payment id set")
    if not extra_ok(d.get("extra", "")):
        raise PayoutRefused("non-standard tx_extra")
    if d["amount_in"] != agreed["escrow"]:
        raise PayoutRefused(f"inputs {d['amount_in']} != escrow {agreed['escrow']}")
    if d["change_amount"] != 0:
        raise PayoutRefused("change output (escrow must be paid out in full)")
    fee = d["fee"]
    if fee > MAX_FEE:
        raise PayoutRefused(f"fee {fee} above cap {MAX_FEE}")
    weight = d.get("weight") or 0
    if not weight:
        raise PayoutRefused("wallet did not report tx weight; cannot bound fee")
    est = vey.daemon("get_fee_estimate")["fee"] * weight
    if abs(fee - est) > FEE_TOLERANCE * est:
        raise PayoutRefused(f"fee {fee} outside +/-{int(FEE_TOLERANCE * 100)}% of estimate {est}")
    want_amounts = fee_split([a for _, a in agreed["recipients"]], agreed["subtract"], fee if agreed["subtract"] else 0)
    want = sorted(zip((a for a, _ in agreed["recipients"]), want_amounts))
    got = sorted((r["address"], r["amount"]) for r in d["recipients"])
    if [a for a, _ in got] != [a for a, _ in want]:
        raise PayoutRefused("unexpected destination")
    if got != want:
        raise PayoutRefused(f"amounts {[x for _, x in got]} != agreed after fee split {[x for _, x in want]}")
    if sum(x for _, x in got) + fee != d["amount_in"]:
        raise PayoutRefused("amounts do not balance")
    return d


def sign(wallet, signer, who, txset, agreed):
    """R4-R7: verify against the signer's own terms, require a fresh sync,
    sign, store, and only then return the signed set."""
    if (signer, wallet) not in _fresh:
        raise PayoutRefused("no multisig sync since this wallet last signed or was restored from a backup (R5)")
    verify_payout(wallet, signer, txset, agreed)
    vey.use(signer, wallet)
    signed = vey.w(signer, "sign_multisig", {"tx_data_hex": txset})
    _fresh.discard((signer, wallet))
    vey.w(signer, "store")                # R6
    return signed
