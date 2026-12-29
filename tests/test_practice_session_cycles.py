"""练习周期与科目练习环节（session）同步及历史保留测试。

覆盖范围：
1. 录入老师要求（POST /config/api/assignments）后，item.sessions 自动同步到
   config/practice 对应 item（GET /config/api/practice/items 与 content_options）。
2. 开启新周期（手动 POST /config/api/practice/cycles 或录入新一期老师要求）默认复制上一周期
   的 session 组合。
3. 历史周期 session 组合可按 cycle_id / item session-history 完整查看且不被新周期覆盖；
   修改历史周期不污染当前周期。
4. PUT 覆盖历史老师要求、编辑/清空 content-options、删除老师要求清理/保留周期、删除科目
   清理历史快照均行为正确。
5. 迁移脚本 migrate_add_practice_session_cycles.py 幂等回填旧库数据。
6. config-practice.html / config-practice-log.html 模板契约。
"""
import json
import os
import sqlite3
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from src import migrate_add_practice_session_cycles as mig

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture()
def client():
    """临时 SQLite + 替换路由/模块绑定的 db 单例，完全不碰生产库。"""
    from src import models
    from src.database import Database
    import src.database as db_module
    import src.kid_app.app as app_module
    import src.kid_app.routes.config as config_module
    import src.practice as practice_module_db

    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setenv("DATABASE_URL", "")
    new_db = Database(db_path=path)

    monkeypatch.setattr(models.settings, "db_path", path)
    monkeypatch.setattr(db_module, "db", new_db)
    monkeypatch.setattr(app_module, "db", new_db)
    monkeypatch.setattr(config_module, "db", new_db)
    monkeypatch.setattr(practice_module_db, "db", new_db)

    with TestClient(app_module.app) as test_client:
        yield test_client, new_db

    monkeypatch.undo()
    try:
        os.unlink(path)
    except OSError:
        pass


def _add_item(db, name: str) -> int:
    return db.add_practice_item(name)


def _get_item(client: TestClient, item_id: int, cycle_id=None) -> dict:
    params = {"include_archived": "true"}
    if cycle_id is not None:
        params["cycle_id"] = str(cycle_id)
    res = client.get("/config/api/practice/items", params=params)
    assert res.status_code == 200, res.text
    return next(i for i in res.json()["items"] if i["item_id"] == item_id)


def test_assignment_syncs_sessions_to_config_practice_item(client, auth_as):
    """录入老师要求时设置的 sessions 自动落到 config/practice 对应 item。"""
    c, db = client
    auth_as("dad")
    item_id = _add_item(db, "春耕曲")

    sessions = [
        {"name": "主题", "bpm": 60, "note": "♩", "requirement": "气息平稳"},
        {"name": "第三段", "bpm": 96, "note": "♪", "requirement": "吐音清晰"},
    ]
    res = c.post("/config/api/assignments", json={
        "lesson_date": "2026-11-21",
        "items": [{"item": "春耕曲", "item_id": item_id, "requirement": "", "sessions": sessions}],
        "notes": "本周重点",
    })
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["ok"] is True
    assert item_id in body["synced_items"]
    assert body["cycle_id"] is not None

    item = _get_item(c, item_id)
    assert item["sessions"] == sessions
    assert json.loads(item["content_options"]) == sessions

    cycles = c.get("/config/api/practice/cycles").json()["cycles"]
    assert len(cycles) == 1
    assert cycles[0]["id"] == body["cycle_id"]
    assert cycles[0]["lesson_date"] == "2026-11-21"
    assert cycles[0]["is_current"] is True


def test_new_manual_cycle_copies_previous_sessions_and_preserves_history(client, auth_as):
    """手动开启新周期默认复制上一周期全部 item 的 session 组合，修改新周期不影响历史。"""
    c, db = client
    auth_as("dad")
    item_a = _add_item(db, "长音A")
    item_b = _add_item(db, "吐音B")

    sessions_a_v1 = [{"name": "低音长音", "bpm": 60, "note": "♩", "requirement": "稳"}]
    sessions_b_v1 = [{"name": "单吐", "bpm": 84, "note": "♪", "requirement": "清脆"}]

    assert c.put(f"/config/api/practice/items/{item_a}/content-options", json={"sessions": sessions_a_v1}).status_code == 200
    assert c.put(f"/config/api/practice/items/{item_b}/content-options", json={"sessions": sessions_b_v1}).status_code == 200

    cycles_before = c.get("/config/api/practice/cycles").json()["cycles"]
    assert len(cycles_before) == 1
    cycle1_id = cycles_before[0]["id"]

    # 开启新周期
    create_res = c.post("/config/api/practice/cycles", json={"name": "第 2 周期"})
    assert create_res.status_code == 200, create_res.text
    created = create_res.json()
    assert created["ok"] is True
    assert created["copied_items"] == 2
    cycle2_id = created["cycle"]["id"]
    assert cycle2_id != cycle1_id

    # 新周期默认完整复制了上一周期
    assert _get_item(c, item_a, cycle_id=cycle2_id)["sessions"] == sessions_a_v1
    assert _get_item(c, item_b, cycle_id=cycle2_id)["sessions"] == sessions_b_v1

    # 在新周期只修改 item_a
    sessions_a_v2 = [
        {"name": "低音长音", "bpm": 66, "note": "♩", "requirement": "更饱满"},
        {"name": "八度过渡", "bpm": 72, "note": "♪", "requirement": "不断气"},
    ]
    upd = c.put(
        f"/config/api/practice/items/{item_a}/content-options",
        json={"sessions": sessions_a_v2, "cycle_id": cycle2_id},
    )
    assert upd.status_code == 200, upd.text
    assert upd.json()["is_current_cycle"] is True

    # 当前周期和 practice_items.content_options 已更新
    assert _get_item(c, item_a)["sessions"] == sessions_a_v2
    assert _get_item(c, item_b)["sessions"] == sessions_b_v1

    # 历史周期未被覆盖
    assert _get_item(c, item_a, cycle_id=cycle1_id)["sessions"] == sessions_a_v1
    assert _get_item(c, item_b, cycle_id=cycle1_id)["sessions"] == sessions_b_v1

    # 单科目历史接口返回完整时间线（最新在前）
    hist_res = c.get(f"/config/api/practice/items/{item_a}/session-history")
    assert hist_res.status_code == 200, hist_res.text
    history = hist_res.json()["history"]
    assert [h["cycle_id"] for h in history] == [cycle2_id, cycle1_id]
    assert history[0]["is_current"] is True
    assert history[0]["sessions"] == sessions_a_v2
    assert history[1]["is_current"] is False
    assert history[1]["sessions"] == sessions_a_v1


