#!/usr/bin/env python3
"""Make, sign and publish VEY signed checkpoint files (second sweep N-1; docs/VEY-CHECKPOINTS.md).

Each signer holds one Ed25519 key on their own offline machine. Private keys never go into any
repository, chat or cloud folder; this script refuses a key file inside a git checkout or readable
by other users. Signing uses OpenSSL ("openssl pkeyutl -sign -rawin"), the format veylorahd checks.

  keygen KEY                         new key (on the signer's offline machine); prints the public key
  pubkey KEY                         print the public key (64 hex) of a key file
  make --node URL --node URL ... -o BODY [--delay 10] [--sequence N] [--height H ...]
                                     ask 2+ trusted VEY nodes, which must agree, for the block hash
                                     at tip-minus-delay (or at the given heights); write the
                                     unsigned file
  sign BODY --key KEY [-o SIG]       show what is signed, ask for "yes", print a signature line
  assemble BODY SIG... --pubkey HEX... --threshold N -o FILE
                                     check the signatures against the pinned keys and write the file
  verify FILE --pubkey HEX... --threshold N [--network NAME] [--genesis HEX]
  push FILE --node URL...            hand the file to nodes (unrestricted RPC set_signed_checkpoints)
"""
import argparse
import base64
import json
import os
import re
import stat
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

HEADER = 'veylorah-signed-checkpoints v1'
NETWORKS = ('mainnet', 'testnet', 'stagenet', 'fakechain')
ED25519_SPKI_PREFIX = bytes.fromhex('302a300506032b6570032100')
HEX64 = re.compile(r'[0-9a-f]{64}')


class Refused(Exception):
    pass


# ---------------------------------------------------------------------------------------------
# File format (must match src/checkpoints/signed_checkpoints.cpp)

def read_file(path):
    """Review I-1: read as bytes and normalise CRLF/CR line ends to LF, so a file that went
    through a Windows editor or git autocrlf is the same text everywhere."""
    return Path(path).read_bytes().decode('utf-8').replace('\r\n', '\n').replace('\r', '\n')


def write_file(path, text):
    """Review I-1: write the exact bytes (LF line ends), on every platform. Path.write_text
    would turn \n into \r\n on Windows, and a signer there would sign other bytes than the
    nodes check."""
    Path(path).write_bytes(text.encode('utf-8'))


def canonical_decimal(v):
    return v.isdigit() and (len(v) == 1 or v[0] != '0')

def make_body(network, genesis, sequence, issued, points):
    if network not in NETWORKS:
        raise Refused('unknown network ' + network)
    if not HEX64.fullmatch(genesis):
        raise Refused('genesis must be 64 lowercase hex digits')
    if not points:
        raise Refused('no checkpoints')
    lines = [HEADER, 'network ' + network, 'genesis ' + genesis, 'sequence %d' % sequence, 'issued %d' % issued]
    last = 0
    for height, block in points:
        if height <= last or not HEX64.fullmatch(block):
            raise Refused('checkpoints need increasing heights above 0 and 64-hex hashes')
        lines.append('checkpoint %d %s' % (height, block))
        last = height
    return '\n'.join(lines) + '\n'


