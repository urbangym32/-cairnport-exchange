# Signed commits, signed tags and the trust-anchor manifest

Second sweep EP-6 (and EP-5). Cairnport ships Haveno as v1.13.0 plus more than a hundred patches,
and Portwallet as eigenwallet plus about fifty. The keys and pins everybody trusts (admin and
privilege keys, checkpoint signer keys, Bitcoin checkpoints, Tor signing-key fingerprints, pinned
commits and image digests, wallet-rpc hash pins, seed lists, Electrum servers) are spread across
those patches and scripts. Until now nothing tied a change to a person, and one changed key in a
large "review fix" patch would not stand out.

This page is what Dave (and each later maintainer) sets up once, and the routine for every
change.

## One-time setup (needs the GitHub account owner)

1. **A signing key per person**, on a hardware security key where possible:
   - SSH signing (simplest): `ssh-keygen -t ed25519-sk -O resident -f ~/.ssh/cairnport_signing`
     (FIDO2 key; plain `-t ed25519` if no hardware key), then
     `git config --global gpg.format ssh`,
     `git config --global user.signingkey ~/.ssh/cairnport_signing.pub`,
     `git config --global commit.gpgsign true`, `git config --global tag.gpgsign true`.
   - Or OpenPGP on a smart card (YubiKey, Nitrokey): `git config --global user.signingkey <fpr>`.
   - Add the public key to GitHub as a **signing key** (Settings > SSH and GPG keys).
   - Set a real author name and address for Cairnport work (`git config user.name/user.email`
     in the repository), so commits show who made them. The shared "Cairnport <cairnport@localhost>"
     author stays only in the exported patch files' headers.
2. **Allowed signers** for the trust-anchor manifest: add one line per maintainer to
   `security/allowed_signers`:

       dave@cairnport namespaces="cairnport-trust-anchors" sk-ssh-ed25519@openssh.com AAAA...

   From then on CI requires the manifest to be signed by one of these keys.
3. **Branch protection on `main`** (Settings > Rules > Rulesets, target the default branch):
   require a pull request; require 1 approval (2 once there are two maintainers); require review
   from Code Owners; dismiss stale approvals; require signed commits; require the status checks
   "Trust anchors match the reviewed manifest" and the other CI jobs; block force pushes and
   deletion. Do not allow bypass for admins.
4. **Tag rules**: a ruleset for tags `*` (or at least `portwallet-v*` and release tags): only
   release managers may create, update or delete; require signed tags where GitHub offers it.
   (The `release` environment setup is in `docs/wallet/INSTALLERS.md`.)
5. **CODEOWNERS** (`.github/CODEOWNERS`) lists the maintainer for every path that holds a trust
   anchor. Add a second maintainer as soon as there is one, so no single account can approve an
   anchor change on its own.
6. Delete the repository variables `CAIRNPORT_BTC_CHECKPOINTS` and `CAIRNPORT_ELECTRUM_MAINNET`
   once `swap/portwallet/release-inputs/` holds the values (EP-5).

## Every change that touches a trust anchor

1. Make the change (a new patch, a new pin, a new checkpoint).
2. Run `scripts/check-trust-anchors.py`. It lists every anchor line that is new, changed or gone.
   If they are exactly the ones you meant, run `scripts/check-trust-anchors.py --update`.
   `--show` prints every captured anchor with its text.
3. Sign the manifest:

       ssh-keygen -Y sign -f ~/.ssh/cairnport_signing -n cairnport-trust-anchors security/trust-anchors.manifest

   (writes `security/trust-anchors.manifest.sig`; replace the old one).
4. Commit the change, the manifest and the signature together, in a signed commit, and open a
   pull request. The reviewer reads the manifest diff first: each changed line names the file
   and patch that changed an anchor. For a key, the reviewer checks the full value against what
   they got from its holder directly (`KEY-CEREMONY.md`), not against the pull request.
5. CI (`.github/workflows/trust-anchors.yml`, and the release-inputs job of the installer
   workflow) fails if any anchor differs from the manifest, or if the manifest's signature does
   not verify against `security/allowed_signers`.

**How the check keeps its own hands clean (review M-3).** A change must not be able to weaken
the check that judges it:
- The checker that runs and the `allowed_signers` it verifies against are the **base branch's**
  copies (`git show <base>:...`; for a push, the commit before it), never the change's own. A
  pull request that adds its own key to `allowed_signers`, empties it, or edits the checker is
  still judged by the old ones; the new ones count only once merged.
- Pull requests are judged by the `pull_request_target` run, which uses the workflow file as it is
  on the base branch, so a pull request cannot delete or edit the workflow to skip the check. It
  only reads the pull request's files (`python3 -I`, read-only token, no secrets, nothing from the
  pull request runs). Make **"Trust anchors match the reviewed manifest"** a required status check
  (One-time setup, step 3); the plain `pull_request` run only runs the offline tests.
- What counts as an anchor: named lines (keys, pins, `@sha256:` digests, `uses: ...@<sha>` Action
  pins, `*_REPO` source URLs) together with every line of their block, so a later patch that
  changes only the values on continuation lines is caught; and every 40-130 character hex value on
  a changed line. Both the removed and the added side of every patch hunk are recorded, so a
  patch that replaces a key shows up as one anchor gone and one new.
- **Tags need a signature.** For a tag (release) the check runs with `--require-signature`: an
  empty `allowed_signers` or an unsigned manifest fails the build. So before the first release
  Dave must add his key to `security/allowed_signers` (merged first, in its own reviewed change),
  then sign the manifest in a following change. Until then every tag and release build fails on
  purpose; branch builds only print "manifest not signed".

## Releases

- Tag releases with signed tags: `git tag -s portwallet-vX.Y.Z -m "Portwallet X.Y.Z"`, and check
  with `git tag -v`. Anyone can check that the tag was made by a listed maintainer.
- The installer workflow reads the Bitcoin checkpoint and the Electrum list only from the tagged
  files, checks the checkpoint header fully, fetches it again from two block explorers, and puts
  the values in `RELEASE-INPUTS.txt`, which is in the signed `SHA256SUMS.txt` and attested.
- Haveno jars are still built on a developer machine. Build them in CI as well and compare
  (`docs/HAVENO-REPRODUCIBLE-BUILD.md`, `scripts/compare-clean-builds.sh`) before each release.

## What this does and does not stop

- Stops: a changed key or pin slipping through inside a large patch; a release built from trust
  inputs nobody reviewed; a commit pushed with a stolen password alone (signed commits and
  hardware keys).
- Does not stop: a maintainer who signs a bad change on purpose, or a stolen signing device with
  its PIN. That is what the second maintainer and the out-of-band key checks are for.
