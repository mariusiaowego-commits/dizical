"""R12：孔阵参照图、票夹确认蒙版、下拉向下、老师要求排版、科目名不省略。"""
import subprocess
from pathlib import Path

HTML = Path("src/kid_app/templates/practice-dsh.html").read_text()


def test_grille_a_is_the_reference_dot_field_not_a_black_plate():
    assert "var RADIAL_DOTS" in HTML
    assert HTML.count("[50.00, 50.00, 18.55]") == 1
    assert 'className = \'hole is-radial\'' in HTML or 'className = "hole is-radial"' in HTML
    block = HTML.split("孔阵 A 用参照图", 1)[1].split(".hole {", 1)[0]
    assert "background: transparent" in block
    assert "translate(-50%, -50%)" in block


def test_folio_confirm_mask_has_two_actions_and_does_not_close_on_pill_click():
    assert "pk-folio-confirm-yes" in HTML
    assert "再想想" in HTML
    assert "data-folio-act=\"yes\"" in HTML
    assert "data-folio-act=\"rethink\"" in HTML
    pill = HTML.split("box.querySelectorAll('.pk-folio-session-pill')", 1)[1].split("archBox.innerHTML", 1)[0]
    assert "closeFolio()" not in pill
    assert "stageFolioDraft(" in pill
    assert "folioConfirming = false" in HTML.split("function openFolio()", 1)[1].split("function closeFolio()", 1)[0]


def test_session_menu_opens_downward_inside_the_folio():
    panel = HTML.split(".pss-panel {", 1)[1].split("}", 1)[0]
    assert "top: calc(100% + 6px)" in panel
    assert "bottom: calc(100% + 8px)" not in panel
    clamp = HTML.split("function clampList()", 1)[1].split("function openPanel()", 1)[0]
    assert "pk-folio-box" in clamp


def test_requirement_card_moves_date_and_tempo_and_draws_jianpu_dots():
    markup = HTML.split("function createCardMarkup", 1)[1].split("window.updateSubjectAssignment", 1)[0]
    assert "card-head-meta" in markup
    assert "card-title-tempo" in markup
    assert "latest-tag" in markup
    assert markup.index("card-head-meta") < markup.index("card-subject-tag")
    assert "qc-bay-lbl\">速度" not in markup
    assert "function jianpuHtml" in HTML
    assert "jianpuHtml(s)" in HTML
    esc = HTML.split("    function escHtml(v) {", 1)[1].split("    function jianpuHtml", 1)[0]
    fn = HTML.split("function jianpuHtml", 1)[1].split("function splitRequirementLines", 1)[0]
    script = "function escHtml(v) {" + esc + "function jianpuHtml" + fn + r"""
const sample = '5 | 6 | 1 \u0361 1\u0307 - - | 6\u0323';
const html = jianpuHtml(sample);
if (!html.includes('is-above') || !html.includes('is-below') || !html.includes('jp-slur')) {
  console.error(html); process.exit(1);
}
if (/[\u0300-\u036F]/.test(html)) { console.error('mark leak ' + html); process.exit(1); }
if (jianpuHtml('5 | 6').includes('jp-note')) { console.error('plain digit wrapped'); process.exit(1); }
const plain = jianpuHtml('吸气<长音>');
if (plain.includes('<长音') || !plain.includes('&lt;')) { console.error(plain); process.exit(1); }
console.log('jianpu_ok');
"""
    run = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=False)
    assert run.returncode == 0, run.stderr
    assert "jianpu_ok" in run.stdout


def test_exposed_subject_name_is_not_ellipsized():
    css = HTML.split(".pk-exposed-title {\n    font-family", 1)[1].split("}", 1)[0]
    assert "text-overflow: clip" in css
    assert "white-space: normal" in css
    assert "text-overflow: ellipsis" not in css
    injected = HTML.split("卡片露出条紧凑排版", 1)[1].split("今日练习记录小卡", 1)[0]
    assert "text-overflow: ellipsis" not in injected
    assert "white-space: normal" in injected