def test_new_assignment_cycle_copies_previous_and_editing_history_does_not_overwrite_current(client, auth_as):
    """录入新一期老师要求自动建新周期并继承上一周期未改动的科目；修改历史周期不污染当前周期。"""
    c, db = client
    auth_as("dad")
    item_a = _add_item(db, "曲目甲")
    item_b = _add_item(db, "曲目乙")

    sessions_a_w1 = [{"name": "慢练", "bpm": 58, "note": "♩", "requirement": "看谱"}]
    sessions_b_w1 = [{"name": "分段吐音", "bpm": 80, "note": "♪", "requirement": "均匀"}]

    r1 = c.post("/config/api/assignments", json={
        "lesson_date": "2026-11-14",
        "items": [
            {"item": "曲目甲", "item_id": item_a, "sessions": sessions_a_w1},
            {"item": "曲目乙", "item_id": item_b, "sessions": sessions_b_w1},
        ],
    })
    assert r1.status_code == 200, r1.text
    cycle1_id = r1.json()["cycle_id"]

    # 第二次上课只重新布置了曲目甲，曲目乙未出现在本次要求中 → 应从上一周期继承
    sessions_a_w2 = [{"name": "提速连吹", "bpm": 76, "note": "♩", "requirement": "背谱"}]
    r2 = c.post("/config/api/assignments", json={
        "lesson_date": "2026-11-21",
        "items": [
            {"item": "曲目甲", "item_id": item_a, "sessions": sessions_a_w2},
        ],
    })
    assert r2.status_code == 200, r2.text
    cycle2_id = r2.json()["cycle_id"]
    assert cycle2_id != cycle1_id

    # 当前周期：甲已更新，乙继承自第 1 期
    assert _get_item(c, item_a)["sessions"] == sessions_a_w2
    assert _get_item(c, item_b)["sessions"] == sessions_b_w1
    assert _get_item(c, item_b, cycle_id=cycle2_id)["session_source"] == "copied"

    # 第 1 期仍保留原状
    assert _get_item(c, item_a, cycle_id=cycle1_id)["sessions"] == sessions_a_w1
    assert _get_item(c, item_b, cycle_id=cycle1_id)["sessions"] == sessions_b_w1

    # 在 config/practice 修改历史第 1 期的曲目甲 → 不得覆盖当前周期
    sessions_a_w1_fix = [{"name": "慢练修订", "bpm": 60, "note": "♩", "requirement": "补记"}]
    fix_res = c.put(
        f"/config/api/practice/items/{item_a}/content-options",
        json={"sessions": sessions_a_w1_fix, "cycle_id": cycle1_id},
    )
    assert fix_res.status_code == 200, fix_res.text
    assert fix_res.json()["is_current_cycle"] is False
    assert _get_item(c, item_a, cycle_id=cycle1_id)["sessions"] == sessions_a_w1_fix
    assert _get_item(c, item_a)["sessions"] == sessions_a_w2

    # PUT 覆盖历史老师要求 → 同样不覆盖当前周期
    sessions_a_w1_put = [{"name": "慢练再修", "bpm": 62, "note": "♩", "requirement": "覆盖"}]
    put_old = c.put("/config/api/assignments/2026-11-14", json={
        "items": [{"item": "曲目甲", "item_id": item_a, "sessions": sessions_a_w1_put}],
    })
    assert put_old.status_code == 200, put_old.text
    assert _get_item(c, item_a, cycle_id=cycle1_id)["sessions"] == sessions_a_w1_put
    assert _get_item(c, item_a)["sessions"] == sessions_a_w2


