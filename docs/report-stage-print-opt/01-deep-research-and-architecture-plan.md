# `/report/stage-print` 深度调研报告与架构优化方案

> **一句话结论（Executive Summary）**：三个表面独立的缺陷实际指向同一组底层问题——原生 `<select>` 缺乏业务聚合信息、导出图片仍绑死在 CloudRun 镜像中根本不存在的 `hermes` AI 生图链路、而 iPhone 导出 PDF 依赖不支持背景印刷与 `@page` 横向尺寸的 iOS `UIPrintInteractionController`。推荐用 **「API 轻量聚合 + 响应式 Stage 选择器 + 统一服务端 Typst 渲染（单源直出矢量 PDF 与高清 PNG）+ 面向老师审阅的手机端『按科目/按天』视图」** 一次性根治，既适配当前 Tencent CloudRun 1c2g 规格，也真正实现「给老师看可视性强、手机端阅读友好、一目了然」。

---

## 1. 调研范围与实证依据

本次调研基于 `main`（`e15abe8`）代码、线上部署配置与两份真实 PDF 导出产物交叉核验：

| 证据来源 | 关键实证 |
|---|---|
| 主模板 | [`stage-print.html`](file:///Users/mt16/alma/worktrees/dizical/report-stage-print-opt/src/kid_app/templates/stage-print.html)（1618 行；无 `print-color-adjust`；`beforeprint` 硬设 `minHeight=297mm`） |
| 后端接口 | [`app.py`](file:///Users/mt16/alma/worktrees/dizical/report-stage-print-opt/src/kid_app/app.py#L1450-L1810)（`/api/practices/stages`、`/stage-detail`、`/stage-image`）、[`image_extractor.py`](file:///Users/mt16/alma/worktrees/dizical/report-stage-print-opt/src/kid_app/utils/image_extractor.py)、[`report_templates.py`](file:///Users/mt16/alma/worktrees/dizical/report-stage-print-opt/src/report_templates.py) |
| 数据层 | [`database.py`](file:///Users/mt16/alma/worktrees/dizical/report-stage-print-opt/src/database.py#L255-L277)、[`database.py`](file:///Users/mt16/alma/worktrees/dizical/report-stage-print-opt/src/database.py#L1501-L1568)、[`schema_mysql.sql`](file:///Users/mt16/alma/worktrees/dizical/report-stage-print-opt/schema_mysql.sql) |
| 部署规格 | [`Dockerfile`](file:///Users/mt16/alma/worktrees/dizical/report-stage-print-opt/Dockerfile)（`python:3.12-slim`，仅装 `curl`/`gcc`+Python 包，无 `hermes`）、[`cloudrun.yaml`](file:///Users/mt16/alma/worktrees/dizical/report-stage-print-opt/cloudrun.yaml)（1 vCPU / 2 GB RAM，1–3 实例，临时容器盘） |
| 真实 iPhone PDF | `Dizical-Practice-Detail-261227-270102-Table.pdf`（110 KB，2 页且第 2 页全白；`Producer: iOS Version 26.6 Quartz PDFContext`；`Creator: Chrome`；`MediaBox: [0 0 612 792]` 美国信纸竖排；底色全丢；字体退回 `PingFangSC`） |
| 真实 Mac PDF | `Dizical-Practice-Detail-261227-270102-Table-pc.pdf`（75 KB，1 页；`Producer: Skia/PDF m159`；`MediaBox: [0 0 1191.12 841.92]` A3 横排；暖白纸底+深棕表头+斑马纹完整；字体 `STSongti-SC`） |
| 需求与截图 | `MRD-report优化.md`、`阶段下拉框.png`、`IMG_3165.png` |

---

## 2. 三大问题根因分析

### 问题一：阶段下拉框过长、同质化信息干扰、UI 简陋

1. **后端只给日期外壳，没有区分度**：`GET /api/practices/stages`（`app.py:1450-1464`）仅返回 `id / stage_order / lesson_date / stage_start / stage_end / item_count`，丢失了 `notes` 和全部练习执行统计（练习天数、总时长、核心曲目）。前端只能拼出 50 行几乎一模一样的文本：
   `Stage 37 · 2026-12-20 ~ 2026-12-26 (课 2026-12-19)` —— 每行重复 3 次 `2026-`，并混入冗余的 `(课 ...)`，用户必须逐行肉眼扫读才能定位目标周期。
2. **12 条负序早期大课存在两个隐藏数据陷阱**：
   - **时间倒置**：`Stage -1` 是最早的大课（`2025-11-08`），`Stage -12` 是最晚的大课（`2026-03-07`）。`db.list_stages()` 按 `ORDER BY stage_order DESC` 排序，导致 2025 年 11 月反而排在 2026 年 3 月上面，与正序阶段的时间轴方向相反。
   - **区间重叠陷阱**：历史迁移（`database.py:263-276`）把这 12 条记录的 `stage_end` 全部填成了 `2026-03-14`（首节一对一小课日期），形成长达 4 个月的重叠窗口。如果直接用 SQL `BETWEEN stage_start AND stage_end` 聚合练习时长，会造成严重重复统计。
3. **原生 `<select>` 与工具栏在手机端极不友好**：
   - macOS 上 50 项黑色原生菜单撑满整屏；iPhone 上滚动 50 项原生滚轮/弹层非常费力，也没有一键 `上一阶段 / 下一阶段` 切换。
   - 手机端（390–440px）顶部 `.toolbar`（8 个控件折行 3–4 排）+ `.day-filter`（默认展开且需「勾选→点确认展示」两步）共占用 **~280–320px** 高度，首屏还没看到练习数据就被控件吃掉近三分之一。

---

### 问题二：「导出图片」报错 `图片生成失败: 未找到图片。hermes 输出:`

经逐行排查 [`app.py:1566-1715`](file:///Users/mt16/alma/worktrees/dizical/report-stage-print-opt/src/kid_app/app.py#L1566-L1715)，该链路存在 **4 个结构性故障**，不是修一行正则能解决的：

1. **直接致错根因：CloudRun 镜像无 `hermes` 且后端吞掉 `stderr` 与非零退出码**
   - `Dockerfile` 基于 `python:3.12-slim`，未安装 `hermes` CLI 及 FAL 凭据；本地 `scripts/start-prod.sh` 亦未校验 `PATH` 中的 `hermes`。
   - `app.py:1617-1632` 用 `subprocess.Popen('hermes chat ...', shell=True, stdout=PIPE, stderr=PIPE)` 执行后，**完全不读 `proc.stderr`**（`/bin/sh: 1: hermes: not found` 被丢弃），也**不校验 `proc.returncode != 0`**（exit 127 仅作为状态日志划过）。
   - 空字符串 `stdout` 传入 `extract_image_source("")` 返回 `None`，触发 `app.py:1642`：`未找到图片。hermes 输出:\n`，经前端拼接 `图片生成失败: ` 后，**逐字复现用户截图中的报错**。
2. **根本性架构错配：用文生图模型画高密度中文数据表格**
   - `report_templates.py:252-370` 让 LLM + FAL GPT Image 2 把精确的练习记录（中文曲目、分秒时长、`♩=92` 速度、遍数、`方案一（5｜3｜1｜1）`）当成信息图来「画」。
   - 必然带来：中文小字乱码/数字幻觉（给老师看的核心事实绝不能编造）、内容被强行截断到 30 字、30–60 秒等待、按张计费、CDN SSL EOF 下载失败、且风格与页面本身完全割裂。
3. **CloudRun 多实例/临时盘导致图片链接必然 404**
   - `app.py:1644-1695` 把 PNG 写到容器本地 `/app/data/reports/`，再把容器本地路径存入云端 MySQL `report_artifacts`。在 `cloudrun.yaml`（`max_instances: 3` + 容器重启清空磁盘）下，跨实例请求或发版后 `/api/practices/stage-image/file/{id}` 必然 404。
4. **连带代码缺陷**
   - `stage_order: Optional[int]` 与注释中的浮点大课（`0.01–0.12`）冲突，传浮点直接 HTTP 422；
   - 文件名时间戳仅到分钟（`%Y%m%d-%H%M`），同分钟导出覆盖旧图；
   - 每次请求在热路径执行 `CREATE TABLE IF NOT EXISTS report_artifacts`；
   - 月报接口 `src/kid_app/routes/config.py:2154` 存在完全相同的 `hermes` 断链与 MySQL 占位符问题（建议另开后续任务清理）。

**结论：不要修 `hermes` AI 生图链路，应彻底替换为确定性程序渲染（HTML/模板 → 像素级精准 PNG），并与 PDF 导出共用同一套渲染引擎。**

---

### 问题三：iPhone 导出 PDF 无底纹、版式变形且多出空白第 2 页

> 详细技术验证、iOS WebKit 机制与路线对比见专项文档：[`02-iphone-pdf-shading-technical-routes.md`](file:///Users/mt16/alma/worktrees/dizical/report-stage-print-opt/docs/report-stage-print-opt/02-iphone-pdf-shading-technical-routes.md)。

核心根因有三条，全部已在两份真实 PDF 的元数据中坐实：

1. **缺 `print-color-adjust: exact` + iOS 无「打印背景图形」开关**：iPhone 上 Safari 和 Chrome 底层均走 WebKit + iOS 原生 `UIPrintInteractionController`（Quartz PDFContext），默认按省墨模式（`economy`）剥离全部 CSS `background-color` / `background-image`，且打印面板不提供桌面端那样的「背景图形」勾选框。`stage-print.html` 全文没有写 `-webkit-print-color-adjust: exact; print-color-adjust: exact;`，导致深棕表头 `#3d2e1e` 变白（白字几乎消失）、暖白底纹与斑马纹全白。
2. **iOS 忽略 `@page { size: A3 landscape }`**：WebKit/iOS 打印系统长期不支持 CSS `@page` 纸张尺寸与横竖方向（MDN BCD `#28626`），强制输出美国信纸竖排（`MediaBox [0 0 612 792]` = `215.9×279.4mm`）且带白色页边距。31 列横表被硬塞进竖排页面，缩放到 ~48% 难以阅读。
3. **空白第 2 页的元凶**：`stage-print.html:1482-1492` 的 `applyPrintPaperFix()` 在 `beforeprint` 中给 `.paper` 强设 `minHeight = '297mm'`，超出美国信纸高度 `279.4mm` 达 `17.6mm`，稳定溢出 1 张纯白第 2 页。

---

## 3. 候选方案对比（成本 / 风险 / 适配度）

### 3.1 阶段选择器方案对比（问题一）

| 方案 | 体验与信息效率 | 开发成本 | 风险与局限 | 结论 |
|---|---|---|---|---|
| **A. 仅美化原生 `<select>` + `<optgroup>` 分月** | 仍受 OS 原生菜单制约（macOS 巨型黑框 / iPhone 滚轮），无法展示练习天数/时长/曲目/进度条，无法搜索 | 极低（0.5 天） | 信息同质化问题未根本解决 | 不推荐 |
| **B. 轻量级双态自定义选择器（Stepper + 桌面 Popover / 手机 Bottom Sheet）+ `/stages` 指标聚合** | 1 键切换上下阶段；按月分组 + 折叠「早期大课档案」；每行清晰显示「阶段号 + 紧凑日期 + 主练曲目 + 天数/时长 + 迷你进度条」；支持月份快捷筛选与关键字搜索 | 中（1.5–2 天，纯原生 HTML/CSS/JS，零新前端依赖） | 需注意键盘无障碍与 iOS 底部安全区滚锁（可控） | **推荐** |
| **C. 引入重型前端组件库（React / AntD / Combobox）** | 交互齐全 | 高（破坏现有 Jinja2+Vanilla JS 轻架构） | 维护割裂、包体大 | 否决 |

---

### 3.2 导出图片 & 导出 PDF 统一技术路线对比（问题二 + 问题三）

结合线上部署约束（Tencent CloudRun **1 vCPU / 2 GB RAM**、`python:3.12-slim`、需支持中文衬线/无衬线 + 音乐记号 `♩`/`♪`）：

| 方案 | iPhone PDF 底纹 & 横/竖版式 | 导出图片（PNG）质量 | Docker 增量 | 峰值内存（1c2g 风险） | 单次耗时 | 维护成本 | 综合判断 |
|---|---|---|---|---|---|---|---|
| **S0. 纯前端 CSS 修复**（`print-color-adjust` + 去 `minHeight`） | 恢复表格底色、消空白页；但 **仍锁死竖排美信纸** + 白边距 | 不解决（需另做图片） | **0 MB** | 0 MB | 即时 | 极低 | **作为 Phase 0 立即止血补丁**，但不能作为最终解 |
| **S1. 服务端 Typst (`pip install typst`) 统一渲染 PDF + PNG** | **完美**：真 A3 横排 / A4 竖排、满版暖纸底纹、精确矢量中文与 `♩` 记号、多页表头重复 | **完美**：同一模板直出 `200 PPI` 高清 PNG，PDF 与 PNG **100% 像素级一致** | **+35–65 MB**（仅 Rust wheel + 精简中文字体，零 apt C 库） | **~30–80 MB**（极安全，无 OOM 风险） | **50–150 ms** | 中（新增 1 份 ~200 行 `.typ` 模板，直接吃 `_build_stage_detail_payload` JSON） | **首选推荐（最契合 1c2g CloudRun）** |
| **S2. 服务端 WeasyPrint + `pypdfium2` 统一渲染 PDF + PNG** | **优秀**：真 A3/A4、满版底色、标准 CSS `@page` | **优秀**：`pypdfium2`（Apache-2.0）将 PDF 字节光栅化为 PNG（多页用现有 Pillow 拼接） | **+200–350 MB**（`libpango`/`libcairo`/`fontconfig` + 精简中文字体） | **~100–250 MB**（安全，建议加 `Semaphore(1)`） | **0.5–1.5 s** | 中低（独立 Jinja2 打印模板，复用现有 CSS token；需避开 Grid/JS） | **强备选（若团队偏好纯 HTML/CSS 模板）** |
| **S3. 服务端 Playwright + Headless Chromium** | **完美**：直接复刻 `stage-print.html` | **完美**：`page.screenshot()` | **+500 MB–1.8 GB** | **600 MB–1.2 GB**（2 并发即可能 OOM 137 杀容器） | **1.5–4 s** | 高（冷启动慢、僵尸进程、`--disable-dev-shm-usage` 运维负担） | **不推荐**（1c2g 共享容器内存高危） |
| **S4. 纯前端截图（`html2canvas`/`modern-screenshot`）+ `jsPDF`** | 差：PDF 内嵌位图，老师在手机上放大发糊；A3 高清触发 **iOS 16.7M px Canvas 上限崩溃/白图** | 中下：`<foreignObject>` 在 iOS Safari 存在字体丢失与首帧空白竞态 | **0 MB** | 0 MB 服务端 / **高客户端崩溃风险** | 1–4 s | 中 | **不推荐**（iOS 稳定性与清晰度不达标） |
| **S5. 修复 `hermes` + FAL GPT Image 2** | 不解决 PDF | **不可接受**：中文/数字幻觉、截断明细、30–60s、按次付费、容器缺 CLI | 高 | 低 | 30–60 s | 高 | **彻底废弃** |

---

## 4. 推荐整体架构方案

### 4.1 目标蓝图：从「桌面打印纸」升级为「老师一眼看懂的多端练习简报」

围绕用户的核心目标——**「每次去给老师看的内容可视性强，手机端阅读友好，一目了然」**，将 `/report/stage-print` 升级为三层联动设计：

```mermaid
flowchart LR
    DB[(Cloud MySQL / SQLite)] --> SAPI["GET /api/practices/stages<br/>+ 轻量聚合指标 (2次查询 <5ms)"]
    DB --> DAPI["GET /api/practices/stage-detail<br/>(修复 stage_order: float)"]
    DB --> EAPI["GET /api/practices/stage-export<br/>?format=pdf|png&view=subject|group|table"]

    SAPI --> PICKER["新版 Stage 选择器<br/>Stepper + 桌面 Popover / 手机 Bottom Sheet<br/>按月分组 + 折叠早期大课"]
    DAPI --> VIEW["三视图报告页<br/>按科目(手机/老师首选) · 按天 · 表格矩阵"]
    EAPI --> TYPST["统一渲染引擎 Typst<br/>(备选 WeasyPrint+pypdfium2)<br/>单源直出矢量 PDF + 200PPI PNG"]
    TYPST --> IOS["iPhone / Mac 交付<br/>PDF: 原生预览一键转发微信<br/>PNG: 预览弹窗 + Web Share API 存相册/发老师"]
```

### 4.2 关键设计要点

#### A. 后端 `/api/practices/stages` 轻量聚合（零笛卡尔积，SQLite/MySQL 5.7 通用）
- 保持 `db.list_stages()`（~50 行）+ 追加 **1 条** 轻量聚合 SQL：
  ```sql
  SELECT practice_date, item_id, MAX(item_name) AS item_name,
         COUNT(*) AS session_count,
         SUM(duration_minutes) AS total_minutes,
         SUM(CASE WHEN COALESCE(duration_seconds, 0) > 0
                  THEN duration_seconds ELSE duration_minutes * 60 END) AS total_seconds
  FROM practice_sessions
  GROUP BY practice_date, item_id
  ```
- 在 Python 内存中按各 stage 起止日期合并（全库聚合结果仅数百至千余行，耗时 `< 5ms`）：
  - 新增返回字段：`practice_days`、`total_seconds`、`total_minutes`、`session_count`、`practiced_item_count`、`top_items`（按时长前 3 个科目名）、`is_legacy`（`stage_order < 0`）、`is_current`（包含今日或最新正序阶段）。
  - **负序早期大课防重算规则**：对 `stage_order < 0` 按 `lesson_date` 升序推算非重叠区间（到下一节早期大课前一日，末节截止 `2026-03-14`），或前端直接将其归入折叠的「早期大课档案」并以 `课 YYYY/MM/DD` 展示、隐藏误导性的 `~ 2026-03-14`，同时按时间倒序（`#12 2026/03/07` → `#1 2025/11/08`）排列。

#### B. 新版 Stage 选择器与顶部交互减负（附可交互 HTML 原型）
- **原型文件**：[`docs/report-stage-print-opt/mock/stage-selector-mock.html`](file:///Users/mt16/alma/worktrees/dizical/report-stage-print-opt/docs/report-stage-print-opt/mock/stage-selector-mock.html)
- **顶部高度从 ~300px 压降至 ~88px（手机端）**：
  - **主条（Sticky 48px）**：左侧 `←` 返回；中间 **Stage 步进胶囊** `[ ‹ ] [ Stage 38 · 12/27–01/02 ▾ ] [ › ]`（不打开面板也能一键翻上一周/下一周）；右侧主操作 `导出 ▾`（桌面端展开为「导出图片」「导出 PDF」两个清晰按钮）。
  - **副条（40px，不吸顶）**：左侧三段式视图切换 `按科目 | 按天 | 表格`；右侧 `筛选天数 (6/6) ▾` 折叠胶囊，点开后勾选即生效（移除冗余的「确认展示」二次点击）。
- **选择器面板（桌面 Popover 410px / 手机 Bottom Sheet 80dvh）**：
  1. 顶置快捷跳转：`最新 · Stage 38`、`上一阶段 · Stage 37`（覆盖 90% 高频场景）。
  2. 轻量搜索框（支持搜阶段号 `35`、月份 `12月`、曲目名 `小看戏`）+ 横向月份快筛条（`全部 / 12月 / 11月 / ...`）。
  3. 按月分组列表，每行展示：**粗体 Stage 编号** + 紧凑日期 `12/27–01/02` + 主练曲目摘要 + 右侧 `tabular-nums` 天数/时长 + **相对峰值的迷你横条**；无练习周置灰标 `暂无练习`，一眼分辨。
  4. 底部默认折叠的 **「早期大课档案（2025/11–2026/03 · 12 期）」**，彻底消除负序历史记录对日常选择的干扰。

#### C. 面向老师审阅的内容可视化升级（手机端 + 导出双赢）
1. **恢复顶部周期副标题 + 3 指标概览 + 科目时长占比横条**：
   - 在标题 `竹笛练习明细 · Stage 38` 下方补回 `12月27日 – 1月2日`（截图/PDF 不再丢失日期上下文）。
   - 用一条彩色堆叠占比条 + 图例替代原 `7pt` 微型灰色小标签，老师 2 秒看懂本周重心（如：吸气长音 39%、单吐 25%、小看戏 21%）。
   - 利用 `/api/practices/stage-detail` 已返回的 `assignment_items`，增加默认折叠的「本周老师要求（N 科）」对照栏，方便现场核对节拍器目标。
2. **新增「按科目」视图（手机浏览 & 竖版 PDF 强烈推荐）**：
   - 以 **曲目/科目为一级分组 → 按时间列出各日练习**，自动提炼速度进步区间（如 `小看戏 · 共 26分40秒 · ♩=65 → ♩=80`）。
   - 相比 31 列矩阵表，它保留了老师最关心的「同一首曲子这周练得怎么样、提速没有」的跨日对比能力，同时在 iPhone 竖屏上 **零横向滚动、字号清晰（≥14px）**，导出 A4 竖版 PDF 同样一目了然。
3. **手机端「按天」视图改卡片流**（`<768px` 替换 6 列窄表格，避免 `内容` 列被挤成竖条；隐藏无助于老师判断的打卡时刻 `19:32`）；「表格」矩阵视图继续保留给桌面/iPad 横屏与服务端 A3 横排导出。

#### D. 统一无状态导出接口（同时终结问题二和问题三）
- 新接口：`GET /api/practices/stage-export?stage_order=<float>&days=<csv>&view=<subject|group|table>&format=<pdf|png>`
  - **无状态字节流响应**：不落盘容器 `/app/data/reports/`、不写临时路径到 MySQL，彻底消除 CloudRun 多实例 404 与发版丢图（如后续确实需要历史留档，再复用已装好的 `cos-python-sdk-v5` 传腾讯云 COS）。
  - **统一文件名规范**：`Dizical-Practice-Detail-{YYMMDD}-{YYMMDD}-{View}.{pdf|png}`（保留原无中文无空格规范，兼容 iOS/微信）。
  - **iPhone PNG 分享交互防踩坑**：由于 iOS Safari `navigator.share({ files })` 要求用户手势瞬时激活（async fetch 耗时过长会触发 `NotAllowedError`），点击「导出图片」后先在约 0.2s 内拉取 PNG 弹出预览框（内含高清 `<img>`，原生支持长按存储图像），框内再提供独立的 **「分享给老师 / 存相册」** 按钮触发全新点击手势调用 `navigator.share({ files })`，桌面端提供「下载 PNG」。
  - **iPhone PDF 交互**：直接以 `Content-Disposition: inline` 打开服务端生成的矢量 PDF，调用 iOS 原生 PDF 预览器一键转发微信或存「文件」；同时桌面端保留 `window.print()` 作为兜底「浏览器打印」。

---

## 5. 分阶段实施拆分（建议 4 个可独立验收的 Sprint / PR）

| 阶段 | 范围与改动文件 | 核心交付 | 预估工时 | 依赖 / 风险 |
|---|---|---|---|---|
| **Phase 0：止血补丁** | `stage-print.html`（CSS `@media print` + `applyPrintPaperFix`）；`app.py`（`stage_order: Optional[float]`） | 1. 补全 `* { -webkit-print-color-adjust: exact; print-color-adjust: exact; }`；<br>2. 删去 `beforeprint` 的 `minHeight = '297mm'` 消除 iPhone 空白第 2 页；<br>3. 修复 `stage_order` 浮点 422 | 0.5 天 | 零外部依赖，可立即合入上线并在真机验证 |
| **Phase 1：阶段选择器与手机端头部重构** | `src/database.py` / `database_mysql.py`、`src/kid_app/app.py`（`/api/practices/stages` 聚合）、`stage-print.html` + 新建 `static/js/stage-picker.js` | 1. `/stages` 返回聚合指标并修正负序阶段倒置/重算；<br>2. 落地 Stepper + Popover/Bottom Sheet 选择器（按月分组、搜索、折叠早期大课）；<br>3. 收拢手机端 2 行轻量顶栏与即选即生效的天数筛选 | 2 天 | 需补单测覆盖 SQLite 与 MySQL 聚合及负序阶段区间边界 |
| **Phase 2：统一服务端导出（PDF + PNG）** | `Dockerfile`、`requirements.txt`、新建 `src/kid_app/export_stage.py` + `templates/stage_report.typ`（若选 Typst）、`app.py`、字体文件 `assets/fonts/`、`stage-print.html` | 1. 引入 Typst（或备选 WeasyPrint+`pypdfium2`）+ 精简中文字体与音乐符号回退；<br>2. 上线 `GET /api/practices/stage-export?format=pdf\|png`；<br>3. 替换「导出图片」前端为预览弹窗 + Web Share API，替换手机端「导出 PDF」直连矢量 PDF；<br>4. 下线 `stage-image` 对 `hermes` 的依赖 | 2.5–3 天 | 重点验证 Docker 镜像体积、CloudRun 1c2g 内存峰值、字体中 `♩`/`♪`/`—` 字形完整性、微信内浏览器下载行为 |
| **Phase 3：老师审阅视图升级** | `stage-print.html`（及对应导出模板） | 1. 新增「按科目」视图（自动提炼速度跨度 `♩=65→80`）；<br>2. 补回页眉周期日期、科目占比条、折叠「本周老师要求」；<br>3. 手机端「按天」视图改卡片流 | 1.5–2 天 | 需确认老师最偏好的默认导出视图（手机默认「按科目」或「表格 A3 横排」） |

---

## 6. 待真机确认与未决事项（Unresolved / Verify on Device）

1. **Typst vs WeasyPrint 最终拍板**：
   - 若追求极致轻量化与速度（+45MB 镜像、50–150ms、原生双出 PDF+PNG、零 C 库），选 **Typst**；
   - 若团队更倾向只维护 HTML/CSS 而不引入 `.typ` 语法，选 **WeasyPrint + `pypdfium2`**（+250MB 镜像、0.8–1.5s）。
2. **中文字体与音乐记号（`♩` / `♪`）字形核验**：
   - 开源 `Noto Serif SC`（思源宋体）Regular+Bold OTF 约 16–25 MB，但需在实施 Phase 2 时实测其是否覆盖 `U+2669 (♩)`、`U+266A (♪)` 与简谱高音点（如 `2̇` 组合字符 `2 + U+0307`，真实 PDF 中已出现 `2̇ 练习`、`3̇练习`！）。若缺失，需在字体回退链补一个极小符号字体（如 `NotoMusic-Regular.ttf` / `DejaVuSans` 子集，< 100 KB）。
3. **微信内置浏览器打开 PDF/PNG 行为**：
   - iPhone Safari / Chrome 对 `Content-Disposition: inline` PDF 与 `navigator.share({ files })` 均原生支持；若家长偶尔在微信内置 WebView 直接打开，需真机实测长按保存 PNG 体验及 PDF 跳转提示。
4. **月报历史债**：`src/kid_app/routes/config.py:2154`（`/config/api/practice-report/generate`）同样绑死 `hermes` 且含 SQLite `?` 占位符问题，本次规划保持作用域聚焦 `/report/stage-print`，建议作为独立 Follow-up 评估是否迁移。
