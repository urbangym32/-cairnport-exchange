#!/usr/bin/env python3
"""Move a server's Veylorah (VEY) mainnet services to v0.20.0.0 and keep them running.

  check     show what runs here and what an upgrade would do (changes nothing)
  upgrade   install v0.20.0.0 next to the old version, switch the services, check them
  more-connections   let programs on this server open more connections to the node (one node restart)
  undo      switch the services back (only makes sense before block 32410)

It never edits an existing unit file, never touches chain data, Tor or other programs,
and leaves test network services alone. Each switched service gets one extra drop-in file.
"""
import glob, hashlib, json, os, re, shutil, subprocess, sys, tarfile, time, urllib.error, urllib.request

VER = "0.20.0.0"
NAME = f"veylorah-v{VER}-linux-x86_64"
URL = f"https://github.com/Veylorahlab/veylorah/releases/download/v{VER}/{NAME}.tar.gz"
SHA = "498a2c20927c47cda43bdca6da2fa2f3f450465dfc27d1566085d9344e9a1449"
SUMS_SHA = "624be51d5052ed46c69bc3346e4c5061c894c790ca5c64fe66bcc1b9029015d9"  # SHA256SUMS inside it
FORK = 32410
DEST = os.environ.get("VEY_DEST", f"/opt/veylorah-v{VER}")
ETC = os.environ.get("VEY_ETC", "/etc/systemd/system")
STATE = os.environ.get("VEY_STATE", f"/root/veylorah-before-v{VER}")
SEED_CONF = os.environ.get("VEY_SEED_CONF", "/etc/cairnport/firewall.conf")
DROPIN = f"zzzz-veylorah-v{VER}.conf"      # sorts after every drop-in in use, so it wins
PROGS = ("veylorahd", "veylorah-wallet-rpc")
WAIT = int(os.environ.get("VEY_WAIT", "300"))
SETTLE = int(os.environ.get("VEY_SETTLE", "20"))


class Stop(Exception):
    pass


def run(*a, check=False, timeout=600):
    p = subprocess.run(a, capture_output=True, text=True, timeout=timeout)
    if check and p.returncode:
        raise Stop(f"{' '.join(a[:3])} failed: {(p.stderr or p.stdout).strip()[:300]}")
    return p.stdout


def say(s=""):
    print(s, flush=True)


# ---------- what runs here ----------
def service_names():
    out = run("systemctl", "list-units", "--type=service", "--all", "--plain", "--no-legend", "--no-pager")
    return [l.split()[0] for l in out.splitlines() if l.split() and l.split()[0].endswith(".service")]


def props(unit, *names):
    out = run("systemctl", "show", unit, *[f"-p{n}" for n in names])
    d = {}
    for l in out.splitlines():
        k, _, v = l.partition("=")
        d[k] = v
    return d


def active_services():
    """Units that are up and stay up (one-shot units are left out)."""
    res = {}
    for u in service_names():
        p = props(u, "ActiveState", "Type")
        if p.get("ActiveState") == "active" and p.get("Type") != "oneshot":
            res[u] = p
    return res


def exec_start(unit):
    """The ExecStart text as written in the unit files, after all drop-ins."""
    cmds, section, buf = [], "", None
    for raw in run("systemctl", "cat", unit, "--no-pager").splitlines():
        s = raw.strip()
        if buf is not None:
            if s.startswith(("#", ";")):
                continue
            more = s.endswith("\\")
            buf += " " + (s[:-1].strip() if more else s)
            if more:
                continue
            s, buf = buf, None
        elif not s or s.startswith(("#", ";")):
            continue
        elif s.endswith("\\"):
            buf = s[:-1].strip()
            continue
        if s.startswith("["):
            section = s
        elif section == "[Service]":
            m = re.match(r"ExecStart\s*=\s*(.*)$", s)
            if m:
                cmds = cmds + [m.group(1).strip()] if m.group(1).strip() else []
    return cmds