def test_edit_clear_and_delete_regressions(client, auth_as):
    """清空 session、删除无人工编辑的自动周期、删除含人工编辑的周期、删除科目清理历史。"""
    c, db = client
    auth_as("dad")
    item_id = _add_item(db, "回归科目")
    sessions = [{"name": "基本功", "bpm": 70, "note": "♩", "requirement": "稳"}]

    r1 = c.post("/config/api/assignments", json={
        "lesson_date": "2026-11-07",
        "items": [{"item": "回归科目", "item_id": item_id, "sessions": sessions}],
    })
    assert r1.status_code == 200
    assert _get_item(c, item_id)["sessions"] == sessions

    # 清空当前周期 session
    clr = c.put(f"/config/api/practice/items/{item_id}/content-options", json={"content_options": ""})
    assert clr.status_code == 200
    assert _get_item(c, item_id)["sessions"] == []

    # 删除 2026-11-07 作业：因为有人工编辑记录，周期应保留
    del_res = c.delete("/config/api/assignments/2026-11-07")
    assert del_res.status_code == 200
    cycles = c.get("/config/api/practice/cycles").json()["cycles"]
    assert any(cy["lesson_date"] == "2026-11-07" for cy in cycles)

    # 再建一个纯自动周期，删除作业时应一并清理
    r2 = c.post("/config/api/assignments", json={
        "lesson_date": "2026-11-14",
        "items": [{"item": "回归科目", "item_id": item_id, "sessions": sessions}],
    })
    assert r2.status_code == 200
    assert c.delete("/config/api/assignments/2026-11-14").status_code == 200
    cycles_after = c.get("/config/api/practice/cycles").json()["cycles"]
    assert not any(cy["lesson_date"] == "2026-11-14" for cy in cycles_after)

    # 删除科目后其历史快照被清理
    assert c.delete(f"/config/api/practice/items/{item_id}").status_code == 200
    assert db.get_item_session_history(item_id) == []


def test_migration_script_idempotent_backfill():
    """迁移脚本在只有旧表数据的 SQLite 库上幂等执行两次，正确回填周期与快照。"""
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    try:
        conn = sqlite3.connect(path)
        conn.executescript("""
            CREATE TABLE practice_items (
                item_id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                content_options TEXT DEFAULT ''
            );
            CREATE TABLE weekly_assignments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                lesson_date DATE NOT NULL UNIQUE,
                stage_start DATE,
                stage_end DATE,
                stage_order INTEGER,
                items TEXT NOT NULL DEFAULT '[]'
            );
        """)
        conn.execute(
            "INSERT INTO practice_items (item_id, name, content_options) VALUES (1, '老科目', ?)",
            (json.dumps([{"name": "现行环节", "bpm": 88, "note": "♪", "requirement": "现行"}], ensure_ascii=False),),
        )
        conn.execute(
            "INSERT INTO weekly_assignments (lesson_date, stage_start, stage_end, stage_order, items) VALUES (?, ?, ?, ?, ?)",
            (
                "2026-11-01", "2026-11-02", "2026-11-08", 1,
                json.dumps([{
                    "item": "老科目", "item_id": 1, "metronome": "♩=72", "requirements": "旧",
                    "sessions": [{"name": "历史环节", "bpm": 72, "note": "♩", "requirement": "旧"}],
                }], ensure_ascii=False),
            ),
        )
        conn.execute(
            "INSERT INTO weekly_assignments (lesson_date, stage_start, stage_end, stage_order, items) VALUES (?, ?, ?, ?, ?)",
            ("2026-11-08", "2026-11-09", "2026-11-15", 2, json.dumps([], ensure_ascii=False)),
        )
        conn.commit()
        conn.close()

        stats1 = mig.migrate_sqlite(path)
        assert stats1["cycles_created"] == 2
        assert stats1["assignment_snapshots_created"] == 1
        assert stats1["item_snapshots_created"] == 1

        # 第二次运行完全幂等
        stats2 = mig.migrate_sqlite(path)
        assert stats2 == {
            "cycles_created": 0,
            "assignment_snapshots_created": 0,
            "item_snapshots_created": 0,
        }

        conn = sqlite3.connect(path)
        conn.row_factory = sqlite3.Row
        cycles = [dict(r) for r in conn.execute("SELECT * FROM practice_cycles ORDER BY stage_order ASC")]
        assert len(cycles) == 2
        snaps = [dict(r) for r in conn.execute("SELECT * FROM practice_item_cycle_sessions ORDER BY cycle_id ASC")]
        conn.close()
        assert len(snaps) == 2
        assert json.loads(snaps[0]["sessions_json"])[0]["name"] == "历史环节"
        assert json.loads(snaps[1]["sessions_json"])[0]["name"] == "现行环节"
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def test_templates_wire_cycle_ui_and_refresh():
    """静态契约：config-practice.html 含周期切换/新建/历史入口；config-practice-log.html 保存后刷新科目。"""
    cp_html = (ROOT / "src/kid_app/templates/config-practice.html").read_text(encoding="utf-8")
    assert 'id="cycleSelect"' in cp_html
    assert 'id="newCycleBtn"' in cp_html
    assert "/config/api/practice/cycles" in cp_html
    assert "/session-history" in cp_html
    assert "cycle_id" in cp_html
    assert "allowEmpty: true" in cp_html

    log_html = (ROOT / "src/kid_app/templates/config-practice-log.html").read_text(encoding="utf-8")
    assert "synced_items" in log_html
    assert "await loadItems()" in log_html
    assert "is_current === false" in log_html
    assert "editItems[idx].sessions = []" in log_html


