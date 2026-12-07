# Review-only pass on the fixes for 8972622 (agency-agents)

Two reviewers, read-only (no code written, nothing run, no network), using the agent definitions from
`msitarzewski/agency-agents` commit `8ae6164`: `engineering/engineering-code-reviewer.md` (Code Reviewer) and
`security/security-appsec-engineer.md` (AppSec Engineer). They reviewed Haveno 0032 (`d8db85e`) and the first
version of the tool fix. Both judged the four original findings fixed, with the gaps below.

| Reviewer finding | Severity | Status |
| --- | --- | --- |
| Code A / AppSec M3: port taken by another local process before wallet-rpc binds; the wallet password goes to it (urllib sends the body before the digest challenge). Work directory not checked to be private | should fix / medium | **Fixed in the tool**: refuses a work directory not owned by this user with mode 0700; before sending the password checks that its own wallet-rpc is still running, that the listener on the port belongs to this uid (`/proc/net/tcp`), and that an unauthenticated request gets 401. After the reviews the digest client was rewritten to answer the challenge on the same connection (epee keeps the nonce per connection); the body with the wallet password is only sent after the 401 probe |
| Code B / AppSec L1, L2: `--max-fee` / `--min-amount` not sanity-checked; deposit only checked for presence | should fix / low | **Fixed in the tool**: fee ceiling above 0 and at most 0.05 VEY; minimum above 0 and not below the late deposit's amount in this escrow minus the fee ceiling; the late deposit must be an incoming transfer of this escrow, have 10+ confirmations, and equal the escrow's unlocked balance |
| AppSec M2: policy fails open when fields are missing | medium | **Fixed in the tool**: `recipients`, `fee`, `unlock_time`, `change_amount` required; zero or negative destination amounts refused. Not verified: that wallet2's `sign_multisig` rebuilds and checks the transaction prefix against the description (upstream behaviour, not changed here) |
| Code C / AppSec L3: wallet-rpc left running if `open_wallet`/`refresh` fails; config file left if startup fails | should fix / low | **Fixed in the tool**: startup and open are wrapped; wallet-rpc is closed and the config file deleted on any failure |
| Code D: the s17 "released only at depth" check reads the depth after RELEASED is seen | should fix | **Changed in the test**: checks the depth on each block until RELEASED, and that no RELEASED appears while the spend is below the required depth |
| AppSec M1: if `relayTx` throws although the daemon took the tx, recovery may spend again with a new hash; if the first one is mined, recovery waits in SWEEP_SENT (no loss, inputs stay reserved) | medium | **Open** (Haveno change; not in 0032). Proposed: keep every attempted hash per input and adopt the wallet's own spend; wait before re-spending after a relay error |
| Code nit: a relayed hash different from the recorded one is saved only with the next save | nit | **Open** (same change as M1) |
| Code nit: release-time demotion calls `fixReservedOutputs` without `saveWallet` | nit | **Open** (the next step saves; harmless) |
| AppSec L4 / Code nit: test hooks in production code, gated only by system properties | low | **Open**, already listed: must be removed or disabled before any mainnet build |
| AppSec info: default wallet password "password"; record file's directory not fsynced after rename | info | Open, noted |

The reviewers' full reports follow.

## Code Reviewer (engineering-code-reviewer.md), on Haveno 0032 and the first tool fix

No blockers. The two Java changes are minimal and consistent with the existing state machine; recording the spend before
broadcast reuses the existing "gone and input unspent, spend again" path, which handles a relay that never happened. The
tool's policy is one function, checked before signing, with clear tests.

Original findings: 1 fixed (watch block demotes SWEEP_CONFIRMED when minDepth < need; release step re-reads depth with
`spendDepth` under the wallet lock; -1 for unconfirmed or empty). 2 fixed with a caveat (B). 3 fixed (`dry.getHash()`
saved as SWEEP_SENT before `relayTx`). 4 fixed against unauthenticated use (random login, 0600 O_EXCL config, deleted,
digest auth); A is a separate local risk.

