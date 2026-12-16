#!/usr/bin/env bash
# Install the free audit tools inside WSL2 Ubuntu 24.04 (or any Ubuntu/Debian machine).
# Safe to re-run. Tools go to ~/.local/bin, ~/go/bin and ~/.cargo/bin.
#
#   bash audit/setup-wsl.sh
set -euo pipefail
sudo apt-get update
sudo apt-get install -y --no-install-recommends \
  git curl ca-certificates jq patch build-essential pkg-config libssl-dev \
  python3 python3-venv pipx golang-go \
  diffoscope nmap testssl.sh slowhttptest lynis tcpdump tshark
pipx ensurepath
pipx install --force semgrep
pipx install --force zizmor
# Go tools (GOTOOLCHAIN=auto lets the distro Go fetch the newer Go these tools need)
export GOTOOLCHAIN=auto
go install github.com/zricethezav/gitleaks/v8@latest
go install github.com/google/osv-scanner/v2/cmd/osv-scanner@latest
go install github.com/projectdiscovery/nuclei/v3/cmd/nuclei@latest
# Rust toolchain + RustSec
if ! command -v cargo >/dev/null; then curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh -s -- -y; fi
. "$HOME/.cargo/env"
cargo install --locked cargo-audit
grep -q 'go/bin' ~/.bashrc || echo 'export PATH="$HOME/go/bin:$HOME/.local/bin:$HOME/.cargo/bin:$PATH"' >> ~/.bashrc
export PATH="$HOME/go/bin:$HOME/.local/bin:$HOME/.cargo/bin:$PATH"
echo; echo "Installed:"
for t in gitleaks osv-scanner nuclei semgrep zizmor cargo-audit diffoscope nmap testssl slowhttptest lynis jq; do
  printf '  %-13s %s\n' "$t" "$(command -v "$t" || echo MISSING)"
done
echo "Open a new terminal (or run: source ~/.bashrc) so PATH includes the new tools."
