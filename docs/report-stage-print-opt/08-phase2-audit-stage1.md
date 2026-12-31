---
type: audit-report
sprint: 26123003
phase: 2
stage: 1
auditor: agy-neon-high (独立异构审计方)
range: "bfc38f6..df59c68"
commits: ["778d47c", "12b030f", "df59c68"]
date: 2026-12-30
verdict: FAIL
---

# Phase 2 Stage 1 独立审计报告（`08-phase2-audit-stage1.md`）

## 1. 审批结论：**`FAIL`（发现 1 个 P0 阻断缺陷 + 5 个 P1 缺陷 + 3 个 P2 缺陷，清零后复审）**

> **为什么判 `FAIL`**：独立实跑 Stage 18 真库渲染后发现，`_common.typ:22-26` 的 `#let setup-page(...)` 触发了 Typst 作用域陷阱——`set page(...)` 与 `set text(...)` 在普通函数块返回后立即销毁，导致 **3 份 PDF 全部丢失暖纸底纹 `#fffdf7`、丢失三字体回退链、丢失紧凑边距，且 A3 横版 `stage_table.typ` 实际输出成了 A4 竖排（`MediaBox=[0 0 595.28 841.89]`）**。同时 `export_stage_pdf.py` 存在 `reps_total` 恒为 `"-"`、`♪` 被错印成 `♩`、`test_export_concurrent_no_data_mix` 本轮现场实跑即失败等 5 个 P1 缺陷。
>
> **好消息**：整体架构、字体资产、退役清理、`Dockerfile` 门禁顺序及压测性能基线（P95 99ms、30 轮无泄漏）均扎实，所有 P0/P1 均为精准定点修复，预计 1–2 小时即可全部清零进入复审。

---

## 2. P0 / P1 / P2 缺陷清单（附精确文件行号与实证）

