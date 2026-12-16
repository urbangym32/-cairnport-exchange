#!/usr/bin/env python3
"""Second sweep N-1: signed checkpoints and the deep-reorg limit on real veylorahd nodes.

Private, isolated testnet nodes on 127.0.0.1 only (fixed difficulty 1; Veylorah's daemon has no
regtest mode); nothing else is contacted. Needs a veylorahd built from Veylorah 56207ef +
patches/veylorah-fcmp (0012 and later):

  python3 -I tests/vey-checkpoints/regtest_signed_checkpoints.py /path/to/veylorahd

Checks:
  1. a node with --max-reorg-depth 3 refuses a 5-block-deep reorganization to a chain with more
     work, stays on its chain, and reports it in get_info;
  2. a signed checkpoint (2 of 3 keys) on the other chain makes the node switch anyway;
  3. a signed checkpoint that conflicts with a node's own chain rolls it back, and it then syncs
     to the checkpointed chain;
  4. files with one signature, an older sequence, or keys outside the set are refused; the same
     file again is accepted without change;
  5. set_max_reorg_depth (operator action) lets a refused reorganization through;
  6. mainnet refuses --signed-checkpoint-key;
  7. (review M-2) a chain with at least twice the work since the split is followed despite the
     limit, so a node that was fed a weaker chain (eclipse, partition) recovers on its own.

The limit applies only while the other chain has less than twice the work since the split, so
the chains below are sized for that (fixed difficulty 1: work = blocks).
"""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('vey_checkpoints', ROOT / 'scripts/vey-checkpoints/vey_checkpoints.py')
vc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(vc)

# A testnet address made from fixed test scalars (mainnet/test_configure.py, prefix 121); the coins
# mined to it on these throwaway chains are never spent.
MINER = 'MG81kEKGupc6aHD3NZpCbQHyTNyUrsUqNgqzCKoQ6KJkWzK5AYmjKHUjYHBeAjXy6PQe4QCcaa6aSbq9e76xwhyVSocr6a6'


def free_port():
    s = socket.socket()
    s.bind(('127.0.0.1', 0))
    p = s.getsockname()[1]
    s.close()
    return p


