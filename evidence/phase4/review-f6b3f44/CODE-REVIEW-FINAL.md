# Code Review, final round: TRAPPED tool and Haveno 0033 (final)

This was a review only. I edited, built and ran nothing, and used no network. Paths are in `/tmp/claude-0/review33b/` unless stated otherwise. I checked wallet behaviour in `vendor/veylorah-core`:
- `wallet_rpc_server.cpp:1577-1662`: describe reads `cd.sources`, `cd.extra` and `cd.unlock_time`; `src_out.pubkey` is the hex of the ctkey.
- `multisig_tx_builder_ringct.cpp:137-240`: `set_tx_extra`.

**Summary.** Every first-round should-fix (F1–F4) is fixed. Each fix is small and easy to read. F2 and F4 are now covered by a decode/round-trip test (`tests/phase4/recordcheck/.../RecordChecks.java`). The two later tool changes are correct against the wallet source. I found no blocker and no path that loses funds. The new findings are one should-fix about upgrading from the intermediate 0033 build, and nits.

## First-round findings

| id | status | evidence |
|---|---|---|
| F1 memory not dropped after a failed pre-broadcast save | **fixed** | The record is snapshotted before mutation and restored on save failure (`CairnportDepositRecovery.java:570, 580`). `persist()` refuses to write while `reloadNeeded` is set (`:189`). The reload builds fresh maps and swaps them in (`:147-179`). Because the hex now lives in the Record, there is no global map left to leak. s19 `durable-fee0033b` passes "memory reloaded" on the final build. |
| F2 old `\|`-in-note records unreadable | **fixed** | Explicit `v2;` prefix with 7 fields (`:103, 107-120`); the legacy path is unchanged (`:121-127`). RecordChecks decodes three 0032 lines, including a note with `\|`, and round-trips v2. That test runs from `check_test_hooks.sh:33-35`. Caveat: the intermediate format, see N1. |
| F3 no-hex path drops the spend from candidates; hash mismatch | **fixed** | `addCandidate` runs before `sweeps.remove` (`:442-443`). On a hash mismatch the hex is also stored under the relayed hash (`:599-601`). The replacement branch keeps the old hash too (`:709-710`). |
| F4 global SPEND_HEX cleared by a reload race | **fixed** | The hex is in `Record.hexes` (`:70`) and is encoded with the record (`:97-103`). Status reads `r.hexes` (`:295`). |
| F5 untested resubmit, invalid path and decode | **partly** | Decode is covered (RecordChecks). The real `submitTxHex` after a restart is covered: `s19-restart-fee0033c` broadcasts the identical spend and passes. Still untested live: the invalid-rejection path (`:695-713`), including the new 2-rejection rule and the `MAX_SPENDS_PER_INPUT` stop, and a late-mined old candidate after a replacement. `delayed` still injects resubmit failures (`s19_review_f6b3f44.py:106`). |
| F6 permanent non-invalid rejection retries forever | **open (nit)** | `:714-717` is unchanged. AppSec N2 (2 rejections, 3 spends max, `:697-706`) hardens the opposite direction. |
| F7 TRAPPED without walletUpdate; hex not cleared | **fixed** | TRAPPED now clears hexes and calls `walletUpdate` (`:392-394`). The pre-broadcast failure path re-freezes in `finally` (`:611-613`). FINAL clears hexes too (`:483`). |
| F8 sources not tied to the deposit | **fixed (tool); partly (tests)** | `recover_trapped.py:447-452` compares the first 32 bytes of each source ctkey with the deposit's output keys (`:345-360`). That matches `src_out.pubkey = pod_to_hex(ctkey)`, where `dest` comes first. The unit tests cover a foreign input and missing sources (`test_recover_trapped.py:179-185`). s18 still has no `cd-sources` mode. |
| F9 static hook scan; production knobs on mainnet | **partly** | `recoveryFinalDepth` can only be raised now (`:317-319`). Hooks need a TESTNET daemon, not merely a non-mainnet one (`CairnportTestHooks.java:46-47`). Still open: the scan matches only literal `getProperty("cairnport.test.…")` calls and reads `$HAVENO_SRC`, not the source of the jar under test (`check_test_hooks.sh:8,11`). The runtime HookChecks against the jar makes up for most of this. |
| F10 downgrade to 0032 wipes the file | **open (nit)** | 0032 reads a `v2;…` value as `State.valueOf("v2")`, hits its warn-only path, and its next save overwrites the file. "No downgrade" needs to be in the release notes. |
| F11 IPv6 identity case never run | **open (nit)** | No change was provided. |

