"""Stage export PDF (Phase 2 / stage-export) 集成测试。

覆盖：三视图 PDF 头/非空、days 过滤、浮点/负序 stage_order、include_assign、
download=1、无 missing glyph 头（正常路径）、并发 4 路不串数据负控。
"""
import asyncio
import hashlib
import os
import sqlite3
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent

TMP_DIR = Path(tempfile.mkdtemp(prefix="dizical-stage-export-test-"))
TMP_DB = TMP_DIR / "dizi.db"
TMP_DB.touch()


def _setup_test_db():
    conn = sqlite3.connect(str(TMP_DB))
    conn.executescript(
        """
        CREATE TABLE assignments (
            id INTEGER PRIMARY KEY,
            lesson_date TEXT,
            stage_order INTEGER,
            stage_start TEXT,
            stage_end TEXT,
            notes TEXT,
            items_json TEXT
        );
        CREATE TABLE practice_items (
            item_id INTEGER PRIMARY KEY,
            item_name TEXT
        );
        CREATE TABLE practice_sessions (
            id INTEGER PRIMARY KEY,
            practice_date TEXT,
            item_id INTEGER,
            item_name TEXT,
            duration_minutes INTEGER,
            duration_seconds INTEGER,
            tempo_note TEXT,
            tempo_bpm INTEGER,
            content TEXT,
            content_source TEXT,
            is_extra INTEGER,
            started_at TEXT,
            created_at TEXT,
            reps INTEGER
        );
        CREATE TABLE weekly_assignments (
            id INTEGER PRIMARY KEY,
            week TEXT,
            stage_order INTEGER
        );
        """
    )
    # Stage 1（正序）
    conn.execute(
        "INSERT INTO assignments (lesson_date, stage_order, stage_start, stage_end, notes, items_json) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        ("2026-08-02", 1, "2026-07-20", "2026-08-02", "备注1", '[{"item_id":1,"item":"长音","metronome":"♩=60","requirements":"稳住气"}]'),
    )
    # Stage -1（负序早期大课）
    conn.execute(
        "INSERT INTO assignments (lesson_date, stage_order, stage_start, stage_end, notes, items_json) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        ("2025-11-08", -1, "2025-11-09", "2025-11-15", "", '[{"item_id":2,"item":"持笛"}]'),
    )
    # Stage 2.5（浮点）
    conn.execute(
        "INSERT INTO assignments (lesson_date, stage_order, stage_start, stage_end, notes, items_json) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        ("2026-09-01", 2.5, "2026-09-02", "2026-09-08", "", "[]"),
    )
    conn.execute("INSERT INTO practice_items (item_id, item_name) VALUES (1, '长音')")
    conn.execute("INSERT INTO practice_items (item_id, item_name) VALUES (2, '持笛')")
    # Stage 1 sessions (2 days)
    conn.execute(
        "INSERT INTO practice_sessions (practice_date, item_id, item_name, duration_minutes, duration_seconds, tempo_note, tempo_bpm, content, content_source, is_extra, started_at, reps) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        ("2026-07-25", 1, "长音", 20, 1200, "♩", 60, "吐音练习 2̇ 3̇", "manual", 0, "2026-07-25 10:00:00", 3),
    )
    conn.execute(
        "INSERT INTO practice_sessions (practice_date, item_id, item_name, duration_minutes, duration_seconds, tempo_note, tempo_bpm, content, content_source, is_extra, started_at, reps) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        ("2026-07-27", 1, "长音", 30, 1800, "♩", 80, "低八度练习 ♩♪", "manual", 0, "2026-07-27 10:00:00", None),
    )
    # Stage -1 session
    conn.execute(
        "INSERT INTO practice_sessions (practice_date, item_id, item_name, duration_minutes, duration_seconds, tempo_note, tempo_bpm, content, content_source, is_extra, started_at, reps) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        ("2025-11-10", 2, "持笛", 15, 900, "♪", 72, "姿势", "manual", 0, "2025-11-10 10:00:00", None),
    )
    conn.commit()
    conn.close()


_setup_test_db()


def _patched_get_conn_with_row():
    conn = sqlite3.connect(str(TMP_DB))
    conn.row_factory = sqlite3.Row
    return conn


