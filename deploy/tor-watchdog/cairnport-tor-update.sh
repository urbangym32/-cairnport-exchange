#!/usr/bin/env bash
# Moves a Cairnport server from Ubuntu's Tor package to the Tor Project's own (docs/TOR.md), with a way back.
# Needs the watchdog (cairnport-tor-watchdog.sh install) on the server first. Run as root:
#
#   sudo ./cairnport-tor-update.sh update     update Tor, wait until it works, then restart the services that used it;
#                                             goes back by itself if Tor does not work within 15 minutes
#   sudo ./cairnport-tor-update.sh rollback   put the previous Tor package back
#
# Settings (/etc/tor) and onion keys are not changed. Only the tor packages may come from the new repository.
set -euo pipefail
umask 022
KEY=A3C4F0F979CAA22CDBA8F512EE8CBC9E886DDD89
REPO=https://deb.torproject.org/torproject.org
MIN=0.4.9.18
SAVE=/var/lib/cairnport-tor-update
RING=/usr/share/keyrings/deb.torproject.org-keyring.gpg
SRC=/etc/apt/sources.list.d/cairnport-tor.sources
PREF=/etc/apt/preferences.d/cairnport-tor
AUTO=/etc/apt/apt.conf.d/52cairnport-tor
LIB=/usr/local/lib/cairnport
WD=cairnport-tor-watchdog
WAIT=${CAIRNPORT_TEST_WAIT:-900}
export DEBIAN_FRONTEND=noninteractive NEEDRESTART_SUSPEND=1

say() { printf '\n[cairnport] %s\n' "$*"; }
die() { printf '\n[cairnport] ERROR: %s\n' "$*" >&2; exit 1; }
[ "$(id -u)" = 0 ] || die "run this as root (sudo)"
grep -q restart-tor $LIB/$WD.py 2>/dev/null || die "install this version of the watchdog first: ./cairnport-tor-watchdog.sh install"

version() { dpkg-query -W -f='${Version}' "$1" 2>/dev/null || true; }
settings() { find /etc/tor -type f -exec sha256sum {} + | sort | sha256sum; }

tor_works() { # every Cairnport Tor on this server
    local out; out="$(python3 -I $LIB/$WD.py check)"
    printf '%s\n' "$out" | grep '^tor@' || true
    grep -q '^tor@.*: WORKS' <<<"$out" && ! grep -qE '^tor@.*: (NOT WORKING|FAILED)' <<<"$out"
}

wait_works() {
    local end=$((SECONDS + WAIT))
    say "Waiting for Tor to work (up to $((WAIT / 60)) minutes; the first tries often fail)"
    while :; do
        tor_works && return 0
        [ $SECONDS -lt $end ] || return 1
        sleep 15
    done
}

