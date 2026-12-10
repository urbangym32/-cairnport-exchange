# Cairnport swap API (for the desktop app)

The status of this document is a draft contract between the swap engine (`swap/`, PR 8) and the Cairnport desktop app (the admin and user sections). It covers BTC ↔ VEY. BTC ↔ XMR will use the same shapes, with `XMR` in place of `VEY`.

The swap engine runs as two separate programs beside the app. It is GPL-3.0, while the app is AGPL. They talk over local processes and files only, never over a shared library.

| Program | Who runs it | What it does |
|---|---|---|
| `cairnport-swap` | the buyer, on their own machine (started by the desktop app) | buys VEY with BTC from a named seller |
| `cairnport-swap-seller` | a seller or the operator | sells VEY for BTC at the operator's fixed price |

## Network separation

Cairnport swaps use their own peer-to-peer protocol names (`/cairnport/vey/btc/...`) and rendezvous namespaces (`cairnport-vey-btc-mainnet` / `-testnet`). So a Cairnport seller is never offered to public XMR swap buyers, and a Cairnport buyer never lands on an XMR seller. No public rendezvous points are built in: the operator lists Cairnport's own in the seller config.

## 1. Buyer (user section)

### Start a purchase

The app launches the buyer like this:

```
cairnport-swap [--testnet] --data-base-dir <app data>/swap buy-vey \
  --seller <multiaddr of seller incl. /p2p/<peer id>> \
  --receive-address <user's VEY address> \
  --change-address <user's BTC address> \
  --max-price <BTC per VEY>            # required, the price the user saw
  [--max-refund-deposit <BTC>]         # default 0
  --monero-node-address <VEY node URL>  # required for buy-vey and resume
  [--electrum-rpc <url>]...            # repeat for several servers
  [--i-trust-a-remote-clearnet-vey-node]
  [--my-onion-vey-node-is-my-own]      # only for an onion node you run yourself
```

Checks the engine makes before it starts a swap (swap patches 0025-0028, 0035-0042):
- `--monero-node-address` must be the user's own VEY node: on this machine
  (`http://127.0.0.1:<port>`) or an onion address. A remote clearnet node is refused unless
  `--i-trust-a-remote-clearnet-vey-node` (or `CAIRNPORT_I_TRUST_A_REMOTE_CLEARNET_VEY_NODE=1`)
  is given: that node decides whether the seller's VEY lock is real.
- An onion address only protects the connection; it does not show who runs the node. An onion
  node is accepted only with `--my-onion-vey-node-is-my-own` (or
  `CAIRNPORT_MY_ONION_VEY_NODE_IS_MY_OWN=1`). Give it only for a node you run yourself, never
  for a public node or one run by the seller.
- On mainnet Electrum servers of at least two independent operators (guessed from the domain)
  must answer with the same chain as ours, or one of them must be the user's own node: on this
  machine, or on the local network when Tor is off. Servers that do not answer or that follow
  another chain do not count. Without `--electrum-rpc` the CLI uses four servers of different
  operators. `CAIRNPORT_OPERATOR_ELECTRUM=<host>,...` names more hosts that belong to Cairnport
  (they count as one operator with the built-in Cairnport servers).
  `CAIRNPORT_I_TRUST_A_SINGLE_ELECTRUM_OPERATOR=1` turns this check off. `resume` only warns.
- Confirmations of Bitcoin transactions come from Merkle proofs against a proof-of-work
  checked header chain, never from a server's word. A chain from a server is followed only if
  it connects to ours and has more work from the fork point on; release builds start from a
  recent checkpoint.
- Each swap gets its own p2p identity (stored in the data folder under
  `libp2p-swap-identities`); `resume` uses the swap's identity.

