# Cairnport swap seller kit

Runs Cairnport's own VEY seller (Portwallet BTC -> VEY atomic swaps, fixed price) and Cairnport's
rendezvous point (where Portwallet finds sellers) on one Ubuntu server, Tor only. No Bitcoin node
is needed: the seller uses the same independent public Electrum servers over Tor as the app.

Needs: Ubuntu 24.04 or later, a VEY mainnet node with RPC on the same machine (default
`http://127.0.0.1:58089`, as on the Cairnport servers; else `VEY_NODE=http://127.0.0.1:PORT`), and
about 1 GB of disk. Free ports 9939, 8888, 8889, 9190 on loopback (the seed kit uses 9160-9161, the price node 9170-9172, the website 9182-9183).

## Get it

`cairnport-swap-seller-linux-x86_64.tar.gz` from a signed `portwallet-v*` release (named in the
release's signed `SHA256SUMS.txt`). It holds `cairnport-swap-seller`, `rendezvous-node`,
`veylorah-wallet-rpc` and this kit.

## Use

    tar xzf cairnport-swap-seller-linux-x86_64.tar.gz && cd cairnport-swap-seller
    sudo ./cairnport-seller.sh install --btc 0.00011   # fixed price, BTC per VEY
    sudo ./cairnport-seller.sh backup              # secrets to one file: copy it off, then shred it
    sudo ./cairnport-seller.sh address             # send the VEY to sell here

`install` prints the lines for `swap/portwallet/release-inputs/verified-sellers.txt` and
`rendezvous.txt`. The price stays fixed until you run `price --btc N` again (5 USD per VEY
with BTC at 46,000 USD is 5 / 46000 = 0.00011). Limits default to
0.0001-0.001 BTC per swap (`limits MIN MAX`).

The seller's coins sit in its own hot wallets on the server. Keep only what you are willing to
sell there; take BTC out with `cairnport-swap-seller withdraw-btc` (stop the service first).
