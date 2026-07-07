"""
Chapter 6 evaluation reproduction script.

Re-executes the functional validation tests of Section 6.3 and the
reproducibility assessment of Section 6.4.1 against the same test subjects,
using the unmodified analysis functions of src/analyze.py:

    Test 1 (6.3.1)  content hash and metric computation on requests v2.31.0
    Test 2 (6.3.2)  distinct hashes across versions (v2.29.0 vs v2.31.0)
    Test 3 (6.3.3)  metric range query over three metric records
    Test 4 (6.3.4)  content hash changes when one source file is modified
    Repro  (6.4.1)  three consecutive runs produce identical results

Tests 1, 2 and 4 clone public repositories and therefore need network access.
Run:
    python run_evaluation.py
"""

import os
import shutil
import sys
import tempfile

SRC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src")
sys.path.insert(0, SRC_DIR)

from analyze import (  # noqa: E402
    cbo_subscale,
    cc_subscale,
    composite_score,
    compute_cbo,
    compute_cc,
    compute_content_hash,
    compute_sloc,
    fetch_repo,
)

# Reference values reported in Chapter 6.
EXPECTED_HASH_2310 = "ace32a131486854e0b476212aafe8d52a91a470c21b323ece00bfa67b3678c9c"
EXPECTED_HASH_2290_PREFIX = "f54145ea5e97d3b4"

PASSED, FAILED = [], []


def check(label, condition, detail=""):
    status = "PASS" if condition else "FAIL"
    (PASSED if condition else FAILED).append(label)
    print(f"  [{status}] {label}" + (f" -- {detail}" if detail else ""))


def analyse_repo(repo_url, commit_ref):
    """Clone and analyse a repository, returning the full metric set."""
    tmpdir = tempfile.mkdtemp(prefix="eval_")
    repo_dir = os.path.join(tmpdir, "repo")
    try:
        fetch_repo(repo_url, commit_ref, repo_dir)
        content_hash, py_files = compute_content_hash(repo_dir)
        cc = compute_cc(repo_dir, py_files)
        sloc = compute_sloc(repo_dir, py_files)
        cbo = compute_cbo(repo_dir, py_files)
        return {
            "contentHash": content_hash,
            "numFiles": len(py_files),
            "avgCC": cc["avg_cc"],
            "numFunctions": cc["num_functions"],
            "totalSLOC": sloc["total_sloc"],
            "avgCBO": cbo["avg_cbo"],
            "score": composite_score(cc_subscale(cc["avg_cc"]), cbo_subscale(cbo["avg_cbo"])),
        }
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def test_1():
    print("\nTest 1 (6.3.1): content hash and metrics, requests v2.31.0")
    r = analyse_repo("https://github.com/psf/requests", "v2.31.0")
    check("contentHash matches Chapter 6", r["contentHash"] == EXPECTED_HASH_2310, r["contentHash"][:16] + "...")
    check("numFilesAnalysed = 35", r["numFiles"] == 35, str(r["numFiles"]))
    check("avgCC = 2.93", r["avgCC"] == 2.93, str(r["avgCC"]))
    check("totalSLOC = 6791", r["totalSLOC"] == 6791, str(r["totalSLOC"]))
    check("avgCBO = 3.44", r["avgCBO"] == 3.44, str(r["avgCBO"]))
    check("reputationScore = 100.0", r["score"] == 100.0, str(r["score"]))
    return r


def test_2(r_2310):
    print("\nTest 2 (6.3.2): distinct hashes across versions")
    r_2290 = analyse_repo("https://github.com/psf/requests", "v2.29.0")
    check(
        "v2.29.0 hash starts with " + EXPECTED_HASH_2290_PREFIX,
        r_2290["contentHash"].startswith(EXPECTED_HASH_2290_PREFIX),
        r_2290["contentHash"][:16] + "...",
    )
    check("hashes differ between versions", r_2290["contentHash"] != r_2310["contentHash"])
    check("v2.29.0 totalSLOC = 6775", r_2290["totalSLOC"] == 6775, str(r_2290["totalSLOC"]))
    check("avgCC stable across versions (2.93)", r_2290["avgCC"] == 2.93, str(r_2290["avgCC"]))


