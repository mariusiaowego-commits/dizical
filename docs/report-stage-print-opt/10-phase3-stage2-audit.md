---
type: audit-report
sprint: 26123003
phase: "all (0+1+2+3)"
stage: 2
auditor: agy-neon-high (独立异构审计方)
range: "59bee28~1..0cefff7"
base_commit: e15abe8
head_commit: 0cefff7
date: 2026-12-31
verdict: FAIL
---

# Sprint 26123003 Stage 2 独立终审报告（`10-phase3-stage2-audit.md`）

## 1. 终审结论：**`FAIL`（Stage 1 全部 9 项已真清零；Phase 3 新检出 2 个 P1 + 3 个 P2，清零 P1 后即可 r2 放行）**

- **Phase 0 / Phase 1 / Phase 2（含 Stage 1 整改 `f2a8a46`）**：**✅ 全部过关**。Stage 1 审计的 1×P0 + 5×P1 + 3×P2 经独立实跑核验 **9/9 全部真清零**；加载真实 `NotoSerifCJKsc` 后的 Stage 18 实测：`subject` 压缩至 **2 页**（`49.7ms`）、`table` 精确 **1 页 A3 横排**（`MediaBox=[0 0 1190.5511 841.8898]`，`52.9ms`）、6 并发 P95 **`95.0ms`**、峰值 RSS **`208.1 MB`**（30 轮稳定 `208.1–208.2 MB` 零泄漏）。
- **Phase 3（`0cefff7`，含 Alma 接手补完部分）**：**❌ 未过关**。表面 4 视口 CDP e2e 全绿，但逐行审查代码发现 **2 个实质 P1 功能缺陷**：
  1. **「按科目」Tab 实际渲染的是旧的按天分组 6 列窄表（`renderBodyGroup`）**，根本没有实现按科目分组，而 e2e 脚本改写选择器迁就了该假实现；
  2. **`#viewHint` 降级提示从未在 JS 中显示、`setViewMode()` 未更新 `preferredView`、`resize` 未重新 `resolveViewMode()`**，导致 commit 宣称的「手机端 `?view=table` 降级提示」与「切回桌面端恢复原偏好」均为死代码。

---

## 2. P0 / P1 / P2 缺陷清单（附精确文件行号与实证）

