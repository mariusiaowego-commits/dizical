---
type: audit-report
sprint: 26123003
phase: "all (0+1+2+3)"
stage: "2-r2"
auditor: agy-neon-high (独立异构审计方)
range: "59bee28~1..c704993"
remediation_commit: c704993
base_commit: e15abe8
head_commit: c704993
date: 2026-12-31
verdict: PASS
---

# Sprint 26123003 Stage 2 r2 终审复审报告（`11-phase3-r2-audit.md`）

## 1. 复审结论：**`PASS`（0 P0 / 0 P1，Stage 2 全部 5 项整改均已真清零，同意放行收口）**

- 针对 `c704993`（含双 agent 同工作区合并后的完整 diff）进行了逐行代码审查、重定义/残留冲突检查，并独立实跑了 **4 视口 CDP e2e（含手机端 `?view=table` 降级）**、**47 项阶段单测** 与 **Typst `--self-check`**，**全部一次性通过**。
- 确认并发编辑未引入重复函数、重复 CSS 规则或变量名冲突。

---

## 2. Stage 2 全部 5 项整改逐条核验

| 项 | 核验位置与独立实证 | 状态 |
|---|---|---|
| **P1-1** `renderBodySubject` + e2e 真断言 | • `stage-print.html:1801-1869` 新增 `renderBodySubject(data)`，按 `data.by_item` 一级分组，每科 `.subject-card` 含色条 + 科目名 + 自动提炼速度跨度 + 合计遍数 + 总时长 + 纵向 flex 明细行 `.subject-sess`，零 `<table>`；`L2158` `VIEW_SUBJECT` 分支已切到 `renderBodySubject(viewData)`。<br>• 特别核验 4 项正确性：<br>&nbsp;&nbsp;1. **转义**：`it.item_name` / `tempoSpan` / `repsTotal` / `itDur` / `fmtCnDate(d.date)` / `short(sessSec)` / `tempo` / `s.reps` / `s.content` 全部经 `esc()` 转义，无 XSS 风险；<br>&nbsp;&nbsp;2. **空数据**：`!byItem.length` 返回明确提示 `本阶段暂无练习明细 (session)`，`!s.content` 回退 `（未填写）`；<br>&nbsp;&nbsp;3. **速度跨度提炼**：收集该科全部 `s.tempo_bpm` 并统计出现最多的 `s.tempo_note`（默认 `♩`），单值显示 `♪=90`，区间显示 `♩=60 → 82`；<br>&nbsp;&nbsp;4. **遍数累计**：跨日累加 `s.reps`（全 `null` 时保持 `null` 不渲染 `0遍`）。<br>• `scripts/e2e/stage_print_mobile_e2e.py:103` 已改回真断言 `!!q('#paper .subject-card') && !q('#paper table.sess')`，4 视口实跑全部 `PASS`。 | **✅ 真清零** |
| **P1-2** `preferredView` / `#viewHint` / `resize` | • `stage-print.html:1583-1584` `syncViewToggle()` 控制 `hint.hidden = !viewDowngraded;`；<br>• `L2244-2249` `setViewMode()` 同步更新 `preferredView = mode; viewMode = mode; viewDowngraded = false;` 并写 `VIEW_PREF_KEY`；<br>• `L2572-2581` `window.resize` 检测跨越 `768px` 断点时重跑 `resolveViewMode(); syncViewToggle(); if (lastPayload) renderPayload(lastPayload);`；<br>• **e2e 新增用例核验**（`stage_print_mobile_e2e.py:259-270`）：在 `390×844` 与 `440×956` 均真实导航至 `?stage_order=18&view=table`，实测观察到 `viewHintVisible: true`（`h.hidden === false && h.offsetHeight > 0`）、`hasMatrix: false`、`hasSubject: true`；切回主动点「按科目」后 `viewHintVisible: false` —— **确已真测到降级提示显示与消隐**。 | **✅ 真清零** |
| **P2-1** 页眉周期去重 + 负序大课 | `stage-print.html:1622-1653`：`.ph-sub` 仅保留 `notes`；周期统一由 `.ovw-period` 呈现；`isLegacyStage`（`parseFloat(stage_order) < 0`）仅渲染 `早期大课 · 上课日 X月X日`，不暴露重叠的 `2026-03-14`；`tests/test_stage_print_pdf.py:T14` 同步更新并通过。 | **✅ 真清零** |
| **P2-2** 8 色色板 + 秒级占比 | `stage-print.html:1291` 抽出 `SUBJECT_PALETTE`（8 色，与 Typst `_common.typ:15-18` 逐色一致），`renderHeader` 与 `renderBodySubject` 共用；`.dist-seg` 与 `.overview` 百分比统一走 `seconds / totalSec`。 | **✅ 真清零** |
| **P2-3** Vault PLAN 同步 | 实读 Vault `sprint-26123003-report-stage-print-opt.md`：`## Scope`、`## Decisions`、`## 关键决策` 已同步方案 D（4 字体自包含 `assets/fonts/` + `typst==0.15.2` + 零 `apt` 增量）与 `view=day` 映射。 | **✅ 真清零** |