def test_a10_panel_has_four_centered_layers_without_cover():
    tpl = HTML.split('<template id="tpl-A">', 1)[1].split('</template>', 1)[0]
    main = tpl.split('<div class="panel-main">', 1)[1].split('<div class="panel-foot', 1)[0]
    ordered = [
        'id="dashSession"',
        'class="readout"',
        'class="ruler-wrap"',
        'id="dashSessionChips"',
    ]
    positions = [main.index(token) for token in ordered]
    assert positions == sorted(positions)
    markup = tpl.split('<script', 1)[0]
    for token in ('cover-col', 'cover-halo', 'cover-frame', 'dashCoverFrame', 'dashCoverImg'):
        assert token not in markup
    for stale in ('alignReadoutWithCover', 'alignSpeakerWithCover', 'applyCoverSize', 'slotBottomInFrame'):
        assert stale not in HTML

    panel_css = tpl.split("  .panel-main {", 1)[1].split("  .readout {", 1)[0]
    assert "display: flex; flex-direction: column" in panel_css
    assert "justify-content: center" in panel_css
    assert "gap: 12px" in panel_css
    assert "height: 178.4px" in panel_css
    assert "html.cz-feed.cz-mod-a.cz-vp440 .dash .panel-main { height: 171.3px; }" in panel_css

    session_css = tpl.split("  .dash-session {", 1)[1].split("  .dash-session-v {", 1)[0]
    assert "justify-content: center" in session_css
    assert "flex: 0 0 auto" in session_css
    assert "font-size: 16px" in session_css
    assert "font-weight: 700" in session_css
    assert "mask-image" not in session_css
    assert "-webkit-line-clamp: 1" in tpl.split("  .dash-session-v {", 1)[1].split("}", 1)[0]
    assert 'id="dashSessionText" data-empty="1">--</span>' in HTML

    readout_css = tpl.split("  .readout-line {", 1)[1].split("  .readout-unit {", 1)[0]
    assert "--readout-digits-h: 74px" in readout_css
    unit_css = tpl.split("  .readout-unit {", 1)[1].split("}", 1)[0]
    assert "font-size: 36px" in unit_css

    ruler_css = tpl.split("  .panel-main > .ruler-wrap {", 1)[1].split("}", 1)[0]
    assert "width: 100% !important" in ruler_css
    assert "max-width: none !important" in ruler_css

    chips_css = tpl.split("  .dash-session-chips {", 1)[1].split("}", 1)[0]
    assert "order: 4" in chips_css
    assert "height: 28px" in chips_css
    assert "margin: 18px 0 0" in chips_css
    run_chips = tpl.split('  .dash[data-mode="run"] .dash-session-chips,', 1)[1].split("}", 1)[0]
    assert "display: flex !important" in run_chips
    assert "visibility: hidden !important" in run_chips
    assert "pointer-events: none !important" in run_chips
    assert "margin-top: 12px" not in run_chips

    paint = HTML.split("function paintDashSessionChips", 1)[1].split("function syncRunRailCard", 1)[0]
    run_paint = paint.split("  if (isRun) {", 1)[1].split("  const active", 1)[0]
    assert "box.removeAttribute('hidden')" in run_paint
    assert "box.setAttribute('aria-hidden', 'true')" in run_paint
    assert "box.setAttribute('hidden', '')" not in run_paint
    assert paint.count("box.removeAttribute('aria-hidden')") >= 2

    scope = HTML.split("var MODULE_SCOPE = [", 1)[1].split("].join", 1)[0]
    assert "html.cz-fill.cz-mod-a.cz-feed .dash .panel-main { height: 178.4px !important;" in scope
    assert "html.cz-fill.cz-mod-a.cz-feed.cz-vp440 .dash .panel-main { height: 171.3px !important; }" in scope
    assert "html.cz-mod-a .dash .panel-main > .dash-session-chips { order: 4 !important;" in scope


