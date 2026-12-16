# Crypto payments, stage 2: automatic Bitcoin payments at both ends

Isolated test network only (Bitcoin Core v29.0 regtest with two nodes, VEY FCMP++ testnet). No mainnet.

## What happens now

1. **Seller setup (once):** the seller gives a watch-only key for their Bitcoin payment account. This is a public
   descriptor such as `wpkh([fingerprint/84h/0h/0h]xpub.../0/*)`, taken from a wallet account that is used only for
   Cairnport. It goes in `<data dir>/cairnport-payment-watch.json` as `{ "<payment account id>": "<descriptor>" }`.
   Cairnport never sees a private key, and any key that is not an extended public key is refused before any node or
   peer sees it.
2. **Fresh address per trade:** when a trade starts, the seller's node derives the next unused address from the
   key and puts it in the contract in place of the saved address. Both traders and the arbitrator sign that
   contract. An address is never handed out twice. If an address already has payments that Cairnport did not ask
   for, the key is refused, because that means another wallet hands out addresses from the same key.
3. **Buyer:** the buyer pays from their own Bitcoin wallet as usual. If the buyer's node is set up with that wallet
   (`-Dcairnport.btcBuyerWallet`), it marks the payment as sent by itself once the wallet's payment to the contract
   address has 1 confirmation, and puts the txid in the message. Only payments sent from the buyer's own wallet
   count, so nobody else can make the buyer's node claim a payment.
4. **Seller release:** once the buyer's "payment sent" message has arrived and every configured Bitcoin node shows
   the full amount at the address with 3 confirmations, the seller's node confirms receipt. That releases the VEY
   from escrow. Less than the full amount releases nothing. Nodes that disagree release nothing until they agree.
5. **Dispute:** the arbitrator's node lists every payment it sees at the contract address, with times and
   confirmations, beside the buyer's stated txid.

Nodes without a Bitcoin node configured keep working as in stage 1: payments are marked by hand.

## Settings (JVM system properties)

| Setting | Default | Meaning |
| --- | --- | --- |
| `cairnport.btcRpc` | none (watcher off) | Comma-separated Bitcoin Core RPC URLs: your own node on this machine (`http://127.0.0.1`) or an onion address. All must agree. Automatic releases need at least two different own nodes (gap G-B5); with one, the watcher shows payments and the seller confirms by hand. |
| `cairnport.btcAllowSingleNode` | false | Test harness only (VEY testnet with `-Dcairnport.testHarness=true`): allows automatic releases with one node. Refused (logged) anywhere else. |
| `cairnport.btcOwnOnion` | none | Comma-separated onion host names (`<56 chars>.onion`) that are your own Bitcoin nodes (review R-12). An onion address in `cairnport.btcRpc` that is not listed here counts as a remote node. |
| `cairnport.btcAllowRemoteNode` | false | Allows a remote node (an `https` node, or an onion not listed in `cairnport.btcOwnOnion`) in `cairnport.btcRpc`. A remote node decides what the watcher sees, so with one configured nothing is released automatically: the watcher shows the payment and the seller confirms by hand (review B-5). |
| `cairnport.btcMinChainWork.<network>` | see below | Least total chain work (hex) a node's best chain must have before releases, per network name as `getblockchaininfo` reports it (`main`, `testnet4`, `signet`, `regtest`, ...) (review R-12). |
| `cairnport.btcRpcUser`, `cairnport.btcRpcPasswordFile` | `cairnport`, none | RPC login. The password is read from a file, never from the command line. |
| `cairnport.btcBuyerWallet` | none | The buyer's own Bitcoin Core wallet name, for automatic "payment sent". |
| `cairnport.btcPaidConfirmations` | 1 | Buyer side. |
| `cairnport.btcReleaseConfirmations` | 3 (minimum 3) | Seller side. |
| `cairnport.btcWatchKeyBirth` | first use minus 1 day | Scan start for a key that existed before Cairnport used it. |

Before every automatic release (review B-5) each Bitcoin node must be synced: not in its initial block download,
`blocks` equal to `headers`, and its newest block at most 2 hours old. With two or more nodes they must also have the
same block at the lower of their tip heights. Otherwise the trade shows "release waits: ..." and nothing is released
until the nodes catch up. Since gap G-B5 there must be at least two such nodes, at different host and port: one node alone, eclipsed or fed a
made-up chain, could otherwise release by itself. Every loopback address (`localhost`, `::1` and all of `127.0.0.0/8`)
counts as one host, so two nodes on this machine differ only by port (review R6-11). Two endpoints must also be two
different nodes: each is asked about itself (`getrpcinfo` data directory, `getpeerinfo` peer addresses), and two
endpoints with the same data directory and mostly the same peers count once. With fewer than two different nodes, the
node logs an error at start and releases stay manual. A node is trusted completely for releases, which is why only your own node (on this machine,
or behind an onion address you run and list in `cairnport.btcOwnOnion`) may release. An onion address by itself says
nothing about who runs the node behind it (review R-12).