class Node:
    def __init__(self, daemon, work, name, extra=()):
        self.daemon, self.name = daemon, name
        self.dir = work / name
        self.dir.mkdir(exist_ok=True)
        self.rpc_port, self.p2p_port = free_port(), free_port()
        self.extra = list(extra)
        self.proc = None

    def start(self, extra=(), offline=False):
        # --offline nodes count as synchronized, which start_mining needs; connected nodes only do
        # after syncing with a peer, so mine_to() mines in an offline run and then restarts.
        self.cur_extra = tuple(extra)
        isolate = ['--offline'] if offline else ['--add-exclusive-node', '127.0.0.1:%d' % free_port()]
        args = [self.daemon, '--testnet', '--fixed-difficulty', '1', '--data-dir', str(self.dir), '--non-interactive',
                '--no-zmq', '--rpc-bind-ip', '127.0.0.1', '--rpc-bind-port', str(self.rpc_port),
                '--p2p-bind-ip', '127.0.0.1', '--p2p-bind-port', str(self.p2p_port), '--no-igd', '--allow-local-ip',
                '--disable-dns-checkpoints', '--check-updates', 'disabled', '--log-level', '1', '--max-connections-per-ip', '8',
                *isolate, *self.extra, *extra]
        self.log = open(self.dir / 'daemon.log', 'a')
        # Mine in RandomX light mode: no 2 GB dataset per node, and no dataset initialization racing
        # the first seed hash on a fresh chain (that crashes the miner in randomx_init_dataset).
        env = dict(os.environ, VEYLORAH_RANDOMX_UMASK='4')  # 4 = RANDOMX_FLAG_FULL_MEM
        self.proc = subprocess.Popen(args, stdout=self.log, stderr=subprocess.STDOUT, env=env)
        deadline = time.time() + 120
        while time.time() < deadline:
            try:
                self.info()
                return
            except OSError:
                if self.proc.poll() is not None:
                    raise RuntimeError('%s exited: see %s' % (self.name, self.dir / 'daemon.log'))
                time.sleep(1)
        raise RuntimeError('%s did not start' % self.name)

    def stop(self):
        if self.proc and self.proc.poll() is None:
            self.proc.send_signal(signal.SIGTERM)
            try:
                self.proc.wait(60)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait()
        self.proc = None

    def rpc(self, method, params=None):
        data = json.dumps({'jsonrpc': '2.0', 'id': '0', 'method': method, 'params': params or {}}).encode()
        req = urllib.request.Request('http://127.0.0.1:%d/json_rpc' % self.rpc_port, data=data, headers={'Content-Type': 'application/json'})
        with urllib.request.urlopen(req, timeout=120) as r:
            return json.loads(r.read().decode())

    def call(self, method, params=None):
        out = self.rpc(method, params)
        if 'error' in out:
            raise RuntimeError('%s %s: %s' % (self.name, method, out['error']))
        return out['result']

    # get_info leaves out the Cairnport fields while they are 0 or empty (KV_SERIALIZE_OPT).
    INFO_DEFAULTS = {'signed_checkpoint_keys': 0, 'signed_checkpoint_threshold': 0, 'signed_checkpoint_sequence': 0,
                     'signed_checkpoint_issued': 0, 'signed_checkpoint_height': 0, 'signed_checkpoint_hash': '',
                     'max_reorg_depth': 0, 'refused_reorg_time': 0, 'refused_reorg_height': 0, 'refused_reorg_depth': 0}

    def info(self):
        return {**self.INFO_DEFAULTS, **self.call('get_info')}

    def other(self, path, params=None):
        req = urllib.request.Request('http://127.0.0.1:%d/%s' % (self.rpc_port, path), data=json.dumps(params or {}).encode(),
                                     headers={'Content-Type': 'application/json'})
        with urllib.request.urlopen(req, timeout=120) as r:
            return json.loads(r.read().decode())

    def mine_to(self, height):
        """Mine until the chain has at least `height` blocks (start_mining; fixed difficulty 1)."""
        if self.info()['height'] >= height:
            return
        restore = None
        if not self.info().get('synchronized'):
            restore = self.cur_extra
            self.stop()
            self.start(offline=True)
        try:
            self._mine(height)
        finally:
            if restore is not None:
                self.stop()
                self.start(restore)

    def _mine(self, height):
        r = self.other('start_mining', {'miner_address': MINER, 'threads_count': 1, 'do_background_mining': False, 'ignore_battery': True})
        if r.get('status') != 'OK':
            raise RuntimeError('start_mining: %s' % r)
        try:
            wait('%s to reach %d' % (self.name, height), lambda: self.info()['height'] >= height, 600)
        finally:
            self.other('stop_mining')

    def hash_at(self, h):
        return self.call('get_block_header_by_height', {'height': h})['block_header']['hash']


