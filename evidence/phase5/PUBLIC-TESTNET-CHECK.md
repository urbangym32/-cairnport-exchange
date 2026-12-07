# Public Veylorah FCMP++ testnet: read-only check

Run by Dave on his own machine; reported 2026-12-06 23:09 UTC. Claude's cloud machine could not reach the seed (85.190.118.82 is blocked by its network policy), so this is Dave's run, recorded as reported.

| Gate item | Result |
|---|---|
| Network live, fresh node syncs | Fresh node synced the whole FCMP++ testnet in about 4 minutes |
| Active protocol version | Rule set (hard fork) 18, FCMP++ only |
| Wallet receives | Faucet coins received and unlocked normally |
| Confirmed FCMP++ transaction | `46f05245…` (full hash not given), mined in block 5,527; receiver saw exactly 1 test coin |
| UTC time of check | Not stated; report time 2026-12-06 23:09 UTC |
| Node version string | Not stated |
| Advancing chain tip | Implied by the sync and the new block 5,527; two tip readings not recorded |

Source facts (Veylorahlab/veylorah main 806e8a8): public testnet v17 at 120, v18 at 140, genesis 23b3d324…6ebc, seed 85.190.118.82:48080.
Mainnet: activation not set in source (mainnet_activation_set = false). Target around block 18,300, about 10 Dec 2026 14:00 UTC, is PROVISIONAL until an approved release sets the height. Cairnport mainnet stays on hold. No live mainnet node was touched.
