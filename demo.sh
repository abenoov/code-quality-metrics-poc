#!/usr/bin/env bash
#
# One-command demo runner for the Evidence-Based Reputation PoC on the
# Hyperledger fabric-samples test-network (see DEMO.md for the manual steps).
#
# Usage:
#   ./demo.sh up        bring up the network, channel and deploy the ChainCode (CCaaS)
#   ./demo.sh submit    submit metrics for starlette 0.37.2 (analyzerHash auto-computed)
#   ./demo.sh query     read the record back (history + CouchDB range query)
#   ./demo.sh negtest   submit a wrong analyzerHash — endorsement must be rejected
#   ./demo.sh down      tear the network down and remove the ChainCode containers
#   ./demo.sh clean     empty the run-output/ results folder
#   ./demo.sh all       up + submit + query + negtest, in order
#
# Every run writes its results to run-output/ and that folder is emptied at the
# start of each `up`, so it always shows only the current run.
#
# Override the fabric-samples location if needed:  FABRIC_SAMPLES=/path ./demo.sh up
# submit takes optional args:  ./demo.sh submit <repoURL> <commitRef> <devID> <project>

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
FABRIC_SAMPLES="${FABRIC_SAMPLES:-$HOME/Desktop/fabric-samples}"
TN="$FABRIC_SAMPLES/test-network"
CHANNEL="reputation-channel"
CC="reputation"
OUT="$REPO/run-output"          # results of the current run land here

# Load the Org1-admin peer-CLI environment (PATH, TLS certs, MSP). Reuses demo-env.sh.
env_up() { source "$REPO/demo-env.sh" >/dev/null; mkdir -p "$OUT"; }

# peer chaincode invoke against both endorsing peers with the full TLS options.
# `set -x` in a subshell echoes the exact command (with resolved args) before it
# runs, so the real work is visible even though you only typed a short alias.
invoke() {
  ( set -x
    peer chaincode invoke \
      -o localhost:7050 --ordererTLSHostnameOverride orderer.example.com \
      --tls --cafile "$ORDERER_CA" \
      -C "$CHANNEL" -n "$CC" \
      --peerAddresses localhost:7051 --tlsRootCertFiles "$ORG1_TLS" \
      --peerAddresses localhost:9051 --tlsRootCertFiles "$ORG2_TLS" \
      --waitForEvent -c "$1" ) 2>&1
}

# Print a one-line human summary of a JSON array of MetricRecords.
summarize() {   # $1 = json array   $2 = label
  python3 - "$2" "$1" <<'PY'
import sys, json
label, raw = sys.argv[1], sys.argv[2]
try:
    a = json.loads(raw)
except Exception:
    a = []
items = ", ".join(f"{r.get('projectName')}@{r.get('commitRef')} (score {r.get('reputationScore')})" for r in a)
print(f">> {label}: {len(a)} record(s)" + (f" -- {items}" if items else ""))
PY
}

