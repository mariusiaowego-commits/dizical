"""Tests for /practice-dsh page and 3rd Tab in /practice (sprint practice-dsh-page)."""
import ast
import json
import os
import re
from pathlib import Path
from urllib.parse import quote

import pytest
from fastapi.testclient import TestClient

from src.kid_app.app import _DSH_VERSION_RE, app, dsh_cache_bust, dsh_version

ROOT = Path(__file__).resolve().parents[1]
PRACTICE_TPL = ROOT / "src" / "kid_app" / "templates" / "practice.html"
PRACTICE_DSH_TPL = ROOT / "src" / "kid_app" / "templates" / "practice-dsh.html"


@pytest.fixture
def client(monkeypatch):
    async def _mock_user(*args, **kwargs):
        return {"id": 1, "username": "yoyo", "role": "student"}
    monkeypatch.setattr("src.kid_app.auth.get_current_user", _mock_user)
    return TestClient(app)


def test_practice_page_has_no_top_tab_row(client):
    """261111 dad 拍板：两个练习入口移出顶部 tab，改为左侧「练习」目录下的子项。"""
    resp = client.get("/practice")
    assert resp.status_code == 200
    html = resp.text

    # 顶部不再有 tab 按钮
    assert "计时练习" not in html
    assert "practice-tab-row" not in html
    assert "theme-toggle-btn" not in html
    assert "sidebarSkinToggle" in html
    assert "v4-tab-header" not in html
    assert "tab-btn" not in html
    # 面板与切页逻辑仍在
    assert 'id="tabTimer"' in html
    assert 'id="tabDsh"' in html
    assert "快速补录" not in html
    assert "tabExtra" not in html
    # 面板切换由 ?tab= 参数驱动，不再有 onclick 按钮
    assert "switchTab(want)" in html


def test_skin_toggle_only_on_practice_page(client):
    """皮肤按钮只在 practice 页渲染（ink 样式只在该页），其它页 footer 不出现死按钮。"""
    assert "sidebarSkinToggle" not in client.get("/prepare").text
    assert "sidebarSkinToggle" not in client.get("/report").text


def test_sidebar_practice_has_two_subitems(client):
    """左侧「练习」目录下有「练习助手」/「练习助手NEW」两个子项，且当前子项高亮。"""
    html = client.get("/practice?tab=dsh").text
    assert 'href="/practice?tab=timer"' in html
    assert 'href="/practice?tab=dsh"' in html
    assert "练习助手" in html
    assert "练习助手NEW" in html
    assert 'class="sidebar-subitem active"' in html

    timer_html = client.get("/practice?tab=timer").text
    assert 'href="/practice?tab=timer" class="sidebar-subitem active"' in timer_html


def test_practice_page_embeds_practice_dsh_iframe(client):
    """验证 /practice 包含 #tabDsh 面板并以 iframe 嵌入 /practice-dsh."""
    resp = client.get("/practice")
    assert resp.status_code == 200
    html = resp.text

    assert 'id="tabDsh"' in html
    assert 'src="/practice-dsh?v=' in html
    assert 'allow="autoplay; microphone"' in html


def test_practice_dsh_route_accessible(client):
    """验证 GET /practice-dsh 返回 200 OK 且为 HTMLResponse."""
    resp = client.get("/practice-dsh")
    assert resp.status_code == 200
    assert "text/html" in resp.headers.get("content-type", "")
    html = resp.text

    # 包含关键区域
    assert "练习助手" in html
    assert "练习票夹" in html
    assert "练习仪表盘" in html


def test_practice_dsh_structure_and_contracts():
    """静态检查 practice-dsh.html 契约元素与 demo 像素级复刻规范."""
    assert PRACTICE_DSH_TPL.exists(), "practice-dsh.html 模板文件必须存在"
    html = PRACTICE_DSH_TPL.read_text(encoding="utf-8")

    # 规范关键组件 ID（Brief 必须）：
    # 仪表盘黑区、空心数字、刻度尺、旋钮、圆弧、卡槽、科目弹窗
    # MRD 3.2.5 §2.2 + C4：整块票夹（#pkTicketCard / #ticketBarVert / #ticketBarHoriz）
    # 与旧运行轨 #pkRunRail 已删除，#czGuide / #czGuideSpot 改由 __czGuideShow 动态注入，
    # 不再作为静态 DOM 契约。
    required_ids = [
        "dash",
        "metaDigits",
        "readoutDigits",
        "ruler",
        "knob",
        "arc",
        "btnPrimary",
        "btnEarly",
        "pkPunchSlotWrap",
        "czTicketStage",
        "pkFolioModal",
    ]
    for eid in required_ids:
        assert f'id="{eid}"' in html, f"practice-dsh.html 缺少关键元素 #{eid}"

    # 引导逻辑源码与 GSAP 引入
    assert "__CZ_GUIDE_SRC" in html, "必须包含 __CZ_GUIDE_SRC 就绪引导逻辑"
    assert "gsap.min.js" in html, "必须引入 GSAP 动画引擎"
    assert "HollowDigits" in html, "必须包含 HollowDigits 空心数字引擎"
    assert "window.DizicalPracticeBus" in html, "必须暴露 DizicalPracticeBus"
    assert "fitWideCombo" in html, "宽屏组合必须走右栏装入"

    # 计时读数守卫：正则格式校验
    assert r"^\d{1,2}:\d{2}$" in html or r"^\d{2}:\d{2}$" in html, "必须包含 MM:SS 读数守卫正则"

    # 科目列表走真实接口。打卡 payload 仍在页面外的 practice 壳，不在这份画布模板里。
    assert "fetch('/api/items')" in html, "必须接入 GET /api/items"


