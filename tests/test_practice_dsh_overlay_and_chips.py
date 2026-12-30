"""26122902 sprint 需求 1 & 2 契约测试：

1) 练习卡遮罩 `#czCardOverlay` 挂到画布 body 顶层、fixed + 可视带锚定、暗层/毛玻璃归 .cz-card-overlay-backdrop；
   画布内 openCardOverlay/closeCardOverlay 与 window.__cz fallback 两份代码语义同步。
2) `dash-session-chips` 左右按需提示小三角：.panel-main::before/::after 纯 CSS 实现（不新增 DOM 子节点），
   syncDashChipsFade 同步父容器类名与 --chips-arrow-y（对 box.parentElement 做空值守卫，兼容 mock box 单测）。
"""
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "src" / "kid_app" / "templates" / "practice-dsh.html").read_text(encoding="utf-8")


def _block(start, end):
    return HTML.split(start, 1)[1].split(end, 1)[0]


# ── 需求 1：遮罩 ────────────────────────────────────────────────────────────

def test_overlay_static_markup_lives_at_canvas_body_top_layer():
    """静态模板里的 #czCardOverlay 必须在 </main> 之后的顶层模态区，不再嵌在 A 卡内部。"""
    pos_overlay = HTML.index('id="czCardOverlay"')
    pos_main_close = HTML.index("  </main>")
    pos_folio = HTML.index("<!-- ══════════ 票夹（Folio）弹出层 ══════════ -->")
    assert pos_main_close < pos_overlay < pos_folio, (pos_main_close, pos_overlay, pos_folio)
    assert HTML.count('id="czCardOverlay"') == 1


def test_overlay_container_is_fixed_band_shell_without_paint():
    css = _block("  .cz-card-overlay {", "  }")
    assert "position: fixed !important;" in css
    assert "left: 0 !important;" in css and "right: 0 !important;" in css
    assert "top: var(--cz-band-t, 0px) !important;" in css
    assert "bottom: auto !important;" in css
    assert "height: var(--cz-band-h, 100vh) !important;" in css
    assert "z-index: 310 !important;" in css
    assert "border-radius: 0 !important;" in css
    assert "background: transparent !important;" in css
    assert "backdrop-filter: none !important;" in css
    assert "-webkit-backdrop-filter: none !important;" in css
    assert "transform: none !important;" in css
    # 容器不再自带暗层/缩放
    assert "rgba(44, 62, 80" not in css
    assert "scale(" not in css


def test_backdrop_owns_dim_and_blur():
    css = _block("  .cz-card-overlay-backdrop {\n", "  }\n")
    assert "--cz-blur: 0px;" in css
    assert "background-color: transparent;" in css
    assert "backdrop-filter: blur(var(--cz-blur));" in css
    assert "-webkit-backdrop-filter: blur(var(--cz-blur));" in css
    assert "opacity: 1;" in css
    assert "transform: translateZ(0);" in css
    assert "--cz-blur 260ms cubic-bezier(0.4, 0, 0.2, 1)," in css
    assert "background-color 260ms cubic-bezier(0.4, 0, 0.2, 1);" in css
    open_css = _block("  .cz-card-overlay.is-open .cz-card-overlay-backdrop {\n", "  }\n")
    assert "--cz-blur: 8px;" in open_css
    assert "background-color: color-mix(in srgb, var(--ink, #1f2937) 42%, transparent);" in open_css
    assert "--cz-blur 320ms cubic-bezier(0.16, 0.84, 0.24, 1)," in open_css
    assert "background-color 320ms cubic-bezier(0.16, 0.84, 0.24, 1);" in open_css
    ov = _block("  .cz-card-overlay {\n", "  }\n")
    assert "visibility: hidden;" in ov
    assert "transition: visibility 0s linear 260ms" in ov
    # 不能再靠 is-closing 维持可见（否则清 inline 后 popup 会闪回）
    assert ".cz-card-overlay.is-closing" not in HTML.split(".cz-card-overlay.is-open {", 1)[1].split(".cz-card-overlay-backdrop {", 1)[0]


def test_overlay_is_registered_in_band_anchor_selector_group():
    """宿主注入画布文档的可视带锚定规则组必须覆盖 .cz-card-overlay。"""
    assert "'.pk-subject-stats-modal, .pk-tempo-modal, .cz-card-overlay {'," in HTML
    assert "top: var(--cz-band-t, 0px) !important; bottom: auto !important; height: var(--cz-band-h, 100%) !important; }" in HTML


def test_popup_width_and_height_follow_visible_band():
    css = _block("  .cz-card-popup {", "  .cz-popup-head {")
    assert "width: min(460px, calc(100vw - 32px));" in css
    assert "max-height: calc(var(--cz-band-h, 100vh) - 40px);" in css
    assert "width: var(--cz-popup-w);" not in css
    assert "max-height: calc(100% - 8px);" not in css