def test_vp440_bpm_and_yesterday_are_clickable_through_mid_overlay():
    css = HTML.split("html.cz-vp440 #mid,", 1)[1].split("}", 1)[0]
    assert "pointer-events: none" in css
    assert "html.cz-vp440 #mid .knob" in HTML
    assert "html.cz-vp440 #mid #silverMinus" in HTML
    assert "html.cz-vp440 #mid #silverPlus" in HTML
    assert "pointer-events: auto" in HTML.split("html.cz-vp440 #mid #silverPlus", 1)[1].split("}", 1)[0]


def test_session_chips_select_in_place_without_reordering():
    order_fn = HTML.split("function orderSessionTags", 1)[1].split("function freezeSessionChipOrder", 1)[0]
    assert "unshift(activeName)" not in order_fn
    assert ".splice(at, 1)" not in order_fn
    assert "list.push(activeName)" in order_fn
    assert "SESSION_CHIP_ORDER_LOCK" in order_fn

    lock_fn = HTML.split("function freezeSessionChipOrder", 1)[1].split("function quickPickItems", 1)[0]
    assert "LAST_CHIP_ROWS.order.slice()" in lock_fn
    assert "SESSION_CHIP_ORDER_LOCK.set" in lock_fn

    paint = HTML.split("function paintDashSessionChips", 1)[1].split("function syncDashSessionChipActive", 1)[0]
    assert "listSig" in paint
    assert "rows.map(function (r) { return r.label; }).join('\\u0001')" in paint
    assert "\\u0002" not in paint
    assert "box.dataset.sig !== listSig" in paint
    assert "b.dataset.tag = row.label" in paint
    assert "focused.dataset.tag" in paint

    active_fn = HTML.split("function syncDashSessionChipActive", 1)[1].split("function syncRunRailCard", 1)[0]
    assert "classList.toggle('is-active'" in active_fn
    assert "aria-pressed" in active_fn
    assert "b.removeAttribute('tabindex')" in active_fn

    apply_fn = HTML.split("function applyExposedSession", 1)[1].split("window.applyExposedSession", 1)[0]
    assert "selectItem(cur.id, false)" not in apply_fn
    assert "applySessionTempo(content, false)" in apply_fn
    assert "updatePillSelection()" in apply_fn


def test_session_chip_active_state_is_theme_visible():
    active_css = HTML.split("  .dash-session-chip.is-active {", 1)[1].split("}", 1)[0]
    assert "--dash-vermilion-text" in active_css
    assert "--dash-accent-wash" not in active_css
    assert "background: var(--dash-surface-3)" in active_css
    assert "inset 0 -3px 0 0" in active_css
    assert ".dash-session-chip:hover:not(.is-active)" in HTML
    assert ".dash-session-chip:focus-visible" in HTML
    assert "prefers-reduced-motion: reduce" in HTML

    themes = HTML.split("window.__DIZI_THEMES = {", 1)[1].split("};\nwindow.__diziThemeIds", 1)[0]
    assert themes.count("vermilionText:") == 5
    assert "--dash-vermilion-text:' + t.vermilionText" in HTML


