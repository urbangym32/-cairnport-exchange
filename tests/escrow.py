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
   (export/import + store) since the signer's wallet was last opened from
   disk, last proposed and last signed. A restored backup taken between a
   sync and a signature still holds nonces it already used; signing a
   different payout from it reuses a nonce on a different message, which can
   expose the signer's key share, and produces a conflicting payout (Phase 3c).
   Treating every open as possibly-restored catches restores without having
   to detect them; it costs one sync round. `SignGuard` keeps the flag outside
   the wallet file and writes it atomically, so it survives crashes and a
   restored backup cannot bring back an old 'fresh' flag.
R5b One live payout per escrow. The guard file records every payout a
   signer has signed. A second signature for the same escrow is refused until
   the earlier payout is CONFIRMED or FAILED_CONFLICT (R8), or an operator has
   recorded it as abandoned. A restored backup cannot bypass this, because the
   record lives outside the wallet file.
R6 Store after signing, and only then hand the signed set to anyone.
R7 Never re-sign a tx set built before a crash or restore. Re-propose.
R8 Classify every broadcast payout from the chain, not from the pool.
   A payout that loses a race (conflicting payout or reorg) can sit in daemon
   pools for days as `kept_by_block` (Phase 3c). `payout_state()` reports it
   as FAILED_CONFLICT as soon as any of its key images is spent on-chain by
   another transaction, so the trade can move to dispute instead of waiting.
R9 Confirmation depth scales with trade size, and a reorg resets it.
   `required_confirmations()` asks for enough blocks that rewriting them
   costs a multiple of the trade value in block rewards (minimum 10, Haveno's
   default). `DepositWatch` remembers the hash of the block that holds the
   deposit; if that block leaves the main chain, the trade is paused and the
   count restarts from the new block. A deposit above the hard cap is refused
   rather than waited on.
