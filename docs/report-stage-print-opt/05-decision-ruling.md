---
type: decision-ruling
sprint: 26123003
worktree: /Users/mt16/alma/worktrees/dizical/report-stage-print-opt
branch: feat/report-stage-print-opt
base_commit: e15abe8
decider: agy-neon-high (代 dad 拍板，直接生效)
date: 2026-12-30
authority_doc: docs/report-stage-print-opt/04-final-plan-after-review.md
status: 已裁定生效
---

# Sprint 26123003 — Phase 1 拍板裁定书（`05-decision-ruling.md`）

> **效力说明**：本裁定书由 agy Neon High 代 dad 最终拍板，**结论直接生效**。Alma 据此同步改写 Vault 中同一份 PLAN（不另起新 PLAN），随后按 Phase 0 → Phase 1 → Phase 2 → Phase 3 推进实施。

---

## 一、6 题逐条裁定

| 题号 | 最终裁定 | 与 Alma 推荐关系 |
|---|---|---|
| **Q1 实施节奏** | **B（修正版）：同分支逐 Phase 独立 commit + 逐 Phase 本地/真机验收，最后统一收口（不拆 4 个远端 PR）** | **部分推翻 Alma 推荐**（保留分阶段推进，推翻「逐 Phase 独立提 PR」） |
| **Q2 字体方案** | **A：完整静态 `NotoSerifSC-Regular/Bold.otf`（~20–24MB）+ `fonts-dejavu-core`（~2.3MB）** | 同意 Alma 推荐 |
| **Q3 PDF 默认板式** | **A：默认「按科目」A4 竖版；「全周矩阵」A3 横版作为同入口轻量可选** | 同意 Alma 倾向，并明确交互与维护口径 |
| **Q4 审计强度（T3）** | **A：两阶段异构审计（Stage 1 + Stage 2）** | 符合 T3 铁律 |
| **Q5 分支与推送** | **A：本地 commit，不 push 远端、不开 PR** | 同意（dad 既定习惯） |
| **Q_audit（必答）** | **`Stage 1 + Stage 2 都调度`** | 直接授权，不暂缓 |

### 逐题详细理由

#### Q1：实施节奏 → 选 **B（修正版：逐 Phase 独立 commit 与验收，不拆 4 个远端 PR）**
- **推翻 Alma 推荐的局部**：Alma 推荐的原始 B 选项写的是「逐 Phase 独立提 PR」，这与 Q5 的 A 选项（dad 既定习惯：本地 commit 不推不 PR）以及单 T3 sprint（`26123003`）存在直接口径冲突——不可能一边「不推不 PR」、一边「逐 Phase 独立提 PR」；且拆 4 个远端 PR 会把 1 次 T3 审计放大成 4 次重复仪式。
- **保留分阶段推进的理由**：
  1. 定稿 `04-final-plan-after-review.md §5.4` 的 4 个 Phase 天然解耦（Phase 0 0.5 天 / Phase 1 2 天 / Phase 2 2.5–3 天 / Phase 3 1.5–2 天）。Phase 0 当天即可在本地 8765 + iPhone 真机验证「空白第 2 页消失 + 底色恢复」，立即止血。
  2. 相比 A（一次性闷头写 +900L / 12f），逐 Phase 独立 commit 能在每个阶段跑完 `pytest` 与定向验收再进下一阶段，回归定位成本低、回滚点清晰。
  3. 相比 C（只做 Phase 0 停下），无法解决用户核心痛点（50 项下拉框、iPhone 竖屏零横滑、iPhone 矢量 PDF 与退役坏掉的导出图片按钮）。
- **执行节奏**：在当前 worktree `feat/report-stage-print-opt` 内，按 **Phase 0 commit → Phase 1 commit → Phase 2 commit → Phase 3 commit** 顺序推进；每个 Phase 必须先过自身单测/冒烟门禁再进入下一 Phase。

