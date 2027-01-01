# 练习页 DSH · A 卡 CD 光盘贴皮表面 UI 架构设计

> 状态：待 dad 拍板（Design Review）
> 目标模块：`src/kid_app/static/practice-dsh-assets/disc/` & `src/kid_app/templates/practice-dsh.html`
> 参考基准：[UIUX_STYLE.md](../../UIUX_STYLE.md) · [docs/practice-dsh/DESIGN.md](DESIGN.md) · [disc-slot.css](../../src/kid_app/static/practice-dsh-assets/disc/disc-slot.css) · [disc-slot.js](../../src/kid_app/static/practice-dsh-assets/disc/disc-slot.js)
> 前置流程：3 轮 `/grillme` 需求澄清 + 4 路 EGM Goldfish 并行审查（`egm-design` / `egm-inventive-catalyst` / `egm-implementation-readiness` / `egm-zoom-out`）

---

## 1. 问题定义与设计目标

### 1.1 现状与核心问题
目前 A 卡光盘附加层（PR #428–#433 已落地）在卡槽机械质感、2px 金框、写实龙爪裁切与物理火星上完成度很高，但光盘表面 `discArt()`（`disc-slot.js:389-407`）仍是写死的单张抽象几何 SVG（暖白渐变 + 珊瑚弧 + 金环 + 中心孔）：
1. **无科目与环节专属感**：无论切换到哪一首曲目（`cur`）或哪一个练习环节（`session`），盘面永远千篇一律，缺少「把这首曲子的专属 CD 放进唱机」的仪式感。
2. **暗色皮肤失配**：在 `:root[data-skin="ink"]`（及 `night`）下，`.dsh-disc-edge` 与 `discArt()` 仍保持刺眼的暖白底色，与深墨面板（`#1C2127` / `#232931`）和压暗后的金框（`brightness(0.55)`）明显脱节。
3. **缺少完整封面观赏路径**：光盘在卡槽内仅露出上半 `50%`（准备态）或顶部 `30%`（计时/暂停态），且 `.dsh-disc-hit` 点击打开 `#czCardOverlay` 时，`.cz-popup-art` 仅展示 86×86px 方形缩略图，无法看到完整 360° 圆形 CD 封面。

### 1.2 设计目标（做完后孩子与家长的体验变化）
1. **一科一环节一专属封面**：建立一套统一、token 化、可替换的 CD 贴皮渲染管线并立即接入 `cur` 与 `session`。切换不同科目（`item_id`）或同一科目下不同练习环节（`session`）时，盘面即时呈现独立设计的专属封面，曲名/编号/环节名直接丝印在盘面上随光盘一起旋转。
2. **静止读信息，旋转看律动**：准备态（露出 50%，静止且强制归正 `0°`）下盘面曲名与封面主视觉端正清晰；计时态（露出 30%，3s/圈）下曲名随盘面旋转流动、图案与龙爪火星共舞；退盘回准备态时盘面平滑归正到 `0°`，绝不出现倒立文字。
3. **标杆先行 + 零代码增量扩图**：首期交付「完整渲染管线 + 2–3 首标杆科目 × 其真实 sessions 的 Hermes 原创独立封面」，其余科目与未来新增科目/session 自动走 4 级确定性兜底；后续新增封面只需放入 `.webp` 并追加一条静态 manifest 记录，**前端零代码改动**。
4. **优雅查看完整封面**：不新增生硬入口或易误触长按手势，点击既有 `.dsh-disc-hit` 打开 `#czCardOverlay` 时即可在弹窗内直接看到 100% 未裁切的完整圆形 CD 封面（支持弹窗内轻点放大赏析），准备态换曲/换环节时配轻量换碟微动效。

### 1.3 `/grillme` 需求基线与架构决策汇总
| 议题 | 结论 | 决策来源 |
|---|---|---|
| Q1 交付路线 | 做 1 套高完成度、token 化的统一封面渲染管线，本期即接入 `cur` | dad 确认 |
| Q2 封面粒度 | `item × session` 二维独立设计（同一 item 下不同 session 亦独立设计封面，不共用底图做色带/角标微变体） | dad 硬需求 |
| Q3 Token 架构 | 双层解耦：**CSS 表面视觉 Token 层** + **声明式 2D 封面注册表（同步 JS Manifest）** | 架构师决策（理由见 §3.2） |
| Q4 素材来源 | 网络风格调研（提炼语汇、不搬运/不临摹商业版权封面）→ Hermes `image_gen`（Nous subscription）生成原创底图 → 人工挑定 → 640×640 WebP 落盘 | dad 指定 + 设计约束 |
| Q5 旋转与印字 | 准备态读信息、计时态看律动；曲名/编号/环节名丝印在 `.dsh-disc-spin` 内随盘旋转；退盘自动归正 `0°` | dad 确认 + EGM 补齐归正 |
| Q6 暗色与降级 | 暗色 `ink`/`night` 按封面亮度分档（`light`/`mid`/`dark`）在**静止高光层**施加光学压暗（零旋转层 `filter`）；窄屏分 3 档渐进隐藏细字 | 架构师决策（理由见 §4.5） |
| Q7 / Q10 完整封面 | 升级 `#czCardOverlay` 内 `.cz-popup-art` 为完整圆形 CD + 弹窗内轻点放大赏析 + 准备态换碟轻动效；放弃 `.dsh-disc-hit` 长按 | 架构师决策（理由见 §2.2） |
| Q8 首期体量 | 标杆先行：**2–3 首代表科目 × 其真实 sessions**（约 6–10 张独立封面），其余走 4 级兜底 | dad 确认 |

---

## 2. 方案对比（≥3 个方向）

### 2.1 盘面视觉与排版架构对比

围绕真实物理约束（准备态露出上半 `0.50D`、运行态仅露顶弧 `0.30D`、`D = max(120, 0.8 * panelW)` 范围 `120–336px`、左右龙爪锁死 `-120°/-60°` 盘缘、且需同时承载 L1/L2 满幅独立图与 L3 既有 `badges/thumbs/*.webp` 兜底），对比 3 个真实可行方向：

| 维度 | 方向 A：全出血彩印盘 + 径向功能分区（Full-Bleed + Arc Band） | 方向 B：厂牌双环分治（Editorial Split-Ring） | 方向 C：光学银盘 + 半幅贴标（Polycarbonate + Half Label） |
|---|---|---|---|
| **视觉隐喻** | 日系原声带 / 珍藏单曲全幅彩印 CD | Muji / Blue Note 唱片厂牌设计盘 | 90s 实体聚碳酸酯银盘 + 偏心丝印半标 |
| **盘面结构** | 全盘满出血独立封面（`r ≤ 97`）；顶部外环安全扇区印弧形主曲名（自带 `paint-order` 柔光/半透衬底），内安全环印环节与编号；L3 透明缩略图自动切入内窗版式 | 外环（`r = 70–98`）固定为皮肤 token 纸/墨环专司印字；内圆（`r = 22–68`）开窗展示封面图 | 上半圆/偏心扇区印封面贴纸，另一半保留拉丝金属/同心轨槽光学折射面 |
| **核心优势** | 1. 独立设计封面画幅最大、冲击力最强，完美承接「每科目×环节独立封面」与多变风格；<br>2. 准备态 `0.50D` 与 `#czCardOverlay` 360° 完整预览观赏性最佳；<br>3. L3 兜底自动回落内窗框，避免 72px 级 `badges/thumbs` 被拉伸发糊 | 1. 图文物理完全分离，文字对比度天然 ≥4.5:1；<br>2. 所有封面（含 L3 缩略图）视觉统一性极高，AI 构图容错率最高 | 1. 运行态 `0.30D` 旋转时「彩面 ↔ 银面」交替掠过卡槽，物理旋转律动感最强；<br>2. 与 DSH 工业拟物仪表盘、烟玻/细缝槽位契合度高 |
| **主要代价与风险** | 1. 需在 Prompt 中约束中心 `r ≤ 34` 避开主体、外缘留低噪安全带，并通过 `tone` 标定文字极性；<br>2. 需同时实现 `artKind="cover"`（满幅）与 `artKind="badge"`（内窗）两套 SVG 布局切换（增量约 +35 行代码） | 1. 运行态露出 `0.30D` 时外环占去近半高度，独立封面画面露出极少，削弱「换封面」的惊艳感；<br>2. 风格容易被固定宽外环框死，偏离「风格多变」诉求 | 1. 封面有效画面折半，与「完整独立 CD 封面」预期冲突；<br>2. `#czCardOverlay` 完整预览时半边空白显得未画完，且半幅构图对 AI 生图裁切挑图成本最高 |

**选型裁定：采用方向 A（全出血彩印盘 + 径向功能分区），并在 L3 兜底态（`artKind="badge"`）融合方向 B 的内窗环版式。**
- 既最大化呈现标杆独立封面的多变风格与完整圆盘美感，又通过 L3 内窗化彻底解决既有 `badges/thumbs/*.webp`（72px 级缩略图）放进 320px 盘面发糊的分辨率错配问题（EGM `egm-design` P0-3）。

### 2.2 「看见完整封面」交互方案对比（Q10 决策）

| 方案 | 交互机制 | 优势 | 代价与风险 | 裁定 |
|---|---|---|---|---|
| **方案 1：仅升级 `#czCardOverlay` 展图位** | 单击 `.dsh-disc-hit` 照常打开 `#czCardOverlay`，`.cz-popup-art` 升级为 112px 圆形完整 CD | 零新入口、零手势冲突 | 112px 仍偏小，孩子想细看封面插画细节不够过瘾；切换曲目时槽内缺反馈 | 不够充分 |
| **方案 2（推荐）：Overlay 圆形预览 + 弹窗内轻点放大 + 准备态换碟微动效** | ① 单击 `.dsh-disc-hit` 打开 `#czCardOverlay`（`.cz-popup-art` 为 112px 圆形完整 CD）；<br>② 弹窗内轻点圆形 CD 展开 260px 完整圆盘赏析（居中于 `#czCardOverlay` 既有可视带内，支持 `Esc`/再点收起）；<br>③ 准备态切换科目/环节时卡槽内播 240ms「微沉 → 换面 → 回浮」动效 | 1. `.dsh-disc-hit` 盒模型与点击行为 **0 改动**；<br>2. 不新增全局 Modal，天然继承 `#czCardOverlay` 的 `--cz-band-t/--cz-band-h` 可视带锚定，手机 feed 永不越界；<br>3. 孩子对「点一下看大图」直觉零学习成本 | 需在 `keydown(Escape)` 中加 1 行优先收起放大层，并处理 `swapTl` 与 `measure()` 的互斥 | **采用** |
| **方案 3：`.dsh-disc-hit` 增加长按弹出大图** | 在卡槽光盘露出弧上区分单击（开信息卡）与长按 ≥450ms（开全盘赏析） | 少一次点击 | 1. iPad Safari 长按会触发系统上下文菜单/拖拽冲突，需大量 `touchstart`/`touchmove`/`contextmenu` 防误触代码；<br>2. 7 岁儿童在窄弧上长按极易误触发普通点击，且「长按」完全不可发现；<br>3. 破坏 `.dsh-disc-hit` 纯 `click` 简洁契约 | **否决** |

---

## 3. 推荐方案定稿

### 3.1 DOM 结构与层序契约（零破坏）

