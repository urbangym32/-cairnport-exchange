# Cairnport mainnet servers: seed nodes and price nodes

This kit sets up Cairnport's seed nodes and price nodes on the three operator servers. Everything
Cairnport runs on them is reached only through Tor onion addresses, and every connection it makes
goes through Tor. Arbitrators run later on their own machines and are not part of this kit.

## The servers

| Name (SSH only) | Address | Already runs there | Cairnport adds |
|---|---|---|---|
| `cairnport.veylorah.co.uk` | 85.190.124.73 | mining pool, its VEY node and pool wallet | seed node + price node |
| `seed.veylorah.co.uk` | 85.190.118.82 | VEY mainnet node, public FCMP++ testnet, faucet, onion explorer API | seed node + price node |
| `peer.veylorah.co.uk` | 85.190.118.134 | main VEY mainnet node, veylorah.co.uk website, Circlane | seed node |

The DNS names are only for logging in with SSH. Apps never use them: they find the seeds and price
nodes by the onion addresses built into each release.

## What it changes, and what it leaves alone

It adds only its own pieces:

- **Users:** `cairnport-seed`, `cairnport-price`, and `cairnport-build` (builds the price node; nothing runs as it).
- **Two separate Tor programs:** `tor@cpseed` (for the seed node) and `tor@cpprice` (for the price
  node), each with the vanguards add-on (`cairnport-vanguards@...`). The server's own Tor
  (`tor.service`, used by VEY) and its settings are not changed. One side effect of Ubuntu's Tor
  packaging: restarting `tor.service` also restarts the two Cairnport Tors (they come back by themselves).
- **Firewall:** its own tables (`inet cairnport`, `ip cairnport_nat`) via `cairnport-firewall.service`.
  It only acts on the Cairnport users and on incoming connections to ports 2002 and 8078 from outside the
  server. Other rules stay as they are. If something else flushes all firewall rules (for example a stock
  `/etc/nftables.conf` being loaded), the seed and price node refuse to start again until
  `sudo systemctl restart cairnport-firewall` has put the rules back.
- **Folders:** `/etc/cairnport`, `/opt/cairnport`, `/var/lib/cairnport-seed`, `/var/lib/cairnport-price`,
  `/var/lib/tor-instances/cpseed`, `/var/lib/tor-instances/cpprice`.
- **Local ports (loopback only):** 9160-9161 (seed Tor), 9170-9172 (price Tor), 2002 (seed), 8078 (price).
  The installer stops if another program already uses one of them.

It does not touch the VEY nodes, the pool, the website, Circlane, the testnet, the faucet or the explorer.
The only link is that each seed node reads the VEY node on its own server, over loopback.

## How "Tor only" is enforced

- The **seed node** may only reach three local ports: its own Tor (9160, 9161) and the VEY node's
  restricted RPC (58089). Not the VEY full-control RPC (58081), not the pool wallet, nothing else on the
  server, and nothing outside it. DNS lookups are dropped.
- The **price node** has to read prices from exchanges on the normal internet. The firewall hands every
  connection it makes to Tor (`TransPort`) and every DNS lookup to Tor (`DNSPort`), so it reaches the
  exchanges through Tor exits and never directly. It cannot reach any other program on the server.
  IPv6 and other traffic from it is dropped, and it cannot ask systemd-resolved to look names up for it.
  The systemd unit also allows it loopback only, in case the firewall is flushed while it runs.
- The price node is **built** by a separate user with the same Tor-only rules. That user may also reach
  high local ports for Gradle's own build process, but never a port another program listens on.
- Anything dropped is counted. `status` shows the counters; they should stay at 0.

## Step 1: copy the kit to each server

From your PC, in a copy of this repository:

    scp -r deploy/servers administrator@cairnport.veylorah.co.uk:cairnport-kit
    scp -r deploy/servers administrator@seed.veylorah.co.uk:cairnport-kit
    scp -r deploy/servers administrator@peer.veylorah.co.uk:cairnport-kit

## Step 2: prepare each server (Tor, firewall, onion addresses)

Log in to each one (`ssh administrator@...`), then:

    cd cairnport-kit
    sudo ./cairnport-server.sh prepare --price     # on cairnport and seed
    sudo ./cairnport-server.sh prepare             # on peer

The seed node will use the VEY node's restricted RPC on port 58089. If you pick another port for it, add
`--vey-rpc-port N` (58081 is refused: that is the full-control port). Running `prepare` again later is safe:
it keeps the price node if the server has one, and it only restarts a Cairnport Tor if its settings changed.

This takes a few minutes. At the end it prints the server's onion addresses, for example:

    seed  abcdef...xyz.onion:2002
    price http://ghijkl...xyz.onion/

**Send those lines back** (they are public, not secret). They go into the app build: the seed list
and the pinned price nodes. They are also kept in `/etc/cairnport/onions.txt`.

