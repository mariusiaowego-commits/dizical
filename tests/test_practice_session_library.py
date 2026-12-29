"""Item 级 Session 备选库 + 复制 + 本次展示开关全栈测试 (Sprint 26122902).

覆盖：
- 冷启动回填（不覆盖已有记录）
- 隐藏 ≠ 删除 & 练习页 /api/items 隔离 & 全部隐藏合法
- 基于已有项复制（默认名递增 / 超长截断 / 源条目不变 / 重名拦截）
- 显式彻底删除同步重算 content_options
- POST /api/log 自动留档（Q1=A 默认隐藏、去尾随速度、不覆盖已有配置）+ 故障注入降级不阻塞打卡
- 写端点鉴权负控（匿名 401 / student,guest,family 403 / dad 200）
- 老接口 PUT /content-options 被动留档兼容 & 删除科目清理 & library_count
- 迁移脚本双次幂等 + 双后端 SQL 静态契约（无裸 sqlite3）
"""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from src import practice_session_library as lib_module
from src.migrate_add_practice_session_library import run_migration


@pytest.fixture()
def client():
    """临时隔离 SQLite（不触碰生产库 data/dizi.db）."""
    from src.database import Database
    from src.kid_app.app import app as fastapi_app
    from src import models
    import src.database as db_module
    import src.kid_app.app as app_module
    import src.kid_app.routes.config as config_module
    import src.practice as practice_module_db

    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setenv("DATABASE_URL", "")
    new_db = Database(db_path=path)
    with new_db._get_connection() as conn:
        cols = {row["name"] for row in conn.execute("PRAGMA table_info(practice_items)")}
        if "content_options" not in cols:
            conn.execute("ALTER TABLE practice_items ADD COLUMN content_options TEXT DEFAULT ''")
        if "is_archived" not in cols:
            conn.execute("ALTER TABLE practice_items ADD COLUMN is_archived INTEGER DEFAULT 0")
        conn.commit()

    monkeypatch.setattr(models.settings, "db_path", path)
    monkeypatch.setattr(db_module, "db", new_db)
    monkeypatch.setattr(app_module, "db", new_db)
    monkeypatch.setattr(config_module, "db", new_db)
    monkeypatch.setattr(practice_module_db, "db", new_db)
    # 清理打卡去重缓存，避免相邻测试撞 key
    app_module._dedup_cache.clear()

    with TestClient(fastapi_app) as test_client:
        yield test_client, new_db

    monkeypatch.undo()
    try:
        os.unlink(path)
    except OSError:
        pass


def _insert_item(db, name="备选库测试科目", content_options=""):
    with db._get_connection() as conn:
        conn.execute(
            "INSERT INTO practice_items (name, is_active, content_options) VALUES (?, 1, ?)",
            (name, content_options),
        )
        conn.commit()
        row = conn.execute(
            "SELECT item_id FROM practice_items WHERE name = ? ORDER BY item_id DESC LIMIT 1",
            (name,),
        ).fetchone()
    return int(row["item_id"])


def test_cold_start_backfill_is_idempotent(client):
    test_client, db = client
    legacy = json.dumps(
        [
            {"name": "第一句", "bpm": 72, "note": "♩", "requirement": "连贯"},
            {"name": "第二句", "bpm": 88, "note": "♪", "requirement": "吐音清晰"},
        ],
        ensure_ascii=False,
    )
    item_id = _insert_item(db, "冷启动科目", content_options=legacy)

    res1 = test_client.get(f"/config/api/practice/items/{item_id}/session-library")
    assert res1.status_code == 200, res1.text
    body1 = res1.json()
    assert body1["ok"] is True
    assert body1["visible_count"] == 2
    assert body1["total_count"] == 2
    assert [e["name"] for e in body1["entries"]] == ["第一句", "第二句"]
    assert all(e["source"] == "backfill" and e["is_visible"] == 1 for e in body1["entries"])

    # 再次读取幂等，不重复回填
    res2 = test_client.get(f"/config/api/practice/items/{item_id}/session-library")
    assert res2.status_code == 200
    assert res2.json()["total_count"] == 2