#### A. 卡槽层（父文档 `doc` 内 `.cz-mod[data-mod="A"] > .dsh-disc-root`）
严格锁定既有 8 层 `z-index` 契约，**一层不增、一层不改**：
```
金框 (.dsh-gold-rim) 5
  < 槽后 (.dsh-slot-back) 8
  < 后爪 (.dsh-paw-back) 10
  < 光盘仓 (.dsh-disc-bay) 20
      ├── .dsh-disc-move (位移层：prepY / runY / swapTl)
      │     ├── .dsh-disc-edge (z: 0，盘缘厚度影与底盘色，改走 CSS token)
      │     ├── .dsh-disc-spin (z: 1，GSAP 旋转层，border-radius: 50%; overflow: hidden)
      │     │     └── svg.dsh-disc-face-svg [data-uid="slot"]  ← 一次性建树，零 innerHTML 重建
      │     │           ├── <defs> (全 ID 带 -slot 后缀，彻底防冲突)
      │     │           │     ├── radialGradient#dshDiscBase-slot
      │     │           │     ├── clipPath#dshDiscClip-slot (r=97)
      │     │           │     ├── clipPath#dshBadgeClip-slot (L3 兜底内窗圆 r=30, cy=-50)
      │     │           │     ├── path#dshDiscArcTitle-slot (r=79 上弧，主曲名)
      │     │           │     └── path#dshDiscArcSub-slot (r=47 上弧，session · 编号)
      │     │           ├── g.dsh-layer-fallback (L4 几何/空态兜底盘面)
      │     │           ├── g.dsh-layer-art [clip-path="url(#dshDiscClip-slot)"]
      │     │           │     └── image.dsh-disc-art-img (640×640 WebP 满幅或 L3 内窗图)
      │     │           ├── g.dsh-layer-ring (装饰细环 / L3 厂牌外环)
      │     │           ├── g.dsh-layer-typo (随盘旋转丝印层：<textPath> + textContent 写入)
      │     │           │     ├── text.dsh-disc-title > textPath[href="#dshDiscArcTitle-slot"]
      │     │           │     └── text.dsh-disc-sub   > textPath[href="#dshDiscArcSub-slot"]
      │     │           └── g.dsh-layer-hub (中心透明夹环 r=32 / 内环 r=19 / 轴孔 r=14)
      │     └── .dsh-disc-spec (z: 2，静止层：高光 sheen + 暗色皮肤静止压暗遮罩 + 暗盘提边内环)
      │           └── svg.dsh-disc-spec-svg [data-uid="slot"]
      │                 ├── circle.dsh-spec-veil (静止暗室压暗层，仅 ink/night 按 tone 生效)
      │                 ├── circle.dsh-spec-sheen (url(#dshDiscSheen-slot) 静止高光)
      │                 └── circle.dsh-spec-rim (盘缘微高光/暗盘金边提亮)
      └── button.dsh-disc-hit (z: 4，bay 直接子级，盒模型与 openSubjectEntry() 绑定零改动)
  < 缝 (.dsh-slot-seam) 35
  < 槽前 (.dsh-slot-front) 55
  < 前爪 (.dsh-paw-front) 60
  < 火星 (canvas.dsh-spark) 65
  < 停止光环 (.dsh-stop-rim) 70
```

#### B. 完整封面预览层（父文档 `doc` 内 `#czCardOverlay`）
不修改 `#czCardOverlay`、`.cz-card-overlay-backdrop`、`.cz-card-popup` 外壳及 `test_practice_dsh_overlay_and_chips.py` 断言的 CSS 块，仅增强 `.cz-popup-art` 内部与新增同级放大赏析层：
```html
<!-- 在现有 .cz-popup-art 内动态挂载（保留原 <img> 节点作无 JS 兜底，JS 激活时切为 .is-disc-ready） -->
<div class="cz-popup-art is-disc-ready">
  <img id="czPopupHeroImg" ... hidden>
  <button type="button" class="dsh-ov-disc-btn" aria-expanded="false" aria-label="放大查看完整光盘封面">
    <span class="dsh-ov-disc-stage">
      <!-- 复用 __dshDiscSurface.create(doc, { uid: 'ov', variant: 'overlay' }) -->
      <span class="dsh-disc-edge"></span>
      <span class="dsh-disc-spin"><!-- svg[data-uid="ov"] --></span>
      <span class="dsh-disc-spec"><!-- spec svg[data-uid="ov"] --></span>
    </span>
  </button>
</div>

<!-- 挂在 #czCardOverlay 内、.cz-card-popup 同级（复用 #czCardOverlay 的 --cz-band-t/--cz-band-h 可视带） -->
<div class="dsh-ov-zoom" id="dshOvDiscZoom" hidden aria-hidden="true">
  <div class="dsh-ov-zoom-scrim"></div>
  <div class="dsh-ov-zoom-card" role="group" aria-label="完整光盘封面赏析">
    <div class="dsh-ov-zoom-disc">
      <!-- 复用 __dshDiscSurface.create(doc, { uid: 'zoom', variant: 'zoom' }) -->
    </div>
    <p class="dsh-ov-zoom-caption" id="dshOvZoomCaption"></p>
    <button type="button" class="dsh-ov-zoom-close" aria-label="收起大图">收起</button>
  </div>
</div>
```
> **无 ID 冲突铁律**（EGM `egm-implementation-readiness` §2.4）：卡槽（`uid='slot'`）、弹窗缩略圆盘（`uid='ov'`）、放大赏析圆盘（`uid='zoom'`）同在画布父文档 `doc` 中，所有 SVG `<defs>` ID 必须拼 `-${uid}` 后缀；`<textPath>` 同时设置 `href` 与 `xlink:href` 以兼容旧版 iPadOS WebKit。

### 3.2 双层 Token 架构与命名规范（Q3 决策）

采用**「CSS 表面视觉 Token 层 + 声明式 2D Manifest 数据层」**双层解耦：
- **为什么双层都要**：单靠 CSS 变量无法承载每个 `item × session` 的独立贴图 URL 与亮度标签；单靠数据映射表无法优雅响应 5 套全局皮肤（`light`/`ink`/`warm`/`night`/`plop`）和 3 套槽位（`hall-parts`/`visor-glass`/`blade-slot`）的光学联动。两层正交后，换皮肤只走 CSS 级联，加封面只加一条 manifest 数据。

#### Layer 1：CSS 表面视觉 Token（全部定义于 `disc-slot.css` 的 `.dsh-disc-root` 与 `.dsh-ov-disc-scope`）
```css
/* 默认浅色（light / warm / plop） */
.dsh-disc-root,
.dsh-ov-disc-scope {
  --disc-edge-hi: #FFFDF8;
  --disc-edge-mid: #F6EFE2;
  --disc-edge-lo: #E7DEC9;
  --disc-edge-stroke: rgba(212, 175, 55, 0.55);
  --disc-ring-primary: #FF6B6B;
  --disc-ring-secondary: #D4AF37;
  --disc-typo-fill: #2C3E50;
  --disc-typo-halo: rgba(255, 253, 248, 0.86);
  --disc-typo-sub-fill: rgba(44, 62, 80, 0.82);
  --disc-hub-outer: rgba(255, 253, 251, 0.72);
  --disc-hub-inner: rgba(232, 228, 220, 0.62);
  --disc-hub-stroke: rgba(44, 62, 80, 0.24);
  --disc-hole-fill: #1C2127;
  --disc-veil-color: 14, 18, 24;
  --disc-veil-alpha: 0;            /* 浅色皮肤默认零压暗 */
  --disc-sheen-opacity: 1;
  --disc-dark-rim-alpha: 0;        /* 仅深色皮肤 + dark 封面启用暖金提边 */
  --disc-badge-ring-bg: #F6EFE2;   /* L3 内窗兜底外环底色 */
}

/* 封面自带文字极性覆写（按每张封面实际画面反差指定，不靠猜） */
[data-disc-ink="light"] {
  --disc-typo-fill: #FFFDF8;
  --disc-typo-halo: rgba(20, 24, 30, 0.72);
  --disc-typo-sub-fill: rgba(255, 253, 248, 0.88);
}
[data-disc-ink="dark"] {
  --disc-typo-fill: #1E293B;
  --disc-typo-halo: rgba(255, 253, 248, 0.88);
  --disc-typo-sub-fill: rgba(30, 41, 59, 0.84);
}

/* 暗色皮肤（ink + night）：静止层按封面亮度分档压暗，零旋转层 filter */
:root[data-skin="ink"] .dsh-disc-root,
:root[data-skin="night"] .dsh-disc-root,
:root[data-skin="ink"] .dsh-ov-disc-scope,
:root[data-skin="night"] .dsh-ov-disc-scope {
  --disc-edge-hi: #2B323B;
  --disc-edge-mid: #232931;
  --disc-edge-lo: #181D23;
  --disc-edge-stroke: rgba(212, 175, 55, 0.36);
  --disc-hub-outer: rgba(35, 41, 49, 0.78);
  --disc-hub-inner: rgba(24, 29, 35, 0.82);
  --disc-hub-stroke: rgba(222, 215, 205, 0.24);
  --disc-hole-fill: #101419;
  --disc-sheen-opacity: 0.44;      /* 压低白光防发灰 */
  --disc-badge-ring-bg: #232931;
}
:root[data-skin="ink"] [data-disc-tone="light"],
:root[data-skin="night"] [data-disc-tone="light"] { --disc-veil-alpha: 0.28; }
:root[data-skin="ink"] [data-disc-tone="mid"],
:root[data-skin="night"] [data-disc-tone="mid"]   { --disc-veil-alpha: 0.14; }
:root[data-skin="ink"] [data-disc-tone="dark"],
:root[data-skin="night"] [data-disc-tone="dark"]  { --disc-veil-alpha: 0; --disc-dark-rim-alpha: 0.28; }

/* 烟玻槽位已有半透明玻璃罩，暗色下适度减弱叠暗避免过黑 */
:root[data-skin="ink"] .dsh-disc-root[data-slot="visor-glass"][data-disc-tone="light"],
:root[data-skin="night"] .dsh-disc-root[data-slot="visor-glass"][data-disc-tone="light"] {
  --disc-veil-alpha: 0.16;
}
```
> 其余主题微调（`[data-disc-theme="hall-gold" | "ink-wash" | "botanical" | "playful-pop" | "studio-mono"]`）仅覆写 `--disc-ring-primary` / `--disc-ring-secondary` / `--disc-badge-ring-bg`，不新增独立 DOM 结构。

#### Layer 2：声明式 2D 封面注册表（`src/kid_app/static/practice-dsh-assets/disc/disc-manifest.js`）
采用**同步 JS 清单**挂 `window.__DSH_DISC_MANIFEST`（随 `?v={{ dsh_v }}` 走浏览器缓存与 gzip，体积 <3KB），**严禁异步 `fetch('manifest.json')`**，彻底消除首帧「空盘 → 拉 JSON → 拉图」三段闪烁。