## New findings

**N1 (should-fix if any kept node ran the first 0033 cut; otherwise a nit). Records from the intermediate 0033 build make the whole state file unreadable.**
- Where: `CairnportDepositRecovery.java:158-163`.
- Cause: the first cut wrote `spendhex.<hash>=<hex>` keys, and 0033 itself wrote candidates as `note|cand`. The final loader no longer recognises `spendhex.`, so the key falls through to `Record.decode(hex)`. `State.valueOf` then throws, `ensureLoaded` throws, and recovery stops for every trade. Inputs stay reserved; this fails closed.
- Scenario: a pilot or test node that recorded a recovery spend under the first cut, then upgrades.
- Smaller effect: a first-cut `…;note|ki=h1+h2` record decodes through the legacy path. Its candidates end up in the note, so only the current sweep is followed.
- Fix: in the loader, move `spendhex.<h>` into the hexes of whichever record has `h` as a candidate or sweep. Parse a trailing `|ki=h(+h)*` on legacy notes only when it matches that pattern. If this is not done, state explicitly that no first-cut data directory is reused. Add one RecordChecks line for the intermediate format either way.

**N2 (nit). Records are mutated outside the class lock while another trade's `persist()` encodes them.**
- Where: `:571-574, 421, 442-444, 599-601, 709-711` mutate the `LinkedHashMap`s of `r` under the per-trade lock only. `persist()` (`:184`) iterates every record under the class lock.
- Effects: a concurrent step of another trade can throw `ConcurrentModificationException`. That throw happens before the `try`, so `reloadNeeded` is not set and the step simply retries. A step can also write a torn record, for example a sweep without its hex.
- Why it is not worse: the owner's own save at `:576` always completes before the broadcast, and the torn intermediate states fall back to "spend again" or the legacy path. So no unsafe state reaches disk at the point that matters.
- Fix: either make `save` copy-then-swap (mutate a clone, then `RECORDS.put`), or `synchronized(CairnportDepositRecovery.class)` around each mutate+save.

**N3 (nit). `INVALID_REJECTIONS` does not count "in a row" as its comment says.**
- Where: `:136-137, 697`.
- Cause: the counter is reset only when a replacement is built. A good or transport-error answer between two invalid answers does not reset it, so two non-consecutive "invalid" answers (for example from a lagging daemon) still trigger a replacement.
- Why it is safe: it spends the same key image and is capped at 3. The counter is also memory-only, so a restart resets it.
- Fix: `INVALID_REJECTIONS.remove(hash)` on any non-invalid outcome.

**N4 (nit). An unexplained, un-rerun FAIL row.**
- Where: `targeted-results.txt:67` (`s17-depth-fail-fee0033b`, "back to SWEEP_SENT").
- Cause: the criterion was widened afterwards to accept "at release time" (`tests/phase4/s17_review_8972622.py:93-98`), but no `-fee0033c` rerun is listed. The code path is correct (`:464-469` and `:630-636`).
- Fix: rerun it so the widened criterion has a recorded PASS.

**N5 (praise and confirmation) for the two tool changes.**
- ctkey slice: correct. `[:64]` hex characters is the 32-byte `dest`. A missing pubkey becomes `""` and is refused.
- Duplicate-field refusal in `extra_ok` (`recover_trapped.py:382-388`): correct and needed. `set_tx_extra` removes every nonce and re-adds only the parsed first one (`multisig_tx_builder_ringct.cpp:156-187`). It also replaces the 0x01 and 0x04 fields (`:230-239`). So with at most one field of each kind, what describe shows is what gets signed.
- Test harness: replacing `save_multisig_tx` with `raw_save` (`tamper-since.diff`) was an important catch. Before it, cd-extra was being tested vacuously. The other cd-* modes were not affected, because only `extra` is rewritten. `tamper_f` passes cd-extra and tx-extra with the final tool, and `s16-fee0033c` passes the live TRAPPED payout end to end.

## Verdict

**The final tool and 0033 are fit for continued piloting on the isolated testnet. They are not cleared for mainnet.**
- Every first-round should-fix is closed with a regression test or a live rerun.
- Every residual path fails closed, which means inputs stay reserved or the same key image is respawned.
- Before reusing any data directory that ran the first 0033 cut, do N1, or confirm that no such directory is reused.

Before mainnet:
- Live tests for the invalid-rejection and `MAX_SPENDS` paths (F5).
- N2 locking.
- F9 scan pinned to the jar's source.
- A downgrade note (F10).
- An s18 `cd-sources` mode.
