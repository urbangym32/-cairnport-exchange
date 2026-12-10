# VEY signed checkpoints and the deep-reorg limit

Second sweep N-1 (node side), N-6, N-9, N-11. Code: `patches/veylorah-fcmp/0012`-`0015`; review R4 M-2 and L-6: `0016`, `0017`.
Tool: `scripts/vey-checkpoints/vey_checkpoints.py`.

## Why

VEY uses Monero's RandomX unchanged. Any Monero miner, pool, botnet or rental service can point
its hash at VEY by changing an address. A new VEY network will likely have under 1% of Monero's
hash. So someone with rented hash can outpace the whole VEY network for hours, mine a private
chain, and publish it: every block since the fork point is replaced. A VEY seller can use this
to take back a deposit after the buyer has paid with BTC or XMR, which cannot be reversed.

The confirmation formula (`docs/CONFIRMATIONS.md`, "N x reward >= 2 x escrow") only prices a
minority or eclipse attacker. A majority attacker keeps the block rewards of the blocks it
mines, so the formula is not a bound against it. More confirmations only make the attack take
longer; they do not make it impossible. Proof of work alone cannot give VEY finality at its
size.

## What the nodes do now

**Signed checkpoints.** A checkpoint says "block H has hash X". Cairnport's nodes accept a
checkpoint file only if it is signed by at least 2 of 3 (the threshold is compiled in) pinned
Ed25519 keys, for this network and this genesis block. Each accepted checkpoint is enforced like
one compiled into the program:
- the node keeps, or rolls back to, the chain that contains it;
- it refuses any block that would fork off at or below the latest checkpoint.

So no amount of hash can rewrite blocks below the latest signed checkpoint on a node that has it.

**Deep-reorg limit.** A node also refuses, on its own, to switch to another chain when that would
replace more than `--max-reorg-depth` blocks (default 30, about an hour). The other chain is kept
as alternative blocks and logged as `REFUSED REORGANIZATION`. An operator decides: raise the
limit (`--max-reorg-depth N` at start, or the `set_max_reorg_depth` RPC), and the next block of
that chain switches the node. A checkpoint still wins over the limit. This protects a running
node between two checkpoints.

**When the limit steps aside (review M-2).** A limit that holds whatever the node's state can
split the network, so it applies only to a node that is in step with the network:
- If the node's own tip is older than 2 x the limit x the block target (2 hours at the default
  30), the node was offline, partitioned or stalled and cannot tell whether its chain is the
  network's. It follows the chain with more work.
- If the other chain has at least 2x the work of the node's own chain since the split, the node
  was fed a weaker chain (eclipse, partition) and the network is elsewhere. It follows the
  other chain. Rewriting a node that is in step with the network this way needs twice the honest
  hash rate for the whole length of the rewrite.
Both cases log `DEEP REORGANIZATION ACCEPTED` with the reason, the depth and the split height, so
operators see them. Blocks at or below a signed checkpoint are still never replaced.

What this does not solve, honestly:
1. **Split by timing.** An attacker with majority hash for a short time can release a fork so
   that some nodes see it at depth 30 or less and switch, while others see it deeper and refuse.
   If neither side then gets twice the other's work since the split, the two sides stay apart
   until an operator raises the limit or a signed checkpoint reaches the nodes. Swaps and trade
   deposits could confirm on one side only. This is why a refused reorganization pauses new swaps
   in Portwallet and in the seller software (below), and why the operator steps under "If a
   refused reorganization is logged" matter.
2. **Eclipse.** A node that syncs while eclipsed follows the chain it is fed. When it meets the
   honest chain, it now switches once that chain has twice the work since the split (any eclipse
   by an attacker with less than half the honest hash rate), or at once if it was offline long
   enough for its tip to be old. An attacker with more than half the honest hash rate can still
   keep it on the wrong chain until a signed checkpoint reaches it.
3. **Checkpoints reach a node only through its data folder or its unrestricted RPC.** Nothing
   sends them over VEY P2P yet. The exchange app gives the newest file to the user's own VEY node
   when that node runs on the same computer (gap G-CKPUSH: the file travels with a co-signed
   `VEY_CHECKPOINT` admin record, `ADMIN-GUIDE.md`). Other nodes depend on their operators
   fetching the file (see Operating the checkpoints). VEY P2P distribution is an open item.

**Pausing on a refused reorganization.** Portwallet refuses to start a swap, and the seller
software quotes nothing, while the VEY node reports a refused reorganization in the last two
hours (`refused_reorg_time`; the node records it again with each new block of the other chain,
so the pause lasts while that chain grows). The exchange app holds new trades and deposit unlocks for 6 hours after
such a refusal and tells the user (gap G-REORG).