def test_assignment_sync_with_none_stage_order_becomes_current_and_syncs(client, auth_as, monkeypatch):
    """已有带期数周期时，新日期老师要求 stage_order=None 自动顺延为最新期并物化到科目配置。"""
    c, db = client
    auth_as("dad")
    item_id = _add_item(db, "春江花月夜")

    v1 = [{"name": "引子", "bpm": 60, "note": "♩", "requirement": "慢起"}]
    v2 = [{"name": "主题提速", "bpm": 76, "note": "♩", "requirement": "连贯"}]
    v3 = [{"name": "全曲连吹", "bpm": 88, "note": "♪", "requirement": "背谱"}]

    r1 = db.sync_assignment_cycle_sessions(
        lesson_date="2026-12-20",
        stage_order=29,
        stage_start="2026-12-20",
        stage_end="2026-12-26",
        item_sessions=[(item_id, v1)],
    )
    assert r1["is_current"] is True
    cycle1_id = r1["cycle_id"]

    # 直接调 sync，stage_order=None 且日期更新
    r2 = db.sync_assignment_cycle_sessions(
        lesson_date="2026-12-27",
        stage_order=None,
        stage_start="2026-12-27",
        stage_end="2027-01-02",
        item_sessions=[(item_id, v2)],
    )
    assert r2["is_current"] is True
    cycle2_id = r2["cycle_id"]
    cycle2 = db.get_practice_cycle_by_id(cycle2_id)
    assert cycle2["stage_order"] == 30
    assert _get_item(c, item_id)["sessions"] == v2
    assert json.loads(_get_item(c, item_id)["content_options"]) == v2
    # 旧周期仍保留 V1
    assert _get_item(c, item_id, cycle_id=cycle1_id)["sessions"] == v1

    # 走 POST /config/api/assignments 不传 stage_order（模拟落库记录 stage_order 为 None）
    orig_get_by_date = db.get_weekly_assignment_by_date

    def _get_with_none_stage_order(ld):
        rec = orig_get_by_date(ld)
        if isinstance(rec, dict):
            rec = {**rec, "stage_order": None}
        return rec

    monkeypatch.setattr(db, "get_weekly_assignment_by_date", _get_with_none_stage_order)
    post_res = c.post("/config/api/assignments", json={
        "lesson_date": "2027-01-03",
        "items": [{"item": "春江花月夜", "item_id": item_id, "sessions": v3}],
    })
    assert post_res.status_code == 200, post_res.text
    post_body = post_res.json()
    assert post_body["ok"] is True
    assert post_body["sync_ok"] is True
    cycle3_id = post_body["cycle_id"]
    cycle3 = db.get_practice_cycle_by_id(cycle3_id)
    assert cycle3["stage_order"] == 31
    assert cycle3["is_current"] is True
    assert _get_item(c, item_id)["sessions"] == v3
    assert json.loads(_get_item(c, item_id)["content_options"]) == v3
    assert _get_item(c, item_id, cycle_id=cycle1_id)["sessions"] == v1
    assert _get_item(c, item_id, cycle_id=cycle2_id)["sessions"] == v2


def test_historical_assignment_with_none_stage_order_does_not_hijack_current(client, auth_as):
    """负控：补录严格早于当前最新日期的历史作业且 stage_order=None 时，不得抢占当前周期。"""
    c, db = client
    auth_as("dad")
    item_id = _add_item(db, "姑苏行")

    v_curr = [{"name": "快板", "bpm": 104, "note": "♪", "requirement": "颗粒感"}]
    v_old = [{"name": "旧慢板", "bpm": 56, "note": "♩", "requirement": "历史补录"}]

    r_curr = db.sync_assignment_cycle_sessions(
        lesson_date="2026-12-20",
        stage_order=29,
        stage_start="2026-12-20",
        stage_end="2026-12-26",
        item_sessions=[(item_id, v_curr)],
    )
    assert r_curr["is_current"] is True

    r_hist = db.sync_assignment_cycle_sessions(
        lesson_date="2026-11-01",
        stage_order=None,
        stage_start="2026-11-01",
        stage_end="2026-11-07",
        item_sessions=[(item_id, v_old)],
    )
    assert r_hist["is_current"] is False
    hist_cycle = db.get_practice_cycle_by_id(r_hist["cycle_id"])
    assert hist_cycle["stage_order"] is None

    current = db.get_current_practice_cycle()
    assert current["lesson_date"] == "2026-12-20"
    assert current["stage_order"] == 29
    assert _get_item(c, item_id)["sessions"] == v_curr
    assert json.loads(_get_item(c, item_id)["content_options"]) == v_curr


def test_update_existing_cycle_with_none_stage_order_preserves_order(client, auth_as):
    """更新已有周期时传 stage_order=None，保留原 stage_order 且正常更新当前物化。"""
    c, db = client
    auth_as("dad")
    item_id = _add_item(db, "扬鞭催马运粮忙")

    v1 = [{"name": "引子", "bpm": 72, "note": "♩", "requirement": "旧要求"}]
    v2 = [{"name": "引子加花", "bpm": 80, "note": "♪", "requirement": "新要求"}]

    r1 = db.sync_assignment_cycle_sessions(
        lesson_date="2026-12-20",
        stage_order=29,
        stage_start="2026-12-20",
        stage_end="2026-12-26",
        item_sessions=[(item_id, v1)],
    )
    assert r1["is_current"] is True

    r2 = db.sync_assignment_cycle_sessions(
        lesson_date="2026-12-20",
        stage_order=None,
        stage_start="2026-12-20",
        stage_end="2026-12-26",
        item_sessions=[(item_id, v2)],
    )
    assert r2["cycle_id"] == r1["cycle_id"]
    assert r2["is_current"] is True
    cycle = db.get_practice_cycle_by_id(r1["cycle_id"])
    assert cycle["stage_order"] == 29
    assert _get_item(c, item_id)["sessions"] == v2
    assert json.loads(_get_item(c, item_id)["content_options"]) == v2


