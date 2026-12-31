"""Stage 维报告矢量 PDF 渲染引擎（服务端 Typst，无状态直出）。

核心契约（Phase 2 / 07-phase2-implementation-ruling.md §3）：
- build_export_context(): 把 /stage-detail 的 payload 转成 Typst 纯展示 JSON，
  所有时长走 duration_fmt.fmt()/short()，速度预格式化 f"{note}={bpm}"，补齐 reps。
- find_missing_glyphs(ctx): 运行期 <0.2ms 码点巡检，与 cmap_ranges.json 并集比对。
- compile_stage_pdf_sync(): typst.compile(...), sys_inputs 内存传参, ignore_system_fonts=True。
- render_stage_pdf(): FastAPI 路由唯一入口, Semaphore(2) + asyncio.to_thread + 15s 超时。
- --self-check: 构建期硬门禁（Dockerfile RUN），校验 4 字体 + cmap_ranges.json，编译
  subject/table/group 三模板，断言零缺字 + %PDF- 头，失败非零退出。
"""
from __future__ import annotations

import asyncio
import weakref
import json
import logging
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional, Tuple

import typst

from src.kid_app.duration_fmt import fmt as fmt_dur, short as short_dur, pick_seconds

logger = logging.getLogger("stage-pdf")

TYPST_DIR = Path(__file__).resolve().parent / "templates" / "typst"
FONTS_DIR = Path(__file__).resolve().parents[2] / "assets" / "fonts"
CMAP_MANIFEST = FONTS_DIR / "cmap_ranges.json"

# 每个事件循环各持一个信号量 (见 render_stage_pdf 的说明)。
# 用 WeakKeyDictionary: 循环被关闭/回收后, 对应信号量自动释放, 不泄漏。
_SEMAPHORES_BY_LOOP: "weakref.WeakKeyDictionary[Any, asyncio.Semaphore]" = weakref.WeakKeyDictionary()


def _semaphore_for(loop: Any) -> asyncio.Semaphore:
    """取当前事件循环专属的并发信号量 (懒建, 避免跨 loop 复用报错)."""
    sem = _SEMAPHORES_BY_LOOP.get(loop)
    if sem is None:
        sem = asyncio.Semaphore(2)
        _SEMAPHORES_BY_LOOP[loop] = sem
    return sem
_COMPILE_TIMEOUT_SEC = 15.0

ExportView = Literal["subject", "table", "group", "day"]

# 前端「按天」视图 id = day, Typst 模板文件名 = stage_group.typ
_VIEW_TEMPLATE = {"subject": "subject", "table": "table", "group": "group", "day": "group"}

# ── cmap_ranges 加载（运行期零 fontTools 依赖，纯 JSON 二分查找） ──
_CMAP_RANGES: Optional[List[Tuple[int, int]]] = None


def _load_cmap_ranges() -> List[Tuple[int, int]]:
    """加载 cmap_ranges.json（{"fonts":[...], "codepoint_ranges":[[lo,hi],...]}）。"""
    try:
        raw = json.loads(CMAP_MANIFEST.read_text(encoding="utf-8"))
    except FileNotFoundError:
        logger.warning("[stage-pdf] cmap_ranges.json 缺失，缺字巡检降级为全放行")
        return None  # 必须返回 None: 返回 [] 会被当成「空字库」→ 所有字符都误报缺字
    codepoint_ranges = raw.get("codepoint_ranges") or []
    ranges = [(int(a), int(b)) for a, b in codepoint_ranges]
    ranges.sort()
    return ranges


def _in_cmap(ch: str) -> bool:
    cp = ord(ch)
    if _CMAP_RANGES is None:
        return True  # 缺清单→不拦截（构建期会阻断）
    lo, hi = 0, len(_CMAP_RANGES) - 1
    while lo <= hi:
        mid = (lo + hi) // 2
        a, b = _CMAP_RANGES[mid]
        if a <= cp <= b:
            return True
        if cp < a:
            hi = mid - 1
        else:
            lo = mid + 1
    return False


_CMAP_RANGES = _load_cmap_ranges()


