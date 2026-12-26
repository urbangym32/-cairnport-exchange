#!/usr/bin/env python3
"""Portwallet release readiness: what is filled, what is missing, what runs out soon.

Reads the five release-input files with the same rules as scripts/release-inputs.py (and the
installer workflow), checks the trust-anchor manifest signature, and prints one line per item:

  OK        ready for a release
  OPTIONAL  may stay empty (Cairnport's own Electrum servers)
  SOON      ready now, but runs out within --warn-days (the Bitcoin checkpoint's twelve weeks)
  MISSING   a release tag build would fail; the line says what to do

Exit code 0 when a release tag build would pass these checks, 1 otherwise. Offline: nothing is
fetched (use "scripts/release-inputs.py crosscheck" for the explorers).

  scripts/portwallet-release-check.py
  scripts/portwallet-release-check.py --compare RELEASE-INPUTS.txt
        also compare with the RELEASE-INPUTS.txt of a published release (is what is in the
        repository now what that release baked in?)
"""
import argparse
import datetime
import importlib.util
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUNBOOK = 'docs/wallet/RELEASE-RUNBOOK.md'


def load_release_inputs():
    spec = importlib.util.spec_from_file_location('release_inputs', ROOT / 'scripts' / 'release-inputs.py')
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def day(ts):
    return datetime.datetime.fromtimestamp(ts, datetime.timezone.utc).strftime('%Y-%m-%d')


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--root', type=Path, default=ROOT)
    p.add_argument('--warn-days', type=int, default=21)
    p.add_argument('--compare', type=Path, help='RELEASE-INPUTS.txt of a published release')
    a = p.parse_args()
    ri = load_release_inputs()
    root = a.root.resolve()
    now = int(time.time())
    rows = []
    ok = True

    def row(status, item, text):
        nonlocal ok
        if status == 'MISSING':
            ok = False
        rows.append((status, item, text))

    # Bitcoin checkpoint
    try:
        points = ri.read_checkpoints(root, release=False)
        if not points:
            row('MISSING', 'btc-checkpoints.txt',
                'no checkpoint. Run: scripts/release-inputs.py fetch <height about 1000 below the tip> '
                '(runbook step B), check it on your own node, put the line in the file')
        else:
            h, hx, hdr = points[-1]
            t = ri.header_fields(bytes.fromhex(hdr))['time']
            limit = t + ri.MAX_AGE_SECONDS
            try:
                ri.check_checkpoint(h, hx, hdr, now=now, release=True)
                left = (limit - now) // 86400
                status = 'SOON' if left < a.warn_days else 'OK'
                row(status, 'btc-checkpoints.txt',
                    'height %d, block time %s; good for a release until %s (%d days)' % (h, day(t), day(limit), left))
            except ValueError as e:
                row('MISSING', 'btc-checkpoints.txt', 'height %d: %s (runbook step B)' % (h, e))
    except ValueError as e:
        row('MISSING', 'btc-checkpoints.txt', str(e))

    # Cairnport's own Electrum servers (optional since 24 Dec 2026)
    try:
        servers = ri.read_electrum(root)
        if not servers:
            row('OPTIONAL', 'electrum-mainnet.txt',
                'none of Cairnport\'s own; the app uses the independent public servers only (runbook step D)')
        else:
            tls = sum(1 for s in servers if s.startswith('ssl://'))
            onion = len(servers) - tls
            text = '%d server(s): %d onion, %d ssl' % (len(servers), onion, tls)
            if len(servers) < 2 or tls == 0:
                text += '; plan is at least two, one of them ssl:// (runbook step D)'
            row('OK', 'electrum-mainnet.txt', text)
    except ValueError as e:
        row('MISSING', 'electrum-mainnet.txt', str(e))

    # Release notice
    try:
        key, url = ri.read_notice(root)
        if key and url:
            row('OK', 'release-notice.txt', 'key set, url %s; publish notice and .sig there, renew every 30 days '
                '(runbook step A)' % url)
        else:
            row('MISSING', 'release-notice.txt', 'needs "key" and "url" lines: scripts/release-notice.sh keygen on '
                'the offline machine (runbook step A)')
    except ValueError as e:
        row('MISSING', 'release-notice.txt', str(e))

    # Verified sellers
    try:
        sellers = ri.read_sellers(root)
        if sellers:
            row('OK', 'verified-sellers.txt', '%d seller(s); each also needs --verified-seller on the rendezvous '
                'node' % len(sellers))
        else:
            row('MISSING', 'verified-sellers.txt', 'no seller: install the seller kit (runbook step C), '
                'copy the peer id it prints')
    except ValueError as e:
        row('MISSING', 'verified-sellers.txt', str(e))

    # Rendezvous points
    try:
        rdv = ri.read_rendezvous(root)
        if rdv:
            row('OK', 'rendezvous.txt', '%d rendezvous point(s)' % len(rdv))
        else:
            row('MISSING', 'rendezvous.txt', 'none: the seller kit prints the line (runbook step C)')
    except ValueError as e:
        row('MISSING', 'rendezvous.txt', str(e))

    # Trust-anchor manifest, signed by a key in security/allowed_signers
    r = subprocess.run([sys.executable, '-I', str(root / 'scripts' / 'check-trust-anchors.py'), '--root', str(root),
                        '--require-signature'], capture_output=True, text=True)
    out = (r.stdout + r.stderr).strip().splitlines()
    if r.returncode == 0:
        row('OK', 'trust-anchors.manifest', out[-1] if out else 'matches and is signed')
    else:
        row('MISSING', 'trust-anchors.manifest', (out[-1] if out else 'check failed') +
            ' (run scripts/check-trust-anchors.py --update and sign it, runbook step E)')

    if a.compare:
        with tempfile.TemporaryDirectory() as d:
            mine = Path(d) / 'RELEASE-INPUTS.txt'
            r = subprocess.run([sys.executable, '-I', str(root / 'scripts' / 'release-inputs.py'), '--root', str(root),
                                'manifest', str(mine)], capture_output=True, text=True)
            if r.returncode != 0:
                row('MISSING', 'compare', (r.stdout + r.stderr).strip())
            elif mine.read_text() == a.compare.read_text():
                row('OK', 'compare', 'the files equal what %s lists' % a.compare)
            else:
                row('SOON', 'compare', 'the files differ from %s: the next release will bake in new inputs' % a.compare)

    width = max(len(i) for _, i, _ in rows)
    for status, item, text in rows:
        print('%-8s  %-*s  %s' % (status, width, item, text))
    print()
    print('release tag build: %s (see %s)' % ('would pass these checks' if ok else 'would FAIL', RUNBOOK))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
