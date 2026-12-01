---
type: sprint
id: "26120102"
status: 进行中
branch: feat/practice-dsh-ui-round4
version: v3.60
date: 2026-12-01
---

# TECH-SPEC · 练习助手 UI 第四轮（v3.60）

全部改动在 `src/kid_app/templates/practice-dsh.html`（画布 tpl-canvas + 仪表盘 tpl-A 两份文档）。

## 1. 选段入口搬进屏幕

DOM（tpl-A `.panel-main` 内，绝对定位、不参与 grid）：

```html
<div class="dash-session-chips" id="dashSessionChips" role="group" aria-label="本次练习段落" hidden></div>
```

```css
.dash-session-chips { position:absolute; left:0; right:0; top:-36px; height:30px;
  display:flex; gap:8px; overflow-x:auto; z-index:6; mask-image: linear-gradient(90deg,#000 90%,…); }
.dash-session-chip { height:30px; padding:0 13px; border-radius:999px; font-size:var(--dash-chip-size); }
.dash-session-chip.is-active { background:var(--dash-accent-wash); border-color:var(--dash-vermilion-line); }
.dash-session-chip.is-quick { border-style:dashed; }
```

**为什么是 `top:-36px`**：卡槽下沿到 `.panel-main` 顶边的距离在三档视口里恒定 44px
（440：229→273.2；744：199→242.3；1133：170→215.3）。30px 高的 chips 放进去，
距卡底 7–9px、距封面 6px。

**为什么不放面板底部**：440/744 的 `.panel-foot` 上方只有 37px 空档，744 档旋钮弧顶会压上来，
实测把「吹高音6」遮掉。

渲染走画布：`syncRunRailCard()` 里 `paintDashSessionChips(aDoc, isRun)`。

- 有科目：`orderSessionTags(itemId, content_options, active, 8)`（v3.59 的高频排序）→ 当前段置顶 + 高亮。
- 没科目：`quickPickItems()` 三个常练科目，虚线胶囊，点一下 `selectItem()`。
- 计时态：整行 `hidden`（练习中不许换段）。
- 签名比对（`box.dataset.sig`）避免每次 sync 重建 DOM，滑动位置不被打回。

## 2. 卡面只留科目

删 `#pkFoldTab` / `#pkNpBpm` / `#pkNpDiv` / `#pkExposedTags` 及其 CSS/JS；
`padding: 28px 12px 20px` → `12px 14px`；`.pk-np-top` 26→30px；胶囊 26→30px；
标题 token `clamp(20px,3.6cqw,23px)`，≤600 档 21px。

## 3. 速度徽标

删 `<span class="bpm-unit">BPM</span>` 与 `.bpm-unit` 规则；
`#bpmRead` 15→19px（feed 20 / expand 19 / ≤420 17.5），`::before`（速度）8.5→10.5px。

## 4. `+/−` 圆钮

`.round` 在 tpl-A 的 iframe 文档里消费 `var(--pk-key-*)`，但 token 只写在 tpl-canvas 的 `:root`。
iframe 不共享变量文档 → 渐变/描边/字色全部失效，按钮退化成两枚纯字符。
修法：把 `--pk-key-*`（11 个）与 `--pk-ruler-tick-major/minor-future` 原样补进 tpl-A `:root`。
同批把 ruler 未来刻度变量一起补齐（同一类失效）。

## 5. 缩略图下的 session 名

`.dash-session` 13→15px、`.dash-session-k` 9.5→10.5px、空态占位 12→14px。

## 版本

`DSH_VERSION` `v3.59` → `v3.60`；`tests/test_practice_dsh_popout_data.py::test_version_is_v360`。
