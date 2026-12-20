# Cairnport release signing key

Every Cairnport release has a `SHA256SUMS.txt` listing its files, signed with this minisign key
(Ed25519, so any minisign version can check it):

    RWSGjfLcT97lL4ntL/dMbG9LhlLqtiTHZraFItiM3gsxKx+K9gafK4by

Made on 18 Dec 2026 by the operator with `minisign -G -E`. The secret key is kept offline, and a copy
is in the protected GitHub `release` environment (secrets `CAIRNPORT_RELEASE_MINISIGN_KEY`,
`CAIRNPORT_RELEASE_MINISIGN_PASSWORD`, variable `CAIRNPORT_RELEASE_MINISIGN_PUBKEY`), which only
`haveno-v*` and `portwallet-v*` tag builds can use.

To check a download:

    minisign -Vm SHA256SUMS.txt -P RWSGjfLcT97lL4ntL/dMbG9LhlLqtiTHZraFItiM3gsxKx+K9gafK4by
    sha256sum -c --ignore-missing SHA256SUMS.txt

The same key is published on the website. If the two ever differ, install nothing and tell support.
