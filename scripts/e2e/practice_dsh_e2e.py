#!/usr/bin/env python3
"""练习助手 NEW 端到端验收（浏览器 + CDP，无第三方依赖）。

判据来自 pstack `principle-prove-it-works`（跑真件）与
`principle-test-behavior-not-implementation`（只断言可观察行为）。

用法：
    python3 scripts/e2e/practice_dsh_e2e.py --base http://127.0.0.1:8797 --cdp 9223

前置：预览服务已在 --base 起好；headless Chrome 已带 --remote-debugging-port。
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
        # CDP 事件（Runtime.exceptionThrown 等）没有 id，call() 里顺手攒起来，
        # 「无 JS 错误」才能是真的断言（页面内的 window.onerror 会在 iframe 重建时丢监听）。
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
]

MEASURE = r"""
(() => {
  const host = document.querySelector('#tabDsh iframe');
  if (!host || !host.contentWindow || !host.contentWindow.__cz) return {notReady: true};
  const dsh = host.contentWindow;
  const cd = dsh.__cz.canvasDoc();
  const aFrame = cd.querySelector('.cz-mod[data-mod="A"] > iframe');
  const ad = aFrame ? aFrame.contentDocument : null;
  const q = (sel) => cd.querySelector(sel);
  const bar = cd.getElementById('pkCardExposedBar');
  const chips = ad && ad.getElementById('dashSessionChips');
  const rect = (el) => { const b = el && el.getBoundingClientRect(); return b ? {t:+b.top.toFixed(1), b:+b.bottom.toFixed(1), h:+b.height.toFixed(1), w:+b.width.toFixed(1), l:+b.left.toFixed(1), r:+b.right.toFixed(1)} : null; };
  const svg = ad && ad.querySelector('#readoutDigits svg');
  const frame = ad && ad.getElementById('dashCoverFrame');
  const sess = ad && ad.getElementById('dashSessionText');
  const sessTextBox = ad && ad.querySelector('.dash-session-v');
  const unitEl = ad && ad.querySelector('.readout-unit');
  const lum = (c) => { const m = c.match(/[\d.]+/g).map(Number);
    const a = m.slice(0,3).map(v => { v/=255; return v<=0.03928 ? v/12.92 : Math.pow((v+0.055)/1.055, 2.4); });
    return 0.2126*a[0] + 0.7152*a[1] + 0.0722*a[2]; };
  // 背景取屏幕渐变 46% 处的实色 token（数字就落在这一段），不再靠祖先 inline
  // --dash-surface-soft 猜：深墨皮肤下那条 inline 仍是浅色，会把对比度算成 1.4 的假阴性。
  const toRgb = (c) => {
    const h = c.trim();
    if (!h.startsWith('#')) return h;
    const v = h.length === 4 ? h.slice(1).split('').map(x => x + x).join('') : h.slice(1);
    return 'rgb(' + [0, 2, 4].map(i => parseInt(v.slice(i, i + 2), 16)).join(',') + ')';
  };
  let bg = '';
  const panelEl = ad && ad.querySelector('.panel');
  if (panelEl) { const mid = ad.defaultView.getComputedStyle(panelEl).getPropertyValue('--screen-mid').trim();
    if (mid) bg = toRgb(mid); }
  if (!bg) {
    bg = 'rgb(255,253,251)';
    let walk = ad && ad.querySelector('.dash');
    while (walk) { const c = walk.style && walk.style.getPropertyValue('--dash-surface-soft');
      if (c) { bg = c.trim(); break; } walk = walk.parentElement; }
  }
  let contrast = null;
  if (svg) {
    const fg = getComputedStyle(svg).color;
    const L1 = lum(fg), L2 = lum(bg);
    contrast = +(((Math.max(L1,L2)+0.05)/(Math.min(L1,L2)+0.05)).toFixed(2));
  }
  return {
    stage: (cd.getElementById('practiceStage') || {}).className || '',
    subject: (cd.getElementById('pkCcgName') || {}).textContent || '',
    session: sess ? sess.textContent : null,
    bar: bar ? Object.assign(rect(bar), {clipped: bar.scrollHeight > bar.clientHeight + 1}) : null,
    /* 261201 R4：选段入口已从卡面搬进屏幕。判据必须读真实卡槽底边，
       否则 top:-36px 的几何恒等式（gapMain 恒 6）会让断言永远为真。 */
    chips: chips && !chips.hasAttribute('hidden') ? (() => {
      const c = chips.getBoundingClientRect();
      const panel = ad.querySelector('.panel').getBoundingClientRect();
      const main = ad.querySelector('.panel-main').getBoundingClientRect();
      const fr = aFrame.getBoundingClientRect();
      const barBottom = bar ? +(bar.getBoundingClientRect().bottom - fr.top).toFixed(1) : null;
      return Object.assign(rect(chips), {
        count: chips.children.length,
        gapTop: +(c.top - panel.top).toFixed(1),
        gapMain: +(main.top - c.bottom).toFixed(1),
        gapBar: barBottom == null ? null : +(c.top - barBottom).toFixed(1)
      });
    })() : null,
    digits: rect(svg),
    cover: rect(frame),
    /* 261202 R8：读数固定在 session 下 10px，缩略图下移对齐读数中心；session 文本与读数整组水平居中。 */
    sessionRect: rect(sess ? sess.closest('.dash-session') : null),
    sessionTextBox: rect(sessTextBox),
    unitRect: rect(unitEl),
    panelRect: rect(ad && ad.querySelector('.panel')),
    pillRect: rect(ad && ad.querySelector('#bpmToggleBtn')),
    bannerMask: (() => { const el = ad && ad.querySelector('.dash-session'); if (!el) return '';
      const cs = getComputedStyle(el); return cs.maskImage || cs.webkitMaskImage || ''; })(),
    contrast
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
  await s(1600);
  return {id: pick.id, name: pick.name};
})()
"""

START = r"""
(async () => {
  const s = (ms) => new Promise(r => setTimeout(r, ms));
  const dsh = document.querySelector('#tabDsh iframe').contentWindow;
  const cd = dsh.__cz.canvasDoc();
  if (!/stage-running/.test(cd.getElementById('practiceStage').className)) dsh.__cz.togglePractice();
  await s(2600);
  return true;
})()
"""

def evaluate(ws, expression):
    res = ws.call("Runtime.evaluate", {"expression": expression, "returnByValue": True, "awaitPromise": True})
    if "exceptionDetails" in res:
        raise RuntimeError(str(res["exceptionDetails"])[:400])
    return res.get("result", {}).get("value")


def open_page(ws, base, w, h, mobile):
    ws.call("Page.enable")
    ws.call("Runtime.enable")
    ws.call("Emulation.setDeviceMetricsOverride",
            {"width": w, "height": h, "deviceScaleFactor": 1, "mobile": mobile})
    ws.call("Emulation.setTouchEmulationEnabled", {"enabled": mobile, "maxTouchPoints": 5})
    # Runtime.enable 可能把上一个文档遗留的未捕获异常补报上来，导航前清一次。
    ws.events.clear()
    ws.call("Page.navigate", {"url": base.rstrip("/") + "/practice"})
    for _ in range(45):
        if evaluate(ws, "document.readyState === 'complete' && !!(document.querySelector('#tabDsh iframe')||{}).contentWindow?.__cz"):
            time.sleep(0.8)
            return True
        time.sleep(1)
    return False


def drain_errors(ws):
    """把 CDP 攒下的未捕获异常取出来并清空。
    window.onerror 装在模块 iframe 里，iframe 一重建监听就丢；CDP 的 Runtime.exceptionThrown
    按 context 上报，跨帧也收得到。"""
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
    return {"status": "PASS" if ok else "FAIL", "requirement": requirement, "observed": observed}


def run_viewport(ws, base, w, h, mobile, label):
    results = []
    ws.events.clear()
    if not open_page(ws, base, w, h, mobile):
        return [{"status": "FAIL", "requirement": "页面可加载", "observed": "canvas 未就绪"}]
    picked = evaluate(ws, SELECT)
    time.sleep(0.6)
    prep = evaluate(ws, MEASURE)
    prep["errs"] = drain_errors(ws)

    results.append(check("subject", "准备态露出条显示所选科目名", lambda o: bool(o) and o in picked["name"], prep["subject"]))
    results.append(check("session", "曲名区显示当前 session", lambda o: bool(o) and o != "" and "未选" not in o, prep["session"]))
    results.append(check("chips", "屏幕内有可点 session 选择器，落在卡槽下沿与封面之间",
                         lambda c: (bool(c) and c["count"] > 0 and c["gapMain"] >= 0
                                    and c["gapBar"] is not None and c["gapBar"] >= 0),
                         prep["chips"]))
    results.append(check("bar", "露出条不裁切", lambda b: bool(b) and not b["clipped"], prep["bar"]))
    results.append(check("cover", "缩略图与读数同高且中心对齐；session 在读数上方 10px 不压字",
                         lambda _: (prep.get("sessionRect") is not None
                                    and abs(prep["cover"]["h"] - prep["digits"]["h"]) <= 1
                                    and abs(prep["cover"]["t"] + prep["cover"]["b"]
                                            - prep["digits"]["t"] - prep["digits"]["b"]) <= 4
                                    and prep["sessionRect"]["b"] <= prep["digits"]["t"] - 6),
                         {"cover": prep["cover"], "digits": prep["digits"], "session": prep.get("sessionRect")}))
    results.append(check("banner", "session 标题通栏：左右各 2px 安全边、按屏居中、两端渐隐",
                         lambda _: (prep.get("sessionTextBox") is not None and prep.get("panelRect") is not None
                                    and abs(prep["sessionTextBox"]["l"] + prep["sessionTextBox"]["r"]
                                            - prep["panelRect"]["l"] - prep["panelRect"]["r"]) <= 4
                                    and abs(prep["sessionRect"]["l"] - prep["panelRect"]["l"] - 2) <= 1.5
                                    and abs(prep["panelRect"]["r"] - prep["sessionRect"]["r"] - 2) <= 1.5
                                    and "linear-gradient" in (prep.get("bannerMask") or "")),
                         {"session": prep.get("sessionRect"), "panel": prep.get("panelRect"),
                          "text": prep.get("sessionTextBox"), "mask": (prep.get("bannerMask") or "")[:60]}))
    results.append(check("gap", "标题与 session 备选胶囊间距 >= 16px",
                         lambda _: (prep.get("sessionTextBox") is not None and prep.get("chips") is not None
                                    and prep["sessionTextBox"]["t"] - prep["chips"]["b"] >= 16),
                         {"titleTop": (prep.get("sessionTextBox") or {}).get("t"),
                          "chipsBottom": (prep.get("chips") or {}).get("b")}))
    results.append(check("pill", "BPM 胶囊距屏底 >= 10px",
                         lambda _: (prep.get("pillRect") is not None and prep.get("panelRect") is not None
                                    and prep["panelRect"]["b"] - prep["pillRect"]["b"] >= 10),
                         {"panelBottom": (prep.get("panelRect") or {}).get("b"),
                          "pillBottom": (prep.get("pillRect") or {}).get("b")}))
    results.append(check("contrast", "读数对背景对比度 >= 4.5:1", lambda c: (c or 0) >= 4.5, prep["contrast"]))
    results.append(check("noerr", "准备态无 JS 错误", lambda e: not e, prep["errs"]))

    evaluate(ws, START)
    run = evaluate(ws, MEASURE)
    run["errs"] = drain_errors(ws)
    results.append(check("running", "点击开始进入计时态", lambda s: "stage-running" in (s or ""), run["stage"]))
    # 槽高由画布几何决定（横屏 46 / feed 77 / 手机 39），只锁上限与不裁切
    results.append(check("runbar", "计时态露出条不裁切且不超过槽位上限 96px",
                         lambda b: bool(b) and not b["clipped"] and b["h"] <= 96, run["bar"]))
    results.append(check("runsession", "计时态卡面不再承载 session，曲名仍在读数旁",
                         lambda _: bool(run["session"]) and "未选" not in run["session"],
                         {"session": run["session"]}))
    results.append(check("runerr", "计时态无 JS 错误", lambda e: not e, run["errs"]))
    return results


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8797")
    ap.add_argument("--cdp", type=int, default=9223)
    ap.add_argument("--report", default="")
    args = ap.parse_args()

    ws = connect(args.cdp)
    report = {"base": args.base, "cdp": args.cdp, "viewports": {}}
    failed = 0
    for w, h, mobile, label in VIEWPORTS:
        rows = run_viewport(ws, args.base, w, h, mobile, label)
        report["viewports"][label] = rows
        print(f"\n## {label}")
        for row in rows:
            mark = row["status"]
            failed += 1 if mark != "PASS" else 0
            print(f"  [{mark}] {row['requirement']} → {json.dumps(row['observed'], ensure_ascii=False)}")

    if args.report:
        with open(args.report, "w", encoding="utf-8") as fh:
            json.dump(report, fh, ensure_ascii=False, indent=1)
        print(f"\nreport → {args.report}")
    print(f"\n{'ALL PASS' if failed == 0 else str(failed) + ' FAILED'}")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
