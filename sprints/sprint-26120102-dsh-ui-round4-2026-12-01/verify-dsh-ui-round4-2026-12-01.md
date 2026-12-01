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
    --report /private/tmp/dsh-r4/e2e-r4.json > /private/tmp/dsh-r4/e2e-r4.log
$ grep -c "\[PASS\]" …/e2e-r4.log   → 33
$ grep -c "\[FAIL\]" …/e2e-r4.log   → 0
ALL PASS
```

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
