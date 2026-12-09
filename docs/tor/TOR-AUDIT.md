# Cairnport network audit: what goes over Tor today (8 Dec 2026)

Audited code: Haveno v1.13.0 + Cairnport patches 0001-0111 (main 5819a07), swap engine eigenwallet 5.1.0 (93839a2) + Cairnport patches 0001-0012 (VEY) and xmr 0001-0004.

| # | Network path | Today | Over Tor? |
|---|---|---|---|
| 1 | Exchange P2P (offers, trades, chat, disputes, admin records, price policy, pause, alerts) | Haveno uses Tor onion services by default, but the Cairnport test network runs `--useLocalhostForP2P` and its only seed node is `localhost:2002` | Yes on a real network; no Tor seed list yet |
| 2 | Exchange -> VEY node (`--xmrNode`) and the trade wallets' node link | Haveno setting "use Tor for Monero" defaults to AFTER_SYNC: the first sync goes direct; LAN/private IPs always go direct; if Tor is not up yet it connects direct | Partly (leaks) |
| 3 | Haveno helper HTTP: price feed nodes, tx-proof services, notification relay | Tor when Tor is running, but quietly falls back to a direct connection if no proxy; localhost mode uses clearnet price hosts | Partly (fallback leak) |
| 4 | Bitcoin payment watcher -> bitcoind RPC (`cairnport.btcRpc`) | Direct connection, no proxy support | No |
| 5 | Monero payment watcher -> wallet-rpc + second-source monerod | Direct connection, no proxy support | No |
| 6 | Rollback witness (`cairnport.witnessUrl`) | Direct https | No |
| 7 | Market-data API (server) | 127.0.0.1 by default; optional public bind on clearnet; no onion option | No onion |
| 8 | App -> local swap seller RPC | Loopback only | n/a (local) |
| 9 | Swap buyer (`cairnport-swap`, started by the app) | Started without `--enable-tor`: libp2p dials the seller over clearnet TCP; Electrum direct; VEY node via wallet-rpc direct | No |
| 10 | Swap seller (`cairnport-swap-seller`) | Built-in Tor (arti) gives an onion address, but it also listens on clearnet TCP 0.0.0.0:9939, dials IP addresses and websockets directly, Electrum direct, mempool.space fee API direct, VEY/XMR node direct, exchange price feeds direct when not on the fixed price | Partly |
| 11 | Operator nodes (veylorahd, bitcoind/electrs, monerod) own P2P | Clearnet unless configured | No (deployment config) |
| 12 | Links opened in the desktop app (explorer, support) | Open in the user's own browser | Outside the app |

Note: eigenwallet itself also does not put everything over Tor: its Electrum connections and the mempool.space fee lookup are direct.
