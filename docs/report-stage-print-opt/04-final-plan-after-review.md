---
type: final-plan
stage: "approved-with-notes"
reviewer: agy-neon-high
author_of_v2: Alma
date: 2026-12-30
status: 最终定稿（实施唯一依据）
---

# `/report/stage-print` 优化 —— 最终评审裁定与定稿架构方案

> **文档效力**：本文件为独立评审后的**最终定稿方案**，取代 `01` / `02` / `03` 中的冲突表述，作为后续编码实施的唯一权威依据。
> 需求基线（2026-12-30 15:06 用户确认）：**砍掉 PNG 导出（专注做好 PDF）**、**手机端表格零横向滚动条**、**彻底退役 `/api/practices/stage-image` 与「导出图片」按钮**。

---

## 1. 审批结论与问题清单

### 审批结论：**`PASS_WITH_NOTES`**

- **认可部分**：问题一/二/三根因准确；砍掉 PNG 聚焦服务端 Typst 矢量 PDF 极大降低了复杂度与 1c2g CloudRun 风险；Stage 18 真库 Typst 实跑验证了链路可行性；阶段选择器原型方向正确。
- **驳回/修正部分**：经直接核验业务代码、`~/dev/dizical/data/dizi.db` 真实数据与 `sample/` 渲染产物，发现 **2 项 P0 事实误判/高危漏洞**、**4 项 P1 架构与模板硬伤**、**3 项 P2 细节缺口**，已在下方逐项推翻并整合进 §5 最终方案，**无需再出 v3 规划文档，实施方直接按本稿执行即可**。

### P0 / P1 / P2 清单

| 级别 | 编号 | 评审发现（实证依据） | 强制修正要求 |
|---|---|---|---|
| **P0** | **P0-1** | **推翻 v2 §1.4 结论**：`list_stages()` 不返回 `items` **不是生产 bug**。`GET /api/practices/stage-detail`（`app.py:1479, 1490`）走 `get_stage_by_order()` / `get_stage_containing_date()`（均 `SELECT *` 并解析 `items`），从未调用 `list_stages()`；实测 `dizi.db` **41/41 期均有 `items > 0`**。页面未展示老师要求是因为 `stage-print.html:921` 主动没渲染。 | 否决给 `list_stages()` 塞入全量 `items` 的方案甲与多请求方案丙；保持 `/stages` 轻量化，只确保新导出接口走 `_resolve_stage()`，前端直接消费 `/stage-detail` 已有 `assignment_items`。 |
| **P0** | **P0-2** | **推翻 v2 §2.2 字体结论**：macOS `Songti SC` 不可进 Linux 容器；实查 `dizi.db` 含 **18 个非 CJK 特殊音乐/简谱符号**（除 `♩`/`♪` 外还有 `♬`、`U+0307` 高音点、`U+0323` 低音点、`U+0332`/`U+035F` 减时线、`U+0361` 连音线、`ᵛ` 换气记号、`▼`、`➡`、`⭑`）。开源 `Noto Serif SC` **不含**音符与大部分符号，不加回退字体线上必出豆腐块 `□`。 | 生产镜像必须打包 **静态 `NotoSerifSC-Regular/Bold.otf`（~22 MB）+ Debian `fonts-dejavu-core`（~2.3 MB）**，Typst 配置双字体回退链，并在 Docker build 增加全库 18 符号编译自检。 |
| **P1** | **P1-1** | **v2 §2.4 手机宽度算错 + §3 方案 A 边界模糊**：iPhone 17 Pro Max 竖屏 CSS 宽约 `440px ≈ 116.4mm`（物理宽 ~71mm），非 v2 写的 `~155mm`（横屏高度），故方案 B（174mm）在手机竖屏同样溢屏。同时 v2 未明确手机端「表格」Tab 如何处置。 | 收紧为 **「方案 A-Strict」**：`<768px` 页面仅提供 `按科目（默认）\| 按天`（隐藏 36 列矩阵 Tab，确保屏幕绝对零横滑）；但「导出 PDF」仍支持任选 **A4 竖版按科目（默认）** 或 **A3 横版全周矩阵**。 |
| **P1** | **P1-2** | **`sample/stage-report-sample.typ` 存在 6 处生产级缺陷**（实看 `p1/p2/p5.png` 发现）：① 跨页拆卡无续标题、`p5` 顶部孤行；② 单周排到 5 页过于冗长；③ 丢失 `reps`（遍数）；④ 时长退化为整数分钟 `376 分`（丢秒与小时格式）；⑤ `#e.note#e.bpm` 漏 `=` 号渲染成 `♩60` 且 `bpm=0` 会误印 `0`；⑥ `palette.at(i)` 超过 10 科直接数组越界崩溃。 | 在 Phase 2 正式 `.typ` 模板中 6 项全部修清（详见 §5.3）。 |
| **P1** | **P1-3** | **退役 `/api/practices/stage-image` 影响面未盘点**：v2 未列清配套路由、工具模块、Prompt 模板与单测的精确增删边界，容易误删月报模板或留下挂掉的测试。 | 按 §5.2 清单精准拆除 3 个路由 + `image_extractor.py` + `stage_academic` + 3 个纯 image 单测，保留月报 `academic` 模板与 `report_artifacts` 历史表。 |
| **P1** | **P1-4** | **服务端 Typst 并发安全与路由注册缺设计**：`sample/` 硬编码读 `json("report-data.json")`，线上并发直接串数据；同步 `typst.compile()` 阻塞 FastAPI 事件循环。 | 强制通过 `sys_inputs` 或 `tempfile.TemporaryDirectory()` 传参 + `asyncio.to_thread()` + `asyncio.Semaphore(2)` 限流；路由注册在 `/api/practices/{date_str}` 之前。 |
| **P2** | **P2-1** | v2 §3 称选方案 A 就不需要 `print-color-adjust` 补丁，忽略了桌面/手机用户直接点浏览器菜单打印的场景。 | **保留 Phase 0 止血补丁**（10 行 CSS/JS 零成本兜底浏览器原生打印）。 |
| **P2** | **P2-2** | `mock/stage-selector-mock.html` 的导出弹窗仍含 PNG 选项，与变更后的需求不一致。 | 实施时删除 PNG 选项，改为「A4 竖版 · 按科目（默认）」与「A3 横版 · 全周表格」两种 PDF 导出选项。 |
| **P2** | **P2-3** | 微信内置 WebView 对 `Content-Disposition: inline` PDF 兼容性未定义兜底。 | 响应头默认 `inline`（适配 iOS Safari/Chrome 原生预览转发），支持 `?download=1` 切 `attachment` 并提供微信内「右上角在 Safari 打开」提示。 |