```javascript
window.__DSH_DISC_MANIFEST = {
  base: '/static/practice-dsh-assets/disc/covers/',
  // Session 规范化规则：剥离内嵌 BPM（如 "tu （♩=80）" → "tu"）、标点与多余空白
  // 防止老师调整作业速度导致已生成的独立封面失配
  byItemSession: {
    // 键支持 "itemId::normSession" 与 "itemKeyword::normSession"（跨环境防自增 ID 漂移）
    '1034::正常长音': { art: '1034_changyin_normal_v1.webp', tone: 'light', ink: 'dark',  theme: 'ink-wash',    accent: '#4ECDC4' },
    '1034::吹高音6':  { art: '1034_changyin_high6_v1.webp',  tone: 'mid',   ink: 'light', theme: 'hall-gold',   accent: '#FF6B6B' },
    '1343::tu':       { art: '1343_tuku_tu_v1.webp',         tone: 'mid',   ink: 'light', theme: 'playful-pop', accent: '#FF6B6B' },
    '1343::ku':       { art: '1343_tuku_ku_v1.webp',         tone: 'dark',  ink: 'light', theme: 'hall-gold',   accent: '#D4AF37' },
    // ... 首批 2–3 首标杆科目 × 其真实 sessions（人工挑定后写入）
  },
  // 可选：科目级独立默认封面（用于该科目新添/手输自定义 session 时）
  byItem: {
    '1034': { art: '1034_changyin_normal_v1.webp', tone: 'light', ink: 'dark', theme: 'ink-wash', accent: '#4ECDC4' }
  },
  // 关键词别名映射（当本地/生产 item_id 不一致时回落到稳定曲名关键词）
  itemAliases: {
    '吸气长音': '1034',
    '单吐tuku': '1343',
    '春耕曲': '1018',
    '茉莉花': '1020'
  },
  // 品类默认风格 token（供 L3 既有 badges/thumbs 兜底与 L4 程序化盘面使用）
  byCategory: {
    '基本功': { theme: 'ink-wash',    accent: '#4ECDC4', ring2: '#D4AF37' },
    '曲子':   { theme: 'hall-gold',   accent: '#FF6B6B', ring2: '#D4AF37' },
    '曲目':   { theme: 'hall-gold',   accent: '#FF6B6B', ring2: '#D4AF37' },
    '练习曲': { theme: 'studio-mono', accent: '#FF8C5A', ring2: '#2C3E50' }
  },
  empty:   { art: null, artKind: 'empty', tone: 'light', ink: 'dark', theme: 'studio-mono', accent: '#D4AF37' },
  default: { art: null, artKind: 'proc',  tone: 'light', ink: 'dark', theme: 'hall-gold',   accent: '#FF6B6B' }
};
```

#### 4 级确定性兜底解析链（`resolve(cur, rawSession, categoriesMap)`）
1. **空态判断**：`!cur` → 返回 `manifest.empty`（无科目静音刻纹空盘，避免首屏闪烁）。
2. **L1 `item × session` 精配**（`artKind: 'cover'`）：计算 `normSession = normalizeSessionKey(rawSession)`（剥离 `[（(]?\s*[♩♪♬]\s*[=＝]\s*\d+\s*[）)]?`、收拢空白与常见标点），按 `String(cur.id) + '::' + normSession` 查 `byItemSession`；未命中再按 `itemAliases` 命中关键词查 `aliasId + '::' + normSession`。
3. **L2 科目级精配**（`artKind: 'cover'`）：查 `byItem[cur.id]` 或别名对应 `byItem[aliasId]`（适配同科目下临时自定义 session）。
4. **L3 既有缩略图内窗兜底**（`artKind: 'badge'`）：调用 `parentWin().getSubjectHeroImg(cur)` 拿到 `/static/badges/thumbs/*.webp`（已覆盖 17+ 科目 + 2 大类），以**居中内窗徽章版式**叠加 `byCategory` 环带呈现（绝不拉伸满铺），外加确定性 hash 弧线纹理。
5. **L4 几何程序化兜底**（`artKind: 'proc'`）：无图或 `<image>` 加载失败（`onerror`）时，隐藏 `<image>`，露出底层参数化 SVG 盘面（基于 `hash(cur.id + normSession)` 生成确定性主弧与色点，零破图图标、零 console error）。

---

### 3.3 JS 注入点、跨 iframe 生命周期与防竞态设计

#### 文件职责拆分（收敛改动面）
| 文件 | 变更方式 | 职责 |
|---|---|---|
| `src/kid_app/static/practice-dsh-assets/disc/disc-manifest.js` | **新增** | 静态 2D 封面注册表 + `itemAliases` + `byCategory` + `normalizeSessionKey` 约定数据 |
| `src/kid_app/static/practice-dsh-assets/disc/disc-surface.js` | **新增** | 跨端共享无状态渲染器 `window.__dshDiscSurface`：`resolve()`、`create(targetDoc, { uid, variant })`、`update(handle, state)`（含 `artKey`/`textKey` 两级脏检查、`coverSeq` 预加载、XSS 安全 `textContent`、`onerror` 降级） |
| `src/kid_app/static/practice-dsh-assets/disc/disc-slot.js` | **增量修改** | 接入 `__dshDiscSurface`；新增 `readSessionText()`、`syncDiscSurface()`、`spinResetToZero()`、`playSwapDisc()`、`wireOverlayDisc()`、`pagehide` 生命周期清理；`__dshDisc` 追加 `refreshSurface` |
| `src/kid_app/static/practice-dsh-assets/disc/disc-slot.css` | **增量修改** | 末尾追加双层表面 token、5 皮肤光学适配、`data-disc-size` 响应降级与 `#czCardOverlay` 完整圆盘/放大赏析样式（严守现有测试红线） |
| `src/kid_app/templates/practice-dsh.html` | **极小接线（≤10 行）** | ① `tpl-A` 末尾在 `disc-slot.js` 前引入 `disc-manifest.js?v={{ dsh_v }}` 与 `disc-surface.js?v={{ dsh_v }}`；② `syncRunRailCard()` 末尾加 1 行推送 `aFrame?.contentWindow?.__dshDisc?.refreshSurface?.()`；③ `DSH_VERSION` 升版（同步更新测试版本号断言） |

> **关键极简决策（Why not load `disc-surface.js` twice?）**：因为 `disc-slot.js` 已拥有画布父文档 `doc = host.ownerDocument`，`wireOverlayDisc()` 可直接由 `disc-slot.js` 在 `doc` 中懒绑定 `#czCardOverlay .cz-popup-art` 与 `#dshOvDiscZoom`（用 `disc-surface.js` 同份实例传入 `doc` 和 `uid: 'ov' | 'zoom'`）。由此：
> - **`tpl-canvas` 无需再引入任何新 `<script>`，也无需改动 `tpl-canvas` 和 `mountSlot()` 的两份 `#czCardOverlay` HTML**（彻底规避双份 HTML 漂移与 `test_practice_dsh_overlay_and_chips.py` 断言风险！）；
> - `practice-dsh.html` 实际改动压缩到 **≤6 行**。
> - 边界兜底：当用户切换到「不含 A 卡」的自定义组合时，`#czCardOverlay` 无法被点开（无 A 卡即无盘面入口），保留原生 `<img>` 即可，零异常。

#### 生命周期与关键坑位防护（基于 EGM 源码审计）
1. **三层文档与 `session` 真源读取**：
   - `parentWin().content` 是块级 `let`，恒为 `undefined`！`readSessionText()` 必须按优先级读取：
     1) `parentWin().__czPracticeReady()` 返回对象的 `.content`；
     2) 回落 A 卡自身 `document.getElementById('dashSessionText')?.textContent`，若为 `'--'` 或 `data-empty="1"` 则视为空串 `''`。
   - 触发刷新点：
     - `syncRunRailCard()` 推送调用 `__dshDisc.refreshSurface()`（0ms 零延迟）；
     - A 卡 `#dashSessionText` 挂载 `MutationObserver`（`childList`, `characterData`, `subtree`, `attributes: ['data-empty']`）；
     - 既有 `watchPawSkin()` 观察 `doc.documentElement`（父文档，严格早于 A 卡变更！）的 `data-skin`，回调内同步调用 `syncDiscSurface()`；
     - 既有 `updateStaticBar()`（400ms 轮询兜底）与 `applyMode()` 均调用 `syncDiscSurface()`。
2. **两级脏检查 + 单调 `coverSeq` 预加载防闪白/乱序**：
   - `artKey = skin + '|' + (cur ? cur.id : 'empty') + '|' + normSession + '|' + spec.artUrl + '|' + spec.artKind`
   - `textKey = titleText + '|' + subText + '|' + sizeTier`
   - 仅当 `artKey` 变化时递增 `handle.coverSeq`，创建离屏 `new Image()` 执行预加载（优先 `img.decode()`），回调中校验 `seq === handle.coverSeq` 后再切换 `<image>` 的 `href`；旧图在加载期间保留，**零白闪、零乱序贴错图**。
   - 仅 `textKey` 变化时原地写 `.textContent`，不销毁任何 SVG 节点。
3. **退盘 `0°` 自动归正（`spinResetToZero`）**：
   - `playPause()` 保持自然刹停在当前角（维持真实暂停中断感）。
   - `playEject()` 在 `tl.call(...)` 中调用 `spinBrake(DUR.ejectBrake, function () { spinResetToZero(DUR.eject - DUR.ejectBrake); })`（**严禁改动 `onComplete: function () { ejectTl = null; }`**）：
     - 先 `gs.killTweensOf(spinTween); spinTween.kill(); spinTween = null; spinScale = 0;` 彻底清除 `+=360` 循环缓存；
     - 计算当前角归一化 `norm = ((curRot % 360) + 360) % 360`，在 `reduced` 或 `|norm| < 0.5` 时瞬时 `gs.set(spin, { rotation: 0 })`，否则沿最短角路径补间回 `0°` 并在回调中归整为 `0`。
   - `spinStart()` 入口先调用 `killSpinReset()`，防止用户退盘中途秒点「开始」导致 tween 抢控。
4. **准备态轻量换碟动效（`playSwapDisc`）与 `ResizeObserver` 互斥**：
   - 仅当同时满足 `mode === 'prep' && !reduced && hasMountedOnce && prevArtKey && prevArtKey !== nextArtKey` 时触发（**首帧挂载、组合重建、计时恢复一律传 `animate: false`，绝不误播**）。
   - 动效：`swapTl` 将 `.dsh-disc-move` 向下轻沉 `+22px`（110ms `power2.in`）→ 同步换面并 `spinResetToZero(0)` → 轻弹回 `prepY()`（150ms `power2.out`），总长 **260ms**。
   - **竞态守卫**：`swapTl` 纳入 `killTl()`；`measure()` 中的覆盖守卫改为 `if (insertTl || ejectTl || swapTl) applyClaws();`（防止曲名换行触发 `#panel` `ResizeObserver` 把换碟动画半路掐死）。
5. **跨 iframe 生命周期清理（`pagehide`）**：
   - 组合切换会销毁重建 A 卡 iframe。`disc-slot.js` 必须注册 `window.addEventListener('pagehide', cleanup)`，统一 `disconnect()` 挂在 `doc` 上的 `moSkin`、`stageMO`、A 卡 `moSession`、`ro`，`clearInterval` 轮询定时器，`stopSparks()`，`killTl()`，并清理在 `#czCardOverlay` 上绑定的事件监听，彻底消灭内存泄漏。
6. **XSS 与 XML 安全**：
   - `cur.name` 与家长/孩子自定义 `session` 文本一律通过 `node.textContent = ...` 注入 SVG `<textPath>`，**严禁**拼接进入 `innerHTML`。

---

### 3.4 素材生产管线：网络调研 → Hermes `image_gen` → 人工挑定 → 落盘

#### 版权与原创设计约束
- 网络调研仅用于建立风格参考板（提取**构图比例、色彩搭配、纸张/油墨印刷质感、东方器乐或童趣视觉母题**）。
- **不直接搬运网络原图，不以受版权保护的商业专辑封面作为图生图临摹对象**；所有盘面底图均由 Hermes 文生图（或基于本项目自有原创素材的风格迁移）原创产出。

#### 端到端 5 步生产流（单 Sprint 双泳道并行，绝不阻塞 grok）
1. **Step 1 · 风格调研与标杆选品（0.5 天）**
   - 选定首批 **2–3 首标杆科目 × 其真实 sessions**（建议：`1034 吸气长音` 2 环节 + `1343 单吐tuku` 2 环节 + 1 首当前在练乐曲如 `春耕曲`/`茉莉花` 2–3 环节，合计 6–8 张独立封面）。
   - 产出简版 Moodboard 笔记（记录每个 `item × session` 的意象、主色调、明暗分档 `tone` 与风格词，确保同科目各 session 同主题但独立构图）。
