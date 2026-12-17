"""R11 倒计时到点、时间轴分区、票夹确认。断言的是源码里的停止条件和分支，不是文案。"""
import re
import subprocess
from pathlib import Path

HTML = Path("src/kid_app/templates/practice-dsh.html").read_text()


def test_start_does_not_push_duration_back_onto_the_card():
    enter = HTML.split("function enterRun()", 1)[1].split("function exitRun()", 1)[0]
    assert "bus.duration(readyState.durationMin" not in enter


def test_card_rejects_duration_changes_while_running():
    fn = HTML.split("function applyDuration(nextMin, fromInput)", 1)[1].split("window.applyDuration", 1)[0]
    assert "dataset.mode !== 'prep') return" in fn


def test_card_clock_clamps_to_the_selected_minute():
    assert "Math.min(totalSec, Math.floor((cardAccMs + (Date.now() - cardEpochMs)) / 1000))" in HTML
    script = r"""
function elapsedAt(acc, epoch, now, total) {
  return Math.min(total, Math.floor((acc + (now - epoch)) / 1000));
}
const cases = [
  [0, 0, 64000, 60, 60],
  [0, 0, 50000, 60, 50],
  [30000, 100000, 140000, 60, 60],
  [0, 1000, 61000, 60, 60]
];
for (const [acc, epoch, now, total, want] of cases) {
  const got = elapsedAt(acc, epoch, now, total);
  if (got !== want) {
    console.error(JSON.stringify({acc, epoch, now, total, got, want}));
    process.exit(1);
  }
}
console.log('elapsed_cases=' + cases.length);
"""
    run = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=False)
    assert run.returncode == 0, run.stderr
    assert "elapsed_cases=4" in run.stdout


def test_quarter_second_clock_still_paints_visuals_at_one_hz():
    pk = HTML.split("function pkTick()", 1)[1].split("/* 计时态信用卡", 1)[0]
    guard = pk.index("if (elapsed !== lastSecond)")
    stop = pk.index("if (elapsed >= totalSec)")
    assert "}, 250);" in pk
    for name in ("paintRulerRunning", "revealVine", "emitBubbles", "updateCollapsedProgress"):
        assert guard < pk.index(name) < stop

    run_start = HTML.index("cardEpochMs = Date.now();")
    run = HTML[run_start:HTML.index("function enterPause()", run_start)]
    guard = run.index("if (elapsed !== lastVisualSec)")
    stop = run.index("if (elapsed >= totalSec)")
    assert "}, 250);" in run
    assert guard < run.index("driveRulerRunning();", guard) < stop
    assert run.count("driveRulerRunning();") == 2


def test_combo_design_width_accounts_for_canvas_chrome():
    fit = HTML.split("function syncCanvasHeight()", 1)[1].split("function ", 1)[0]
    assert "comboForFit.scrollWidth) + 32" not in fit
    assert "canvasChromeW" in fit
    assert "cd.documentElement.clientWidth - stageWrapForFit.clientWidth" in fit
    assert "comboForFit.scrollWidth) + canvasChromeW" in fit


def test_timeline_label_does_not_start_at_half_and_now_is_not_on_the_right_edge():
    css = HTML.split("'.cz-t-label {", 1)[1].split("}',", 1)[0]
    assert "left: 50%" not in css
    assert "var(--cz-label-left, 66px)" in css
    now = HTML.split("'.cz-t-now-text {", 1)[1].split("}',", 1)[0]
    assert "right: 0" not in now
    assert "width: 32px" in now


def test_folio_pill_does_not_close_and_explicit_text_skips_first_session_rewrite():
    pill = HTML.split("box.querySelectorAll('.pk-folio-session-pill')", 1)[1].split("archBox.innerHTML", 1)[0]
    assert "closeFolio()" not in pill
    assert "stageFolioDraft(" in pill
    select = HTML.split("function selectItem(id, isArchived, explicitContent, sourceBpm)", 1)[1]
    select = select.split("function openSubjectStatsModal()", 1)[0]
    assert "if (explicitContent != null)" in select
    assert select.index("if (explicitContent != null)") < select.index("sessionNames[0]")


def test_pixel_review_fixes_stay_applied():
    assert ".pk-folio-use:disabled" in HTML
    stage = HTML.split("function stageFolioDraft(", 1)[1].split("function confirmFolioDraft(", 1)[0]
    assert ".focus()" not in stage
    now = HTML.split("'.cz-t-now {", 1)[1].split("}',", 1)[0]
    assert "width: 6px" in now
