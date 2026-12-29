#!/usr/bin/env python3
"""练习助手 NEW 端到端验收（A10 屏内四层 · 十视口 · 浏览器 + CDP，无第三方依赖）。

判据来自 pstack `principle-prove-it-works`（跑真件）与
`principle-test-behavior-not-implementation`（只断言可观察行为）。

用法：
    python3 scripts/e2e/practice_dsh_e2e.py --base http://127.0.0.1:8800 --cdp 9224 \
        --cookie "<dizical_session cookie>"

前置：服务已在 --base 起好；headless Chrome 已带 --remote-debugging-port。
退出码：全部 PASS 为 0，否则 1。
"""
import argparse
import base64
import json
import os
import socket
import struct
import sys
import time
import urllib.request


class WS:
    """最小 WebSocket 客户端：只够发 CDP 命令。"""

    def __init__(self, url):
        rest = url[len("ws://"):]
        hostport, path = rest.split("/", 1)
        path = "/" + path
        host, port = hostport.split(":")
        self.s = socket.create_connection((host, int(port)), timeout=30)
        key = base64.b64encode(os.urandom(16)).decode()
        req = (
            f"GET {path} HTTP/1.1\r\nHost: {hostport}\r\nUpgrade: websocket\r\n"
            f"Connection: Upgrade\r\nSec-WebSocket-Key: {key}\r\n"
            "Sec-WebSocket-Version: 13\r\n\r\n"
        )
        self.s.sendall(req.encode())
        buf = b""
        while b"\r\n\r\n" not in buf:
            buf += self.s.recv(4096)
        head, self.buf = buf.split(b"\r\n\r\n", 1)
        if b"101" not in head.split(b"\r\n")[0]:
            raise RuntimeError(head.decode(errors="replace"))
        self.mid = 0
        self.events = []

    def _recv(self, n):
        while len(self.buf) < n:
            data = self.s.recv(65536)
            if not data:
                raise EOFError
            self.buf += data
        out, self.buf = self.buf[:n], self.buf[n:]
        return out

    def _frame(self):
        b1, b2 = self._recv(2)
        opcode = b1 & 0x0F
        ln = b2 & 0x7F
        if ln == 126:
            ln = struct.unpack("!H", self._recv(2))[0]
        elif ln == 127:
            ln = struct.unpack("!Q", self._recv(8))[0]
        payload = self._recv(ln)
        if opcode == 1:
            return payload.decode()
        if opcode == 8:
            raise EOFError
        if opcode == 9:
            self._send(payload, 10)
        return None

    def _send(self, data, opcode=1):
        if isinstance(data, str):
            data = data.encode()
        mask = os.urandom(4)
        ln = len(data)
        head = bytes([0x80 | opcode])
        if ln < 126:
            head += bytes([0x80 | ln])
        elif ln < 65536:
            head += bytes([0x80 | 126]) + struct.pack("!H", ln)
        else:
            head += bytes([0x80 | 127]) + struct.pack("!Q", ln)
        self.s.sendall(head + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))

    def call(self, method, params=None, timeout=30):
        self.mid += 1
        mid = self.mid
        self._send(json.dumps({"id": mid, "method": method, "params": params or {}}))
        end = time.time() + timeout
        while time.time() < end:
            msg = self._frame()
            if not msg:
                continue
            obj = json.loads(msg)
            if "id" not in obj:
                if obj.get("method") == "Runtime.exceptionThrown":
                    self.events.append(obj)
                continue
            if obj.get("id") == mid:
                if "error" in obj:
                    raise RuntimeError(obj["error"])
                return obj.get("result", {})
        raise TimeoutError(method)


def connect(cdp_port):
    with urllib.request.urlopen(f"http://127.0.0.1:{cdp_port}/json/list", timeout=10) as r:
        tabs = json.load(r)
    page = next(t for t in tabs if t.get("type") == "page")
    return WS(page["webSocketDebuggerUrl"])


VIEWPORTS = [
    (1133, 744, False, "1133x744"),
    (744, 1133, True, "744x1133"),
    (440, 956, True, "440x956"),
    (417, 866, True, "417x866"),
    (390, 844, True, "390x844"),
    (1024, 768, False, "1024x768"),
    (1280, 800, False, "1280x800"),
    (1366, 768, False, "1366x768"),
    (1440, 900, False, "1440x900"),
    (1728, 1117, False, "1728x1117"),
]

