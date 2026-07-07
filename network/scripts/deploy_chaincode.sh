#!/usr/bin/env bash
#
# Package, install, approve and commit the reputation ChainCode using the
# Fabric v2.x lifecycle (Appendix A.7 / Section 5.3.4). Executed inside the CLI
# container: docker exec cli bash -c "scripts/deploy_chaincode.sh"
#
# Endorsement policy: AND('Org1MSP.peer','Org2MSP.peer') (Section 4.6.3).

set -euo pipefail

CHANNEL_NAME="reputation-channel"
CC_NAME="reputation"
CC_VERSION="1.0"
CC_SEQUENCE="1"
CC_LABEL="reputation_1.0"
CC_PATH="/opt/gopath/src/chaincode"
POLICY="AND('Org1MSP.peer','Org2MSP.peer')"

ORDERER="orderer.reputation.com:7050"
ORDERER_CA=/opt/gopath/src/github.com/hyperledger/fabric/peer/crypto/ordererOrganizations/reputation.com/orderers/orderer.reputation.com/msp/tlscacerts/tlsca.reputation.com-cert.pem
CRYPTO=/opt/gopath/src/github.com/hyperledger/fabric/peer/crypto

ORG1_TLS=${CRYPTO}/peerOrganizations/org1.reputation.com/peers/peer0.org1.reputation.com/tls/ca.crt
ORG2_TLS=${CRYPTO}/peerOrganizations/org2.reputation.com/peers/peer0.org2.reputation.com/tls/ca.crt

setOrg1() {
  export CORE_PEER_LOCALMSPID=Org1MSP
  export CORE_PEER_ADDRESS=peer0.org1.reputation.com:7051
  export CORE_PEER_MSPCONFIGPATH=${CRYPTO}/peerOrganizations/org1.reputation.com/users/Admin@org1.reputation.com/msp
  export CORE_PEER_TLS_ROOTCERT_FILE=${ORG1_TLS}
}

setOrg2() {
  export CORE_PEER_LOCALMSPID=Org2MSP
  export CORE_PEER_ADDRESS=peer0.org2.reputation.com:9051
  export CORE_PEER_MSPCONFIGPATH=${CRYPTO}/peerOrganizations/org2.reputation.com/users/Admin@org2.reputation.com/msp
  export CORE_PEER_TLS_ROOTCERT_FILE=${ORG2_TLS}
}

echo "==> [1/5] Packaging ChainCode"
peer lifecycle chaincode package reputation.tar.gz \
  --path "${CC_PATH}" --lang golang --label "${CC_LABEL}"

echo "==> [2/5] Installing on peer0.org1 and peer0.org2"
setOrg1; peer lifecycle chaincode install reputation.tar.gz
setOrg2; peer lifecycle chaincode install reputation.tar.gz

PACKAGE_ID=$(peer lifecycle chaincode queryinstalled | sed -n "s/^Package ID: \(${CC_LABEL}:[a-f0-9]*\),.*/\1/p" | head -n1)
echo "    Package ID: ${PACKAGE_ID}"

echo "==> [3/5] Approving for Org1 and Org2"
setOrg1
peer lifecycle chaincode approveformyorg -o "${ORDERER}" --tls --cafile "${ORDERER_CA}" \
  --channelID "${CHANNEL_NAME}" --name "${CC_NAME}" --version "${CC_VERSION}" \
  --sequence "${CC_SEQUENCE}" --package-id "${PACKAGE_ID}" \
  --signature-policy "${POLICY}"
setOrg2
peer lifecycle chaincode approveformyorg -o "${ORDERER}" --tls --cafile "${ORDERER_CA}" \
  --channelID "${CHANNEL_NAME}" --name "${CC_NAME}" --version "${CC_VERSION}" \
  --sequence "${CC_SEQUENCE}" --package-id "${PACKAGE_ID}" \
  --signature-policy "${POLICY}"

echo "==> [4/5] Checking commit readiness"
setOrg1
peer lifecycle chaincode checkcommitreadiness \
  --channelID "${CHANNEL_NAME}" --name "${CC_NAME}" --version "${CC_VERSION}" \
  --sequence "${CC_SEQUENCE}" --signature-policy "${POLICY}" --output json

echo "==> [5/5] Committing ChainCode definition"
setOrg1
peer lifecycle chaincode commit -o "${ORDERER}" --tls --cafile "${ORDERER_CA}" \
  --channelID "${CHANNEL_NAME}" --name "${CC_NAME}" --version "${CC_VERSION}" \
  --sequence "${CC_SEQUENCE}" --signature-policy "${POLICY}" \
  --peerAddresses peer0.org1.reputation.com:7051 --tlsRootCertFiles "${ORG1_TLS}" \
  --peerAddresses peer0.org2.reputation.com:9051 --tlsRootCertFiles "${ORG2_TLS}"

echo "==> ChainCode '${CC_NAME}' committed on '${CHANNEL_NAME}' with policy ${POLICY}"