def test_hide_not_delete_and_practice_items_isolation(client, auth_as):
    """AC-3 / V5: 取消勾选后 /api/items 与 content_options 隐藏该项，备选库仍保留原配置，重勾恢复。"""
    test_client, db = client
    item_id = _insert_item(db, "隐藏隔离科目")
    auth_as("dad")

    put1 = test_client.put(
        f"/config/api/practice/items/{item_id}/session-library",
        json={
            "entries": [
                {"name": "慢练", "bpm": 60, "note": "♩", "requirement": "气息稳", "is_visible": 1},
                {"name": "快练", "bpm": 112, "note": "♪", "requirement": "颗粒感", "is_visible": 1},
            ]
        },
    )
    assert put1.status_code == 200, put1.text
    entries = put1.json()["entries"]
    slow_id = next(e["id"] for e in entries if e["name"] == "慢练")
    fast_id = next(e["id"] for e in entries if e["name"] == "快练")

    # 取消勾选「快练」
    put2 = test_client.put(
        f"/config/api/practice/items/{item_id}/session-library",
        json={
            "entries": [
                {"id": slow_id, "name": "慢练", "bpm": 60, "note": "♩", "requirement": "气息稳", "is_visible": 1},
                {"id": fast_id, "name": "快练", "bpm": 112, "note": "♪", "requirement": "颗粒感", "is_visible": 0},
            ]
        },
    )
    assert put2.status_code == 200, put2.text
    assert put2.json()["visible_count"] == 1
    assert put2.json()["total_count"] == 2

    # 1) 练习页 /api/items 只看到「慢练」
    api_items = test_client.get("/api/items").json()["items"]
    item_row = next(i for i in api_items if i["item_id"] == item_id)
    assert [s["name"] for s in item_row["sessions"]] == ["慢练"]
    assert "快练" not in (item_row.get("content_options") or "")

    # 2) 配置台 /config/api/practice/items 返回 library_count=2
    cfg_items = test_client.get("/config/api/practice/items").json()["items"]
    cfg_row = next(i for i in cfg_items if i["item_id"] == item_id)
    assert cfg_row["library_count"] == 2
    assert [s["name"] for s in cfg_row["sessions"]] == ["慢练"]

    # 3) 备选库仍保留「快练」完整配置（is_visible=0）
    lib = test_client.get(f"/config/api/practice/items/{item_id}/session-library").json()
    fast_entry = next(e for e in lib["entries"] if e["name"] == "快练")
    assert fast_entry["is_visible"] == 0
    assert fast_entry["bpm"] == 112
    assert fast_entry["note"] == "♪"
    assert fast_entry["requirement"] == "颗粒感"

    # 4) 全部隐藏（visible=0）合法：content_options 置空串，库记录不丢失
    put3 = test_client.put(
        f"/config/api/practice/items/{item_id}/session-library",
        json={
            "entries": [
                {"id": slow_id, "name": "慢练", "bpm": 60, "note": "♩", "requirement": "气息稳", "is_visible": 0},
                {"id": fast_id, "name": "快练", "bpm": 112, "note": "♪", "requirement": "颗粒感", "is_visible": 0},
            ]
        },
    )
    assert put3.status_code == 200
    assert put3.json()["content_options"] == ""
    assert put3.json()["visible_count"] == 0
    assert put3.json()["total_count"] == 2

    # 5) 重新勾选「快练」完整恢复
    put4 = test_client.put(
        f"/config/api/practice/items/{item_id}/session-library",
        json={
            "entries": [
                {"id": fast_id, "name": "快练", "bpm": 112, "note": "♪", "requirement": "颗粒感", "is_visible": 1},
            ]
        },
    )
    assert put4.status_code == 200
    # 即使未提交「慢练」，后端也不物理删除它
    assert put4.json()["total_count"] == 2
    assert [s["name"] for s in put4.json()["sessions"]] == ["快练"]
    assert put4.json()["sessions"][0]["bpm"] == 112


def test_duplicate_entry_and_naming_boundaries(client, auth_as):
    """Q2=A / V6: 复制继承源配置、保留源条目、默认名递增且超 50 字安全截断。"""
    test_client, db = client
    item_id = _insert_item(db, "复制测试科目")
    auth_as("dad")

    put = test_client.put(
        f"/config/api/practice/items/{item_id}/session-library",
        json={
            "entries": [
                {"name": "第1句", "bpm": 76, "note": "♪", "requirement": "弱起渐强", "is_visible": 1},
            ]
        },
    )
    src_id = put.json()["entries"][0]["id"]

    dup1 = test_client.post(f"/config/api/practice/items/{item_id}/session-library/{src_id}/duplicate")
    assert dup1.status_code == 200, dup1.text
    e1 = dup1.json()["entry"]
    assert e1["name"] == "第1句 副本"
    assert e1["bpm"] == 76
    assert e1["note"] == "♪"
    assert e1["requirement"] == "弱起渐强"
    assert e1["is_visible"] == 1
    assert e1["source"] == "copied"

    # 再次复制自动递增「副本 2」
    dup2 = test_client.post(f"/config/api/practice/items/{item_id}/session-library/{src_id}/duplicate")
    assert dup2.status_code == 200, dup2.text
    assert dup2.json()["entry"]["name"] == "第1句 副本 2"

    # 源条目未被修改
    src_after = next(e for e in dup2.json()["entries"] if e["id"] == src_id)
    assert src_after["name"] == "第1句"
    assert src_after["bpm"] == 76

    # 指定重名返回 400
    dup_conflict = test_client.post(
        f"/config/api/practice/items/{item_id}/session-library/{src_id}/duplicate",
        json={"name": "第1句 副本"},
    )
    assert dup_conflict.status_code == 400

    # 50 字满长名称复制不报错且截断在 50 字内
    long_name = "曲" * 50
    put_long = test_client.put(
        f"/config/api/practice/items/{item_id}/session-library",
        json={
            "entries": [
                {"name": long_name, "bpm": 80, "note": "♩", "requirement": "", "is_visible": 1},
            ]
        },
    )
    assert put_long.status_code == 200, put_long.text
    long_id = next(e["id"] for e in put_long.json()["entries"] if e["name"] == long_name)
    dup_long = test_client.post(f"/config/api/practice/items/{item_id}/session-library/{long_id}/duplicate")
    assert dup_long.status_code == 200, dup_long.text
    assert len(dup_long.json()["entry"]["name"]) <= 50
    assert dup_long.json()["entry"]["name"].endswith("副本")


