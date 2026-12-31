你是本 sprint 的**独立异构审计方**（agy Neon High），本次做 **Stage 2 终审**（T3 两阶段审计的第二阶段）。

## 审计对象：整个 sprint（不是只 Phase 3）
worktree: /Users/mt16/alma/worktrees/dizical/report-stage-print-opt
分支 feat/report-stage-print-opt
**被审范围**: `59bee28~1..0cefff7`（10 个 commit，46 文件，+13769/-1263）
base 是 main `e15abe8`

commit 清单（新→旧）：
```
0cefff7 feat: Phase 3 手机端零横滑 + 老师审阅视图升级   ← **本次新增, 未审过**
f2a8a46 fix : 清零 agy Stage 1 审计的 P0/P1/P2          ← Stage 1 整改, 你审过 Stage 1
df59c68 fix : 修跨事件循环信号量 + 并发测试死锁 + 日期列宽
12b030f feat: Phase 2 服务端 Typst 矢量 PDF + 退役 hermes
778d47c chore: 字体资产 (方案D)
9ac92f1 docs : 字体与环境前置实测记录
bfc38f6 fix : 阶段触发器与练习日按钮不折行
71d6ee8 fix : 补 Phase 1 顶栏缺失的 CSS
5cfa1a5 feat: Phase 1 阶段选择器 + /stages 轻量聚合
59bee28 fix : Phase 0 print-color-adjust + 消空白第 2 页 + stage_order float
```

## ⚠️ 重要：Phase 3 的归属（请重点审这部分）
Phase 3 **不是 hermes 写完的**——hermes（w6M:p3，tq-s-select）做了一半停在反复读代码上，
**剩下的工作由 Alma（主会话）接手补完并提交**。具体：
- hermes 写的: 视口分流骨架（VIEW_SUBJECT/VIEW_DAY/VIEW_TABLE、isMobileLayout、
  preferredView/viewMode 分离、手机端降级）、占比条 CSS、按天视图 CSS、老师要求折叠 CSS
- **Alma 补完的**: `renderBodyDay`（按天视图渲染）、占比条渲染进 renderHeader、
  老师要求折叠栏渲染、`bindAssignFold()`、三个 view Tab 的点击绑定（原代码还绑着已改名的
  viewGroup → 会 JS 报错）、setViewMode 支持三态、view=day 的后端映射、修 e2e 脚本断言
→ **Alma 是「自己写代码再自己送审」**，请你以最严格标准审这部分，不要因为 Alma 是
  流程编排者就放松。

## 你的前置材料
- `docs/report-stage-print-opt/04-final-plan-after-review.md`（你签的定稿，§4 方案 A-Strict）
- `docs/report-stage-print-opt/05-decision-ruling.md`（Phase 1 拍板裁定）
- `docs/report-stage-print-opt/07-phase2-implementation-ruling.md`（Phase 2 实施指令）
- `docs/report-stage-print-opt/08-phase2-audit-stage1.md`（**你的 Stage 1 审计报告**，
  本次要逐条确认 P0/P1/P2 是否真清零）
- `docs/report-stage-print-opt/09-phase3-task-brief.md`（Phase 3 任务书）

## Alma 已做的实测（请独立复核，不要照抄）
```
CDP e2e (scripts/e2e/stage_print_mobile_e2e.py, Stage 18, 4 视口 × 8 判据):
  390x844  : 8/8 PASS — scrollWidth 390 == innerWidth 390（打开选择器面板后仍 0）
  440x956  : 8/8 PASS — scrollWidth 440 == innerWidth 440
  768x1024 : 8/8 PASS
  1440x900 : 8/8 PASS
全量 pytest: 1434 passed / 8 skipped / 6 failed（失败集合与 main 基线逐条一致, 零回归）
--self-check: 三模板编译通过, 零缺字
```

## 请重点审这些

### A. Phase 3（未审过，最优先）
1. **Zero-hscroll 是否真的成立**：自己跑 e2e 或自己写探针验证。
   注意 `offenders` 里出现过 `.sp-month-tab`（right 422.9 > 390）——那是**阶段选择器面板
   内的月份快筛条**，面板是 fixed 定位且内部可滚，不影响 documentElement.scrollWidth。
   请确认这是否真的无害（不是「测不到」而是「真的不撑宽」）。
