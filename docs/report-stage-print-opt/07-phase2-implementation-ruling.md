---
type: phase-ruling
sprint: 26123003
phase: 2
worktree: /Users/mt16/alma/worktrees/dizical/report-stage-print-opt
branch: feat/report-stage-print-opt
decider: agy-neon-high (方案裁定方 + 实施指导方)
date: 2026-12-30
status: 已裁定生效（Phase 2 实施唯一指令）
---

# Phase 2 实施裁定与执行指令书（`07-phase2-implementation-ruling.md`）

> **致谢与纠偏确认**：`06-phase2-font-verification.md` 的前置实测极具价值，成功在编码前抓出了两处关键事实错误：
> 1. 真实字体家族名为 **`Noto Serif CJK SC`**（非 `Noto Serif SC`）与 **`Noto Sans Symbols2`**（**无空格**，带空格静默变 `?` 豆腐块）；
> 2. 完整版 `NotoSerifCJKsc-Regular/Bold.otf` 实测为 `23.41 + 24.34 = 47.75 MiB`（`50.06 MB`），超出原估算一倍。
>
> 本文基于对 `/tmp/fonts/` 的独立复核与实跑基准测试，裁定 **Q1 字体方案（采用全新实测的方案 D，彻底化解体积红线与缺字风险的矛盾）**，并给出 Phase 2 逐步骤可执行清单（Q2）与压测/监控方案（Q3）。

---

## Q1：字体方案最终裁定 —— **选方案 D（全量 BMP CJK 20,992 汉字子集 + 三层自包含字体包）**

### 1.1 独立复核与四方案实测对比

经直接用 `fontTools` + `pyftsubset` + `typst 0.15.2`（`ignore_system_fonts=True`）在 `/tmp/fonts/` 实跑复核（精确区分 MiB 与十进制 MB）：

| 方案 | 字体文件实测 | Docker 总增量（含 `typst` x86_64 wheel `32.5 MB`） | 覆盖字数（cmap） | 缺字风险（表现与概率） | 是否通过 `≤70 MB` 红线 | 裁定 |
|---|---|---|---|---|---|---|
| **A. 完整版 Pan-CJK** | Reg `23.41 MiB` + Bold `24.34 MiB` + DejaVu `0.72 MiB` + Symbols2 `0.63 MiB` = **`49.10 MiB` (`51.49 MB`)** | **`~84.0 MB`**（超红线 +14 MB） | 44,777（内含 **11,172 个韩文 Hangul 音节 + 日文假名 + 竖排字形**，全为无用载荷） | 极低（<0.01%） | **不通过**（且加重 `tcb cloudrun deploy` ZIP 上传体积） | 否决 |
| **B. Alma 的 GB2312 + 实库子集** | Reg `4.39 MiB` + Bold `4.54 MiB` + DejaVu `0.72 MiB` + Symbols2 `0.63 MiB` = **`10.28 MiB` (`10.78 MB`)** | **`~43.3 MB`** | 6,840（仅 GB2312 6,763 字 + 实库现有字） | **中（年概率 ~10–25%）**：不含《通用规范汉字表》8,105 中的 ~1,340 字及 GBK 古曲/生僻人名（如未来新练古曲或老师手打生僻字会静默渲染为 `□`） | 通过 | 备选（仅当未来强制压到 45MB 内时回退） |
| **C. 仅 Regular + Typst 合成粗体** | Reg `23.41 MiB` + DejaVu + Symbols2 = **`24.76 MiB` (`25.96 MB`)** | **`~58.5 MB`** | 44,777 | **直接淘汰（实测证实 Typst 0.15.2 不支持从 Regular 合成 Bold）**：用 `ignore_system_fonts=True` 实跑仅含 `Regular.otf` 时，`#text(weight: "bold")[竹笛练习明细]` 嵌入 PDF 仅有 `NotoSerifCJKsc-Regular`，像素与正体完全相同，所有标题/表头/科目名彻底失去粗细层级 | **不可用** | **明确否决** |
| **D. 全量 BMP CJK 统一表意文字子集（`U+4E00–U+9FFF`）+ 双回退**（**本轮新增并实测**） | Reg **`15.22 MiB` (`15.95 MB`)** + Bold **`15.85 MiB` (`16.62 MB`)** + DejaVu **`0.72 MiB` (`0.76 MB`)** + Symbols2 **`0.63 MiB` (`0.66 MB`)** = **`32.42 MiB` (`34.00 MB`)** | **`~66.5 MB`**（`32.5 + 34.0`，约 `63.4 MiB`） | **22,078 cmap**（**100% 覆盖 Unicode BMP 全部 20,992 个汉字** = 完整 GBK + 全部《通用规范汉字表》8,105 字 + 繁简体 + 几乎全部古典曲牌/乐器/人名） | **近乎为零（<0.01%）**：仅裁掉了 **11,172 个韩文音节、日文假名与无用竖排字形**，未裁掉任何标准汉字 | **完美通过 `≤70 MB` 红线！** | **拍板采纳（最优解）** |