def test_mount_slot_mounts_overlay_into_canvas_body():
    seg = _block("    // Mount card overlay on canvas body top layer", "    try {\n      if (cd.defaultView")
    assert "cd.body.appendChild(overlay);" in seg
    assert "aWrap.appendChild(overlay)" not in seg
    assert "overlay.parentElement !== cd.body" in seg


def test_canvas_open_and_close_mount_overlay_on_body_and_keep_flip():
    open_fn = _block("function openCardOverlay() {", "/* 卡片归位的小回弹")
    assert "if (cd.body && overlay.parentElement !== cd.body) { cd.body.appendChild(overlay); }" in open_fn
    assert "getBoundingClientRect()" in open_fn and "scale(" in open_fn
    # 不再用内联 backdrop.style.* 驱动过渡，交给 CSS .is-open
    for bad in ("backdrop.style.opacity", "backdrop.style.transition", "b.style.opacity", "b.style.transition"):
        assert bad not in open_fn, bad
    close_fn = _block("function closeCardOverlay() {", "function toggleCardOverlay() {")
    assert "getBoundingClientRect()" in close_fn and "scale(" in close_fn
    # 关闭后清干净 inline style（只清 popup/overlay，不碰 backdrop）
    for prop in ("popup.style.transition = ''", "popup.style.transform = ''", "popup.style.transformOrigin = ''",
                 "popup.style.opacity = ''", "overlay.style.display = 'none'", "overlay.style.pointerEvents = ''"):
        assert prop in close_fn, prop
    for bad in ("backdrop.style.opacity", "backdrop.style.transition", "b.style.opacity", "b.style.transition"):
        assert bad not in close_fn, bad
    # 关闭路径不能靠 is-closing 续命 visibility（会造成 popup 闪回），且必须清掉 is-closing
    assert "is-closing" not in _block("  .cz-card-overlay.is-open {", "  .cz-card-overlay-backdrop {")
    assert "overlay.classList.remove('is-closing')" in close_fn
    # 关闭清理定时器与 visibility delay 对齐：280~320ms 窗口（dur 260 + 30 缓冲）
    assert "}, 280)" in close_fn or "}, 290)" in close_fn or "}, dur + 30)" in close_fn


def test_close_overlay_clears_popup_after_animation_window():
    """回归：关闭后清理 inline style 时不得把 popup 闪回（容器 visibility 已延迟隐藏）。"""
    close_fn = "function closeCardOverlay() {" + _block("function closeCardOverlay() {", "function toggleCardOverlay() {")
    script = close_fn + r"""
const classes = new Set(['is-open']);
const overlay = {
  classList: { contains(c){ return classes.has(c); }, add(c){ classes.add(c); }, remove(c){ classes.delete(c); } },
  style: { display: 'flex', pointerEvents: 'auto' },
  querySelector(sel){ if (sel === '.cz-card-popup') return popup; return null; }
};
const popup = { style: { transform:'translate(0px, 0px) scale(1, 1)', opacity:'1' }, getBoundingClientRect(){ return {left:100,top:100,width:400,height:300}; } };
const slotStage = { getBoundingClientRect(){ return {left:10,top:500,width:120,height:80}; } };
function canvasDoc(){ return { getElementById(id){ if (id==='czCardOverlay') return overlay; if (id==='czTicketStage') return slotStage; return null; } }; }
function playCardSettle(){}
closeCardOverlay();
// 关闭动画进行中：popup 正在缩回且透明度降到 0，overlay 仍显示
if (popup.style.opacity !== '0') { console.error('mid-opacity:' + popup.style.opacity); process.exit(1); }
if (overlay.style.display === 'none') { console.error('mid-display-none-too-early'); process.exit(1); }
if (classes.has('is-open')) { console.error('mid-still-open'); process.exit(1); }
setTimeout(function(){
  // t=310ms：清理完成，overlay 已隐藏，popup inline style 已清空（不能残留 opacity:1）
  const errs = [];
  if (overlay.style.display !== 'none') errs.push('late-display:' + overlay.style.display);
  if (overlay.style.pointerEvents !== '') errs.push('late-pe:' + overlay.style.pointerEvents);
  if (popup.style.opacity !== '') errs.push('late-opacity:' + popup.style.opacity);
  if (popup.style.transform !== '') errs.push('late-transform:' + popup.style.transform);
  if (popup.style.transformOrigin !== '') errs.push('late-origin:' + popup.style.transformOrigin);
  if (classes.has('is-open') || classes.has('is-closing')) errs.push('late-classes:' + [...classes].join(','));
  if (errs.length) { console.error(errs.join('|')); process.exit(1); }
  console.log('close_timing_ok');
  process.exit(0);
}, 310);
"""
    run = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=False)
    assert run.returncode == 0, run.stderr or run.stdout
    assert "close_timing_ok" in run.stdout


