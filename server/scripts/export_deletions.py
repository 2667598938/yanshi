"""离线导出同源 SQLite 删除清单，不改源库和原备份。"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.config import Settings
from app.infra.services.backup import export_deletions


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--reference", required=True, help="最后一份可信完整备份")
    parser.add_argument("--output", required=True, help="尚不存在的新清单路径")
    args = parser.parse_args()
    try:
        print(export_deletions(Settings(), args.reference, args.output))
    except Exception as error:
        print("导出删除清单失败：" + str(error), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