def test_practice_dsh_tcard_is_day_rail_not_plain_list():
    """T 卡 = 今日时间轴：刻度轨 + 按真实时间落块，块高就是真实时长。"""
    html = PRACTICE_DSH_TPL.read_text(encoding="utf-8")
    assert 'data-t-rail' in html, "T 卡必须有刻度轨容器"
    assert "'<div class=\"cz-t-axis\"></div>'" in html, "刻度轨必须画时间轴虚线"
    assert "cz-t-tick" in html and "cz-t-bar" in html, "必须有刻度与时长条"
    assert "tRailWindow" in html and "tClockMin" in html, "块的纵坐标必须由真实开始时间换算"
    # 诚实块高：高度 = 时长 / 窗口跨度 × 可用高度，只留 2px 可见地板；
    # 旧实现的 28px 地板会把 45 分和 8 分画成一样高。
    assert "(it.dur, 0) / span * usable" in html, "块高必须与真实时长成正比"
    assert "Math.max(2," in html, "只允许 2px 可见地板"
    # 地板不能参与下推：抬高的底边会把后续段依次往下挤，累积漂移十几分钟。
    assert "prevBottom" not in html, "块位置不得因可见地板被下推"
    # 窄卡 / 矮轨不假装是图表：切紧凑列表，但仍然给真实 HH:MM。
    assert "H < 200 || W < 240" in html and "cz-t-rows" in html, "窄档必须有列表形态"
    assert "untimed" in html, "没有 started_at 的记录不能顶到 06:00"
    assert 'data-t-list' not in html, "旧的平铺列表结构必须移除"


def test_run_state_keeps_prep_ticket_width():
    html = PRACTICE_DSH_TPL.read_text(encoding="utf-8")
    """计时态不能因为票夹收到 50px 就把右栏压进一屏（dad 261103 录屏）。

    可用宽在窄条和计时态下仍按准备态票夹宽扣，这份宽度变形当时记在 czPrepColW。
    """
    assert "function comboAvailWidth" in html
    assert "dataset.czPrepColW" in html, "变形时必须记下准备态票夹宽"
    assert "stage-bar" in html and "stage-running" in html
    # 卡槽露出条只留进行中 / 科目全名 / 展开卡片，不再带 BPM 和时长
    assert 'id="pkCcgBpm"' not in html
    assert 'id="pkCcgDuration"' not in html
    assert 'id="pkCcgSession"' not in html
    # 261201 R4：卡面只剩「科目 + 换一首 + 展开箭头」；session 选择器搬进屏幕
    assert 'id="pkCardExposedBar"' in html
    assert 'id="pkCcgName"' in html
    assert 'id="pkExposedHint"' in html and 'data-act="swap"' in html
    assert 'id="pkFoldTab"' not in html, "折耳已按 dad 要求撤掉"
    assert 'id="pkExposedTags"' not in html, "session 标签不再挂在卡面上"
    assert 'id="dashSessionChips"' in html, "选段入口必须在屏幕内"


def test_post_api_log_with_session_fields(client):
    """测试 POST /api/log 支持练习助手带有的 tempo_note + tempo_bpm + content 字段."""
    items_resp = client.get("/api/items?include_archived=false")
    assert items_resp.status_code == 200
    items = items_resp.json().get("items", [])
    if items:
        item = items[0]
        item_id = item["item_id"]
        item_name = item["name"]
    else:
        from src.database import db
        item_id = db.add_practice_item("测试长音", category_id=1)
        item_name = "测试长音"

    payload = {
        "date": "2026-10-28",
        "item": item_name,
        "item_id": item_id,
        "minutes": 10,
        "seconds": 600,
        "tempo_note": "♪",
        "tempo_bpm": 60,
        "content": "练习助手自动化测试连吐",
        "practice_at": "2026-10-28 13:15:00"
    }
    resp = client.post("/api/log", json=payload)
    assert resp.status_code == 200, f"Error: {resp.text}"
    data = resp.json()
    assert data.get("ok") is True, f"API 打卡保存失败: {data}"

def test_stage_duration_reads_mysql_json_string(client, monkeypatch):
    """MySQL 把 items 当字符串返回，键是 item 不是 name。时长不能停在 0。"""
    import datetime as dt
    from src.kid_app.routes import config as config_routes

    lesson = dt.date(2026, 10, 20)

    def fake_assignments(weeks=8, item=None):
        return [{
            "lesson_date": lesson,
            "items": [{"item": "春耕曲", "item_id": 1350, "requirements": "慢练"}],
            "notes": "",
            "images": [],
            "videos": [],
            "stage_order": 1,
            "stage_start": dt.date(2026, 10, 1),
            "stage_end": dt.date(2026, 10, 31),
        }]

    def fake_range(start, end):
        return [{
            "items": '[{"item": "春耕曲", "minutes": 2, "seconds": 90}]',
        }]

    monkeypatch.setattr(config_routes.practice_module, "query_assignments", fake_assignments)
    monkeypatch.setattr(config_routes.db, "get_daily_practices_in_range", fake_range)
    monkeypatch.setattr(
        config_routes.db,
        "get_practice_items",
        lambda **kwargs: [{"item_id": 1350, "name": "春耕曲"}],
    )

    resp = client.get("/config/api/assignments?weeks=24&item=1350")
    assert resp.status_code == 200, resp.text
    rows = resp.json()["assignments"]
    assert len(rows) == 1
    assert rows[0]["total_seconds_per_stage"] == 90
    assert rows[0]["stage_duration_text"] == "1分30秒"
    assert rows[0]["items"][0]["item"] == "春耕曲"