2. **Step 2 · CD 盘面专用 Prompt 模板（核心规范）**
   - 复用 `dizical-image-style` 的色彩审美经验，但**彻底砍掉 `badge-image` 的洋红底 `#FF00FF` + `matte_v2` + `rembg` 抠图链路**（CD 由前端 SVG `<clipPath r="97">` 与中心轴孔遮罩精准裁圆，无抠图返工风险！）。
   - 通用 Prompt 骨架：
     ```text
     Square 1:1 full-bleed circular CD disc label artwork for a Chinese bamboo flute (dizi) practice piece: {SUBJECT_AND_SESSION_MOTIF}.
     Style: {STYLE_DIRECTION}, tactile matte print paper & subtle metallic ink texture, vibrant yet refined kid-friendly editorial illustration.
     Composition rules (strict):
     - Full-bleed edge-to-edge artwork filling the entire square canvas (no outer frame, no border, no drop shadow, no mockup CD jewel case).
     - Keep the center 34% circular zone calm/low-detail (will be covered by the physical CD spindle hub).
     - Place the main visual focal interest in the upper half arc (radius 40%-78%) so it shines when half-inserted into a slot.
     - Keep the outer 15% rim clean and uncluttered for curved typography overlay.
     - STRICTLY NO TEXT, NO LETTERS, NO CHINESE CHARACTERS, NO NUMBERS, NO WATERMARKS anywhere in the image.
     ```
3. **Step 3 · Hermes 批量出图（Nous subscription 额度）**
   - 每个 `item × session` 生成 2–3 张候选（`aspect_ratio="square"`）：
     ```bash
     hermes chat -q "<FILLED_PROMPT>" -t image_gen --profile dizical -Q --yolo
     ```
   - （若在 Hermes 内部会话执行，直接调用内置 `image_generate(prompt=..., aspect_ratio="square")` 避免被 `dizical` profile 默认路由拦截，详见 `badge-image/SKILL.md` §4。）
4. **Step 4 · 人工挑定 + 离线预处理与门禁**
   - dad 从每组候选中挑定 1 张，执行轻量后处理（Pillow / `cwebp`）：
     - 居中缩放至 **`640×640` WebP**（quality 84，单张目标 `25–60KB`，Retina 2x 覆盖最大 320px 盘径）；
     - 抽检无内嵌乱码文字、无白边外框；
     - 自动计算画面上半圆（`y < 0.5H`, `r ∈ [0.35R, 0.95R]`）Rec.709 感知亮度均值与 P85 分位，标定 `tone`（`<0.38` → `dark`，`0.38–0.68` → `mid`，`>0.68` → `light`）与文字极性 `ink`（`light` / `dark`）。
5. **Step 5 · 落盘与双泳道合流**
   - 图片落盘至 `src/kid_app/static/practice-dsh-assets/disc/covers/{itemId}_{sessionSlug}_v1.webp`（全小写 ASCII，禁中文文件名）。
   - 追加对应记录到 `disc-manifest.js`。
   - **工程零阻塞保障**：grok Day 1 先用 mock manifest（指向 2 张本地占位图/既有 `badges/thumbs`）开发完整个渲染管线、动效、暗色适配与测试；美术挑图落盘后仅替换 `covers/*.webp` 与 `disc-manifest.js` 即可直接合流交付。

---

## 4. 视觉与交互规格

### 4.1 尺寸与径向功能分区（`viewBox="-100 -100 200 200"`）

| 径向区域（SVG 单位） | 占盘半径比例 | 功能定义 | 准备态（`y ∈ [-100, 0]`） | 计时态（`y ∈ [-100, -40]`） |
|---|---|---|---|---|
| `r ∈ [0, 14]` | `0–14%` | 物理中心轴孔（`--disc-hole-fill`） | 贴近卡槽缝，露上半孔 | 完全沉入卡槽 |
| `r ∈ [14, 32]` | `14–32%` | 聚碳酸酯透明夹环 + 内圈压线 | 完整露上半环，强化实体 CD 质感 | 完全沉入卡槽 |
| `r ∈ [36, 52]` | `36–52%` | **次信息丝印弧**（`session · No.xxxx`），角度 `-142° ~ -38°` | 稳居中心夹环上方、龙爪下方净空区，清晰可读 | 大部沉入卡槽，旋转时不频闪晃眼 |
| `r ∈ [34, 74]` | `34–74%` | **独立封面主视觉黄金区**（满幅延展至 `r = 97`） | 上半主图完整呈现 | 顶部 30% 月牙随盘旋转展示流动色彩 |
| `r ∈ [74, 86]` | `74–86%` | **主曲名丝印弧**（曲目名），角度 `-112° ~ -68°`（避开 `-120°/-60°` 龙爪咬合点） | 正中悬于顶冠，静止一眼可读 | 随盘面 3s/圈持续旋转掠过 30% 露出弧，兑现「曲名贴在盘上跟着转」 |
| `r ∈ [88, 97]` | `88–97%` | 盘缘细环与韵律装饰微弧（`--disc-ring-primary/secondary`） | 勾勒盘缘与金框/龙爪衔接 | 高速旋转时形成清晰边缘韵律环 |

- **L3 兜底（`artKind="badge"`）特殊布局**：中心内窗 `r = 28` 上移圆心至 `(0, -48)`（或 `r ∈ [34, 68]` 居中徽章窗），外围为 `--disc-badge-ring-bg` 印刷环带，确保 72px 级 `badges/thumbs/*.webp` 显示尺寸 ≤84px，零锯齿发糊。

### 4.2 配色、字体与对比度
- **字族**：
  - 主曲名弧：继承 `--font-serif`（`"Songti SC", "STSong", Georgia, serif`），字重 `700`，字号 `11.5` SVG units（对应 `D=280px` 时约 `16px`），字距 `0.06em`，超过 9 字自动尾部截断 `…`；
  - 次信息弧（session + `No.xxxx`）：`--font-base` + 数字段 `tabular-nums`，字重 `600`，字号 `7.5` SVG units（`D=280px` 时约 `10.5px`），超过 14 字截断 `…`。
- **多变封面上的对比度保证（WCAG AA ≥ 4.5:1）**：
  - `<text>` 统一使用 `paint-order: stroke fill; stroke: var(--disc-typo-halo); stroke-width: 2.6; stroke-linejoin: round;`——在文字边缘形成贴合字形的柔光油墨衬底，不破坏封面画面完整性，同时确保任意亮暗花纹上文字对比度 ≥ 4.5:1。
  - 非文本关键结构（轴孔边界、盘缘轮廓、放大按钮焦点环）对比度 ≥ 3:1。

### 4.3 动效时长与缓动
| 动效 | 触发条件 | 时长 & 缓动 | `prefers-reduced-motion: reduce` |
|---|---|---|---|
| 插盘/旋转/刹停/退盘位移 | 既有 `mode` 变更 | **严格沿用既有 `DUR` 与 `SPIN_PERIOD = 3.0`** | 沿用既有 `0.01s` 瞬切 |
| 退盘 `0°` 归正（`spinResetToZero`） | `playEject()` 刹停后 | `0.50s`（`DUR.eject - DUR.ejectBrake`），`power2.out` | 瞬时 `gs.set(spin, { rotation: 0 })` |
| 准备态换碟微动效（`playSwapDisc`） | `mode === 'prep'` 且用户切曲/切 session | 下沉 `110ms power2.in` + 换面 + 回浮 `150ms power2.out`（共 `260ms`） | 瞬时换面（`0ms`） |
| 封面图切换淡入 | `img.decode()` 就绪后 | `160ms ease-out`（`opacity 0 → 1`） | 瞬时切换（`0ms`） |
| Overlay 内完整 CD 点击放大/收起 | 点击 `.dsh-ov-disc-btn` / 收起按钮 / `Esc` | 展开 `240ms cubic-bezier(0.22, 1, 0.36, 1)`；收起 `180ms ease-out`；赏析缓慢自转 `12s/rev linear` | 无缩放过渡、关闭赏析自转 |

### 4.4 无障碍（Accessibility）
- **触控热区 ≥ 44×44px**：
  - `.dsh-disc-hit`：维持既有露出弧热区（即使最小 `D=120px` 计时态也有 `120 × 36px`；正常 iPad/手机 `D ≥ 220px` 时 `≥ 220 × 66px`，满足 ≥44px）。
  - `#czCardOverlay` 内 `.dsh-ov-disc-btn`：尺寸 `112×112px`（移动端 `92×92px`），远大于 44×44px。
  - `.dsh-ov-zoom-close` 按钮：`min-width: 88px; min-height: 44px;`。
- **键盘与读屏**：
  - `.dsh-disc-hit` 保持 `type="button"`、`aria-label="查看曲目完整信息"` 及 `:focus-visible` 2px 描边。
  - `.dsh-ov-disc-btn` 带 `aria-expanded="false|true"`、`aria-label="放大查看完整光盘封面"` 及 `:focus-visible` 2px `#FF6B6B` 描边。
  - `Esc` 分层关闭：若 `#dshOvDiscZoom` 处于打开态，先收起放大层并把焦点还给 `.dsh-ov-disc-btn`；否则才关闭 `#czCardOverlay`。
  - 所有装饰性 SVG（盘面插画与高光）标 `aria-hidden="true"`，避免读屏重复播报（文字信息已在 `#dshStaticBar` 与 `#czCardOverlay` 元信息区可读）。

### 4.5 暗色皮肤（`ink` / `night`）与三槽位适配
- **核心原则**：保留每张封面的独特色彩记忆点，**不做一刀切黑白化，不在旋转层挂 `filter`**（避免 Safari/WebKit 每帧离屏重绘导致与 220 粒子 Canvas 火星叠加掉帧）。
- **实现**：静止层 `.dsh-disc-spec` 内的 `circle.dsh-spec-veil` 读取 `--disc-veil-alpha`：
  - `tone="light"`（亮底手绘/淡彩）→ `rgba(14,18,24,0.28)` 柔光压暗；
  - `tone="mid"`（撞色贴纸）→ `rgba(14,18,24,0.14)` 轻度收敛；
  - `tone="dark"`（深墨漆金）→ `0` 压暗 + 开启 `--disc-dark-rim-alpha: 0.28` 暖金极细内轮廓，避免「黑融黑」。
- 高光层 `--disc-sheen-opacity` 在暗色下由 `1` 降至 `0.44`，防止白雾盖灰；`.dsh-disc-edge` 底盘同步切深墨 `#232931`，杜绝加载空窗闪白边。
- 同步覆盖 `data-skin="ink"` 与 `data-skin="night"`，同时验证 `warm`、`plop` 浅系皮肤。

---

## 5. 响应式降级策略

基于 `disc-slot.js` 的 `measure()` 实测盘径 `metrics.d`（写入 `.dsh-disc-root[data-disc-size="lg|md|sm"]`），精准覆盖三大类视口：