def split_cmd(cmd):
    m = re.match(r'([-:+!@|]*)(?:"([^"]+)"|(\S+))\s*(.*)$', cmd, re.S)
    return m.group(1), m.group(2) or m.group(3), m.group(4)


def option(rest, name):
    m = re.search(rf'(?:^|\s)["\']?--{re.escape(name)}(?:=|\s+)["\']?([^\s"\']+)', rest)
    if m:
        return m.group(1)
    c = config_text(rest)
    m = re.search(rf"^\s*{re.escape(name)}\s*=\s*(\S+)", c, re.M)
    return m.group(1) if m else None


def config_text(rest):
    m = re.search(r'--config-file(?:=|\s+)["\']?([^\s"\']+)', rest)
    try:
        return open(m.group(1)).read() if m else ""
    except OSError:
        return ""


def is_test_network(rest):
    return bool(re.search(r"--(testnet|stagenet|regtest)\b", rest)
                or re.search(r"^\s*(testnet|stagenet|regtest)\s*=\s*(1|true|yes)", config_text(rest), re.M | re.I))


def version_of(path):
    try:
        m = re.search(r"\(v([0-9][^)]*)\)", run(path, "--version", timeout=60))
        return m.group(1) if m else "unknown"
    except (OSError, subprocess.SubprocessError):
        return "unknown"


def cgroup_unit(pid):
    try:
        m = re.findall(r"([^/\n]+\.(?:service|scope))", open(f"/proc/{pid}/cgroup").read())
        return m[-1] if m else ""
    except OSError:
        return ""


def vey_processes():
    for d in glob.glob("/proc/[0-9]*"):
        try:
            exe = os.readlink(d + "/exe").replace(" (deleted)", "")
        except OSError:
            continue
        if os.path.basename(exe) in PROGS:
            args = open(d + "/cmdline").read().replace("\0", " ")
            yield int(d.split("/")[-1]), exe, args


def survey():
    units, pools, problems = [], [], []
    for u in service_names():
        p = props(u, "ExecStart", "ActiveState", "SubState", "UnitFileState", "Type", "MainPID")
        ex = p.get("ExecStart", "")
        if "veylorah-pool " in ex + " " and re.search(r"path=\S*/veylorah-pool ", ex) and p["ActiveState"] == "active":
            pools.append(u)
        if not any(re.search(rf"path=\S*/{n} ", ex) for n in PROGS):
            continue
        cmds = exec_start(u)
        if len(cmds) != 1:
            problems.append(f"{u}: could not read its start command, left alone")
            continue
        prefix, path, rest = split_cmd(cmds[0])
        name = os.path.basename(path)
        i = dict(unit=u, prefix=prefix, path=path, rest=rest, name=name, active=p["ActiveState"] == "active"
                 or p["ActiveState"] in ("activating", "reloading"), boot=p.get("UnitFileState", ""), type=p.get("Type", ""),
                 version=version_of(path), test=is_test_network(rest))
        if name not in PROGS or "@" in prefix or i["type"] == "oneshot":
            problems.append(f"{u}: unusual start command, left alone")
            continue
        units.append(i)
    known = {i["unit"] for i in units}
    for pid, exe, args in vey_processes():
        c = cgroup_unit(pid)
        if c not in known and not is_test_network(args):
            problems.append(f"{os.path.basename(exe)} (process {pid}) is not a normal service "
                            f"(found under: {c or 'none'}), so it may not come back after a reboot; left alone")
    return units, pools, problems


def rpc_ports(i):
    ip = option(i["rest"], "rpc-bind-ip") or "127.0.0.1"
    rip = option(i["rest"], "rpc-restricted-bind-ip") or "127.0.0.1"
    fix = lambda a: "127.0.0.1" if a in ("0.0.0.0", "::") else a
    res = [(fix(ip), option(i["rest"], "rpc-bind-port") or "58081")]
    r = option(i["rest"], "rpc-restricted-bind-port")
    return res + ([(fix(rip), r)] if r else [])


OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def rpc(addr, method, params=None):
    body = json.dumps({"jsonrpc": "2.0", "id": "0", "method": method, "params": params or {}}).encode()
    req = urllib.request.Request(f"http://{addr[0]}:{addr[1]}/json_rpc", body, {"Content-Type": "application/json"})
    return json.load(OPENER.open(req, timeout=8))["result"]


def node_info(i):
    """get_info from the node, {'locked': True} if it wants a password, None if it does not answer."""
    locked = None
    for a in rpc_ports(i):
        try:
            r = rpc(a, "get_info")
            r["_addr"] = a
            return r
        except urllib.error.HTTPError as e:
            if e.code == 401:
                locked = {"locked": True}
        except Exception:
            pass
    return locked


def describe(i):
    t = f"  {i['unit']}: {i['name']} v{i['version']}, {'running' if i['active'] else 'NOT running'}, starts at boot: " \
        f"{'yes' if i['boot'] in ('enabled', 'static', 'alias', 'generated') else 'NO (' + i['boot'] + ')'}"
    if i["test"]:
        return t + ", test network"
    if i["name"] == "veylorahd" and i["active"]:
        n = node_info(i)
        if n and "height" in n:
            t += f", height {n['height']}, synced {n.get('synchronized')}"
        else:
            t += ", RPC needs a password" if n else ", RPC DOES NOT ANSWER"
    return t


def is_new(i):
    return i["version"].startswith("0.20.")


def boot_report():
    rows = []
    for u in active_services():
        if re.search(r"vey|pool|cairnport|^cp-|^tor|nginx|docker|circlane|faucet|explorer", u):
            st = props(u, "UnitFileState").get("UnitFileState", "")
            if st in ("disabled", "transient", ""):
                rows.append(f"  {u}: running, but not set to start at boot ({st or 'no unit file'})")
    if shutil.which("docker"):
        for c in run("docker", "ps", "-q").split():
            o = run("docker", "inspect", "-f", "{{.Name}} {{.HostConfig.RestartPolicy.Name}}", c).split()
            if len(o) < 2 or o[1] in ("no", ""):
                rows.append(f"  Docker {o[0].lstrip('/') if o else c}: does not restart by itself")
    return rows


# ---------- install ----------
def genuine(d):
    try:
        with open(d + "/SHA256SUMS", "rb") as f:
            if hashlib.sha256(f.read()).hexdigest() != SUMS_SHA:
                return False
    except OSError:
        return False
    return subprocess.run(["sha256sum", "--check", "--strict", "--quiet", "SHA256SUMS"], cwd=d,
                          capture_output=True).returncode == 0