def test_practice_dsh_category_fallback_and_no_dead_assignments_route():
    html = PRACTICE_DSH_TPL.read_text()
    assert "ITEM_CATEGORIES[a.category_id]" in html
    assert "fetch(`/api/assignments?" not in html
    assert 'fetch(`/config/api/assignments?weeks=24&item=' in html


def test_finish_confirm_modal_contract():
    """结束确认弹窗是唯一入库入口（P0：提前结束/到点/A 卡都要先确认）。"""
    html = PRACTICE_DSH_TPL.read_text(encoding="utf-8")

    for eid in [
        "pkFinishConfirmModal",
        "pkFinishScreenMain",
        "pkFinishScreenZero",
        "pkFinishDurationVal",
        "pkFinishSubmitBtn",
        "pkFinishResumeBtn",
        "pkFinishAbortBtn",
        "pkFinishZeroBackBtn",
        "pkFinishZeroConfirmBtn",
        "pkRepsReadout",
        "pkRepsMinus",
        "pkRepsPlus",
        "pkFinishErrorBanner",
    ]:
        assert f'id="{eid}"' in html, f"缺少结束确认弹窗元素 #{eid}"

    # 状态机与守卫
    for token in [
        "finishPending",
        "finishSubmitting",
        "finishSavedElapsed",
        "function requestFinish(done)",
        "function finalizeExitRun(opts)",
        "function cancelFinishAndResume()",
        "function abortFinishAndDiscard()",
        "function confirmFinish()",
        "async function submitConfirmedPractice(reps)",
        "window.__czIsPracticeBusy",
    ]:
        assert token in html, f"缺少结束确认状态机片段: {token}"

    # 失败保活：8 秒超时 + sessionStorage 暂存 + 重试
    assert "AbortController" in html and "8000" in html
    assert "dsh_pending" in html and "_log_v1" in html
    assert "重试提交" in html

    # 离开保护
    assert "beforeunload" in html


def test_practice_tab_switch_guards_dsh_busy():
    """dsh 在计时/待确认时，切页签要先过保护弹窗。"""
    html = PRACTICE_TPL.read_text(encoding="utf-8")
    assert "function dshBusy()" in html
    assert "cw.__cz.isBusy()" in html
    assert "pendingTab" in html
    assert "timerProtectText" in html


def test_finish_modal_is_anchored_to_visible_band():
    """画布 iframe 高度 = 内容自然高，fixed 弹层必须锚到 --cz-band-*，否则居中到视口外。"""
    html = PRACTICE_DSH_TPL.read_text(encoding="utf-8")
    assert ".pk-folio-modal, .pk-overlay, .popout-backdrop, .cz-pop-mask, .pk-finish-modal {" in html
    assert ".pk-finish-box { max-height: calc(var(--cz-band-h, 100vh) - 24px) !important; }" in html


def test_bridge_does_not_resume_card_a_during_finish_confirm():
    """确认弹窗期间 A 卡必须停在 pause，反向桥不能把它拉回 run。"""
    html = PRACTICE_DSH_TPL.read_text(encoding="utf-8")
    assert "window.__czIsFinishing = function ()" in html
    seg = html[html.index("function bridgeCanvas()"):html.index("bridgeCardA();", html.index("function bridgeCanvas()"))]
    assert "__czIsFinishing()" in seg
    assert "return;" in seg


def test_failure_returns_to_visible_screen_and_replays_pending():
    """失败时切回第一屏（错误条 / 重试按钮在那），并且启动时能补交暂存 payload。"""
    html = PRACTICE_DSH_TPL.read_text(encoding="utf-8")
    seg = html[html.index("async function submitConfirmedPractice"):html.index("function finalizeExitRun")]
    assert "showFinishScreen('main');" in seg
    assert "function replayPendingLog()" in html
    assert "sessionStorage.getItem(PENDING_LOG_KEY)" in html
    assert "12 * 3600 * 1000" in html


def test_audit_reset_is_silent_and_tab_leave_stops_dsh():
    html = PRACTICE_DSH_TPL.read_text(encoding="utf-8")
    assert "window.__czAuditSilentFinish" in html
    page = PRACTICE_TPL.read_text(encoding="utf-8")
    assert "cw.__cz.abandon()" in page
    assert "abandon: function ()" in html


def _template_dsh_version() -> str:
    """从模板里的 DSH_VERSION 常量读版本号（与 app.dsh_version 同源）。"""
    m = re.search(
        r"^\s*var DSH_VERSION = '([^']+)'",
        PRACTICE_DSH_TPL.read_text(encoding="utf-8"),
        re.MULTILINE,
    )
    assert m, "practice-dsh.html 里必须有 DSH_VERSION 常量"
    return m.group(1)