Each node's best chain must also carry at least a known minimum of total work for its network (review R-12), so a node
fed a short chain of its own (an eclipsed node, or a made-up chain) does not release. The defaults are Bitcoin Core
30.0's minimum chain work: mainnet `0x...dee8e2a309ad8a9820433c68` (block 912683, about 1 September 2025), testnet4
`0x...034a4690fe592dc49c7c` (block 91000), signet `0x...02b517f3d1a1`, regtest none. A network without a default (for
example `test`, testnet3) needs `cairnport.btcMinChainWork.<network>`; until it is set, releases wait. An operator may
set a newer value from their own node (`bitcoin-cli getblockchaininfo`, field `chainwork`). A node that reports no
chain work is not used for releases.

The confirmations a release needs (the tiers) count the larger of: this seller's open trades in the market whose
deposits are confirmed, and the total value of the Bitcoin transaction that paid (review B-8: a buyer who pays many
sellers in one transaction is counted at the full amount a double spend could take back). Trades whose deposits are not
confirmed no longer count, so cheap trades that never fund cannot raise a seller's requirement. A buyer who pays different sellers in separate transactions, or in Monero (amounts are hidden), is now counted
across sellers by the arbitrator (gap G-B8): when a trade starts, the arbitrator adds up the payment amounts of that
buyer's open trades in the market that it arbitrates (deposits made, payout not yet published) and sends the total to
the seller with the deposit response. The seller's confirmations count the larger of its own figure and the
arbitrator's. The arbitrator never refuses the trade (review R6-10): when the total is above the automatic release limit
(15 BTC or 30 XMR), that seller releases by hand only, and the trade's status says why. Trades a seller releases by hand
are never capped, and a large single trade goes ahead. The count is per signature key at one arbitrator, so a buyer who
uses new identities or other arbitrators is counted apart: it slows an attacker down, it does not stop one.

The watcher keeps its own watch-only wallet, `cairnport-watch`, on each Bitcoin node. Its state (addresses handed
out, key birth times, buyer txids) is in `<data dir>/cairnport-payment-watch-state.json`, with a `.bak` copy.

## Code (Haveno patches, branch cairnport-crypto)

- `CairnportBtcRpc` (new): a minimal Bitcoin Core JSON-RPC client. It reads chain data only and never sends coins.
- `CairnportPaymentWatcher` (new): fresh addresses, buyer and seller automation, and the arbitrator's chain check.
- `MaybeSendSignContractRequest`: puts the per-trade payment account into the contract.
- `TradeManager`: starts the watcher.
- `DisputeManager`: runs the arbitrator's chain check.

## Reviews

| Review | Verdict | Outcome |
| --- | --- | --- |
| 3 (`/mnt/project-files/crypto1/reviews/REVIEW-3-STAGE2-BTC.md`) | do not ship | H-1 address reuse could release twice; M-1 anyone's payment could mark the buyer paid; M-2 peer clock; M-3 key leak via error text; M-4 plain HTTP. All fixed. |
| 4 (`REVIEW-4-STAGE2-FIXES.md`) | better, not ready for mainnet | No remaining way to release VEY without the payment on chain. Fixed: N-1/N-2 full-chain rescans, N-3 buyer retry and start time, N-4 everyday-wallet keys, N-5 to N-7. |

## Results

See `evidence/crypto1/results.jsonl` (cases `c2-*`).

| Case | What it shows | Result |
| --- | --- | --- |
| c2-btc-* | VEY/BTC trades with nobody pressing "paid" or "received" | 6 of 6 on the first build; 3 of 3 on the final build (plus the trades inside each case below) |
| restart | Haveno nodes restarted between payment and release; the trade still completed by itself | pass |
| c2-short | 1000 sat short: nothing happens until the rest is paid, then it completes | pass (both builds) |
| c2-split | second Bitcoin node cut off: no release on one node's word; release after it reconnects | pass (both builds) |
| c2-thirdparty | someone else pays the trade address: the buyer's node does not claim the payment | pass |
| c2-prepaid | a key whose next address already has outside payments is refused; the peer sees no key details | pass (final build) |
| c2-distinct | every trade got its own address | 18 of 18 |

Bugs the test runs found and fixed: a JSON number format error at the Bitcoin node, a label on ranged descriptors,
the used-address check missing addresses outside the address book, and a re-import refused after Bitcoin Core
extended the watched range. Each one stopped automation (fail closed); none released anything.

Patches: Haveno 0057 (watcher), 0058 (review 3 fixes), 0059 (review 4 fixes).

## Known limits

- A seller who gives an everyday wallet key gets it refused as soon as an outside payment shows up. They need a
  dedicated account key, such as a new account in their wallet.
- Seller wallets have a gap limit (often 20). Trades that fail after an address is handed out leave gaps, so a
  seller wallet with a small gap limit may not show later payments, although Cairnport still sees them.
- If two trades with the same static seller address run at the same time, a buyer's hand-marked payment for one
  could be counted for the other. This only applies to sellers without a watch key.
- 3 confirmations regardless of trade size. Larger trades may want more (`btcReleaseConfirmations`).
- There is no UI or gRPC for the watch key and status yet. Status is in the node log; this is planned for stage 5.