"""
import json
import math
import os
import time

import vey

STALE_MARKERS = ("No transaction created", "stale data", "Not enough multisig data", "multisig import")
MAX_FEE = vey.ATOMIC // 20           # absolute cap: 0.05 VEY (observed: 0.0018 normal, 0.007 under backlog)
FEE_TOLERANCE = 0.25                 # relative to a daemon fee tier x tx weight
MAX_FEE_TIER = 3                     # accept the daemon's tiers 1-3; tier 4 (1000x-style) only if agreed



class PayoutRefused(Exception):
    pass


class RecoveryRequired(PayoutRefused):
    """The guard cannot establish the escrow's current state (missing, corrupted or unregistered guard,
    or a second copy of the wallet). Signing stops until an operator runs SignGuard.recover()."""


class SignGuard:
    """R5, persisted. A participant may sign only if its wallet has completed a
    sync round since it was last opened from disk, last proposed and last
    signed. Opening counts because a restored backup can only be used by
    opening it. The flag lives OUTSIDE the wallet file (a restored backup
    cannot bring back a stale 'fresh' flag) and is written atomically.

    Review fix 3: every escrow is registered when its multisig wallet is created
    (register_escrow). A guard file that is missing or unreadable, or an escrow
    wallet with no entry, is never treated as an empty history: sync, propose and
    sign raise RecoveryRequired. Entries record the escrow's multisig address, so
    a copy of the wallet under another name is refused. Rolling back the wallet
    AND this file together cannot be detected locally (see SPEC-ESCROW-SAFETY)."""

    STAGES = ("tmp-partial", "tmp-written", "replaced")

    def __init__(self, path):
        self.path = path

    def _load(self):
        try:
            with open(self.path) as f:
                st = json.load(f)
        except FileNotFoundError:
            st = None
        except (ValueError, OSError) as e:
            raise RecoveryRequired(f"guard file unreadable ({type(e).__name__}): current state cannot be established")
        if st is None:
            st = {}
        if not isinstance(st, dict):
            raise RecoveryRequired("guard file malformed: current state cannot be established")
        return st

    def _halt(self, stage):
        """Review fix 4: ESCROW_GUARD_HALT_AT=<stage> kills the process (os._exit, no cleanup) at that save stage."""
        if os.environ.get("ESCROW_GUARD_HALT_AT") == stage:
            os._exit(77)

    def _save(self, state):
        os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
        tmp = self.path + ".tmp"
        data = json.dumps(state, sort_keys=True)
        with open(tmp, "w") as f:
            if os.environ.get("ESCROW_GUARD_HALT_AT") == "tmp-partial":
                f.write(data[: len(data) // 2])
                f.flush()
                os.fsync(f.fileno())
                self._halt("tmp-partial")
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        self._halt("tmp-written")
        os.replace(tmp, self.path)
        dfd = os.open(os.path.dirname(self.path) or ".", os.O_RDONLY)
        try:
            os.fsync(dfd)                 # make the rename durable
        finally:
            os.close(dfd)
        self._halt("replaced")

    def lock(self, p):
        """One wallet-rpc has one open wallet, so the lock is per participant. Held from opening the
        wallet through validation, the freshness check, signing and storing (review fix 2)."""
        import fcntl
        import contextlib
        os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)

        @contextlib.contextmanager
        def held():
            with open(f"{self.path}.{p}.lock", "w") as fh:
                fcntl.flock(fh, fcntl.LOCK_EX)
                try:
                    yield
                finally:
                    fcntl.flock(fh, fcntl.LOCK_UN)
        return held()

    def register_escrow(self, p, wallet, address):
        st = self._load()
        key = f"{p}|{wallet}"
        if key in st and st[key].get("address") not in (None, address):
            raise RecoveryRequired(f"{key} already registered for another escrow")
        owner = st.get("_escrows", {}).get(f"{p}|{address}")
        if owner and owner != wallet:
            raise RecoveryRequired(f"escrow {address[:12]} already registered to wallet {owner} for {p}")
        e = st.setdefault(key, {"epoch": 0})
        e.update({"address": address, "registered": int(time.time()), "fresh": False, "last": "registered"})
        st.setdefault("_escrows", {})[f"{p}|{address}"] = wallet
        self._save(st)

    def entry(self, p, wallet, address=None):
        """The registered entry for this escrow wallet, or RecoveryRequired."""
        st = self._load()
        if not os.path.exists(self.path):
            raise RecoveryRequired("guard file missing: current state cannot be established")
        e = st.get(f"{p}|{wallet}")
        if not e or not e.get("address"):
            raise RecoveryRequired(f"no guard entry for escrow wallet {wallet} ({p}): current state cannot be established")
        if e.get("recovery_required"):
            raise RecoveryRequired(e["recovery_required"])
        if address is not None:
            if address != e["address"]:
                raise RecoveryRequired(f"wallet {wallet} now has address {address[:12]}, registered {e['address'][:12]}")
            owner = st.get("_escrows", {}).get(f"{p}|{address}")
            if owner != wallet:
                raise RecoveryRequired(f"escrow {address[:12]} belongs to wallet {owner}; {wallet} is a copy")
        return e

    def recover(self, p, wallet, address, reason, escrow_unspent):
        """Operator action, after checking the escrow's outputs are unspent and not in the pool
        (escrow_unspent must be the result of that check). Earlier payouts become unknown, so the
        entry is marked history_unknown and still needs a fresh sync before any signature."""
        if not escrow_unspent:
            raise RecoveryRequired("recovery refused: escrow outputs spent or being spent")
        st = self._load() if os.path.exists(self.path) else {}
        e = st.setdefault(f"{p}|{wallet}", {"epoch": 0})
        e.update({"address": address, "fresh": False, "last": "recovered", "history_unknown": True,
                  "recovered": {"reason": reason, "at": int(time.time())}})
        e.pop("recovery_required", None)
        st.setdefault("_escrows", {})[f"{p}|{address}"] = wallet
        self._save(st)

    def set(self, p, wallet, fresh, why):
        st = self._load()
        e = st.setdefault(f"{p}|{wallet}", {"epoch": 0})
        e.update({"fresh": fresh, "epoch": e.get("epoch", 0) + 1, "last": why, "at": int(time.time())})
        self._save(st)

    def fresh(self, p, wallet):
        return bool(self._load().get(f"{p}|{wallet}", {}).get("fresh"))

    def payouts(self, p, wallet):
        return self._load().get(f"{p}|{wallet}", {}).get("payouts", [])

    def add_payout(self, p, wallet, txids):
        st = self._load()
        e = st.setdefault(f"{p}|{wallet}", {"epoch": 0})
        e.setdefault("payouts", []).append({"txids": txids, "at": int(time.time()), "abandoned": None})
        self._save(st)

    def abandon_payout(self, p, wallet, txids, reason):
        """Operator action, after the payout's inputs are confirmed unspent and
        the signed set is known destroyed. Recorded, never automatic."""
        st = self._load()
        for rec in st.get(f"{p}|{wallet}", {}).get("payouts", []):
            if rec["txids"] == txids:
                rec["abandoned"] = reason
        self._save(st)


def _set_on_open(p, wallet):
    try:
        GUARD.set(p, wallet, False, "opened from disk")
    except RecoveryRequired:
        pass  # an unreadable guard stays unreadable; every later operation refuses


GUARD = SignGuard(os.environ.get("ESCROW_GUARD_FILE", os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "..", ".state", "escrow-guard.json")))
vey.ON_OPEN.append(_set_on_open)


def _import_needed(p, wallet):
    vey.use(p, wallet)
    return bool(vey.w(p, "get_balance").get("multisig_import_needed"))


def mark_stale(p, wallet):
    """Call whenever a wallet file is restored or replaced outside vey.use()."""
    GUARD.set(p, wallet, False, "marked stale")


def register(wallet, who):
    """Register a newly created escrow wallet with every participant's guard (call once, at creation)."""
    for p in who:
        vey.use(p, wallet)
        GUARD.register_escrow(p, wallet, vey.w(p, "get_address")["address"])


