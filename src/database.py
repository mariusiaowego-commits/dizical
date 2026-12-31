import json
import sqlite3
import datetime as dt
from difflib import SequenceMatcher
from typing import List, Optional, Dict, Any
from pathlib import Path
from .models import Lesson, Payment, LessonStatus, settings
from .database_base import BaseBackend
from . import practice_cycles as _practice_cycles


def _item_secs(it) -> int:
    """条目秒数。契约: seconds 缺省、或为 0 且 minutes > 0 → 按 minutes * 60 视作。

    不能用 it.get('seconds', default): key 存在且值为 0 时不会走 default, 老数据会把
    历史分钟权重算成 0 秒 (agy 复核 P1-3)。
    """
    try:
        mins = int(it.get('minutes', 0) or 0)
    except (TypeError, ValueError):
        mins = 0
    try:
        raw = it.get('seconds')
    except AttributeError:
        return mins * 60
    if raw is None:
        return mins * 60
    try:
        secs = int(raw)
    except (TypeError, ValueError):
        return mins * 60
    if secs == 0 and mins > 0:
        return mins * 60
    return max(0, secs)


def _backfill_items_seconds(cursor) -> None:
    """sprint 26093002: 把 daily_practices.items JSON 里缺 seconds 的条目补成 minutes * 60.

    幂等: 只补缺 key 的条目, 已经有 seconds 的不动. 返回值为 None (调用方不需要).
    历史事实不可改写: 老的「2 分钟」就是 2 分 0 秒, 不试图还原被 ceil 掉的真实秒数.
    """
    cursor.execute("SELECT id, items FROM daily_practices")
    rows = cursor.fetchall()
    for row in rows:
        row_id = row[0] if not isinstance(row, sqlite3.Row) else row["id"]
        raw = row[1] if not isinstance(row, sqlite3.Row) else row["items"]
        if not raw:
            continue
        try:
            items = json.loads(raw) if isinstance(raw, str) else raw
        except (ValueError, TypeError):
            continue
        if not isinstance(items, list):
            continue
        changed = False
        for it in items:
            if not isinstance(it, dict) or "seconds" in it:
                continue
            it["seconds"] = int(it.get("minutes", 0) or 0) * 60
            changed = True
        if changed:
            cursor.execute(
                "UPDATE daily_practices SET items = ? WHERE id = ?",
                (json.dumps(items, ensure_ascii=False), row_id),
            )


