"""Second sweep TOR-3: offline tests of scripts/check-tor-versions.py (no network).
Run: python3 -I tests/tor-versions/test_check_tor_versions.py
"""
import importlib.util
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('tor_versions', ROOT / 'scripts/check-tor-versions.py')
tv = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tv)

CONSENSUS = 'network-status-version 3\nvote-status consensus\nclient-versions 0.4.8.21,0.4.9.17,0.4.9.18\nserver-versions 0.4.9.18\n'
LISTING = '<a href="tor-0.4.8.21.tar.gz">x</a><a href="tor-0.4.9.18.tar.gz">x</a><a href="tor-0.4.9.9.tar.gz">x</a><a href="tor-0.5.0.1-alpha.tar.gz">'
COLLECTOR = '<a href="2026-12-10-05-00-00-consensus">a</a><a href="2026-12-10-06-00-00-consensus">b</a>'


class TorVersionTests(unittest.TestCase):
    def test_parsers(self):
        self.assertEqual(tv.latest_tor_browser('{"version": "16.0.4", "downloads": {}}'), '16.0.4')
        self.assertEqual(tv.latest_stable_tor(LISTING), '0.4.9.18')
        self.assertEqual(tv.newest_consensus_name(COLLECTOR), '2026-12-10-06-00-00-consensus')
        self.assertEqual(tv.recommended_client_versions(CONSENSUS), ['0.4.8.21', '0.4.9.17', '0.4.9.18'])
        self.assertLess(tv.vkey('0.4.9.9'), tv.vkey('0.4.9.17'))

    def test_current_pins_pass(self):
        errors, warnings = tv.compare({'portwallet': '16.0.4'}, {'haveno linux32': '15.0.26'},
                                      {'electrum': '0.4.9.18'}, '16.0.4', '0.4.9.18', ['0.4.9.17', '0.4.9.18'])
        self.assertEqual(errors, [])
        self.assertEqual(len(warnings), 1)

    def test_old_tor_browser_fails(self):
        errors, _ = tv.compare({'portwallet': '16.0.3'}, {}, {}, '16.0.4', '0.4.9.18', ['0.4.9.18'])
        self.assertEqual(len(errors), 1)

    def test_not_recommended_tor_fails(self):
        errors, _ = tv.compare({}, {}, {'electrum': '0.4.9.12'}, '16.0.4', '0.4.9.18', ['0.4.9.17', '0.4.9.18'])
        self.assertTrue(any('no longer recommend' in e for e in errors))

    def test_newer_release_in_series_fails(self):
        errors, _ = tv.compare({}, {}, {'haveno tor': '0.4.9.17'}, '16.0.4', '0.4.9.18', ['0.4.9.17', '0.4.9.18'])
        self.assertTrue(any('0.4.9.18 is out' in e for e in errors))

    def test_missing_pin_fails(self):
        errors, _ = tv.compare({'portwallet': None}, {}, {'electrum': None}, '16.0.4', '0.4.9.18', ['0.4.9.18'])
        self.assertEqual(len(errors), 2)

    def test_repository_pins_are_found(self):
        if not (ROOT / 'deploy/electrum/Dockerfile.tor').exists():
            self.skipTest('not in the repository')
        pins, legacy, tor = tv.read_pins(ROOT)
        self.assertTrue(all(pins.values()), pins)
        self.assertTrue(all(tor.values()), tor)
        self.assertIn('haveno linux32', legacy)


if __name__ == '__main__':
    unittest.main()