def parse(text):
    if not text.endswith('\n') or '\r' in text or '\t' in text:
        raise Refused('not a canonical checkpoint file (LF line ends, final newline)')
    lines = text[:-1].split('\n')
    if len(lines) < 6 or lines[0] != HEADER:
        raise Refused('not a v1 signed checkpoint file')
    fields = {}
    for i, key in enumerate(('network', 'genesis', 'sequence', 'issued'), 1):
        parts = lines[i].split(' ')
        if len(parts) != 2 or parts[0] != key:
            raise Refused('expected "%s <value>" on line %d' % (key, i + 1))
        fields[key] = parts[1]
    # Review I-1: the node takes only canonical decimals (no leading zeros); so does the tool.
    for key in ('sequence', 'issued'):
        if not canonical_decimal(fields[key]):
            raise Refused('%s must be a decimal number without leading zeros' % key)
    points, sigs, body_end = [], [], 5
    for n, line in enumerate(lines[5:], 6):
        parts = line.split(' ')
        if len(parts) == 3 and parts[0] == 'checkpoint' and not sigs:
            if not parts[1].isdigit() or (len(parts[1]) > 1 and parts[1][0] == '0') or not HEX64.fullmatch(parts[2]):
                raise Refused('bad checkpoint on line %d' % n)
            points.append((int(parts[1]), parts[2]))
            body_end = n
        elif len(parts) == 3 and parts[0] == 'signature' and points:
            if not HEX64.fullmatch(parts[1]) or not re.fullmatch(r'[0-9a-f]{128}', parts[2]):
                raise Refused('bad signature on line %d' % n)
            sigs.append((parts[1], parts[2]))
        else:
            raise Refused('unexpected line %d' % n)
    body = '\n'.join(lines[:body_end]) + '\n'
    make_body(fields['network'], fields['genesis'], int(fields['sequence']), int(fields['issued']), points)
    return {'network': fields['network'], 'genesis': fields['genesis'], 'sequence': int(fields['sequence']),
            'issued': int(fields['issued']), 'points': points, 'signatures': sigs, 'body': body}


# ---------------------------------------------------------------------------------------------
# Keys and signatures (OpenSSL)

def inside_git_checkout(path):
    d = Path(path).resolve().parent
    r = subprocess.run(['git', '-C', str(d), 'rev-parse', '--is-inside-work-tree'], capture_output=True, text=True)
    return r.returncode == 0 and r.stdout.strip() == 'true'


def check_key_location(path, must_exist=True):
    if inside_git_checkout(path):
        raise Refused('%s is inside a git checkout; keep signing keys out of every repository' % path)
    if must_exist:
        mode = os.stat(path).st_mode
        if mode & (stat.S_IRWXG | stat.S_IRWXO):
            raise Refused('%s can be read by other users (chmod 600 it)' % path)


def public_key_hex(key_path):
    der = subprocess.run(['openssl', 'pkey', '-in', str(key_path), '-pubout', '-outform', 'DER'], capture_output=True, check=True).stdout
    if len(der) != 44 or not der.startswith(ED25519_SPKI_PREFIX):
        raise Refused('%s is not an Ed25519 key' % key_path)
    return der[-32:].hex()


def pem_from_hex(pub_hex):
    der = ED25519_SPKI_PREFIX + bytes.fromhex(pub_hex)
    return '-----BEGIN PUBLIC KEY-----\n' + base64.b64encode(der).decode() + '\n-----END PUBLIC KEY-----\n'


def sign(body, key_path):
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / 'body'
        write_file(f, body)
        sig = subprocess.run(['openssl', 'pkeyutl', '-sign', '-rawin', '-inkey', str(key_path), '-in', str(f)],
                             capture_output=True, check=True).stdout
    if len(sig) != 64:
        raise Refused('unexpected signature length')
    return sig.hex()


def verify_one(body, pub_hex, sig_hex):
    with tempfile.TemporaryDirectory() as d:
        (Path(d) / 'pub.pem').write_text(pem_from_hex(pub_hex))
        write_file(Path(d) / 'body', body)
        (Path(d) / 'sig').write_bytes(bytes.fromhex(sig_hex))
        r = subprocess.run(['openssl', 'pkeyutl', '-verify', '-pubin', '-inkey', 'pub.pem', '-rawin', '-in', 'body', '-sigfile', 'sig'],
                           cwd=d, capture_output=True)
        return r.returncode == 0


def count_valid(doc, pinned):
    good = set()
    for pub, sig in doc['signatures']:
        if pub in pinned and pub not in good and verify_one(doc['body'], pub, sig):
            good.add(pub)
    return good


