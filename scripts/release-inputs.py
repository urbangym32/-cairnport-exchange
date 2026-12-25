#!/usr/bin/env python3
"""Portwallet release trust inputs from reviewed files (second sweep EP-5).

The Bitcoin checkpoint and Cairnport's Electrum server list used to come from mutable GitHub
repository variables, checked only for format. They now live in the repository, so every change
goes through review, signed commits and the signed release tag:

  swap/portwallet/release-inputs/btc-checkpoints.txt   <height> <block hash> <80-byte header hex>
  swap/portwallet/release-inputs/electrum-mainnet.txt  one server URL per line
  swap/portwallet/release-inputs/release-notice.txt    "key <ed25519 public key hex>" and
                                                       "url <https or onion URL>" (review L-3)
  swap/portwallet/release-inputs/verified-sellers.txt  one seller peer id per line (review L-3)
  swap/portwallet/release-inputs/rendezvous.txt        one rendezvous point per line,
                                                       /onion3/<onion>:<port>/p2p/<peer id>

Commands:
  check [--release]                validate the files offline (full header: hash, proof of work
                                   against the target in its own bits, the minimum-work floor,
                                   the time); --release also needs a checkpoint, the notice, a
                                   verified seller and a rendezvous point
  env --github-env FILE [--release] [--var-btc V] [--var-electrum V] [--var-notice-key V]
      [--var-notice-url V] [--var-sellers V]
                                   check, then export CAIRNPORT_BTC_CHECKPOINTS,
                                   VITE_CAIRNPORT_ELECTRUM_MAINNET, CAIRNPORT_RELEASE_NOTICE_KEY,
                                   CAIRNPORT_RELEASE_NOTICE_URL, CAIRNPORT_VERIFIED_SELLERS and
                                   VITE_CAIRNPORT_RENDEZVOUS_POINTS;
                                   fails if a repository variable is set and differs from the
                                   file; --release needs all of them
  manifest OUT                     write RELEASE-INPUTS.txt (goes into the signed SHA256SUMS)
  crosscheck [--source URL ...]    fetch each checkpoint's hash and header from 2+ independent
                                   block explorers (Esplora API) and fail on any difference
  fetch HEIGHT [--source URL ...]  print a checkpoint line for HEIGHT, the same at every source
"""
import argparse
import hashlib
import json
import re
import struct
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHECKPOINTS = Path('swap/portwallet/release-inputs/btc-checkpoints.txt')
ELECTRUM = Path('swap/portwallet/release-inputs/electrum-mainnet.txt')
NOTICE = Path('swap/portwallet/release-inputs/release-notice.txt')
SELLERS = Path('swap/portwallet/release-inputs/verified-sellers.txt')
RENDEZVOUS = Path('swap/portwallet/release-inputs/rendezvous.txt')
RENDEZVOUS_ADDR = re.compile(r'/onion3/[a-z2-7]{56}:([1-9][0-9]{0,4})/p2p/(12D3KooW[1-9A-HJ-NP-Za-km-z]{44})')
PEER_ID = re.compile(r'(?:12D3Koo|Qm)[1-9A-HJ-NP-Za-km-z]{39,52}')
NOTICE_URL = re.compile(r'https://[A-Za-z0-9.-]+(?::[0-9]{1,5})?/[A-Za-z0-9._~/%-]*|http://[a-z2-7]{56}\.onion(?::[0-9]{1,5})?/[A-Za-z0-9._~/%-]*')

# Same floor as the wallet's MAINNET_MIN_WORK_TARGET_BITS (bitcoin-wallet/src/header_chain.rs):
# difficulty 2^45. A header that meets it costs at least about a quarter of a real block today,
# where the old "starts with 00000000" check cost about 2^32 hashes.
MIN_WORK_TARGET_BITS = 0x1707FFF8
MIN_HEIGHT = 900_000
# A release checkpoint must be recent (about twelve weeks), and at least 100 blocks deep by time.
MAX_AGE_SECONDS = 12 * 7 * 24 * 3600
MIN_DEPTH_SECONDS = 100 * 600
DEFAULT_SOURCES = ['https://mempool.space/api', 'https://blockstream.info/api']

