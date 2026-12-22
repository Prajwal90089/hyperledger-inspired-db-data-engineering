#!/usr/bin/env bash
# Starts a 4-validator QBFT Besu network in Docker for DEVELOPMENT AND TEST SERVERS ONLY.
# Production uses the systemd setup in docs/install/README_BESU_NODES.md.
set -euo pipefail
cd "$(dirname "$0")"
IMAGE=${BESU_IMAGE:-hyperledger/besu:26.12.1}
NET=enhancex-besu
DIR=${BESU_DIR:-$PWD/network} # node keys and blockchain data
case "${1:-up}" in
down) docker rm -f besu1 besu2 besu3 besu4 >/dev/null 2>&1 || true; docker network rm $NET >/dev/null 2>&1 || true; rm -rf "$DIR"; exit ;;
up) ;;
*) echo "usage: $0 [up|down]"; exit 1 ;;
esac
if [ ! -f "$DIR/genesis.json" ]; then
  mkdir -p "$DIR/files"
  docker run --rm --user "$(id -u):$(id -g)" --entrypoint /opt/besu/bin/besu -v "$PWD/qbftConfigFile.json:/config.json:ro" -v "$DIR/files:/files" "$IMAGE" operator generate-blockchain-config \
    --config-file=/config.json --to=/files/out --private-key-file-name=key >/dev/null
  i=1
  for d in $(ls "$DIR/files/out/keys" | sort); do
    mkdir -p "$DIR/node$i"
    cp "$DIR/files/out/keys/$d"/key* "$DIR/node$i/"
    i=$((i + 1))
  done
  cp "$DIR/files/out/genesis.json" "$DIR/"
fi
docker network inspect $NET >/dev/null 2>&1 || docker network create --subnet 172.30.77.0/24 $NET >/dev/null
BOOT="enode://$(sed 's/^0x//' "$DIR/node1/key.pub")@172.30.77.11:30303"
for i in 1 2 3 4; do
  docker rm -f besu$i >/dev/null 2>&1 || true
  extra=(); [ $i -gt 1 ] && extra=(--bootnodes="$BOOT")
  docker run -d --restart "${BESU_RESTART:-no}" --user "$(id -u):$(id -g)" --name besu$i --network $NET --ip 172.30.77.1$i -p 127.0.0.1:$((8544 + i)):8545 \
    -e BESU_OPTS=-Xmx512m -v "$DIR:/net" "$IMAGE" \
    --data-path=/net/node$i --genesis-file=/net/genesis.json --p2p-host=172.30.77.1$i \
    --rpc-http-enabled --rpc-http-host=0.0.0.0 --rpc-http-api=ETH,NET,WEB3,QBFT \
    --host-allowlist='*' --min-gas-price=0 --profile=ENTERPRISE "${extra[@]}" >/dev/null
done
echo "Besu network starting: http://127.0.0.1:8545 to 8548"