MEASURE = r"""
(() => {
  const host = document.querySelector('#tabDsh iframe');
  if (!host || !host.contentWindow || !host.contentWindow.__cz) return {notReady: true};
  const dsh = host.contentWindow;
  const cd = dsh.__cz.canvasDoc();
  const aFrame = cd && cd.querySelector('.cz-mod[data-mod="A"] > iframe');
  const ad = aFrame && aFrame.contentDocument;
  if (!ad) return {notReady: 'no-a'};
  const q = (s) => ad.querySelector(s);
  const rect = (el) => {
    if (!el) return null;
    const b = el.getBoundingClientRect();
    return {t:+b.top.toFixed(1), b:+b.bottom.toFixed(1), l:+b.left.toFixed(1), r:+b.right.toFixed(1), w:+b.width.toFixed(1), h:+b.height.toFixed(1)};
  };
  const rel = (el, p) => {
    if (!el || !p) return null;
    const b = el.getBoundingClientRect();
    return {t:+(b.top - p.t).toFixed(1), b:+(b.bottom - p.t).toFixed(1), l:+(b.left - p.l).toFixed(1), r:+(b.right - p.l).toFixed(1), w:+b.width.toFixed(1), h:+b.height.toFixed(1)};
  };
  const panelEl = q('.panel');
  const mainEl = q('.panel-main');
  const dashEl = q('#dash');
  const pr = rect(panelEl);
  const layerKey = (el) => el.id === 'dashSession' ? 'dash-session'
    : el.id === 'dashSessionChips' ? 'dash-session-chips'
    : el.classList.contains('readout') ? 'readout'
    : el.classList.contains('ruler-wrap') ? 'ruler-wrap'
    : el.className;
  const kids = mainEl ? [].slice.call(mainEl.children) : [];
  const layers = {};
  kids.forEach((el) => { layers[layerKey(el)] = rel(el, pr); });
  const sessEl = q('.dash-session');
  const sessTextEl = q('.dash-session-v');
  const digitsEl = q('#metaDigitsSvg');
  const unitEl = q('.readout-unit');
  const rulerEl = q('.panel-main > .ruler-wrap');
  const vineEl = q('.ruler-vine');
  const chipsEl = q('#dashSessionChips');
  const chipEl = q('.dash-session-chip');
  const knobEl = q('#knob');
  const speakerL = q('#speakerGrille');
  const pcs = panelEl ? getComputedStyle(panelEl) : null;
  const notchDepth = pcs ? parseFloat(pcs.getPropertyValue('--notch-depth')) || 0 : 0;
  const notchCy = pcs ? parseFloat(pcs.getPropertyValue('--notch-cy')) || 0 : 0;
  const notchR = pcs ? parseFloat(pcs.getPropertyValue('--notch-r')) || 0 : 0;
  const notchTopRel = notchR ? +(notchCy - notchR).toFixed(1) : (pr ? +(pr.h - notchDepth).toFixed(1) : null);
  const sessionRel = rel(sessTextEl, pr);
  const sessionCenterDiff = (sessionRel && pr
    && Number.isFinite(sessionRel.l) && Number.isFinite(sessionRel.r) && Number.isFinite(pr.w))
    ? +Math.abs((sessionRel.l + sessionRel.r) / 2 - pr.w / 2).toFixed(2) : null;
  const chipsRel = rel(chipsEl, pr);
  const rulerRel = rel(rulerEl, pr);
  const mainRel = rel(mainEl, pr);
  return {
    notReady: false,
    stageClass: (cd.getElementById('practiceStage') || {}).className || '',
    dashMode: dashEl ? dashEl.dataset.mode : null,
    panel: pr,
    main: mainRel,
    layers,
    layerOrder: kids.map(layerKey),
    coverCount: ad.querySelectorAll('.cover-col, .cover-halo, .cover-frame, #dashCoverFrame, #dashCoverImg').length,
    session: rel(sessEl, pr),
    sessionText: sessTextEl ? {text: sessTextEl.textContent, ...rel(sessTextEl, pr)} : null,
    sessionFont: sessEl ? getComputedStyle(sessEl).fontSize : null,
    sessionWeight: sessEl ? getComputedStyle(sessEl).fontWeight : null,
    sessionCenterDiff,
    digitsHeight: digitsEl ? getComputedStyle(digitsEl).height : null,
    unitFont: unitEl ? getComputedStyle(unitEl).fontSize : null,
    unitDisplay: unitEl ? getComputedStyle(unitEl).display : null,
    chipsDisplay: chipsEl ? getComputedStyle(chipsEl).display : null,
    chipsVisibility: chipsEl ? getComputedStyle(chipsEl).visibility : null,
    chipsAriaHidden: chipsEl ? chipsEl.getAttribute('aria-hidden') : null,
    chipsCount: chipsEl ? chipsEl.children.length : 0,
    chip: rel(chipEl, pr),
    vine: rel(vineEl, pr),
    ruler: rulerRel,
    chips: chipsRel,
    knob: rect(knobEl),
    speakerL: rect(speakerL),
    notchTopRel,
    chipsToNotch: chipsRel && notchTopRel != null ? +(notchTopRel - chipsRel.b).toFixed(1) : null,
    vineToChips: vineEl && chipsEl
      ? +(chipsEl.getBoundingClientRect().top - vineEl.getBoundingClientRect().bottom).toFixed(1) : null,
    panelOverflow: panelEl
      ? {scrollH: panelEl.scrollHeight, clientH: panelEl.clientHeight, scrollW: panelEl.scrollWidth, clientW: panelEl.clientWidth} : null,
  };
})()
"""

