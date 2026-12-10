"""Second sweep N-1: the checkpoint signing tool (scripts/vey-checkpoints/vey_checkpoints.py).

Offline: two fake VEY nodes on localhost, throwaway keys in a temporary folder. Includes the
signature vector that veylorahd's own unit test (cairnport_checkpoint_tests) verifies, so the
tool and the daemon agree on the format. Run: python3 -I tests/vey-checkpoints/test_vey_checkpoints.py
"""
import http.server
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / 'scripts/vey-checkpoints/vey_checkpoints.py'
spec = importlib.util.spec_from_file_location('vey_checkpoints', SCRIPT)
vc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(vc)

GENESIS = '11' * 32


def fake_node(chain, received):
    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_POST(self):
            req = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
            m, p = req['method'], req.get('params', {})
            if m == 'get_info':
                result = {'nettype': 'fakechain', 'height': len(chain)}
            elif m == 'get_block_header_by_height':
                result = {'block_header': {'hash': chain[p['height']]}}
            elif m == 'set_signed_checkpoints':
                received.append(p['checkpoints'])
                result = {'status': 'OK', 'sequence': 1, 'height': 2}
            else:
                result = None
            out = json.dumps({'jsonrpc': '2.0', 'id': '0', 'result': result}).encode()
            self.send_response(200)
            self.send_header('Content-Length', str(len(out)))
            self.end_headers()
            self.wfile.write(out)

    server = http.server.HTTPServer(('127.0.0.1', 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, 'http://127.0.0.1:%d' % server.server_port


class ToolTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.d = Path(self.tmp.name)
        self.chain = [GENESIS] + ['%02x' % i * 32 for i in range(1, 40)]
        self.received = []
        self.servers = []
        self.urls = []
        for _ in range(2):
            s, u = fake_node(self.chain, self.received)
            self.servers.append(s)
            self.urls.append(u)
            self.addCleanup(s.server_close)
            self.addCleanup(s.shutdown)
        self.keys = []
        for i in range(3):
            k = self.d / ('k%d.pem' % i)
            pub = self.run_tool('keygen', str(k)).stdout.strip()
            self.keys.append((k, pub))

    def run_tool(self, *args, check=True, stdin=None):
        r = subprocess.run([sys.executable, '-I', str(SCRIPT), *args], capture_output=True, text=True, input=stdin)
        if check and r.returncode != 0:
            raise AssertionError(r.stderr)
        return r

    def make(self, *extra):
        body = self.d / 'body.txt'
        args = ['make', '-o', str(body)]
        for u in self.urls:
            args += ['--node', u]
        self.run_tool(*args, *extra)
        return body

    def sign(self, body, i):
        out = self.d / ('sig%d' % i)
        self.run_tool('sign', str(body), '--key', str(self.keys[i][0]), '-o', str(out), '--yes')
        return out

    def pub_args(self):
        args = []
        for _, pub in self.keys:
            args += ['--pubkey', pub]
        return args

    def test_make_sign_assemble_verify_push(self):
        body = self.make('--sequence', '5')
        text = body.read_text()
        self.assertIn('network fakechain\ngenesis %s\nsequence 5\n' % GENESIS, text)
        self.assertIn('checkpoint 29 %s\n' % self.chain[29], text)  # tip 39, delay 10
        s0, s2 = self.sign(body, 0), self.sign(body, 2)
        final = self.d / 'final.txt'
        self.run_tool('assemble', str(body), str(s0), str(s2), *self.pub_args(), '--threshold', '2', '-o', str(final))
        self.run_tool('verify', str(final), *self.pub_args(), '--threshold', '2', '--network', 'fakechain', '--genesis', GENESIS)
        self.assertNotEqual(self.run_tool('verify', str(final), *self.pub_args(), '--threshold', '3', check=False).returncode, 0)
        self.assertNotEqual(self.run_tool('verify', str(final), *self.pub_args(), '--threshold', '2', '--network', 'mainnet', check=False).returncode, 0)
        self.run_tool('push', str(final), '--node', self.urls[0])
        self.assertEqual(self.received, [final.read_text()])

    def test_threshold_not_met(self):
        body = self.make()
        s0 = self.sign(body, 0)
        r = self.run_tool('assemble', str(body), str(s0), str(s0), *self.pub_args(), '--threshold', '2', '-o', str(self.d / 'f'), check=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn('1 valid signature', r.stderr)

    def test_tampered_body_fails(self):
        body = self.make()
        s0, s1 = self.sign(body, 0), self.sign(body, 1)
        body.write_text(body.read_text().replace(self.chain[29], 'ee' * 32))
        r = self.run_tool('assemble', str(body), str(s0), str(s1), *self.pub_args(), '-o', str(self.d / 'f'), check=False)
        self.assertNotEqual(r.returncode, 0)

    def test_nodes_must_agree(self):
        other = list(self.chain)
        other[29] = 'ff' * 32
        s, u = fake_node(other, [])  # a second node that sees another chain
        self.addCleanup(s.server_close)
        self.addCleanup(s.shutdown)
        r = self.run_tool('make', '-o', str(self.d / 'b'), '--node', self.urls[0], '--node', u, check=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn('disagree', r.stderr)
        r = self.run_tool('make', '-o', str(self.d / 'b'), '--node', self.urls[0], check=False)
        self.assertIn('at least 2', r.stderr)
        r = self.run_tool('make', '-o', str(self.d / 'b'), '--node', self.urls[0], '--node', self.urls[1], '--height', '35', check=False)
        self.assertIn('below the common tip', r.stderr)

    def test_sign_asks_for_yes(self):
        body = self.make()
        r = self.run_tool('sign', str(body), '--key', str(self.keys[0][0]), stdin='no\n', check=False)
        self.assertNotEqual(r.returncode, 0)
        r = self.run_tool('sign', str(body), '--key', str(self.keys[0][0]), stdin='yes\n')
        self.assertTrue(r.stdout.startswith('signature ' + self.keys[0][1]))

    def test_keys_stay_out_of_repositories(self):
        repo = self.d / 'repo'
        repo.mkdir()
        subprocess.run(['git', 'init', '-q', str(repo)], check=True)
        r = self.run_tool('keygen', str(repo / 'k.pem'), check=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertFalse((repo / 'k.pem').exists())
        os.chmod(self.keys[0][0], 0o644)
        r = self.run_tool('sign', str(self.make()), '--key', str(self.keys[0][0]), '--yes', check=False)
        self.assertIn('other users', r.stderr)

    def test_daemon_test_vector(self):
        # Same body, key and signature as veylorahd's cairnport_checkpoint_tests.
        body = vc.make_body('fakechain', '11' * 32, 7, 1765000000, [(10, 'aa' * 32), (20, 'bb' * 32)])
        pub = '8205b4d986ca751517090a30fabea5fa65a22bc18a95e46f6f124ea205b8a018'
        sig = '96db5c2e223a79234e05c43570ea0b292eef4ce567868312dd731831ecda6124b3c361a226c375ebcb6cd262f1a887fe8857b7e12072da1c57a791e7fe7de006'
        self.assertTrue(vc.verify_one(body, pub, sig))
        self.assertFalse(vc.verify_one(body.replace('sequence 7', 'sequence 8'), pub, sig))

    def test_parser_matches_daemon_rules(self):
        body = vc.make_body('fakechain', GENESIS, 1, 2, [(10, 'aa' * 32)])
        for bad in (body.replace('\n', '\r\n'), body[:-1], body.replace('checkpoint 10', 'checkpoint 010'),
                    body.replace('sequence 1', 'sequence 01'), body.replace('issued 2', 'issued 02'),
                    body.replace('v1', 'v2'), body + 'checkpoint 5 ' + 'bb' * 32 + '\n'):
            with self.subTest(bad=bad[:40]):
                with self.assertRaises(vc.Refused):
                    vc.parse(bad)


    def test_files_are_read_and_written_with_lf_line_ends(self):
        """Review I-1: CRLF files are normalised on reading; writing gives LF bytes on every
        platform (so a Windows signer signs the bytes the nodes check)."""
        body = vc.make_body('fakechain', GENESIS, 1, 2, [(10, 'aa' * 32)])
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / 'body'
            f.write_bytes(body.replace('\n', '\r\n').encode())
            self.assertEqual(vc.read_file(f), body)
            vc.write_file(f, body)
            self.assertNotIn(b'\r', f.read_bytes())
            self.assertEqual(vc.parse(vc.read_file(f))['sequence'], 1)


if __name__ == '__main__':
    unittest.main()
