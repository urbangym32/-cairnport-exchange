"""Second sweep EP-6: a changed trust anchor fails the check until the manifest is updated, and a
signed manifest must verify against security/allowed_signers. Run:
python3 -I tests/trust-anchors/test_check_trust_anchors.py
"""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / 'scripts/check-trust-anchors.py'

PATCH = '''From 0000000000000000000000000000000000000000 Mon Sep 17 00:00:00 2001
Subject: [PATCH] example

---
diff --git a/core/src/main/java/Settings.java b/core/src/main/java/Settings.java
--- a/core/src/main/java/Settings.java
+++ b/core/src/main/java/Settings.java
@@ -1,3 +1,6 @@
 class Settings {
+    public static final java.util.List<String> PRIVILEGE_PUB_KEYS = java.util.List.of(
+            "02a38b52e975f0a14b544f86bcb2c41cca9b0097c81a1a65f69924a05696825967");
+    int unrelated = 1;
 }
diff --git a/core/src/main/resources/xmr_mainnet.seednodes b/core/src/main/resources/xmr_mainnet.seednodes
--- a/core/src/main/resources/xmr_mainnet.seednodes
+++ b/core/src/main/resources/xmr_mainnet.seednodes
@@ -1 +1 @@
-placeholder.onion:8000
+abcdefghijklmnopqrstuvwxyz234567abcdefghijklmnopqrstuvwx.onion:8000
'''


# Review M-3: a later patch that changes the values of an existing key list. The line with the
# name is an unchanged context line; only continuation lines change.
LATER_PATCH = '''From 0000000000000000000000000000000000000000 Mon Sep 17 00:00:00 2001
Subject: [PATCH] later

---
diff --git a/core/src/main/java/Settings.java b/core/src/main/java/Settings.java
--- a/core/src/main/java/Settings.java
+++ b/core/src/main/java/Settings.java
@@ -1,6 +1,6 @@
 class Settings {
     public static final java.util.List<String> PRIVILEGE_PUB_KEYS = java.util.List.of(
-            "02a38b52e975f0a14b544f86bcb2c41cca9b0097c81a1a65f69924a05696825967");
+            "020a73d263da3f44d0cf5360320341a5a45ff0159cd85e295956cc775d0198f88a");
     int unrelated = 1;
 }
'''

WORKFLOW = '''name: build
env:
  VEYLORAH_REPO: https://github.com/example/veylorah
jobs:
  build:
    steps:
      - uses: actions/checkout@11d5960a326750d5838078e36cf38b85af677262 # v4
      - run: echo hi
'''


class TrustAnchorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root / 'patches/haveno').mkdir(parents=True)
        (self.root / 'scripts').mkdir()
        self.patch = self.root / 'patches/haveno/0001-example.patch'
        self.patch.write_text(PATCH)
        (self.root / 'scripts/fetch.sh').write_text('PINNED_FPR=EF6E286DDA85EA2A4BA7DE684E2C6E8793298290\necho hi\n')
        (self.root / '.github/workflows').mkdir(parents=True)
        self.workflow = self.root / '.github/workflows/build.yml'
        self.workflow.write_text(WORKFLOW)
        self.later = self.root / 'patches/haveno/0002-later.patch'
        self.later.write_text(LATER_PATCH)

    def run_script(self, *args):
        return subprocess.run([sys.executable, '-I', str(SCRIPT), '--root', str(self.root), *args], capture_output=True, text=True)

    def test_missing_manifest_fails(self):
        self.assertNotEqual(self.run_script().returncode, 0)

    def test_update_then_check(self):
        self.assertEqual(self.run_script('--update').returncode, 0)
        r = self.run_script()
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_changed_key_fails(self):
        self.run_script('--update')
        self.patch.write_text(PATCH.replace('02a38b52', '03a38b52'))
        r = self.run_script()
        self.assertNotEqual(r.returncode, 0)
        self.assertIn('Settings.java', r.stdout)

    def test_changed_seed_list_and_fingerprint_fail(self):
        self.run_script('--update')
        self.patch.write_text(PATCH.replace('abcdefgh', 'zzcdefgh'))
        self.assertNotEqual(self.run_script().returncode, 0)
        self.patch.write_text(PATCH)
        (self.root / 'scripts/fetch.sh').write_text('PINNED_FPR=0000286DDA85EA2A4BA7DE684E2C6E8793298290\necho hi\n')
        self.assertNotEqual(self.run_script().returncode, 0)

    def test_unrelated_change_passes(self):
        self.run_script('--update')
        self.patch.write_text(PATCH.replace('int unrelated = 1;', 'int unrelated = 2;'))
        (self.root / 'scripts/fetch.sh').write_text('PINNED_FPR=EF6E286DDA85EA2A4BA7DE684E2C6E8793298290\necho changed\n')
        r = self.run_script()
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_key_changed_on_a_continuation_line_fails(self):
        """Review M-3: the name is a context line; the key on the next line changes."""
        self.run_script('--update')
        self.later.write_text(LATER_PATCH.replace('020a73d2', '02ffffff'))
        r = self.run_script()
        self.assertNotEqual(r.returncode, 0, r.stdout)
        # Even with the name far outside the hunk, the changed hex key alone counts.
        self.run_script('--update')
        no_name = LATER_PATCH.replace('    public static final java.util.List<String> PRIVILEGE_PUB_KEYS = java.util.List.of(\n', '')
        self.later.write_text(no_name.replace('@@ -1,6 +1,6 @@', '@@ -1,5 +1,5 @@'))
        self.run_script('--update')
        self.later.write_text(self.later.read_text().replace('020a73d2', '02eeeeee'))
        self.assertNotEqual(self.run_script().returncode, 0)

    def test_action_pin_and_repo_changes_fail(self):
        """Review M-3: lowercase Action SHAs and repository variables are anchors."""
        self.run_script('--update')
        self.workflow.write_text(WORKFLOW.replace('11d5960a', '22d5960a'))
        self.assertNotEqual(self.run_script().returncode, 0)
        self.workflow.write_text(WORKFLOW.replace('example/veylorah', 'attacker/veylorah'))
        self.assertNotEqual(self.run_script().returncode, 0)
        self.workflow.write_text(WORKFLOW.replace('echo hi', 'echo changed'))
        r = self.run_script()
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_release_needs_a_signer(self):
        """Review M-3: --require-signature fails while no key is listed."""
        self.run_script('--update')
        self.assertEqual(self.run_script().returncode, 0)
        r = self.run_script('--require-signature')
        self.assertNotEqual(r.returncode, 0)
        self.assertIn('no key', r.stdout)

    @unittest.skipUnless(shutil.which('ssh-keygen'), 'ssh-keygen needed')
    def test_signers_come_from_the_base_not_the_change(self):
        """Review M-3: a change that swaps in its own key (and signs with it) fails against the
        base branch's allowed_signers."""
        base_key = self.root.parent / (self.root.name + '-base')
        own_key = self.root.parent / (self.root.name + '-own')
        for k in (base_key, own_key):
            subprocess.run(['ssh-keygen', '-q', '-t', 'ed25519', '-N', '', '-f', str(k)], check=True)
        base_signers = self.root.parent / (self.root.name + '-base-signers')
        base_signers.write_text('dave@cairnport ' + Path(str(base_key) + '.pub').read_text())
        sec = self.root / 'security'
        sec.mkdir(exist_ok=True)
        (sec / 'allowed_signers').write_text('mallory ' + Path(str(own_key) + '.pub').read_text())
        self.run_script('--update')
        subprocess.run(['ssh-keygen', '-Y', 'sign', '-q', '-f', str(own_key), '-n', 'cairnport-trust-anchors', str(sec / 'trust-anchors.manifest')], check=True, capture_output=True)
        self.assertEqual(self.run_script().returncode, 0)  # the tree's own signers: passes
        r = self.run_script('--signers', str(base_signers))
        self.assertNotEqual(r.returncode, 0, r.stdout)
        (sec / 'trust-anchors.manifest.sig').unlink()
        subprocess.run(['ssh-keygen', '-Y', 'sign', '-q', '-f', str(base_key), '-n', 'cairnport-trust-anchors', str(sec / 'trust-anchors.manifest')], check=True, capture_output=True)
        r = self.run_script('--signers', str(base_signers), '--require-signature')
        self.assertEqual(r.returncode, 0, r.stdout)
        for p in (base_key, own_key):
            for suffix in ('', '.pub'):
                Path(str(p) + suffix).unlink()
        base_signers.unlink()

    @unittest.skipUnless(shutil.which('ssh-keygen'), 'ssh-keygen needed')
    def test_signed_manifest(self):
        self.run_script('--update')
        key = self.root.parent / (self.root.name + '-key')
        subprocess.run(['ssh-keygen', '-q', '-t', 'ed25519', '-N', '', '-f', str(key)], check=True)
        sec = self.root / 'security'
        (sec / 'allowed_signers').write_text('dave@cairnport namespaces="cairnport-trust-anchors" ' + Path(str(key) + '.pub').read_text())
        # allowed_signers is itself an anchor: refresh the manifest, then sign it.
        self.run_script('--update')
        r = self.run_script()
        self.assertNotEqual(r.returncode, 0)
        self.assertIn('missing', r.stdout)
        subprocess.run(['ssh-keygen', '-Y', 'sign', '-q', '-f', str(key), '-n', 'cairnport-trust-anchors', str(sec / 'trust-anchors.manifest')], check=True, capture_output=True)
        r = self.run_script()
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn('signed by dave@cairnport', r.stdout)
        # Another key's signature, or a signature over a different manifest, fails.
        other = self.root.parent / (self.root.name + '-other')
        subprocess.run(['ssh-keygen', '-q', '-t', 'ed25519', '-N', '', '-f', str(other)], check=True)
        sig = sec / 'trust-anchors.manifest.sig'
        sig.unlink()
        subprocess.run(['ssh-keygen', '-Y', 'sign', '-q', '-f', str(other), '-n', 'cairnport-trust-anchors', str(sec / 'trust-anchors.manifest')], check=True, capture_output=True)
        self.assertNotEqual(self.run_script().returncode, 0)
        for p in (key, other):
            for suffix in ('', '.pub'):
                Path(str(p) + suffix).unlink()


if __name__ == '__main__':
    unittest.main()