class Database(BaseBackend):
    def __init__(self, db_path: Optional[str] = None):
        self.db_path = db_path or settings.db_path
        self._ensure_db_directory()
        self._conn: Optional[sqlite3.Connection] = None
        self._init_tables()

    def _ensure_db_directory(self) -> None:
        db_path = Path(self.db_path)
        db_path.parent.mkdir(parents=True, exist_ok=True)

    def _get_connection(self) -> sqlite3.Connection:
        if self._conn is None:
            self._conn = sqlite3.connect(self.db_path, timeout=30, check_same_thread=False)
            # macOS 上 WAL 偶发 unable to open database file，改用默认 DELETE journal
            self._conn.row_factory = sqlite3.Row
        return self._conn

    def _init_tables(self) -> None:
        with self._get_connection() as conn:
            cursor = conn.cursor()

            # Lessons table
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS lessons (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    date DATE NOT NULL,
                    time TIME NOT NULL,
                    status TEXT NOT NULL DEFAULT 'scheduled',
                    fee INTEGER NOT NULL DEFAULT 600,
                    fee_paid BOOLEAN NOT NULL DEFAULT 0,
                    is_holiday_conflict BOOLEAN NOT NULL DEFAULT 0,
                    notes TEXT,
                    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
            ''')

            # Payments table
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS payments (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    payment_date DATE NOT NULL,
                    amount INTEGER NOT NULL,
                    lesson_ids TEXT NOT NULL DEFAULT '',
                    payment_method TEXT NOT NULL DEFAULT '现金',
                    notes TEXT,
                    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
            ''')

            # Settings table
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL,
                    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
            ''')

            # Schema migrations tracking (幂等控制)
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS schema_migrations (
                    version INTEGER PRIMARY KEY,
                    applied_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
            ''')

            # Sprint 26091201 feat/badge-3d-ccg B-1:
            # achievements.card_theme 列幂等迁移.
            # achievements 表不在本 _init_tables 创建 (由 conftest / migrate_add_*.py 负责),
            # 这里只做幂等 ALTER — 缺表则静默跳过 (后续 INSERT/SELECT 链路会兜底).
            # 注意: PRAGMA table_info 在表不存在时返空集合, 不抛错, 所以逻辑安全.
            try:
                ach_cols = {row[1] for row in cursor.execute("PRAGMA table_info(achievements)").fetchall()}
                if ach_cols and "card_theme" not in ach_cols:
                    cursor.execute("ALTER TABLE achievements ADD COLUMN card_theme TEXT")
                # dad image#9/4: 星级列同样幂等迁移
                if ach_cols and "card_stars" not in ach_cols:
                    cursor.execute("ALTER TABLE achievements ADD COLUMN card_stars INTEGER")
                # sprint 26091301 B1: 图鉴编号列 (dad Q1=A 稳定永久编号)
                if ach_cols and "card_no" not in ach_cols:
                    cursor.execute("ALTER TABLE achievements ADD COLUMN card_no INTEGER")
                # sprint 26091401 F1: 卡背「典故·短板」列 (dad: modal 典故太长, 卡背要 ≤60 字短版)
                if ach_cols and "story_short" not in ach_cols:
                    cursor.execute("ALTER TABLE achievements ADD COLUMN story_short TEXT")
                # sprint 26093001 收尾 (2026-09-30 线上复盘): achievement_stats.claimed_at
                #   徽章领取弹窗的判据列 (claimed_at IS NULL = 未领, /api/badge/unclaimed 的数据源).
                #   此前只存在于 src/migrate_add_claimed_at.py — schema_mysql.sql 和本处都没有
                #   → 从零建库必漏; 线上就是这么漏的 (1054 Unknown column 's.claimed_at'
                #   → 降级 503 → 前端 checkUnclaimed 静默 return → 弹窗永不出现).
                stats_cols = {row[1] for row in cursor.execute("PRAGMA table_info(achievement_stats)").fetchall()}
                if stats_cols and "claimed_at" not in stats_cols:
                    cursor.execute("ALTER TABLE achievement_stats ADD COLUMN claimed_at TEXT DEFAULT NULL")
            except Exception:
                # 读路径不能因为迁移失败 500, 但 _init_tables 是启动期 — 异常应往上冒
                # 这里吞异常仅限"表不存在"以外的边缘情况 (生产已观察到的不稳定)
                pass

            # 获取当前 schema 版本
            cursor.execute("SELECT MAX(version) FROM schema_migrations")
            row = cursor.fetchone()
            current_version = row[0] or 0

            # Practice items table (练习项目库)
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS practice_items (
                    item_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL UNIQUE,
                    category_id INTEGER REFERENCES practice_categories(id),
                    sort_order INTEGER NOT NULL DEFAULT 0,
                    is_active BOOLEAN NOT NULL DEFAULT 1,
                    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
            ''')

            # Practice categories table (练习大科目)
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS practice_categories (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL UNIQUE,
                    sort_order INTEGER NOT NULL DEFAULT 0,
                    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
            ''')

            # Insert default categories if empty
            cursor.execute('SELECT COUNT(*) as cnt FROM practice_categories')
            if cursor.fetchone()['cnt'] == 0:
                default_cats = [
                    ('基本功', 0),
                    ('唱', 1),
                    ('分析', 2),
                    ('小节', 3),
                    ('句子', 4),
                    ('全曲', 5),
                ]
                cursor.executemany(
                    'INSERT INTO practice_categories (name, sort_order) VALUES (?, ?)',
                    default_cats
                )

            # Daily practice audit log（数据溯源）
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS practice_audit_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    channel TEXT NOT NULL,
                    method TEXT NOT NULL,
                    practice_date DATE NOT NULL,
                    input_items JSON,
                    result_items JSON,
                    total_minutes INTEGER,
                    session_id TEXT,
                    error TEXT,
                    detail TEXT DEFAULT NULL,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_audit_date ON practice_audit_log(practice_date)')
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_audit_channel ON practice_audit_log(channel)')
            # sprint 26093001 收尾 (2026-09-30 线上复盘): 老库缺 detail 列 → 幂等补.
            #   detail 是徽章领取写审计的 badge_id 载体 (POST /api/badge/claim) — 缺列会让领取 500.
            audit_cols = {row[1] for row in cursor.execute("PRAGMA table_info(practice_audit_log)").fetchall()}
            if audit_cols and "detail" not in audit_cols:
                cursor.execute("ALTER TABLE practice_audit_log ADD COLUMN detail TEXT DEFAULT NULL")
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS weekly_assignments (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    lesson_date DATE NOT NULL,
                    items TEXT NOT NULL DEFAULT '[]',
                    notes TEXT,
                    images TEXT NOT NULL DEFAULT '[]',
                    videos TEXT NOT NULL DEFAULT '[]',
                    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(lesson_date)
                )
            ''')

            # Migration: add images / videos column if missing
            cursor.execute("PRAGMA table_info(weekly_assignments)")
            wa_columns = [col['name'] for col in cursor.fetchall()]
            if 'images' not in wa_columns:
                cursor.execute('ALTER TABLE weekly_assignments ADD COLUMN images TEXT NOT NULL DEFAULT \'[]\'')
            if 'videos' not in wa_columns:
                cursor.execute('ALTER TABLE weekly_assignments ADD COLUMN videos TEXT NOT NULL DEFAULT \'[]\'')

            # Migration v1: add stage_start / stage_end columns if missing
            cursor.execute("PRAGMA table_info(weekly_assignments)")
            wa_columns = {col['name'] for col in cursor.fetchall()}
            if 'stage_start' not in wa_columns:
                cursor.execute('ALTER TABLE weekly_assignments ADD COLUMN stage_start DATE')
                cursor.execute('ALTER TABLE weekly_assignments ADD COLUMN stage_end DATE')
                cursor.execute('ALTER TABLE weekly_assignments ADD COLUMN stage_order INTEGER')

                # 回填：stage_start = lesson_date + 1天，stage_end = 下一节（attended + scheduled）课日期
                cursor.execute("SELECT date FROM lessons ORDER BY date")
                all_lessons = [dt.date.fromisoformat(r[0]) for r in cursor.fetchall()]
                cursor.execute("SELECT date FROM lessons WHERE status = 'attended' ORDER BY date")
                attended_dates = [dt.date.fromisoformat(r[0]) for r in cursor.fetchall()]
                cursor.execute("SELECT id, lesson_date FROM weekly_assignments")
                for row in cursor.fetchall():
                    ld = dt.date.fromisoformat(row[1])
                    future = [d for d in all_lessons if d > ld]
                    stage_end = future[0].isoformat() if future else None
                    stage_start = (ld + dt.timedelta(days=1)).isoformat()
                    stage_order = attended_dates.index(ld) + 1 if ld in attended_dates else None
                    cursor.execute(
                        "UPDATE weekly_assignments SET stage_start = ?, stage_end = ?, stage_order = ? WHERE id = ?",
                        (stage_start, stage_end, stage_order, row[0])
                    )
                cursor.execute("INSERT INTO schema_migrations (version) VALUES (1)")

            # Migration v2: weekly_assignments 去重 + lesson_date 唯一索引 (2026-08-02)
            # 背景: 旧表无 UNIQUE(lesson_date) 约束时 INSERT OR REPLACE 是纯 INSERT,
            #       同课重复提交会产生多行 (bug: 历史老师要求 7/26 出现两次).
            # 代码已改 ON CONFLICT(lesson_date) DO UPDATE, 必须有唯一索引才生效.
            # 去重策略: 每 lesson_date 保留 id 最大一行 (最后一次提交, 含增量合并的完整 items).
            cursor.execute("PRAGMA index_list(weekly_assignments)")
            wa_idx_names = [r['name'] for r in cursor.fetchall()]
            if 'idx_assignments_lesson_unique' not in wa_idx_names:
                cursor.execute('''
                    DELETE FROM weekly_assignments
                    WHERE id NOT IN (SELECT MAX(id) FROM weekly_assignments GROUP BY lesson_date)
                ''')
                cursor.execute('DROP INDEX IF EXISTS idx_assignments_lesson')
                cursor.execute('CREATE UNIQUE INDEX idx_assignments_lesson_unique ON weekly_assignments(lesson_date)')
                cursor.execute("INSERT INTO schema_migrations (version) VALUES (2)")

            # Migration v3: practice_sessions version + updated_at (Sprint 09 P0-12)
            # 背景: 跨端写入冲突时 (web + mac app 同时改同 session), 旧版本会覆盖新版本.
            # 修法: 加 version 列 (默认 1, UPDATE 时 +1), WHERE version=? 校验, 0 行受影响即 raise ConflictError.
            # updated_at 列 NULL 可, 写入时 CURRENT_TIMESTAMP 由 Python 端填 (SQLite 不支持 ADD COLUMN DEFAULT CURRENT_TIMESTAMP).
            # 幂等: CREATE TABLE IF NOT EXISTS 保证表存在 (跟 7-27 migrate_add_practice_sessions.py 同 schema),
            #       ALTER ADD COLUMN 用 PRAGMA 检查列已存在则跳过 (跟 v2 模式一致).
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS practice_sessions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    practice_date DATE NOT NULL,
                    item_id INTEGER NOT NULL,
                    item_name TEXT NOT NULL,
                    duration_minutes INTEGER NOT NULL,
                    duration_seconds INTEGER NOT NULL DEFAULT 0,
                    tempo_note TEXT NOT NULL DEFAULT '♪',
                    tempo_bpm INTEGER NOT NULL DEFAULT 80,
                    content TEXT NOT NULL DEFAULT '',
                    content_source TEXT NOT NULL DEFAULT 'manual',
                    is_extra INTEGER NOT NULL DEFAULT 0,
                    started_at TEXT,
                    reps INTEGER,
                    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    version INTEGER NOT NULL DEFAULT 1,
                    updated_at DATETIME
                )
            ''')
            cursor.execute("PRAGMA table_info(practice_sessions)")
            ps_columns = {col['name'] for col in cursor.fetchall()}
            if 'version' not in ps_columns:
                cursor.execute("ALTER TABLE practice_sessions ADD COLUMN version INTEGER NOT NULL DEFAULT 1")
            if 'updated_at' not in ps_columns:
                # SQLite 不支持 ALTER ADD COLUMN DEFAULT CURRENT_TIMESTAMP — 默认 NULL, 写入端填.
                cursor.execute("ALTER TABLE practice_sessions ADD COLUMN updated_at DATETIME")
            if 'reps' not in ps_columns:
                cursor.execute("ALTER TABLE practice_sessions ADD COLUMN reps INTEGER")
            # sprint 26093002: 秒真值列. 老库幂等补 + 回填 minutes * 60 (不还原被 ceil 掉的秒).
            if 'duration_seconds' not in ps_columns:
                cursor.execute("ALTER TABLE practice_sessions ADD COLUMN duration_seconds INTEGER NOT NULL DEFAULT 0")
                cursor.execute("UPDATE practice_sessions SET duration_seconds = COALESCE(duration_minutes, 0) * 60")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_ps_date ON practice_sessions(practice_date)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_ps_item_date ON practice_sessions(item_id, practice_date)")
            # schema_migrations 标记 (幂等)
            cur2 = conn.cursor()
            cur2.execute("SELECT 1 FROM schema_migrations WHERE version = 3")
            if cur2.fetchone() is None:
                cur2.execute("INSERT INTO schema_migrations (version) VALUES (3)")

            # Daily practices table (每日分项打卡)
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS daily_practices (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    date DATE NOT NULL UNIQUE,
                    items TEXT NOT NULL DEFAULT '[]',
                    total_minutes INTEGER NOT NULL DEFAULT 0,
                    total_seconds INTEGER NOT NULL DEFAULT 0,
                    log TEXT,
                    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
            ''')

            # Create indexes
            cursor.execute("PRAGMA table_info(daily_practices)")
            columns = [col['name'] for col in cursor.fetchall()]
            if 'log' not in columns:
                cursor.execute('ALTER TABLE daily_practices ADD COLUMN log TEXT')
            if 'behavior_log' not in columns:
                cursor.execute('ALTER TABLE daily_practices ADD COLUMN behavior_log TEXT')
            # 2026-08-05 Sprint 09: 'practiced' 列历史 migrate 加的, _init_tables 没补,
            # 测试新库 + CloudRun 部署都遇到. 显式 ALTER 幂等补齐.
            if 'practiced' not in columns:
                cursor.execute("ALTER TABLE daily_practices ADD COLUMN practiced TEXT NOT NULL DEFAULT 'Y'")
            if 'practice_at' not in columns:
                cursor.execute("ALTER TABLE daily_practices ADD COLUMN practice_at DATETIME")
            # sprint 26093002 (2026-09-30 秒级时长): 秒是真值, 分钟保留为 ceil 派生值.
            #   老库缺列 → 幂等补 + 回填 seconds = minutes * 60 (历史事实: 当年就是按整分钟记的).
            if 'total_seconds' not in columns:
                cursor.execute("ALTER TABLE daily_practices ADD COLUMN total_seconds INTEGER NOT NULL DEFAULT 0")
                cursor.execute("UPDATE daily_practices SET total_seconds = COALESCE(total_minutes, 0) * 60")
            _backfill_items_seconds(cursor)

            # Migration: add category_id if practice_items doesn't have it
            cursor.execute("PRAGMA table_info(practice_items)")
            item_columns = [col['name'] for col in cursor.fetchall()]
            if 'category_id' not in item_columns:
                cursor.execute('ALTER TABLE practice_items ADD COLUMN category_id INTEGER REFERENCES practice_categories(id)')
            if 'sort_order' not in item_columns:
                cursor.execute('ALTER TABLE practice_items ADD COLUMN sort_order INTEGER NOT NULL DEFAULT 0')
            if 'is_archived' not in item_columns:
                cursor.execute('ALTER TABLE practice_items ADD COLUMN is_archived BOOLEAN NOT NULL DEFAULT 0')
            # 2026-07-27: 上次练习速度冗余列 (Q1=B 拍板 性能优化), 避免前端每次切科目查 practice_sessions.
            # 写 session 时同步更新, 读时直接拿. NULL = 从未练过, fallback 到 assignment metronome.
            if 'last_tempo_note' not in item_columns:
                cursor.execute("ALTER TABLE practice_items ADD COLUMN last_tempo_note TEXT")
            if 'last_tempo_bpm' not in item_columns:
                cursor.execute("ALTER TABLE practice_items ADD COLUMN last_tempo_bpm INTEGER")
            if 'last_session_at' not in item_columns:
                cursor.execute("ALTER TABLE practice_items ADD COLUMN last_session_at DATETIME")
            if 'content_options' not in item_columns:
                cursor.execute("ALTER TABLE practice_items ADD COLUMN content_options TEXT DEFAULT ''")

            # Practice session cycles & per-cycle item session snapshots
            _practice_cycles.ensure_tables(conn, is_mysql=False)

            # Create indexes
            cursor.execute('''
                CREATE INDEX IF NOT EXISTS idx_lessons_date ON lessons(date)
            ''')
            cursor.execute('''
                CREATE INDEX IF NOT EXISTS idx_practices_date ON daily_practices(date)
            ''')
            cursor.execute('''
                CREATE INDEX IF NOT EXISTS idx_assignments_week ON weekly_assignments(lesson_date)
            ''')

            conn.commit()

    def _row_to_lesson(self, row: sqlite3.Row) -> Lesson:
        return Lesson(
            id=row['id'],
            date=dt.date.fromisoformat(row['date']),
            time=dt.time.fromisoformat(row['time']),
            status=LessonStatus(row['status']),
            fee=row['fee'],
            fee_paid=bool(row['fee_paid']),
            is_holiday_conflict=bool(row['is_holiday_conflict']),
            notes=row['notes'],
            created_at=dt.datetime.fromisoformat(row['created_at']) if row['created_at'] else None,
            updated_at=dt.datetime.fromisoformat(row['updated_at']) if row['updated_at'] else None,
        )

    def _row_to_payment(self, row: sqlite3.Row) -> Payment:
        return Payment(
            id=row['id'],
            payment_date=dt.date.fromisoformat(row['payment_date']),
            amount=row['amount'],
            lesson_ids=row['lesson_ids'],
            payment_method=row['payment_method'],
            notes=row['notes'],
            created_at=dt.datetime.fromisoformat(row['created_at']) if row['created_at'] else None,
        )

    # Lesson operations
    def add_lesson(self, lesson: Lesson) -> Lesson:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                INSERT INTO lessons (date, time, status, fee, fee_paid, is_holiday_conflict, notes)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            ''', (
                lesson.date.isoformat(),
                lesson.time.isoformat(),
                lesson.status.value,
                lesson.fee,
                lesson.fee_paid,
                lesson.is_holiday_conflict,
                lesson.notes,
            ))
            lesson.id = cursor.lastrowid
            conn.commit()
            return self.get_lesson(lesson.id)

    def get_lesson(self, lesson_id: int) -> Optional[Lesson]:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('SELECT * FROM lessons WHERE id = ?', (lesson_id,))
            row = cursor.fetchone()
            return self._row_to_lesson(row) if row else None

    def get_lesson_by_date(self, lesson_date: dt.date) -> Optional[Lesson]:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('SELECT * FROM lessons WHERE date = ?', (lesson_date.isoformat(),))
            row = cursor.fetchone()
            return self._row_to_lesson(row) if row else None

    def get_lessons_by_month(self, year: int, month: int) -> List[Lesson]:
        start_date = dt.date(year, month, 1)
        if month == 12:
            end_date = dt.date(year + 1, 1, 1)
        else:
            end_date = dt.date(year, month + 1, 1)

        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT * FROM lessons
                WHERE date >= ? AND date < ?
                ORDER BY date ASC
            ''', (start_date.isoformat(), end_date.isoformat()))
            return [self._row_to_lesson(row) for row in cursor.fetchall()]

    def get_all_lessons(self) -> List[Lesson]:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('SELECT * FROM lessons ORDER BY date ASC')
            return [self._row_to_lesson(row) for row in cursor.fetchall()]

    def update_lesson(self, lesson: Lesson) -> Optional[Lesson]:
        if not lesson.id:
            return None

        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                UPDATE lessons
                SET date = ?, time = ?, status = ?, fee = ?, fee_paid = ?,
                    is_holiday_conflict = ?, notes = ?, updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
            ''', (
                lesson.date.isoformat(),
                lesson.time.isoformat(),
                lesson.status.value,
                lesson.fee,
                lesson.fee_paid,
                lesson.is_holiday_conflict,
                lesson.notes,
                lesson.id,
            ))
            conn.commit()
            return self.get_lesson(lesson.id)

    def delete_lesson(self, lesson_id: int) -> bool:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('DELETE FROM lessons WHERE id = ?', (lesson_id,))
            conn.commit()
            return cursor.rowcount > 0

    def cancel_lesson_by_date(self, lesson_date: dt.date) -> bool:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                UPDATE lessons
                SET status = ?, updated_at = CURRENT_TIMESTAMP
                WHERE date = ?
            ''', (LessonStatus.CANCELLED.value, lesson_date.isoformat()))
            conn.commit()
            return cursor.rowcount > 0

    # Payment operations
    def add_payment(self, payment: Payment) -> Payment:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                INSERT INTO payments (payment_date, amount, lesson_ids, payment_method, notes)
                VALUES (?, ?, ?, ?, ?)
            ''', (
                payment.payment_date.isoformat(),
                payment.amount,
                payment.lesson_ids,
                payment.payment_method,
                payment.notes,
            ))
            payment.id = cursor.lastrowid
            conn.commit()
            return payment

    def get_payments_by_month(self, year: int, month: int) -> List[Payment]:
        start_date = dt.date(year, month, 1)
        if month == 12:
            end_date = dt.date(year + 1, 1, 1)
        else:
            end_date = dt.date(year, month + 1, 1)

        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT * FROM payments
                WHERE payment_date >= ? AND payment_date < ?
                ORDER BY payment_date ASC
            ''', (start_date.isoformat(), end_date.isoformat()))
            return [self._row_to_payment(row) for row in cursor.fetchall()]

    def get_all_payments(self) -> List[Payment]:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('SELECT * FROM payments ORDER BY payment_date ASC')
            return [self._row_to_payment(row) for row in cursor.fetchall()]

    # Settings operations
    def set_setting(self, key: str, value: str) -> None:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                INSERT OR REPLACE INTO settings (key, value, updated_at)
                VALUES (?, ?, CURRENT_TIMESTAMP)
            ''', (key, value))
            conn.commit()

    def get_setting(self, key: str, default: Optional[str] = None) -> Optional[str]:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('SELECT value FROM settings WHERE key = ?', (key,))
            row = cursor.fetchone()
            return row['value'] if row else default

    # Practice category operations
    def add_practice_category(self, name: str, sort_order: int = 99) -> int:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                INSERT OR IGNORE INTO practice_categories (name, sort_order) VALUES (?, ?)
            ''', (name, sort_order))
            conn.commit()
            if cursor.rowcount == 0:
                cursor.execute('SELECT id FROM practice_categories WHERE name = ?', (name,))
                row = cursor.fetchone()
                return row['id']
            return cursor.lastrowid

    def get_practice_categories(self) -> List[Dict]:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('SELECT * FROM practice_categories ORDER BY sort_order, name')
            return [dict(row) for row in cursor.fetchall()]

    def update_practice_category(self, cat_id: int, name: str, sort_order: Optional[int] = None) -> None:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            if sort_order is not None:
                cursor.execute('UPDATE practice_categories SET name = ?, sort_order = ? WHERE id = ?',
                             (name, sort_order, cat_id))
            else:
                cursor.execute('UPDATE practice_categories SET name = ? WHERE id = ?', (name, cat_id))
            conn.commit()

    def delete_practice_category(self, cat_id: int) -> None:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            # 先把该分类下的小科目清空分类
            cursor.execute('UPDATE practice_items SET category_id = NULL WHERE category_id = ?', (cat_id,))
            cursor.execute('DELETE FROM practice_categories WHERE id = ?', (cat_id,))
            conn.commit()

    # Practice item operations
    def add_practice_item(self, name: str, category_id: Optional[int] = None) -> int:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                INSERT OR IGNORE INTO practice_items (name, category_id) VALUES (?, ?)
            ''', (name, category_id))
            conn.commit()
            if cursor.rowcount == 0:
                cursor.execute('SELECT item_id FROM practice_items WHERE name = ?', (name,))
                row = cursor.fetchone()
                return row['item_id']
            return cursor.lastrowid

    def get_practice_item_by_id(self, item_id: int) -> Optional[Dict]:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM practice_items WHERE item_id = ?", (item_id,))
            row = cursor.fetchone()
            if row:
                return dict(row)
            return None

    def get_practice_items(self, active_only: bool = True, include_archived: bool = False) -> List[Dict]:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            where = []
            if active_only:
                where.append('pi.is_active = 1')
            if not include_archived:
                where.append('pi.is_archived = 0')
            sql = 'SELECT pi.*, pc.name as category_name FROM practice_items pi LEFT JOIN practice_categories pc ON pi.category_id = pc.id'
            if where:
                sql += ' WHERE ' + ' AND '.join(where)
            sql += ' ORDER BY pc.sort_order, pi.sort_order, pi.name'
            cursor.execute(sql)
            return [dict(row) for row in cursor.fetchall()]

    def create_practice_item(self, name: str, category_id: Optional[int] = None) -> int:
        """创建新的练习小科目，返回新条目的 item_id。"""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO practice_items (name, category_id, sort_order, is_active, is_archived) VALUES (?, ?, 0, 1, 0)",
                (name, category_id)
            )
            conn.commit()
            return cursor.lastrowid

    def update_practice_item_category(self, item_id: int, category_id: Optional[int]) -> None:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('UPDATE practice_items SET category_id = ? WHERE item_id = ?', (category_id, item_id))
            conn.commit()

    def deactivate_practice_item(self, item_id: int) -> None:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('UPDATE practice_items SET is_active = 0 WHERE item_id = ?', (item_id,))
            conn.commit()

    def delete_practice_item(self, item_id: int) -> None:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            _practice_cycles.cleanup_item_history(conn, False, item_id)
            cursor.execute('DELETE FROM practice_items WHERE item_id = ?', (item_id,))
            conn.commit()

    def update_practice_item_name(self, item_id: int, name: str) -> None:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('UPDATE practice_items SET name = ? WHERE item_id = ?', (name, item_id))
            conn.commit()

    def update_practice_item_content_options(self, item_id: int, content_options: str) -> None:
        """更新练习内容预置选项。存逗号分隔字符串或结构化 JSON，空串表示走全局默认。"""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                'UPDATE practice_items SET content_options = ? WHERE item_id = ?',
                (content_options or '', item_id),
            )
            conn.commit()

    # ── Practice Session Cycles (练习周期与环节历史) ──

    def list_practice_cycles(self) -> List[Dict]:
        with self._get_connection() as conn:
            return _practice_cycles.list_cycles(conn, is_mysql=False)

    def get_practice_cycle_by_id(self, cycle_id: int) -> Optional[Dict]:
        with self._get_connection() as conn:
            return _practice_cycles.get_cycle_by_id(conn, is_mysql=False, cycle_id=cycle_id)

    def get_current_practice_cycle(self) -> Optional[Dict]:
        with self._get_connection() as conn:
            return _practice_cycles.get_current_cycle(conn, is_mysql=False)

    def create_practice_cycle(
        self,
        name: Optional[str] = None,
        stage_order: Optional[int] = None,
        lesson_date: Optional[str] = None,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        source: str = "manual",
        copy_from_cycle_id: Optional[int] = None,
    ) -> Dict:
        with self._get_connection() as conn:
            res = _practice_cycles.create_cycle(
                conn,
                is_mysql=False,
                name=name,
                stage_order=stage_order,
                lesson_date=lesson_date,
                start_date=start_date,
                end_date=end_date,
                source=source,
                copy_from_cycle_id=copy_from_cycle_id,
            )
            conn.commit()
            return res

    def save_item_sessions_for_cycle(
        self,
        item_id: int,
        content_options: str,
        cycle_id: Optional[int] = None,
        source: str = "manual",
    ) -> Dict:
        with self._get_connection() as conn:
            res = _practice_cycles.save_item_sessions_for_cycle(
                conn,
                is_mysql=False,
                item_id=item_id,
                content_options=content_options,
                cycle_id=cycle_id,
                source=source,
            )
            conn.commit()
            return res

    def sync_assignment_cycle_sessions(
        self,
        lesson_date: str,
        stage_order: Optional[int],
        stage_start: Optional[str],
        stage_end: Optional[str],
        item_sessions: List,
        clear_item_ids: Optional[List[int]] = None,
        stage_order_explicit: bool = False,
    ) -> Dict:
        with self._get_connection() as conn:
            res = _practice_cycles.sync_assignment_cycle_sessions(
                conn,
                is_mysql=False,
                lesson_date=lesson_date,
                stage_order=stage_order,
                stage_start=stage_start,
                stage_end=stage_end,
                item_sessions=item_sessions,
                clear_item_ids=clear_item_ids,
                stage_order_explicit=stage_order_explicit,
            )
            conn.commit()
            return res

    def get_cycle_sessions_map(self, cycle_id: int) -> Dict[int, Dict]:
        with self._get_connection() as conn:
            return _practice_cycles.get_cycle_sessions_map(conn, is_mysql=False, cycle_id=cycle_id)

    def get_item_history_counts(self) -> Dict[int, int]:
        with self._get_connection() as conn:
            return _practice_cycles.get_item_history_counts(conn, is_mysql=False)

    def get_item_session_history(self, item_id: int) -> List[Dict]:
        with self._get_connection() as conn:
            return _practice_cycles.get_item_session_history(conn, is_mysql=False, item_id=item_id)

    def cleanup_assignment_cycle_on_delete(self, lesson_date: str) -> List:
        with self._get_connection() as conn:
            rolled_back = _practice_cycles.cleanup_assignment_cycle_on_delete(
                conn, is_mysql=False, lesson_date=lesson_date
            )
            conn.commit()
            return rolled_back

    def update_practice_item_sort_order(self, item_id: int, sort_order: int) -> None:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('UPDATE practice_items SET sort_order = ? WHERE item_id = ?', (sort_order, item_id))
            conn.commit()

    def archive_practice_item(self, item_id: int) -> None:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('UPDATE practice_items SET is_archived = 1 WHERE item_id = ?', (item_id,))
            conn.commit()

    def unarchive_practice_item(self, item_id: int) -> None:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('UPDATE practice_items SET is_archived = 0 WHERE item_id = ?', (item_id,))
            conn.commit()

    def merge_practice_item(self, from_id: int, to_id: int, from_name: str, to_name: str) -> None:
        """
        合并两个小科目：删除 from_id，保留 to_id，
        同时把所有历史记录里的 from_name 替换为 to_name。
        """
        with self._get_connection() as conn:
            cursor = conn.cursor()
            # 1. 找出所有涉及 from_name 的历史记录
            cursor.execute('SELECT date, items FROM daily_practices')
            rows = cursor.fetchall()

            # 2. 逐条检查并更新包含 from_name 的记录
            for row in rows:
                date_str, items_json = row['date'], row['items']
                try:
                    items = json.loads(items_json)
                except (json.JSONDecodeError, TypeError):
                    continue
                changed = False
                for entry in items:
                    if isinstance(entry, dict) and entry.get('item') == from_name:
                        entry['item'] = to_name
                        entry['item_id'] = to_id
                        changed = True
                if changed:
                    cursor.execute(
                        'UPDATE daily_practices SET items = ? WHERE date = ?',
                        (json.dumps(items, ensure_ascii=False), date_str)
                    )

            # 3. 迁移周期环节历史并删除被合并的小科目
            _practice_cycles.merge_item_history(conn, False, from_id, to_id)
            cursor.execute('DELETE FROM practice_items WHERE item_id = ?', (from_id,))
            conn.commit()

    def _match_practice_item_id(self, item_name: str) -> Optional[int]:
        """将自由文本科目名 fuzzy-match 到 practice_items 表的 id，失败返回 None"""
        from difflib import SequenceMatcher
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT item_id, name FROM practice_items WHERE is_archived = 0")
            pi_map = {name: item_id for item_id, name in cursor.fetchall()}
        name = item_name.strip()
        if name in pi_map:
            return pi_map[name]
        for pi_name, pid in pi_map.items():
            if pi_name in name:
                return pid
        for pi_name, pid in pi_map.items():
            if name in pi_name:
                return pid
        best_ratio, best_pid = 0, None
        for pi_name, pid in pi_map.items():
            r = SequenceMatcher(None, name, pi_name).ratio()
            if r > best_ratio and r > 0.6:
                best_ratio, best_pid = r, pid
        return best_pid

    def validate_item_id(self, item_id: int) -> Optional[int]:
        """验证 item_id 是否合法（存在于 practice_items，含归档）。无效返回 None。"""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('SELECT item_id FROM practice_items WHERE item_id = ?', (item_id,))
            if cursor.fetchone():
                return item_id
            return None

    # Weekly assignment operations
    def save_weekly_assignment(self, lesson_date: dt.date, items: List[Dict], notes: Optional[str] = None, images: Optional[List[str]] = None, videos: Optional[List[Dict]] = None) -> None:
        if isinstance(lesson_date, str):
            lesson_date = dt.date.fromisoformat(lesson_date)
        # 增量追加：查询现有 items，合并新旧（按 item 名称去重），再保存
        existing = self.get_weekly_assignment(lesson_date)
        if existing:
            # 按 item 名称去重：新items覆盖旧requirement，旧items保留
            existing_map = {it['item']: it for it in existing['items']}
            for new_item in items:
                existing_map[new_item['item']] = new_item
            merged_items = list(existing_map.values())
        else:
            merged_items = items

        # 补充 item_id（fuzzy match：只有 item_id 为 None/0 时才尝试匹配）
        for it in merged_items:
            if not it.get('item_id'):
                matched = self._match_practice_item_id(it['item'])
                if matched:
                    it['item_id'] = matched
            # 规范化字段名：requirement → requirements（避免新旧数据混用）
            if 'requirement' in it and 'requirements' not in it:
                it['requirements'] = it.pop('requirement')
            if 'requirements' not in it:
                it['requirements'] = ''
            if 'metronome' not in it:
                it['metronome'] = ''

        # 保留 notes（首次录入时保存，后续追加时保留原有 notes 除非明确传入）
        final_notes = notes if notes is not None else (existing['notes'] if existing else None)
        # 保留 images：显式传入时覆盖（包括空数组清空），未传入时保留现有
        merged_images = existing['images'] if images is None and existing else (images if images is not None else [])
        # 保留 videos：显式传入时覆盖（包括空数组清空），未传入时保留现有
        merged_videos = existing['videos'] if videos is None and existing else (videos if videos is not None else [])

        # 计算 stage_start = lesson_date + 1，stage_end = 下一节（attended + scheduled）课日期
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT date FROM lessons ORDER BY date")
            all_lessons = [dt.date.fromisoformat(r[0]) for r in cursor.fetchall()]
            # (attended_dates 查询已移除: stage_order 不再依赖 attended, 见下方注释)
            stage_start = (lesson_date + dt.timedelta(days=1)).isoformat()
            future = [d for d in all_lessons if d > lesson_date]
            if future:
                stage_end = future[0].isoformat()
            else:
                # 没有未来课时，stage_start = lesson_date + 1，stage_end = stage_start + 6（完整7天周期，inclusive）
                stage_start_val = lesson_date + dt.timedelta(days=1)
                stage_end = (stage_start_val + dt.timedelta(days=6)).isoformat()
            # stage_order = 该课之前已录作业的课日数 + 1（2026-03-14 起的正式 stage 序列重排）。
            # 2025-11~2026-03-07 是旧体系数据 (stage_order 为负, stage_end 全指向 2026-03-14),
            # 用 >= '2026-03-14' 排除它们, 保证历史 Stage 1-17 编号不漂移 (agy review 确认, 2026-08-25).
            # 任意课 (attended/scheduled/cancelled 任一) 录了 assignment 即拿到下一个连续编号;
            # 没录作业的课不占号, list_stages 不会出现空的未来 stage.
            cursor.execute('''
                SELECT COUNT(DISTINCT lesson_date) FROM weekly_assignments
                WHERE lesson_date >= '2026-03-14' AND lesson_date < ?
                  AND (stage_order > 0 OR stage_order IS NULL)
            ''', (lesson_date.isoformat(),))
            cnt = cursor.fetchone()[0]
            stage_order = cnt + 1

            cursor.execute('''
                INSERT INTO weekly_assignments (lesson_date, stage_start, stage_end, stage_order, items, notes, images, videos)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(lesson_date) DO UPDATE SET
                    stage_start = excluded.stage_start,
                    stage_end = excluded.stage_end,
                    stage_order = excluded.stage_order,
                    items = excluded.items,
                    notes = excluded.notes,
                    images = excluded.images,
                    videos = excluded.videos
            ''', (lesson_date.isoformat(), stage_start, stage_end, stage_order,
                  json.dumps(merged_items, ensure_ascii=False), final_notes,
                  json.dumps(merged_images, ensure_ascii=False),
                  json.dumps(merged_videos, ensure_ascii=False)))
            conn.commit()

    def get_weekly_assignment_for_week(self, anchor_date: dt.date) -> Optional[Dict]:
        """查找最接近 anchor_date 的那条作业记录（lesson_date <= anchor_date，按时间倒序取第一条）。
        这样不管家长存的是周一还是周中上课日，都能匹配到对应的自然周。"""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT * FROM weekly_assignments
                WHERE lesson_date <= ?
                ORDER BY lesson_date DESC
                LIMIT 1
            ''', (anchor_date.isoformat(),))
            row = cursor.fetchone()
            if row:
                return {
                    'id': row['id'],
                    'lesson_date': dt.date.fromisoformat(row['lesson_date']),
                    'stage_start': dt.date.fromisoformat(row['stage_start']) if row['stage_start'] else None,
                    'stage_end': dt.date.fromisoformat(row['stage_end']) if row['stage_end'] else None,
                    'stage_order': row['stage_order'],
                    'items': json.loads(row['items']),
                    'notes': row['notes'],
                    'images': json.loads(row['images']) if row['images'] else [],
                    'videos': json.loads(row['videos']) if row['videos'] else []
                }
            return None

    def get_weekly_assignment(self, week_start: dt.date) -> Optional[Dict]:
        """查找指定自然周（week_start 为周一）的作业记录。
        找该周最接近的 lesson_date（上课日），返回对应的作业。"""
        if isinstance(week_start, str):
            week_start = dt.date.fromisoformat(week_start)
        with self._get_connection() as conn:
            cursor = conn.cursor()
            week_end = week_start + dt.timedelta(days=6)
            cursor.execute('''
                SELECT * FROM weekly_assignments
                WHERE lesson_date >= ? AND lesson_date <= ?
                ORDER BY lesson_date DESC
                LIMIT 1
            ''', (week_start.isoformat(), week_end.isoformat()))
            row = cursor.fetchone()
            if row:
                return {
                    'id': row['id'],
                    'lesson_date': dt.date.fromisoformat(row['lesson_date']),
                    'stage_start': dt.date.fromisoformat(row['stage_start']) if row['stage_start'] else None,
                    'stage_end': dt.date.fromisoformat(row['stage_end']) if row['stage_end'] else None,
                    'stage_order': row['stage_order'],
                    'items': json.loads(row['items']),
                    'notes': row['notes'],
                    'images': json.loads(row['images']) if row['images'] else [],
                    'videos': json.loads(row['videos']) if row['videos'] else []
                }
            return None

    def get_weekly_assignments_in_range(self, start: dt.date, end: dt.date) -> List[Dict]:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT * FROM weekly_assignments
                WHERE lesson_date >= ? AND lesson_date <= ?
                ORDER BY lesson_date
            ''', (start.isoformat(), end.isoformat()))
            return [{
                'id': row['id'],
                'lesson_date': dt.date.fromisoformat(row['lesson_date']),
                'stage_start': dt.date.fromisoformat(row['stage_start']) if row['stage_start'] else None,
                'stage_end': dt.date.fromisoformat(row['stage_end']) if row['stage_end'] else None,
                'stage_order': row['stage_order'],
                'items': json.loads(row['items']),
                'notes': row['notes'],
                'images': json.loads(row['images']) if row['images'] else [],
                'videos': json.loads(row['videos']) if row['videos'] else []
            } for row in cursor.fetchall()]

    def get_weekly_assignment_by_date(self, lesson_date: dt.date) -> Optional[Dict]:
        """A2 fix: 按精确 lesson_date 查 weekly_assignment (用于 conflict-check + edit-in-place 预填).

        与 get_weekly_assignment(week_start) 区别: 该方法按周查, 返回该周最近一条;
        本方法按精确 lesson_date 查, 用于 A2 conflict 检测 (确认指定日期是否已有要求)
        和 A1 edit-mode 反填现有 items.
        """
        if isinstance(lesson_date, str):
            lesson_date = dt.date.fromisoformat(lesson_date)
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT * FROM weekly_assignments
                WHERE lesson_date = ?
                LIMIT 1
            ''', (lesson_date.isoformat(),))
            row = cursor.fetchone()
            if not row:
                return None
            return {
                'id': row['id'],
                'lesson_date': dt.date.fromisoformat(row['lesson_date']) if isinstance(row['lesson_date'], str) else row['lesson_date'],
                'stage_start': dt.date.fromisoformat(row['stage_start']) if row['stage_start'] and isinstance(row['stage_start'], str) else (row['stage_start'] if row['stage_start'] else None),
                'stage_end': dt.date.fromisoformat(row['stage_end']) if row['stage_end'] and isinstance(row['stage_end'], str) else (row['stage_end'] if row['stage_end'] else None),
                'stage_order': row['stage_order'],
                'items': json.loads(row['items']) if isinstance(row['items'], str) else row['items'],
                'notes': row['notes'],
                'images': json.loads(row['images']) if row['images'] and isinstance(row['images'], str) else (row['images'] if row['images'] else []),
                'videos': json.loads(row['videos']) if row['videos'] and isinstance(row['videos'], str) else (row['videos'] if row['videos'] else []),
            }

    # Daily practice operations
    def save_daily_practice(self, date: dt.date, items: List[Dict], total_minutes: int, log: Optional[str] = None, practiced: str = 'Y',
                            channel: Optional[str] = None, method: Optional[str] = None, session_id: Optional[str] = None,
                            practice_at: Optional[str] = None) -> None:
        """
        practice_at (2026-06-13): CST ISO 'YYYY-MM-DD HH:MM:SS[.fff]', 代表练习实际时间.
        - 新建记录: 写入 practice_at 列
        - 更新记录: 仅当显式传入时覆盖 (merge 场景保留首次的 practice_at)
        """
        if isinstance(date, str):
            date = dt.date.fromisoformat(date)
        input_items = list(items)  # 原始输入，用于 audit log
        with self._get_connection() as conn:
            cursor = conn.cursor()
            # BEGIN IMMEDIATE 获取写锁，防止并发覆盖
            cursor.execute('BEGIN IMMEDIATE')

            # 验证所有 item_id 合法性，无效则抛异常
            for it in items:
                vid = it.get('item_id')
                if vid is None:
                    raise ValueError(f"科目 {it.get('item')} 缺少 item_id")
                cursor.execute('SELECT item_id FROM practice_items WHERE item_id = ?', (vid,))
                if not cursor.fetchone():
                    raise ValueError(f"科目 ID {vid}（{it.get('item')}）不存在")

            cursor.execute('SELECT items, log, practiced FROM daily_practices WHERE date = ?', (date.isoformat(),))
            row = cursor.fetchone()
            if row:
                existing_items = json.loads(row[0]) if row[0] else []
                existing_log = row[1] or ''
                existing_practiced = row[2] or 'Y'

                # 合并 items：同名累加分钟数，不同则追加
                # 26093002: 同时累加 seconds（秒是真值；缺 seconds 的旧条目按 minutes*60 视作）
                for it in items:
                    found = False
                    for ex in existing_items:
                        if ex.get('item') == it['item']:
                            _ex_secs = _item_secs(ex)   # 先取, 免得回退时读到已加过的分钟
                            ex['minutes'] += it['minutes']
                            ex['seconds'] = _ex_secs + _item_secs(it)
                            found = True
                            break
                    if not found:
                        new_it = dict(it)
                        new_it['seconds'] = _item_secs(it)
                        existing_items.append(new_it)
                merged_items = existing_items
                merged_total = sum(it.get('minutes', 0) for it in merged_items)
                merged_total_seconds = sum(_item_secs(it) for it in merged_items)
                merged_log = (existing_log + '\n' + log).strip() if log else existing_log
                final_practiced = 'Y' if merged_total > 0 else existing_practiced
                # UPDATE 路径: 永远不覆盖 practice_at (保留首次的练习时间)
                # 只有在"该日首次创建"时 (新 INSERT 路径) 才写 practice_at
                cursor.execute('''
                    UPDATE daily_practices
                    SET items = ?, total_minutes = ?, total_seconds = ?, log = ?, practiced = ?
                    WHERE date = ?
                ''', (json.dumps(merged_items, ensure_ascii=False), merged_total, merged_total_seconds, merged_log, final_practiced, date.isoformat()))
                audit_items = merged_items
                audit_total = merged_total
            else:
                # 新建记录 (含 practice_at)
                insert_total_seconds = sum(_item_secs(it) for it in items)
                normalized_items = []
                for it in items:
                    new_it = dict(it)
                    new_it['seconds'] = _item_secs(it)
                    normalized_items.append(new_it)
                cursor.execute('''
                    INSERT INTO daily_practices (date, items, total_minutes, total_seconds, log, practiced, practice_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                ''', (date.isoformat(), json.dumps(normalized_items, ensure_ascii=False), total_minutes, insert_total_seconds, log, practiced, practice_at))
                audit_items = normalized_items
                audit_total = total_minutes

            # Sprint 09 P0-22 (PR-E): audit 移入事务内 (commit 前), 业务失败 → 整事务 rollback → audit 也不写.
            # 旧实现: audit 在事务外独立 commit (log_practice_audit), 业务成功但 audit 写失败 = 数据溯源断裂.
            if channel and method:
                cursor.execute('''
                    INSERT INTO practice_audit_log
                    (channel, method, practice_date, input_items, result_items, total_minutes, error, session_id)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ''', (channel, method, date.isoformat(),
                      json.dumps(input_items, ensure_ascii=False),
                      json.dumps(audit_items, ensure_ascii=False),
                      audit_total, None, session_id))
            conn.commit()

        # (PR-E: audit 已移入事务内, 这里不再有事务外 audit 调用)

    def log_practice_audit(self, channel: str, method: str, practice_date: dt.date,
                           input_items: List[Dict], result_items: List[Dict],
                           total_minutes: int, error: Optional[str] = None,
                           session_id: Optional[str] = None) -> None:
        """写一条练习录入审计日志（数据溯源用）"""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                INSERT INTO practice_audit_log
                (channel, method, practice_date, input_items, result_items, total_minutes, error, session_id)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ''', (channel, method, practice_date.isoformat(),
                  json.dumps(input_items, ensure_ascii=False),
                  json.dumps(result_items, ensure_ascii=False),
                  total_minutes, error, session_id))
            conn.commit()

    def append_behavior_log(self, date: dt.date, entry: Dict) -> None:
        """追加一条行为日志到当天的 behavior_log JSON 数组"""
        if isinstance(date, str):
            date = dt.date.fromisoformat(date)
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('BEGIN IMMEDIATE')
            cursor.execute('SELECT behavior_log FROM daily_practices WHERE date = ?', (date.isoformat(),))
            row = cursor.fetchone()
            if row:
                log_list = json.loads(row[0]) if row[0] else []
            else:
                log_list = []
            log_list.append(entry)
            cursor.execute('''
                UPDATE daily_practices SET behavior_log = ? WHERE date = ?
            ''', (json.dumps(log_list, ensure_ascii=False), date.isoformat()))
            conn.commit()

    @staticmethod
    def _normalize_items(raw) -> List[Dict]:
        """
        兼容旧数据格式：将 ['item1', 'item2'] 字符串列表
        规范化为 [{'item': 'item1', 'minutes': 0}, ...]
        正常格式直接返回。
        """
        items = json.loads(raw) if isinstance(raw, str) else raw
        if not items:
            return []
        if items and isinstance(items[0], str):
            return [{'item': name, 'minutes': 0} for name in items]
        return items

    def remove_daily_practice_record_by_id(self, date: dt.date, item_id: int) -> None:
        """根据日期和 item_id 从 JSON items 数组中删除指定项目"""
        existing = self.get_daily_practice(date)
        if not existing:
            return
        items = existing.get("items", [])
        new_items = [it for it in items if it.get("item_id") != item_id]
        if not new_items:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute('DELETE FROM daily_practices WHERE date = ?', (date.isoformat(),))
                conn.commit()
        else:
            new_total = sum(it.get("minutes", 0) for it in new_items)
            # 26093002: items 里的秒也要保留/补齐（旧条目按 minutes*60 视作）
            for it in new_items:
                it.setdefault("seconds", int(it.get("minutes", 0) or 0) * 60)
            new_total_seconds = sum(_item_secs(it) for it in new_items)
            # 直接写 DB，绕过 save_daily_practice 的合并逻辑，避免旧数据干扰
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    INSERT OR REPLACE INTO daily_practices (date, items, total_minutes, total_seconds, log, practiced)
                    VALUES (?, ?, ?, ?, ?, ?)
                ''', (date.isoformat(), json.dumps(new_items, ensure_ascii=False),
                      new_total, new_total_seconds, existing.get("log", ""), 'Y'))
                conn.commit()

    def remove_daily_practice_item(self, date: dt.date, item_name: str) -> None:
        """从指定日期的练习记录中删除一个项目（减少其分钟数），若无其他项目则删除整条记录"""
        existing = self.get_daily_practice(date)
        if not existing:
            return
        items = existing.get("items", [])
        new_items = [it for it in items if it.get("item") != item_name]
        if not new_items:
            # 删除整条记录
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute('DELETE FROM daily_practices WHERE date = ?', (date.isoformat(),))
                conn.commit()
        else:
            new_total = sum(it.get("minutes", 0) for it in new_items)
            self.save_daily_practice(date, new_items, new_total, existing.get("log"),
                                   channel='internal', method='remove_record')

    def get_daily_practice(self, date: dt.date) -> Optional[Dict]:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('SELECT * FROM daily_practices WHERE date = ?', (date.isoformat(),))
            row = cursor.fetchone()
            if row:
                mins = row['total_minutes'] or 0
                return {
                    'id': row['id'],
                    'date': dt.date.fromisoformat(row['date']),
                    'items': self._normalize_items(row['items']),
                    'total_minutes': row['total_minutes'],
                    # 26093002: 秒真值; 老行(列为 0 但分钟 > 0)按 minutes*60 兜底, 不返回 0
                    'total_seconds': row['total_seconds'] if ('total_seconds' in row.keys() and row['total_seconds']) else int(mins) * 60,
                    'log': row['log'],
                    'practiced': row['practiced'] if 'practiced' in row.keys() else 'Y',
                    # 26093002: behavior_log 列可为 NULL (ALTER 加列无默认值), json.loads(None) 会抛
                    'behavior_log': json.loads(row['behavior_log']) if ('behavior_log' in row.keys() and row['behavior_log']) else [],
                    # 2026-07-27 补: practice_at 字段 (migrate_add_practice_at.py 加列后漏读)
                    'practice_at': row['practice_at'] if 'practice_at' in row.keys() else None,
                }
            return None

    def get_daily_practices_in_range(self, start: dt.date, end: dt.date) -> List[Dict]:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT * FROM daily_practices
                WHERE date >= ? AND date <= ?
                ORDER BY date
            ''', (start.isoformat(), end.isoformat()))
            return [{
                'id': row['id'],
                'date': dt.date.fromisoformat(row['date']),
                'items': self._normalize_items(row['items']),
                'total_minutes': row['total_minutes'],
                'total_seconds': row['total_seconds'] if ('total_seconds' in row.keys() and row['total_seconds']) else int(row['total_minutes'] or 0) * 60,
                'log': row['log'],
                'practiced': row['practiced'] if 'practiced' in row.keys() else 'Y',
                'behavior_log': json.loads(row['behavior_log']) if ('behavior_log' in row.keys() and row['behavior_log']) else [],
            } for row in cursor.fetchall()]

    # ─── Progress → daily_practices.log ───────────────────────────────────────
    def save_progress_to_log(self, date: dt.date, note: str) -> None:
        """
        将一句话进展追加到 daily_practices.log。
        有打卡记录 → 追加到 log；无打卡 → 创建仅有 log 的记录。
        """
        existing = self.get_daily_practice(date)
        if existing:
            existing_log = existing.get('log') or ''
            new_log = f"{existing_log}\n{note}".strip()
            self.save_daily_practice(date, existing['items'], existing['total_minutes'], new_log,
                                   channel='internal', method='note')
        else:
            self.save_daily_practice(date, [], 0, note, practiced='N',
                                   channel='internal', method='note')

    def get_progress_from_log(self, date: dt.date) -> Optional[str]:
        """读取某日的进展（从 daily_practices.log，取第一条非空行）"""
        row = self.get_daily_practice(date)
        if not row or not row.get('log'):
            return None
        lines = [l.strip() for l in row['log'].splitlines() if l.strip()]
        return lines[0] if lines else None

    def get_progress_from_log_in_range(self, start: dt.date, end: dt.date) -> Dict[str, str]:
        """读取日期区间内所有进展摘要（每天取 log 第一行）"""
        practices = self.get_daily_practices_in_range(start, end)
        result = {}
        for p in practices:
            log = p.get('log')
            if log:
                lines = [l.strip() for l in log.splitlines() if l.strip()]
                if lines:
                    key = p['date'].isoformat()[:10] if hasattr(p['date'], 'isoformat') else str(p['date'])[:10]
                    result[key] = lines[0]
        return result

    # ─── 一次性迁移：daily_progress → daily_practices.log ────────────────────
    def migrate_daily_progress_to_log(self) -> int:
        """
        将 daily_progress 表的所有 note 迁移到 daily_practices.log。
        返回迁移条数。
        """
        migrated = 0
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('SELECT date, note FROM daily_progress ORDER BY date')
            for row in cursor.fetchall():
                date = dt.date.fromisoformat(row['date'])
                note = row['note']
                if not note:
                    continue
                # 读取现有 daily_practice（如果有）
                cursor2 = conn.cursor()
                cursor2.execute('SELECT items, total_minutes, log FROM daily_practices WHERE date = ?',
                                (date.isoformat(),))
                existing_row = cursor2.fetchone()
                if existing_row:
                    items = json.loads(existing_row['items'] or '[]')
                    total = existing_row['total_minutes'] or 0
                    existing_log = existing_row['log'] or ''
                    new_log = f"{existing_log}\n{note}".strip() if existing_log else note
                    cursor2.execute('''
                        UPDATE daily_practices SET items=?, total_minutes=?, log=?
                        WHERE date=?
                    ''', (json.dumps(items), total, new_log, date.isoformat()))
                else:
                    cursor2.execute('''
                        INSERT INTO daily_practices (date, items, total_minutes, log)
                        VALUES (?, '[]', 0, ?)
                    ''', (date.isoformat(), note))
                migrated += 1
            conn.commit()
        return migrated

    # ─── Practice Session 事实表操作 (2026-07-27 PRD: 练习计时细分内容) ─────
    # 白名单: 只接受 ♪ / ♩ (后续新增音符只改这里)
    _ALLOWED_TEMPO_NOTES = ("♪", "♩")
    _BPM_MIN = 40
    # 与 src/kid_app/schemas.py 的 BPM_MAX 必须一致 (tests/test_bpm_bounds_consistency.py 守门).
    # 2026-11-03: schemas 已放宽到 200, 这里漏改 → 151-200 被 DB 层拒成 400.
    _BPM_MAX = 200
    _CONTENT_MAX_LEN = 200
    _REPS_MIN = 1
    _REPS_MAX = 99

    def _validate_session_fields(self, tempo_note: str, tempo_bpm: int, duration_minutes: int, content: str,
                                 reps: Optional[int] = None) -> None:
        """校验 session 业务字段. 失败 raise ValueError."""
        if tempo_note not in self._ALLOWED_TEMPO_NOTES:
            raise ValueError(f"tempo_note 必须是 {self._ALLOWED_TEMPO_NOTES} 之一, 收到 {tempo_note!r}")
        if not (self._BPM_MIN <= tempo_bpm <= self._BPM_MAX):
            raise ValueError(f"tempo_bpm 必须在 {self._BPM_MIN}-{self._BPM_MAX} 之间, 收到 {tempo_bpm}")
        if duration_minutes <= 0:
            raise ValueError(f"duration_minutes 必须 > 0, 收到 {duration_minutes}")
        if not isinstance(content, str) or not content.strip() or len(content) > self._CONTENT_MAX_LEN:
            raise ValueError(f"content 必须是 1-{self._CONTENT_MAX_LEN} 个字符的非空字符串, 收到 {content!r}")
        if reps is not None and (isinstance(reps, bool) or not isinstance(reps, int)
                                 or not (self._REPS_MIN <= reps <= self._REPS_MAX)):
            raise ValueError(f"reps 必须在 {self._REPS_MIN}-{self._REPS_MAX} 之间或为空, 收到 {reps!r}")

    def create_practice_session(self, practice_date: dt.date, item_id: int, item_name: str,
                                 duration_minutes: int, tempo_note: str = "♪", tempo_bpm: int = 80,
                                 content: str = "", content_source: str = "manual",
                                 is_extra: bool = False, started_at: Optional[str] = None,
                                 reps: Optional[int] = None,
                                 duration_seconds: Optional[int] = None) -> Dict:
        """插入 1 条 session, 返回插入后的 dict. 不动 daily_practices 汇总.

        单纯插入, 不事务化同步 daily 汇总 (由 save_practice_session_and_daily_summary 调用).
        reps: 1-99, None 表示未记录 (落库 NULL, 不是 0).
        duration_seconds (26093002): 秒真值; 不传则 duration_minutes * 60 (旧调用兼容).
        """
        self._validate_session_fields(tempo_note, tempo_bpm, duration_minutes, content, reps)
        secs = int(duration_seconds) if duration_seconds is not None else int(duration_minutes) * 60
        if isinstance(practice_date, str):
            practice_date = dt.date.fromisoformat(practice_date)
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """INSERT INTO practice_sessions
                   (practice_date, item_id, item_name, duration_minutes, duration_seconds,
                    tempo_note, tempo_bpm, content, content_source,
                    is_extra, started_at, reps)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (practice_date.isoformat(), item_id, item_name, duration_minutes, secs,
                 tempo_note, tempo_bpm, content, content_source,
                 1 if is_extra else 0, started_at, reps),
            )
            new_id = cursor.lastrowid
            if new_id is None:
                raise RuntimeError("INSERT 后 lastrowid 为空, 不应发生")
            conn.commit()
        return self.get_practice_session_by_id(new_id)

    def get_practice_session_by_id(self, session_id: int) -> Dict:
        """查单条 session, 不存在 raise ValueError."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM practice_sessions WHERE id = ?", (session_id,))
            row = cursor.fetchone()
            if not row:
                raise ValueError(f"session_id={session_id} 不存在")
            return dict(row)

    def get_practice_sessions(self, practice_date: dt.date, item_id: Optional[int] = None) -> List[Dict]:
        """查某日所有 session (可选 item_id 过滤). 顺序: created_at ASC, id ASC."""
        if isinstance(practice_date, str):
            practice_date = dt.date.fromisoformat(practice_date)
        sql = "SELECT * FROM practice_sessions WHERE practice_date = ?"
        params: List = [practice_date.isoformat()]
        if item_id is not None:
            sql += " AND item_id = ?"
            params.append(item_id)
        sql += " ORDER BY created_at ASC, id ASC"
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(sql, params)
            return [dict(r) for r in cursor.fetchall()]

    def get_practice_sessions_in_range(
        self, start: dt.date, end: dt.date, item_id: Optional[int] = None
    ) -> List[Dict]:
        """查日期闭区间 [start, end] 内全部 session. 顺序: practice_date, started_at, id."""
        if isinstance(start, str):
            start = dt.date.fromisoformat(start)
        if isinstance(end, str):
            end = dt.date.fromisoformat(end)
        sql = (
            "SELECT * FROM practice_sessions "
            "WHERE practice_date >= ? AND practice_date <= ?"
        )
        params: List = [start.isoformat(), end.isoformat()]
        if item_id is not None:
            sql += " AND item_id = ?"
            params.append(item_id)
        sql += " ORDER BY practice_date ASC, COALESCE(started_at, created_at) ASC, id ASC"
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(sql, params)
            return [dict(r) for r in cursor.fetchall()]

    def get_daily_item_practice_summary(self) -> List[Dict]:
        """按日×科目聚合全量练习 session（轻量，供 /stages 列表用）。

        返回字段全部归一化为原生 Python 类型（int/str），避免 JSON 序列化问题。
        """
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT practice_date,
                       item_id,
                       MAX(item_name) AS item_name,
                       COUNT(*) AS session_count,
                       SUM(duration_minutes) AS total_minutes,
                       SUM(CASE WHEN COALESCE(duration_seconds, 0) > 0
                                THEN duration_seconds
                                ELSE COALESCE(duration_minutes, 0) * 60 END) AS total_seconds
                FROM practice_sessions
                GROUP BY practice_date, item_id
                """
            )
            rows = cursor.fetchall()
        out: List[Dict] = []
        for r in rows:
            d = dict(r)
            out.append({
                "practice_date": str(d.get("practice_date") or "")[:10],
                "item_id": int(d.get("item_id") or 0),
                "item_name": str(d.get("item_name") or ""),
                "session_count": int(d.get("session_count") or 0),
                "total_minutes": int(d.get("total_minutes") or 0),
                "total_seconds": int(d.get("total_seconds") or 0),
            })
        return out

    def list_stages(self) -> List[Dict]:
        """列出历史 stage (按 stage_order 降序). 同 order 多行取 id 最大一条.

        Sprint 26081001: 过滤 stage_order IS NULL / = 0 (老 NULL + 新录入 bug).
        保留浮点 stage_order (0.01-0.12 表示早期大课, 早于小课 stage 1).
        """
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT id, stage_order, lesson_date, stage_start, stage_end, items, notes
                FROM weekly_assignments
                WHERE stage_start IS NOT NULL
                  AND stage_order IS NOT NULL
                  AND stage_order != 0
                ORDER BY stage_order DESC, id DESC
                """
            )
            seen = set()
            out: List[Dict] = []
            for row in cursor.fetchall():
                r = dict(row)
                key = r.get("stage_order")
                if key is None:
                    key = r.get("stage_start")
                if key in seen:
                    continue
                seen.add(key)
                items = []
                try:
                    items = json.loads(r["items"] or "[]")
                except Exception:
                    items = []
                out.append({
                    "id": r["id"],
                    "stage_order": r["stage_order"],
                    "lesson_date": r["lesson_date"],
                    "stage_start": r["stage_start"],
                    "stage_end": r["stage_end"],
                    "item_count": len(items),
                    "notes": r.get("notes") or "",
                    "assigned_items": [
                        str(it.get("item") or it.get("item_name") or "").strip()
                        for it in items
                        if isinstance(it, dict) and (it.get("item") or it.get("item_name"))
                    ],
                })
            return out

    def get_stage_by_order(self, stage_order) -> Optional[Dict]:
        """按 stage_order 取最新一条 assignment (含 items).

        Sprint 26081001: stage_order 可能是浮点 (0.01-0.12 早期大课), 不再 int() 强制转.
        """
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT * FROM weekly_assignments
                WHERE stage_order = ?
                ORDER BY id DESC LIMIT 1
                """,
                (stage_order,),
            )
            row = cursor.fetchone()
            if not row:
                return None
            return {
                "id": row["id"],
                "lesson_date": row["lesson_date"],
                "stage_start": row["stage_start"],
                "stage_end": row["stage_end"],
                "stage_order": row["stage_order"],
                "items": json.loads(row["items"]) if row["items"] else [],
                "notes": row["notes"],
                "images": json.loads(row["images"]) if row["images"] else [],
            }

    def get_stage_containing_date(self, day: dt.date) -> Optional[Dict]:
        """找包含 day 的 stage (stage_start <= day <= stage_end)."""
        if isinstance(day, str):
            day = dt.date.fromisoformat(day)
        day_s = day.isoformat()
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT * FROM weekly_assignments
                WHERE stage_start IS NOT NULL
                  AND stage_start <= ?
                  AND (stage_end IS NULL OR stage_end >= ?)
                ORDER BY id DESC LIMIT 1
                """,
                (day_s, day_s),
            )
            row = cursor.fetchone()
            if not row:
                return None
            return {
                "id": row["id"],
                "lesson_date": row["lesson_date"],
                "stage_start": row["stage_start"],
                "stage_end": row["stage_end"],
                "stage_order": row["stage_order"],
                "items": json.loads(row["items"]) if row["items"] else [],
                "notes": row["notes"],
                "images": json.loads(row["images"]) if row["images"] else [],
            }

    def get_latest_session_tempo(self, item_id: int) -> Optional[Dict]:
        """读 practice_items 冗余列 (Q1=B). NULL → 回退查 sessions 表."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT last_tempo_note, last_tempo_bpm, last_session_at FROM practice_items WHERE item_id = ?",
                (item_id,),
            )
            row = cursor.fetchone()
            d = dict(row) if row else {}
            if d.get("last_tempo_note") and d.get("last_tempo_bpm"):
                return d
            # fallback: 查 sessions 表 (适配历史数据迁移后冗余列为 NULL)
            cursor2 = conn.cursor()
            cursor2.execute(
                "SELECT tempo_note AS last_tempo_note, tempo_bpm AS last_tempo_bpm, created_at AS last_session_at "
                "FROM practice_sessions WHERE item_id = ? ORDER BY created_at DESC LIMIT 1",
                (item_id,),
            )
            fb = cursor2.fetchone()
            if fb and fb["tempo_note"] is not None and fb["tempo_bpm"] is not None:
                return dict(fb)
            # 都没有: 尝试 assignments 表
            cursor3 = conn.cursor()
            cursor3.execute(
                "SELECT wi.metronome FROM weekly_assignments wa, json_each(wa.items) AS wi "
                "WHERE wa.item_id = ? AND wi.value->>'metronome' IS NOT NULL "
                "ORDER BY wa.week_start DESC LIMIT 1",
                (item_id,),
            )
            ar = cursor3.fetchone()
            if ar and ar["metronome"]:
                m = ar["metronome"]  # e.g. "♩=82" 或 "♩=95 / 100" (多档速度, 2026-08-09 需求4)
                if "=" in m:
                    note, bpm_str = m.split("=", 1)
                    try:
                        # 多档拼接 (如 "95 / 100") 取第一段; 单档直接取
                        first = bpm_str.strip().split()[0]
                        bpm = int(first)
                        return {"last_tempo_note": note.strip(), "last_tempo_bpm": bpm, "last_session_at": None}
                    except ValueError:
                        pass
            return None

    def _rewrite_behavior_log_reps(self, cursor, practice_date, session_id: int,
                                   reps: Optional[int], remove: bool = False) -> None:
        """整段替换 behavior_log. 只按 session_id 精确匹配.

        2026-09-28 FIX-1 (审计 P0-1): 删掉了原来的 enter_time 兜底匹配.
        真库里 900 条老 entry 没有 session_id, 其中 883 条的 enter_time 与某
        session.started_at 完全相同 (批量补录/同日多科目共享同一 started_at).
        旧兜底会让 PUT reps 把遍数写进所有同 enter_time 的老 entry, 更会让
        delete session 把那些老 entry 整段删掉 (不可逆历史数据损坏).
        老 entry 本来就没有遍数概念 (NULL = 未记录), 没有 session_id 就跳过.

        2026-09-28 FIX-2 (审计 P0-2): 解析失败 / 非 list 时直接 return, 不写库.
        旧代码 except 里塞 entries = [] 后继续走, 最后无条件 UPDATE ... = '[]',
        把非 JSON 文本形态的历史日志整段清空.

        remove=True 时删掉对应条目, 避免删 session 后镜像还留着遍数.
        """
        date_s = practice_date.isoformat() if hasattr(practice_date, "isoformat") else str(practice_date)[:10]
        cursor.execute("SELECT behavior_log FROM daily_practices WHERE date = ?", (date_s,))
        row = cursor.fetchone()
        if not row:
            return
        raw = row["behavior_log"]
        if not raw:
            return
        try:
            entries = json.loads(raw)
        except (TypeError, ValueError):
            return
        if not isinstance(entries, list):
            return
        kept = []
        for entry in entries:
            if not isinstance(entry, dict):
                kept.append(entry)
                continue
            sid = entry.get("session_id")
            if sid is None:
                # 老 entry: 无 session_id, 认不出来就不碰 (不写 reps, 也不删)
                kept.append(entry)
                continue
            try:
                same = int(sid) == int(session_id)
            except (TypeError, ValueError):
                same = False
            if not same:
                kept.append(entry)
                continue
            if remove:
                continue
            patched = dict(entry)
            patched["reps"] = reps
            kept.append(patched)
        cursor.execute(
            "UPDATE daily_practices SET behavior_log = ? WHERE date = ?",
            (json.dumps(kept, ensure_ascii=False), date_s),
        )

    def delete_practice_session(self, session_id: int, expected_version: Optional[int] = None) -> None:
        """删单条 session + 重算 daily 汇总 + 写 audit. 整事务.

        Sprint 09 P0-12 (PR-D): 加 expected_version 乐观锁 (同 update).
        """
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("BEGIN IMMEDIATE")
            try:
                cursor.execute(
                    "SELECT version, practice_date, item_id, item_name, duration_minutes, duration_seconds "
                    "FROM practice_sessions WHERE id = ?",
                    (session_id,),
                )
                row = cursor.fetchone()
                if not row:
                    raise ValueError(f"session_id={session_id} 不存在")
                current_version = row["version"]
                practice_date = row["practice_date"]
                item_id = row["item_id"]
                item_name = row["item_name"]
                removed_minutes = row["duration_minutes"]
                removed_seconds = row["duration_seconds"] if row["duration_seconds"] is not None \
                    else int(removed_minutes) * 60

                # Sprint 09 P0-12: 乐观锁校验
                if expected_version is not None:
                    if int(expected_version) != int(current_version):
                        from src.kid_app.errors import ConflictError
                        conn.rollback()
                        raise ConflictError(
                            f"session_id={session_id} version 冲突: 期望 {expected_version}, 当前 {current_version}",
                            current_version=int(current_version),
                        )

                # 1. 删 session, 并拿掉 behavior_log 里对应那条 (遍数镜像不再残留)
                cursor.execute("DELETE FROM practice_sessions WHERE id = ?", (session_id,))
                self._rewrite_behavior_log_reps(
                    cursor, practice_date, session_id, None, remove=True,
                )
                # 2. 重算 daily 汇总 (只动 minutes; 不在 items 上记 reps)
                cursor.execute("SELECT items, log FROM daily_practices WHERE date = ?", (practice_date,))
                drow = cursor.fetchone()
                if drow:
                    items = json.loads(drow["items"]) if drow["items"] else []
                    new_items = []
                    for it in items:
                        if it.get("item_id") == item_id:
                            _old_secs = _item_secs(it)   # 先取, 免得回退时读到已减过的分钟
                            it["minutes"] = max(0, it.get("minutes", 0) - removed_minutes)
                            it["seconds"] = max(0, _old_secs - removed_seconds)
                            if it["minutes"] > 0:
                                new_items.append(it)
                            # minutes == 0 → 移除整条
                        else:
                            new_items.append(it)
                    new_total = sum(it.get("minutes", 0) for it in new_items)
                    new_total_seconds = sum(_item_secs(it) for it in new_items)
                    # 写回
                    if new_items:
                        cursor.execute(
                            "UPDATE daily_practices SET items = ?, total_minutes = ?, total_seconds = ? WHERE date = ?",
                            (json.dumps(new_items, ensure_ascii=False), new_total, new_total_seconds, practice_date),
                        )
                    else:
                        # 当日无任何 item → 仍保留 daily 行但 minutes=0, items='[]'
                        cursor.execute(
                            "UPDATE daily_practices SET items = '[]', total_minutes = 0, total_seconds = 0 WHERE date = ?",
                            (practice_date,),
                        )
                # 3. 写 audit
                cursor.execute(
                    """INSERT INTO practice_audit_log
                       (channel, method, practice_date, input_items, result_items, total_minutes, error, session_id)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        "internal", "delete_session", practice_date,
                        json.dumps([{"item": item_name, "item_id": item_id, "minutes": removed_minutes}]),
                        json.dumps([]), -removed_minutes, None, str(session_id),
                    ),
                )
                conn.commit()
            except Exception:
                conn.rollback()
                raise

    def update_practice_session(
        self, session_id: int,
        tempo_note: Optional[str] = None,
        tempo_bpm: Optional[int] = None,
        content: Optional[str] = None,
        duration_minutes: Optional[int] = None,
        expected_version: Optional[int] = None,
        reps: Optional[int] = None,
        apply_reps: bool = False,
        duration_seconds: Optional[int] = None,
    ) -> Optional[Dict]:
        """更新 session 的 tempo/content/duration.
        duration_minutes 变化时自动重算 daily 汇总 + 写 audit.
        duration_seconds (26093002): 秒真值, 与 duration_minutes 同时给时以 seconds 为准调整
        daily 的秒合计; 只给 minutes 时 seconds 按 minutes*60 同步.

        Sprint 09 P0-12 (PR-D): 加 expected_version 乐观锁. None=跳过校验 (兼容旧调用),
        整数=WHERE id=? AND version=? 检查, affected_rows=0 即 raise ConflictError(409).
        成功 UPDATE 后 version 自增 1, updated_at = CURRENT_TIMESTAMP.
        """
        # 2026-07-29: 对实际要更新的字段做校验, 避免 OR fallback 绕过空 content 检查
        if tempo_note is not None and tempo_note not in self._ALLOWED_TEMPO_NOTES:
            raise ValueError(f"tempo_note 必须是 {self._ALLOWED_TEMPO_NOTES} 之一, 收到 {tempo_note!r}")
        if tempo_bpm is not None and not (self._BPM_MIN <= tempo_bpm <= self._BPM_MAX):
            raise ValueError(f"tempo_bpm 必须在 {self._BPM_MIN}-{self._BPM_MAX} 之间, 收到 {tempo_bpm}")
        if duration_minutes is not None and duration_minutes <= 0:
            raise ValueError(f"duration_minutes 必须 > 0, 收到 {duration_minutes}")
        if duration_seconds is not None and duration_seconds <= 0:
            raise ValueError(f"duration_seconds 必须 > 0, 收到 {duration_seconds}")
        if content is not None and (not isinstance(content, str) or not content.strip() or len(content) > self._CONTENT_MAX_LEN):
            raise ValueError(f"content 必须是 1-{self._CONTENT_MAX_LEN} 个字符的非空字符串, 收到 {content!r}")
        if apply_reps and reps is not None and (
            isinstance(reps, bool) or not isinstance(reps, int)
            or not (self._REPS_MIN <= reps <= self._REPS_MAX)
        ):
            raise ValueError(f"reps 必须在 {self._REPS_MIN}-{self._REPS_MAX} 之间或为空, 收到 {reps!r}")
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM practice_sessions WHERE id = ?", (session_id,))
            row = cursor.fetchone()
            if not row:
                raise ValueError(f"session_id={session_id} 不存在")
            old_duration = row["duration_minutes"]
            new_duration = duration_minutes if duration_minutes is not None else old_duration
            old_seconds = row["duration_seconds"] if row["duration_seconds"] is not None \
                else int(old_duration) * 60
            if duration_seconds is not None:
                new_seconds = int(duration_seconds)
            elif duration_minutes is not None:
                new_seconds = int(new_duration) * 60
            else:
                new_seconds = old_seconds

            # 1. 更新 session 字段 + version 自增 (Sprint 09 P0-12)
            updates = ["version = version + 1", "updated_at = CURRENT_TIMESTAMP"]
            params: List = []
            if tempo_note:
                updates.append("tempo_note = ?"); params.append(tempo_note)
            if tempo_bpm is not None:
                updates.append("tempo_bpm = ?"); params.append(tempo_bpm)
            if content is not None:
                updates.append("content = ?"); params.append(content)
            if duration_minutes is not None:
                updates.append("duration_minutes = ?"); params.append(duration_minutes)
            if duration_seconds is not None or duration_minutes is not None:
                updates.append("duration_seconds = ?"); params.append(new_seconds)
            if apply_reps:
                updates.append("reps = ?"); params.append(reps)
            # Sprint 09 P0-12: 乐观锁校验 — expected_version 不为 None 时加 WHERE version=?
            if expected_version is not None:
                params.extend([int(expected_version), session_id])
                cursor.execute(
                    f"UPDATE practice_sessions SET {', '.join(updates)} WHERE id = ? AND version = ?",
                    params,
                )
            else:
                params.append(session_id)
                cursor.execute(
                    f"UPDATE practice_sessions SET {', '.join(updates)} WHERE id = ?",
                    params,
                )
            if expected_version is not None and cursor.rowcount == 0:
                # 0 行受影响 = version 不匹配 (已被别人改过) 或记录不存在
                current = self.get_practice_session_by_id(session_id)
                from src.kid_app.errors import ConflictError
                raise ConflictError(
                    f"session_id={session_id} version 冲突: 期望 {expected_version}, 当前 {current.get('version', '?')}",
                    current_state=current,
                    current_version=current.get("version"),
                )

            # 2. 时长变了 → 重算 daily 汇总 (minutes 与 seconds 同步)
            if (duration_minutes is not None and new_duration != old_duration) or \
               (duration_seconds is not None and new_seconds != old_seconds):
                delta = new_duration - old_duration
                delta_seconds = new_seconds - old_seconds
                practice_date = row["practice_date"]
                item_id = row["item_id"]
                cursor.execute("SELECT items FROM daily_practices WHERE date = ?", (practice_date,))
                drow = cursor.fetchone()
                if drow:
                    from json import loads as _loads, dumps as _dumps
                    items = _loads(drow["items"]) if drow["items"] else []
                    new_total = 0
                    new_total_seconds = 0
                    for it in items:
                        if it.get("item_id") == item_id:
                            _old_secs = _item_secs(it)   # 先取, 免得回退时读到已改过的分钟
                            it["minutes"] = max(0, it.get("minutes", 0) + delta)
                            it["seconds"] = max(0, _old_secs + delta_seconds)
                        new_total += it.get("minutes", 0)
                        new_total_seconds += _item_secs(it)
                    cursor.execute(
                        "UPDATE daily_practices SET items = ?, total_minutes = ?, total_seconds = ? WHERE date = ?",
                        (_dumps(items, ensure_ascii=False), new_total, new_total_seconds, practice_date),
                    )
                    # 写 audit
                    cursor.execute(
                        """INSERT INTO practice_audit_log
                           (channel, method, practice_date, input_items, result_items, total_minutes, error, session_id)
                           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                        ("internal", "update_session_duration", practice_date,
                         _dumps([{"session_id": session_id, "old_minutes": old_duration, "new_minutes": new_duration,
                                  "old_seconds": old_seconds, "new_seconds": new_seconds}]),
                         _dumps([]), delta, None, str(session_id)),
                    )

            if apply_reps:
                self._rewrite_behavior_log_reps(
                    cursor, row["practice_date"], session_id, reps, remove=False,
                )

            # 3. 同步冗余列
            cursor.execute("SELECT tempo_note, tempo_bpm FROM practice_sessions WHERE id = ?", (session_id,))
            s = cursor.fetchone()
            if s and s["tempo_note"]:
                cursor.execute(
                    "UPDATE practice_items SET last_tempo_note=?, last_tempo_bpm=?, last_session_at=datetime('now') WHERE item_id=?",
                    (s["tempo_note"], s["tempo_bpm"], row["item_id"]),
                )
            conn.commit()
            cursor.execute("SELECT * FROM practice_sessions WHERE id = ?", (session_id,))
            return dict(cursor.fetchone())

    def save_practice_session_and_daily_summary(self, practice_date: dt.date, item: str, item_id: int,
                                                  minutes: int, tempo_note: str, tempo_bpm: int,
                                                  content: str, content_source: str = "manual",
                                                  practice_at: Optional[str] = None,
                                                  is_extra: bool = False,
                                                  reps: Optional[int] = None,
                                                  seconds: Optional[int] = None) -> Dict:
        """核心事务方法: 写 1 条 session + 同步 daily 汇总 + 写 audit + 更新冗余列.

        Args:
            practice_at: CST ISO 'YYYY-MM-DD HH:MM:SS[.fff]', 与 save_daily_practice 行为一致:
                          新建 daily 行才写 practice_at; 已有 daily 行不动 practice_at (保留首次).
            seconds (26093002): 秒真值; 不传则 minutes * 60 (旧客户端兼容).
                                minutes 语义不变 = ceil(秒/60), 聚合仍是逐条 ceil 后相加.

        Returns: 新插入 session 的 dict.
        """
        self._validate_session_fields(tempo_note, tempo_bpm, minutes, content, reps)
        secs = int(seconds) if seconds is not None else int(minutes) * 60
        if isinstance(practice_date, str):
            practice_date = dt.date.fromisoformat(practice_date)
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("BEGIN IMMEDIATE")
            try:
                # 1. 校验 item_id 合法
                cursor.execute("SELECT name FROM practice_items WHERE item_id = ?", (item_id,))
                item_row = cursor.fetchone()
                if not item_row:
                    raise ValueError(f"item_id={item_id} 不存在")
                actual_item_name = item_row["name"]

                # 2. 读 daily 记录
                cursor.execute("SELECT items, log, practiced, practice_at FROM daily_practices WHERE date = ?", (practice_date.isoformat(),))
                drow = cursor.fetchone()
                existing_items = json.loads(drow["items"]) if drow and drow["items"] else []
                existing_log = drow["log"] if drow and drow["log"] else ""
                existing_practiced = drow["practiced"] if drow and drow["practiced"] else "Y"
                existing_practice_at = drow["practice_at"] if drow else None

                # 3. 写 session (started_at 暂用 created_at 时分秒, UI 后续可改)
                started_at = practice_at  # 业务时间为 CST ISO 字符串
                cursor.execute(
                    """INSERT INTO practice_sessions
                       (practice_date, item_id, item_name, duration_minutes, duration_seconds,
                        tempo_note, tempo_bpm, content, content_source,
                        is_extra, started_at, reps)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (practice_date.isoformat(), item_id, actual_item_name, minutes, secs,
                     tempo_note, tempo_bpm, content, content_source,
                     1 if is_extra else 0, started_at, reps),
                )
                new_session_id = cursor.lastrowid
                if new_session_id is None:
                    raise RuntimeError("INSERT 后 lastrowid 为空, 不应发生")

                # 4. 更新 daily 汇总 (累加 minutes + seconds; 缺 seconds 的旧条目按 minutes*60 视作)
                found = False
                for it in existing_items:
                    if it.get("item") == actual_item_name:
                        _old_secs = _item_secs(it)   # 先取, 免得回退时读到已加过的分钟
                        it["minutes"] = it.get("minutes", 0) + minutes
                        it["seconds"] = _old_secs + secs
                        found = True
                        break
                if not found:
                    existing_items.append({
                        "item": actual_item_name,
                        "item_id": item_id,
                        "minutes": minutes,
                        "seconds": secs,
                    })
                new_total = sum(it.get("minutes", 0) for it in existing_items)
                new_total_seconds = sum(_item_secs(it) for it in existing_items)
                final_practiced = "Y" if new_total > 0 else existing_practiced

                # 5. UPDATE 或 INSERT daily
                if drow:
                    # 已存在: 不覆盖 practice_at (保留首次), 不重置 log
                    cursor.execute(
                        """UPDATE daily_practices
                           SET items = ?, total_minutes = ?, total_seconds = ?, practiced = ?
                           WHERE date = ?""",
                        (json.dumps(existing_items, ensure_ascii=False), new_total, new_total_seconds,
                         final_practiced, practice_date.isoformat()),
                    )
                else:
                    # 新建: 写 practice_at
                    cursor.execute(
                        """INSERT INTO daily_practices
                           (date, items, total_minutes, total_seconds, log, practiced, practice_at)
                           VALUES (?, ?, ?, ?, ?, ?, ?)""",
                        (practice_date.isoformat(),
                         json.dumps(existing_items, ensure_ascii=False), new_total, new_total_seconds, "",
                          final_practiced, practice_at),
                    )

                # 6. 写 audit (append behavior_log, 跟 save_daily_practice 行为一致)
                audit_entry = {
                    "enter_time": practice_at or started_at,
                    "item": actual_item_name,
                    "item_id": item_id,
                    "minutes": minutes,
                    "seconds": secs,
                    "session_id": new_session_id,
                    "content": content,
                    "tempo_note": tempo_note,
                    "tempo_bpm": tempo_bpm,
                    "reps": reps,
                }
                if existing_log:
                    new_log = (existing_log + "\n" + json.dumps(audit_entry, ensure_ascii=False)).strip()
                else:
                    new_log = json.dumps(audit_entry, ensure_ascii=False)
                # behavior_log 是结构化 JSON 数组, 跟 log 文本分开
                cursor.execute("SELECT behavior_log FROM daily_practices WHERE date = ?", (practice_date.isoformat(),))
                blog_row = cursor.fetchone()
                blog_list = json.loads(blog_row["behavior_log"]) if blog_row and blog_row["behavior_log"] else []
                blog_list.append(audit_entry)
                cursor.execute(
                    "UPDATE daily_practices SET behavior_log = ? WHERE date = ?",
                    (json.dumps(blog_list, ensure_ascii=False), practice_date.isoformat()),
                )
                # 同时 append 一条 practice_audit_log (channel=internal, method=session)
                cursor.execute(
                    """INSERT INTO practice_audit_log
                       (channel, method, practice_date, input_items, result_items, total_minutes, error, session_id)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        "internal", "save_session", practice_date.isoformat(),
                        json.dumps([{"item": actual_item_name, "item_id": item_id, "minutes": minutes}]),
                        json.dumps(existing_items, ensure_ascii=False), new_total, None, str(new_session_id),
                    ),
                )

                # 7. 更新冗余列 (Q1=B 性能优化)
                cursor.execute(
                    """UPDATE practice_items
                       SET last_tempo_note = ?, last_tempo_bpm = ?, last_session_at = CURRENT_TIMESTAMP
                       WHERE item_id = ?""",
                    (tempo_note, tempo_bpm, item_id),
                )

                conn.commit()
            except Exception:
                conn.rollback()
                raise

        return self.get_practice_session_by_id(new_session_id)


# Global database instance (双后端: 默认 sqlite3, 有 DATABASE_URL env 用 MySQL)
import os

if os.environ.get("DATABASE_URL", "").startswith("mysql"):
    # Phase 1b: mac 本地 kid_app / 容器都用云 MySQL
    from .database_mysql import MySQLBackend
    db = MySQLBackend(os.environ["DATABASE_URL"])
else:
    db = Database()
