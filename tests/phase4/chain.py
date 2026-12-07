"""Testnet chain helpers for Phase 4: partition node A from node B (P2P bans), mine on either node,
locate a transaction, and a background traffic generator that keeps the pool full of higher-fee txs."""
import threading
import time

import hv
import vey


def partition(on):
    for url, peer in ((vey.NODE, "172.31.250.11"), (vey.NODE_B, "172.31.250.10")):
        r = vey.daemon("set_bans", {"bans": [{"host": peer, "ban": on, "seconds": 7200}]}, url=url)
        assert r.get("status") == "OK", r
    for _ in range(120):
        connected = bool(vey.daemon("get_connections").get("connections"))
        if connected == (not on):   # run 3 had this inverted and timed out (kept as a failed run)
            return
        time.sleep(1)
    raise RuntimeError(f"partition({on}) did not take effect")


def mine_on(url, n):
    addr = hv.miner_address()
    vey.other(url, "stop_mining")
    start = vey.daemon("get_info", url=url)["height"]
    r = vey.other(url, "start_mining", {"miner_address": addr, "threads_count": 2, "do_background_mining": False, "ignore_battery": True})
    assert r.get("status") == "OK", r
    try:
        while vey.daemon("get_info", url=url)["height"] < start + n:
            time.sleep(1)
    finally:
        vey.other(url, "stop_mining")
    return vey.daemon("get_info", url=url)["height"]


def tx_where(h, url=vey.NODE):
    r = vey.other(url, "get_transactions", {"txs_hashes": [h]}).get("txs", [])
    if not r:
        return "unknown"
    return "pool" if r[0].get("in_pool") else r[0].get("block_height")


def tops_equal():
    return vey.daemon("get_info")["top_block_hash"] == vey.daemon("get_info", url=vey.NODE_B)["top_block_hash"]


class Traffic(threading.Thread):
    """Sends priority-4 (highest tier) self-transfers from the miner wallet continuously, and mines one
    block every `block_secs`, so blocks stay full and the pool keeps a higher-fee backlog."""

    def __init__(self, block_secs=45, mine=True, min_backlog=0, priorities=(4,)):
        super().__init__(daemon=True)
        self.priorities = priorities  # s16 mixed-rate load cycles through these wallet2 tiers
        self.stop_ev = threading.Event()
        self.block_secs, self.mine, self.min_backlog = block_secs, mine, min_backlog
        self.first_height = None
        self.sent, self.errors, self.blocks = 0, 0, []
        self.sent_since, self.errors_since, self.last_error = 0, 0, None

    @staticmethod
    def prime(outputs=900, each=hv.ATOMIC // 2):
        """s8a runs 8 and 12 (FAIL kept): blocks emptied late in the run while the pool was empty. Give the
        miner wallet many small unlocked outputs first, so the generator does not run short of spendable
        inputs while its own change is still locked (10 blocks)."""
        vey.use("miner", "main")
        me = hv.miner_address()
        for _ in range(outputs // 15):
            vey.w("miner", "transfer", {"destinations": [{"address": me, "amount": each}] * 15, "priority": 1})
        vey.settle(me, timeout=1800)

    def all_blocks(self):
        """Every block mined since the generator started, not only the one sampled per interval: start_mining
        overshoots (2-7 blocks per call), so the per-interval sample missed most blocks (s8a run final0019)."""
        top = vey.height() - 1
        out = []
        for h in range(self.first_height, top + 1):
            b = vey.daemon("get_block_header_by_height", {"height": h})["block_header"]
            out.append({"h": h, "txs": b["num_txes"], "weight": b["block_weight"]})
        return out

    def run(self):
        vey.use("miner", "main")
        me = hv.miner_address()
        self.first_height = vey.height()
        last = time.time()
        while not self.stop_ev.is_set():
            try:
                vey.w("miner", "transfer", {"destinations": [{"address": me, "amount": hv.ATOMIC // 1000}] * 15,
                                            "priority": self.priorities[self.sent % len(self.priorities)]})
                self.sent += 1
                self.sent_since += 1
            except Exception as e:
                self.errors += 1
                self.errors_since += 1
                self.last_error = str(e)[:160]
                time.sleep(2)
                # final0022b: the generator's own wallet-rpc crashed (exit 139) and mining stopped with it; restart it
                if self.errors_since and self.errors_since % 20 == 0:
                    hv.sh("docker start cairnport-vey-testnet-wallet-miner-1", check=False)
                    self.restarts = getattr(self, "restarts", 0) + 1
                    time.sleep(10)
                    try:
                        vey.forget("miner")
                        vey.use("miner", "main")
                    except Exception:
                        pass
            due = time.time() - last >= self.block_secs
            if self.min_backlog:  # mine only once several full blocks of demand were sent since the last block
                # (final0019b used the pool size and never mined: get_transaction_pool did not list the stem-phase
                # transactions, so the count stayed low; FAIL kept). Counting our own sends does not depend on that.
                due = due and self.sent_since >= self.min_backlog
            if self.mine and due:
                vey.mine_blocks(1, me)
                top = vey.daemon("get_last_block_header")["block_header"]
                pool = vey.other(vey.NODE, "get_transaction_pool_stats")["pool_stats"]
                self.blocks.append({"h": top["height"], "weight": top["block_weight"], "txs": top["num_txes"],
                                    "pool_bytes": pool["bytes_total"], "fee_est": vey.daemon("get_fee_estimate").get("fees"),
                                    "sent": self.sent_since, "errors": self.errors_since, "last_error": self.last_error})
                self.sent_since, self.errors_since, self.last_error = 0, 0, None
                last = time.time()

    def stop(self):
        self.stop_ev.set()
        self.join(timeout=120)