def test_qcard_vp440_grows_without_inner_scroll_and_paginates():
    tpl = HTML.split('<template id="tpl-Q">', 1)[1].split('</template>', 1)[0]
    rule = tpl.split("html.cz-fill.cz-feed.cz-vp440 .card-req-body {", 1)[1].split("}", 1)[0]
    assert "max-height: none !important" in rule
    assert "overflow-y: visible !important" in rule
    assert "const REQ_PAGE_MAX = 520;" in tpl
    assert "function setupReqPager(card)" in tpl
    assert "sess.dataset.continued = '1'" in tpl
    assert "function showReqPage(delta)" in tpl
    assert "data-req-prev" in tpl and "data-req-next" in tpl and "data-req-ind" in tpl
    # 注入表与测量兜底必须同步放开，否则 760 会被 !important 盖回来
    assert "html.cz-fill.cz-feed.cz-vp440 .card-req-body { flex: 0 0 auto !important; height: auto !important; min-height: 0 !important; max-height: none !important; overflow-y: visible !important; }" in HTML
    measure = HTML.split("function measureCardContent", 1)[1].split("var content = 0;", 1)[0]
    assert "html.classList.contains('cz-vp440')" in measure
    assert "'max-height': 'none', overflow: 'visible'" in measure
    refresh = tpl.split("function refreshDeckOverflow(root)", 1)[1].split("let overflowRaf", 1)[0]
    assert "classList.contains('cz-vp440')" in refresh
    # 换周 / 换科目时回到第 1 页
    nav = tpl.split("function navTo(targetIdx)", 1)[1].split("function navPrev()", 1)[0]
    assert nav.count("reqPage = 0;") >= 4
    upd = tpl.split("window.updateSubjectAssignment = async function", 1)[1].split("function isFeedDeck()", 1)[0]
    assert upd.count("reqPage = 0;") == 3
    # 自检 F2 在 440 断言无内滚
    audit = tpl.split("window.__czQFeedAudit = function", 1)[1].split("// 初始化", 1)[0]
    assert "bodyCs.overflowY === 'visible'" in audit
    assert "bodyCs.maxHeight === 'none'" in audit
    # 744 仍保留 760 滚动
    assert "max-height: 760px !important; overflow-y: auto !important" in HTML


def test_qcard_feed_root_hides_native_scrollbar_and_outer_scrollbar_stays_light():
    assert (
        "html.cz-fill.cz-feed.cz-qcard { height: auto !important; min-height: 0 !important; "
        "max-height: none !important; overflow: hidden !important; }"
    ) in HTML
    assert "html { scrollbar-width: thin; scrollbar-color: var(--dash-ink-a16) transparent; }" in HTML
    assert "html::-webkit-scrollbar, body::-webkit-scrollbar { width: 6px; height: 6px; }" in HTML


def test_qdeck_footer_uses_time_direction_and_centers_nav_between_buttons():
    tpl = HTML.split('<template id="tpl-Q">', 1)[1].split('</template>', 1)[0]
    markup = tpl.split("function createCardMarkup(item, index)", 1)[1].split("window.updateSubjectAssignment", 1)[0]
    assert 'id="olderBtn"' in markup and 'onclick="navNext()"' in markup
    assert 'id="newerBtn"' in markup and 'onclick="navPrev()"' in markup
    assert 'id="prevBtn"' not in markup and 'id="nextBtn"' not in markup
    assert markup.index("olderBtn") < markup.index("deckDots") < markup.index("newerBtn")
    assert "← 更早" in markup and "最新 →" in markup
    controls = tpl.split("function updateControls()", 1)[1].split("function navTo", 1)[0]
    assert "olderBtn.disabled" in controls
    assert "newerBtn.disabled" in controls
    assert "currentIndex >= lastIdx" in controls
    assert "currentIndex <= 0" in controls
    keys = tpl.split("window.addEventListener('keydown'", 1)[1].split("});", 1)[0]
    assert "e.key === 'ArrowLeft') navNext()" in keys
    assert "e.key === 'ArrowRight') navPrev()" in keys
    footer = tpl.split("  .deck-footer-bar {", 1)[1].split("}", 1)[0]
    assert "justify-content: center" in footer
    navcss = tpl.split("  .deck-nav {", 1)[1].split("}", 1)[0]
    assert "justify-content: center" in navcss
    btn = tpl.split("  .deck-btn {", 1)[1].split("}", 1)[0]
    assert "min-height: 32px" in btn
    after = tpl.split("  .deck-btn::after {", 1)[1].split("}", 1)[0]
    assert "height: 44px" in after
    feed_type = HTML.split("var FEED_TYPE_CSS = [", 1)[1].split("].join", 1)[0]
    assert "html.cz-feed .deck-btn { font-size: 13px !important; min-height: 32px !important; }" in feed_type