Environment variables:
- `CAIRNPORT_EVENTS_FILE=<path>`: the CLI appends progress events here (see below). The file is created with mode 0600.
- `CAIRNPORT_ALLOW_LOCAL_PEERS=1`: in Tor mode the engine connects directly only to the loopback
  addresses the user configured: the `--seller` address and the configured rendezvous points. A
  loopback address learnt from a peer or a rendezvous point is refused, so no remote party can
  make the engine connect to services on the user's own machine. This variable allows every
  loopback address, for a buyer and seller run on one machine (also to resume such a swap).

The CLI accepts an offer without asking only when it comes from the peer id in `--seller` and is at or below `--max-price`. It refuses any other offer. At swap setup the price actually agreed is bounded by `--max-price` itself, not by the cached quote (review R6-4): a seller whose price moved a little between quote and setup still gets through as long as it stays at or below `--max-price`, and a seller above it is refused before any Bitcoin is locked, and the user picks the offer again. The bound is never more than 2% above the quote. Portwallet works the same way, with the bound set to 1% above the price shown to the user when they accepted.

To resume after a crash or restart: `cairnport-swap ... resume --swap-id <uuid>`. To list swaps: `cairnport-swap --json ... history`.

### Progress events (`CAIRNPORT_EVENTS_FILE`)

The file has one JSON object per line:

```json
{"v":1,"time":1765155000,"event":{"channelName":"SwapProgress","event":{"swap_id":"…","event":{"type":"BtcLockTxInMempool","content":{"btc_lock_txid":"…","btc_lock_confirmations":1}}}}}
```

Only these channels are written: `SwapProgress`, `SwapDatabaseStateUpdate`, `TimelockChange` and `BalanceChange`. Log lines are not written.

These are the `SwapProgress` types the app should show, with suggested user wording:

| type | Show the user |
|---|---|
| `ReceivedQuote` | "Price received from seller" |
| `WaitingForBtcDeposit` | "Send BTC to {deposit_address}" with QR code and balance |
| `SwapSetupInflight` | "Agreeing the swap with the seller" |
| `BtcLockTxInMempool` | "Your BTC is locked (n confirmations)" |
| `VerifyingXmrLockTx` / `XmrLockTxInMempool` | "Seller has locked VEY, checking it (n of 10 confirmations)" |
| `InflightEncSig` / `EncryptedSignatureSent` | "Releasing your side to the seller" |
| `WaitingForXmrConfirmationsBeforeRedeem` / `ConstructingMoneroRedeem` / `PublishingMoneroRedeem` | "Collecting your VEY" |
| `XmrRedeemPublished` | "VEY sent to your wallet, waiting for 10 confirmations" (show the txid) |
| `XmrRedeemed` | "Done: VEY received" (show the txids) |
| `CancelTimelockExpired` / `BtcCancelled` / `BtcRefunded` | "Swap cancelled, your BTC is refunded" |
| `BtcPunished` | "Swap failed: you did not finish in time and the seller kept your BTC" |
| `Released` | the swap process has ended |

Wire names still say Xmr or Monero, because they come from the upstream engine. The app should map them to VEY in what users see.

The `TimelockChange` event shows how many BTC blocks remain until cancel or punish. The app should warn the user when the swap is waiting on them and fewer than about 12 blocks remain.

### Rules for the app

- The app must keep the buyer process running, or resume it, until it reaches a final state. A buyer who stays offline past the punish timelock can lose their BTC. That is the one way a buyer can lose funds.
- The app must pass the price the user saw as `--max-price`, never a looser number.
- The app needs no seed or key handling of its own. The swap wallets live in `--data-base-dir` (mode 0700).
- A swap is done only when its VEY redeem has 10 confirmations (`XmrRedeemed`), not when the redeem is first mined. Until then the engine publishes the redeem again if the node loses it. If a reorganization replaces the redeem's FCMP++ reference block, the stored redeem can never be valid again: the engine builds and signs a new one (`ConstructingMoneroRedeem`, then `XmrRedeemPublished` with a new txid). The new redeem spends the same lock output to the same address. The seller's VEY refund is handled the same way.