def test_hard_delete_recomputes_content_options(client, auth_as):
    test_client, db = client
    item_id = _insert_item(db, "彻底删除科目")
    auth_as("dad")

    put = test_client.put(
        f"/config/api/practice/items/{item_id}/session-library",
        json={
            "entries": [
                {"name": "保留项", "bpm": 70, "note": "♩", "requirement": "", "is_visible": 1},
                {"name": "删除项", "bpm": 90, "note": "♪", "requirement": "", "is_visible": 1},
            ]
        },
    )
    del_id = next(e["id"] for e in put.json()["entries"] if e["name"] == "删除项")

    res = test_client.delete(f"/config/api/practice/items/{item_id}/session-library/{del_id}")
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["deleted_id"] == del_id
    assert [e["name"] for e in body["entries"]] == ["保留项"]
    assert [s["name"] for s in body["sessions"]] == ["保留项"]


def test_library_save_updates_current_cycle_snapshot(client, auth_as):
    """备选库改「展示哪些环节」必须同步进当前周期快照，不能只改 content_options。"""
    test_client, db = client
    item_id = _insert_item(db, "备选库同步周期科目")
    auth_as("dad")

    first = [{"name": "第一环节", "bpm": 60, "note": "♩", "requirement": "稳"}]
    put1 = test_client.put(
        f"/config/api/practice/items/{item_id}/content-options",
        json={"sessions": first},
    )
    assert put1.status_code == 200, put1.text
    cycle_id = put1.json()["cycle_id"]

    res = test_client.put(
        f"/config/api/practice/items/{item_id}/session-library",
        json={
            "entries": [
                {"name": "第一环节", "bpm": 60, "note": "♩", "requirement": "稳", "is_visible": 1},
                {"name": "第二环节", "bpm": 80, "note": "♪", "requirement": "清", "is_visible": 1},
            ]
        },
    )
    assert res.status_code == 200, res.text

    items = test_client.get("/config/api/practice/items", params={"include_archived": "true"}).json()["items"]
    item = next(i for i in items if i["item_id"] == item_id)
    assert [s["name"] for s in item["sessions"]] == ["第一环节", "第二环节"]

    hist = test_client.get(f"/config/api/practice/items/{item_id}/session-history").json()["history"]
    current = next(h for h in hist if h["cycle_id"] == cycle_id)
    assert [s["name"] for s in current["sessions"]] == ["第一环节", "第二环节"]


def test_assignment_updates_library_visible_set_and_resave_keeps_it(client, auth_as):
    """P0：老师要求写入当前周期后，备选库可见集合必须跟上。

    再用备选库当时的条目保存，不得把当前周期盖回旧展示。隐藏项留在库里。
    改历史周期不动备选库，也不动 content_options。
    """
    test_client, db = client
    item_id = _insert_item(db, "老师要求对齐备选库")
    auth_as("dad")

    old = [{"name": "旧展示", "bpm": 60, "note": "♩", "requirement": "旧"}]
    put_old = test_client.put(
        f"/config/api/practice/items/{item_id}/content-options",
        json={"sessions": old},
    )
    assert put_old.status_code == 200, put_old.text
    old_cycle_id = put_old.json()["cycle_id"]

    hidden = test_client.put(
        f"/config/api/practice/items/{item_id}/session-library",
        json={
            "entries": [
                {"name": "旧展示", "bpm": 60, "note": "♩", "requirement": "旧", "is_visible": 1},
                {"name": "库内隐藏", "bpm": 70, "note": "♪", "requirement": "", "is_visible": 0},
            ]
        },
    )
    assert hidden.status_code == 200, hidden.text

    new = [{"name": "老师新环节", "bpm": 88, "note": "♩", "requirement": "新"}]
    posted = test_client.post("/config/api/assignments", json={
        "lesson_date": "2026-12-27",
        "items": [{"item": "老师要求对齐备选库", "item_id": item_id, "sessions": new}],
    })
    assert posted.status_code == 200, posted.text
    body = posted.json()
    assert body["sync_ok"] is True
    assert body["is_current"] is True

    lib = test_client.get(f"/config/api/practice/items/{item_id}/session-library").json()["entries"]
    visible = [e["name"] for e in lib if e["is_visible"]]
    hidden_names = [e["name"] for e in lib if not e["is_visible"]]
    assert visible == ["老师新环节"]
    assert "旧展示" in hidden_names
    assert "库内隐藏" in hidden_names

    hist_before_resave = test_client.get(
        f"/config/api/practice/items/{item_id}/session-history"
    ).json()["history"]
    current_before_resave = next(h for h in hist_before_resave if h["is_current"])
    assert current_before_resave["source"] == "assignment"
    assert [s["name"] for s in current_before_resave["sessions"]] == ["老师新环节"]

    resave = test_client.put(
        f"/config/api/practice/items/{item_id}/session-library",
        json={"entries": lib},
    )
    assert resave.status_code == 200, resave.text
    items = test_client.get("/config/api/practice/items", params={"include_archived": "true"}).json()["items"]
    item = next(i for i in items if i["item_id"] == item_id)
    assert [s["name"] for s in item["sessions"]] == ["老师新环节"]

    hist = test_client.get(f"/config/api/practice/items/{item_id}/session-history").json()["history"]
    current = next(h for h in hist if h["is_current"])
    assert [s["name"] for s in current["sessions"]] == ["老师新环节"]

    rewritten = [{"name": "历史改写", "bpm": 50, "note": "♩", "requirement": "只改历史"}]
    hist_put = test_client.put(
        f"/config/api/practice/items/{item_id}/content-options",
        json={"sessions": rewritten, "cycle_id": old_cycle_id},
    )
    assert hist_put.status_code == 200, hist_put.text
    assert hist_put.json()["is_current_cycle"] is False
    lib_after = test_client.get(f"/config/api/practice/items/{item_id}/session-library").json()["entries"]
    assert [e["name"] for e in lib_after if e["is_visible"]] == ["老师新环节"]
    items_after = test_client.get("/config/api/practice/items", params={"include_archived": "true"}).json()["items"]
    item_after = next(i for i in items_after if i["item_id"] == item_id)
    assert [s["name"] for s in item_after["sessions"]] == ["老师新环节"]