def install():
    if os.path.exists(DEST + "/.checked"):
        say(f"v{VER} is already in {DEST}")
        return
    if os.path.exists(DEST):
        # Put there by hand: other services may run from it, so it is checked and never replaced.
        if not genuine(DEST):
            raise Stop(f"{DEST} exists but is not the official release; nothing was changed")
        say(f"v{VER} is already in {DEST}, and every file matches the official release")
        return
    if os.uname().machine != "x86_64":
        raise Stop("this is not an x86_64 server")
    if shutil.disk_usage(os.path.dirname(DEST)).free < 2 * 1024 ** 3:
        raise Stop("less than 2 GB free in /opt")
    tmp = DEST + ".new"
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(tmp)
    tgz = os.environ.get("VEY_TGZ") or tmp + ".tar.gz"
    if not os.environ.get("VEY_TGZ"):
        say("Downloading the official release (112 MB)...")
        subprocess.run(["curl", "-fsSL", "--retry", "3", "-m", "900", "-o", tgz, URL], check=True)
    h = hashlib.sha256()
    with open(tgz, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    if h.hexdigest() != SHA:
        raise Stop("the download does not match the published checksum")
    with tarfile.open(tgz) as t:
        t.extractall(tmp, filter="data")
    src = f"{tmp}/{NAME}"
    subprocess.run(["sha256sum", "--check", "--strict", "--quiet", "SHA256SUMS"], cwd=src, check=True)
    subprocess.run(["chown", "-R", "root:root", src], check=True)
    subprocess.run(["chmod", "-R", "u=rwX,go=rX", src], check=True)
    for n in PROGS:
        if version_of(f"{src}/bin/{n}") != f"{VER}-release":
            raise Stop(f"the new {n} does not start on this server")
    say("Testing the new version on this server, away from the live node...")
    out = subprocess.run([sys.executable, "-I", f"{src}/tools/release-check.py", "--bin", f"{src}/bin"],
                         capture_output=True, text=True, timeout=600)
    if out.returncode or "RESULT: PASS" not in out.stdout:
        raise Stop("the release's own check failed:\n" + "\n".join(l for l in out.stdout.splitlines() if "FAIL" in l))
    os.rename(src, DEST)
    shutil.rmtree(tmp, ignore_errors=True)
    if not os.environ.get("VEY_TGZ"):
        os.remove(tgz)
    open(DEST + "/.checked", "w").close()
    say(f"v{VER} checked and installed in {DEST}")


# ---------- switch ----------
def dropin_path(unit):
    return f"{ETC}/{unit}.d/{DROPIN}"


def write_dropin(i):
    text = ("# Added by vey-node-upgrade.py. Delete this file to go back to the previous version.\n"
            "[Unit]\nStartLimitIntervalSec=0\n"
            "[Service]\nExecStart=\n"
            f"ExecStart={i['prefix']}{DEST}/bin/{i['name']} {i['rest']}\n"
            "Restart=always\nRestartSec=15\nTimeoutStopSec=180\n")
    p = dropin_path(i["unit"])
    os.makedirs(os.path.dirname(p), exist_ok=True)
    fd = os.open(p + ".tmp", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600 if "login" in i["rest"] else 0o644)
    with os.fdopen(fd, "w") as f:
        f.write(text)
    os.replace(p + ".tmp", p)


def wallet_files(i):
    f = option(i["rest"], "wallet-file")
    if f:
        if not os.path.exists(f + ".keys"):
            raise Stop(f"{i['unit']}: wallet file {f}.keys not found")
        return [x for x in (f, f + ".keys", f + ".address.txt") if os.path.exists(x)]
    d = option(i["rest"], "wallet-dir")
    if d and os.path.isdir(d):
        return [d]
    raise Stop(f"{i['unit']}: could not find its wallet files, so nothing was changed")


def backup_dir(i):
    return f"{STATE}/{i['unit']}"


def backup_wallet(i):
    d = backup_dir(i)
    if os.path.exists(d + "/done"):
        return
    os.makedirs(d, mode=0o700, exist_ok=True)
    for f in wallet_files(i):
        run("cp", "-a", f, d + "/", check=True)
    open(d + "/done", "w").close()


def restore_wallet(i):
    """Put the old wallet cache back. The .keys file never changes, so it stays."""
    d = backup_dir(i)
    if not os.path.exists(d + "/done"):
        return
    f = option(i["rest"], "wallet-file")
    if f:
        b = f"{d}/{os.path.basename(f)}"
        if os.path.exists(b):
            run("cp", "-a", b, f, check=True)
        return
    w = option(i["rest"], "wallet-dir")
    for b in glob.glob(f"{d}/{os.path.basename(w.rstrip('/'))}/*"):
        if os.path.isfile(b) and not b.endswith(".keys"):
            run("cp", "-a", b, w, check=True)


def pid_of(unit):
    return int(props(unit, "MainPID").get("MainPID") or 0)


def uses_new(unit):
    # MainPID is the program itself: the wrapper in bin/ replaces itself with libexec/
    try:
        return os.readlink(f"/proc/{pid_of(unit)}/exe").startswith(DEST + "/")
    except OSError:
        return False


def cpu(pid):
    try:
        f = open(f"/proc/{pid}/stat").read().rsplit(")", 1)[1].split()
        return int(f[11]) + int(f[12])
    except OSError:
        return 0


def wait_idle(unit, limit=180):
    """Let a wallet finish a payout that is being built before it is stopped."""
    end, quiet, pid = time.time() + limit, 0, pid_of(unit)
    last = cpu(pid)
    while time.time() < end and quiet < 10:
        time.sleep(1)
        now = cpu(pid)
        quiet = quiet + 1 if now - last <= 10 else 0
        last = now


def listening(pid):
    return f"pid={pid}," in run("ss", "-Hltnp")


def verify_node(i, before):
    end = time.time() + WAIT
    while time.time() < end:
        n = node_info(i)
        if uses_new(i["unit"]) and n:
            if n.get("locked"):
                return "running (its RPC needs a password, so height was not read)"
            f = rpc(n["_addr"], "hard_fork_info", {"version": 19})
            if f.get("earliest_height") != FORK:
                raise Stop(f"{i['unit']}: wrong fork height {f.get('earliest_height')}")
            if n["height"] < before:
                raise Stop(f"{i['unit']}: height went back from {before} to {n['height']}")
            return f"height {n['height']}, next upgrade at block {FORK}"
        time.sleep(3)
    raise Stop(f"{i['unit']}: the new version did not answer within {WAIT} s")


def verify_wallet(i):
    end = time.time() + WAIT
    while time.time() < end:
        if uses_new(i["unit"]) and listening(pid_of(i["unit"])):
            return "running and answering on its port"
        if int(props(i["unit"], "NRestarts").get("NRestarts") or 0) >= 3:
            break
        time.sleep(3)
    if uses_new(i["unit"]) and int(props(i["unit"], "NRestarts").get("NRestarts") or 0) == 0:
        return "running, still catching up with the chain"
    raise Stop(f"{i['unit']}: the new wallet service does not stay up")


def start_missing(before):
    """Start again what was up before and went down with a node (for example through Requires=)."""
    now = active_services()
    for u in before:
        if u not in now:
            say(f"  starting {u} again")
            run("systemctl", "start", u)


def upgrade():
    units, pools, problems = survey()
    say("Now on this server:")
    for i in units:
        say(describe(i))
    todo = [i for i in units if i["active"] and not i["test"] and not is_new(i)]
    ready = [i for i in units if i["active"] and not i["test"] and is_new(i)]
    if not todo and not ready:
        for p in problems:
            say("  NOTE: " + p)
        raise Stop("no running VEY mainnet service found here, nothing changed")
    if todo:
        install()
    wallets = [i for i in todo if i["name"] != "veylorahd"]
    nodes = [i for i in todo if i["name"] == "veylorahd"]
    for w in wallets:
        wallet_files(w)
    before = active_services()
    heights = {i["unit"]: (node_info(i) or {}).get("height", 0) for i in nodes}
    try:
        if todo:
            if wallets:
                for u in pools:
                    say(f"Stopping {u} for a few minutes, so no payout is cut off")
                    run("systemctl", "stop", u, check=True)
                for w in wallets:
                    wait_idle(w["unit"])
                    run("systemctl", "stop", w["unit"], check=True)
                    backup_wallet(w)
                    say(f"  wallet files copied to {backup_dir(w)}")
            for i in todo:
                write_dropin(i)
            run("systemctl", "daemon-reload", check=True)
            for i in nodes + wallets:
                say(f"Switching {i['unit']}")
                run("systemctl", "restart", i["unit"], check=True)
                i["result"] = verify_node(i, heights[i["unit"]]) if i["name"] == "veylorahd" else verify_wallet(i)
                say("  " + i["result"])
    except BaseException as e:
        say(f"PROBLEM: {e or type(e).__name__}\nPutting the previous version back...")
        switch_back(todo)
        start_missing(before)
        say("The previous version is running again." if all(props(i["unit"], "ActiveState").get("ActiveState") == "active"
            for i in todo) else "NOT everything came back: send this output.")
        raise Stop("upgrade undone")
    # Already new, but without the restart rule: takes effect without a restart.
    for i in ready:
        if not os.path.exists(dropin_path(i["unit"])):
            p = f"{ETC}/{i['unit']}.d/zzzz-veylorah-keep-running.conf"
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "w") as f:
                f.write("# Added by vey-node-upgrade.py\n[Unit]\nStartLimitIntervalSec=0\n[Service]\nRestart=always\nRestartSec=15\n")
            run("systemctl", "daemon-reload", check=True)
    for u in [i["unit"] for i in todo + ready] + pools:
        if props(u, "UnitFileState").get("UnitFileState") == "disabled":
            run("systemctl", "enable", u, check=True)
            say(f"  {u} now starts at boot")
    start_missing(before)
    problems += ensure_seed_port()
    time.sleep(SETTLE)
    say("\nRESULT")
    bad = False
    now = active_services()
    for i in survey()[0]:
        if i["active"] and not i["test"]:
            say(describe(i))
            p = props(i["unit"], "Restart", "UnitFileState")
            bad |= not is_new(i) or p.get("Restart") != "always"
            if p.get("Restart") == "always":
                say("    restarts by itself after a crash: yes")
    for u in before:
        if u not in now:
            bad = True
            say(f"  NOT RUNNING: {u}")
    for u in pools:
        say(f"  {u}: {'running' if u in now else 'NOT RUNNING'}")
    for p in problems + [r.strip() for r in boot_report()]:
        say("  NOTE: " + p)
    say("== NOT FINISHED, send this output" if bad else "== FINISHED OK")
    return 1 if bad else 0


