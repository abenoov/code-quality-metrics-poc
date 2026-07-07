"""
Local-directory analysis driver -- evaluation helper (Chapter 6).

Applies the exact analysis pipeline of the off-chain module (src/analyze.py)
to a local directory instead of a remote Git repository. It is used to produce
the metric record for Test Subject 3, the synthetic low-quality module of
Section 6.2, which is a single local file rather than a published repository.

The script imports the metric functions from src/analyze.py unchanged, so the
computed values are byte-for-byte the values the off-chain module would
produce; only the repository-fetch step is skipped.

Usage:
    python analyze_local.py <directory> <developer_id> [project_name]
"""

import json
import os
import sys
from datetime import datetime, timezone

SRC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src")
sys.path.insert(0, SRC_DIR)

from analyze import (  # noqa: E402  (path setup must precede the import)
    cbo_subscale,
    cc_subscale,
    composite_score,
    compute_cbo,
    compute_cc,
    compute_content_hash,
    compute_sloc,
)


def compute_analyzer_hash() -> str:
    """SHA-256 of the reference analysis script (src/analyze.py)."""
    import hashlib

    script_path = os.path.join(SRC_DIR, "analyze.py")
    with open(script_path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(1)

    target_dir = os.path.abspath(sys.argv[1])
    developer_id = sys.argv[2]
    project_name = sys.argv[3] if len(sys.argv) > 3 else os.path.basename(target_dir)

    analyzer_hash = compute_analyzer_hash()

    print(f"[1/4] Computing content hash for {target_dir} ...")
    content_hash, py_files = compute_content_hash(target_dir)
    print(f"      Files analysed : {len(py_files)}")
    print(f"      Content SHA-256 : {content_hash}")

    print("[2/4] Cyclomatic Complexity (Radon) ...")
    cc_result = compute_cc(target_dir, py_files)

    print("[3/4] Source Lines of Code (Radon) ...")
    sloc_result = compute_sloc(target_dir, py_files)

    print("[4/4] Coupling Between Objects (AST) ...")
    cbo_result = compute_cbo(target_dir, py_files)

    cc_sub = cc_subscale(cc_result["avg_cc"])
    cbo_sub = cbo_subscale(cbo_result["avg_cbo"])
    rep_score = composite_score(cc_sub, cbo_sub)

    record = {
        "developerID": developer_id,
        "projectName": project_name,
        "commitRef": "local",
        "contentHash": content_hash,
        "analyzerHash": analyzer_hash,
        "numFilesAnalysed": len(py_files),
        "avgCC": cc_result["avg_cc"],
        "numFunctions": cc_result["num_functions"],
        "totalSLOC": sloc_result["total_sloc"],
        "totalLLOC": sloc_result["total_lloc"],
        "totalComments": sloc_result["total_comments"],
        "avgCBO": cbo_result["avg_cbo"],
        "numClasses": cbo_result["num_classes"],
        "ccSubscale": cc_sub,
        "cboSubscale": cbo_sub,
        "reputationScore": rep_score,
        "analysisTool": "radon 6.0.1 + custom-cbo-ast",
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }

    print("\n" + "=" * 60)
    print("  METRIC RECORD (local analysis, not submitted to ledger)")
    print("=" * 60)
    print(json.dumps(record, indent=2))
    print("=" * 60)

    out_path = os.path.join(
        os.path.dirname(os.path.abspath(__file__)),
        f"result_{project_name}_local.json",
    )
    with open(out_path, "w") as fh:
        json.dump(record, fh, indent=2)
    print(f"\nResult saved to: {out_path}")


if __name__ == "__main__":
    main()