---

## 2. 逐条回答 v2 §7 的 6 个待答问题

### Q1：§1.4 的 `list_stages()` 缺 `items` —— 是否为 bug？选甲/乙/丙哪个？是否 Phase 1 必做？
- **裁定**：**不是生产 bug，是 Alma 测试脚本误调用导致的误判**。无需按甲/乙/丙「修复 `assignment_items` 恒空」——该字段在生产链路本来就是满的。
- **实证**（见 §3 专项裁定）：全仓库 `git grep` 显示 `db.list_stages()` 仅用于 `GET /api/practices/stages`（下拉列表），而 `GET /api/practices/stage-detail`（`app.py:1479, 1490`）和 `_resolve_stage()`（`app.py:1509, 1517`）全部调用 `db.get_stage_by_order()` / `db.get_stage_containing_date()`，两者已完整返回 `items`；实库 `dizi.db` 41/41 期均有作业项。
- **Phase 1 做法**：保持 `list_stages()` 不返回大段 `requirements` 文本；若需要为 0 练习周在选择器展示科目名，只需顺手从已解析的 `items` 中投影轻量 `assigned_items: list[str]`（仅科目名）即可。

### Q2：§3 表格横滑 —— A / B / C 选哪个？手机端是否保留矩阵可见？
- **裁定**：**选方案 A，并明确收紧为「方案 A-Strict」——手机端（`<768px`）屏幕不展示 36 列矩阵，彻底零横滑；但手机端导出 PDF 仍可选择导出 A3 横版矩阵**。
- **理由**（见 §4 独立推演）：纠正宽度计算后，iPhone 17 Pro Max 竖屏仅 `116.4mm`（非 155mm），方案 B（174mm）仍严重溢屏且砍掉了老师最看重的跨日对比，方案 C 仍带横滑违反用户硬要求。只有在 `<768px` 隐藏 36 列矩阵 Tab、以 `按科目（默认）| 按天` 承载手机阅读，同时在 PDF 导出提供 A4 竖版与 A3 横版双选项，才同时满足「零横滑 + 保留全周矩阵给老师看」。

