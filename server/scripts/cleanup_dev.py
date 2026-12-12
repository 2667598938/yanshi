"""Retired legacy smoke-data cleaner. Never opens a database.

Smoke tests should provision their own disposable database in a temporary
directory. Account erasure and production retention are not handled here.
"""

import sys

NOTICE = "旧开发库清理入口已停用。未打开数据库，未读取或删除任何记录。冒烟测试请使用独立临时库。"


def main() -> int:
    print(NOTICE, file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
