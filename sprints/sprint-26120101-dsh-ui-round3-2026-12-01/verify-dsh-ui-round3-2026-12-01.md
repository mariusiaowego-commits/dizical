---
type: sprint
id: "26120101"
status: 进行中
branch: feat/practice-dsh-ui-round3
version: v3.59
date: 2026-12-01
---

# VERIFY · 练习助手 NEW 第三轮（v3.59）

环境：临时预览 `8798`（`/private/tmp/dizical-ui/serve2.py`，独立 DB `/private/tmp/dizical-ui/dizi.db`，
auth stub），headless Chrome CDP `9223`，浅银皮肤（`localStorage.dizical_theme=light`）。
生产 `8765` 未重启（PID 92440，旧代码）。

## 一、命令与输出

### 单测

```
$ /usr/local/bin/python3 -m pytest tests/test_practice_dsh.py tests/test_practice_dsh_save.py \
    tests/test_practice_dsh_popout_data.py tests/test_practice_sessions.py -p no:cacheprovider -q
74 passed, 5 warnings in 1.19s
```

### 端测（三视口 1133×744 / 744×1133 / 440×956）

```
$ /usr/local/bin/python3 scripts/e2e/practice_dsh_e2e.py --base http://127.0.0.1:8798 --cdp 9223
$ grep -c "\[PASS\]" /private/tmp/dsh-r3/e2e-r3.log   → 33
$ grep -c "\[FAIL\]" /private/tmp/dsh-r3/e2e-r3.log   → 0
ALL PASS
```

### 内联脚本语法

```
$ /usr/local/bin/python3 /private/tmp/dizical-ui/extract_scripts.py && for f in …/js/block*.js; do node --check "$f"; done
blocks 14
node_check_failures=0
```

## 二、UI 实测（computed-style / DOM，注明视口）

| 视口 | 准备态 tags bottomGap | 准备态露出条 | 计时态露出条 | 读数对比度 |
|------|----------------------|--------------|--------------|-----------|
| 1133×744 | 26.0px（h24，3 个） | 118px，clipped=false | 46px，clipped=false | 9.34:1 |
| 744×1133 | 41.5px（h24，3 个） | 149px，clipped=false | 77px，clipped=false | 9.34:1 |
| 440×956 | 22.5px（h24，3 个） | 111px，clipped=false | 39px，clipped=false | 9.34:1 |

折耳实测（选中「吸气长音」→ session「八度练习」）：

```
744  prep foldBox {t:51,b:77,h:26}   fold="八度练习"  bar {t:51,b:200,h:149}  tags {t:134.5,b:158.5,h:24}
1133 prep foldBox {t:53,b:79,h:26}   fold="八度练习"  bar {t:53,b:171,h:118}  tags {t:121,b:145,h:24}
440  prep foldBox {t:118,b:144,h:26} fold="八度练习"  bar {t:118,b:229,h:111} tags {t:182.5,b:206.5,h:24}
计时态三档 foldBox {h:0}（隐藏）、tags {h:0}（隐藏）、胶囊右段变箭头
```

胶囊：`#pkNpBpm` = `♩ 60`，`#pkExposedHint` = `换一首`；选空态时折耳 `data-empty=1`、
文案 `选一段`（`sessionDisplayText()` 兜底 `--`，`#dashSessionText` 加 `data-empty`）。

缩略图对齐（744）：`cover {t:168.3,h:66}` / `digits {t:168.3,h:66}`；440：`{t:132.2,h:66}` 两侧一致。

截图：`/private/tmp/dsh-r3/final-{744,1133,440}-{prep,run}.png`
（冷银屏浅色）、`/private/tmp/dsh-r3/grille-six.png`（六套孔阵拼图）。

### 五套皮肤读数对比度（744×1133，`/private/tmp/dizical-ui/skins_r3.py`）

```
light  读数 rgb(44,62,80)  vs --screen-mid rgb(233,237,242)  9.34:1
ink    读数 rgb(222,215,205) vs rgb(31,38,45)               10.71:1
warm   读数 rgb(63,42,34)   vs rgb(242,227,205)             10.63:1
night  读数 rgb(243,230,212) vs rgb(30,24,20)               14.28:1
plop   读数 rgb(40,72,216)  vs rgb(241,233,211)              5.76:1
```

截图：`/private/tmp/dsh-r3/skin-{light,ink,warm,night,plop}-744.png`。

## 三、可复算数字