restart_tors() {
    local u
    for u in $(systemctl list-units --type=service --state=active,failed --plain --no-legend 'tor@*' | awk '{print $1}'); do
        u=${u#tor@}; python3 -I $LIB/$WD.py restart-tor "${u%.service}" || say "tor@$u did not restart"
    done
}

remove_repo() { rm -f "${SRC:?}" "${PREF:?}" "${AUTO:?}"; }

put_back() {
    ls "$SAVE"/*.deb >/dev/null 2>&1 || die "no saved Tor package in $SAVE"
    say "Putting the previous Tor back"
    remove_repo
    dpkg --force-confold --force-downgrade -i "$SAVE"/*.deb
    restart_tors
}

services() { # one watchdog round restarts the services that are older than their Tor, a few seconds apart
    say "Restarting the Cairnport services that used the old Tor"
    systemctl start $WD.service
}

reachable() { # arbitrator server only: are its onions back?
    [ -s $LIB/pinned-arbitrators.txt ] || return 0
    say "Checking the arbitrators' onions (up to $((WAIT / 60)) minutes)"
    python3 -I - $LIB/$WD.py $LIB/pinned-arbitrators.txt "$WAIT" <<'PY'
import importlib.util, sys, time
s = importlib.util.spec_from_file_location("wd", sys.argv[1]); wd = importlib.util.module_from_spec(s); s.loader.exec_module(wd)
left = [l.split("|")[0].rsplit(":", 1) for l in open(sys.argv[2]) if l.strip()]
end = time.monotonic() + int(sys.argv[3])
while left:
    for t in list(left):
        if wd.any_ok([(wd.probe_onion, 9050, (t[0], int(t[1])))], 60):
            print(f"port {t[1]} REACHABLE", flush=True)
            left.remove(t)
    if time.monotonic() > end:
        break
    if left:
        time.sleep(15)
for t in left:
    print(f"port {t[1]} NOT reachable yet")
PY
}

cmd_update() {
    . /etc/os-release
    [ "${ID:-}" = ubuntu ] || die "written for Ubuntu"
    local old new pkgs=(tor) p t
    old="$(version tor)"
    [ -n "$old" ] || die "Tor is not installed as a package here"
    [ -z "$(version tor-geoipdb)" ] || pkgs+=(tor-geoipdb)
    say "Tor now: $old"
    if dpkg --compare-versions "$old" ge $MIN; then say "Already $MIN or newer; nothing to do"; return; fi

    say "Saving the current package and settings in $SAVE (the way back)"
    t="$(mktemp -d)"; chmod 0755 "$t"
    install -d -m 0700 "$SAVE"
    apt-get update -q
    for p in "${pkgs[@]}"; do (cd "$t" && apt-get download -q "$p=$(version "$p")") || die "cannot save the current $p package; nothing was changed"; done
    rm -f "${SAVE:?}"/*.deb
    mv "$t"/*.deb "$SAVE"/
    (umask 077; tar -C / -czf "$SAVE/etc-tor-$(date -u +%Y%m%dT%H%M%SZ).tar.gz" etc/tor)

    say "Adding the Tor Project's signed package repository, for the tor packages only"
    command -v gpg >/dev/null || apt-get install -y -q gnupg
    curl -fsS -o "$t/key.asc" "$REPO/$KEY.asc" || die "cannot download the signing key; nothing was changed"
    [ "$(gpg --show-keys --with-colons "$t/key.asc" | awk -F: '$1=="fpr"{print $10; exit}')" = $KEY ] || die "wrong signing key; nothing was changed"
    gpg --batch --yes --dearmor -o "$t/key.gpg" "$t/key.asc"
    # from here until Tor is replaced, any failure removes the repository again
    trap 'remove_repo; say "Stopped before Tor was changed"' EXIT
    install -m 0644 "$t/key.gpg" $RING
    printf 'Types: deb\nURIs: %s/\nSuites: %s\nComponents: main\nArchitectures: %s\nSigned-By: %s\n' \
        $REPO "$VERSION_CODENAME" "$(dpkg --print-architecture)" $RING > $SRC
    printf 'Package: *\nPin: origin deb.torproject.org\nPin-Priority: -1\n\nPackage: tor tor-geoipdb\nPin: origin deb.torproject.org\nPin-Priority: 990\n' > $PREF
    apt-get update -q
    new="$(apt-cache policy tor | awk '/Candidate:/{print $2}')"
    dpkg --compare-versions "$new" ge $MIN || die "the repository offers Tor $new, expected $MIN or newer"
    local opts=(-y -q --no-install-recommends -o Dpkg::Options::=--force-confdef -o Dpkg::Options::=--force-confold)
    local plan; plan="$(apt-get -s "${opts[@]}" install "${pkgs[@]}")"
    ! grep -E '^(Inst|Remv) ' <<<"$plan" | grep -vE '^Inst (tor|tor-geoipdb) ' || die "the update would change other packages (above)"
    apt-get "${opts[@]}" --download-only install "${pkgs[@]}"

    say "Updating Tor $old to $new. Everything that uses Tor on this server is offline for some minutes."
    trap 'systemctl start $WD.timer; say "Something failed. Way back: sudo $0 rollback"' EXIT
    systemctl stop $WD.timer $WD.service
    local before; before="$(settings)"
    apt-get "${opts[@]}" install "${pkgs[@]}"
    [ "$(settings)" = "$before" ] || say "NOTE: a file in /etc/tor changed; the old copy is in $SAVE"
    restart_tors
    if ! wait_works; then
        say "Tor $new does not work after $((WAIT / 60)) minutes"
        put_back
        wait_works || say "The previous Tor does not work yet either; the watchdog goes on trying"
        services
        trap 'systemctl start $WD.timer' EXIT
        die "the update was undone; Tor is $(version tor) again"
    fi
    # later Tor security releases arrive by themselves; the watchdog restarts the services after each
    printf 'Unattended-Upgrade::Allowed-Origins { "TorProject:%s"; };\n' "$VERSION_CODENAME" > $AUTO
    services
    trap 'systemctl start $WD.timer' EXIT
    reachable
    say "Tor is $(version tor). Way back: sudo $0 rollback"
}

cmd_rollback() {
    trap 'systemctl start $WD.timer' EXIT
    systemctl stop $WD.timer $WD.service
    put_back
    wait_works || say "Tor does not work yet; the watchdog goes on trying"
    services
    reachable
    say "Tor is $(version tor) again"
}

case "${1:-}" in
    update) cmd_update ;;
    rollback) cmd_rollback ;;
    *) die "usage: $0 update | rollback" ;;
esac