### 1.2 为什么方案 D 完胜 A / B / C

1. **精准切除死重，零牺牲中文覆盖**：`NotoSerifCJKsc` 之所以高达 24 MB/字重，是因为它是一个 Pan-CJK（中日韩泛东亚）字体（65,535 字形），超过 35% 的体积浪费在竹笛报告永远不会出现的韩文音节（Hangul）、日文假名和竖排替身字形上。只保留 `U+4E00–U+9FFF`（全部 20,992 个标准汉字）+ 全部中英文标点/数字/全角/通用符号后，双字重立刻从 `47.75 MiB` 降到 **`31.06 MiB`**，**总增量 66.5 MB 严守 `≤70 MB` 红线**，同时彻底打消了 Q2 担心的 GB2312 6,763 字天花板问题。
2. **四字体全打包进 `assets/fonts/` + `ignore_system_fonts=True`**：
   - 将 `DejaVuSans.ttf`（`0.76 MB`）与 `NotoSansSymbols2-Regular.ttf`（`0.66 MB`）连同两个 BMP-CJK 静态 OTF 一起放进 `assets/fonts/`，**连 `Dockerfile` 里的 `apt-get install fonts-dejavu-core` 都省掉了**（零新增 `apt` 包，构建更快更稳，且少装 ~1.6 MB 冗余 DejaVu 变体）。
   - `typst.compile()` 强制传 `ignore_system_fonts=True`，保证 **macOS 本机开发与 Linux CloudRun 生产容器 100% 比特级一致**，彻底杜绝「本机偷用 macOS `Songti SC` 过关、上云才炸豆腐块」的经典事故。
3. **可复现子集化命令（固化到仓库）**：
   ```bash
   # 生成 assets/fonts/NotoSerifCJKsc-{Regular,Bold}-bmpcjk.otf（离线一次性执行后入库）
   UNICODES="U+0020-007E,U+00A0-00FF,U+0300-036F,U+2000-206F,U+2190-21FF,U+2460-24FF,U+25A0-27BF,U+3000-303F,U+3200-32FF,U+4E00-9FFF,U+FF00-FFEF"
   pyftsubset NotoSerifCJKsc-Regular.otf \
     --output-file=assets/fonts/NotoSerifCJKsc-Regular-bmpcjk.otf \
     --unicodes="$UNICODES" --name-IDs='*'
   pyftsubset NotoSerifCJKsc-Bold.otf \
     --output-file=assets/fonts/NotoSerifCJKsc-Bold-bmpcjk.otf \
     --unicodes="$UNICODES" --name-IDs='*'
   ```
   - 同步生成一个极小的码点清单 `assets/fonts/cmap_ranges.json`（~20 KB，记录 4 个字体文件 `cmap` 并集闭区间，详见 Q3 监控方案），生产运行时**零 `fontTools` 依赖**即可做毫秒级缺字巡检。

---

## Q2：Phase 2 可执行实施指令清单

### 步骤 1：`Dockerfile` 增量片段（⚠️ 注意 `.tcbignore` 排除了 `scripts/`！）

