---
type: plan
stage: "review"
target: agy-neon-high
date: 2026-12-30
status: 待审
---

# /report/stage-print 优化 —— 架构设计方案 v2（待 agy Neon High 审批）

> 本文档由 Alma 整理，作为 **agy Neon High 独立 review 的对象**。
> 背景材料（同目录）：
> - `01-deep-research-and-architecture-plan.md` —— agy 自己的 deep research 报告
> - `02-iphone-pdf-shading-technical-routes.md` —— agy 的 iOS PDF 专项
> - `mock/stage-selector-mock.html` —— 阶段选择器交互原型
> - `sample/` —— Alma 实跑的 Typst 渲染样例（Stage 18，5 页 PNG + PDF）
>
> **请 agy 重点审：① 下列 §3 新发现的事实是否成立 ② §5 表格横滑三方案的选择是否合理
> ③ §7 范围收窄后有无遗漏 ④ 最终方案规整（以你的结论为准）。**

---

## 0. 需求变更（相对 agy 原报告）

| 项 | agy 原方案 | 变更后 | 来源 |
|---|---|---|---|
| 导出格式 | PDF + PNG 双出 | **只出 PDF** | 用户 2026-12-30 15:06 明确「png 图片格式不做了，先专心把 pdf 的做好」 |
| 表格横向滚动 | 未作为独立议题 | **手机端表格不要横向滚动条** | 用户 2026-12-30 15:06 |
| 渲染引擎 | Typst（备选 WeasyPrint） | 不变，仍推荐 Typst | 见 §6 |
| 阶段选择器 | Stepper + Popover/Bottom Sheet | 不变 | 用户未否定原型 |

---

## 1. 三个问题（+1 个新发现）的根因

### 1.1 阶段下拉框过长、同质化、UI 简陋 —— **已确认**

- `GET /api/practices/stages`（`app.py:1450-1464`）只返回 `id / stage_order / lesson_date / stage_start / stage_end / item_count`，**丢失 `notes` 与全部练习统计**，前端只能拼出 50 行近似相同的文本。
- 负序早期大课存在**时间倒置**（`Stage -1` 是 2025-11-08 最早，`Stage -12` 是 2026-03-07 最晚，但 `list_stages()` 按 `stage_order DESC` 排）与**区间重叠**（12 条记录的 `stage_end` 全填 `2026-03-14`，形成 4 个月重叠窗口）。
- 原生 `<select>` 在 macOS 撑满整屏、iPhone 滚 50 项极费力，且无「上一阶段/下一阶段」快捷键。

### 1.2 「导出图片」报错 —— **已确认，结论：整链退役**

四层故障（agy 已定位，Alma 复核无误）：

1. CloudRun 镜像（`python:3.12-slim`）无 `hermes`；`app.py:1617-1632` 用 `subprocess.Popen(shell=True)` 后**不读 stderr、不查 returncode** → `stdout` 为空 → `extract_image_source("")` 返回 None → `app.py:1642` 抛「未找到图片。hermes 输出:」→ 与用户截图逐字吻合。
2. 架构错配：让文生图模型画精确中文数据表格 → 必然乱码/数字幻觉/截断。给老师看的内容不能编。
3. CloudRun 多实例 + 临时容器盘：图片写本地 `/app/data/reports/`、路径存云端 MySQL → 跨实例或发版后 `/stage-image/file/{id}` 必然 404。
4. 连带：`stage_order: Optional[int]` 与浮点大课冲突（传浮点 HTTP 422）；文件名时间戳只到分钟（同分钟覆盖）；每次请求热路径 `CREATE TABLE IF NOT EXISTS`；月报 `routes/config.py:2154` 同样的 hermes 断链。

> **变更影响**：PNG 不做了 → `stage-image` 接口的**唯一**消费者消失 → 整个接口退役，`hermes` 依赖从该链路彻底消失。

### 1.3 iPhone 导出 PDF 无底纹 + 版式变形 + 空白第 2 页 —— **已确认**