# ── 内部工具 ──
def _iso10(v: Any) -> Optional[str]:
    if v is None or v == "":
        return None
    s = str(v)[:10]
    try:
        __import__("datetime").date.fromisoformat(s)
        return s
    except Exception:
        return None


def _fmt_seconds(seconds: Any, minutes: Any = 0) -> str:
    return fmt_dur(pick_seconds(seconds, minutes)) or ""


def _short_seconds(seconds: Any, minutes: Any = 0) -> str:
    return short_dur(pick_seconds(seconds, minutes)) or "-"


def _tempo(note: Any, bpm: Any) -> str:
    try:
        b = int(bpm)
    except Exception:
        return "-"
    if b <= 0:
        return "-"
    return f"{note or '♩'}={b}"


def _tempo_span(bpms: List[int], note: Any = "♩") -> str:
    bpms = [int(b) for b in bpms if b]
    if not bpms:
        return ""
    mn, mx = min(bpms), max(bpms)
    if mn == mx:
        return f"{note}={mn}"
    return f"{note}={mn} → {mx}"


# ── build_export_context ──
def build_export_context(
    payload: dict,
    view: ExportView = "subject",
    include_assign: bool = False,
) -> dict:
    """将 _build_stage_detail_payload + _filter_payload_by_days 的输出转为 Typst 纯展示 JSON。

    硬要求：
    1. 所有时长统一走 duration_fmt（fmt() 用于总/日/科时长，short() 用于单次时长），严禁裸分钟整数。
    2. 速度统一预格式化：bpm > 0 时 f"{note}={bpm}"，否则 "-"；同科速度跨度 min==max 显示单值，否则 f"{note}={min_b} → {max_b}"。
    3. 补齐 reps_text（f"{reps}遍" 或 "-"）与科目合计 reps_total（None 时不展示）。
    4. 生成 range（中文起止日）与 yymmdd 文件名段，确保负序早期大课 (stage_order < 0) 也安全不报 None 错。
    """
    stage_order = payload.get("stage_order")
    stage_start = payload.get("stage_start") or ""
    stage_end = payload.get("stage_end") or ""
    lesson_date = payload.get("lesson_date") or ""
    effective_end = payload.get("effective_end") or stage_end or ""

    def _cn_date(iso: Optional[str]) -> str:
        if not iso or len(iso) < 10:
            return iso or ""
        y, m, d = iso[:10].split("-")
        return f"{int(m)}月{int(d)}日"

    # range（中文起止日）：正序用 stage_start~stage_end，负序早期大课用 lesson_date
    try:
        is_legacy = bool(payload.get("is_legacy")) or (stage_order is not None and float(stage_order) < 0)
    except Exception:
        is_legacy = False

    if is_legacy:
        range_zh = f"上课日 {_cn_date(lesson_date) or lesson_date}" if lesson_date else "早期大课"
        start_iso = _iso10(stage_start) or _iso10(lesson_date)
    else:
        s = _cn_date(stage_start) if stage_start else ""
        e = _cn_date(stage_end) if stage_end else ""
        range_zh = f"{s} ~ {e}" if s or e else ""
        start_iso = _iso10(stage_start) or _iso10(effective_end)

    if is_legacy:
        # 负序早期大课: 库里的 stage_end 全是重叠的 2026-03-14 (12 期都一样),
        # 拿它当截止日会误导老师, 也让文件名带上一段并不存在的区间。
        # 与 range_zh 口径一致: 用上课日 lesson_date。
        effective_end = ""
        end_iso = _iso10(lesson_date) or _iso10(stage_start)
    else:
        end_iso = _iso10(stage_end) if stage_end else _iso10(effective_end)

    def _yymmdd(iso: Optional[str]) -> str:
        if not iso or len(iso) < 10:
            return "000000"
        return iso[:4][2:] + iso[5:7] + iso[8:10]

    start_yy = _yymmdd(start_iso)
    end_yy = _yymmdd(end_iso or start_iso)

    summary = payload.get("summary") or {}
    total_seconds = int(summary.get("total_seconds") or 0)
    total_minutes = int(summary.get("total_minutes") or 0)
    practice_days = int(summary.get("practice_days") or 0)
    session_count = int(summary.get("session_count") or 0)
    item_count = int(summary.get("item_count") or 0)

    # by_item 预处理（带时长占比、遍数、速度跨度）
    by_item_in = payload.get("by_item") or []
    by_item_out: List[dict] = []
    item_totals_sec = sum(
        pick_seconds(it.get("seconds"), it.get("minutes")) for it in by_item_in
    )
    for idx, it in enumerate(by_item_in):
        iid = it.get("item_id")
        name = it.get("item_name") or f"科目{iid}" if iid is not None else "未知科目"
        secs = int(pick_seconds(it.get("seconds"), it.get("minutes")))
        mins = int(it.get("minutes") or 0)
        pct = round(secs / item_totals_sec * 100) if item_totals_sec else 0
        bpms: List[int] = []
        reps_total = None
        # 音符: 收集该科实际使用的主音符 (有 ♪ 的科目不能被错印成 ♩)
        notes_seen: List[str] = []
        for day in (payload.get("days") or []):
            for g in (day.get("groups") or []):
                if g.get("item_id") != iid:
                    continue
                # reps 在 session 上 (group 层没有 reps 字段)
                if g.get("reps") is not None and reps_total is None:
                    reps_total = g.get("reps")
                for s in (g.get("sessions") or []):
                    b = s.get("tempo_bpm")
                    if b:
                        bpms.append(int(b))
                    r = s.get("reps")
                    if r is not None:
                        reps_total = (reps_total or 0) + int(r)
                    n = (s.get("tempo_note") or "").strip()
                    if n and n not in notes_seen:
                        notes_seen.append(n)
        # 主音符: 取出现最多的那个 (平票取第一个)
        main_note = "♩"
        if notes_seen:
            counts: Dict[str, int] = {}
            for day in (payload.get("days") or []):
                for g in (day.get("groups") or []):
                    if g.get("item_id") != iid:
                        continue
                    for s in (g.get("sessions") or []):
                        n = (s.get("tempo_note") or "").strip()
                        if n:
                            counts[n] = counts.get(n, 0) + 1
            main_note = max(notes_seen, key=lambda n: (counts.get(n, 0), -notes_seen.index(n)))
        by_item_out.append({
            "item_id": iid,
            "name": name,
            "dur": _fmt_seconds(secs),
            "dur_sec": secs,
            "pct": pct,
            "tempo": _tempo_span(bpms, note=main_note) if bpms else "-",
            "tempo_note": main_note,
            "reps_total": f"{reps_total}遍" if reps_total is not None else "-",
            "reps_has": reps_total is not None,
            "index": idx,
        })
    # 按总秒数降序（跟后端 payload 一致：minutes 降序，item_id 升序；这里稳定按秒降序）
    by_item_out.sort(key=lambda x: (-x["dur_sec"], str(x["item_id"] or "")))

    # days 预处理：按日 → 科目 → session，每条带预格式化时长/速度/遍数
    days_out: List[dict] = []
    for d in (payload.get("days") or []):
        date_iso = d.get("date") or ""
        day_secs = int(pick_seconds(d.get("total_seconds"), d.get("total_minutes")))
        groups_out: List[dict] = []
        item_seen_in_day: List[int] = []
        for g in (d.get("groups") or []):
            iid = g.get("item_id")
            if iid is None:
                continue
            if iid in item_seen_in_day:
                continue
            item_seen_in_day.append(iid)
            sessions_out: List[dict] = []
            for s in (g.get("sessions") or []):
                row_secs = int(pick_seconds(s.get("duration_seconds"), s.get("duration_minutes")))
                bpm = s.get("tempo_bpm") or 0
                reps = s.get("reps")
                sessions_out.append({
                    "id": s.get("id"),
                    "started_at": s.get("started_at") or "",
                    "dur": _short_seconds(row_secs),
                    "dur_sec": row_secs,
                    "tempo": _tempo(s.get("tempo_note") or "♩", bpm),
                    "reps": f"{reps}遍" if reps is not None else "-",
                    "content": s.get("content") or "",
                })
            groups_out.append({
                "item_id": iid,
                "name": g.get("item_name") or "",
                "dur": _fmt_seconds(int(pick_seconds(g.get("seconds"), g.get("minutes")))),
                "dur_sec": int(pick_seconds(g.get("seconds"), g.get("minutes"))),
                "session_count": len(sessions_out),
                "sessions": sessions_out,
            })
        days_out.append({
            "date": date_iso,
            "date_cn": _cn_date(date_iso),
            "dur": _fmt_seconds(day_secs),
            "dur_sec": day_secs,
            "session_count": int(d.get("session_count") or 0),
            "groups": groups_out,
        })

    # assignment 老师要求（include_assign 时展开）
    assign_out: List[dict] = []
    if include_assign:
        for it in (payload.get("assignment_items") or []):
            assign_out.append({
                "item": it.get("item") or it.get("item_name") or "未知",
                "metronome": it.get("metronome") or "-",
                "requirements": it.get("requirements") or "",
            })

    return {
        "view": view,
        "include_assign": include_assign,
        "stage_order": stage_order,
        "lesson_date": lesson_date,
        "stage_start": stage_start,
        "stage_end": stage_end,
        "effective_end": effective_end,
        "range_zh": range_zh,
        "range_yymmdd": f"{start_yy}-{end_yy}",
        "notes": payload.get("notes") or "",
        "summary": {
            "total_seconds": total_seconds,
            "total_minutes": total_minutes,
            "total_dur": _fmt_seconds(total_seconds),
            "total_short": _short_seconds(total_seconds),
            "practice_days": practice_days,
            "session_count": session_count,
            "item_count": item_count,
        },
        "by_item": by_item_out,
        "days": days_out,
        "assignments": assign_out,
    }


