#!/usr/bin/env python3
"""Phase 3 端到端验收：手机端零横滑（A-Strict 视口分流）+ 桌面端三 Tab 不回退。

判据（09-phase3-task-brief.md 硬验收 1/2）：
  1. <768px：`document.documentElement.scrollWidth <= window.innerWidth`
     且打开阶段选择器面板后仍成立；矩阵 DOM 不渲染；表格 Tab 隐藏。
  2. >=768px：按科目 | 按天 | 表格 三个 Tab 都在；表格视图可渲染。

复用 scripts/e2e/practice_dsh_e2e.py 的 WS 类（客户端帧带 mask，否则服务端不回帧）。

用法：
    python3 scripts/e2e/stage_print_mobile_e2e.py --base http://127.0.0.1:8912 \
        --cdp 9225 --cookie "$(cat /tmp/diz-phase3-cookie.txt)" \
        --stage 18 [--report /tmp/phase3-e2e.json]

退出码：全部 PASS 为 0，否则 1。
"""
import argparse
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from practice_dsh_e2e import WS, evaluate  # noqa: E402  (复用最小 WebSocket 客户端)

VIEWPORTS = [
    (390, 844, True, "390x844"),
    (440, 956, True, "440x956"),
    (768, 1024, False, "768x1024"),
    (1440, 900, False, "1440x900"),
]

# 页面就绪：paper 里出现渲染好的正文（不是 loading/err）
READY = r"""
(() => {
  const p = document.getElementById('paper');
  if (!p) return {ready: false, why: 'no-paper'};
  const txt = p.textContent || '';
  if (document.querySelector('#paper .loading')) return {ready: false, why: 'loading'};
  if (!txt || txt.length < 40) return {ready: false, why: 'empty'};
  return {ready: true, len: txt.length};
})()
"""

# 溢出测量：documentElement.scrollWidth vs innerWidth + 越界元素清单
OVERFLOW = r"""
(() => {
  const de = document.documentElement;
  const vw = window.innerWidth;
  const out = {
    scrollWidth: de.scrollWidth,
    innerWidth: vw,
    bodyScrollWidth: document.body ? document.body.scrollWidth : 0,
    offenders: [],
  };
  const seen = new Set();
  const all = document.querySelectorAll('body *');
  for (const el of all) {
    // 跳过故意可横滑的容器内部与隐藏元素
    if (el.closest('.view-table-wrap')) continue;
    const r = el.getBoundingClientRect();
    if (r.width === 0 && r.height === 0) continue;
    if (r.right > vw + 1) {
      const key = el.tagName + '.' + (el.className || '').toString().slice(0, 40);
      if (seen.has(key)) continue;
      seen.add(key);
      out.offenders.push({
        tag: el.tagName,
        cls: (el.className || '').toString().slice(0, 60),
        right: +r.right.toFixed(1),
        width: +r.width.toFixed(1),
      });
      if (out.offenders.length >= 12) break;
    }
  }
  return out;
})()
"""

# Tab / 视图结构探针
STRUCT = r"""
(() => {
  const q = (s) => document.querySelector(s);
  const btns = Array.from(document.querySelectorAll('.view-toggle button'));
  const vis = (el) => {
    if (!el) return false;
    const cs = window.getComputedStyle(el);
    if (cs.display === 'none' || cs.visibility === 'hidden') return false;
    return el.getBoundingClientRect().width > 0;
  };
  const paper = q('#paper');
  return {
    tabs: btns.map(b => ({
      id: b.id,
      label: (b.textContent || '').trim(),
      visible: vis(b),
      active: b.classList.contains('active'),
    })),
    hasMatrix: !!q('#paper table.matrix'),
    // 真实 class: 按科目视图 -> .days > .day-block > .item-block; 按天视图 -> .dv-day
    hasSubject: !!q('#paper .subject-card') && !q('#paper table.sess'),
    viewHintVisible: (() => { const h = document.getElementById('viewHint');
      return h ? (h.hidden === false && h.offsetHeight > 0) : false; })(),
    hasDay: !!q('#paper .day-card'),
    paperClass: paper ? paper.className : '',
    url: location.search,
    title: document.title,
  };
})()
"""

# 打开阶段选择器面板（手机端是 bottom sheet）
OPEN_PICKER = r"""
(() => {
  const t = document.getElementById('stageTrigger');
  if (!t) return {opened: false, why: 'no-trigger'};
  t.click();
  return {opened: true};
})()
"""

