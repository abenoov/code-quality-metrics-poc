"""
Evidence-Based Reputation System -- Proof of Concept Analysis Module
Track A: Source Code Quality Metrics

Usage:
    python analyze.py <repo_url> <commit_ref> <developer_id> [project_name]

Example:
    python analyze.py https://github.com/psf/requests v2.31.0 dev_psf "requests"
"""

import sys
import os
import ast
import hashlib
import json
import shutil
import subprocess
import tempfile
from datetime import datetime, timezone


# ---------------------------------------------------------------------------
# 1. Repository fetching
# ---------------------------------------------------------------------------

def fetch_repo(repo_url: str, commit_ref: str, target_dir: str) -> None:
    """Clone repo at given commit ref into target_dir.

    Try a shallow clone of the reference (tag or branch); fall back to a full
    clone plus an explicit checkout for references a shallow clone cannot resolve
    (for example a bare 40-character commit SHA). This mirrors FetchRepo in
    chaincode/metrics.go so the off-chain and on-chain fetch behave identically.
    """
    shallow = subprocess.run(
        ["git", "clone", "--depth", "1", "--branch", commit_ref, repo_url, target_dir],
        capture_output=True,
    )
    if shallow.returncode == 0:
        return

    # Clean a possible partial clone before the fallback attempt.
    shutil.rmtree(target_dir, ignore_errors=True)
    subprocess.run(
        ["git", "clone", repo_url, target_dir],
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "checkout", commit_ref],
        cwd=target_dir,
        check=True,
        capture_output=True,
    )


# ---------------------------------------------------------------------------
# 2. Content hash  (canonical sorted-concatenation, SHA-256)
# ---------------------------------------------------------------------------

def compute_content_hash(repo_dir: str, ext: str = ".py") -> tuple[str, list[str]]:
    """
    Enumerate all files with `ext` under repo_dir, sort by relative path
    (lexicographic), concatenate byte contents, return SHA-256 hex digest
    and the sorted file list.
    """
    py_files = []
    for root, _dirs, files in os.walk(repo_dir):
        for fname in files:
            if fname.endswith(ext):
                full = os.path.join(root, fname)
                rel  = os.path.relpath(full, repo_dir)
                py_files.append(rel)

    py_files.sort()          # lexicographic, deterministic across machines

    hasher = hashlib.sha256()
    for rel in py_files:
        with open(os.path.join(repo_dir, rel), "rb") as fh:
            hasher.update(fh.read())

    return hasher.hexdigest(), py_files


# ---------------------------------------------------------------------------
# 3. Cyclomatic Complexity  (Radon)
# ---------------------------------------------------------------------------

def compute_cc(repo_dir: str, file_list: list[str]) -> dict:
    """
    Compute per-function Cyclomatic Complexity for every .py file.
    Returns { 'all_values': [...], 'avg_cc': float, 'num_functions': int }.
    """
    from radon.complexity import cc_visit

    all_cc = []

    for rel in file_list:
        fpath = os.path.join(repo_dir, rel)
        try:
            with open(fpath, "r", encoding="utf-8", errors="replace") as fh:
                source = fh.read()
            blocks = cc_visit(source)
            for block in blocks:
                # cc_visit flattens every function and method into this list and
                # ALSO emits each class as an aggregate block (letter 'C'). Count
                # only individual functions and methods, once each, so this value
                # matches the on-chain accumulation in chaincode/metrics.go.
                if block.letter != "C":
                    all_cc.append(block.complexity)
        except SyntaxError:
            pass   # skip unparseable files

    avg = round(sum(all_cc) / len(all_cc), 2) if all_cc else 0.0
    return {"all_values": all_cc, "avg_cc": avg, "num_functions": len(all_cc)}


# ---------------------------------------------------------------------------
# 4. Source Lines of Code  (Radon)
# ---------------------------------------------------------------------------

def compute_sloc(repo_dir: str, file_list: list[str]) -> dict:
    """
    Count Source Lines of Code (lloc = logical lines, sloc = source lines).
    Returns total sloc and lloc across all files.
    """
    from radon.raw import analyze

    total_sloc = 0
    total_lloc = 0
    total_comments = 0

    for rel in file_list:
        fpath = os.path.join(repo_dir, rel)
        try:
            with open(fpath, "r", encoding="utf-8", errors="replace") as fh:
                source = fh.read()
            result = analyze(source)
            total_sloc   += result.sloc
            total_lloc   += result.lloc
            total_comments += result.comments
        except Exception:
            pass

    return {
        "total_sloc":     total_sloc,
        "total_lloc":     total_lloc,
        "total_comments": total_comments,
    }


# ---------------------------------------------------------------------------
# 5. Coupling Between Objects  (custom AST traversal)
# ---------------------------------------------------------------------------

def _collect_imported_names(tree: ast.AST) -> set[str]:
    """Return set of top-level names brought into scope by import statements."""
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                # 'import os' -> 'os'; 'import os as operating' -> 'operating'
                names.add(alias.asname if alias.asname else alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom):
            for alias in node.names:
                names.add(alias.asname if alias.asname else alias.name)
    return names


def _collect_class_names(tree: ast.AST) -> set[str]:
    """Return all class names defined in this module."""
    return {node.name for node in ast.walk(tree) if isinstance(node, ast.ClassDef)}