def check_registered(p, wallet):
    vey.use(p, wallet)
    return GUARD.entry(p, wallet, vey.w(p, "get_address")["address"])


def sync_round(wallet, who):
    for p in who:
        check_registered(p, wallet)     # review fix 3: a sync never revives a missing or copied guard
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
        GUARD.set(p, wallet, True, "synced")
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
            with GUARD.lock(proposer):
                vey.use(proposer, wallet)                   # open first: an open clears freshness
                check_registered(proposer, wallet)
                if not GUARD.fresh(proposer, wallet):       # review fix 6: creating a proposal signs with nonces
                    raise PayoutRefused("stale data: proposer has no fresh multisig sync since it was last opened, proposed or signed (R5)")
                check_escrow_unspent(proposer, wallet)
                txset = vey.w(proposer, "transfer", params)["multisig_txset"]
                GUARD.set(proposer, wallet, False, "proposed")   # the proposer has used its nonces too
                vey.w(proposer, "store")
            return txset, attempt
        except (vey.RpcError, PayoutRefused) as e:   # PayoutRefused: our own R5 freshness refusal (review fix 6)
            if attempt == max_retries or isinstance(e, RecoveryRequired) or not any(m in str(e) for m in STALE_MARKERS):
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
    # The wallet raises the fee tier on its own when the pool is backlogged
    # (Phase 3d congestion test: x3.8). Accept any allowed tier, +/-25%.
    tiers = vey.daemon("get_fee_estimate").get("fees") or [vey.daemon("get_fee_estimate")["fee"]]
    ests = [f * weight for f in tiers[:MAX_FEE_TIER]]
    if not any(abs(fee - e) <= FEE_TOLERANCE * e for e in ests):
        raise PayoutRefused(f"fee {fee} not within +/-{int(FEE_TOLERANCE * 100)}% of any allowed fee tier {ests}")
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


def escrow_key_images(p, wallet):
    vey.use(p, wallet)
    r = vey.w(p, "incoming_transfers", {"transfer_type": "all"})
    return [t["key_image"] for t in r.get("transfers", []) if t.get("key_image")]


def check_escrow_unspent(p, wallet):
    """Chain check that survives a rollback of both wallet and guard: refuse if any escrow output is
    already spent on-chain or being spent in the pool."""
    kis = escrow_key_images(p, wallet)
    if not kis:
        return True
    spent = vey.other(vey.NODE, "is_key_image_spent", {"key_images": kis})["spent_status"]
    if any(x != 0 for x in spent):
        raise PayoutRefused(f"escrow outputs already spent on-chain or in the pool (spent_status={spent}): refusing another payout")
    return True


def sign(wallet, signer, who, txset, agreed):
    """R4-R7: verify against the signer's own terms, require a fresh sync,
    sign, store, and only then return the signed set.

    Review fix 2: the order is open the intended wallet, validate the payout, then
    check freshness immediately before signing, all under the participant's lock, so
    nothing can reopen or switch the wallet between the check and the signature."""
    with GUARD.lock(signer):
        vey.use(signer, wallet)                       # 1. open the intended wallet (an open clears freshness)
        check_registered(signer, wallet)              # review fix 3: missing/corrupt/copied guard -> recovery
        verify_payout(wallet, signer, txset, agreed)  # 2. validate (wallet already open: no reopen)
        for rec in GUARD.payouts(signer, wallet):     # R5b: one live payout per escrow
            if rec["abandoned"]:
                continue
            states = [payout_state(x)[0] for x in rec["txids"]]
            if not states or not all(st in (CONFIRMED, FAILED_CONFLICT) for st in states):
                raise PayoutRefused(f"this signer already signed payout {(rec['txids'] or ['?'])[0][:16]} for this escrow "
                                    f"and it is {states}: refusing a second, possibly conflicting payout (R5b)")
        check_escrow_unspent(signer, wallet)
        if vey._open.get(signer) != wallet:           # 3. still the intended wallet, opened by us
            raise PayoutRefused("wallet switched during signing checks")
        if not GUARD.fresh(signer, wallet):           # 4. freshness, immediately before signing
            raise PayoutRefused("no multisig sync since this wallet was last opened, proposed or signed (R5)")
        signed = vey.w(signer, "sign_multisig", {"tx_data_hex": txset})
        GUARD.set(signer, wallet, False, "signed")
        GUARD.add_payout(signer, wallet, signed.get("tx_hash_list", []))
        vey.w(signer, "store")                # R6
        return signed