ONION = r'[a-z2-7]{56}\.onion'
HOST = r'(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}'
SERVER = re.compile(r'(?:(?:tcp)://' + ONION + r'|ssl://(?:' + ONION + r'|' + HOST + r')):([1-9][0-9]{0,4})')


def target_from_bits(bits):
    exponent = bits >> 24
    mantissa = bits & 0x007FFFFF
    if bits & 0x00800000:
        raise ValueError('negative target')
    if exponent <= 3:
        return mantissa >> (8 * (3 - exponent))
    return mantissa << (8 * (exponent - 3))


def header_fields(header):
    version, prev, merkle, ts, bits, nonce = struct.unpack('<I32s32sIII', header)
    return {'time': ts, 'bits': bits}


def block_hash(header):
    return hashlib.sha256(hashlib.sha256(header).digest()).digest()[::-1].hex()


def check_checkpoint(height, hash_hex, header_hex, min_bits=MIN_WORK_TARGET_BITS, now=None, release=False):
    if not re.fullmatch(r'[0-9a-f]{64}', hash_hex):
        raise ValueError('hash must be 64 lowercase hex digits')
    if not re.fullmatch(r'[0-9a-f]{160}', header_hex):
        raise ValueError('header must be 160 lowercase hex digits (80 bytes)')
    header = bytes.fromhex(header_hex)
    if block_hash(header) != hash_hex:
        raise ValueError('the header does not hash to the given block hash')
    fields = header_fields(header)
    target = target_from_bits(fields['bits'])
    if target == 0 or int(hash_hex, 16) > target:
        raise ValueError('the block hash does not meet the target in its own bits')
    if target > target_from_bits(min_bits):
        raise ValueError('the header difficulty is below the mainnet floor (bits %08x, floor %08x)' % (fields['bits'], min_bits))
    if height <= MIN_HEIGHT:
        raise ValueError('height must be above %d' % MIN_HEIGHT)
    now = int(time.time()) if now is None else now
    if fields['time'] > now + 7200:
        raise ValueError('the header time is in the future')
    if release:
        if fields['time'] < now - MAX_AGE_SECONDS:
            raise ValueError('the checkpoint is older than twelve weeks; take a new one before the release')
        if fields['time'] > now - MIN_DEPTH_SECONDS:
            raise ValueError('the checkpoint is too recent (take one about 100 or more blocks below the tip)')
    return fields


def content_lines(path):
    out = []
    if not path.exists():
        return out
    for n, raw in enumerate(path.read_text().splitlines(), 1):
        line = raw.strip()
        if line and not line.startswith('#'):
            out.append((n, line))
    return out


def read_checkpoints(root, release=False, now=None, min_bits=MIN_WORK_TARGET_BITS):
    points = []
    for n, line in content_lines(root / CHECKPOINTS):
        parts = line.split()
        if len(parts) != 3 or not parts[0].isdigit():
            raise ValueError('%s:%d: expected "<height> <hash> <header>"' % (CHECKPOINTS, n))
        height = int(parts[0])
        try:
            check_checkpoint(height, parts[1], parts[2], min_bits=min_bits, now=now, release=False)
        except ValueError as e:
            raise ValueError('%s:%d: %s' % (CHECKPOINTS, n, e))
        if points and height <= points[-1][0]:
            raise ValueError('%s:%d: heights must increase' % (CHECKPOINTS, n))
        points.append((height, parts[1], parts[2]))
    if release:
        if not points:
            raise ValueError('%s holds no checkpoint (a release needs one)' % CHECKPOINTS)
        h, hx, hdr = points[-1]
        check_checkpoint(h, hx, hdr, min_bits=min_bits, now=now, release=True)
    return points


def read_electrum(root, release=False):
    servers = []
    for n, line in content_lines(root / ELECTRUM):
        m = SERVER.fullmatch(line)
        if not m or int(m.group(1)) > 65535:
            raise ValueError('%s:%d: expected tcp://<v3 onion>:port or ssl://<host or onion>:port' % (ELECTRUM, n))
        if line in servers:
            raise ValueError('%s:%d: duplicate server' % (ELECTRUM, n))
        servers.append(line)
    # No minimum (Dave, 24 Dec 2026): the app always adds the independent public TLS servers
    # (INDEPENDENT_ELECTRUM_MAINNET), so a release may ship with none of Cairnport's own; the
    # Bitcoin checkpoint, which a release must have, keeps a lying server from faking the chain.
    return servers


