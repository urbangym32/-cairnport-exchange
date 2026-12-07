# AppSec review (final): TRAPPED tool + Haveno 0033 (AppSec Engineer, agency-agents)

Review only, from source (review33b, the Haveno tree matching the final files, pinned wallet source). Nothing run or changed.

## First-round findings

| ID | Status | Evidence |
|---|---|---|
| N1 reload race | **Fixed** | `CairnportDepositRecovery.java` 147-179: the new state is read into separate maps, then swapped in with `putAll` + `retainAll`, so a known trade never has a moment with no record. `persist` (189) refuses to write while a reload is pending. A failed save before relay puts back the record snapshot (575-583). |
| N2 forced replacements | **Partly fixed** | 697-712: a replacement now needs 2 invalid rejections, and there is a cap of 3 spends per input (`MAX_SPENDS_PER_INPUT`, 138). The counter `INVALID_REJECTIONS` is kept in memory only and counts every rejection, not consecutive ones. A good answer in between does not reset it, and a restart sets it back to 0 (which only makes it stricter). Acceptable. |
| N3 hash mismatch | **Partly fixed** | 597-602: the relayed hash is now a candidate, and the planned hex is filed under it, so the record no longer falls back to "not saved". It still does not stop for review as I recommended. See F4. |
| N4 test hooks | **Partly fixed** | `CairnportTestHooks.java` 47 now requires the daemon to report TESTNET (STAGENET is refused), and a MAINNET report turns hooks off for good (37). Still open: hooks are not compiled out, the daemon's network type is self-reported, and the grep in `check_test_hooks.sh` 11 still matches only a literal first argument. |
| N5 safety knobs on mainnet | **Open** | `CairnportTradeSafety.java` 75-81: `minConfirmations`=0 with `securityMultiple`=0 gives 0 required confirmations (735-737); `maxPayoutFee` unbounded. `CairnportFeePolicy.java` 44-47: `requireDepositFeeApproval=false`, unbounded `maxDepositFee`/`Pct`. Recovery 323-325: `maxRecoveryFee`/`Pct` unbounded. Only `recoveryFinalDepth`/`recoveryConfirmations` are now raise-only (314, 318). Nothing is network-gated; only `Config.java` 831 blocks mainnet. |
| I1 extra / payment id | **Fixed** | `recover_trapped.py` 443-446 and `extra_ok` 374-404 (each field at most once, 386-388). The s18 tamper was fixed (`raw_save` in tamper-since.diff), and `p4_s18_tamper_f cd-extra` now PASSes. |
| I2 digest does not authenticate the server | **Open (accepted)**, see F1/F2 | |
| I3 TRAPPED wallet update, hex purge, file mode | **Partly fixed** | 392-394: hexes are cleared and `walletUpdate` runs (fixReserved + save, retried). Hexes are also cleared at FINAL (483). The file mode is still not set (192, default umask). The default password `"password"` is still in place (`recover_trapped.py` 294). |
| I4 evidence | **Partly fixed** | s19 lost, restart, delayed and durable, plus s16 TRAPPED recovery, now PASS (rerun -fee0033c). targeted-results.txt has **no rows** for `tool_identity_check.py` (user or root mode) or for `check_test_hooks.sh` on the final build. `s17-depth-fail` FAILs in -fee0033b and was not rerun. |

## Focus questions

**1. Local RPC identity.** No byte reaches the port before `check_listener` passes. The start loop (227-237) only polls the child, its own log and /proc. Then comes `check_server` (245), an unauthenticated get_version that must get a 401 back, then an authenticated get_version, then `check_server` again, `poll()` again in `call` (270), and only then `open_wallet` (248). `close()` (278) sends to the port only if `identity` was set and the child is alive. Against a listener of **another uid**, this holds:
- wallet-rpc binds with `reuse_address` and without SO_REUSEPORT (abstract_tcp_server2.inl 1346).
- The log line comes after `init` (wallet_rpc_server.cpp 5032-5037).
- There must be exactly one listener, and it must belong to our uid (180-185).

**Ownership by the spawned process**, as the owner asked, is shown directly only when `/proc/<pid>/fd` can be read, which means root (186-190). As a normal user wallet-rpc is non-dumpable, and the tool falls back to an inference (191). That inference has a gap, F1.

**2. Describe vs sign.** I traced `sign_multisig_tx` (wallet2.cpp 8542-8720). The builder rebuilds the transaction from `construction_data`, and `sanity_check_pending_tx(ptx,false,true,none,false)` (8622) checks it.

