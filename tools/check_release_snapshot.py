"""核对脱敏发布证据与本地提交。只读 Git，不加载环境文件，不连接云服务。"""

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIELDS = {
    "commit",
    "tree",
    "target",
    "api",
    "web",
    "engine",
    "backup",
    "storage",
    "restored_database",
    "restored_attachments",
    "restored_objects",
    "azure_publish_reviewed",
    "azure_deploy_reviewed",
}


def assess(data, commit, tree):
    if not isinstance(data, dict) or data.keys() - FIELDS:
        return ["仅接受指定的脱敏摘要对象"]
    errors = []
    if data.get("commit") != commit or data.get("tree") != tree:
        errors.append("提交或 Git 树不匹配")
    if data.get("target") not in ("aliyun", "azure"):
        errors.append("缺少唯一发布目标")
    for key, why in [
        ("azure_publish_reviewed", "核对 main 的 Azure 自动镜像发布条件"),
        ("azure_deploy_reviewed", "单独核对 Azure 部署条件，历史跳过不能沿用"),
        ("restored_database", "缺少数据库恢复演练"),
        ("restored_attachments", "缺少附件引用恢复验证"),
    ]:
        if data.get(key) is not True:
            errors.append(why)
    if data.get("engine") != "sqlite" or data.get("backup") != "sqlite-archive":
        errors.append("现有两套备份脚本使用 SQLite。其他引擎须另验部署与备份恢复链路")
    if data.get("storage") not in ("local", "qiniu") or (
        data.get("storage") == "qiniu" and data.get("restored_objects") is not True
    ):
        errors.append("核对附件存储类型和远端对象恢复演练")
    seen = set()
    for role in ("api", "web"):
        item = data.get(role)
        if not isinstance(item, dict) or set(item) != {
            "digest",
            "observed_digest",
            "source_sha",
        }:
            errors.append(f"{role} 镜像证据字段缺失或超出范围")
            continue
        digest = item["digest"]
        if (
            not isinstance(digest, str)
            or not re.fullmatch(r"sha256:[0-9a-f]{64}", digest)
            or digest != item["observed_digest"]
            or digest in seen
        ):
            errors.append(f"{role} 镜像摘要无效、重复或不一致")
        else:
            seen.add(digest)
        if item["source_sha"] != commit:
            errors.append(f"{role} 镜像来源提交不匹配")
    return errors


def unique(pairs):
    if len(pairs) != len(dict(pairs)):
        raise ValueError
    return dict(pairs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--stdin",
        action="store_true",
        help="从标准输入读取脱敏摘要，禁止传入真实配置或凭据",
    )
    args = parser.parse_args()
    try:
        commit, tree = (
            subprocess.check_output(
                ["git", "show", "-s", "--format=%H %T", "HEAD"],
                cwd=ROOT,
                text=True,
                stderr=subprocess.DEVNULL,
            )
            .strip()
            .split()
        )
        data = {}
        if args.stdin:
            raw = sys.stdin.buffer.read(16385)
            if len(raw) > 16384:
                raise ValueError
            data = json.loads(raw.decode(), object_pairs_hook=unique)
        errors = assess(data, commit, tree)
    except (OSError, ValueError, RecursionError, subprocess.CalledProcessError):
        print("无法核对本地 Git 或摘要格式，未读取云端状态", file=sys.stderr)
        return 2
    print(
        json.dumps(
            {
                "commit": commit,
                "tree": tree,
                "discrepancies": errors,
                "boundary": "仅检查声明内部一致性。未验证真实镜像、生产开关、独审或放行。",
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
