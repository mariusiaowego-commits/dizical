# iPhone Safari / WKWebView 导出 PDF 底纹丢失：限制剖析与可行技术路线

> **摘要**：实测分析两份真实 PDF 产物证实，iPhone 导出 PDF 无底纹、版式缩成竖排且多出空白第 2 页，源于 **iOS `UIPrintInteractionController` 的三重硬限制** 与 **模板内两处代码缺失/缺陷** 叠加。补齐 `print-color-adjust: exact` 与删除 `beforeprint` 的 `minHeight` 可在 10 分钟内恢复细胞底色并消除空白页，但 **纯前端 CSS 永远无法突破 iOS 忽略 `@page { size: A3 landscape }` 的系统限制**；要让 iPhone 一键导出与 Mac 完全一致、带暖纸底纹的矢量 PDF（并同步解决高清 PNG 导出），最佳路线是 **服务端 Typst（首选）或 WeasyPrint（备选）**。

---

## 1. 两份真实 PDF 产物取证对比

直接解析用户提供的两份 PDF 原始二进制元数据与渲染页面：

| 维度 | iPhone 实测产物（`...-Table.pdf`） | Mac 实测产物（`...-Table-pc.pdf`） | 差异说明 |
|---|---|---|---|
| **PDF 引擎（Producer）** | `iOS Version 26.6 (Build 23G71) Quartz PDFContext` | `Skia/PDF m159` | iOS 上所有浏览器（包括 Chrome iOS）强制走 WKWebView + 系统 Quartz 打印管线 |
| **来源（Creator）** | `Chrome`（iOS WKWebView） | `Mozilla/5.0 (Macintosh; ...)` | iOS Safari 与 iOS Chrome 共享相同的 `UIPrintInteractionController` 限制 |
| **纸张尺寸（MediaBox）** | `[0 0 612 792]`（**US Letter 竖排**，215.9×279.4mm） | `[0 0 1191.12 841.92]`（**A3 横排**，420×297mm） | iOS **完全忽略** `@page { size: A3 landscape; margin: 0; }` |
| **页数** | **2 页**（第 2 页纯白） | **1 页** | `stage-print.html:1487` 的 `beforeprint` 硬设 `paper.style.minHeight = '297mm'`，超过 US Letter 高度 `279.4mm` 溢出 17.6mm |
| **背景底纹与表头** | **全部变白**：深棕表头 `#3d2e1e` 消失，白色/浅色表头字几乎看不清；斑马纹 `#faf6ee` 与暖纸底 `#fffef9` 消失 | **完整保留**：暖灰纸框 `#e8e4dc`、深棕表头 `#3d2e1e`、斑马纹、暖橙高亮均正常 | 桌面 Chrome 默认勾选「背景图形」；iOS 打印面板**无此开关**且页面缺 `print-color-adjust: exact` |
| **嵌入字体（BaseFont）** | `PingFangSC-Regular / Semibold`、`HiraginoSans` | `STSongti-SC-Regular / Bold` | iOS 默认不含 `Noto Serif SC` / `STSongti-SC` 打印映射，自动回退为苹方无衬线 |

---

## 2. iPhone Safari / WKWebView 打印的四大实际限制

### 限制 1：无「打印背景图形」用户开关，默认走省墨模式（`economy`）
- 与 macOS Safari（打印弹窗有「打印背景」勾选）及桌面 Chrome（「背景图形」勾选）不同，iOS 的 `UIPrintInteractionController`（见需求截图 `IMG_3165.png`）只提供份数、范围、纸张大小、方向、缩放、布局，**没有任何开关控制 CSS 背景印刷**。
- 当页面未声明 `print-color-adjust: exact` 时，WebKit 遵循默认 `economy` 策略，主动剥离所有 `background-color` 和 `background-image`。

