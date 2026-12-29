"""练习周期（practice_cycles）与科目周期环节快照（practice_item_cycle_sessions）数据层。

设计目标：
1. 与现有「期 / stage」概念（weekly_assignments.stage_order / lesson_date / stage_start / stage_end）自然对齐，
   同时支持在 /config/practice 上手动开启新周期。
2. 每个周期保留各小科目在该周期的完整 session 组合快照（sessions_json），互不覆盖。
3. 开启新周期（无论是手动开启还是录入新课老师要求触发）时，默认复制上一个周期的 session 组合。
4. 当前（最新）周期的修改自动物化回 practice_items.content_options，保证所有既有消费方
   （/api/items、practice-dsh、practice、小程序等）零破坏、实时一致；编辑历史周期不会污染当前周期。
5. 单一实现同时支持 SQLite 与 MySQL。
"""
from __future__ import annotations

from contextlib import closing
import datetime as dt
import json
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .practice_session_codec import (
    parse_practice_sessions,
    serialize_practice_sessions,
)

_DATE_FIELDS = ("lesson_date", "start_date", "end_date")
_DATETIME_FIELDS = ("created_at", "updated_at")


def _to_date_str(v: Any) -> Optional[str]:
    if v is None or v == "":
        return None
    if isinstance(v, dt.datetime):
        return v.date().isoformat()
    if isinstance(v, dt.date):
        return v.isoformat()
    s = str(v).strip()
    return s[:10] if s else None


def _normalize_row(row: Dict[str, Any]) -> Dict[str, Any]:
    for k in _DATE_FIELDS:
        if k in row:
            row[k] = _to_date_str(row[k])
    for k in _DATETIME_FIELDS:
        if k in row and row[k] is not None:
            row[k] = str(row[k])
    return row


def _exec_write(
    conn, is_mysql: bool, sql: str, params: Sequence[Any] = ()
) -> Tuple[int, Optional[int]]:
    with closing(conn.cursor()) as cur:
        if is_mysql:
            cur.execute(sql.replace("?", "%s"), params)
        else:
            cur.execute(sql, params)
        rowcount = int(cur.rowcount or 0)
        lastrowid = getattr(cur, "lastrowid", None)
        return rowcount, (int(lastrowid) if lastrowid is not None else None)


def _query_dicts(conn, is_mysql: bool, sql: str, params: Sequence[Any] = ()) -> List[Dict[str, Any]]:
    with closing(conn.cursor()) as cur:
        if is_mysql:
            cur.execute(sql.replace("?", "%s"), params)
        else:
            cur.execute(sql, params)
        rows = cur.fetchall()
        if not rows:
            return []
        first = rows[0]
        if isinstance(first, dict):
            return [_normalize_row(dict(r)) for r in rows]
        cols = [d[0] for d in cur.description]
        return [_normalize_row(dict(zip(cols, r))) for r in rows]


def _query_one(conn, is_mysql: bool, sql: str, params: Sequence[Any] = ()) -> Optional[Dict[str, Any]]:
    rows = _query_dicts(conn, is_mysql, sql, params)
    return rows[0] if rows else None


def _now_str() -> str:
    return dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _default_cycle_name(stage_order: Optional[int], lesson_date: Optional[str], start_date: Optional[str]) -> str:
    if stage_order is not None and stage_order > 0:
        return f"第 {int(stage_order)} 期"
    if lesson_date:
        return f"{lesson_date} 周期"
    if start_date:
        return f"{start_date} 周期"
    return "初始周期"


def _cycle_sort_key(cycle: Dict[str, Any]) -> Tuple[float, str, int]:
    """统一周期排序键（越大越新）：(stage_order, lesson_date|start_date, id)。"""
    so = cycle.get("stage_order")
    order_val = float(so) if so is not None else 0.0
    date_val = str(cycle.get("lesson_date") or cycle.get("start_date") or "")[:10]
    return (order_val, date_val, int(cycle.get("id") or 0))


_ENSURED_MYSQL_TARGETS: set = set()


def reset_ensure_cache() -> None:
    """清空 MySQL 建表缓存（主要用于测试或切库）。"""
    _ENSURED_MYSQL_TARGETS.clear()


def _ensure_tables_if_needed(conn, is_mysql: bool = False) -> None:
    """仅在必要时建表：MySQL 按底层连接 (host, port, db) 缓存，避免热路径重复 DDL 与隐式提交。"""
    if is_mysql:
        raw = conn
        for _ in range(4):
            nxt = getattr(raw, "_con", None)
            if nxt is None:
                break
            raw = nxt
        raw_host = getattr(raw, "host", None)
        raw_port = getattr(raw, "port", None)
        raw_db = getattr(raw, "db", None)
        if isinstance(raw_host, bytes):
            raw_host = raw_host.decode("utf-8", errors="ignore")
        if isinstance(raw_db, bytes):
            raw_db = raw_db.decode("utf-8", errors="ignore")
        key = (raw_host, raw_port, raw_db)
        if key == (None, None, None):
            ensure_tables(conn, True)
            return
        if key in _ENSURED_MYSQL_TARGETS:
            return
        ensure_tables(conn, True)
        _ENSURED_MYSQL_TARGETS.add(key)
    else:
        ensure_tables(conn, False)