| 级别 | 编号 | 文件与行号 | 缺陷与实证 | 精确修复要求 |
|---|---|---|---|---|
| **P1** | **P1-1** | `src/kid_app/templates/stage-print.html:2010-2020, 1750-1797`<br>`scripts/e2e/stage_print_mobile_e2e.py:100` | **「按科目」Tab（手机默认首屏）实际渲染的是旧版「按天分组 6 列窄表」`renderBodyGroup()`**。`L2019` 在 `viewMode === VIEW_SUBJECT` 时直接落入 `else` 调 `renderBodyGroup(viewData)`，外层按 `days` 遍历、内层渲染 6 列 `<table class="sess">`，导致「按科目」和「按天」全按天分组，缺失科目聚合与 `♩=60 → 82` 速度进步跨度。`stage_print_mobile_e2e.py:100` 把 `hasSubject` 改成查 `.days .day-block .item-block` 迁就了该未完实现。 | ① 新增 `renderBodySubject(data)`：按 `data.by_item` 一级分组，每科卡片 `.subject-card` 顶部显示色条 + 科目名 + 自动提炼的速度跨度（主音符取该科实有 `tempo_note`）+ 合计遍数 + 科目总时长，下方纵向列出该科跨日明细行（日期 / 速度 / 遍数 / 单次 / 内容，flex 布局零 `<table>`、天然零横滑）；② `renderPayload()` 中 `VIEW_SUBJECT` 分支改调 `renderBodySubject(viewData)`；③ `stage_print_mobile_e2e.py:100` 改断言 `!!q('#paper .subject-card') && !q('#paper table.sess')`。 |
| **P1** | **P1-2** | `src/kid_app/templates/stage-print.html:1168, 1280-1292, 2104-2114, 2445-2449` | **`preferredView` 与降级提示 `#viewHint` 三处断链**：① `#viewHint`（`L1168`）全文 JS 无任何读写，手机带 `?view=table` 永远 `hidden`；② `setViewMode(mode)`（`L2104`）未更新 `preferredView = mode`；③ `window.resize`（`L2445`）未重跑 `resolveViewMode()` + `syncViewToggle()` + `renderPayload()`，跨 768px 视口切换无法恢复桌面偏好。 | ① 新增 `syncViewHint()`：`var el = document.getElementById('viewHint'); if (el) el.hidden = !viewDowngraded;`，在 `syncViewToggle()` 中调用；② `setViewMode(mode)` 中同步写入 `preferredView = mode; resolveViewMode();`，且 `setQuery` 传 `preferredView`（或手机降级时不覆写 `?view=table`）；③ `resize` 加防抖监听（120ms），跨 768px 断点时重跑 `resolveViewMode(); syncViewToggle(); if (lastPayload) renderPayload(lastPayload);`；④ e2e 补测一条 `390x844` 带 `?view=table` 打开验证 `#viewHint` 可见且无矩阵 DOM。 |
| **P2** | **P2-1** | `src/kid_app/templates/stage-print.html:1615-1645` | **页眉输出两行重复周期信息 + 负序大课泄露 `2026-03-14`**：先出 `.ph-sub`（`周期 2026-08-09 ~ 2026-08-15 · 上课日 ... · 截止 ...`）紧接着又出 `.ovw-period`（`本周 8月9日 ~ 8月15日 · 上课日 8月8日`）；且负序大课（`stage_order < 0`）仍拼出重叠截止日 `2026-03-14`。 | 去掉 `.ph-sub` 里的重复周期拼接（仅留 `notes`），统一由 `.ovw-period` 呈现简洁中文周期；`stage_order < 0` 时只显示 `上课日 X月X日 · 早期大课`。 |
| **P2** | **P2-2** | `src/kid_app/templates/stage-print.html:1649-1672` | **占比条色板与 Typst 不一致 + 占比口径轻微混用**：前端 palette 有 10 色而 `_common.typ` 是 8 色（第 9/10 科网页与 PDF 颜色不同）；且 `.dist-seg` 宽度按 `seconds` 算、`.overview` 的 `pct` 按 `minutes` 算。 | 与 `_common.typ` 对齐为同一组 8 色，且 `.overview` 百分比统一按 `seconds / totalSec` 计算。 |
| **P2** | **P2-3** | Vault `sprint-26123003-report-stage-print-opt.md` | **PLAN 文档口径滞后于 Phase 2/3 最终实现**：PLAN 仍写「完整 `NotoSerifSC` + `fonts-dejavu-core`」「`typst>=0.15.2`」，未同步 07 号裁定书的「方案 D 全量 BMP CJK 20,992 字子集 + 4 字体自包含 `assets/fonts/` + `typst==0.15.2` + 零 `apt` 增量」以及 `view=day` 映射。 | Phase 3 整改后、closeout 前同步更新 Vault PLAN 的 Scope/Decisions/关键决策（遵循 `sprint-workflow` §5.7）。 |

---

## 3. 逐条回答 13 个重点审计问题

### A. Phase 3 专项（1–8）

1. **Zero-hscroll 是否真的成立（含 `.sp-month-tab` 核查）**：
   - **独立实跑验证通过**：现场运行 `stage_print_mobile_e2e.py`（8912 + CDP 9225，Stage 18），`390×844` 与 `440×956` 下 `documentElement.scrollWidth === innerWidth` 且 `body.scrollWidth === innerWidth`（打开选择器 Bottom Sheet 后仍为 0）。
   - **`.sp-month-tab` 确认为真无害**：`#stagePicker` 是 `position: fixed; left: 0; right: 0; overflow: hidden;` 面板，内部 `.sp-month-tabs` 故意设 `overflow-x: auto` 做月份横向滚动条，完全不撑宽文档流。（可在 e2e `OVERFLOW` 探针中一并跳过 `.sp-month-tabs` 以保持 `offenders` 干净。）
2. **`renderBodyDay` 的 HTML 正确性**：
   - **通过**。类名 `.day-list` / `.day-card` / `.day-banner` / `.day-subject` / `.day-subject-head` / `.day-sess` 与 CSS 完全对齐；所有用户输入字段（`item_name`、`content`、`tempo`、`reps`、`date`）均经 `esc()` 转义；空 `days` 有明确 `.err` 兜底，无 `content` 回退 `（未填写）`。
3. **隐藏表格 Tab 的实现与 768px 边界**：
   - **通过**。CSS `@media (max-width: 767px)` 设 `.view-toggle button#viewTable { display: none; }`，JS `isMobileLayout()` 用 `(window.innerWidth || 0) <= 767` 与 CSS 严格一致（767 手机 / 768 桌面，无 off-by-one）；`syncViewToggle()` 同步设置 `aria-hidden="true"`、`tabindex="-1"`、`.is-mobile-hidden`，三件套齐全。
