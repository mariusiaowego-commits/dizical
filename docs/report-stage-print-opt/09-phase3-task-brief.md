你接手 sprint-26123003 的 **Phase 3**（最后一个 Phase）。前一个 agent（w6M:p2，free 路由）已完成
Phase 0/1/2 并通过 agy Stage 1 审计整改，你不需要重做任何已完成的活。

## 工作目录
/Users/mt16/alma/worktrees/dizical/report-stage-print-opt
分支 feat/report-stage-print-opt，HEAD `f2a8a46`（Phase 2 整改已提交）

python: `/Users/mt16/dev/dizical/.venv/bin/python`（已装 typst==0.15.2）
typst 渲染验证可用 `/tmp/report-typst-venv/bin/python`
真实数据库: `data/dizi.db`（已是 1.6MB 完整版）

## 权威依据（**必须完整读**）
1. `docs/report-stage-print-opt/04-final-plan-after-review.md` §4「方案 A-Strict 落地细则」+ §5.4 Phase 3 行
2. `docs/report-stage-print-opt/07-phase2-implementation-ruling.md`（Phase 2 指令，含 A-Strict 与页眉组件）
3. `docs/report-stage-print-opt/08-phase2-audit-stage1.md`（agy Stage 1 审计结论与裁定）
4. `docs/report-stage-print-opt/03-architecture-plan-v2-for-review.md`（初版方案）

## Phase 3 范围（4 项）

### 1. 落地方案 A-Strict：手机端零横滑（**核心**）
- `<768px`：视图切换只显示 **`按科目`（默认）| `按天`**，**隐藏 `表格` Tab**，且不渲染 36 列矩阵 DOM
- `>=768px`：显示 `按科目 | 按天 | 表格`，记住用户上次选择（首次默认 `按科目`）
- 手机端若带 `?view=table` 打开 → 自动降级为 `按科目`，并给一行轻提示
  「手机端已自动切换为按科目视图，导出 PDF 可选 A3 横版总表」
- **当前代码只有 group / table 两种视图**（`renderBodyGroup` / `renderBodyTable`），
  **「按天」视图需要新建**。建议：新增 `renderBodyDay()`，按天分组卡片流；
  `stage_group.typ`（Typst 按天模板）已经是现成的版式参考，可直接对照实现。

### 2. 页眉补回周期日期
- 截图/PDF 里现在丢了「这周从哪天到哪天」。桌面页面（`renderBodyGroup` 附近）补回周期副标题。

### 3. 科目时长占比横条
- 一条彩色堆叠占比条 + 图例，让老师 2 秒看懂本周重心
- 数据源：`/api/practices/stage-detail` 的 `by_item`（含 `item_name` / `minutes` / `seconds`）
- 注意：Typst 模板 `_common.typ` 里已有 `render-dist-bar(d)` 组件，前端要对齐它的视觉

### 4. 折叠「本周老师要求」
- 直读 `/api/practices/stage-detail` 已返回的 `assignment_items`
  （**不要改接口**，agy 已确认该字段在生产链路是满的）
- 默认折叠，点击展开：科目名 + 节拍器目标 + 要求原文

## 已验收、**不要动**的部分
- Phase 1 的阶段选择器（`src/kid_app/static/js/stage-picker.js` + 模板顶栏两行）——已实测零横滑
- Phase 2 的服务端 Typst PDF 链路（`export_stage_pdf.py` + `templates/typst/` + `assets/fonts/`）
- Phase 2 的导出菜单（主按钮 + ▾ 板式切换 + 微信兜底 + 桌面 target=_blank）
- `tests/test_stage_print_pdf.py` 里 T1–T18 的断言（除非要改文案）

## 硬验收（缺一不可）
1. **手机端零横滑**：用 CDP 无头 Chrome 在 `390×844` 和 `440×956` 两档实测
   `document.documentElement.scrollWidth <= window.innerWidth`，**且打开选择器面板后仍为 0**
   （Alma 已有可复用的 CDP 脚本骨架：复用
   `/Users/mt16/alma/worktrees/dizical/report-stage-print-opt/scripts/e2e/practice_dsh_e2e.py`
   的 `WS` 类实现 —— 注意客户端帧**必须加 mask**，否则服务端不回帧）
2. **桌面端不回退**：`1440×900` 下三个 Tab 都在，表格视图正常
3. **全量 pytest 零新增失败**：基线 **1434 passed / 8 skipped / 6 failed**
   （那 6 个是既有问题：achievements 表、stage 17 数据漂移、practice-dsh 布局断言；
    失败集合**不得新增**，别去修那 6 个）
4. **PDF 侧不受影响**：`python -m src.kid_app.export_stage_pdf --self-check` 仍全绿
5. 跑全量前若 `data/dizi.db` 不是 1.6MB 完整版，先
   `cp /Users/mt16/dev/dizical/data/dizi.db data/dizi.db`

## 纪律
- 只做 Phase 3 范围。不动 practice-dsh、不改表结构、不改接口（除非确有必要，先问）
- 不 push 不开 PR；**本地 commit**（建议拆 2 个：① 视图分流+按天视图 ② 页眉/占比条/老师要求）
- 拿不准的点写进回报等 agy 裁定，不要自己拍板
- 提交后把改了什么 / CDP 实测数字 / pytest 数字+失败用例名列表回屏
