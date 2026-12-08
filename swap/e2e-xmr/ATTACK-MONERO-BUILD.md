# Test-only Monero build for the time-lock attack (A5)

Never use this build for anything but the private regtest attack test.

Official Monero v0.18.4.6 (commit dbcc7d21) with three changes:
1. `src/wallet/wallet_rpc_server.cpp`: the four `else if (req.unlock_time)` refusals become
   `else if (false && req.unlock_time)`.
2. `src/cryptonote_core/cryptonote_tx_utils.cpp` (construct_tx_with_tx_key): after `tx.unlock_time = 0;`
   set `tx.unlock_time` from the environment variable `CAIRNPORT_ATTACK_UNLOCK_TIME` if present.
3. `src/cryptonote_core/tx_pool.cpp`: the `!kept_by_block && tx.unlock_time` pool refusal becomes
   `false && ...`, standing in for a miner who includes a time-locked transaction (consensus allows it).

Run the attack seller with `SELLER_WALLET_RPC` = a wrapper that exports
`CAIRNPORT_ATTACK_UNLOCK_TIME=3000000` and execs the patched monero-wallet-rpc, and run monerod from
the same build with `--keep-fakechain` (without it, regtest wipes the chain on restart).