def check_pinned(pubkeys, threshold):
    keys = [k.lower() for k in pubkeys]
    if any(not HEX64.fullmatch(k) for k in keys) or len(set(keys)) != len(keys):
        raise Refused('pinned keys must be distinct 64-hex Ed25519 public keys')
    if threshold < 1 or threshold > len(keys):
        raise Refused('threshold must be between 1 and the number of keys')
    return set(keys)


# ---------------------------------------------------------------------------------------------
# Node RPC

def rpc(url, method, params=None):
    data = json.dumps({'jsonrpc': '2.0', 'id': '0', 'method': method, 'params': params or {}}).encode()
    req = urllib.request.Request(url.rstrip('/') + '/json_rpc', data=data, headers={'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=60) as r:
        out = json.loads(r.read().decode())
    if 'error' in out:
        raise Refused('%s %s: %s' % (url, method, out['error'].get('message')))
    return out['result']


def hash_at(url, height):
    return rpc(url, 'get_block_header_by_height', {'height': height})['block_header']['hash']


def agreed(nodes, what, fn):
    seen = {url: fn(url) for url in nodes}
    if len(set(seen.values())) != 1:
        raise Refused('nodes disagree on %s: %s' % (what, json.dumps(seen)))
    return next(iter(seen.values()))


# ---------------------------------------------------------------------------------------------

def cmd_make(a):
    nodes = list(dict.fromkeys(a.node))
    if len(nodes) < 2:
        raise Refused('ask at least 2 trusted nodes (--node twice), run by the operator on different hosts')
    if a.delay < 5:
        raise Refused('--delay below 5 blocks checkpoints blocks that are still being raced')
    network = agreed(nodes, 'network', lambda u: rpc(u, 'get_info')['nettype'])
    genesis = agreed(nodes, 'genesis', lambda u: hash_at(u, 0))
    tip = min(int(rpc(u, 'get_info')['height']) for u in nodes)
    heights = sorted(set(a.height)) if a.height else [tip - 1 - a.delay]
    for h in heights:
        if h < 1 or h > tip - 1 - a.delay:
            raise Refused('height %d is not at least %d blocks below the common tip %d' % (h, a.delay, tip - 1))
    points = [(h, agreed(nodes, 'block %d' % h, lambda u, h=h: hash_at(u, h))) for h in heights]
    issued = int(time.time())
    body = make_body(network, genesis, a.sequence if a.sequence is not None else issued, issued, points)
    write_file(a.output, body)
    print(body, end='')


def cmd_sign(a):
    check_key_location(a.key)
    text = read_file(a.body)
    doc = parse(text)
    pub = public_key_hex(a.key)
    sys.stderr.write('Network:  %s\nGenesis:  %s\nSequence: %d\nIssued:   %s\n' % (
        doc['network'], doc['genesis'], doc['sequence'], time.strftime('%Y-%m-%d %H:%M:%S UTC', time.gmtime(doc['issued']))))
    for h, b in doc['points']:
        sys.stderr.write('Block %d = %s\n' % (h, b))
    sys.stderr.write('Your key: %s\n' % pub)
    sys.stderr.write('Check the heights and hashes on your own node (or a second source) before signing.\n')
    if not a.yes:
        sys.stderr.write('Type "yes" to sign: ')
        sys.stderr.flush()
        if sys.stdin.readline().strip() != 'yes':
            raise Refused('not signed')
    line = 'signature %s %s\n' % (pub, sign(doc['body'], a.key))
    if a.output:
        write_file(a.output, line)
    print(line, end='')


def cmd_assemble(a):
    pinned = check_pinned(a.pubkey, a.threshold)
    body = read_file(a.body)
    lines = []
    for f in a.sig:
        lines += [l for l in read_file(f).splitlines() if l.strip()]
    doc = parse(body + ''.join(l + '\n' for l in lines))
    good = count_valid(doc, pinned)
    if len(good) < a.threshold:
        raise Refused('%d valid signature(s) from pinned keys, %d needed' % (len(good), a.threshold))
    out = doc['body'] + ''.join('signature %s %s\n' % s for s in doc['signatures'] if s[0] in good)
    write_file(a.output, out)
    print('wrote %s: sequence %d, highest checkpoint %d, %d of %d signers' % (
        a.output, doc['sequence'], doc['points'][-1][0], len(good), len(pinned)))


def cmd_verify(a):
    pinned = check_pinned(a.pubkey, a.threshold)
    doc = parse(read_file(a.file))
    if a.network and doc['network'] != a.network:
        raise Refused('file is for ' + doc['network'])
    if a.genesis and doc['genesis'] != a.genesis.lower():
        raise Refused('file is for another genesis block')
    good = count_valid(doc, pinned)
    if len(good) < a.threshold:
        raise Refused('%d valid signature(s) from pinned keys, %d needed' % (len(good), a.threshold))
    print('valid: %s, sequence %d, highest checkpoint %d %s, %d signer(s)' % (
        doc['network'], doc['sequence'], doc['points'][-1][0], doc['points'][-1][1], len(good)))


def cmd_push(a):
    text = read_file(a.file)
    parse(text)
    failed = 0
    for url in a.node:
        try:
            r = rpc(url, 'set_signed_checkpoints', {'checkpoints': text})
            print('%s: accepted, sequence %s, height %s' % (url, r.get('sequence'), r.get('height')))
        except (OSError, Refused) as e:
            failed += 1
            print('%s: FAILED: %s' % (url, e))
    if failed:
        raise Refused('%d node(s) did not accept the file' % failed)


def cmd_keygen(a):
    path = Path(a.key)
    if path.exists():
        raise Refused('%s exists' % path)
    check_key_location(path, must_exist=False)
    old = os.umask(0o077)
    try:
        subprocess.run(['openssl', 'genpkey', '-algorithm', 'ed25519', '-out', str(path)], check=True, capture_output=True)
    finally:
        os.umask(old)
    print(public_key_hex(path))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest='cmd', required=True)
    s = sub.add_parser('keygen'); s.add_argument('key')
    s = sub.add_parser('pubkey'); s.add_argument('key')
    s = sub.add_parser('make'); s.add_argument('--node', action='append', default=[]); s.add_argument('-o', '--output', required=True)
    s.add_argument('--delay', type=int, default=10); s.add_argument('--sequence', type=int); s.add_argument('--height', type=int, action='append')
    s = sub.add_parser('sign'); s.add_argument('body'); s.add_argument('--key', required=True); s.add_argument('-o', '--output'); s.add_argument('--yes', action='store_true')
    s = sub.add_parser('assemble'); s.add_argument('body'); s.add_argument('sig', nargs='+'); s.add_argument('--pubkey', action='append', required=True)
    s.add_argument('--threshold', type=int, default=2); s.add_argument('-o', '--output', required=True)
    s = sub.add_parser('verify'); s.add_argument('file'); s.add_argument('--pubkey', action='append', required=True)
    s.add_argument('--threshold', type=int, default=2); s.add_argument('--network'); s.add_argument('--genesis')
    s = sub.add_parser('push'); s.add_argument('file'); s.add_argument('--node', action='append', required=True)
    a = p.parse_args()
    try:
        if a.cmd == 'pubkey':
            print(public_key_hex(a.key))
        else:
            {'keygen': cmd_keygen, 'make': cmd_make, 'sign': cmd_sign, 'assemble': cmd_assemble,
             'verify': cmd_verify, 'push': cmd_push}[a.cmd](a)
    except (Refused, OSError, subprocess.CalledProcessError, ValueError, KeyError) as e:
        p.exit(1, 'refused: %s\n' % e)


if __name__ == '__main__':
    main()