4. **`preferredView` vs `viewMode` 分离**：
   - **❌ 不通过（见 P1-2）**。`setViewMode()` 未更新 `preferredView`、`#viewHint` 从未被 JS 显示、`resize` 未重跑 `resolveViewMode()`，三处断链需补齐。
5. **老师要求折叠栏字段对齐**：
   - **通过**。`stage-print.html:1686-1697` 读取 `a.item || a.item_name`、`a.metronome`、`a.requirements || a.requirement`，与 `app.py` 中 `_build_stage_detail_payload()` 构造的 `assignment_items` 键名（`item_id`、`item`、`metronome`、`requirements`）100% 一致；展开/收起由 `bindAssignFold()` 控制 `aria-expanded` 与 `body.hidden`，逻辑正确。
6. **占比条**：
   - **基本通过，有 1 处小瑕疵（见 P2-2）**。`totalMin === 0` 时跳过渲染不会除零，安全；但色板为 10 色（Typst `_common.typ` 为 8 色）且 `.overview` 百分比仍按 `minutes` 而非 `seconds` 算，建议对齐。
7. **文档/测试同步（`tests/test_stage_print_pdf.py`）**：
   - **通过**。独立运行 `pytest tests/test_api_stage_export.py tests/test_api_stage_detail.py tests/test_stage_print_pdf.py tests/test_stages_agg.py -q` → **47 passed, 0 failed**。
8. **e2e 脚本改动评价（修 bug 还是迁就实现？）**：
   - **混合判定**：
     - 把 Tab 断言拆成手机端/桌面端、桌面端显式点击切视图（避免受 `localStorage` 残留污染）→ **属于合理的修测试 bug**；
     - 把 `hasSubject` 改成 `!!q('#paper .days .day-block .item-block')` → **属于迁就未实现的假「按科目」视图（见 P1-1）**，必须随 `renderBodySubject()` 落地同步修正为断言 `.subject-card` 且无 `table.sess`；同时 e2e 缺一条手机带 `?view=table` 降级提示断言（随 P1-2 补齐）。

### B. Stage 1 全部 9 项整改复核（`f2a8a46`）

| Stage 1 项 | 独立复核方法与结果 | 状态 |
|---|---|---|
| **P0-1** `setup-page` 作用域 | 实跑 Stage 18：`subject` **2 页**、`table` **1 页 A3 横排**（`MediaBox=[0 0 1190.5511 841.8898]`）、嵌入字体 `NotoSerifCJKsc-Regular/Bold`、`--self-check` 过关；6 并发 P95 **`95.0ms`**、RSS **`172.0 → 208.1 MB`**、30 轮稳定 **`208.1–208.2 MB`** | **✅ 真清零** |
| **P1-1** `reps_total` + `tempo_note` | 实跑 Stage 18：`西藏舞曲 ♪=90`、`萨丽哈 ♪=88`；Stage 27：`春耕曲 ♪=76 reps=18遍`、`吸气长音 ♩=60 → 80` | **✅ 真清零** |
| **P1-2** 并发测试跨秒 Flaky | `compile_stage_pdf_sync` / `render_stage_pdf` 支持 `timestamp=FIXED_TS`，47/47 稳定通过，且新增 `test_export_table_is_a3_landscape` | **✅ 真清零** |
| **P1-3** `_load_cmap_ranges` 降级 | `FileNotFoundError` 改为 `return None`，与 `_in_cmap` 的 `is None` 放行一致 | **✅ 真清零** |
| **P1-4** 信号量泄漏 | 删死变量 `_PDF_SEMAPHORE`，改用 `weakref.WeakKeyDictionary` | **✅ 真清零** |
| **P1-5** 微信内置浏览器兜底 | `stage-print.html` 新增 `#btnExportDownload`（`download=1`）与 `#exportWechatTip`（检测 `/MicroMessenger/i`） | **✅ 真清零** |
| **P2-1** self-check 冷僻汉字 | `_smoke_ctx()` 已将 `hanzi` 拼入 `notes`，`--self-check` 退出码 0 | **✅ 真清零** |
| **P2-2** 负序截止日 | Stage `-1` 实测 `range_zh='上课日 11月8日'`、`effective_end=''`（注：`range_yymmdd='251109-251108'` 为 `stage_start` 与 `lesson_date` 组合，无伤大雅） | **✅ 真清零** |
| **P2-3** 桌面 `target=_blank` | `syncExportMenu()` 按 `innerWidth >= 768` 设 `target="_blank" rel="noopener"` | **✅ 真清零** |

