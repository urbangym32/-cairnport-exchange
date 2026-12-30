#!/usr/bin/env python3
"""Cairnport Tor watchdog: restarts a Tor that is running but no longer works. See README.md in this folder.

    cairnport-tor-watchdog.py run      one round (the timer runs this every 5 minutes)
    cairnport-tor-watchdog.py check    show what works now; changes nothing
    cairnport-tor-watchdog.py repair   restart now each Cairnport Tor that does not work or whose circuit history is spoiled
    cairnport-tor-watchdog.py restart-tor NAME   restart one Tor, clearing a spoiled circuit history first
    cairnport-tor-watchdog.py load     count for a minute which onion uses which circuits; changes nothing

A Tor counts as stuck only when every probe through it fails, in 3 rounds in a row, while the server itself is online.
After a Tor restart (by this program, a package update or a person) it also restarts the Cairnport services whose
onions lived in the old Tor process: they register them once, at start, and never again. And it checks those services'
own onions, and restarts one whose onion stays unreachable while Tor works.
On the seed, price and website servers the onions are in Tor's settings. There it tests that each onion answers, that
the program behind it answers, and that the price node has prices, and restarts the part that does not work.
"""
import json, os, queue, random, re, signal, socket, struct, subprocess, sys, threading, time, urllib.request

STATE_DIR = "/var/lib/cairnport-tor-watchdog"
FAILS_NEEDED = 3            # bad rounds in a row before a restart
OWN_FAILS_NEEDED = 4        # rounds in a row in which a service's own onion does not answer, before that service restarts
OWN_GRACE = 1200            # a service younger than this may still be starting or announcing its onion
GRACE = 600                 # a Tor younger than this is still warming up; onions took minutes on arb1
MAX_GAP = 1800              # bad rounds further apart than this do not add up
BACKOFF_FIRST, BACKOFF_MAX = 3600, 12 * 3600   # least time between two restarts: 1 h, 2 h, 4 h, 8 h, 12 h
# The price node's Tor carries only the price node. Without prices there is nothing to interrupt, so it never waits longer.
BACKOFF_CAP = {"cpprice": 3600}
BACKOFF_RESET = 24 * 3600   # a day without a restart starts the back-off again
WAIT_HEALTHY, WAIT_STEP = 600, 30
STALE_MARGIN = 10           # seconds; a service started together with Tor (boot) registers after Tor is up
KEEP_REPORTS = 20
SPOILED_MIN, SPOILED_SHARE = 100, 0.9    # circuit history: this many entries, this share of them abandoned

# Cairnport's own Tor instances (deploy/servers, deploy/website) and the arbitrator server's system Tor.
INSTANCES = {
    "default": {"socks": 9050, "control": 9051, "cookie": "/run/tor/control.authcookie"},
    "cparb": {"socks": 9190, "control": 9191},      # the exchange services' own Tor (cairnport-own-tor.sh)
    "cpseed": {"socks": 9160, "control": 9161},
    "cpprice": {"dns": 9171, "control": 9172},      # no SOCKS port: its traffic is exits only
    "cpweb": {"socks": 9183, "control": 9182},
}
# The program behind the onion that is in a Tor's own settings.
SERVED = {"cpseed": "cairnport-seed.service", "cpprice": "cairnport-price.service", "cpweb": "cairnport-web.service"}
PRICES = "http://127.0.0.1:8078/getAllMarketPrices"
TORRC = "/etc/tor/instances/{}/torrc"
# Independent onions: two well-known ones and Cairnport's own (public, ../servers/ONIONS.md). One answer is enough.
ONIONS = [
    ("2gzyxa5ihm7nsggfxnu52rck2vv4rvmdlkiu3zzui5du4xyclen53wid.onion", 80),
    ("duckduckgogg42xjoc72x3sjasowoarfbgcmvfimaftt6twagswzczad.onion", 443),
    ("gopwyxkt5tk2f45dmvbtkuuuoeryk3erorjpclp7fdz2ntlageok4nad.onion", 80),
    ("2yje6bpot7ilu45chactrff4etag23wycki6ga5fn7327euowlpfiiqd.onion", 2002),
    ("ia5m3lvrp3vgs2lktdpqr6agcb53dxzfjgfpjzcf2r6uygnjx7cvrbqd.onion", 2002),
    ("likkwybn7z7ij3ent2b56xk3iiswedeemomoeu65nfrefcxlj6hd3tad.onion", 2002),
]
LABELS = {  # for `load`; the public onions of ../servers/ONIONS.md and the two well-known ones above
    "gopwyxkt5tk2f45dmvbtkuuuoeryk3erorjpclp7fdz2ntlageok4nad": "Cairnport price node 1",
    "pm5oox6vl4dgdmc2usww6pav6hw3coqanu3pal5fb5zrybjwu6suz7yd": "Cairnport price node 2",
    "2yje6bpot7ilu45chactrff4etag23wycki6ga5fn7327euowlpfiiqd": "Cairnport seed 1",
    "ia5m3lvrp3vgs2lktdpqr6agcb53dxzfjgfpjzcf2r6uygnjx7cvrbqd": "Cairnport seed 2",
    "likkwybn7z7ij3ent2b56xk3iiswedeemomoeu65nfrefcxlj6hd3tad": "Cairnport seed 3",
    "2gzyxa5ihm7nsggfxnu52rck2vv4rvmdlkiu3zzui5du4xyclen53wid": "torproject.org (this check's test)",
    "duckduckgogg42xjoc72x3sjasowoarfbgcmvfimaftt6twagswzczad": "DuckDuckGo (this check's test)",
}
NAMES = ["www.torproject.org", "www.debian.org", "api.kraken.com", "www.wikipedia.org"]
# Tor's directory authorities. Used only to tell "Tor is stuck" from "the server is offline": a bare TCP connect to
# addresses every Tor connects to anyway, so it shows nothing new to anyone watching.
AUTHORITIES = [("193.23.244.244", 443), ("45.66.35.11", 443), ("216.218.219.41", 443), ("131.188.40.189", 443),
               ("199.58.81.140", 443), ("91.223.231.13", 443), ("204.13.164.118", 443), ("217.196.147.77", 443)]