class _FakeDB:
    def get_stage_by_order(self, stage_order):
        conn = sqlite3.connect(str(TMP_DB))
        conn.row_factory = sqlite3.Row
        row = conn.execute(
            "SELECT lesson_date, stage_order, stage_start, stage_end, notes, items_json "
            "FROM assignments WHERE stage_order=? ORDER BY id DESC LIMIT 1",
            (stage_order,),
        ).fetchone()
        conn.close()
        if not row:
            return None
        import json as _json
        return {
            "lesson_date": row["lesson_date"],
            "stage_order": row["stage_order"],
            "stage_start": row["stage_start"],
            "stage_end": row["stage_end"],
            "notes": row["notes"],
            "items": _json.loads(row["items_json"] or "[]"),
        }

    def get_stage_containing_date(self, day):
        conn = sqlite3.connect(str(TMP_DB))
        conn.row_factory = sqlite3.Row
        row = conn.execute(
            "SELECT lesson_date, stage_order, stage_start, stage_end, notes, items_json "
            "FROM assignments WHERE stage_start<=? AND (stage_end IS NULL OR stage_end>=?) "
            "ORDER BY id DESC LIMIT 1",
            (day.isoformat(), day.isoformat()),
        ).fetchone()
        conn.close()
        if not row:
            return None
        import json as _json
        return {
            "lesson_date": row["lesson_date"],
            "stage_order": row["stage_order"],
            "stage_start": row["stage_start"],
            "stage_end": row["stage_end"],
            "notes": row["notes"],
            "items": _json.loads(row["items_json"] or "[]"),
        }

    def get_practice_sessions_in_range(self, start_d, end_d, item_id=None):
        conn = sqlite3.connect(str(TMP_DB))
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT * FROM practice_sessions WHERE practice_date>=? AND practice_date<=? ORDER BY practice_date, started_at, id",
            (start_d.isoformat(), end_d.isoformat()),
        ).fetchall()
        conn.close()
        return [dict(r) for r in rows]


@pytest.fixture
def fake_db(monkeypatch):
    from src import database as _db_mod
    from src.kid_app import app as _kid_app

    fake = _FakeDB()
    monkeypatch.setattr(_db_mod.db, "get_stage_by_order", fake.get_stage_by_order)
    monkeypatch.setattr(_db_mod.db, "get_stage_containing_date", fake.get_stage_containing_date)
    monkeypatch.setattr(_db_mod.db, "get_practice_sessions_in_range", fake.get_practice_sessions_in_range)
    monkeypatch.setattr(_kid_app.db, "get_stage_by_order", fake.get_stage_by_order)
    monkeypatch.setattr(_kid_app.db, "get_stage_containing_date", fake.get_stage_containing_date)
    monkeypatch.setattr(_kid_app.db, "get_practice_sessions_in_range", fake.get_practice_sessions_in_range)
    monkeypatch.setattr(_db_mod.db, "_get_connection", _patched_get_conn_with_row)
    monkeypatch.setattr(_kid_app.db, "_get_connection", _patched_get_conn_with_row)
    return fake


def _client():
    from fastapi.testclient import TestClient
    from src.kid_app import app as _kid_app
    return TestClient(_kid_app.app)


def _assert_pdf(resp, expect_disposition_substr: str):
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("application/pdf")
    cd = resp.headers.get("content-disposition", "")
    assert expect_disposition_substr in cd
    assert resp.content[:5] == b"%PDF-"
    assert len(resp.content) > 1000
    # 正常 smoke 数据不应缺字
    assert resp.headers.get("x-pdf-missing-glyphs") in (None, "0")


def test_export_subject_pdf(fake_db):
    c = _client()
    r = c.get("/api/practices/stage-export?stage_order=1&view=subject")
    _assert_pdf(r, "inline;")
    assert "Subject" in r.headers["content-disposition"]
    assert "Dizical-Practice-Detail-" in r.headers["content-disposition"]


def test_export_table_pdf(fake_db):
    c = _client()
    r = c.get("/api/practices/stage-export?stage_order=1&view=table")
    _assert_pdf(r, "inline;")
    assert "Table" in r.headers["content-disposition"]


def test_export_group_pdf(fake_db):
    c = _client()
    r = c.get("/api/practices/stage-export?stage_order=1&view=group")
    _assert_pdf(r, "inline;")
    assert "Grouped" in r.headers["content-disposition"]


def test_export_download_attachment(fake_db):
    c = _client()
    r = c.get("/api/practices/stage-export?stage_order=1&download=1")
    _assert_pdf(r, "attachment;")


def test_export_days_filter_changes_content(fake_db):
    c = _client()
    r_all = c.get("/api/practices/stage-export?stage_order=1&view=subject")
    r_one = c.get("/api/practices/stage-export?stage_order=1&view=subject&days=2026-07-25")
    _assert_pdf(r_all, "inline;")
    _assert_pdf(r_one, "inline;")
    # 不同过滤应产出不同 PDF（字节不同）
    assert r_all.content != r_one.content
    assert "-1days" in r_one.headers["content-disposition"]


def test_export_include_assign(fake_db):
    c = _client()
    r0 = c.get("/api/practices/stage-export?stage_order=1&view=subject&include_assign=0")
    r1 = c.get("/api/practices/stage-export?stage_order=1&view=subject&include_assign=1")
    _assert_pdf(r0, "inline;")
    _assert_pdf(r1, "inline;")
    # 包含老师要求的 PDF 通常更大/不同
    assert r0.content != r1.content


def test_export_negative_stage_order(fake_db):
    c = _client()
    r = c.get("/api/practices/stage-export?stage_order=-1&view=subject")
    _assert_pdf(r, "inline;")


def test_export_float_stage_order(fake_db):
    # 2.5 在 fixture 中没有 sessions，但 stage 存在且 payload 可构建
    c = _client()
    r = c.get("/api/practices/stage-export?stage_order=2.5&view=subject")
    _assert_pdf(r, "inline;")