1. **缺 `print-color-adjust: exact`**：模板全文 grep 不到 `print-color-adjust` / `-webkit-print-color-adjust`。iPhone Safari 与 Chrome 底层均为 WebKit + iOS `UIPrintInteractionController`（Quartz PDFContext），默认省墨模式剥离全部 CSS 背景，且 iOS 打印面板**不提供**桌面端的「背景图形」勾选框 → 深棕表头 `#3d2e1e` 变白（白字几乎消失）、暖白底纹与斑马纹全白。
2. **iOS 忽略 `@page { size: A3 landscape }`**（WebKit/iOS 长期不支持 CSS `@page` 尺寸，MDN BCD #28626）→ 强制美信纸竖排（实测 `MediaBox [0 0 612 792]`）带白边距，31 列横表缩到 ~48% 不可读。
3. **空白第 2 页**：`stage-print.html:1482-1492` 的 `applyPrintPaperFix()` 在 `beforeprint` 里强设 `.paper { minHeight: 297mm }`，超出美信纸高 279.4mm 达 17.6mm → 稳定溢出 1 张纯白页。

### 1.4 ★ 新发现：`list_stages()` 不返回 `items` → 「本周老师要求」永远为空

**这是 agy 两份报告都没提到的真 bug。**

```
src/database.py  list_stages()      → SELECT 只含 id/stage_order/lesson_date/
                                       stage_start/stage_end/item_count/notes
                     返回 dict 的 key 里【没有 items】
src/database.py  get_stage_by_order() → SELECT * ，返回 dict 【含 items】(JSON 解析)
src/kid_app/app.py:1420-1427        → assign_items 只从 stage.get("items") 取
```

后果：

- 任何走 `db.list_stages()` 拿到的 stage，`assignment_items` 恒为 `[]`。
- Alma 实跑验证：全库 41 个 stage 经 `list_stages()` 路径，`assignment_items` **全部为 0**（9 个有 notes，其余为空）。
- 改走 `db.get_stage_by_order(18)` → `items` 立刻有 **7 条**完整老师要求（含节拍器目标与要求原文）。

**影响范围**：agy 方案 §4.2-C 提到「利用 `stage-detail` 已返回的 `assignment_items`，增加默认折叠的『本周老师要求』对照栏」——但**当前代码路径下这个字段恒空**，该栏会永远空白。必须先修数据链路，否则 Phase 3 交付的是一个空壳。

**修复方向（待 agy 评估）**：
- 方案甲：`list_stages()` 的 SELECT 补 `items` 列（改 `database.py` + `database_mysql.py` 两处）
- 方案乙：`/api/practices/stages` 走轻量聚合查询时用 LEFT JOIN 带出 `items`（agy 原方案的聚合 SQL 里补一列）
- 方案丙：不改数据层，在前端 Stage 选择器点击后按需调 `/stage-detail` 懒加载（多一次请求，但列表接口保持轻）

---

## 2. 实跑验证记录（Alma，非纸面推演）

### 2.1 Typst 渲染管线真跑通了

环境：`/tmp/report-typst-venv`（`pip install typst` → 0.15.2，Python 3.14 arm64 wheel）
样例数据：本机 `~/dev/dizical/data/dizi.db` 的 **Stage 18**（2026-08-09 ~ 2026-08-15，7 练习日 / 10 科目 / 88 次 / 376 分钟 / 7 条老师要求）

| 步骤 | 耗时 | 结果 |
|---|---|---|
| `typst.compile(... format='pdf')` | **~300ms** | 5 页 PDF，168.7KB |
| `pypdfium2` 光栅化 200 PPI | ~1.5s | 5 张 PNG（**仅本地验证用，不进生产**） |

产物见 `sample/`：`Dizical-Practice-Detail-Stage18.pdf` + `-p1..p5.png` + `stage-report-sample.typ` + `report-data.json`。

**结论**：Typst 单源直出矢量 PDF 完全可行，无 AI、无 hermes、无 30–60s 等待。

### 2.2 音符字形核验 —— **agy 报告 §6.2 的未决项已解决**

用 macOS 自带 `Songti SC` 渲染，全部正常，**无需引入 Noto Serif SC 或符号回退字体**：

| 字形 | 渲染结果 |
|---|---|
| `♩` U+2669 | 正常 |
| `♪` U+266A | 正常 |
| `♩=110` / `♪=90` / `♩=60` | 正常 |
| 简谱高音点 `2̇` `3̇`（U+0307 组合） | 正常 |

> 注意：**生产环境不能依赖 macOS 系统字体**。CloudRun 容器是 `python:3.12-slim`，没有 Songti SC。需在镜像内置一份精简中文字体，或确认 `Songti SC` 有开源等价（Noto Serif SC）。**字体文件体积与授权是 Phase 2 的必查项** —— agy 原报告估 Noto Serif SC Regular+Bold 约 16–25MB，与「+45–65MB 镜像」的估算需要合并核算。