def _external_refs_in_class(class_node: ast.ClassDef,
                             local_classes: set[str],
                             imported_names: set[str]) -> set[str]:
    """
    Walk a class body and collect distinct external class references:
    names used in attribute accesses, call expressions, or annotations that
    are NOT defined in the same module but ARE among the imported names.
    """
    refs = set()
    for node in ast.walk(class_node):
        # Direct name references: foo() or foo.bar
        if isinstance(node, ast.Name):
            name = node.id
            if name in imported_names and name not in local_classes:
                refs.add(name)
        # Attribute access: module.ClassName
        elif isinstance(node, ast.Attribute):
            if isinstance(node.value, ast.Name):
                name = node.value.id
                if name in imported_names and name not in local_classes:
                    refs.add(name)
    return refs


def compute_cbo(repo_dir: str, file_list: list[str]) -> dict:
    """
    Compute per-class Coupling Between Objects.
    Returns { 'per_class': {class_name: cbo}, 'avg_cbo': float, 'num_classes': int }.
    """
    per_class = {}

    for rel in file_list:
        fpath = os.path.join(repo_dir, rel)
        try:
            with open(fpath, "r", encoding="utf-8", errors="replace") as fh:
                source = fh.read()
            tree = ast.parse(source)
        except (SyntaxError, Exception):
            continue

        imported = _collect_imported_names(tree)
        local_cls = _collect_class_names(tree)

        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef):
                ext_refs = _external_refs_in_class(node, local_cls, imported)
                per_class[f"{rel}::{node.name}"] = len(ext_refs)

    if not per_class:
        return {"per_class": {}, "avg_cbo": 0.0, "num_classes": 0}

    values = list(per_class.values())
    avg = round(sum(values) / len(values), 2)
    return {"per_class": per_class, "avg_cbo": avg, "num_classes": len(values)}


# ---------------------------------------------------------------------------
# 6. Composite scoring
# ---------------------------------------------------------------------------

def cc_subscale(avg_cc: float) -> int:
    if avg_cc <= 5:    return 100
    if avg_cc <= 10:   return 75
    if avg_cc <= 15:   return 50
    return 25

def cbo_subscale(avg_cbo: float) -> int:
    if avg_cbo <= 5:   return 100
    if avg_cbo <= 10:  return 75
    if avg_cbo <= 15:  return 50
    return 25

def composite_score(cc_sub: int, cbo_sub: int) -> float:
    return round((cc_sub + cbo_sub) / 2, 1)


# ---------------------------------------------------------------------------
# 7. Main
# ---------------------------------------------------------------------------

def compute_analyzer_hash() -> str:
    """Return SHA-256 of this script file, identifying the analysis algorithm version."""
    script_path = os.path.abspath(__file__)
    with open(script_path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def main():
    if len(sys.argv) < 4:
        print(__doc__)
        sys.exit(1)

    repo_url    = sys.argv[1]
    commit_ref  = sys.argv[2]
    developer_id = sys.argv[3]
    project_name = sys.argv[4] if len(sys.argv) > 4 else repo_url.split("/")[-1]

    analyzer_hash = compute_analyzer_hash()

    tmpdir = tempfile.mkdtemp(prefix="poc_analysis_")
    repo_dir = os.path.join(tmpdir, "repo")

    try:
        print(f"[1/5] Cloning {repo_url} @ {commit_ref} ...")
        fetch_repo(repo_url, commit_ref, repo_dir)

        print("[2/5] Computing content hash ...")
        content_hash, py_files = compute_content_hash(repo_dir)
        print(f"      Files analysed : {len(py_files)}")
        print(f"      Content SHA-256 : {content_hash}")

        print("[3/5] Cyclomatic Complexity (Radon) ...")
        cc_result = compute_cc(repo_dir, py_files)

        print("[4/5] Source Lines of Code (Radon) ...")
        sloc_result = compute_sloc(repo_dir, py_files)

        print("[5/5] Coupling Between Objects (AST) ...")
        cbo_result = compute_cbo(repo_dir, py_files)

    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)

    # --- Scoring ---
    cc_sub  = cc_subscale(cc_result["avg_cc"])
    cbo_sub = cbo_subscale(cbo_result["avg_cbo"])
    rep_score = composite_score(cc_sub, cbo_sub)

    # --- Output ---
    record = {
        "developerID":     developer_id,
        "projectName":     project_name,
        "commitRef":       commit_ref,
        "contentHash":     content_hash,
        "analyzerHash":    analyzer_hash,
        "numFilesAnalysed": len(py_files),
        "avgCC":           cc_result["avg_cc"],
        "numFunctions":    cc_result["num_functions"],
        "totalSLOC":       sloc_result["total_sloc"],
        "totalLLOC":       sloc_result["total_lloc"],
        "totalComments":   sloc_result["total_comments"],
        "avgCBO":          cbo_result["avg_cbo"],
        "numClasses":      cbo_result["num_classes"],
        "ccSubscale":      cc_sub,
        "cboSubscale":     cbo_sub,
        "reputationScore": rep_score,
        "analysisTool":    f"radon 6.0.1 + custom-cbo-ast",
        "timestamp":       datetime.now(timezone.utc).isoformat(),
    }

    print("\n" + "="*60)
    print("  METRIC RECORD (would be submitted to Fabric ledger)")
    print("="*60)
    print(json.dumps(record, indent=2))
    print("="*60)

    # Save to file
    out_path = os.path.join(
        os.path.dirname(os.path.abspath(__file__)),
        f"result_{project_name}_{commit_ref.replace('/', '_')}.json"
    )
    with open(out_path, "w") as fh:
        json.dump(record, fh, indent=2)
    print(f"\nResult saved to: {out_path}")


if __name__ == "__main__":
    main()