### Q3：§2.2 生产字体 —— 用哪套中文字体？体积与授权？`♩`/`♪`/简谱高音点是否要单独符号字体？
- **裁定**：**必须配独立符号回退字体**。生产方案采用 **静态 `NotoSerifSC-Regular.otf` + `NotoSerifSC-Bold.otf`（SIL OFL）+ Debian `fonts-dejavu-core`（Bitstream Vera / Public Domain）**，精确体积核算见 §6。
- **理由**：实库存在 18 个非 CJK 音乐与简谱组合符号（含 `♩♪♬`、上下加点、减时线、连音弧线、`ᵛ` 换气记号、箭头、星标）。`Noto Serif SC` 专注汉字与标点，不含音符；`DejaVu Sans`（仅 2.3 MB）经核实完整覆盖上述全部关键音符与组合变音符。

### Q4：§6 渲染引擎 —— Typst 还是 WeasyPrint？
- **裁定**：**拍板 Typst（`typst>=0.15.2`）**。
- **理由**：砍掉 PNG 后，生产连 `pypdfium2` 都不需要装，仅增 1 个纯 wheel 包 `typst`（零 Pango/Cairo C 依赖）；Docker 总增量 ~55–65 MB（不到 WeasyPrint 的 1/4）、内存峰值 30–80 MB、单次 100–300 ms，在 CloudRun 1c2g 上极其稳健，且已通过 Stage 18 真实数据验证。

### Q5：范围收窄 —— PNG 砍掉后，是否还有必须保留的 PNG 相关能力？
- **裁定**：**没有，彻底砍净**。
- **理由**：给竹笛老师看练习明细时，矢量 PDF 在微信内打开即可原生浏览、无损放大看清小节标注和 `♩=92` 速度、自动多页整齐翻阅且便于微信文件留档，体验全面优于单张超长位图。彻底删掉 PNG 可同步清除 `pypdfium2`、`image_extractor.py`、`hermes` 依赖、临时盘 404 隐患及 iOS Web Share 异步手势陷阱。

### Q6：本次 Review 结论及需补做项？
- **裁定**：**`PASS_WITH_NOTES`**。无需退回重写规划文档，实施方直接对照 §1 清单与 §5 定稿方案推进即可；启动 Phase 2 前先完成 **Docker 内真实字体 + 全库 18 符号渲染冒烟测试**（5 分钟可验证完）。

---

## 3. 对 §1.4 新发现的独立裁定

### 实证核查路径

1. **全仓调用点核查（`git grep`）**：
   - `db.list_stages()`（`src/database.py:1501`、`src/database_mysql.py:1345`）：**全生产代码仅 1 处调用** —— `src/kid_app/app.py:1453`（`GET /api/practices/stages`）。
   - `_build_stage_detail_payload(stage)`（`src/kid_app/app.py:1314`）：仅被 `GET /api/practices/stage-detail`（`app.py:1494`）和待退役的 `stage-image`（`app.py:1588`）调用，两者传入的 `stage` 均来自 `db.get_stage_by_order()` 或 `db.get_stage_containing_date()`（均执行 `SELECT *` 并 `json.loads(row["items"])`）。
2. **真实数据库核查（`~/dev/dizical/data/dizi.db`）**：
   - 唯一有效 stage 共 **41 期**（正序 29 期 + 负序 12 期，浮点 0 期）。
   - **`items` 非空的期数 = 41 / 41（100%）**；`notes` 非空 = 9 / 41。
3. **前端核查（`src/kid_app/templates/stage-print.html:921`）**：
   - 注释明写 `/** 页眉：无老师要求模块；分组视图保留科目小计 chips */` —— 接口早已返回 `assignment_items`，只是前端未渲染。

### 裁定结论

- **Alma 误判原因**：在本地独立脚本中错误地把 `db.list_stages()` 的列表项字典直接喂给了 `_build_stage_detail_payload()`，复现了一条**生产环境并不存在**的调用路径。
- **架构裁定**：
  - **禁止**采用方案甲（往 `list_stages()` 塞入全量 `items` 作业全文会平白增大列表 JSON 体积，违背列表轻量原则）。
  - **禁止**采用方案丙（前端本来就会调 `/stage-detail`，无需额外懒加载接口）。
  - **正确做法**：① 保持 `list_stages()` 轻量（若聚合时给无练习周兜底，只提取科目名数组 `assigned_items: list[str]`）；② 新的 `GET /api/practices/stage-export` 必须调用 `_resolve_stage()` 走 `get_stage_by_order()` / `get_stage_containing_date()`；③ Phase 3 前端直接渲染 `/stage-detail` 已经返回的 `assignment_items`。