#### Q2：字体方案 → 选 **A（完整静态 `NotoSerifSC-Regular/Bold.otf` + `fonts-dejavu-core`）**
- **理由**（引自定稿 `04` §6 精确核算）：
  1. 完整静态 `NotoSerifSC-Regular.otf` + `NotoSerifSC-Bold.otf`（SIL OFL，~20–24 MB，禁用 Google Variable Font）+ `fonts-dejavu-core`（~2.3 MB，完整覆盖实库 `~/dev/dizical/data/dizi.db` 扫出的 18 个非 CJK 音乐/简谱符号 `♩♪♬U+0307/0323/0332/035F/0361ᵛ▼➡⭑`）+ `typst>=0.15.2`（~30–35 MB），**总镜像增量 ~52–61 MB**，稳居验收红线 `≤ 70 MB` 内。
  2. 否决 B（GB2312 子集化）：GB2312 仅 6,763 字，竹笛曲目与乐理笔记极易出现新曲名/冷僻字（如乐器、曲牌、人名地名），一旦命中子集外汉字就会静默渲染为豆腐块 `□`，且增加 `fonttools` 构建维护工序。为省 ~14 MB 镜像空间引入长期缺字风险得不偿失。

#### Q3：PDF 导出默认板式 → 选 **A（默认「按科目」A4 竖版，全周矩阵 A3 横版作为可选）**
- **理由**（引自定稿 `04` §4 与用户目标）：
  1. 实测纠偏后 iPhone 17 Pro Max 竖屏 CSS 宽仅 `440px ≈ 116.4mm`（普通 iPhone 仅 `103–106mm`），而 36 列矩阵最小宽 `356mm`。若选 B（默认 A3 横版矩阵），老师在手机微信里点开默认看到密密麻麻的小字，必须横屏加双指反复拖拉，违背「手机端阅读友好，一目了然」；选 C（每次必弹窗）增加高频单手操作成本。
  2. 选 A 后，手机点击主按钮「导出 PDF」直接出 **A4 竖版「按科目」矢量 PDF**（按曲目纵向聚合一周进展，自动展示 `♩=60 → 82` 提速跨度，Stage 18 压缩在 ≤3 页内，微信打开即读）；紧邻主按钮提供轻量板式切换（或展开菜单项）可选 **「全周总表 · A3 横版」** 与 **「按天 · A4 竖版」**，并附「包含本周老师要求」勾选（默认关闭以控页数）。
  3. **维护两处矩阵的代价评估（可控）**：前端 DOM 矩阵已是现有稳定代码（本次不动其列算法），Typst A3 矩阵模板只需约 120–150 行纯展示排版，数据与时长格式化完全复用后端 `_build_stage_detail_payload()` + `duration_fmt.py`，**不存在业务计算逻辑双写**。

#### Q4：审计强度（定级 T3） → 选 **A（两阶段异构审计：Stage 1 + Stage 2）**
- **理由**（引自 `sprint-workflow` v3.1 §2 铁律与本 sprint 爆炸半径）：
  1. 本 sprint 逻辑改动预估 `+900L / ~12f`，命中 T3 组合公式（B 规模 + C 前端后端主流程联动 + D 并发限流 `Semaphore(2)` / 超时保护），且同时碰 SQLite+MySQL 双数据库查询、`Dockerfile` 生产镜像和退役 3 个线上路由。
  2. `sprint-workflow` §2 规定降档必须 dad 明说，本轮无降档授权。
  3. 执行节点：Phase 2 + Phase 3 编码自测全绿后触发 **Stage 1**（审架构/SQL/并发安全/Typst 6 缺陷/退役边界）；修完 Stage 1 发现并补齐真机 + Docker 18 符号实测证据后触发 **Stage 2**（终审收口）。

#### Q5：分支与推送 → 选 **A（本地 commit，不 push 远端、不开 PR）**
- **理由**：严格遵循 dad 既定习惯。当前已在独立 worktree `/Users/mt16/alma/worktrees/dizical/report-stage-print-opt`（分支 `feat/report-stage-print-opt`，基线 `main e15abe8`）作业，全部 4 个 Phase 在本地分支独立 commit 留痕，通过两阶段审计后将 push / merge 决策交回 dad。

