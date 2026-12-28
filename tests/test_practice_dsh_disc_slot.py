"""A 卡光盘层只加金框/光盘/卡槽/龙爪/火星（+ 顶部信息条与三套 slot），不替换生产控件。"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DSH = (ROOT / "src/kid_app/templates/practice-dsh.html").read_text(encoding="utf-8")
JS = (ROOT / "src/kid_app/static/practice-dsh-assets/disc/disc-slot.js").read_text(encoding="utf-8")
CSS = (ROOT / "src/kid_app/static/practice-dsh-assets/disc/disc-slot.css").read_text(encoding="utf-8")
PAW = ROOT / "src/kid_app/static/practice-dsh-assets/paws"


def _a_card():
    start = DSH.index('<html lang="zh-CN" class="cz-mod-a">')
    end = DSH.index('</html>', start)
    return DSH[start:end]


def test_disc_layer_is_linked_from_a_card_only():
    card = _a_card()
    assert 'practice-dsh-assets/disc/disc-slot.css?v={{ dsh_v }}' in card
    assert 'practice-dsh-assets/disc/disc-slot.js?v={{ dsh_v }}' in card
    assert "window.__DSH_ASSET_V" in card
    assert DSH.count("disc-slot.js") == 1


def test_version_bumped_and_host_geometry_untouched():
    assert "var DSH_VERSION = 'v3.76';" in DSH
    assert "html.cz-top-docked body { padding: 36px 0 0 !important; }" in DSH
    assert "--cz-card-shadow:0 1px 2px rgba(44, 62, 80, 0.10), 0 7px 16px -6px rgba(44, 62, 80, 0.28);" in DSH


def test_old_slot_and_production_controls_stay():
    card = _a_card()
    assert 'id="czTicketStage"' in DSH
    assert "dash-integrated-slot" in DSH
    assert 'class="knob"' in card
    assert "ruler-production.css" in card
    assert "ruler-production.js" in card
    assert "dial-knob" not in CSS
    assert ".knob" not in CSS


def test_disc_contract_tokens():
    assert "panelW * 0.8" in JS
    assert "PREP_EXPOSE = 0.50" in JS
    assert "RUN_EXPOSE = 0.30" in JS
    assert "#C9923A" in CSS
    assert "dsh-gold-rim" in CSS
    assert "dsh-slot-seam" in CSS
    for name in (
        "paw-dragon-front-sm.png",
        "paw-dragon-front-md.png",
        "paw-dragon-front-lg.png",
        "paw-dragon-front-xl.png",
        "paw-dragon-back-sm.png",
        "paw-dragon-back-md.png",
        "paw-dragon-back-lg.png",
        "paw-dragon-back-xl.png",
    ):
        assert (PAW / name).is_file()
        assert name in JS


def test_paw_clip_restored_and_root_anchor_matches_demo():
    # CSS：左右沿金框内缘竖直切平（与金框厚度联动）；顶边按盘径放开（-0.70·D）；后爪底边不超咬合线；前爪显式声明
    assert "--hall-stroke: 2px;" in CSS
    assert "--hall-rim: var(--hall-stroke);" in CSS
    assert "--paw-clip-x: var(--hall-rim);" in CSS
    assert "--paw-clip-x: 8px;" not in CSS
    assert "padding: var(--hall-stroke);" in CSS
    top = "clip-path: inset(calc(var(--d) * -0.70) var(--paw-clip-x) 0px var(--paw-clip-x));"
    assert top in CSS
    assert "clip-path: inset(calc(var(--d) * -0.70) var(--paw-clip-x) calc(100% - var(--hall-seam)) var(--paw-clip-x));" in CSS
    m = re.search(r"\.dsh-paw-front\s*\{([^}]*)\}", CSS)
    assert m and "clip-path: inset(calc(var(--d) * -0.70)" in m.group(1)
    assert "-180px" not in CSS
    # JS：实测根锚 0.100 / thumbTip；pivot 取卡片外缘；待命张角无 /0.72；死代码删除
    assert "root: { x: 0.100, y: 0.790 }" in JS
    assert "thumbTip: { x: 0.7100, y: 0.8155 }" in JS
    assert "var pivot = { x: flip ? modW : 0, y: seam + Math.round(d * 0.12) };" in JS
    assert "var rot = rotGrip + (flip ? 10 : -10) * (1 - t);" in JS
    assert "/ 0.72" not in JS
    assert "pawPivot" not in JS
    assert "var RIM = 8;" not in JS


def test_seam_measures_panel_top_edge():
    assert "panelTopLine" in JS
    assert "panel.getBoundingClientRect()" in JS
    assert "querySelector('.dash-session" not in JS
    assert "contentLine" not in JS


def test_static_bar_and_production_entries():
    assert "dsh-static-bar" in JS
    assert "未选择科目" in JS
    assert "openFolio" in JS
    assert "openCardOverlay" in JS
    assert "选一首" in JS and "换一首" in JS
    assert "is-hidden" in JS
    assert ".dsh-static-bar" in CSS
    assert ".dsh-swap-btn.is-hidden" in CSS
    # 只放开 A 卡 disc 模式下的 .panel-foot（A 卡 iframe 内注入覆盖）
    assert "dsh-panel-foot-css" in JS
    assert "html.cz-fill.cz-mod-a .dash .panel-foot{display:block!important;}" in JS


def test_disc_hit_covers_visible_arc():
    m = re.search(r"\.dsh-disc-hit\s*\{([^}]*)\}", CSS)
    assert m, "missing .dsh-disc-hit block"
    block = m.group(1)
    assert "left: 50%;" in block
    assert "bottom: 0;" in block
    assert "width: var(--d);" in block
    assert "height: calc(var(--d) * 0.50);" in block
    assert "border-radius: 999px 999px 0 0;" in block
    assert 'data-mode="run"' in CSS and "height: calc(var(--d) * 0.30);" in CSS
    # 命中区挂 bay 直接子级，不再挂 .dsh-disc-move 内
    assert "bay.appendChild(hit);" in JS
    assert "move.appendChild(hit);" not in JS


def test_locked_guide_has_visible_target():
    start = DSH.index("window.__CZ_GUIDE_SRC")
    seg = DSH[start:start + 2500]
    assert seg.count('.cz-mod.has-disc-slot[data-mod="A"]') >= 2
    assert "win.openFolio()" in seg


def test_lift_stage_clamped_and_single_page_overflow_visible():
    # v05：多页 .is-hscroll 上抬上限 = body paddingTop（36px），不再拿 A 卡顶距当余量
    assert "Math.min(need, stageRoom)" in JS
    assert "Math.min(need, room)" not in JS
    assert "getComputedStyle(parentDoc.body).paddingTop" in JS
    assert "stage.style.removeProperty('overflow')" in JS
    assert "st.style.removeProperty('overflow')" in JS
    assert "is-hscroll" in JS
    assert "overflow', 'visible'" in JS
    assert "-gutter" not in JS
    assert "margin-top', (-gutter)" not in JS


def test_three_slot_schemes():
    assert "SLOTS = ['hall-parts', 'visor-glass', 'blade-slot']" in JS
    assert "setSlot" in JS
    assert "data-slot" in JS
    for token in ("dsh-slot-back--visor", "dsh-vb-cavity", "dsh-vf-hood", "dsh-vf-lip",
                  "dsh-vf-hinge", "dsh-vf-grip", "dsh-bb-slit", "dsh-bb-edge", "dsh-bf-lip"):
        assert token in JS, token
    for token in (".dsh-vf-hood", ".dsh-vf-lip", ".dsh-vf-hinge", ".dsh-vf-grip",
                  ".dsh-bb-slit", ".dsh-bb-edge", ".dsh-bf-lip"):
        assert token in CSS, token
    # 非殿堂槽位隐藏金框 / 龙爪 / 火星
    for slot in ("visor-glass", "blade-slot"):
        assert ('[data-slot="%s"] .dsh-gold-rim' % slot) in CSS
        assert ('[data-slot="%s"] .dsh-paw-clip' % slot) in CSS
        assert ('[data-slot="%s"] .dsh-spark' % slot) in CSS


def test_sparks_pad_matches_css_and_timeline_resets():
    assert "Math.round(metrics.d * 0.60)" in JS
    assert "setTransform(dpr, 0, 0, dpr, 0, pad * dpr)" in JS
    assert "spawnFork" in JS
    assert "232,93,4" in JS and "244,140,6" in JS and "255,253,240" in JS
    assert "'lighter'" in JS
    assert "onComplete: function () { insertTl = null; }" in JS
    assert "onComplete: function () { ejectTl = null; }" in JS


PRACTICE = (ROOT / "src/kid_app/templates/practice.html").read_text(encoding="utf-8")


def test_panel_padding_top_and_layout_arc_rerun():
    assert "html.cz-fill.cz-mod-a .dash .panel{padding-top:12px!important;}" in JS
    assert "window.layoutArc" in JS
    assert "dispatchEvent(new Event('resize'))" in JS


def test_slot_front_at_seam_and_lips_follow_disc():
    assert ".dsh-slot-front {\n  top: var(--hall-seam);\n  height: 24px;" in CSS
    assert "width: calc(var(--d) + 28px);" in CSS
    assert "width: calc(var(--d) + 18px);" in CSS
    assert "#F7E7B4 0%" in CSS and "#7A5424 100%" in CSS
    assert "radial-gradient(circle at 35% 35%, #FFF6D4, #C9A24A 45%, #6E4A1E 78%)" in CSS
    assert "left: calc(50% - (var(--d) + 18px) / 2 - 8px);" in CSS
    assert "right: calc(50% - (var(--d) + 18px) / 2 - 8px);" in CSS
    assert "- 44px" not in CSS


def test_stage_margin_single_owner_in_disc_mode():
    i = DSH.index("P1-3：disc 模式")
    seg = DSH[i:i + 1200]
    assert "var hasDiscSlot = !!cd.querySelector('.cz-mod.has-disc-slot');" in seg
    assert "!stageEl.classList.contains('is-hscroll')" in seg
    assert "stageEl.style.setProperty('margin-top', (-gutter)" in seg


def test_static_bar_same_doc_and_mode_colors():
    assert "el(document, 'div', 'dsh-static-bar')" in JS
    assert "staticBar.setAttribute('data-mode'" in JS
    for c in ("#27B26B", "#D6922F", "#8A95A2"):
        assert c in CSS


def test_sparks_follow_timescale_and_narrow_drawer_closes():
    assert "spinTween.timeScale()" in JS
    assert "spinScale = liveSpinScale();" in JS
    assert "(max-width: 1099px)" in PRACTICE
    assert "sb.classList.remove('mobile-open', 'expanded');" in PRACTICE


def test_plan_d_two_card_a_max_width_and_drop():
    # 方案 D：仅 2 卡组合（combo=1/2）A 卡舒适宽上限 420 / 矮屏 400，440 feed 保持全宽
    assert "var DSH_A_MAX_W = 420;" in DSH
    assert "var DSH_A_MAX_W_SHORT = 400;" in DSH
    assert "var DSH_A_MAX_W_CAP_VH = 700;" in DSH
    assert "function dshPlanD()" in DSH
    # D-All v05：不再限 combo 1/2，仅排除无 A 的组合
    assert "if (c === 'off' || c === '0') { return null; }" in DSH
    assert "if (c !== '1' && c !== '2') { return null; }" not in DSH
    assert "if (colP && !colP.querySelector('.cz-mod[data-mod=\"A\"]')) { return null; }" in DSH
    assert "maxW: wide ? (vh < DSH_A_MAX_W_CAP_VH ? DSH_A_MAX_W_SHORT : DSH_A_MAX_W) : 0" in DSH
    # 上限必须在 fitWideCombo 里生效；多页含 A 页走 layoutRowCappedA
    assert "it.max = Math.max(it.min, Math.min(it.max, planD.maxW));" in DSH
    assert "function layoutRowCappedA(page, budget, planD, isMultiPage)" in DSH
    assert "var pageRes = layoutRowCappedA(page, budget, planD, true);" in DSH
    assert "margins[page.length - 1] = [0, diff];" in DSH
    assert "if (planD && planD.wide && items.length === 2) {" in DSH
    assert "marginsRow[0][0] = Math.floor(spare / 2);" in DSH
    # D 保持原公式 0.8 × panelW，不写死
    assert "var D = 0.8 * panelW;" in DSH
    assert "function applyPlanD(H)" in DSH
    assert "applyPlanD(Math.round(H))" in DSH
    assert "applyPlanD(null)" in DSH
    assert "dash.style.setProperty('margin-top'" in DSH


def test_plan_d_v04_fixes():
    # P0-1：combo=1/2（v05 起全部含 A 组合）都走 cz-land 紧凑旋钮
    assert "var land = !!dshPlanD() && f.dataset.mod === 'A' && !feed && f.id !== 'czPopFrame';" in DSH
    # P0-2：矮卡容器查询收紧读数/胶囊（v05 追加 <=450 一档给 A_h=460）
    assert "@container dash (max-height: 500px)" in JS
    assert "--readout-digits-h:56px!important" in JS
    assert ".readout-unit{font-size:28px!important;}" in JS
    assert ".panel-main{row-gap:4px!important;gap:4px!important;}" in JS
    assert ".dash-session-chips{height:32px!important;padding-top:6px!important;box-sizing:border-box!important;}" in JS
    assert "@container dash (max-height: 450px)" in JS
    assert "--readout-digits-h:48px!important" in JS
    assert ".dash-session-chips{height:28px!important;padding-top:4px!important;}" in JS
    # P0-3：feed 窄档 >480 给 A 卡限宽 460 居中（写在 sizeFeedCard 之后压住 maxWidth 回写）
    assert "var feedCapA = !!(dshPlanD() && cd.documentElement.clientWidth > 480);" in DSH
    assert "n.style.setProperty('max-width', '460px', 'important');" in DSH
    i = DSH.index("n.style.setProperty('max-width', '460px', 'important');")
    j = DSH.index("heights[n.dataset.mod || ''] = sizeFeedCard(n);", DSH.index("function applyComboSizesNarrow"))
    assert i > j, "460 上限必须写在 sizeFeedCard 之后"
    # P1-1：静态条左右内缩 22px
    assert "padding: 2px 22px 4px;" in CSS
    # v05：liftStage 多页 .is-hscroll 上抬上限 = body 顶内边距（不再拿 A 卡顶距当余量）
    assert "var stageRoom = 36;" in JS
    assert "phtml" not in JS and "pwin.getComputedStyle(parentDoc.body).paddingTop" in JS
    assert "var room = Math.max(0, Math.floor(hr.top / scale - 4));" not in JS
    assert "var G = Math.min(need, stageRoom);" in JS
    # feed 窄档限宽 460 仍只对 >480 生效
    assert "cd.documentElement.clientWidth > 480" in DSH


def test_bpm_moved_into_static_bar_and_rim_stroke_tokens():
    # 金框 2px：token 拆分 + 爪根裁切跟随金框厚度 + 三条 clip-path 公式不动 + 渐变/filter 不改
    assert "--hall-stroke: 2px;" in CSS
    assert "--hall-rim: var(--hall-stroke);" in CSS
    assert "--paw-clip-x: var(--hall-rim);" in CSS
    assert "padding: var(--hall-stroke);" in CSS
    assert "#C9923A 0%, #E8C56A 14%, #D4A24E 34%, #B4843A 56%, #8A5E2C 78%, #5A3E1E 100%" in CSS
    assert 'brightness(0.55) saturate(0.75)' in CSS
    assert "box-shadow" not in CSS.split(".dsh-gold-rim {")[1].split("}")[0]
    # buildStaticBar 把现有 #bpmToggleBtn 直接搬进静态条（insertBefore swap，不克隆）
    assert "var bpmBtn = document.getElementById('bpmToggleBtn');" in JS
    assert "bar.insertBefore(bpmBtn, swap)" in JS
    assert "cloneNode" not in JS.split("var bpmBtn = document.getElementById('bpmToggleBtn');")[1][:260]
    # CSS 规则 + #bpmRead 覆盖规则必须 (1,2,0) 特异性压住宿主 html.cz-feed/#bpmRead
    assert ".dsh-static-bar .metro-sound-toggle {" in CSS
    assert "margin-left: auto;" in CSS
    assert "min-height: 28px;" in CSS and "max-height: 30px;" in CSS
    assert ".dsh-static-bar .metro-sound-toggle::before { content: none; }" in CSS
    assert ".dsh-static-bar .metro-sound-toggle::after { inset: -10px 0 -8px; }" in CSS
    # audit 热区必须读 ::after 的 computed height（bpmAfter.height），不能再拿 border-box 高 + inset 相加
    assert "parseFloat(bpmAfter.height)" in DSH
    assert "bpmHitH = aH" in DSH
    assert "bpmHitH = bRectAudit.height;" in DSH
    assert "bpmHitH += -aTop" in DSH
    i_h = DSH.index("parseFloat(bpmAfter.height)")
    i_sum = DSH.index("bpmHitH += -aTop")
    assert i_h < i_sum, "::after height 必须先作为主算法，inset 相加只作回落"
    assert ".dsh-static-bar .metro-sound-toggle #bpmRead { font-size: 12.5px !important; }" in CSS
    assert ".dsh-static-bar #bpmRead" not in CSS
    assert ".dsh-static-bar .dsh-swap-btn { margin-left: 0; }" in CSS
    # evaluateAudit 新分支
    assert "bpmBtnEl.closest('.dsh-static-bar')" in DSH
    assert "A1-4 fail: bpm outside static bar" in DSH


def test_paw_clip_follows_rounded_rim_arc():
    # EGM 方案 B：动态圆角-aware clip-path（枚举 DOM 实测半径成对读取 + 金框厚度 + 短斜收口 + fallback）
    src = JS
    assert "function parseRadiusPair(str)" in src
    assert "borderTopLeftRadius" in src and "borderTopRightRadius" in src
    assert "getPropertyValue('--hall-stroke')" in src
    assert "getPropertyValue('--paw-clip-x')" in src
    assert "function buildPawClipPath(r, bottomY, W, H)" in src
    assert "var Y_CUT = -6;" in src
    assert "var seal = Math.max(qx, s + 6);" in src
    assert "return 'polygon(' + out.join(',') + ')'" in src
    assert "applyPawClip()" in src
    # 内弧半径 (rx - s, ry - s)，左右镜像
    assert "var riRx = Math.max(0, rxR - s), riRy = Math.max(0, ryR - s);" in src
    assert "var riLx = Math.max(0, rxL - s), riLy = Math.max(0, ryL - s);" in src
    # front 底到 H / back 底到咬合线 seam；圆角 token 拿不到时移除 inline 回落 CSS inset
    assert "var pFront = buildPawClipPath(r, H, W, H);" in src
    assert "var pBack = buildPawClipPath(r, metrics.seam, W, H);" in src
    # back bottomY=seam<ry 时不得折返到 x=s；只当左竖边存在时补左底角；不重复 push 弧起点
    assert "if (startYL < bottomY) push(s, bottomY);" in src
    assert "push(s, startYL)" not in src
    assert "/* 底边（back=seam，front=H） */\n    push(s, bottomY);" not in src
    assert "pawBack.style.removeProperty('clip-path');" in src
    assert "pawFront.style.removeProperty('clip-path');" in src
    # 皮肤/圆角切换观察 data-skin / style，重算不残留旧路径
    assert "function watchPawSkin()" in src
    assert "'data-skin'" in src and "applyPawClip();" in src
    # CSS inset fallback 必须还在
    assert "clip-path: inset(calc(var(--d) * -0.70) var(--paw-clip-x) 0px var(--paw-clip-x));" in CSS
    assert "clip-path: inset(calc(var(--d) * -0.70) var(--paw-clip-x) calc(100% - var(--hall-seam)) var(--paw-clip-x));" in CSS
    # 不改刚体解算 / 资产 / 锚点
    assert "var pivot = { x: flip ? modW : 0, y: seam + Math.round(d * 0.12) };" in src
    assert "root: { x: 0.100, y: 0.790 }" in src
