"""Item 级练习环节（session）备选库数据层.

设计原则:
- 全部 SQL 通过 src.db_adapter 执行，SQLite / MySQL 双后端兼容。
- practice_item_session_library 存储某科目下所有历史/预置 session 备选条目；
  practice_items.content_options 仅存当前 is_visible=1 的展示集合（向后兼容全部老消费者）。
- 取消勾选展示（is_visible=0）绝不物理删除，仅显式调用 delete_library_entry 才删除。
"""

from __future__ import annotations

import logging
from typing import Dict, List, Optional

import src.database as db_module
from src import db_adapter
from src import practice as practice_module

logger = logging.getLogger(__name__)

MAX_LIBRARY_ENTRIES = 200
MAX_VISIBLE_ENTRIES = 20
MAX_NAME_LEN = 50
MAX_REQ_LEN = 200
ALLOWED_NOTES = ("♩", "♪", "♬")
BPM_MIN = 40
BPM_MAX = 200

_SQLITE_DDL = """
CREATE TABLE IF NOT EXISTS practice_item_session_library (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    item_id      INTEGER NOT NULL,
    name         TEXT NOT NULL,
    bpm          INTEGER NULL,
    note         TEXT NOT NULL DEFAULT '♩',
    requirement  TEXT NOT NULL DEFAULT '',
    is_visible   INTEGER NOT NULL DEFAULT 1,
    sort_order   INTEGER NOT NULL DEFAULT 0,
    source       TEXT NOT NULL DEFAULT 'config',
    last_used_at DATETIME NULL,
    created_at   DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at   DATETIME DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(item_id, name)
)
"""

_SQLITE_INDEX_DDL = (
    "CREATE INDEX IF NOT EXISTS idx_pisl_item_vis "
    "ON practice_item_session_library(item_id, is_visible, sort_order)"
)

_MYSQL_DDL = """
CREATE TABLE IF NOT EXISTS practice_item_session_library (
    id           BIGINT AUTO_INCREMENT PRIMARY KEY,
    item_id      BIGINT NOT NULL,
    name         VARCHAR(100) NOT NULL,
    bpm          INT NULL,
    note         VARCHAR(8) NOT NULL DEFAULT '♩',
    requirement  VARCHAR(255) NOT NULL DEFAULT '',
    is_visible   TINYINT(1) NOT NULL DEFAULT 1,
    sort_order   INT NOT NULL DEFAULT 0,
    source       VARCHAR(32) NOT NULL DEFAULT 'config',
    last_used_at DATETIME NULL,
    created_at   DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at   DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE KEY idx_pisl_item_name (item_id, name),
    INDEX idx_pisl_item_vis (item_id, is_visible, sort_order)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
"""


def ensure_table(conn, is_mysql: bool) -> None:
    """幂等建表（SQLite / MySQL 双端兼容）."""
    if is_mysql:
        db_adapter.execute(conn, _MYSQL_DDL)
    else:
        db_adapter.execute(conn, _SQLITE_DDL)
        db_adapter.execute(conn, _SQLITE_INDEX_DDL)


def _format_entry(row: Dict) -> Dict:
    bpm_raw = row.get("bpm")
    bpm = int(bpm_raw) if bpm_raw is not None and str(bpm_raw).strip() != "" else None
    note = row.get("note") or "♩"
    if note not in ALLOWED_NOTES:
        note = "♩"
    return {
        "id": int(row["id"]),
        "item_id": int(row["item_id"]),
        "name": str(row.get("name") or ""),
        "bpm": bpm,
        "note": note,
        "requirement": str(row.get("requirement") or ""),
        "is_visible": 1 if row.get("is_visible") else 0,
        "sort_order": int(row.get("sort_order") or 0),
        "source": str(row.get("source") or "config"),
        "last_used_at": row.get("last_used_at"),
        "created_at": row.get("created_at"),
        "updated_at": row.get("updated_at"),
    }


