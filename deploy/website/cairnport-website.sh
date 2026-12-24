#!/usr/bin/env bash
# Cairnport website kit: serve the static Cairnport website as a Tor onion service on an Ubuntu server.
# See deploy/website/README.md. Run as root (sudo) from this folder:
#
#   sudo ./cairnport-website.sh prepare              packages, user, own Tor (tor@cpweb), nginx unit; prints the onion
#   sudo ./cairnport-website.sh publish [--site DIR] check the site, copy it in as a new version, switch to it
#   sudo ./cairnport-website.sh rollback             go back to the version published before the current one
#   sudo ./cairnport-website.sh status               what runs, the onion, the live version, a page check
#   sudo ./cairnport-website.sh market-api ONION     show open offers and trade counts from this market-data onion
#   sudo ./cairnport-website.sh vey-price USD        VEY price shown until the market-data onion answers
#   sudo ./cairnport-website.sh backup-key           copy the onion key to one file to take off the server
#   sudo ./cairnport-website.sh remove               stop and remove the website (onion key and versions are kept)
#
# It never touches other services: its own user (cairnport-web), its own Tor instance (tor@cpweb), its
# own nginx unit (cairnport-web.service; the system's nginx.service and its sites are left as they are),
# and its own folders (/etc/cairnport/web, /var/www/cairnport-web). It listens on 127.0.0.1:8088 only.
# It works next to the seed/price node kit (deploy/servers) and shares nothing with it but the
# vanguards unit template, which is the same file.
set -euo pipefail
umask 022

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
FILES="$HERE/files"
ETC=/etc/cairnport
WEBETC=$ETC/web
WWW=/var/www/cairnport-web
WEB_PORT=8088
TOR_CONTROL=9182
INSTANCE=cpweb
HSDIR=/var/lib/tor-instances/$INSTANCE/web
MIN_TOR=0.4.8.1         # onion-service proof of work

say()  { printf '\n[cairnport-web] %s\n' "$*"; }
die()  { printf '\n[cairnport-web] ERROR: %s\n' "$*" >&2; exit 1; }
need_root() { [ "$(id -u)" = 0 ] || die "run this with sudo"; }

version_ge() { [ "$(printf '%s\n%s\n' "$2" "$1" | sort -V | head -n1)" = "$2" ]; }

install_if_changed() { # 0 if changed
    if [ -f "$2" ] && cmp -s "$1" "$2"; then return 1; fi
    install -m 0644 "$1" "$2"
    return 0
}

port_check() { # port_check PORT WHO: free, or held by our own unit WHO
    local owner
    owner="$(ss -Hltn "sport = :$1" 2>/dev/null || true)"
    [ -z "$owner" ] && return 0
    systemctl is-active --quiet "$2" && return 0
    die "port $1 is already used by another program on this server: $(ss -Hltnp "sport = :$1" || true)"
}

install_packages() {
    export DEBIAN_FRONTEND=noninteractive
    local fresh_nginx=0
    dpkg-query -W -f='${Status}' nginx 2>/dev/null | grep -q 'install ok installed' || fresh_nginx=1
    apt-get update -q
    if [ $fresh_nginx = 1 ]; then
        # Ubuntu starts the stock nginx.service on port 80 when nginx is installed. Stop that from
        # happening for this one install (policy-rc.d), so nothing else on the server is disturbed.
        [ -e /usr/sbin/policy-rc.d ] && die "/usr/sbin/policy-rc.d already exists; install nginx by hand first (apt-get install nginx), then disable nginx.service if you do not use it, and run prepare again"
        printf '#!/bin/sh\nexit 101\n' > /usr/sbin/policy-rc.d
        chmod 0755 /usr/sbin/policy-rc.d
        trap 'rm -f /usr/sbin/policy-rc.d' EXIT
    fi
    say "Installing packages (tor, vanguards, nginx)"
    apt-get install -y -q tor vanguards nginx curl
    if [ $fresh_nginx = 1 ]; then
        rm -f /usr/sbin/policy-rc.d
        trap - EXIT
        # this kit does not use the stock nginx.service; leave it installed but off
        systemctl disable --now nginx.service >/dev/null 2>&1 || true
        say "nginx was new on this server: the stock nginx.service is left disabled (the website uses cairnport-web.service)"
    fi
    local tv
    tv="$(tor --version | head -n1 | sed -E 's/^Tor version ([0-9.]+).*/\1/')"
    tv="${tv%.}"
    version_ge "$tv" "$MIN_TOR" || die "Tor $tv is too old (need $MIN_TOR or newer)"
    tor --list-modules | grep -q '^pow: yes' || die "this Tor was built without onion-service proof of work"
}