---

## 4. 对 §3 表格横向滚动三方案的独立裁定

### 先纠偏一处基础数学

v2 §2.4 写「iPhone 17 Pro Max 可用宽 ~155mm」有误——**155mm 是手机竖屏长度（约横屏宽度）**，而非竖屏宽度：
- iPhone 17 Pro Max 竖屏逻辑宽度 = **440 CSS px**（约 `116.4mm` @ 96dpi，物理屏幕宽约 `71mm`）；普通 iPhone（15/16/17）仅 **390–402 CSS px**（`103–106mm`）。
- 36 列矩阵最小宽度 = `20 + 7×48 = 356mm`（是竖屏 CSS 宽的 **3.1–3.4 倍**）。
- 即便是 **方案 B**（压缩到 `174mm`），在 iPhone 竖屏 `103–116mm` 上依然**溢出 58–71mm**，根本无法在不横滑、不挤爆汉字的前提下塞进手机竖屏！

### 三方案独立评判

| 方案 | 手机竖屏零横滑？ | 老师审阅核心价值（同曲跨日进展） | 维护成本 | 独立裁定 |
|---|---|---|---|---|
| **方案 A-Strict**（手机屏只出 `按科目\|按天`，隐藏 36 列矩阵；桌面/iPad 保留矩阵；PDF 双模 A4 竖 / A3 横） | **100% 零横滑** | **完整保留并更强**：按科目卡片把同曲 7 天纵向叠放，直接标出 `♩=60 → 82` 提速跨度，比横扫 36 列更易读 | 中（Web 端手机/桌面共用同一套数据源，仅 CSS 断点控制 Tab 可见性；Typst 维护 A4 竖版 + A3 横版 2 份精简模板） | **采纳（最终方案）** |
| **方案 B**（矩阵压成 8 列收缩表） | **不达标**（174mm > 116mm 竖屏宽，强压到 116mm 每格仅 ~13mm，只能塞 2 个汉字） | **受损**：文字竖排折行成细长条，失去「一目了然」 | 低 | **否决** |
| **方案 C**（矩阵加折叠列组） | **违反用户硬性要求**（横滑条仍在） | 中 | 低 | **否决** |

### 方案 A-Strict 的关键落地细则（补齐 v2 空白）

1. **Web 端视口分流**：
   - **`< 768px`（iPhone 竖屏）**：视图切换仅显示 **`按科目`（默认）| `按天`**，不渲染 `表格` Tab 与 36 列横滑 DOM；若用户从桌面带 `?view=table` 链接在手机打开，自动降级展示 `按科目` 并给一行极轻提示「手机端已自动切换为按科目视图，导出 PDF 可选 A3 横版总表」。
   - **`>= 768px`（iPad / Mac）**：显示 **`按科目` | `按天` | `表格`**，记忆用户上次选择（默认桌面可延续上次偏好，首次访问默认 `按科目`）。
2. **PDF 导出双布局（手机桌面通用）**：
   - **默认：`按科目`（A4 竖版，手机微信打开免横屏、字号清晰、2–3 页内）**；
   - **可选：`全周总表`（A3 横版矩阵，复刻 Mac 满页一览风格，自带暖纸底纹与深棕表头）**；
   - （可选支持 `按天` A4 竖版，与 `按科目` 共用页眉/概览组件，改动极小）。

---

## 5. 最终规整架构方案（实施蓝图）

### 5.1 总体架构

