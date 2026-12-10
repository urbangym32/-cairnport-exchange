#!/usr/bin/env python3
"""Trust-anchor manifest check (second sweep EP-6).

Cairnport's trust anchors (admin and privilege public keys, checkpoint signer keys, Bitcoin
checkpoints and the minimum-work floor, Tor signing-key fingerprints, pinned commits, image
digests, wallet-rpc hash pins, seed lists, the Electrum list) are spread over many patch files and
scripts. One changed key inside a large patch is easy to miss in review.

This script extracts every block that defines or changes an anchor, hashes each one, and compares
the result with security/trust-anchors.manifest, a reviewed file that CODEOWNERS protects. Any
change to an anchor makes the check fail until the manifest is updated in the same change, so
the anchor change is always visible on its own in review.

What counts (review M-3):
- a named definition (see NAMED) together with the whole bracketed block that follows it, also
  when the change is on a later line of the block and the name itself is an unchanged context
  line of the patch (a key list whose values change);
- any changed line, in a patch, or any line of a checked file, that holds a hex string of 40 to
  130 characters in either case (keys, fingerprints, commit and Action pins, digests);
- Action pins (`uses: ...@...`) and repository variables (`*_REPO`);
- every changed line of the files in WHOLE_HUNK_FILES, and the whole of WHOLE_FILES.

The manifest must carry a valid SSH signature (security/trust-anchors.manifest.sig, namespace
"cairnport-trust-anchors") by a key in an allowed_signers file. CI passes the allowed_signers of
the base branch (--signers), so a change cannot add its own key or remove the keys it is checked
against, and runs this script as it is on the base branch. Release builds pass
--require-signature, which fails while no key is listed (docs/RELEASE-SIGNING.md).

  check-trust-anchors.py            check (exit 1 on any difference)
  check-trust-anchors.py --update   rewrite the manifest (then review the diff and re-sign it)
  check-trust-anchors.py --show     print every captured anchor with its text
"""
import argparse
import hashlib
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = Path('security/trust-anchors.manifest')
SIGNATURE = Path('security/trust-anchors.manifest.sig')
ALLOWED_SIGNERS = Path('security/allowed_signers')
NAMESPACE = 'cairnport-trust-anchors'

# Names whose definition is an anchor (Java, Rust, C++, shell, YAML).
NAMED = re.compile(
    r'PRIVILEGE_PUB_KEYS?|ROOT_PUB_KEYS?|ADMIN_[A-Z_]*PUB_KEYS?|[A-Z_]*ARBITRATOR[A-Z_]*PUB_KEYS?'
    r'|MAINNET_CHECKPOINTS|TESTNET_CHECKPOINTS|MIN_WORK_TARGET_BITS'
    r'|[A-Z_]*WALLET_RPC_SHA256|SIGNING_KEY_FPR|PINNED_FPR|REPO_KEY_FPR'
    r'|VEYLORAH_COMMIT|EIGENWALLET_COMMIT|ARTI_COMMIT|MONERO_OXIDE_COMMIT|HAVENO_COMMIT|MONERO_JAVA_COMMIT'
    r'|INDEPENDENT_ELECTRUM_MAINNET|_checkpoint_keys|_checkpoint_threshold|default_max_reorg_depth'
    r'|extra_mainnet_seeds|mainnet_dns_seeds|mainnet_tor_seeds|mainnet_i2p_seeds|mainnet_dns_checkpoint_domains'
    r'|veylorah_mainnet::seeds|\bseeds\{\{|GENESIS_TX|GENESIS_NONCE|NETWORK_ID'
    r'|@sha256:[0-9a-fA-F]{64}|gpg --batch --show-keys'
    r'|\buses:\s*\S+@|\b[A-Z][A-Z0-9_]*_REPO\b'
)
# Hex strings that look like keys, fingerprints, commit or Action pins and digests, in any case.
HEX = re.compile(r'(?<![0-9A-Za-z])[0-9a-fA-F]{40,130}(?![0-9A-Za-z])')
# Files whose every changed line is an anchor (seed node lists, pinned key files).
WHOLE_HUNK_FILES = re.compile(r'\.seednodes$|cairnport_vey_network\.h$|veylorah_mainnet_config\.h$|launch-manifest\.json$')

