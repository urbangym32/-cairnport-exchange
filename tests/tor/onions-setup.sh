#!/usr/bin/env bash
# Publishes the test onion services on the private Tor client (they are ephemeral: run again after Tor restarts)
# and writes them to $TORTEST/onions.txt as: seller vey-node electrum vey-node-restricted
# (seller 9939 -> 127.0.0.1:9939, VEY node 48081 and restricted RPC 48089, Electrum 60401 on 198.51.100.10).
# Also points the test seller's config (torswap/alice/config.toml) at the new addresses.
set -euo pipefail
T=$(cd "$(dirname "$0")" && pwd)
W=${TORTEST:-/home/claude/torswap}
SO=$(python3 -I "$T/onion.py" 9939 127.0.0.1:9939)
VO=$(python3 -I "$T/onion.py" 48081 198.51.100.10:48081)
EO=$(python3 -I "$T/onion.py" 60401 198.51.100.10:60401)
VR=$(python3 -I "$T/onion.py" 48089 198.51.100.10:48089)
echo "$SO $VO $EO $VR" > "$W/onions.txt"
if [ -f "$W/alice/config.toml" ]; then
  sed -i -E "s#/onion3/[a-z2-7]{56}:9939#/onion3/${SO%.onion}:9939#; s#tcp://[a-z2-7]{56}\.onion:60401#tcp://$EO:60401#; s#http://[a-z2-7]{56}\.onion:48081#http://$VO:48081#" "$W/alice/config.toml"
fi
cat "$W/onions.txt"
