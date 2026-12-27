"""校验备份或恢复到新目录；不会覆盖正在使用的数据库。"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.infra.services.backup import verify_and_restore


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("archive")
    parser.add_argument("--target", help="尚不存在的新目录；省略时只校验")
    parser.add_argument(
        "--privacy-reference", help="同一实例较新的可信完整备份，隔离恢复时仅用于收紧权限和清理附件"
    )
    parser.add_argument(
        "--privacy-update",
        action="append",
        default=[],
        help="参照之后的同源可信完整快照，可按时间顺序重复指定，仅传播撤销和删除",
    )
    parser.add_argument("--deletions", help="绑定最后一份完整参照的可信删除清单")
    parser.add_argument("--deletions-sha256", help="独立留存的删除清单 SHA-256")
    args = parser.parse_args()
    try:
        manifest = verify_and_restore(
            args.archive,
            args.target,
            privacy_reference=args.privacy_reference,
            privacy_updates=args.privacy_update,
            deletions=args.deletions,
            deletions_sha256=args.deletions_sha256,
        )
        print(
            json.dumps(
                {
                    "verified": True,
                    "privacy": manifest.get("privacy"),
                    "isolation": manifest.get("isolation"),
                    "isolation_required": bool(args.target),
                    "restored": bool(args.target),
                    "storage": manifest["storage"],
                    "objects_included": manifest["objects_included"],
                },
                ensure_ascii=False,
            )
        )
    except Exception as error:
        print("校验或恢复失败：" + str(error), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