def _fetch_entries(conn, item_id: int) -> List[Dict]:
    rows = db_adapter.execute_dicts(
        conn,
        "SELECT id, item_id, name, bpm, note, requirement, is_visible, sort_order, "
        "source, last_used_at, created_at, updated_at "
        "FROM practice_item_session_library "
        "WHERE item_id = ? "
        "ORDER BY is_visible DESC, sort_order ASC, id ASC",
        (int(item_id),),
    )
    return [_format_entry(r) for r in rows]


def _insert_ignore_sql(is_mysql: bool) -> str:
    verb = "INSERT IGNORE INTO" if is_mysql else "INSERT OR IGNORE INTO"
    return (
        f"{verb} practice_item_session_library "
        "(item_id, name, bpm, note, requirement, is_visible, sort_order, source) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?)"
    )


def ensure_item_backfilled(
    conn,
    is_mysql: bool,
    item_id: int,
    override_content_options: Optional[str] = None,
) -> int:
    """若该 item 在备选库尚无记录且存在历史 content_options，则幂等回填（is_visible=1, source='backfill'）."""
    cur = db_adapter.execute(
        conn,
        "SELECT COUNT(*) FROM practice_item_session_library WHERE item_id = ?",
        (int(item_id),),
    )
    existing_count = int(cur.fetchone()[0] or 0)
    if existing_count > 0:
        return 0

    raw_opts = override_content_options
    if raw_opts is None:
        cur = db_adapter.execute(
            conn,
            "SELECT content_options FROM practice_items WHERE item_id = ?",
            (int(item_id),),
        )
        row = cur.fetchone()
        if not row:
            return 0
        raw_opts = row[0]

    sessions = practice_module.parse_practice_sessions(raw_opts)
    if not sessions:
        return 0

    insert_sql = _insert_ignore_sql(is_mysql)
    inserted = 0
    for idx, s in enumerate(sessions[:MAX_LIBRARY_ENTRIES]):
        name = str(s.get("name") or "").strip()[:MAX_NAME_LEN]
        if not name:
            continue
        bpm = s.get("bpm")
        if bpm is not None and not (BPM_MIN <= int(bpm) <= BPM_MAX):
            bpm = None
        note = s.get("note") if s.get("note") in ALLOWED_NOTES else "♩"
        req = str(s.get("requirement") or "").strip()[:MAX_REQ_LEN]
        db_adapter.execute(
            conn,
            insert_sql,
            (int(item_id), name, bpm, note, req, 1, idx, "backfill"),
        )
        inserted += 1
    return inserted


def backfill_all_items(conn=None, is_mysql: Optional[bool] = None) -> Dict[str, int]:
    """全量幂等建表并回填所有已有 practice_items.content_options."""
    own_conn = conn is None
    if own_conn:
        conn, is_mysql = db_adapter.get_conn()
    try:
        ensure_table(conn, bool(is_mysql))
        rows = db_adapter.execute_dicts(
            conn,
            "SELECT item_id, content_options FROM practice_items ORDER BY item_id ASC",
        )
        items_backfilled = 0
        entries_added = 0
        for row in rows:
            added = ensure_item_backfilled(
                conn,
                bool(is_mysql),
                int(row["item_id"]),
                override_content_options=row.get("content_options"),
            )
            if added > 0:
                items_backfilled += 1
                entries_added += added
        conn.commit()
        return {
            "items_checked": len(rows),
            "items_backfilled": items_backfilled,
            "entries_added": entries_added,
        }
    finally:
        if own_conn:
            conn.close()


