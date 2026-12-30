# Tor watchdog

A Tor program can keep running and still stop working: systemd says `active`, but no circuit gets built. It
happened to the price nodes' Tor (19 December 2026) and to the arbitrator server's Tor (23 December, after 9 days).
All three arbitrators were unreachable until someone restarted Tor. This watchdog notices and does it.

    sudo ./cairnport-tor-watchdog.sh install    # the same on every server; running it again updates it
    sudo ./cairnport-tor-watchdog.sh status
    sudo ./cairnport-tor-watchdog.sh remove

It needs only python3. For maintenance: `systemctl stop cairnport-tor-watchdog.timer`, later `start`.

## What it watches

| Server | Tor | Test | Restarted after its Tor |
|---|---|---|---|
| arbitrators | `tor@default` | onions | arbitrators, admin nodes, market data (those that run) |
| arbitrators, after `cairnport-own-tor.sh move` | `tor@cparb` | onions | the same services |
| seed | `tor@cpseed` | onions | seed node, by systemd (`Requires=`) |
| price | `tor@cpprice` | name lookups through Tor exits, and the checks below | price node, by systemd |
| website | `tor@cpweb` | onions | nothing (its onion is in Tor's settings) |

It finds out by itself which of these the server has. The system Tor (`tor@default`) on the seed and price servers
belongs to VEY and is never touched. A Tor that someone stopped on purpose is left alone.

## When it restarts

- Every 5 minutes it tries two targets through each Tor, and all of them if both fail. **One answer means Tor
  works**, so one slow or dead onion changes nothing.
- It restarts after **3 bad rounds in a row**, about 15 to 20 minutes after Tor got stuck.
- It never restarts anything on the word of a test that has not worked at least once on that server.
- If the server itself is offline (none of Tor's directory authorities accepts a connection), it waits.
- A Tor younger than 10 minutes gets time: on the arbitrator server onions took several minutes after a restart.
- **No restart loops:** after a restart the next one comes at the earliest 1 hour later, then 2, 4, 8 and 12 hours,
  until a day passes without one. An attack on the whole Tor network, which a restart cannot fix, therefore costs a
  few restarts a day.

## Why it restarts the exchange services, and open trades

The arbitrators, admin nodes and the market-data node register their onions over Tor's control port once, when they
start. A new Tor process does not know those onions, and the app does not register them again. So once Tor works, the
watchdog restarts every such service that is **older than its Tor**, whoever restarted Tor: the watchdog, a person or
a package update. A service in that state cannot be reached by anyone, so restarting it cuts nothing off. Trades and
disputes are saved on disk and go on when it is back, a few minutes later. Stopped services stay stopped.

It also tests each of those services' own onion while Tor works. One that does not answer in 4 rounds in a row (and has
run for 20 minutes) is restarted, with the same growing waits. `status` lists each as REACHABLE or not.

## Onions in Tor's own settings: price, seed and website servers

A price node can be down while its Tor looks healthy: on 23 December 2026 one price node's onion did not answer, and
fixed-price offers need both. So while a Tor works, the watchdog also checks what is behind it:

- **The price node has prices** on this server. If not in 3 rounds in a row (about
  15 to 20 minutes), its Tor and the price node are restarted together: no prices at all means that no exchange with an
  XMR market was reached, which can happen while Tor still looks names up. For this Tor the wait between restarts
  stays at 1 hour, because a price node without prices has nothing to interrupt.
- **The onion answers** (price, seed, website), tested through another Cairnport Tor on the same server where there is
  one. If the program works but its onion does not answer in 4 rounds in a row, that Tor is restarted.
- **A program stopped together with its Tor is started again.** systemd stops the price and seed node when their Tor is
  stopped, for example by a package update, and does not start them when it comes back. One that a person stopped at
  another time stays stopped.

The same growing waits apply, and the same rule that a test must have worked once.

What remains: if every test fails for 15 minutes while some old connection still works, the restart breaks that
connection. The apps connect again.

## Updating Tor

    sudo ./cairnport-tor-update.sh update
    sudo ./cairnport-tor-update.sh rollback

Moves the server from Ubuntu's Tor package to the Tor Project's own signed one, which `docs/TOR.md` asks for. It saves
the current package first, checks the signing key, refuses if anything but Tor would change, keeps `/etc/tor` and the
onion keys, waits until Tor works before the services restart, and puts the old Tor back by itself if it does not work
within 15 minutes. After that, new Tor versions arrive with Ubuntu's automatic updates, if those are on. It restarts
every Tor on the server, also VEY's on the seed and price servers.

## A likely part of the cause: a spoiled circuit history

Tor remembers how long its last 1000 circuits took and sets its time limit for new ones from that. When the network is
bad for a while the history can fill up with circuits that were given up. Tor then gives up new ones too, and a
restart loads the same history from disk again. Tor 0.4.9.14 fixed one way to get there (bug 41420). Others have
described the same failure, up to a Tor that stops at "Bootstrapped 95%", cured by removing the history
([1](https://github.com/p2pool-starter-stack/pithead/issues/2747), [2](https://github.com/p2pool-starter-stack/pithead/issues/3052)).
The arbitrator server's log of 23 December has the matching line, "No valid circuit build time data", 492 times in ten minutes.
For the price node that jammed the same day this is not shown: its log had circuit times after the restart.

So whenever the watchdog restarts a Tor, and in a Tor update, it removes that history if 90% or more of it was given
up. Guards and onion keys stay. `status` shows the numbers. To do it at once, without waiting for the rounds:

    sudo ./cairnport-tor-watchdog.sh repair

It restarts only a Cairnport Tor that does not work, whose onion does not answer, or whose history is spoiled.

## A Tor of their own for the arbitrators

    sudo ./cairnport-own-tor.sh move
    sudo ./cairnport-own-tor.sh back

On the arbitrator server the Bitcoin and Monero nodes and the exchange services share `tor@default`. `move` starts a
second Tor, `tor@cparb`, waits until it reaches onions, and only then points the exchange services at it and restarts
them. If the new Tor does not work within 15 minutes, nothing is moved. The onion addresses stay the same: their keys
are in the app folders. The watchdog then watches both Tors. This separates the load; it does not help if the Tor
network itself or the server's connection is the problem.

## Who uses the circuits

    sudo ./cairnport-tor-watchdog.sh load

For a minute it counts new, finished and failed circuits per onion, and changes nothing. `HS_SERVICE_REND` is somebody
contacting that onion; many a second mean a flood or clients that keep retrying. It also says why circuits ended, and
how many connections the programs on the server asked for: many circuits for few connections means that the onion does
not answer and Tor keeps trying. An onion it does not know is shown shortened; on the arbitrator server that is most likely the one Bitcoin Core makes for itself.

Tor's limit on introductions (`HiddenServiceEnableIntroDoSDefense`) works only for onions in `torrc`, not for those the
app registers. The app asks for Tor's proof-of-work defence for its trading onion instead.

## Finding the cause

Before each restart it saves a report in `/var/lib/cairnport-tor-watchdog/` (readable by root only): Tor's version,
what Tor says about its own state and guards, the number of circuits of each kind, memory, clock and the last log
lines.

The cause of the December failures is not proven. The spoiled history above fits best, and these fit with it:

- Both happened during the denial-of-service attack on Tor's relays and onion directories that the Tor Project has
  been releasing fixes for since autumn 2026.
- The arbitrator server ran Tor 0.4.9.11, Ubuntu's package. Tor 0.4.9.14 fixed circuit timeouts that could stay too
  low, and cancelled circuits that disrupted working guard connections; 0.4.9.12 fixed a way to make clients treat
  good relays as unusable. `docs/TOR.md` asks for the Tor Project's own package, which gets such fixes at once.
  `status` shows the version and what the Tor network says about it.

## Tests

`python3 -I tests/tor-watchdog/test_watchdog.py` runs offline. `tests/tor-watchdog/systemd-test.sh` installs it
under a real systemd with a fake Tor (CI only). `tests/tor-watchdog/test_update.sh` tests the update's decisions with
stand-ins for apt and Tor; it has not been run against the real packages. `tests/tor-watchdog/test_own_tor.sh` tests
the move and the way back with stand-ins for systemd and Tor.
