#!/usr/bin/env bash
#
# Generate cryptographic material and channel artifacts (Appendix A.4).
#
# Runs `cryptogen` to produce MSP/TLS material for the orderer and the two peer
# organisations, then `configtxgen` to produce the orderer genesis block and the
# "reputation-channel" creation transaction. Requires the Fabric binaries
# (cryptogen, configtxgen) on PATH; install them with Fabric's install-fabric.sh.

set -euo pipefail
cd "$(dirname "$0")"

# configtxgen reads configtx.yaml from FABRIC_CFG_PATH.
export FABRIC_CFG_PATH="$(pwd)"

CHANNEL_NAME="reputation-channel"

echo "==> Cleaning previous artifacts"
rm -rf crypto-material channel-artifacts
mkdir -p channel-artifacts

echo "==> [1/3] Generating crypto material with cryptogen"
cryptogen generate --config=./crypto-config.yaml --output=crypto-material

echo "==> [2/3] Generating orderer genesis block"
configtxgen -profile OrdererGenesis -channelID system-channel \
  -outputBlock ./channel-artifacts/genesis.block

echo "==> [3/3] Generating channel creation transaction for ${CHANNEL_NAME}"
configtxgen -profile ReputationChannel -channelID "${CHANNEL_NAME}" \
  -outputCreateChannelTx ./channel-artifacts/${CHANNEL_NAME}.tx

# Anchor peer updates for each organisation.
configtxgen -profile ReputationChannel -channelID "${CHANNEL_NAME}" \
  -outputAnchorPeersUpdate ./channel-artifacts/Org1MSPanchors.tx -asOrg Org1MSP
configtxgen -profile ReputationChannel -channelID "${CHANNEL_NAME}" \
  -outputAnchorPeersUpdate ./channel-artifacts/Org2MSPanchors.tx -asOrg Org2MSP

echo "==> Done. Material in ./crypto-material, artifacts in ./channel-artifacts"
