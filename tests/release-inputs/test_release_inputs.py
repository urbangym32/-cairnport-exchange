"""Second sweep EP-5: release trust inputs come from reviewed files and are fully checked.

Offline: uses the Bitcoin genesis header (proof of work is real, its difficulty is far below the
mainnet floor, which is what the floor test needs). Run: python3 -I tests/release-inputs/test_release_inputs.py
"""
import importlib.util
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / 'scripts/release-inputs.py'
spec = importlib.util.spec_from_file_location('release_inputs', SCRIPT)
ri = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ri)

GENESIS_HASH = '000000000019d6689c085ae165831e934ff763ae46a2a6c172b3f1b60a8ce26f'
GENESIS_HEADER = ('0100000000000000000000000000000000000000000000000000000000000000000000003ba3edfd7a7b12b27a'
                  'c72c3e67768f617fc81bc3888a51323a9fb8aa4b1e5e4a29ab5f49ffff001d1dac2b7c')
GENESIS_TIME = 1231006505
GENESIS_BITS = 0x1D00FFFF
ONION = 'a' * 52 + 'bcdq.onion'


class CheckpointTests(unittest.TestCase):
    def ok(self, **kw):
        args = dict(min_bits=GENESIS_BITS, now=GENESIS_TIME + 3600)
        args.update(kw)
        return ri.check_checkpoint(900001, GENESIS_HASH, GENESIS_HEADER, **args)

    def test_real_header_passes_with_its_own_floor(self):
        self.assertEqual(self.ok()['bits'], GENESIS_BITS)

    def test_mainnet_floor_refuses_cheap_headers(self):
        # Proof of work is valid, but 2^32-hash difficulty is far below the floor (the old
        # "starts with 00000000" check accepted such a header).
        with self.assertRaisesRegex(ValueError, 'floor'):
            self.ok(min_bits=ri.MIN_WORK_TARGET_BITS)

    def test_hash_must_match_header(self):
        with self.assertRaisesRegex(ValueError, 'does not hash'):
            ri.check_checkpoint(900001, '00000000' + GENESIS_HASH[8:-1] + '0', GENESIS_HEADER, min_bits=GENESIS_BITS, now=GENESIS_TIME)

    def test_proof_of_work_is_checked(self):
        header = GENESIS_HEADER[:-8] + '00000000'  # other nonce
        with self.assertRaisesRegex(ValueError, 'target'):
            ri.check_checkpoint(900001, ri.block_hash(bytes.fromhex(header)), header, min_bits=GENESIS_BITS, now=GENESIS_TIME)

    def test_format_and_height(self):
        with self.assertRaises(ValueError):
            ri.check_checkpoint(900001, GENESIS_HASH.upper(), GENESIS_HEADER, min_bits=GENESIS_BITS, now=GENESIS_TIME)
        with self.assertRaises(ValueError):
            ri.check_checkpoint(900001, GENESIS_HASH, GENESIS_HEADER[:-2], min_bits=GENESIS_BITS, now=GENESIS_TIME)
        with self.assertRaisesRegex(ValueError, 'height'):
            ri.check_checkpoint(100, GENESIS_HASH, GENESIS_HEADER, min_bits=GENESIS_BITS, now=GENESIS_TIME)

    def test_release_age_rules(self):
        with self.assertRaisesRegex(ValueError, 'future'):
            self.ok(now=GENESIS_TIME - 3 * 3600)
        with self.assertRaisesRegex(ValueError, 'too recent'):
            self.ok(release=True)
        with self.assertRaisesRegex(ValueError, 'twelve weeks'):
            self.ok(release=True, now=GENESIS_TIME + 13 * 7 * 24 * 3600)
        self.ok(release=True, now=GENESIS_TIME + 2 * 24 * 3600)

    def test_target_from_bits(self):
        self.assertEqual(ri.target_from_bits(0x1D00FFFF), 0xFFFF << 208)
        self.assertEqual(ri.target_from_bits(0x1707FFF8), 0x07FFF8 << 160)


class FileTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root / 'swap/portwallet/release-inputs').mkdir(parents=True)
        self.cp = self.root / ri.CHECKPOINTS
        self.el = self.root / ri.ELECTRUM
        self.cp.write_text('# comment\n')
        self.el.write_text('# comment\n')

    def run_script(self, *args):
        return subprocess.run([sys.executable, '-I', str(SCRIPT), '--root', str(self.root), *args], capture_output=True, text=True)

    def test_checkpoint_file(self):
        self.cp.write_text('900001 %s %s\n' % (GENESIS_HASH, GENESIS_HEADER))
        self.assertEqual(len(ri.read_checkpoints(self.root, min_bits=GENESIS_BITS, now=GENESIS_TIME)), 1)
        with self.assertRaisesRegex(ValueError, 'floor'):
            ri.read_checkpoints(self.root, now=GENESIS_TIME)
        self.cp.write_text('900001 %s\n' % GENESIS_HASH)
        with self.assertRaisesRegex(ValueError, 'expected'):
            ri.read_checkpoints(self.root)

    def test_release_needs_checkpoint_but_no_own_servers(self):
        with self.assertRaisesRegex(ValueError, 'no checkpoint'):
            ri.read_checkpoints(self.root, release=True)
        self.el.write_text('')
        self.assertEqual(ri.read_electrum(self.root, release=True), [])
        self.el.write_text('tcp://%s:50001\n' % ONION)
        self.assertEqual(len(ri.read_electrum(self.root, release=True)), 1)
        self.el.write_text('tcp://%s:50001\nssl://electrum.cairnport-example.net:50002\n' % ONION)
        self.assertEqual(len(ri.read_electrum(self.root, release=True)), 2)

    def test_rendezvous_points(self):
        peer = '12D3KooWEptgaMFJDto8vaAKYkB6bqUgpPxi2pdY6vAPFgUmJmH9'
        rdv = self.root / ri.RENDEZVOUS
        with self.assertRaisesRegex(ValueError, 'no rendezvous point'):
            ri.read_rendezvous(self.root, release=True)
        good = '/onion3/%s:8888/p2p/%s' % (ONION[:-6], peer)
        rdv.write_text('# comment\n%s\n' % good)
        self.assertEqual(ri.read_rendezvous(self.root, release=True), [good])
        for bad in ('/ip4/1.2.3.4/tcp/8888/p2p/%s' % peer, '/onion3/%s:8888' % ONION[:-6],
                    '/onion3/%s:70000/p2p/%s' % (ONION[:-6], peer), good + '\n' + good):
            rdv.write_text(bad + '\n')
            with self.assertRaises(ValueError):
                ri.read_rendezvous(self.root)

    def test_electrum_format(self):
        for bad in ('tcp://electrum.example.net:50001', 'http://%s:50001' % ONION, 'tcp://short.onion:50001',
                    'tcp://%s' % ONION, 'tcp://%s:70000' % ONION, 'tcp://%s:50001\ntcp://%s:50001' % (ONION, ONION)):
            with self.subTest(bad=bad):
                self.el.write_text(bad + '\n')
                with self.assertRaises(ValueError):
                    ri.read_electrum(self.root)

    def test_variable_must_match_file(self):
        self.el.write_text('tcp://%s:50001\n' % ONION)
        env = self.root / 'github_env'
        r = self.run_script('env', '--github-env', str(env), '--var-electrum', 'tcp://%s:50002' % ONION)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn('differs from the reviewed file', r.stderr)
        self.assertFalse(env.exists())
        r = self.run_script('env', '--github-env', str(env), '--var-btc', '1000000:' + '0' * 64)
        self.assertNotEqual(r.returncode, 0)
        r = self.run_script('env', '--github-env', str(env), '--var-electrum', ' TCP://%s:50001 ' % ONION.upper())
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn('VITE_CAIRNPORT_ELECTRUM_MAINNET=tcp://%s:50001' % ONION, env.read_text())
        self.assertIn('CAIRNPORT_BTC_CHECKPOINTS=\n', env.read_text())

    def test_release_env_refuses_empty_files(self):
        r = self.run_script('env', '--release', '--github-env', str(self.root / 'e'))
        self.assertNotEqual(r.returncode, 0)

    def test_notice_and_sellers(self):
        """Review L-3: the release notice key/url and the verified sellers come from reviewed
        files; a release needs them; a variable must match the file."""
        notice = self.root / ri.NOTICE
        sellers = self.root / ri.SELLERS
        env = self.root / 'github_env'
        self.assertEqual(ri.read_notice(self.root), ('', ''))
        with self.assertRaisesRegex(ValueError, 'needs the release notice'):
            ri.read_notice(self.root, release=True)
        with self.assertRaisesRegex(ValueError, 'no verified seller'):
            ri.read_sellers(self.root, release=True)
        for bad in ('key ' + 'A' * 64, 'key ' + 'a' * 63, 'url http://example.org/n.json', 'url https://x.example', 'nonsense'):
            with self.subTest(bad=bad):
                notice.write_text(bad + '\n')
                with self.assertRaises(ValueError):
                    ri.read_notice(self.root)
        notice.write_text('key %s\nurl https://cairnport.example/portwallet/notice.json\n' % ('ab' * 32))
        self.assertEqual(ri.read_notice(self.root, release=True)[0], 'ab' * 32)
        peer = '12D3KooWQYhTNQdmr3ArTeUHRYzFg94BKyTkoWBDWez9kSCVe2Xo'
        sellers.write_text(peer + '\n')
        self.assertEqual(ri.read_sellers(self.root, release=True), [peer])
        sellers.write_text('not-a-peer\n')
        with self.assertRaises(ValueError):
            ri.read_sellers(self.root)
        sellers.write_text(peer + '\n')
        r = self.run_script('env', '--github-env', str(env), '--var-sellers', peer.lower())
        self.assertNotEqual(r.returncode, 0)
        r = self.run_script('env', '--github-env', str(env), '--var-notice-key', 'cd' * 32)
        self.assertNotEqual(r.returncode, 0)
        r = self.run_script('env', '--github-env', str(env), '--var-sellers', peer)
        self.assertEqual(r.returncode, 0, r.stderr)
        text = env.read_text()
        self.assertIn('CAIRNPORT_VERIFIED_SELLERS=%s\n' % peer, text)
        self.assertIn('CAIRNPORT_RELEASE_NOTICE_KEY=%s\n' % ('ab' * 32), text)

    def test_manifest(self):
        self.el.write_text('tcp://%s:50001\n' % ONION)
        out = self.root / 'RELEASE-INPUTS.txt'
        r = self.run_script('manifest', str(out))
        self.assertEqual(r.returncode, 0, r.stderr)
        text = out.read_text()
        self.assertIn('electrum-server tcp://%s:50001' % ONION, text)
        self.assertIn('file-sha256', text)


if __name__ == '__main__':
    unittest.main()
