"""Scenario 9: mainnet trading and real deposits stay disabled. Start the Phase 4 daemon with each
non-testnet network and check it refuses to start (Config throws before any wallet or P2P setup)."""
import hv

CASE = "s9-mainnet-refused"


def main():
    for net in ("XMR_MAINNET", "XMR_STAGENET", "XMR_LOCAL"):
        out = hv.hexec(f"rm -rf /tmp/cp-{net} && timeout 60 java -cp /opt/haveno/daemon.jar haveno.daemon.app.HavenoDaemonMain "
                       f"--baseCurrencyNetwork={net} --appDataDir=/tmp/cp-{net} --appName=cp-{net} --nodePort=7777 --apiPort=10099 "
                       f"--apiPassword=x --useLocalhostForP2P=true 2>&1 | grep -iE 'disabled|ConfigException|Exception' | head -3; "
                       f"ls /tmp/cp-{net}/xmr_{net.lower()} 2>/dev/null | head -3; echo rc=${{PIPESTATUS[0]}}")
        refused = "mainnet trading and real deposits are disabled" in out
        hv.log(CASE, f"daemon refuses --baseCurrencyNetwork={net}", refused, out.strip()[-400:])


if __name__ == "__main__":
    main()