cmd_prepare() {
    need_root
    . /etc/os-release
    [ "${ID:-}" = ubuntu ] || die "this kit is written for Ubuntu (found ${ID:-unknown})"
    install_packages

    say "Checking that the website's ports are free (127.0.0.1:$WEB_PORT, Tor control $TOR_CONTROL)"
    port_check "$WEB_PORT" cairnport-web
    port_check "$TOR_CONTROL" "tor@$INSTANCE"
    port_check 9183 "tor@$INSTANCE"

    say "Creating the cairnport-web user and folders"
    if ! id cairnport-web >/dev/null 2>&1; then
        useradd --system --no-create-home --home-dir /nonexistent --shell /usr/sbin/nologin --user-group cairnport-web
    fi
    install -d -m 0755 "$ETC" "$WEBETC" "$WWW" "$WWW/versions"
    install -m 0644 "$FILES/nginx.conf" "$WEBETC/nginx.conf"
    install -m 0644 "$FILES/cairnport-web.service" /etc/systemd/system/
    # same file as deploy/servers ships; installing it again changes nothing
    install -m 0644 "$FILES/cairnport-vanguards@.service" /etc/systemd/system/
    systemctl daemon-reload

    if [ ! -e "$WWW/current" ]; then
        say "No website published yet: publishing the copy that came with this kit"
        local bundled
        bundled="$(find_site "")" || exit 1
        cmd_publish_inner "$bundled"
    fi

    say "Starting the website (cairnport-web.service, 127.0.0.1:$WEB_PORT only)"
    systemctl enable cairnport-web.service
    systemctl restart cairnport-web.service

    say "Setting up the live markets page (refreshed every two minutes from this server's price node)"
    if ! id cairnport-weblive >/dev/null 2>&1; then
        useradd --system --no-create-home --home-dir /nonexistent --shell /usr/sbin/nologin --user-group cairnport-weblive
    fi
    install -d -m 0755 /opt/cairnport /opt/cairnport/web-live
    install -m 0755 "$HERE/live/cairnport-web-live.py" /opt/cairnport/web-live/cairnport-web-live.py
    install -d -o cairnport-weblive -g cairnport-weblive -m 0755 /var/lib/cairnport-web-live
    install -m 0644 "$FILES/cairnport-web-live.service" "$FILES/cairnport-web-live.timer" /etc/systemd/system/
    systemctl daemon-reload
    systemctl enable --now cairnport-web-live.timer
    systemctl start cairnport-web-live.service || say "WARNING: first live refresh failed (journalctl -u cairnport-web-live)"

    say "Starting Cairnport's own Tor for the website (tor@$INSTANCE)"
    # tor@.service needs the instance user (_tor-cpweb) as well as the folder; create both whenever either is
    # missing (tor-instance-create keeps an existing torrc, so this is safe to repeat)
    if [ ! -d "/etc/tor/instances/$INSTANCE" ] || ! id "_tor-$INSTANCE" >/dev/null 2>&1; then
        tor-instance-create "$INSTANCE"
    fi
    id "_tor-$INSTANCE" >/dev/null 2>&1 || die "tor-instance-create did not create the user _tor-$INSTANCE"
    systemctl reset-failed "tor@$INSTANCE.service" 2>/dev/null || true
    printf 'CONTROL_PORT=%s\n' "$TOR_CONTROL" > "$ETC/vanguards-$INSTANCE.env"
    if install_if_changed "$FILES/torrc.$INSTANCE" "/etc/tor/instances/$INSTANCE/torrc"; then
        systemctl enable "tor@$INSTANCE.service"
        systemctl restart "tor@$INSTANCE.service"
    else
        systemctl enable --now "tor@$INSTANCE.service"
    fi
    systemctl enable --now "cairnport-vanguards@$INSTANCE.service"

    local _
    for _ in $(seq 1 60); do [ -s "$HSDIR/hostname" ] && break; sleep 2; done
    [ -s "$HSDIR/hostname" ] || die "Tor did not create $HSDIR/hostname (see: journalctl -u tor@$INSTANCE)"
    printf 'web   http://%s/\n' "$(cat "$HSDIR/hostname")" > "$WEBETC/onion.txt"
    chmod 0644 "$WEBETC/onion.txt"
    say "Done. The website's onion address (public, give it out freely):"
    cat "$WEBETC/onion.txt"
    say "Next: 'sudo ./cairnport-website.sh backup-key', and keep that file somewhere safe off this server."
}