经核查 `.tcbignore`，腾讯云托管上传构建包时会排除 `scripts/`、`docs/`、`tests/`，但**保留 `assets/` 与 `src/`**。因此：
- 4 个字体文件 + `cmap_ranges.json` 放 **`assets/fonts/`**（随 `COPY . /app` 自动进入镜像）；
- **无需改 `apt-get`**（纯 Python wheel + 自包含字体）；
- Build 期 18 符号自检必须通过 `python -m src.kid_app.export_stage_pdf --self-check` 执行（绝不可放到会被 `.tcbignore` 排除的 `scripts/`！）。

```dockerfile
# Dockerfile 增量（在 COPY . /app 与 ENV PYTHONPATH=/app 之后追加）：
# Phase 2: 构建期硬门禁 —— 离线用容器自带字体 (ignore_system_fonts=True) 编译含全部 18+ 音乐/简谱符号与中文粗/常规体的冒烟 PDF
RUN python -m src.kid_app.export_stage_pdf --self-check
```

### 步骤 2：`requirements.txt` 增量

仅加 **1 行**（不引入 `pypdfium2`，不引入 `fontTools`）：

```text
# Phase 2 (sprint-26123003): 服务端矢量 PDF 渲染引擎 (pure Rust abi3 wheel, ~32.5MB, 零 C 图形库依赖)
typst==0.15.2
```
> 锁 `==0.15.2`（与 `starlette==1.10.0` / `cos-python-sdk-v5==1.9.44` 同规范，防止未来版本变更 `json(bytes(...))` 或 `sys_inputs` 语义导致本地/容器漂移）。

### 步骤 3：`src/kid_app/export_stage_pdf.py` 模块契约与关键实现

新建 `src/kid_app/export_stage_pdf.py`，核心接口与硬约束如下：

```python
from pathlib import Path
from typing import Any, Literal, Tuple
import asyncio, json, logging, typst

TYPST_DIR = Path(__file__).resolve().parent / "templates" / "typst"
FONTS_DIR = Path(__file__).resolve().parents[2] / "assets" / "fonts"
CMAP_MANIFEST = FONTS_DIR / "cmap_ranges.json"
_PDF_SEMAPHORE = asyncio.Semaphore(2)
_COMPILE_TIMEOUT_SEC = 15.0

ExportView = Literal["subject", "table", "group"]

def build_export_context(
    payload: dict,
    view: ExportView = "subject",
    include_assign: bool = False,
) -> dict:
    """将 _build_stage_detail_payload + _filter_payload_by_days 的输出转为 Typst 纯展示 JSON。
    硬要求：
    1. 所有时长统一走 src.kid_app.duration_fmt（fmt() 用于总/日/科时长，short() 用于单次时长），严禁裸分钟整数。
    2. 速度统一预格式化：bpm > 0 时 f"{note}={bpm}"，否则 "-"；同科速度跨度 min==max 显示单值，否则 f"{note}={min_b} → {max_b}"。
    3. 补齐 reps_text（f"{reps}遍" 或 "-"）与科目合计 reps_total（None 时不展示）。
    4. 生成 range（中文起止日）与 yymmdd 文件名段，确保负序早期大课 (stage_order < 0) 也安全不报 None 错。
    """

def find_missing_glyphs(ctx: dict) -> list[str]:
    """遍历 render_ctx 内全部字符串，与缓存的 cmap_ranges.json 并集比对（耗时 <0.2ms）。
    跳过 ASCII 控制字符/空白/变体选择符；返回不在字库内的去重字符列表（供日志报警与响应头）。
    """

def compile_stage_pdf_sync(render_ctx: dict, view: ExportView = "subject") -> bytes:
    """同步调用 Typst 编译，零临时文件（sys_inputs 内存传参），强制 ignore_system_fonts=True。"""
    tpl = TYPST_DIR / f"stage_{view}.typ"
    return typst.compile(
        str(tpl),
        root=str(TYPST_DIR),
        font_paths=[str(FONTS_DIR)],
        ignore_system_fonts=True,
        sys_inputs={"data": json.dumps(render_ctx, ensure_ascii=False)},
    )

async def render_stage_pdf(
    payload: dict,
    view: ExportView = "subject",
    include_assign: bool = False,
) -> Tuple[bytes, list[str]]:
    """FastAPI 路由唯一入口：Semaphore(2) 限流 + asyncio.to_thread + 15s 超时保护。"""
    ctx = build_export_context(payload, view=view, include_assign=include_assign)
    missing = find_missing_glyphs(ctx)
    if missing:
        logger.warning(
            "[stage-pdf] missing_glyphs stage=%s view=%s count=%d chars=%s",
            payload.get("stage_order"), view, len(missing),
            ",".join(f"{c}(U+{ord(c):04X})" for c in missing[:10]),
        )
    async with _PDF_SEMAPHORE:
        pdf_bytes = await asyncio.wait_for(
            asyncio.to_thread(compile_stage_pdf_sync, ctx, view),
            timeout=_COMPILE_TIMEOUT_SEC,
        )
    return pdf_bytes, missing
```

