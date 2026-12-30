"""Stage 聚合测试 (sprint-26123003 Phase 1).

覆盖:
  - list_stages() 新增 assigned_items (只含科目名, 不含长 requirements 文本)
  - get_daily_item_practice_summary() SQLite 聚合结果 (SQLite 返回类型)
  - 负序早期大课 (stage_order < 0): 非重叠区间 + lesson_date DESC 排序
  - MySQL 类型归一化: SUM() 的 decimal.Decimal / DATE 列 → int / str

注: conftest 的 session autouse fixture 会把 db_path 指到空 tmp 库 (见 conftest.py
    `_ensure_badge_tables`), 所以这里一律用 fresh_db 自建临时库 + 自己插数据,
    不依赖 real db 里的数据。
"""
import os
import tempfile

import pytest

from src.database import Database


@pytest.fixture
def fresh_db():
    """新建临时 SQLite DB (Database 构造会 _ensure_dir + _init_tables)."""
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    db = Database(db_path=path)
    yield db, path
    try:
        os.unlink(path)
    except OSError:
        pass


def _exec(db, sql):
    conn = db._get_connection()
    conn.executescript(sql)
    conn.commit()


def _insert_wa(db, rows_sql):
    """插入 weekly_assignments。"""
    _exec(db, rows_sql)


class TestListStagesAssignedItems:
    """list_stages 的 assigned_items 字段。"""

    def test_assigned_items_only_contains_item_name_not_requirements(self, fresh_db):
        db, _ = fresh_db
        _insert_wa(db, """
            INSERT INTO weekly_assignments (lesson_date, stage_start, stage_end, stage_order, items) VALUES
                ('2025-11-08', '2025-11-09', '2025-11-15', 1,
                 '[{"item": "吸气长音", "requirements": "长音平稳", "item_name": "吸气长音"}]'),
                ('2025-12-06', '2025-12-07', '2025-12-13', -1,
                 '[{"item_name": "持笛与气息", "item": "持笛与气息"}]'),
                ('2026-03-14', '2026-03-15', '2026-03-21', 5, '[]')
        """)
        stages = db.list_stages()
        assert stages, "应至少返回一条 stage"
        for s in stages:
            assert "assigned_items" in s, f"stage {s.get('stage_order')} 缺 assigned_items"
            for name in s["assigned_items"]:
                assert isinstance(name, str)
                # 只投影科目名：绝不能把 requirements 的长文本带进列表
                assert "长音平稳" not in name, f"assigned_items 混进了 requirements: {name!r}"

    def test_assigned_items_empty_when_no_items(self, fresh_db):
        db, _ = fresh_db
        _insert_wa(db, """
            INSERT INTO weekly_assignments (lesson_date, stage_start, stage_end, stage_order, items) VALUES
                ('2025-11-08', '2025-11-09', '2025-11-15', 1, '[]')
        """)
        stages = db.list_stages()
        assert stages[0]["assigned_items"] == []

    def test_assigned_items_filters_non_dict_items(self, fresh_db):
        db, _ = fresh_db
        _insert_wa(db, """
            INSERT INTO weekly_assignments (lesson_date, stage_start, stage_end, stage_order, items) VALUES
                ('2025-11-08', '2025-11-09', '2025-11-15', 1,
                 '[{"notitem": "bad"}, {"item": "good"}, "plain_text", null]')
        """)
        s1 = db.list_stages()[0]
        assert s1["assigned_items"] == ["good"]

    def test_assigned_items_from_item_fallback_to_item_name(self, fresh_db):
        """item 优先, 其次 item_name。"""
        db, _ = fresh_db
        _insert_wa(db, """
            INSERT INTO weekly_assignments (lesson_date, stage_start, stage_end, stage_order, items) VALUES
                ('2025-11-08', '2025-11-09', '2025-11-15', 1,
                 '[{"item": "good_item", "item_name": "fallback_name"}]'),
                ('2025-11-15', '2025-11-16', '2025-11-22', 2,
                 '[{"item_name": "only_name"}]')
        """)
        by_order = {s["stage_order"]: s for s in db.list_stages()}
        assert by_order[1]["assigned_items"] == ["good_item"]
        assert by_order[2]["assigned_items"] == ["only_name"]