SELECT = r"""
(async () => {
  const s = (ms) => new Promise(r => setTimeout(r, ms));
  const dsh = document.querySelector('#tabDsh iframe').contentWindow;
  const cd = dsh.__cz.canvasDoc();
  const win = cd.defaultView;
  const all = [].concat(win.ITEMS.focus || [], win.ITEMS.other || [], win.ITEMS.archived || []);
  const pick = all.find(i => /长音/.test(i.name)) || all[0];
  win.selectItem(pick.id);
  await s(1400);
  return {id: pick.id, name: pick.name};
})()
"""

CHIP_PROBE = r"""
(async () => {
  const s = (ms) => new Promise(r => setTimeout(r, ms));
  const dsh = document.querySelector('#tabDsh iframe').contentWindow;
  const cd = dsh.__cz.canvasDoc();
  const aFrame = cd.querySelector('.cz-mod[data-mod="A"] > iframe');
  const ad = aFrame && aFrame.contentDocument;
  const box = ad && ad.getElementById('dashSessionChips');
  const beforeNodes = box ? [].slice.call(box.querySelectorAll('.dash-session-chip')) : [];
  if (beforeNodes.length < 2) return {ready: false, count: beforeNodes.length};
  const before = beforeNodes.map(function (c) { return c.textContent; });
  const initialActive = beforeNodes.findIndex(function (c) { return c.classList.contains('is-active'); });
  const targetIndex = initialActive === 1 ? 0 : 1;
  const sigBefore = box.dataset.sig || '';
  const scrollBefore = box.scrollLeft;
  const target = beforeNodes[targetIndex];
  target.focus({preventScroll: true});
  target.click();
  await s(150);
  const afterNodes = [].slice.call(box.querySelectorAll('.dash-session-chip'));
  const after = afterNodes.map(function (c) { return c.textContent; });
  const activeStyle = getComputedStyle(target);
  const active = afterNodes.filter(function (c) { return c.classList.contains('is-active'); });
  const other = afterNodes.find(function (c) { return c !== target; });
  return {
    ready: true,
    initialActive: initialActive,
    targetIndex: targetIndex,
    before: before, after: after,
    sameOrder: JSON.stringify(before) === JSON.stringify(after),
    sameNodes: beforeNodes.length === afterNodes.length && beforeNodes.every(function (n, i) { return n === afterNodes[i]; }),
    activeIndex: afterNodes.indexOf(active[0] || null),
    activeCount: active.length,
    pressed: afterNodes.map(function (c) { return c.getAttribute('aria-pressed'); }),
    focusSame: ad.activeElement === target,
    scrollBefore: scrollBefore, scrollAfter: box.scrollLeft,
    sigSame: sigBefore === (box.dataset.sig || ''),
    targetText: target.textContent,
    sessText: (ad.getElementById('dashSessionText') || {}).textContent || '',
    activeColor: activeStyle.color,
    borderColor: activeStyle.borderTopColor,
    bg: activeStyle.backgroundColor,
    shadow: activeStyle.boxShadow,
    inactiveColor: other ? getComputedStyle(other).color : ''
  };
})()
"""

START = r"""
(async () => {
  const s = (ms) => new Promise(r => setTimeout(r, ms));
  const dsh = document.querySelector('#tabDsh iframe').contentWindow;
  const cd = dsh.__cz.canvasDoc();
  if (!/stage-running/.test(cd.getElementById('practiceStage').className)) dsh.__cz.togglePractice();
  await s(2400);
  return true;
})()
"""