2. **`renderBodyDay` 的 HTML 正确性**：类名与 CSS 是否匹配（`.day-list`/`.day-card`/
   `.day-banner`/`.day-subject`/`.day-sess`）、转义是否到位（`esc()`）、
   空数据/无 session 的兜底。
3. **隐藏表格 Tab 的实现**：CSS `display:none` + `aria-hidden` + `tabindex=-1` 三件套
   是否齐；无障碍树里是否真的不出现；`768px` 断点边界是否有 767/768 的 off-by-one。
4. **`preferredView` vs `viewMode` 分离**：手机端降级是否真的不覆盖用户偏好；
   切回桌面端是否恢复；`?view=table` 在手机端的降级+提示是否生效。
5. **老师要求折叠栏**：字段读的是 `assignment_items` 的哪些 key
   （`item` / `requirements` / `requirement` / `metronome`）——与后端真实返回是否一致？
   参考 `src/kid_app/app.py` 的 `_build_stage_detail_payload` 里 assign_items 的构造。
6. **占比条**：颜色与 Typst `_common.typ` 的 palette 是否一致；`totalMin` 为 0 时是否安全。
7. **文档/测试同步**：`tests/test_stage_print_pdf.py` 是否有断言因文案改动失效。
8. **e2e 脚本本身**：Alma 改了它的判定（class 名 `.item-block`/`.day-card`、
   Tab 断言改成分手机端/桌面端、桌面端先查 subject 再切 table）。
   这些改动**是修 bug 还是在迁就实现**？请独立判断。

### B. Stage 1 的 P0/P1/P2 是否真清零（逐条复核）
对照 `08-phase2-audit-stage1.md` 的清单：
- P0-1 setup-page 作用域（A3 横排现在对吗？请自己验 MediaBox）
- P1-1 reps_total + tempo_note
- P1-2 并发测试跨秒 Flaky
- P1-3 cmap 降级返回 None
- P1-4 weakref 信号量
- P1-5 微信兜底
- P2-1 self-check 冷僻汉字 / P2-2 负序截止日 / P2-3 桌面 target=_blank

### C. 整个 sprint 的收口
9. **回归**：`59bee28~1..0cefff7` 是否引入任何 main 上没有的新失败。
10. **越界**：有没有动到 sprint 范围外的东西（practice-dsh、表结构、月报模板、
    `report_artifacts` 表等）。`git diff --stat` 里的文件是否都在预期内。
11. **退役彻底性**：`git grep -n "stage-image\|image_extractor\|stage_academic" src/` == 0。
12. **Dockerfile 与实际依赖**：`typst==0.15.2` 在 requirements.txt；
    `RUN python -m src.kid_app.export_stage_pdf --self-check` 位置正确；
    `assets/fonts/` 会被 COPY 进镜像（`.tcbignore` 是否排除它）。
13. **文档一致性**：PLAN（Vault 里 `sprint-26123003-report-stage-print-opt`）与实际
    实现是否有口径漂移（比如 view 命名、页数红线、字体方案）。

## 交付：`docs/report-stage-print-opt/10-phase3-stage2-audit.md`
1. **Verdict**: PASS / PASS_WITH_NOTES / FAIL + P0/P1/P2 清单（每条带 文件:行号 + 实证）
2. 逐条回答上面 13 点
3. 若 FAIL，给出**精确到文件与改法**的整改清单
4. **pstack 收口结论**（供 Vault `pstack-report.md` 使用）：
   - 两阶段审计结论汇总（Stage 1 FAIL → 整改 → Stage 2 结论）
   - 是否可以进入 PR / merge
   - 需要 dad 知情的事项

## 纪律
- 独立审计：Alma 自己写的 Phase 3 代码要按最严标准审；不要因为流程就放松。
- 可读代码、跑命令、跑测试、跑 CDP（8912 服务与 9225 CDP 还在；
  cookie 在 `/tmp/diz-phase3-cookie.txt`）。
- **只读不改**：不要改 `src/`、不要改 01–09 文档、不要改 Vault。你只写 10 号文档。
- 做完把 verdict 与 P0/P1 要点回屏。