| 视口档位 | 典型设备 / `data-vp` | A 卡宽 & 实测盘径 `D` | `data-disc-size` | 卡槽盘面降级规则 | `#czCardOverlay` 完整圆盘规格 |
|---|---|---|---|---|---|
| **宽屏 / iPad 横屏** | `1024×768` / `1133×744` / 桌面（`vp=1133`） | A 卡 `400–420px`，`D ≈ 290–330px` | `lg`（`D ≥ 260px`） | 完整呈现：独立封面 + 主曲名弧 + 次信息（session·编号）弧 + 装饰微环 + 中心夹环 | 弹窗圆盘 `112px`；点击放大赏析 `280px` |
| **iPad mini 窄屏 / 竖屏** | `744×1133` / `vp=744` 或横排多卡窄列 / `vp=440` | A 卡 `260–420px`，`D ≈ 180–259px` | `md`（`180 ≤ D < 260px`） | **隐藏次信息弧（session·编号）与装饰微环**；主曲名弧字号微提（`12.5` SVG units，截断 ≤7 字），保主图与中心夹环清晰不挤 | 弹窗圆盘 `96px`；点击放大赏析 `min(240px, 66vw)` |
| **手机小屏 / 极窄窗口** | `393×852` / `375×667` / 极端窄容器 | `D < 180px`（最低 `120px`） | `sm`（`D < 180px`） | **隐藏全部盘面弧形文字**（避免缩至 `<8px` 发糊）；保留独立封面主图 + 高对比外缘色环 + 简洁轴孔（曲名由常驻 `#dshStaticBar` 完整承载） | 弹窗圆盘 `86px`（与原 `.cz-popup-art` 等宽，零挤压元信息）；点击放大赏析 `min(220px, 68vw)`，严格锚定 `--cz-band-h` 绝不溢出 |

> 特别说明：`#czCardOverlay` 在 440/393 手机竖屏处于 3000px 高 feed 画布中，`.dsh-ov-zoom` 作为 `#czCardOverlay` 内部绝对定位子层，天然复用 `--cz-band-t` / `--cz-band-h` 可视带居中，**永不出现脱离可视区的问题**。

---

## 6. 回归风险清单与验证方法

### 6.1 绝对不可破坏的既有行为红线
以下既有机制与契约**严禁触碰或改变**：
1. **层序契约**：`金框 5 < 槽后 8 < 后爪 10 < 光盘 20 < 缝 35 < 槽前 55 < 前爪 60 < 火星 65 < 停止光环 70`。
2. **磁盘旋转与物理参数**：`SPIN_PERIOD = 3.0`、`DUR` 全部时长、`PREP_EXPOSE = 0.50`、`RUN_EXPOSE = 0.30`、`metrics.d = Math.max(120, panelW * 0.8)`、`panelTopLine()` 咬合线算法。
3. **停止光环**：`.dsh-disc-root.is-stopping .dsh-stop-rim` 与 `dshStopGlow` 动画及 `reduced-motion` 禁用规则。
4. **火星随机化与渲染契约**：`SPARK_SPEC` 全字段、`spawnCarrier`/`spawnEmber`/`spawnFork`/`sparkRibbon`/`drawSparks`/`contacts`/`gauss` 全部逻辑与函数排列顺序。
5. **命中区盒模型与绑定**：`.dsh-disc-hit` 必须是 `.dsh-disc-bay` 直接子级（`bay.appendChild(hit);`），盒模型 `0.50D`（prep）/ `0.30D`（run/pause），点击绑定 `openSubjectEntry()`。
6. **龙爪裁切与刚体解算**：`PAW` 实测锚点、8 张龙爪 PNG 档位、`clawFrame()`、`buildPawClipPath()`、CSS inset fallback、`.dsh-gold-rim` 2px 厚度与无 `box-shadow`。
7. **面板垂直补偿分档与顶栏搬运**：`releasePanelFoot()` 内 `@container dash` 四档规则（`max-height: 500/450`、`min-height: 501-509/510-680`）、`#bpmToggleBtn` 搬入 `#dshStaticBar` 逻辑与 44px `::after` 命中热区。

### 6.2 现有 Pytest 精确断言雷区对照表（grok 必读）

| 测试文件 & 测试名 | 易踩断言 | 规避措施 |
|---|---|---|
| `test_practice_dsh_disc_slot.py::test_version_bumped_and_host_geometry_untouched` | `assert "var DSH_VERSION = 'v3.78';" in DSH` | 升版至 `'v3.79'` 时同步更新此断言，并用 `rg "v3\.78" tests/` 查漏 |
| `test_practice_dsh_disc_slot.py::test_disc_layer_is_linked_from_a_card_only` | `assert DSH.count("disc-slot.js") == 1` | 绝不在 `tpl-canvas` 二次引入 `disc-slot.js` |
| `test_practice_dsh_disc_slot.py::test_spark_spec_ranges_caps_and_draw_contract` | 禁用 `createLinearGradient`/`createRadialGradient`（全局字符串检查）；切片 `sparkRibbon`→`drawSparks`→`sparkFrame` 与 `contacts`→`gauss` | 新代码不写 Canvas 渐变（SVG `<linearGradient>` 无影响）；不在上述函数之间插新函数 |
| `test_practice_dsh_disc_slot.py::test_sparks_pad_matches_css_and_timeline_resets` | `onComplete: function () { insertTl = null; }` 与 `ejectTl = null` | 0° 归正放 `tl.call(...)`，不改动 `onComplete` 原文 |
| `test_practice_dsh_disc_slot.py::test_old_slot_and_production_controls_stay` | `"dial-knob" not in CSS`、`.knob not in CSS` | `disc-slot.css`（含注释！）不出现这两个子串 |
| `test_practice_dsh_disc_slot.py::test_bpm_moved_into_static_bar_and_rim_stroke_tokens` | `.dsh-gold-rim` 块内禁 `box-shadow` | 不碰 `.dsh-gold-rim` |
| `test_practice_dsh_disc_slot.py::test_panel_main_vertical_compensation_two_tier_all_modes` | 切片 `releasePanelFoot()` 内 `501px` 到 `'}';` 禁出现 `transform`/`margin`/`scale(`/`[data-mode` | 新 CSS 一律写进 `disc-slot.css`，不追加进 `releasePanelFoot()` |
| `test_practice_dsh_overlay_and_chips.py::test_popup_width_and_height_follow_visible_band` 等 | 切片校验 `.cz-card-overlay` / `.cz-card-overlay-backdrop` / `.cz-card-popup` 块；Node 沙箱独立跑 `closeCardOverlay()` | 不改动上述 3 个 CSS 块；不给 `closeCardOverlay()` 加未判空的全局依赖；优先用 `disc-slot.js` 动态增强 `.cz-popup-art`，不动双份 `#czCardOverlay` 静态 HTML |

### 6.3 可执行验证命令

```bash
# 1. JS 语法静态检查（全部新增与改动脚本）
node --check src/kid_app/static/practice-dsh-assets/disc/disc-manifest.js \
  && node --check src/kid_app/static/practice-dsh-assets/disc/disc-surface.js \
  && node --check src/kid_app/static/practice-dsh-assets/disc/disc-slot.js

# 2. 版本号一致性检查（避免残留旧版本断言）
rg "v3\.78" src/ tests/

# 3. 必过单元测试（全部 practice-dsh 契约回归）
python -m pytest tests/test_practice_dsh*.py -q

# 4. 单文件精准回归（含新增封面契约测试）
python -m pytest tests/test_practice_dsh_disc_slot.py tests/test_practice_dsh_overlay_and_chips.py -v

# 5. 资产体积与尺寸门禁校验（所有 covers/*.webp 须 640×640 且 ≤ 60KB）
python3 -c "
from pathlib import Path
from PIL import Image
for p in sorted(Path('src/kid_app/static/practice-dsh-assets/disc/covers').glob('*.webp')):
    kb = p.stat().st_size / 1024
    w, h = Image.open(p).size
    assert (w, h) == (640, 640) and kb <= 60, f'{p.name}: {w}x{h}, {kb:.1f}KB'
    print(f'OK {p.name}: {w}x{h}, {kb:.1f}KB')
"
```

**Playwright / 真机必验 6 项运行时断言**（启动 `uvicorn src.kid_app.app:app --port 8765`）：
1. **零重复 SVG ID**：打开 `#czCardOverlay` 并展开放大赏析后，画布文档 `cd` 内所有 `[id]` 去重长度 === 总长度。
2. **退盘 `0°` 归正 & 暂停不跳变**：`prep → run`（转 1.5s）→ `pause`（验证原地停在非 0°）→ `resume`（连续续转无回跳）→ 结束回 `prep`（验证 `gsap.getProperty(spin, 'rotation') === 0`）。
3. **跨 `item × session` 独立封面切换零白闪**：在标杆科目下切换两个 session，校验封面图切换为两张不同 `.webp`、无空白闪烁、旋转未重置错乱。
4. **空态 & 404 兜底**：首开 `cur === null` 显示静音刻纹空盘；拦截 `.webp` 返回 404 时静默退回 SVG 程序化盘面，零 console error。
5. **多皮肤 × 多视口 × 3 槽位**：验证 `light` / `ink` / `night` × `1133` / `744` / `440` × `hall-parts` / `visor-glass` / `blade-slot` 下暗色不刺眼、暗图不发黑、手机 `sm` 档隐藏细字不糊、`.dsh-disc-hit` 点击正常开 `#czCardOverlay`。
6. **`Esc` 分层关闭 & 无障碍**：打开 `#czCardOverlay` → 点圆形 CD 放大赏析 → 第一次按 `Esc` 仅收起放大层且焦点归位 → 第二次按 `Esc` 关闭 `#czCardOverlay`。

### 6.4 给 grok 的单 Sprint 实施顺序
1. 新增 `disc-manifest.js`（首日可先放 2 条 mock/测试记录，待美术挑图后替换为首批标杆 `covers/*.webp`）与 `disc-surface.js`（含 4 级兜底、`uid` 隔离、`artKey`/`textKey` 脏检查、安全 `textContent`）。
2. 更新 `disc-slot.css` 末尾区块（双层 token、`ink`/`night` 静止层压暗、`data-disc-size` 降级、overlay 圆形 CD 与放大赏析样式）。
3. 更新 `disc-slot.js`（挂载 `__dshDiscSurface`、`readSessionText()`、`spinResetToZero()`、`playSwapDisc()`、`wireOverlayDisc()`、`pagehide` 清理）。
4. 极小改动 `practice-dsh.html`（≤6 行：`tpl-A` 引入两脚本 + `syncRunRailCard()` 推送 + `DSH_VERSION` 升版）。
5. 补齐 `tests/test_practice_dsh_disc_slot.py` 新契约断言，跑通全部 pytest + `node --check` + Playwright 6 项验证。

---

## 7. 非目标（Out of Scope）

以下内容**明确不在本次 Sprint 范围内**，防止范围蔓延：
1. **后端 DB Schema 与管理后台**：不新建 `disc_covers` 表、不加上传/审核 API、不复制 `/config/badge` 的 COS 草稿与 CAS 推送工作流。
2. **AI 抠图管线**：不复用 `badge-image` 的洋红底 `#FF00FF`、`matte_v2()` 或 `rembg` 去背流程（CD 满出血正方形由前端裁圆）。
3. **全量活跃科目生图**：本期只交付 2–3 首标杆科目 × 其真实 sessions，不对全部 15–20 个活跃科目一次性批量出图。
4. **手动换皮选择器 UI**：不做面向孩子的「贴皮商城/手动切主题面板」与 `localStorage` 贴皮偏好记忆（封面由当前 `cur × session` 自动驱动）。
5. **动态转速与物理重构**：不按 BPM 改动 `SPIN_PERIOD = 3.0`（避免破坏火星切向速度公式），不做文字反向自稳（counter-rotation），不做运行时 Canvas 像素合成/取色（ColorThief）或 WebGL 彩虹着色器。
6. **长按手势与新全局弹窗**：不在 `.dsh-disc-hit` 上增加长按赏析手势，不向 `CZ_MODAL_IDS` 新增独立全屏模态框。
7. **`plop-ui` 手绘分支合并**：不跨分支耦合 `practice-frontend` 的 `plop-ui` 皮肤改造（仅通过现有 CSS token 保持前向兼容）。