**Status for the exchange app.** `get_info` now returns:

| Field | Meaning |
|---|---|
| `signed_checkpoint_keys`, `signed_checkpoint_threshold` | pinned signer keys and signatures needed (0: feature off) |
| `signed_checkpoint_height`, `signed_checkpoint_hash` | the highest signed checkpoint the node enforces |
| `signed_checkpoint_sequence`, `signed_checkpoint_issued` | the file's sequence number and signing time (unix) |
| `max_reorg_depth` | the current limit (0: off) |
| `refused_reorg_time`, `refused_reorg_height`, `refused_reorg_depth` | the latest refused deep reorganization (0: none) |

The exchange app pauses new trades and deposit unlocks when `refused_reorg_time` is recent (gap
G-REORG). Treating a deposit as final once it is at or below `signed_checkpoint_height` is not
done in the exchange app; it uses its own `VEY_CHECKPOINT` records for that.

## What this means, honestly

This moves final say over old VEY blocks from hash power to the checkpoint signers. Two of the
three signers together can decide which chain Cairnport's nodes follow below the checkpoint. That
is centralised, and users should be told so (`USER-SAFETY.md` points here). The protections are:
- the signers are different people, in different places, with keys on separate offline machines
  (`KEY-CEREMONY.md`);
- a signer signs only a hash that their own node shows (the tool shows it and asks for "yes");
- nodes refuse a checkpoint that conflicts with one they already have, a file with an older
  sequence, and a file that would lower the highest checkpoint, so the signers cannot quietly
  move finality backwards;
- signer keys are compiled in. On mainnet `--signed-checkpoint-key` is refused, so nobody can be
  talked into adding a key with a command-line option.

## Operating the checkpoints

**Signers.** Three people (2 of 3 needed). Each makes a key on their own offline machine:

    scripts/vey-checkpoints/vey_checkpoints.py keygen ~/vey-checkpoint-key.pem    # prints the public key

The tool refuses to write a key inside a git checkout. Keep an encrypted backup of the key
file offline (see `KEY-CEREMONY.md`). The three public keys go into
`src/cairnport_vey_network.h` (`mainnet_checkpoint_keys`) in a veylorah-fcmp patch, reviewed
and signed like every trust anchor. A mainnet production build refuses to compile while these
slots are empty.

**Cadence.** Make a new file every 10 blocks (about 20 minutes), for the block 10 blocks below
the tip of the operator's own nodes. Every deposit needs at least 10 confirmations, so the
checkpoint delay is always inside the deposit wait. Automate the "make" step, never the signing:

    # on the operator's machine (asks 2+ of the operator's own nodes, on different hosts; they must agree)
    vey_checkpoints.py make --node http://node-a:58081 --node http://node-b:58081 -o body.txt
    # each signer, after checking the block hash on a node they trust
    vey_checkpoints.py sign body.txt --key ~/vey-checkpoint-key.pem -o sig-dave.txt
    # anyone (only public data)
    vey_checkpoints.py assemble body.txt sig-dave.txt sig-erin.txt --pubkey <k1> --pubkey <k2> --pubkey <k3> --threshold 2 -o checkpoints.txt
    vey_checkpoints.py push checkpoints.txt --node http://node-a:58081 --node http://node-b:58081 ...

A file holds one or more checkpoints and a sequence number (default: the time it was made).
Nodes read `signed_checkpoints.txt` in their data folder at start and whenever it changes
(checked every minute), and the `set_signed_checkpoints` RPC (unrestricted RPC only) saves an
accepted file there. Publish each file also where users' nodes can fetch it (for example a
release page or the market-data onion), so that nodes not run by Cairnport can enforce it too, and
attach it to the matching `VEY_CHECKPOINT` admin record: every exchange app then gives it to its
user's own local VEY node.

