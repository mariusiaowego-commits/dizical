---
type: sprint
id: "26120101"
status: 进行中
branch: feat/practice-dsh-ui-round3
version: v3.59
date: 2026-12-01
---

# TECH SPEC · 练习助手 NEW 第三轮（v3.59）

## 1. 冷银屏（`src/kid_app/templates/practice-dsh.html:9978` 起）

`.panel` 新增 5 个局部变量，只影响屏幕，不动机壳 token：

```
--screen-hi:#FCFDFF; --screen-mid:#E9EDF2; --screen-lo:#D2D9E2;
--screen-well:rgba(70,92,118,.34); --screen-gloss:rgba(255,255,255,.95);
```

背景 = 顶部一道白光（30% 处收透）+ 冷银三段渐变；底部叠 `inset 0 16px 22px -18px --screen-well` 压一道内阴影。

**冷银只属于默认浅银皮肤**，其余四套按自己的纸温覆盖（`data-skin` 由 `__diziThemeApply` 写进每个文档，
包括模块 iframe）：

| 皮肤 | hi / mid / lo | well | gloss |
|------|---------------|------|-------|
| light | `#FCFDFF / #E9EDF2 / #D2D9E2` | `rgba(70,92,118,.34)` | `.95` |
| ink | `#2A3138 / #1F262D / #12171C` | `rgba(0,0,0,.80)` | `.10` |
| warm | `#FFFBF3 / #F2E3CD / #DCC7A9` | `rgba(90,62,40,.30)` | `.92` |
| night | `#2A231D / #1E1814 / #12100E` | `rgba(0,0,0,.75)` | `.08` |
| plop | `#FFFDF7 / #F1E9D3 / #DFD3B4` | `rgba(70,60,30,.28)` | `.90` |

不覆盖会出事：夜读的读数色是 `#F3E6D4`，套在浅银屏上等于隐形；暖纸/手绘也会丢掉纸温。

**为什么改**：v3.25（`d7f9f6c`）把 `background: var(--dash-panel)`（#1C1E21）换成
`#FFFDFB→#F4EFEB→#D5D8DE`，与 `--dash-page:#FFF8F0` 撞色，dad 反馈「一点也不拟物」。

## 2. 露出条（折耳 + 合并胶囊）

DOM（画布文档内）：

```
.pk-card-exposed-bar
  button.pk-fold-tab#pkFoldTab > span#pkFoldSession     ← 只放 session
  .pk-np-pill#pkNpPill
    .pk-np-seg.is-tempo#pkNpBpm      （♩ 60，点开速度弹窗）
    .pk-np-div
    .pk-np-seg.is-swap#pkExposedHint （换一首 / 选一首）
    .pk-np-seg.is-arrow#pkRunArrow   （仅计时态）
```

- 准备态：`padding:28px 12px 20px`，顶部 28px = 折耳 26px + 2px 缝；折耳 `max-width:64%`、
  `font-size:13.5px`、`text-overflow:ellipsis`；`data-empty="1"` 时降为灰字 `选一段`。
- 计时态：`padding: 0 12px !important`（横屏档的 28/20 带 `!important`，这里必须同级覆盖），
  折耳与 tags 隐藏，胶囊压到 24px 高，右段换箭头。
- 点击委托：`#pkFoldTab` → `openFolio()`；`.pk-np-seg[data-act]`：`tempo`→`openTempoModal(bpm, note)`、
  `swap`→`openFolio()`、其余→`toggleCardOverlay()`。

## 3. `.pk-exposed-tags`

`height:24px; margin-top:8px; overflow-x:auto`，隐藏滚动条 + `scroll-snap`，
右侧 `mask` 渐隐（86%→18%）提示可滑。`.pk-exposed-tag` 去掉 `max-width:33%`，
改 `flex:0 0 auto; max-width:160px` —— 备选变多后靠横滑，不再压成蚁字。

## 4. session 高频排序

后端：

- `src/practice.py:session_usage_index(days=180)`：读 `daily_practices.behavior_log`，
  `_session_name_from_log()` 剥掉落库时带的 `♪=110` 尾巴，按 `item_id` 聚合 content 频次；
  count 降序，同频按最后练习日降序。
- `src/kid_app/app.py:2264` `GET /api/practice/session-usage?days=180`，days 夹 7–730。

前端：`SESSION_USAGE` / `loadSessionUsage()`（DOMContentLoaded 拉一次）/
`orderSessionTags(itemId, names, activeName, limit=8)`：按频次排，当前段永远置顶，最多 8 个。

接口契约见 `API-CHANGELOG.md` 2026-12-01 条目（🟡 部分兼容，minip 不调用）。

## 5. 六套扬声孔

顶栏 `#czGrille` 六个按钮（a 沉头 / b 同心 / c 蜂窝 / d 金属网 / e 声波柱 / f 呼吸），
`localStorage.dizical_grille` 记忆。`#dash[data-grille="…"]` 六组 CSS 改
`.grille-6x8` 网格尺寸与 `.hole` 形状/阴影；C 奇数行 `margin-left:3.5px` 错位，D 隐孔改容器自绘，E 列条。

`applyGrilleLevel()`（电平 → 孔亮度）按风格分派：b 按离中心距离做同心涟漪、e 按柱高、
f 斜向呼吸、d 整块 brightness、a/c 仍走自下而上阈值。`resetHole()` 负责还原。

## 6. 版本

`DSH_VERSION` v3.58 → v3.59，`tests/test_practice_dsh_popout_data.py::test_version_is_v359` 同步。