ARROW_PROBE = r"""
(async () => {
  const s = (ms) => new Promise(r => setTimeout(r, ms));
  const dsh = document.querySelector('#tabDsh iframe').contentWindow;
  const cd = dsh.__cz.canvasDoc();
  const aFrame = cd.querySelector('.cz-mod[data-mod="A"] > iframe');
  const ad = aFrame && aFrame.contentDocument;
  const box = ad && ad.getElementById('dashSessionChips');
  const main = ad && ad.querySelector('.panel-main');
  if (!box || !main) return {ready: false};
  const aWin = ad.defaultView;
  const chips = [].slice.call(box.children);
  const opac = (which) => parseFloat(aWin.getComputedStyle(main, which).opacity);
  const snap = () => ({
    l: opac('::before'), r: opac('::after'),
    hostL: main.classList.contains('has-chips-fade-l'),
    hostR: main.classList.contains('has-chips-fade-r'),
  });
  const fire = () => box.dispatchEvent(new aWin.Event('scroll'));
  const origScroll = box.scrollLeft;
  const max = box.scrollWidth - box.clientWidth;
  const out = {
    ready: true, max, mainKids: main.children.length, boxKids: chips.length,
    allChips: chips.every((c) => c.classList.contains('dash-session-chip')),
    pe: aWin.getComputedStyle(main, '::before').pointerEvents,
    peR: aWin.getComputedStyle(main, '::after').pointerEvents,
  };
  const raf2 = () => new Promise((r) => aWin.requestAnimationFrame(() => aWin.requestAnimationFrame(r)));
  const goto = async (x) => { box.scrollLeft = x; fire(); await s(360); await raf2(); await s(140); };
  await goto(0);
  out.leftEdge = snap();
  out.arrowY = aWin.getComputedStyle(main).getPropertyValue('--chips-arrow-y').trim();
  out.expectArrowY = (box.offsetTop + box.offsetHeight - 14).toFixed(1) + 'px';
  await goto(Math.round(max / 2));
  out.mid = snap();
  await goto(max);
  out.right = snap();
  chips.forEach((c, i) => { if (i) c.style.display = 'none'; });
  await goto(0);
  out.noOverflow = snap();
  chips.forEach((c) => { c.style.display = ''; });
  await goto(origScroll > 0 ? origScroll : 0);
  out.restored = { chips: [].slice.call(box.children).length, scroll: box.scrollLeft };
  return out;
})()
"""

RUN_ARROW_PROBE = r"""
(() => {
  const dsh = document.querySelector('#tabDsh iframe').contentWindow;
  const cd = dsh.__cz.canvasDoc();
  const aFrame = cd.querySelector('.cz-mod[data-mod="A"] > iframe');
  const ad = aFrame && aFrame.contentDocument;
  const box = ad && ad.getElementById('dashSessionChips');
  const main = ad && ad.querySelector('.panel-main');
  const dash = ad && ad.querySelector('#dash');
  if (!box || !main || !dash) return {ready: false};
  const aWin = ad.defaultView;
  return {
    ready: true,
    mode: dash.dataset.mode,
    l: parseFloat(aWin.getComputedStyle(main, '::before').opacity),
    r: parseFloat(aWin.getComputedStyle(main, '::after').opacity),
    hostL: main.classList.contains('has-chips-fade-l'),
    hostR: main.classList.contains('has-chips-fade-r'),
  };
})()
"""

OVERLAY_PROBE = r"""
(async () => {
  const s = (ms) => new Promise(r => setTimeout(r, ms));
  const dsh = document.querySelector('#tabDsh iframe').contentWindow;
  const cd = dsh.__cz.canvasDoc();
  const win = cd.defaultView;
  const frameEl = dsh.document.getElementById('czCanvas');
  const rect = (el) => {
    if (!el) return null;
    const b = el.getBoundingClientRect();
    return {t:+b.top.toFixed(1), l:+b.left.toFixed(1), r:+b.right.toFixed(1), b:+b.bottom.toFixed(1), w:+b.width.toFixed(1), h:+b.height.toFixed(1)};
  };
  /* 独立复算浏览器可视带（与宿主 canvasBand() 同口径），不复用 CSS 变量里的值当期望 */
  const ir = frameEl.getBoundingClientRect();
  const docH = frameEl.offsetHeight || ir.height || 0;
  const vh = dsh.innerHeight || 0;
  let k = (docH > 0 && ir.height > 0) ? ir.height / docH : 1;
  if (!(k > 0.05 && k < 20)) k = 1;
  const bTop = Math.max(0, -ir.top / k);
  let bBot = Math.min(docH, (vh - ir.top) / k);
  if (!(bBot > bTop)) bBot = Math.min(docH, bTop + Math.max(320, vh - 16));
  if (bBot > docH) bBot = docH;
  const band = {t: Math.round(bTop), h: Math.max(160, Math.round(bBot - bTop))};

  dsh.__cz.openCardOverlay();
  await s(520);
  const overlay = cd.getElementById('czCardOverlay');
  const backdrop = cd.getElementById('czOverlayBackdrop');
  const popup = cd.getElementById('czCardPopup');
  const ocs = win.getComputedStyle(overlay);
  const bcs = win.getComputedStyle(backdrop);
  const out = {
    parentTag: overlay.parentElement ? overlay.parentElement.tagName : null,
    overlayPos: ocs.position,
    overlayZ: ocs.zIndex,
    band: band,
    docClientW: cd.documentElement.clientWidth,
    overlayRect: rect(overlay),
    backdropRect: rect(backdrop),
    backdropBg: bcs.backgroundColor,
    backdropOpacity: bcs.opacity,
    backdropFilter: (bcs.backdropFilter || bcs.webkitBackdropFilter || ''),
    popupRect: rect(popup),
    opened: overlay.classList.contains('is-open'),
  };
  /* Q3=A：点卡片本体不关 */
  popup.dispatchEvent(new win.MouseEvent('click', { bubbles: true }));
  await s(120);
  out.stayOpenOnPopupClick = overlay.classList.contains('is-open');
  /* 点遮罩空白关闭 */
  backdrop.dispatchEvent(new win.MouseEvent('click', { bubbles: true }));
  await s(460);
  out.closedByBackdrop = !overlay.classList.contains('is-open') && overlay.style.display === 'none';
  out.residual = {
    display: overlay.style.display,
    pointerEvents: overlay.style.pointerEvents,
    popupTransform: popup.style.transform,
    popupOpacity: popup.style.opacity,
    backdropOpacity: backdrop.style.opacity,
    backdropTransition: backdrop.style.transition,
  };
  /* Esc 关闭 */
  dsh.__cz.openCardOverlay();
  await s(460);
  const reopened = overlay.classList.contains('is-open');
  cd.dispatchEvent(new win.KeyboardEvent('keydown', { key: 'Escape', bubbles: true }));
  await s(460);
  out.closedByEsc = reopened && !overlay.classList.contains('is-open');
  out.escResidualDisplay = overlay.style.display;
  return out;
})()
"""