PICKER_STATE = r"""
(() => {
  const p = document.getElementById('stagePicker');
  const open = p ? p.classList.contains('open') : false;
  const r = p ? p.getBoundingClientRect() : null;
  return {
    open: open,
    left: r ? +r.left.toFixed(1) : null,
    right: r ? +r.right.toFixed(1) : null,
    width: r ? +r.width.toFixed(1) : null,
  };
})()
"""


def check(name, requirement, expected, observed):
    ok = expected(observed) if callable(expected) else observed == expected
    return {"id": name, "status": "PASS" if ok else "FAIL",
            "requirement": requirement, "observed": observed}


def wait_ready(ws, timeout=30):
    end = time.time() + timeout
    while time.time() < end:
        res = evaluate(ws, READY)
        if isinstance(res, dict) and res.get("ready"):
            return True
        time.sleep(0.6)
    return False


def open_page(ws, base, w, h, mobile, cookie, stage, view=None):
    ws.call("Page.enable")
    ws.call("Runtime.enable")
    if cookie:
        ws.call("Network.enable")
        ws.call("Network.setCookie", {
            "name": "dizical_session", "value": cookie,
            "url": base.rstrip("/"), "path": "/",
            "httpOnly": True, "secure": False, "sameSite": "Lax",
        })
    ws.call("Emulation.setDeviceMetricsOverride",
            {"width": w, "height": h, "deviceScaleFactor": 1, "mobile": mobile})
    ws.call("Emulation.setTouchEmulationEnabled", {"enabled": mobile, "maxTouchPoints": 5})
    ws.events.clear()
    url = base.rstrip("/") + "/report/stage-print?stage_order=%s" % stage
    if view:
        url += "&view=" + view
    ws.call("Page.navigate", {"url": url})
    return wait_ready(ws)