def _point_app_at(monkeypatch, tmp_path, content: str, name: str = "practice-dsh.html") -> Path:
    """把 app 的模板指针挪到一份临时模板上（不动仓库里的真模板）。"""
    fake = tmp_path / name
    fake.write_text(content, encoding="utf-8")
    monkeypatch.setattr("src.kid_app.app._DSH_TPL", fake)
    return fake


def test_x_dsh_build_header_matches_template_version(client):
    """X-Dsh-Build 响应头必须等于模板里的 DSH_VERSION（原来手写 v3.23 会漂移）。"""
    ver = _template_dsh_version()
    resp = client.get("/practice-dsh")
    assert resp.status_code == 200
    assert resp.headers["X-Dsh-Build"] == ver


def test_iframe_cache_bust_matches_template_version(client):
    """练习助手 iframe 的 ?v= 缓存绕过参数从 DSH_VERSION 派生。"""
    ver = _template_dsh_version()
    html = client.get("/practice").text
    assert f"/practice-dsh?v={quote(ver, safe='')}" in html


def test_version_derivation_is_dynamic_not_coincidental(client, monkeypatch, tmp_path):
    """负控：把模板里的 DSH_VERSION 改掉，响应头与 ?v= 必须跟着变。

    这是本组测试的价值所在 —— 证明是真动态派生，而不是版本号恰好等于某个字面量。
    """
    ver = _template_dsh_version()
    original = PRACTICE_DSH_TPL.read_text(encoding="utf-8")
    patched = re.sub(
        r"var DSH_VERSION = '[^']*'", "var DSH_VERSION = 'v9.99'", original, count=1
    )
    assert patched != original, "负控前提失败：模板里没找到待替换的 DSH_VERSION 行"

    _point_app_at(monkeypatch, tmp_path, patched)

    resp = client.get("/practice-dsh")
    assert resp.headers["X-Dsh-Build"] == "v9.99"

    html = client.get("/practice").text
    assert "/practice-dsh?v=v9.99" in html
    assert f"/practice-dsh?v={quote(ver, safe='')}" not in html


@pytest.mark.parametrize(
    "versions",
    [
        ("v3.24", "v3.2.4", "v3.24-beta"),
        ("v1.0.0", "v10.0"),
    ],
)
def test_cache_bust_does_not_collide_across_versions(monkeypatch, tmp_path, versions):
    """近义版本号必须映射到不同 ?v= —— 只留数字的老规则会让它们撞成同一个值。"""
    derived = {}
    for i, ver in enumerate(versions):
        _point_app_at(
            monkeypatch, tmp_path, f"  var DSH_VERSION = '{ver}';\n", name=f"tpl{i}.html"
        )
        derived[ver] = dsh_cache_bust()
    assert len(set(derived.values())) == len(versions), derived


def test_degraded_version_is_symmetric_and_non_empty(client, monkeypatch, tmp_path):
    """解析失败时响应头与 ?v= 都降级成 unknown —— 不能一边 unknown 一边空串。"""
    monkeypatch.setattr("src.kid_app.app._DSH_TPL", tmp_path / "missing.html")
    assert client.get("/practice-dsh").headers["X-Dsh-Build"] == "unknown"
    assert "/practice-dsh?v=unknown" in client.get("/practice").text


def test_commented_version_is_ignored(monkeypatch, tmp_path):
    """注释掉的旧版本号不得参与匹配（正则锚行首，注释行不算声明）。"""
    _point_app_at(
        monkeypatch,
        tmp_path,
        "// var DSH_VERSION = 'v0.01';\n  var DSH_VERSION = 'v7.7';\n",
    )
    assert dsh_version() == "v7.7"