def contest(weak, strong, weak_min):
    """Mine until strong's chain has more work than weak's but less than twice as much since
    genesis (both split at height 1). Mining overshoots by a few blocks, so heights are read back
    and topped up instead of assumed."""
    weak.mine_to(weak_min)
    for _ in range(20):
        w = weak.info()['height'] - 1
        s = strong.info()['height'] - 1
        if s <= w:
            strong.mine_to(w + 3)
        elif s >= 2 * w - 2:
            weak.mine_to(s // 2 + 4)
        else:
            return
    raise AssertionError('could not size the two chains (%d and %d blocks)' % (w, s))


def wait(what, fn, timeout=180):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if fn():
            return
        time.sleep(1)
    raise AssertionError('timed out waiting for ' + what)


def check(cond, msg):
    if not cond:
        raise AssertionError(msg)
    print('ok   ' + msg)


def main():
    daemon = os.path.abspath(sys.argv[1])
    work = Path(tempfile.mkdtemp(prefix='vey-cp-'))
    keys = []
    for i in range(4):
        k = work / ('k%d.pem' % i)
        subprocess.run(['openssl', 'genpkey', '-algorithm', 'ed25519', '-out', str(k)], check=True, capture_output=True)
        keys.append((k, vc.public_key_hex(k)))
    key_args = []
    for _, pub in keys[:3]:
        key_args += ['--signed-checkpoint-key', pub]
    key_args += ['--signed-checkpoint-threshold', '2']

    def signed(genesis, sequence, points, signers):
        body = vc.make_body('testnet', genesis, sequence, int(time.time()), points)
        return body + ''.join('signature %s %s\n' % (keys[i][1], vc.sign(body, keys[i][0])) for i in signers)

    nodes = []
    try:
        a = Node(daemon, work, 'a', ['--max-reorg-depth', '3', *key_args])
        b = Node(daemon, work, 'b')
        nodes += [a, b]
        a.start(); b.start()
        # b's chain has more work than a's but less than twice as much since the split.
        contest(a, b, 12)
        a_height = a.info()['height']
        genesis = a.hash_at(0)
        check(genesis == b.hash_at(0), 'both nodes share the testnet genesis')
        a_top = a.info()['top_block_hash']
        info = a.info()
        check(info['max_reorg_depth'] == 3 and info['signed_checkpoint_keys'] == 3 and info['signed_checkpoint_threshold'] == 2,
              'get_info reports the limit and the 2-of-3 key set')

        # 1. connect a to b: b's chain has more work (less than 2x) but would replace all of a's blocks.
        a.stop()
        a.start(['--add-exclusive-node', '127.0.0.1:%d' % b.p2p_port])
        wait('a to see b\'s chain', lambda: a.info()['refused_reorg_depth'] > 0)
        info = a.info()
        check(info['height'] == a_height and info['top_block_hash'] == a_top, 'node stays on its own chain (height %d)' % a_height)
        check(info['refused_reorg_depth'] == a_height - 1 and info['refused_reorg_height'] == 1 and info['refused_reorg_time'] > 0,
              'refused reorganization reported: depth %d from height 1' % (a_height - 1))
        log = (a.dir / 'daemon.log').read_text(errors='replace')
        check('REFUSED REORGANIZATION' in log, 'refusal logged')

        # 4. bad files.
        cp_points = [(8, b.hash_at(8))]
        r = a.rpc('set_signed_checkpoints', {'checkpoints': signed(genesis, 100, cp_points, [0])})
        check('error' in r and 'needed' in r['error']['message'], 'one signature refused: %s' % r.get('error', {}).get('message'))
        r = a.rpc('set_signed_checkpoints', {'checkpoints': signed(genesis, 100, cp_points, [0, 3])})
        check('error' in r, 'signature by a key outside the set does not count')
        r = a.rpc('set_signed_checkpoints', {'checkpoints': signed('22' * 32, 100, cp_points, [0, 1])})
        check('error' in r and 'genesis' in r['error']['message'], 'file for another genesis refused')

        # 2. a valid 2-of-3 checkpoint on b's chain: the next block of b's chain switches a.
        good = signed(genesis, 100, cp_points, [0, 2])
        r = a.call('set_signed_checkpoints', {'checkpoints': good})
        check(r['height'] == 8 and r['sequence'] == 100, 'valid 2-of-3 file accepted')
        check(a.info()['signed_checkpoint_height'] == 8 and a.info()['signed_checkpoint_hash'] == cp_points[0][1],
              'get_info shows the signed checkpoint')
        check((a.dir / 'testnet' / 'signed_checkpoints.txt').read_text() == good, 'accepted file saved in the data folder')
        check('error' not in a.rpc('set_signed_checkpoints', {'checkpoints': good}), 'same file again accepted')
        r = a.rpc('set_signed_checkpoints', {'checkpoints': signed(genesis, 99, [(9, b.hash_at(9))], [0, 1])})
        check('error' in r and 'older' in r['error']['message'], 'older sequence refused')
        b.mine_to(b.info()['height'] + 1)
        wait('a to follow the checkpointed chain', lambda: a.info()['top_block_hash'] == b.info()['top_block_hash'])
        check(a.hash_at(8) == cp_points[0][1], 'checkpoint overrides the reorg limit: a switched to b\'s chain')

        # 3. a node whose own chain conflicts with a new checkpoint rolls back and resyncs.
        c = Node(daemon, work, 'c', [*key_args])
        nodes.append(c)
        c.start()
        c.mine_to(10)
        check(c.hash_at(4) != b.hash_at(4), 'c has its own chain')
        r = c.call('set_signed_checkpoints', {'checkpoints': signed(genesis, 200, [(4, b.hash_at(4))], [1, 2])})
        wait('c to roll back', lambda: c.info()['height'] < 5)
        check(c.info()['height'] < 5, 'conflicting checkpoint rolled c back below height 4')
        c.stop()
        c.start(['--add-exclusive-node', '127.0.0.1:%d' % b.p2p_port])
        wait('c to sync to b', lambda: c.info()['top_block_hash'] == b.info()['top_block_hash'])
        check(c.hash_at(4) == b.hash_at(4), 'c follows the checkpointed chain after the rollback')
        c.stop()
        c.start(['--add-exclusive-node', '127.0.0.1:%d' % b.p2p_port])
        check(c.info()['signed_checkpoint_sequence'] == 200, 'accepted file loaded again after a restart')

        # 5. operator action: d refuses, then set_max_reorg_depth lets the reorganization through.
        d = Node(daemon, work, 'd', ['--max-reorg-depth', '2'])
        nodes.append(d)
        d.start()
        # d's own chain is close to b's in work, so only the operator can let it switch.
        contest(d, b, b.info()['height'] - 2)
        d_height = d.info()['height']
        d.stop()
        d.start(['--add-exclusive-node', '127.0.0.1:%d' % b.p2p_port])
        wait('d to refuse', lambda: d.info()['refused_reorg_depth'] > 0)
        check(d.info()['refused_reorg_depth'] == d_height - 1, 'd refuses a %d-block-deep reorganization with limit 2' % (d_height - 1))
        d.call('set_max_reorg_depth', {'max_reorg_depth': 100})
        b.mine_to(b.info()['height'] + 1)
        wait('d to switch', lambda: d.info()['top_block_hash'] == b.info()['top_block_hash'])
        check(d.info()['max_reorg_depth'] == 100, 'after raising the limit d follows the chain with more work')

        # 7. review M-2: e was fed a much weaker chain (2 or 3 blocks against b's 10+ since the split);
        # it follows b's chain on its own despite the limit, and says so in its log.
        e = Node(daemon, work, 'e', ['--max-reorg-depth', '1'])
        nodes.append(e)
        e.start()
        e.mine_to(3)
        e.stop()
        e.start(['--add-exclusive-node', '127.0.0.1:%d' % b.p2p_port])
        wait('e to switch', lambda: e.info()['top_block_hash'] == b.info()['top_block_hash'])
        log = (e.dir / 'daemon.log').read_text(errors='replace')
        check('DEEP REORGANIZATION ACCEPTED' in log, 'a chain with twice the work since the split is followed despite the limit')

        # 6. mainnet refuses command-line checkpoint keys.
        m = subprocess.run([daemon, '--data-dir', str(work / 'mainnet'), '--offline', '--non-interactive', '--no-zmq',
                            '--rpc-bind-port', str(free_port()), '--p2p-bind-port', str(free_port()),
                            '--signed-checkpoint-key', keys[0][1]], capture_output=True, text=True, timeout=300)
        check(m.returncode != 0 and 'test networks only' in (m.stdout + m.stderr), 'mainnet refuses --signed-checkpoint-key')
        print('ALL PASSED')
    finally:
        for n in nodes:
            n.stop()
        if os.environ.get('KEEP') != '1':
            shutil.rmtree(work, ignore_errors=True)
        else:
            print('kept', work)


if __name__ == '__main__':
    main()
