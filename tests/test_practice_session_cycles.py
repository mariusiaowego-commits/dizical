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

    log_html = (ROOT / "src/kid_app/templates/config-practice-log.html").read_text(encoding="utf-8")
    assert "synced_items" in log_html
    assert "await loadItems()" in log_html
