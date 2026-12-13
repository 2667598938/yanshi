"""Trace #27's historical test references without running the referenced code."""

import ast
import csv
import io
import json
import os
import subprocess
import sys
from collections import Counter, defaultdict
from functools import cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SPEC = "docs/specification-baseline"
ADMISSION = f"{SPEC}/review-archives/R1-01A-admission"
MAIN = "89aee4c75d0fcfc61aec987359e27d28b3112d67"
CANDIDATE = "70a64119dbf37a047831b2db5c02a12313c6acc6"


@cache
def blob(ref, path):
    return subprocess.check_output(
        ["git", "--no-replace-objects", "cat-file", "blob", f"{ref}:{path}"],
        cwd=ROOT, env={**os.environ, "GIT_NO_LAZY_FETCH": "1"},
    )


@cache
def functions(ref, path):
    tree = ast.parse(blob(ref, path), filename=path)
    return {node.name: ast.dump(node) for node in tree.body
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def indexed(rows, key):
    result = {row[key]: row for row in rows}
    require(len(rows) == len(result) == 48, f"expected 48 distinct {key} values")
    return result


def trace():
    path = f"{ADMISSION}/evidence/a5-runtime-crosswalk.json"
    require(blob(MAIN, path) == blob(CANDIDATE, path), "candidate matrix differs")
    matrix = json.loads(blob(MAIN, path))
    contract = json.loads(blob(MAIN, matrix["contract_path"]))
    tsv = blob(MAIN, f"{SPEC}/management/DELIVERY-CROSSWALK.tsv").decode("utf-8-sig")
    rows = csv.DictReader(io.StringIO(tsv), delimiter="\t")
    delivery = indexed([r for r in rows if r["requirement_id"].startswith("R1-01A-T")],
                       "requirement_id")
    spec = indexed(contract["tests"], "id")
    tests = indexed(matrix["tests"], "id")
    require(tests.keys() == spec.keys() == delivery.keys(), "acceptance IDs differ")

    counts = Counter(item["status"] for item in tests.values())
    require(counts == Counter(covered=44, partial=4), "unexpected coverage")
    print("Partial:", ", ".join(k for k, v in tests.items() if v["status"] == "partial"))
    files, cases = set(), set()
    changed = defaultdict(set)
    total = 0
    for key, test in tests.items():
        row = delivery[key]
        require(row["candidate_sha"] == CANDIDATE and
                row["verification_status"] == "historical_" + test["status"] and
                row["evidence_refs"].split("|")[0] == f"{CANDIDATE}:{path}#{key}" and
                spec[key]["operation"] == test["operation"], f"{key}: inconsistent mapping")
        require(test["evidence"], f"{key}: no references")
        for evidence in test["evidence"]:
            total += 1
            ref = matrix["evidence_catalog"][evidence["execution"]]["source_sha"]
            source = evidence["source_file"]
            files.add((ref, source))
            if source.endswith(".sh"):
                # Capacity entries have descriptive labels rather than Python test names.
                require(blob(ref, source) and blob(MAIN, source), f"{key}: empty script")
                continue
            names = evidence["junit_names"] if "junit_names" in evidence else [evidence["case"]]
            for name in names:
                cases.add((ref, source, name))
                function = name.partition("[")[0]
                old, new = functions(ref, source), functions(MAIN, source)
                require(function in old and function in new, f"{key}: missing {source}:{function}")
                if old[function] != new[function]:
                    changed[ref, source, function].add(key)

    print(f"48 IDs, {total} references, {len(files)} source/version pairs, {len(cases)} Python cases")
    for (ref, source, function), keys in sorted(changed.items()):
        print(", ".join(sorted(keys)), ref, source, function)
    print(f"{len(changed)} changed function definitions. Static comparison only.")


if __name__ == "__main__":
    try:
        trace()
    except subprocess.CalledProcessError:
        sys.exit(2)
    except (KeyError, ValueError, SyntaxError) as exc:
        print(f"Cannot reconcile evidence: {exc}", file=sys.stderr)
        sys.exit(1)
