---
type: sprint
id: "26113001"
status: 进行中
branch: practice-frontend
version: v3.58
date: 2026-11-30
---

# TECH-SPEC · 练习助手 UI 第二轮（v3.58）

## 1. 字号体系
- 模块 iframe（A/B/D/R/Q）注入 `FEED_TYPE_CSS`（`src/kid_app/templates/practice-dsh.html:24700` 起）：
  `html.cz-feed`（竖屏 feed）与 `html.cz-expand`（横屏）两档，逐卡抬字号。
- 露出条新增三个 token：`--pk-chip-size` / `--pk-hint-size` / `--pk-tag-size`
  （`:445` 起，与 `--pk-np-*` 同组）。
- 平板档覆盖 `@media (min-width: 601px) and (max-width: 1023px)`（`:3071`）：
  标题 `clamp(17px,2.6cqw,21px)`、session 15、bpm 17、chip 11.5、hint 12、tag 13。
- 横屏档 `@media (min-width: 1024px)`（`:3086`）：露出条 `gap:3px` + 上下 padding 6px +
  标签行高 26px，消掉「两行 + 标签行」在 106px 槽高里的 4px 裁切。

## 2. BPM 显著性
- A 卡 `#bpmRead` 输出 `♩ 60`；`.metro-sound-toggle` 转胶囊并加 `::before "速度"`
  （≤420 缩到 7.5px 不越界）。
- 卡槽朱砂 BPM 胶囊：`.pk-np-bpm`（`rgba(255,87,34,.08)` + `999px` 圆角）。
- 调速弹窗 `#pkTempoContext` 显示「当前：科目 · session」。

## 3. Now Playing 两行结构
`.pk-card-exposed-bar` 内 `.pk-np-top`（chip + 科目 + BPM）/ `.pk-np-bottom`
（「本次练习」+ session + 按钮）。准备态 150px，计时态 46px 降一档。
原 `.pk-exposed-tags` 的 `flex: 1 0 100%` 在纵向 flex 条里会吃掉条高把首行顶出裁切区，
改 `flex: 0 0 auto; height: 32px`。

## 4. 刻度尺下移
`.panel-main > .ruler-wrap { margin-block-start: 12px }`（`:9980`）。
**坑**：`__CZ_CSS` 里 `html.cz-fill:not(.cz-land) .panel-main > .ruler-wrap { margin: 0 auto !important }`
（`:22141` 附近）用简写把 block-start 抹成 0 —— 必须改成
`margin-inline: auto !important; margin-block-start: 12px !important` 才生效。

## 5. 展开卡
- 去 `aspect-ratio`，改 `width: var(--cz-popup-w)`（`clamp(300px,92%,520px)`）、
  `min-height: var(--cz-popup-min-h)`、`max-height: calc(100% - 8px)`、`overflow-y:auto`。
- `@container czpopup (max-width:380px)` 让 4 格统计落 2×2。
- 封面 `syncDashCover()` 无条件 `dashCoverImg.src = getSubjectHeroImg(cur)`，弹层图同源。

## 6. 5 卡首屏
`.pk-stage-wrap.is-hscroll { justify-content: flex-start }`（宿主 CSS + `__CZ_CSS`），
`paintStageDots()` 按 `scrollWidth > clientWidth` 打类。

## 7. ARQT 四卡
`COMBO_SCHEMA['7']`：A(410) / R(330) / Q(310) / T(302)。
v3.56 起 T 是独立卡（`data-mod="T"`，`.cz-t-head/-hero/-rail/-foot`），
原「藏 T 内重复 R」规则已无匹配对象，本轮删除。

## 8. 主题 token
`window.__DIZI_THEMES`（light/ink/warm/night，`:21390` 起）+ `__diziThemeCss/Apply`
逐文档写 `--dash-*`；`ink` 的 `--cz-ink-*` 与 `.card-records-mini` 改挂 token，
消除第二份颜色真相源。

## 9. 默认 tab
`practice.html:2030` `else switchTab('dsh')`，`?tab=timer` 保留老页。

## 10. 速度跟随 session（合并后口径）
`selectItem` 里：换科目时若 `content` 不在新科目 `activeSessionList()` 内则重置为该科首段，
再走 main 的 `resolveSessionTempo(content)`；session 胶囊点击与 selector onChange 都调
`applySessionTempo(name, fromCustom)`。
