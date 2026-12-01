---
type: sprint
id: "26120102"
status: 进行中
branch: feat/practice-dsh-ui-round4
version: v3.60
date: 2026-12-01
---

# TEST-PLAN · 练习助手 UI 第四轮（v3.60）

## 环境

- 预览 `http://127.0.0.1:8798`（`/private/tmp/dizical-ui/serve2.py`，独立 DB `/private/tmp/dizical-ui/dizi.db`，auth stub）
- headless Chrome CDP `9223`
- 生产 `8765` 不重启、不试写（PID 92440，旧代码）

## 静态 / 单测

| 项 | 命令 | 通过判据 |
|---|------|----------|
| 单测 | `pytest tests/test_practice_dsh.py tests/test_practice_dsh_save.py tests/test_practice_dsh_popout_data.py tests/test_practice_sessions.py -q` | 0 failed |
| 内联脚本 | 提取 14 个 `<script>` 块 → `node --check` | 0 语法错 |
| 结构契约 | `test_run_state_keeps_prep_ticket_width` | `#pkFoldTab` / `#pkExposedTags` 不存在，`#dashSessionChips` 存在 |

## 端测（`scripts/e2e/practice_dsh_e2e.py`）

三视口 1133×744 / 744×1133 / 440×956，每档 11 项：

1. 卡面显示所选科目名
2. 曲名区显示当前 session（非空、非「未选」）
3. **chips 存在、可点、落在卡槽下沿与封面之间**（`gapTop>=0` 且 `gapMain>=0`）
4. 露出条不裁切
5. 缩略图高度 = 读数高度、顶边对齐
6. 读数对比度 ≥ 4.5:1
7. 准备态无 JS 错误
8. 点击开始进入 `stage-running`
9. 计时态露出条不裁切且 ≤96px
10. 计时态卡面不承载 session
11. 计时态无 JS 错误

## 手验

- 440×956：`+/−` 是圆钮；速度徽标无 `BPM` 且数字变大；点第二个 chip 后 `本次练习` 文案跟着变、高亮跟着走。
- 744×1133：chips 不压封面、不被旋钮弧顶遮。
- 1133×744：横屏三栏下 chips 仍在卡槽下沿。
- 深墨皮肤目检一次（chips / 圆钮 / 徽标对比度）。

## 不做

- iPad Safari 真机（本机只有 Chromium）→ skipped。
- 旧练习助手页（`/practice?tab=timer`）不做回归 —— 本轮没碰它。
