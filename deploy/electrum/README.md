# Cairnport Bitcoin (Electrum) server

Portwallet asks a Bitcoin "Electrum" server about its own addresses and sends its Bitcoin
transactions through it. Out of the box it uses public servers run by other people, who can see
which addresses a wallet asks about (over Tor they do not see the user's IP address, but they can
still link the addresses of one wallet). Cairnport's own servers are added to that list, in
front of the public servers; they do not replace them. A swap needs Electrum servers of at least
two independent operators (or the user's own node): servers that all belong to the swap
partner's operator could hide the partner's transactions, for example the seller's redeem, from
the wallet (swap review H-3). The swap engine refuses to start a swap unless servers of at least
two operators answer with the same Bitcoin chain as the wallet's own (swap review R-7). A server
that does not answer, or that follows another chain, does not count. All servers in
`VITE_CAIRNPORT_ELECTRUM_MAINNET`, and all hosts in `CAIRNPORT_OPERATOR_ELECTRUM` (below), count
as one operator. The user's own node counts on its own: on the same computer always, on the
local network only with Tor off.

This folder runs one such server: **Bitcoin Core 30.2 + electrs 0.11.1**, reachable only as a
**Tor onion service** (`tcp://<onion>.onion:50001`). An optional public TLS port
(`ssl://<domain>:50002`) serves users who turned Tor off.

**Where the Bitcoin Core binary comes from** (red-team E9, gap G-E9). `Dockerfile.bitcoind` downloads
the official release tarball from bitcoincore.org and refuses it unless its SHA-256 equals the hash
pinned in the Dockerfile. That hash was not taken from bitcoincore.org: it is the one that 15
independent builders signed in their reproducible (Guix) build attestations in
[guix.sigs](https://github.com/bitcoin-core/guix.sigs). No third-party Docker image is used any
more. To move to a new release, run `./verify-bitcoin-release.sh <version>` on your own machine. It
prints the hash to pin only if at least 5 builders whose key fingerprints are listed in the script
signed the same hash (`MIN_SIGNERS` sets the number). Then change `BITCOIN_VERSION` and
`BITCOIN_SHA256` in `Dockerfile.bitcoind` in a reviewed commit. The fingerprint list was copied
from guix.sigs `builder-keys/`, so compare it against keys you obtained another way (the builders'
own sites or keyservers) before the first mainnet deploy.

**Container hardening** (E9). Every container runs as a non-root user, with no Linux
capabilities (`cap_drop: ALL`), `no-new-privileges` and a read-only root file system. Only its
volumes and a small `/tmp` (plus nginx's cache folder) can be written. The Bitcoin RPC accepts
only electrs' address (`-rpcallowip=172.31.250.10/32`), so the Tor and TLS containers cannot use it
even though they share the network.

## What the server needs

| | Minimum | Comfortable |
|---|---|---|
| Disk | 1 TB SSD (full chain ~750 GB + index ~50 GB, growing) | 2 TB NVMe |
| RAM | 8 GB | 16 GB |
| CPU | 4 cores | 8 cores |
| Network | unmetered, ~1 TB first month (initial sync) | |
| Time | first sync: 1-3 days (Bitcoin Core), then ~12 h (electrs index) | |

Run at least **two** servers at different hosting companies, so one outage does not stop
wallets. Do not run them on the same machine as a swap seller or the exchange nodes.

Hosting needs Cairnport's own account (server or VPS with the disk above). Cairnport is not
run from the UK; pick a host in the chosen operating jurisdiction.

## Setup

```sh
# On a fresh Debian/Ubuntu server with Docker installed:
git clone <cairnport repository> && cd <repository>/deploy/electrum
docker compose build
docker compose up -d
docker compose logs -f bitcoind     # wait until "progress=1.000000"
docker compose logs -f electrs      # wait until "finished full compaction"
docker compose exec tor cat /var/lib/tor/electrum/hostname   # the onion address
```

**Back up** the onion key (`/var/lib/tor/electrum/` in the `tor-data` volume) **encrypted from the
start**: the key never touches the server's disk in plain text. For `tcp://<onion>` entries the onion
key is the only thing that authenticates the server, so a leaked copy lets anyone impersonate it to
every install until a new release ships (second sweep EP-12). Use [age](https://age-encryption.org)
with a recipient whose private key lives only offline (for example on the operator's offline
machine or hardware key):

```sh
docker compose exec -T tor tar -C /var/lib/tor -cf - electrum \
  | age -r <offline recipient public key> > electrum1-onion.tar.age
```

Move `electrum1-onion.tar.age` to offline storage, check that it decrypts there
(`age -d -i <offline key> electrum1-onion.tar.age | tar -tf -`), then delete it from the server. Never
copy the key folder itself to a home folder, a laptop or a chat. To restore on a new server (before
`docker compose up -d tor`, with the volume created): stream it back the same way,
`age -d -i <offline key> electrum1-onion.tar.age | docker compose run --rm -T --entrypoint tar tor -C /var/lib/tor -xf -`.
The key *is* the server's address: losing it means a new address and a new app release.

### Optional TLS port (for users with Tor off)

1. Point a DNS name at the server, get a certificate (for example `certbot certonly
   --standalone -d electrum1.example.org`), copy `fullchain.pem` and `privkey.pem` into `./tls/`.
   nginx runs as its unprivileged user (uid 101), so make the key readable by it and nobody else:
   `sudo chown 101:101 tls/privkey.pem && sudo chmod 0400 tls/privkey.pem`.
2. `docker compose --profile tls up -d`
3. Renew the certificate before it expires and `docker compose restart tls`. A renewal writes a new
   `privkey.pem` owned by root, which nginx (uid 101) cannot read, so copy and re-own the files in a
   certbot deploy hook that runs after every renewal, for example
   `/etc/letsencrypt/renewal-hooks/deploy/electrum-tls.sh` (mode 0700, owned by root):

   ```sh
   #!/bin/sh
   set -eu
   D=/path/to/deploy/electrum   # this folder
   install -m 0644 "$RENEWED_LINEAGE/fullchain.pem" "$D/tls/fullchain.pem"
   install -m 0400 -o 101 -g 101 "$RENEWED_LINEAGE/privkey.pem" "$D/tls/privkey.pem"
   cd "$D" && docker compose restart tls
   ```

   Test it once with `certbot renew --dry-run --run-deploy-hooks`; the hook, not the person who
   renews by hand, is what keeps the key readable for nginx.

## Put the servers into Portwallet

Build the app with the server addresses (comma separated) so fresh installs ask Cairnport's
servers first for mainnet, next to the public servers (existing installs get them added at the
top of their list). Plain `tcp://`
entries are accepted only for `.onion` addresses; include at least one `ssl://` (TLS port)
entry too, or users who turn Tor off cannot reach any Bitcoin server:

```sh
VITE_CAIRNPORT_ELECTRUM_MAINNET="tcp://<onion1>.onion:50001,tcp://<onion2>.onion:50001,ssl://electrum1.example.org:50002"
```

In the installer workflow (`.github/workflows/portwallet-installers.yml`) the list comes from the
reviewed file `swap/portwallet/release-inputs/electrum-mainnet.txt` (one server per line), changed
only in a reviewed, signed commit (second sweep EP-5). The old repository variable
`CAIRNPORT_ELECTRUM_MAINNET` is no longer read: delete it. If it is still set and differs from
the file, the build fails. Before committing an onion address, check it against the server's own
`hostname` file from the backup above, not against a copy sent in chat.
Users can still edit the list in Settings. Swap sellers can point their own config
(`electrum_rpc_urls`) at the same servers.

`VITE_CAIRNPORT_ELECTRUM_MAINNET` only reaches the Portwallet app build. The command-line swap
client and the seller (`asb`) are built without it, so they do not know which servers are
Cairnport's. Set this at run time wherever they run next to Cairnport's servers:

```sh
CAIRNPORT_OPERATOR_ELECTRUM="<onion1>.onion,<onion2>.onion,electrum1.example.org"
```

Host names (or URLs) separated by commas; they count as one operator together with the built-in
list. The seller checks the operators when a swap starts, not at wallet start, so `withdraw`,
`balance` and similar commands work with any server list.

## Testing without mainnet

`BITCOIN_CHAIN=regtest ELECTRS_NETWORK=regtest BITCOIN_RPC_PORT=18443 BITCOIN_P2P_PORT=18444 docker compose up -d`
runs the same stack on a private regtest chain (mine blocks with
`docker compose exec -u bitcoin bitcoind bitcoin-cli -regtest -rpccookiefile=/home/bitcoin/cookie/.cookie generatetoaddress 101 <address>`).

## Operating notes

- Updates: change `BITCOIN_VERSION`/`BITCOIN_SHA256` (checked with `verify-bitcoin-release.sh`, above) or
  `ELECTRS_COMMIT`, then `docker compose build && docker compose up -d`. Existing volumes keep working:
  the new bitcoind image uses the same user (uid/gid 101) and data folder as the image used before.
- **Tor updates** (second sweep TOR-3): the Tor image takes the newest Tor from deb.torproject.org when it
  is built and is not pinned; it never updates itself. Rebuild it at least weekly and within a day of every
  Tor security release (subscribe to tor-announce), for example from a weekly systemd timer or cron job:
  `docker compose build --pull --no-cache tor && docker compose up -d tor`. `TOR_MIN_VERSION` in
  `Dockerfile.tor` stops a build that would ship an older tor; raise it with each Tor security release. The
  scheduled workflow `.github/workflows/tor-versions.yml` fails, and opens an issue, when it falls behind.
  Check the running version with `docker compose exec tor tor --version`, and the running Tor against the
  network with `docker compose logs tor | grep -i "not recommended\|obsolete"`; any such line means rebuild now.
- **Vanguards** (second sweep N-8): the Tor container also runs the full vanguards add-on
  (`tor-entrypoint.sh`), which keeps this long-lived onion's second- and third-hop relays fixed and
  rotated on a schedule, against guard-discovery attacks. Its state is in the `tor-data` volume. If
  either Tor or vanguards stops, the container stops and Docker restarts it. Watch the log for
  vanguards warnings.
- electrs and the Bitcoin Core RPC never publish a port; only the onion service (and the optional
  TLS port) reach electrs.
- Electrum requests are not logged by electrs beyond errors (`--log-filters=INFO`). Do not raise
  logging on a production server: requests contain wallet addresses.
- The server's Bitcoin Core relays the transactions users send through it from the server's own
  IP address. To let it also reach onion peers (second sweep TOR-11), give Tor a SOCKS port on the
  internal network only, and let only bitcoind use it. In `torrc` replace `SocksPort 0` with:
  ```
  SocksPort 172.31.250.20:9050
  SocksPolicy accept 172.31.250.11
  SocksPolicy reject *
  ```
  and add `-onion=172.31.250.20:9050` to bitcoind's command (compose.yml). Never use
  `SocksPort 0.0.0.0:9050`: that opens Tor to every container on both networks, including the
  internet-facing `tls` proxy. Never use a global `-proxy=`: it would send all clearnet peers through
  Tor exits, which can then choose the node's view of the network (and the node's clearnet
  connections protect it against an onion-only eclipse). Do not set `-onlynet=onion` alone.
- The onion service points at electrs' fixed address 172.31.250.10 (compose.yml); keep the two
  in step if you change the network.
- `HiddenServicePoWDefensesEnabled` makes Tor ask clients for a small proof of work when the
  onion service is flooded. `HiddenServiceMaxStreams 32` (with `HiddenServiceMaxStreamsCloseCircuit`)
  closes a client circuit that opens more than 32 streams at once (second sweep TOR-14). Portwallet
  keeps one connection per server, but reconnects, parallel sync and the swap engine can share one
  circuit (one SOCKS isolation key), so the old limit of 4 could cut off honest clients
  (review R4 I-1); 32 still stops one circuit from opening hundreds. If electrs is overloaded under a flood, also lower Tor's
  `HiddenServicePoWQueueRate`/`HiddenServicePoWQueueBurst` (defaults 250/2500) to what electrs can serve.
