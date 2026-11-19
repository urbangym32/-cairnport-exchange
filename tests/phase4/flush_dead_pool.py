#!/usr/bin/env python3
"""Harness: flush pool transactions that can never be mined (every key image already spent on chain, e.g. a recovery
spend orphaned by a reorg test, kept_by_block). Prints the flushed hashes; exit 0. The caller re-syncs wallet spent flags
(fix_spent_flags.py) when anything was flushed, because wallet2 may mark outputs unspent when such a tx leaves the pool."""
import json
import vey

flushed = []
for url in (vey.NODE, vey.NODE_B):
    for t in vey.other(url, "get_transaction_pool").get("transactions", []):
        kis = [i["key"]["k_image"] for i in json.loads(t["tx_json"]).get("vin", []) if "key" in i]
        if kis and all(s == 1 for s in vey.other(url, "is_key_image_spent", {"key_images": kis})["spent_status"]):
            vey.daemon("flush_txpool", {"txids": [t["id_hash"]]}, url=url)
            flushed.append(t["id_hash"])
print(json.dumps({"flushed": sorted(set(flushed))}))