- **`__main__` 自检入口（`python -m src.kid_app.export_stage_pdf --self-check`）**：
  1. 校验 `assets/fonts/` 下 4 个字体文件与 `cmap_ranges.json` 全部存在；
  2. 构造含 **全部 18 个实库特殊符号**（`♩♪♬ 2̇ 3̇ 5̣ 5̲ 3͟ 1͡ ᵛ ▼ ➡ ⭑ ／ — “ ” ¯ ·`）+ 常见/冷僻竹笛汉字（`吸气长音 颤音 剁音 历音 萨丽哈 鹧鸪飞 婺江欢歌 唢笙箫篪埙`）的测试上下文，分别编译 `subject` / `table` / `group` 三个模板；
  3. 断言 `find_missing_glyphs(smoke_ctx) == []`、输出 PDF 头 `%PDF-` 且非空；任何一项失败以非零退出码终止 Docker build。

### 步骤 4：`src/kid_app/templates/typst/` 四文件分工与共享方式

| 文件 | 纸张与方向 | 职责与共享调用 |
|---|---|---|
| `_common.typ` | —（纯库文件，被其余 3 文件 `#import "_common.typ": *`） | • `load-data()`：`json(bytes(sys.inputs.at("data")))`<br>• 真实三字体链：`#let font-stack = ("Noto Serif CJK SC", "DejaVu Sans", "Noto Sans Symbols2")`<br>• 色板与越界防护：`#let pal(i) = palette.at(calc.rem(i, palette.len()))`<br>• 公共组件：`render-header(d, view-label)`、`render-kpi-strip(d)`、`render-dist-bar(d)`、`render-assign-grid(d)`（2 列紧凑网格，仅 `d.include_assign` 且 `d.assign.len() > 0` 时渲染）、`render-footer(d)` |
| `stage_subject.typ` | **A4 竖版**（`margin: (x: 10mm, y: 9mm)`，`fill: c-paper`） | **默认手机/老师审阅版**：按科目聚合展示本周进度、速度跨度、遍数与明细（严格修清 P1-2 全部 6 项缺陷，见步骤 7） |
| `stage_table.typ` | **A3 横版**（`paper: "a3", flipped: true, margin: (x: 8mm, y: 8mm), fill: c-paper`） | **全周矩阵总表版**：复刻现有 Mac 版深棕表头（`#3d2e1e` / `#5c4a36`）+ 暖白斑马纹（`#faf6ee`）+ 金色日分割线（`#c9a030`）+ `table.header(repeat: true)` 重复 2 行表头 + `日总时长` & `小结` 尾行 |
| `stage_group.typ` | **A4 竖版**（`margin: (x: 10mm, y: 9mm)`，`fill: c-paper`） | **按天视图版**：复用 `_common.typ` 页眉/指标/占比条，按日深棕标题栏 → 科目 → 明细行输出 |

### 步骤 5：退役 `/api/practices/stage-image` 精确操作与防误删校验

按以下清单逐项清理（行号基于当前 HEAD `9ac92f1`）：