# ── find_missing_glyphs ──
def find_missing_glyphs(ctx: dict) -> list[str]:
    """遍历 render_ctx 内全部字符串，与缓存的 cmap_ranges.json 并集比对（耗时 <0.2ms）。

    跳过 ASCII 控制字符/空白/变体选择符；返回不在字库内的去重字符列表
    （供日志报警与响应头）。
    """
    if _CMAP_RANGES is None:
        return []

    def _collect_strings(obj: Any, out: List[str]) -> None:
        if isinstance(obj, str):
            out.append(obj)
        elif isinstance(obj, dict):
            for v in obj.values():
                _collect_strings(v, out)
        elif isinstance(obj, list):
            for v in obj:
                _collect_strings(v, out)

    parts: List[str] = []
    _collect_strings(ctx, parts)

    missing: List[str] = []
    seen: set[str] = set()
    for s in parts:
        for ch in s:
            cp = ord(ch)
            # 跳过空白、ASCII 控制字符、变体选择符 (U+FE00..U+FE0F)
            if ch.isspace() or cp < 32 or 0xFE00 <= cp <= 0xFE0F:
                continue
            if ch in seen:
                continue
            if not _in_cmap(ch):
                seen.add(ch)
                missing.append(ch)
    return missing


# ── compile_stage_pdf_sync ──
def compile_stage_pdf_sync(
    render_ctx: dict,
    view: ExportView = "subject",
    timestamp: Optional[int] = None,
) -> bytes:
    """同步调用 Typst 编译，零临时文件（sys_inputs 内存传参），强制 ignore_system_fonts=True。

    返回 PDF 字节流。失败抛 typst.TypstException / 普通异常，由调用方捕获。

    timestamp: 传给 typst 的 PDF 创建时间 (UNIX 秒, 等价 SOURCE_DATE_EPOCH)。
        不传则用当前时间 —— PDF 里的 /CreationDate 会随秒变化, 导致同一份数据
        两次编译的字节不同 (并发负控测试会跨秒 Flaky)。单测传固定值即可复现。
    """
    tpl = TYPST_DIR / f"stage_{_VIEW_TEMPLATE.get(view, view)}.typ"
    if not tpl.exists():
        raise FileNotFoundError(f"Typst 模板不存在: {tpl}")
    kwargs: Dict[str, Any] = {}
    if timestamp is not None:
        kwargs["timestamp"] = int(timestamp)
    return typst.compile(
        str(tpl),
        root=str(TYPST_DIR),
        font_paths=[str(FONTS_DIR)],
        ignore_system_fonts=True,
        sys_inputs={"data": json.dumps(render_ctx, ensure_ascii=False)},
        **kwargs,
    )