def ensure_tables(conn, is_mysql: bool = False) -> None:
    """幂等建表：practice_cycles 与 practice_item_cycle_sessions。"""
    if is_mysql:
        _exec_write(
            conn,
            True,
            """
            CREATE TABLE IF NOT EXISTS practice_cycles (
                id BIGINT AUTO_INCREMENT PRIMARY KEY,
                name VARCHAR(255) NOT NULL DEFAULT '',
                stage_order BIGINT NULL,
                lesson_date DATE NULL,
                start_date DATE NULL,
                end_date DATE NULL,
                source VARCHAR(32) NOT NULL DEFAULT 'manual',
                created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                UNIQUE KEY idx_practice_cycles_lesson_date (lesson_date),
                INDEX idx_practice_cycles_order (stage_order, lesson_date)
            )
            """,
        )
        _exec_write(
            conn,
            True,
            """
            CREATE TABLE IF NOT EXISTS practice_item_cycle_sessions (
                id BIGINT AUTO_INCREMENT PRIMARY KEY,
                cycle_id BIGINT NOT NULL,
                item_id BIGINT NOT NULL,
                sessions_json TEXT NOT NULL,
                source VARCHAR(32) NOT NULL DEFAULT 'manual',
                created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                UNIQUE KEY idx_pics_cycle_item (cycle_id, item_id),
                INDEX idx_pics_item (item_id),
                INDEX idx_pics_cycle (cycle_id)
            )
            """,
        )
    else:
        _exec_write(
            conn,
            False,
            """
            CREATE TABLE IF NOT EXISTS practice_cycles (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL DEFAULT '',
                stage_order INTEGER,
                lesson_date DATE UNIQUE,
                start_date DATE,
                end_date DATE,
                source TEXT NOT NULL DEFAULT 'manual',
                created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """,
        )
        _exec_write(
            conn,
            False,
            "CREATE INDEX IF NOT EXISTS idx_practice_cycles_order ON practice_cycles(stage_order, lesson_date)",
        )
        _exec_write(
            conn,
            False,
            """
            CREATE TABLE IF NOT EXISTS practice_item_cycle_sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                cycle_id INTEGER NOT NULL,
                item_id INTEGER NOT NULL,
                sessions_json TEXT NOT NULL DEFAULT '[]',
                source TEXT NOT NULL DEFAULT 'manual',
                created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(cycle_id, item_id)
            )
            """,
        )
        _exec_write(
            conn,
            False,
            "CREATE INDEX IF NOT EXISTS idx_pics_item ON practice_item_cycle_sessions(item_id)",
        )
        _exec_write(
            conn,
            False,
            "CREATE INDEX IF NOT EXISTS idx_pics_cycle ON practice_item_cycle_sessions(cycle_id)",
        )


def _table_has_column(conn, is_mysql: bool, table: str, column: str) -> bool:
    if is_mysql:
        row = _query_one(
            conn,
            True,
            """
            SELECT COUNT(*) AS c FROM information_schema.COLUMNS
            WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = ? AND COLUMN_NAME = ?
            """,
            (table, column),
        )
        return bool(row and row.get("c"))
    rows = _query_dicts(conn, False, f"PRAGMA table_info({table})")
    return any(r.get("name") == column for r in rows)


def _upsert_snapshot(
    conn,
    is_mysql: bool,
    cycle_id: int,
    item_id: int,
    sessions: List[Dict[str, Any]],
    source: str,
) -> None:
    now = _now_str()
    sessions_json = json.dumps(sessions, ensure_ascii=False)
    if is_mysql:
        _exec_write(
            conn,
            True,
            """
            INSERT INTO practice_item_cycle_sessions
                (cycle_id, item_id, sessions_json, source, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON DUPLICATE KEY UPDATE
                sessions_json = VALUES(sessions_json),
                source = VALUES(source),
                updated_at = VALUES(updated_at)
            """,
            (cycle_id, item_id, sessions_json, source, now, now),
        )
    else:
        _exec_write(
            conn,
            False,
            """
            INSERT INTO practice_item_cycle_sessions
                (cycle_id, item_id, sessions_json, source, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(cycle_id, item_id) DO UPDATE SET
                sessions_json = excluded.sessions_json,
                source = excluded.source,
                updated_at = excluded.updated_at
            """,
            (cycle_id, item_id, sessions_json, source, now, now),
        )