1. **`src/kid_app/app.py`**：
   - 删除 3 个路由：`POST /api/practices/stage-image`（`L1719–1895`）、`GET /api/practices/stage-image/file/{artifact_id}`（`L1898–1912`）、`GET /api/practices/stage-image/history`（`L1915–1963`）；
   - **保留** `_resolve_stage()` 与 `_filter_payload_by_days()`（供 `stage-export` 复用）。
2. **`src/kid_app/utils/image_extractor.py`**：整文件删除（已 `git grep` 确认零其他业务引用）。
3. **`src/report_templates.py`**：仅删除 `TEMPLATES["stage_academic"]`、`build_stage_image_prompt` 及其私有辅助 `_truncate` / `_build_stage_item_bar_chart` / `_build_stage_day_summary`（`L209–370`）；**严禁动 `L1–208` 的月报 `TEMPLATES["academic"]`、`build_prompt`、`build_monthly_report_prompt`**。
4. **`src/kid_app/templates/stage-print.html`**：删除残留的死代码块 `var __btnImage = ...` 及 `showImageModal()`（约 `L1845–1930`）。
5. **测试文件整理**：
   - 删除：`tests/test_stage_image_prompt.py`、`tests/test_extract_image_source.py`、`tests/test_image_download_retry.py`；
   - **改名保留**：将 `tests/test_api_stage_image.py` **重命名为 `tests/test_api_stage_detail.py`**，保留其中对 `_build_stage_detail_payload` / `_resolve_stage` / `_filter_payload_by_days` 的全部核心单测，删除 `POST /api/practices/stage-image` 路由测试，并新增 1 条负控断言：确认 `POST /api/practices/stage-image`、`GET /api/practices/stage-image/file/1`、`GET /api/practices/stage-image/history` 均返回 `404/405`；
   - 新增：`tests/test_api_stage_export.py`（覆盖 `subject`/`table`/`group` 三视图 PDF 头与非空、days 过滤、浮点/负序 stage_order、`include_assign`、`download=1`、无 missing glyph、并发 4 路调用串数据负控）。
6. **防误删与历史数据确认（验收必跑）**：
   - 数据库**不执行** `DROP TABLE report_artifacts`；
   - 运行 `pytest tests/ -k "report or monthly"`（及 `python -c "from src.report_templates import TEMPLATES, build_monthly_report_prompt; assert 'academic' in TEMPLATES"`）确认月报模板完好；
   - 运行 `git grep -n "stage-image\|image_extractor\|stage_academic" src/` 确认命中为 `0`。

### 步骤 6：`GET /api/practices/stage-export` 注册位置与参数（含前端接线）

- **注册位置**：`src/kid_app/app.py` 中紧跟 `@app.get("/api/practices/stage-detail")`（`L1620`）之后，**严格位于 `/api/practices/{date_str}` 之前**。
- **完整签名**：
  ```python
  @app.get("/api/practices/stage-export")
  async def api_practices_stage_export(
      stage_order: Optional[float] = None,
      date: Optional[str] = None,
      days: Optional[str] = None,
      view: Literal["subject", "table", "group"] = "subject",
      include_assign: bool = False,
      download: bool = False,
  ):
  ```
- **响应头**：
  - `Content-Type: application/pdf`
  - `Content-Disposition: inline; filename="Dizical-Practice-Detail-{YYMMDD}-{YYMMDD}-{Subject|Table|Grouped}[-{N}days].pdf"`（`download=True` 时换 `attachment`）
  - `Cache-Control: no-store`
  - 若存在缺字，附 `X-PDF-Missing-Glyphs: <count>`（正常情况为 `0` 或不发，方便 curl / 端测探针验证）
- **前端 `stage-print.html` 接线（遵循 Q3=A）**：
  - 顶部主按钮改为 **「导出 PDF」**（一键直开 `/api/practices/stage-export?stage_order=...&days=...&view=subject`；桌面端若当前在 `table` 视图可默认带 `view=table` 或统一 `subject`），右侧紧贴一个轻量下拉箭头 `▾`（或轻量弹层），提供 3 项切换：**「按科目 · A4 竖版（默认）」** / **「全周总表 · A3 横版」** / **「按天 · A4 竖版」** + 勾选「附本周老师要求」 + 最底下一行弱入口「浏览器原生打印（`window.print`）」。