- A (should fix): `free_port()` then bind is racy; another local process can take the port, wallet-rpc exits, the tool
  does not check `proc.poll()`, and `open_wallet` sends the wallet password to the other process (urllib sends the body
  before any digest challenge). Fix: check the process is alive and owns the socket; require a 401 first, or use a Unix socket.
- B (should fix): `--min-amount` 0 or negative and a huge `--max-fee` accepted; `--min-amount` not tied to the late
  deposit; the deposit check only confirms some tx with that hash is on chain. Fix: reject <= 0, cap the fee, read the
  deposit's incoming amount in the escrow wallet and require `--min-amount` close to it.
- C (should fix): if `open_wallet` or `refresh` raises in the constructor, `close()` never runs; wallet-rpc keeps running
  with the escrow copy open. Fix: catch after `Popen`, close, re-raise.
- D (should fix): s17 `part_depth` reads the depth after first seeing RELEASED; depth only grows, so the check would pass
  for an earlier shallow release. Fix: assert on the depth at release time; confirm no RELEASED while below depth.
- Nits: a relayed hash that differs from the planned one and a crash before the second save leaves a never-existing hash
  (safe but stuck in SWEEP_SENT); release-time demotion calls `fixReservedOutputs()` without `saveWallet()`; test hooks in
  production code (the "sweep" hold sleeps holding the wallet lock); the config file stays if `Popen` itself raises.
- Tests: the mocked test covers each policy condition; add zero/negative limits once B is fixed; restore `sys.argv`.
  s17 slow and fail variants reach the two different checks; `part_halt` matches finding 3; tool_auth_check covers 401,
  wrong password, command line, config deleted, not A.
- Next: fix A and C, then B, strengthen D; rerun s17 and the full suite before any mainnet step.

## AppSec Engineer (security-appsec-engineer.md), on Haveno 0032 and the first tool fix

Original findings: 1 fixed (a reorg between the last depth check and `fixReservedOutputs` is caught by the RELEASED
watch). 2 fixed with gaps (M2, L1, L2); `describe_transfer` and `sign_multisig` get the same in-memory string, so no
substitution between check and signature. 3 fixed for the crash case (fsync and atomic rename before relay); M1 remains.
4 fixed assuming a private work directory (M3); login handling otherwise sound.

- M1 (medium): `relayTx` throws although the daemon accepted the tx; next step does not see it yet and the input is
  unspent, so a new sweep with a new hash is built. If the first propagates and is mined, the recorded hash never
  confirms and recovery waits in SWEEP_SENT forever (no loss; other inputs stay reserved). Fix: keep every attempted hash
  per input, adopt the wallet's own outgoing tx for that key image, grace period before re-spending; a relayed hash that
  differs from the recorded one should stop for manual review.
- M2 (medium): `unlock_time` and `change_amount` default to 0 if absent (fails open). Require them and `fee`; reject
  non-positive recipient amounts. Safety also relies on wallet2 `sign_multisig_tx` checking the rebuilt prefix against the
  construction data; confirm that check exists in this fork.
- M3 (medium): the client never checks the server requires authentication. An existing work directory writable by others
  allows swapping the config (e.g. `disable-rpc-login=1`); the `free_port()` race lets a squatter receive `open_wallet`
  with the password. Fix: require the work directory owned by this user, 0700; confirm a 401 unauthenticated; confirm
  `proc.poll()` is None and the port's owner is this process.
- L1 (low): limits without sanity bounds. L2 (low): the late deposit is checked only for presence, not depth or that it
  pays this escrow. L3 (low): wallet-rpc left running on startup failures or Ctrl-C. L4 (low): test hooks
  (`haltAfterRelay`, `recoveryRescanFailures`, `recoverySpendTo`, holds) in the production path; `recoverySpendTo` sends
  recovered funds to an arbitrary address; compile out or hard-disable off testnet before any mainnet build.
- Info: password falls back to "password"; the record file's directory is not fsynced after the rename.
- Test gaps: the mocked test cannot prove the description is bound to the signed tx or that real output has the fields;
  no test for a record saved but never broadcast, a relay that throws, the M1 path, or M3.
- Recommendation: keep mainnet on hold until M1-M3 are fixed and tested and L4 is fixed; L1-L3 are hardening.
