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

## Test

`swap/e2e-route/xmr-to-vey.sh` runs the whole route on the private Monero regtest, VEY test chain and Bitcoin regtest. The results are in `docs/swaps/SWAP-TEST-RESULTS.md` (round 5).