### 2.3 Typst 三个语法坑（实施时必踩，记此省时）

1. **顶层是 markup 模式**：裸 `for` 会被当正文文本解析，`{` 才开代码块 → 必须写 `#for`。写 `for (i, a) in ...` 会报 `unknown variable: a`。
2. **`enumerate()` 返回 `(索引, 值)`**，不是 `(值, 索引)`。
3. **`#if` 块内部是 code mode**，块内不能再带 `#` 前缀（`#h(3pt)` 要写 `h(3pt)`）。
4. Typst **不能直接输出多页 PNG**（`output path does not support multiple pages`）→ 必须 Typst→PDF→`pypdfium2`。PNG 砍掉后此约束消失。
5. `json()` 相对 **`root`** 解析，不是 CWD。

### 2.4 表格矩阵的宽度硬约束 —— **决定「横滑」问题答案**

矩阵结构：**1 科目列 + 7 天 × 5 子列 = 36 列**（子列：总时长 / 速度 / 遍数 / 单次 / 明细）

```
每日子列最小宽 = 总时长8 + 速度12 + 遍数6 + 单次8 + 明细14 = 48mm   (--col-*-min)
7 天 + 科目列   = 20 + 7×48 = 356mm
```

| 场景 | 可用宽 | 结论 |
|---|---|---|
| iPhone 17 Pro Max | ~155mm | 矩阵是屏幕的 **2.3 倍** → 横滑不可避免 |
| A4 竖版 | 184mm | 溢出 172mm |
| A3 横版 | 394mm | 够，不横滑 |

> **结论（数学层面）**：「保留现有 36 列矩阵」+「手机端零横滑」**互斥**。除非改结构。

---

## 3. 表格横向滚动：三条路（请 agy 裁定）

### 方案 A —— 手机端/竖版 PDF 走「按科目卡片流」，矩阵降级为 A3 横版打印专用

- 手机端与竖版 A4 走卡片流（= `sample/` 已渲染的形态）：**零横滑**，字号 ≥14px
- 矩阵保留，但只服务桌面 / iPad 横屏 / A3 横版导出
- **额外收益**：iPhone 导出 PDF 天然是服务端直出的竖版 A4 矢量 PDF，**完全不需要模拟浏览器打印** → iOS `@page` 尺寸不被支持、背景被剥离这两个问题**从根上消失**，不需要 `print-color-adjust` 补丁、不需要 `applyPrintPaperFix` 的 `minHeight` hack
- 代价：手机端与桌面端两套视图各维护一份

### 方案 B —— 矩阵砍子列，两列收缩版

每格 5 子列压成 1 列，换行承载：

```
吸气长音  87分
08/09  13分  ♩=60  八度练习
08/10  14分  ♩=60  正常长音练习
```

宽度需求：20 + 7×22 ≈ **174mm**（A4 竖版 184mm 可容纳；iPhone 155mm 仍需科目列收到 14mm）
- 优点：一份模板同时服务手机与 PDF，不分叉
- 代价：**丢掉「同一行横向对比各天速度」** —— 而这恰是老师最想看的（本周提速没有）

### 方案 C —— 保留矩阵，加「本周/上周/更早」列组折叠

- 改动最轻，代价最小
- 但横滑条仍在，与用户诉求冲突

**Alma 倾向 A**，理由：一次性解决「横滑 + iPhone PDF 底纹 + 一目了然」三件事；且方案 B 砍掉的横向对比能力正是这个 report 的核心价值。

---

## 4. 范围收窄后的架构（PNG 砍掉）

```
GET /api/practices/stages?include=agg
   └─ 返回 stage_order / lesson_date / 起止日 / practice_days / total_seconds /
      session_count / practiced_item_count / top_items[3] / is_legacy / is_current
      ← 负序阶段按 lesson_date 升序推算非重叠区间，防重复统计

GET /api/practices/stage-detail?stage_order=<float>&days=<csv>
   └─ 修 stage_order: Optional[int] → float；补齐 assignment_items（§1.4 修复）

GET /api/practices/stage-export?stage_order=&days=&view=subject|group|table&format=pdf
   └─ 服务端 Typst 渲染，直出矢量 PDF 字节流
      · 不落盘容器 /app/data/reports/、不写 MySQL → 根治 CloudRun 多实例 404
      · Content-Disposition: inline → iOS 原生 PDF 预览器 → 一键转发微信
      · 文件名 Dizical-Practice-Detail-{YYMMDD}-{YYMMDD}-{View}.pdf
```