def _insert_snapshot_if_missing(
    conn,
    is_mysql: bool,
    cycle_id: int,
    item_id: int,
    sessions_json: str,
    source: str,
) -> int:
    now = _now_str()
    if is_mysql:
        rowcount, _ = _exec_write(
            conn,
            True,
            """
            INSERT IGNORE INTO practice_item_cycle_sessions
                (cycle_id, item_id, sessions_json, source, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (cycle_id, item_id, sessions_json, source, now, now),
        )
    else:
        rowcount, _ = _exec_write(
            conn,
            False,
            """
            INSERT OR IGNORE INTO practice_item_cycle_sessions
                (cycle_id, item_id, sessions_json, source, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (cycle_id, item_id, sessions_json, source, now, now),
        )
    return rowcount


def _update_item_content_options_in_conn(conn, is_mysql: bool, item_id: int, content_options: str) -> None:
    _exec_write(
        conn,
        is_mysql,
        "UPDATE practice_items SET content_options = ? WHERE item_id = ?",
        (content_options or "", item_id),
    )


def _get_all_cycles_raw(conn, is_mysql: bool) -> List[Dict[str, Any]]:
    rows = _query_dicts(conn, is_mysql, "SELECT * FROM practice_cycles")
    rows.sort(key=_cycle_sort_key, reverse=True)
    return rows


def _list_cycles_no_ensure(conn, is_mysql: bool = False) -> List[Dict[str, Any]]:
    cycles = _get_all_cycles_raw(conn, is_mysql)
    if not cycles:
        return []
    count_rows = _query_dicts(
        conn,
        is_mysql,
        "SELECT cycle_id, COUNT(*) AS cnt FROM practice_item_cycle_sessions GROUP BY cycle_id",
    )
    counts = {int(r["cycle_id"]): int(r["cnt"]) for r in count_rows}
    current_id = int(cycles[0]["id"])
    for c in cycles:
        cid = int(c["id"])
        c["id"] = cid
        c["is_current"] = cid == current_id
        c["item_count"] = counts.get(cid, 0)
    return cycles


def list_cycles(conn, is_mysql: bool = False) -> List[Dict[str, Any]]:
    """按最新优先返回所有练习周期，附带 is_current 与 item_count。"""
    _ensure_tables_if_needed(conn, is_mysql)
    return _list_cycles_no_ensure(conn, is_mysql)


def _get_cycle_by_id_no_ensure(conn, is_mysql: bool, cycle_id: int) -> Optional[Dict[str, Any]]:
    cycles = _list_cycles_no_ensure(conn, is_mysql)
    for c in cycles:
        if c["id"] == int(cycle_id):
            return c
    return None


def get_cycle_by_id(conn, is_mysql: bool, cycle_id: int) -> Optional[Dict[str, Any]]:
    _ensure_tables_if_needed(conn, is_mysql)
    return _get_cycle_by_id_no_ensure(conn, is_mysql, cycle_id)


def get_current_cycle(conn, is_mysql: bool = False) -> Optional[Dict[str, Any]]:
    _ensure_tables_if_needed(conn, is_mysql)
    cycles = _list_cycles_no_ensure(conn, is_mysql)
    return cycles[0] if cycles else None


def _bootstrap_initial_cycle_if_needed(conn, is_mysql: bool) -> Optional[Dict[str, Any]]:
    """当尚无任何周期记录、但已有科目配置了 content_options 时，先建「初始周期」保底历史。"""
    if _get_all_cycles_raw(conn, is_mysql):
        return None
    if not _table_has_column(conn, is_mysql, "practice_items", "content_options"):
        return None
    items = _query_dicts(
        conn,
        is_mysql,
        "SELECT item_id, content_options FROM practice_items WHERE content_options IS NOT NULL AND content_options != ''",
    )
    parsed_items = []
    for it in items:
        sessions = parse_practice_sessions(it.get("content_options"))
        if sessions:
            parsed_items.append((int(it["item_id"]), sessions))
    if not parsed_items:
        return None

    now = _now_str()
    _, lastrowid = _exec_write(
        conn,
        is_mysql,
        """
        INSERT INTO practice_cycles (name, stage_order, lesson_date, start_date, end_date, source, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        ("初始周期", 0, None, None, None, "migration", now, now),
    )
    cycle_id = int(lastrowid)
    for item_id, sessions in parsed_items:
        _upsert_snapshot(conn, is_mysql, cycle_id, item_id, sessions, source="migration")
    return _query_one(conn, is_mysql, "SELECT * FROM practice_cycles WHERE id = ?", (cycle_id,))


def _copy_sessions_from_cycle(
    conn,
    is_mysql: bool,
    from_cycle_id: Optional[int],
    to_cycle_id: int,
    include_fallback_from_items: bool = True,
) -> int:
    """把 from_cycle_id 的所有科目 session 组合复制到 to_cycle_id（source='copied'）。"""
    copied = 0
    if from_cycle_id is not None:
        rows = _query_dicts(
            conn,
            is_mysql,
            "SELECT item_id, sessions_json FROM practice_item_cycle_sessions WHERE cycle_id = ?",
            (from_cycle_id,),
        )
        for r in rows:
            copied += _insert_snapshot_if_missing(
                conn,
                is_mysql,
                to_cycle_id,
                int(r["item_id"]),
                str(r.get("sessions_json") or "[]"),
                source="copied",
            )

    if include_fallback_from_items and _table_has_column(conn, is_mysql, "practice_items", "content_options"):
        # 对于尚未进入上一周期但 practice_items 已有预置的科目，一并带入新周期（INSERT IGNORE 不会覆盖上面已复制的行）
        items = _query_dicts(
            conn,
            is_mysql,
            "SELECT item_id, content_options FROM practice_items WHERE content_options IS NOT NULL AND content_options != ''",
        )
        for it in items:
            sessions = parse_practice_sessions(it.get("content_options"))
            if not sessions:
                continue
            copied += _insert_snapshot_if_missing(
                conn,
                is_mysql,
                to_cycle_id,
                int(it["item_id"]),
                json.dumps(sessions, ensure_ascii=False),
                source="copied",
            )
    return copied


def _find_preceding_cycle(all_cycles: List[Dict[str, Any]], target_cycle: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    target_key = _cycle_sort_key(target_cycle)
    target_id = int(target_cycle["id"])
    earlier = [c for c in all_cycles if int(c["id"]) != target_id and _cycle_sort_key(c) < target_key]
    if not earlier:
        return None
    return max(earlier, key=_cycle_sort_key)


def create_cycle(
    conn,
    is_mysql: bool = False,
    name: Optional[str] = None,
    stage_order: Optional[int] = None,
    lesson_date: Optional[str] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    source: str = "manual",
    copy_from_cycle_id: Optional[int] = None,
) -> Dict[str, Any]:
    """手动或程序开启一个新练习周期，默认复制上一个周期的全部 item session 组合。"""
    _ensure_tables_if_needed(conn, is_mysql)
    lesson_date_s = _to_date_str(lesson_date)
    start_date_s = _to_date_str(start_date) or dt.date.today().isoformat()
    end_date_s = _to_date_str(end_date)

    # 先保底已有 content_options 到初始周期
    _bootstrap_initial_cycle_if_needed(conn, is_mysql)

    existing_cycles = _get_all_cycles_raw(conn, is_mysql)
    if lesson_date_s:
        dup = next((c for c in existing_cycles if c.get("lesson_date") == lesson_date_s), None)
        if dup is not None:
            raise ValueError(f"上课日期 {lesson_date_s} 对应的练习周期已存在")

    source_cycle: Optional[Dict[str, Any]] = None
    if copy_from_cycle_id is not None:
        source_cycle = next((c for c in existing_cycles if int(c["id"]) == int(copy_from_cycle_id)), None)
        if source_cycle is None:
            raise LookupError(f"周期 {copy_from_cycle_id} 不存在")
    elif existing_cycles:
        source_cycle = existing_cycles[0]

    if stage_order is None:
        max_order = max((int(c["stage_order"]) for c in existing_cycles if c.get("stage_order") is not None), default=0)
        stage_order_val = max(max_order, 0) + 1
    else:
        stage_order_val = int(stage_order)

    cycle_name = (name or "").strip() or _default_cycle_name(stage_order_val, lesson_date_s, start_date_s)
    now = _now_str()
    _, lastrowid = _exec_write(
        conn,
        is_mysql,
        """
        INSERT INTO practice_cycles (name, stage_order, lesson_date, start_date, end_date, source, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (cycle_name, stage_order_val, lesson_date_s, start_date_s, end_date_s, source, now, now),
    )
    new_id = int(lastrowid)

    all_cycles = _get_all_cycles_raw(conn, is_mysql)
    new_cycle = next(c for c in all_cycles if int(c["id"]) == new_id)
    is_current = int(all_cycles[0]["id"]) == new_id

    if source_cycle is None:
        source_cycle = _find_preceding_cycle(all_cycles, new_cycle)

    copied = _copy_sessions_from_cycle(
        conn,
        is_mysql,
        from_cycle_id=int(source_cycle["id"]) if source_cycle else None,
        to_cycle_id=new_id,
        include_fallback_from_items=is_current,
    )

    # 若显式从更早的历史周期复制，且新周期成为当前周期，同步物化回 practice_items.content_options
    materialized: List[Tuple[int, List[Dict[str, Any]]]] = []
    if copy_from_cycle_id is not None and is_current:
        rows = _query_dicts(
            conn,
            is_mysql,
            "SELECT item_id, sessions_json FROM practice_item_cycle_sessions WHERE cycle_id = ?",
            (new_id,),
        )
        for r in rows:
            sessions = parse_practice_sessions(r.get("sessions_json"))
            _update_item_content_options_in_conn(
                conn, is_mysql, int(r["item_id"]), serialize_practice_sessions(sessions)
            )
            materialized.append((int(r["item_id"]), sessions))

    refreshed = _get_cycle_by_id_no_ensure(conn, is_mysql, new_id)
    return {"cycle": refreshed, "copied_items": copied, "materialized": materialized}


def sync_assignment_cycle_sessions(
    conn,
    is_mysql: bool,
    lesson_date: str,
    stage_order: Optional[int],
    stage_start: Optional[str],
    stage_end: Optional[str],
    item_sessions: List[Tuple[int, List[Dict[str, Any]]]],
    clear_item_ids: Optional[Sequence[int]] = None,
    stage_order_explicit: bool = False,
) -> Dict[str, Any]:
    """老师要求保存/更新时同步对应周期和各科目的练习环节。

    - 若该 lesson_date 尚未建周期：先保底既有数据（若无周期），创建新周期，
      并默认复制紧邻上一周期的全部 item session 组合。
    - 再把本次老师要求中设置了 sessions 的科目写入该周期（source='assignment'）。
    - 若该周期为最新（当前）周期，同时同步到 practice_items.content_options；
      若修改的是历史周期，仅更新该历史周期快照，不覆盖当前周期或更新的周期。
    """
    _ensure_tables_if_needed(conn, is_mysql)
    ld_str = _to_date_str(lesson_date)
    if not ld_str:
        return {"cycle_id": None, "is_current": False, "synced_item_ids": []}
    s_start = _to_date_str(stage_start)
    s_end = _to_date_str(stage_end)

    existing = _query_one(
        conn, is_mysql, "SELECT * FROM practice_cycles WHERE lesson_date = ?", (ld_str,)
    )
    now = _now_str()
    created_new = False

    if existing is None:
        _bootstrap_initial_cycle_if_needed(conn, is_mysql)
        existing_cycles = _get_all_cycles_raw(conn, is_mysql)
        latest_lesson_date = max(
            (str(c.get("lesson_date") or "")[:10] for c in existing_cycles if c.get("lesson_date")),
            default="",
        )
        is_newest_lesson = (not latest_lesson_date) or (ld_str >= latest_lesson_date)
        max_order = max(
            (int(c["stage_order"]) for c in existing_cycles if c.get("stage_order") is not None),
            default=0,
        )
        if stage_order is not None:
            resolved_stage_order: Optional[int] = int(stage_order)
            if (not stage_order_explicit) and is_newest_lesson:
                resolved_stage_order = max(resolved_stage_order, max(max_order, 0) + 1)
        else:
            if not existing_cycles or is_newest_lesson:
                resolved_stage_order = max(max_order, 0) + 1
            else:
                resolved_stage_order = None
        cycle_name = _default_cycle_name(resolved_stage_order, ld_str, s_start)
        _, lastrowid = _exec_write(
            conn,
            is_mysql,
            """
            INSERT INTO practice_cycles
                (name, stage_order, lesson_date, start_date, end_date, source, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (cycle_name, resolved_stage_order, ld_str, s_start, s_end, "assignment", now, now),
        )
        cycle_id = int(lastrowid)
        created_new = True
    else:
        cycle_id = int(existing["id"])
        if (not stage_order_explicit) and existing.get("stage_order") is not None:
            resolved_stage_order = existing.get("stage_order")
        elif stage_order is not None:
            resolved_stage_order = int(stage_order)
        else:
            resolved_stage_order = existing.get("stage_order")
        new_name = existing.get("name") or _default_cycle_name(resolved_stage_order, ld_str, s_start)
        # 如果是系统默认「第 N 期」命名且 stage_order 变化，跟随更新
        if (
            existing.get("source") == "assignment"
            and resolved_stage_order is not None
            and resolved_stage_order > 0
        ):
            old_default = _default_cycle_name(
                existing.get("stage_order"), ld_str, existing.get("start_date")
            )
            if existing.get("name") in ("", old_default):
                new_name = _default_cycle_name(resolved_stage_order, ld_str, s_start)
        _exec_write(
            conn,
            is_mysql,
            """
            UPDATE practice_cycles
            SET name = ?, stage_order = ?, start_date = ?, end_date = ?, updated_at = ?
            WHERE id = ?
            """,
            (new_name, resolved_stage_order, s_start, s_end, now, cycle_id),
        )

    all_cycles = _get_all_cycles_raw(conn, is_mysql)
    this_cycle = next(c for c in all_cycles if int(c["id"]) == cycle_id)
    is_current = int(all_cycles[0]["id"]) == cycle_id

    if created_new:
        prev_cycle = _find_preceding_cycle(all_cycles, this_cycle)
        _copy_sessions_from_cycle(
            conn,
            is_mysql,
            from_cycle_id=int(prev_cycle["id"]) if prev_cycle else None,
            to_cycle_id=cycle_id,
            include_fallback_from_items=is_current,
        )

    # 校验哪些 item_id 真实存在于 practice_items（避免历史测试中的虚拟 item_id 写入脏快照）
    valid_ids = {
        int(r["item_id"])
        for r in _query_dicts(conn, is_mysql, "SELECT item_id FROM practice_items")
    }

    synced_ids: List[int] = []
    for raw_item_id, raw_sessions in item_sessions:
        try:
            iid = int(raw_item_id)
        except (TypeError, ValueError):
            continue
        if iid not in valid_ids:
            continue
        sessions = parse_practice_sessions(raw_sessions)
        if not sessions:
            continue
        _upsert_snapshot(conn, is_mysql, cycle_id, iid, sessions, source="assignment")
        if is_current:
            _update_item_content_options_in_conn(
                conn, is_mysql, iid, serialize_practice_sessions(sessions)
            )
        synced_ids.append(iid)

    for raw_item_id in (clear_item_ids or ()):
        try:
            iid = int(raw_item_id)
        except (TypeError, ValueError):
            continue
        if iid not in valid_ids:
            continue
        _upsert_snapshot(conn, is_mysql, cycle_id, iid, [], source="assignment")
        if is_current:
            _update_item_content_options_in_conn(conn, is_mysql, iid, "")
        if iid not in synced_ids:
            synced_ids.append(iid)

    return {
        "cycle_id": cycle_id,
        "is_current": is_current,
        "created_new": created_new,
        "synced_item_ids": synced_ids,
    }


def save_item_sessions_for_cycle(
    conn,
    is_mysql: bool,
    item_id: int,
    content_options: str,
    cycle_id: Optional[int] = None,
    source: str = "manual",
) -> Dict[str, Any]:
    """在 /config/practice 编辑单个科目的 session 组合。

    - cycle_id 为空：写入当前（最新）周期，并同步 practice_items.content_options；
      若尚无任何周期，自动创建「初始周期」并保底其它已有配置的科目。
    - cycle_id 指定：只写入该周期快照；仅当该周期是当前最新周期时同步 practice_items.content_options。
    """
    _ensure_tables_if_needed(conn, is_mysql)
    sessions = parse_practice_sessions(content_options)
    iid = int(item_id)

    all_cycles = _get_all_cycles_raw(conn, is_mysql)
    if cycle_id is not None:
        target = next((c for c in all_cycles if int(c["id"]) == int(cycle_id)), None)
        if target is None:
            raise LookupError(f"周期 {cycle_id} 不存在")
        target_id = int(target["id"])
        is_current = int(all_cycles[0]["id"]) == target_id
    else:
        if not all_cycles:
            # 尚无任何周期 → 创建初始周期，先把其它已有预置的科目也记下来
            now = _now_str()
            _, lastrowid = _exec_write(
                conn,
                is_mysql,
                """
                INSERT INTO practice_cycles
                    (name, stage_order, lesson_date, start_date, end_date, source, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                ("初始周期", 0, None, dt.date.today().isoformat(), None, "manual", now, now),
            )
            target_id = int(lastrowid)
            if _table_has_column(conn, is_mysql, "practice_items", "content_options"):
                others = _query_dicts(
                    conn,
                    is_mysql,
                    "SELECT item_id, content_options FROM practice_items WHERE item_id != ? AND content_options IS NOT NULL AND content_options != ''",
                    (iid,),
                )
                for o in others:
                    o_sessions = parse_practice_sessions(o.get("content_options"))
                    if o_sessions:
                        _insert_snapshot_if_missing(
                            conn,
                            is_mysql,
                            target_id,
                            int(o["item_id"]),
                            json.dumps(o_sessions, ensure_ascii=False),
                            source="migration",
                        )
            is_current = True
        else:
            target_id = int(all_cycles[0]["id"])
            is_current = True

    _upsert_snapshot(conn, is_mysql, target_id, iid, sessions, source=source)
    if is_current:
        _update_item_content_options_in_conn(conn, is_mysql, iid, content_options or "")

    return {
        "cycle_id": target_id,
        "is_current": is_current,
        "sessions": sessions,
    }


def _get_cycle_sessions_map_no_ensure(conn, is_mysql: bool, cycle_id: int) -> Dict[int, Dict[str, Any]]:
    rows = _query_dicts(
        conn,
        is_mysql,
        "SELECT item_id, sessions_json, source, updated_at FROM practice_item_cycle_sessions WHERE cycle_id = ?",
        (int(cycle_id),),
    )
    out: Dict[int, Dict[str, Any]] = {}
    for r in rows:
        out[int(r["item_id"])] = {
            "sessions": parse_practice_sessions(r.get("sessions_json")),
            "source": r.get("source") or "manual",
            "updated_at": r.get("updated_at"),
        }
    return out


def get_cycle_sessions_map(conn, is_mysql: bool, cycle_id: int) -> Dict[int, Dict[str, Any]]:
    """返回 {item_id: {sessions: [...], source: str, updated_at: str}}。"""
    _ensure_tables_if_needed(conn, is_mysql)
    return _get_cycle_sessions_map_no_ensure(conn, is_mysql, cycle_id)


def get_item_history_counts(conn, is_mysql: bool) -> Dict[int, int]:
    """返回 {item_id: 有记录的周期数}。"""
    _ensure_tables_if_needed(conn, is_mysql)
    rows = _query_dicts(
        conn,
        is_mysql,
        "SELECT item_id, COUNT(*) AS cnt FROM practice_item_cycle_sessions GROUP BY item_id",
    )
    return {int(r["item_id"]): int(r["cnt"]) for r in rows}


def get_item_session_history(conn, is_mysql: bool, item_id: int) -> List[Dict[str, Any]]:
    """返回单个小科目在所有周期的 session 组合历史（最新周期在前）。"""
    _ensure_tables_if_needed(conn, is_mysql)
    cycles = _list_cycles_no_ensure(conn, is_mysql)
    if not cycles:
        return []
    rows = _query_dicts(
        conn,
        is_mysql,
        """
        SELECT cycle_id, sessions_json, source, created_at, updated_at
        FROM practice_item_cycle_sessions
        WHERE item_id = ?
        """,
        (int(item_id),),
    )
    by_cycle = {int(r["cycle_id"]): r for r in rows}
    history: List[Dict[str, Any]] = []
    for c in cycles:
        snap = by_cycle.get(c["id"])
        if snap is None:
            continue
        history.append({
            "cycle_id": c["id"],
            "cycle_name": c["name"],
            "stage_order": c.get("stage_order"),
            "lesson_date": c.get("lesson_date"),
            "start_date": c.get("start_date"),
            "end_date": c.get("end_date"),
            "is_current": c["is_current"],
            "source": snap.get("source") or "manual",
            "sessions": parse_practice_sessions(snap.get("sessions_json")),
            "updated_at": snap.get("updated_at"),
        })
    return history


def cleanup_assignment_cycle_on_delete(
    conn, is_mysql: bool, lesson_date: str
) -> List[Tuple[int, List[Dict[str, Any]]]]:
    """删除老师要求时，如果对应周期完全是 assignment 自动创建且无人工编辑，一并清理避免脏周期残留。

    返回实际写回 content_options 的 [(item_id, sessions), ...]。
    没删、不是当前周期、或没有回滚时返回 []。
    """
    _ensure_tables_if_needed(conn, is_mysql)
    ld_str = _to_date_str(lesson_date)
    if not ld_str:
        return []
    cycle = _query_one(
        conn, is_mysql, "SELECT * FROM practice_cycles WHERE lesson_date = ?", (ld_str,)
    )
    if not cycle or cycle.get("source") != "assignment":
        return []
    cid = int(cycle["id"])
    manual_row = _query_one(
        conn,
        is_mysql,
        "SELECT COUNT(*) AS cnt FROM practice_item_cycle_sessions WHERE cycle_id = ? AND source = 'manual'",
        (cid,),
    )
    if manual_row and int(manual_row.get("cnt") or 0) > 0:
        return []
    all_cycles = _get_all_cycles_raw(conn, is_mysql)
    was_current = bool(all_cycles and int(all_cycles[0]["id"]) == cid)
    affected_ids = [
        int(r["item_id"])
        for r in _query_dicts(
            conn,
            is_mysql,
            "SELECT item_id FROM practice_item_cycle_sessions WHERE cycle_id = ? AND source = 'assignment'",
            (cid,),
        )
    ]
    _exec_write(conn, is_mysql, "DELETE FROM practice_item_cycle_sessions WHERE cycle_id = ?", (cid,))
    _exec_write(conn, is_mysql, "DELETE FROM practice_cycles WHERE id = ?", (cid,))
    rolled_back: List[Tuple[int, List[Dict[str, Any]]]] = []
    if was_current and affected_ids:
        remaining = _get_all_cycles_raw(conn, is_mysql)
        prev_map = (
            _get_cycle_sessions_map_no_ensure(conn, is_mysql, int(remaining[0]["id"]))
            if remaining
            else {}
        )
        for iid in affected_ids:
            prev_sessions = prev_map[iid]["sessions"] if iid in prev_map else []
            _update_item_content_options_in_conn(
                conn, is_mysql, iid, serialize_practice_sessions(prev_sessions)
            )
            rolled_back.append((iid, prev_sessions))
    return rolled_back


def cleanup_item_history(conn, is_mysql: bool, item_id: int) -> None:
    _ensure_tables_if_needed(conn, is_mysql)
    _exec_write(
        conn,
        is_mysql,
        "DELETE FROM practice_item_cycle_sessions WHERE item_id = ?",
        (int(item_id),),
    )


def merge_item_history(conn, is_mysql: bool, from_id: int, to_id: int) -> None:
    """合并小科目时迁移历史快照：目标科目已有同周期快照则保留目标，否则迁移。"""
    _ensure_tables_if_needed(conn, is_mysql)
    rows = _query_dicts(
        conn,
        is_mysql,
        "SELECT cycle_id, sessions_json, source FROM practice_item_cycle_sessions WHERE item_id = ?",
        (int(from_id),),
    )
    for r in rows:
        _insert_snapshot_if_missing(
            conn,
            is_mysql,
            int(r["cycle_id"]),
            int(to_id),
            str(r.get("sessions_json") or "[]"),
            str(r.get("source") or "manual"),
        )
    _exec_write(
        conn,
        is_mysql,
        "DELETE FROM practice_item_cycle_sessions WHERE item_id = ?",
        (int(from_id),),
    )


def migrate_existing_data(conn, is_mysql: bool = False) -> Dict[str, Any]:
    """幂等迁移：建表 + 从现有 weekly_assignments 与 practice_items.content_options 回填周期历史。"""
    ensure_tables(conn, is_mysql)
    stats = {
        "cycles_created": 0,
        "assignment_snapshots_created": 0,
        "item_snapshots_created": 0,
    }
    now = _now_str()

    # 1. 回填所有已有 weekly_assignments → practice_cycles
    existing_lessons = {
        c["lesson_date"]: int(c["id"])
        for c in _get_all_cycles_raw(conn, is_mysql)
        if c.get("lesson_date")
    }
    valid_item_ids = {
        int(r["item_id"])
        for r in _query_dicts(conn, is_mysql, "SELECT item_id FROM practice_items")
    }

    wa_rows = _query_dicts(
        conn,
        is_mysql,
        "SELECT lesson_date, stage_order, stage_start, stage_end, items FROM weekly_assignments ORDER BY lesson_date ASC",
    )
    for wa in wa_rows:
        ld_str = _to_date_str(wa.get("lesson_date"))
        if not ld_str:
            continue
        stage_order = wa.get("stage_order")
        if stage_order is not None:
            try:
                stage_order = int(stage_order)
            except (TypeError, ValueError):
                stage_order = None
        s_start = _to_date_str(wa.get("stage_start"))
        s_end = _to_date_str(wa.get("stage_end"))

        if ld_str in existing_lessons:
            cycle_id = existing_lessons[ld_str]
        else:
            name = _default_cycle_name(stage_order, ld_str, s_start)
            _, lastrowid = _exec_write(
                conn,
                is_mysql,
                """
                INSERT INTO practice_cycles
                    (name, stage_order, lesson_date, start_date, end_date, source, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (name, stage_order, ld_str, s_start, s_end, "assignment", now, now),
            )
            cycle_id = int(lastrowid)
            existing_lessons[ld_str] = cycle_id
            stats["cycles_created"] += 1

        raw_items = wa.get("items")
        if isinstance(raw_items, str):
            try:
                raw_items = json.loads(raw_items)
            except (TypeError, ValueError):
                raw_items = []
        if isinstance(raw_items, list):
            for it in raw_items:
                if not isinstance(it, dict):
                    continue
                iid = it.get("item_id")
                if iid is None:
                    continue
                try:
                    iid = int(iid)
                except (TypeError, ValueError):
                    continue
                if iid not in valid_item_ids:
                    continue
                raw_sessions = it.get("sessions")
                if not isinstance(raw_sessions, list) or not raw_sessions:
                    continue
                sessions = parse_practice_sessions(raw_sessions)
                if not sessions:
                    continue
                stats["assignment_snapshots_created"] += _insert_snapshot_if_missing(
                    conn,
                    is_mysql,
                    cycle_id,
                    iid,
                    json.dumps(sessions, ensure_ascii=False),
                    source="assignment",
                )

    # 2. 把现有 practice_items.content_options 回填到最新周期（若无任何周期则建「初始周期」）
    if _table_has_column(conn, is_mysql, "practice_items", "content_options"):
        item_rows = _query_dicts(
            conn,
            is_mysql,
            "SELECT item_id, content_options FROM practice_items WHERE content_options IS NOT NULL AND content_options != ''",
        )
        parsed_items = []
        for it in item_rows:
            sessions = parse_practice_sessions(it.get("content_options"))
            if sessions:
                parsed_items.append((int(it["item_id"]), sessions))

        if parsed_items:
            all_cycles = _get_all_cycles_raw(conn, is_mysql)
            if all_cycles:
                latest_id = int(all_cycles[0]["id"])
            else:
                _, lastrowid = _exec_write(
                    conn,
                    is_mysql,
                    """
                    INSERT INTO practice_cycles
                        (name, stage_order, lesson_date, start_date, end_date, source, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    ("初始周期", 0, None, None, None, "migration", now, now),
                )
                latest_id = int(lastrowid)
                stats["cycles_created"] += 1

            for iid, sessions in parsed_items:
                stats["item_snapshots_created"] += _insert_snapshot_if_missing(
                    conn,
                    is_mysql,
                    latest_id,
                    iid,
                    json.dumps(sessions, ensure_ascii=False),
                    source="migration",
                )

    return stats
