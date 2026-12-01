---
type: sprint
id: "26113001"
status: 进行中
branch: practice-frontend
version: v3.58
date: 2026-11-30
---

# PRD · 练习助手 UI 第二轮（iPad mini 可读性 + Now Playing + ARQT）

## 背景
女儿在 iPad mini（CSS 744×1133）上练习，反馈 dashboard 卡片文字偏小、BPM 不知道是什么、
不知道当前练的是「哪一科的哪一段」。展开卡被截断、5 卡首屏看不到计时卡。

## 需求（用户原话拆条）与验收标准
| # | 需求 | 验收标准（可测） |
|---|------|------------------|
| 1 | iPad mini 视口卡片文字继续放大，不影响布局 | 744×1133 下 A 卡 `#bpmRead` ≥17px、MIC ≥14px、diag ≥13px、Now Playing 标题 ≥19px；页面 `scrollHeight == clientHeight`（无溢出） |
| 2 | BPM 需明显，且和科目+session 关联 | A 卡读数形如 `♩ 60`；调速开关带「速度」前缀；卡槽有朱砂 BPM 胶囊；调速弹窗显示「当前：科目 · session」 |
| 3 | 卡片上明确标出当前科目与 session | 露出条两行：科目名（≥16px）+ BPM / 「本次练习」+ session 名 + 操作按钮 |
| 4 | 开花刻度尺整体下移一点 | `.panel-main > .ruler-wrap` computed `margin-block-start: 12px`，A 卡无溢出 |
| 5.1 | 展开卡太小被截断 | 弹窗 `scrollHeight == clientHeight`，老师提醒不裁切；宽 300–520，min-height 300 |
| 5.2 | 外层 cover-halo 图要跟科目变 | 选 1034 → `tech_chang_yin_v1.png`；选 1352 → `rep_chun_geng_qu_v1.png` |
| 6 | 5 卡时最左计时卡被裁 | 舞台 `scrollLeft=0` 时 A 卡 `left=16`（整卡可见），`is-hscroll` 生效 |
| 7 | 设计 ARQT 四卡 | 组合 7 = A + R + Q + T 四张，无重复卡 |
| 8 | 卡片元素 token 参数化 + plop-ui 判定 | 主题 token 表四套（light/ink/warm/night），逐文档注入；plop-ui 给「用/不用」明确结论 |
| 9 | 侧栏进入练习默认落到新练习助手 | `/practice` 无参 → 激活 tab「练习助手」；`?tab=timer` 仍进老计时页 |

## 非目标
- 不改后端 API、不改 schema、不动 `daily_practices` 写路径。
- 不替换现有设计系统（dizicute），不引入新依赖。
- 不改生产 8765 进程、不部署。