def _sync_visible_to_content_options(item_id: int, entries: List[Dict]) -> tuple[List[Dict], str]:
    visible_rows = [e for e in entries if e["is_visible"]]
    visible_rows.sort(key=lambda e: (e["sort_order"], e["id"]))
    visible_sessions = [
        {
            "name": e["name"],
            "bpm": e["bpm"],
            "note": e["note"],
            "requirement": e["requirement"],
        }
        for e in visible_rows
    ]
    content_options = practice_module.serialize_practice_sessions(visible_sessions)
    # 走周期层写入：content_options 是「当前周期」的物化副本，直接改它会让当前周期
    # 快照和科目配置脱节。save_item_sessions_for_cycle(cycle_id=None) 写入当前周期
    # 并同步 content_options。
    db_module.db.save_item_sessions_for_cycle(int(item_id), content_options, source="manual")
    return visible_sessions, content_options


def _validate_entry_input(raw: object, idx: int) -> Dict:
    if not isinstance(raw, dict):
        raise ValueError("环节数据格式错误")
    name = practice_module._clean_session_text(
        raw.get("name") or raw.get("label") or raw.get("text") or raw.get("title")
    )
    if not name:
        raise ValueError("环节名称不能为空")
    if len(name) > MAX_NAME_LEN:
        raise ValueError(f"环节名称「{name[:12]}…」超过 {MAX_NAME_LEN} 字")

    raw_bpm = raw.get("bpm")
    bpm: Optional[int] = None
    if raw_bpm not in (None, ""):
        try:
            bpm_int = int(str(raw_bpm).strip())
        except (TypeError, ValueError):
            bpm_int = None
        if bpm_int is None or not (BPM_MIN <= bpm_int <= BPM_MAX):
            raise ValueError(f"环节「{name}」速度需在 {BPM_MIN}–{BPM_MAX} 之间")
        bpm = bpm_int

    raw_note = raw.get("note")
    if raw_note in (None, ""):
        note = "♩"
    elif str(raw_note).strip() in ALLOWED_NOTES:
        note = str(raw_note).strip()
    else:
        raise ValueError(f"环节「{name}」音符必须是 ♩ / ♪ / ♬")

    requirement = practice_module._clean_session_text(
        raw.get("requirement") or raw.get("req") or raw.get("description") or ""
    )
    if len(requirement) > MAX_REQ_LEN:
        raise ValueError(f"环节「{name}」要求超过 {MAX_REQ_LEN} 字")

    is_visible = 1 if raw.get("is_visible", True) else 0

    raw_sort = raw.get("sort_order")
    if raw_sort is not None and str(raw_sort).strip() != "":
        try:
            sort_order = int(raw_sort)
        except (TypeError, ValueError):
            sort_order = idx
    else:
        sort_order = idx

    raw_id = raw.get("id")
    entry_id: Optional[int] = None
    if raw_id is not None and str(raw_id).strip() != "":
        try:
            entry_id = int(raw_id)
        except (TypeError, ValueError):
            entry_id = None

    return {
        "id": entry_id,
        "name": name,
        "bpm": bpm,
        "note": note,
        "requirement": requirement,
        "is_visible": is_visible,
        "sort_order": sort_order,
    }


def list_item_library(item_id: int) -> List[Dict]:
    """获取某科目的全部备选库条目（含隐藏项），首次访问自动回填历史 content_options."""
    conn, is_mysql = db_adapter.get_conn()
    try:
        ensure_table(conn, is_mysql)
        added = ensure_item_backfilled(conn, is_mysql, int(item_id))
        if added > 0:
            conn.commit()
        return _fetch_entries(conn, int(item_id))
    finally:
        conn.close()


def get_library_counts_by_item() -> Dict[int, Dict[str, int]]:
    """批量查询各科目的备选库总数与可见数（供列表徽章使用）."""
    conn, is_mysql = db_adapter.get_conn()
    try:
        ensure_table(conn, is_mysql)
        rows = db_adapter.execute_dicts(
            conn,
            "SELECT item_id, COUNT(*) AS total_count, "
            "SUM(CASE WHEN is_visible = 1 THEN 1 ELSE 0 END) AS visible_count "
            "FROM practice_item_session_library "
            "GROUP BY item_id",
        )
        return {
            int(r["item_id"]): {
                "total_count": int(r["total_count"] or 0),
                "visible_count": int(r["visible_count"] or 0),
            }
            for r in rows
        }
    finally:
        conn.close()