#### Q_audit（必答） → **`Stage 1 + Stage 2 都调度`**
- **执行授权**：与 Q4=A 一致。授权 Alma 在 Phase 2+3 编码完成且本地自测通过后直接按 `pstack-audit-brief-template.md` 调度 Stage 1；Stage 1 整改完毕并收齐实测证据后进入 Stage 2 复审确认。

---

## 二、Vault Sprint PLAN 精确修正清单

针对 `/Users/mt16/Library/Mobile Documents/iCloud~md~obsidian/Documents/tqob/05-Coding/project-dizical/sprints/sprint-26123003-report-stage-print-opt-2026-12-30/sprint-26123003-report-stage-print-opt.md`，以下 **8 处** 必须按 `sprint-workflow` §5.7 传播改写（Alma 直接在原文件修改，不另起新文档）：

| 编号 | PLAN 位置 | 原文问题 | 必须改写为（确切文本） |
|---|---|---|---|
| **1** | **Frontmatter `pstack_status`** | `pstack_status: NOT_REQUIRED`（与 T3 + Q_audit=Stage 1+2 冲突） | `pstack_status: NOT_RUN`（严格遵循 `obsidian-schema-v3.md` 枚举；审计完成后再更新为 `PASS` / `PASS_WITH_NOTES`；并确认 T3 目录建齐 `verify.md` 与 `pstack-report.md`） |
| **2** | **顶部说明（worktree 路径与 sprint 号）** | `worktree ~/alma/worktrees/dizical/report-stage-print-opt` 未写明分支与基线 commit | 补充为：`worktree: /Users/mt16/alma/worktrees/dizical/report-stage-print-opt`（分支 `feat/report-stage-print-opt`，基于 `main e15abe8`，sprint `26123003`）；裁定依据追加 `docs/report-stage-print-opt/05-decision-ruling.md` |
| **3** | **`## Goal` 第 1 条（笔误）** | `1. **阶段选择器不再要横向滚动**：50 项原生 <select>...`（把表格横滑误粘贴到下拉框） | `1. **阶段选择器告别 50 项超长同质下拉框**：原生 <select> 换成 Stepper + 桌面 Popover / 手机 Bottom Sheet，按月分组 + 展示天数/时长进度条 + 折叠早期大课档案。` |
| **4** | **`## Goal` 验收第 4 条（范围过宽，必挂 grep）** | `- /api/practices/stage-image* 三路由返回 404，代码库零 hermes 引用`（月报 `routes/config.py:2154` 与 `badge_portal.py` 仍有 hermes 且明确在 Scope 外） | `- /api/practices/stage-image* 三路由返回 404，stage-print 相关代码（stage-print.html、app.py stage-image 区、utils/image_extractor.py）零 hermes 引用` |
| **5** | **`## Scope` 首行（与 Q1/Q5 冲突）** | `- 做（4 个可独立提 PR 的 Phase）：` | `- 做（同分支 4 个可独立 commit 与本地/真机验收的 Phase，不自动 push/开 PR）：`<br>且在 **Phase 0** 末尾补入：`同步修复 tests/test_stage_print_pdf.py:16 硬编码主仓路径为相对路径；仅删 applyPrintPaperFix() 的 minHeight='297mm'，保留 width='420mm'` |
| **6** | **`## Decisions`（补齐 6 题裁定，消除未落盘决策）** | 仅含 4 条旧决策，缺少 Q1/Q3/Q4/Q5/Q_audit 裁定 | 保留前 4 条并追加 4 条已定结论：<br>- `2026-12-30：agy 代 dad 拍板 Q1=B（修正版）+ Q5=A —— 同分支 feat/report-stage-print-opt 按 4 个 Phase 独立 commit 与逐阶段验收，本地留痕不 push 不开 PR。`<br>- `2026-12-30：agy 代 dad 拍板 Q2=A —— 生产镜像采用完整静态 NotoSerifSC-Regular/Bold.otf（~20–24MB）+ fonts-dejavu-core（~2.3MB），不做 GB2312 子集化。`<br>- `2026-12-30：agy 代 dad 拍板 Q3=A —— PDF 导出默认「按科目」A4 竖版，同入口可选「全周矩阵」A3 横版与「按天」A4 竖版。`<br>- `2026-12-30：agy 代 dad 拍板 Q4=A + Q_audit=Stage 1+2 都调度 —— 严格按 T3 跑两阶段异构审计（Phase 2+3 自测绿灯后调度 Stage 1，收口前调度 Stage 2）。` |
| **7** | **`## 关键决策` 表格** | 缺 Phase 0 边界与 PDF 默认板式决策行 | 表尾追加 2 行：<br>- `| PDF 导出默认板式选「按科目」A4 竖版（A3 横版可选） | iPhone 竖屏宽 116.4mm，竖版按科目微信点开即读且 1 键直出；A3 矩阵作为同入口可选，后端共用 payload 与 duration_fmt，无业务计算双写 |`<br>- `| Phase 0 仅删 beforeprint minHeight，保留 width=420mm | commit c3d1930（sprint 26080801）为防 iPad Safari 6 天矩阵被裁成 4 天特意设 width=420mm，仅 minHeight=297mm 超出美信纸 279.4mm 导致空白第 2 页 |` |
| **8** | **`## Verify`（T3 档位与探针补全）** | 仅写 `Tier A（单测/集成）`，缺手机零横滑探针与路径修复说明 | 改为：<br>- **测试经济档位**：`Tier A（单测/集成）+ 定向升级 Tier B/C（渲染与真机探针）`<br>- **升级理由**：① 手机零横滑需 Playwright `390×844` / `440×956` DOM 探针实测 `scrollWidth <= innerWidth`；② PDF 底纹、页数与 A3 `MediaBox` 需 `pypdfium2` + iPhone（Safari + Chrome iOS）真机实测；③ 18 个音乐/简谱符号零豆腐块需 Docker 内编译冒烟验证。<br>- **可复跑命令**：`cd /Users/mt16/alma/worktrees/dizical/report-stage-print-opt && ~/dev/dizical/.venv/bin/python -m pytest tests/ -q`（**前提**：Phase 0 先修 `tests/test_stage_print_pdf.py:16` 硬编码 `/Users/mt16/dev/dizical/...`，否则该单测静默读主仓而非 worktree）。 |

