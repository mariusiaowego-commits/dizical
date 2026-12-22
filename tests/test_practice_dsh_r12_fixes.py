"""R12：440 顶栏 44px 命中、1440 顶栏间距、A 卡 chips 渐隐、S 条音色名、
超高视口铺满、记录卡按钮 44px、forceCanvasStage 状态机错配。"""
import subprocess
import re
from pathlib import Path

HTML = (Path(__file__).resolve().parents[1] / "src" / "kid_app" / "templates" / "practice-dsh.html").read_text(encoding="utf-8")


def _block(start, end):
    return HTML.split(start, 1)[1].split(end, 1)[0]


def test_f7_force_canvas_stage_passes_mode_string_not_the_stage_dom_node():
    fn = _block("function forceCanvasStage(want) {", "/* 画布侧：进/出练习态")
    assert "setCardAMode(want ? 'run' : 'prep')" in fn
    assert "setCardAMode(stage)" not in fn


def test_topbar_pills_expand_hit_box_by_10px_for_44_with_20px_mobile_row_gap():
    after = _block("  .pk-pill.mini::after {", "  }")
    assert "inset: -10px -4px" in after
    mobile_top = _block("    .pk-top {\n      max-width: 100%;\n      height: auto;", "    }")
    assert "gap: 20px 8px" in mobile_top
    assert "padding: 6px 10px 10px" in mobile_top
    assert "display: none" in _block("    .pk-top .pk-grow {", "    }")


def test_version_button_gets_its_own_44px_hit_area():
    ver = _block("  .pk-ver {", "  }")
    assert "position: relative" in ver
    hit = _block("  .pk-ver::after {", "  }")
    assert "inset: -12px -4px" in hit


def test_wide_topbar_leaves_room_below_for_exposed_bar():
    assert "#pkTop { margin-bottom: 20px !important; }" in HTML


def test_chips_fade_is_conditional_on_real_overflow_and_position():
    chips = _block("  .dash-session-chips {", "  }")
    assert "mask-image" not in chips
    assert ".dash-session-chips.is-fade-r {" in HTML
    assert "calc(100% - 28px)" in HTML
    assert ".dash-session-chips.is-fade-l {" in HTML
    seg = _block("function syncDashSessionChipActive(box, active, pickItem) {", "function syncRunRailCard()")
    assert "syncDashChipsFade(box)" in seg
    assert "const viewL = br.left + 28;" in seg
    assert "box.addEventListener('scroll', function () { syncDashChipsFade(box); }" in HTML
    script = "function syncDashChipsFade(box) {" + _block("function syncDashChipsFade(box) {", "\n}\n") + "\n}\n"
    script += r"""
function box(sw, cw, sl) {
  const s = new Set();
  return { scrollWidth: sw, clientWidth: cw, scrollLeft: sl,
    classList: { toggle(n, on) { if (on) s.add(n); else s.delete(n); }, list() { return [...s].sort().join(','); } } };
}
const cases = [
  [300, 300, 0, ''],
  [794, 366, 0, 'is-fade-r'],
  [794, 366, 46, 'is-fade-l,is-fade-r'],
  [794, 366, 428, 'is-fade-l'],
];
for (const [sw, cw, sl, want] of cases) {
  const b = box(sw, cw, sl);
  syncDashChipsFade(b);
  if (b.classList.list() !== want) { console.error(JSON.stringify({sw, cw, sl, got: b.classList.list(), want})); process.exit(1); }
}
console.log('fade_cases=' + cases.length);
"""
    run = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=False)
    assert run.returncode == 0, run.stderr
    assert "fade_cases=4" in run.stdout


def test_s_strip_timbre_name_is_not_ellipsized():
    assert "html.cz-fill.cz-feed .strip #btnTimbre { overflow: visible !important; text-overflow: clip !important; white-space: nowrap !important; max-width: none !important; }" in HTML
    ellipsis_rule = [l for l in HTML.splitlines() if "#tempoTerm, html.cz-fill.cz-feed .strip #btnTimbre" in l]
    assert not ellipsis_rule, "音色名不能再和速度词共用 42% 截断规则"


def test_timbre_labels_stay_within_the_4_char_budget_the_strip_was_sized_for():
    js = (Path(__file__).resolve().parents[1] / "src" / "kid_app" / "static" / "practice-dsh-assets" / "shared" / "beat-timbres.js").read_text(encoding="utf-8")
    labels = re.findall(r"label:\s*'([^']+)'", js)
    assert labels
    assert max(len(x) for x in labels) <= 4, labels


def test_wide_card_height_has_no_1120_cap():
    assert "CARD_H_MAX" not in HTML
    fn = _block("function computeWideCardH(cd, col, reserveDots) {", "\n  }\n")
    assert "return Math.max(420, Math.floor(hostH - cardTop - bottomGap - dotsH));" in fn


def test_pill_popout_button_meets_44px_touch_floor_in_both_densities():
    base = _block("'.pill-popout-btn {", "}',")
    assert "min-height: 44px" in base and "min-height: 28px" not in base
    compact = _block("'.card-records-mini.is-compact .pill-popout-btn {", "}',")
    assert "min-height: 44px" in compact and "min-height: 26px" not in compact
    mobile = [l for l in HTML.splitlines() if ".pill-popout-btn { font-size: 15px !important;" in l]
    assert mobile and "min-height: 44px !important" in mobile[0]


def test_stage_swipe_forward_ignores_card_own_horizontal_touch_controls():
    fn = _block("function forwardStageGesture(f) {", "/* S17：仪表盘封面图与票夹当前练习项目联动")
    own = _block("var HTOUCH_OWN = '", "';")
    for sel in ("#rulerInput", ".ruler-wrap", "#knob", ".dash-session-chips"):
        assert sel in own, sel
    touchstart = _block("w.addEventListener('touchstart', function (e) {", "}, { passive: true });")
    assert "tgt.closest(HTOUCH_OWN)" in touchstart
    assert "tracking = false; return;" in touchstart