def ensure_seed_port():
    """A Cairnport seed on this server reads the VEY node through its restricted port. Give the node
    that port if its start command has lost it. Needs one short restart of the node."""
    try:
        m = re.search(r"^VEY_RPC_PORT=(\d+)$", open(SEED_CONF).read(), re.M)
    except OSError:
        return []
    port = m.group(1) if m else "58089"
    nodes = [i for i in survey()[0] if i["active"] and not i["test"] and i["name"] == "veylorahd"]
    if len(nodes) != 1:
        return [f"Cairnport seed port {port} not checked: {len(nodes)} mainnet nodes here"]
    i, addr = nodes[0], ("127.0.0.1", port)
    if option(i["rest"], "rpc-restricted-bind-port"):
        try:
            rpc(addr, "get_info")
            return []
        except Exception as e:
            return [f"the Cairnport seed's port {port} does not answer: {e}"]
    before = (node_info(i) or {}).get("height", 0)
    others = active_services()
    p = f"{ETC}/{i['unit']}.d/zzzzz-cairnport-seed-port.conf"
    say(f"The Cairnport seed needs port {port} on the VEY node; adding it (server only) and restarting the node")
    os.makedirs(os.path.dirname(p), exist_ok=True)
    fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600 if "login" in i["rest"] else 0o644)
    with os.fdopen(fd, "w") as f:
        f.write("# Added by vey-node-upgrade.py: restricted port for the Cairnport seed\n[Service]\nTimeoutStopSec=180\n"
                f"ExecStart=\nExecStart={i['prefix']}{i['path']} {i['rest']} "
                f"--rpc-restricted-bind-ip=127.0.0.1 --rpc-restricted-bind-port={port}\n")
    run("systemctl", "daemon-reload")
    run("systemctl", "restart", i["unit"])
    end = time.time() + WAIT
    while time.time() < end:
        try:
            if rpc(addr, "get_info")["height"] >= before:
                start_missing(others)
                say(f"  port {port} answers")
                return []
        except Exception:
            pass
        time.sleep(3)
    os.remove(p)
    run("systemctl", "daemon-reload")
    run("systemctl", "restart", i["unit"])
    start_missing(others)
    return [f"port {port} could not be added; the node's own settings were put back"]