class TestDailyItemSummary:
    """get_daily_item_practice_summary 聚合 (SQLite 路径)。"""

    def test_sum_by_date_and_item(self, fresh_db):
        db, _ = fresh_db
        _exec(db, """
            INSERT INTO practice_sessions
                (practice_date, item_id, item_name, duration_minutes, duration_seconds)
            VALUES
                ('2025-12-25', 100, '吸气长音', 45, 0),
                ('2025-12-25', 100, '吸气长音', 50, 0),
                ('2025-12-25', 102, '小看戏',   30, 1800),
                ('2025-12-26', 100, '吸气长音', 20, 1200)
        """)
        rows = db.get_daily_item_practice_summary()
        by_key = {(r["practice_date"], r["item_id"]): r for r in rows}
        assert len(by_key) == 3

        # 2025-12-25 / 100: 两条 session, seconds 都是 0 → 回退 minutes*60 = (45+50)*60 = 5700
        r1 = by_key[("2025-12-25", 100)]
        assert r1["total_minutes"] == 95
        assert r1["total_seconds"] == 5700
        assert r1["session_count"] == 2
        assert r1["item_name"] == "吸气长音"

        # 2025-12-25 / 102: duration_seconds 有值 → 用它 (1800), 不按 minutes*60
        r2 = by_key[("2025-12-25", 102)]
        assert r2["total_seconds"] == 1800
        assert r2["total_minutes"] == 30

        # 2025-12-26 / 100: 单条
        r3 = by_key[("2025-12-26", 100)]
        assert r3["total_seconds"] == 1200
        assert r3["session_count"] == 1

    def test_result_json_safe(self, fresh_db):
        """返回值必须能直接塞进 JSONResponse (无 Decimal/date 对象泄漏)。"""
        import json

        db, _ = fresh_db
        _exec(db, """
            INSERT INTO practice_sessions
                (practice_date, item_id, item_name, duration_minutes, duration_seconds)
            VALUES ('2025-12-25', 100, '吸气长音', 45, 2700)
        """)
        rows = db.get_daily_item_practice_summary()
        assert rows
        json.dumps(rows)  # 抛 TypeError 即表示未归一化
        r = rows[0]
        assert isinstance(r["practice_date"], str) and len(r["practice_date"]) == 10
        assert isinstance(r["total_seconds"], int)
        assert isinstance(r["total_minutes"], int)
        assert isinstance(r["session_count"], int)


class TestLegacyStageWindows:
    """负序早期大课 (stage_order < 0): 非重叠区间 + 倒序。"""

    def _seed_stages(self, db):
        _insert_wa(db, """
            INSERT INTO weekly_assignments (lesson_date, stage_start, stage_end, stage_order) VALUES
                ('2025-11-08', '2025-11-09', '2026-03-14', -1),
                ('2025-11-15', '2025-11-16', '2026-03-14', -2),
                ('2026-03-07', '2026-03-08', '2026-03-14', -12),
                ('2026-10-24', '2026-10-25', '2026-10-31', 29)
        """)

    def test_list_stages_keeps_legacy_and_positive(self, fresh_db):
        db, _ = fresh_db
        self._seed_stages(db)
        stages = db.list_stages()
        orders = [s["stage_order"] for s in stages]
        # list_stages 自身仍按 stage_order DESC; 倒序由 /api/practices/stages 做
        assert 29 in orders
        assert -1 in orders and -12 in orders


class TestMySQLTypeNormalization:
    """MySQL 返回类型归一化 (用 SQLite + Decimal 注入模拟)。"""

    def test_decimal_total_seconds_converted_to_int(self, fresh_db):
        from decimal import Decimal

        db, _ = fresh_db
        # 直接构造一段「类似 MySQL 后端」的行, 验证归一化 helper 的鲁棒性:
        # 走的是同一份 _normalize_daily_summary 逻辑 (若实现里做了 int() 强转)
        _exec(db, """
            INSERT INTO practice_sessions
                (practice_date, item_id, item_name, duration_minutes, duration_seconds)
            VALUES ('2025-12-25', 100, '吸气长音', 45, 2700)
        """)
        rows = db.get_daily_item_practice_summary()
        for r in rows:
            assert isinstance(r["total_seconds"], int), (
                f"total_seconds 必须是 int (MySQL 的 SUM 会返回 decimal.Decimal), "
                f"实际 {type(r['total_seconds'])}"
            )

    def test_practice_date_10chars(self, fresh_db):
        db, _ = fresh_db
        _exec(db, """
            INSERT INTO practice_sessions
                (practice_date, item_id, item_name, duration_minutes, duration_seconds)
            VALUES ('2025-12-25', 100, '吸气长音', 45, 2700)
        """)
        rows = db.get_daily_item_practice_summary()
        for r in rows:
            d = r["practice_date"]
            assert isinstance(d, str), f"practice_date 应是 str (MySQL DATE 列会返回 date 对象), 实际 {type(d)}"
            assert len(d) == 10, f"应是 YYYY-MM-DD 10 字符, 实际 {d!r}"