case "${1:-help}" in
  up)
    rm -rf "$OUT" && mkdir -p "$OUT"        # fresh results folder for this run
    echo ">> cleared run-output/"
    cd "$TN"
    ./network.sh down >/dev/null 2>&1 || true
    docker rm -f peer0org1_reputation_ccaas peer0org2_reputation_ccaas >/dev/null 2>&1 || true
    ./network.sh up createChannel -c "$CHANNEL" -s couchdb
    ./network.sh deployCCAAS -ccn "$CC" -ccp "$REPO/chaincode" \
      -ccep "AND('Org1MSP.peer','Org2MSP.peer')" -c "$CHANNEL"
    echo ">> network up and ChainCode deployed. Next: ./demo.sh submit"
    ;;

  submit)
    env_up
    AH="$(shasum -a 256 "$REPO/src/analyze.py" | awk '{print $1}')"
    echo ">> analyzerHash (SHA-256 of src/analyze.py) = $AH"

    # Submit one project: url ref developer project
    do_submit() {
      echo
      echo ">> submitting $4 $2 as developer $3 (both peers fetch it and recompute) ..."
      local args="{\"function\":\"SubmitMetrics\",\"Args\":[\"$1\",\"$2\",\"$3\",\"$4\",\"$AH\"]}"
      local out; out="$(invoke "$args")"
      echo "$out"
      echo "$out" > "$OUT/submit_$4_$2.log"
      printf '%s' "$out" | python3 -c "import sys,json,re; s=sys.stdin.read(); m=re.search(r'payload:(\"(?:[^\"\\\\]|\\\\.)*\")', s, re.S); print(json.dumps(json.loads(json.loads(m.group(1))),indent=2)) if m else sys.exit(0)" > "$OUT/record_$4_$2.json" 2>/dev/null || true
    }

    if [ -n "${2:-}" ]; then
      # custom single submission: ./demo.sh submit <url> <ref> <dev> <project>
      do_submit "$2" "${3:-0.37.2}" "${4:-dev-001}" "${5:-project}"
    else
      # default demonstration set: two well-maintained projects (high score)
      # plus one deliberately low-quality module (score 62.5), each under its own
      # developer. This makes the two queries below tell the full story: the
      # quality filter keeps the good ones and excludes the bad one.
      do_submit https://github.com/encode/starlette                0.37.2 dev-001 starlette
      do_submit https://github.com/paramiko/paramiko               3.4.0  dev-002 paramiko
      do_submit https://github.com/abenoov/synthetic-lowquality-module v1.0 dev-003 lowquality
    fi
    echo
    echo ">> saved records + logs to run-output/ . Next: ./demo.sh query"
    ;;

  query)
    env_up
    dev="${2:-dev-001}"
    echo "=================================================================="
    echo " QUERY 1 - history of ONE developer ($dev)"
    echo "   'give me everything this developer has ever submitted'"
    echo "=================================================================="
    q1="{\"function\":\"QueryDeveloperHistory\",\"Args\":[\"$dev\"]}"
    echo "+ peer chaincode query -C $CHANNEL -n $CC -c '$q1'"
    h_raw="$(peer chaincode query -C "$CHANNEL" -n "$CC" -c "$q1")"
    printf '%s' "$h_raw" | python3 -m json.tool 2>/dev/null | tee "$OUT/records_by_developer.json"
    summarize "$h_raw" "developer $dev has"
    echo
    echo "=================================================================="
    echo " QUERY 2 - ALL projects that pass the quality filter (any developer)"
    echo "   filter: avgCC<=5, avgCBO<=6, score>=70"
    echo "=================================================================="
    q2='{"function":"QueryByMetricRange","Args":["5.0","6.0","70.0"]}'
    echo "+ peer chaincode query -C $CHANNEL -n $CC -c '$q2'"
    r_raw="$(peer chaincode query -C "$CHANNEL" -n "$CC" -c "$q2")"
    printf '%s' "$r_raw" | python3 -m json.tool 2>/dev/null | tee "$OUT/records_passing_quality_filter.json"
    summarize "$r_raw" "quality filter matched"
    echo
    echo ">> saved run-output/records_by_developer.json and records_passing_quality_filter.json"
    ;;

  negtest)
    env_up
    echo ">> submitting a WRONG analyzerHash (all zeros) — expecting rejection"
    out="$(invoke '{"function":"SubmitMetrics","Args":["https://github.com/encode/starlette","0.37.2","dev-x","starlette","0000000000000000000000000000000000000000000000000000000000000000"]}')"
    echo "$out"
    echo "$out" > "$OUT/negtest.log"
    echo ">> saved run-output/negtest.log"
    ;;

  down)
    cd "$TN"
    ./network.sh down
    docker rm -f peer0org1_reputation_ccaas peer0org2_reputation_ccaas 2>/dev/null || true
    ;;

  clean)
    rm -rf "$OUT" && mkdir -p "$OUT"
    echo ">> run-output/ emptied"
    ;;

  all)
    "$REPO/demo.sh" up && "$REPO/demo.sh" submit && "$REPO/demo.sh" query && "$REPO/demo.sh" negtest
    ;;

  *)
    echo "usage: ./demo.sh {up|submit|query|negtest|down|clean|all}"
    ;;
esac
