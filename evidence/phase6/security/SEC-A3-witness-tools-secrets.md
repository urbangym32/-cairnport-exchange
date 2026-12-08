# SEC-A3: rollback witness, recovery tool, build/deploy, secrets

Independent review, 7 Dec 2026. Read-only. Methods: AppSec Engineer and Secrets & Credential Engineer.

**Scope:**
- `tools/witness/witness.py`, and the Haveno witness client (commits 14, 15, 17, 34 and 35, read at HEAD in `CairnportTradeSafety.java`).
- `tools/recover_trapped.py` and `docs/TRAPPED-RECOVERY.md`.
- `docker/`, `scripts/`, `build/` and `tests/phase5/stack.sh`.
- The git history of the exchange repo (all 22 commits, `vendor/` excluded) and `evidence/`.
- The Haveno patches 0001-0047, checked for secrets written to logs.

**What was run:**
- `tests/test_recover_trapped.py`: 29/29 OK.
- Throwaway probes in the scratchpad (`sec-a3/`): a private witness on 127.0.0.1 with a temporary key, and imports of the tool's own functions.
- No testnet process was touched and no outside host was contacted.

## Summary

| Severity | Count |
| --- | --- |
| Critical | 0 |
| High | 0 |
| Medium | 2 |
| Low | 7 |

No secrets were found in the repository or its history. That covers keys, seeds, mnemonics, wallet or RPC passwords, witness tokens, API tokens, private hostnames and proxy credentials. The details are under "Checked and fine".

---

## Findings

### 1. Medium: anyone who can reach the witness can take it down without credentials, and that stops trading on every node that uses it

**Where:** `tools/witness/witness.py:144-150` (`do_PUT` reads the body before checking authentication) and `:189` (`ThreadingHTTPServer` with no socket timeout and no connection limit).

**Scenario.** I verified this with a probe against a private witness instance.
1. An attacker with no credentials sends `PUT /v1/alice/t` with `Content-Length: -1`.
2. `int()` accepts the negative value, and the check `n > 1_000_000` does not catch it.
3. `self.rfile.read(-1)` then reads until the connection closes.
4. Streaming 100 MB raised the witness's resident memory from 19.5 MB to 123 MB. The attacker can keep going until the witness runs out of memory.
5. Separately, 200 connections that send headers but no body held 200 server threads with no timeout, and more would exhaust threads or file descriptors.

**Why the current checks don't stop it.**
- The MAC is checked in `target()`, which runs only after the body has been read.
- The size cap only works for a positive, honest `Content-Length`.
- The handler has no `timeout`.

**Impact.** Since 0035 the witness is required (node policy), so while it is unavailable:
- `witnessSyncOrRefuse` refuses every create and sign.
- `checkWitnessPolicy` refuses every offer and take.
- `applyRecoveryIfEscrowUnspent` refuses operator recovery.

One witness serves several nodes, so one attacker stops all of their trades. Trades then drift towards their timeouts and disputes. This fails closed, so no funds are lost directly. In production the witness is meant to sit on another party's host and will probably be reachable from outside.

**Suggested fix.**
- Refuse a `Content-Length` that is negative or missing on PUT.
- Check the MAC headers, node and time before reading the body. The body hash can only be checked afterwards, but by then the read is bounded.
- Set `Handler.timeout = 10`.
- Cap the number of concurrent connections, for example with a bounded semaphore in `process_request`.
- In production, put the witness behind a TLS reverse proxy that limits request sizes and rates.

### 2. Medium: the recovery tool runs a wallet-rpc binary that the Haveno user can replace, and the docs tell operators to run the tool as root

**Where:**
- `tools/recover_trapped.py:649-651`: the default `--rpc-bin` is `<Haveno appDataDir>/monero-wallet-rpc`.
- `tools/recover_trapped.py:237-242`: that binary is executed with no hash check.
- `docs/TRAPPED-RECOVERY.md:112` and `:141`: "run the tool as root or a dedicated account to get the process check".
- `XmrWalletService.java:155-162`: Haveno installs `monero-wallet-rpc` into its own `appDataDir`, so the Haveno uid owns and writes it.