def save_item_library(item_id: int, entries: List[Dict]) -> Dict:
    """事务保存备选库并同步 is_visible=1 的集合到 practice_items.content_options.

    规则:
    - 未在本次提交中的既有库条目绝不物理删除，仅将原本 is_visible=1 的条目置为 is_visible=0。
    - 校验同请求内去重、名称 ≤50 字、BPM 空或 40–200、音符 ∈ {♩,♪,♬}、要求 ≤200 字。
    - 可见数 ≤20，库总数 ≤200。
    """
    if not isinstance(entries, list):
        raise ValueError("entries 必须是数组")

    validated: List[Dict] = []
    seen_names = set()
    for idx, raw in enumerate(entries):
        item = _validate_entry_input(raw, idx)
        if item["name"] in seen_names:
            raise ValueError(f"环节名称「{item['name']}」重复")
        seen_names.add(item["name"])
        validated.append(item)

    visible_count = sum(1 for e in validated if e["is_visible"])
    if visible_count > MAX_VISIBLE_ENTRIES:
        raise ValueError(f"本次展示最多 {MAX_VISIBLE_ENTRIES} 个环节")

    conn, is_mysql = db_adapter.get_conn()
    try:
        ensure_table(conn, is_mysql)
        ensure_item_backfilled(conn, is_mysql, int(item_id))

        existing_rows = _fetch_entries(conn, int(item_id))
        by_id = {r["id"]: r for r in existing_rows}
        by_name = {r["name"]: r for r in existing_rows}

        matched_ids = set()
        resolved: List[tuple[Optional[int], Dict]] = []
        for entry in validated:
            target_id = None
            if entry["id"] is not None and entry["id"] in by_id and entry["id"] not in matched_ids:
                target_id = entry["id"]
            elif entry["name"] in by_name and by_name[entry["name"]]["id"] not in matched_ids:
                target_id = by_name[entry["name"]]["id"]
            if target_id is not None:
                matched_ids.add(target_id)
            resolved.append((target_id, entry))

        untouched_rows = [r for r in existing_rows if r["id"] not in matched_ids]
        untouched_names = {r["name"] for r in untouched_rows}
        for _, entry in resolved:
            if entry["name"] in untouched_names:
                raise ValueError(f"备选库中已存在同名环节「{entry['name']}」")

        total_after = len(untouched_rows) + len(resolved)
        if total_after > MAX_LIBRARY_ENTRIES:
            raise ValueError(f"备选库最多保留 {MAX_LIBRARY_ENTRIES} 个环节")

        # 避免批量改名互换名称时触发 UNIQUE(item_id, name) 瞬时冲突：
        # 先把名称有变动的既有记录临时改名，再统一写回目标名。
        renamed_ids = [
            target_id for target_id, entry in resolved
            if target_id is not None and by_id[target_id]["name"] != entry["name"]
        ]
        for tid in renamed_ids:
            db_adapter.execute(
                conn,
                "UPDATE practice_item_session_library SET name = ? WHERE id = ? AND item_id = ?",
                (f"__tmp_rename_{tid}__", tid, int(item_id)),
            )

        for target_id, entry in resolved:
            if target_id is not None:
                db_adapter.execute(
                    conn,
                    "UPDATE practice_item_session_library "
                    "SET name = ?, bpm = ?, note = ?, requirement = ?, "
                    "is_visible = ?, sort_order = ?, updated_at = CURRENT_TIMESTAMP "
                    "WHERE id = ? AND item_id = ?",
                    (
                        entry["name"],
                        entry["bpm"],
                        entry["note"],
                        entry["requirement"],
                        entry["is_visible"],
                        entry["sort_order"],
                        target_id,
                        int(item_id),
                    ),
                )
            else:
                db_adapter.execute(
                    conn,
                    "INSERT INTO practice_item_session_library "
                    "(item_id, name, bpm, note, requirement, is_visible, sort_order, source) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        int(item_id),
                        entry["name"],
                        entry["bpm"],
                        entry["note"],
                        entry["requirement"],
                        entry["is_visible"],
                        entry["sort_order"],
                        "config",
                    ),
                )

        # 未在本次提交中的既有条目绝不删除，只把原本可见的改为隐藏
        for row in untouched_rows:
            if row["is_visible"]:
                db_adapter.execute(
                    conn,
                    "UPDATE practice_item_session_library "
                    "SET is_visible = 0, updated_at = CURRENT_TIMESTAMP "
                    "WHERE id = ? AND item_id = ?",
                    (row["id"], int(item_id)),
                )

        conn.commit()
        final_entries = _fetch_entries(conn, int(item_id))
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    visible_sessions, content_options = _sync_visible_to_content_options(int(item_id), final_entries)
    return {
        "entries": final_entries,
        "visible_sessions": visible_sessions,
        "content_options": content_options,
        "visible_count": len(visible_sessions),
        "total_count": len(final_entries),
    }


