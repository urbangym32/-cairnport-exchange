# Cairnport Bitcoin (Electrum) server

Portwallet asks a Bitcoin "Electrum" server about its own addresses and sends its Bitcoin
transactions through it. Out of the box it uses public servers run by other people, who can see
which addresses a wallet asks about (over Tor they do not see the user's IP address, but they can
still link the addresses of one wallet). Running Cairnport's own servers removes those outside
parties for fresh installs: Cairnport's servers are then the only ones that see those requests.

This folder runs one such server: **Bitcoin Core 30.2 + electrs 0.11.1**, reachable only as a
**Tor onion service** (`tcp://<onion>.onion:50001`). An optional public TLS port
(`ssl://<domain>:50002`) serves users who turned Tor off.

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

**Back up** `/var/lib/tor/electrum/hs_ed25519_secret_key` from the `tor-data` volume to a
folder outside this repository checkout (for example
`docker compose cp tor:/var/lib/tor/electrum ~/onion-backup-electrum1 && chmod -R go= ~/onion-backup-electrum1`),
then move it to offline storage and delete the copy on the server. It
*is* the server's address: losing it means a new address and a new app release; leaking it lets
someone else impersonate the server.

### Optional TLS port (for users with Tor off)

1. Point a DNS name at the server, get a certificate (for example `certbot certonly
   --standalone -d electrum1.example.org`), copy `fullchain.pem` and `privkey.pem` into `./tls/`.
2. `docker compose --profile tls up -d`
3. Renew the certificate before it expires and `docker compose restart tls`.

## Put the servers into Portwallet

Build the app with the server addresses (comma separated) so fresh installs use only Cairnport's
servers for mainnet (existing installs get them added at the top of their list). Plain `tcp://`
entries are accepted only for `.onion` addresses; include at least one `ssl://` (TLS port)
entry too, or users who turn Tor off cannot reach any Bitcoin server:

```sh
VITE_CAIRNPORT_ELECTRUM_MAINNET="tcp://<onion1>.onion:50001,tcp://<onion2>.onion:50001,ssl://electrum1.example.org:50002"
```

In the installer workflow (`.github/workflows/portwallet-installers.yml`) this is the repository
variable `CAIRNPORT_ELECTRUM_MAINNET` (Settings > Secrets and variables > Actions > Variables).
Users can still edit the list in Settings. Swap sellers can point their own config
(`electrum_rpc_urls`) at the same servers.

## Testing without mainnet

`BITCOIN_CHAIN=regtest ELECTRS_NETWORK=regtest BITCOIN_RPC_PORT=18443 BITCOIN_P2P_PORT=18444 docker compose up -d`
runs the same stack on a private regtest chain (mine blocks with
`docker compose exec -u bitcoin bitcoind bitcoin-cli -regtest -rpccookiefile=/home/bitcoin/cookie/.cookie generatetoaddress 101 <address>`).

## Operating notes

- Updates: change the pinned image digest / `ELECTRS_COMMIT`, then `docker compose build && docker compose up -d`.
- electrs and the Bitcoin Core RPC never publish a port; only the onion service (and the optional
  TLS port) reach electrs.
- Electrum requests are not logged by electrs beyond errors (`--log-filters=INFO`). Do not raise
  logging on a production server: requests contain wallet addresses.
- The server's Bitcoin Core relays the transactions users send through it from the server's own
  IP address. To relay them over Tor as well, add `-proxy=tor:9050` and a `SocksPort 0.0.0.0:9050`
  line in `torrc` (Bitcoin Core then reaches peers through Tor).
- The onion service points at electrs' fixed address 172.31.250.10 (compose.yml); keep the two
  in step if you change the network.
- `HiddenServicePoWDefensesEnabled` makes Tor ask clients for a small proof of work when the
  onion service is flooded.