# Where to look.
PATCH_GLOBS = ['patches/*/*.patch', 'swap/patches/*/*.patch']
FILE_GLOBS = [
    '.github/workflows/*.yml', 'scripts/*.sh', 'scripts/*.py', 'scripts/lib/*.sh', 'swap/portwallet/*.sh',
    'deploy/electrum/Dockerfile*', 'deploy/electrum/*.sh', 'deploy/electrum/compose.yml', 'docker/Dockerfile*', 'docker/*.yml',
]
# Files whose whole content is an anchor.
WHOLE_FILES = [
    'swap/portwallet/release-inputs/btc-checkpoints.txt', 'swap/portwallet/release-inputs/electrum-mainnet.txt',
    'vendor/CORE-SOURCE-SHA256SUMS', 'scripts/lib/verify-tor-sig.sh', '.github/CODEOWNERS', 'security/allowed_signers',
]
SKIP = {'scripts/check-trust-anchors.py'}
MAX_CONTINUATION = 40


def balance(text):
    return sum(text.count(c) for c in '([{') - sum(text.count(c) for c in ')]}')


def block_end(contents, start):
    """End (exclusive) of the block starting at `start`: the line and, while brackets are open,
    the lines after it."""
    depth = balance(contents[start])
    end = start + 1
    while depth > 0 and end < len(contents) and end - start < MAX_CONTINUATION:
        depth += balance(contents[end])
        end += 1
    return end


def anchors_in(contents, changed):
    """Anchors in one sequence of lines. `changed[i]` says whether line i was changed (always
    True for a plain file). A named block counts when any of its lines changed; a hex string
    counts on any changed line outside such a block."""
    out = []
    covered = set()
    for i, line in enumerate(contents):
        if i in covered or not NAMED.search(line):
            continue
        end = block_end(contents, i)
        covered.update(range(i, end))
        if any(changed[i:end]):
            out.append(('named', '\n'.join(x.rstrip() for x in contents[i:end])))
    for i, line in enumerate(contents):
        if changed[i] and i not in covered and HEX.search(line):
            out.append(('hex', line.rstrip()))
    return out


def hunks(text):
    """(target file, hunk lines with their +/-/space marker) for every hunk of a patch."""
    target = None
    hunk = None
    for line in text.split('\n'):
        if line.startswith('diff --git '):
            if hunk:
                yield target, hunk
            m = re.match(r'diff --git a/(\S+) b/(\S+)', line)
            target = m.group(2) if m else None
            hunk = None
            continue
        if line.startswith('@@'):
            if hunk:
                yield target, hunk
            hunk = []
            continue
        if hunk is None or target is None:
            continue
        if line.startswith(('+', '-', ' ')) and not line.startswith(('+++ ', '--- ')):
            hunk.append(line)
        elif line.startswith('\\'):
            continue  # "\ No newline at end of file"
        else:
            yield target, hunk
            hunk = None
    if hunk:
        yield target, hunk


def from_patch(path, text):
    anchors = []
    for target, hunk in hunks(text):
        if WHOLE_HUNK_FILES.search(target):
            anchors.extend(('patched-file', target, line) for line in hunk if line[0] in '+-')
            continue
        # Both sides of the hunk (old: context and removed lines; new: context and added
        # lines), so a removed key counts as well as an added one, and a block whose name is
        # an unchanged context line still counts when a line inside it changed.
        for side, mark in (('old', '-'), ('new', '+')):
            lines = [l for l in hunk if l[0] in (' ', mark)]
            for kind, block in anchors_in([l[1:] for l in lines], [l[0] == mark for l in lines]):
                anchors.append((kind, target, side + ': ' + block))
    return anchors


def from_file(text):
    lines = text.replace('\r\n', '\n').split('\n')
    return [(kind, None, block) for kind, block in anchors_in(lines, [True] * len(lines))]


def collect(root):
    entries = []
    for pattern in PATCH_GLOBS:
        for p in sorted(root.glob(pattern)):
            rel = p.relative_to(root).as_posix()
            for kind, target, text in from_patch(rel, p.read_text(errors='replace')):
                entries.append((rel + ' -> ' + target, kind, text))
    for pattern in FILE_GLOBS:
        for p in sorted(root.glob(pattern)):
            rel = p.relative_to(root).as_posix()
            if rel in SKIP or rel in WHOLE_FILES:
                continue
            for kind, _, text in from_file(p.read_text(errors='replace')):
                entries.append((rel, kind, text))
    for rel in WHOLE_FILES:
        p = root / rel
        if p.exists():
            entries.append((rel, 'whole-file', p.read_text(errors='replace')))
    return entries