---

## 8. EGM 多视角并行审查采纳纪要

| 视角（Goldfish） | 挖出的关键问题 / 洞见 | 本方案落点 |
|---|---|---|
| `egm-inventive-catalyst` | 发现现网 `playEject()` 不归零旋转角导致退盘文字倒立；提出按封面亮度分档在静止层做暗室压暗；提出 `img.decode()` 双缓冲防白闪 | §3.3 `spinResetToZero()`、§3.2/§4.5 `tone` 分档静止压暗、§3.3 `coverSeq` 预加载 |
| `egm-design` | 发现 `let content` 未挂 `window`、`cur === null` 空态、老师改 BPM 导致 session key 漂移、`swapTl` 与 `ResizeObserver` 抢控、`pagehide` MO 泄漏、72px `badges/thumbs` 拉大发糊、动态印字 XSS、`night` 暗色皮肤遗漏 | §3.2 `normalizeSessionKey()` + L3 内窗兜底、§3.3 `readSessionText()` + `swapTl` 守卫 + `pagehide` + `textContent`、§4.5 覆盖 `ink` + `night` |
| `egm-implementation-readiness` | 逐行核验 `test_practice_dsh_disc_slot.py` 与 `test_practice_dsh_overlay_and_chips.py` 全部字符串/切片/Node 沙箱红线；发现同父文档下卡槽与 overlay 的 SVG `<defs>` ID 冲突风险；论证同步 JS manifest 优于异步 fetch | §3.1 `uid` 前缀隔离、§3.2 同步 `disc-manifest.js`、§6.2 精确 pytest 红线对照表 |
| `egm-zoom-out` | 砍掉洋红抠图/DB/COS/新全局 Modal 等 YAGNI；提出 Prompt 严禁内嵌文字 + 双泳道解耦工程与美术；压缩 `practice-dsh.html` 改动至 ≤6 行 | §3.3 极小接线方案、§3.4 双泳道无抠图生图流、§7 Out of Scope |


---

## 9. 独立 Review 结论（agy Neon High）

> **Review 性质**：Phase 1 只读独立复核（对照真实源码与全部 `tests/test_practice_dsh*.py` 断言逐行核验；未改动 `src/` 及正文 §1–§8）
> **总体裁定**：**有条件通过（Conditional Approve）**——整体架构方向、双层 Token、无抠图 Hermes 管线、`uid` 防冲突、零旋转 `filter` 与 `practice-dsh.html` 极小接线方案可行；但复核共发现 **5 项 P0 阻断**（均**需要立刻通知 grok 修正**，否则会直接击穿既有 pytest 断言或引发暗色/交互 Bug）、**5 项 P1 应改**、**3 项 P2 建议**。

### 9.0 源码一致性核验通过项（已确认属实，无漂移）
- 层序契约 `金框 5 < 槽后 8 < 后爪 10 < 光盘 20 < 缝 35 < 槽前 55 < 前爪 60 < 火星 65 < 停止光环 70`（`disc-slot.css:3, 33, 47, 114, 129, 134, 159, 167, 321, 326`）属实。
- `metrics.d = Math.max(120, panelW * 0.8)`（`disc-slot.js:657`）、`panelTopLine()`（`disc-slot.js:444-453`）、`PREP_EXPOSE = 0.50` / `RUN_EXPOSE = 0.30`（`disc-slot.js:43-44`）、`SPIN_PERIOD = 3.0`（`disc-slot.js:24`）、`SPARK_SPEC`（`disc-slot.js:47-53`）属实。
- `releasePanelFoot()` 内 `@container dash` 四档规则（`max-height: 500/450`、`min-height: 501-509/510-680`，`disc-slot.js:173-204`）属实。
- `practice-dsh.html` 中 `#czCardOverlay`（L6088）、`.cz-popup-art`（L3475, L6099, L26061）、`getSubjectHeroImg()`（L7282-7325，覆盖 17 项 + 2 大类）、`paintDashSession()`（L8154）、`window.__czPracticeReady`（L8240）、`syncRunRailCard()`（L8524）、`window.__DSH_ASSET_V`（L14938）、`DSH_VERSION = 'v3.78'`（L23936）均属实。

---

### 9.1 P0 阻断（不改会导致 grok 测试直接红或运行时缺陷）

#### P0-1 · 【需要立刻通知 grok 修正】遗漏 `test_practice_dsh.py` 的静态资源总数硬断言 `len(asset_urls) == 22`
- **问题**：§3.3 与 §6.4 要求在 `practice-dsh.html` 的 `tpl-A` 末尾新增 2 个 `<script>` 引用（`disc-manifest.js?v={{ dsh_v }}`、`disc-surface.js?v={{ dsh_v }}`），但 §6.2 雷区表漏掉了 `test_practice_dsh.py` 对 `/static/practice-dsh-assets/` 总引用数的硬编码断言。grok 按文档接入后，`pytest tests/test_practice_dsh*.py` 会立刻在该用例失败（实测 24 ≠ 22）。
- **证据**：`tests/test_practice_dsh.py:505`（`test_asset_cache_version_follows_dsh_version`）：
  ```python
  asset_urls = re.findall(r'/static/practice-dsh-assets/[^"\')\s]+', html)
  assert len(asset_urls) == 22, "增删资源引用时同步改这个数（并确认新引用带 ?v=）"
  ```
- **改法**：在 §6.2 雷区表与 §6.4 第 5 步追加此条目：在 `tpl-A` 新增 2 处 `?v={{ dsh_v }}` 引用后，必须同步将 `tests/test_practice_dsh.py:505` 的 `22` 更新为 `24`（同时保留 `?v={{ dsh_v }}` 使第 506–508 行版本一致性断言通过）。

#### P0-2 · 【需要立刻通知 grok 修正】升版 `DSH_VERSION = 'v3.79'` 遗漏另外 2 个测试文件的硬编码断言
- **问题**：§6.2 只点名了 `test_practice_dsh_disc_slot.py` 的 `v3.78` 断言；实际仓库中共有 **3 个测试文件**写死了 `var DSH_VERSION = 'v3.78';`，只改 1 处必然红 2 条单测。
- **证据**：
  - `tests/test_practice_dsh_disc_slot.py:27`：`assert "var DSH_VERSION = 'v3.78';" in DSH`
  - `tests/test_practice_dsh_popout_data.py:33`：`assert "var DSH_VERSION = 'v3.78';" in src`
  - `tests/test_practice_dsh_r13_fixes.py:536`：`assert "var DSH_VERSION = 'v3.78';" in DSH`
- **改法**：在 §6.2 雷区表与 §6.4 第 5 步显式列出上述全部 3 个文件及行号，升版 `'v3.79'` 时同步更新三处。

#### P0-3 · 【需要立刻通知 grok 修正】`Esc` 分层关闭未指定捕获阶段，会导致「一按全关」或击穿 `test_practice_dsh_overlay_and_chips.py` 切片断言
- **问题**：§4.4 与 §6.3 要求「放大态第一次按 `Esc` 仅收起 `#dshOvDiscZoom`，第二次才关 `#czCardOverlay`」。但画布已在 `DOMContentLoaded` 时于 `cd` 上绑定了冒泡阶段 `keydown` 监听直接调 `closeCardOverlay()`；若 grok 在 `disc-slot.js` 后绑冒泡监听，画布监听先执行会一按全关；若 grok 直接改 `practice-dsh.html:8778-8784`，又可能破坏 `test_practice_dsh_overlay_and_chips.py` 的源码切片断言。
- **证据**：
  - `src/kid_app/templates/practice-dsh.html:8778-8784`：`cd.addEventListener('keydown', (ev) => { ... if (ov && ov.classList.contains('is-open')) { closeCardOverlay(); } });`
  - `tests/test_practice_dsh_overlay_and_chips.py:177-180`：`esc = _block("  if (cd && !cd.__czOverlayEscBound) {", "}\nwindow.openCardOverlay")`
- **改法**：在 §3.3 与 §4.4 明确规定：`wireOverlayDisc()` 对画布 `doc` 注册 `keydown` 监听器必须传 **`capture: true`**（捕获阶段），当 `#dshOvDiscZoom` 打开时调用 `ev.stopImmediatePropagation(); ev.preventDefault(); closeZoom();` 并把焦点还给 `.dsh-ov-disc-btn`；**零改动 `practice-dsh.html:8778-8784`**。同时 `pagehide` 清理必须成对 `doc.removeEventListener('keydown', onZoomEsc, true)`。

#### P0-4 · 【需要立刻通知 grok 修正】`artKey` 混入 `skin` 导致切换暗色皮肤误播换碟动画并重复预加载图片
- **问题**：§3.3 第 2 条将 `skin` 写进 `artKey`，同时第 4 条用 `prevArtKey !== nextArtKey` 触发准备态 `playSwapDisc()` 与 `coverSeq` 离屏预加载。结果用户在准备态切换浅色/`ink` 皮肤时，明明封面图未变，却会错误触发 260ms 光盘下沉换碟动画并重新发起 `new Image()` 解码！
- **证据**：`DESIGN-cd-sticker-surface.md` §3.3 第 2 条（`artKey = skin + '|' + ...`）与第 4 条（`prevArtKey && prevArtKey !== nextArtKey`）。
- **改法**：将 §3.3 的两级脏检查拆分为**三层正交键**：
  1. `mediaKey = (cur ? cur.id : 'empty') + '|' + normSession + '|' + (spec.artUrl || '') + '|' + spec.artKind`（**不含 `skin`**；仅它变化才递增 `coverSeq` 预加载封面图，并在准备态触发 `playSwapDisc()`）；
  2. `themeKey = skin + '|' + spec.tone + '|' + spec.ink + '|' + spec.theme + '|' + (spec.accent || '')`（仅原地同步 `data-disc-tone`/`data-disc-ink`/`data-disc-theme` 与 CSS 变量，**零重拉图、零换碟动画**）；
  3. `textKey = titleText + '|' + subText + '|' + sizeTier`（仅原地写 `.textContent`）。

#### P0-5 · 【需要立刻通知 grok 修正】Overlay 两处圆盘漏挂 `.dsh-ov-disc-scope` 与 `data-disc-*` 属性，且漏写 `.dsh-disc-edge` 变量覆写
- **问题**：
  1. §3.2 将 overlay 表面变量全部定义在 `.dsh-ov-disc-scope` 上，但 §3.1 B 的 DOM 结构里 `.dsh-ov-disc-stage` 与 `.dsh-ov-zoom-disc` 均未写 `.dsh-ov-disc-scope` 类名，导致 `ov` 和 `zoom` 两处圆盘无法继承暗色与表面 token；
  2. §3.2 用了 `.dsh-disc-root[data-slot="visor-glass"][data-disc-tone="light"]`（隐含 `data-disc-tone` 挂在 `.dsh-disc-root` 自身），但未声明 `ov`/`zoom` 同样须在 `.dsh-ov-disc-scope` 自身同步写 `data-disc-tone`/`data-disc-ink`/`data-disc-theme`/`data-disc-size`；
  3. `disc-slot.css:59-68` 的 `.dsh-disc-edge` 原文硬编码暖白渐变 `#FFFDF8 → #E7DEC9` 与 `rgba(212,175,55,0.55)`，§3.2 只定义了 `--disc-edge-hi/mid/lo/stroke` 却未写覆写 `.dsh-disc-edge` 的规则，导致暗色 `ink`/`night` 下加载空窗和盘缘仍泛白。