def _library_entries(test_client, item_id):
    res = test_client.get(f"/config/api/practice/items/{item_id}/session-library")
    assert res.status_code == 200, res.text
    return res.json()["entries"]


def _item_row(test_client, item_id):
    items = test_client.get("/config/api/practice/items", params={"include_archived": "true"}).json()["items"]
    return next(i for i in items if i["item_id"] == item_id)


def _current_snapshot(test_client, item_id):
    hist = test_client.get(f"/config/api/practice/items/{item_id}/session-history").json()["history"]
    return next(h for h in hist if h["is_current"])


def test_assignment_keeps_old_content_options_hidden_when_library_never_initialized(client, auth_as):
    """备选库从未单独初始化时，老师要求写入后，旧 content_options 环节以隐藏留在库里。"""
    test_client, db = client
    old = [{"name": "旧环节", "bpm": 60, "note": "♩", "requirement": "留着"}]
    item_id = _insert_item(
        db,
        "未初始化备选库",
        content_options=json.dumps(old, ensure_ascii=False),
    )
    auth_as("dad")

    new = [{"name": "老师新环节", "bpm": 88, "note": "♩", "requirement": "新"}]
    posted = test_client.post("/config/api/assignments", json={
        "lesson_date": "2026-12-27",
        "items": [{"item": "未初始化备选库", "item_id": item_id, "sessions": new}],
    })
    assert posted.status_code == 200, posted.text
    assert posted.json()["sync_ok"] is True
    assert posted.json()["is_current"] is True

    entries = _library_entries(test_client, item_id)
    by_name = {e["name"]: e for e in entries}
    assert "旧环节" in by_name
    assert by_name["旧环节"]["is_visible"] == 0
    assert by_name["老师新环节"]["is_visible"] == 1
    assert [e["name"] for e in entries if e["name"] == "旧环节"] == ["旧环节"]


def test_historical_assignment_does_not_change_library_or_current_cycle(client, auth_as):
    """早于当前周期的老师要求，写入和再更新都不动备选库、content_options 和当前快照。"""
    test_client, db = client
    item_id = _insert_item(db, "历史作业不入库")
    auth_as("dad")

    current_sessions = [{"name": "当前展示", "bpm": 80, "note": "♩", "requirement": "现"}]
    current_post = test_client.post("/config/api/assignments", json={
        "lesson_date": "2026-12-27",
        "items": [{"item": "历史作业不入库", "item_id": item_id, "sessions": current_sessions}],
    })
    assert current_post.status_code == 200, current_post.text
    assert current_post.json()["is_current"] is True

    visible_before = [e["name"] for e in _library_entries(test_client, item_id) if e["is_visible"]]
    content_before = _item_row(test_client, item_id)["content_options"]
    snap_before = _current_snapshot(test_client, item_id)
    assert visible_before == ["当前展示"]

    historical = [{"name": "历史作业环节", "bpm": 50, "note": "♩", "requirement": "旧课"}]
    posted = test_client.post("/config/api/assignments", json={
        "lesson_date": "2026-11-02",
        "items": [{"item": "历史作业不入库", "item_id": item_id, "sessions": historical}],
    })
    assert posted.status_code == 200, posted.text
    assert posted.json()["is_current"] is False

    def _unchanged(forbidden_names):
        entries = _library_entries(test_client, item_id)
        assert [e["name"] for e in entries if e["is_visible"]] == visible_before
        assert _item_row(test_client, item_id)["content_options"] == content_before
        snap = _current_snapshot(test_client, item_id)
        assert snap["cycle_id"] == snap_before["cycle_id"]
        assert snap["sessions"] == snap_before["sessions"]
        names = {e["name"] for e in entries}
        assert forbidden_names.isdisjoint(names)

    _unchanged({"历史作业环节"})

    rewritten = [{"name": "历史再改", "bpm": 54, "note": "♪", "requirement": "仍是历史"}]
    updated = test_client.put("/config/api/assignments/2026-11-02", json={
        "items": [{"item": "历史作业不入库", "item_id": item_id, "sessions": rewritten}],
        "notes": "改历史日期",
    })
    assert updated.status_code == 200, updated.text
    assert updated.json()["is_current"] is False
    _unchanged({"历史作业环节", "历史再改"})