def _generate_copy_name(base_name: str, existing_names: set[str]) -> str:
    """生成不冲突的副本名：<原名称> 副本 / <原名称> 副本 2 ...（≤50 字）."""
    clean_base = practice_module._clean_session_text(base_name) or "环节"
    suffix = " 副本"
    candidate = clean_base[: max(1, MAX_NAME_LEN - len(suffix))].rstrip() + suffix
    if candidate not in existing_names:
        return candidate
    idx = 2
    while True:
        suffix_n = f" 副本 {idx}"
        candidate = clean_base[: max(1, MAX_NAME_LEN - len(suffix_n))].rstrip() + suffix_n
        if candidate not in existing_names:
            return candidate
        idx += 1


def duplicate_library_entry(
    item_id: int,
    entry_id: int,
    new_name: Optional[str] = None,
) -> Dict:
    """基于已有备选条目复制出新条目（默认 is_visible=1, source='copied'）并同步 content_options."""
    conn, is_mysql = db_adapter.get_conn()
    try:
        ensure_table(conn, is_mysql)
        ensure_item_backfilled(conn, is_mysql, int(item_id))

        existing_rows = _fetch_entries(conn, int(item_id))
        source_row = next((r for r in existing_rows if r["id"] == int(entry_id)), None)
        if not source_row:
            raise KeyError("备选环节不存在")

        if len(existing_rows) >= MAX_LIBRARY_ENTRIES:
            raise ValueError(f"备选库最多保留 {MAX_LIBRARY_ENTRIES} 个环节")

        visible_rows = [r for r in existing_rows if r["is_visible"]]
        if len(visible_rows) >= MAX_VISIBLE_ENTRIES:
            raise ValueError(f"本次展示最多 {MAX_VISIBLE_ENTRIES} 个环节")

        existing_names = {r["name"] for r in existing_rows}
        if new_name is not None and str(new_name).strip():
            target_name = practice_module._clean_session_text(new_name)
            if len(target_name) > MAX_NAME_LEN:
                raise ValueError(f"环节名称超过 {MAX_NAME_LEN} 字")
            if target_name in existing_names:
                raise ValueError(f"环节名称「{target_name}」已存在")
        else:
            target_name = _generate_copy_name(source_row["name"], existing_names)

        next_sort = max((r["sort_order"] for r in visible_rows), default=-1) + 1
        cur = db_adapter.execute(
            conn,
            "INSERT INTO practice_item_session_library "
            "(item_id, name, bpm, note, requirement, is_visible, sort_order, source) "
            "VALUES (?, ?, ?, ?, ?, 1, ?, 'copied')",
            (
                int(item_id),
                target_name,
                source_row["bpm"],
                source_row["note"],
                source_row["requirement"],
                next_sort,
            ),
        )
        new_id = int(cur.lastrowid)
        conn.commit()
        final_entries = _fetch_entries(conn, int(item_id))
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    visible_sessions, content_options = _sync_visible_to_content_options(int(item_id), final_entries)
    created = next((e for e in final_entries if e["id"] == new_id), None)
    return {
        "entry": created,
        "entries": final_entries,
        "visible_sessions": visible_sessions,
        "content_options": content_options,
        "visible_count": len(visible_sessions),
        "total_count": len(final_entries),
    }