## 2. Seller and operator (admin section)

Start the seller like this:

```
cairnport-swap-seller [--testnet] --config <config.toml> start \
  --rpc-bind-host 127.0.0.1 --rpc-bind-port <port> --rpc-auth-file <verifier file>
```

- The RPC server binds to loopback only; any other address is refused at start. To reach it remotely, use SSH or Tor.
- **Inbound connection slots.** Over Tor every inbound connection comes from loopback, and peer ids are free, so per-peer limits cannot stop one party from filling the seller's connections. The seller therefore always admits buyers that have a swap with it in progress (read from its swap database every minute). They do not count against the limit. All other peers share 256 inbound slots. When those are full, a new connection takes the slot of the oldest one that has been open for at least 5 minutes, and is refused if all are younger. The seller's onion service (Tor inside the seller program) asks for proof of work under load, allows at most 4 streams per circuit, and limits pending rendezvous requests.
- **Wallet-rpc.** The seller and the buyer run the VEY `wallet-rpc` from a private copy of the bytes they checked against the pinned SHA-256 (`CAIRNPORT_VEY_WALLET_RPC_SHA256`). The copy lives in a mode-0700 folder of the runtime directory and is checked again before each use. So the file at `CAIRNPORT_VEY_WALLET_RPC` cannot be swapped between the check and the start. The daemon address and proxy are passed in a mode-0600 config file that is deleted once wallet-rpc answers, not on the command line. Each swap's spendable wallet file has a password derived from the swap's key (older swap wallets without one get it the next time they are opened).
- It uses `Authorization: Bearer <password>`, checked against the verifier file (`<salt hex>:<HMAC-SHA256(key=salt, password) hex>`), which is required whenever RPC is on.
- `config.maker.cairnport_fixed_price_btc_per_vey` is the operator's fixed price. When set, there is no outside price feed. Min and max amounts are set in the `[maker]` config.

The JSON-RPC 2.0 methods (`swap-controller-api`) are:

| method | use in admin section |
|---|---|
| `check_connection` | health |
| `bitcoin_balance`, `monero_balance` (= VEY) | balances |
| `monero_address` (= VEY) | top-up address for the seller's VEY |
| `get_swaps` | swap list (id, state, amounts, start time) |
| `active_connections`, `peer_id`, `multiaddresses`, `registration_status` | network status; `multiaddresses` + `peer_id` is what buyers need |
| `withdraw_btc {amount?, address}` | move earned BTC out |
| `set/clear/get_external_bitcoin_redeem_address` | send earned BTC straight to a cold address |
| `set_burn_on_refund`, `grant_mercy` | dispute tools for refund deposits (only if deposits are turned on; default is off) |
| `get_fixed_price` | the price in force: `{btc_per_vey_sat, policy_hash, sequence, set_at}` |
| `set_fixed_price [btc_per_vey_sat, policy_hash, sequence, manual?]` | live price change from a signed admin policy (see section 3) |
| `bitcoin_seed`, `monero_seed` | **disabled**: they return error -32601 unless `CAIRNPORT_ALLOW_SEED_RPC=1` is set. Back up the seller's data directory offline instead. |

### Rendezvous node limits (review R4 M-1)

The rendezvous node (`rendezvous-node`) keeps discovery and registration apart, so a flood of new
peers can no longer lock real sellers out:
- **Connections:** at most 1,200 new peers a minute overall, 60 per source network (/24 for IPv4,
  /48 for IPv6) and 600 from sources it cannot place (loopback, that is Tor onion traffic, or no
  IP), and 32 open connections per source network. Buyers that only discover keep working while
  registrations are limited.
- **Registrations:** at most 400 live sellers per namespace, 60 new registrations an hour overall,
  4 an hour per source network, and 30 an hour from sources it cannot place. A renewal of a live
  registration and a seller named with `--verified-seller <peer id>` (repeat for each; the same
  ids as `swap/portwallet/release-inputs/verified-sellers.txt`) always pass. A refused
  registration gets the protocol's "unavailable" answer and tries again later.
