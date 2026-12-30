#!/usr/bin/env python3
"""Offline tests of deploy/tor-watchdog: probes against a fake Tor, decisions against a fake systemd and clock."""
import contextlib, http.server, importlib.util, io, os, shutil, subprocess, sys, tempfile, threading, types, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import fake_tor


def load():
    path = os.path.join(HERE, "../../deploy/tor-watchdog/cairnport-tor-watchdog.py")
    spec = importlib.util.spec_from_file_location("wd", path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


ARB = "java --torControlPort=9051 --xmrNode=x"
SEED = "java --hiddenServiceAddress=x.onion --torControlPort=9161"


class Decisions(unittest.TestCase):
    def setUp(self):
        self.wd = wd = load()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        wd.STATE_DIR = tmp.name
        self.now = 1_000_000.0
        self.works, self.online, self.heals = True, True, True
        self.units = {"tor@default": ["active", 0.0, "tor"],
                      "cairnport-arb1.service": ["active", 50.0, ARB], "cairnport-arb2.service": ["active", 51.0, ARB]}
        self.calls, self.stops, self.stopped = [], [], 0
        wd.state_file = lambda name: os.path.join(tmp.name, "tor-state-" + name)
        wd.time = types.SimpleNamespace(time=lambda: self.now, monotonic=lambda: self.now - 900_000, sleep=self.sleep,
                                        strftime=lambda f, t: str(int(self.now)), gmtime=lambda: None)
        wd.tor_works = lambda name: "x.onion" if self.works else None
        wd.server_online = lambda: self.online
        self.own = True
        wd.own_onions = lambda name, units: {u: self.own for u in units}
        wd.save_report = lambda name: "report"
        wd.sh = self.sh

        self.rounds(1)              # it has worked once
        self.assertEqual(self.calls, [])

    def sleep(self, s):
        self.now += s

    def sh(self, *a, timeout=0):
        out = ""
        if a[1] == "show":
            s = self.units.get(a[2], ["inactive", 0, ""])
            out = f"ActiveState={s[0]}\nExecMainStartTimestampMonotonic={int(s[1] * 1e6)}\nUnitFileState=enabled\nInactiveEnterTimestampMonotonic={int(self.stopped * 1e6)}\nExecStart={{ argv[]={s[2]} ; }}\n"
        elif a[1] == "list-units":
            out = "".join(f"{u} loaded active running x\n" for u, s in self.units.items() if u.startswith("cairnport-") and s[0] == "active")
        elif a[1] == "stop":
            self.assertTrue(a[2].startswith("tor@"))
            self.stops.append(a[2])
        else:
            tor_start = a[1] == "start" and a[-1].startswith("tor@")
            if tor_start:
                self.assertEqual(self.stops.pop(), a[-1])
            self.calls.append(("restart", a[-1]) if tor_start else a[1:])
            self.units[a[-1]][:2] = ["active", self.wd.time.monotonic()]
            if a[-1].startswith("tor@"):
                self.works = self.heals
        return types.SimpleNamespace(stdout=out, stderr="", returncode=0)

    def rounds(self, n, step=300):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            for _ in range(n):
                self.wd.cmd_run()
                self.now += step
        return out.getvalue()

    def tor_restarts(self):
        return [c for c in self.calls if c == ("restart", "tor@default")]

    def test_healthy_does_nothing(self):
        self.rounds(20)
        self.assertEqual(self.calls, [])

    def test_stuck_tor_then_its_services(self):
        self.works = False
        self.rounds(2)
        self.assertEqual(self.calls, [])
        self.rounds(1)
        self.assertEqual(self.calls, [("restart", "tor@default"), ("try-restart", "--no-block", "cairnport-arb1.service"),
                                      ("try-restart", "--no-block", "cairnport-arb2.service")])
        self.rounds(10)
        self.assertEqual(len(self.calls), 3)

    def test_short_problem_is_ignored(self):
        for _ in range(5):
            self.works = False
            self.rounds(2)
            self.works = True
            self.rounds(1)
        self.assertEqual(self.calls, [])

    def test_bad_rounds_far_apart_do_not_add_up(self):
        self.works = False
        self.rounds(6, step=3600)
        self.assertEqual(self.calls, [])

    STATE = "Guard in=default rsa_id=AA\nTotalBuildTimes 1000\nCircuitBuildAbandonedCount {}\nCircuitBuildTimeBin 325 9\nTorVersion x\n"

    def tor_state(self, name, abandoned):
        with open(self.wd.state_file(name), "w") as f:
            f.write(self.STATE.format(abandoned))

    def test_spoiled_history_is_cleared_only_when_spoiled(self):
        for abandoned, kept in (100, True), (1000, False):
            self.tor_state("default", abandoned)
            self.assertEqual(self.wd.spoiled("default"), not kept)
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertTrue(self.wd.restart_tor("default"))
            with open(self.wd.state_file("default")) as f:
                self.assertEqual(f.read(), self.STATE.format(abandoned) if kept else "Guard in=default rsa_id=AA\nTorVersion x\n")
        self.assertEqual(self.wd.history("default"), (0, 0))

    def test_tor_is_started_even_if_clearing_fails(self):
        def interrupted(name):
            raise SystemExit(1)
        self.tor_state("default", 1000)
        self.wd.clear_history = interrupted
        self.assertRaises(SystemExit, self.wd.restart_tor, "default")
        self.assertEqual(self.calls, [("restart", "tor@default")])

    def test_repair(self):
        def repair():
            with contextlib.redirect_stdout(io.StringIO()):
                self.wd.cmd_repair()
        self.tor_state("default", 100)
        repair()
        self.assertEqual(self.calls, [])
        self.tor_state("default", 990)
        repair()
        self.assertEqual(self.tor_restarts(), [("restart", "tor@default")])
        self.assertEqual(len(self.calls), 3)        # and the two services that used it
        self.works = False
        repair()
        self.assertEqual(len(self.tor_restarts()), 2)

    def test_server_offline(self):
        self.works = self.online = False
        self.assertIn("cannot reach the internet", self.rounds(30))
        self.assertEqual(self.calls, [])

    def test_young_tor_gets_time(self):
        self.works = False
        self.units["tor@default"][1] = self.wd.time.monotonic()
        self.rounds(2)
        self.assertEqual(self.wd.load_state()["default"].get("fails", 0), 0)

    def test_no_restart_loop_when_restarts_do_not_help(self):
        self.works = self.heals = False
        self.rounds(288)            # more than a day
        self.assertLessEqual(len(self.tor_restarts()), 6)
        self.assertGreaterEqual(len(self.tor_restarts()), 4)
        # services are left alone while Tor is dead, and restarted once when it is back
        self.assertEqual(len(self.calls), len(self.tor_restarts()))
        self.works = True
        self.rounds(3)
        self.assertEqual(len(self.calls), len(self.tor_restarts()) + 2)

    def test_tor_restarted_by_someone_else(self):
        self.units["tor@default"][1] = 5000.0       # e.g. a package update
        self.rounds(3)
        self.assertEqual(self.calls, [("try-restart", "--no-block", "cairnport-arb1.service"),
                                      ("try-restart", "--no-block", "cairnport-arb2.service")])

    def test_started_together_at_boot(self):
        self.units["tor@default"][1] = 55.0
        self.rounds(3)
        self.assertEqual(self.calls, [])

    def test_stopped_tor_and_foreign_tor_are_left_alone(self):
        self.works = False
        self.units["tor@default"][0] = "inactive"
        self.rounds(5)
        self.units["tor@default"][0] = "active"
        del self.units["cairnport-arb1.service"], self.units["cairnport-arb2.service"]
        self.rounds(5)
        self.assertEqual(self.calls, [])

    def test_failed_tor_is_started(self):
        self.units["tor@default"][0] = "failed"
        self.rounds(3)
        self.assertEqual(len(self.tor_restarts()), 1)

    def test_own_onion_dead_while_tor_works(self):
        self.own = False
        self.rounds(3)
        self.assertEqual(self.calls, [])
        self.rounds(1)
        self.assertEqual([c[-1] for c in self.calls], ["cairnport-arb1.service", "cairnport-arb2.service"])
        self.rounds(284)            # a day: backs off, never touches Tor
        self.assertLessEqual(len(self.calls), 12)
        self.assertEqual(self.tor_restarts(), [])

    def test_a_test_that_never_worked_restarts_nothing(self):
        os.unlink(os.path.join(self.wd.STATE_DIR, "state.json"))
        self.own = False
        self.assertIn("never worked for it", self.rounds(10))
        os.unlink(os.path.join(self.wd.STATE_DIR, "state.json"))
        self.works = False
        self.assertIn("never worked on this server", self.rounds(10))
        self.assertEqual(self.calls, [])

    def test_own_onion_unknown_or_service_young(self):
        self.own = None
        self.rounds(10)
        self.own = False
        for u in "cairnport-arb1.service", "cairnport-arb2.service":
            self.units[u][1] = self.wd.time.monotonic()
        self.rounds(4)
        self.assertEqual(self.calls, [])

    def test_system_tor_stays_watched_after_the_move(self):
        self.units["tor@cparb"] = ["active", 0.0, "tor"]
        for u in "cairnport-arb1.service", "cairnport-arb2.service":
            self.units[u][2] = ARB.replace("9051", "9191")
        self.assertEqual([n for n, _ in self.wd.watched()], ["default", "cparb"])
        self.units["tor@cparb"][1] = 5000.0
        self.rounds(1)
        self.assertEqual([c[-1] for c in self.calls], ["cairnport-arb1.service", "cairnport-arb2.service"])

    def test_seed_node_is_left_to_systemd(self):
        self.units = {"tor@cpseed": ["active", 500.0, "tor"], "cairnport-seed.service": ["active", 50.0, SEED]}
        self.rounds(2)
        self.assertEqual(self.calls, [])
        self.works = False
        self.rounds(3)
        self.assertEqual(self.calls, [("restart", "tor@cpseed")])

    def price_server(self):
        self.units = {"tor@cpprice": ["active", 0.0, "tor"], "tor@cpseed": ["active", 0.0, "tor"],
                      "cairnport-price.service": ["active", 50.0, "price"]}
        self.prices = self.onion = True
        self.wd.torrc_onion = lambda n: (("p.onion", 80), ("127.0.0.1", 8078)) if n == "cpprice" else None
        self.wd.program_answers = lambda n, local: self.prices
        self.wd.onion_answers = lambda n, onion: self.onion
        self.rounds(1)
        self.assertEqual(self.calls, [])

    def test_price_node_without_prices(self):
        self.price_server()
        self.prices = False
        self.rounds(2)
        self.assertEqual(self.calls, [])
        self.rounds(1)              # its Tor looks names up, but no exchange answers: that Tor is restarted
        self.assertEqual(self.calls, [("restart", "tor@cpprice")])
        self.assertIn("next restart in", self.rounds(284))      # a day
        self.assertEqual({c[-1] for c in self.calls}, {"tor@cpprice"})
        self.assertGreaterEqual(len(self.calls), 12)            # keeps trying, about once an hour
        self.assertLessEqual(len(self.calls), 24)

    def test_repair_price_node_without_prices(self):
        self.price_server()

        def repair():
            with contextlib.redirect_stdout(io.StringIO()) as out:
                self.wd.cmd_repair()
            return out.getvalue()
        repair()
        self.assertEqual(self.calls, [])
        self.prices = False
        self.units["cairnport-price.service"][1] = self.wd.time.monotonic()    # still fetching its first prices
        repair()
        self.assertEqual(self.calls, [])
        self.units["cairnport-price.service"][1] = 50.0
        self.assertIn("because the price node has no prices", repair())
        self.assertEqual(self.calls, [("restart", "tor@cpprice")])

    def test_price_onion_dead_while_its_tor_looks_names_up(self):
        self.price_server()
        self.onion = None           # nothing can tell
        self.rounds(10)
        self.assertEqual(self.calls, [])
        self.onion = False
        self.rounds(4)
        self.assertEqual(self.calls, [("restart", "tor@cpprice")])
        self.rounds(284)
        self.assertLessEqual(len(self.calls), 24)

    def test_price_node_stopped_with_its_tor_is_started(self):
        self.price_server()
        self.units["cairnport-price.service"][:1] = ["inactive"]
        self.units["tor@cpprice"][1] = 5000.0
        self.stopped = 4990.0
        self.rounds(1)
        self.assertEqual(self.calls, [("start", "--no-block", "cairnport-price.service")])

    def test_price_node_stopped_by_a_person_stays_stopped(self):
        self.price_server()
        self.units["cairnport-price.service"][:1] = ["inactive"]
        self.stopped = 4000.0
        self.rounds(5)
        self.assertEqual(self.calls, [])

    def test_similar_control_port_does_not_match(self):
        self.units["cairnport-x.service"] = ["active", 1.0, "java --torControlPort=90510"]
        self.assertNotIn("cairnport-x.service", self.wd.dependents(9051))


class Probes(unittest.TestCase):
    def setUp(self):
        self.wd = load()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.wd.STATE_DIR = tmp.name
        self.stuck = os.path.join(tmp.name, "stuck")
        self.srv = fake_tor.start(0, 0, self.stuck, 0)
        self.addCleanup(lambda: [(s.shutdown(), s.server_close()) for s in self.srv])
        socks, control, dns = (s.server_address[1] for s in self.srv)
        cookie = os.path.join(tmp.name, "cookie")
        with open(cookie, "wb") as f:
            f.write(b"x" * 32)
        self.wd.INSTANCES = {"a": {"socks": socks, "control": control, "cookie": cookie},
                             "b": {"dns": dns, "control": control, "cookie": cookie}}

    def test_working_and_stuck(self):
        for name in "a", "b":
            self.assertTrue(self.wd.tor_works(name, 2, 2))
        with open(self.stuck, "w") as f:
            f.write("all")
        for name in "a", "b":
            self.assertIsNone(self.wd.tor_works(name, 1, 1))

    def test_own_onions(self):
        d = os.path.dirname(self.stuck)
        with open(os.path.join(d, "cairnport-arbitrator-identity-VEY_MAINNET.txt"), "w") as f:
            f.write("a" * 56 + ".onion:9991|" + "0" * 64 + "\n")
        self.wd.show = lambda u: {"ExecStart": f"java --appDataDir={d if u == 'x' else '/nowhere'} --nodePort=9991"}
        self.assertEqual(self.wd.own_onions("a", ["x", "y"], 2), {"x": True, "y": None})
        with open(self.stuck, "w") as f:
            f.write("all")
        self.assertEqual(self.wd.own_onions("a", ["x"], 1), {"x": False})

    @unittest.skipUnless(shutil.which("curl"), "needs curl")
    def test_fake_tor_speaks_real_socks5(self):
        """curl, an independent client, agrees with the probe about the same server: refused, then connected."""
        def curl():
            return subprocess.run(["curl", "-s", "-m", "3", "--proxy", f"socks5h://u:p@127.0.0.1:{self.wd.INSTANCES['a']['socks']}",
                                   "http://x.onion/"], env={"PATH": os.environ["PATH"]}).returncode
        self.assertEqual(curl(), 52)        # connected through the proxy, then an empty answer
        with open(self.stuck, "w") as f:
            f.write("all")
        self.assertEqual(curl(), 97)        # the proxy refused

    def test_nothing_listens(self):
        self.wd.INSTANCES["a"]["socks"] = 1
        self.assertIsNone(self.wd.tor_works("a", 1, 1))

    def test_one_answer_is_enough(self):
        self.assertIsNotNone(self.wd.any_ok([(lambda t: False,), (lambda t: True,)], 2))

    def test_circuit_counts_per_onion(self):
        counts, reasons, streams = self.wd.watch_circuits("a", 1)
        self.assertEqual(counts[("HS_SERVICE_REND", "b" * 56)], {"LAUNCHED": 2, "FAILED": 1})
        self.assertEqual(counts[("GENERAL", "-")], {"BUILT": 1})
        self.assertEqual(reasons, {("failed", "HS_SERVICE_REND", "b" * 56, "TIMEOUT HSSR_CONNECTING"): 1})
        self.assertEqual(streams, {("b" * 56, "80"): {"NEW": 1}, ("-", "any"): {"NEW": 1}})
        self.assertEqual({o[:-6] for o, _ in self.wd.ONIONS} - set(self.wd.LABELS), set())

    def test_onion_in_tors_settings(self):
        d = os.path.dirname(self.stuck)
        self.wd.TORRC = os.path.join(d, "torrc.{}")
        with open(os.path.join(HERE, "../../deploy/servers/files/torrc.cpprice")) as f, open(self.wd.TORRC.format("cpprice"), "w") as g:
            g.write(f.read().replace("/var/lib/tor-instances/cpprice/price", d))
        self.assertIsNone(self.wd.torrc_onion("cpprice"))
        with open(os.path.join(d, "hostname"), "w") as f:
            f.write("p.onion\n")
        self.assertEqual(self.wd.torrc_onion("cpprice"), (("p.onion", 80), ("127.0.0.1", 8078)))
        self.wd.INSTANCES = {"cpseed": self.wd.INSTANCES["a"], "cpprice": self.wd.INSTANCES["b"], "cpweb": {"dns": 1}}
        self.wd.show = lambda u: {"ActiveState": "active"}
        self.assertTrue(self.wd.onion_answers("cpprice", ("p.onion", 80), 2))
        self.wd.show = lambda u: {"ActiveState": "inactive"}
        self.assertIsNone(self.wd.onion_answers("cpprice", ("p.onion", 80), 2))

    def test_prices(self):
        body = [b'{"data": [{"price": 1}]}']

        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                self.end_headers()
                self.wfile.write(body[0])

            def log_message(self, *a):
                pass
        s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.addCleanup(s.server_close)
        self.addCleanup(s.shutdown)
        threading.Thread(target=s.serve_forever, daemon=True).start()
        self.wd.PRICES = f"http://127.0.0.1:{s.server_address[1]}/getAllMarketPrices"
        self.assertTrue(self.wd.program_answers("cpprice", None))
        for bad in b'{"data": []}', b"[]", b"oops":
            body[0] = bad
            self.assertFalse(self.wd.program_answers("cpprice", None))
        self.wd.PRICES = "http://127.0.0.1:1/"
        self.assertFalse(self.wd.program_answers("cpprice", None))

    def test_report_has_counts_and_no_onions(self):
        path = self.wd.save_report("a")
        with open(path) as f:
            text = f.read()
        self.assertIn('"BUILT GENERAL": 2', text)
        self.assertNotIn("secretonion", text)
        self.assertEqual(os.stat(path).st_mode & 0o777, 0o600)


if __name__ == "__main__":
    unittest.main()
