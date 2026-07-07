#!/usr/bin/env python3
"""
Custom Coupling Between Objects (CBO) traversal -- ChainCode helper.

This is the "custom CBO script" invoked as a subprocess by the Go ChainCode
(Section 5.3.2 step 4). It implements the same AST-based traversal as the
off-chain analysis module (src/analyze.py, Section 5.2.7) so that the on-chain
recomputation matches the off-chain reference value.

For each class definition it counts the distinct external classes referenced
through imported names and attribute accesses, then reports the average CBO
across all classes as a compact JSON document:

    {"avg_cbo": <float>, "num_classes": <int>}

Usage:
    python3 cbo.py <repo_dir>
"""

import ast
import json
import os
import sys


def _collect_imported_names(tree: ast.AST) -> set:
    """Return the top-level names brought into scope by import statements."""
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                names.add(alias.asname if alias.asname else alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom):
            for alias in node.names:
                names.add(alias.asname if alias.asname else alias.name)
    return names


def _collect_class_names(tree: ast.AST) -> set:
    """Return all class names defined in this module."""
    return {node.name for node in ast.walk(tree) if isinstance(node, ast.ClassDef)}


def _external_refs_in_class(class_node, local_classes, imported_names) -> set:
    """Collect the distinct external class references made inside a class body."""
    refs = set()
    for node in ast.walk(class_node):
        if isinstance(node, ast.Name):
            name = node.id
            if name in imported_names and name not in local_classes:
                refs.add(name)
        elif isinstance(node, ast.Attribute):
            if isinstance(node.value, ast.Name):
                name = node.value.id
                if name in imported_names and name not in local_classes:
                    refs.add(name)
    return refs


def compute_cbo(repo_dir: str) -> dict:
    per_class = {}
    for root, _dirs, files in os.walk(repo_dir):
        for fname in files:
            if not fname.endswith(".py"):
                continue
            fpath = os.path.join(root, fname)
            try:
                with open(fpath, "r", encoding="utf-8", errors="replace") as fh:
                    tree = ast.parse(fh.read())
            except Exception:
                continue

            imported = _collect_imported_names(tree)
            local_cls = _collect_class_names(tree)
            rel = os.path.relpath(fpath, repo_dir)
            for node in ast.walk(tree):
                if isinstance(node, ast.ClassDef):
                    refs = _external_refs_in_class(node, local_cls, imported)
                    per_class[f"{rel}::{node.name}"] = len(refs)

    if not per_class:
        return {"avg_cbo": 0.0, "num_classes": 0}

    values = list(per_class.values())
    return {
        "avg_cbo": round(sum(values) / len(values), 2),
        "num_classes": len(values),
    }


def main():
    if len(sys.argv) < 2:
        print(json.dumps({"error": "usage: cbo.py <repo_dir>"}))
        sys.exit(1)
    print(json.dumps(compute_cbo(sys.argv[1])))


if __name__ == "__main__":
    main()
