#!/usr/bin/env python3
"""Are Cairnport's pinned Tor versions current? (second sweep TOR-3)

Cairnport ships three copies of Tor, each updated only by a repin and a release or a rebuild:
  - Haveno (traders, seed nodes, arbitrators): Tor Browser bundles in scripts/build-tor-binary.sh
    (TOR_DECLARED_VERSION is the tor inside them);
  - Portwallet: TOR_VERSION / TOR_MIN_VERSION in .github/workflows/portwallet-installers.yml;
  - the Electrum servers' Tor container: TOR_MIN_VERSION in deploy/electrum/Dockerfile.tor.

This compares them with what the Tor Project publishes now: the latest stable Tor Browser
(update service), the latest stable tor release (dist.torproject.org), and the tor versions the
directory authorities currently recommend to clients (client-versions in the newest consensus
from CollecTor). Any pin behind is an error (exit 1), so the scheduled workflow fails and opens
an issue. The Linux i686 Haveno bundle stays on the 15.0 legacy line (Tor Browser 16 dropped
i686) and only gives a warning.

  check-tor-versions.py               fetch and compare (network)
  check-tor-versions.py --pins-only   print the pins (offline)
"""
import argparse
import json
import re
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TB_DOWNLOADS = 'https://aus1.torproject.org/torbrowser/update_3/release/downloads.json'
DIST = 'https://dist.torproject.org/'
COLLECTOR = 'https://collector.torproject.org/recent/relay-descriptors/consensuses/'


def vkey(v):
    return tuple(int(x) for x in re.findall(r'\d+', v))


def read_pins(root):
    wf = (root / '.github/workflows/portwallet-installers.yml').read_text()
    tb = (root / 'scripts/build-tor-binary.sh').read_text()
    df = (root / 'deploy/electrum/Dockerfile.tor').read_text()
    pins = {}
    m = re.search(r'TOR_MIN_VERSION:\s*"([\d.]+)"', wf)
    pins['portwallet TOR_MIN_VERSION'] = m.group(1) if m else None
    m = re.search(r"TOR_VERSION:\s*\$\{\{[^}]*\|\|\s*'([\d.]+)'", wf)
    pins['portwallet TOR_VERSION default'] = m.group(1) if m else None
    tb_versions = re.findall(r'^tor-binary-([\w-]+)\|([\d.]+)\|', tb, re.M)
    legacy = {}
    for name, version in tb_versions:
        if name == 'linux32':
            legacy['haveno ' + name] = version
        else:
            pins['haveno ' + name] = version
    m = re.search(r'^TOR_DECLARED_VERSION=([\d.]+)', tb, re.M)
    tor = {'haveno tor (in the bundles)': m.group(1) if m else None}
    m = re.search(r'^ARG TOR_MIN_VERSION=([\d.]+)', df, re.M)
    tor['electrum TOR_MIN_VERSION'] = m.group(1) if m else None
    return pins, legacy, tor


def latest_tor_browser(text):
    return json.loads(text)['version']


def latest_stable_tor(listing):
    versions = set(re.findall(r'tor-(\d+\.\d+\.\d+\.\d+)\.tar\.gz', listing))
    if not versions:
        raise ValueError('no tor release found in the dist listing')
    return max(versions, key=vkey)


def newest_consensus_name(listing):
    names = re.findall(r'(\d{4}-\d{2}-\d{2}-\d{2}-\d{2}-\d{2}-consensus)', listing)
    if not names:
        raise ValueError('no consensus in the CollecTor listing')
    return max(names)


def recommended_client_versions(consensus):
    m = re.search(r'^client-versions (.*)$', consensus, re.M)
    if not m:
        raise ValueError('no client-versions line in the consensus')
    return [v for v in m.group(1).strip().split(',') if v]


def compare(pins, legacy, tor, tb_latest, tor_latest, recommended):
    errors, warnings = [], []
    for name, version in sorted(pins.items()):
        if version is None:
            errors.append('%s: pin not found' % name)
        elif vkey(version) < vkey(tb_latest):
            errors.append('%s is Tor Browser %s, the latest stable is %s' % (name, version, tb_latest))
    for name, version in sorted(legacy.items()):
        warnings.append('%s stays on Tor Browser %s (legacy i686 line; Tor Browser 16 dropped i686)' % (name, version))
    newest_same_series = {}
    for v in recommended + [tor_latest]:
        series = vkey(v)[:3]
        if series not in newest_same_series or vkey(v) > vkey(newest_same_series[series]):
            newest_same_series[series] = v
    for name, version in sorted(tor.items()):
        if version is None:
            errors.append('%s: pin not found' % name)
            continue
        if version not in recommended and vkey(version) < max(vkey(v) for v in recommended):
            errors.append('%s is tor %s, which the directory authorities no longer recommend (recommended: %s)'
                          % (name, version, ', '.join(recommended)))
        newest = newest_same_series.get(vkey(version)[:3])
        if newest and vkey(version) < vkey(newest):
            errors.append('%s is tor %s; %s is out in the same series' % (name, version, newest))
    return errors, warnings


def fetch(url):
    with urllib.request.urlopen(url, timeout=60) as r:
        return r.read().decode(errors='replace')


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--root', type=Path, default=ROOT)
    p.add_argument('--pins-only', action='store_true')
    p.add_argument('--report', type=Path, help='also write a Markdown report here')
    a = p.parse_args()
    pins, legacy, tor = read_pins(a.root)
    if a.pins_only:
        for k, v in list(pins.items()) + list(legacy.items()) + list(tor.items()):
            print('%-40s %s' % (k, v))
        return 0
    try:
        tb_latest = latest_tor_browser(fetch(TB_DOWNLOADS))
        tor_latest = latest_stable_tor(fetch(DIST))
        recommended = recommended_client_versions(fetch(COLLECTOR + newest_consensus_name(fetch(COLLECTOR))))
    except (OSError, ValueError, KeyError) as e:
        print('::error::could not fetch the current Tor versions: %s' % e)
        return 2
    errors, warnings = compare(pins, legacy, tor, tb_latest, tor_latest, recommended)
    lines = ['Latest Tor Browser: %s; latest tor: %s; recommended client versions: %s' % (tb_latest, tor_latest, ', '.join(recommended))]
    lines += ['ERROR: ' + e for e in errors] + ['warning: ' + w for w in warnings]
    print('\n'.join(lines))
    for e in errors:
        print('::error::' + e)
    for w in warnings:
        print('::warning::' + w)
    if a.report:
        a.report.write_text('Tor pins checked by scripts/check-tor-versions.py (second sweep TOR-3).\n\n'
                            + '\n'.join('- ' + l for l in lines) + '\n\nRepin and release within 7 days of a Tor '
                            'security release (docs/TOR.md, "Tor updates").\n')
    return 1 if errors else 0


if __name__ == '__main__':
    sys.exit(main())
