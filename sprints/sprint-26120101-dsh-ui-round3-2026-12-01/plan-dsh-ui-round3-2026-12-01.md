---
type: sprint
id: "26120101"
status: 进行中
branch: feat/practice-dsh-ui-round3
version: v3.59
date: 2026-12-01
---

# PLAN · 练习助手 UI 第三轮

## 风险分级

改动 +529/−100（6 文件），含后端新增只读 API → 按「全量五类」写文档。
不涉 schema / 既有 API 签名 / provider 链 / 依赖。

## 分工

| 角色 | 承担 |
|------|------|
| agy（`w5G:p1`） | 露出条布局三案与像素账（卡宽 264–314px、非标题元素吃 203–218px、标题只剩 33–49px） |
| grok（`w5G:p2`） | 六套扬声孔 demo（72/56px 双尺寸、可抄 CSS） |
| orchestrator | 合码、逐条实测、回归、文档、PR（worker 自报不采信，全部命令自己复跑） |

## 步骤

1. 读 STATUS / 上一轮 verify，确认 v3.58 结构（session 已在计时区、卡面只留科目）。
2. 冷银屏：`.panel` 抽 5 个局部变量，浅色 + 深墨各一组，不动机壳。
3. 露出条重构：折耳（绝对定位贴左上）+ 合并胶囊（tempo / swap / arrow 三段）。
4. 后端加 `session_usage_index()` + `GET /api/practice/session-usage`，前端 `orderSessionTags()`。
5. 六套孔阵：`#czGrille` 按钮 + `#dash[data-grille]` 六组 CSS + `applyGrilleLevel()` 分支。
6. 三视口实测 + 单测 + 内联脚本 `node --check`，失败项回修。
7. 文档 → PR → 独立 audit → 等 dad 授权合并。

## 回滚

纯前端 + 一个只读端点，回滚 = revert 单 PR；`session-usage` 无调用方（除本页），删端点无副作用。