def more_connections(per_ip=200, total=400):
    """All programs here reach the node from 127.0.0.1 and share its limit of 25 connections."""
    nodes = [i for i in survey()[0] if i["active"] and not i["test"] and i["name"] == "veylorahd"]
    if len(nodes) != 1 or not is_new(nodes[0]):
        raise Stop("expected one running v0.20 mainnet node here, nothing changed")
    i = nodes[0]
    names = {"rpc-max-connections-per-private-ip": per_ip, "rpc-max-connections": total}
    if all(int(option(i["rest"], n) or 0) >= v for n, v in names.items()):
        say("the higher limit is already set, nothing changed\n== FINISHED OK")
        return
    rest = i["rest"]
    for n, v in names.items():
        rest = re.sub(rf"\s*--{n}(=|\s+)\S+", "", rest) + f" --{n}={v}"
    before = (node_info(i) or {}).get("height", 0)
    others = active_services()
    p = f"{ETC}/{i['unit']}.d/zzzzzz-more-rpc-connections.conf"
    os.makedirs(os.path.dirname(p), exist_ok=True)
    fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600 if "login" in rest else 0o644)
    with os.fdopen(fd, "w") as f:
        f.write("# Added by vey-node-upgrade.py. Delete this file to go back.\n[Service]\nTimeoutStopSec=180\n"
                f"ExecStart=\nExecStart={i['prefix']}{i['path']} {rest}\n")
    run("systemctl", "daemon-reload")
    say(f"Restarting {i['unit']} with room for {per_ip} connections from this server (was "
        f"{option(i['rest'], 'rpc-max-connections-per-private-ip') or 25})")
    run("systemctl", "restart", i["unit"])
    ports, end, good = rpc_ports(i), time.time() + WAIT, False
    while time.time() < end and not good:
        time.sleep(3)
        try:
            live = open(f"/proc/{pid_of(i['unit'])}/cmdline").read()
            good = f"--rpc-max-connections-per-private-ip={per_ip}" in live and \
                all(rpc(a, "get_info")["height"] >= before for a in ports)
        except Exception:
            pass
    if not good:
        os.remove(p)
        run("systemctl", "daemon-reload")
        run("systemctl", "restart", i["unit"])
    start_missing(others)
    if not good:
        raise Stop("the node did not come up with the new limit; its previous settings are back")
    for a in ports:
        n = 0
        for _ in range(30):
            try:
                n += rpc(a, "get_info")["height"] > 0
            except Exception:
                pass
            time.sleep(0.5)
        say(f"  port {a[1]}: answered {n} of 30 calls")
    say("== FINISHED OK")