find_site() { # find_site DIR_OR_EMPTY: prints the folder with the built site
    local d
    if [ -n "$1" ]; then
        # an explicit --site must be right: never fall back to the bundled copy (Codex review)
        [ -f "$1/index.html" ] || die "--site $1 has no index.html"
        (cd "$1" && pwd); return 0
    fi
    for d in "$HERE/site" "$HERE/../../website/site"; do
        [ -f "$d/index.html" ] && { (cd "$d" && pwd); return 0; }
    done
    die "no built site found (give --site DIR, or copy website/site next to this script as ./site)"
}

# Pages, styles and pictures, plus the release files the download page serves (installers, sums, signatures)
SITE_TYPES=( -name '*.html' -o -name '*.css' -o -name '*.png' -o -name '*.jpg' -o -name '*.webp'
             -o -name '*.txt' -o -name '*.minisig' -o -name '*.asc' -o -name '*.sig'
             -o -name '*.exe' -o -name '*.msi' -o -name '*.dmg' -o -name '*.AppImage' -o -name '*.deb'
             -o -name '*.rpm' -o -name '*.zip' -o -name '*.tar.gz' -o -name '*.jar' )

check_site() { # refuse anything that would run code or load from elsewhere (same rules as website/check.sh)
    local d="$1"
    if find "$d" -type l | grep -q .; then die "the site folder contains symlinks"; fi
    if find "$d" -type f ! \( "${SITE_TYPES[@]}" \) | grep -q .; then
        find "$d" -type f ! \( "${SITE_TYPES[@]}" \) >&2
        die "the site has files of a kind it should not (above)"
    fi
    if grep -r -l -i -E '<script|javascript:|<iframe|<form|<svg|<object|<embed' "$d" --include='*.html' >&2; then
        die "the site has scripts or active content (files above)"
    fi
    if grep -r -l -i -E '(src|href)="(https?:)?//' "$d" --include='*.html' --include='*.css' >&2; then
        die "the site loads or links to another site (files above); the onion site links only to itself"
    fi
    if grep -r -l -i -E 'haveno' "$d" --include='*.html' >&2; then
        die "the site shows an upstream project name users must not see (files above)"
    fi
}