def test_export_not_found(fake_db):
    c = _client()
    r = c.get("/api/practices/stage-export?stage_order=999")
    assert r.status_code == 404
    assert r.json()["ok"] is False


def test_export_concurrent_no_data_mix(fake_db):
    """并发 4 路：stage 1 与 stage -1 各 2 次，校验字节按 stage 一致（不串数据）。

    实现说明: 在**同一个事件循环内**并发调用 render_stage_pdf。
    不能用 ThreadPoolExecutor + 多 TestClient —— TestClient 是同步的, 每个线程
    各起一个 portal 事件循环, 会互相争抢而死锁 (实测挂死), 且那样测的是
    TestClient 自身而非我们的限流/传参逻辑。
    """
    import asyncio

    from src.kid_app import export_stage_pdf as _exp
    from src.kid_app import app as _kid_app

    def payload_for(order):
        stage = _kid_app.db.get_stage_by_order(order)
        assert stage, f"fixture 应有 stage {order}"
        return _kid_app._build_stage_detail_payload(stage)

    async def run():
        # 固定 PDF 创建时间: 否则 /CreationDate 随秒变化, 同一份数据两次编译
        # 字节不同 → 跨秒边界会 Flaky 失败。
        FIXED_TS = 1735689600  # 2025-01-01T00:00:00Z

        # 串行基线
        base = {}
        for order in (1, -1):
            pdf, _ = await _exp.render_stage_pdf(
                payload_for(order), view="subject", timestamp=FIXED_TS
            )
            base[order] = hashlib.sha256(pdf).hexdigest()
        assert base[1] != base[-1], "两个 stage 的 PDF 应不同"

        # 同一事件循环内并发 4 路 (Semaphore(2) 限流应排队而非报错)
        orders = [1, -1, 1, -1]
        results = await asyncio.gather(
            *[
                _exp.render_stage_pdf(payload_for(o), view="subject", timestamp=FIXED_TS)
                for o in orders
            ]
        )
        for order, (pdf, missing) in zip(orders, results):
            assert missing == [], f"并发下不应有缺字: {missing}"
            assert hashlib.sha256(pdf).hexdigest() == base[order], (
                f"并发下 stage {order} 的 PDF 字节串了 (限流/传参被交叉污染)"
            )

    asyncio.run(run())


def test_export_table_is_a3_landscape(fake_db):
    """stage_table 必须是 A3 横排 (1190.55 x 841.89 pt)。

    回归保护: setup-page 曾写成普通函数, `set page(...)` 在函数块返回后销毁,
    导致 A3 横排静默退回 A4 竖排 (595 x 842) —— 肉眼只看内容不易发现,
    必须断言 MediaBox。

    不依赖 pypdfium2 (PNG 链路已退役, 不能为测试引入生产依赖):
    直接从 PDF 字节里正则取 /MediaBox。
    """
    import re

    from src.kid_app import app as _kid_app
    from src.kid_app.export_stage_pdf import build_export_context, compile_stage_pdf_sync

    stage = _kid_app.db.get_stage_by_order(1)
    payload = _kid_app._build_stage_detail_payload(stage)
    ctx = build_export_context(payload, view="table", include_assign=False)
    pdf = compile_stage_pdf_sync(ctx, view="table")

    m = re.search(rb"/MediaBox\s*\[\s*([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s*\]", pdf)
    assert m, "PDF 里找不到 /MediaBox"
    x0, y0, x1, y1 = (float(g) for g in m.groups())
    w, h = x1 - x0, y1 - y0
    assert w > 1100, f"table 视图应为 A3 横排 (宽 ~1190pt), 实测宽 {w:.1f}pt"
    assert w > h, f"table 视图应横向, 实测 {w:.1f} x {h:.1f}"


def test_export_route_not_shadowed_by_date_path(fake_db):
    """回归保护: /api/practices/stage-export 不能被 /api/practices/{date_str} 抢走。

    事故记录 (2026-12-31): 长期运行的服务没重启 → 请求落到 {date_str} 路由 →
    `dt.date.fromisoformat('stage-export')` 抛错 → 返回 {"error":"无效日期格式"}。
    根因是 FastAPI 按注册顺序匹配, 所以 stage-export 必须注册在 {date_str} 之前。
    这个断言直接对比两个路由在 app.routes 里的下标顺序, 不依赖运行中的服务版本。
    """
    from src.kid_app import app as _kid_app

    paths = [getattr(r, "path", "") for r in _kid_app.app.routes]
    assert "/api/practices/stage-export" in paths, "stage-export 路由未注册"
    assert "/api/practices/{date_str}" in paths, "{date_str} 路由未注册"
    i_export = paths.index("/api/practices/stage-export")
    i_date = paths.index("/api/practices/{date_str}")
    assert i_export < i_date, (
        f"stage-export 注册在 {{date_str}} 之后 (下标 {i_export} >= {i_date}) → "
        "请求会被日期路由抢走并返回「无效日期格式」"
    )
    # 同样检查 stage-detail (历史遗留的同类路由)
    i_detail = paths.index("/api/practices/stage-detail")
    assert i_detail < i_date, "stage-detail 注册在 {date_str} 之后"
