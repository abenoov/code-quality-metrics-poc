"""
Evidence-Based Reputation System -- Transaction Submission Client (Section 5.2.8).

This client performs the on-chain submission step of the off-chain analysis
module. Following the input-data-integrity design of Section 4.4.2, it submits
ONLY the submission parameters to the endorsing peers; it does NOT send any
pre-computed metric values. Each endorsing peer fetches the source code and
recomputes the content hash and metrics itself, and Fabric's endorsement policy
AND(Org1MSP.peer, Org2MSP.peer) requires both peers to produce an identical
result before the record is committed.

The only locally computed value sent in the proposal is the analyzer hash: the
SHA-256 digest of the analysis script analyze.py, which identifies the version
of the analysis algorithm (Sections 4.3.4, 5.2.4). analyze.py itself is left
unmodified so that its digest matches the analyzerHash recorded in Chapter 6.

Usage:
    python submit.py <repo_url> <commit_ref> <developer_id> [project_name]

Required environment variables (see Appendix A.8):
    FABRIC_CONNECTION_PROFILE   path to the connection profile JSON
    FABRIC_USER_CERT            enrolment signing certificate (optional, profile-based)
    FABRIC_USER_KEY             enrolment private key (optional, profile-based)
"""

import asyncio
import hashlib
import json
import os
import sys

try:
    from hfc.fabric import Client as FabricClient
except ImportError:  # pragma: no cover
    FabricClient = None

CONNECTION_PROFILE = os.getenv("FABRIC_CONNECTION_PROFILE", "../config/connection-org1.json")
CHANNEL_NAME = os.getenv("FABRIC_CHANNEL", "reputation-channel")
CHAINCODE_NAME = os.getenv("FABRIC_CHAINCODE", "reputation")
ORG_NAME = os.getenv("FABRIC_ORG", "org1.reputation.com")
USER_NAME = os.getenv("FABRIC_USER", "User1")

# Both endorsing peers, so the AND(Org1MSP.peer, Org2MSP.peer) policy is met and
# their independently computed read-write sets are compared (Section 5.6.1).
ENDORSING_PEERS = os.getenv(
    "FABRIC_PEERS", "peer0.org1.reputation.com,peer0.org2.reputation.com"
).split(",")


def compute_analyzer_hash(script="analyze.py") -> str:
    """SHA-256 of the analysis script, identifying the algorithm version."""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), script)
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def submit(repo_url, commit_ref, developer_id, project_name):
    if FabricClient is None:
        raise RuntimeError("Fabric Python SDK (hfc) not installed. Run: pip install hfc")

    analyzer_hash = compute_analyzer_hash()
    print(f"[1/2] analyzerHash = {analyzer_hash}")
    print(f"[2/2] Submitting proposal to peers: {', '.join(ENDORSING_PEERS)}")

    client = FabricClient(net_profile=CONNECTION_PROFILE)
    user = client.get_user(ORG_NAME, USER_NAME)

    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        # No pre-computed metrics in args: the ChainCode computes them itself.
        response = loop.run_until_complete(
            client.chaincode_invoke(
                requestor=user,
                channel_name=CHANNEL_NAME,
                peers=ENDORSING_PEERS,
                cc_name=CHAINCODE_NAME,
                fcn="SubmitMetrics",
                args=[repo_url, commit_ref, developer_id, project_name, analyzer_hash],
                wait_for_event=True,
            )
        )
    finally:
        loop.close()

    print("\nCommitted MetricRecord:")
    try:
        print(json.dumps(json.loads(response), indent=2))
    except (ValueError, TypeError):
        print(response)


def main():
    if len(sys.argv) < 4:
        print(__doc__)
        sys.exit(1)
    repo_url = sys.argv[1]
    commit_ref = sys.argv[2]
    developer_id = sys.argv[3]
    project_name = sys.argv[4] if len(sys.argv) > 4 else repo_url.rstrip("/").split("/")[-1]
    submit(repo_url, commit_ref, developer_id, project_name)


if __name__ == "__main__":
    main()
