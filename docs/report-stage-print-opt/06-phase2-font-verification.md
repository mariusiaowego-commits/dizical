---
type: verification
sprint: 26123003
phase: 2
date: 2026-12-30
status: 实测通过
---

# Phase 2 环境与字体前置验证（实测记录）

> 目的: Phase 2 是唯一动生产 Docker 镜像的 Phase, 其成败取决于「容器里能不能拿到
> typst + 中文字体 + 18 个音乐/简谱符号」。Docker 镜像在本机拉不动 (registry EOF),
> 故改用等价手段实测, 结论同样成立。

## 1. typst wheel 跨平台可用（✅ 已实测）

`pip download --only-binary=:all:` 实测：

| 平台 | wheel | 大小 |
|---|---|---|
| manylinux2014_x86_64 | `typst-0.15.2-cp39-abi3-manylinux2014_x86_64` | **32.5 MB** |
| manylinux2014_aarch64 | `typst-0.15.2-cp39-abi3-manylinux2014_aarch64` | ~32 MB |

- `cp39-abi3` → 一个 wheel 覆盖 py3.9+（生产是 3.12）✅
- **纯 Rust 预编译，零 Pango/Cairo C 依赖**，不需要 apt 装系统库 ✅
- 这与 agy 定稿 §6「镜像增量 ~52–61MB」的估算吻合（typst 32.5MB + 字体 24MB + DejaVu 0.76MB + Symbols2 0.66MB ≈ 58MB）

## 2. 三个字体的家族名（⚠️ 实测纠正，勿照抄 agy 文档）

`fontTools` 读 `name` 表 nameID=1 实测：

| 文件 | **真实家族名** | 备注 |
|---|---|---|
| `NotoSerifCJKsc-Regular.otf` | **`Noto Serif CJK SC`** | ⚠️ **不是** "Noto Serif SC"（agy 文档写错）|
| `DejaVuSans.ttf` | `DejaVu Sans` | ✅ |
| `NotoSansSymbols2-Regular.ttf` | **`Noto Sans Symbols2`** | ⚠️ **无空格**（写成 "Noto Sans Symbols 2" 会静默失效 → 豆腐块）|

> Typst 对家族名做模糊匹配（"Noto Serif SC" 能命中 "Noto Serif CJK SC"），
> 但 **"Noto Sans Symbols 2" 匹配不到 "Noto Sans Symbols2"** —— 实测确认会渲染成 `?` 豆腐块。
> **实现时必须用真实家族名。**

## 3. 18+ 符号覆盖矩阵（fontTools cmap 实测）

图例：`OK` = 该字体 cmap 含此码点；`MISS` = 不含（需回退到下一个字体）。

| 符号 | 码点 | 含义 | Noto Serif CJK SC | DejaVu Sans | Noto Sans Symbols2 |
|---|---|---|---|---|---|
| ♩ | U+2669 | 四分音符 | OK | OK | — |
| ♪ | U+266A | 八分音符 | OK | OK | — |
| ♬ | U+266C | 双八分音符 | OK | OK | — |
| ̇ | U+0307 | 简谱高音点 | OK | OK | — |
| ̣ | U+0323 | 简谱低音点 | **MISS** | OK | — |
| ̲ | U+0332 | 八分减时线 | **MISS** | OK | — |
| ͟ | U+035F | 十六分减时线 | **MISS** | OK | — |
| ͡ | U+0361 | 连音线 | **MISS** | OK | — |
| ᵛ | U+1D5B | 换气记号 | **MISS** | OK | — |
| ▼ | U+25BC | 下三角 | OK | OK | — |
| ➡ | U+27A1 | 右箭头 | OK | OK | — |
| ⭑ | U+2B51 | 星号 | **MISS** | **MISS** | **OK** |
| ／ | U+2044 | 分数斜线 | **MISS** | OK | — |
| — “ ” ¯ · 、 。 ｜ ～ ， ： | — | 标点 | OK | 部分 MISS | — |

**结论：三层回退链是必需的**
```
("Noto Serif CJK SC", "DejaVu Sans", "Noto Sans Symbols2")
```
两字体都缺的只有 `⭑`，第三个字体补上。

## 4. 这些符号在真实数据里确实存在（✅ 实测 `dizi.db`）

不是理论风险，库里有：

| 符号 | 出现处数 | 位置 |
|---|---|---|
| ̲ U+0332 | **102** | weekly_assignments.items |
| ͡ U+0361 | 27 | weekly_assignments.items |
| ̣ U+0323 | 18 | weekly_assignments.items |
| ᵛ U+1D5B | 3 | weekly_assignments.items |
| ͟ U+035F | 4 | practice_sessions.content |
| ⭑ U+2B51 | 2 | weekly_assignments.items |
| ／ U+2044 | 2 | weekly_assignments.items |

→ 字体回退链做错 = 至少 158 处符号变豆腐块，直接影响「老师看到的内容对不对」。

## 5. 端到端渲染自检（✅ 已实测通过）

用三字体链 + Typst 0.15.2 编译 `symtest.typ`，转 PNG 目视确认：

- 音符 `♩ ♪ ♬` ✅
- 简谱组合 `2̇ 3̇ 5̣ 5̲ 3͟ 1͡` ✅（点与线位置正确）
- 换气记号 `ᵛ` ✅
- 箭头星号 `▼ ➡ ⭑` ✅（⭑ 在家族名修正后从豆腐块变正常星号）
- 斜线标点 `／ — “ ” ¯ · 、 。 ｜ ～ ， ：` ✅
- 中文 `吸气长音 春耕曲 单吐tuku 颤音练习` ✅
- **零 missing glyph 警告**

产物（可复跑）：
- 字体目录 `/tmp/fonts/final/`（3 个字体 + `symtest.typ`）
- 渲染命令：`typst.compile(..., format='pdf', root='/tmp/fonts/final', font_paths=['/tmp/fonts/final'])`

## 6. 镜像增量核算（修正 agy §6）

| 组件 | 实测大小 |
|---|---|
| typst wheel (x86_64) | 32.5 MB |
| NotoSerifCJKsc-Regular.otf | **23.4 MB** |
| NotoSerifCJKsc-Bold.otf | ~23 MB（待测） |
| DejaVuSans.ttf | **0.76 MB** |
| NotoSansSymbols2-Regular.ttf | **0.66 MB** |
| **合计** | **~80 MB**（含 Bold） |

⚠️ **超出 agy 定稿的「≤70MB」验收红线**。两条降本路径：
- (a) 只装 Regular，Bold 用合成（Typst 支持 `weight` 合成？需实测）
- (b) Noto Serif CJK SC 子集化（`fonttools pyftsubset`，按 GB2312 + 实库实际用字）

→ **需 dad 拍板或交 agy 裁定**，见 Phase 2 开工前的问题。
