#!/usr/bin/env python3
"""幂等迁移: 新增 practice_cycles 与 practice_item_cycle_sessions 两张表，并回填线上历史数据。

- SQLite 与 MySQL 双后端支持
- 幂等：重复执行不产生重复行、不覆盖已有数据
- 回填策略：
  1) 已有 weekly_assignments -> practice_cycles（保留 lesson_date / stage_order / stage_start / stage_end）
     并把作业 items 里已有结构化 sessions 的条目写入 practice_item_cycle_sessions
  2) 已有 practice_items.content_options -> 写入当前最新周期（无周期时创建「初始周期」），
     确保线上存量科目的练习环节配置直接进入周期历史

用法：
  python src/migrate_add_practice_session_cycles.py
"""
from __future__ import annotations

import os
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src import practice_cycles  # noqa: E402


def migrate_sqlite(db_path: str) -> dict:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        try:
            conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        except sqlite3.Error:
            pass
        # 兼容老库：确保 practice_items.content_options 列存在
        cols = {r[1] for r in conn.execute("PRAGMA table_info(practice_items)").fetchall()}
        if cols and "content_options" not in cols:
            conn.execute("ALTER TABLE practice_items ADD COLUMN content_options TEXT DEFAULT ''")
        stats = practice_cycles.migrate_existing_data(conn, is_mysql=False)
        conn.commit()
        return stats
    finally:
        conn.close()


def migrate_mysql() -> tuple[str, bool]:
    url = os.environ.get("DATABASE_URL") or os.environ.get("MYSQL_URL") or ""
    if not url.startswith("mysql"):
        return "mysql: skipped (no DATABASE_URL)", True
    try:
        from src.database_mysql import MySQLBackend
    except Exception as e:
        return f"mysql: 导入 MySQLBackend 失败 ({type(e).__name__}: {e})", False
    try:
        backend = MySQLBackend(url)
        with backend._get_connection() as conn:  # noqa: SLF001
            stats = practice_cycles.migrate_existing_data(conn, is_mysql=True)
            conn.commit()
        return (
            f"mysql: ok (cycles_created={stats['cycles_created']}, "
            f"assignment_snapshots={stats['assignment_snapshots_created']}, "
            f"item_snapshots={stats['item_snapshots_created']})"
        ), True
    except Exception as e:
        return f"mysql: 迁移失败 ({type(e).__name__}: {e})", False


def main() -> int:
    db_path = os.environ.get("DIZI_DB_PATH") or str(ROOT / "data" / "dizi.db")
    if Path(db_path).exists():
        stats = migrate_sqlite(db_path)
        print(
            f"sqlite: ok (cycles_created={stats['cycles_created']}, "
            f"assignment_snapshots={stats['assignment_snapshots_created']}, "
            f"item_snapshots={stats['item_snapshots_created']})"
        )
    else:
        print(f"sqlite: 找不到 {db_path}, 跳过")

    mysql_msg, mysql_ok = migrate_mysql()
    print(mysql_msg)
    return 0 if mysql_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