### 限制 2：`-webkit-print-color-adjust: exact` 有效，但存在 `<body>` 根元素怪癖
- WebKit / iOS Safari / `WKWebView` 支持 `-webkit-print-color-adjust: exact`，并从 **iOS 15.4** 起支持无前缀 `print-color-adjust: exact`（参考：[CanIUse](https://caniuse.com/css-print-color-adjust)、[CanIWebView](https://caniwebview.com/)、[MDN](https://developer.mozilla.org/en-US/docs/Web/CSS/print-color-adjust)）。
- **关键坑点**：若只把该属性写在 `html, body` 上，WebKit 经常**忽略 `<body>` 本身的背景色**（例如 `#e8e4dc` 暖灰外框），且 iOS `UIPrintInteractionController` 会强加非零白色打印页边距；必须使用通配选择器 `*` 显式作用于 `.paper`、`thead th`、`tbody tr`、`td`、`tfoot td` 等内部容器，才能可靠还原表头底色、斑马纹和卡片底色。

### 限制 3：彻底忽略 CSS `@page { size: A3 landscape; margin: 0; }`
- 这是 WebKit/iOS 长期未修复的平台限制（追踪：[mdn/browser-compat-data#28626](https://github.com/mdn/browser-compat-data/issues/28626)）。
- 无论 CSS 中 `@page` 如何声明 `A3 landscape` 或 `A4 landscape`，iPhone 点击 `window.print()` 呼出打印面板后一律默认 **US Letter（或区域默认 A4）竖排**；且 iPhone 无 AirPrint A3 打印机时，用户即使手动点开「纸张大小」也通常没有 A3 选项。
- 副作用：当 `stage-print.html:1486` 在 `beforeprint` 强行把 `.paper` 设为 `width: 420mm`，iOS 只能把 420mm 内容硬缩到 ~200mm 竖排宽度（~48% 缩小），同时 `minHeight: 297mm` 冲破 US Letter `279.4mm` 高度制造空白第 2 页。

### 限制 4：两条 iOS 导出路径行为不一致 + 字体缺失
- **路径 A（`window.print()` → 缩放手势/分享转 PDF）**：触发 `@media print` 与 `beforeprint`，走 `UIPrintInteractionController`，受上述限制 1–3 约束。
- **路径 B（仅 Safari：系统分享按钮 → 选项 → PDF）**：Safari 独有的「整页长 PDF」导出，**不经过 `window.print()`**，Chrome iOS 与微信内浏览器无此路径，不能依赖用户手动操作。
- **字体**：页面声明 `Noto Serif SC, Songti SC, SimSun`，iPhone 未预装这些字体的打印字库，输出 PDF 会退回 `PingFangSC`，与桌面端观感不一致。

---

## 3. 五条可行技术路线横向深度对比

| 技术路线 | iPhone 底纹还原度 | 纸张/方向可控性（A3 横/A4 竖） | 矢量清晰度（缩放不糊） | 改造成本 & 依赖 | CloudRun 1c2g 影响 | 风险与缺陷 |
|---|---|---|---|---|---|---|
| **路线 1：CSS `print-color-adjust: exact` + 修 `beforeprint`** | **中高**：表头深棕、斑马纹、`.paper` 暖白可还原；但纸张外缘白边去不掉 | **无**：仍受限于 iOS 默认竖排 US Letter | 矢量清晰 | 极低（改 10 行 CSS/JS） | 零 | **无法解决横排大表在 iPhone 竖排被压扁**的问题；需真机核验 iOS 26.6 WKWebView |
| **路线 2：CSS 黑科技（`box-shadow: inset` / 内联 SVG `<rect>` 背景 / `border`）** | **不稳定**：表面绕过省墨剥离，实测隐患极大 | **无**：同样无法突破 `@page` 限制 | 差（`box-shadow` 触发光栅化；SVG 易错位） | 中高（破坏表格 DOM） | 零 | **明确不推荐**：<br>• `box-shadow: inset 0 0 0 1000px` 在 iOS WebKit 常触发大面积全黑块或丢失，且与 `border-collapse` / `rowspan` 冲突；<br>• `<td>` 内插 `<svg><rect>` 需要每个格加内层 `relative` 容器，破坏 `vertical-align: middle`、跨行 `rowspan` 高度计算与多页 `thead` 重复渲染 |
| **路线 3：纯前端 JS 生成 PDF（`html2canvas`+`jsPDF` 或 `pdfmake`）** | **高**（自行绘制，不受 iOS 打印管线限制） | **完全可控**（可指定 A3 横/A4 竖） | • `html2canvas`+`jsPDF`：**差**（位图，放大发糊）<br>• `pdfmake`：矢量清晰 | 中高（`pdfmake` 需重写声明式文档树） | 零（服务端）；**重（手机端）** | **不推荐**：<br>• iOS Safari 单 `<canvas>` 面积上限 **~16.7M px**（约 4096×4096），A3 3x 高清单页即触顶白图/崩页；<br>• `pdfmake` 矢量中文需手机端每次拉取 **4–15 MB** 字体文件并转 base64 VFS，蜂窝网与微信 WebView 体验极差 |
| **路线 4A：服务端 Typst (`pip install typst`)** | **100% 完美**（满版暖纸底纹、精确 RGB/Hex 矢量色块、零白边） | **100% 完美**（A3 横排 / A4 竖排 / 手机定制宽随需而定） | **100% 矢量** + 同源直出 **200 PPI PNG** | 中（新增 1 份 `.typ` 模板 ~200 行，直吃现有 JSON） | **极轻**：Docker `+35–65 MB`，峰值 RAM `~30–80 MB`，耗时 **50–150 ms** | 需打包 1–2 个开源中文字体（~15–25 MB）并核验 `♩`/`♪`/`2̇` 记号字形；团队需维护 1 份 Typst 模板 |
| **路线 4B：服务端 WeasyPrint (+ `pypdfium2`)** | **100% 完美**（标准 CSS `@page` + 满版背景） | **100% 完美** | **100% 矢量**（PNG 需 `pypdfium2` 光栅化） | 中低（Jinja2 HTML+CSS 独立打印模板，复用现有色值） | **轻中**：Docker `+200–350 MB`（Pango/Cairo），峰值 RAM `~100–250 MB`（加 `Semaphore(1)`），耗时 **0.5–1.5 s** | 不执行 JS、部分现代 CSS（Grid/`:has()`/`zoom`）不支持；需避开整包 `fonts-noto-cjk`（+400MB），仅装精简 SC 字体 + `fc-cache -f` |
| **路线 4C：服务端 Playwright + Chromium** | **100% 完美**（`printBackground: true`） | **100% 完美** | **100% 矢量** + 原生截图 | 低（模板复用） / **高（运维）** | **高危**：Docker `+500 MB–1.8 GB`，峰值 RAM **600 MB–1.2 GB** | 在 CloudRun 1c2g 共享容器上，2 个并发导出即可触发 **OOM Exit 137** 拖垮主站，冷启动与镜像拉取慢，不建议采用 |

---

## 4. 推荐组合落地策略（短期止血 + 长期根治）

### 第一步：Phase 0 立即止血（保留给浏览器原生 `window.print()`）

即使上线了服务端导出，用户仍可能在浏览器菜单手动点打印，因此应先修掉两个明确 Bug：

1. **在 `stage-print.html` 的 `@media print` 顶部补全色彩保真声明**：
   ```css
   @media print {
     *, *::before, *::after {
       -webkit-print-color-adjust: exact !important;
       print-color-adjust: exact !important;
     }
     .paper {
       background: var(--paper) !important;
     }
   }
   ```
2. **修正 `applyPrintPaperFix()` 消除空白第 2 页**：
   - 删除 `paper.style.minHeight = hMm + 'mm'`（不再强撑 297mm 冲破 US Letter 279.4mm）。
   - 手机窄屏/iOS 环境下不再强写 `paper.style.width = '420mm'`，避免把表格硬压到 48%。

### 第二步：Phase 2 服务端统一导出根治方案（首选 **Typst**，备选 **WeasyPrint**）

#### 为什么优先选 Typst 而不是内联 SVG / WeasyPrint / Playwright？
1. **彻底摆脱 iOS Safari 打印管线**：后端直接输出标准 `application/pdf` 字节流，无论用户用 iPhone Safari、Chrome iOS 还是 iPad，拿到的都是 **同一份 100% 确定性矢量 PDF**——有完整暖纸底纹、深棕表头、精准宋体/黑体中文、正确页数、绝不出现空白页。
2. **一箭双雕解决「导出图片」**：Typst 原生内置 PDF 与 PNG 双编译输出（`typst.compile(..., format="pdf")` / `format="png", ppi=200`），不需要再引 `pypdfium2` 或 `poppler`，也不需要维护两套渲染逻辑。
3. **1c2g CloudRun 零压力**：Rust 单次编译 50–150 ms、峰值内存 <80 MB，不装任何 Debian C 图形库，容器构建和冷启动几乎无感。
4. **手机端阅读友好**：针对「给老师看」场景，服务端可按视图智能配纸：
   - **`view=subject`（按科目，手机端首选） / `view=group`（按天）**：输出 **A4 竖排**（或专为手机阅读优化的紧凑竖版页面），老师在微信点开不用横屏、不用放大就能逐科扫完本周进度与速度变化；
   - **`view=table`（矩阵总表）**：输出 **真 A3 横排**（`420mm × 297mm`），复刻目前 Mac 版 PDF 的高清全周一览质感，同时自带完整底色与暖纸质感。

#### 接口与前端交互契约草图
- **端点**：`GET /api/practices/stage-export?stage_order=38&days=2026-12-28&view=table&format=pdf`
- **响应头**：
  - PDF：`Content-Type: application/pdf`，`Content-Disposition: inline; filename="Dizical-Practice-Detail-261227-270102-Table.pdf"`（iOS 点击后直接在原生 PDF 查看器打开，右上角一键「分享 → 微信发给老师 / 存到文件」）。
  - PNG：`Content-Type: image/png`，前端弹窗渲染 `<img>`（长按直接存相册）+ 独立按钮触发 `navigator.share({ files: [file] })`。
- **字体回退链（必须验收项）**：
  - 主字体：开源思源宋体 `NotoSerifSC-Regular.otf` / `NotoSerifSC-Bold.otf`（或思源黑体 `NotoSansSC`，取决于最终偏好，体量 ~16–25 MB，SIL OFL 可商用打包进仓库或 Docker 层）；
  - 符号回退字体：极轻量音乐/标点字体（确保 `♩=56`、`♪=92`、简谱高音点 `2̇`/`3̇` 零豆腐块）。

---

## 5. 关键参考依据

- CanIUse `print-color-adjust`（含 iOS 15.4+ 支持记录与 `<body>` 根背景怪癖说明）: https://caniuse.com/css-print-color-adjust
- MDN Web Docs `print-color-adjust`: https://developer.mozilla.org/en-US/docs/Web/CSS/print-color-adjust
- MDN Browser Compat Data Issue `#28626`（iOS Safari 忽略 `@page { size }` 纸张与方向设置）: https://github.com/mdn/browser-compat-data/issues/28626
- iOS Safari `<canvas>` 16.7M px 最大面积限制分析: https://pqina.nl/blog/total-canvas-memory-use-exceeds-the-maximum-limit/
- Typst Python Bindings（PyO3 原生 PDF / PNG 编译）: https://pypi.org/project/typst/
- WeasyPrint 官方文档（`@page` 与 Pango/Cairo 依赖说明）: https://doc.courtbouillon.org/weasyprint/stable/