> **关于 `## 3-1-1`**：当前保留 `<...>` 占位是正确的（Phase 1 禁止编造已交付内容），留待 Phase 3 closeout 时按实际 commit 填写。改完 PLAN 后请用 `grep` 复核全文无「独立提 PR」「代码库零 hermes」「不再要横向滚动」残留（`sprint-workflow` §5.7）。

---

## 三、Phase 0 边界裁定与精确 Diff 清单

### 边界裁定：**完全确认 Alma 的判断正确**

经核查 `git show c3d1930`（sprint 26080801）与 `tests/test_stage_print_pdf.py:103-116`（`test_T9_beforeprint_ipad_safari_paper_fix`）：
1. `applyPrintPaperFix()` 中的 `paper.style.width = wMm + 'mm'`（`420mm`）和 `t.style.tableLayout = 'fixed'` 是 sprint 26080801 专门解决「iPad Safari 忽略 `@page A3 landscape` 导致 6 天矩阵只印出 4 天」的回归保护。在 Phase 2 服务端 Typst PDF 上线前（以及后续仍作为浏览器原生打印兜底），**绝不能删掉 `paper.style.width = wMm + 'mm'`**。
2. 空白第 2 页的唯一直接元凶是 `stage-print.html:1487` 的 `paper.style.minHeight = hMm + 'mm'`（强制 297mm > iPhone US Letter 高度 279.4mm，稳定溢出 17.6mm 空白页）。
3. **额外发现 1 处 Phase 0 必带修复**：`tests/test_stage_print_pdf.py:16` 把 `HTML_PATH` 硬编码成了 `/Users/mt16/dev/dizical/src/kid_app/templates/stage-print.html`，在 worktree 里跑 pytest 会误读主仓文件！必须在 Phase 0 一起改为相对路径。

