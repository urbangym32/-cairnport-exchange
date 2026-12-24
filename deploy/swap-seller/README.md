# Cairnport swap seller kit

Runs Cairnport's own VEY seller (Portwallet BTC -> VEY atomic swaps, fixed price) and Cairnport's
rendezvous point (where Portwallet finds sellers) on one Ubuntu server, Tor only. No Bitcoin node
is needed: the seller uses the same independent public Electrum servers over Tor as the app.

Needs: Ubuntu 24.04 or later, a VEY mainnet node with RPC on the same machine (default
`http://127.0.0.1:58089`, as on the Cairnport servers; else `VEY_NODE=http://127.0.0.1:PORT`), and
about 1 GB of disk. Free ports 9939, 8888, 8889, 9160 on loopback.

## Get it

`cairnport-swap-seller-linux-x86_64.tar.gz` from a signed `portwallet-v*` release (named in the
release's signed `SHA256SUMS.txt`). It holds `cairnport-swap-seller`, `rendezvous-node`,
`veylorah-wallet-rpc` and this kit.

## Use

    tar xzf cairnport-swap-seller-linux-x86_64.tar.gz && cd cairnport-swap-seller
    sudo ./cairnport-seller.sh install --usd 5     # or --btc 0.00005 (BTC per VEY)
    sudo ./cairnport-seller.sh backup              # write the seeds down, offline
    sudo ./cairnport-seller.sh address             # send the VEY to sell here

`install` prints the lines for `swap/portwallet/release-inputs/verified-sellers.txt` and
`rendezvous.txt`. `--usd` reads BTC/USD from the Cairnport price node on the same server
(`127.0.0.1:8078`) once; the price stays fixed until you run `price` again. Limits default to
0.0001-0.001 BTC per swap (`limits MIN MAX`).

The seller's coins sit in its own hot wallets on the server. Keep only what you are willing to
sell there; take BTC out with `cairnport-swap-seller withdraw-btc` (stop the service first).