### 步骤 7：P1-2 六项模板缺陷的正式 Typst 落地代码规范

逐条固化在 `stage_subject.typ`（及 `_common.typ`）中，实施方直接照写：

1. **跨页续标题 + 防孤行**（消灭 `p1→p2` 无头卡片与 `p5` 顶部孤行）：
   ```typst
   // 每个科目卡片：短科目 (<=5 条) 整块不拆页；长科目跨页自动重复科目头
   #let render-subject-card(i, it) = {
     let tbl = table(
       columns: (32pt, 46pt, 26pt, 30pt, 1fr),
       inset: (x: 4pt, y: 2.5pt),
       stroke: (x: none, y: 0.35pt + c-line),
       fill: (_, y) => if y == 0 { c-card } else if calc.odd(y) { c-paper } else { rgb("#fcf9f3") },
       table.header(
         repeat: true,
         table.cell(colspan: 5, inset: (x: 6pt, y: 4.5pt), stroke: (bottom: 0.8pt + pal(i)))[
           #grid(columns: (auto, 1fr, auto), align: (left + horizon, left, right + horizon),
             [
               #box(width: 3pt, height: 11pt, fill: pal(i), radius: 1pt)
               #h(4pt)
               #text(size: 10.5pt, weight: "bold")[#it.name]
               #if it.tempo_span != "" { h(5pt); text(size: 8.5pt, weight: "bold", fill: c-req)[#it.tempo_span] }
               #if it.reps_total != "" { h(5pt); text(size: 8pt, fill: c-muted)[#it.reps_total] }
             ],
             [],
             [
               #text(size: 10pt, weight: "bold", fill: c-accent)[#it.dur]
               #h(3pt)
               #text(size: 8pt, fill: c-muted)[#it.pct%]
             ],
           )
         ],
       ),
       ..it.rows.map(r => (
         text(size: 8pt, fill: c-muted)[#r.date],
         text(size: 8pt, fill: c-req)[#r.tempo],
         text(size: 8pt)[#r.reps],
         text(size: 8pt, weight: "bold", fill: c-accent)[#r.dur],
         text(size: 8.5pt)[#r.content],
       )).flatten(),
     )
     if it.rows.len() <= 5 { block(breakable: false, tbl) } else { tbl }
     v(4pt)
   }
   ```
2. **Stage 18（88 次明细）从 5 页压至 ≤ 3 页的具体排版参数**：
   - `page(paper: "a4", margin: (x: 10mm, y: 9mm), fill: c-paper)`；
   - 默认基础字号 `8.5pt–9pt`，页眉标题 `16pt`，4-KPI 栏合并为单行紧凑条（总高 ≤ 14mm，不用 4 个大留白卡片）；
   - 每日练习时长条压缩为单行 7 列（总高 ≤ 9mm）；
   - 科目图例 3 列紧凑排列（`row-gutter: 2pt`）；
   - 默认 `include_assign: false`（省下原 `p1` 整整半页空间！），明细表格 `y` 内距 `2.5pt`，科目间距 `4pt`；
   - **硬验收指标**：用实库 **Stage 18**（7 天 / 10 科 / 88 次）在 `include_assign=false` 下编译，页数 **必须 `<= 3` 页**（常规 3–5 天阶段 `1–2` 页）。
3. **补回 `reps`（遍数）**：见上方第 3 列 `r.reps` + 科目头 `it.reps_total`。
4. **时长口径统一**：Python `build_export_context()` 全部走 `duration_fmt.fmt()` / `duration_fmt.short()`，如 Stage 18 总时长显示 `6小时16分` 而非 `376分`。
5. **速度格式防呆**：Python 预拼 `f"{note}={bpm}"`（仅 `bpm > 0`），无速度传 `"-"`，消灭 `♩60` 漏等号与 `0` 误印。
6. **色板防越界**：全局唯一入口 `pal(i) = palette.at(calc.rem(i, palette.len()))`。

