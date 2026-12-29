"""R13 契约测试：Card A 面板三档容器查询 + 宽高解耦、page-dots 安全区吸收、横屏顶栏入侧栏协议。静态断言，不启服务。"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DSH = (ROOT / "src/kid_app/templates/practice-dsh.html").read_text(encoding="utf-8")
PRAC = (ROOT / "src/kid_app/templates/practice.html").read_text(encoding="utf-8")
SIDE = (ROOT / "src/kid_app/templates/_sidebar.html").read_text(encoding="utf-8")


def _block(text, start, end):
    assert start in text, start
    return text.split(start, 1)[1].split(end, 1)[0]


# ── Step 1：Card A 面板自救 + 宽×高解耦 ──────────────────────────────


def test_panel_foot_is_30px_and_both_columns_center_aligned():
    foot = _block(DSH, ".panel-foot.grid-3col {", "}")
    assert "height: 30px;" in foot and "height: 20px;" not in foot
    cols = _block(DSH, ".panel-foot.grid-3col .c-left,\n  .panel-foot.grid-3col .c-right {", "}")
    assert "height: 30px;" in cols
    assert "align-items: center !important;" in cols
    # 注入到画布的覆盖规则同步（原 flex-start 是 bpm 下探 10px 的直接原因）
    assert "height: 30px !important;" in DSH
    assert "align-items: center !important; }', " in DSH or ".grid-3col .c-right { align-items: center !important; }" in DSH
    assert ".panel-foot.grid-3col .c-right { align-items: flex-start !important; }" not in DSH


def test_touch_after_insets_for_panel_foot_link_and_bpm_toggle():
    assert "inset: -12px 0 -12px;" in DSH
    assert "inset: -10px -4px -8px;" in DSH
    # yesterdaySubjBtn 的 ellipsis 不能挂在按钮自身（overflow:hidden 会裁掉 ::after 热区）
    yest = _block(DSH, "html.cz-mod-a .panel-foot-link#yesterdaySubjBtn {", "}")
    assert "overflow: hidden" not in yest
    assert "max-width: calc(34cqw);" in yest
    assert ".yest-txt" in DSH and "text-overflow: ellipsis" in DSH
    # P2-3：createElement + textContent（不再 innerHTML 拼串）
    assert "var yestSpan = document.createElement('span');" in DSH
    assert "yestSpan.className = 'yest-txt';" in DSH
    assert "btn.appendChild(yestSpan);" in DSH
    assert "btn.innerHTML = '<span class=\"yest-txt\">" not in DSH


def test_layout_arc_uses_measured_foot_content_height_and_8px_gap():
    seg = _block(DSH, "function layoutArc() {", "window.__czLayoutArc = layoutArc;")
    assert "footContentH = Math.max(30," in seg
    assert "bpmEl.getBoundingClientRect().height" in seg
    assert "var minBottomGap = 8;" in seg
    assert "var maxFootTop = h - footContentH - minBottomGap;" in seg
    assert "var idealFootTop = h - Math.max(40, footContentH + 10);" in seg
    assert "chipsBottom > 0 ? chipsBottom + 8 : 0" in seg
    assert "var footTop = Math.min(maxFootTop, Math.max(minFootTop, idealFootTop));" in seg
    assert "Math.min(footTop, Math.max(rulerBottom + 16, h - 24))" not in seg
    assert "h - 38)" not in seg


def test_container_queries_are_monotonic_without_min_height_gap():
    scope = _block(DSH, "window.__CZ_TOUCHLESS_CSS = []", "].join('\\n');") if "window.__CZ_TOUCHLESS_CSS = []" in DSH else DSH
    # 旧断层补丁必须消失
    assert "min-height: 631px" not in DSH
    assert "min-height: 585px" not in DSH
    for q in ("@container dash (max-height: 680px) {", "@container dash (max-height: 630px) {",
              "@container dash (max-height: 580px) {", "@container dash (max-height: 575px) {"):
        assert q in DSH, q
    # 层距 12→6 只能在 ≤580 档（B2：Tier 2 保持 12）
    tier2 = _block(DSH, "'@container dash (max-height: 630px) {'", "'}'")
    assert "row-gap" not in tier2
    tier580 = _block(DSH, "'@container dash (max-height: 580px) {'", "'}'")
    assert "row-gap: 6px !important" in tier580
    assert "dash-session-chips { margin-top: 0 !important; }" in tier580
    # 读数 74px/36px 基线保留；60px/30px 只挂未停靠分支
    assert "--readout-digits-h: 74px !important;" in DSH
    tier575 = _block(DSH, "'@container dash (max-height: 575px) {'", "'}'")
    assert "html:not(.cz-top-docked).cz-mod-a:not(.cz-feed) .dash .readout-line { --readout-digits-h: 60px !important; }" in tier575
    for line in tier575.splitlines():
        if "60px" in line or "font-size: 30px" in line:
            assert "not(.cz-top-docked)" in line, line
    # 新档位不得触碰 html.cz-feed：每条新增规则都带 :not(.cz-feed) 或只调已 D 卡外框
    for line in tier575.splitlines():
        if "panel-main" in line or "readout" in line or "hollow-digits" in line or "metaDigits" in line:
            assert ":not(.cz-feed)" in line or "html.cz-fill.cz-mod-a .dash" not in line, line


def test_wide_card_h_decoupled_from_width_by_card_height():
    seg = _block(DSH, "function updateCardSlotGeometry(cd) {", "var root = cd.documentElement;")
    assert "var czH = parseFloat(cd.documentElement.dataset.czCardH) || 0;" in seg
    assert "var capByH = czH > 0 && cd.documentElement.clientWidth >= NARROW;" in seg
    assert "exposedCap = 96, prepExtra = 34, panelPtGap = 16" in seg
    # R14 §2.1.2-D：三档票卡高（>=680→103 / 601..679→95 / <=600→90 + .is-short-ticket）
    assert "if (capByH) {" in seg
    assert "if (czH >= 680) { exposedCap = 52; prepExtra = 24; minPrepExposedH = 77; panelPtGap = 12; }" in seg
    assert "else if (czH >= 601) { exposedCap = 48; prepExtra = 21; minPrepExposedH = 69; panelPtGap = 10; }" in seg
    assert "else { exposedCap = 48; prepExtra = 16; minPrepExposedH = 64; panelPtGap = 4; shortTicket = true; }" in seg
    assert "var exposedPrepH = Math.max(exposedH + prepExtra, minPrepExposedH || 0);" in seg
    assert "var exposedRunH = Math.max(46, exposedH);" in seg
    assert "var slotFullRunH = exposedRunH + insertDepth - cardRise;" in seg
    assert "var cardVisibleRunH = slotFullRunH + cardRise;" in seg
    assert "root.style.setProperty('--pk-card-exposed-h-run', exposedRunH + 'px');" in DSH
    assert "cardEl.classList.toggle('is-short-ticket', shortTicket);" in DSH
    assert "Math.min(exposedCap, Math.round(cardH * 0.20))" in seg
    assert "crownPx + panelPtGap" in DSH
    assert "crownPx + 16" not in DSH
    seg = _block(DSH, "function updateCardSlotGeometry(cd) {", "crown = cd.querySelector('.cz-astack-crown')")
    assert "aFrameEarly.__czPanelPt = crownPx + panelPtGap;" in _block(DSH, "var aFrameEarly = aWrap.querySelector", "if (!aFrameEarly.__czPadBound)")
    # H 由 applyComboSizes 写回；窄档清空避免宽档残留
    combo = _block(DSH, "function applyComboSizes() {", "function askLayoutSwitch")
    assert "cd.documentElement.dataset.czCardH = String(Math.round(H));" in combo
    assert "updateCardSlotGeometry(cd);" in combo
    narrow = _block(DSH, "function applyComboSizesNarrow(cd, col, tb) {", "var bands")
    assert "cd.documentElement.dataset.czCardH = '';" in narrow


# ── Step 2：page-dots 去重安全区 + 上移居中 ──────────────────────────


def test_safe_bottom_var_deduplicated_in_practice_outer_padding():
    # R15：>=1100 外层 padding-left=0（侧栏浮层穿透）；padding-bottom=0（画布底带吸收 safe-bottom）
    seg = _block(PRAC, "@media (min-width: 1100px) {\n      body.has-sidebar.practice-dsh-on {", "}")
    assert "padding: env(safe-area-inset-top, 0px) env(safe-area-inset-right, 0px) 0 0;" in seg
    assert "body.has-sidebar.expanded.practice-dsh-on {\n        padding-left: 0;" in PRAC
    assert "calc(64px" not in seg and "calc(240px" not in seg
    # 隐藏探针 → dizical-top-dock.safeBottom / safeLeft / sidebarW
    assert "padding-bottom:env(safe-area-inset-bottom, 0px)" in PRAC
    assert "padding-left:env(safe-area-inset-left, 0px)" in PRAC
    assert "function safeLeft()" in PRAC
    assert "docked: docked, safeBottom: safeBottom(), expanded: expanded, sidebarW: sidebarW" in PRAC
    assert "var sidebarW = (docked && mqWide.matches) ? ((expanded ? 240 : 64) + safeLeft()) : 0;" in PRAC


def test_inner_canvas_absorbs_safe_bottom_and_dots_geometry():
    assert "padding: 2px 4px max(18px, calc(var(--cz-safe-bottom, 0px) + 8px)) !important;" in DSH
    # R15：多页底带内部挪位 30 + 14 = 44（总高不变）
    assert "'#practiceStage.has-dots .cz-combo { padding-bottom: 30px !important; }'" in DSH
    assert "'#practiceStage.has-dots { --dots-h: 14px; }'" in DSH
    dots = _block(DSH, "'.cz-pagedots { position: relative;", "'")
    assert "height: 44px;" in dots and "margin: -30px auto 0;" in dots
    before = [l for l in DSH.splitlines() if ".cz-pagedots > button::before {" in l][0]
    assert "top: 13px;" in before and "bottom: auto;" in before
    assert "width: 8px; height: 8px;" in before
    assert "rgba(44,62,80,0.55)" in before
    on = [l for l in DSH.splitlines() if ".cz-pagedots > button.is-on::before" in l][0]
    assert "width: 20px;" in on
    assert "var multiPage = !!(probe && probe.pages > 1);" in DSH
    assert "var bottomGap = multiPage ? 30 + (parseFloat(bodyCS.paddingBottom) || 0) :" in DSH
    assert "var dotsH = multiPage ? 14 : 0;" in DSH
    # 子页接收后写 :root --cz-safe-bottom
    assert "root.style.setProperty('--cz-safe-bottom', safePx)" in DSH


# ── Step 3：横屏 pk-top 入侧栏 ──────────────────────────────────────


def test_sidebar_slot_only_on_practice_and_outside_nav():
    sock = _block(SIDE, "{% if active_nav == 'practice' %}", "{% endif %}")
    assert 'id="dshSidebarDeck"' in SIDE
    assert "</nav>" in SIDE
    idx_nav_end = SIDE.index("</nav>")
    idx_deck = SIDE.index('id="dshSidebarDeck"')
    idx_footer = SIDE.index('<div class="sidebar-footer">')
    assert idx_nav_end < idx_deck < idx_footer
    assert SIDE.count('id="dshSidebarDeck"') == 1
    # 4 枚收起态按钮 + 刷新布局（展开态）+ 版本
    deck = _block(SIDE, 'id="dshSidebarDeck"', "<!-- footer")
    for bid in ("sdkCardsBtn", "sdkRecordsBtn", "sdkThemeBtn", "sdkStateBtn", "sdkRelayoutBtn", "sdkVerBtn"):
        assert f'id="{bid}"' in deck, bid
    for label in ("卡片组合", "练习记录", "切到练习态", "刷新布局", "查看构建版本"):
        assert f'aria-label="{label}' in deck or f'aria-label="{label}"' in deck, label
    assert 'width="24" height="24"' in deck and 'stroke-width="2"' in deck
    assert "sdk-ic-stop" in deck


def test_deck_css_states_and_scope():
    # 只在 @media (min-width:1100px) + body.practice-dsh-on 下显示
    assert ".sidebar-dsh-deck { display: none; }" in PRAC
    seg = _block(PRAC, "@media (min-width: 1100px) {\n      /* 裁决 P2-4", "/* ══════ R13")
    assert "body.practice-dsh-on .sidebar-dsh-deck {" in seg
    assert "flex: 0 0 auto;" in seg or "flex: 0 0 auto" in seg
    # 侧栏 100dvh/safe-area/nav 滚动只挂 practice-dsh-on（P2-4）
    for s in ("body.practice-dsh-on .sidebar {\n        height: 100dvh;", "body.practice-dsh-on .sidebar-nav { min-height: 0; overflow-y: auto;"):
        assert s in PRAC, s
    # 隐藏旧皮肤钮 + 收起态隐藏 footer
    assert "body.practice-dsh-on .sidebar .sidebar-footer #sidebarSkinToggle { display: none; }" in PRAC
    assert "body.practice-dsh-on .sidebar:not(.expanded) .sidebar-footer { display: none; }" in PRAC
    # 收起态：4 钮（relayout 隐藏）+ 版本 44×44 实体（无 ::after）+ 热区 -4 + 相邻零重叠
    assert "body.practice-dsh-on .sidebar:not(.expanded) .sdk-btn.sdk-relayout { display: none; }" in PRAC
    assert "body.practice-dsh-on .sidebar:not(.expanded) .sdk-ver {" in PRAC
    assert "width: 44px; height: 44px; padding: 0; border: 0; border-radius: 50%;" in PRAC
    assert "body.practice-dsh-on .sidebar:not(.expanded) .sdk-ver::after { content: none; }" in PRAC
    assert "body.practice-dsh-on .sidebar:not(.expanded) .sdk-btn::after { content: ''; position: absolute; inset: -4px; }" in PRAC
    # 运行态：实心珊瑚 + 白图标（P1-7）
    assert "body.practice-dsh-on .sidebar:not(.expanded) .sdk-state.is-on { background: #FF6B6B; color: #fff; }" in PRAC
    assert "body.practice-dsh-on .sidebar.expanded .sdk-state.is-on { background: #FF6B6B; border-color: #FF6B6B; color: #fff; }" in PRAC
    # 展开态 2×2 + 记录条跨列 + 刷新布局只在展开态可见
    assert "grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px 8px;" in PRAC
    assert "body.practice-dsh-on .sidebar.expanded .sdk-records { grid-column: 1 / -1;" in PRAC
    # 文案动词化（P1-6）
    assert "主题·" in PRAC
    assert "切回准备态" in PRAC
    # 无新 hex：只用既有 token 色 + #FF6B6B/#2C3E50/#666666/#F0F6FC/#8B949E/#30363D/#fff
    allowed = {"#FF6B6B", "#2C3E50", "#666666", "#F0F6FC", "#8B949E", "#30363D", "#fff", "#FFFFFF"}
    i0 = PRAC.index("/* ── 收起态：4 枚 36×36 圆钮")
    i1 = PRAC.index("/* 裁决 B4/P1-4：ink（深墨 / 夜读映射）变体 */")
    seg_css = PRAC[i0:i1]
    import re
    hexes = set(m.upper() if m.lower() != "#fff" else "#fff" for m in re.findall(r"#[0-9A-Fa-f]{3,6}\b", seg_css))
    assert hexes <= allowed, hexes - allowed


def test_expanded_ink_variant_and_night_mapping():
    seg = _block(PRAC, "/* 裁决 B4/P1-4：ink（深墨 / 夜读映射）变体 */", "}\n\n  </style>")
    assert 'html[data-skin="ink"] .sidebar-dsh-deck { color: #8B949E; }' in seg
    assert "background: rgba(255, 255, 255, 0.06); border-color: #30363D; color: #F0F6FC;" in seg
    assert "skin = (skin === 'ink' || skin === 'night') ? 'ink' : 'light';" in PRAC
    assert "if (m.skin !== 'ink' && m.skin !== 'light' && m.skin !== 'night' && m.skin !== 'warm' && m.skin !== 'plop') return;" in PRAC


def test_cross_document_protocol_and_origin_source_checks():
    # 父 → 子：dock / action 带 anchorY
    assert "type: 'dizical-top-dock'" in PRAC and "docked: docked, safeBottom: safeBottom(), expanded: expanded, sidebarW: sidebarW" in PRAC
    assert "type: 'dizical-top-action', action: action, anchorY: anchorY" in PRAC
    assert "var anchorY = Math.round(br.top + br.height / 2 - fr.top);" in PRAC
    # 子 → 父：state 字段齐全（含 B5 running/subjectName；裁决后不再带 runStatText）
    child = _block(DSH, "function __r13TopState() {", "function notifyTopState")
    for key in ("type: 'dizical-top-state'", "mode: mode, modeLabel: modeLabel, running: running",
                "subjectName: subjectName", "themeId: skinId",
                "cardCount: (state.mods || []).length", "comboId: String(state.combo || '')",
                "recordsText: recText", "recordsCount: recCount", "version: DSH_VERSION",
                "pickerOpen: pickerOpen", "recordsOpen: recordsOpen", "verOpen: verOpen"):
        assert key in child, key
    assert "runStatText" not in DSH
    # 强校验 origin + source
    assert "if (ev.origin !== location.origin || ev.source !== window.parent) { return; }" in DSH
    assert "if (ev.origin !== location.origin) { return; }" in PRAC
    assert "if (!w || ev.source !== w) { return; }" in PRAC
    # 触发时机：iframe load / mq / resize / visualViewport
    for trig in ("fr.addEventListener('load'", "mqWide.addEventListener('change'", "window.addEventListener('resize'",
                 "window.visualViewport.addEventListener('resize'"):
        assert trig in PRAC, trig
    # 停靠 CSS 与回落（无宿主不写 cz-top-docked）
    assert "'html.cz-top-docked #pkTop { display: none !important; }'" in DSH
    assert "'html.cz-top-docked body { padding: 36px 0 0 !important; }'" in DSH
    assert "cd.documentElement.classList.contains('cz-top-docked') ? 36 : 48" in DSH
    assert "if (window.parent === window) { return; }" in DSH
    # 弹层左锚 + 不抬 z-index（不带 z-index 声明）
    assert "pop.style.left = 'calc(var(--cz-sidebar-w,0px) + 12px)';" in DSH
    assert "els.pop.style.left = 'calc(var(--cz-sidebar-w,0px) + 12px)';" in DSH
    assert "vh - h - 12 - safeB" in DSH
    assert "calc(16px + var(--cz-safe-bottom, 0px))" in DSH
    # 切停靠/切侧栏展开收起关闭 picker/ver
    assert "__r13ClosePops();" in DSH
    # 顶栏动作分发
    for a in ("action === 'picker'", "action === 'ver'", "action === 'records'", "action === 'theme'", "action === 'state'", "action === 'relayout'"):
        assert a in DSH, a


def test_state_labels_and_action_semantics():
    # 父侧 deck 文案与 aria
    for s in ("setText('sdkThemeLabel', '主题·' + themeLabel);",
              "setText('sdkStateLabel', m.modeLabel || (running ? '切回准备态' : '切到练习态'));",
              "state.setAttribute('aria-pressed', running ? 'true' : 'false');",
              "cards.setAttribute('aria-expanded', m.pickerOpen ? 'true' : 'false');",
              "rec.setAttribute('aria-expanded', m.recordsOpen ? 'true' : 'false');",
              "ver.setAttribute('aria-expanded', m.verOpen ? 'true' : 'false');",
              "var brand = running ? ('进行中' + (m.subjectName ? ' · ' + m.subjectName : '')) : '练习助手';",
              "dot.hidden = !(m.recordsCount > 0);"):
        assert s in PRAC, s
    # focus-visible 2px #FF6B6B
    assert ".sidebar-dsh-deck button:focus-visible { outline: 2px solid #FF6B6B; outline-offset: 2px; }" in PRAC
    # 子侧 records 走画布默认视图的 openRecordsDrawer/closeRecordsDrawer
    assert "typeof cw.openRecordsDrawer === 'function'" in DSH
    assert "typeof cw.closeRecordsDrawer === 'function'" in DSH


def test_bug1_dock_resend_bypasses_dedupe():
    # 桥接：300/1000/2200 重发必须用 pushTopDock(true) 绕过 lastSent 去重，并补 window load 重发
    assert "window.addEventListener('load', function () { pushTopDock(true); });" in PRAC
    assert "setTimeout(function () { pushTopDock(true); }, 300);" in PRAC
    assert "setTimeout(function () { pushTopDock(true); }, 1000);" in PRAC
    assert "setTimeout(function () { pushTopDock(false); }, 300);" not in PRAC
    assert "setTimeout(function () { pushTopDock(false); }, 1000);" not in PRAC
    # child 侧：canvas 未就绪时记 __r13Wanted，轮询补发（首条 dock 丢包自愈）
    child = _block(DSH, "function __r13ApplyDock(m) {", "function __r13Action")
    assert "if (!cd) {" in child and "__r13Wanted = {" in child
    assert "if (__r13Wanted && canvasDoc()) {" in DSH


def test_bug2_ver_pop_moved_out_of_hidden_pktop_and_restored():
    ver = _block(DSH, "} else if (action === 'ver') {", "} else if (action === 'records') {")
    assert "cd.documentElement.classList.contains('cz-top-docked') && cd.body && els.pop.parentNode !== cd.body" in ver
    assert "cd.body.appendChild(els.pop);" in ver
    dock = _block(DSH, "function __r13ApplyDock(m) {", "function __r13Action")
    assert "var wasDockedNow = root.classList.contains('cz-top-docked');" in dock
    assert "if (wasDockedNow && !docked) {" in dock
    assert "elsV.wrap.appendChild(elsV.pop);" in dock
    assert "['position', 'left', 'right', 'top', 'bottom']" in dock


def test_records_bar_has_no_runstat_and_expanded_buttons_tighten_padding():
    # pixel 裁决：记录条不渲染「今日累计」，sdk-rec-stat 节点/规则/字段全部删除
    assert 'id="sdkRecStat"' not in SIDE
    assert "sdk-rec-stat" not in SIDE and "sdk-rec-stat" not in PRAC
    assert "今日累计" not in _block(SIDE, 'id="dshSidebarDeck"', "<!-- footer")
    assert "setText('sdkRecStat'" not in PRAC and "runStatText" not in PRAC
    # 展开态 .sdk-btn padding 0 6px（给「切回准备态」留余量）
    exp = _block(PRAC, "body.practice-dsh-on .sidebar.expanded .sdk-btn {", "}")
    assert "padding: 0 6px; border-radius: 10px;" in exp
    # 展开态记录条宽度预算：图标16+gap8+练习记录+gap8+摘要+gap8+▾ ≤ 212 文档流内宽
    assert "grid-column: 1 / -1; order: -1; justify-content: flex-start; gap: 8px;" in PRAC


def test_r13_mustfix_p1_contracts():
    # P1-1：父页 message 监听必须放行 warm/plop（修前只放 ink/light/night → 浅色主题被丢、侧栏卡死 ink）
    skin_handler = _block(PRAC, "window.addEventListener('message', function (ev) {", "window.addEventListener('storage'")
    for s in ("ink", "light", "night", "warm", "plop"):
        assert f"m.skin !== '{s}'" in skin_handler, s
    assert "applyGlobalSkin(m.skin, { fromChild: true });" in skin_handler
    # applyGlobalSkin 仍把 ink/night 归 ink、warm/plop 归 light
    ags = _block(PRAC, "function applyGlobalSkin(skin, opt) {", "window.applyGlobalSkin = applyGlobalSkin;")
    assert "skin = (skin === 'ink' || skin === 'night') ? 'ink' : 'light';" in ags
    # P1-2：applyModuleState 必须把停靠类下传给模块 iframe（Card A srcdoc），否则 60px 守卫恒生效
    ams = _block(DSH, "function applyModuleState(f) {", "applyLayoutMode(f);")
    assert "d.documentElement.classList.toggle('cz-top-docked', !!(typeof __r13Dock !== 'undefined' && __r13Dock && __r13Dock.docked));" in ams
    dock = _block(DSH, "function __r13ApplyDock(m) {", "function __r13Action")
    # 停靠变化必须先重刷模块类，再重排几何（顺序断言）
    i_mod = dock.find("applyModuleState(modFrames[mf])")
    i_geo = dock.find("updateCardSlotGeometry(cd); } catch (e1)")
    assert i_mod != -1 and i_geo != -1 and i_mod < i_geo
    # R14 回收量：<=600 档 exposedCap 48 / prepExtra 16 / minPrepExposedH 64 / panelPtGap 4（74px 数字 + 90px 双行票卡下
    # 1133×650 panel.h=289.2、knob→pill 18.4、grille→diag 15.4）
    cap = _block(DSH, "var exposedCap = 96, prepExtra = 34, panelPtGap = 16;", "/* 露出带")
    assert "exposedCap = 48; prepExtra = 16; minPrepExposedH = 64; panelPtGap = 4; shortTicket = true;" in cap
    assert "exposedCap = 44" not in cap
    assert "prepExtra = 4" not in cap
    # 未停靠 60px 安全网仍在（未停靠 czH<601 时 html.cz-top-docked 为 false）
    assert "html:not(.cz-top-docked).cz-mod-a:not(.cz-feed) .dash .readout-line { --readout-digits-h: 60px !important; }" in DSH
    # P1-3 / bug3：外部点击关闭必须同时排除 pop 内部与 wrap，并走跨文档 capture 守卫
    close_fn = _block(DSH, "function __verPopCloseOnOutside(ev) {", "function __verPopOnKey(ev) {")
    assert "if (els.pop.contains(t) || els.wrap.contains(t)) { return; }" in close_fn
    assert "setBuildBadgeOpen(false);" in close_fn


def test_bug3_ver_pop_guards_span_parent_canvas_modules_and_clear_on_close():
    # 打开时枚举 parent / 本页 / canvas / 每个 module iframe，capture+passive 挂 pointerdown/mousedown/touchstart + keydown
    bind = _block(DSH, "function __verPopBindDoc(doc) {", "function setBuildBadgeOpen(open) {")
    assert "['pointerdown', 'mousedown', 'touchstart'].forEach" in bind
    assert "var ptrOpts = { capture: true, passive: true };" in bind
    assert "doc.addEventListener(type, __verPopCloseOnOutside, ptrOpts);" in bind
    assert "doc.addEventListener('keydown', __verPopOnKey, { capture: true });" in bind
    assert "if (dedupe)" in bind or "__verPopGuardDocs[i] === doc" in bind
    binda = _block(DSH, "function __verPopBindGuards() {", "function setBuildBadgeOpen(open) {")
    assert "__verPopBindDoc(document);" in binda
    assert "__verPopBindDoc(window.parent.document)" in binda
    assert "cd.querySelectorAll('.cz-mod > iframe')" in binda
    assert "__verPopBindDoc(mfs[mi].contentDocument)" in binda
    # 关闭时全部移除（含 docked true→false 走 setBuildBadgeOpen(false)）
    clear = _block(DSH, "function __verPopClearGuards() {", "function __verPopCloseOnOutside(ev) {")
    assert "g.t.removeEventListener(g.type, g.fn, g.opts);" in clear
    assert "__verPopGuards = [];" in clear and "__verPopGuardDocs = [];" in clear
    sbo = _block(DSH, "function setBuildBadgeOpen(open) {", "/* 弹层跟着角标走")
    assert "if (open) { positionBuildBadge(); __verPopBindGuards(); }" in sbo
    assert "else { __verPopClearGuards(); }" in sbo
    # 白名单：弹层内部/wrap/#sdkVerBtn/#pkVer 不触发外部关闭（避免先关又开）
    assert "t.closest('#sdkVerBtn')" in close_fn_of(DSH)
    assert "t.closest('#pkVer')" in close_fn_of(DSH)
    # Escape 跨文档 keydown capture
    key = _block(DSH, "function __verPopOnKey(ev) {", "function __verPopBindDoc(doc) {")
    assert "ev.key === 'Escape' || ev.key === 'Esc'" in key and "setBuildBadgeOpen(false);" in key
    # 旧的 canvasDoc 单文档 click/keydown 监听已移除（否则停靠态永不命中）
    wbb = _block(DSH, "function wireBuildBadge() {", "function loadBuildInfo()")
    assert "canvasDoc().addEventListener('keydown'" not in wbb
    assert "canvasDoc().addEventListener('click'" not in wbb


def close_fn_of(src):
    return _block(src, "function __verPopCloseOnOutside(ev) {", "function __verPopOnKey(ev) {")



def test_r14_ticket_head_double_row_and_run_state():
    # HTML：Row 2 双钮进票卡头
    for token in ('id="pkTicketMeta"', 'id="pkTicketYesterdayBtn"', 'id="pkTicketYesterdayTxt"',
                  'id="pkTicketBpmBtn"', 'id="pkTicketBpmRead"'):
        assert token in DSH, token
    assert '<span class="pk-np-bpm-lbl">速度</span>' in DSH
    # 互斥门控：非槽位默认隐藏，槽位挂载才显示
    assert ".pk-np-meta { display: none; }" in DSH
    assert '#pkPunchSlotWrap[data-hole="1"] #czTicketStage .pk-np-meta {' in DSH
    meta = _block(DSH, '#pkPunchSlotWrap[data-hole="1"] #czTicketStage .pk-np-meta {', "}")
    assert "display: flex;" in meta and "border-top: 1px dashed var(--dash-ink-a12);" in meta and "margin: 0 -14px;" in meta
    short = _block(DSH, '#pkPunchSlotWrap[data-hole="1"] #czTicketStage.is-short-ticket .pk-np-meta {', "}")
    assert "margin: 0 -12px;" in short
    # 昨日钮本体不得 overflow:hidden（自剪 ::after）；省略号只挂内层 .pk-np-yest-txt
    yest_btn = _block(DSH, '#pkPunchSlotWrap[data-hole="1"] #czTicketStage .pk-np-yest {', "}")
    assert "overflow: visible;" in yest_btn and "overflow: hidden" not in yest_btn
    yest_txt = _block(DSH, '#pkPunchSlotWrap[data-hole="1"] #czTicketStage .pk-np-yest-txt {', "}")
    assert "text-overflow: ellipsis;" in yest_txt and "overflow: hidden;" in yest_txt
    # 对称偏置 44px 热区（实测 WebKit elementFromPoint 五点全命中 + 零重叠）
    hint_after = _block(DSH, '#pkPunchSlotWrap[data-hole="1"] #czTicketStage #pkExposedHint::after {', "}")
    assert "inset: -10px -9px -6px -9px;" in hint_after
    # P1-5 微调：650 short 档 hint 22.5..66.5（高 44），Row2 上沿下移后给 0.42px 亚像素余量
    hint_short = _block(DSH, '#pkPunchSlotWrap[data-hole="1"] #czTicketStage.is-short-ticket #pkExposedHint::after {', "}")
    assert "inset: -10px -9px -6px -9px;" in hint_short
    yest_after = _block(DSH, '#pkPunchSlotWrap[data-hole="1"] #czTicketStage .pk-np-yest::after {', "}")
    assert "inset: -8px -6px -8px -6px;" in yest_after
    bpm_css = _block(DSH, '#pkPunchSlotWrap[data-hole="1"] #czTicketStage .pk-np-bpm {', "}")
    assert "border: 1px solid var(--dash-vermilion-line);" in bpm_css and "overflow: visible;" in bpm_css
    bpm_after = _block(DSH, '#pkPunchSlotWrap[data-hole="1"] #czTicketStage .pk-np-bpm::after {', "}")
    assert "inset: -8.2px -6px -10.2px -6px;" in bpm_after
    assert "inset: -7.7px -6px -8.3px -6px;" in DSH
    assert DSH.count("inset: -8.2px -6px -10.2px -6px;") >= 2
    # 运行态：display:contents 复用同一枚 #pkTicketBpmBtn 并入 46px 单行；只隐藏昨日与「速度」标签
    assert "#practiceStage.stage-running:not(.cz-ticket-exit) #pkPunchSlotWrap[data-hole=\"1\"] #czTicketStage .pk-np-meta," in DSH
    run = _block(DSH, '/* 运行态：只隐藏「昨日」', ".pk-card-body-masked {")
    assert "display: contents !important;" in run
    assert "#pkTicketYesterdayBtn" in run and ".pk-np-bpm-lbl" in run
    assert "inset: -11px -4px -9px -4px;" in run
    assert "inset: -11px -10px -9px -2px;" in run
    # P1-4：run 箭头实宽 32 + ::after 左右 12 → 44px
    assert "min-width: 32px !important;" in run
    assert "justify-content: center !important;" in run
    # 长标题单行省略 + >9 字降 20px
    title = _block(DSH, '#pkPunchSlotWrap[data-hole="1"] .pk-exposed-title {', "}")
    assert "white-space: nowrap !important;" in title and "text-overflow: ellipsis !important;" in title
    assert "#pkPunchSlotWrap[data-hole=\"1\"] .pk-exposed-title.is-long-title {" in DSH
    assert "font-size: 20px !important;" in DSH
    assert "exposedNameEl.classList.toggle('is-long-title', exposedName.length > 9);" in DSH


def test_r14_ticket_events_and_card_a_mirror():
    rail = _block(DSH, "function initRunRailCard() {", "const overlay = cd.getElementById('czCardOverlay');")
    assert "ev.target.closest('#pkTicketYesterdayBtn, #pkTicketBpmBtn')" in rail
    assert "if (metaAct.id === 'pkTicketYesterdayBtn')" in rail
    assert "openSubjectStatsModal()" in rail and "openTempoModal(curBpm, curNote)" in rail
    assert "ev.stopPropagation();" in rail
    # Card A 单向镜像 syncTicketMeta：读 Card A 原值写票卡头 #pkTicketBpmRead / #pkTicketYesterdayTxt 与 aria
    sync = _block(DSH, "function syncTicketMeta() {", "window.syncTicketMeta = syncTicketMeta;")
    assert "pdoc.getElementById('pkTicketBpmRead')" in sync
    assert "br.textContent = bpmText;" in sync
    assert "pdoc.getElementById('pkTicketYesterdayBtn')" in sync
    assert "pdoc.getElementById('pkTicketYesterdayTxt')" in sync
    assert "ybtn.setAttribute('aria-hidden', 'true');" in sync
    assert "ybtn.setAttribute('aria-hidden', 'false');" in sync
    assert "bb.setAttribute('aria-label', '设置节拍音符与速度，当前 ' + bpmText);" in sync
    # 三个触发点都接上镜像；无历史(<=0)隐藏占位不塌陷
    ub = _block(DSH, "function updateBpmDisplay() {", "function syncTicketMeta() {")
    assert "syncTicketMeta();" in ub
    assert "if (snapshotBpm === null) {\n      updateBpmDisplay();\n    }\n    syncTicketMeta();" in DSH
    uy = _block(DSH, "function updateYesterdaySubjBtn(targetCur) {", "window.updateYesterdaySubjBtn = updateYesterdaySubjBtn;")
    # P1-1：恢复原语义，有科目即显示「昨天练了 0.0分」；不得再有 totalSec<=0 隐藏分支
    assert "if (totalSec <= 0)" not in uy
    assert "var mins = (totalSec / 60).toFixed(1);" in uy
    assert "syncTicketMeta();" in uy
    assert uy.count("syncTicketMeta();") >= 2


def test_r14_panel_compaction_and_grille_58():
    assert "'html.cz-fill.cz-mod-a .dash .panel > .status:empty { display: none !important; }'," in DSH
    assert "'html.cz-fill.cz-mod-a .panel-foot { display: none !important; }'," in DSH
    assert "'@container dash (max-height: 760px) {'," in DSH
    assert "'  html.cz-fill.cz-mod-a:not(.cz-land):not(.cz-feed) .dash .panel { flex: 0 0 auto !important; min-height: 0 !important; padding-bottom: 46px !important; }'," in DSH
    # P1-2：681..760 档覆盖历史 margin:0 0 -28px，避免 chips 压拱顶
    assert "'  html.cz-fill.cz-mod-a:not(.cz-land):not(.cz-feed) .dash .panel-main { margin-bottom: 0 !important; }'," in DSH
    assert "'  html.cz-fill.cz-mod-a:not(.cz-land):not(.cz-feed) .dash .deck.transport#transport { margin-top: auto !important; margin-bottom: auto !important; padding: 6px 0 !important; }'," in DSH
    assert "'@container dash (max-height: 600px) {'," in DSH
    assert "'  html.cz-fill.cz-mod-a:not(.cz-land):not(.cz-feed) .dash .panel { padding-bottom: 36px !important; }'," in DSH
    assert "'@container dash (min-height: 761px) {'," in DSH
    assert "'  html.cz-fill.cz-mod-a:not(.cz-feed) .transport-main .grille-6x8 { width: 58px !important; height: 58px !important; }'," in DSH
    # 575 档停靠态行距不再压到 3px
    assert "'  html.cz-fill.cz-mod-a:not(.cz-feed) .dash .panel-main { row-gap: 6px !important; gap: 6px !important; }'," in DSH
    assert "row-gap: 3px !important" not in DSH


def test_r14_sidebar_theme_button_is_two_state_but_canvas_keeps_five_themes():
    # 画布 5 套主题能力保留（不删全局数组）
    assert "window.__diziThemeIds = ['light', 'ink', 'warm', 'night', 'plop'];" in DSH
    # 侧栏 #sdkThemeBtn 只循环浅银/深墨两档；warm/night/plop 当前态点击跳合理档
    act = _block(DSH, "} else if (action === 'theme') {", "} else if (action === 'state') {")
    assert "var nextSkin = (curSkin === 'ink' || curSkin === 'night') ? 'light' : 'ink';" in act
    assert "setSkin(nextSkin);" in act
    assert "window.__diziThemeIds ||" not in act and "ids[" not in act



def test_r15_sidebar_float_passthrough_and_card_shadow():
    # A. 宿主 >=1100：侧栏浮层，不再用 calc(64/240) 缩 iframe；轻右缘阴影（light + ink）
    seg = _block(PRAC, "@media (min-width: 1100px) {\n      body.has-sidebar.practice-dsh-on {", "}")
    assert "calc(64px" not in seg and "calc(240px" not in seg
    assert "box-shadow: 1px 0 0 rgba(44, 62, 80, 0.08), 8px 0 24px -12px rgba(44, 62, 80, 0.18);" in PRAC
    assert 'html[data-skin="ink"] body.practice-dsh-on .sidebar {' in PRAC
    assert "box-shadow: 1px 0 0 rgba(255, 255, 255, 0.14), 8px 0 24px -12px rgba(0, 0, 0, 0.70);" in PRAC
    # agy P2-1：>=1100 的 practice-dsh-on 侧栏本体吃 safe-area-left（基础规则/窄屏不动）
    assert "width: calc(64px + env(safe-area-inset-left, 0px));" in PRAC
    assert "padding-left: env(safe-area-inset-left, 0px);" in PRAC
    assert "body.practice-dsh-on .sidebar.expanded {\n        width: calc(240px + env(safe-area-inset-left, 0px));" in PRAC
    assert "width: calc(64px" not in SIDE and "width: calc(240px" not in SIDE
    # 父页 pushTopDock 下发 sidebarW（目标宽，非过渡期 rect）
    assert "var sidebarW = (docked && mqWide.matches) ? ((expanded ? 240 : 64) + safeLeft()) : 0;" in PRAC
    assert "sidebarW: sidebarW" in PRAC
    # 子页 __r13ApplyDock：写 --cz-sidebar-w；变化算 changed；重排前记页、重排后 stageGoPage(prev,false)
    dock = _block(DSH, "function __r13ApplyDock(m) {", "function __r13Action(action, anchorY) {")
    assert "var __r13Dock = { docked: false, expanded: false, safeBottom: 0, sidebarW: 0 };" in DSH
    assert "root.style.setProperty('--cz-sidebar-w', sidebarPx);" in dock
    assert "(__r13Dock.sidebarW !== sidebarW) || (docked && expanded !== __r13Dock.expanded)" in dock
    assert "stagePrevPage = stagePageNow(stPre);" in dock
    assert "stageGoPage(stPost, stagePrevPage, false);" in dock
    assert "__r13Dock.sidebarW = sidebarW;" in dock
    # B. 停靠画布：body 左右 0；combo padding-left 吃 --cz-sidebar-w + 16；dots padding-left +6
    assert "'html.cz-top-docked body { padding: 36px 0 0 !important; }'" in DSH
    assert "'  html.cz-top-docked .cz-combo { padding-left: calc(var(--cz-sidebar-w,0px) + 16px) !important; padding-right: 16px !important; }'" in DSH
    assert "'  html.cz-top-docked .cz-pagedots { padding-left: calc(var(--cz-sidebar-w,0px) + 6px) !important; }'" in DSH
    # pixel R1：与侧栏 240ms 动画同步的 padding-left transition（!important 覆盖 all 0s）
    assert "'  html.cz-top-docked .cz-combo { transition: padding-left 240ms cubic-bezier(0.16, 1, 0.3, 1) !important; }'" in DSH
    assert "'  html.cz-top-docked .cz-pagedots { transition: padding-left 240ms cubic-bezier(0.16, 1, 0.3, 1) !important; }'" in DSH
    assert "margin-left: calc(-1 * var(--cz-sidebar-w" not in DSH
    # comboAvailWidth 保持原公式（docW 仍取 body.clientWidth）
    assert "var docW = (cd.body && cd.body.clientWidth)" in DSH
    # picker / version 弹层避开侧栏
    assert DSH.count("style.left = 'calc(var(--cz-sidebar-w,0px) + 12px)'") >= 2
    # C. 阴影不用 mask；底带重排 30 + 14；computeWideCardH 多页 bottomGap=30/dotsH=14
    cz = _block(DSH, "window.__CZ_CSS = [", "];")
    assert "mask-image" not in cz and "overflow-y: clip" not in cz
    assert "#practiceStage.has-dots .cz-combo { padding-bottom: 30px !important; }" in DSH
    assert "#practiceStage.has-dots { --dots-h: 14px; }" in DSH
    assert "margin: -30px auto 0;" in DSH
    assert "var bottomGap = multiPage ? 30 + (parseFloat(bodyCS.paddingBottom) || 0) :" in DSH and "var dotsH = multiPage ? 14 : 0;" in DSH
    # 阴影 Y7 blur16 spread-6（向下延展 17 < 单页 18 / 多页 30）；warm/night 自有颜色；plop 保留
    # 四个主题各自带 1px 接触阴影层 + Y7/B16/S-6 远影层
    assert "--cz-card-shadow:0 1px 2px rgba(44, 62, 80, 0.10), 0 7px 16px -6px rgba(44, 62, 80, 0.28);" in DSH
    assert "--cz-card-shadow:0 1px 2px rgba(0, 0, 0, 0.35), 0 7px 16px -6px rgba(0, 0, 0, 0.55);" in DSH
    assert "--cz-card-shadow:0 1px 2px rgba(63, 42, 34, 0.10), 0 7px 16px -6px rgba(63, 42, 34, 0.20);" in DSH
    assert "--cz-card-shadow:0 1px 2px rgba(0, 0, 0, 0.34), 0 7px 16px -6px rgba(0, 0, 0, 0.48);" in DSH
    assert "--cz-card-shadow:4px 5px 0 -1px rgba(18,36,120,0.22), 0 0 0 1px rgba(18,36,120,0.10);" in DSH
    assert "--cz-card-shadow:0 12px 26px" not in DSH
    # 版本随 A 卡光盘层抬到 v3.74，爪根裁切跟随金框后 v3.75，圆角内弧裁切 v3.76，火星/底栏微调 v3.77，面板垂直补偿两档全态 v3.78
    assert "var DSH_VERSION = 'v3.78';" in DSH


def test_r12_contracts_preserved():
    # R12 顶栏 44px 热区与 20px 行距不动
    assert "inset: -10px -4px" in DSH
    assert "gap: 20px 8px" in DSH
    assert "#pkTop { margin-bottom: 20px !important; }" in DSH