def switch_back(units):
    for i in reversed(units):
        if i["name"] != "veylorahd":
            run("systemctl", "stop", i["unit"])
            restore_wallet(i)
        if os.path.exists(dropin_path(i["unit"])):
            os.remove(dropin_path(i["unit"]))
    run("systemctl", "daemon-reload")
    for i in units:
        run("systemctl", "reset-failed", i["unit"])
        run("systemctl", "restart", i["unit"])


def undo():
    units, pools, _ = survey()
    mine = [i for i in units if os.path.exists(dropin_path(i["unit"]))]
    if not mine:
        raise Stop("nothing to undo")
    for i in mine:
        n = node_info(i) if i["name"] == "veylorahd" else None
        if n and n.get("height", 0) >= FORK:
            raise Stop(f"the chain is past block {FORK}; the previous version cannot follow it")
    before = active_services()
    for u in pools:
        run("systemctl", "stop", u, check=True)
    for i in mine:
        if i["name"] != "veylorahd":
            wait_idle(i["unit"])
    switch_back(mine)
    start_missing(before)
    time.sleep(SETTLE)
    for i in survey()[0]:
        say(describe(i))
    say("== UNDONE")


def check():
    units, pools, problems = survey()
    for i in units:
        say(describe(i))
    for p in problems + [r.strip() for r in boot_report()]:
        say("  NOTE: " + p)
    say("== done, nothing changed")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) == 2 else ""
    if cmd not in ("check", "upgrade", "more-connections", "undo"):
        sys.exit(__doc__)
    if os.geteuid():
        sys.exit("run it with sudo")
    try:
        sys.exit({"check": check, "upgrade": upgrade, "more-connections": more_connections, "undo": undo}[cmd]() or 0)
    except (Stop, subprocess.SubprocessError, OSError) as e:
        say(f"== STOPPED: {e}")
        sys.exit(1)
