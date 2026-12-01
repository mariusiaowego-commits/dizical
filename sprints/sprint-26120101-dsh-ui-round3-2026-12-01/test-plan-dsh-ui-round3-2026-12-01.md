---
type: sprint
id: "26120101"
status: 进行中
branch: feat/practice-dsh-ui-round3
version: v3.59
date: 2026-12-01
---

# TEST PLAN · 练习助手 NEW 第三轮（v3.59）

## 失败模式 → 验收项

| 失败模式 | 验收项 |
|----------|--------|
| 折耳挤掉主行，标题只剩几十 px | 三视口量 `.pk-exposed-title` 净宽、露出条 `scrollHeight == clientHeight` |
| 折耳文案过长把胶囊顶出条外 | `max-width:64%` + 省略号；量折耳与胶囊不重叠 |
| 计时态下 28/20 的 padding 把 39px 的条裁掉 | 计时态量 `bar.clipped == false`，440/744/1133 三档 |
| 胶囊三段点击错位 | 分别点 tempo / swap / arrow，断言弹窗与 folio 打开 |
| 备选变多后一行挤成蚁字 | 量 tags 高 24px、字号 ≥13、`bottomGap ≥20px` |
| `session-usage` 把 `♪=110` 当 session 名 | 单测 + 实测返回 `背全曲` 而不是 `背全曲 ♪=110` |
| 高频排序把当前段挤下去 | 断言 active session 在第一位 |
| 冷银屏让读数看不见 | 量读数 svg 颜色对 `--screen-mid` 对比度 ≥4.5:1（三视口） |
| 六套孔阵某套初始化报错 | 逐套切换 + 注入电平，console 零错误 |

## 命令

```
/usr/local/bin/python3 -m pytest tests/test_practice_dsh.py tests/test_practice_dsh_save.py \
  tests/test_practice_dsh_popout_data.py tests/test_practice_sessions.py -q
/usr/local/bin/python3 scripts/e2e/practice_dsh_e2e.py --base http://127.0.0.1:8798 --cdp 9223
```

内联脚本逐段 `node --check`（`/private/tmp/dizical-ui/extract_scripts.py` 切 14 段）。

## 不覆盖

- iPad Safari 真机（本轮只做 headless Chrome 三视口）。
- CloudRun 部署后回归（合并部署后另跑 `/health/live`、`/health/ready`、版本号、新端点）。