**Scenario.**
1. The Haveno daemon's uid is compromised. That is the residual threat already named in SECURITY-REVIEW L3.
2. That uid replaces `<node>/monero-wallet-rpc`.
3. The arbitrator's operator follows the docs and runs `recover_trapped.py sign-submit` as root.
4. The replaced binary now runs as root, so the compromised Haveno uid has become host root.
5. The binary also receives the wallet password in `open_wallet`.
6. Every signing-policy check (`check_policy`) reads its facts from that binary's own `describe_transfer`, `get_balance` and `get_transfer_by_txid`. A malicious binary can report a compliant description and then sign something else. The doc's argument that "the description can be trusted" holds only for the pinned VEY wallet.

**Why the current checks don't stop it.**
- The listener identity checks only prove that the listener is the process the tool spawned. They say nothing about what that process is.
- `build/wallet-bins-SHA256SUMS` pins `monero-wallet-rpc` (`6a5c5eee…`), but the tool never checks against it.

**Suggested fix.**
- Make `--rpc-bin` required, or check its SHA-256 against the pinned hash before running it. Copy the binary into the 0700 workdir first and run the copy, so a check-then-exec race is not possible.
- Refuse a binary, or any directory on its path, that another uid can write. When running as root, that includes the Haveno uid.
- Change the doc advice to "a dedicated account", not root.

### 3. Low: replay protection is lost whenever the witness restarts

**Where:** `tools/witness/witness.py:35` and `:122-131`. `NONCES` is kept only in memory.

**Scenario.** Verified with a probe:
1. A signed `PUT /v1/alice/t1` was accepted.
2. Repeating it straight away was refused with 401.
3. After the witness was restarted, the same request was accepted again (200). A captured GET also replayed with 200.

Anyone who captures traffic can replay any request for up to 5 minutes after a witness restart, and the transport is plain HTTP (finding 4). The module docstring says "a repeated nonce is refused".

**Why the impact is small.**
- A PUT is compare-and-set, so a replayed PUT changes the stored state only if the stored seq still equals that PUT's base. In that case it is the node's own authentic write, delivered late, and the node's `witnessOffered` list recognises it.
- The client binds each response to its own fresh nonce, so a replayed response is useless.

The finding is that the stated guarantee is wrong, not that the counter can be broken.

**Suggested fix.** Do either of these:
- Persist the replay cache. Writing it under `--dir` with fsync is enough.
- On startup, refuse every request whose time is earlier than the start time plus `WINDOW`.

Also correct the docstring.

### 4. Low: witness traffic is plain HTTP and its records are world-readable

**Where:**
- `tools/witness/witness.py:73-81`: records are written with the default umask. The probe produced files at 0644 and directories at 0755.
- `docker/compose.testnet.yml`, the witness service: `--bind 0.0.0.0` over HTTP.
- `CairnportTradeSafety.java:95` and `:569`: the client accepts any URL scheme for `cairnport.witnessUrl`.

**Scenario.**
- Every PUT carries `PayoutRecord` entries: allocation, kind, role, txHash, time and note. The trade id is in the path.
- A passive observer on the path between node and witness can therefore link trade ids to payout transaction hashes and timing.
- Other local users on the witness host can read the same data from disk.
- Integrity is not affected, because the MACs protect it. This is a confidentiality and metadata leak only.

**Suggested fix.**
- Require `https://` when the network is not `VEY_TESTNET`. CairnportSettings already has a "tighten off the testnet" pattern for this.
- Create the data directories 0700 and the files 0600 (`os.open(..., 0o600)`).
- Document a TLS front end for the witness.

### 5. Low: the recovery tool's directory and password-file checks follow symlinks, run only once, and leave copies behind

