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


def validate_job(job):
    for key in ("候选", "检出"):
        if not re.fullmatch("[0-9a-f]{40}", job[key]):
            raise ValueError(f"提交格式有误 {key}")
    for key in ("运行", "作业"):
        if not re.fullmatch("[1-9][0-9]*", job[key]):
            raise ValueError(f"作业定位有误 {key}")
    if job["结论"] not in {"success", "failure", "cancelled", "skipped", "timed_out"}:
        raise ValueError("只登记实测终态")
    if (job["制品"], job["SHA256"]) != ("-", "-") and not (
        re.fullmatch("[1-9][0-9]*", job["制品"])
        and re.fullmatch("[0-9a-f]{64}", job["SHA256"])
    ):
        raise ValueError("制品应同时登记编号和摘要")


def current_locations(paths, redirects):
    """只查表内明确的入口。历史引用原样留在交付矩阵中。"""
    locations = {}
    for source in paths.split("|"):
        if not source:
            continue
        path = redirects[source]["当前入口"] if source in redirects else source
        target = (DOC.parent / path).resolve()
        if not target.is_relative_to(DOC.parent) or not target.is_file():
            raise ValueError(f"当前入口不存在或越界 {source} -> {path}")
        locations[path] = None
    return "|".join(locations)


def collect(base=None):
    base = baseline() if base is None else base
    matrix = index(read(MGMT / "DELIVERY-CROSSWALK.tsv"), "requirement_id")
    atoms = index(read(SPEC / "contracts/f5-atomic-acceptance-matrix.tsv"), "id")
    redirects = index(read(DEV / "handoff-paths.tsv"), "历史路径")
    cases = index(read(DEV / "release-evidence.tsv"), "验收编号")
    jobs = index(read(DEV / "ci-evidence.tsv"), "作业")
    suites = read(DEV / "junit-index.tsv")
    observed = Counter()
    seen = set()
    for case in suites:
        key = case["模块"], case["测试名"]
        artifacts = case["通过制品"].split("|")
        if key in seen or not all(key) or len(artifacts) != len(set(artifacts)):
            raise ValueError("专项用例重复或缺失")
        seen.add(key)
        observed.update(artifacts)
    expected = set()
    for job in jobs.values():
        artifact = job["制品"]
        if artifact != "-":
            if artifact in expected:
                raise ValueError("同一专项制品重复登记到不同作业")
            expected.add(artifact)
    if observed.keys() != expected:
        raise ValueError("专项用例与制品编号不一致")
    for j in jobs.values():
        count = re.search(r"(\d+) passed", j["证据"])
        if j["制品"] != "-" and count and observed[j["制品"]] != int(count[1]):
            raise ValueError("专项通过数与用例清单不一致")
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
                "父决策当前入口": current_locations(
                    matrix[atom["parent"]]["implementation_paths"], redirects
                ),
                "本项当前入口": current_locations(
                    row["implementation_paths"], redirects
                ),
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
    # 按原子编号计一次。跨层引用、重复运行、同一项换候选均不增加覆盖项数。
    targeted = Counter(
        item["编号"].split("-")[0]
        for item in details
        if item["验证"] == "targeted_runtime_passed"
    )
    unchecked = Counter(
        item["编号"].split("-")[0] for item in details if item["验证"] == "unreconciled"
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
        validate_job(job)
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
        "模块": [
            dict(
                编号=k, **v, F5=counts[k], F5定向实测=targeted[k], F5待对账=unchecked[k]
            )
            for k, v in modules.items()
        ],
        "F5": details,
        "产品决策": decisions,
        "专题": topics,
        "交付矩阵": list(matrix.values()),
        "历史验收": list(cases.values()),
        "验收分组": list(groups.values()),
        "测试定位": refs,
        "验收证据": list(jobs.values()),
        "专项用例": suites,
    }


def evidence_counts(data):
    return {
        "定向交付项": sum(
            row["verification_status"] == "targeted_runtime_passed"
            for row in data["交付矩阵"]
        ),
        "定向F5": sum(row["F5定向实测"] for row in data["模块"]),
        "不同测试定位": len({row["测试位置"] for row in data["测试定位"]}),
    }