def delete_library_entry(item_id: int, entry_id: int) -> Dict:
    """显式彻底删除单条备选库记录，并重算 practice_items.content_options."""
    conn, is_mysql = db_adapter.get_conn()
    try:
        ensure_table(conn, is_mysql)
        ensure_item_backfilled(conn, is_mysql, int(item_id))

        rows = db_adapter.execute_dicts(
            conn,
            "SELECT id FROM practice_item_session_library WHERE id = ? AND item_id = ?",
            (int(entry_id), int(item_id)),
        )
        if not rows:
            raise KeyError("备选环节不存在")

        db_adapter.execute(
            conn,
            "DELETE FROM practice_item_session_library WHERE id = ? AND item_id = ?",
            (int(entry_id), int(item_id)),
        )
        conn.commit()
        final_entries = _fetch_entries(conn, int(item_id))
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    visible_sessions, content_options = _sync_visible_to_content_options(int(item_id), final_entries)
    return {
        "deleted_id": int(entry_id),
        "entries": final_entries,
        "visible_sessions": visible_sessions,
        "content_options": content_options,
        "visible_count": len(visible_sessions),
        "total_count": len(final_entries),
    }


def sync_from_content_options(
    item_id: int,
    sessions: List[Dict],
    source: str = "config",
    previous_content_options: Optional[str] = None,
) -> None:
    """兼容老写入接口（PUT /content-options）的被动留档同步.

    - 传入的 sessions upsert 为 is_visible=1；
    - 该 item 原先 is_visible=1 但不在本次列表中的库记录改为 is_visible=0（仍留库，不删除）。
    """
    parsed = practice_module.parse_practice_sessions(sessions)
    conn, is_mysql = db_adapter.get_conn()
    try:
        ensure_table(conn, is_mysql)
        if previous_content_options:
            ensure_item_backfilled(
                conn,
                is_mysql,
                int(item_id),
                override_content_options=previous_content_options,
            )

        existing_rows = _fetch_entries(conn, int(item_id))
        by_name = {r["name"]: r for r in existing_rows}
        active_names = set()

        for idx, s in enumerate(parsed):
            name = str(s.get("name") or "").strip()[:MAX_NAME_LEN]
            if not name:
                continue
            active_names.add(name)
            bpm = s.get("bpm")
            if bpm is not None and not (BPM_MIN <= int(bpm) <= BPM_MAX):
                bpm = None
            note = s.get("note") if s.get("note") in ALLOWED_NOTES else "♩"
            req = str(s.get("requirement") or "").strip()[:MAX_REQ_LEN]

            if name in by_name:
                db_adapter.execute(
                    conn,
                    "UPDATE practice_item_session_library "
                    "SET bpm = ?, note = ?, requirement = ?, is_visible = 1, "
                    "sort_order = ?, updated_at = CURRENT_TIMESTAMP "
                    "WHERE id = ? AND item_id = ?",
                    (bpm, note, req, idx, by_name[name]["id"], int(item_id)),
                )
            else:
                if len(by_name) < MAX_LIBRARY_ENTRIES:
                    db_adapter.execute(
                        conn,
                        "INSERT INTO practice_item_session_library "
                        "(item_id, name, bpm, note, requirement, is_visible, sort_order, source) "
                        "VALUES (?, ?, ?, ?, ?, 1, ?, ?)",
                        (int(item_id), name, bpm, note, req, idx, source),
                    )
                    by_name[name] = {"name": name}

        for row in existing_rows:
            if row["is_visible"] and row["name"] not in active_names:
                db_adapter.execute(
                    conn,
                    "UPDATE practice_item_session_library "
                    "SET is_visible = 0, updated_at = CURRENT_TIMESTAMP "
                    "WHERE id = ? AND item_id = ?",
                    (row["id"], int(item_id)),
                )

        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def record_practiced_session(
    item_id: int,
    content: str,
    bpm: Optional[int] = None,
    note: Optional[str] = None,
    default_visible: bool = False,
) -> Optional[Dict]:
    """练习打卡后自动沉淀到备选库（Q1=A: 新条目默认 is_visible=0 隐藏；已有同名仅更新 last_used_at，不覆盖配置）."""
    name = practice_module._session_name_from_log(content)
    if not name:
        return None
    if len(name) > MAX_NAME_LEN:
        name = name[:MAX_NAME_LEN].strip()
    if not name:
        return None

    clean_bpm: Optional[int] = None
    if bpm is not None and str(bpm).strip() != "":
        try:
            bpm_int = int(bpm)
            if BPM_MIN <= bpm_int <= BPM_MAX:
                clean_bpm = bpm_int
        except (TypeError, ValueError):
            clean_bpm = None

    clean_note = note if note in ALLOWED_NOTES else "♩"

    conn, is_mysql = db_adapter.get_conn()
    try:
        ensure_table(conn, is_mysql)
        ensure_item_backfilled(conn, is_mysql, int(item_id))

        existing = db_adapter.execute_dicts(
            conn,
            "SELECT id, item_id, name, bpm, note, requirement, is_visible, sort_order, "
            "source, last_used_at, created_at, updated_at "
            "FROM practice_item_session_library "
            "WHERE item_id = ? AND name = ?",
            (int(item_id), name),
        )
        if existing:
            row = existing[0]
            db_adapter.execute(
                conn,
                "UPDATE practice_item_session_library "
                "SET last_used_at = CURRENT_TIMESTAMP "
                "WHERE id = ?",
                (int(row["id"]),),
            )
            conn.commit()
            return _format_entry(row)

        cur = db_adapter.execute(
            conn,
            "SELECT COUNT(*), COALESCE(MAX(sort_order), -1) "
            "FROM practice_item_session_library WHERE item_id = ?",
            (int(item_id),),
        )
        total_count, max_sort = cur.fetchone()
        if int(total_count or 0) >= MAX_LIBRARY_ENTRIES:
            return None

        is_vis = 1 if default_visible else 0
        next_sort = int(max_sort if max_sort is not None else -1) + 1
        cur = db_adapter.execute(
            conn,
            "INSERT INTO practice_item_session_library "
            "(item_id, name, bpm, note, requirement, is_visible, sort_order, source, last_used_at) "
            "VALUES (?, ?, ?, ?, '', ?, ?, 'practice_log', CURRENT_TIMESTAMP)",
            (int(item_id), name, clean_bpm, clean_note, is_vis, next_sort),
        )
        new_id = int(cur.lastrowid)
        conn.commit()

        created_rows = db_adapter.execute_dicts(
            conn,
            "SELECT id, item_id, name, bpm, note, requirement, is_visible, sort_order, "
            "source, last_used_at, created_at, updated_at "
            "FROM practice_item_session_library WHERE id = ?",
            (new_id,),
        )
        final_entries = _fetch_entries(conn, int(item_id)) if is_vis else None
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    if is_vis and final_entries is not None:
        _sync_visible_to_content_options(int(item_id), final_entries)

    return _format_entry(created_rows[0]) if created_rows else None


def cleanup_item_library(item_id: int) -> None:
    """删除小科目时清理其备选库记录."""
    conn, is_mysql = db_adapter.get_conn()
    try:
        ensure_table(conn, is_mysql)
        db_adapter.execute(
            conn,
            "DELETE FROM practice_item_session_library WHERE item_id = ?",
            (int(item_id),),
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