```mermaid
flowchart LR
    DB[(Cloud MySQL / SQLite)] --> S1["GET /api/practices/stages<br/>2条查询+内存聚合 (<5ms)<br/>修正负序倒置与重叠窗口"]
    DB --> S2["GET /api/practices/stage-detail<br/>stage_order: float<br/>已含完整 assignment_items"]
    DB --> S3["GET /api/practices/stage-export<br/>?stage_order=&days=&view=subject|table|group&include_assign=0|1"]

    S1 --> UI1["新版 Stage 选择器<br/>Stepper + 桌面 Popover / 手机 Bottom Sheet<br/>按月分组 + 折叠早期大课档案"]
    S2 --> UI2["响应式报告页<br/>手机(<768px): 按科目(默认) | 按天 (零横滑)<br/>桌面/iPad: 按科目 | 按天 | 表格"]
    S3 --> TYP["Typst 服务端渲染 (asyncio.to_thread + Semaphore(2))<br/>字体: Noto Serif SC + DejaVu Sans<br/>直出无状态矢量 PDF 字节流 (零容器落盘)"]
    TYP --> OUT["iOS 原生 PDF 预览器一键发微信 / Mac 直接打开下载"]
```

### 5.2 接口定义与退役清单

#### A. 升级接口：`GET /api/practices/stages`
- **实现**：保留 `db.list_stages()`（顺手提取轻量科目名数组 `assigned_items: list[str]`，不返回长文 `requirements`）+ 追加 1 条全表轻量分组 SQL：
  ```sql
  SELECT practice_date, item_id, MAX(item_name) AS item_name,
         COUNT(*) AS session_count,
         SUM(duration_minutes) AS total_minutes,
         SUM(CASE WHEN COALESCE(duration_seconds, 0) > 0
                  THEN duration_seconds ELSE duration_minutes * 60 END) AS total_seconds
  FROM practice_sessions
  GROUP BY practice_date, item_id
  ```
- **负序阶段防重算与排序规则**：
  - 正序阶段（`stage_order > 0`）：按 `stage_order DESC` 排列，取 `[stage_start, min(stage_end or today, today)]` 聚合。
  - 负序阶段（`stage_order < 0`，早期大课）：按 `lesson_date DESC` 排列（修正时间倒置：`#12 2026-03-07` 在前，`#1 2025-11-08` 在后）；聚合区间按 `lesson_date` 升序推算至**下一期 `lesson_date` 前一日**（末期截止 `2026-03-14`），彻底消除 4 个月重叠重复统计；响应中增 `is_legacy: true` 与 `display_end: null`。
- **新增返回字段**（向后兼容旧字段）：
  `practice_days`, `total_seconds`, `total_minutes`, `session_count`, `practiced_item_count`, `top_items`（前 3 个科目名，无练习时回退 `assigned_items[:3]`）, `is_legacy`, `is_current`。

#### B. 修正接口：`GET /api/practices/stage-detail`
- 参数 `stage_order: Optional[int]` → **`Optional[float]`**（同步修正 `_resolve_stage()`，支持浮点大课及负数大课，消除 422）。
- 已有 `assignment_items` 保持不变，供前端折叠渲染「本周老师要求」。

#### C. 新增核心接口：`GET /api/practices/stage-export`
- **注册位置**：必须位于 `/api/practices/{date_str}` 之前（与 `stage-detail` 同区）。
- **鉴权**：复用 `/api/practices/stage-detail` 现有访问控制策略。
- **参数**：
  - `stage_order: Optional[float] = None` / `date: Optional[str] = None`（复用 `_resolve_stage()`）
  - `days: Optional[str] = None`（逗号分隔 `YYYY-MM-DD`，复用 `_filter_payload_by_days()`）
  - `view: Literal["subject", "table", "group"] = "subject"`
  - `include_assign: bool = False`（默认不展开长段作业要求以控制页数；勾选后附在首页紧凑 2 列呈现）
  - `download: bool = False`（默认 `inline` 适配 iOS 原生预览；`true` 切 `attachment`）
- **实现硬约束**：
  - 复用 `src/kid_app/duration_fmt.py` 统一时长口径（小时/分/秒与前端 100% 一致）。
  - 使用 `tempfile.TemporaryDirectory()` 或内存 `sys_inputs` 传入序列化 JSON，**禁止写入共享路径 `report-data.json`**。
  - 在 `asyncio.Semaphore(2)` 下通过 `await asyncio.to_thread(compile_stage_pdf, ...)` 执行，超时保护 15s；异常返回 JSON `500`（记录脱敏日志）。
  - **无状态直出**：`Response(content=pdf_bytes, media_type="application/pdf", headers={"Content-Disposition": f'{disp}; filename="{fname}"', "Cache-Control": "no-store"})`。
  - 文件名规范：`Dizical-Practice-Detail-{YYMMDD}-{YYMMDD}-{Subject|Table|Grouped}[-{N}days].pdf`。