---

## Q3：风险控制、压测方法与生产缺字监控

### 3.1 CloudRun 1c2g 并发与内存实测方法

在 Phase 2 合并前，用本地 8765 服务（或等效 Python 进程）对最重真实数据 **Stage 18**（10 科 / 88 次）执行以下压测并记录进 `verify.md`：

1. **压测命令**：起 1 个 uvicorn 单 worker 进程，并发 `6` 个请求同时打 `GET /api/practices/stage-export?stage_order=18&view=subject` 与 `view=table`（验证 `Semaphore(2)` 排队不超时、不串数据、不 500）。
2. **观测指标与通过门槛**：
   - **单次耗时（P95）**：`< 1.0 s`（预期 150–400 ms）；
   - **6 并发峰值 RSS**（`ps -o rss= -p <pid>` 采样）：**`< 300 MB`**（1c2g 容器 2048 MB 内存安全线内）；
   - **内存泄漏负控**：连续循环编译 30 次后，RSS 回落/稳定在基线 + 50 MB 以内；
   - **并发串数据负控**：同时并发请求 `stage_order=18` 与 `stage_order=1` 各 3 次，校验返回 PDF 文本/字节哈希各自与对应 Stage 100% 匹配。

### 3.2 微信内置浏览器打开 `inline` PDF 兜底

- **主路径（iOS Safari / iOS Chrome / Mac）**：`Content-Disposition: inline`，点击后直接拉起系统原生 PDF 预览器（暖纸底纹完整），右上角一键转发微信给老师或存入「文件」。
- **微信内置 WebView 兜底**：
  - 前端检测 `/MicroMessenger/i.test(navigator.userAgent)`：
    1. 点击导出仍直接打开 `/api/practices/stage-export?...`（微信 iOS 新版支持内嵌打开 PDF 并右上角转发）；
    2. 同时在导出弹层/状态栏给一行轻量提示：**「微信内若无法直接保存，点右上角 `···` 在浏览器打开，或点此下载」**（下载链接附 `&download=1` 触发 `Content-Disposition: attachment`）。
  - Phase 2 真机验收清单中列为必测项（iPhone Safari + Chrome iOS + 微信内置浏览器三端各测 1 次）。

### 3.3 生产字体缺字（豆腐块）可监控方案（零第三方依赖、毫秒级实时捕获）

不依赖人工肉眼巡检，建立 **「构建期阻断 + 运行期检测 + 日志告警」三层防线**：

1. **构建期生成码点并集清单（`assets/fonts/cmap_ranges.json`，~20 KB）**：
   - 在制作字体子集时，用 `fontTools` 提取 `assets/fonts/` 下全部 4 个字体文件 `cmap` 的 Unicode 码点并集，压缩为有序闭区间数组 `[[32, 126], [19968, 40959], ...]` 随字体一起入库。
2. **运行期 `<0.2ms` 码点巡检（`find_missing_glyphs()`）**：
   - 每次 `render_stage_pdf()` 编译前，对 `render_ctx` 内全部字符串做二分查找，瞬间检出任何不在 `cmap_ranges.json` 内的字符（跳过空白与控制字符）。
3. **三路可观测信号**：
   - **CloudRun 控制台日志**：命中缺字立即输出结构化 `WARNING`：`[stage-pdf] missing_glyphs stage=38 view=subject count=1 chars=𪚥(U+2A6A5)`（CloudRun 日志关键词 `missing_glyphs` 可直接配告警或巡检）；
   - **HTTP 响应头**：仅在 `missing` 非空时附 `X-PDF-Missing-Glyphs: <count>`，便于自动化巡检脚本与端测断言 `0`；
   - **离线自愈 SOP**：一旦日志捕获新缺字，将对应码点加入 `scripts/build_typst_fonts.py` 白名单（或补对应符号字体）重跑子集脚本 + 过 `--self-check` 即可修复，无需猜测是哪个字体缺字。