### Phase 0 精确 Diff 清单（仅动 3 个文件，零新依赖）

1. **`src/kid_app/templates/stage-print.html`**
   - **位置 A（`@media print` 顶部，约 L535 `html, body {` 之前）**：插入色彩保真规则与 `.paper` 显式底色（规避 WebKit `<body>` 根背景怪癖）：
     ```css
     *, *::before, *::after {
       -webkit-print-color-adjust: exact !important;
       print-color-adjust: exact !important;
     }
     ```
     并在 `@media print` 的 `.paper { ... }` 块中显式补 `background: var(--paper) !important;`。
   - **位置 B（`applyPrintPaperFix()`，L1479–1499）**：
     - **删除** `var hMm = isLs ? 297 : 297;`（L1485）与 `paper.style.minHeight = hMm + 'mm';`（L1487）；
     - **保留** `paper.style.width = wMm + 'mm';`、`maxWidth = 'none'`、`maxHeight = 'none'`、`margin = '0'`、`overflow = 'visible'` 及 `t.style.tableLayout = 'fixed'`；
     - **保留** `clearPrintPaperFix()` 其余行（`paper.style.minHeight = '';` 留着无害或同步清理均可；注：`test_T9` 断言全文含 `"420mm"` 与 `"297mm"`，页面 `.paper` 与 `a3PageHeightPx()` 仍含 `"297mm"`，故 T9 保持通过）。

2. **`src/kid_app/app.py`**
   - L1468（`api_practices_stage_detail`）：`stage_order: Optional[int] = None` → **`stage_order: Optional[float] = None`**
   - L1505（`_resolve_stage`）：`stage_order: Optional[int]` → **`stage_order: Optional[float]`**
   - L1567（`api_practices_stage_image`，Phase 2 删除前先保持类型一致）：`stage_order: Optional[int] = None` → **`stage_order: Optional[float] = None`**

3. **`tests/test_stage_print_pdf.py`**
   - L16：`HTML_PATH = Path("/Users/mt16/dev/dizical/src/kid_app/templates/stage-print.html")` → **`HTML_PATH = Path(__file__).resolve().parent.parent / "src/kid_app/templates/stage-print.html"`**
   - 新增 2 条回归断言：① `@media print` 含 `-webkit-print-color-adjust: exact` 与 `print-color-adjust: exact`；② `applyPrintPaperFix` 函数体内不含 `paper.style.minHeight` 且仍保留 `paper.style.width = wMm + 'mm'`。

---

## 四、PLAN 未覆盖的实施细节补充（直接照此编码）

### 4.1 Phase 1：`/api/practices/stages` 双后端聚合 SQL 与类型陷阱

经核验 `src/database.py`、`src/database_mysql.py` 与 `schema_mysql.sql`：

1. **统一抽象层方法**：在 `Database`（`src/database.py`）和 `MySQLDatabase`（`src/database_mysql.py`）各新增 `get_daily_item_practice_summary(self) -> List[Dict]`，**SQL 完全一致且零参数占位符**（绕开 `?` vs `%s` 差异，且 100% 满足 MySQL 5.7/8.0 `ONLY_FULL_GROUP_BY`）：
   ```sql
   SELECT practice_date,
          item_id,
          MAX(item_name) AS item_name,
          COUNT(*) AS session_count,
          SUM(duration_minutes) AS total_minutes,
          SUM(CASE WHEN COALESCE(duration_seconds, 0) > 0
                   THEN duration_seconds
                   ELSE COALESCE(duration_minutes, 0) * 60 END) AS total_seconds
   FROM practice_sessions
   GROUP BY practice_date, item_id
   ```