def test_3():
    print("\nTest 3 (6.3.3): metric range query (maxCC=5.0, maxCBO=6.0, minScore=70.0)")
    here = os.path.dirname(os.path.abspath(__file__))
    synthetic_dir = os.path.join(here, "synthetic")
    _, files = compute_content_hash(synthetic_dir)
    cc = compute_cc(synthetic_dir, files)
    cbo = compute_cbo(synthetic_dir, files)
    score = composite_score(cc_subscale(cc["avg_cc"]), cbo_subscale(cbo["avg_cbo"]))

    candidates = [
        {"project": "requests v2.31.0", "avgCC": 2.93, "avgCBO": 3.44, "score": 100.0},
        {"project": "flask 3.0.0", "avgCC": 2.86, "avgCBO": 2.41, "score": 100.0},
        {"project": "synthetic module", "avgCC": cc["avg_cc"], "avgCBO": cbo["avg_cbo"], "score": score},
    ]
    max_cc, max_cbo, min_score = 5.0, 6.0, 70.0
    included = [
        c["project"]
        for c in candidates
        if c["avgCC"] <= max_cc and c["avgCBO"] <= max_cbo and c["score"] >= min_score
    ]
    check("synthetic avgCC = 11.14", cc["avg_cc"] == 11.14, str(cc["avg_cc"]))
    check("synthetic avgCBO = 7.0", cbo["avg_cbo"] == 7.0, str(cbo["avg_cbo"]))
    check("synthetic reputationScore = 62.5", score == 62.5, str(score))
    check("query includes requests and flask only", included == ["requests v2.31.0", "flask 3.0.0"], str(included))


def test_4():
    print("\nTest 4 (6.3.4): hash changes after modifying one source file")
    tmpdir = tempfile.mkdtemp(prefix="eval_")
    repo_dir = os.path.join(tmpdir, "repo")
    try:
        fetch_repo("https://github.com/psf/requests", "v2.31.0", repo_dir)
        original, py_files = compute_content_hash(repo_dir)
        auth_py = next(p for p in py_files if p.endswith("auth.py"))
        with open(os.path.join(repo_dir, auth_py), "a") as fh:
            fh.write("\n# one added line\n")
        modified, _ = compute_content_hash(repo_dir)
        check("original hash matches Chapter 6", original == EXPECTED_HASH_2310)
        check("modified codebase produces different hash", modified != original, modified[:16] + "...")
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def reproducibility():
    print("\nReproducibility (6.4.1): three consecutive runs on requests v2.31.0")
    runs = [analyse_repo("https://github.com/psf/requests", "v2.31.0") for _ in range(3)]
    check("all three content hashes identical", len({r["contentHash"] for r in runs}) == 1)
    check("all three avgCC identical", len({r["avgCC"] for r in runs}) == 1, str(runs[0]["avgCC"]))
    check("all three totalSLOC identical", len({r["totalSLOC"] for r in runs}) == 1, str(runs[0]["totalSLOC"]))
    check("all three avgCBO identical", len({r["avgCBO"] for r in runs}) == 1, str(runs[0]["avgCBO"]))


def main():
    print("=" * 64)
    print("  Chapter 6 evaluation reproduction")
    print("=" * 64)
    r1 = test_1()
    test_2(r1)
    test_3()
    test_4()
    reproducibility()
    print("\n" + "=" * 64)
    print(f"  {len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        for name in FAILED:
            print(f"  FAILED: {name}")
        sys.exit(1)
    print("  All Chapter 6 checks reproduced successfully.")


if __name__ == "__main__":
    main()
