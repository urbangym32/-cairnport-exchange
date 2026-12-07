# Phase 6 results (part 1): trading wallet checks, account lifecycle, wallet guide, UI preview

Isolated FCMP++ QA testnet on loopback only (same stack as Phase 5). Disposable wallets; no seed or password is
printed or stored in Git. Evidence rows: `evidence/phase6/results.jsonl` (failed rows kept).

## What was checked

| Area | Script | Result |
| --- | --- | --- |
| Balances: total, available, pending, reserved for offers, reserved in trades | `tests/phase6/wallet_checks.py` | PASS |
| Receive: a new subaddress per request | `wallet_checks.py` | PASS |
| Send: fee shown before relay, nothing in the pool before relay, FCMP++ on chain | `wallet_checks.py` | PASS |
| History in and out with amount, fee and destination; pending until confirmed and unlocked | `wallet_checks.py` | PASS |
| Account with a required password; old password refused after a change | `tests/phase6/account_checks.py` | PASS |
| Full account backup archive; restore brings back the same wallet and funds | `account_checks.py` | PASS |
| A backup opens with the password it was made with, not a later one | `account_checks.py` | PASS |
| Recovery phrase (25 words) restores the same wallet and funds, not trades | `account_checks.py` + `docs/WALLET-GUIDE.md` | PASS |
| The wallet keeps working after a backup or close/reopen, without a restart | `account_checks.py` | FAIL on Haveno 0043, PASS on 0044 |

## Bug found and fixed: Haveno 0044

A node started with a fixed monerod (`--xmrNode`, which is how Cairnport nodes run) lost its monerod connection
whenever the account was closed and reopened inside the running app. An account backup does that, and so do
gRPC CloseAccount + OpenAccount and a first login after Tor is ready. (A password change alone does not reopen the
account; the review corrected that.) The main wallet then stayed unavailable ("wallet is not yet available") until the app was restarted.
Cause: `XmrConnectionService.doInitializeConnections` set the fixed connection only on the first initialisation and
passed `null` on later ones. Patch `patches/haveno/0044-…` sets it on every initialisation. The FAIL row from the
first run is kept; the rerun on 0044 passes. Daemon jar sha256 a24ccc4fc03e529f…. Independent review 6 (`/mnt/project-files/phase6/reviews/REVIEW-6-0044.md`, copied to `evidence/phase6/REVIEW-6-0044.md`): approve; open Low items F3 (no pollers stopped on account close), F4 (fixed connection re-created rather than reused), F5 (fixed node not fail-closed when Tor is expected but not ready, same as at startup) go to the backlog.

## Plain-language guide

`docs/WALLET-GUIDE.md`: wallet versus escrow, what each balance means, sending and receiving, confirmations,
the password, and backups. It states that the recovery phrase restores the wallet but not trades, and that the
full account backup is needed for open trades.

## Interface preview

`docs/ui-preview/wallet-home.dc.html` is the first screen design in the Veylorah wallet app colours (navy #071321,
surface #101f30, teal #71dfd1, silver #e3eaf1, Roboto). Brand name, logo and colours are settings. The build-out
waits on the interface decision (restyle the desktop app, a web UI, or both).

## Reproduce

```
cd tests/phase6
python3 wallet_checks.py
python3 account_checks.py     # starts a fourth node, carol, on API port 10001 with --passwordRequired=true
```