STOP = r"""
(async () => {
  const s = (ms) => new Promise(r => setTimeout(r, ms));
  const dsh = document.querySelector('#tabDsh iframe').contentWindow;
  const cd = dsh.__cz.canvasDoc();
  if (/stage-running/.test(cd.getElementById('practiceStage').className)) dsh.__cz.togglePractice();
  await s(2600);
  return true;
})()
"""


def evaluate(ws, expression):
    res = ws.call("Runtime.evaluate", {"expression": expression, "returnByValue": True, "awaitPromise": True})
    if "exceptionDetails" in res:
        raise RuntimeError(str(res["exceptionDetails"])[:400])
    return res.get("result", {}).get("value")


def open_page(ws, base, w, h, mobile, cookie=""):
    ws.call("Page.enable")
    ws.call("Runtime.enable")
    if cookie:
        ws.call("Network.enable")
        ws.call("Network.setCookie", {
            "name": "dizical_session", "value": cookie, "url": base.rstrip("/"),
            "path": "/", "httpOnly": True, "secure": False, "sameSite": "Lax",
        })
    ws.call("Emulation.setDeviceMetricsOverride",
            {"width": w, "height": h, "deviceScaleFactor": 1, "mobile": mobile})
    ws.call("Emulation.setTouchEmulationEnabled", {"enabled": mobile, "maxTouchPoints": 5})
    ws.events.clear()
    ws.call("Page.navigate", {"url": base.rstrip("/") + "/practice"})
    for _ in range(45):
        if evaluate(ws, "document.readyState === 'complete' && !!(document.querySelector('#tabDsh iframe')||{}).contentWindow?.__cz"):
            time.sleep(0.8)
            return True
        time.sleep(1)
    return False


def drain_errors(ws):
    evaluate(ws, "1")
    out = []
    for ev in ws.events:
        details = (ev.get("params") or {}).get("exceptionDetails") or {}
        exc = details.get("exception") or {}
        text = exc.get("description") or details.get("text")
        if text:
            out.append(str(text).splitlines()[0][:160])
    ws.events.clear()
    return out


def check(name, requirement, expected, observed):
    ok = expected(observed) if callable(expected) else observed == expected
    return {"id": name, "status": "PASS" if ok else "FAIL", "requirement": requirement, "observed": observed}


def same_geometry(a, b, tol=0.5):
    if not a or not b:
        return False
    return all(abs((a.get(k) or 0) - (b.get(k) or 0)) <= tol for k in ("t", "b", "l", "r", "w", "h"))


def same_vertical(a, b, tol=0.5):
    if not a or not b:
        return False
    return all(abs((a.get(k) or 0) - (b.get(k) or 0)) <= tol for k in ("t", "b", "h"))


LAYER_KEYS = ("dash-session", "readout", "ruler-wrap", "dash-session-chips")