def test_assignment_clear_sessions_hides_library_entries_without_deleting(client, auth_as):
    """省略 sessions 不清空；显式 sessions: [] 把可见集合藏起来，不物理删除。"""
    test_client, db = client
    item_id = _insert_item(db, "清空可见集合")
    auth_as("dad")

    session_a = {"name": "环节A", "bpm": 60, "note": "♩", "requirement": "甲"}
    session_b = {"name": "环节B", "bpm": 72, "note": "♪", "requirement": "乙"}
    posted = test_client.post("/config/api/assignments", json={
        "lesson_date": "2026-12-27",
        "items": [{"item": "清空可见集合", "item_id": item_id, "sessions": [session_a, session_b]}],
        "notes": "初版",
    })
    assert posted.status_code == 200, posted.text

    seeded = _library_entries(test_client, item_id)
    hidden_put = test_client.put(
        f"/config/api/practice/items/{item_id}/session-library",
        json={
            "entries": seeded + [
                {"name": "库内隐藏", "bpm": 50, "note": "♩", "requirement": "", "is_visible": 0},
            ]
        },
    )
    assert hidden_put.status_code == 200, hidden_put.text

    omitted = test_client.put("/config/api/assignments/2026-12-27", json={
        "items": [{"item": "清空可见集合", "item_id": item_id, "requirement": "只改备注"}],
        "notes": "只改备注",
    })
    assert omitted.status_code == 200, omitted.text
    after_omit = _library_entries(test_client, item_id)
    assert [e["name"] for e in after_omit if e["is_visible"]] == ["环节A", "环节B"]

    cleared = test_client.put("/config/api/assignments/2026-12-27", json={
        "items": [{"item": "清空可见集合", "item_id": item_id, "requirement": "清空", "sessions": []}],
        "notes": "清空",
    })
    assert cleared.status_code == 200, cleared.text
    assert _item_row(test_client, item_id)["content_options"] == ""
    after_clear = _library_entries(test_client, item_id)
    assert [e["name"] for e in after_clear if e["is_visible"]] == []
    assert {e["name"] for e in after_clear} == {"环节A", "环节B", "库内隐藏"}
    assert all(e["is_visible"] == 0 for e in after_clear)

    resave = test_client.put(
        f"/config/api/practice/items/{item_id}/session-library",
        json={"entries": after_clear},
    )
    assert resave.status_code == 200, resave.text
    assert _current_snapshot(test_client, item_id)["sessions"] == []
    assert _item_row(test_client, item_id)["content_options"] == ""


def test_assignment_reuses_hidden_library_row_instead_of_inserting(client, auth_as):
    """同名隐藏项被当前周期再次写入时复用原行，并把它变成可见。"""
    test_client, db = client
    item_id = _insert_item(db, "同名复用")
    auth_as("dad")

    seeded = test_client.put(
        f"/config/api/practice/items/{item_id}/session-library",
        json={
            "entries": [
                {"name": "当前可见", "bpm": 70, "note": "♩", "requirement": "现", "is_visible": 1},
                {"name": "旧隐藏", "bpm": 60, "note": "♩", "requirement": "藏", "is_visible": 0},
            ]
        },
    )
    assert seeded.status_code == 200, seeded.text
    hidden_id = next(e["id"] for e in seeded.json()["entries"] if e["name"] == "旧隐藏")

    posted = test_client.post("/config/api/assignments", json={
        "lesson_date": "2026-12-27",
        "items": [{
            "item": "同名复用",
            "item_id": item_id,
            "sessions": [{"name": "旧隐藏", "bpm": 92, "note": "♪", "requirement": "再展示"}],
        }],
    })
    assert posted.status_code == 200, posted.text
    assert posted.json()["is_current"] is True

    entries = _library_entries(test_client, item_id)
    same_name = [e for e in entries if e["name"] == "旧隐藏"]
    assert len(same_name) == 1
    assert same_name[0]["id"] == hidden_id
    assert same_name[0]["is_visible"] == 1
    assert same_name[0]["bpm"] == 92
    former = next(e for e in entries if e["name"] == "当前可见")
    assert former["is_visible"] == 0