### C. 整个 Sprint 收口核查（9–13）

9. **回归**：47 个 stage 相关单测全绿；`f2a8a46` 还顺手修了 `tests/test_config_design.py` 硬编码主仓路径的 flaky。
10. **越界核查**：完整检查 `git diff --name-only e15abe8..0cefff7`（45 改动文件），全部落在 `stage-print` / `export_stage_pdf` / `assets/fonts` / `Dockerfile` / `requirements.txt` / `docs/report-stage-print-opt` / 相关单测与 e2e 内。**零触碰** `practice-dsh`、表结构迁移、月报 `academic` 模板或 `report_artifacts` 表。
11. **退役彻底性**：`git grep -n "stage-image\|image_extractor\|stage_academic" src/` 返回 **0 命中** ✅。
12. **Dockerfile 与依赖**：`requirements.txt` 锁 `typst==0.15.2`；`Dockerfile` 在 `COPY . /app` + `ENV PYTHONPATH=/app` 后执行 `RUN python -m src.kid_app.export_stage_pdf --self-check`；`.tcbignore` 与 `.dockerignore` 均未排除 `assets/fonts/` ✅。
13. **文档一致性**：Vault PLAN 存在字体方案与 `view=day` 口径滞后（见 **P2-3**），需在 closeout 前同步。

---

## 4. 整改清单（精确到文件与改法，供 r2 快速复审）

1. **`src/kid_app/templates/stage-print.html`（P1-1）**：新增 `renderBodySubject(data)`（按 `by_item` 卡片聚合，展示色条 + 科目名 + 自动提炼主音符速度跨度 + 合计遍数 + 总时长 + 纵向 flex 明细行），在 `renderPayload()` 中 `VIEW_SUBJECT` 分支调用 `renderBodySubject(viewData)`，不再落回 `renderBodyGroup`。
2. **`src/kid_app/templates/stage-print.html`（P1-2）**：补 `syncViewHint()` 控制 `#viewHint.hidden = !viewDowngraded`；`setViewMode()` 同步更新 `preferredView`；`resize` 防抖监听跨 768px 重跑 `resolveViewMode() + syncViewToggle() + renderPayload()`。
3. **`scripts/e2e/stage_print_mobile_e2e.py`（配合 P1-1/P1-2）**：`hasSubject` 改断言 `!!q('#paper .subject-card') && !q('#paper table.sess')`；新增手机端 `?view=table` 打开验证 `#viewHint` 可见且无矩阵 DOM 的用例。
4. **`src/kid_app/templates/stage-print.html`（P2-1/P2-2）**：删 `.ph-sub` 重复英文周期串、负序大课隐去 `2026-03-14`；色板对齐 `_common.typ` 8 色且占比全走 `seconds`。
5. **Vault PLAN（P2-3）**：同步更新字体方案 D（4 字体自包含 `assets/fonts/` + `typst==0.15.2` + 零 `apt`）与 `view=day`。

---

## 5. pstack 收口结论（供 Vault `pstack-report.md` 使用）

- **两阶段审计进度**：
  - **Stage 1（`bfc38f6..df59c68`）**：`FAIL`（1 P0 + 5 P1 + 3 P2）→ 已由 `f2a8a46` **9/9 全部清零**（实跑验证通过）。
  - **Stage 2（`59bee28~1..0cefff7`）**：**`FAIL`**（0 P0 + 2 P1 + 3 P2，全部集中在 Phase 3 `stage-print.html` 前端视图与降级状态）。
- **是否可以进入 PR / merge / closeout**：**暂不可**。须先清零 Phase 3 的 **P1-1**（真正实现 `renderBodySubject`）与 **P1-2**（补齐 `#viewHint` 与 `preferredView`/`resize` 联动），重跑 CDP e2e 与 pytest 后提交 r2 复审（预计改动 ~120 行，复审 5 分钟内可放行）。
- **需 dad 知情的事项**：
  1. Phase 2 服务端 Typst 矢量 PDF 已彻底达标（Stage 18 按科目 **2 页**、全周总表 **1 页 A3 横排**、6 并发 P95 **95ms**、峰值内存 **208MB**、零缺字、镜像增量 ~66.5MB ≤ 70MB）。
  2. 本机无法执行真实 `docker build`（registry EOF），上云部署时 CloudRun 构建期会自动执行 `RUN python -m src.kid_app.export_stage_pdf --self-check` 作为最终容器门禁；上线后建议在 iPhone 17 Pro Max（Safari + Chrome iOS + 微信内置浏览器）各点一次导出 PDF 做真机终验。