# ── render_stage_pdf (FastAPI 路由唯一入口) ──
async def render_stage_pdf(
    payload: dict,
    view: ExportView = "subject",
    include_assign: bool = False,
    timestamp: Optional[int] = None,
) -> Tuple[bytes, list[str]]:
    """FastAPI 路由唯一入口：Semaphore(2) 限流 + asyncio.to_thread + 15s 超时保护。

    返回 (pdf_bytes, missing_glyphs)。missing_glyphs 非空时调用方可附 X-PDF-Missing-Glyphs 头。
    """
    ctx = build_export_context(payload, view=view, include_assign=include_assign)
    missing = find_missing_glyphs(ctx)
    if missing:
        logger.warning(
            "[stage-pdf] missing_glyphs stage=%s view=%s count=%d chars=%s",
            payload.get("stage_order"),
            view,
            len(missing),
            ",".join(f"{c}(U+{ord(c):04X})" for c in missing[:10]),
        )
    # 信号量按事件循环懒绑定: 模块级 Semaphore 在被 await 时会绑定到「当时的」循环,
    # 若同一进程出现多个事件循环 (多线程 TestClient / gunicorn worker 复用),
    # 复用同一个 Semaphore 会抛 "attached to a different loop"。
    # 这里按 running loop 取/建, 保证每个 loop 各有一个独立信号量。
    loop = asyncio.get_running_loop()
    sem = _semaphore_for(loop)
    async with sem:
        pdf_bytes = await asyncio.wait_for(
            asyncio.to_thread(compile_stage_pdf_sync, ctx, view, timestamp),
            timeout=_COMPILE_TIMEOUT_SEC,
        )
    return pdf_bytes, missing


