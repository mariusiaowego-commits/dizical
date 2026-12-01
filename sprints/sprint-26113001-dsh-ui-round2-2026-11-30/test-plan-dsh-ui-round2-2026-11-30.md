---
type: sprint
id: "26113001"
status: 进行中
branch: practice-frontend
version: v3.58
date: 2026-11-30
---

# TEST-PLAN · 练习助手 UI 第二轮

## 视口矩阵
| 视口 | 用途 | 要点 |
|------|------|------|
| 744×1133（iPad mini 竖） | 主战场 | 字号抬档 + 无纵向溢出 |
| 1133×744（iPad mini 横） | 组合卡 | 首卡不被裁、露出条不裁 |
| 440×956（iPhone） | 手机档 | 不能吃 744 的字号，也不能更小 |

## 断言
1. 字号：A 卡 `#bpmRead` ≥17（竖）/≥16（横）；NP 标题 ≥19（竖）/≥16（手机）。
2. 溢出：露出条与页面 `scrollHeight == clientHeight`；标签行 `scrollWidth <= clientWidth`。
3. 刻度尺：`.ruler-wrap` computed `margin-block-start = 12px`。
4. 展开卡：`scrollHeight == clientHeight`，老师提醒 `reqClipped == false`。
5. 封面：1034→`tech_chang_yin_v1`，1352→`rep_chun_geng_qu_v1`。
6. 组合：5 卡 `scrollLeft=0` 且 A `left≈16`；7 卡恰为 A/R/Q/T。
7. 主题：四套 `--dash-page` 分别 `#FFF8F0 / #1C2127 / #F6E6D0 / #161311`。
8. 默认 tab：`/practice` 无参 → 「练习助手」。
9. 速度：选 1352 后 A 卡读数等于该 session 的 bpm（合并后口径来自 `content_options`）。

## 回归
- `pytest tests/test_practice_dsh*.py`（含 main 新增用例）全绿。
- 内联 JS 13 段 `node --check` 全过。
- 全量 `pytest tests/` 的既有失败需在干净 HEAD 复现（见 verify）。
