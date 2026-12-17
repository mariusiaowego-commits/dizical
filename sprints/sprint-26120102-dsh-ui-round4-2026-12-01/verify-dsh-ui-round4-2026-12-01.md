---
type: sprint
id: "26120102"
status: 进行中
branch: feat/practice-dsh-ui-round4
version: v3.60
date: 2026-12-01
---

# VERIFY · 练习助手 NEW 第四轮（v3.60）

环境：临时预览 `8798`（`/private/tmp/dizical-ui/serve2.py`，独立 DB，auth stub），
headless Chrome CDP `9223`，浅银 + 深墨各目检一次。
生产 `8765` 未重启（PID 92440，旧代码）。

## 一、命令与输出

### 单测

```
$ /usr/local/bin/python3 -m pytest tests/test_practice_dsh.py tests/test_practice_dsh_save.py \
    tests/test_practice_dsh_popout_data.py tests/test_practice_sessions.py -p no:cacheprovider -q
74 passed, 5 warnings in 1.25s
```

### 内联脚本语法

```
$ python3 - <<'PY'   # 提取 practice-dsh.html 的 <script> 块逐个 node --check
script blocks: 14
bad: 0
```

### 端测

```
$ /usr/local/bin/python3 scripts/e2e/practice_dsh_e2e.py --base http://127.0.0.1:8798 --cdp 9223 \
    --report /private/tmp/dsh-r4/e2e-r4d.json > /private/tmp/dsh-r4/e2e-r4d.log
$ grep -c "\[PASS\]" …/e2e-r4d.log   → 33
$ grep -c "\[FAIL\]" …/e2e-r4d.log   → 0
ALL PASS
```

### 全量 `pytest tests/`

```
6 failed, 1286 passed, 8 skipped in 53.52s
失败项：test_achievements_card_no / test_badge_store_p1(×4) / test_calc_seasonal_count
```

这些模块本 PR 一行未动（diff 只含 `practice-dsh.html`、两个 practice-dsh 测试、e2e、sprint 文档），
审计独立跑出的是另一个 9 failed 集合 → 判为既有/环境相关，**未归因于本 PR**，也未修。

## 一之二、独立审计复检后的加固（3 条）

只读子 agent 给 `APPROVE WITH NITS`，其中两条 QA 证据问题已在本轮修掉：

1. **`--dash-chip-size` 跨文档失效（P2）**：token 原来只写在 `tpl-canvas` 的 `:root`，
   chips 在 `tpl-A` 里消费 → `var()` 无效、回落继承的 16px（设计值 440/1133 是 15px）。
   已把声明挪进 `tpl-A :root` + tpl-A 内 601–1023 媒体查询。实测 15 / 16 / 15px（440 / 744 / 1133）。
2. **「无 JS 错误」断言恒真（P2）**：原脚本读 `window.__errs`，全仓库无人赋值 → 6 条 PASS 是空的。
   改为收 CDP `Runtime.exceptionThrown`（跨 iframe 也收得到，且不受模块 iframe 重建影响）。
   负控：页面干净时报 `[]`；注入 `setTimeout(()=>{throw new Error('negctl-e2e')},0)` 后报
   `["Error: negctl-e2e"]`；再跑全量 → 33 PASS / 0 FAIL。
3. **chips 判据只测几何恒等式（P3）**：新增 `gapBar`（chips 顶 − 卡槽露出条底，换算到同一坐标系），
   三档实测 8.3 / 6.3 / 8.2px；把 chips 强行下移后 `gapMain` 变 −90 → 断言会红。

## 二、UI 实测（iframe + 画布坐标，单位 px）

| 视口 | chips | 卡底 | main 顶 | 卡底→chips | chips→main |
|------|-------|------|---------|-----------|------------|
| 440×956 | 237.2→267.2 (h30) | 229.0 | 273.2 | 8.2 | 6.0 |
| 744×1133 | 206.3→236.3 (h30) | 199.0 | 242.3 | 7.3 | 6.0 |
| 1133×744 | 179.3→209.3 (h30) | 170.0 | 215.3 | 9.3 | 6.0 |

端测同口径（A 文档坐标，`gapMain` 为 chips 底到 `.panel-main` 顶）：

```
1133x744 {'t': 99.3, 'b': 129.3, 'count': 3, 'gapTop': 86.3, 'gapMain': 6}
744x1133 {'t': 128.3, 'b': 158.3, 'count': 3, 'gapTop': 115.3, 'gapMain': 6}
440x956  {'t': 92.2, 'b': 122.2, 'count': 3, 'gapTop': 79.2, 'gapMain': 6}
```

### `+/−` 圆钮（440，computed）

```
minus: { w: 58px, bg: linear-gradient(rgb(42, 48, 54) 0%, …),
         border: rgba(255, 255, 255, 0.16), color: rgb(255, 248, 240) }
```

### 速度徽标

```
bpmUnit: false        # .bpm-unit 已删
#bpmRead: 20px        # feed 档；expand 19px；≤420 17.5px
```

### 卡面

```
#pkCcgName font-size: 21px     # 440 档
露出条 clipped=false：准备态 111 / 149 / 118，计时态 39 / 77 / 46
```

### 点 chip 换段（440）

```
before: labels ["八度练习","正常长音练习","吹高音6"]  active ["八度练习"]
click : 正常长音练习
after : labels ["正常长音练习","八度练习","吹高音6"]  active ["正常长音练习"]
        #dashSessionText = "正常长音练习"
```

## 三、可复算

- chips 三档 `gapMain` 均 6px = `top:-36px + h30 + 6` 的固定关系，不依赖视口。
- 端测 33 = 3 视口 × 11 项；失败数用 `grep -c "\[FAIL\]"` 复算。
- 圆钮 58px 来自 `.round { width:58px }`，不是本轮新增数值。

## 四、failed / skipped

- failed：无。
- skipped：iPad Safari 真机（本机只有 Chromium）；旧练习助手页回归（本轮未触碰）。
- 未做：扬声孔样式（dad 本轮只问「改了吗」，答复见 PR 描述）。
