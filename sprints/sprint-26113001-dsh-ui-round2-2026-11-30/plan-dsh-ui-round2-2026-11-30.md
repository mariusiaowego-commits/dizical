---
type: sprint
id: "26113001"
status: 进行中
branch: practice-frontend
version: v3.58
date: 2026-11-30
---

# PLAN · 练习助手 UI 第二轮

## 风险分级
改动 >200 行（+523/−101）→ 按「全量五类」写文档。不涉 schema / 公开 API / provider 链 / 依赖。

## 策略
1. **先摸清 main 的进度再动手**：`origin/main` 已到 v3.57（PR #413），本分支基线是 v3.51。
   v3.52–v3.57 已做过手机档字号、Q 卡拟物重做、补充说明覆盖展开。
   → 结论：先在本分支实现，再 merge main，冲突按「谁更权威」裁决，不重做 main 已做好的部分。
2. **速度联动以 main 的结构化 session 为准**：main 从 `content_options` 解析
   `bpm/note`（`resolveSessionTempo` / `applySessionTempo(name, fromCustom)`），
   比本分支的 localStorage 记忆更权威 → 丢弃本分支记忆实现，避免双真相源。
3. **字号只动 token，不动几何**：露出条高 150/106/111 由卡槽几何算出，抬字号必须回测溢出。
4. **分工**：agy 出设计规格与文案（架构/润色），grok 出 plop-ui 评估与前端候选实现，
   orchestrator 负责合码、逐条实测、回归与收尾（worker 自报不采信）。

## 步骤
1. 读 STATUS / main 差异 → 定基线
2. 按 9 条需求逐项实现（FEED_TYPE_CSS 抬档、Now Playing 两行、ARQT、主题 token）
3. 三视口实测（440 / 744×1133 / 1133×744）
4. merge origin/main → 解冲突 → 复测
5. 测试 + node --check + 文档 + PR + 独立 audit → 等授权合并
