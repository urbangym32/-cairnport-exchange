#!/usr/bin/env python3
"""Gap G-HOST: a VEY node whose RPC listens on loopback behind a Tor onion service.

Veylorah abf6a47 (in the 56207ef base) refuses (403) a request to a loopback-bound RPC server whose
Host header names anything other than localhost or a loopback address, unless that host is in
--rpc-access-control-origins. Tor hands an onion client's request to 127.0.0.1 unchanged, so the Host
header is "<onion>.onion[:port]": wallet-rpc (epee http_client) sends the bare host, the exchange
app's monero-java client and Portwallet's Rust clients send host:port. Without the option an
operator's onion node refuses every wallet.

Runs one private, offline testnet veylorahd on 127.0.0.1 (nothing else is contacted), with the
restricted RPC port that docs/TOR.md publishes as the onion, and checks:
  1. without the option: Host <onion>.onion:18089 and <onion>.onion are refused (403), localhost and
     127.0.0.1 are accepted, and a request without a Host header is accepted;
  2. with --rpc-access-control-origins http://<onion>.onion:18089: both onion forms are accepted
     (the port is not compared), another onion is still refused, localhost still accepted.

  python3 -I tests/vey-node/rpc_onion_host.py /path/to/veylorahd
"""
import http.client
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

ONION = 'vww6ybal4bd7szmgncyruucpgfkqahzddi37ktceo3ah7ngmcopnpyyd.onion'  # well-formed v3 name, used only as a header
OTHER = 'zqktlwiuavvvqqt4ybvgvi7tyo4hjl5xgfuvpdf6otjiycgwqbym2qad.onion'


def free_port():
    s = socket.socket()
    s.bind(('127.0.0.1', 0))
    p = s.getsockname()[1]
    s.close()
    return p


def request(port, host):
    """POST json_rpc get_info with the given Host header (None: no Host header). Returns the HTTP status."""
    c = http.client.HTTPConnection('127.0.0.1', port, timeout=30)
    body = json.dumps({'jsonrpc': '2.0', 'id': '0', 'method': 'get_info'}).encode()
    c.putrequest('POST', '/json_rpc', skip_host=True, skip_accept_encoding=True)
    if host is not None:
        c.putheader('Host', host)
    c.putheader('Content-Type', 'application/json')
    c.putheader('Content-Length', str(len(body)))
    c.endheaders()
    c.send(body)
    r = c.getresponse()
    r.read()
    c.close()
    return r.status


def start(daemon, work, rpc, restricted, extra):
    args = [daemon, '--testnet', '--offline', '--fixed-difficulty', '1', '--data-dir', str(work), '--non-interactive',
            '--no-zmq', '--rpc-bind-ip', '127.0.0.1', '--rpc-bind-port', str(rpc),
            '--rpc-restricted-bind-ip', '127.0.0.1', '--rpc-restricted-bind-port', str(restricted),
            '--p2p-bind-ip', '127.0.0.1', '--p2p-bind-port', str(free_port()), '--no-igd',
            '--disable-dns-checkpoints', '--check-updates', 'disabled', '--log-level', '0', *extra]
    log = open(work / 'daemon.log', 'a')
    p = subprocess.Popen(args, stdout=log, stderr=subprocess.STDOUT)
    deadline = time.time() + 120
    while time.time() < deadline:
        try:
            if request(restricted, '127.0.0.1:%d' % restricted) == 200:
                return p
        except OSError:
            pass
        if p.poll() is not None:
            raise RuntimeError('veylorahd exited: see %s' % (work / 'daemon.log'))
        time.sleep(1)
    raise RuntimeError('veylorahd did not start')


def stop(p):
    p.send_signal(signal.SIGTERM)
    try:
        p.wait(60)
    except subprocess.TimeoutExpired:
        p.kill()
        p.wait()


def main():
    daemon = sys.argv[1]
    work = Path(tempfile.mkdtemp(prefix='vey-host-'))
    passed = failed = 0

    def check(label, got, want):
        nonlocal passed, failed
        ok = got == want
        passed += ok
        failed += not ok
        print('%s %s: HTTP %s (want %s)' % ('ok  ' if ok else 'FAIL', label, got, want))

    try:
        for with_origin in (False, True):
            rpc, restricted = free_port(), free_port()
            extra = ['--rpc-access-control-origins', 'http://%s:18089' % ONION] if with_origin else []
            p = start(daemon, work, rpc, restricted, extra)
            try:
                tag = 'with --rpc-access-control-origins' if with_origin else 'without the option'
                for port, which in ((restricted, 'restricted'), (rpc, 'full')):
                    want_onion = 200 if with_origin else 403
                    check('%s, %s RPC, Host %s:18089' % (tag, which, ONION[:12] + '...'), request(port, ONION + ':18089'), want_onion)
                    check('%s, %s RPC, Host %s' % (tag, which, ONION[:12] + '...'), request(port, ONION), want_onion)
                    check('%s, %s RPC, Host of another onion' % (tag, which), request(port, OTHER + ':18089'), 403)
                    check('%s, %s RPC, Host localhost' % (tag, which), request(port, 'localhost:%d' % port), 200)
                    check('%s, %s RPC, Host 127.0.0.1' % (tag, which), request(port, '127.0.0.1:%d' % port), 200)
                    check('%s, %s RPC, no Host header' % (tag, which), request(port, None), 200)
            finally:
                stop(p)
    finally:
        print('%d passed, %d failed' % (passed, failed))
        if failed:
            print('kept %s' % work)
        else:
            shutil.rmtree(work, ignore_errors=True)
    return 0 if failed == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