def read_notice(root, release=False):
    """Review L-3: the release notice key and address (empty strings when not set)."""
    values = {}
    for n, line in content_lines(root / NOTICE):
        parts = line.split()
        if len(parts) != 2 or parts[0] not in ('key', 'url') or parts[0] in values:
            raise ValueError('%s:%d: expected "key <64 hex>" or "url <URL>", once each' % (NOTICE, n))
        values[parts[0]] = parts[1]
    key, url = values.get('key', ''), values.get('url', '')
    if key and not re.fullmatch(r'[0-9a-f]{64}', key):
        raise ValueError('%s: the key must be 64 lowercase hex characters (ed25519 public key)' % NOTICE)
    if url and not NOTICE_URL.fullmatch(url):
        raise ValueError('%s: the url must be https:// (or http:// to an onion) with a path' % NOTICE)
    if release and not (key and url):
        raise ValueError('%s needs the release notice key and url for a release' % NOTICE)
    return key, url


def read_sellers(root, release=False):
    """Review L-3: verified sellers' peer ids (the operator's signed seller list)."""
    sellers = []
    for n, line in content_lines(root / SELLERS):
        if not PEER_ID.fullmatch(line):
            raise ValueError('%s:%d: expected a libp2p peer id' % (SELLERS, n))
        if line in sellers:
            raise ValueError('%s:%d: duplicate seller' % (SELLERS, n))
        sellers.append(line)
    if release and not sellers:
        raise ValueError('%s names no verified seller (a release needs at least one)' % SELLERS)
    return sellers


def read_rendezvous(root, release=False):
    """Cairnport's rendezvous points, baked into the app so it finds the sellers (onion only)."""
    points = []
    for n, line in content_lines(root / RENDEZVOUS):
        m = RENDEZVOUS_ADDR.fullmatch(line)
        if not m or int(m.group(1)) > 65535:
            raise ValueError('%s:%d: expected /onion3/<v3 onion>:<port>/p2p/<peer id>' % (RENDEZVOUS, n))
        if line in points:
            raise ValueError('%s:%d: duplicate rendezvous point' % (RENDEZVOUS, n))
        points.append(line)
    if release and not points:
        raise ValueError('%s names no rendezvous point (a release needs at least one)' % RENDEZVOUS)
    return points


def compare_exact(name, variable, from_file):
    """Like compare_variable, but case-sensitive (peer ids)."""
    norm = lambda v: ','.join(x.strip() for x in (v or '').split(',') if x.strip())
    if variable and norm(variable) != norm(from_file):
        raise ValueError('repository variable %s differs from the reviewed file. The file is the source: '
                         'delete the variable, or change the file in a reviewed, signed commit' % name)


def env_values(points, servers):
    return ','.join('%d:%s' % (h, x) for h, x, _ in points), ','.join(servers)


def normalized(value):
    return ','.join(x.strip().lower() for x in (value or '').split(',') if x.strip())


def compare_variable(name, variable, from_file):
    if variable and normalized(variable) != normalized(from_file):
        raise ValueError('repository variable %s differs from the reviewed file. The file is the source: '
                         'delete the variable, or change the file in a reviewed, signed commit' % name)


def fetch(url):
    with urllib.request.urlopen(url, timeout=30) as r:
        return r.read().decode().strip()