| 级别 | 编号 | 文件与行号 | 缺陷与实证 | 精确修复要求 |
|---|---|---|---|---|
| **P0** | **P0-1** | `src/kid_app/templates/typst/_common.typ:22-26`（及 3 份 `.typ` 调用处） | **`setup-page()` 内 `set page` / `set text` 作用域失效**。实跑 Stage 18 `stage_table.typ` 输出 `MediaBox=[0 0 595.2756 841.8898]`（Typst 默认 A4 竖排，非验收要求的 A3 横排 `1190.55×841.89`），且 3 份 PDF 均丢失暖纸底色 `#fffdf7`、丢失三字体链与 `10mm/9mm` 边距。 | 把 `setup-page` 改为 Typst **show rule 包装函数**：`#let setup-page(paper: "a4", flipped: false, margin: (x: 10mm, y: 9mm), body) = { set page(...); set text(...); set par(...); body }`，并在 3 份模板顶部用 `#show: setup-page.with(...)` 调用。同时在 `--self-check` 增加硬断言：`stage_table` 的 `MediaBox` 宽 `> 1100 pt` 且 PDF `/BaseFont` 含 `NotoSerifCJKsc`。 |
| **P1** | **P1-1** | `src/kid_app/export_stage_pdf.py:193-209` | **科目 `reps_total` 恒为 `"-"` + `tempo` 硬编码 `♩`**。实跑 Stage 27：`by_item[0]["reps"]=18` 但输出 `reps_total="-"`（因为 `L197` 从 `day["groups"]` 读不存在的 `g.get("reps")`）；实跑 Stage 18：`西藏舞曲`/`萨丽哈` 原为 `♪=90`/`♪=88`，因 `L206` 写死默认 `♩` 被错印成 `♩=90`/`♩=88`。 | ① `reps_total` 直接读 `it.get("reps")`（若为空则累加该科各 session `s.get("reps")`）；② 收集该科非空 `s.get("tempo_note")` 的首个/主音符传给 `_tempo_span(bpms, note=main_note)`，不再写死 `♩`。 |
| **P1** | **P1-2** | `tests/test_api_stage_export.py:276-307` | **`test_export_concurrent_no_data_mix` 跨秒时间戳 Flaky，本轮实跑直接 `FAILED`**。`typst.compile()` 写入当前秒级 `/CreationDate`，跨 1 秒边界导致同一 Stage 的两次 PDF `sha256` 不同。 | 测试中对比 PDF 字节前先用正则剥离 `/CreationDate\s*\([^)]*\)`、`/ModDate\s*\([^)]*\)`、`/ID\s*\[[^\]]*\]`（或在 `compile_stage_pdf_sync` 支持可选 `timestamp` 参数供单测固定）；同时新增对 `stage_table` A3 横排 `MediaBox` 的断言。 |
| **P1** | **P1-3** | `src/kid_app/export_stage_pdf.py:56-68` | **`_load_cmap_ranges()` 缺失清单时返回 `[]` 而非 `None`，降级逻辑反向拦截全部字符**。`L61` 返回 `[]`，但 `L68` 判 `if _CMAP_RANGES is None: return True`，导致降级时所有字符都被误报缺字。 | `_load_cmap_ranges() -> Optional[List[Tuple[int, int]]]`，`FileNotFoundError` 分支改为 `return None`。 |
| **P1** | **P1-4** | `src/kid_app/export_stage_pdf.py:32-44` | **`_SEMAPHORES_BY_LOOP` 用普通 `dict` 强引用泄漏已关闭 EventLoop + 残留死变量 `_PDF_SEMAPHORE`**。 | 删除 `L32` 的 `_PDF_SEMAPHORE = asyncio.Semaphore(2)`；将 `_SEMAPHORES_BY_LOOP` 改为 `weakref.WeakKeyDictionary()`。 |
| **P1** | **P1-5** | `src/kid_app/templates/stage-print.html:860-890, 1885-1935` | **缺 07 号裁定书 Q3.2 要求的微信内置浏览器（`MicroMessenger`）兜底提示与 `&download=1` 入口**。`buildExportUrl` 虽写了 `opts.download`，但全部调用处写死 `download: false`，无任何 `MicroMessenger` 检测或下载入口。 | 导出菜单底部（`#btnNativePrint` 上方）新增「直接下载 PDF 文件（`download=1`）」项；检测 `/MicroMessenger/i.test(navigator.userAgent)` 时展示轻量提示「微信内若无法直接保存，点右上角 `···` 在浏览器打开，或点此下载」。 |
| **P2** | **P2-1** | `src/kid_app/export_stage_pdf.py:444-447` | `_smoke_ctx()` 定义了 `hanzi = "吸气长音 颤音 剁音 历音 萨丽哈 鹧鸪飞 婺江欢歌 唢笙箫篪埙"` 但未放入返回字典，`--self-check` 实际未测这批汉字。 | 将 `hanzi` 拼入 `_smoke_ctx()["notes"]`。 |
| **P2** | **P2-2** | `src/kid_app/export_stage_pdf.py:165-172` | 负序早期大课（`is_legacy=True`）时 `end_iso` 与 `effective_end` 仍沿用库里重叠的 `2026-03-14`，页眉与文件名暴露误导性截止日。 | `is_legacy` 时将 `effective_end` 置空、`end_iso` 取 `lesson_date`（与 `range_zh` 口径一致）。 |
| **P2** | **P2-3** | `src/kid_app/templates/stage-print.html:877-879, 1923` | 桌面端点击导出菜单 `<a data-export-view>` 直接在当前标签跳转，覆盖 `/report/stage-print` 并丢失筛选态。 | 桌面端（`window.innerWidth >= 768`）导出链接加 `target="_blank" rel="noopener"`；移动端保持当前页打开以顺畅唤起 iOS 原生 PDF 预览器。 |

---

## 3. 逐条裁定 8 个重点审阅问题

### 问题 1：时长口径冲突（`376分` vs `6小时16分`）
- **裁定**：**不算缺陷，维持现有 `src/kid_app/duration_fmt.py` 口径（`376分`）**；正式勘误 `07-phase2-implementation-ruling.md` 中「显示 `6小时16分`」的字面举例。
- **理由**：实读 `src/kid_app/duration_fmt.py:1-22` 确认其与 `static/js/duration-fmt.js` 是全站统一口径 B（`<60→N秒`、整分→`N分`、有余→`N分M秒`）。为了 PDF 改动全局 `duration_fmt` 会波及月报、练习页、日历及数十个既有单测；**PDF 与网页保持 100% 口径一致**远优于强行引入小时单位。

### 问题 2：`≤3 页` 红线的适用范围
- **独立实测（全库 41 期中最重 Top 6，`include_assign=False`）**：
  - Stage 18（88 次 / 7 天 / 10 科）：`3 页`
  - Stage 17（79 次 / 7 天 / 10 科）：`3 页`
  - Stage 27（76 次 / 7 天 / 7 科）：`2 页`
  - Stage 25（76 次 / 7 天 / 7 科）：`2 页`
  - Stage 24（74 次 / 6 天 / 8 科）：`2 页`
  - Stage 23（66 次 / 7 天 / 9 科）：`2 页`
- **裁定**：红线口径为 **「历史峰值 Stage 18（88 次，`include_assign=False`）`≤ 3 页`，常规周（≤ 60 次）`≤ 2 页`」**；不要求未来 >100 次的极端周也硬压 3 页（超出时由 `table.header(repeat: true)` 优雅分页，不牺牲可读字号）。且 **修完 P0-1 让 `10mm/9mm + 9pt` 真正生效后**，上述页数还会更宽裕。

