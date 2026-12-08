# Cairnport atomic swaps (BTC <-> VEY)

Trustless BTC <-> VEY swaps for Cairnport Exchange: the buyer locks BTC, the seller locks VEY to a
key that neither side holds alone, and revealing one secret completes both sides. No operator or
escrow holds funds. Timelocks live on the Bitcoin side (VEY has no scripts or unlock times).

The engine is the open-source eigenwallet (COMIT) BTC<->XMR swap engine, ported to VEY's FCMP++ /
Carrot chain. It runs as a separate service beside the Cairnport exchange.

**Licence:** eigenwallet is GPL-3.0; the patches in `patches/eigenwallet/` are therefore GPL-3.0.
Keep the swap service a separate program (it is not linked into the AGPL exchange).

## Status
Tested on private test chains only (Bitcoin regtest + a private VEY FCMP++ testnet). Three
independent security reviews (`docs/swaps/reviews/`) and the test results
(`docs/swaps/SWAP-TEST-RESULTS.md`): 5 scenarios, buyer price limit and 4 cheating-seller attacks pass.
Not for real funds yet (see "Open" in the results file). Never point it at mainnet.

## Build
1. `git clone https://github.com/eigenwallet/core.git cps && cd cps && git checkout 93839a2` (release 5.1.0)
2. `git am ../swap/patches/eigenwallet/*.patch`
3. Beside `cps/`: clone `https://github.com/eigenwallet/arti` (commit 0f225bd, branch
   downgraded_rusqlite_arti_2_7_0) as `arti/`, and monero-oxide at c8be5d3
   (`https://github.com/kayabaNerve/monero-oxide.git`) as `monero-oxide-vey/`, then apply
   `patches/monero-oxide/0001-vey-address-prefixes.patch` there (VEY address prefixes).
4. `cargo build -p swap-asb --bin cairnport-swap-seller` (seller service) and `cargo build -p swap --bin cairnport-swap` (buyer CLI). App contract: `docs/swaps/SWAP-API.md`.
5. The VEY wallet backend runs `veylorah-wallet-rpc` from the Cairnport-patched Veylorah build
   (`patches/veylorah-fcmp`). Set `CAIRNPORT_VEY_WALLET_RPC=/abs/path/veylorah-wallet-rpc`; on
   mainnet `CAIRNPORT_VEY_WALLET_RPC_SHA256` must pin it.

## Test harness (`e2e/`)
- `btc-start.sh` (Docker bitcoind 28.1 regtest + electrs), `vey-chain-start.sh` (private VEY chain:
  `--testnet --offline --fixed-difficulty 1`, QA fork heights), `ticker.py` (mines both chains).
- `alice-config.toml` / `alice-run.sh`: seller; `bob-run.sh` (`buy-vey`, `MAX_PRICE` env) / `bob-resume.sh`.
- `scenarios.sh` (scenarios 2-5) and `attacks.sh` (price limit + attacks; needs the seller built with
  `--features cairnport-attack-tests`, debug builds only).
- `CAIRNPORT_SWAP_REGTEST=1` selects regtest timelocks and no Tor; release builds ignore it.

## Buyer command
`swap --testnet buy-vey --seller <multiaddr>/p2p/<peer> --receive-address <VEY address> --max-price <BTC per VEY> [--max-refund-deposit 0] [--enable-tor]`