def run_viewport(ws, base, w, h, mobile, label, cookie):
    results = []
    ws.events.clear()
    if not open_page(ws, base, w, h, mobile, cookie):
        return [{"id": "load", "status": "FAIL", "requirement": "/practice 默认进入练习助手 new（#tabDsh）", "observed": "canvas 未就绪"}]
    evaluate(ws, SELECT)
    time.sleep(0.5)
    prep = evaluate(ws, MEASURE)
    if not isinstance(prep, dict) or prep.get("notReady"):
        return [{"id": "load", "status": "FAIL", "requirement": "A 卡可测量", "observed": prep}]
    prep["errs"] = drain_errors(ws)

    results.append(check(
        "order", "面板主区是四层：session → 读数 → 通栏刻度尺 → 尺下备选胶囊",
        expected=["dash-session", "readout", "ruler-wrap", "dash-session-chips"],
        observed=prep.get("layerOrder")))
    layer_values = [prep["layers"].get(k) for k in LAYER_KEYS]
    results.append(check(
        "layers", "四层纵向互不重叠且都在安全区",
        lambda _: all(layer_values) and all(layer_values[i]["b"] <= layer_values[i + 1]["t"] for i in range(3))
                  and prep["main"]["t"] <= layer_values[0]["t"]
                  and layer_values[-1]["b"] <= prep["panel"]["h"],
        {k: prep["layers"].get(k) for k in LAYER_KEYS}))
    results.append(check("cover", "A 卡不再保留封面 DOM", lambda n: n == 0, prep.get("coverCount")))
    results.append(check(
        "session_font", "session 标题 16px / 700",
        lambda o: o.get("sessionFont") == "16px" and str(o.get("sessionWeight")) == "700",
        {"sessionFont": prep.get("sessionFont"), "sessionWeight": prep.get("sessionWeight")}))
    results.append(check(
        "session_center", "session 标题单行居中，左右不贴边",
        lambda o: (o.get("centerDiff") is not None and o["centerDiff"] <= 1)
                  and o.get("text") is not None
                  and o["text"]["h"] <= 21
                  and o["text"]["l"] >= 4
                  and o["panelW"] - o["text"]["r"] >= 4,
        {"centerDiff": prep.get("sessionCenterDiff"), "text": prep.get("sessionText"),
         "panelW": (prep.get("panel") or {}).get("w")}))
    results.append(check(
        "digits", "读数数字高 74px，单位「分钟」36px",
        lambda o: o.get("digitsHeight") == "74px" and o.get("unitFont") == "36px" and o.get("readoutH") == 74,
        {"digitsHeight": prep.get("digitsHeight"), "unitFont": prep.get("unitFont"),
         "readoutH": (prep["layers"].get("readout") or {}).get("h")}))
    results.append(check(
        "ruler", "刻度尺占满 panel-main 宽度并与左右沿对齐",
        lambda o: o["ruler"] is not None and o["main"] is not None
                  and abs(o["ruler"]["w"] - o["main"]["w"]) <= 1
                  and abs(o["ruler"]["l"] - o["main"]["l"]) <= 1,
        {"ruler": prep.get("ruler"), "main": prep.get("main")}))
    results.append(check(
        "chips", "备选胶囊在刻度尺下方，留出藤蔓与凹拱安全距离",
        lambda o: o["count"] > 0
                  and o["chipsDisplay"] == "flex"
                  and o["chipsVisibility"] == "visible"
                  and o["chipsAriaHidden"] is None
                  and o["chips"]["t"] >= o["ruler"]["b"] + 10
                  and o["vineToChips"] is not None and o["vineToChips"] > 0
                  and o["chipsToNotch"] is not None and o["chipsToNotch"] >= 10
                  and o["chip"]["h"] == 28,
        {"count": prep.get("chipsCount"), "chips": prep.get("chips"), "ruler": prep.get("ruler"),
         "chipsDisplay": prep.get("chipsDisplay"), "chipsVisibility": prep.get("chipsVisibility"),
         "chipsAriaHidden": prep.get("chipsAriaHidden"),
         "vineToChips": prep.get("vineToChips"), "chipsToNotch": prep.get("chipsToNotch"),
         "chip": prep.get("chip")}))
    results.append(check(
        "no_overflow", "屏幕面板无纵向/横向滚动溢出",
        lambda o: o is not None and o["scrollH"] <= o["clientH"] + 1 and o["scrollW"] <= o["clientW"] + 1,
        prep.get("panelOverflow")))
    results.append(check("prep_noerr", "准备态无 JS 错误", lambda e: not e, prep.get("errs")))

    chip_probe = evaluate(ws, CHIP_PROBE)
    results.append(check(
        "chip_stable",
        "点另一枚 session 胶囊：原位高亮，顺序/节点/焦点/滚动位不变，选中态可见",
        lambda o: isinstance(o, dict) and o.get("ready")
                  and o["sameOrder"] and o["sameNodes"]
                  and o["initialActive"] != o["targetIndex"]
                  and o["activeCount"] == 1 and o["activeIndex"] == o["targetIndex"]
                  and o["pressed"][o["targetIndex"]] == "true"
                  and all(p == "false" for i, p in enumerate(o["pressed"]) if i != o["targetIndex"])
                  and o["focusSame"] and o["sigSame"]
                  and abs(o["scrollAfter"] - o["scrollBefore"]) <= 0.5
                  and o["sessText"] == o["targetText"]
                  and o["activeColor"] != o["inactiveColor"]
                  and o["borderColor"] == o["activeColor"]
                  and "inset" in o["shadow"] and "3px" in o["shadow"],
        chip_probe))

    arrows = evaluate(ws, ARROW_PROBE)
    results.append(check(
        "chips_arrows",
        "chips 左右提示三角四态按需显隐（未溢出无 / 最左仅右 / 中间双 / 最右仅左），pointer-events:none 且 .panel-main 仍 4 个直接子节点",
        lambda o: isinstance(o, dict) and o.get("ready")
                  and o["max"] > 1
                  and o["leftEdge"]["hostR"] and not o["leftEdge"]["hostL"]
                  and o["leftEdge"]["r"] > 0.5 and o["leftEdge"]["l"] <= 0.02
                  and o["mid"]["hostL"] and o["mid"]["hostR"]
                  and o["mid"]["l"] > 0.5 and o["mid"]["r"] > 0.5
                  and o["right"]["hostL"] and not o["right"]["hostR"]
                  and o["right"]["l"] > 0.5 and o["right"]["r"] <= 0.02
                  and not o["noOverflow"]["hostL"] and not o["noOverflow"]["hostR"]
                  and o["noOverflow"]["l"] <= 0.02 and o["noOverflow"]["r"] <= 0.02
                  and o.get("pe") == "none" and o.get("peR") == "none"
                  and o.get("mainKids") == 4
                  and o.get("allChips") is True
                  and o.get("arrowY") == o.get("expectArrowY")
                  and o["restored"]["chips"] == o["boxKids"],
        arrows))

    overlay_probe = evaluate(ws, OVERLAY_PROBE)
    results.append(check(
        "overlay_band",
        "练习卡遮罩挂画布 body 顶层、fixed 铺满可视带，暗层/毛玻璃归 .cz-card-overlay-backdrop（±1px）",
        lambda o: isinstance(o, dict)
                  and o.get("parentTag") == "BODY"
                  and o.get("overlayPos") == "fixed"
                  and o.get("opened")
                  and o["backdropRect"] is not None
                  and abs(o["backdropRect"]["t"] - o["band"]["t"]) <= 1
                  and abs(o["backdropRect"]["h"] - o["band"]["h"]) <= 1
                  and abs(o["backdropRect"]["l"] - o["overlayRect"]["l"]) <= 1
                  and abs(o["backdropRect"]["w"] - o["overlayRect"]["w"]) <= 1
                  and o["overlayRect"]["l"] <= 1
                  and o["overlayRect"]["w"] >= o["docClientW"] - 16
                  and o.get("backdropBg") not in ("rgba(0, 0, 0, 0)", "transparent", "", None)
                  and "blur" in (o.get("backdropFilter") or "")
                  and float(o.get("backdropOpacity") or 0) > 0.5,
        overlay_probe))
    results.append(check(
        "overlay_interaction",
        "弹窗留在可视带内；点卡片本体不关、点遮罩与 Esc 关闭且无残留 inline style",
        lambda o: isinstance(o, dict)
                  and o["popupRect"]["t"] >= o["band"]["t"] - 1
                  and o["popupRect"]["b"] <= o["band"]["t"] + o["band"]["h"] + 1
                  and o.get("stayOpenOnPopupClick") and o.get("closedByBackdrop") and o.get("closedByEsc")
                  and o["residual"]["display"] == "none"
                  and o["residual"]["pointerEvents"] == ""
                  and o["residual"]["popupTransform"] == ""
                  and o["residual"]["popupOpacity"] == ""
                  and o["residual"]["backdropOpacity"] == ""
                  and o["residual"]["backdropTransition"] == ""
                  and o.get("escResidualDisplay") == "none",
        overlay_probe))

    evaluate(ws, START)
    run = evaluate(ws, MEASURE)
    run["errs"] = drain_errors(ws)
    run_arrows = evaluate(ws, RUN_ARROW_PROBE)
    results.append(check(
        "chips_arrows_run",
        "计时态左右提示三角完全不可见（opacity 0 + 父容器类清空）",
        lambda o: isinstance(o, dict) and o.get("ready") and o.get("mode") == "run"
                  and float(o.get("l") or 0) == 0 and float(o.get("r") or 0) == 0
                  and not o.get("hostL") and not o.get("hostR"),
        run_arrows))
    results.append(check(
        "running", "点击开始进入计时态",
        lambda s: "stage-running" in (s or ""), run.get("stageClass")))
    results.append(check(
        "chips_hidden", "计时态备选胶囊隐去视觉但保留整行占位",
        lambda o: o.get("visibility") == "hidden"
                  and o.get("display") == "flex"
                  and o.get("ariaHidden") == "true"
                  and o["chips"]["h"] == o["prepChips"]["h"]
                  and same_geometry(o["chips"], o["prepChips"]),
        {"visibility": run.get("chipsVisibility"), "display": run.get("chipsDisplay"),
         "ariaHidden": run.get("chipsAriaHidden"), "chips": run.get("chips"), "prepChips": prep.get("chips")}))
    results.append(check(
        "unit_hidden", "计时态单位「分钟」隐藏", lambda d: d == "none", run.get("unitDisplay")))
    results.append(check(
        "geometry_stable", "开始计时后卡片/四层/底壳位置与宽度不变（±0.5px）",
        lambda o: same_geometry(run.get("panel"), prep.get("panel"))
                  and same_geometry(run.get("main"), prep.get("main"))
                  and all(same_vertical(run["layers"].get(k), prep["layers"].get(k)) for k in LAYER_KEYS)
                  and all(same_geometry(run["layers"].get(k), prep["layers"].get(k))
                          for k in ("dash-session", "ruler-wrap", "dash-session-chips"))
                  and abs((run["layers"]["readout"]["l"] + run["layers"]["readout"]["r"]) / 2
                          - (prep["layers"]["readout"]["l"] + prep["layers"]["readout"]["r"]) / 2) <= 0.5
                  and same_geometry(run.get("knob"), prep.get("knob"))
                  and same_geometry(run.get("speakerL"), prep.get("speakerL")),
        {"panel": {"prep": prep.get("panel"), "run": run.get("panel")},
         "main": {"prep": prep.get("main"), "run": run.get("main")},
         "knob": {"prep": prep.get("knob"), "run": run.get("knob")}}))
    results.append(check(
        "run_session", "计时态 session 仍单行居中且不压字",
        lambda o: o.get("session") is not None
                  and o.get("centerDiff") is not None and o["centerDiff"] <= 1
                  and o["sessionText"]["h"] <= 21,
        {"centerDiff": run.get("sessionCenterDiff"), "session": run.get("session"),
         "sessionText": run.get("sessionText")}))
    results.append(check(
        "run_no_overflow", "计时态屏幕面板无溢出",
        lambda o: o is not None and o["scrollH"] <= o["clientH"] + 1 and o["scrollW"] <= o["clientW"] + 1,
        run.get("panelOverflow")))
    results.append(check("run_noerr", "计时态无 JS 错误", lambda e: not e, run.get("errs")))

    evaluate(ws, STOP)
    back = evaluate(ws, MEASURE)
    back["errs"] = drain_errors(ws)
    results.append(check(
        "back_prep", "停止后回到准备态且几何不变",
        lambda o: "stage-running" not in (o.get("stage") or "")
                  and same_geometry(o.get("panel"), prep.get("panel"))
                  and same_geometry(o.get("main"), prep.get("main"))
                  and o.get("chipsCount", 0) > 0,
        {"stage": back.get("stageClass"), "panel": back.get("panel"), "main": back.get("main"),
         "chipsCount": back.get("chipsCount")}))
    results.append(check("back_noerr", "回到准备态无 JS 错误", lambda e: not e, back.get("errs")))
    return results


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8797")
    ap.add_argument("--cdp", type=int, default=9223)
    ap.add_argument("--cookie", default=os.environ.get("DIZICAL_SESSION", ""))
    ap.add_argument("--report", default="")
    args = ap.parse_args()

    ws = connect(args.cdp)
    report = {"base": args.base, "cdp": args.cdp, "viewports": {}}
    failed = 0
    for w, h, mobile, label in VIEWPORTS:
        rows = run_viewport(ws, args.base, w, h, mobile, label, args.cookie)
        report["viewports"][label] = rows
        print(f"\n## {label}")
        for row in rows:
            mark = row["status"]
            failed += 1 if mark != "PASS" else 0
            print(f"  [{mark}] {row['requirement']} → {json.dumps(row['observed'], ensure_ascii=False)[:260]}")

    if args.report:
        with open(args.report, "w", encoding="utf-8") as fh:
            json.dump(report, fh, ensure_ascii=False, indent=1)
        print(f"\nreport → {args.report}")
    print(f"\n{'ALL PASS' if failed == 0 else str(failed) + ' FAILED'}")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