def test_cz_fallback_mirrors_canvas_overlay_semantics():
    seg = HTML[HTML.index("  window.__cz = {"):]
    seg = seg[:seg.index("toggleCardOverlay: function")]
    assert seg.count("openCardOverlay: function") == 1
    assert seg.count("closeCardOverlay: function") == 1
    # 双份开关都先尝试挂到画布 body
    assert seg.count("if (cd.body && o.parentElement !== cd.body) { cd.body.appendChild(o); }") == 1
    # 两条路径都要有 FLIP 与清理
    assert seg.count("getBoundingClientRect()") >= 4
    assert "o.style.display = 'none'; o.style.pointerEvents = '';" in seg
    assert "p.style.transition = ''; p.style.transform = ''; p.style.transformOrigin = ''; p.style.opacity = '';" in seg
    for bad in ("b.style.opacity", "b.style.transition", "backdrop.style.opacity", "backdrop.style.transition"):
        assert bad not in seg, bad
    # fallback 关闭路径也必须去掉 is-closing 续命并做清理
    assert "o.classList.remove('is-closing')" in seg


def test_overlay_click_closes_only_on_backdrop_close_button_or_esc():
    """Q3=A：点弹窗本体内部不关闭。"""
    bind = _block("  const overlay = cd.getElementById('czCardOverlay');\n  if (overlay && overlay.dataset.bound !== '1') {",
                  "  if (cd && !cd.__czOverlayEscBound) {")
    assert "t.closest('#czPopupCloseBtn')" in bind
    assert "t.closest('.cz-card-overlay-backdrop')" in bind
    assert "closest('.cz-card-popup')" not in bind
    assert "ev.target === overlay" not in bind
    esc = _block("  if (cd && !cd.__czOverlayEscBound) {", "}\nwindow.openCardOverlay")
    assert "keydown" in esc
    assert "ev.key !== 'Escape'" in esc and "ev.keyCode !== 27" in esc
    assert "ov.classList.contains('is-open')" in esc


# ── 需求 2：chips 左右提示三角 ──────────────────────────────────────────────

def test_chips_arrows_are_pure_css_pseudo_elements():
    base = _block("  .panel-main::before,\n  .panel-main::after {", "  }")
    assert "content: '';" in base
    assert "position: absolute;" in base
    assert "top: var(--chips-arrow-y, calc(100% - 14px));" in base
    assert "transform: translateY(-50%);" in base
    assert "width: 0;" in base and "height: 0;" in base
    assert "pointer-events: none;" in base
    assert "opacity: 0;" in base
    left = _block("  .panel-main::before {\n    left: 1px;", "  }")
    assert "border-right: 6px solid var(--dash-panel-dim, #555);" in left
    right = _block("  .panel-main::after {\n    right: 1px;", "  }")
    assert "border-left: 6px solid var(--dash-panel-dim, #555);" in right
    assert ".panel-main.has-chips-fade-l::before { opacity: 0.72; }" in HTML
    assert ".panel-main.has-chips-fade-r::after { opacity: 0.72; }" in HTML
    assert '.dash[data-mode="run"] .panel-main::before,' in HTML
    assert '.dash[data-mode="pause"] .panel-main::before,' in HTML
    assert '.dash[data-mode="pause"] .panel-main::after { opacity: 0 !important; }' in HTML


def test_chips_arrows_add_no_dom_children():
    """三角画在 .panel-main 伪元素上：#dashSessionChips 内不新增装饰元素，panel-main 标记仍是四层。"""
    a_tpl = HTML[HTML.index('<template id="tpl-A">'):]
    main_html = a_tpl.split('<div class="panel-main">', 1)[1].split('<div class="panel-foot', 1)[0]
    assert 'class="dash-session"' in main_html
    assert 'class="readout"' in main_html
    assert 'class="ruler-wrap"' in main_html
    assert 'class="dash-session-chips"' in main_html
    assert 'id="dashSessionChips" role="group" aria-label="本次练习段落" hidden></div>' in main_html
    assert "chips-arrow" not in main_html
    assert "has-chips-fade" not in main_html