The fields the tool relies on match what is signed:
- **Sources.** The real member's onetime key must equal our transfer's key (pending_tx_validation.cpp 566). The amount commitment is re-derived (539). Key images map to `selected_transfers`, which must be unspent and not frozen (509, 553-558). The ring's global offsets must equal the sources' (601). `describe` shows that same real member's ctkey (wallet_rpc_server.cpp 1586), so comparing `[:64]` (450) is correct.
- **Subaddress indices** only steer key derivation; a wrong index makes signing fail.
- **Tx keys** must re-derive from the entropy and sources (builder 388). The tx pubkey and the additional pubkeys in the signed extra are recomputed (230).
- **Nonce.** Only the first nonce is used, re-encrypted. With duplicates refused, `describe` and the signed transaction agree.
- **Unparsable extra** (for example padding over 255 bytes) is kept raw (226), but `sort_tx_extra` and the sanity check (343) then refuse to sign.

Remaining differences, none affecting value: (a) the 0x01/0x04 pubkey bytes shown in `extra` are recomputed when signing; (b) zero-amount outputs appear only as `dummy_outputs` (1650), unchecked; (c) decoys are proposer-chosen and unchecked locally (a wrong one makes the tx invalid; privacy only); (d) `ring_size` is unchecked. See F3.

**3. Hook gating.** No flag enables hooks with a mainnet daemon. `enabled()` needs network ∈ {VEY_TESTNET} and a daemon that reported TESTNET, and a MAINNET report latches them off. `Config` refuses everything except VEY_TESTNET. No `cairnport.test.*` read happens outside the gate. I re-grepped for `getProperty`/`getBoolean`/`getLong`/`getInteger`/`getenv`. Other `cairnport.*` knobs: see N5 (still open, blocks mainnet).

**4. Durability and secrets.**
- **Durability is sound.** Records are fsynced, renamed atomically, and the directory is fsynced. Hexes live inside the v2 record, so a record and its hex cannot disagree. Nothing is broadcast unless the save succeeded. An unreadable file keeps inputs reserved (260-267). The rollback snapshot includes the hexes.
- **Signed hex.** It pays our own wallet, is public once broadcast, holds no keys, is never logged, and `statusJson` shows only a boolean (295). A leak costs privacy, not funds. Hygiene: F5.

## New findings

| ID | Sev | Location | Scenario | Fix |
|---|---|---|---|---|
| F1 | low | `recover_trapped.py` 157-191; abstract_tcp_server2.inl 1547-1551; wallet_rpc_server.cpp 5047-5052 | As a normal user the check proves only "child alive + logged *Starting* once + one listener of our uid". The child can stay alive without its listener: epee re-binds after an unrequested stop without logging again, and the save phase after `Stopped wallet RPC server` has no listener. In that window a **same-uid** process can hold the only listener and pass. Another uid is still refused. | Prove the server holds the per-run login, on the keep-alive connection that then carries `open_wallet`: k≥4 probes, correct and wrong digests in random order, require exactly 200/401. Or use `--rpc-ssl` with a per-run key (deleted after start) and pin its fingerprint. |
| F2 | info | 245-248, 274-283 | `check_server` and `open_wallet` use different connections; `close()` sends `store`/`close_wallet` after only `poll()` (no secrets; random 24-char login). | F1's same-connection proof closes it. |
| F3 | info | 420-453 | Policy does not bound `dummy_outputs` or `ring_size`. A proposer can add zero-amount outputs, which costs fee (capped by `--max-fee`) and privacy. | Require `dummy_outputs <= 1` and `ring_size == 16`. |
| F4 | info | CairnportDepositRecovery 597-602, 438-446 | On a hash mismatch, the planned transaction's hex is filed under the relayed hash. A rebroadcast then sends the planned transaction while logs and notes name the other hash, and invalid rejections are counted under the wrong hash. There is no fund risk, because both are candidates of the same key image. | Keep the hex only under `planned`, and treat a mismatch as a halt state for operator review. |
| F5 | low | 189-192, 232 | The state file and `.tmp` use the default umask. A failed save leaves a `.tmp` that may hold hexes. TRAPPED writes the hexes once more before purging them (387-393). The tool still falls back to `"password"`, and `--password-file` permissions are not checked. | Create the tmp file 0600 (`Files.newOutputStream` with POSIX attributes) and delete `.tmp` on failure. Purge the hexes in the same save that sets TRAPPED. In the tool, require a password file or env var and refuse a group/world-readable file. |
| F6 | info | targeted-results.txt | No results are recorded for the identity check or the hook check on the final build. | Run `tool_identity_check.py` as a normal user and as root, run `check_test_hooks.sh`, and record the results. |

## Verdict

**Continued isolated-testnet piloting: yes.** Recovery cannot double-pay; N1 is fixed; everything value-relevant that `describe_transfer` shows is what gets signed (tamper and live runs agree); hooks cannot run against a mainnet daemon.

Before closing M3, record F6 and implement F1: ownership by the spawned process is shown today only when run as root.

**Mainnet stays on hold** until:
- N4: hooks are compiled out and the guard grep is widened;
- N5: safety knobs get floors and ceilings on mainnet;
- F5: file modes and the default password are fixed.