- **证据**：`src/kid_app/static/practice-dsh-assets/disc/disc-slot.css:59-68`；`DESIGN-cd-sticker-surface.md` §3.1 B、§3.2。
- **改法**：在 §3.1 B 明确 `.dsh-ov-disc-stage` 与 `.dsh-ov-zoom-disc` 必须同时携带 `.dsh-ov-disc-scope`，且 `syncDiscSurface()` 同步向 `slot`（`.dsh-disc-root`）、`ov`（`.dsh-ov-disc-stage`）、`zoom`（`.dsh-ov-zoom-disc`）三处写入统一的 `data-disc-tone`/`data-disc-ink`/`data-disc-theme`/`data-disc-size`；在 §3.2 补充 `.dsh-disc-edge` 使用 `var(--disc-edge-hi/mid/lo/stroke)` 覆盖旧硬编码底色。

---

### 9.2 P1 应改（不阻断单测但影响实施准确度与视觉质量）

#### P1-1 · 【建议通知 grok】文档内部 4 处行号与数值不一致
- **问题**：
  1. §1.1 引用 `discArt()` 为 `disc-slot.js:389-407`，实际为 **`disc-slot.js:395-412`**（`discSpec()` 为 `413-425`）。
  2. 换碟微动效总时长：§2.2 方案 2 写 `240ms`，§3.3 与 §4.3 写 `260ms`（`110ms + 150ms`）。
  3. 放大赏析圆盘尺寸：§2.2 方案 2 写 `260px`，§5 宽屏表写 `280px`（中屏 `min(240px, 66vw)` / 手机 `min(220px, 68vw)`）。
  4. 弹窗缩略圆盘 `.dsh-ov-disc-btn` 移动端尺寸：§4.4 写 `92×92px`，§5 写 `md 96px` / `sm 86px`。
- **证据**：`disc-slot.js:395-412`；`DESIGN-cd-sticker-surface.md` §1.1、§2.2、§3.3、§4.3、§4.4、§5。
- **改法**：以实测行号与 §4.3/§5 规格表为准统一收敛：`disc-slot.js:395-412`、换碟 `260ms`、放大赏析 `280px / min(240px,66vw) / min(220px,68vw)`、弹窗圆盘 `112px / 96px / 86px`（全档 ≥44px）。

#### P1-2 · 【建议通知 grok】`.cz-popup-art` 原 86px 圆角方框未在文档给出覆写规则
- **问题**：`practice-dsh.html:3475-3483` 定义 `.cz-popup-art { width: 86px; height: 86px; flex: 0 0 86px; border-radius: 12px; overflow: hidden; background: var(--dash-surface-3, #EFEAE2); border: 1px solid ...; }`；而 `.dsh-disc-edge/.dsh-disc-spin/.dsh-disc-spec` 依赖父级 `position: relative` 撑满。若不在 `disc-slot.css` 显式覆写 `.cz-popup-art.is-disc-ready` 与 `.dsh-ov-disc-stage`，112px 圆盘会被 86px 方框裁切并露灰底边。
- **证据**：`src/kid_app/templates/practice-dsh.html:3475-3483`；`src/kid_app/static/practice-dsh-assets/disc/disc-slot.css:59-88`。
- **改法**：在 §3.2 补充 `disc-slot.css` 覆写规则：`.cz-popup-art.is-disc-ready` 重置为 `width/height/flex-basis: var(--ov-disc-size, 112px); border-radius: 50%; border: 0; background: transparent; overflow: visible;`（不碰 `practice-dsh.html` 原 CSS），`.dsh-ov-disc-stage` 与 `.dsh-ov-zoom-disc` 设 `position: relative; display: block; width: 100%; height: 100%;`。

#### P1-3 · 【建议通知 grok】静止压暗层 `.dsh-spec-veil` 缺少中心轴孔挖空与属性绑定细节
- **问题**：§3.1 将 `circle.dsh-spec-veil`（满圆）放在 `z:2` 的 `.dsh-disc-spec` 上，若不挖空中心轴孔 `r=14`，暗色下黑纱会盖住中心孔与透明夹环发雾；同时需显式写明 SVG 消费 `fill: rgba(var(--disc-veil-color), var(--disc-veil-alpha))`、`.dsh-spec-sheen` 消费 `opacity: var(--disc-sheen-opacity)`、`.dsh-spec-rim` 消费 `stroke: rgba(232, 197, 106, var(--disc-dark-rim-alpha))`。
- **证据**：`DESIGN-cd-sticker-surface.md` §3.1 A、§3.2、§4.5。
- **改法**：在 §3.1 A / §3.2 补充 `.dsh-spec-veil` 用带 `uid` 前缀的 `<mask id="dshVeilMask-${uid}">` 挖掉中心 `r=14` 轴孔（或以 `r=55.5, stroke-width=83` 环形描边覆盖 `r∈[14,97]`，零额外 `<mask>` 开销！），并在暗色皮肤下确保 `[data-disc-ink="light"]` 的 `--disc-typo-fill` 用 `#FFFFFF` 抵消 `0.28` 压暗，保证对比度 ≥ 4.5:1。

#### P1-4 · 【建议通知 grok】`disc-manifest.js` 职责边界须钉死为「纯数据零函数」，避免双泳道合流冲突
- **问题**：§3.3 文件职责表在 `disc-manifest.js` 行写了「静态 2D 封面注册表 + `itemAliases` + `byCategory` + `normalizeSessionKey` 约定数据」，口径模糊。若 grok 把 `normalizeSessionKey` 函数写进 `disc-manifest.js`，美术泳道后续用脚本或手工追加/重写 `disc-manifest.js` 时极易把代码逻辑覆盖丢失。
- **证据**：`DESIGN-cd-sticker-surface.md` §3.3 文件职责表。
- **改法**：明确双泳道互斥契约：`disc-manifest.js` **100% 纯 JSON 形态 JS 对象**（仅挂 `window.__DSH_DISC_MANIFEST = { ... }`，零可执行函数）；`normalizeSessionKey()`、`hashStr()`、`resolve()` 全部归属 `disc-surface.js`。

#### P1-5 · 显式声明本期不改 `openCardOverlay()` 既有 FLIP 锚点，防止 grok 顺手改坏 Node 沙箱测试
- **问题**：在 disc 模式下 `#czTicketStage` 为 `display: none !important`，`openCardOverlay()` 的 FLIP 锚点实为 `(0,0)`，但 `tests/test_practice_dsh_overlay_and_chips.py:115-156` 在独立 Node 沙箱里只 mock 了 `czTicketStage`。文档未在 §7 写明「本期不修 FLIP 锚点」，若 grok 发现该现象顺手改 `openCardOverlay`/`closeCardOverlay`，极易触发沙箱单测失败或破坏 `window.__cz` 镜像断言（L159-172）。
- **证据**：`src/kid_app/templates/practice-dsh.html:8590-8655`；`tests/test_practice_dsh_overlay_and_chips.py:115-172`。
- **改法**：在 §7 非目标追加一条：「不修改 `openCardOverlay()` / `closeCardOverlay()` 既有 FLIP 锚点及 `window.__cz` 镜像实现，另案处理」。

---

### 9.3 P2 建议（可选优化）

- **P2-1 · 为 `normalizeSessionKey()` 与 4 级回退链增加 Node 纯函数单测**：在 `tests/test_practice_dsh_disc_slot.py` 中参考 `test_practice_dsh_overlay_and_chips.py` 的 `node -e` 模式，覆盖真实样例（`"tu （♩=80）"`、`"ku (♪=70)"`、`"吹高音6"`、`"单独练习：低音34；低音54"`、`cur === null`、404 回退），防正则回归。
- **P2-2 · 明确封面图 URL 拼 `?v=` 与内存 `loadedUrls` 缓存**：`disc-surface.js` 对 `covers/*.webp` 统一拼 `?v=${encodeURIComponent(window.__DSH_ASSET_V || '')}` 确保随 `DSH_VERSION` 破缓存；并维护 `Set` 记录已解码成功的 URL，同一科目下反复切换两个 session 时二次切换 0ms 直接上屏不重造 `new Image()`。
- **P2-3 · §6.3 验证命令补模板改动面守卫**：追加 `git diff --stat src/kid_app/templates/practice-dsh.html`，便于验收一眼核对巨石模板改动量控制在 ≤10 行红线内。


---

## 10. Review 结论落地与 P0 修正裁定

> **复核基线**：逐行核验 grok 实际交付代码（`disc-manifest.js`、`disc-surface.js`、`disc-slot.js`、`disc-slot.css`、`practice-dsh.html` 4 行 diff、`tests/test_practice_dsh*.py` 143 passed），并裁定 grok 上报的 5 处文档/代码漂移及美术泳道合流契约。
> **操作边界**：本节仅作架构裁定记录，不修改正文 §1–§9，由 grok 按下方清单收敛最后一轮修复后即可合并。

---

### 10.1 五项 P0 核验判定

全部 5 项 P0 判定经源码逐行复核**完全准确，无异议**：

| 编号 | 状态 | 实码证据 | 处理方式 |
|---|---|---|---|
| **P0-1**（静态资源数 22→24） | **已由 grok 自行解决 ✅** | `tests/test_practice_dsh.py:506` 已更新 `assert len(asset_urls) == 24` 并同步注释 | 无需再动 |
| **P0-2**（三处 `v3.78` 断言） | **已由 grok 自行解决 ✅** | `test_practice_dsh_disc_slot.py:27`、`test_practice_dsh_popout_data.py:33`、`test_practice_dsh_r13_fixes.py:536` 均已更新为 `'v3.79'` | 无需再动 |
| **P0-3**（`Esc` 捕获阶段与成对卸载） | **已由 grok 自行解决 ✅** | `disc-slot.js:1520` `bindOverlay(doc, 'keydown', onOvKey, true)`、`:1447` `stopImmediatePropagation()`、`:1379-1383` 成对 `removeEventListener(..., !!capture)` | 无需再动 |
| **P0-5**（Overlay `.dsh-ov-disc-scope` 与 `.dsh-disc-edge` 覆写） | **已由 grok 自行解决 ✅** | `disc-slot.js:1472, 1491` 两处均挂 `.dsh-ov-disc-scope` 并赋 `mount`；`disc-slot.css:495-502` 覆写 `.dsh-disc-edge` 为 `var(--disc-edge-hi/mid/lo/stroke)` | 无需再动 |
| **P0-4**（`artKey` 混入 `skin`） | **仍存在（唯一残余 P0）❌** | `disc-surface.js:191-197` `makeArtKey` 首段拼接 `state.skin`；`disc-slot.js:1333-1338` 据 `api.artKey` 判定是否播换碟动效与重载图 | **必须由 grok 修复（见 §10.2）** |

---

### 10.2 P0-4 精确改法裁定（核心结论：`skin` 完全不进 JS 键，交由 CSS 级联自动重算）

#### 架构裁定
经逐行核验 `disc-surface.js`，**`state.skin` 在整个 JS 渲染管线里零参与**：
- `resolve(cur, rawSession, categoriesMap)` 不消费 `skin`；
- `labelTexts(state)` 不消费 `skin`；
- `applyMount(handle, spec, tier)` 写入的 `data-disc-ink` / `data-disc-tone` / `data-disc-theme` / `data-disc-size` 全部由封面本身元数据决定，不依赖 `skin`；
- `paintProc()` 描边色走 CSS 类 `.dsh-fallback-arc`；
- 暗色压暗（`--disc-veil-alpha`）、高光压低（`--disc-sheen-opacity`）、暖金提边（`--disc-dark-rim-alpha`）、底盘与轴孔色全部由 `disc-slot.css:513-538` 的 `:root[data-skin="ink"]` / `:root[data-skin="night"]` CSS 选择器在属性变更瞬间自动重算。