2. **双后端返回类型强制归一化（必防坑！）**：
   - **日期类型**：SQLite 返回 `str`（`'2026-12-28'`）；MySQL `practice_date` 为 `DATE` 列（`pymysql` 返回 `datetime.date` 或经 `DatetimeSafeDictCursor` 转成带时间字符串），必须统一 `str(r["practice_date"])[:10]`。
   - **数值类型**：MySQL `SUM(...)` 返回 **`decimal.Decimal`**，直接塞进 `JSONResponse` 会抛 `TypeError: Object of type Decimal is not JSON serializable`！两套后端返回前必须统一强转：
     ```python
     {
         "practice_date": str(r["practice_date"])[:10],
         "item_id": int(r["item_id"]),
         "item_name": str(r["item_name"] or ""),
         "session_count": int(r["session_count"] or 0),
         "total_minutes": int(r["total_minutes"] or 0),
         "total_seconds": int(r["total_seconds"] or 0),
     }
     ```
3. **`list_stages()` 顺带投影轻量 `assigned_items`**：
   - 两套后端的 `list_stages()` 本就已做 `json.loads(items)` 算 `item_count`（`database.py:1530`、`database_mysql.py:1375`），仅追加 1 行：
     ```python
     "assigned_items": [
         str(it.get("item") or it.get("item_name") or "").strip()
         for it in items if isinstance(it, dict) and (it.get("item") or it.get("item_name"))
     ],
     ```
   - 严禁返回 `requirements` 长文本。
4. **负序早期大课（`stage_order < 0`）非重叠区间与倒序算法**：
   - 将 `stages` 拆为 `pos = [s for s in stages if s["stage_order"] > 0]` 与 `legacy = [s for s in stages if s["stage_order"] < 0]`。
   - `legacy` 先按 `lesson_date ASC` 排序，逐期推算非重叠闭区间：
     - `win_start = s["stage_start"]`
     - 若存在下一期 `legacy[i + 1]`：`win_end = (date.fromisoformat(legacy[i + 1]["lesson_date"]) - timedelta(days=1)).isoformat()`（若 `win_end < win_start` 则取 `win_start`）
     - 若为最后一期：`win_end = min(s["stage_end"] or "2026-03-14", "2026-03-14")`
   - 聚合完毕后将 `legacy` 反转为 **`lesson_date DESC`**（最新一期 `#12 2026-03-07` 在前，`#1 2025-11-08` 在后），输出 `is_legacy: True`、`display_end: None`，拼接在 `pos` 之后返回。
   - **单测硬断言**：所有 `legacy` 期 `total_seconds` 之和 `<=` `practice_sessions` 在 `[2025-11-08, 2026-03-14]` 的真实总秒数（零重复统计）。

### 4.2 Phase 2：Typst 三模板共享 `_common.typ` 与 6 项缺陷精确解法

已在本机 `/tmp/report-typst-venv`（**Typst 0.15.2**）实测通过以下全部语法：

