#!/usr/bin/env bash
# Manage the isolated Veylorah testnet (docker/compose.testnet.yml).
#   up        start all services (creates the internal network and test volumes)
#   isolation run the isolation checks and write evidence/isolation-*.txt
#   down      stop services, keep volumes (wallets and chain persist)
#   reset     stop services and delete ONLY this project's labelled test volumes
#   status    show services
# Wallet password: generated once into .secrets/wallet-password (git-ignored).
set -euo pipefail
cd "$(dirname "$0")/.."
COMPOSE=(docker compose -f docker/compose.testnet.yml)
PROJECT=cairnport-vey-testnet
mkdir -p evidence .secrets
chmod 700 .secrets
[[ -s .secrets/wallet-password ]] || head -c 24 /dev/urandom | base64 | tr -d '/+=' > .secrets/wallet-password
export WALLET_PASSWORD
WALLET_PASSWORD=$(cat .secrets/wallet-password)

isolation() {
  local out=evidence/isolation-$(date -u +%Y%m%dT%H%M%SZ).txt
  {
    echo "# Isolation evidence $(date -u +%FT%TZ)"
    echo "## Host view of the network"
    GATEWAY=$(docker network inspect ${PROJECT}_vey-isolated --format '{{(index .IPAM.Config 0).Gateway}}')
    GATEWAY=${GATEWAY:-172.31.250.1}
    docker network inspect ${PROJECT}_vey-isolated --format 'name={{.Name}} internal={{.Internal}} subnet={{(index .IPAM.Config 0).Subnet}} gateway_cfg={{(index .IPAM.Config 0).Gateway}}'
    for c in vey-node-a vey-node-b wallet-buyer wallet-seller wallet-arbitrator wallet-miner tester; do
      local id; id=$("${COMPOSE[@]}" ps -q "$c")
      echo "## $c"
      echo "networks: $(docker inspect "$id" --format '{{range $k,$v := .NetworkSettings.Networks}}{{$k}}={{$v.IPAddress}} {{end}}')"
      echo "published ports: $(docker inspect "$id" --format '{{json .HostConfig.PortBindings}}')"
      echo "routes:"; docker exec "$id" ip route | sed 's/^/  /'
      docker exec "$id" sh -c 'ip route | grep -q "^default" && echo "  DEFAULT ROUTE PRESENT: FAIL" || echo "  no default route: PASS"'
      docker exec "$id" sh -c 'ip -6 route | grep -q "^default" && echo "  IPv6 DEFAULT ROUTE PRESENT: FAIL" || echo "  no IPv6 default route: PASS"'
      # the probe tool must work, or an "unreachable" result means nothing
      if ! docker exec "$id" sh -c 'command -v nc >/dev/null && command -v getent >/dev/null'; then
        echo "  probe tools missing: FAIL"; continue
      fi
      # positive control: the other node must be reachable, proving nc itself works
      if docker exec "$id" nc -z -w 3 172.31.250.11 48081; then
        echo "  control connect 172.31.250.11:48081: reachable: PASS"
      else
        echo "  control connect 172.31.250.11:48081: unreachable (probe broken?): FAIL"
      fi
      # external and live-seed targets, plus the host's own bridge address (gateway)
      for target in 1.1.1.1:443 8.8.8.8:53 85.190.118.134:58080 85.190.118.82:58080 \
                    ${GATEWAY}:22 ${GATEWAY}:53 ${GATEWAY}:80 ${GATEWAY}:443 ${GATEWAY}:3128 ${GATEWAY}:8080 ${GATEWAY}:2375; do
        rc=0; docker exec "$id" nc -z -w 3 "${target%:*}" "${target#*:}" 2>/dev/null || rc=$?
        if [[ $rc -eq 0 ]]; then
          echo "  connect $target: REACHABLE: FAIL"
        elif [[ $rc -ge 125 ]]; then
          echo "  connect $target: docker exec error $rc: FAIL"
        else
          echo "  connect $target: unreachable: PASS"
        fi
      done
      docker exec "$id" sh -c 'getent hosts example.com >/dev/null 2>&1 && echo "  DNS resolves externally: FAIL" || echo "  external DNS lookup fails: PASS"'
    done
    echo "## Daemon view"
    "${COMPOSE[@]}" exec -T tester python3 /tests/isolation_daemon.py
  } | tee "$out"
  ! grep -q ": FAIL" "$out"
}

case "${1:-}" in
  up) "${COMPOSE[@]}" up -d ;;
  isolation) isolation ;;
  down) "${COMPOSE[@]}" down ;;
  status) "${COMPOSE[@]}" ps ;;
  reset)
    "${COMPOSE[@]}" down
    # Only volumes created by this compose project AND labelled as test data.
    docker volume ls -q --filter label=cairnport.test=true --filter label=com.docker.compose.project=$PROJECT | xargs -r docker volume rm ;;
  run) shift; "${COMPOSE[@]}" exec -T -e WALLET_PASSWORD -e SKIP_FUND tester python3 "$@" ;;
  *) sed -n '2,8p' "$0"; exit 2 ;;
esac
