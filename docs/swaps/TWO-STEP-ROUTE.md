# Guided two-step route: XMR ↔ VEY via BTC

## Why two steps

A direct atomic swap between XMR and VEY is not possible. Neither chain has scripts, and VEY's consensus rejects `unlock_time` from fork 17 onwards. So neither side can hold a time-locked refund, and an adaptor-signature swap needs one chain that can.

Bitcoin can hold one. Each pair with BTC is therefore a sound atomic swap:

| Leg | Pair | Tool | Who locks what |
|---|---|---|---|
| XMR → BTC | BTC/XMR | `cairnport-xmr-swap-seller` run by the **user** | user locks XMR; liquidity bot locks BTC |
| BTC → VEY | BTC/VEY | `cairnport-swap buy-vey` run by the **user** | user locks BTC; a Cairnport VEY seller locks VEY |

Going the other way (VEY → XMR) uses the same tools with the roles swapped. The user runs `cairnport-swap-seller` for VEY → BTC, then `cairnport-xmr-swap buy-xmr` for BTC → XMR.

## How the two legs are joined

1. The app starts the user's **leg 2 buyer** first. It reports a fresh BTC deposit address from its own swap wallet.
2. The app starts the user's **leg 1 seller**. On its control RPC (loopback only, password protected) it calls `set_external_bitcoin_redeem_address(<that deposit address>)`. The BTC the user earns in leg 1 is therefore paid straight into the leg 2 deposit.
3. The Cairnport **liquidity bot** buys the user's coins with BTC. It uses `buy-xmr`/`buy-vey`, with `--max-price` set to the quoted rate.
4. Once leg 1 redeems, the deposit lands, leg 2 starts automatically and the user receives the target coin.

The user never handles BTC in an outside wallet. Each leg keeps its own guarantees: the user can always get either their original coin or BTC back.

## What can go wrong, and where the money is

| Failure | Result |
|---|---|
| The bot never locks BTC in leg 1 | No swap starts. The user's XMR or VEY never leaves their wallet. |
| The bot locks BTC but stalls | The leg 1 seller refunds itself after the cancel timelock. The user's coins come back. |
| Leg 1 completes but leg 2's seller is offline or refuses | The BTC stays in the leg 2 swap wallet. The app can retry with another seller or withdraw it. |
| Leg 2 starts but the seller cheats | Leg 2's own checks apply: a wrong amount, wrong address, fake proof or time-locked lock is refused, and the BTC is refunded. |
| The user goes offline during leg 1 after locking | The user's seller resumes on restart. If it stays offline past the punish timelock, the bot may take the coins: the same rule as any atomic swap seller. |

## Limits

- The user is the **seller** in leg 1. Their app must be reachable by the bot while leg 1 runs. On mainnet that means an onion service (the engine has one built in) or a Cairnport relay. The test uses loopback.
- The price can move between legs. Both legs are quoted together and each one carries its own `--max-price`. Leg 2 refuses a worse price and leaves the BTC in place, so it can be retried.
- Fees are paid twice: two BTC transactions and two coin transactions.

## Bitcoin data in both legs

In leg 1 the user is the seller and locks XMR or VEY once the bot's BTC lock is confirmed. That
confirmation must not rest on one Electrum server's word: a server run by the bot could report a
lock that does not exist. The engine therefore (swap patches 0025-0027 and 0035-0038, XMR variant
0007-0009 and 0012-0015):
- follows a Bitcoin header chain only if it connects to the chain it already has and has more
  proof of work from the fork point on; a chain that does not connect never replaces ours, a
  release build starts from a recent checkpoint, and header times and retargets are checked;
- counts a transaction as confirmed only with a Merkle proof into that chain, also for old
  transactions (headers are fetched back on demand);
- does not let a slow or silent server stall it: every request has a deadline, and a server that
  does not answer is skipped for a while;
- refuses to start the seller on mainnet unless Electrum servers of two operators answer with our
  chain, or one of them is the user's own node (on this machine; on the local network only with
  Tor off); Cairnport's servers count as one operator, so the app's list mixes them with
  independent public servers; more operator hosts can be named in `CAIRNPORT_OPERATOR_ELECTRUM`;
- as seller, tries every copy of its refund transaction it can find and keeps publishing the
  cancel transaction until it is proven; an early refund ends only on a proven cancel;
- as buyer in leg 2, keeps trying to refund until the seller's punish transaction is proven 3
  blocks deep, so a server that only shows a copy of it cannot stop the refund; a withheld deposit
  counts as seen only with a proof.

The coin nodes must be the user's own as well: the VEY node (VEY buyer) and the Monero node (XMR
buyer) on this machine or an onion address (VEY patch 0028, XMR variant 0010). An onion address
only protects the connection and says nothing about who runs the node, so an onion node counts
only after the user confirms it is their own (VEY patch 0042, XMR variant 0017): the Portwallet
setting "This onion node is my own", or `--my-onion-vey-node-is-my-own` /
`--my-onion-monero-node-is-my-own` on the command line. Never confirm it for a public node or a
node run by the seller.

Each swap has its own p2p identity, kept for resuming it, and each app session starts with a new
one, so sellers cannot link a user's swaps by peer id (VEY patch 0039, XMR variant 0016).

## Test

`swap/e2e-route/xmr-to-vey.sh` runs the whole route on the private Monero regtest, VEY test chain and Bitcoin regtest. The results are in `docs/swaps/SWAP-TEST-RESULTS.md` (round 5).