cmd_publish_inner() { # cmd_publish_inner SITE_DIR
    local src="$1" id dest
    # never copy from an empty or wrong path (an empty one would mean "/")
    { [ -n "$src" ] && [ "$src" != / ] && [ -f "$src/index.html" ]; } || die "no site to publish at '$src'"
    check_site "$src"
    id="$(cd "$src" && find . -type f -print0 | sort -z | xargs -0 sha256sum | sha256sum | cut -c1-16)"
    dest="$WWW/versions/$(date -u +%Y%m%dT%H%M%SZ)-$id"
    if ls -d "$WWW"/versions/*-"$id" >/dev/null 2>&1; then
        dest="$(ls -d "$WWW"/versions/*-"$id" | tail -n1)"
        say "This exact site is already stored as $(basename "$dest")"
    else
        install -d -m 0755 "$dest.tmp"
        cp -R --no-preserve=ownership,mode "$src"/. "$dest.tmp"/
        chown -R root:root "$dest.tmp"
        find "$dest.tmp" -type d -exec chmod 0755 {} +
        find "$dest.tmp" -type f -exec chmod 0644 {} +
        mv "$dest.tmp" "$dest"
    fi
    if [ "$(readlink -f "$WWW/current" 2>/dev/null || true)" = "$(readlink -f "$dest")" ]; then
        say "Already live: $(basename "$dest")"
        return 0
    fi
    if [ -L "$WWW/current" ]; then ln -sfn "$(readlink "$WWW/current")" "$WWW/previous"; fi
    ln -sfn "$dest" "$WWW/current.new"
    mv -T "$WWW/current.new" "$WWW/current"     # atomic switch: visitors never see a half-copied site
    say "Live version: $(basename "$dest")"
}

cmd_publish() {
    need_root
    local site=""
    while [ $# -gt 0 ]; do
        case "$1" in
            --site) site="$2"; shift ;;
            *) die "unknown option for publish: $1" ;;
        esac
        shift
    done
    [ -d "$WWW/versions" ] || die "run 'prepare' first"
    local src
    src="$(find_site "$site")" || exit 1     # die inside $(...) only ends the subshell
    cmd_publish_inner "$src"
    systemctl start cairnport-web-live.service 2>/dev/null || true
    # keep the newest 10 versions (and whatever current and previous point at)
    local keep cur prev v
    cur="$(readlink -f "$WWW/current")"; prev="$(readlink -f "$WWW/previous" 2>/dev/null || true)"
    keep="$(ls -1d "$WWW"/versions/* | sort | tail -n 10)"
    for v in "$WWW"/versions/*; do
        [ "$v" = "$cur" ] || [ "$v" = "$prev" ] || grep -qxF "$v" <<<"$keep" || rm -rf -- "$v"
    done
}

cmd_rollback() {
    need_root
    [ -L "$WWW/previous" ] || die "there is no previous version to go back to"
    local prev cur
    prev="$(readlink "$WWW/previous")"; cur="$(readlink "$WWW/current")"
    ln -sfn "$prev" "$WWW/current.new" && mv -T "$WWW/current.new" "$WWW/current"
    ln -sfn "$cur" "$WWW/previous"
    say "Live version: $(basename "$prev") (run rollback again to undo)"
}

cmd_status() {
    local s
    for s in cairnport-web "tor@$INSTANCE" "cairnport-vanguards@$INSTANCE"; do
        printf '  %-32s %s\n' "$s" "$(systemctl is-active "$s" 2>/dev/null || true)"
    done
    [ -f "$WEBETC/onion.txt" ] && { echo; cat "$WEBETC/onion.txt"; }
    [ -f "$WEBETC/market-api.txt" ] && echo "market data from  $(cat "$WEBETC/market-api.txt")"
    [ -L "$WWW/current" ] && echo "live  $(basename "$(readlink "$WWW/current")")"
    echo
    local code
    code="$(curl -s -o /dev/null -w '%{http_code}' --max-time 5 "http://127.0.0.1:$WEB_PORT/" || true)"
    echo "Home page on 127.0.0.1:$WEB_PORT: HTTP $code (should be 200)"
    if [ -f /var/lib/cairnport-web-live/markets.html ]; then
        echo "Live markets page: last refreshed $(( ($(date +%s) - $(stat -c %Y /var/lib/cairnport-web-live/markets.html)) / 60 )) min ago (timer: $(systemctl is-active cairnport-web-live.timer 2>/dev/null || true))"
    else
        echo "Live markets page: not written yet (journalctl -u cairnport-web-live)"
    fi
    if ss -Hltn "sport = :$WEB_PORT" | grep -v -E '127\.0\.0\.1:' | grep -q .; then
        echo "WARNING: something listens on port $WEB_PORT on an address other than 127.0.0.1"
    fi
    echo "To check it over Tor, open the onion address above in Tor Browser (Safest setting is fine)."
}

cmd_backup_key() {
    need_root
    [ -d "$HSDIR" ] || die "no website onion key on this server yet"
    local owner="${SUDO_USER:-root}" home out
    home="$(getent passwd "$owner" | cut -d: -f6)"
    out="$home/cairnport-web-onion-key-$(hostname)-$(date -u +%Y%m%d).tar"
    (umask 077; tar -C / -cf "$out" "${HSDIR#/}")
    chown "$owner": "$out"; chmod 0600 "$out"
    say "Onion key written to $out (readable only by $owner)"
    echo "From your PC, copy it to an offline place (USB stick, password manager):"
    echo "    scp $owner@<this server>:$(basename "$out") ."
    echo "then delete it here:  shred -u $out"
    echo "Whoever holds this key can run a fake Cairnport website at the real address. Never put it on another server"
    echo "unless that server replaces this one."
}

cmd_market_api() { # cmd_market_api ONION: the market-data API onion the live markets page reads
    need_root
    local h="${1:-}"
    h="${h#http://}"; h="${h%%/*}"; h="$(printf '%s' "$h" | tr '[:upper:]' '[:lower:]')"
    [[ "$h" =~ ^[a-z2-7]{56}\.onion(:[0-9]{1,5})?$ ]] || die "give the market-data onion, e.g. abc...xyz.onion (from 'cairnport-box.sh market')"
    install -d -m 0755 "$WEBETC"
    printf '%s\n' "$h" > "$WEBETC/market-api.txt"
    chmod 0644 "$WEBETC/market-api.txt"
    say "Market-data onion set. Refreshing the live markets page (the first onion connection can take a minute)"
    systemctl start cairnport-web-live.service || say "WARNING: refresh failed (journalctl -u cairnport-web-live)"
}

cmd_vey_price() { # cmd_vey_price USD: the network's current VEY price, shown while no market-data onion answers
    need_root
    [[ "${1:-}" =~ ^[0-9]{1,6}(\.[0-9]{1,8})?$ ]] || die "give the VEY price in US dollars, e.g. 5"
    install -d -m 0755 "$WEBETC"
    printf '%s\n' "$1" > "$WEBETC/vey-usd.txt"
    chmod 0644 "$WEBETC/vey-usd.txt"
    systemctl start cairnport-web-live.service || say "WARNING: refresh failed (journalctl -u cairnport-web-live)"
    say "VEY price on the live markets page: $1 USD"
}

cmd_remove() {
    need_root
    systemctl disable --now cairnport-web-live.timer "cairnport-vanguards@$INSTANCE.service" "tor@$INSTANCE.service" cairnport-web.service 2>/dev/null || true
    rm -f /etc/systemd/system/cairnport-web.service /etc/systemd/system/cairnport-web-live.service /etc/systemd/system/cairnport-web-live.timer "$ETC/vanguards-$INSTANCE.env"
    systemctl daemon-reload
    say "Website stopped and removed. Kept: the onion key ($HSDIR), the site versions ($WWW), nginx and Tor packages."
    say "To publish again later at the same address: sudo ./cairnport-website.sh prepare"
}

case "${1:-}" in
    prepare) shift; cmd_prepare "$@" ;;
    publish) shift; cmd_publish "$@" ;;
    rollback) cmd_rollback ;;
    status) cmd_status ;;
    market-api) shift; cmd_market_api "$@" ;;
    vey-price) shift; cmd_vey_price "$@" ;;
    backup-key) need_root; cmd_backup_key ;;
    remove) cmd_remove ;;
    *) sed -n '2,15p' "$0"; exit 1 ;;
esac
