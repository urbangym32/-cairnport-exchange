"""Daemon-side isolation checks: network type, genesis, peer set."""
import sys
sys.path.insert(0, "/tests")
import vey

MAINNET_GENESIS = "a1046e796bf5dc06dbc64ec4b22f93808bceca1666a6df30ad033b367ae7ad9f"
ALLOWED_PEERS = {"172.31.250.10", "172.31.250.11"}
fail = False

for label, url in (("node-a", vey.NODE), ("node-b", vey.NODE_B)):
    info = vey.daemon("get_info", url=url)
    genesis = vey.daemon("get_block_header_by_height", {"height": 0}, url=url)["block_header"]["hash"]
    conns = vey.daemon("get_connections", url=url).get("connections", [])
    peers = sorted({c["host"] for c in conns})
    print(f"{label}: nettype={info.get('nettype')} testnet={info.get('testnet')} mainnet={info.get('mainnet')} "
          f"height={info['height']} genesis={genesis} outgoing={info['outgoing_connections_count']} "
          f"incoming={info['incoming_connections_count']} white_peers={info.get('white_peerlist_size')} "
          f"grey_peers={info.get('grey_peerlist_size')} peers={peers}")
    checks = {
        "nettype is testnet": info.get("nettype") == "testnet",
        "genesis differs from VEY mainnet": genesis != MAINNET_GENESIS,
        "only expected peers": set(peers) <= ALLOWED_PEERS,
    }
    for name, ok in checks.items():
        print(f"  {name}: {'PASS' if ok else 'FAIL'}")
        fail |= not ok

genesis_a = vey.daemon("get_block_header_by_height", {"height": 0})["block_header"]["hash"]
for name in vey.WALLETS:
    ver = vey.w(name, "get_version")
    print(f"wallet-{name}: version={ver.get('version')} wallet_open={ver.get('wallet_open')} "
          f"network={ver.get('network')} configured={ver.get('configured')} validation_only={ver.get('validation_only')}")
sys.exit(1 if fail else 0)