**Where:**
- `tools/recover_trapped.py:128-133`: `private_workdir` uses `os.stat`, which follows symlinks, and the parent directories are not checked.
- `:309-315`: `password` checks the mode with `os.stat`, then calls `open` separately. It follows symlinks and does not check the owner.
- `:330` and `:364`: `--out` is opened with `open(a.out, "w")`, with the default umask and following symlinks.
- `:220-225`: the copied escrow wallet and its `.keys` file are never removed.

**What I verified with probes:**
- A `--workdir` that is a symlink to a 0700 directory is accepted.
- A `--password-file` that is a symlink to a 0600 file is accepted.

**Scenario.** The operator puts `--workdir` under a parent directory that is shared and not sticky. Another user can then swap the path to a directory they control after the single check. After that:
- The wallet copy, the wallet-rpc log and the `--out` files land in the other user's directory.
- `shutil.copy2` keeps the source file's mode, so the copy is readable there if Haveno's wallet file was 0644.

Separately, every successful recovery leaves a copy of the escrow wallet and its `.keys` file (encrypted with the wallet password) in the workdir permanently.

**Mitigations already in place.** `fs.protected_symlinks` and the sticky bit on `/tmp` block the usual case. That is why this is low.

**Suggested fix.**
- Check the directory with `lstat`, then open it once with `O_DIRECTORY|O_NOFOLLOW` and create every file relative to that descriptor (`dir_fd=`).
- Also check that the parent directories cannot be written by others.
- Open the password file with `O_NOFOLLOW`, then run `fstat` on the open descriptor and check both mode and owner.
- Write `--out` files with `O_CREAT|O_EXCL`, mode 0600.
- Offer a `--cleanup` option, or document how to delete the wallet copy after the recovery has been submitted.

### 6. Low: the recovery doc describes the password handling wrongly, in the less safe direction

**Where:**
- `docs/TRAPPED-RECOVERY.md:144-145`, under Limits: "The default wallet password fallback ("password", Haveno's default) is still accepted; `--password-file` permissions are not checked."
- `:99-100`: "`CAIRNPORT_WALLET_PASSWORD` (Haveno's default when the account has no password)".

**What the code actually does** (`recover_trapped.py:309-319`, 0035): it refuses when there is no password and refuses a password file that group or others can read. `docs/TESTNET.md` describes this correctly.

**Scenario.** An operator who reads the Limits section believes the tool falls back to "password", or that a loose password file is fine. They then script around it, for example by exporting the variable globally. This is not exploitable by itself, but it is a security doc that contradicts the control.

**Suggested fix.** Update both passages to match 0035.

### 7. Low: the test Haveno API listens on the whole network with a fixed password, and the stack enables the public dev privilege key

**Where:**
- `docker/haveno-stack.sh:13` and `:17`: `--apiPassword=apitest --apiBindAddress=0.0.0.0 --passwordRequired=false --useDevPrivilegeKeys=true`.
- `tests/phase5/stack.sh:33` and `:37`: the same options, but bound to 127.0.0.1.
- `tests/phase4/hv.py:31`: `DEV_PRIV_KEY`, Haveno's published dev private key. It is public upstream, so this is not a leak.

**Scenario.**
- On the isolated Docker network, any container can drive the arbitrator, alice and bob gRPC APIs with a constant password that also appears on every command line. That includes the witness container, the wallet containers and `tester`.
- Through the API it can withdraw funds, accept trades and resolve disputes.
- With `--useDevPrivilegeKeys`, anyone can register arbitrators and sign filters or alerts using the public key.
- A compromise of the witness container (finding 9: it starts as root) therefore becomes control of all three trading nodes.
- This is acceptable for a disposable testnet, but nothing in these scripts stops it from being copied to a real deployment.

**Suggested fix.**
- Generate a random API password per node into `.secrets`, and pass it as a file or environment variable rather than on the command line.
- Bind the API to 127.0.0.1 in the container.
- Add a startup refusal of `--useDevPrivilegeKeys` and `apitest` for any network other than `VEY_TESTNET`. Check whether upstream already does this.

