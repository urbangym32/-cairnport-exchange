# Recovering a TRAPPED late deposit (Haveno 0030, testnet)

Isolated VEY testnet only. Mainnet trading and real deposits stay disabled.

## When this applies

A one-sided escrow is refunded to the party whose deposit committed (dispute and arbitrator's
ruling). The other party's deposit never reached escrow, but somebody may still hold that signed
deposit. If it is mined **after** the refund, it pays into the escrow multisig address, whose other
funds have already been paid out. Haveno's recovery (`CairnportDepositRecovery`) then reports
`TRAPPED` for that trader (in `Trades.GetCairnportStatus` and the node log) and releases nothing.
This also happens when a reorg removes the recovery spend and the late deposit is mined in the new
chain (s16 `reorg`).

The late deposit is now an ordinary unspent output of the 2-of-3 escrow (buyer, seller,
arbitrator). Any two of them can pay it out. The trader whose deposit it is and the arbitrator sign
a transaction that pays it back to that trader, minus the network fee.

## What Haveno 0030 keeps for this

- The escrow wallet (`xmr_trade_<shortId>_<uid>` and `.keys` in each node's wallet directory) of a
  trade whose escrow was one-sided is never deleted, on the traders' and the arbitrator's nodes
  (`Trade.isCairnportOneSidedEscrow`; `one_sided_escrow_kept` in `GetCairnportStatus`). Normally
  Haveno deletes it some blocks after the payout.
- Haveno itself does not move these funds; nothing is automatic.

## Who decides

1. The trader asks the arbitrator, giving the trade id, the late deposit's transaction hash and the
   address to pay to.
2. The arbitrator checks on chain that the deposit is mined into that trade's escrow address after
   the payout, and that it is the trader's deposit (its hash is in the trade record as that trader's
   deposit). The arbitrator decides; the tool refuses to sign if the deposit is not on chain or if any
   destination is not the stated address.
3. The network fee is paid out of the late deposit. No other fee is charged.

## Steps (tools/recover_trapped.py)

Each party runs only its own commands, on its own machine, on a **copy** of its own escrow wallet
(the tool copies it into `--workdir`; the original is never opened). Only the two `.info` files and
the `.txset` file are passed between the parties. Nothing prints keys or seeds. Wait until the late
deposit has 10 confirmations (unlocked).

    # both: export multisig info
    trader$     recover_trapped.py export --wallet <trader escrow wallet> --workdir T --out trader.info
    arbitrator$ recover_trapped.py export --wallet <arbitrator escrow wallet> --workdir A --out arb.info
    # trader: build the payout of the whole escrow balance to its own address
    trader$     recover_trapped.py create --wallet <...> --workdir T --import arb.info --to <trader address> --out recovery.txset
    # arbitrator: check and co-sign, then submit
    arbitrator$ recover_trapped.py sign-submit --wallet <...> --workdir A --import trader.info --txset recovery.txset \
                    --expect-to <trader address> --expect-deposit <late deposit hash>

The wallet password is read from `--password-file` or `CAIRNPORT_WALLET_PASSWORD` (Haveno's default
when the account has no password). The tool starts its own `monero-wallet-rpc` on 127.0.0.1 with
the binary next to the node's wallet directory.

## Tested

See `docs/FEE-REVIEW.md` section 4 (s16 `reorg`): the late deposit was mined after a reorg replaced
the chain that held the recovery spend; Haveno reported `TRAPPED`; the trader and the arbitrator
ran the steps above; the trader received the deposit minus the network fee, confirmed and unlocked.

## Limits

- Needs the arbitrator. If the arbitrator is unavailable, the third key (the other trader) could
  sign instead, but that is not built or tested.
- The escrow balance is paid out whole. If two late deposits ever landed in the same escrow, the
  tool would pay both to one address; it would need per-output selection. Not tested.
- If the other trader's late deposit is not the only thing in the escrow (for example a partly
  failed payout), check the balance printed by `export` before creating the payout.
- Operator procedure; no user interface.