**结论成立**：`skin` **完全不进入** `artKey`（即 `mediaKey`）或 `themeKey`；切皮肤时封面图与 DOM 属性均无需变动，**纯靠 CSS 级联零成本完成重算**。

#### 三层正交键精确定义与改动清单

| 键名 | 公式（不含 `skin`） | 驱动行为 | 不触发的行为 |
|---|---|---|---|
| **媒体键 `mediaKey`**（对外兼容保留导出名 `artKey`） | `id + '\|' + (spec.normSession \|\| '') + '\|' + (spec.artUrl \|\| '') + '\|' + (spec.artKind \|\| '')` | 变化时：递增 `handle.coverSeq`、执行 `preload(spec.artUrl)` 换图、在准备态且满足条件时触发 `playSwapDisc()` | 切 `data-skin` 永远不触发 |
| **主题属性键 `themeKey`** | `(spec.tone \|\| 'light') + '\|' + (spec.ink \|\| 'dark') + '\|' + (spec.theme \|\| '') + '\|' + (tier \|\| 'lg')` | 变化时：仅原地 `applyMount()` 更新 `data-disc-tone`/`ink`/`theme`/`size` 属性（零 DOM 重建） | 不递增 `coverSeq`、不拉图、不播换碟动效 |
| **文本键 `textKey`** | `t.title + '\|' + t.sub + '\|' + tier`（保持现状） | 变化时：仅原地写 `titlePath.textContent` / `subPath.textContent` 与 `font-size` | 不触碰 `<image>`、不播换碟动效 |

#### 给 grok 的精确逐行改动指令
1. **`src/kid_app/static/practice-dsh-assets/disc/disc-surface.js`**：
   - `makeArtKey(state)`（L191–197）：**删掉首段 `(state && state.skin ? state.skin : '') + '|'`**，改为：
     ```javascript
     function makeArtKey(state) {
       var spec = (state && state.spec) || {};
       var cur = state && state.cur;
       var id = cur && cur.id != null ? String(cur.id) : 'empty';
       if (!cur) id = 'empty';
       return id + '|' + (spec.normSession || '') + '|' + (spec.artUrl || '') + '|' + (spec.artKind || '');
     }
     ```
   - 新增 `makeThemeKey(spec, tier)` 并在 `handle` 上初始化 `themeKey: ''`（L414 附近）；`update()`（L456）改为仅在 `handle.themeKey !== nextTheme` 时调用 `applyMount(handle, spec, state.sizeTier)` 并写回 `handle.themeKey = nextTheme`（避免 400ms 轮询重复写 DOM 属性）。
   - 导出对象保持 `artKey: makeArtKey`、`textKey: makeTextKey` 不变，可选补导出 `themeKey: makeThemeKey`。
2. **`src/kid_app/static/practice-dsh-assets/disc/disc-slot.js`**：
   - `syncDiscSurface()`（L1333–1344）继续用 `api.artKey(slotState)` 对比 `slotHandle.artKey`——因为 `artKey` 已去除 `skin`，切皮肤时 `prev === next` 恒成立，**无论由 `moSkin`、`updateStaticBar` 400ms 轮询还是 `refreshSurface()` 触发，都天然绝不误播 `playSwapDisc()`、绝不触发 `preload`**。
   - `watchPawSkin()`（L567–570）保留 `applyPawClip()`，其内 `syncDiscSurface({ animate: false })` 可保留作幂等对账（此时 `artKey`/`themeKey`/`textKey` 三键全命中缓存，0 副作用）。
3. **`tests/test_practice_dsh_disc_surface.py`**：
   - 新增断言：相同 `cur`/`session` 下将 `skin` 从 `'light'` 切到 `'ink'` 再切到 `'night'`，必须满足 `api.artKey(light) === api.artKey(ink) === api.artKey(night)` 且调用 `api.update(slot, ...)` 后 `imageCount` 增量 `=== 0`、`slot.coverSeq` 不递增。

---

### 10.3 P1 / P2 逐项闭环状态（含本次实码复核新发现 2 项）

| 编号 | 条目 | 当前状态 | 给 grok 的指令 |
|---|---|---|---|
| **P1-1** | 文档内部 4 处数值/行号不一致 | **代码已按收敛值实现 ✅** | 无需改代码（后续文档勘误统一） |
| **P1-2** | `.cz-popup-art.is-disc-ready` 覆写 86px 方框 | **已被 grok 自行解决 ✅**（`disc-slot.css:600-624`） | 无需再动 |
| **P1-3** | 静止压暗层 `.dsh-spec-veil` 挖空中心轴孔 `r=14` + 暗色亮字对比度 | **仍成立，需 grok 修 ⚠️**（当前 `disc-surface.js:391` 为实心 `r="98"`，会给 `r=14` 轴孔蒙雾） | 将 `veil` 改为 `<circle class="dsh-spec-veil" r="56" fill="none" stroke-width="84"/>`（精确覆盖 `r ∈ [14, 98]`、零 `<mask>` 开销），`disc-slot.css:565` 将 `fill:` 改为 `stroke:`；暗色皮肤下 `[data-disc-ink="light"]` 将 `--disc-typo-fill` 提至 `#FFFFFF` |
| **P1-4** | `disc-manifest.js` 100% 纯数据零函数 | **已被 grok 自行解决 ✅**（`disc-manifest.js:1-32` 纯 IIFE 赋值对象） | **保持不变**（见 §10.5 美术泳道契约） |
| **P1-5** | 不改 `openCardOverlay()` / `closeCardOverlay()` FLIP 锚点 | **已被 grok 自行遵循 ✅** | 无需再动 |
| **P1-6（新增实码发现）** | `#czCardOverlay .dsh-ov-zoom` 重复叠加 `--cz-band-t` 导致手机滚动后放大层掉出可视区 | **实码 Bug，必须由 grok 修 ⚠️**（`disc-slot.css:625-630` 在已设 `top: var(--cz-band-t)` 的 `#czCardOverlay` 内又给子级写了 `top: var(--cz-band-t, 0px)`，滚动后双重偏移） | `disc-slot.css:625-630` 将 `left/right/top/height` 替换为 **`inset: 0;`**（铺满已可视带锚定的 `#czCardOverlay`） |
| **P1-7（新增实码发现）** | 暗色皮肤下 `.dsh-ov-zoom-caption` 与 `.dsh-ov-zoom-close` 对比度缺失 | **实码缺陷，建议 grok 修 ⚠️**（`disc-slot.css:647-662` caption 用 `--dash-ink` 在 `ink` 下仍为 `#2C3E50` 暗字落暗遮罩；close 按钮硬编码 `#FFFDF8` 白底） | caption 改用 `color: #FFFDF8; text-shadow: 0 1px 4px rgba(0,0,0,0.45);`（或放进随皮肤变色的胶囊底）；`:root[data-skin="ink"]` / `:root[data-skin="night"]` 下 `.dsh-ov-zoom-close` 切 `#232931` 底 + `#DED7CD` 字 + `rgba(222,215,205,0.22)` 描边 |
| **P2-1** | `normalizeSessionKey()` 与 4 级回退链 Node 单测 | **已被 grok 自行解决 ✅**（`tests/test_practice_dsh_disc_surface.py`） | 仅随 P0-4 补 1 条 skin 切换不重拉图断言 |
| **P2-2** | 封面图 URL 拼 `?v=__DSH_ASSET_V` + 内存 `loadedUrls` Set 缓存 | **仍成立，建议 grok 修 ⚠️**（当前 `disc-surface.js:61-69` 未拼 `?v=`；`preload()` 无内存缓存） | `artUrl()` 对非带 `?` 的相对/静态路径拼 `'?v=' + encodeURIComponent(root.__DSH_ASSET_V)`（若存在）；`preload()` 用闭包 `loadedUrls` 缓存已解码成功的 URL，二次切换 0ms 直接上屏 |
| **P2-3** | `practice-dsh.html` 改动面红线守卫 | **已达标 ✅**（实测仅 4 行 diff） | 无需再动 |

---

### 10.4 Grok 上报的 5 处漂移裁定（改代码 vs 改文档）

| # | 漂移描述 | 裁定 | 理由与精确规格 |
|---|---|---|---|
| 1 | §4 写盘径 `120–336`，实际 `metrics.d = Math.max(120, panelW * 0.8)` 无 `336` 上限 | **改文档，不改代码** | `panelW * 0.8` 为既有测试锁死公式；`336px` 仅是 iPad 横屏 A 卡最大宽 `420 × 0.8` 典型值，并非硬上限。 |
| 2 | §3.1 徽章窗 `r=30, cy=-50` 与 §4.1 `r=28, (0,-48), ≤84px` 不一致，且 `r=30, cy=-50` 下缘 `y=-20` 侵入 `r=32` 轴环 | **改代码 + 统一文档** | 实算：`r=30, cy=-50` 底部被 `r=32` 轴环遮掉 12 单位，且 `D=336px` 时窗宽达 `100.8px` 拉糊 72px 缩略图。grok 将 `disc-surface.js` 中 `badgeCircle` 与 `placeArt('badge')` 改为 **`r=22, cy=-55`（`x=-22, y=-77, width=44, height=44`）**：下缘 `y=-33` 严格避开 `r=32` 轴环，上缘 `y=-77` 避开 `r=79` 曲名弧，且 `D=336px` 时显示 `73.9px` 与 72px 缩略图几乎 1:1 清晰无锯齿。 |
| 3 | §3.3 写 `\|norm\| < 0.5`，实际先算最短角 `norm > 180 ? norm - 360 : norm` 再判 `< 0.5` | **改文档，保留代码** | grok 实现正确处理了 `359.5°–360°` 跨零边界，优于原文档简写。 |
| 4 | `ITEM_CATEGORIES` 是画布内 `let`，非 `window.ITEM_CATEGORIES` | **改文档，不改 `practice-dsh.html`** | `loadLiveItemsData()`（`practice-dsh.html:7112`）已在构造 `cur` 时把分类写入 `cur.category`，`categoryOf()` 优先读 `cur.category`，线上零影响；`disc-slot.js` 保留防御性读取即可，无需为它增加模板改动。 |
| 5 | `html.cz-vp440` 打在模块文档，overlay 在画布文档，降级改用 `@media (max-width: 820px / 480px)` | **改文档，保留代码** | 模块文档 class 跨不到父文档 `#czCardOverlay`，在父文档注入的 `disc-slot.css` 中用 viewport `@media` 控 overlay 尺寸、用 `metrics.d` 驱动卡槽 `[data-disc-size]` 是唯一正确方案。 |

---

### 10.5 美术泳道（hermes）合流契约确认

**明确保持「`disc-manifest.js` 100% 纯数据零函数」硬约束不变**：
- grok 当前实现的 `disc-manifest.js` 为纯 IIFE 赋值对象（零可执行逻辑），完全合规；
- hermes 美术泳道追加/替换标杆封面时，只需：
  1. 将 `640×640` WebP（≤60KB，无内嵌文字）落盘至 `src/kid_app/static/practice-dsh-assets/disc/covers/`；
  2. 在 `disc-manifest.js` 的 `byItemSession` / `byItem` / `itemAliases` 中填入相对文件名（如 `'1034_changyin_normal_v1.webp'`）及实测 `tone` / `ink` / `theme` / `accent`（并移除对应条目的 `mock: true` 与 `/* MOCK */`）；
  3. **保留** `base`、`byCategory`、`empty`、`default` 骨架字段，不往 `disc-manifest.js` 写入任何函数。