## Step 3: back up the onion keys (once per server)

    sudo ./cairnport-server.sh backup-keys

It writes one file in your home folder (readable only by you) and prints how to copy it to your PC. Keep it offline (USB stick or
password manager), then delete it on the server with the `shred` line it prints. Never put these keys on
another server: whoever holds a key can pretend to be that node. If a server dies, restoring its key on
the replacement keeps the same onion address, so no app update is needed.

## Step 4: start the price nodes (cairnport and seed only)

    sudo ./cairnport-server.sh price

This stops the price node if it runs, downloads its source at a pinned commit (through Tor), checks the
commit, builds it and starts it. The first build takes 15-30 minutes. When it is done:

    sudo ./cairnport-server.sh status

should show `cairnport-price active` and a number of prices, both locally and over its onion (the onion
check can take a minute or two the first time).

## Step 5: start the seed nodes (all three), after the mainnet app release

The seed nodes need two things that do not exist yet:

1. **The VEY mainnet build of the app**, with the seed and price onions from step 2 pinned in it.
   Its release has `seednode.jar`, `SHA256SUMS.txt` and `SHA256SUMS.txt.minisig`.
2. **A restricted RPC port on each server's VEY node**, 58089, added when that node is upgraded to the
   FCMP++ release (`--rpc-restricted-bind-port 58089`). Whether it is also public or behind an onion for
   others does not matter here: the seed reaches it on 127.0.0.1. The seed node never uses 58081, which
   gives full control and stays closed to everything but the server itself.

Then copy the three release files to the server and run:

    sudo ./cairnport-server.sh seed --jar seednode.jar --sums SHA256SUMS.txt --minisign-key <release public key>

It checks the release signature (required; the signing key is made in the key ceremony, `docs/RELEASE-SIGNING.md`)
and the jar's hash, checks that a VEY mainnet node answers on its restricted port, and starts the seed node.
`status` shows its last log lines.

For a new release, run the same command with the new files. Each version is kept in
`/opt/cairnport/seednode/<hash>`, so going back is the same command with the old files.

## Day to day

- `sudo ./cairnport-server.sh status`: what runs, the onions, the leak counters, a price check.
- Install the Tor watchdog once on every server: `sudo ./cairnport-tor-watchdog.sh install` from
  `deploy/tor-watchdog`. It restarts `tor@cpseed`, `tor@cpprice` or `tor@cpweb` when it runs but no longer works.
- Logs: `journalctl -u cairnport-seed`, `journalctl -u cairnport-price`, `journalctl -u tor@cpseed`.
- Keep Ubuntu's automatic security updates on. After a Tor update: `sudo systemctl restart tor@cpseed tor@cpprice`.
- Watch Tor's log for "not recommended" (`journalctl -u tor@cpseed | grep -i recommended`).
- `sudo ./cairnport-server.sh remove` stops and removes Cairnport's services and firewall tables. It keeps
  the onion keys and data unless you delete them by hand.

## Memory and disk

| Part | Memory | Disk |
|---|---|---|
| seed node | up to 2 GB (`--heap` to change) | under 2 GB |
| price node | about 1 GB | about 1 GB, plus about 3 GB of memory while building |
| each Tor + vanguards | about 100 MB | small |

The `cairnport` server (8 GB, with the pool) has room for both; build the price node there at a quiet time.

## Before the seeds can start: release blockers in the app

The mainnet network is in the app (patch 0218), but it stays closed for trading until a release pins:
the seed onions and price node onions from step 2, at least 3 arbitrators, the admin root keys, the fee
and burn addresses, and the release signing key. The release must also bundle VEY wallet programs built
for mainnet (today's bundled ones are built with the public testnet's fork heights). Swaps are off on
mainnet until a reviewed release turns them on.

## Known limits

- **One hosting company.** All three servers are with the same provider, and two share a network block
  with the VEY seeds. If that provider has an outage or is pressured, every seed goes at once. The network
  plan (`docs/MAINNET-NETWORK-PLAN.md`) asks for at least 4 seeds at 4 different companies. Add a fourth
  seed elsewhere when you can; this kit works the same on any Ubuntu server.
- **Two price nodes.** Prices count only when two price nodes on different hosts agree. With exactly two,
  one being down stops fixed-price markets until it is back. A third price node at another provider
  removes that.
- **Exchanges and Tor.** Some exchanges refuse or slow down requests from Tor exits. The price node asks
  many exchanges and uses the ones that answer, so this normally only thins the sources. `status` shows
  how many prices it serves.
- **Seeds on public machines.** These servers are publicly known as VEY's servers. That is fine for seed
  nodes, whose onion addresses are public anyway, but arbitrators should run on machines that are not
  linked to the operator (`docs/MAINNET-NETWORK-PLAN.md`).
