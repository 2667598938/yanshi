"""从当前检出重建研时研发交接。只读仓库，离线运行，不推断验收结论。"""

import argparse
import csv
import json
import re
from collections import Counter
from functools import lru_cache
from pathlib import Path

DOC = Path(__file__).resolve().parents[1] / "docs"
SPEC = DOC / "specification-baseline"
DEV = DOC / "development"
MGMT = SPEC / "management"


def baseline():
    return json.loads((DEV / "progress.json").read_text(encoding="utf-8"))


def read(path):
    with path.open(encoding="utf-8-sig", newline="") as source:
        return list(csv.DictReader(source, delimiter="\t", strict=True))


def index(rows, key):
    result = {}
    for row in rows:
        if not row[key] or row[key] in result or None in row or None in row.values():
            raise ValueError(f"缺列或重复编号 {key} {row[key]}")
        result[row[key]] = row
    return result


@lru_cache
def table(path):
    # 同一文件中的历史摘要可能再次引用编号，取第一次出现的原表行。
    result = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("|"):
            fields = [v.strip() for v in line.strip("| ").split("|")]
            if fields:
                result.setdefault(fields[0], fields[1:])
    return result


def collect(base=None):
    base = baseline() if base is None else base
    matrix = index(read(MGMT / "DELIVERY-CROSSWALK.tsv"), "requirement_id")
    atoms = index(read(SPEC / "contracts/f5-atomic-acceptance-matrix.tsv"), "id")
    cases = index(read(DEV / "release-evidence.tsv"), "验收编号")
    jobs = index(read(DEV / "ci-evidence.tsv"), "作业")
    modules = base["模块"]
    counts = Counter(item.split("-")[0] for item in atoms)
    remaining = base["总点数"] - base["折算点数"]
    if (
        len(modules) != 18
        or counts.keys() != modules.keys()
        or sum(m["剩余点"] for m in modules.values()) != remaining
        or sum(base["分类"].values()) != len(atoms)
    ):
        raise ValueError("模块、剩余点或 F5 汇总不平")
    decisions, topics, details, refs = [], [], [], []
    for key, row in matrix.items():
        if re.fullmatch(r"(?!ENG-)[A-Z]+-D\d+", key):
            fields = table(SPEC / "spec/16-decision-log.md")[key]
            if fields[0] != "Approved":
                raise ValueError(key)
            decisions.append(
                {"编号": key, "产品决策": fields[1], "影响": " | ".join(fields[2:])}
            )
        elif re.fullmatch(r"(?!R1-)[A-Z0-9-]+-T\d+|QA-\d+", key):
            source = row["spec_ref"].split("#")[0]
            fields = table(DOC.parent / source)[key]
            topics.append(
                {
                    "编号": key,
                    "原文": " | ".join(fields),
                    "定位": row["spec_ref"],
                    "验证": row["verification_status"],
                    "候选": row["candidate_sha"],
                }
            )
    if {a["parent"] for a in atoms.values()} != {d["编号"] for d in decisions}:
        raise ValueError("产品决策与 F5 父级不一致")
    for key, atom in atoms.items():
        row = matrix[key]
        module = modules[key.split("-")[0]]
        details.append(
            {
                "编号": key,
                "模块": module["名称"],
                "阶段": module["阶段"],
                "父决策": atom["parent"],
                "原始需求": atom["原始需求"],
                "断言": atom["断言"],
                "测试": atom["测试ID"],
                "分类": atom["既有分类"],
                "验证": row["verification_status"],
                "候选": row["candidate_sha"],
                "阻塞": row["blockers"],
                "下一步": row["next_action"],
            }
        )
    groups = {}
    for key, row in cases.items():
        group = row["组"]
        fields = table(DEV / "backend-readiness.md")[group]
        groups[group] = {
            "组": group,
            "范围": fields[1],
            "历史结论": fields[4],
            "下一步": fields[5],
        }
        original = table(DOC / "qa/acceptance-checklist.md")[key]
        row.update(操作=original[0], 断言=original[1], 原状态=original[-1])
        for test in row["测试定位"].split("|"):
            if not test.strip():
                raise ValueError(key)
            refs.append({"验收编号": key, "组": group, "测试位置": test.strip()})
    for job in jobs.values():
        if not all(re.fullmatch("[0-9a-f]{40}", job[k]) for k in ("候选", "检出")):
            raise ValueError(job["作业"])
        job["链接"] = (
            f"https://github.com/2667598938/yanshi/actions/runs/{job['运行']}/job/{job['作业']}"
        )
    if (
        len(matrix),
        len(decisions),
        len(details),
        len(topics),
        len(cases),
        len(groups),
    ) != (1773, 154, 555, 949, 229, 33):
        raise ValueError("交接口径变更，请先核对原始清单")
    return {
        "完成度": f"{base['折算点数'] / base['总点数']:.1%}",
        "剩余点": remaining,
        "新增正式通过": 0,
        "模块": [dict(编号=k, **v, F5=counts[k]) for k, v in modules.items()],
        "F5": details,
        "产品决策": decisions,
        "专题": topics,
        "交付矩阵": list(matrix.values()),
        "历史验收": list(cases.values()),
        "验收分组": list(groups.values()),
        "测试定位": refs,
        "验收证据": list(jobs.values()),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, help="新建报告目录，禁止覆盖历史输出")
    dest = parser.parse_args().out
    data = collect()
    base = baseline()
    writer = json.loads((MGMT / "FOUR-CODEX-QUEUE.json").read_text(encoding="utf-8"))[
        "single_writer"
    ]
    report = [
        "# 研时研发交接",
        "",
        writer["current_action"],
        "",
        writer["next_action"],
        "",
        f"估算 {base['折算点数']} / {base['总点数']} = {data['完成度']}，剩余 {data['剩余点']} 点。{base['来源']}",
        "、".join(f"{k} {v}" for k, v in base["分类"].items()),
        "新增正式通过 0。各套件存在交叉，测试定位按引用次数计，含重复引用。独立审查待办。",
        "",
        *[f"- {k} {len(v)}" for k, v in data.items() if isinstance(v, list)],
    ]
    print("\n".join(report))
    if dest:
        dest.mkdir(parents=True, exist_ok=False)
        (dest / "接续.md").write_text("\n".join(report) + "\n", encoding="utf-8")
        for key, rows in data.items():
            if isinstance(rows, list):
                with (dest / (key + ".tsv")).open(
                    "x", encoding="utf-8-sig", newline=""
                ) as target:
                    output = csv.DictWriter(
                        target,
                        fieldnames=list(rows[0]),
                        delimiter="\t",
                        lineterminator="\n",
                    )
                    output.writeheader()
                    output.writerows(rows)


if __name__ == "__main__":
    main()
