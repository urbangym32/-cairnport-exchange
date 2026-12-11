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

## Status: the payout-address check is not active yet

The tool pays a late deposit only to the address that the arbitrator's **own** node names for that
deposit (`recovery_destinations` in `Trades.GetCairnportStatus`, step 3 below). The node does not
report `recovery_destinations` yet: no patch in this repository produces it. Until one does:

- `sign-submit` and `cosign` stop with "has no recovery_destinations ... cannot be paid out safely",
  and sign nothing. The file must also be the node's real answer (it has `settlement_status`).
- Do **not** add `recovery_destinations` to the file by hand. A hand-written address is the
  requester's word again, which is exactly the impersonation this check exists to stop.
- A trapped deposit stays in the escrow until a release whose node reports the field. It is not
  lost: the escrow wallets of one-sided trades are kept (next section).

The testnet drill (`tests/phase5/drill_trapped.py`) writes the file itself because its escrow is
not a real trade; that is a test of the tool, not a way to run a recovery.

## What Haveno 0030 keeps for this

- The escrow wallet (`xmr_trade_<shortId>_<uid>` and `.keys` in each node's wallet directory) of a
  trade whose escrow was one-sided is never deleted, on the traders' and the arbitrator's nodes
  (`Trade.isCairnportOneSidedEscrow`; `one_sided_escrow_kept` in `GetCairnportStatus`). Normally
  Haveno deletes it some blocks after the payout.
- Haveno itself does not move these funds; nothing is automatic.

## Beware of fake recovery help

- The tool is part of the signed Cairnport release. Use only that copy, and check it against the release's checksum
  file. An arbitrator or "support" never sends scripts, programs or files to run, and never asks for a wallet file,
  seed, key or password.
- Nobody needs your wallet to recover a deposit: you run your own commands on your own machine.
- Anyone who contacts you first about a stuck deposit, in a chat, forum or e-mail, is not Cairnport.

## Who decides

1. The trader asks the arbitrator in the trade's dispute chat, giving the late deposit's transaction hash.
2. The arbitrator checks on chain that the deposit is mined into that trade's escrow address after the payout.
3. The payout address is not the requester's word. The arbitrator saves its **own** node's
   `Trades.GetCairnportStatus` answer for the trade (second sweep P-6). Its `recovery_destinations` maps each
   trader's deposit hash to that trader's payout address in the signed contract. The tool takes this file
   (`--binding`) and signs only a payout of the deposit to its own trader's contract address. So the other trader
   of the escrow, who holds the third key and knows the trade id, cannot claim the deposit by asking with its own
   address, and neither can anyone impersonating the trader.
4. The contract payout address belongs to the trader's main wallet, so a trader who lost that wallet restores it
   from its seed. There is no way to pay a late deposit to any other address.
5. The network fee is paid out of the late deposit. No other fee is charged.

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
    # arbitrator: save its own node's status for the trade (never a file from a trader)
    #   (the gRPC call Trades.GetCairnportStatus on its own daemon, e.g. with grpcurl, saved as status.json, mode 0600)
    # arbitrator: check and co-sign, then submit
    arbitrator$ recover_trapped.py sign-submit --wallet <...> --workdir A --import trader.info --txset recovery.txset \
                    --expect-to <trader's contract payout address> --expect-deposit <late deposit hash> \
                    --max-fee <atomic units, at most 50000000000> --min-amount <atomic units> --binding status.json

### After the FCMP++ fork (rule set 18): three messages

An FCMP++ multisig payout needs three messages instead of two: the proposer makes the set, the co-signer signs once,
and the proposer adds the last signature and submits. The wallet uses the proposer's signing nonce only inside the
process that made it (a nonce read back from wallet storage is refused, so a restored backup can never sign twice).
So the trader's `create` keeps running until the arbitrator's file arrives:

    # both: export multisig info (as above)
    # trader: build the payout and WAIT (keep this running; it finishes the payout itself)
    trader$     recover_trapped.py create --wallet <...> --workdir T --import arb.info --to <trader address> \
                    --out recovery.txset --cosigned recovery.cosigned --max-fee <atomic units>
    # arbitrator: the same checks as sign-submit, then co-sign without submitting
    arbitrator$ recover_trapped.py cosign --wallet <...> --workdir A --import trader.info --txset recovery.txset \
                    --expect-to <trader's contract payout address> --expect-deposit <late deposit hash> \
                    --max-fee <atomic units, at most 50000000000> --min-amount <atomic units> --binding status.json \
                    --out recovery.cosigned
    # hand recovery.cosigned to the trader (copy it into place in one step); the trader's create then checks the set
    # still pays only the trader's address, with no change and a fee within --max-fee, signs and submits

Every signer's share announcement must be in the wallet before an FCMP++ set can be built or signed. A Haveno
escrow wallet already has them from the trade (since Haveno 0042 they travel with the deposit messages, so this
holds even when one deposit never reached the chain; since Haveno 0217 a trader sends its deposit only once it holds the other trader's and the arbitrator's announcements, taken from their own signed contract responses, so an arbitrator that withholds its announcement can stop a trade but never freeze its deposits, review R7-1). For any other escrow, pass every other signer's export:
`--import arb.info seller.info`.

If the trader's `create` is stopped before the file arrives, nothing was signed by the trader: run `create` again
and the arbitrator co-signs the new set (the operator drill of 7 Dec 2026 did exactly this after a container restart). `sign-submit` refuses an FCMP++ set, and `cosign` refuses an older set.
VEY is an FCMP++ coin: once rule set 17 (where FCMP++ starts) is active on the daemon's chain, `create`, `sign-submit`
and `cosign` all refuse an older (CLSAG, ring member) set before anything is signed or written, and they also refuse
it when the daemon does not answer `hard_fork_info` (gap G-TRAP). The two-message flow above is only for an escrow
recovered before the fork.
On FCMP++ the description reports ring size 0 (no ring members), and the inputs are checked by their one-time
addresses against the deposit's `carrot_v1` output keys. Drill: `tests/phase5/drill_trapped.py`.

`sign-submit` (and `cosign`) refuses to sign unless: `--binding` (a file of the user's own that nobody else can
write) maps `--expect-deposit` to `--expect-to`; the late deposit has 10+ confirmations and is an incoming transfer of this
escrow; the set is one transaction paying only `--expect-to`, with positive amounts, no unlock time and no change;
the fee is at most `--max-fee`; the amount is at least `--min-amount`, which must not be below the deposit minus
`--max-fee`; and amount plus fee equal the whole unlocked escrow balance, which equals the deposit. Since the review
of f6b3f44 it also refuses a payment id, any `tx_extra` field other than the transaction public key, one 8-byte
encrypted payment-id nonce and additional public keys, any field that appears twice, and any input that is not an
output of the late deposit (the first 32 bytes of each described source, its one-time key, must be one of the deposit
transaction's output keys as reported by the daemon).

Why the description can be trusted: the pinned VEY wallet's `sign_multisig` rebuilds the transaction from the set's
construction data (`tx_builder_ringct_t::init` with `reconstruction=true`), the same data `describe_transfer` reads,
and the set is checked when it is loaded (output keys and amounts reproduced, unlock time 0, fee consistent). Tested by
tampering with sets (`tests/phase4/s18_multisig_tamper.py`): a changed transaction is refused or signed as the
untampered one; changed construction data is refused. One exception was found: signing keeps only the first
payment-id nonce of `tx_extra`, so a second one added to the construction data is shown by `describe_transfer` but is
not in the signed transaction. No amount or destination changes; the tool refuses such a set.

The wallet password is read from `--password-file` (owned by the user running the tool, mode 0600, not a symlink)
or `CAIRNPORT_WALLET_PASSWORD`. There is no default password. The tool starts its own `monero-wallet-rpc` on
127.0.0.1. The binary must match a pinned SHA-256 (`PINNED_RPC_SHA256`, or one given with `--rpc-bin-sha256` after
checking it); the tool copies it into its private `--workdir` and runs the copy, so a binary the Haveno user can
replace is never run as the operator. It uses a random digest login for that run (in a 0600 config file that
is deleted once wallet-rpc has started). `--workdir` must be owned by the user running the tool and mode 0700. Before
it sends the wallet password the tool checks that its wallet-rpc is running, owns the listening port, and refuses
requests without the login.

How an unrelated listener is excluded (review of f6b3f44). Nothing is sent to the port until all of these hold:
wallet-rpc (started by the tool, logging to its own file) is still running; its log says "Starting wallet RPC server",
which it writes only after its bind succeeded (wallet-rpc does not set SO_REUSEPORT and exits if the bind fails); the
kernel's socket table (`/proc/net/tcp`, `tcp6`) shows exactly one listener that accepts 127.0.0.1 on that port; and
that listener belongs to the tool's uid. Because the kernel does not allow a second listener on a port held without
SO_REUSEPORT, a listener that was there first makes wallet-rpc exit (refused), and one that appears later cannot
coexist with it (two listeners: refused). When the tool can read the child's file descriptors (run as root or as a
dedicated user that may inspect its children), the listener's socket inode must also be one of the child's sockets,
which proves the listener is the spawned process. As a normal user the wallet-rpc process is not dumpable, so that last
check is not possible; a process of the **same** uid is then not excluded (it could also read the work directory, so
it is out of scope), but any other user's listener is. The checks run again before `open_wallet` and before `close`.
Tests: `tests/phase4/tool_identity_check.py` (a recording listener placed before start, with SO_REUSEPORT, on 0.0.0.0,
taking the port after the child died; two listeners; not yet started; another uid; wrong pid): 8/8 as a normal user,
3/3 as root, 0 bytes received by every impostor.

## Tested

See `docs/FEE-REVIEW.md` section 4 (s16 `reorg`): the late deposit was mined after a reorg replaced
the chain that held the recovery spend; Haveno reported `TRAPPED`; the trader and the arbitrator
ran the steps above; the trader received the deposit minus the network fee, confirmed and unlocked. Repeated with
the signing limits and login (`p4-s16-recovery-seller-reorg-fee0032`, PASS); policy checks in
`tests/test_recover_trapped.py`, login checks in `p4-s17-toolauth-fee0032b`. On the final tool of the review of
f6b3f44: `p4-s16-recovery-seller-reorg-fee0033c` (PASS; the first run `-fee0033b` was refused by the new source
check, which compared the whole 64-byte ctkey instead of its first 32 bytes; FAIL kept, fixed), mocked policy tests
22/22, identity checks, login checks (`evidence/review-fixes/tool-*-fee0033.txt`).

## Limits

- Needs the arbitrator. If the arbitrator is unavailable, the third key (the other trader) could
  sign instead, but that is not built or tested.
- The escrow balance is paid out whole. If two late deposits ever landed in the same escrow, the
  tool would pay both to one address; it would need per-output selection. Not tested.
- If the other trader's late deposit is not the only thing in the escrow (for example a partly
  failed payout), check the balance printed by `export` before creating the payout.
- Operator procedure; no user interface. The request is made in the trade's dispute chat, which binds it to the
  trade's peer, and the payout address comes from the arbitrator's own node; the multisig files are still passed by
  hand (an in-app flow for the three FCMP++ messages is not built).
- As a normal user the identity of the listener is shown by uid, not by process (see above); run the tool as a
  dedicated operator account (not root and not the Haveno user) to get the process check. Not done: a challenge proving the server holds the per-run login
  on the same connection, or a pinned TLS certificate (agent review F1).
- Data written by the first 0033 build (`spendhex.*` keys) is not read by the final build, and older builds cannot
  read 0033's records: no downgrade or upgrade from the first cut (none exists on this testnet; checked).