Signing every 20 minutes by hand does not scale. Two workable options, in order of strength:
1. Two of the three signers run an online signing service each, on separate machines, that
   signs only a body whose hash its own node (not the requester's) shows at that height, at least
   10 blocks deep. The third key stays offline for emergencies and rotation.
2. Sign less often (every 30-60 blocks) and keep deposit requirements above that interval.
Option 1 keeps the two-person rule while letting each service check the chain on its own.

**If a refused reorganization is logged.** Do not raise the limit at once. Compare the tips of
the operator's nodes at different providers, check pool and explorer reports, and pause trading
(SAFETY admin) if the other chain might be an attack. Raise the limit only once the signers agree
which chain is honest, and then publish a checkpoint on it.

**Key rotation.** Changing a signer key changes the compiled-in set: a veylorah-fcmp patch, a
new node release, and every operator node upgraded. Nodes running the old set keep accepting
files signed by the old keys, so revoke by upgrading, and rotate a key at once if it may be lost.

**Tests.** `cairnport_checkpoint_tests` (veylorahd unit tests: format, threshold, tampering,
network and genesis binding, an OpenSSL-made signature); `tests/vey-checkpoints/` (the tool,
including the same signature vector); `tests/vey-checkpoints/regtest_signed_checkpoints.py
<veylorahd>` (private 127.0.0.1 testnet nodes: a refused deep reorganization reported in
`get_info`, refused files, a signed checkpoint that overrides the limit, a conflicting checkpoint
that rolls a node back and then resyncs, the operator raising the limit, mainnet refusing
`--signed-checkpoint-key`, and a node fed a much weaker chain following the network's chain on
its own with `DEEP REORGANIZATION ACCEPTED` in its log).

## Other inputs in this change

- **Seeds (N-6, N-12).** See `MAINNET-NETWORK-PLAN.md`. The two frozen seeds share one /24 and
  are part of the genesis block, so they stay; up to four extra IP seeds, four DNS seed names,
  four onion seeds and two I2P seeds are compiled in beside them once they exist. A mainnet
  production build (`mainnet/build-linux.sh --production`) refuses to build without them
  (`mainnet/check-network-inputs.py`): at least 4 IP seeds over 3 different /24 and /16
  networks, 2 DNS names on 2 domains, 2 onion seeds, all 3 checkpoint keys. Monero's onion and I2P
  seeds, which are a different network, are removed.
- **DNS checkpoints (N-11).** VEY no longer lists Monero's `moneropulse` domains (they hold
  Monero's block hashes; one wrong option would have let them roll back VEY nodes), nor Monero's
  DNS blocklist. DNS checkpoints stay off until at least two Cairnport DNSSEC domains are set
  (`mainnet_dns_checkpoint_domains`); signed checkpoints are the primary mechanism, and DNS
  would only add a second, weaker source. Keep `--disable-dns-checkpoints` on operator nodes.
  The DNS resolver also no longer sends its start-up DNSSEC probe to Monero's
  `updates.moneropulse.org` (review L-6): it probes `dnssec_probe_hostname` in
  `cairnport_vey_network.h` (a DNSSEC-signed TXT name of Cairnport's), and with that empty, as
  now, it skips the probe and uses the configured resolvers. The `dns_checks` debug tool asks
  only VEY's own seed and checkpoint names.
- **A signed checkpoint right after genesis.** Publish the first signed file as soon as the
  network has a few dozen blocks, and then on the cadence above, so that a fresh node is never
  without one.

## Longer term: merge mining (evaluation)

Signed checkpoints are a stopgap that centralises finality. The strongest long-term answer is to
make VEY's proof of work as costly to rewrite as Monero's own: **merge mining with Monero**, the
way Tari merge-mines with Monero today. A Monero miner then mines VEY at the same time for no
extra cost, so VEY's hash rate approaches the share of Monero's miners who join.

- Strength: attacking VEY then costs about as much as attacking that share of Monero. With most
  Monero pools merge-mining, a rental attack stops being cheap.
- Cost: a hard fork (new block header with a Monero auxiliary proof, a new difficulty rule, a
  "merge-mining tag" in the Monero coinbase), pool software support (P2Pool and the big pools
  already support Tari's scheme), and work with pool operators to get them to join. Until enough
  pools join, it gives little.
- Risk: a large pool that merge-mines can also attack VEY cheaply (it already has the hash), so
  the checkpoints should stay until no single pool controls a majority of VEY's hash.

Recommendation: plan merge mining for VEY's first scheduled hard fork, keep signed checkpoints
until merge-mined hash is well above any one pool, then reduce the checkpoint cadence.

## Difficulty (N-9): recommendation for the planned fork

VEY keeps Monero's difficulty rule (720-block window). On a small chain, "hash and leave" (a
burst of rented hash that then leaves) makes blocks slow for about a day, which stretches every
confirmation wait and can push swaps past their Bitcoin cancel time. This is liveness, not
theft. Changing the difficulty rule is a consensus change (a hard fork), so it is **not** changed
here. For the planned fork: move to a faster-reacting rule such as LWMA (linear weighted moving
average over about 60-90 blocks, as used by many small CryptoNote chains), together with merge
mining. Until then: the exchange should express waits as time as well as blocks, and refuse new
trades and swaps while VEY's recent block interval is far above 2 minutes.