def manifest_lines(entries):
    seen = {}
    out = []
    for where, kind, text in entries:
        digest = hashlib.sha256(text.encode()).hexdigest()
        key = (where, kind, digest)
        seen[key] = seen.get(key, 0) + 1
        out.append('%s %s %s#%d' % (digest, kind, where, seen[key]))
    return sorted(out)


def render(lines):
    return ('# Cairnport trust-anchor manifest (scripts/check-trust-anchors.py). Do not edit by hand:\n'
            '# run "scripts/check-trust-anchors.py --update", review every changed line, and have it\n'
            '# signed (docs/RELEASE-SIGNING.md). Format: sha256(captured text) kind file#n\n'
            + ''.join(l + '\n' for l in lines))


def check_signature(root, manifest_text, signers=None, require=False):
    """Checks the manifest signature against `signers` (an allowed_signers file; CI passes the
    base branch's copy) or, without it, the tree's own security/allowed_signers."""
    signers = Path(signers) if signers else root / ALLOWED_SIGNERS
    keys = [l for l in signers.read_text().splitlines() if l.strip() and not l.startswith('#')] if signers.exists() else []
    if not keys:
        if require:
            print('error: no key in %s; a release needs a signed manifest (docs/RELEASE-SIGNING.md)' % signers)
            return False
        print('note: %s lists no keys yet; the manifest is not signature-checked' % signers)
        return True
    sig = root / SIGNATURE
    if not sig.exists():
        print('error: %s is missing (allowed_signers is set)' % SIGNATURE)
        return False
    with tempfile.NamedTemporaryFile('w', delete=False) as f:
        f.write(manifest_text)
        data = f.name
    found = subprocess.run(['ssh-keygen', '-Y', 'find-principals', '-f', str(signers), '-s', str(sig)],
                           capture_output=True, text=True)
    principals = [p for p in found.stdout.split() if p]
    if found.returncode != 0 or not principals:
        print('error: the manifest signature is not by a key in %s' % signers)
        return False
    for principal in principals:
        with open(data, 'rb') as stdin:
            ok = subprocess.run(['ssh-keygen', '-Y', 'verify', '-f', str(signers), '-I', principal, '-n', NAMESPACE, '-s', str(sig)],
                                stdin=stdin, capture_output=True, text=True)
        if ok.returncode == 0:
            print('manifest signed by %s' % principal)
            return True
    print('error: the manifest signature does not verify')
    return False


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--root', type=Path, default=ROOT)
    parser.add_argument('--signers', type=Path,
                        help='allowed_signers to check the signature against (CI: the base branch copy)')
    parser.add_argument('--require-signature', action='store_true',
                        help='fail when no signer key is listed (release builds)')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--update', action='store_true')
    mode.add_argument('--show', action='store_true')
    args = parser.parse_args()
    root = args.root.resolve()
    entries = collect(root)
    if args.show:
        for where, kind, text in entries:
            print('== %s (%s) %s\n%s' % (where, kind, hashlib.sha256(text.encode()).hexdigest()[:16], text))
        return 0
    wanted = render(manifest_lines(entries))
    path = root / MANIFEST
    if args.update:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(wanted)
        print('wrote %s (%d anchors); review the diff and re-sign it' % (MANIFEST, len(entries)))
        return 0
    have = path.read_text() if path.exists() else ''
    if have != wanted:
        old = set(have.splitlines())
        new = set(wanted.splitlines())
        print('error: trust anchors differ from %s' % MANIFEST)
        for line in sorted(new - old):
            print('  new or changed: ' + line)
        for line in sorted(old - new):
            print('  gone:           ' + line)
        print('If the change is intended: scripts/check-trust-anchors.py --update, review, sign, commit.')
        return 1
    print('trust anchors match %s (%d anchors)' % (MANIFEST, len(entries)))
    return 0 if check_signature(root, have, args.signers, args.require_signature) else 1


if __name__ == '__main__':
    sys.exit(main())
