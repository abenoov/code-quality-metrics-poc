"""
Evidence-Based Reputation System -- Query Interface (Section 5.5).

A lightweight Flask application that wraps the read-only ChainCode query
functions behind the three REST endpoints specified in Section 4.8.3 and
documented in Appendix A.9:

    GET  /developer/<developerID>/history   -> QueryDeveloperHistory
    GET  /developer/<developerID>/latest    -> most recent record for a developer
    POST /query                             -> QueryByMetricRange (threshold filter)

The interface communicates with the Fabric network through the Hyperledger
Fabric Python SDK (hfc). Query transactions are read-only and are evaluated by a
single peer, so they complete in one round-trip without endorsement.

Run:
    python app.py
Listens on http://localhost:5000
"""

import asyncio
import json
import os

from flask import Flask, jsonify, request

try:
    from hfc.fabric import Client as FabricClient
except ImportError:  # pragma: no cover - SDK is an optional runtime dependency
    FabricClient = None

# --- Configuration ----------------------------------------------------------

CONNECTION_PROFILE = os.getenv("FABRIC_CONNECTION_PROFILE", "../config/connection-org1.json")
CHANNEL_NAME = os.getenv("FABRIC_CHANNEL", "reputation-channel")
CHAINCODE_NAME = os.getenv("FABRIC_CHAINCODE", "reputation")
ORG_NAME = os.getenv("FABRIC_ORG", "org1.reputation.com")
USER_NAME = os.getenv("FABRIC_USER", "User1")
PEER_NAME = os.getenv("FABRIC_PEER", "peer0.org1.reputation.com")

app = Flask(__name__)


# --- Fabric SDK helpers -----------------------------------------------------

def _get_client():
    """Instantiate a Fabric SDK client from the connection profile."""
    if FabricClient is None:
        raise RuntimeError(
            "Hyperledger Fabric Python SDK (hfc) is not installed. "
            "Install it with: pip install hfc"
        )
    return FabricClient(net_profile=CONNECTION_PROFILE)


def _evaluate(fcn, args):
    """Run a read-only ChainCode query and return the decoded JSON payload."""
    client = _get_client()
    user = client.get_user(ORG_NAME, USER_NAME)

    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        response = loop.run_until_complete(
            client.chaincode_query(
                requestor=user,
                channel_name=CHANNEL_NAME,
                peers=[PEER_NAME],
                cc_name=CHAINCODE_NAME,
                fcn=fcn,
                args=args,
            )
        )
    finally:
        loop.close()

    if not response:
        return []
    return json.loads(response)


# --- REST endpoints ---------------------------------------------------------

@app.get("/developer/<developer_id>/history")
def developer_history(developer_id):
    """Return all metric records for a developer (Section 4.8.3)."""
    try:
        records = _evaluate("QueryDeveloperHistory", [developer_id])
        return jsonify(records or []), 200
    except Exception as exc:  # noqa: BLE001 - surface a structured error
        return jsonify({"error": str(exc)}), 500


@app.get("/developer/<developer_id>/latest")
def developer_latest(developer_id):
    """Return the most recent metric record for a developer (Section 5.5)."""
    try:
        records = _evaluate("QueryDeveloperHistory", [developer_id]) or []
        if not records:
            return jsonify({"error": f"no records for developer {developer_id}"}), 404
        latest = sorted(records, key=lambda r: r.get("timestamp", ""), reverse=True)[0]
        return jsonify(latest), 200
    except Exception as exc:  # noqa: BLE001
        return jsonify({"error": str(exc)}), 500


@app.post("/query")
def query_by_range():
    """Filter developers by metric thresholds (Sections 4.8.2, 5.5)."""
    body = request.get_json(silent=True) or {}
    max_cc = float(body.get("maxCC", 1e9))      # default: no upper limit
    max_cbo = float(body.get("maxCBO", 1e9))    # default: no upper limit
    min_score = float(body.get("minScore", 0))  # default: 0
    try:
        records = _evaluate(
            "QueryByMetricRange",
            [str(max_cc), str(max_cbo), str(min_score)],
        )
        return jsonify(records or []), 200
    except Exception as exc:  # noqa: BLE001
        return jsonify({"error": str(exc)}), 500


@app.get("/health")
def health():
    return jsonify({"status": "ok", "channel": CHANNEL_NAME, "chaincode": CHAINCODE_NAME}), 200


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
