"""Sprint 26121701: UI 文案修剪与布局补全的回归契约.

两层:
1. 路由渲染级 (TestClient 打真实入口) —— 锁住"该出现的文案还在、不该出现的已消失".
2. 模板源码级 —— 只用于断言模板内联的约束/说明文案 (这些不进任何 DOM 片段).
"""
import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient


ROOT = Path(__file__).resolve().parents[1]
TEMPLATES = ROOT / "src" / "kid_app" / "templates"


def _read(name: str) -> str:
    return (TEMPLATES / name).read_text(encoding="utf-8")


@pytest.fixture
def client(tmp_path, monkeypatch):
    from src import models
    from src.database import Database

    db_path = tmp_path / "ui_copy.db"
    shutil.copy2(models.settings.db_path, db_path)
    isolated_db = Database(db_path=str(db_path))

    import src.database as database_module
    import src.kid_app.app as app_module
    import src.kid_app.badge_db as badge_db_module

    monkeypatch.setattr(database_module, "db", isolated_db)
    monkeypatch.setattr(app_module, "db", isolated_db)
    monkeypatch.setattr(badge_db_module, "db", isolated_db)
    monkeypatch.setattr(models.settings, "db_path", str(db_path))
    monkeypatch.setenv("DATABASE_URL", "")
    return TestClient(app_module.app)


def test_kid_routes_keep_encouragement_copy(client, auth_as):
    """孩子端三个入口: 鼓励语/祝福语仍在, 副标签已消失."""
    auth_as("dad")
    prepare = client.get("/prepare")
    assert prepare.status_code == 200, prepare.text[:400]
    assert 'id="heroBless"' in prepare.text
    assert 'class="hero-v2-sub"' in prepare.text
    assert "hero-eyebrow" not in prepare.text
    assert "准备步骤" not in prepare.text
    # 无文字下拉箭头是唯一继续 affordance, 但必须真的是箭头 (有边框, 不是空 span)
    assert 'class="tap-chevron"' in prepare.text
    assert "点击任意处继续" in prepare.text  # 保留给读屏, 不再画成可见文字

    achievements = client.get("/achievements")
    assert achievements.status_code == 200, achievements.text[:400]
    assert "继续加油" in achievements.text
    assert "week-pct-text" not in achievements.text


def test_report_route_drops_orphan_legend_but_keeps_stage_entry(client, auth_as):
    """report: 颜色刻度图例已无对应热力图 → 删掉; Stage 打印入口保留."""
    auth_as("dad")
    report = client.get("/report")
    assert report.status_code == 200, report.text[:400]
    assert "stagePrintLink" in report.text
    assert "少量" not in report.text
    assert "充足" not in report.text


def test_config_practice_route_keeps_help_bubble_text(client, auth_as):
    """config/practice: 说明气泡是"理解后仍需要"的信息, 必须留在 DOM 里."""
    auth_as("dad")
    resp = client.get("/config/practice")
    assert resp.status_code == 200, resp.text[:400]
    assert "每个环节 = 一个练习 session" in resp.text
    assert "panel-help" in resp.text
    assert "4 步表单制作独立成就 badge" not in resp.text


def test_config_badge_route_keeps_help_trigger(client, auth_as):
    """config/badge: 帮助入口从文字块改成 ? 按钮, 按钮 + 展开内容都要在."""
    auth_as("dad")
    resp = client.get("/config/badge")
    assert resp.status_code == 200, resp.text[:400]
    assert "v21-help" in resp.text
    assert "Badge 的英文 ID" in resp.text


def test_auth_page_helper_copy_removed_but_recovery_remains():
    login = _read("login.html")
    admin = _read("admin-login.html")
    reset = _read("admin-reset-password.html")
    change = _read("change-password.html")

    assert "竹笛练习助手" not in login
    assert "/tmp/dizical-8765.log" not in login
    assert 'href="/admin-login"' in login

    assert "role-badge" not in admin
    assert "migrate_add_web_users" not in admin
    assert "dizical 管理员" in admin

    assert "PIN=0905" not in reset
    assert 'for="pin"' in reset
    assert "至少 6 位" in change
    assert "会自动登录" not in change


def test_kid_copy_pruned_and_encouragement_preserved():
    prepare = _read("prepare.html")
    practice = _read("practice.html")
    report = _read("report.html")
    achievements = _read("achievements.html")

    assert "hero-eyebrow" not in prepare
    assert "{{eyebrow}}" not in prepare
    assert "{{encouragement}}" in prepare
    assert "{{bless_main}}" in prepare

    assert "今日已练习:" not in practice
    assert "Gemini 2.5 Flash-Lite" not in practice
    assert "id=\"sumId\"" not in practice
    assert "练习加油 💪" in practice

    assert "id=\"currentMonthBadge\"" not in report
    assert "本周目标" in achievements
    assert "{{week_pct_text}}" in achievements
    assert "{{week_pct}}% 完成" not in achievements
    assert "继续加油，下一个成就在等你！" in achievements
    assert "继续加油，下一个成就在等你！" in _read("badges.html")


def test_admin_copy_pruned_and_constraints_stay_discoverable():
    config = _read("config.html")
    practice = _read("config-practice.html")
    practice_log = _read("config-practice-log.html")
    praise = _read("config-praise.html")
    badge = _read("config-badge.html")
    design = _read("config-design.html")
    users = _read("config-users.html")

    assert "4 步表单制作独立成就 badge" not in config
    assert "dizical 竹笛课程管理助手" not in config
    assert "panel-help" in practice
    assert "名称必填，≤50 字" in practice
    assert "JPG / PNG" in practice_log
    assert "MP4 / MOV，≤ 200MB" in practice_log
    assert "吹笛真棒" in praise
    assert "为你鼓掌" in praise
    assert "createElement('button')" in badge
    assert "查看帮助" in badge
    assert 'id="copy-url-btn"' in design
    assert "访问 URL (点击复制)" not in design
    assert "const target = setPwTarget;" in users
    assert "showPw(target.username" in users