1. **目录结构与零临时文件并发传参**：
   - `src/kid_app/templates/typst/` 下放 4 个文件：`_common.typ`、`stage_subject.typ`、`stage_table.typ`、`stage_group.typ`。
   - Python 侧 `src/kid_app/export_stage_pdf.py` 不写任何共享 `report-data.json`，直接内存传参：
     ```python
     pdf_bytes = typst.compile(
         str(TYPST_DIR / f"stage_{view}.typ"),
         root=str(TYPST_DIR),
         font_paths=[str(FONTS_DIR), "/usr/share/fonts"],
         sys_inputs={"data": json.dumps(render_ctx, ensure_ascii=False)},
     )
     ```
   - `_common.typ` 顶部（**Typst 0.15.2 实测通过**）：
     ```typst
     #let load-data() = json(bytes(sys.inputs.at("data")))
     #let c-ink    = rgb("#2c2416")
     #let c-muted  = rgb("#665848")
     #let c-line   = rgb("#e5d9c5")
     #let c-paper  = rgb("#fffdf7")
     #let c-accent = rgb("#c45c26")
     #let c-card   = rgb("#faf6ee")
     #let c-req    = rgb("#8b6914")
     #let c-head   = rgb("#3d2e1e")
     #let palette  = (
       rgb("#c45c26"), rgb("#8b6914"), rgb("#3d6b59"), rgb("#4b6073"),
       rgb("#7c5366"), rgb("#a8763e"), rgb("#5b7a6b"), rgb("#946b4a"),
     )
     #let pal(i) = palette.at(calc.rem(i, palette.len()))
     #let setup-text() = {
       set text(font: ("Noto Serif SC", "DejaVu Sans"), size: 9pt, fill: c-ink, lang: "zh", region: "CN")
     }
     ```
   - 各视图模板首行 `#import "_common.typ": *`，复用的公共组件放入 `_common.typ`：`render-header(d, view-label)`、`render-kpi-bar(d)`、`render-dist-bar(d)`、`render-assign-grid(d)`、`render-footer(d)`。

2. **定稿 P1-2 全部 6 项模板缺陷的落地手法**：
   - **① 跨页续标题 & 零孤行**（在 `stage_subject.typ` 中）：
     - 每个科目用原生 `#table` 渲染，把科目彩色标题栏做成 `table.header(repeat: true, table.cell(colspan: 5, ...)[...])`（跨页时 Typst 自动在下一页顶部重复印出科目名 + 速度跨度 + 科目总时长，彻底消灭 `p2` 无头表格）；
     - 明细行数 `<= 6` 的短科目外包 `#block(breakable: false)[...]`，杜绝 `p5` 顶部 1 行孤行；
     - `stage_table.typ`（A3 横版矩阵）同样用 `table.header(repeat: true, ...)` 重复 2 行深棕表头（`#3d2e1e` / `#5c4a36`）。
   - **② Stage 18 从 5 页压至 ≤ 2–3 页**：
     - `stage_subject.typ` 设 `page(paper: "a4", margin: (x: 10mm, y: 9mm), fill: c-paper)`，正文 `9pt`，表格 cell `inset: (x: 4pt, y: 2.5pt)`；
     - `render-kpi-bar` 与每日时长条合并为紧凑横向条（总高 ≤ 22mm）；
     - `include_assign` 默认 `false`；为 `true` 时走 2 列紧凑网格 `grid(columns: (1fr, 1fr), gutter: 6pt, ...)`。
   - **③ 补回 `reps`（遍数）**：每条明细固定 5 列 `columns: (32pt, 46pt, 28pt, 32pt, 1fr)` → `日期 | 速度 | 遍数 | 单次 | 内容`，科目头汇总 `共 N 遍`（无遍数时不印）。
   - **④ 时长口径统一 & ⑤ 速度格式防呆**：全部在 Python `export_stage_pdf.py` 预格式化（不把拼串逻辑散进 `.typ`）：
     - 总时长/科时长：`duration_fmt.fmt(pick_seconds(sec, mins))`（如 `6小时16分`、`10分49秒`）；
     - 单次时长：`duration_fmt.short(sec)`（如 `10:00`、`0:49`）；
     - 速度：`f"{note}={bpm}"`（仅当 `bpm > 0`，否则 `"-"`）；同科速度跨度 `♩=60 → 82`（min == max 时只显示 `♩=60`）。
   - **⑥ 色板越界防护**：全模板禁用 `palette.at(i)`，一律调用 `_common.typ` 的 `pal(i)`（`calc.rem(i, palette.len())`）。

3. **Phase 1/3 对旧字符串单测的同步处理提醒**：
   - `tests/test_stage_print_pdf.py` 中 `T6 / T8 / T14` 断言了旧版 `.toolbar .hint` 与 `ph-sub` 文案。Phase 1 精简顶栏与 Phase 3 补回周期日期副标题时，须同步更新对应测试断言（保留有效布局回归保护，淘汰过时文案锁死）。