def test_assignment_library_sync_failure_is_observable(client, auth_as, monkeypatch):
    """备选库同步失败不把已经写好的作业和当前周期变成失败。"""
    test_client, db = client
    item_id = _insert_item(
        db,
        "库同步失败仍成功",
        content_options=json.dumps(
            [{"name": "旧环节", "bpm": 60, "note": "♩", "requirement": "旧"}],
            ensure_ascii=False,
        ),
    )
    auth_as("dad")

    def _boom(*args, **kwargs):
        raise RuntimeError("lib boom")

    monkeypatch.setattr(lib_module, "sync_from_content_options", _boom)

    new = [{"name": "新环节", "bpm": 90, "note": "♩", "requirement": "已写入"}]
    posted = test_client.post("/config/api/assignments", json={
        "lesson_date": "2026-12-27",
        "items": [{"item": "库同步失败仍成功", "item_id": item_id, "sessions": new}],
        "notes": "作业已存",
    })
    assert posted.status_code == 200, posted.text
    body = posted.json()
    assert body["ok"] is True
    assert body["sync_ok"] is True
    assert body["library_sync_ok"] is False
    assert "lib boom" in (body.get("library_sync_error") or "")

    saved = db.get_weekly_assignment_by_date("2026-12-27")
    assert saved is not None
    assert saved["items"][0]["sessions"][0]["name"] == "新环节"
    assert [s["name"] for s in _item_row(test_client, item_id)["sessions"]] == ["新环节"]
    assert [s["name"] for s in _current_snapshot(test_client, item_id)["sessions"]] == ["新环节"]


def test_delete_assignment_and_copy_from_cycle_keep_library_in_sync(client, auth_as):
    """删除当前作业回滚 content_options 时备选库跟着回滚；从历史周期复制成当前周期时同样跟上。"""
    test_client, db = client
    item_id = _insert_item(db, "删除与复制对齐")
    auth_as("dad")

    old = [{"name": "旧展示", "bpm": 60, "note": "♩", "requirement": "旧"}]
    first = test_client.post("/config/api/assignments", json={
        "lesson_date": "2026-12-13",
        "items": [{"item": "删除与复制对齐", "item_id": item_id, "sessions": old}],
    })
    assert first.status_code == 200, first.text
    cycle1_id = first.json()["cycle_id"]

    teacher = [{"name": "老师新环节", "bpm": 88, "note": "♩", "requirement": "新"}]
    second = test_client.post("/config/api/assignments", json={
        "lesson_date": "2026-12-27",
        "items": [{"item": "删除与复制对齐", "item_id": item_id, "sessions": teacher}],
    })
    assert second.status_code == 200, second.text
    assert second.json()["is_current"] is True

    deleted = test_client.delete("/config/api/assignments/2026-12-27")
    assert deleted.status_code == 200, deleted.text
    assert [s["name"] for s in _item_row(test_client, item_id)["sessions"]] == ["旧展示"]
    after_delete = _library_entries(test_client, item_id)
    assert [e["name"] for e in after_delete if e["is_visible"]] == ["旧展示"]
    teacher_row = next(e for e in after_delete if e["name"] == "老师新环节")
    assert teacher_row["is_visible"] == 0

    resave = test_client.put(
        f"/config/api/practice/items/{item_id}/session-library",
        json={"entries": after_delete},
    )
    assert resave.status_code == 200, resave.text
    after_resave = _library_entries(test_client, item_id)
    assert [e["name"] for e in after_resave if e["is_visible"]] == ["旧展示"]
    assert next(e for e in after_resave if e["name"] == "老师新环节")["is_visible"] == 0

    copied = test_client.post("/config/api/practice/cycles", json={
        "name": "从周期1复制",
        "copy_from_cycle_id": cycle1_id,
        "start_date": "2026-12-28",
    })
    assert copied.status_code == 200, copied.text
    body = copied.json()
    assert body["ok"] is True
    new_cycle_id = body["cycle"]["id"]
    assert body["library_sync_ok"] is True

    items = test_client.get(
        "/config/api/practice/items",
        params={"include_archived": "true", "cycle_id": str(new_cycle_id)},
    ).json()["items"]
    copied_item = next(i for i in items if i["item_id"] == item_id)
    assert [s["name"] for s in copied_item["sessions"]] == ["旧展示"]
    assert [s["name"] for s in _item_row(test_client, item_id)["sessions"]] == ["旧展示"]
    assert [e["name"] for e in _library_entries(test_client, item_id) if e["is_visible"]] == ["旧展示"]