def test_version_is_cached_between_calls(monkeypatch, tmp_path):
    """1.08MB 模板不该每次请求都重读：同一份文件连续调用只读一次。"""
    _point_app_at(monkeypatch, tmp_path, "  var DSH_VERSION = 'v1.1';\n")

    reads = []
    real_read = Path.read_text

    def counting_read(self, *args, **kwargs):
        reads.append(self)
        return real_read(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", counting_read)
    assert dsh_version() == "v1.1"
    assert dsh_version() == "v1.1"
    assert len(reads) == 1


def test_content_change_with_preserved_mtime_is_not_stale(monkeypatch, tmp_path):
    """换文件时 mtime 被保留（copy2 / rsync -a）也必须读到新值 —— ctime 兜住这一维。"""
    tpl = _point_app_at(monkeypatch, tmp_path, "  var DSH_VERSION = 'v1.1';\n")
    assert dsh_version() == "v1.1"

    st = tpl.stat()
    tpl.write_text("  var DSH_VERSION = 'v2.2';\n", encoding="utf-8")
    os.utime(tpl, ns=(st.st_atime_ns, st.st_mtime_ns))
    after = tpl.stat()
    assert after.st_mtime_ns == st.st_mtime_ns, "前提：mtime 被保留"
    assert after.st_size == st.st_size, "前提：size 未变"
    assert after.st_ctime_ns != st.st_ctime_ns, "前提：ctime 变了"
    assert dsh_version() == "v2.2"


def test_read_failure_is_not_cached(monkeypatch, tmp_path):
    """模板暂时读不了时降级 unknown，但不得把这个结果缓存住（否则权限修好也不自愈）。"""
    _point_app_at(monkeypatch, tmp_path, "  var DSH_VERSION = 'v5.5';\n")

    real_read = Path.read_text
    state = {"fail": True}

    def flaky_read(self, *args, **kwargs):
        if state["fail"]:
            raise OSError("boom")
        return real_read(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", flaky_read)
    assert dsh_version() == "unknown"

    state["fail"] = False
    assert dsh_version() == "v5.5", "读失败不该被缓存，下一次请求要能自愈"


def test_version_regex_matches_deploy_packager():
    """打包时写 build-info.json 用的 pattern 必须与运行时逐字节相同，否则两处会漂。"""
    src = (ROOT / "scripts" / "_sync_cloudrun_deploy.py").read_text(encoding="utf-8")
    m = re.search(r're\.search\((r"[^"]+")', src)
    assert m, "打包脚本里应有一处 re.search(r\"...\") 解析 DSH_VERSION"
    assert ast.literal_eval(m.group(1)) == _DSH_VERSION_RE.pattern


def test_asset_cache_version_follows_dsh_version(client):
    """24 处 practice-dsh 静态资源的 ?v= 必须跟 DSH_VERSION 走。

    早先写死 `?v=315`，资源文件改了它也不变 —— 浏览器启发式缓存下会看到旧样式。
    引用数写成常量而不是从模板现数：现数的话，删掉一处引用期望值也跟着降，
    断言永远成立，等于没测。
    """
    ver = quote(_template_dsh_version(), safe="")

    html = client.get("/practice-dsh").text
    asset_urls = re.findall(r'/static/practice-dsh-assets/[^"\')\s]+', html)

    assert "?v=315" not in html
    # 261215：5 处 GSAP 统一挪到 /static/vendor/，本目录资源从 28 处降到 23 处。
    # 261216 A10 去掉封面后删掉 3 处 practice-hero-ticket 引用，现为 20 处。
    # 261224 A 卡光盘层加 disc-slot.css / disc-slot.js，两处都带 ?v=，当时 22 处。
    # 261231 CD 贴皮在 tpl-A 加 disc-manifest.js / disc-surface.js，两处都带 ?v=，现为 24 处。
    assert len(asset_urls) == 24, "增删资源引用时同步改这个数（并确认新引用带 ?v=）"
    assert [u for u in asset_urls if not u.endswith(f"?v={ver}")] == []
    asset_versions = re.findall(r"\?v=([A-Za-z0-9._%-]+)", "\n".join(asset_urls))
    assert set(asset_versions) == {ver}
    assert html.count('/static/vendor/gsap.min.js?v=3.12.5') == 5
    assert 'cdnjs.cloudflare.com' not in html
    assert '/static/practice-dsh-assets/vendor/gsap.min.js' not in html


def test_asset_cache_version_negative_control(client, monkeypatch, tmp_path):
    """负控：版本号变了，资源 ?v= 必须跟着变 —— 证明它不是又一个写死的字面量。"""
    _point_app_at(monkeypatch, tmp_path, "  var DSH_VERSION = 'v9.99';\n")
    html = client.get("/practice-dsh").text
    assert "?v=315" not in html
    asset_urls = re.findall(r'/static/practice-dsh-assets/[^"\')\s]+', html)
    asset_versions = re.findall(r"\?v=([A-Za-z0-9._%-]+)", "\n".join(asset_urls))
    assert set(asset_versions) == {"v9.99"}
    assert html.count('/static/vendor/gsap.min.js?v=3.12.5') == 5


def test_feed_card_does_not_double_count_crown_height():
    html = PRACTICE_DSH_TPL.read_text(encoding="utf-8")
    seg = html[html.index("function sizeFeedCard"):html.index("function clearSize")]
    assert "crownH" not in seg, "crownH 已包含在 iframe 量高内，外层不可重复叠加"
    assert "n.style.setProperty('height', h + 'px', 'important');" in seg
    assert "return h;" in seg


def test_watch_stage_mode_uses_child_realm_observer():
    html = PRACTICE_DSH_TPL.read_text(encoding="utf-8")
    seg = html[html.index("function watchStageMode()"):html.index("function mountSlot()")]
    assert "cd.defaultView" in seg
    assert "new MO(function ()" in seg
    assert "st instanceof NodeCtor" in seg
    assert "new MutationObserver(function ()" not in seg
    assert seg.index(".observe(") < seg.index("st.dataset.czModeWatch = '1'")


def _q_template_src() -> str:
    """Q 卡内联模板（tpl-Q）的 HTML/CSS 源，用于静态结构契约断言。"""
    src = PRACTICE_DSH_TPL.read_text(encoding="utf-8")
    return src[src.index('<template id="tpl-Q">'):src.index("</template>", src.index('<template id="tpl-Q">'))]


def test_qcard_edge_is_painted_by_shell_border_not_pseudo_element():
    """261122 四角缺边根因：描边曾被挂在与裁剪弧重合的 ::before 上。

    现在外轮廓必须由 .qc-shell 的实体 1px border 承担（不被祖先裁剪），
    内层 .qc-sheet 只负责内容裁剪，且 ::before 不再画 1px 全周描边。
    """
    tpl = _q_template_src()
    shell = re.search(r"\.qc-shell\s*\{(.*?)\}", tpl, re.S).group(1)
    sheet = re.search(r"\.qc-sheet\s*\{(.*?)\}", tpl, re.S).group(1)

    assert "border: 1px solid var(--cz-card-border, var(--qc-edge));" in shell
    assert "border-radius: var(--qc-r, 24px);" in shell
    assert "overflow: hidden" not in shell, "纸壳层不许裁剪，否则 45° 弧段描边会被吃回"
    assert "border-radius: calc(var(--qc-r, 24px) - 1px);" in sheet
    assert "overflow: hidden;" in sheet
    assert "container-name: qcard;" in sheet, "容器查询必须下沉到纸面层"

    deck = re.search(r"\.deck-card\s*\{(.*?)\}", tpl, re.S).group(1)
    assert "overflow: hidden" not in deck
    assert "preserve-3d" not in deck
    assert "backface-visibility" not in deck
    assert "container-type" not in deck
    assert ".deck-card::before" not in tpl, "旧的全周 1px 伪元素描边必须删干净"


def test_all_card_hosts_share_one_frame_and_never_clip():
    """全站卡片统一外框：圆角 + 落影挂宿主 .cz-mod，1px 描边挂卡本体。

    宿主一旦带圆角裁剪，就会把卡内 1px 弧段整条切掉（PR #411 的回归点），
    所以 iframe 必须 border-radius: 0，模块盒必须 overflow: visible。
    """
    src = PRACTICE_DSH_TPL.read_text(encoding="utf-8")
    m = re.search(r"'\.cz-mod \{([^']*)\}'", src)
    assert m, "缺宿主 .cz-mod 规则"
    rule = m.group(1)
    assert "border-radius: var(--cz-card-radius, 24px)" in rule
    assert "box-shadow: var(--cz-card-shadow)" in rule
    assert "overflow: visible !important" in rule
    assert "'.cz-mod > iframe { display: block; border: 0; border-radius: 0 !important;" in src
    assert "'.cz-mod[data-mod=\"Q\"] {" not in src, "Q 不再有摘壳特例，统一走 .cz-mod"
    assert "el.style.overflow = 'visible';" in src, "sizeBox 必须对全部模块放行 overflow: visible"


def test_qcard_feed_stack_uses_2d_transforms():
    """静态顶卡不写 transform；叠卡只用 2D，避免 GPU 层被 canvas scale(k) 二次采样。"""
    tpl = _q_template_src()
    assert "card.style.transform = stackOffset === 0 ? 'none'" in tpl
    assert "translate3d(" not in tpl, "Q 卡内不许再出现 translate3d()"
    assert "perspective: none;" in tpl


def test_card_measure_ignores_content_hidden_by_clipping_ancestor():
    """折叠说明的隐藏文字不能计入卡高。

    440 档折叠态 .ctn-body 用 overflow:hidden 裁字，子节点 rect 仍会伸出 80+px；
    按它量高会把宿主撑高，统一外框的落影就飘到卡体下方（用户截图里的第二道影）。
    """
    src = PRACTICE_DSH_TPL.read_text(encoding="utf-8")
    assert "function visibleBottom(el, bottom)" in src
    assert "visibleBottom(el, r.bottom - origin" in src
    assert "oy === 'auto' || oy === 'scroll' || oy === 'hidden' || oy === 'clip'" in src


def test_teacher_note_body_renders_structured_blocks():
    """补充说明要按条目/子条目/短标题结构化渲染，不再是一坨纯文本。"""
    src = PRACTICE_DSH_TPL.read_text(encoding="utf-8")
    assert "function formatNoteBlocks(raw)" in src
    assert "function splitNoteSegments(text)" in src
    assert "function takeTrailingHeading(text)" in src
    assert "ctn-lead" in src and "ctn-list" in src and "ctn-section" in src
    assert "li${seg.sub ? ' class=\"is-sub\"' : ''}" in src


def _frontend_note_parser_block() -> str:
    src = PRACTICE_DSH_TPL.read_text(encoding="utf-8")
    start = src.index("    function splitNoteSegments(text)")
    return src[start:src.index("    function formatTeacherNote", start)]


def test_note_parser_keeps_plain_multiline_notes_intact():
    """真实库多数备注是多行普通说明，没有「- 」条目，不能被拆成悬空标题或丢换行。"""
    import shutil
    import subprocess

    node = shutil.which("node")
    if not node:
        pytest.skip("node 不可用，跳过补充说明解析器行为测试")
    cases = [
        "注意：呼吸有速度和力度的区别\n口风：要从镜子里看到吹孔1/3\n下周三首考级曲都要检查",
        "“▼” 顿音，更短的吐音\n“¯” 保持音连吐\n“>” 重音，更响的吐音",
        "- 先练基本功\n- 再练第三段",
        "第3 - 4小节要连着吹",
        "- 主条\n   - 子条",
        # #80 (2026-08-16)：换行分隔的普通条目，句末短句不是标题
        "- 要贴在对着镜子吹的时候能看见一个细条。垂直于吹孔位置贴\n- 看两张照片，正确的口风吹高音需要用力。",
        # 2026-11-21 春耕曲老师要求原文（curl /config/api/assignments 取回）
        "下周检查吐音基本功今天怎么练- 开吹前先问自己：今天要练什么？最想把哪一段吹好？"
        "- 先吹基本功。刚吹完时脑子最清楚、力气最足，马上练最想练好的地方。"
        "- 打五角星的地方，要把最多时间和最好力气留给它们：  - 《小看戏》第一段、第三段（第三段要背下来）"
        "  - 《春耕曲》第三段（最难，还在加速）练习顺序- 基本功 → 《小看戏》第三段（时间给最多）"
        "→ 《小看戏》第一段（其他段先不吹）→ 《春耕曲》第三段。- 别等吹了二三十分钟、人累了脑子糊涂了，才去练最难的。"
        "《春耕曲》每天这样练（不用加时间）- 第三段专心吹 5 分钟。- 再挑另一段吹 2 分钟，每天换着搭。"
        "不要这样做- 不要每天把所有曲子、每一段都吹一遍。- 认真记练习记录，老师会看记录。",
    ]
    driver = (
        "const escHtml = (s) => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;')"
        ".replace(/>/g, '&gt;').replace(/\"/g, '&quot;');\n"
        "const jianpuHtml = escHtml;\n"
        + _frontend_note_parser_block()
        + "\nconst cases = JSON.parse(require('fs').readFileSync(0, 'utf8'));"
        "\nprocess.stdout.write(JSON.stringify(cases.map(formatNoteBlocks)));"
    )
    out = subprocess.run(
        [node, "-e", driver], input=json.dumps(cases), text=True,
        capture_output=True, check=True, timeout=30,
    ).stdout
    htmls = json.loads(out)

    for idx in (0, 1):
        assert htmls[idx].count('class="ctn-line"') == 3, htmls[idx]
        assert "ctn-section" not in htmls[idx] and "ctn-list" not in htmls[idx]
    assert htmls[2].count("<li") == 2 and "ctn-lead" not in htmls[2]
    assert htmls[3].count('class="ctn-line"') == 1 and "<li" not in htmls[3]
    assert 'class="is-sub"' in htmls[4]
    assert "ctn-section" not in htmls[5]
    assert "ctn-lead" not in htmls[5]
    assert htmls[5].count("<li") == 2
    assert "ctn-lead" in htmls[6]
    assert '<h4 class="ctn-section">练习顺序</h4>' in htmls[6]
    assert '<h4 class="ctn-section">《春耕曲》每天这样练（不用加时间）</h4>' in htmls[6]
    assert '<h4 class="ctn-section">不要这样做</h4>' in htmls[6]


def test_unified_frame_followups_from_agy_review():
    """agy 复审的 4 条 P1/2 条 P2：S 卡圆角、T 卡裁剪、展开重测、空态内印线、mini 卡双影。"""
    src = PRACTICE_DSH_TPL.read_text(encoding="utf-8")
    strip_rule = re.search(r"'html\.cz-fill\.cz-feed \.strip \{([^']*)\}'", src).group(1)
    assert "border-radius: var(--cz-card-radius, 24px) !important" in strip_rule
    assert "el.classList.contains('cz-tcard')) ? 'hidden' : 'visible'" in src
    assert "wrap.classList.add('is-expanded')" in src
    assert "wrap.style.height = baseH + 'px';" in src
    assert "const baseH = note.classList.contains('is-open') ? +(wrap.dataset.collapsedH || startH) : startH;" in src
    assert "const overlay = wrap.classList.contains('is-expanded') || (feed && room >= 180);" in src
    assert "const open = note.dataset.open !== '1';" in src
    assert "transitioncancel" not in src
    assert "note.__noteTimer = setTimeout(settle" in src
    assert "if (feed && !overlay) { requestAnimationFrame(pokeFeedReflow); }" in src
    assert "if (w === noteResetW && feed === noteResetFeed) { return; }" in src
    assert "border-radius: calc(var(--qc-r, 24px) - 9px);\n    inset: 8px;" in src
    assert "0 12px 28px rgba(0,0,0,0.30)" not in src
    assert "'.cz-mod > iframe { border-radius: 0 !important; }'" in src
    assert "f.style.setProperty('flex', '0 0 ' + h + 'px', 'important');" in src
    assert "if (shellH > 40) { h = Math.min(hCap, shellH); }" in src


def test_teacher_note_toggle_behaviour():
    """展开/收起的行为契约：浮层锁高、短卡回退可滚、连点方向、丢 transitionend 兜底。"""
    import shutil
    import subprocess

    node = shutil.which("node")
    if not node:
        pytest.skip("node 不可用，跳过补充说明展开行为测试")
    src = PRACTICE_DSH_TPL.read_text(encoding="utf-8")
    start = src.index("function toggleTeacherNote(note)")
    end = src.index("/* 正文可滚动提示", start)
    fn = src[start:end]
    driver = (
        "class CL{constructor(){this.s=new Set();}"
        "add(...a){a.forEach(x=>this.s.add(x));}"
        "remove(...a){a.forEach(x=>this.s.delete(x));}"
        "contains(c){return this.s.has(c);}"
        "toggle(c,f){const on=f===undefined?!this.s.has(c):!!f;on?this.s.add(c):this.s.delete(c);return on;}}\n"
        "function el(o){const e={classList:new CL(),style:{},dataset:{},offsetHeight:100,offsetTop:300,"
        "clientHeight:400,scrollHeight:300,scrollTop:0,__noteTimer:0,listeners:{},attrs:{}};"
        "e.addEventListener=function(t,f){(this.listeners[t]=this.listeners[t]||[]).push(f);};"
        "e.removeEventListener=function(t,f){this.listeners[t]=(this.listeners[t]||[]).filter(x=>x!==f);};"
        "e.fire=function(t,ev){(this.listeners[t]||[]).slice().forEach(f=>f(ev));};"
        "e.q={};e.querySelector=function(s){return this.q[s]||null;};"
        "e.setAttribute=function(k,v){this.attrs[k]=v;};"
        "Object.assign(e,o||{});return e;}\n"
        "let FEED=true, REDUCED=false, reflow=0;\n"
        "const toggle=new Function('isFeedDeck','pokeFeedReflow','window','requestAnimationFrame',"
        + json.dumps(fn + "\nreturn toggleTeacherNote;")
        + ")(()=>FEED,()=>{reflow++;},"
        "{matchMedia:()=>({matches:REDUCED})},(f)=>f());\n"
        "function setup(o){o=o||{};const wrap=el({offsetTop:o.top==null?300:o.top,offsetHeight:100});"
        "const body=el({scrollHeight:o.scroll==null?400:o.scroll,clientHeight:60,scrollTop:80});"
        "const btn=el();btn.textContent='展开全文';btn.setAttribute=function(k,v){this.attrs[k]=v;};"
        "const head=el({offsetHeight:30});const paper=el({clientHeight:o.paperH==null?640:o.paperH});"
        "const note=el({offsetHeight:100});"
        "Object.defineProperty(note,'offsetHeight',{get(){"
        "return this.__h!=null?this.__h:(parseFloat(this.style.height)||100);}});"
        "note.q={'.ctn-body':body,'.ctn-toggle':btn,'.ctn-head':head};"
        "note.parentElement=wrap;note.closest=()=>paper;wrap.querySelector=()=>note;"
        "return {wrap,body,btn,head,paper,note};}\n"
        "const out={};\n"
        "FEED=true;REDUCED=false;let a=setup({});toggle(a.note);"
        "out.open={h:a.note.style.height,wrapH:a.wrap.style.height,expanded:a.wrap.classList.contains('is-expanded'),"
        "openCls:a.note.classList.contains('is-open'),btn:a.btn.textContent,aria:a.btn.attrs['aria-expanded']};"
        "a.note.fire('transitionend',{propertyName:'height'});"
        "out.openSettled={scrollable:a.note.classList.contains('is-scrollable'),timer:a.note.__noteTimer};"
        "toggle(a.note);out.closing={openFlag:a.note.dataset.open,closing:a.note.classList.contains('is-closing'),btn:a.btn.textContent};"
        "toggle(a.note);out.reopen={openFlag:a.note.dataset.open,openCls:a.note.classList.contains('is-open'),"
        "h:a.note.style.height,btn:a.btn.textContent};"
        "out.listeners=(a.note.listeners['transitionend']||[]).length;"
        "out.cancelBound=(a.note.listeners['transitioncancel']||[]).length;\n"
        "let d=setup({top:180});toggle(d.note);d.note.fire('transitionend',{propertyName:'height'});"
        "toggle(d.note);d.note.__h=190;toggle(d.note);"
        "out.midReopen={wrapH:d.wrap.style.height,h:d.note.style.height,"
        "closing:d.note.classList.contains('is-closing'),openCls:d.note.classList.contains('is-open')};\n"
        "reflow=0;let b=setup({top:20});toggle(b.note);"
        "out.short={h:b.note.style.height,expanded:b.wrap.classList.contains('is-expanded'),wrapH:b.wrap.style.height||''};"
        "b.note.fire('transitionend',{propertyName:'height'});"
        "out.shortSettled={scrollable:b.note.classList.contains('is-scrollable'),reflow};\n"
        "REDUCED=true;let c=setup({});toggle(c.note);"
        "out.reduced={scrollable:c.note.classList.contains('is-scrollable'),timer:c.note.__noteTimer,h:c.note.style.height};\n"
        "process.stdout.write(JSON.stringify(out));"
    )
    proc = subprocess.run(
        [node, "-e", driver], text=True, capture_output=True, timeout=30,
    )
    assert proc.returncode == 0, proc.stderr
    out = proc.stdout
    res = json.loads(out)
    assert res["open"]["h"] == "320px", res
    assert res["open"]["wrapH"] == "100px", res
    assert res["open"]["expanded"] and res["open"]["openCls"], res
    assert res["open"]["btn"] == "收起" and res["open"]["aria"] == "true", res
    assert res["openSettled"] == {"scrollable": True, "timer": 0}, res
    assert res["closing"]["openFlag"] == "0" and res["closing"]["closing"], res
    assert res["reopen"]["openFlag"] == "1" and res["reopen"]["openCls"], res
    assert res["reopen"]["h"] == "320px", res
    assert res["listeners"] == 1, res
    assert res["cancelBound"] == 0, res
    assert res["midReopen"]["wrapH"] == "100px", res
    assert res["midReopen"]["h"] == "232px", res
    assert res["midReopen"]["openCls"] and not res["midReopen"]["closing"], res
    assert res["short"]["h"] == "260px" and not res["short"]["expanded"], res
    assert res["short"]["wrapH"] == "", res
    assert res["shortSettled"]["scrollable"] is True and res["shortSettled"]["reflow"] >= 1, res
    assert res["reduced"]["scrollable"] is True and res["reduced"]["timer"] == 0, res