# ── __main__ 自检 ──
def _smoke_ctx() -> dict:
    """构造含全部 18 个实库特殊符号 + 常见/冷僻竹笛汉字的测试上下文。"""
    special_symbols = "♩♪♬ 2̇ 3̇ 5̣ 5̲ 3͟ 1͡ ᵛ ▼ ➡ ⭑ ／ — “ ” ¯ · 、 。 ｜ ～ ， ："
    hanzi = "吸气长音 颤音 剁音 历音 萨丽哈 鹧鸪飞 婺江欢歌 唢笙箫篪埙"
    text = f"{special_symbols} {hanzi}"

    day_entries = [
        {
            "content": "八度练习 2̇ 3̇",
            "tempo": "♩=60",
            "reps": "-",
            "dur_sec": 300,
            "dur": "5分",
        },
        {
            "content": "正常长音练习 ᵛ ▼",
            "tempo": "-",
            "reps": "3遍",
            "dur_sec": 600,
            "dur": "10分",
        },
        {
            "content": "ku 音 tu 音 ⭑ ➡",
            "tempo": "♪=92",
            "reps": "-",
            "dur_sec": 120,
            "dur": "2分",
        },
    ]
    days = [
        {
            "date": "2026-08-09",
            "date_cn": "8月9日",
            "dur": "13分",
            "dur_sec": 780,
            "session_count": 3,
            "groups": [
                {
                    "item_id": 1,
                    "name": "吸气长音",
                    "dur": "13分",
                    "dur_sec": 780,
                    "session_count": 3,
                    "sessions": day_entries,
                },
                {
                    "item_id": 2,
                    "name": "小看戏",
                    "dur": "15分",
                    "dur_sec": 900,
                    "session_count": 2,
                    "sessions": [
                        {
                            "content": "背第三段 ⭑",
                            "tempo": "♩=80",
                            "reps": "4遍",
                            "dur_sec": 900,
                            "dur": "15分",
                        }
                    ],
                },
            ],
        },
        {
            "date": "2026-08-10",
            "date_cn": "8月10日",
            "dur": "14分",
            "dur_sec": 840,
            "session_count": 2,
            "groups": [
                {
                    "item_id": 1,
                    "name": "吸气长音",
                    "dur": "14分",
                    "dur_sec": 840,
                    "session_count": 2,
                    "sessions": day_entries[:2],
                }
            ],
        },
    ]
    by_item = [
        {
            "item_id": 1,
            "name": "吸气长音",
            "dur": "27分",
            "dur_sec": 1620,
            "pct": 64,
            "tempo": "♩=60",
            "tempo_note": "♩",
            "reps_total": "7遍",
            "reps_has": True,
            "index": 0,
        },
        {
            "item_id": 2,
            "name": "小看戏",
            "dur": "15分",
            "dur_sec": 900,
            "pct": 36,
            "tempo": "♩=80",
            "tempo_note": "♩",
            "reps_total": "4遍",
            "reps_has": True,
            "index": 1,
        },
    ]
    return {
        "view": "subject",
        "include_assign": True,
        "stage_order": 18,
        "lesson_date": "2026-08-08",
        "stage_start": "2026-08-09",
        "stage_end": "2026-08-15",
        "effective_end": "2026-08-15",
        "range_zh": "8月9日 ~ 8月15日",
        "range_yymmdd": "260809-260815",
        # 必须含全部特殊符号 + 冷僻竹笛汉字, 否则 --self-check 测不到这批字
        "notes": f"符号冒烟测试 {text}",
        "summary": {
            "total_seconds": 2520,
            "total_minutes": 42,
            "total_dur": "42分",
            "total_short": "42:00",
            "practice_days": 2,
            "session_count": 5,
            "item_count": 2,
        },
        "by_item": by_item,
        "days": days,
        "assignments": [
            {
                "item": "吸气长音",
                "metronome": "♩=56",
                "requirements": "正常长音练习，口风集中，低音饱满。2̇ 3̇ 稳住音准。",
            },
            {
                "item": "小看戏",
                "metronome": "♩=65–80",
                "requirements": "慢速背谱第三段 ⭑ ▼，注意附点时值。",
            },
        ],
    }


