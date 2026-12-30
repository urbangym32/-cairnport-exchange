# Arbitrator server: one-command setup

`cairnport-box.sh` runs, on the shared arbitrator server, the three arbitrators and the launch admin nodes as
headless services (the release `daemon.jar`, signature and hash checked). No desktop or VNC needed.

Run as root on the arbitrator server, from a folder holding this directory's files:

    ./cairnport-box.sh install          # release daemon (minisign + sha256 checked), API client, admin certificates
    ./cairnport-box.sh arbitrators      # arbitrators 1-3 as services; asks each account password once; registers them
    ./cairnport-box.sh admin envy       # admin key arbitrator-admin-1: activate, add the 3 arbitrators
    ./cairnport-box.sh admin pavilion   # admin key arbitrator-admin-2: activate, co-sign the 3 additions
    ./cairnport-box.sh admin victus     # pricing admin: activate, fixed price 5 USD on VEY/BTC and VEY/XMR
    ./cairnport-box.sh status
    ./cairnport-box.sh stop-admins      # when the launch actions are done
    ./cairnport-box.sh market           # public market-data API node (onion) for the website's live page

The admin keys stay in Electrum on the named PCs. For every action the script prints the exact
`signmessage(...)` line for that PC's Electrum console and waits for the pasted signature; nothing else
leaves the PC. Each arbitrator keeps its existing app folder, so its identity stays the one pinned in the
release; the script refuses to register an identity that is not pinned and never creates a new arbitrator account.

Then install the Tor watchdog (`../tor-watchdog`). The services register their onions with Tor once, when they
start, so after any restart of `tor@default` they are unreachable until they are restarted too; the watchdog does
that, and restarts Tor itself when it stops working.

Secrets the script makes or is given (API passwords, the arbitrators' account passwords, the admin nodes'
account passwords) are kept in `/etc/cairnport/nodes/<node>/`, readable by root only, so the services can
restart unattended. `mainnet-certs/` holds the public admin certificates and root approvals (already signed).