def test_sync_dash_chips_fade_guards_parent_and_syncs_host():
    fn = "function syncDashChipsFade(box) {" + _block("function syncDashChipsFade(box) {", "\n}\n") + "\n}\n"
    assert "const host = box.parentElement;" in fn
    assert "if (!host || !host.classList) return;" in fn
    assert "host.classList.toggle('has-chips-fade-l', visible && showL);" in fn
    assert "host.classList.toggle('has-chips-fade-r', visible && showR);" in fn
    assert "host.style.setProperty('--chips-arrow-y'" in fn
    assert "typeof box.getAttribute === 'function'" in fn

    script = fn + r"""
function makeBox(sw, cw, sl, extra) {
  const s = new Set();
  const box = Object.assign({
    scrollWidth: sw, clientWidth: cw, scrollLeft: sl,
    offsetTop: 200, offsetHeight: 44, clientHeight: 44, hidden: false,
    getAttribute(n) { return n === 'aria-hidden' ? (this._aria || null) : null; },
    classList: { toggle(n, on) { if (on) s.add(n); else s.delete(n); }, list() { return [...s].sort().join(','); } }
  }, extra || {});
  return box;
}
function makeHost() {
  const s = new Set(); const vars = {};
  return {
    classList: { toggle(n, on) { if (on) s.add(n); else s.delete(n); }, list() { return [...s].sort().join(','); } },
    style: { setProperty(k, v) { vars[k] = v; }, vars }
  };
}
// ① 未溢出：两侧都不显
{
  const host = makeHost(); const b = makeBox(300, 300, 0, { parentElement: host });
  syncDashChipsFade(b);
  if (b.classList.list() !== '' || host.classList.list() !== '') { console.error('no-overflow', b.classList.list(), host.classList.list()); process.exit(1); }
}
// ② 溢出且最左：只有右三角
{
  const host = makeHost(); const b = makeBox(794, 366, 0, { parentElement: host });
  syncDashChipsFade(b);
  if (host.classList.list() !== 'has-chips-fade-r') { console.error('left-edge', host.classList.list()); process.exit(1); }
  if (host.style.vars['--chips-arrow-y'] !== '230.0px') { console.error('arrow-y', host.style.vars); process.exit(1); }
}
// ③ 中间滚动位：左右同时
{
  const host = makeHost(); const b = makeBox(794, 366, 46, { parentElement: host });
  syncDashChipsFade(b);
  if (host.classList.list() !== 'has-chips-fade-l,has-chips-fade-r') { console.error('mid', host.classList.list()); process.exit(1); }
}
// ④ 最右：只有左三角
{
  const host = makeHost(); const b = makeBox(794, 366, 428, { parentElement: host });
  syncDashChipsFade(b);
  if (host.classList.list() !== 'has-chips-fade-l') { console.error('right-edge', host.classList.list()); process.exit(1); }
}
// ⑤ run/pause 态（aria-hidden=true 或 hidden）：即使溢出也必须清空父容器类
{
  const host = makeHost(); const b = makeBox(794, 366, 46, { parentElement: host, _aria: 'true' });
  host.classList.toggle('has-chips-fade-l', true); host.classList.toggle('has-chips-fade-r', true);
  syncDashChipsFade(b);
  if (host.classList.list() !== '') { console.error('run-state', host.classList.list()); process.exit(1); }
}
{
  const host = makeHost(); const b = makeBox(794, 366, 46, { parentElement: host, hidden: true });
  syncDashChipsFade(b);
  if (host.classList.list() !== '') { console.error('hidden-box', host.classList.list()); process.exit(1); }
}
// ⑥ 兼容旧 mock box（无 parentElement / 无 getAttribute / 无 style）：不得抛错
{
  const s = new Set();
  const b = { scrollWidth: 794, clientWidth: 366, scrollLeft: 46,
    classList: { toggle(n, on) { if (on) s.add(n); else s.delete(n); }, list() { return [...s].sort().join(','); } } };
  syncDashChipsFade(b);
  if (b.classList.list() !== 'is-fade-l,is-fade-r') { console.error('mock-box', b.classList.list()); process.exit(1); }
}
syncDashChipsFade(null);
console.log('chips_arrow_cases=7');
"""
    run = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=False)
    assert run.returncode == 0, run.stderr
    assert "chips_arrow_cases=7" in run.stdout


def test_chips_fade_bound_hooks_resize_observer_and_rerender_syncs():
    bind = _block("  if (!box.__czChipsFadeBound) {", "  if (isRun) {")
    assert "box.addEventListener('scroll', function () { syncDashChipsFade(box); }, { passive: true });" in bind
    assert "ResizeObserver" in bind
    assert "ro.observe(box);" in bind
    assert "if (box.parentElement) ro.observe(box.parentElement);" in bind
    run_branch = _block("  if (isRun) {", "  const active = sessionRawText();")
    assert "syncDashChipsFade(box);" in run_branch
    empty_branch = _block("  if (!rows.length) {", "  const listItem = pickItem")
    assert "syncDashChipsFade(box);" in empty_branch
    tail = _block("  box.removeAttribute('hidden');\n  box.removeAttribute('aria-hidden');\n  syncDashSessionChipActive(box, active, pickItem);", "}\nfunction syncDashSessionChipActive")
    assert "requestAnimationFrame" in tail and "syncDashChipsFade(box)" in tail