- 单测 74：`pytest … -q | tail -1`。
- 端测 33/0：`grep -c "\[PASS\]" /private/tmp/dsh-r3/e2e-r3.log`。
- 对比度 9.34 = 读数 `rgb(44,62,80)` 对 `--screen-mid #E9EDF2` 的 WCAG 比值；
  端测脚本 `scripts/e2e/practice_dsh_e2e.py` 的 `toRgb` + `lum` 直接算，可复跑。
- 六套孔阵：`/private/tmp/dsh-r3/g-{a..f}.png`，切换后 `window.__errs` 为空。

## 四、failed / skipped

- **failed**：无（本轮最后一次全量端测 33/33）。
- **skipped**：
  - iPad Safari 真机未验（只有 headless Chrome 三视口）。
  - designrepo `dizicute` 补 `--screen-*` token 未做（`~/dev/designrepo` 当前不在本机）；
    新色值暂留在模板局部变量，待 designrepo 恢复后回填并同步 DESIGN.md。
  - CloudRun 部署回归未跑（等 merge 后执行）。

## 五、过程中修掉的三个真问题

1. **端测对比度假阴性**：原先背景取祖先 inline `--dash-surface-soft`，深墨皮肤下那条 inline
   仍是浅色，读数（#DED7CD）被算成 1.41。改为取 `.panel` 的 `--screen-mid` 实色并做 hex→rgb 转换。
   改后浅银 9.34、深墨 10.8 档正常。
2. **皮肤残留污染验收**：预览浏览器 localStorage 存着上一轮的 `ink`，重跑前先清
   `dizical_skin`、把 `dizical_theme` 设回 `light`，否则截图与量值都不代表默认态。
3. **冷银屏漏了非浅银皮肤**：第一版把 `--screen-*` 只写在 `.panel` 与 `ink` 上，夜读沿用浅银屏
   → 读数 `#F3E6D4` 落在亮屏上等于隐形（暖纸/手绘也丢纸温）。已按皮肤各补一组，
   五套实测 5.76–14.28:1 见上表。

## 六、独立审计处置（只读子 agent，基线 `79faa2d..36d4960`）

结论 `APPROVE WITH NITS`，无功能/数据/契约级缺陷。逐条处置：

| 审计项 | 处置 | 证据 |
|--------|------|------|
| P2 浅银屏底 11px 灰字 4.04:1 | **修**：`.panel` 内 `--dash-panel-dim` 压到 `#555`（暖纸 `#5A4334`、手绘 `#3B4A92`；深墨/夜读保持浅色） | 屏底实测 `rgb(85,85,85)` on `--screen-lo #D2D9E2` = **5.24:1**（原 4.04） |
| P2 夜读刻度尺 past 段不可见 | **parked**：`ruler-production.css` 只有 `ink` 覆盖，属既有缺口；本轮未改共享刻度尺 CSS | 登记为遗留项，另开 sprint |
| P2 刻度尺 future 段全皮肤透明 | **parked**：`--pk-ruler-tick-*` 定义在画布模板、消费在 A 模块 iframe，跨文档丢失；v3.58 遗留 | 同上，另开 sprint |
| P2 孔阵切到 d 留上一套内联残留 | **修**：`applyGrilleLevel` 记 `lastGrilleStyle`，换套先 `resetHole()` + 清容器 filter；`setGrille()` 调 `__grilleRefresh()` | e→d 实测 `inlineOpacity 0 / inlineBg 0 / inlineShadow 0`，容器 `brightness(1.28)` |
| P3 440 档 b/c/e 孔阵越界 | **修**：c 列宽 6.5px + 右留半格错位量；窄档（44px 盒）`--grille-stagger:0`；E 行高 9→8px | 三视口六套孔阵真实包围盒越界 ≤0；f 的 1.1px 是 `scale()` 动画本身 |
| P3 折耳 `data-state` 死代码 | **删**：连同不再使用的 `isPaused` 计算 | — |
| P3 测试断言死 class | **改**：`test_run_state_keeps_prep_ticket_width` 断言 `#pkFoldTab` / `#pkNpPill` / `data-act="tempo|swap"`；删 `.pk-exposed-chip`、`.pk-exposed-expand-hint` 死 CSS | `pytest` 74 passed |

审计另指出：`session-usage` 只对上 47/215 个历史 `(item,name)`（自由输入内容本来不在备选里）、
括号形式 `（♩=65）` 的尾巴未剥 —— 后者记为后续小修，不影响本轮排序生效。
