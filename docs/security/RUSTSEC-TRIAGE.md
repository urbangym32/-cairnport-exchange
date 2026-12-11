# Rust advisories in the swap engine and Portwallet: written triage

Review R7-2. `cargo audit` reports 33 RustSec advisories in each swap tree. The VEY tree is eigenwallet 93839a2 +
`swap/patches/eigenwallet`, and the XMR tree is the same with `swap/patches/eigenwallet-xmr`. Both trees report the
same 33 advisories. This count was checked on 11 Dec 2026 with cargo-audit 0.23.0 and the advisory database of that
day. It is down from 68 before the dependency updates (eigenwallet 0024, eigenwallet-xmr 0006).

**Why they are not updated.** Each remaining crate is pinned by something we cannot move in a compatible way:

- libp2p 0.54 pins hickory 0.24, libp2p-websocket 0.44 and webpki-roots 0.25. Moving to libp2p 0.56 changes the
  swap protocol's network code.
- arti 0.47 (the in-process Tor library, which Cairnport's Tor mode does not use) pins rsa 0.9, curve25519-dalek 4
  and rusqlite 0.31. That rusqlite pins libsqlite3-sys 0.28.
- sqlx 0.8.0 cannot move to 0.8.1 or later. Those versions need a newer libsqlite3-sys, and Cargo allows only one
  crate that links `sqlite3`, which here is rusqlite's. `cargo update -p sqlx --precise 0.8.1` fails on that.
- monero-oxide pins crypto-bigint 0.5.

Each is checked again at every dependency update. The scan kit fails again as soon as an advisory, a crate or a
version is not on the list in `docs/security/rustsec-accepted.txt`.

## Groups

**A. crypto-bigint 0.5.5, timing variability (RUSTSEC-2026-0387).** The only user is monero-oxide's
`ed25519/src/point.rs` `biased_hash`, an Elligator-2 hash to a point. Its input is public data: output keys and
key-image generators that the chain already shows. No secret goes through crypto-bigint, so timing leaks nothing.
**Not exploitable.**

**B. curve25519-dalek 4.1.3, AVX-512 backend bug (RUSTSEC-2026-0620).** That backend is compiled only with the
nightly `simd` backend selected. We build with stable Rust 1.92/1.93 and the default (serial or AVX2) backend. **Not
compiled.**

**C. hickory-proto / hickory-resolver 0.24.4, 13 advisories (DNSSEC validation, SVCB/HTTPS parsing panics, memory
amplification, name-compression CPU).**

- The DNSSEC advisories need the `dnssec` feature. Only `tokio` and `tokio-runtime` are enabled, checked with
  `cargo tree -e features`. **Not compiled.**
- The rest come through libp2p-dns, which resolves `/dns` multiaddrs. In Tor mode, the default, the swap programs
  dial through the Tor SOCKS port and refuse clearnet dials (docs/TOR.md), so no DNS query is made.
- In clearnet mode a hostile resolver could make the user's own app panic or use CPU. That is a crash of the user's
  own process, with no remote code execution and no key access. Swap state is on disk, and a restarted app resumes.
- **Low; accepted until libp2p 0.56.**

**D. libsqlite3-sys 0.28.0, bundled SQLite before 3.54 (RUSTSEC-2026-0459).** The flaw needs a database file and a
`-wal` file that a less trusted party wrote. The app opens only its own databases, in its own data directory.
Someone who can write there already controls the wallet. **Not exploitable remotely; accepted.**

**E. rsa 0.9.10, Marvin timing attack (RUSTSEC-2023-0071).** The crate comes in through arti's tor-llcrypto,
tor-key-forge and ssh-key. The Marvin attack targets RSA private-key decryption with a chosen ciphertext. The arti
code we link only verifies Tor's RSA signatures (public-key operations). Cairnport's Tor mode uses a separate Tor
process and does not run arti's client (docs/TOR.md). **Not exploitable.**

**F. rustls 0.21.12, rustls-webpki 0.101.7, webpki-roots 0.25.4, sqlx 0.8.0 (8 advisories).**

- rustls 0.21 and webpki 0.101 come in only through sqlx-core's `runtime-tokio-rustls` feature. sqlx uses TLS
  only for network databases (Postgres, MySQL). The swap and Portwallet use SQLite files only, so this TLS code is
  never run.
- The sqlx 0.8.0 advisory (RUSTSEC-2024-0363) is about the Postgres and MySQL binary protocols, so SQLite is not
  affected.
- webpki-roots 0.25 also comes in through libp2p-websocket for `wss` dials. libp2p authenticates the peer with
  Noise against its peer ID, not with the TLS certificate, so a mis-trusted root cannot impersonate a seller.
- **Not exploitable.**

**G. Lockfile only, never compiled: h2 0.3.27, libp2p-gossipsub 0.47.0 (4), libp2p-quic 0.11.1, ring 0.16.20,
rkyv 0.7.46 (8 advisories).** `cargo tree --target all -i <crate> -e normal,build` prints nothing for each. They
are in `Cargo.lock` only because Cargo records optional dependencies of features we never enable. **Not compiled.**

## Result

None of the 33 is exploitable in the shipped configuration: Tor mode, SQLite only, and the stable toolchain. Group C
(clearnet DNS) is the only one reachable at all. It can crash the user's own app, and it goes away with libp2p
0.56. The scan kit counts these as triaged. A new advisory, or any change to a listed crate version, fails the scan
again.