#### D. 精准退役清单（彻底清理 PNG / `hermes` 断链）
- **删除路由**（`src/kid_app/app.py`）：
  - `POST /api/practices/stage-image`（`:1566`）
  - `GET /api/practices/stage-image/file/{artifact_id}`（`:1745`）
  - `GET /api/practices/stage-image/history`（`:1762`）
- **删除文件**：
  - `src/kid_app/utils/image_extractor.py`（已核实无其他业务引用）
  - `tests/test_stage_image_prompt.py`、`tests/test_extract_image_source.py`、`tests/test_image_download_retry.py`
- **精简文件**：
  - `src/report_templates.py`：仅删除 `TEMPLATES["stage_academic"]` 与 `build_stage_image_prompt()` 等 stage 专用函数；**严禁动月报 `TEMPLATES["academic"]` 及 `build_monthly_report_prompt()`**。
  - `tests/test_api_stage_image.py`：保留对 `_build_stage_detail_payload` / `_resolve_stage` / `_filter_payload_by_days` 的有效单测（可重命名为 `tests/test_api_stage_detail.py`），移除 `POST /stage-image` 路由测试。
  - `src/kid_app/templates/stage-print.html`：删除「导出图片」按钮、SSE 监听与 `showImageModal()`。
- **数据库**：不执行 `DROP TABLE report_artifacts`（保留历史数据，避免破坏性 DDL）。

### 5.3 Typst 正式模板修复规范（修正 `sample/` 全部 6 项缺陷）

在 `src/kid_app/templates/typst/` 下新建 `stage_subject.typ`（A4 竖版按科目）、`stage_table.typ`（A3 横版全周矩阵）、`stage_group.typ`（A4 竖版按天），共享 `_common.typ`（色板/页眉/占比条/页脚）：

1. **跨页不丢标题、不现孤行**：每个科目使用 Typst 原生 `#table`（带 `table.header(repeat: true)` 展示科目名 + 速度跨度 + 科目总时长 + 占比），短科目（≤ 6 行）用 `block(breakable: false)` 整块防断，长科目跨页自动续印科目头，杜绝 `p2` 无头表格与 `p5` 顶部孤行。
2. **紧凑信息密度（把 Stage 18 从 5 页压到 2–3 页）**：
   - 压缩页边距（`x: 11mm, y: 10mm`）、行内距（`y: 2.5pt`）与卡片间距（`4pt`），正文 `9pt`、页眉指标单行 3 列紧凑条；
   - 默认 `include_assign=false`（勾选时以 2 列紧凑网格附于页尾或概览下方，避免挤占半页首页）。
3. **补回 `reps`（遍数）**：每条明细列清晰展示 `日期 | 速度 | 遍数 | 单次 | 内容`（无遍数留 `-`），科目头汇总 `共 N 遍` 与速度跨度 `♩=60 → 82`。
4. **时长口径统一**：后端预格式化后传给 Typst（使用 `src/kid_app/duration_fmt.py`，如 `6小时16分`、`10分49秒`、`10:00`），不再在模板内拼原始整数分钟。
5. **速度格式防呆**：仅当 `bpm > 0` 时拼 `"{note}={bpm}"`（修复漏 `=` 的 `♩60` bug）；无速度时输出 `-`。
6. **色板防越界**：所有色板取色统一走 `palette.at(calc.rem(i, palette.len()))`。

### 5.4 分阶段实施拆分与文件清单

