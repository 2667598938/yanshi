"""Compare paths, not behavior. Run from the repository root with an output directory."""

import collections
import csv
import json
import re
import subprocess
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path

root = Path.cwd()
sys.path.insert(0, str(root / "server"))
sys.path.insert(0, str(root / "server/app/tests"))
import conftest

d = root / "docs/specification-baseline"
dest = Path(sys.argv[1])
dest.mkdir(exist_ok=True, parents=True)


def normalize(s):
    return re.sub(r"\{[^{}]+\}", "{}", s).rstrip("/")


def index(method, url):
    return method.upper() + " " + normalize(url)


actual = {}
with (
    tempfile.TemporaryDirectory() as directory,
    contextmanager(conftest.client.__wrapped__)(Path(directory)) as client,
):
    for path, entry in client.app.openapi()["paths"].items():
        for method, data in entry.items():
            if not isinstance(data, dict) or "operationId" not in data:
                continue
            actual[index(method, path)] = data["operationId"]
spec = {}
for k in ("ai", "callbacks", "core", "learning", "owner", "social", "f3-supplement"):
    doc = json.loads((d / "contracts" / f"openapi-{k}.json").read_text())
    for path, entry in doc["paths"].items():
        for method, data in entry.items():
            if not isinstance(data, dict) or "operationId" not in data:
                continue
            op = data["operationId"]
            assert op not in spec
            spec[op] = (method.upper(), doc["servers"][0]["url"] + path)


def git(*args):
    return subprocess.check_output(["git", *args], text=True).strip()


sha = git("rev-parse", "HEAD")
files = git("ls-files", "server/app/tests/", "web/tests/").splitlines()
tests = {
    f: (root / f).read_text(errors="ignore")
    for f in files
    if Path(f).suffix in [".py", ".js", ".mjs", ".ts"]
}


def hits(path):
    part = path.split("{", 1)[0]
    if len(part) <= 10:
        return []
    return [p for p, t in tests.items() if part in t]


def read(f):
    return list(csv.DictReader(f.open(encoding="utf-8-sig"), delimiter="\t"))


def write(fn, head, rows):
    with (dest / fn).open("w", encoding="utf-8-sig", newline="") as out:
        w = csv.writer(out, delimiter="\t", lineterminator="\n")
        w.writerow(head)
        for row in rows:
            w.writerow(
                [
                    (
                        "'" + v
                        if isinstance(v, str) and v.startswith(("=", "@", "+", "-"))
                        else v
                    )
                    for v in row
                ]
            )


results = {}
for op, (verb, url) in sorted(spec.items()):
    api = actual.get(index(verb, url), "")
    results[op] = [op, verb, url, api or "无相同方法和路径", "|".join(hits(url))]
write(
    "contract-routes.tsv",
    [
        "规范操作",
        "方法",
        "规范路径",
        "运行时接口名称（仅按方法和路径匹配）",
        "测试源码中的路径前缀线索",
    ],
    results.values(),
)
count = collections.Counter()
items = []
matrix = read(d / "contracts/f5-atomic-acceptance-matrix.tsv")
for row in matrix:
    ops = [x.strip() for x in row["原子接口候选"].split(",") if x.strip()]
    match = [op for op in ops if op in spec and index(*spec[op]) in actual]
    reason = (
        "未列候选接口"
        if not ops
        else (
            "路径全部对应"
            if len(match) == len(ops)
            else "路径部分对应"
            if match
            else "未直接对应"
        )
    )
    count[reason] += 1
    items.append(
        [
            row["id"],
            row["原始需求"],
            row["测试ID"],
            row["断言"],
            ",".join(ops),
            ",".join(match),
            reason,
            row["真实验收"],
        ]
    )
write(
    "acceptance-routes.tsv",
    [
        "需求",
        "原始需求",
        "测试",
        "验收目标",
        "候选操作",
        "方法与路径相符的操作",
        "核查线索",
        "原验收记录",
    ],
    items,
)
tracked = set(git("ls-files").splitlines())
xwalk = []
for row in read(d / "management/DELIVERY-CROSSWALK.tsv"):
    paths = [x.strip() for x in row["implementation_paths"].split("|") if x.strip()]
    missing = [
        x
        for x in paths
        if x not in tracked
        and not any(f.startswith(x.rstrip("/") + "/") for f in tracked)
    ]
    xwalk.append(
        [
            row["requirement_id"],
            row["acceptance_ids"],
            row["domain"],
            row["implementation_status"],
            row["verification_status"],
            row["implementation_paths"],
            "|".join(p for p in paths if p in tests),
            "未登记" if not paths else "需复核" if missing else "路径存在",
            "|".join(missing),
            row["next_action"],
        ]
    )
write(
    "requirement-paths.tsv",
    [
        "需求",
        "验收编号",
        "领域",
        "实现记录",
        "验证记录",
        "登记的实现路径",
        "直接登记的测试文件",
        "路径检查",
        "未按普通文件或目录匹配的引用",
        "下一步",
    ],
    xwalk,
)
print(
    "head",
    sha,
    "runtime",
    len(actual),
    "spec",
    len(spec),
    "matched",
    sum(index(*pair) in actual for pair in spec.values()),
    "testfiles",
    len(tests),
)
print("matrix", len(items), dict(count))
print(
    "crosswalk",
    len(xwalk),
    dict(collections.Counter(x[7] for x in xwalk)),
    "test file links",
    sum(bool(x[6]) for x in xwalk),
)
