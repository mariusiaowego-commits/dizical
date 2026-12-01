---
type: prd
status: 待拍板
project: dizical
date: 2026-12-01
source: ai-agent
---

# PlopUI 采用评估 —— 练习助手 NEW 要不要换成 plop-ui

## 一句话结论

**不建议整体替换（C 方案）；建议先做 A 方案（只搬 token + 字体 + 三处质感 CSS），
用现有主题开关做 A/B 对比，看女儿喜不喜欢这套手绘风，再决定要不要往 B 走。**

理由：PlopUI 是 React 19 组件库，我们是 FastAPI + Jinja + 原生 JS，没有构建链。
整体采用 = 给一个页面引入 React + 打包器，收益是外观，代价是整套前端架构。

## 它到底是什么（2026-12-01 实测）

| 项 | 事实 |
|---|---|
| 仓库 | `Snorlark/plop-ui`，MIT，57★，2026-11-19 最后提交 |
| 包 | `@plop-ui/react` 0.15.1 / `@plop-ui/tokens` 0.7.0 / `@plop-ui/fonts`（Sketchpop，SIL OFL 1.1） |
| 技术 | TypeScript + CSS Modules + turbo/pnpm monorepo，**React 19 是 peer dependency** |
| 样式来源 | `tokens.ts` → 生成 `--plop-*` CSS 变量；组件只读变量，不写字面量 |
| 设计语言 | 一支钴蓝马克笔（`#2848D8`）+ 米白纸（`#FFFDF7`）+ 手写字 Sketchpop；贴纸、摇晃线、油墨爆点 |
| 主题 | 5 种纸面（poster / mat / notebook / kraft / riso）× light/dark，靠 `PlopProvider surface=` 切换 |
| 可访问性 | 每个 fill 都带 WCAG AA 的 on-color（如 tomato 4.6:1、mustard 7.1:1） |
| 组件 | Button / Select / MultiSelect / Switch / Tabs / Tag / TicketCard / UnitCard / StickyNote / StatusTimeline / Progress / Toast / Buddy 等约 30 个 |

`TicketCard`、`UnitCard`、`StickyNote` 这几个正好对应我们练习票夹的形态，但都是 React 组件。

## 和当前栈的差距

```
我们：Jinja 模板 + 内联 <style> + 原生 JS + 手写 CSS（dizicute），无构建步骤
它：  React 19 + CSS Modules + 打包器；样式层只是 CSS 变量
```

能直接搬的只有**变量层和字体**；组件层搬不动（要 React 运行时）。

## 三条路径

### A. 只采用 token + 字体 + 质感（推荐，0.5–1 天）

- 把 `@plop-ui/tokens` 生成的 `tokens.css`（MIT，约 16KB 源）落进
  `src/kid_app/static/practice-dsh-assets/shared/plop-tokens.css`。
- 写一层映射：`--plop-*` → 现有 `--pk-* / --dash-*`，作为**第 5 套皮肤**注册进
  `window.__DIZI_THEMES`（现有 light / ink / warm / night 四套）。
- 可选搬 3 个纯 CSS 质感：手绘描边（`border-radius` 抖动 + SVG turbulence 位移）、
  贴纸投影、按压油墨反馈（`useInkBurst` 的 CSS 版）。
- 风险：低（不动 JS 结构，随时切回）；收益：能真的看到整套配色/字体效果。

### B. A + 关键组件"静态化移植"（3–5 天）

- 挑 3–5 个组件（TicketCard / Tag / Progress / StatusTimeline / Toast），
  把它们的 CSS Modules 类名去哈希、DOM 翻译成 Jinja 片段。
- 需要逐组件对 WCAG 与键盘行为负责，等于自己维护一份 fork。
- 风险：中（每个组件要和上游同步）；收益：局部真的"长成 plop"。

### C. 整体替换（不建议）

- 练习页改 React 岛屿或整页 SPA，引入 Vite/esbuild + React 19 + JSX 构建，
  Jinja 只做壳。dizical 其余页面（准备/报告/成就/配置）仍是服务端渲染，
  会形成两套前端心智模型。
- 风险：高（构建链、iframe 通信、离线/PIN、WKWebView 都要重测）；收益：视觉统一。

## 如果你选 A，具体怎么用

```bash
# 1) 取 token（只要 CSS 变量，不要 React）
npm pack @plop-ui/tokens@0.7.0
tar -xzf plop-ui-tokens-0.7.0.tgz
cp package/dist/tokens.css src/kid_app/static/practice-dsh-assets/shared/

# 2) 需要手写字体时（可选，注意体积 704K）
npm pack @plop-ui/fonts && cp package/files/*.woff2 .../shared/fonts/
```

```css
/* 映射层：只做同名同值，不改组件 token 名 */
:root[data-skin="plop"] {
  --dash-page: var(--plop-paper);
  --dash-text: var(--plop-on);
  --dash-surface-soft: var(--plop-sheet);
  --dash-vermilion: var(--plop-tomato);
  --dash-vermilion-text: var(--plop-tomato-text);
  --pk-key-hi: var(--plop-ink);
  --pk-key-lo: var(--plop-ink-text);
  --pk-key-ink: var(--plop-on-ink);
}
```

```js
// __DIZI_THEMES 里加一项 plop，侧栏皮肤开关即可来回切
window.__DIZI_THEMES.plop = { page:'#EEE7D6', text:'#2848D8', panel:'#131A35', panelText:'#FFF8E7', ... };
window.__diziThemeIds.push('plop');
```

## 需要你拍板的三点

| 问题 | 选项 |
|---|---|
| Q1 走哪条 | A（只搬 token）/ B（A + 3–5 个组件静态化）/ C（整体 React 重写） |
| Q2 字体 | Q2=1 只用系统字体近似 / Q2=2 连 Sketchpop 一起搬（+704K） |
| Q3 落地范围 | Q3=1 只练习助手 NEW / Q3=2 全站皮肤 |

## 附：token 化现状（本条需求的前半句）

练习助手 NEW 卡片当前的 token 覆盖（`261201` 实测）：

```
--pk-*   54 个  --dash-*  86 个
本轮新补：--pk-key-hi/lo/ink、--pk-key-edge(-ink)、--pk-key-inset-hi(-ink)/lo、
          --pk-key-shadow-near/far/press、--pk-ruler-tick-major/minor-future
剩余字面量：露出条 6 处 hex（4 处已是 var(...) 的 fallback）、A 卡面板 2 处 hex（本轮已收口）
```

即：**样式层的可参数化元素已基本收口到 `--pk-*` / `--dash-*` 两层**，
剩下的是 JS 里的几何常量（卡片宽度、槽高），不属于 CSS token 范畴。
