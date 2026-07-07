#!/usr/bin/env bash
# Environment for invoking the reputation ChainCode on the fabric-samples
# test-network. Use with:  source demo-env.sh
#
# Assumes fabric-samples is at ~/Desktop/fabric-samples and the network is up
# with channel "reputation-channel" (see DEMO.md).

export PATH=$HOME/Desktop/fabric-samples/bin:$PATH
export FABRIC_CFG_PATH=$HOME/Desktop/fabric-samples/config
TN=$HOME/Desktop/fabric-samples/test-network
cd "$TN" || return 1

export ORDERER_CA=$TN/organizations/ordererOrganizations/example.com/tlsca/tlsca.example.com-cert.pem
export ORG1_TLS=$TN/organizations/peerOrganizations/org1.example.com/peers/peer0.org1.example.com/tls/ca.crt
export ORG2_TLS=$TN/organizations/peerOrganizations/org2.example.com/peers/peer0.org2.example.com/tls/ca.crt

# Act as the Org1 admin.
export CORE_PEER_TLS_ENABLED=true
export CORE_PEER_LOCALMSPID=Org1MSP
export CORE_PEER_MSPCONFIGPATH=$TN/organizations/peerOrganizations/org1.example.com/users/Admin@org1.example.com/msp
export CORE_PEER_TLS_ROOTCERT_FILE=$ORG1_TLS
export CORE_PEER_ADDRESS=localhost:7051

echo "Environment ready. Peer CLI targets reputation-channel as Org1 admin."