def test_create_cycle_requires_dad_auth(client, auth_as):
    """POST /config/api/practice/cycles 必须校验登录与 dad 角色。"""
    c, _db = client

    # 未登录 -> 401
    r_anon = c.post("/config/api/practice/cycles", json={"name": "未登录周期"})
    assert r_anon.status_code == 401
    assert r_anon.json()["ok"] is False

    # student -> 403
    auth_as("student")
    r_student = c.post("/config/api/practice/cycles", json={"name": "学生周期"})
    assert r_student.status_code == 403
    assert r_student.json()["ok"] is False

    # guest -> 403
    auth_as("guest")
    r_guest = c.post("/config/api/practice/cycles", json={"name": "访客周期"})
    assert r_guest.status_code == 403
    assert r_guest.json()["ok"] is False

    # dad -> 200
    auth_as("dad")
    r_dad = c.post("/config/api/practice/cycles", json={"name": "爸爸开启的新周期"})
    assert r_dad.status_code == 200, r_dad.text
    assert r_dad.json()["ok"] is True


def test_assignment_sync_error_exposed_not_swallowed(client, auth_as, monkeypatch):
    """同步抛错时接口不再静默吞错：响应返回 sync_ok=False 与 sync_error，且作业本身保存成功。"""
    c, db = client
    auth_as("dad")
    item_id = _add_item(db, "小放牛")
    sessions = [{"name": "第一段", "bpm": 84, "note": "♩", "requirement": "轻快"}]

    def _boom(*args, **kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(db, "sync_assignment_cycle_sessions", _boom)

    # POST
    post_res = c.post("/config/api/assignments", json={
        "lesson_date": "2026-12-20",
        "items": [{"item": "小放牛", "item_id": item_id, "sessions": sessions}],
        "notes": "POST测试",
    })
    assert post_res.status_code == 200, post_res.text
    post_body = post_res.json()
    assert post_body["ok"] is True
    assert post_body["sync_ok"] is False
    assert "boom" in (post_body.get("sync_error") or "")
    saved_post = db.get_weekly_assignment_by_date("2026-12-20")
    assert saved_post is not None
    assert saved_post["notes"] == "POST测试"

    # PUT
    put_res = c.put("/config/api/assignments/2026-12-20", json={
        "items": [{"item": "小放牛", "item_id": item_id, "sessions": sessions}],
        "notes": "PUT测试",
    })
    assert put_res.status_code == 200, put_res.text
    put_body = put_res.json()
    assert put_body["ok"] is True
    assert put_body["sync_ok"] is False
    assert "boom" in (put_body.get("sync_error") or "")
    saved_put = db.get_weekly_assignment_by_date("2026-12-20")
    assert saved_put is not None
    assert saved_put["notes"] == "PUT测试"

    # 模板契约：前端有 sync_ok === false 提示分支
    log_html = (ROOT / "src/kid_app/templates/config-practice-log.html").read_text(encoding="utf-8")
    assert "sync_ok === false" in log_html


def test_delete_current_assignment_cycle_rolls_back_content_options(client, auth_as):
    """删除当前自动周期对应的老师要求时，practice_items.content_options 回滚到上一周期。"""
    c, db = client
    auth_as("dad")
    item_id = _add_item(db, "五梆子")

    v1 = [{"name": "慢板V1", "bpm": 64, "note": "♩", "requirement": "第一周"}]
    v2 = [{"name": "快板V2", "bpm": 96, "note": "♪", "requirement": "第二周"}]

    r1 = c.post("/config/api/assignments", json={
        "lesson_date": "2026-12-13",
        "items": [{"item": "五梆子", "item_id": item_id, "sessions": v1}],
    })
    assert r1.status_code == 200, r1.text
    cycle1_id = r1.json()["cycle_id"]

    r2 = c.post("/config/api/assignments", json={
        "lesson_date": "2026-12-20",
        "items": [{"item": "五梆子", "item_id": item_id, "sessions": v2}],
    })
    assert r2.status_code == 200, r2.text
    cycle2_id = r2.json()["cycle_id"]
    assert _get_item(c, item_id)["sessions"] == v2

    del_res = c.delete("/config/api/assignments/2026-12-20")
    assert del_res.status_code == 200, del_res.text

    cycles = c.get("/config/api/practice/cycles").json()["cycles"]
    assert all(cy["id"] != cycle2_id for cy in cycles)
    assert cycles[0]["id"] == cycle1_id
    assert cycles[0]["is_current"] is True

    curr_item = _get_item(c, item_id)
    c1_item = _get_item(c, item_id, cycle_id=cycle1_id)
    assert curr_item["sessions"] == v1
    assert c1_item["sessions"] == v1
    assert curr_item["content_options"] == c1_item["content_options"]
    assert json.loads(curr_item["content_options"]) == v1


def test_manual_cycles_then_new_assignment_becomes_current_and_syncs(client, auth_as):
    """手动开多期导致 stage_order 领先 weekly_assignments 后，新课作业仍成为当前周期并同步；历史补录不抢 current。"""
    c, db = client
    auth_as("dad")
    item_id = _add_item(db, "秦川抒怀")

    s1 = [{"name": "慢板S1", "bpm": 60, "note": "♩", "requirement": "第一期"}]
    s_future = [{"name": "快板S_FUTURE", "bpm": 96, "note": "♪", "requirement": "新课"}]
    s_mid = [{"name": "中板S_MID", "bpm": 82, "note": "♩", "requirement": "早于手动周期start_date"}]
    s_hist = [{"name": "旧课S_HIST", "bpm": 54, "note": "♩", "requirement": "历史补录"}]

    # 场景 A：录 2026-12-20 (stage_order=1, S1) → 手动开 2 期 (stage_order 2, 3) → 录 2027-01-03 (不传 stage_order, S_FUTURE)
    r1 = c.post("/config/api/assignments", json={
        "lesson_date": "2026-12-20",
        "items": [{"item": "秦川抒怀", "item_id": item_id, "sessions": s1}],
    })
    assert r1.status_code == 200, r1.text
    cycle1_id = r1.json()["cycle_id"]
    assert db.get_practice_cycle_by_id(cycle1_id)["stage_order"] == 1

    m2 = c.post("/config/api/practice/cycles", json={"name": "第 2 期", "start_date": "2026-12-22"})
    assert m2.status_code == 200, m2.text
    assert m2.json()["cycle"]["stage_order"] == 2
    m3 = c.post("/config/api/practice/cycles", json={"name": "第 3 期", "start_date": "2026-12-28"})
    assert m3.status_code == 200, m3.text
    assert m3.json()["cycle"]["stage_order"] == 3

    r_future = c.post("/config/api/assignments", json={
        "lesson_date": "2027-01-03",
        "items": [{"item": "秦川抒怀", "item_id": item_id, "sessions": s_future}],
    })
    assert r_future.status_code == 200, r_future.text
    body_future = r_future.json()
    assert body_future["sync_ok"] is True
    assert body_future["is_current"] is True
    cycle4 = db.get_practice_cycle_by_id(body_future["cycle_id"])
    assert cycle4["stage_order"] == 4
    assert _get_item(c, item_id)["sessions"] == s_future
    assert _get_item(c, item_id, cycle_id=cycle1_id)["sessions"] == s1

    # 场景 B：再手动开 1 期 (stage_order=5, start_date 较晚) → 录 lesson_date 晚于已有 lesson_date 但早于手动周期 start_date
    m5 = c.post("/config/api/practice/cycles", json={"name": "第 5 期", "start_date": "2027-02-15"})
    assert m5.status_code == 200, m5.text
    assert m5.json()["cycle"]["stage_order"] == 5

    r_mid = c.post("/config/api/assignments", json={
        "lesson_date": "2027-01-10",
        "items": [{"item": "秦川抒怀", "item_id": item_id, "sessions": s_mid}],
    })
    assert r_mid.status_code == 200, r_mid.text
    body_mid = r_mid.json()
    assert body_mid["sync_ok"] is True
    assert body_mid["is_current"] is True
    cycle6 = db.get_practice_cycle_by_id(body_mid["cycle_id"])
    assert cycle6["stage_order"] == 6
    assert _get_item(c, item_id)["sessions"] == s_mid

    # 场景 C（负控）：补录严格早于已有 lesson_date 的 2026-12-01（不传 stage_order）→ 不抢 current
    r_hist = c.post("/config/api/assignments", json={
        "lesson_date": "2026-12-01",
        "items": [{"item": "秦川抒怀", "item_id": item_id, "sessions": s_hist}],
    })
    assert r_hist.status_code == 200, r_hist.text
    body_hist = r_hist.json()
    assert body_hist["sync_ok"] is True
    assert body_hist["is_current"] is False
    assert _get_item(c, item_id)["sessions"] == s_mid


def test_mysql_ensure_tables_cached_and_no_mid_tx_ddl_and_cursors_closed():
    """MySQL 热路径建表缓存生效、DELETE 后无事务内 DDL、所有 cursor 均显式关闭。"""
    from src import practice_cycles

    raw_conn = sqlite3.connect(":memory:")
    raw_conn.execute(
        "CREATE TABLE practice_items (item_id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, content_options TEXT DEFAULT '')"
    )
    raw_conn.execute("INSERT INTO practice_items (item_id, name, content_options) VALUES (1, '曲目', '')")
    raw_conn.commit()

    executed_sqls = []
    stats = {"opened": 0, "closed": 0}

    class _FakeMySQLCursor:
        def __init__(self, inner):
            self._inner = inner
            self._closed = False
            self._override_rows = None

        @property
        def rowcount(self):
            return self._inner.rowcount

        @property
        def lastrowid(self):
            return self._inner.lastrowid

        @property
        def description(self):
            return self._inner.description

        def execute(self, sql, params=()):
            executed_sqls.append(sql)
            s = sql.strip()
            if "information_schema.COLUMNS" in s:
                self._override_rows = [{"c": 1}]
                return
            self._override_rows = None
            if s.upper().startswith("CREATE TABLE IF NOT EXISTS PRACTICE_CYCLES"):
                self._inner.execute("""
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
                """)
                return
            if s.upper().startswith("CREATE TABLE IF NOT EXISTS PRACTICE_ITEM_CYCLE_SESSIONS"):
                self._inner.execute("""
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
                """)
                return
            translated = sql.replace("%s", "?")
            translated = translated.replace("INSERT IGNORE INTO", "INSERT OR IGNORE INTO")
            if "ON DUPLICATE KEY UPDATE" in translated:
                head = translated.split("ON DUPLICATE KEY UPDATE")[0]
                translated = (
                    head
                    + "ON CONFLICT(cycle_id, item_id) DO UPDATE SET "
                    + "sessions_json = excluded.sessions_json, source = excluded.source, updated_at = excluded.updated_at"
                )
            self._inner.execute(translated, params)

        def fetchall(self):
            if self._override_rows is not None:
                return list(self._override_rows)
            return self._inner.fetchall()

        def close(self):
            if not self._closed:
                self._closed = True
                stats["closed"] += 1
                self._inner.close()

    class _FakeRawPyMySQLConn:
        def __init__(self, inner):
            self._inner = inner
            self.host = "127.0.0.1"
            self.port = 3306
            self.db = b"dizical_test"

        def cursor(self):
            stats["opened"] += 1
            return _FakeMySQLCursor(self._inner.cursor())

    class _FakeSteadyDBConn:
        """模拟 dbutils.SteadyDBConnection：不转发 .host/.port/.db，仅暴露 ._con。"""
        def __init__(self, raw):
            self._con = raw

        def cursor(self):
            return self._con.cursor()

    class _FakePooledDBConn:
        """模拟 dbutils.PooledDedicatedDBConnection：两层 ._con 包装。"""
        def __init__(self, steady):
            self._con = steady

        def cursor(self):
            return self._con.cursor()

    fake_conn = _FakePooledDBConn(_FakeSteadyDBConn(_FakeRawPyMySQLConn(raw_conn)))
    assert getattr(fake_conn, "host", None) is None
    assert getattr(fake_conn, "db", None) is None
    practice_cycles.reset_ensure_cache()
    try:
        # 首次 list_cycles 触发 CREATE TABLE
        assert practice_cycles.list_cycles(fake_conn, is_mysql=True) == []
        assert any("CREATE TABLE" in s.upper() for s in executed_sqls)

        # 后续热路径读调用不再触发 CREATE TABLE
        executed_sqls.clear()
        practice_cycles.list_cycles(fake_conn, is_mysql=True)
        practice_cycles.get_item_history_counts(fake_conn, is_mysql=True)
        practice_cycles.get_cycle_sessions_map(fake_conn, is_mysql=True, cycle_id=1)
        assert not any("CREATE TABLE" in s.upper() for s in executed_sqls)

        # 建两个周期并触发 cleanup_assignment_cycle_on_delete（当前周期回滚路径）
        v1 = [{"name": "慢板", "bpm": 60, "note": "♩", "requirement": "V1"}]
        v2 = [{"name": "快板", "bpm": 90, "note": "♪", "requirement": "V2"}]
        practice_cycles.sync_assignment_cycle_sessions(
            fake_conn, True, "2026-12-13", 1, "2026-12-14", "2026-12-20", [(1, v1)]
        )
        practice_cycles.sync_assignment_cycle_sessions(
            fake_conn, True, "2026-12-20", 2, "2026-12-21", "2026-12-27", [(1, v2)]
        )

        # 即使清空缓存后再删，任意 DELETE 之后也绝不触发 CREATE TABLE
        practice_cycles.reset_ensure_cache()
        executed_sqls.clear()
        practice_cycles.cleanup_assignment_cycle_on_delete(fake_conn, True, "2026-12-20")
        delete_indices = [i for i, s in enumerate(executed_sqls) if "DELETE FROM" in s.upper()]
        assert delete_indices, "expected DELETE statements"
        first_delete = delete_indices[0]
        after_delete = executed_sqls[first_delete:]
        assert not any("CREATE TABLE" in s.upper() for s in after_delete)

        # 验证回滚成功
        row = raw_conn.execute("SELECT content_options FROM practice_items WHERE item_id = 1").fetchone()
        assert json.loads(row[0]) == v1

        # 所有 cursor 全部显式关闭
        assert stats["opened"] > 0
        assert stats["opened"] - stats["closed"] == 0
    finally:
        practice_cycles.reset_ensure_cache()
        raw_conn.close()


def test_put_assignment_explicit_empty_sessions_clears_item_sessions(client, auth_as):
    """PUT 省略 sessions 键保留原环节；PUT 显式传 sessions: [] 清空该周期快照与 content_options。"""
    c, db = client
    auth_as("dad")
    item_id = _add_item(db, "帕米尔的春天")
    s1 = [{"name": "散板", "bpm": 66, "note": "♩", "requirement": "自由"}]

    r_post = c.post("/config/api/assignments", json={
        "lesson_date": "2026-12-20",
        "items": [{"item": "帕米尔的春天", "item_id": item_id, "sessions": s1}],
        "notes": "初版",
    })
    assert r_post.status_code == 200, r_post.text
    cycle_id = r_post.json()["cycle_id"]
    assert _get_item(c, item_id)["sessions"] == s1

    # PUT 省略 sessions 键，只改 notes → 保留 s1
    r_put_omit = c.put("/config/api/assignments/2026-12-20", json={
        "items": [{"item": "帕米尔的春天", "item_id": item_id, "requirement": "只改备注"}],
        "notes": "改备注",
    })
    assert r_put_omit.status_code == 200, r_put_omit.text
    assert _get_item(c, item_id)["sessions"] == s1
    assert _get_item(c, item_id, cycle_id=cycle_id)["sessions"] == s1

    # 重新通过 PUT 写回 s1 后，再显式传 sessions: [] → 清空快照与 content_options
    r_put_restore = c.put("/config/api/assignments/2026-12-20", json={
        "items": [{"item": "帕米尔的春天", "item_id": item_id, "sessions": s1}],
        "notes": "含环节",
    })
    assert r_put_restore.status_code == 200, r_put_restore.text

    r_put_clear = c.put("/config/api/assignments/2026-12-20", json={
        "items": [{"item": "帕米尔的春天", "item_id": item_id, "requirement": "清空环节", "sessions": []}],
        "notes": "清空",
    })
    assert r_put_clear.status_code == 200, r_put_clear.text
    assert _get_item(c, item_id)["sessions"] == []
    assert _get_item(c, item_id)["content_options"] == ""
    assert _get_item(c, item_id, cycle_id=cycle_id)["sessions"] == []


def test_merge_practice_item_migrates_cycle_session_history(client, auth_as):
    """合并小科目时迁移周期历史：目标缺失周期继承来源，目标已有周期保留目标。"""
    c, db = client
    auth_as("dad")
    from_id = _add_item(db, "旧名曲目")
    to_id = _add_item(db, "新名曲目")

    s_from_1 = [{"name": "一期来源", "bpm": 60, "note": "♩", "requirement": "保留迁移"}]
    s_from_2 = [{"name": "二期来源", "bpm": 72, "note": "♩", "requirement": "被目标覆盖"}]
    s_to_2 = [{"name": "二期目标", "bpm": 88, "note": "♪", "requirement": "保留目标"}]

    r1 = db.sync_assignment_cycle_sessions(
        lesson_date="2026-12-13",
        stage_order=1,
        stage_start="2026-12-14",
        stage_end="2026-12-20",
        item_sessions=[(from_id, s_from_1)],
    )
    cycle1_id = r1["cycle_id"]

    r2 = db.sync_assignment_cycle_sessions(
        lesson_date="2026-12-20",
        stage_order=2,
        stage_start="2026-12-21",
        stage_end="2026-12-27",
        item_sessions=[(from_id, s_from_2), (to_id, s_to_2)],
    )
    cycle2_id = r2["cycle_id"]

    db.merge_practice_item(from_id, to_id, "旧名曲目", "新名曲目")

    assert db.get_item_session_history(from_id) == []
    to_history = db.get_item_session_history(to_id)
    assert [h["cycle_id"] for h in to_history] == [cycle2_id, cycle1_id]
    assert to_history[0]["sessions"] == s_to_2
    assert to_history[1]["sessions"] == s_from_1


def test_put_assignment_keeps_escalated_stage_order_for_current_cycle(client, auth_as):
    """PUT 编辑已抬升期数的当前周期（未显式传 stage_order）时保留期数与 current 状态；显式传 stage_order 时按传入值更新。"""
    c, db = client
    auth_as("dad")
    item_id = _add_item(db, "牧民新歌")

    s1 = [{"name": "引子", "bpm": 60, "note": "♩", "requirement": "第一期"}]
    s_new = [{"name": "主题", "bpm": 80, "note": "♩", "requirement": "新课"}]
    s_put_edited = [{"name": "主题修订", "bpm": 88, "note": "♪", "requirement": "PUT编辑后"}]
    s_explicit = [{"name": "显式降期", "bpm": 70, "note": "♩", "requirement": "显式传stage_order"}]

    # 录 2026-12-20 → 手动开 2 期 (stage_order 2, 3) → POST 录 2027-01-03 (不传 stage_order)
    r1 = c.post("/config/api/assignments", json={
        "lesson_date": "2026-12-20",
        "items": [{"item": "牧民新歌", "item_id": item_id, "sessions": s1}],
    })
    assert r1.status_code == 200, r1.text

    assert c.post("/config/api/practice/cycles", json={"name": "第 2 期", "start_date": "2026-12-22"}).status_code == 200
    assert c.post("/config/api/practice/cycles", json={"name": "第 3 期", "start_date": "2026-12-28"}).status_code == 200

    r_post = c.post("/config/api/assignments", json={
        "lesson_date": "2027-01-03",
        "items": [{"item": "牧民新歌", "item_id": item_id, "sessions": s_new}],
    })
    assert r_post.status_code == 200, r_post.text
    post_body = r_post.json()
    assert post_body["is_current"] is True
    cycle4_id = post_body["cycle_id"]
    assert db.get_practice_cycle_by_id(cycle4_id)["stage_order"] == 4

    # PUT 编辑 2027-01-03（不传 stage_order）→ 不被 weekly_assignments.stage_order=2 打回，仍为第 4 期且同步
    r_put = c.put("/config/api/assignments/2027-01-03", json={
        "items": [{"item": "牧民新歌", "item_id": item_id, "sessions": s_put_edited}],
        "notes": "编辑后",
    })
    assert r_put.status_code == 200, r_put.text
    put_body = r_put.json()
    assert put_body["sync_ok"] is True
    assert put_body["is_current"] is True
    cycle_after_put = db.get_practice_cycle_by_id(cycle4_id)
    assert cycle_after_put["stage_order"] == 4
    assert cycle_after_put["name"] == "第 4 期"
    assert _get_item(c, item_id)["sessions"] == s_put_edited

    # 负控：PUT 显式传 stage_order=2 → 尊重显式值，更新期数且不覆盖当前最高期（第 3 期）
    r_put_explicit = c.put("/config/api/assignments/2027-01-03", json={
        "items": [{"item": "牧民新歌", "item_id": item_id, "sessions": s_explicit}],
        "stage_order": 2,
    })
    assert r_put_explicit.status_code == 200, r_put_explicit.text
    exp_body = r_put_explicit.json()
    assert exp_body["sync_ok"] is True
    assert exp_body["is_current"] is False
    cycle_after_exp = db.get_practice_cycle_by_id(cycle4_id)
    assert cycle_after_exp["stage_order"] == 2
    assert cycle_after_exp["name"] == "第 2 期"