def test_api_log_archives_new_session_hidden_and_never_overwrites_or_blocks(client, auth_as, monkeypatch):
    """Q1=A / V7: POST /api/log 新 session 默认隐藏留档、不覆盖已有配置、库异常不阻塞打卡。"""
    test_client, db = client
    item_id = _insert_item(db, "打卡留档科目")
    auth_as("dad")

    # 预先配置一个同名条目
    test_client.put(
        f"/config/api/practice/items/{item_id}/session-library",
        json={
            "entries": [
                {"name": "已有环节", "bpm": 68, "note": "♩", "requirement": "保持口型", "is_visible": 1},
            ]
        },
    )

    # 1) 打卡手填全新 session（带尾随速度，应清洗掉）
    auth_as("student")
    log1 = test_client.post(
        "/api/log",
        json={
            "date": "2026-12-28",
            "item": "打卡留档科目",
            "item_id": item_id,
            "minutes": 5,
            "seconds": 300,
            "tempo_note": "♪",
            "tempo_bpm": 96,
            "content": "临场加练段 ♪=96",
            "content_source": "manual",
        },
    )
    assert log1.status_code == 200, log1.text
    assert log1.json()["ok"] is True

    lib = test_client.get(f"/config/api/practice/items/{item_id}/session-library").json()
    new_entry = next(e for e in lib["entries"] if e["name"] == "临场加练段")
    assert new_entry["is_visible"] == 0
    assert new_entry["source"] == "practice_log"
    assert new_entry["bpm"] == 96
    assert new_entry["note"] == "♪"
    assert new_entry["last_used_at"] is not None

    # 练习页 /api/items 不应出现默认隐藏的「临场加练段」
    api_items = test_client.get("/api/items").json()["items"]
    item_row = next(i for i in api_items if i["item_id"] == item_id)
    assert [s["name"] for s in item_row["sessions"]] == ["已有环节"]

    # 2) 打卡命中已有同名条目，绝不覆盖 dad 的 bpm/note/requirement/is_visible
    log2 = test_client.post(
        "/api/log",
        json={
            "date": "2026-12-28",
            "item": "打卡留档科目",
            "item_id": item_id,
            "minutes": 6,
            "seconds": 360,
            "tempo_note": "♪",
            "tempo_bpm": 120,
            "content": "已有环节",
            "content_source": "manual",
        },
    )
    assert log2.status_code == 200, log2.text
    lib2 = test_client.get(f"/config/api/practice/items/{item_id}/session-library").json()
    existing = next(e for e in lib2["entries"] if e["name"] == "已有环节")
    assert existing["bpm"] == 68
    assert existing["note"] == "♩"
    assert existing["requirement"] == "保持口型"
    assert existing["is_visible"] == 1
    assert existing["last_used_at"] is not None

    # 3) 故障注入：备选库写入抛异常时，POST /api/log 仍 200 成功打卡
    def _boom(*args, **kwargs):
        raise RuntimeError("simulated library write failure")

    monkeypatch.setattr(lib_module, "record_practiced_session", _boom)
    log3 = test_client.post(
        "/api/log",
        json={
            "date": "2026-12-28",
            "item": "打卡留档科目",
            "item_id": item_id,
            "minutes": 7,
            "seconds": 420,
            "tempo_note": "♩",
            "tempo_bpm": 80,
            "content": "故障注入段",
            "content_source": "manual",
        },
    )
    assert log3.status_code == 200, log3.text
    assert log3.json()["ok"] is True


def test_write_endpoints_auth_matrix(client, auth_as, monkeypatch):
    """V8 / Audit #9: 写接口匿名 401、student/guest/family 403、仅 dad 200."""
    test_client, db = client
    item_id = _insert_item(db, "鉴权矩阵科目")

    # 先以 dad 建一条记录供 duplicate / delete 测试
    auth_as("dad")
    seed = test_client.put(
        f"/config/api/practice/items/{item_id}/session-library",
        json={"entries": [{"name": "基准项", "bpm": 80, "note": "♩", "requirement": "", "is_visible": 1}]},
    )
    assert seed.status_code == 200
    entry_id = seed.json()["entries"][0]["id"]

    # 1) 匿名 → 401
    async def _anon(*args, **kwargs):
        return None

    monkeypatch.setattr("src.kid_app.auth.get_current_user", _anon)
    monkeypatch.setattr("src.kid_app.auth.get_mp_current_user", _anon)

    assert test_client.put(
        f"/config/api/practice/items/{item_id}/session-library",
        json={"entries": []},
    ).status_code == 401
    assert test_client.post(
        f"/config/api/practice/items/{item_id}/session-library/{entry_id}/duplicate"
    ).status_code == 401
    assert test_client.delete(
        f"/config/api/practice/items/{item_id}/session-library/{entry_id}"
    ).status_code == 401

    # 2) 非 dad 角色 → 403
    for role in ("student", "guest", "family"):
        auth_as(role)
        assert test_client.put(
            f"/config/api/practice/items/{item_id}/session-library",
            json={"entries": []},
        ).status_code == 403
        assert test_client.post(
            f"/config/api/practice/items/{item_id}/session-library/{entry_id}/duplicate"
        ).status_code == 403
        assert test_client.delete(
            f"/config/api/practice/items/{item_id}/session-library/{entry_id}"
        ).status_code == 403

    # 3) dad → 200
    auth_as("dad")
    dup = test_client.post(f"/config/api/practice/items/{item_id}/session-library/{entry_id}/duplicate")
    assert dup.status_code == 200
    dup_id = dup.json()["entry"]["id"]
    assert test_client.delete(
        f"/config/api/practice/items/{item_id}/session-library/{dup_id}"
    ).status_code == 200