| 阶段 | 涉及文件 | 核心交付 | 预估工时 |
|---|---|---|---|
| **Phase 0：浏览器打印止血 + 浮点修补** | `src/kid_app/templates/stage-print.html`、`src/kid_app/app.py` | 1. `@media print` 补 `* { -webkit-print-color-adjust: exact !important; print-color-adjust: exact !important; }`；<br>2. 删除 `applyPrintPaperFix()` 的 `minHeight = '297mm'`（消除空白第 2 页）；<br>3. `stage_order: Optional[float]` | **0.5 天** |
| **Phase 1：阶段选择器 + 聚合接口** | `src/database.py`、`src/database_mysql.py`、`src/kid_app/app.py`、`src/kid_app/templates/stage-print.html`、`src/kid_app/static/js/stage-picker.js`（新建）、`tests/test_stages_agg.py`（新建） | 1. `/stages` 2 查询轻量聚合 + 负序排序/防重算 + `assigned_items`；<br>2. 落地 Stepper + 桌面 Popover / 手机 Bottom Sheet 选择器（参考 `mock/stage-selector-mock.html`）；<br>3. 手机端顶栏压至 2 行轻量条 + 即选即生效天数筛选 | **2 天** |
| **Phase 2：服务端 Typst PDF 导出 + 退役 `stage-image`** | `Dockerfile`、`requirements.txt`、`assets/fonts/`（新建）、`src/kid_app/export_stage_pdf.py`（新建）、`src/kid_app/templates/typst/{_common,stage_subject,stage_table,stage_group}.typ`（新建）、`src/kid_app/app.py`、`src/report_templates.py`、`src/kid_app/templates/stage-print.html`、清理 `image_extractor.py` 及旧测试、新建 `tests/test_api_stage_export.py` | 1. 接入 Typst + NotoSerifSC + DejaVu Sans + Docker build 18 符号自检；<br>2. 上线 `GET /api/practices/stage-export`（A4 按科目 / A3 横版矩阵 / A4 按天，全暖纸底纹）；<br>3. 前端替换导出交互（移除「导出图片」按钮，只保留 PDF 导出入口含板式切换）；<br>4. 完整退役 `stage-image` 链路 | **2.5–3 天** |
| **Phase 3：手机端零横滑 & 老师审阅视图升级** | `src/kid_app/templates/stage-print.html`、`tests/e2e/` | 1. 落地 **方案 A-Strict**：手机 `<768px` 默认 `按科目` + `按天`（零横滑，隐藏 36 列矩阵 Tab），桌面保留 `表格`；<br>2. 补回页眉周期日期、科目占比横条、折叠「本周老师要求」（直读现有 `assignment_items`）；<br>3. 手机端 `按天` 视图改清晰卡片流 | **1.5–2 天** |

**总工时**：约 **6.5–7.5 天**，每个 Phase 可独立提 PR、独立上线验收。

---

## 6. 生产字体方案与 Docker 体积精确核算

### 为什么必须修正 v2 §2.2

v2 用 macOS 专有字体 `Songti SC` 跑通测试，但 `Dockerfile` 基于 `python:3.12-slim`（无中文字体、无 Songti SC）。经扫描 `~/dev/dizical/data/dizi.db` 全部 `practice_sessions` 与 `weekly_assignments`，生产环境实际出现 **18 个非 CJK 特殊符号**：

`♩ (U+2669)`, `♪ (U+266A)`, `♬ (U+266C)`, `̇ (U+0307 简谱高音点)`, `̣ (U+0323 简谱低音点)`, `̲ (U+0332 八分减时线)`, `͟ (U+035F 十六分减时线)`, `͡ (U+0361 连音线)`, `ᵛ (U+1D5B 换气记号)`, `▼ (U+25BC)`, `➡ (U+27A1)`, `⭑ (U+2B51)`, `⁄ (U+2044)`, `—`, `“`, `”`, `¯`, `·`。

### 生产字体组合与授权

| 组件 | 来源 / 包名 | 开源授权 | 覆盖职责 | 磁盘增量 |
|---|---|---|---|---|
| **主中文字体** | 静态 `NotoSerifSC-Regular.otf` + `NotoSerifSC-Bold.otf`（Google `notofonts/noto-cjk` 静态 OTF，**禁用 Variable Font**）放 `assets/fonts/` | **SIL OFL 1.1**（免费商用、允许打包分发） | 简体中文宋体（与现有 Mac PDF `STSongti-SC` 档案书卷质感高度一致）+ 中文标点 | **~20–24 MB**（每字重 ~10–12 MB；若想再减半可后续用 `fonttools` 按 GB2312+常用字子集化至 ~6–8 MB） |
| **符号/音符回退字体** | Debian `apt-get install fonts-dejavu-core` | **Bitstream Vera / Public Domain** | 完整覆盖 `♩♪♬`、全部简谱组合变音符（`U+0307/0323/0332/035F/0361`）、`ᵛ`、`▼`、`➡` 等 | **~2.3 MB**（下载仅 ~830 KB） |
| **Typst 引擎** | `typst>=0.15.2`（`requirements.txt`，预编译 Linux manylinux wheel） | **Apache-2.0** | 矢量 PDF 编译引擎（无需 `pypdfium2`、无需 Pango/Cairo） | **~30–35 MB** |
| **合计镜像增量** | — | 全部合规可商用 | — | **~52–61 MB**（远低于 `fonts-noto-cjk` 整包的 250–500 MB） |