def run_viewport(ws, base, w, h, mobile, label, cookie, stage):
    results = []
    if not open_page(ws, base, w, h, mobile, cookie, stage):
        return [check("load", "页面渲染完成", False, "未就绪")]
    time.sleep(0.5)
    st = evaluate(ws, STRUCT)
    of = evaluate(ws, OVERFLOW)
    mobile_ui = w < 768

    results.append(check(
        "no_hscroll",
        "documentElement.scrollWidth <= window.innerWidth（零横滑）",
        lambda o: isinstance(o, dict) and o.get("scrollWidth", 10 ** 9) <= o.get("innerWidth", 0),
        of))
    def _tabs_ok(o):
        # 手机端: 按科目/按天 可见, 表格 **必须** 不可见 (A-Strict 的核心)
        # 桌面端: 三个 Tab 全部可见
        byid = {t["id"]: t for t in (o or [])}
        if mobile_ui:
            return (byid.get("viewSubject", {}).get("visible") is True
                    and byid.get("viewDay", {}).get("visible") is True
                    and byid.get("viewTable", {}).get("visible") is False)
        return all(t.get("visible") for t in (o or [])) and len(o or []) == 3

    results.append(check(
        "tabs_visible",
        "手机端只显示 按科目|按天（隐藏 表格）；桌面端三个 Tab 都在",
        _tabs_ok,
        st.get("tabs")))
    results.append(check(
        "no_matrix_dom",
        "手机端不渲染 36 列矩阵 DOM；桌面端可渲染",
        lambda o: (o.get("hasMatrix") is False) if mobile_ui else True,
        {"hasMatrix": st.get("hasMatrix"), "vw": w}))

    # 打开阶段选择器面板后仍零横滑
    evaluate(ws, OPEN_PICKER)
    time.sleep(0.8)
    pk = evaluate(ws, PICKER_STATE)
    of2 = evaluate(ws, OVERFLOW)
    results.append(check(
        "picker_no_hscroll",
        "打开阶段选择器面板后仍零横滑",
        lambda o: isinstance(o, dict) and o.get("scrollWidth", 10 ** 9) <= o.get("innerWidth", 0),
        of2))
    results.append(check(
        "picker_open",
        "选择器面板已打开",
        lambda o: bool(o.get("open")),
        pk))
    # 关掉面板，避免影响后续
    evaluate(ws, "(()=>{const c=document.getElementById('stagePicker');if(c)c.classList.remove('open');const b=document.getElementById('pickerBackdrop');if(b)b.classList.remove('open');document.body.style.overflow='';return true})()")

    if not mobile_ui:
        # 桌面端: 显式切到按科目视图再查 (localStorage 可能记住上次选择)
        evaluate(ws, "(()=>{const s=document.getElementById('viewSubject');if(s)s.click();return true})()")
        time.sleep(1.2)
        st_subject = evaluate(ws, STRUCT)
        results.append(check(
            "desktop_subject_view",
            "桌面端按科目视图渲染科目卡片",
            lambda o: o.get("hasSubject") is True,
            st_subject))
        # 再切到表格视图, 验证矩阵可渲染
        evaluate(ws, "(()=>{const t=document.getElementById('viewTable');if(t)t.click();return true})()")
        time.sleep(1.2)
        st2 = evaluate(ws, STRUCT)
        results.append(check(
            "desktop_table_view",
            "桌面端表格视图可渲染矩阵",
            lambda o: o.get("hasMatrix") is True,
            st2))
        # 切到按天视图, 验证日卡流渲染
        evaluate(ws, "(()=>{const d=document.getElementById('viewDay');if(d)d.click();return true})()")
        time.sleep(1.2)
        st3 = evaluate(ws, STRUCT)
        results.append(check(
            "desktop_day_view",
            "桌面端按天视图渲染日卡流",
            lambda o: o.get("hasDay") is True,
            st3))
    else:
        # 手机端带 ?view=table 打开 → 必须自动降级为按科目 + 显示提示 + 不渲染矩阵 DOM
        if not open_page(ws, base, w, h, mobile, cookie, stage, view="table"):
            results.append(check("mobile_view_table_downgrade", "页面渲染完成", False, "未就绪"))
        else:
            time.sleep(0.8)
            st_t = evaluate(ws, STRUCT)
            results.append(check(
                "mobile_view_table_downgrade",
                "手机端 ?view=table 自动降级: 提示可见 + 无矩阵 DOM + 渲染按科目",
                lambda o: (o.get("viewHintVisible") is True
                           and o.get("hasMatrix") is False
                           and o.get("hasSubject") is True),
                st_t))
        # 显式切到按科目 (模拟首次访问 / localStorage 无偏好) 再验证渲染
        evaluate(ws, "(()=>{const s=document.getElementById('viewSubject');if(s)s.click();return true})()")
        time.sleep(1.2)
        st_m = evaluate(ws, STRUCT)
        results.append(check(
            "mobile_subject_view",
            "手机端按科目视图渲染科目卡片",
            lambda o: o.get("hasSubject") is True,
            st_m))
        # 手机端切到按天, 验证日卡流也能渲染
        evaluate(ws, "(()=>{const d=document.getElementById('viewDay');if(d)d.click();return true})()")
        time.sleep(1.2)
        st_d = evaluate(ws, STRUCT)
        results.append(check(
            "mobile_day_view",
            "手机端按天视图渲染日卡流",
            lambda o: o.get("hasDay") is True,
            st_d))

    errs = []
    for ev in ws.events:
        det = (ev.get("params") or {}).get("exceptionDetails") or {}
        exc = det.get("exception") or {}
        txt = exc.get("description") or det.get("text")
        if txt:
            errs.append(str(txt).splitlines()[0][:160])
    ws.events.clear()
    results.append(check("no_js_error", "无 JS 异常", lambda e: not e, errs))
    return results


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8912")
    ap.add_argument("--cdp", type=int, default=9225)
    ap.add_argument("--cookie", default=os.environ.get("DIZICAL_SESSION", ""))
    ap.add_argument("--stage", default="18")
    ap.add_argument("--report", default="")
    args = ap.parse_args()

    with open("/dev/null") as _:
        pass
    ws = WS(_pick_ws(args.cdp))
    report = {"base": args.base, "stage": args.stage, "viewports": {}}
    failed = 0
    for w, h, mobile, label in VIEWPORTS:
        rows = run_viewport(ws, args.base, w, h, mobile, label, args.cookie, args.stage)
        report["viewports"][label] = rows
        print("\n## %s (%sx%s)" % (label, w, h))
        for row in rows:
            mark = row["status"]
            failed += 1 if mark != "PASS" else 0
            print("  [%s] %s → %s" % (mark, row["requirement"],
                                     json.dumps(row["observed"], ensure_ascii=False)[:400]))
    if args.report:
        with open(args.report, "w", encoding="utf-8") as fh:
            json.dump(report, fh, ensure_ascii=False, indent=1)
        print("\nreport → %s" % args.report)
    print("\n%s" % ("ALL PASS" if failed == 0 else "%d FAILED" % failed))
    return 0 if failed == 0 else 1


def _pick_ws(cdp_port):
    import urllib.request
    with urllib.request.urlopen("http://127.0.0.1:%d/json/list" % cdp_port, timeout=10) as r:
        tabs = json.load(r)
    page = next(t for t in tabs if t.get("type") == "page")
    return page["webSocketDebuggerUrl"]


if __name__ == "__main__":
    sys.exit(main())
