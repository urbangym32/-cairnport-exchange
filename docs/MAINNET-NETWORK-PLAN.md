# Mainnet network plan: seeds, nodes and arbitrators

Second sweep N-6, N-12, N-13 (and N-8 for the onion services). This is the plan to follow
before VEY mainnet and the exchange's mainnet network go live. Nothing here is live yet.

## Why spread out

Whoever controls every seed a fresh node knows, or the network route to them, decides which
peers that node sees ("eclipse"). It can then feed the node a private chain (cheap at VEY's size,
see `VEY-CHECKPOINTS.md`) or simply hold back blocks so deposits look unconfirmed. Today VEY
mainnet has two seeds, both in 85.190.118.0/24: one provider, one route. The exchange's own seed
list (`xmr_mainnet.seednodes`) is still a placeholder.

The rule for every list below: **no single company, network, account or person can take out or
take over most of it.**

## VEY chain seeds (veylorahd)

The two frozen seeds stay (they are part of the genesis block). Add, in
`src/cairnport_vey_network.h` (a veylorah-fcmp patch, reviewed and signed):

| Slot | At least | Rule |
|---|---|---|
| `extra_mainnet_seeds` | 2 (4 slots) | IPv4 `host:58080`, each at a different hosting company and network (different /24 and /16 and ASN) from each other and from 85.190.118.0/24 |
| `mainnet_dns_seeds` | 2 (4 slots) | DNS names (A records) on two different domains, at two different registrars / DNS providers, both with registrar lock and hardware-key 2FA (`KEY-CEREMONY.md`) |
| `mainnet_tor_seeds` | 2 (4 slots) | `<v3 onion>:58083`: the anonymous-inbound port of seed nodes run with `--anonymous-inbound <onion>:58083,127.0.0.1:58083` |
| `mainnet_i2p_seeds` | optional | `<b32>.b32.i2p:port` |

`mainnet/build-linux.sh --production` refuses to build until these are filled and spread out
(`mainnet/check-network-inputs.py`). Nodes resolve the DNS names and always use the IP seeds too,
so one DNS provider cannot pick every seed.

Each seed is a plain `veylorahd` with open P2P, no wallet, restricted RPC only on loopback,
automatic security updates, and monitoring of its tip against the other seeds. A seed whose tip
differs from the others for more than a few blocks is checked by hand at once.

**Tor and I2P (N-12).** A node run with `--tx-proxy tor` sends its own transactions only to
onion peers. Without onion seeds it has none at first, and holds deposits and payouts until it
learns some. So: run at least two onion seeds (the same seed hosts can serve both), compile them
in, and until then give each operator node two onion peers with `--add-peer <onion>:58083`.
Test on a private network that a node with `--tx-proxy tor` and no other peers still gets a
transaction out.

**Operator nodes.** The exchange's own VEY nodes (for arbitrators, the payment watcher, the
market API) run at two or more providers, with `--add-priority-node` links to each other, signed
checkpoints enforced and the deep-reorg limit on (`VEY-CHECKPOINTS.md`). A node that serves wallets
through an RPC onion also needs `--rpc-access-control-origins http://<its RPC onion>.onion:18089`, or
its loopback RPC refuses every request sent to the onion name (gap G-HOST, `TOR.md`).

## Exchange network seed nodes

The exchange's P2P network needs its own seed nodes (onion addresses in the app's
`*_mainnet.seednodes` list, and a VEY mainnet network entry, which does not exist yet).

- **At least 4 seed nodes**, at 4 different hosting companies, in at least 2 countries, paid from
  at least 2 different accounts. No two on one machine or one hosting account.
- Each seed node runs its own Tor (system Tor from deb.torproject.org with unattended upgrades,
  `--torControlPort`), with the full vanguards add-on or `HSLayer2Nodes`/`HSLayer3Nodes` set
  (N-8), and Tor's onion-service PoW defences on.
- The onion keys of each seed node are backed up offline and are never copied to another
  machine (a copied key lets that machine impersonate the seed).
- Keep the seed hosts unlinked from the operator's identity where possible (no personal name on
  the hosting account, no shared SSH keys with other operator machines).
- Monitor each seed: reachability over Tor, peer count, and that its data matches the other
  seeds (the latest admin records, the latest signed checkpoint height).
- Ban a compromised seed with a signed filter, replace it, and publish the new list in an app
  release. The app must not treat one seed's answer as complete when others disagree (N-7, a
  Haveno change).

## Arbitrators

- **At least 3 arbitrators**, run by at least 2 different people, at different hosting companies.
  One arbitrator offline must not stop disputes.
- Each arbitrator node uses the operator's own VEY nodes (two, at different providers), never a
  public node.
- Arbitrator registration uses the privilege key (`PRIVILEGE-KEYS.md`), kept as `KEY-CEREMONY.md`
  describes. Register each arbitrator only after checking its public key with its operator in
  person or by voice.

## Before launch, in order

1. Hire the hosting (4+ providers) and the DNS accounts (2 registrars), with hardware-key 2FA.
2. Set up and sync the seed and operator VEY nodes; fill `cairnport_vey_network.h`; run
   `mainnet/check-network-inputs.py`.
3. Make the checkpoint signer keys (`KEY-CEREMONY.md`), compile them in, and publish the first
   signed checkpoint right after genesis.
4. Set up the exchange seed nodes and arbitrators; fill the seed list; release.
5. Test on a private network: a fresh node bootstraps with only one seed provider reachable;
   a node with `--tx-proxy tor` gets a transaction out; a refused deep reorganization shows in
   `get_info`; a signed checkpoint rolls a node back.
