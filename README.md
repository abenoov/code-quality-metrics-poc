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

src/         Python off-chain analysis module
  analyze.py         off-chain analysis module + local reference run (5.2);
                     its SHA-256 is the analyzerHash cited in Chapter 6 and
                     verified on-chain (kept byte-identical to chaincode/analyze.py)
  requirements.txt   radon==6.0.1 (A.3)
  result_*.json      recorded MetricRecords from the Chapter 6 evaluation

evaluation/  Chapter 6 evaluation artifacts
  synthetic/complex_module.py  Test Subject 3: synthetic low-quality module (6.2);
                               avgCC 11.14, SLOC 137, avgCBO 7.0, score 62.5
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
(contentHash `ace32a13…`, avgCC 2.93, avgCBO 3.44, reputationScore 100.0).

**2. Full Fabric deployment (Chaincode-as-a-Service).** During endorsement the
ChainCode shells out to `git`, Radon and the CBO/analyzer scripts, so it runs in
the tooling image built from `chaincode/Dockerfile` and is deployed as a
**Chaincode-as-a-Service** on the Hyperledger `fabric-samples` test-network. The
complete, verified end-to-end procedure — bring up the network, `deployCCAAS`,
then `SubmitMetrics` / `QueryByMetricRange` via the `peer` CLI — is documented in
**[DEMO.md](DEMO.md)**. It reproduces the same on-chain record shown above
(avgCC 2.93, numFunctions 582, reputationScore 100).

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
# 9f8c4ae579e37f751eac07d799a382ef1c1b57d4f18b6662af72962baa99167a
```

This digest must match the `analyzerHash` field of any record produced by this
version of the analysis script.
