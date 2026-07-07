# Running the PoC (fabric-samples test-network + CCaaS)

Verified working end-to-end on 2026-07-07 (with the corrected CC counting and the
on-chain analyzerHash verification). This is the practical, verified way to run
the proof of concept on macOS / Docker Desktop. Because the ChainCode shells out
to `git` and Radon during endorsement, it is deployed as a
**Chaincode-as-a-Service (CCaaS)** on Hyperledger's `fabric-samples` test-network,
using the tooling image built from `chaincode/Dockerfile`.

The contract logic, metrics, dual-hash and multi-party endorsement are identical
to the thesis; only the way the ChainCode process is launched differs.

## Prerequisites (one-time)

1. **Docker Desktop** running, with the **containerd image store OFF**.
   Check: `docker info | grep "Storage Driver"` must print `overlay2`.
   If it prints `overlayfs`, disable it (Settings -> General ->
   "Use containerd for pulling and storing images", uncheck, Apply & Restart).
2. **fabric-samples** at `~/Desktop/fabric-samples` (binaries in `bin/`).
3. **Go** and **Docker** on PATH.

## Step 1 - Fabric images (only if `docker images | grep fabric` is empty)

```bash
for img in fabric-peer fabric-orderer fabric-tools fabric-ccenv fabric-baseos; do
  docker pull hyperledger/$img:2.5.15
  docker tag hyperledger/$img:2.5.15 hyperledger/$img:latest
  docker tag hyperledger/$img:2.5.15 hyperledger/$img:2.5
done
docker pull couchdb:3.4.2
```

## Step 2 - Bring up the network + channel

```bash
cd ~/Desktop/fabric-samples/test-network
./network.sh down                       # clean any previous state
./network.sh up createChannel -c reputation-channel -s couchdb
```

## Step 3 - Deploy the ChainCode as a service

```bash
./network.sh deployCCAAS \
  -ccn reputation \
  -ccp ~/Desktop/code-quality-metrics-poc/chaincode \
  -ccep "AND('Org1MSP.peer','Org2MSP.peer')" \
  -c reputation-channel
```

This builds `reputation_ccaas_image` (Go server + git + Radon 6.0.1) and starts
two ChainCode containers: `peer0org1_reputation_ccaas`, `peer0org2_reputation_ccaas`.

## Step 4 - Submit metrics (both peers fetch the repo and recompute)

```bash
cd ~/Desktop/code-quality-metrics-poc
source demo-env.sh

peer chaincode invoke -o localhost:7050 --ordererTLSHostnameOverride orderer.example.com \
  --tls --cafile "$ORDERER_CA" \
  -C reputation-channel -n reputation \
  --peerAddresses localhost:7051 --tlsRootCertFiles "$ORG1_TLS" \
  --peerAddresses localhost:9051 --tlsRootCertFiles "$ORG2_TLS" \
  --waitForEvent \
  -c '{"function":"SubmitMetrics","Args":["https://github.com/encode/starlette","0.37.2","dev-001","starlette","9f8c4ae579e37f751eac07d799a382ef1c1b57d4f18b6662af72962baa99167a"]}'
```

Expected (matches Chapter 6): `status:200`, contentHash `b7824684...`,
avgCC 2.87, totalSLOC 13232, avgCBO 4.10, reputationScore 100.

## Step 5 - Query the ledger

```bash
# developer history
peer chaincode query -C reputation-channel -n reputation \
  -c '{"function":"QueryDeveloperHistory","Args":["dev-001"]}'

# rich query over CouchDB by metric range (maxCC, maxCBO, minScore)
peer chaincode query -C reputation-channel -n reputation \
  -c '{"function":"QueryByMetricRange","Args":["5.0","6.0","70.0"]}'
```

CouchDB UI: http://localhost:5984/_utils (admin / adminpw).

## Tear down

```bash
cd ~/Desktop/fabric-samples/test-network
./network.sh down
docker rm -f peer0org1_reputation_ccaas peer0org2_reputation_ccaas 2>/dev/null
```