- Buyers forget a seller that the rendezvous point no longer lists after 10 minutes, so room for
  new sellers comes back.

## 3. Pricing link (admin thread)

The admin section converts its signed USD policy record to BTC per VEY and calls `set_fixed_price [btc_per_vey_sat, policy_hash, sequence]` on each seller node.

- **Checks.** The price must be 1 to 100,000,000 sat. `policy_hash` must be 64 hex characters (stored in lower case). `sequence` must be higher than the one in force, so a replayed or older record is refused. It may rise by at most 1,000,000 per change, so one mistaken huge sequence cannot block every later change.
- **Persistence.** The new price is first written to `<data dir>/cairnport-fixed-price.json`, atomically and with mode 0600. Only then does it come into force. On restart that file wins over `cairnport_fixed_price_btc_per_vey` in the config. The config value is used only on first start, with sequence 0 and an empty hash.
- **What changes.** New quotes and swap setups use the new price at once, because the cached quotes are cleared. Swaps already agreed keep the price they were set up with.
- **If a quote was already given.** A buyer may hold an older quote. If the price went up, that buyer's CLI refuses the setup, because the amount no longer matches the accepted quote. No BTC is locked in that case.
- **Price limits (review L-5).** A change that is not by hand must stay within 5 % of every price in force during the last hour and within 15 % of every price in force during the last 24 hours. Both windows slide, so two steps around a window boundary cannot add up, and compounding is capped at 15 % a day. A change by hand (`manual: true`) skips the limits and starts the history afresh. A clock that went backwards refuses the change.
- **Changes by hand need their own credential (review L-5).** `manual: true` is honoured only when the request's bearer password matches `<data dir>/rpc-manual-price-auth` (same format as the RPC verifier file, made with the same tool, and it must be a different password). The automation keeps only the normal RPC password, so a compromised automation or controller cannot skip the limits. Without that file, changes by hand over RPC are refused. Keep the manual-price password offline and use it only for a deliberate correction.
- **Oversight.** Each change is logged with the old price, the new price, the hash and the sequence. `get_swaps` shows the `exchange_rate` used on each swap. To see which admin record was in force for a swap, match its start time against the logged changes.

## Limits that protect buyers (reviews R4 M-5, M-2, L-4)

- **Open swaps count against the lock-depth cap.** Each quote carries `open_lock_amount`, the VEY the seller has locked in swaps that have not finished. The seller quotes at most the cap minus that amount, and the buyer lowers its own cap by it too. The buyer does not offer a quote without this figure. The figure is the seller's own word: the buyer cannot check it, because the seller's other locks cannot be linked to it on the VEY chain and a reserve proof would show only a lower bound. A seller that reports 0 while having many swaps open defeats the buyer's half of the check. Against such a seller, the only bound beyond the lock depth is the VEY nodes' deep-reorg limit and signed checkpoints (`../VEY-CHECKPOINTS.md`). Portwallet says this on the swap screen.
- **Refused chain rewrite.** While the seller's VEY node reports a refused deep reorganization (in the last two hours), the seller quotes nothing and the buyer starts no swap.
- **Same release on both sides.** Mainnet's cancel timelock is 72 blocks (was 30). A seller and a buyer on different releases fail at swap setup, before any Bitcoin is locked, with a message that says so. Upgrade sellers first, on an announced date, and finish running swaps before upgrading (`../wallet/PORTWALLET.md`, Upgrading). `open_lock_amount` is optional in quotes, so older quotes still parse.

## Not covered yet

- BTC ↔ XMR: it will use upstream engine protocol names, kept apart from the Cairnport VEY network.
- The guided two-step XMR ↔ VEY route: the app will chain a BTC ↔ XMR swap and a BTC ↔ VEY swap, with the same event file for each leg.