### 问题 3：`group` 视图 5 页是否可接受？
- **裁定**：**先修 P0-1 后再看实测页数，预计可降至 3–4 页，可接受**。当前 5 页是在 Typst 默认 2.5cm 边距 + 11pt 字号下撑出来的；`group`（按天）本身是辅助视图，默认手机审阅视图为 `subject`（按科目），不设 `≤ 3 页` 硬红线。

### 问题 4：复核 `df59c68` 三处修改
1. **`_semaphore_for(loop)`**：避免跨事件循环报错的**方向正确**，但需按 **P1-4** 改为 `weakref.WeakKeyDictionary()` 并删掉死变量 `_PDF_SEMAPHORE`。
2. **`asyncio.gather` 并发测试**：在同一事件循环内并发 `render_stage_pdf` **有效测试了 `Semaphore(2)` 排队与 `sys_inputs` 数据隔离**（不用 `ThreadPoolExecutor + 多 TestClient` 是合理的），但存在 **P1-2 跨秒时间戳 Flaky 失败**，本轮实跑已直接复现，必须剥离时间元数据后再做字节比对。
3. **`stage_subject.typ` 日期列 `32pt → 46pt`、速度列 `46pt → 44pt`**：**合理**。`12月28日` 在 8pt 宋体下约 36pt，46pt 杜绝折行；`♩=100` 约 32pt，44pt 充裕。

### 问题 5：退役彻底性
- **独立复核：✅ 通过**。
  - `git grep -n "stage-image\|image_extractor\|stage_academic" src/` → **0 命中**；
  - `from src.report_templates import TEMPLATES, build_monthly_report_prompt` → `TEMPLATES.keys() == ['academic']`（月报完整保留）；
  - 全仓无 `DROP TABLE report_artifacts`；
  - `tests/test_api_stage_detail.py` 保留了 `_build_stage_detail_payload` / `_resolve_stage` / `_filter_payload_by_days` 单测，并新增三旧路由 404/405 负控断言。

### 问题 6：前端接线与原生打印兜底
- `#btnNativePrint` 完整保留了 `syncPaperMode()` → `fillMatrixForPrint()` → `preparePrintZoom()` → `window.print()`，且保留了 `#btnPrint` 兼容兜底，**原生打印可用**；
- 缺口见 **P1-5**（缺微信 `MicroMessenger` 提示与 `&download=1` 入口）与 **P2-3**（桌面端导出建议新标签打开）。

### 问题 7：`Dockerfile` build 门禁语义审查
- `RUN python -m src.kid_app.export_stage_pdf --self-check` 位于 `COPY . /app` 与 `ENV PYTHONPATH=/app` 之后、位于 `src/` 内（不被 `.tcbignore` 排除），**顺序与语义正确**；
- 须配合 **P0-1** 在 `--self-check` 中补上 `MediaBox`（A3 横排宽 `>1100pt`）和 `/BaseFont`（含 `NotoSerifCJKsc`）两条断言，避免再次出现「编译返回 `%PDF-` 但页面样式完全没生效」的假绿。

### 问题 8：压测实测数据与复跑脚本（审计方已独立补跑）

基于真实库 `~/dev/dizical/data/dizi.db`（Stage 18 88 次 + Stage 1 隔离），本轮已实跑 6 并发 + 30 轮 RSS 压测：

| 指标 | 裁定门槛 | 本轮实测（P0-1 修复前） | 状态 |
|---|---|---|---|
| 6 并发耗时（P95） | `< 1000 ms` | **`99.2 ms`**（6 路：`45.3 / 46.3 / 71.2 / 74.3 / 94.0 / 99.2 ms`） | ✅ 通过 |
| 6 并发峰值 RSS | `< 300 MB` | 基线 `201.3 MB` → 并发后 **`234.8 MB`** | ✅ 通过 |
| 30 轮连续渲染 RSS | 稳定无泄漏 | `iter 1: 234.8 MB → iter 10: 199.8 MB → iter 20: 199.8 MB → iter 30: 199.8 MB` | ✅ 通过 |
| 并发数据隔离 | 同 stage 字节一致 | Stage 18 两次均为 `240463 bytes`，Stage 1 两次均为 `57331 bytes` | ✅ 通过 |

> **⚠️ 重要复跑要求**：因为 P0-1 修复前 `setup-page` 未生效（未真正加载 31MB 的 `NotoSerifCJKsc` 字体），**P0-1 修复后实施方必须用下面同一脚本复跑一次压测**，确认真正加载 BMP CJK 字体后峰值 RSS 仍 `< 300 MB`、P95 仍 `< 1.0 s`，并把新输出贴进 `verify.md`。

