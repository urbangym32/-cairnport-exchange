# Cairnport website on Tor

This kit serves the Cairnport website (`website/site`) as a Tor onion service. The site is plain HTML and
CSS: no JavaScript, no cookies, nothing loaded from other sites, so it works in Tor Browser at the Safest
setting. There is no clearnet address.

## Where it runs

Any of the three operator servers works. The suggested one is **`cairnport.veylorah.co.uk` (85.190.124.73)**:
it already has Cairnport's Tor setup, and the site needs very little (under 50 MB of memory, a few MB of
disk). Keep it off `peer` (85.190.118.134), which already serves veylorah.co.uk, so the two sites are not
linked by sharing a machine.

## What it changes, and what it leaves alone

It adds only its own pieces:

- **User:** `cairnport-web` (runs nginx; no home folder, no login).
- **Its own Tor:** `tor@cpweb`, with the vanguards add-on (`cairnport-vanguards@cpweb`). Separate from the
  server's own Tor and from the seed and price node Tors (`tor@cpseed`, `tor@cpprice`), so a flood on the
  website onion never reaches them, and its onion address has nothing to do with theirs (`docs/TOR.md`).
- **Its own web server unit:** `cairnport-web.service` runs nginx with its own settings
  (`/etc/cairnport/web/nginx.conf`) on **127.0.0.1:8088 only**. The system's `nginx.service` and any sites in
  `/etc/nginx` are not touched. If nginx was not installed before, the kit installs it without starting the
  stock `nginx.service` and leaves that service disabled, so nothing takes port 80.
- **Folders:** `/etc/cairnport/web`, `/var/www/cairnport-web`, `/var/lib/tor-instances/cpweb`.
- **Local ports (loopback only):** 8088 (website), 9182 (its Tor's control port, for vanguards). The kit stops
  if another program already uses one.

It does not touch the VEY nodes, the pool, veylorah.co.uk, Circlane, the testnet, the faucet, the explorer,
or the seed and price nodes. It adds no firewall rules: nginx listens on loopback only, and its unit may not
make any network connection except on loopback (`IPAddressDeny=any`).

The web server keeps **no access logs**, sends a strict Content-Security-Policy (nothing may run or load
from elsewhere), and answers only GET and HEAD.

## Step 1: build and check the site (on your PC, or anywhere with Python 3)

    python3 -I website/build.py
    website/check.sh

`check.sh` must print `site OK`. It refuses scripts, outside links, SVG and upstream names users must not see.

## Step 2: copy the kit and the site to the server

    scp -r deploy/website administrator@cairnport.veylorah.co.uk:cairnport-web
    scp -r website/site administrator@cairnport.veylorah.co.uk:cairnport-web/site

## Step 3: prepare (once)

    ssh administrator@cairnport.veylorah.co.uk
    cd cairnport-web
    sudo ./cairnport-website.sh prepare

It installs Tor, vanguards and nginx if needed, publishes the site, starts it, and prints the onion address:

    web   http://abcdef...xyz.onion/

That address is public. Put it in `website/settings.py` (and `docs/USER-SAFETY.md`), and in the apps' support
and website links for the release. Running `prepare` again later is safe.

## Step 4: back up the onion key (once)

    sudo ./cairnport-website.sh backup-key

It writes one file to your home folder and prints how to copy it off and delete it. Keep it offline. Whoever
holds this key can run a fake Cairnport website at the real address, so it is as sensitive as a release
signing key. If the server dies, restoring it on the replacement keeps the same address.

## Updating the site

Edit `website/pages/*.html` or `website/settings.py`, run step 1, copy `website/site` again (step 2, second
line; delete the old `cairnport-web/site` first), then:

    sudo ./cairnport-website.sh publish

Every version is kept in `/var/www/cairnport-web/versions` (newest 10) and the switch is atomic. To go back:

    sudo ./cairnport-website.sh rollback

## Day to day

- `sudo ./cairnport-website.sh status`: what runs, the onion, the live version, a page check.
- Logs: `journalctl -u cairnport-web`, `journalctl -u tor@cpweb`.
- After a Tor update: `sudo systemctl restart tor@cpweb`.
- `sudo ./cairnport-website.sh remove` stops and removes the website. It keeps the onion key and the site versions.

## Optional later

- **A vanity address** (starting with `cairn...`) can be made offline with `mkp224o` and copied into
  `/var/lib/tor-instances/cpweb/web` before `prepare`. Users should still check the full address.
- **A clearnet mirror** is deliberately not part of this kit. If one is added, it can send an `Onion-Location`
  header so Tor Browser offers the onion.

## Live markets page

`markets.html` is refreshed every two minutes by `cairnport-web-live.timer` (`live/cairnport-web-live.py`, user
`cairnport-weblive`). It reads only services on this server, over loopback: the Cairnport price node
(`127.0.0.1:8078`, which itself fetches prices over Tor) and, if present, the VEY node's `get_info` (restricted
RPC `127.0.0.1:58089`, else the node's loopback RPC `127.0.0.1:58081`, read-only call only). It fills the `<!--CAIRNPORT-LIVE-->` marker of the published page and writes
`/var/lib/cairnport-web-live/markets.html`; nginx serves that file, or the static copy if it is missing. The
page still has no scripts. On a server without a price node it shows "prices not available".
`prepare` installs it; `status` shows when it last refreshed.

- **VEY price, open offers, trades.** `sudo ./cairnport-website.sh market-api <onion>` points the page at
  Cairnport's market-data API onion (run `./cairnport-box.sh market` on the arbitrator box to start that node and
  print its onion). The page then shows the network's current VEY price (USD, and in BTC and XMR from the coin
  prices), open offers to buy and sell per market, and trades and VEY traded in the last 24 hours. The job reaches
  the onion only through the website's own Tor (`SocksPort 127.0.0.1:9183 OnionTrafficOnly`).
- Until that onion answers, `sudo ./cairnport-website.sh vey-price 5` sets the VEY price shown (USD).