---

## 3. 独立复跑实证汇总（2026-12-31 `c704993`）

| 检查项 | 命令与观测结果 | 结论 |
|---|---|---|
| **CDP e2e（4 视口）** | `python3 scripts/e2e/stage_print_mobile_e2e.py --base http://127.0.0.1:8912 --cdp 9225 --cookie ... --stage 18` → **`390×844` (9/9)、`440×956` (9/9)、`768×1024` (9/9)、`1440×900` (9/9)，`ALL PASS`**（零 JS 异常、零横滑、降级提示实测可见） | ✅ PASS |
| **阶段单测套件** | `~/dev/dizical/.venv/bin/python -m pytest tests/test_api_stage_export.py tests/test_api_stage_detail.py tests/test_stage_print_pdf.py tests/test_stages_agg.py -q` → **`47 passed in 0.87s`** | ✅ PASS |
| **Typst 构建门禁** | `~/dev/dizical/.venv/bin/python -m src.kid_app.export_stage_pdf --self-check` → **`subject` 69363B / `table` 66645B / `group` 66268B，零缺字，exit 0** | ✅ PASS |

### 非阻断观察（留作后续可选清理，不影响放行）
1. `stage-print.html:1872` 旧函数 `renderBodyGroup` 现已无调用点（可留待后续清理）。
2. `stage-print.html:2573` `window.__wasMobileLayout` 首次触发 `resize` 时为 `undefined`（初始化为 `isMobileLayout()` 后，首帧单步跳变也会立刻命中；日常窗口拖拽会连续触发多个 `resize` 事件，不影响实际体验）。

---

## 4. pstack 最终收口结论（供 Vault `pstack-report.md` 使用）

- **两阶段异构审计总览（`59bee28~1..c704993`，11 commits）**：
  - **Stage 1（`bfc38f6..df59c68`）**：`FAIL`（1 P0 + 5 P1 + 3 P2）→ `f2a8a46` 全部清零（9/9 实跑验证通过）。
  - **Stage 2（`59bee28~1..0cefff7`）**：`FAIL`（0 P0 + 2 P1 + 3 P2）→ `c704993` 全部清零（5/5 实跑验证通过）。
  - **Stage 2 r2（`c704993`）**：**`PASS`**（0 P0 / 0 P1）。
- **放行决定**：**✅ 同意进入本地分支最终收口与 Vault closeout**（按 Q5=A 裁定：本地分支 `feat/report-stage-print-opt` 保留完整 commit 历史，不自动 push / 开 PR，合并与发版交 dad 拍板）。
- **交回 dad 知情与上云真机核验清单**：
  1. **性能与体积**：Stage 18（7 天 / 10 科 / 88 次）Typst 导出按科目 **2 页**（`49.7ms`）、全周矩阵 **1 页 A3 横排**（`1190.55×841.89 pt`，`52.9ms`）、6 并发 P95 **`95.0ms`**、峰值 RSS **`208.1 MB`**（30 轮零泄漏）；镜像总增量 **~66.5 MB ≤ 70 MB**。
  2. **上云后真机终验**：因本机无法拉取 Docker 基础镜像（registry EOF），CloudRun 首次构建会自动执行 `RUN python -m src.kid_app.export_stage_pdf --self-check` 门禁；上线后建议在 iPhone 17 Pro Max（Safari、Chrome iOS、微信内置浏览器）各实测一次「按科目 PDF」与「A3 全周总表 PDF」。
