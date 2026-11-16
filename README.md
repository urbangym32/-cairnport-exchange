# Cairnport Exchange

Working name, kept configurable until domain and trademark clearance is complete.

Exchange development repository. Operated separately from Veylorah.

`vendor/veylorah-core/` is the unmodified Veylorah candidate-2 blockchain source from
[poliwagmuk/veylorah-wallet](https://github.com/poliwagmuk/veylorah-wallet) at commit
`732625caf955a0d833de0c3273f1e5477e254baf`, byte-for-byte, with its
`CORE-SOURCE-SHA256SUMS` and `CORE-SOURCE.md`. Do not edit files under `vendor/`.
Exchange changes go elsewhere in this repository.

Check the snapshot:

    cd vendor && ln -sfn veylorah-core core && sha256sum -c --quiet CORE-SOURCE-SHA256SUMS

Licences: Veylorah core is BSD-3-Clause (`vendor/veylorah-core/LICENSE`), with
bundled third-party licences under `vendor/veylorah-core/external/`.