def from_sources(height, sources):
    seen = {}
    for src in sources:
        block = fetch('%s/block-height/%d' % (src, height))
        header = fetch('%s/block/%s/header' % (src, block))
        seen[src] = (block.lower(), header.lower())
    if len(set(seen.values())) != 1:
        raise ValueError('sources disagree at height %d: %s' % (height, json.dumps(seen)))
    return next(iter(seen.values()))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--root', type=Path, default=ROOT)
    sub = p.add_subparsers(dest='cmd', required=True)
    c = sub.add_parser('check'); c.add_argument('--release', action='store_true')
    e = sub.add_parser('env'); e.add_argument('--release', action='store_true'); e.add_argument('--github-env', required=True)
    e.add_argument('--var-btc', default=''); e.add_argument('--var-electrum', default='')
    e.add_argument('--var-notice-key', default=''); e.add_argument('--var-notice-url', default='')
    e.add_argument('--var-sellers', default='')
    m = sub.add_parser('manifest'); m.add_argument('out', type=Path)
    x = sub.add_parser('crosscheck'); x.add_argument('--source', action='append')
    f = sub.add_parser('fetch'); f.add_argument('height', type=int); f.add_argument('--source', action='append')
    a = p.parse_args()
    root = a.root.resolve()
    try:
        if a.cmd == 'check':
            points = read_checkpoints(root, a.release)
            servers = read_electrum(root, a.release)
            key, url = read_notice(root, a.release)
            sellers = read_sellers(root, a.release)
            rdv = read_rendezvous(root, a.release)
            print('release inputs OK: %d checkpoint(s), %d Electrum server(s), release notice %s, %d verified seller(s), '
                  '%d rendezvous point(s)' % (len(points), len(servers), 'set' if key else 'not set', len(sellers), len(rdv)))
        elif a.cmd == 'env':
            points = read_checkpoints(root, a.release)
            servers = read_electrum(root, a.release)
            btc, electrum = env_values(points, servers)
            compare_variable('CAIRNPORT_BTC_CHECKPOINTS', a.var_btc, btc)
            compare_variable('CAIRNPORT_ELECTRUM_MAINNET', a.var_electrum, electrum)
            key, url = read_notice(root, a.release)
            sellers = ','.join(read_sellers(root, a.release))
            compare_variable('CAIRNPORT_RELEASE_NOTICE_KEY', a.var_notice_key, key)
            compare_exact('CAIRNPORT_RELEASE_NOTICE_URL', a.var_notice_url, url)
            compare_exact('CAIRNPORT_VERIFIED_SELLERS', a.var_sellers, sellers)
            rdv = ','.join(read_rendezvous(root, a.release))
            text = ('CAIRNPORT_BTC_CHECKPOINTS=%s\nVITE_CAIRNPORT_ELECTRUM_MAINNET=%s\nCAIRNPORT_RELEASE_NOTICE_KEY=%s\n'
                    'CAIRNPORT_RELEASE_NOTICE_URL=%s\nCAIRNPORT_VERIFIED_SELLERS=%s\nVITE_CAIRNPORT_RENDEZVOUS_POINTS=%s\n'
                    % (btc, electrum, key, url, sellers, rdv))
            with open(a.github_env, 'a') as out:
                out.write(text)
            print(text, end='')
        elif a.cmd == 'manifest':
            points = read_checkpoints(root)
            servers = read_electrum(root)
            lines = ['# Trust inputs baked into this Portwallet release (from the tagged source).']
            lines += ['btc-checkpoint %d %s %s' % pt for pt in points]
            lines += ['electrum-server %s' % s for s in servers]
            key, url = read_notice(root)
            if key:
                lines += ['release-notice-key %s' % key, 'release-notice-url %s' % url]
            lines += ['verified-seller %s' % s for s in read_sellers(root)]
            lines += ['rendezvous-point %s' % r for r in read_rendezvous(root)]
            for rel in (CHECKPOINTS, ELECTRUM, NOTICE, SELLERS, RENDEZVOUS):
                if not (root / rel).exists():
                    continue
                lines.append('file-sha256 %s %s' % (hashlib.sha256((root / rel).read_bytes()).hexdigest(), rel))
            a.out.write_text('\n'.join(lines) + '\n')
            print(a.out.read_text(), end='')
        elif a.cmd == 'crosscheck':
            sources = a.source or DEFAULT_SOURCES
            if len(set(sources)) < 2:
                raise ValueError('at least 2 independent sources needed')
            for h, hx, hdr in read_checkpoints(root):
                block, header = from_sources(h, sources)
                if (block, header) != (hx, hdr):
                    raise ValueError('checkpoint %d differs from the explorers (%s)' % (h, block))
                print('checkpoint %d %s confirmed by %s' % (h, hx, ', '.join(sources)))
        elif a.cmd == 'fetch':
            sources = a.source or DEFAULT_SOURCES
            if len(set(sources)) < 2:
                raise ValueError('at least 2 independent sources needed')
            block, header = from_sources(a.height, sources)
            check_checkpoint(a.height, block, header, release=True)
            print('%d %s %s' % (a.height, block, header))
    except (OSError, ValueError) as err:
        p.exit(1, 'release inputs: %s\n' % err)


if __name__ == '__main__':
    main()