### Typst 与 Dockerfile 集成规范

```typst
// _common.typ
#set text(
  font: ("Noto Serif SC", "DejaVu Sans"),
  lang: "zh",
  region: "CN",
)
```

```dockerfile
# Dockerfile 增量片段
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl gcc fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*
# assets/fonts/ 随 COPY . /app 进镜像；Python 调用 typst.compile(..., font_paths=["/app/assets/fonts", "/usr/share/fonts"])
# Build 期硬门禁：编译 1 份含全部 18 特殊符号 + 中文粗/常规体的冒烟脚本，确认零 missing glyph warning
```

> **实施期门禁提醒**：在 Phase 2 首日用 Docker（`linux/amd64` 或本机容器）实测 1 次 `typst.compile()` 渲染上述 18 个字符，重点目视检查简谱组合符号 `2̇` / `5̣` / `5̲` 在 `Noto Serif SC + DejaVu Sans` 下的对齐位置；若某个稀有符号（如 `⭑ U+2B51`）在 `DejaVu Sans` 缺失，可用 `NotoSansSymbols2-Regular.ttf`（~400 KB）补入回退链第 3 位。

---

## 7. 风险控制与验收标准

### 主要风险与缓解

| 风险 | 缓解措施 |
|---|---|
| 1c2g CloudRun 并发导出内存/CPU 抖动 | `asyncio.Semaphore(2)` 并发上限 + `asyncio.to_thread` 防阻塞 + 15s 超时保护；压测 5 并发峰值 RSS 须 `< 300 MB`。 |
| 微信内置浏览器拦截 `inline` PDF 预览 | 真机验证微信内打开行为；提供 `?download=1` 兜底与「右上角在 Safari 打开」提示文案。 |
| 负序早期大课区间推算边界错误 | 为 SQLite + MySQL 双后端补齐 `Stage -1..-12` 单测，断言各期时长之和不高于 `2025-11-08 ~ 2026-03-14` 全量 session 之和。 |
| 误删月报 `report_templates.py` 或破坏旧数据 | 精准只删 `stage_academic` / `build_stage_image_prompt`，保留 `academic` 与 `report_artifacts` 表；跑全量 `pytest`。 |

### 端到端验收标准（Definition of Done）

1. **阶段选择器**：
   - iPhone（390×844 / 440×956）底部弹出 Bottom Sheet、Mac（1440×900）弹出 Popover；支持 `‹/›` 步进、月份快筛、曲目/阶段号搜索、按月分组进度条；12 期早期大课默认折叠且按上课时间倒序，无重叠时长虚高。
2. **手机端零横滑 & 老师审阅清晰度**：
   - iPhone 竖屏访问 `/report/stage-print`，**任意操作下 `documentElement.scrollWidth <= window.innerWidth`**（零横向滚动条）；默认展示「按科目」视图，首页一眼看到总时长、练习天数、科目占比条、每科速度进步跨度与折叠老师要求。
3. **iPhone 导出 PDF（核心验收）**：
   - 在 iPhone 17 Pro Max（Safari 与 Chrome iOS 各测一次）点击导出 PDF：
     - **A4 竖版按科目 PDF**：完整暖纸底纹 `#fffdf7` + 彩色占比条 + 卡片底色 + 无跨页无头断卡 + 无孤行 + Stage 18 压缩至 ≤ 3 页 + 零豆腐块 `□` + 耗时 `< 1s`。
     - **A3 横版全周矩阵 PDF**：`MediaBox` 精确为 A3 横排（`1190.55×841.89 pt`）+ 深棕表头 `#3d2e1e` 与斑马纹完整 + 1 页内无空白页。
   - **原生 `window.print()` 兜底**：iPhone 上不再出现纯白第 2 页，表内底色正常呈现。
4. **清理彻底**：
   - 页面无「导出图片」按钮；`/api/practices/stage-image*` 三个路由返回 404；代码库中 `stage-print` 相关链路零 `hermes` 引用；全量 `pytest` 通过；CloudRun 容器镜像增量 `<= 70 MB`。