def test_qcard_pager_rerenders_when_viewport_class_changes():
    tpl = HTML.split('<template id="tpl-Q">', 1)[1].split('</template>', 1)[0]
    assert "function reqLayoutKey()" in tpl
    assert "cl.contains('cz-vp440')" in tpl
    obs = tpl.split("function reqLayoutKey()", 1)[1].split("function createCardMarkup", 1)[0]
    assert "new MutationObserver" in obs
    assert "attributeFilter: ['class']" in obs
    assert "window.innerWidth === pagerWidth" in obs
    pager_css = tpl.split("  .req-page-btn {", 1)[1].split("}", 1)[0]
    assert "font: " not in pager_css
    assert "font-family: inherit" in pager_css
    assert "font-size: 12px" in pager_css
    drag = tpl.split("const onPointerMove = (e) => {", 1)[1].split("const onPointerUp", 1)[0]
    assert "currentX < 0 && currentIndex < ASSIGNMENTS_DATA.length - 1" in drag
    flip = tpl.split("function bindFeedFlip(card)", 1)[1].split("function makeDeckCard", 1)[0]
    assert ".req-pager" in flip
    btn = tpl.split("  .deck-btn {", 1)[1].split("}", 1)[0]
    assert "white-space: nowrap" in btn
    audit = tpl.split("function runContractAudit()", 1)[1].split("function ", 1)[0]
    assert "ASSIGNMENTS_DATA.length > 1" in audit

def test_qcard_segment_section_uses_spine_index_card():
    """方案 03：左竖脊 + 段名—点线—速度两列，且走主题 token。"""
    css = HTML.split("  /* 方案 03 · 竖脊索引卡", 1)[1].split("  /* 正文：编号清单 */", 1)[0]
    assert ".qc-seg-card" in css and ".qc-seg-row" in css
    assert "color-mix(in srgb, var(--dash-text) 16%, transparent)" in css
    spine = HTML.split("  .qc-seg-spine {", 1)[1].split("}", 1)[0]
    assert "flex: 0 0 26px" in spine
    assert "writing-mode: vertical-rl" in spine
    assert "text-orientation: upright" in spine
    assert "var(--qc-stamp-line)" in spine
    dots = HTML.split("  .qc-seg-dots {", 1)[1].split("}", 1)[0]
    assert "background-size: 4px 2px" in dots
    assert "opacity: 0.32" in dots
    markup = HTML.split("function createCardMarkup", 1)[1].split("window.updateSubjectAssignment", 1)[0]
    seg = markup.split("const segRows", 1)[1].split("const blocks", 1)[0]
    assert seg.index("qc-seg-row") < seg.index("qc-seg-lbl") < seg.index("qc-seg-dots") < seg.index("qc-seg-val")
    assert "分段速度" in markup and "qc-seg-spine" in markup
    assert "formatTempoHtml(tempo)" in markup
    assert "segList.length > 1 ? `${segList.length}段变速` : tempoRaw" in markup
    narrow = HTML.split("@container qcard (max-width: 320px) {", 1)[1].split("  }\n  /* 卡头", 1)[0]
    assert ".qc-seg-val { font-size: 10.5px; letter-spacing: -0.035em; }" in narrow
    assert ".qc-seg-lbl { font-size: 11px; }" in narrow
    assert "card-seg-chip" not in HTML and "qc-bay-seg" not in HTML and "qc-seg-name" not in HTML
    scope = HTML.split("var MODULE_SCOPE = [", 1)[1].split("].join", 1)[0]
    assert "html.cz-fill .qc-seg-lbl { min-width: 0 !important; max-width: 58% !important;" in scope
    assert "html.cz-fill .qc-seg-val { min-width: 0 !important; overflow-wrap: anywhere !important; white-space: normal !important; }" in scope