#### 可复跑压测与形态校验脚本

```bash
~/dev/dizical/.venv/bin/python - <<'PY'
import asyncio, os, time, re, subprocess
os.environ["DB_PATH"] = os.path.expanduser("~/dev/dizical/data/dizi.db")
from src.database import db
from src.kid_app import app as kid_app
from src.kid_app import export_stage_pdf as exp

def rss_mb():
    return int(subprocess.check_output(["ps", "-o", "rss=", "-p", str(os.getpid())]).decode().strip()) / 1024.0

def page_count(b): return len(re.findall(rb"/Type\s*/Page\b", b))
def mediabox(b):
    m = re.search(rb"/MediaBox\s*\[([^\]]+)\]", b)
    return m.group(1).decode("latin1") if m else "N/A"
def basefonts(b):
    return sorted(set(m.decode("latin1", "replace") for m in re.findall(rb"/BaseFont\s*/([^\s/\]]+)", b)))

async def main():
    p18 = kid_app._build_stage_detail_payload(db.get_stage_by_order(18))
    p1 = kid_app._build_stage_detail_payload(db.get_stage_by_order(1))
    for v in ("subject", "table", "group"):
        t0 = time.perf_counter()
        pdf, miss = await exp.render_stage_pdf(p18, view=v, include_assign=False)
        print(f"Stage18 {v:7s}: {page_count(pdf)}p | {(time.perf_counter()-t0)*1000:5.1f}ms | MediaBox=[{mediabox(pdf)}] | fonts={basefonts(pdf)[:3]} | miss={miss}")
    rss0, lats = rss_mb(), []
    async def timed(pl, v):
        t0 = time.perf_counter()
        pdf, _ = await exp.render_stage_pdf(pl, view=v, include_assign=False)
        lats.append((time.perf_counter() - t0) * 1000)
        return pdf
    res = await asyncio.gather(
        timed(p18, "subject"), timed(p18, "table"), timed(p1, "subject"),
        timed(p18, "subject"), timed(p18, "table"), timed(p1, "subject"),
    )
    print(f"6-conc: P95={sorted(lats)[-1]:.1f}ms | RSS {rss0:.1f}->{rss_mb():.1f}MB | s18={[len(res[0]),len(res[3])]} s1={[len(res[2]),len(res[5])]}")
    samples = []
    for i in range(30):
        await exp.render_stage_pdf(p18, view="subject", include_assign=False)
        if i in (0, 9, 19, 29):
            samples.append((i + 1, round(rss_mb(), 1)))
    print(f"30-loop RSS: {samples}")

asyncio.run(main())
PY
```

---

## 4. 整改回执清单（供复审 r2 逐项打钩）

1. **[P0-1]** `_common.typ` `setup-page` 改为 `#show: setup-page.with(...)` 包装函数；3 份 `.typ` 同步改用 `#show:`；`--self-check` 补 `MediaBox`（A3 横排宽 `>1100pt`）与 `/BaseFont`（含 `NotoSerifCJKsc`）硬断言。
2. **[P1-1]** `export_stage_pdf.py` 修复 `by_item` 的 `reps_total`（读 `it.get("reps")`）与 `tempo_note`（取该科实际 `tempo_note`，修复 `♪=90` 被印成 `♩=90`）。
3. **[P1-2]** `test_api_stage_export.py` 修复 `test_export_concurrent_no_data_mix` 跨秒时间戳 Flaky，并补 A3 `MediaBox` 断言。
4. **[P1-3]** `export_stage_pdf.py` `_load_cmap_ranges()` 异常时返回 `None`（真正全放行）。
5. **[P1-4]** `export_stage_pdf.py` 删死变量 `_PDF_SEMAPHORE`，`_SEMAPHORES_BY_LOOP` 改 `weakref.WeakKeyDictionary()`。
6. **[P1-5]** `stage-print.html` 补齐微信 `MicroMessenger` 检测提示与 `&download=1` 直接下载入口。
7. **[P2-1/2/3]** `_smoke_ctx()` 真正塞入冷僻汉字 `hanzi`；负序大课隐去 `2026-03-14` 重叠截止日；桌面端导出链接新标签打开。
8. **[复跑验证]** 修复 P0-1 后重跑上方压测脚本（确认真加载 NotoSerifCJKsc 后峰值 RSS `<300MB`、P95 `<1s`、A3 `MediaBox=[0 0 1190.55 841.89]`）与全量 `pytest`，提交新 commit 后发起 Stage 1 复审（r2）。