def log(msg):
    print(msg, flush=True)


def sh(*args, timeout=180):
    try:
        return subprocess.run(args, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(args, 124, "", "timed out")


# --- probes ---------------------------------------------------------------------------------------------------------

def read_exact(s, n):
    b = b""
    while len(b) < n:
        c = s.recv(n - len(b))
        if not c:
            raise OSError("closed")
        b += c
    return b


def probe_onion(port, target, timeout):
    """True if Tor connected to the onion. A fresh SOCKS login each time, so no old circuit can answer for a dead Tor."""
    host, dport = target[0].encode(), target[1]
    end = time.monotonic() + timeout
    with socket.create_connection(("127.0.0.1", port), timeout=5) as s:
        s.settimeout(5)
        s.sendall(b"\x05\x01\x02")
        if read_exact(s, 2) != b"\x05\x02":
            return False
        login = os.urandom(8).hex().encode()
        s.sendall(b"\x01" + bytes([len(login)]) + login + b"\x01x")
        if read_exact(s, 2)[1] != 0:
            return False
        s.sendall(b"\x05\x01\x00\x03" + bytes([len(host)]) + host + struct.pack(">H", dport))
        s.settimeout(max(1, end - time.monotonic()))
        return read_exact(s, 2)[1] == 0


def probe_dns(port, name, timeout):
    """True if Tor's DNSPort looked the name up, which takes a working exit circuit."""
    qid = os.urandom(2)
    q = qid + b"\x01\x00\x00\x01\x00\x00\x00\x00\x00\x00"
    q += b"".join(bytes([len(p)]) + p.encode() for p in name.split(".")) + b"\x00\x00\x01\x00\x01"
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.settimeout(timeout)
        s.connect(("127.0.0.1", port))
        s.send(q)
        r = s.recv(2048)
    return len(r) >= 12 and r[:2] == qid and r[3] & 15 == 0 and struct.unpack(">H", r[6:8])[0] > 0


def probe_tcp(addr, timeout):
    with socket.create_connection(addr, timeout=timeout):
        return True


def any_ok(jobs, timeout):
    """Runs (function, args...) jobs together; the first that returns True, else None."""
    q = queue.Queue()

    def one(job):
        try:
            q.put((job, bool(job[0](*job[1:], timeout))))
        except (OSError, ValueError, IndexError):
            q.put((job, False))
    for j in jobs:
        threading.Thread(target=one, args=(j,), daemon=True).start()
    end = time.monotonic() + timeout + 10
    for _ in jobs:
        try:
            job, ok = q.get(timeout=max(0.1, end - time.monotonic()))
        except queue.Empty:
            return None
        if ok:
            return job
    return None


def tor_works(name, quick=45, full=90):
    """Two targets first; only if both fail, all of them with more time. Returns the target that answered, or None."""
    c = INSTANCES[name]
    if "dns" in c:
        jobs = [(probe_dns, c["dns"], n) for n in NAMES]
    else:
        jobs = [(probe_onion, c["socks"], t) for t in ONIONS]
    hit = any_ok(random.sample(jobs, 2), quick) or any_ok(jobs, full)
    if not hit:
        return None
    return hit[2] if isinstance(hit[2], str) else hit[2][0]


def server_online():
    return any_ok([(probe_tcp, a) for a in AUTHORITIES], 10) is not None


# --- systemd --------------------------------------------------------------------------------------------------------

def show(unit):
    r = sh("systemctl", "show", unit, "-p", "LoadState,ActiveState,UnitFileState,ExecMainStartTimestampMonotonic,"
           "InactiveEnterTimestampMonotonic,ExecStart")
    d = dict(line.split("=", 1) for line in r.stdout.splitlines() if "=" in line)
    for key, prop in ("started", "ExecMainStartTimestampMonotonic"), ("stopped", "InactiveEnterTimestampMonotonic"):
        try:
            d[key] = int(d.get(prop, "0")) / 1e6
        except ValueError:
            d[key] = 0.0
    return d


def dependents(control_port):
    """Running Cairnport services that register their onion over this Tor's control port: {unit: start time}.

    The seed node is not one of them: its onion is in Tor's own settings (--hiddenServiceAddress), and systemd
    restarts it with its Tor (Requires=).
    """
    r = sh("systemctl", "list-units", "--type=service", "--state=active,activating", "--plain", "--no-legend", "cairnport-*")
    out = {}
    for unit in (line.split()[0] for line in r.stdout.splitlines() if line.strip()):
        d = show(unit)
        cmd = d.get("ExecStart", "")
        if re.search(rf"--torControlPort={control_port}(?!\d)", cmd) and "--hiddenServiceAddress" not in cmd and d["started"] > 0:
            out[unit] = d["started"]
    return out


def own_onion(unit):
    """(onion, port) of a running service, from the identity file it writes each time Tor has announced its onion."""
    m = re.search(r"--appDataDir=(\S+)", show(unit).get("ExecStart", ""))
    try:
        with open(os.path.join(m[1], "cairnport-arbitrator-identity-VEY_MAINNET.txt")) as f:
            m = re.match(r"([a-z2-7]{56}\.onion):(\d+)\|", f.read())
        return m[1], int(m[2])
    except (OSError, TypeError):
        return None


def own_onions(name, units, timeout=90):
    """{unit: True, False, or None if its onion is not known}, tested at the same time through the same Tor."""
    out = {}

    def one(u):
        t = own_onion(u)
        out[u] = t and any_ok([(probe_onion, INSTANCES[name]["socks"], t)], timeout) is not None
    ts = [threading.Thread(target=one, args=(u,), daemon=True) for u in units]
    for t in ts:
        t.start()
    for t in ts:
        t.join(timeout + 30)
    return out


def stale(name, tor_started):
    return sorted(u for u, t in dependents(INSTANCES[name]["control"]).items() if t < tor_started - STALE_MARGIN)


def watched():
    for name in INSTANCES:
        d = show(f"tor@{name}")
        if d.get("ActiveState") not in ("active", "failed"):
            continue                # not on this server, being started, or stopped by someone on purpose
        # The system Tor belongs to other programs (VEY) on the seed and price servers: watched only where
        # Cairnport services use it, or did before they got their own (its Bitcoin and Monero nodes still do).
        if name == "default" and not dependents(INSTANCES[name]["control"]) \
                and show("tor@cparb").get("ActiveState") != "active":
            continue
        yield name, d


def restart_stale(name):
    """Restarts services older than their Tor. Their onions are gone, so nobody can reach them: nothing is cut off."""
    units = stale(name, show(f"tor@{name}")["started"])
    for i, unit in enumerate(units):
        if i:
            time.sleep(20)          # not all Java starts at once
        log(f"{unit} started before the current tor@{name}, so its onion is gone: restarting it")
        r = sh("systemctl", "try-restart", "--no-block", unit)
        if r.returncode:
            log(f"{unit}: restart failed: {r.stderr.strip()}")
    return units


def check_own_onions(name, st):
    """Tor works, but does each service's own onion? One that stays unreachable is restarted, with the same back-off."""
    if "socks" not in INSTANCES[name]:
        return
    now, mono, own = time.time(), time.monotonic(), st.setdefault("own", {})
    units = [u for u, t in dependents(INSTANCES[name]["control"]).items() if mono - t > OWN_GRACE]
    for unit, ok in sorted(own_onions(name, units).items()):
        o = own.setdefault(unit, {})
        if o.get("restarts") and now - o.get("last_restart", 0) > BACKOFF_RESET:
            o["restarts"] = 0
        if ok or ok is None:
            if o.get("fails"):
                log(f"{unit}: its onion answers again")
            o["fails"] = 0
            if ok:
                o["last_ok"] = now
            continue
        o["fails"] = (o.get("fails", 0) if now - o.get("last_fail", 0) < MAX_GAP else 0) + 1
        o["last_fail"] = now
        log(f"{unit}: Tor works, but its own onion does not answer (round {o['fails']} of {OWN_FAILS_NEEDED})")
        if o["fails"] < OWN_FAILS_NEEDED or backoff_left(o, now):
            continue
        if not o.get("last_ok"):
            log(f"{unit}: this test has never worked for it, so the test may be wrong; not restarting")
            continue
        o.update(fails=0, restarts=o.get("restarts", 0) + 1, last_restart=now)
        log(f"restarting {unit}")
        sh("systemctl", "try-restart", "--no-block", unit)


def bad_round(st, key, what, now, name, needed=OWN_FAILS_NEEDED):
    """Counts bad rounds in a row for one test in st[key]. True when it is time to restart what the test is about."""
    o = st.setdefault(key, {})
    if o.get("restarts") and now - o.get("last_restart", 0) > BACKOFF_RESET:
        o["restarts"] = 0
    o["fails"] = (o.get("fails", 0) if now - o.get("last_fail", 0) < MAX_GAP else 0) + 1
    o["last_fail"] = now
    log(f"{what} (round {o['fails']} of {needed})")
    if o["fails"] < needed:
        return False
    left = backoff_left(o, now, name)
    if left:
        log(f"restarted {o['restarts']} time(s) lately; next restart in {int(left // 60) + 1} minutes at the earliest")
        return False
    if not o.get("last_ok"):
        log("this test has never worked on this server, so the test may be wrong; not restarting")
        return False
    o.update(fails=0, restarts=o.get("restarts", 0) + 1, last_restart=now)
    return True


def good_round(st, key, now):
    st.setdefault(key, {}).update(fails=0, last_ok=now)


def torrc_onion(name):
    """((onion, port), (local host, port)) of the onion in this Tor's own settings, or None."""
    try:
        with open(TORRC.format(name)) as f:
            text = f.read()
        d = re.search(r"^HiddenServiceDir\s+(\S+)", text, re.M)[1]
        p = re.search(r"^HiddenServicePort\s+(\d+)\s+(127\.0\.0\.1):(\d+)", text, re.M)
        with open(os.path.join(d, "hostname")) as f:
            return (f.read().strip(), int(p[1])), (p[2], int(p[3]))
    except (OSError, TypeError):
        return None


def program_answers(name, local):
    """Does the program behind the onion answer on this server? For the price node: does it have prices?"""
    try:
        if name != "cpprice":
            return probe_tcp(local, 10)
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(PRICES, timeout=20) as r:
            return bool(json.load(r)["data"])
    except (OSError, ValueError, KeyError, TypeError):
        return False


def onion_answers(name, onion, timeout=90):
    """True or False, or None if no other working Tor on this server can tell. A Tor without a SOCKS port cannot test
    its own onion, and a test through another Tor is closer to what a visitor sees."""
    via = [n for n in SERVED if n != name and "socks" in INSTANCES[n] and show(f"tor@{n}").get("ActiveState") == "active"]
    if "socks" in INSTANCES[name]:
        via.append(name)
    for n in via:
        if any_ok([(probe_onion, INSTANCES[n]["socks"], onion)], timeout):
            return True
    return False if any(tor_works(n) for n in via) else None


def report_and_restart(name):
    try:
        log(f"report: {save_report(name)}")
    except OSError as e:
        log(f"no report: {e}")
    log(f"restarting tor@{name} and what belongs to it")
    restart_tor(name)


def check_served(name, tor, st):
    """Tor works, and its settings hold an onion: do the program behind it and the onion itself answer?"""
    conf = torrc_onion(name)
    if name not in SERVED or not conf:
        return
    onion, local = conf
    unit, now, mono = SERVED[name], time.time(), time.monotonic()
    d = show(unit)
    if d.get("ActiveState") == "inactive":
        # Requires= stops it when its Tor is stopped, and nothing starts it again when Tor comes back, for example
        # after a package update. One that a person stopped at another time is left alone.
        if d.get("UnitFileState") == "enabled" and d["started"] > 0 and tor["started"] - 120 < d["stopped"] < tor["started"]:
            log(f"{unit} was stopped together with its Tor and not started again: starting it")
            sh("systemctl", "start", "--no-block", unit)
        return
    if d.get("ActiveState") != "active" or mono - d["started"] < OWN_GRACE:
        return
    if not program_answers(name, local):
        if name != "cpprice":       # only said: systemd restarts the seed node and the website when they end
            log(f"{unit} runs, but does not answer on this server")
        elif bad_round(st, "program", f"{unit} runs, but has no prices", now, name, FAILS_NEEDED):
            # No prices at all means that no exchange with an XMR market was reached, so its Tor is the suspect, also
            # when that Tor still looks names up. Both restarts so far that brought prices back were of this Tor.
            report_and_restart(name)
        return
    good_round(st, "program", now)
    if mono - tor["started"] < OWN_GRACE:
        return
    ok = onion_answers(name, onion)
    if ok:
        good_round(st, "onion", now)
    elif ok is False and bad_round(st, "onion", f"tor@{name}: {unit} works, but its onion does not answer", now, name):
        report_and_restart(name)


# --- circuit history --------------------------------------------------------------------------------------------------

def state_file(name):
    return "/var/lib/tor/state" if name == "default" else f"/var/lib/tor-instances/{name}/state"


def history(name):
    """(abandoned, all) circuits in the build-time history that Tor keeps in its state file, or None."""
    try:
        with open(state_file(name)) as f:
            text = f.read()
    except OSError:
        return None
    n = [re.search(rf"^{k} (\d+)$", text, re.M) for k in ("CircuitBuildAbandonedCount", "TotalBuildTimes")]
    return tuple(int(m[1]) if m else 0 for m in n)


def spoiled(name):
    """Almost every circuit in the history was given up. Tor then has no sensible time limit for new ones and gives them
    up too, so it can neither work nor recover, and a restart alone loads the same history again (Tor bug 41420, fixed
    in 0.4.9.14, is one way to get there)."""
    h = history(name)
    return bool(h) and h[1] >= SPOILED_MIN and h[0] >= SPOILED_SHARE * h[1]


def clear_history(name):
    """Removes only the build times. Guards and everything else stay. Tor must be stopped: it writes the file at exit."""
    path = state_file(name)
    with open(path) as f:
        lines = f.readlines()
    st = os.stat(path)
    tmp = path + ".cairnport"
    with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
        f.writelines(x for x in lines if not re.match(r"(CircuitBuildAbandonedCount|CircuitBuildTimeBin|TotalBuildTimes) ", x))
    os.chown(tmp, st.st_uid, st.st_gid)
    os.replace(tmp, path)


def restart_tor(name):
    """systemctl restart, with a spoiled history cleared in between. Returns True if systemd started it."""
    unit = f"tor@{name}"
    # programs that systemd stops together with this Tor (Requires=) and would not start again after a stop and start
    r = sh("systemctl", "show", unit, "-p", "RequiredBy", "--value")
    need = [u for u in r.stdout.split() if u.startswith("cairnport-") and show(u).get("ActiveState") in ("active", "activating")]
    try:
        sh("systemctl", "stop", unit, timeout=400)
        if spoiled(name):
            h = history(name)
            clear_history(name)
            log(f"{unit}: {h[0]} of the last {h[1]} circuits were given up; cleared this history (guards and keys stay)")
    except OSError as e:
        log(f"{unit}: could not clear its circuit history: {e}")
    finally:                        # also when this program is being stopped: never leave Tor down
        r = sh("systemctl", "start", unit, timeout=400)
    if r.returncode:
        log(f"{unit}: start failed: {r.stderr.strip()}")
    for u in need:
        sh("systemctl", "start", "--no-block", u)
    return not r.returncode


# --- evidence -------------------------------------------------------------------------------------------------------

def control(name, *commands):
    """Answers of the control port. Read-only questions, cookie login."""
    c = INSTANCES[name]
    try:
        with open(c.get("cookie", f"/run/tor-instances/{name}/control.authcookie"), "rb") as f:
            cookie = f.read().hex()
        with socket.create_connection(("127.0.0.1", c["control"]), timeout=10) as s:
            s.sendall("".join(x + "\r\n" for x in [f"AUTHENTICATE {cookie}", *commands, "QUIT"]).encode())
            b = b""
            while True:
                d = s.recv(65536)
                if not d:
                    return b.decode(errors="replace")
                b += d
    except OSError as e:
        return f"control port: {e}\n"


def save_report(name):
    """What Tor looked like before the restart, for finding the cause. Root only. No onion names: circuits as counts."""
    circuits = {}
    for line in control(name, "GETINFO circuit-status").splitlines():
        m = re.match(r"\d+ (LAUNCHED|BUILT|EXTENDED|FAILED|CLOSED|GUARD_WAIT)\b", line)
        if m:
            p = re.search(r"PURPOSE=(\S+)", line)
            k = f"{m[1]} {p[1] if p else '?'}"
            circuits[k] = circuits.get(k, 0) + 1
    ask = ["version", "status/version/current", "uptime", "status/bootstrap-phase", "status/circuit-established",
           "status/enough-dir-info", "network-liveness", "dormant", "consensus/valid-until", "entry-guards"]
    parts = [("tor", control(name, *("GETINFO " + a for a in ask))), ("circuits", json.dumps(circuits, indent=1))]
    for title, cmd in (("memory", ["free", "-m"]), ("clock", ["timedatectl"]),
                       ("log", ["journalctl", "-u", f"tor@{name}", "-n", "300", "--no-pager"])):
        parts.append((title, sh(*cmd, timeout=30).stdout))
    path = os.path.join(STATE_DIR, f"report-{name}-{time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())}.txt")
    with open(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
        for title, text in parts:
            f.write(f"== {title}\n{text}\n")
    old = sorted((x for x in os.listdir(STATE_DIR) if x.startswith("report-")), key=lambda x: x.rsplit("-", 1)[1])
    for x in old[:-KEEP_REPORTS]:
        os.unlink(os.path.join(STATE_DIR, x))
    return path


# --- one round ------------------------------------------------------------------------------------------------------

def load_state():
    try:
        with open(os.path.join(STATE_DIR, "state.json")) as f:
            s = json.load(f)
            return s if isinstance(s, dict) else {}
    except (OSError, ValueError):
        return {}


def save_state(state):
    tmp = os.path.join(STATE_DIR, "state.json.new")
    with open(tmp, "w") as f:
        json.dump(state, f, indent=1)
    os.replace(tmp, os.path.join(STATE_DIR, "state.json"))


def backoff_left(st, now, name=None):
    n = st.get("restarts", 0)
    if not n:
        return 0
    age = max(0, now - st.get("last_restart", 0))
    return max(0, min(BACKOFF_FIRST * 2 ** (n - 1), BACKOFF_CAP.get(name, BACKOFF_MAX)) - age)


def round_for(name, d, state):
    st = state.setdefault(name, {})
    now = time.time()
    if st.get("restarts") and now - st.get("last_restart", 0) > BACKOFF_RESET:
        st["restarts"] = 0
    failed_unit = d["ActiveState"] == "failed"
    if not failed_unit:
        if tor_works(name):
            if st.get("fails"):
                log(f"tor@{name} works again")
            st.update(fails=0, last_ok=now)
            if not restart_stale(name):
                check_own_onions(name, st)
                check_served(name, d, st)
            return
        if time.monotonic() - d["started"] < GRACE:
            log(f"tor@{name} started less than {GRACE // 60} minutes ago and is not ready yet; waiting")
            return
    if not server_online():
        st["fails"] = 0
        log(f"tor@{name} does not work, but this server cannot reach the internet at all; a restart would not help")
        return
    st["fails"] = (st.get("fails", 0) if now - st.get("last_fail", 0) < MAX_GAP else 0) + 1
    st["last_fail"] = now
    log(f"tor@{name} {'has failed' if failed_unit else 'is running, but nothing answers through it'} "
        f"(round {st['fails']} of {FAILS_NEEDED})")
    if st["fails"] < FAILS_NEEDED:
        return
    if not st.get("last_ok") and not failed_unit:
        log(f"tor@{name}: this test has never worked on this server, so the test may be wrong; not restarting")
        return
    left = backoff_left(st, now, name)
    if left:
        log(f"tor@{name} was restarted {st['restarts']} time(s) lately; next restart in {int(left // 60) + 1} minutes at the earliest")
        return
    try:
        log(f"report: {save_report(name)}")
    except OSError as e:
        log(f"no report: {e}")
    st.update(fails=0, restarts=st.get("restarts", 0) + 1, last_restart=now)
    save_state(state)               # before the restart, so a crash here cannot cause a restart loop
    log(f"restarting tor@{name}")
    if restart_tor(name):
        wait_healthy(name, st)


def wait_healthy(name, st):
    end = time.monotonic() + WAIT_HEALTHY
    while time.monotonic() < end:
        if tor_works(name):
            log(f"tor@{name} works again after the restart")
            st["last_ok"] = time.time()
            restart_stale(name)
            return True
        time.sleep(WAIT_STEP)
    log(f"tor@{name} still does not work {WAIT_HEALTHY // 60} minutes after the restart; the next rounds go on")
    return False


def cmd_run():
    state = load_state()
    for name, d in list(watched()):
        try:
            round_for(name, d, state)
        finally:
            save_state(state)


def prices_missing(tor):
    """The price node and its Tor both had GRACE to fetch prices, and there are none."""
    d, now = show(SERVED["cpprice"]), time.monotonic()
    return (d.get("ActiveState") == "active" and now - d["started"] > GRACE and now - tor["started"] > GRACE
            and not program_answers("cpprice", None))


def cmd_repair():
    """For a person who does not want to wait for the timer's rounds and back-off."""
    state = load_state()
    for name, d in list(watched()):
        h, conf = history(name), torrc_onion(name) if name in SERVED else None
        why = ("systemd could not keep it running" if d["ActiveState"] == "failed"
               else "its circuit history is spoiled" if spoiled(name)
               else "nothing answers through it" if not tor_works(name)
               else "the price node has no prices" if name == "cpprice" and prices_missing(d)
               else "its onion does not answer" if conf and time.monotonic() - d["started"] > GRACE
               and program_answers(name, conf[1]) and onion_answers(name, conf[0]) is False else None)
        log(f"tor@{name}: circuit history {f'{h[0]} of {h[1]} given up' if h else 'not found'}; "
            + (f"restarting it, because {why}" if why else "left alone"))
        if not why:
            continue
        try:
            log(f"report: {save_report(name)}")
        except OSError as e:
            log(f"no report: {e}")
        if restart_tor(name):
            wait_healthy(name, state.setdefault(name, {}))
            save_state(state)


def onion_names():
    """{onion without .onion: who it is}, as far as this server's own files tell."""
    names = dict(LABELS)
    r = sh("systemctl", "list-units", "--type=service", "--state=active,activating", "--plain", "--no-legend", "cairnport-*")
    for unit in (line.split()[0] for line in r.stdout.splitlines() if line.strip()):
        t = own_onion(unit)
        if t:
            names[t[0][:-6]] = unit
    try:
        with open("/etc/cairnport/nodes/market/onion") as f:
            names[f.read().strip().replace(".onion", "")] = "market-data API"
    except OSError:
        pass
    for base in ["/var/lib/tor"] + ["/var/lib/tor-instances/" + n for n in INSTANCES]:
        for d, _, files in os.walk(base):
            if "hostname" in files:
                try:
                    with open(os.path.join(d, "hostname")) as f:
                        names[f.read().split()[0].replace(".onion", "")] = d
                except (OSError, IndexError):
                    pass
    return names


def watch_circuits(name, seconds):
    """Counts circuit and connection events. Returns three dicts:
    {(purpose, onion or "-"): {status: n}}, {(status, purpose, onion or "-", reason): n} for circuits that ended,
    {(onion or "-", port): {status: n}} for the connections programs here asked for."""
    c = INSTANCES[name]
    with open(c.get("cookie", f"/run/tor-instances/{name}/control.authcookie"), "rb") as f:
        cookie = f.read().hex()
    counts, reasons, streams = {}, {}, {}
    end = time.monotonic() + seconds
    with socket.create_connection(("127.0.0.1", c["control"]), timeout=5) as s:
        s.sendall(f"AUTHENTICATE {cookie}\r\nSETEVENTS CIRC STREAM\r\n".encode())
        buf = b""
        while time.monotonic() < end:
            s.settimeout(max(0.1, end - time.monotonic()))
            try:
                d = s.recv(65536)
            except socket.timeout:
                break
            if not d:
                break
            *lines, buf = (buf + d).split(b"\r\n")
            for line in lines:
                line = line.decode(errors="replace")
                m = re.match(r"650 STREAM \d+ (NEW|SUCCEEDED|FAILED|CLOSED|DETACHED) \S+ (\S+):(\d+)", line)
                if m:
                    onion = m[2].split(".")[-2] if m[2].endswith(".onion") else "-"
                    e = streams.setdefault((onion, m[3] if onion != "-" else "any"), {})
                    e[m[1]] = e.get(m[1], 0) + 1
                    continue
                m = re.match(r"650 CIRC \d+ (LAUNCHED|BUILT|FAILED|CLOSED)\b", line)
                if not m:
                    continue
                f = dict(x.split("=", 1) for x in line.split() if "=" in x)
                p = f.get("PURPOSE", "?")
                e = counts.setdefault((p, f.get("REND_QUERY", "-")), {})
                e[m[1]] = e.get(m[1], 0) + 1
                if m[1] in ("FAILED", "CLOSED"):
                    why = f.get("REASON", "?") + ("/" + f["REMOTE_REASON"] if "REMOTE_REASON" in f else "")
                    r = (m[1].lower(), p, f.get("REND_QUERY", "-"), " ".join(filter(None, [why, f.get("HS_STATE")])))
                    reasons[r] = reasons.get(r, 0) + 1
    return counts, reasons, streams


def cmd_load(seconds=60):
    names = onion_names()

    def who(onion):
        return "" if onion == "-" else names.get(onion, "unknown onion " + onion[:10] + "...")

    for name, d in watched():
        if d["ActiveState"] != "active":
            continue
        print(f"tor@{name}: circuits in {seconds} seconds", flush=True)
        try:
            counts, reasons, streams = watch_circuits(name, seconds)
        except OSError as e:
            print(f"  control port: {e}")
            continue
        # HS_SERVICE_REND = someone contacted that onion; HS_CLIENT_* = a program here contacts it
        for (p, onion), n in sorted(counts.items(), key=lambda x: -sum(x[1].values()))[:25]:
            print(f"  {p:20} {' '.join(f'{k.lower()} {v}' for k, v in sorted(n.items())):45} {who(onion)}")
        print("  Why circuits ended:")
        for (s, p, onion, r), n in sorted(reasons.items(), key=lambda x: -x[1])[:15]:
            print(f"    {n:4} {s} {p} {r} {who(onion)}")
        print("  Connections the programs on this server asked for:")
        for (onion, port), n in sorted(streams.items(), key=lambda x: -sum(x[1].values()))[:15]:
            where = "outside onions" if onion == "-" else f"{who(onion)} port {port}"
            print(f"    {' '.join(f'{k.lower()} {v}' for k, v in sorted(n.items())):45} {where}")


def cmd_check():
    state, found = load_state(), False
    for name, d in watched():
        found = True
        if d["ActiveState"] == "failed":
            print(f"tor@{name}: FAILED (systemd could not keep it running)")
            continue
        hit = tor_works(name)
        print(f"tor@{name}: {'WORKS' if hit else 'NOT WORKING'}, up {int((time.monotonic() - d['started']) // 3600)} h, "
              f"restarted by the watchdog lately: {state.get(name, {}).get('restarts', 0)}")
        v = control(name, "GETINFO version", "GETINFO status/version/current")
        m, s = re.search(r"250-version=(\S+)", v), re.search(r"status/version/current=(\S+)", v)
        if m:
            print(f"  Tor version {m[1]}" + (f", the Tor network calls it: {s[1]}" if s else ""))
        h = history(name)
        if h:
            print(f"  circuit history: {h[0]} of {h[1]} given up" + (" (SPOILED: run repair)" if spoiled(name) else ""))
        old = stale(name, d["started"])
        for u in old:
            print(f"  {u} is older than this Tor: its onion is gone until it restarts")
        if hit and "socks" in INSTANCES[name]:
            units = [u for u in dependents(INSTANCES[name]["control"]) if u not in old]
            for u, ok in sorted(own_onions(name, units).items()):
                print(f"  {u}: own onion {'REACHABLE' if ok else 'not known yet' if ok is None else 'NOT REACHABLE'}")
        conf = torrc_onion(name) if name in SERVED else None
        if conf:
            unit = SERVED[name]
            print(f"  {unit}: {show(unit).get('ActiveState')}, "
                  + ("prices " if name == "cpprice" else "answers here ") + ("OK" if program_answers(name, conf[1]) else "MISSING")
                  + ", onion " + {True: "REACHABLE", False: "NOT REACHABLE", None: "not testable now"}[onion_answers(name, conf[0])])
    if not found:
        print("No Cairnport Tor runs on this server.")
    print(f"Server online without Tor: {'yes' if server_online() else 'NO'}")


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(1))
    if sys.argv[1:] == ["run"]:
        cmd_run()
    elif sys.argv[1:] == ["check"]:
        cmd_check()
    elif sys.argv[1:] == ["repair"]:
        cmd_repair()
    elif sys.argv[1:2] == ["restart-tor"] and len(sys.argv) == 3 and re.fullmatch(r"[a-z0-9-]+", sys.argv[2]):
        # Only Cairnport's own: the update also restarts VEY's, whose files stay untouched
        ours = sys.argv[2] in [n for n, _ in watched()]
        sys.exit(0 if (restart_tor(sys.argv[2]) if ours else not sh("systemctl", "restart", "tor@" + sys.argv[2]).returncode) else 1)
    elif sys.argv[1:] == ["load"]:
        cmd_load()
    else:
        sys.exit(__doc__)