def test_legacy_content_options_sync_and_item_delete_cleanup(client, auth_as):
    """兼容老接口 PUT /content-options：移除的项降为隐藏不删除；删除小科目清理备选库。"""
    test_client, db = client
    item_id = _insert_item(db, "老接口兼容科目", content_options="A段,B段")
    auth_as("dad")

    res = test_client.put(
        f"/config/api/practice/items/{item_id}/content-options",
        json={"sessions": [{"name": "A段", "bpm": 84, "note": "♩", "requirement": "稳"}]},
    )
    assert res.status_code == 200, res.text

    lib = test_client.get(f"/config/api/practice/items/{item_id}/session-library").json()
    by_name = {e["name"]: e for e in lib["entries"]}
    assert by_name["A段"]["is_visible"] == 1
    assert by_name["A段"]["bpm"] == 84
    assert by_name["B段"]["is_visible"] == 0  # 仍留库未删除

    # 删除小科目同时清理备选库
    del_item = test_client.delete(f"/config/api/practice/items/{item_id}")
    assert del_item.status_code == 200
    assert lib_module.list_item_library(item_id) == []


def test_validation_and_rename_swap(client, auth_as):
    test_client, db = client
    item_id = _insert_item(db, "校验与改名科目")
    auth_as("dad")

    # 越界 BPM / 重复名 / 超 20 可见
    r_bpm = test_client.put(
        f"/config/api/practice/items/{item_id}/session-library",
        json={"entries": [{"name": "A", "bpm": 300, "is_visible": 1}]},
    )
    assert r_bpm.status_code == 400

    r_dup = test_client.put(
        f"/config/api/practice/items/{item_id}/session-library",
        json={"entries": [{"name": "A", "is_visible": 1}, {"name": "A", "is_visible": 0}]},
    )
    assert r_dup.status_code == 400

    r_too_many = test_client.put(
        f"/config/api/practice/items/{item_id}/session-library",
        json={"entries": [{"name": f"项{i}", "is_visible": 1} for i in range(21)]},
    )
    assert r_too_many.status_code == 400

    # 互换两条已有记录的名称不触发 UNIQUE 冲突
    init_res = test_client.put(
        f"/config/api/practice/items/{item_id}/session-library",
        json={
            "entries": [
                {"name": "甲", "bpm": 70, "is_visible": 1},
                {"name": "乙", "bpm": 90, "is_visible": 1},
            ]
        },
    )
    e_a = next(e for e in init_res.json()["entries"] if e["name"] == "甲")
    e_b = next(e for e in init_res.json()["entries"] if e["name"] == "乙")
    swap_res = test_client.put(
        f"/config/api/practice/items/{item_id}/session-library",
        json={
            "entries": [
                {"id": e_a["id"], "name": "乙", "bpm": 70, "is_visible": 1},
                {"id": e_b["id"], "name": "甲", "bpm": 90, "is_visible": 1},
            ]
        },
    )
    assert swap_res.status_code == 200, swap_res.text
    by_id = {e["id"]: e for e in swap_res.json()["entries"]}
    assert by_id[e_a["id"]]["name"] == "乙"
    assert by_id[e_b["id"]]["name"] == "甲"


def test_migration_idempotent_and_db_adapter_only(client):
    """V9 / Audit #10: 迁移连跑两次幂等 + 源码不直连 sqlite3 + MySQL 索引长度安全."""
    _, db = client
    _insert_item(db, "迁移科目1", content_options="长音,吐音")
    _insert_item(db, "迁移科目2", content_options='[{"name":"乐段一","bpm":84,"note":"♩","requirement":""}]')

    stats1 = run_migration()
    assert stats1["backend"] == "sqlite"
    assert stats1["items_backfilled"] == 2
    assert stats1["entries_added"] == 3

    stats2 = run_migration()
    assert stats2["items_backfilled"] == 0
    assert stats2["entries_added"] == 0

    root = Path(__file__).resolve().parents[1]
    for rel in ("src/practice_session_library.py", "src/migrate_add_practice_session_library.py"):
        src_text = (root / rel).read_text(encoding="utf-8")
        assert "import sqlite3" not in src_text, f"{rel} 不应裸引 sqlite3"
        assert "sqlite3.connect" not in src_text, f"{rel} 不应直连 sqlite3"

    schema_text = (root / "schema_mysql.sql").read_text(encoding="utf-8")
    assert "CREATE TABLE practice_item_session_library" in schema_text
    assert "name         VARCHAR(100) NOT NULL" in schema_text
    assert "UNIQUE KEY idx_pisl_item_name (item_id, name)" in schema_text
