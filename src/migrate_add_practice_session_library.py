"""幂等迁移脚本: 创建 practice_item_session_library 表并回填历史 content_options.

用法:
    # 本地 SQLite
    DATABASE_URL="" python3 src/migrate_add_practice_session_library.py

    # 云端 MySQL
    DATABASE_URL="mysql://..." python3 src/migrate_add_practice_session_library.py

特性:
- 双后端兼容（全走 src.db_adapter）
- 幂等：重复执行安全，已有备选库记录的科目不会重复写入或覆盖
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Dict

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from src import db_adapter
from src.practice_session_library import backfill_all_items


def run_migration() -> Dict[str, int]:
    """执行幂等建表与全量回填，返回统计信息."""
    conn, is_mysql = db_adapter.get_conn()
    try:
        stats = backfill_all_items(conn=conn, is_mysql=is_mysql)
        stats["backend"] = "mysql" if is_mysql else "sqlite"
        return stats
    finally:
        conn.close()


def main() -> int:
    stats = run_migration()
    print(
        f"[migrate_add_practice_session_library] backend={stats['backend']} "
        f"items_checked={stats['items_checked']} "
        f"items_backfilled={stats['items_backfilled']} "
        f"entries_added={stats['entries_added']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