**生产依赖变化**：

| 项 | 原方案 | 收窄后 |
|---|---|---|
| pip 包 | typst + pypdfium2 + Pillow | **仅 typst** |
| 镜像增量 | +45–65MB | typst wheel（~30MB）+ 精简中文字体（待定，§2.2） |
| 前端按钮 | 「导出图片」换预览弹窗 + Web Share API | **「导出图片」按钮直接删除**，只留「导出 PDF」 |
| iOS 分享路径 | 需处理 Web Share 的异步手势激活陷阱 | **不需要**（服务端直出 PDF → iOS 原生预览器） |
| 退役 | `stage-image` 接口降级改造 | **整个 `/api/practices/stage-image` 退役**（PNG 砍掉后无消费者） |

---

## 5. 分阶段实施拆分（收窄后）

| 阶段 | 范围 | 工时 | 依赖 |
|---|---|---|---|
| **Phase 0 止血** | 补 `print-color-adjust: exact`；删 `beforeprint` 的 `minHeight='297mm'`（消空白第 2 页）；`stage_order` 改 `float` | 0.5 天 | 零新依赖 |
| **Phase 1 选择器 + 数据链路** | `/stages` 轻量聚合（含负序防重算）；**修 §1.4 的 `items` 缺失**；Stepper + 桌面 Popover / 手机 Bottom Sheet；按月分组 + 折叠早期大课 | 2–2.5 天 | 需补单测（SQLite + MySQL 双路径 + 负序区间边界） |
| **Phase 2 服务端 PDF** | 引入 Typst + 精简中文字体；`GET /stage-export`；前端接「导出 PDF」；**退役 `stage-image`**；按方案 A 出「按科目」竖版模板 | 2.5–3 天 | 重点验：镜像体积、1c2g 内存峰值、字体字形、微信内置浏览器下载行为 |
| **Phase 3 视图升级** | 页眉补回周期日期；科目占比横条；折叠「本周老师要求」；手机端卡片流；A3 横版表格导出模板 | 1.5–2 天 | 依赖 Phase 1 的 `assignment_items` 修复 |

---

## 6. 渲染引擎选型（请 agy 确认）

| | Typst | WeasyPrint + pypdfium2 |
|---|---|---|
| 镜像增量 | typst wheel ~30MB + 字体 | +200–350MB（libpango/libcairo/fontconfig + 字体） |
| 内存峰值 | ~30–80MB | ~100–250MB |
| 单次耗时 | 50–150ms | 0.5–1.5s |
| 模板语言 | 新增一套 `.typ`（约 200 行） | 纯 HTML/CSS 复用现有 token |
| PDF→PNG | 需 pypdfium2（本地验证已装） | 原生支持 |

**Alma 倾向 Typst**：1c2g CloudRun 上更稳，且「原生产出一份模板」比「维护 HTML+Typst 两套」更简单。

---

## 7. 待 agy 明确回答的问题

1. **§1.4 的 `list_stages()` 缺 `items`**：是否确认为 bug？修复走方案甲/乙/丙哪个？是否属于 Phase 1 必做项？
2. **§3 表格横滑**：A / B / C 选哪个？Alma 倾向 A（理由：一次性解决三个问题）。若选 A，「表格矩阵降级为 A3 横版打印专用」是否可接受，还是必须保留矩阵在手机端可见？
3. **§2.2 字体**：生产镜像用哪套中文字体（Noto Serif SC 子集？体积？授权？）？`♩`/`♪`/简谱高音点是否需要单独符号字体？
4. **§6 引擎**：Typst 还是 WeasyPrint？
5. **范围收窄**：PNG 砍掉后，是否还有 agy 认为必须保留的 PNG 相关能力（例如老师端需要图片而非 PDF 的场景）？
6. **本次 review 的结论**：PASS / PASS_WITH_NOTES / FAIL，及需 Alpine 补做的项。

---

## 8. 附：Alma 已完成的可验证产物

| 产物 | 路径 |
|---|---|
| 阶段选择器交互原型 | `mock/stage-selector-mock.html`（agy 已验 1440×900 / 390×844） |
| Typst 渲染样例（5 页） | `sample/Dizical-Practice-Detail-Stage18-p1..p5.png` |
| 渲染样例 PDF | `sample/Dizical-Practice-Detail-Stage18.pdf` |
| Typst 模板源码 | `sample/stage-report-sample.typ` |
| 样例输入数据 | `sample/report-data.json` |
