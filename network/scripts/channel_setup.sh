#!/usr/bin/env bash
#
# Create the channel and join both peers (Appendix A.6). Executed inside the CLI
# container: docker exec cli bash -c "scripts/channel_setup.sh"

set -euo pipefail

CHANNEL_NAME="reputation-channel"
ORDERER="orderer.reputation.com:7050"
ORDERER_CA=/opt/gopath/src/github.com/hyperledger/fabric/peer/crypto/ordererOrganizations/reputation.com/orderers/orderer.reputation.com/msp/tlscacerts/tlsca.reputation.com-cert.pem
CRYPTO=/opt/gopath/src/github.com/hyperledger/fabric/peer/crypto

setOrg1() {
  export CORE_PEER_LOCALMSPID=Org1MSP
  export CORE_PEER_ADDRESS=peer0.org1.reputation.com:7051
  export CORE_PEER_MSPCONFIGPATH=${CRYPTO}/peerOrganizations/org1.reputation.com/users/Admin@org1.reputation.com/msp
  export CORE_PEER_TLS_ROOTCERT_FILE=${CRYPTO}/peerOrganizations/org1.reputation.com/peers/peer0.org1.reputation.com/tls/ca.crt
}

setOrg2() {
  export CORE_PEER_LOCALMSPID=Org2MSP
  export CORE_PEER_ADDRESS=peer0.org2.reputation.com:9051
  export CORE_PEER_MSPCONFIGPATH=${CRYPTO}/peerOrganizations/org2.reputation.com/users/Admin@org2.reputation.com/msp
  export CORE_PEER_TLS_ROOTCERT_FILE=${CRYPTO}/peerOrganizations/org2.reputation.com/peers/peer0.org2.reputation.com/tls/ca.crt
}

echo "==> [1/4] Creating channel ${CHANNEL_NAME}"
setOrg1
peer channel create -o "${ORDERER}" -c "${CHANNEL_NAME}" \
  -f ./channel-artifacts/${CHANNEL_NAME}.tx \
  --outputBlock ./channel-artifacts/${CHANNEL_NAME}.block \
  --tls --cafile "${ORDERER_CA}"

echo "==> [2/4] Joining peer0.org1 to the channel"
setOrg1
peer channel join -b ./channel-artifacts/${CHANNEL_NAME}.block

echo "==> [3/4] Joining peer0.org2 to the channel"
setOrg2
peer channel join -b ./channel-artifacts/${CHANNEL_NAME}.block

echo "==> [4/4] Updating anchor peers"
setOrg1
peer channel update -o "${ORDERER}" -c "${CHANNEL_NAME}" \
  -f ./channel-artifacts/Org1MSPanchors.tx --tls --cafile "${ORDERER_CA}"
setOrg2
peer channel update -o "${ORDERER}" -c "${CHANNEL_NAME}" \
  -f ./channel-artifacts/Org2MSPanchors.tx --tls --cafile "${ORDERER_CA}"

echo "==> Channel ${CHANNEL_NAME} ready."
