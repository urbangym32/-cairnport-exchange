# Cairnport self-audit kit (free tools)

Runs the free checks from the audit plan on your own machine before paying an outside auditor.
Everything here is free and open source; nothing here touches mainnet or real funds.

## On Windows: one-time setup

Most tools are Linux tools, so they run in WSL2 (free, built into Windows 10/11).

1. Open **PowerShell as Administrator** and run:

       wsl --install -d Ubuntu-24.04

   Restart if asked, then open "Ubuntu 24.04" from the Start menu and create a user.
2. In the Ubuntu window:

       git clone https://github.com/urbangym32/-cairnport-exchange.git ~/cairnport
       cd ~/cairnport
       bash audit/setup-wsl.sh
       source ~/.bashrc

   (The repository is private: sign in with your GitHub account or a personal access token when git asks.)

## Run the static checks (about 20-40 minutes, needs ~6 GB disk)

In the Ubuntu window:

    cd ~/cairnport
    bash audit/prepare-sources.sh ~/cairnport-audit-src security-hardening
    bash audit/run-static.sh ~/cairnport-audit-src

The last word of the first command is the branch to check (leave it out to check this
branch's own patches). `prepare-sources.sh` downloads each upstream project at the pinned commit and applies our patches,
so the scan covers exactly what we ship. `run-static.sh` prints one line per check and writes
`audit/results/<time>/SUMMARY.md` plus the raw tool output.

| Check | Tool | PASS when | Plan area |
| --- | --- | --- | --- |
| Secrets in git history | gitleaks | 0 findings | all |
| Known-vulnerable dependencies (each tree) | osv-scanner | 0 High/Critical (CVSS 7+) | all |
| Rust advisories (swaps, Portwallet) | cargo-audit | 0 vulnerabilities | 5, 6 |
| Code patterns in every file our patches change | semgrep (p/default, p/secrets) | 0 ERROR; WARNINGs triaged | 1-6 |
| Installer workflow | zizmor | 0 High | 6 |
| Tor bundle signature check | repo test | script passes | 6, 7 |

FAIL means fix it, or write down why it is a false positive (the auditor will ask).

## Portwallet on Windows: Tor leak and process checks (about 35 minutes)

Install Portwallet from the workflow's Windows installer, then in **PowerShell as Administrator**:

    cd \\wsl$\Ubuntu-24.04\home\<you>\cairnport
    powershell -ExecutionPolicy Bypass -File audit\windows\portwallet-checks.ps1 `
        -Installer C:\Users\<you>\Downloads\Portwallet_<ver>_x64-setup.exe `
        -SumsFile C:\Users\<you>\Downloads\SHA256SUMS-x86_64-pc-windows-msvc.txt -Minutes 30

Start Portwallet when told and use it normally (testnet) for the whole time, then quit it and press
Enter. Uses only built-in Windows tools.

| Check | PASS when | Plan area |
| --- | --- | --- |
| Installer SHA-256 | matches the workflow's SHA256SUMS file | 6 |
| Installer code signature | valid Authenticode (FAIL expected until the signing certificate exists) | 6 |
| Tor leak (TCP) | Portwallet and wallet-rpc only ever connect to loopback; only tor.exe reaches the internet | 7 |
| DNS leak | Windows DNS client log shows no lookups by Portwallet or wallet-rpc | 7 |
| Loopback-only listening | no Portwallet, wallet-rpc or Tor port open on a network interface | 6, 7 |
| No processes left after quit | everything exits within 15 s | 6 |
| Data folder permissions | no access for Everyone / Users / Authenticated Users | 6 |

## Reproducible builds

Download the installers from two separate workflow runs of the same commit (or build on two
machines), put each set in its own folder, then in Ubuntu:

    bash audit/compare-builds.sh /mnt/c/Users/<you>/Downloads/runA /mnt/c/Users/<you>/Downloads/runB

PASS = all files byte-identical. On FAIL, diffoscope writes an HTML report per differing file.

For the VEY node image there is already `scripts/compare-clean-builds.sh` (needs Docker).

## Servers (once Electrum / seed / API servers exist)

Only against servers you own:

    EXPECTED_PORTS="50002" bash audit/run-server-scan.sh <host> [https://<api-host>]

PASS = only the expected ports are open, nuclei finds 0 critical/high, TLS has no "NOT ok"/"VULNERABLE"
lines, and the API keeps answering under 1,000 slow connections.

## What this kit does not do (still needs people or an auditor)

- Fuzzing (AFL++/libFuzzer for the VEY C++ code, cargo-fuzz for the swap engine, Jazzer for Haveno
  messages): needs fuzz targets written first.
- Formal models (TLA+ for the trade state machine, Tamarin/ProVerif for FROST signing).
- Attack tests on the testnet stack (forged arbitrator ACK, reorgs, double spends): they exist in
  `tests/` and `swap/e2e`, and need the private test chains running.
- macOS checks (LuLu for connections) and Linux packet capture with tcpdump: same pass rules as the
  Windows script.
