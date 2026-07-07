# Evidence-Based Reputation System for Developers — Proof of Concept

Reference implementation accompanying the master's thesis *"Evidence-Based
Reputation System for Developers: Automating the Evaluation of Source Quality
Metrics"* (M. Abenoov, UNIPD/DEI, supervisor Prof. M. Migliardi), part of the
DESTINO project.

The system computes objective source-code quality metrics, anchors them
immutably on a Hyperledger Fabric ledger, and exposes them through a query API.
Its security rests on a **Technical Trust Chain**: Code → Static Analysis →
Content Hash → Blockchain Anchor, with multi-party endorsement as the defence
against fabricated metrics (Chapter 4).

## Repository layout (Appendix A.2)

```
chaincode/   Go ChainCode for Hyperledger Fabric v2.5
  main.go            ChainCode entry point (Section 5.3.1)
  chaincode.go       SmartContract: SubmitMetrics + 4 query functions (4.7.2, 5.3.2)
  metrics.go         content hash, radon/CBO invocation, scoring model (4.3.1, 4.5.3)
  types.go           MetricRecord state model (4.7.1)
  cbo.py             custom CBO AST traversal invoked by the ChainCode (5.3.2)
  META-INF/...       CouchDB index "indexMetrics" on avgCC/avgCBO/reputationScore (4.8.1)

network/     Docker Compose Fabric network (Section 5.4)
  crypto-config.yaml      cryptogen spec: 1 orderer + 2 peer orgs (5.4.2)
  configtx.yaml           channel/genesis config, AND endorsement, 10-tx blocks (4.6)
  docker-compose.yaml     orderer, 2 peers, 2 CouchDB, CLI on reputation_net (5.4.1)
  generate.sh             generate crypto material + channel artifacts (A.4)
  scripts/channel_setup.sh    create channel, join peers (A.6)
  scripts/deploy_chaincode.sh package/install/approve/commit ChainCode (A.7)

src/         Python analysis module and query interface
  analyze.py         off-chain analysis module + local reference run (5.2) — UNMODIFIED;
                     its SHA-256 is the analyzerHash cited in Chapter 6
  submit.py          submits the on-chain proposal (params only, no metrics) (5.2.8)
  app.py             Flask query interface, 3 REST endpoints (5.5, 4.8.3)
  requirements.txt   radon==6.0.1, flask==3.0.0, hfc (A.3)
  result_*.json      recorded MetricRecords from the Chapter 6 evaluation

config/      Fabric SDK connection profiles for Org1 and Org2 (A.8)

evaluation/  Chapter 6 evaluation artifacts
  synthetic/complex_module.py  Test Subject 3: synthetic low-quality module (6.2);
                               avgCC 11.67, SLOC 137, avgCBO 7.0, score 62.5
  analyze_local.py             applies the analyze.py pipeline to a local directory
  run_evaluation.py            reproduces Tests 1-4 (6.3) and reproducibility (6.4.1)
  result_complex_module_local.json  recorded MetricRecord for the synthetic module
```

## Three metrics (Section 4.5.2)

| Metric | Meaning | Tool |
|--------|---------|------|
| ACC  | Average Cyclomatic Complexity per function | radon `cc` |
| SLOC | Source Lines of Code (context, not scored)  | radon `raw` |
| ACBO | Average Coupling Between Objects per class  | custom AST (`cbo.py`) |

`ReputationScore = (ccSubscale + cboSubscale) / 2`, each subscale stepped at
the 5 / 10 / 15 thresholds (Section 4.5.3).

## Quick start

**1. Off-chain analysis only (no blockchain required):**

```bash
cd src
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
python analyze.py https://github.com/psf/requests v2.31.0 dev_psf requests
```

This reproduces the primary evaluation result of Section 6.3.1
(contentHash `ace32a13…`, avgCC 2.89, avgCBO 3.44, reputationScore 100.0).

**2. Full Fabric deployment** — requires Docker 24+, Docker Compose 2.20+,
Go 1.21, and the Fabric binaries (`cryptogen`, `configtxgen`, `peer`) on PATH.
Follow Appendix A:

```bash
cd network
./generate.sh                                          # A.4
docker-compose up -d                                   # A.5
docker exec cli bash -c "scripts/channel_setup.sh"     # A.6
docker exec cli bash -c "scripts/deploy_chaincode.sh"  # A.7

cd ../src
export FABRIC_CONNECTION_PROFILE=../config/connection-org1.json
python submit.py https://github.com/psf/requests v2.31.0 dev_psf requests  # A.8
python app.py                                          # A.9 (http://localhost:5000)
```

**3. Query the ledger** (Appendix A.9):

```bash
curl http://localhost:5000/developer/dev_psf/history
curl http://localhost:5000/developer/dev_psf/latest
curl -X POST http://localhost:5000/query \
  -H "Content-Type: application/json" \
  -d '{"maxCC": 5.0, "maxCBO": 6.0, "minScore": 70.0}'
```

## Reproducing the Chapter 6 evaluation

```bash
cd evaluation
../src/venv/bin/python run_evaluation.py
```

Re-runs Tests 1-4 of Section 6.3 and the reproducibility assessment of
Section 6.4.1 against the live repositories (network access required) and
checks every value against the figures reported in Chapter 6.

## Verifying the analyzer hash (Appendix A.11)

```bash
shasum -a 256 src/analyze.py
# e0d1d3151a00caa62492048bb5d9713729a8220c613cb7bd6241687236bdb2df
```

This digest must match the `analyzerHash` field of any record produced by this
version of the analysis script.
