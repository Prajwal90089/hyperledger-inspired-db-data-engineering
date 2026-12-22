#!/usr/bin/env bash
# Starts a 4-validator QBFT Besu network in Docker for DEVELOPMENT AND TESTS ONLY.
# Production uses the systemd setup in docs/install/README_BESU_NODES.md.
set -euo pipefail
cd "$(dirname "$0")"
IMAGE=${BESU_IMAGE:-hyperledger/besu:26.12.1}
NET=enhancex-besu
case "${1:-up}" in
down) docker rm -f besu1 besu2 besu3 besu4 >/dev/null 2>&1 || true; docker network rm $NET >/dev/null 2>&1 || true; rm -rf network; exit ;;
up) ;;
*) echo "usage: $0 [up|down]"; exit 1 ;;
esac
if [ ! -d network ]; then
  mkdir -p network/files
  docker run --rm --user "$(id -u):$(id -g)" --entrypoint /opt/besu/bin/besu -v "$PWD:/cfg" "$IMAGE" operator generate-blockchain-config \
    --config-file=/cfg/qbftConfigFile.json --to=/cfg/network/files/out --private-key-file-name=key >/dev/null
  i=1
  for d in $(ls network/files/out/keys | sort); do
    mkdir -p network/node$i
    cp network/files/out/keys/"$d"/key* network/node$i/
    i=$((i + 1))
  done
  cp network/files/out/genesis.json network/
fi
docker network inspect $NET >/dev/null 2>&1 || docker network create --subnet 172.30.77.0/24 $NET >/dev/null
BOOT="enode://$(sed 's/^0x//' network/node1/key.pub)@172.30.77.11:30303"
for i in 1 2 3 4; do
  docker rm -f besu$i >/dev/null 2>&1 || true
  extra=(); [ $i -gt 1 ] && extra=(--bootnodes="$BOOT")
  docker run -d --user "$(id -u):$(id -g)" --name besu$i --network $NET --ip 172.30.77.1$i -p 127.0.0.1:$((8544 + i)):8545 \
    -e BESU_OPTS=-Xmx512m -v "$PWD/network:/net" "$IMAGE" \
    --data-path=/net/node$i --genesis-file=/net/genesis.json --p2p-host=172.30.77.1$i \
    --rpc-http-enabled --rpc-http-host=0.0.0.0 --rpc-http-api=ETH,NET,WEB3,QBFT \
    --host-allowlist='*' --min-gas-price=0 --profile=ENTERPRISE "${extra[@]}" >/dev/null
done
echo "Besu dev network starting: http://127.0.0.1:8545 to 8548"
