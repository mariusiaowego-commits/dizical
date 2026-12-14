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


def test_session_title_is_one_centered_line_with_breathing_room():
    css = HTML.split("  .dash-session {", 1)[1].split("  .dash-session-v {", 1)[0]
    assert "justify-content: center" in css
    assert "padding: 16px 0" in css
    assert "font-size: clamp(22px, 4.8cqw, 28px)" in css
    assert "mask-image" not in css
    assert "-webkit-line-clamp: 1" in HTML.split("  .dash-session-v {", 1)[1].split("}", 1)[0]
    layout = HTML.split("261202 R9：session 标题是通栏 banner", 1)[1].split("function layoutArc()", 1)[0]
    assert "pRect.left - 18" in layout
    assert "pRect.right - 18" in layout
    assert 'id="dashSessionText" data-empty="1">--</span>' in HTML