def _main_self_check() -> int:
    failures: List[str] = []

    # 1. 校验 4 字体 + cmap_ranges.json 全部存在
    required_fonts = [
        "NotoSerifCJKsc-Regular-bmpcjk.otf",
        "NotoSerifCJKsc-Bold-bmpcjk.otf",
        "DejaVuSans.ttf",
        "NotoSansSymbols2-Regular.ttf",
    ]
    for fname in required_fonts:
        p = FONTS_DIR / fname
        if not p.exists():
            failures.append(f"缺字体文件: {p}")
    if not CMAP_MANIFEST.exists():
        failures.append(f"缺清单文件: {CMAP_MANIFEST}")
    if failures:
        for f in failures:
            print(f"SELF-CHECK FAIL: {f}", file=sys.stderr)
        return 1

    # 2. 构造含 18+ 符号的测试上下文，分别编译三个模板
    smoke_ctx = _smoke_ctx()
    missing = find_missing_glyphs(smoke_ctx)
    if missing:
        print(
            "SELF-CHECK FAIL: find_missing_glyphs 非空: "
            + ",".join(f"{c}(U+{ord(c):04X})" for c in missing),
            file=sys.stderr,
        )
        return 1

    views: List[ExportView] = ["subject", "table", "group"]
    for view in views:
        try:
            pdf = compile_stage_pdf_sync(smoke_ctx, view=view)
        except Exception as e:  # noqa: BLE001
            print(f"SELF-CHECK FAIL: 模板 {view} 编译异常: {e}", file=sys.stderr)
            return 1
        if not pdf.startswith(b"%PDF-"):
            print(f"SELF-CHECK FAIL: 模板 {view} 输出非 PDF 头: {pdf[:32]!r}", file=sys.stderr)
            return 1
        print(f"SELF-CHECK OK: stage_{view}.typ 编译通过，{len(pdf)} 字节")

    print("SELF-CHECK: 全部通过（4 字体 + cmap_ranges.json + 3 模板 零缺字）")
    return 0


if __name__ == "__main__":
    if "--self-check" in sys.argv:
        sys.exit(_main_self_check())
    else:
        print("用法: python -m src.kid_app.export_stage_pdf --self-check", file=sys.stderr)
        sys.exit(2)