### 8. Low: the Haveno image does not check its jars against the pinned checksums

**Where:**
- `docker/Dockerfile.haveno:19` copies `daemon.jar`, `seednode.jar` and `HAVENO-SHA256SUMS`, but never runs `sha256sum -c`.
- `docs/TESTNET.md:112` calls the check "optional".
- The base image is the mutable local tag `cairnport/veylorah-core:haveno-patched-732625c-p3`, not a digest.

**Scenario.** A stale or tampered jar in `build/haveno/` is built into the image without anyone noticing. Every other image in the repo checks its inputs: `CORE-SOURCE-SHA256SUMS`, the pinned list hash in `build-image.sh`, and wallet-rpc against its archive.

**Suggested fix.**
- Add `RUN cd /opt/haveno && sha256sum -c --strict HAVENO-SHA256SUMS`.
- Pin `BASE` by image ID or digest, as recorded in `build/image-SHA256SUMS`.

### 9. Low: the witness container runs with default privileges

**Where:** `docker/compose.testnet.yml:108-118`, the witness service: `user: "0"`, and no `cap_drop` or `no-new-privileges`. Compare the haveno service at `:97-100`.

**Scenario.**
- The process does drop to uid 10001 through `setpriv`.
- But the container keeps Docker's default capabilities, and `sh -c` runs as root first.
- A bug in `witness.py` or the Python interpreter is then one step from root inside the container. That container holds `node-tokens.json`, which is every node's MAC key (anyone with it can act as any node towards the witness, and as the witness towards any node), and it can reach every node's API (finding 7).

**Suggested fix.**
- Add `cap_drop: [ALL]` with `cap_add: [CHOWN, SETUID, SETGID]` only, or create the volume owned by 10001 and drop `user: "0"`.
- Add `security_opt: ["no-new-privileges:true"]`, and `read_only: true` with a tmpfs.

---

## Not verified (no finding made)

- **Docker secrets permissions.** Compose (not swarm) mounts file secrets with the host file's owner and mode. The compose comment asks for `node-tokens.json` at 0600. A 0600 file owned by root would not be readable by uid 10001 in the witness or haveno container, so in practice the operator may have made it world-readable on the host. I did not run Docker, and `.secrets/witness/` does not exist on this machine.
- **Wallet-rpc logging.** I did not check whether wallet-rpc at its default log level writes `open_wallet` parameters to `wallet-rpc-<port>.log` in the workdir. The tool does not set `--log-level`.

## Checked and fine

### Witness server
- **MAC construction.** HMAC-SHA256 over method, path, time, nonce and body hash, compared in constant time (`hmac.compare_digest`). Requests and responses use separate labels (`req`/`resp`), so a request MAC cannot be passed off as a response.
- **Per-node keys.** A key only works for its own `/v1/<node>/…`. Path names are restricted to `[A-Za-z0-9._-]`, so path traversal is not possible: `..` as a trade id gives `...json`.
- **Nonce cache.** Only requests with a valid MAC can add entries.
- **Compare-and-set.** Writes are under one lock, with temp file, fsync and `os.replace`, then an fsync of the directory.
- **Append-only payout records.** Enforced.
- **Error replies.** Error text is returned only to authenticated callers. Replies before authentication carry no MAC, and the client rejects them.

### Witness client (Haveno 0014/0015/0017/0034/0035)
- **Token handling.** The token is read from a per-node file (`%n`) and never appears on the command line. A different key is required for each node.
- **Response checks.** Each response is bound to the request's fresh 16-byte `SecureRandom` nonce. An unauthenticated or forged response counts as "unreachable", which fails closed.
- **Witness URL and key pinned per trade** (`witnessPin`).
- **Witness that lies or is reset.**
  - A witness that returns 404 or seq 0 for a trade it already protected is treated as a mismatch, so recovery is required.
  - A state with a lower seq is never accepted.
  - The digest includes a random save id, so another copy of the same snapshot cannot match.
  - The witness's payout records must all be held locally.
