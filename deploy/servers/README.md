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

- **Users:** `cairnport-seed`, `cairnport-price`.
- **Two separate Tor programs:** `tor@cpseed` (for the seed node) and `tor@cpprice` (for the price
  node), each with the vanguards add-on (`cairnport-vanguards@...`). The server's own Tor
  (`tor.service`, used by VEY) and its settings are not changed. One side effect of Ubuntu's Tor
  packaging: restarting `tor.service` also restarts the two Cairnport Tors (they come back by themselves).
- **Firewall:** its own tables (`inet cairnport`, `ip cairnport_nat`) via `cairnport-firewall.service`.
  It only acts on the two Cairnport users and on ports 2002 and 8078. Other rules stay as they are.
- **Folders:** `/etc/cairnport`, `/opt/cairnport`, `/var/lib/cairnport-seed`, `/var/lib/cairnport-price`,
  `/var/lib/tor-instances/cpseed`, `/var/lib/tor-instances/cpprice`.
- **Local ports (loopback only):** 9160-9161 (seed Tor), 9170-9172 (price Tor), 2002 (seed), 8078 (price).
  The installer stops if another program already uses one of them.

It does not touch the VEY nodes, the pool, the website, Circlane, the testnet, the faucet or the explorer.
The only link is that each seed node reads the VEY node on its own server, over loopback.

## How "Tor only" is enforced

- The **seed node** may only talk to its own server (127.0.0.1): its own Tor and its own VEY node.
  The firewall drops anything else it tries, including DNS lookups.
- The **price node** has to read prices from exchanges on the normal internet. The firewall hands every
  connection it makes to Tor (`TransPort`) and every DNS lookup to Tor (`DNSPort`), so it reaches the
  exchanges through Tor exits and never directly. IPv6 and other traffic from it is dropped.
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

This takes a few minutes. At the end it prints the server's onion addresses, for example:

    seed  abcdef...xyz.onion:2002
    price http://ghijkl...xyz.onion/

**Send those lines back** (they are public, not secret). They go into the app build: the seed list
and the pinned price nodes. They are also kept in `/etc/cairnport/onions.txt`.

## Step 3: back up the onion keys (once per server)

    sudo ./cairnport-server.sh backup-keys

It writes one file under `/root/` and prints how to copy it to your PC. Keep it offline (USB stick or
password manager), then delete it on the server with the `shred` line it prints. Never put these keys on
another server: whoever holds a key can pretend to be that node. If a server dies, restoring its key on
the replacement keeps the same onion address, so no app update is needed.

## Step 4: start the price nodes (cairnport and seed only)

    sudo ./cairnport-server.sh price

This downloads the price node source at a pinned commit (through Tor), checks the commit, builds it
and starts it. The first build takes 15-30 minutes. When it is done:

    sudo ./cairnport-server.sh status

should show `cairnport-price active` and a number of prices, both locally and over its onion (the onion
check can take a minute or two the first time).

## Step 5: start the seed nodes (all three), after the mainnet app release

The seed nodes need two things that do not exist yet:

1. **The VEY mainnet build of the app**, with the seed and price onions from step 2 pinned in it.
   Its release has `seednode.jar`, `SHA256SUMS.txt` and `SHA256SUMS.txt.minisig`.
2. **A restricted RPC port on each server's VEY node**, 58089 on 127.0.0.1, added when that node
   is upgraded to the FCMP++ release (`--rpc-restricted-bind-ip 127.0.0.1 --rpc-restricted-bind-port 58089`).
   The seed node only needs the restricted RPC. It never uses 58081, which gives full control and stays
   closed to everything but the server itself.

Then copy the three release files to the server and run:

    sudo ./cairnport-server.sh seed --jar seednode.jar --sums SHA256SUMS.txt --minisign-key <release public key>

It checks the release signature and the jar's hash, checks that a VEY mainnet node answers on
127.0.0.1:58089 (`--vey-rpc http://127.0.0.1:PORT` to use another loopback port), and starts the seed
node. `status` shows its last log lines.

For a new release, run the same command with the new files. Each version is kept in
`/opt/cairnport/seednode/<hash>`, so going back is the same command with the old files.

## Day to day

- `sudo ./cairnport-server.sh status`: what runs, the onions, the leak counters, a price check.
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