# ---------- R8: lingering failed payouts ----------

CONFIRMED, PENDING, FAILED_CONFLICT, MISSING = "CONFIRMED", "PENDING", "FAILED_CONFLICT", "MISSING"


def _tx(txid, url=vey.NODE):
    r = vey.other(url, "get_transactions", {"txs_hashes": [txid], "decode_as_json": True})
    txs = r.get("txs") or []
    return txs[0] if txs else None


def key_images(txid, url=vey.NODE):
    t = _tx(txid, url)
    if not t:
        return []
    return [i["key"]["k_image"] for i in json.loads(t["as_json"])["vin"] if "key" in i]


def payout_state(txid, kis=None, url=vey.NODE):
    """Return (state, detail). `kis` are the payout's key images, saved when it
    was broadcast; pass them so a payout that has vanished from the pool can
    still be classified."""
    t = _tx(txid, url)
    if kis is None:
        kis = key_images(txid, url) if t else []
    if t and not t.get("in_pool") and t.get("block_height"):
        top = vey.daemon("get_info", url=url)["height"]
        return CONFIRMED, {"height": t["block_height"], "confirmations": top - t["block_height"]}
    spent = vey.other(url, "is_key_image_spent", {"key_images": kis})["spent_status"] if kis else []
    if any(s == 1 for s in spent):      # 1 = spent in the chain, and not by this tx (it is not in the chain)
        return FAILED_CONFLICT, {"in_pool": bool(t and t.get("in_pool")), "spent_status": spent}
    if t and t.get("in_pool"):
        return PENDING, {"spent_status": spent}
    return MISSING, {"spent_status": spent}


# ---------- R9: confirmation depth scaled to trade size, reorg watch ----------

MIN_CONFIRMATIONS = 10          # Haveno's NUM_BLOCKS_UNLOCK
SECURITY_MULTIPLE = 2           # rewriting the blocks must forgo >= 2x the trade value in rewards
MAX_CONFIRMATIONS = 720         # ~1 day at 2-minute blocks; above this the trade is refused


def block_reward():
    return vey.daemon("get_last_block_header")["block_header"]["reward"]


def required_confirmations(amount, reward=None, multiple=SECURITY_MULTIPLE):
    """Confirmations needed for a deposit of `amount` atomic units. Both values
    are in VEY, so the VEY price cancels out. Raises if above the cap."""
    reward = reward or block_reward()
    n = max(MIN_CONFIRMATIONS, math.ceil(multiple * amount / reward))
    if n > MAX_CONFIRMATIONS:
        raise PayoutRefused(f"deposit {amount} needs {n} confirmations, above the {MAX_CONFIRMATIONS} cap: refuse or split")
    return n


class DepositWatch:
    """Track one deposit until it is final. Call poll() every block."""

    def __init__(self, txid, amount, url=vey.NODE, reward=None):
        self.txid, self.url = txid, url
        self.required = required_confirmations(amount, reward)
        self.block_hash = None
        self.reorgs = 0
        self.history = []

    def poll(self):
        t = _tx(self.txid, self.url)
        top = vey.daemon("get_info", url=self.url)["height"]
        if not t or t.get("in_pool") or not t.get("block_height"):
            if self.block_hash:                     # it was mined, now it is not: reorg
                self.reorgs += 1
                self.block_hash = None
            state = "PAUSED_REORG" if self.reorgs else "WAITING"
            self.history.append((top, state, 0))
            return state, 0
        h = t["block_height"]
        bh = vey.daemon("get_block_header_by_height", {"height": h}, url=self.url)["block_header"]["hash"]
        if self.block_hash and bh != self.block_hash:
            self.reorgs += 1                        # re-mined in a different block
        self.block_hash = bh
        conf = top - h
        state = "FINAL" if conf >= self.required else "CONFIRMING"
        self.history.append((top, state, conf))
        return state, conf