- **Witness down.** Signing, payout records, offers and takes, and operator recovery all refuse. `save()` is best effort only for states that sign nothing.
- **Configuration removed after use.** If a restart drops `-Dcairnport.witnessUrl` after the witness has been used (`witnessedBefore`), signing is refused.
- **Test hooks.** `allowNoWitness` works only on `VEY_TESTNET` with a TESTNET daemon.
- **Error messages.** They contain the token file path, never the token.
- **Diagnosis note.** A node whose clock is more than 5 minutes off gets an unauthenticated 401, which it reports as "not the witness holding this node's key". That is fail-closed, but the message points away from the real cause.

### Recovery tool
- **Signing policy (`check_policy`).**
  - Exactly one transaction.
  - Ring size and dummy outputs as expected.
  - Every destination is `--expect-to`, with a positive amount.
  - No unlock time and no change.
  - Fee at most `--max-fee`, with a hard cap of 0.05 VEY.
  - `--min-amount` is at least deposit − fee.
  - Deposit = unlocked balance = amount + fee.
  - No payment id. `tx_extra` is checked field by field, and a repeated field is refused.
  - Inputs are checked against the deposit's output keys taken from the daemon.
  - 10+ confirmations.
  - The FCMP++ final step checks destinations, change, fee and extra again.
  - 29/29 unit tests pass.
- **Wallet-rpc login and identity.**
  - A random digest login is generated per run and kept in an O_EXCL 0600 config file that is deleted once wallet-rpc has started. It never appears on the command line.
  - The tool waits for wallet-rpc's "started" log line, then checks the listener table, the uid, and the inode where it can read it.
  - It checks the server answers 401 without the login before sending the password.
  - It checks the process is alive before every call.
  - Proxies are disabled for local and daemon HTTP.
- **Residual race, accepted.** If the spawned wallet-rpc dies between `poll()` and a request, a listener from another uid could catch that request. HTTP digest does not authenticate the server. Another uid cannot kill the child, so this is accepted.
- **Passwords.** There is no default. A password file that group or others can read is refused. Nothing prints the password.

### Build and deploy
- Base images are pinned by digest, and apt by snapshot. The proxy CA is passed as a BuildKit secret and removed from the layers.
- The core source checksum list is pinned by hash, and unlisted files are refused.
- Wallet-bins archives are deterministic and hashed. monero-java is pinned to a commit and checked against a recorded jar hash.
- The compose network is `internal: true`, with no published ports. `tests/phase5/stack.sh` binds only to 127.0.0.1.
- Witness tokens are 32 bytes from `secrets`, written O_EXCL 0600 into a 0700 directory.
- `https_proxy` is passed as a build argument that the Dockerfiles never declare, so it is kept out of image history. The build logs in `evidence/` contain no proxy URL or credentials.

### Secrets and hygiene
I scanned all of `git log -p --all` (excluding `vendor/`), `evidence/` and the current tree. I looked for:
- private keys and PEM blocks;
- cloud, GitHub and Slack tokens;
- 25-word mnemonics and seed, spend-key or view-key values;
- `rpc-login` values, bearer tokens and `apiPassword` values;
- credentials embedded in URLs;
- private hostnames and RFC 1918 addresses outside the documented 172.31.250.0/24 and 127.0.0.1.

What I found:
- **No real secrets.**
- `.secrets/` is git-ignored and was never committed.
- Test passwords are throwaway testnet values (`apitest`, `secret-for-test`, PW1/PW2 in `tests/phase6/account_checks.py`). The seed in that test is only counted (25 words) and never printed.
- `DEV_PRIV_KEY` (`tests/phase4/hv.py:31`) is upstream Haveno's public dev key.
- Commit authors use GitHub noreply addresses.
- Commit trailers contain claude.ai session links. These are not credentials, but they are private links that need no publishing.

In the Haveno patches 0001-0047, no log line, event or exception message prints a password, seed, witness token, multisig hex, RPC credential or xmrNode password.