def summary(data):
    base = baseline()
    writer = json.loads((MGMT / "FOUR-CODEX-QUEUE.json").read_text(encoding="utf-8"))[
        "single_writer"
    ]
    checkpoint = json.loads(
        (MGMT / f"HANDOFF-REGISTER-{writer['task_id']}.json").read_text(
            encoding="utf-8"
        )
    )["current_checkpoint"]["references"][0]
    if (
        checkpoint["branch"] != writer["target_branch"]
        or checkpoint["next_action"] != writer["next_action"]
    ):
        raise ValueError("串行队列与当前交接不一致")
    jobs = data["验收证据"]
    cases = data["专项用例"]
    artifacts = [a for case in cases for a in case["通过制品"].split("|")]
    latest = jobs[-1]["候选"]
    batch = [j for j in jobs if j["候选"] == latest]
    counts = evidence_counts(data)
    start = base["基线证据"]
    report = [
        "# 研时研发交接",
        "",
        f"[PR #{checkpoint['pr']}](https://github.com/2667598938/yanshi/pull/{checkpoint['pr']}) · `{checkpoint['branch']}` · {checkpoint['authorization_id']}",
        "",
        f"实施候选 `{checkpoint['candidate_sha']}`。最新远端和审查状态以 PR 实时回读为准。",
        "",
        writer["current_action"],
        "",
        writer["next_action"],
        "",
        f"估算 {base['折算点数']} / {base['总点数']} = {data['完成度']}，剩余 {data['剩余点']} 点。{base['来源']}",
        "、".join(f"{k} {v}" for k, v in base["分类"].items()),
        "新增正式通过 0。各套件存在交叉，测试定位按引用次数计，含重复引用。独立审查待办。",
        "",
        "## 已核证据的变化",
        "",
        (
            f"相对 `{base['基线']}` 的净变化。定向交付项包含定向 F5，分别按编号去重。"
            "同一项的补测或修复不增加项数，历史测试定位按原文去重。各项只适用于登记的候选。"
        ),
        "",
        "| 指标 | 基线 | 当前 | 净变化 |",
        "|---|---:|---:|---:|",
        *[f"| {k} | {start[k]} | {v} | {v - start[k]:+d} |" for k, v in counts.items()],
        "",
        (
            "在 F5.tsv 先查本项与父决策的当前入口，再对照断言查找已有实现和测试。"
            "入口只供检索，空白表示缺定位。历史路径见交付矩阵，迁移对照见 docs/development/handoff-paths.tsv。"
        ),
        "",
        "## 交接表行数",
        "",
        *[f"- {k} {len(v)}" for k, v in data.items() if isinstance(v, list)],
    ]
    report += [
        "",
        f"专项 JUnit 共 {len(set(artifacts))} 份制品，{len(cases)} 个不同用例，{len(artifacts)} 次通过。跨制品重跑按模块和测试名去重。",
        "",
        "## 最近登记的作业",
        "",
        f"已入库的上一批候选 `{latest}`。最新头须按完整 SHA 核对，不能沿用上一批结论。",
        "",
        *[f"- [{j['名称']}]({j['链接']}) · {j['结论']} · {j['证据']}" for j in batch],
        "",
        "## 负责人协调",
        "",
        *[f"- **{k}**　{v}" for k, v in base["负责人协调"].items()],
        "",
        "## 外部阻塞及待审组的历史结论",
        "",
        *[
            f"- {g['组']} · {g['范围']} · {g['下一步']}"
            for g in data["验收分组"]
            if g["历史结论"] in {"外部阻塞", "待独立审查"}
        ],
    ]
    return "\n".join(report)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, help="新建报告目录，禁止覆盖历史输出")
    dest = parser.parse_args().out
    data = collect()
    report = summary(data)
    print(report)
    if dest:
        dest.mkdir(parents=True, exist_ok=False)
        (dest / "接续.md").write_text(report + "\n", encoding="utf-8")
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
