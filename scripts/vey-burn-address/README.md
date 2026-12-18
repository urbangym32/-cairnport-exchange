# VEY mainnet burn address

When an offer's reserve is forfeited (the offer-reserve penalty), the app sends it to a burn address
(`HavenoUtils.getBurnAddress()`, set for VEY_MAINNET by Haveno patch 0229):

    MtQaguxXHwYNtRvWeq3TdnUGVEkjy7eqGfaV4PW9iTya9cxNL96BcMaTCgASs8u3osZfQ7vsVg8zpaaBRKQdeBH7Fu9hSg5

No one has a private key for this address, and anyone can check that. Its two public keys are
`8 * hash_to_point(keccak256(label))` for these two labels:

- spend key: `Cairnport VEY_MAINNET burn address spend key` → `df03a04b…e58133`
- view key: `Cairnport VEY_MAINNET burn address view key` → `88f98d06…aaf684`

A point that comes out of a hash has no known discrete log, so funds sent there can never be spent.
That is stronger than a wallet that was made and then deleted, because nobody has to be trusted
to have really deleted anything.

To rebuild it from the VEY source (Veylorahlab/veylorah at the release commit, e.g. 481e659):

    scripts/vey-burn-address/rebuild.sh /path/to/veylorah

The script compiles `burn.c` against the source's own `crypto-ops.c` and `keccak.c`. It encodes the
address with prefix 124 (VEY mainnet), and its output must equal the address above.
`address.py parse` decodes any VEY address. Against the VEY_TESTNET burn address it gives prefix 121
with a valid checksum, which is a check on the encoder.
