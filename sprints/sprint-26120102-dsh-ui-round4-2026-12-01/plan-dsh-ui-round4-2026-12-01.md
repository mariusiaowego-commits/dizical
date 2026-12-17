---
type: sprint
id: "26120102"
status: 进行中
branch: feat/practice-dsh-ui-round4
version: v3.60
date: 2026-12-01
---

# PLAN · 练习助手 UI 第四轮

## 风险分级

改动 +198 / −301（4 文件），动的是模板结构与选择器落点 → 按「全量五类」写文档。
不涉 schema / 公开 API / provider 链 / 新依赖。

## 步骤

1. 读 STATUS + round3 verify，确认 v3.59 结构（折耳 + 合并胶囊 + tags 行在卡面）。
2. 卡面减法：删折耳、tempo 段、竖隔断、tags 行；剩科目 + 换一首 + 箭头。
3. 选段入口搬家：tpl-A `.panel-main` 内加 `#dashSessionChips`，`top:-36px` 落在卡槽下沿与封面之间；
   先试过面板底部空档（`bottom:30px`），744 档与旋钮弧顶相撞，弃用。
4. 速度徽标：删 `.bpm-unit`，抬 `#bpmRead` 与 `::before`。
5. `+/−` 回归：把 `--pk-key-*` / `--pk-ruler-tick-*` 补进 tpl-A `:root`。
6. 三视口实测（1133×744 / 744×1133 / 440×956）+ 深墨皮肤目检；单测 + `node --check` + 端测。
7. 文档 → PR → 独立 audit → 等 dad 当轮授权再 merge。

## 分工

本轮由 orchestrator 单线完成（5 条都是同一张卡片的几何与 DOM，拆给 worker 反而要对齐同一份像素账）。
worker 自报不采信：所有数字都是本机 CDP 实测。

## 回滚

纯前端模板 + 两个测试文件；回滚 = revert 单 PR。无数据迁移、无 API 变更。
