# DSH A 卡 CD 光盘封面 · 风格定稿 v2（现代独立唱片平面体系）

> 状态：**风格方向定稿 · 待首批 3 张样稿验证**（dad 授权由 agy Neon High 拍板剩余细节并直接推进打样）
> 视觉锚点：[ref-A-monochrome-gradient.png](refs/ref-A-monochrome-gradient.png)（A 线） · [ref-B-limited-palette.png](refs/ref-B-limited-palette.png)（B 线）
> 对比基线（保留不覆盖）：[disc-cover-moodboard.md](disc-cover-moodboard.md)（v1 方案，18 张旧候选保留在 `~/.hermes/profiles/coder/cache/scratch/disc-covers/` 不动）
> 渲染管线权威文档：[DESIGN-cd-sticker-surface.md](DESIGN-cd-sticker-surface.md)（前端管线已落地且 143 项测试全绿，**本轮不改 `src/` 任何代码**）

---

## 1. v1 为何被整体否决（复盘锚点）

v1 的 18 张候选（`1034` 水墨 5 张 / `1343` riso 4 张 / `1352` 工笔 9 张）在技术门禁（640×640 WebP、≤60KB、满出血、禁文字、亮度标定）上 18/18 过关，但全部被 dad 否决。核心根因不在技术面，而在**审美气质与设计范式错位**：

1. **气质太传统、太老气**：水墨米宣纸偏淡偏散、工笔绢本偏黄偏满，放进 A 卡的现代拟物仪表盘 + 2px 金属金框 + 写实龙爪 + 物理火星旁边强烈出戏。
2. **「插画裁成圆」vs「唱片平面设计」的范式差**：v1 把具象国风风景/竹鸟/牛犁画裁进圆框，缺少唱片封面应有的锐利构成、限色秩序与印刷图形张力。
3. **三条画风彼此割裂**：水墨、riso、工笔来自三个完全不兼容的视觉世界；v2 回归同一个高完成度世界观——**现代独立唱片厂牌平面设计（Modern Indie Record Label Graphic Design）**，在其内部以 **A 线（极简黑白线稿 + 颗粒渐变场）** 与 **B 线（2–4 色扁平限色套印）** 按单张盘面音乐情绪自由分配。

---

## 2. 双线风格规范（A 线 & B 线）

两线共用同一套物理画布（`640×640` 1:1 满出血正方形，前端 SVG `<clipPath r="97">` 裁圆 + `r=32/19/14` 物理中心夹环/轴孔）、同一套 SVG 弧形排版层，确保跨线仍如同一家现代独立唱片厂牌出品。

### 2.1 A 线：极简黑白线稿 + 颗粒渐变场（对标 Ref A）
- **情绪定位**：安静、专注、理性、绵长、克制、抒情散板。
- **视觉母题**：
  - 极简锐利黑色细线稿（symmetric editorial vector-style fine line-art）：抽象气流波纹、对称星芒、几何音程拱桥、极简飞鸟/风痕轮廓线（现代平面版画感，**非国画毛笔线**）。
  - 纯几何印刷微记：水平干脆分割线、可选极细左右十字准星（registration crosshairs）。
- **构图分区（核心物理绝配）**：
  - **上半区（约占上 52%，`y < 0`）**：干净纯白/冷白底（`#FAFAFA` / `#FFFFFF`），主线稿精准落在上半黄金弧 `r ∈ [36%, 72%]`，顶部外缘 `16%` 留绝对纯白净空给 SVG 弧形大曲名。
  - **水平分割线**：位于圆心略下方（`y ≈ +6%`），将上下两半干脆切开。
  - **下半区（约占下 48%，`y > +6%`）**：浓烈而深邃的**印刷颗粒渐变场（grainy atmospheric gradient field）**——每张盘定制专属光谱（如「深黑→电光钴蓝→青碧→微暖金」、「炭黑→赤红→琥珀橙」、「午夜紫→电蓝→银青」）。
  - **物理动效协同**：准备态（露上半 50%，归正 `0°`）呈现极度清爽的纯白极简线稿 + 黑色大字；计时态（露顶部 30%，3s/圈）高速旋转时，纯白上半与深色电光渐变下半每 1.5 秒交替掠过龙爪与火星，形成极强机械韵律感，退盘自动回正到纯白上半。
- **限色规则**：固定 **纯白 + 纯黑线稿 + 1 组 2–3 色段颗粒渐变场**（高反差、零发黄做旧底）。
- **质感词**：`crisp pure white uncoated record label paper`, `razor-sharp black editorial monoline vector illustration`, `rich tactile film-grain atmospheric gradient`, `clean Swiss/indie vinyl sleeve precision`。
- **预期光学标定**：上半圆为纯白底黑线 → `tone: "light"`, `ink: "dark"`（暗色 `ink`/`night` 皮肤下由既有静止层 `0.28` 暗纱自动柔和压亮，不刺眼且保留纯白现代感）。

### 2.2 B 线：限色印刷平面图形（对标 Ref B）
- **情绪定位**：欢快、明朗、短促颗粒感、节奏推进、热烈高潮。
- **视觉母题**：
  - 现代独立厂牌平面图形：马蒂斯剪纸感大胆有机剪影、抽象拓扑等高线/大理石流纹（marbling）、几何脉冲圆点与星芒、高对比版画/丝网印图形（现代符号化转译曲目情绪，**不画写实风景、不画课本直译**）。
- **构图分区**：
  - **全盘满出血构成**：大胆不对称或放射状平面色块铺满 `640×640` 满画幅（无边框、无阴影、无假 CD 盒）。
  - **上半视觉焦点**：最核心、最具辨识度的图形重心压在上半弧 `r ∈ [38%, 76%]`，确保准备态 50% 露出即一眼辨认，计时态 30% 旋转时大色块交替闪过极具节奏律动。
  - **安全区**：中心 `r ≤ 32%` 保持色块连续或低细节（**严禁画假白孔**，由前端 SVG 真实中心孔覆盖）；最外圈 `14%` 保持色面相对平顺不碎乱，确保前端 SVG 弧形曲名叠加 `paint-order` 衬底清晰可读。
- **限色规则**：
  - 严格限定 **每张盘 2–4 个扁平专色（含底色）**，禁止脏灰渐变与写实光影。
  - 底色只允许：**纯白 `#FAFAFA` / 冷灰白 `#F2F4F7` / 干净浅纸白 `#F7F5F0` / 饱和纯色实底**（如钴蓝、砖陶红、明粉蓝、森绿、墨黑）；**彻底禁用发黄宣纸与旧绢本色**。
  - **明确允许纯黑白盘**（如 Ref B 中间黑白地球：仅纯黑 + 干净白纸 2 色强反差图形），用来拉开系列节奏。
- **质感词**：`flat bold spot-color screenprint`, `tactile matte uncoated vinyl label stock`, `fine subtle risograph ink grain`, `clean Matisse paper-cutout & indie record graphic design`, `high-contrast flat graphic shapes`。
- **预期光学标定**：按每张实测上半圆 Rec.709 均值自动标定 `light / mid / dark` 与 `ink`。

---

## 3. SVG 与 Hermes `image_gen` 职责边界

本轮严格冻结渲染管线代码，图字分工如下（长期架构红线）：

| 元素类型 | 归属层 | 本轮状态 | 理由 |
|---|---|---|---|
| **曲目主标题（顶部弧形衬线大字）** | 前端 SVG（`disc-surface.js` `r=79`） | 已落地 ✅ | 零 AI 中文乱码，自动跟随 `cur.name` 变化与随盘旋转 |
| **环节名 + 档案编号（内弧小字）** | 前端 SVG（`disc-surface.js` `r=47`） | 已落地 ✅ | 零乱码，自动剥离内嵌 BPM 并在运行态自然沉入卡槽不频闪 |
| **外圈装饰细环 + 物理中心夹环/轴孔** | 前端 SVG（`r=91/96` & `r=32/19/14`） | 已落地 ✅ | 与实体机械感一致，因此生图**严禁自画中心白孔与外圆边框** |
| **静止高光 + 暗色皮肤分档压暗** | 前端 SVG `.dsh-disc-spec` | 已落地 ✅ | 零旋转 `filter`，自动适配 `light`/`ink`/`night` |
| **主体线稿、颗粒渐变场、2–4 色限色图形、纸张印刷颗粒** | **Hermes `image_gen`（640×640 WebP）** | **本轮核心产出** | AI 生图最擅长的视觉构成与质感表达，**严禁生成任何文字/数字/印章** |
| **Ref A 纯几何微记（左右细十字准星、水平分割线）** | Hermes `image_gen`（仅 A 线，纯几何无字） | 本轮纳入 A 线 Prompt | 纯几何无文字乱码风险，瞬间拉满 Ref A 独立唱片气质 |
| **可选工业文字标记（条形码、`SIDE A`、居中 `BPM`、小字曲目表）** | 未来 SVG 增量层（如 dad 验完样稿想要再立项） | **本轮不做** | 严禁让 AI 画（必乱码）；且本轮不动渲染管线代码，先保画面干净 |

---

## 4. 12 项 `item × session` 归线表、情绪判定与意象定调

> 科目与 session 沿用生产库真值（与原 moodboard 同源）；以下 12 项全部采用**现代平面符号化转译**，彻底告别具象课本直译。**同一科目允许按乐段情绪跨 A/B 线**。

### 4.1 `1034 吸气长音`（3 项）
| Session（规范化键） | 文件名 slug | 风格线 | 情绪判定理由 | 现代平面意象定调 | 色板 / 渐变规划 |
|---|---|---|---|---|---|
| `正常长音练习` ★首批样稿1 | `1034_longtone_v2` | **A 线** | 最典型的静气绵长、稳定克制 | 上半纯白底：一组极简对称黑细线「绵长平行声波弧 + 中央细星芒」，表达一口气平稳延展；下半水平切开为深邃颗粒渐变场 | 纯白 + 纯黑线稿；下半渐变：`#0A0F1A → #1B3B8C → #18A0D8 → #E8C56A`（深夜→电蓝→青→微金） |
| `八度练习` | `1034_octave_v2` | **A 线** | 理性音程跨度、精准对称秩序 | 上半纯白底：高低两组几何同心弧桥与对称星点连线（双层跨度结构）；下半水平切开为冷峻颗粒渐变场 | 纯白 + 纯黑线稿；下半渐变：`#11121E → #3B2F8F → #5FA8D3 → #D8E2DC`（曜黑→靛紫→冰蓝） |
| `吹高音6`（边界样本） | `1034_high6_v2` | **A 线** | 凝神聚力冲向高音，理性专注中带高能张力 | 上半纯白底：向上锐利聚束的对称几何放射线与顶端孤星芒；下半水平切开为高能炽烈渐变场 | 纯白 + 纯黑线稿；下半渐变：`#180C0E → #B8292F → #FF6B35 → #FFD166`（深玄→赤红→炽橙→暖金） |

### 4.2 `1343 单吐tuku`（2 项）
| Session（规范化键） | 文件名 slug | 风格线 | 情绪判定理由 | 现代平面意象定调 | 限色色板（2–4 色） |
|---|---|---|---|---|---|
| `tu` ★首批样稿2 | `1343_tu_v2` | **B 线** | 短促清脆、单拍脉冲爆发，节奏明快 | 大胆现代剪纸/几何图形：上半弧一颗醒目爆发放射星花/脉冲圆核 + 锐利律动弧片，利落干净 | 3 色：干净冷白底 `#F6F7F9` + 电光钴蓝 `#1D4ED8` + 活力珊瑚红 `#FF5A5F`（局部点缀墨黑 `#16181D` 仅作线点，总计 ≤4 色） |
| `ku` | `1343_ku_v2` | **B 线（纯黑白盘）** | 双连击颗粒节奏、干脆有力 | 对标 Ref B 中间黑白地球：纯黑白强反差版画感几何双脉冲涟漪与对称锯齿节奏网格 | 2 色（纯黑白盘）：干净白纸 `#FAFAFA` + 浓墨黑 `#141619` |

### 4.3 `1352 春耕曲`（7 项）
| Session（规范化键） | 文件名 slug | 风格线 | 情绪判定理由 | 现代平面意象定调 | 色板 / 渐变规划 |
|---|---|---|---|---|---|
| `第1段` ★首批样稿3 | `1352_seg1_v2` | **B 线** | 开篇春意明朗、轻快行进，需与 1034 立刻拉开视觉反差 | 对标 Ref B 剪纸花 + 拓扑流纹：上半弧大胆马蒂斯剪纸感抽象春芽花瓣与流动梯田等高色带，活泼高级不幼稚 | 4 色：干净浅纸白 `#F7F5F0` + 砖陶红 `#C84B31` + 春松绿 `#2D8A68` + 明钴蓝 `#2563EB` |
| `第3段（前2天）` | `1352_seg3_a_v2` | **B 线** | 劳作起步、清晰分拍推进 | 抽象几何耕垄斜纹与剪纸萌芽色块构成，利落明快 | 3 色：粉蓝实底 `#93B7D5` + 墨黑 `#181A1F` + 纯白 `#FAFAFA`（致敬 Ref B 左上盘氛围） |
| `第3段（中间2天）` | `1352_seg3_b_v2` | **B 线** | 日中热烈、节奏密集饱满 | 旋转感抽象拓扑色块与明快几何水波纹（致敬 Ref B 右上盘流纹语言） | 4 色：钴蓝 `#1E40AF` + 朱红 `#E63946` + 浅米白 `#F4EFE6` + 暖芥黄 `#E9B44C` |
| `第3段（后2天）` | `1352_seg3_c_v2` | **B 线** | 暮色收尾、温暖浓郁 | 砖陶红实底上的大幅白色剪纸感弧形禾叶与抽象夕阳圆点（致敬 Ref B 上中盘构图） | 3 色：砖陶红实底 `#B8422B` + 纯白 `#FAFAFA` + 深墨 `#1C1E22` |
| `自由乐段`（边界样本） | `1352_free_v2` | **A 线** | 散板自由呼吸、开阔抒情，是全曲最静谧的留白时刻 | 上半纯白底：一对极简现代黑线几何燕翼与舒展风线；下半水平切开为晴空青碧颗粒渐变场 | 纯白 + 纯黑线稿；下半渐变：`#0C1821 → #1B6CA8 → #52B788 → #F4D35E`（深靛→晴蓝→青绿→微金） |
| `第4段（前3天）` | `1352_seg4_a_v2` | **B 线** | 节拍提速、情绪上扬抽穗感 | 干净白底上的大胆手绘感有机绿叶星花 + 橘/蓝拼贴色块（致敬 Ref B 右下盘构成） | 4 色：浅纸白 `#F7F5F0` + 橄榄翠绿 `#4F8A3D` + 亮橘 `#F06428` + 钴蓝 `#2B59C3` |
| `第4段（后3天）` | `1352_seg4_b_v2` | **B 线** | 丰收高潮、欢快绚烂 | 大胆放射状几何金穗切片与欢快色点拼贴，高对比收官 | 4 色：明快深蓝实底 `#162B5C` + 亮金黄 `#F6C945` + 珊瑚红 `#FF5A5F` + 纯白 `#FAFAFA` |

### 4.4 新增 item / session 兜底规则
- 未来新增科目或 session 未人工指定风格线时，**默认归入 B 线（2–4 色限色平面图形）**；若科目名/分类明确属气息、长音、冥想/慢练类，建项定调时归入 A 线。
- 在尚未出图前，前端自动走既有 L2/L3/L4 兜底管线（无需改代码）。

---

## 5. 绝对禁区清单（v2 红线）

以下视觉元素在所有 Prompt 与挑图门禁中**一票否决**：
1. **传统国画笔触**：水墨晕染、毛笔飞白、工笔细线勾勒、写意山水、古风朱砂印章。
2. **发黄做旧底色**：米黄宣纸、泛黄老绢本、怀旧茶渍、羊皮纸做旧滤镜。
3. **课本具象直译**：写实牛拉犁、写实水田农民、写实竹林枝叶、写实鸟类写生、写实人物。
4. **伪实体 3D 与外框**：3D 塑料反光、CD 盒/唱机 mockup、外圆黑框/白边、盘面外投影、**画在中心区域的假白色圆孔**。
5. **低幼简笔画**：Q 版大眼卡通娃、粗糙涂鸦简笔图标。
6. **任何内嵌文字与伪文字**：严禁中英文、字母、数字、条形码数字、水印、签名或类似汉字的装饰印章（文字 100% 归前端 SVG）。

---

## 6. Prompt 模板与首批 3 张样稿派发规格（可直接投喂 Hermes）

### 6.1 通用 Prompt 模板

#### A 线模板（Monochrome Editorial Line-Art + Lower Grainy Gradient Field）
```text
Square 1:1 full-bleed flat graphic design artwork for a modern independent vinyl/CD record label (top-down orthographic print file, NOT a 3D mockup, NOT a circular crop with outer background).
Layout split cleanly in half horizontally just below the vertical center (around 54% from top):
- UPPER HALF (top 54%): crisp, clean pure white uncoated paper surface (#FAFAFA). In the upper middle arc (between 18% and 46% from top), place {UPPER_LINE_MOTIF} drawn in razor-sharp, clean jet-black monoline editorial vector illustration style (minimalist, symmetric, contemporary indie record sleeve aesthetic). Leave the top 16% outer edge completely pure empty white for typography overlay. Add two tiny minimalist black geometric registration crosshairs (a small circle with a thin plus cross) near the far left and far right mid-horizon.
- LOWER HALF (bottom 46%): separated by a crisp, straight horizontal dividing line across the full width, filled edge-to-edge with a rich, deep, atmospheric grainy gradient transitioning smoothly from {GRADIENT_SPEC}, with tactile fine print film grain texture.
Strict constraints:
- Full-bleed edge-to-edge filling the entire square canvas. No circular outer frame, no border, no drop shadow, no black canvas corners, no jewel case.
- Keep the center 32% circular zone uncluttered and seamless — DO NOT draw any center hole or white circle in the middle.
- STRICTLY NO TEXT, NO LETTERS, NO CHINESE CHARACTERS, NO NUMBERS, NO BARCODES, NO SEALS, NO SIGNATURES, NO WATERMARKS anywhere.
- Never use traditional Chinese ink-wash, watercolor brushwork, yellowed vintage paper, or 3D glossy plastic shading.
```

#### B 线模板（Limited-Palette Flat Graphic Screenprint, 2–4 Spot Colors）
```text
Square 1:1 full-bleed flat graphic design artwork for a modern independent music vinyl/CD label (top-down orthographic print file, NOT a 3D mockup, NOT a circular crop with outer background).
Visual motif: {GRAPHIC_MOTIF}.
Style: contemporary indie record-label graphic design inspired by Matisse paper cutouts, bold screenprint, and Swiss/DIY limited-palette printmaking. Flat solid spot colors with crisp graphic silhouettes and subtle tactile matte uncoated paper ink grain. Playful, iconic, modern, never childish.
Strict color palette ({COLOR_COUNT} colors ONLY): {PALETTE_SPEC}.
Composition rules:
- Full-bleed edge-to-edge artwork filling the entire square canvas (no outer circular frame, no border, no drop shadow, no black corners).
- Concentrate the strongest bold graphic focal interest in the upper half arc (radius 38% to 76% from center) so it stands out immediately when half-inserted in a player slot.
- Keep the center 32% circular zone calm and continuous — DO NOT draw any center spindle hole or white circle in the middle.
- Keep the outer 14% rim visually clean and uncluttered for curved typography overlay.
- STRICTLY NO TEXT, NO LETTERS, NO CHINESE CHARACTERS, NO NUMBERS, NO WATERMARKS anywhere.
- Zero 3D shading, zero photorealism, zero traditional Chinese ink-wash or gongbi painting, zero yellowed aged paper.
```

---

### 6.2 首批 3 张验证样稿完整规格（先出样稿确认，**禁止批量出 12 张**）

> **生成纪律**：每张样稿仅生成 **2 张候选**（总计 6 次 `image_gen` 调用），供 dad 挑定并确认新方向完全合意后，再启动剩余 9 项。
> **调用命令**（Hermes 内部优先用内置 `image_generate(prompt=..., aspect_ratio="square")`；CLI 走 `hermes chat -q "<PROMPT>" -t image_gen --profile dizical -Q --yolo`）。
> **落盘与门禁**：
> - 样稿暂存目录：`~/.hermes/profiles/coder/cache/scratch/disc-covers-v2/`（保留原 `~/.hermes/profiles/coder/cache/scratch/disc-covers/` 18 张旧候选不动，方便对比）；待 dad 拍板后再转正进 `src/kid_app/static/practice-dsh-assets/disc/covers/` 与 `disc-manifest.js`。
> - 技术门禁（逐张必过）：
>   1. 缩放裁切为 **`640×640` WebP**，quality 84，单张 **`≤ 60KB`**；
>   2. **满出血检测**：四角像素不得为纯黑/纯白人工外框（对比边缘连续性），画面无圆外边框、无假中心白孔；
>   3. **零文字抽检**：画面内 0 汉字、0 字母、0 数字、0 红色印章、0 条形码；
>   4. **自动标定 `tone` / `ink`**：按上半圆（`y < 0.5H`, `r ∈ [0.35R, 0.95R]`）Rec.709 感知亮度均值输出 `tone`（`<0.38 dark / 0.38–0.68 mid / >0.68 light`）与 `ink`（`dark` 封面配 `light` 字，`mid/light` 封面配 `dark` 字，并人工复核反差）；
>   5. 拼一张 **3 张样稿（含 2 候选对比，共 6 格）+ 圆形裁切模拟（套中心孔 `r=14/32` 与上半 50% 露出线）** 的审阅拼图给 dad 一眼看效果。

#### 样稿 1（A 线 · 静谧极简）：`1034 吸气长音 · 正常长音练习`（`1034_longtone_v2`）
- **文件候选名**：`1034_longtone_v2_a.webp`、`1034_longtone_v2_b.webp`
- **完整 Prompt**：
  > Square 1:1 full-bleed flat graphic design artwork for a modern independent vinyl/CD record label (top-down orthographic print file, NOT a 3D mockup, NOT a circular crop with outer background). Layout split cleanly in half horizontally just below the vertical center (around 54% from top): - UPPER HALF (top 54%): crisp, clean pure white uncoated paper surface (#FAFAFA). In the upper middle arc (between 18% and 46% from top), place a graceful symmetric arrangement of crisp black fine-line flowing sound-wave ribbons and a delicate geometric four-point starburst flanked by two tiny diamonds (representing a long, steady, unbroken breath), drawn in razor-sharp jet-black monoline editorial vector illustration style with clean Swiss/indie vinyl sleeve precision. Leave the top 16% outer edge completely pure empty white for typography overlay. Add two tiny minimalist black geometric registration crosshairs (a small circle with a thin plus cross) near the far left and far right mid-horizon. - LOWER HALF (bottom 46%): separated by a crisp, straight horizontal dividing line across the full width, filled edge-to-edge with a rich, deep, atmospheric grainy gradient transitioning smoothly from near-black (#0A0F1A) at the horizon line through deep royal cobalt blue (#1B3B8C) and luminous electric cyan (#18A0D8) to a subtle whisper of warm sunlit gold (#E8C56A) along the very bottom edge, with tactile fine print film grain texture. Strict constraints: Full-bleed edge-to-edge filling the entire square canvas. No circular outer frame, no border, no drop shadow, no black canvas corners, no jewel case. Keep the center 32% circular zone uncluttered and seamless — DO NOT draw any center hole or white circle in the middle. STRICTLY NO TEXT, NO LETTERS, NO CHINESE CHARACTERS, NO NUMBERS, NO BARCODES, NO SEALS, NO SIGNATURES, NO WATERMARKS anywhere. Never use traditional Chinese ink-wash, watercolor brushwork, yellowed vintage paper, or 3D glossy plastic shading.

#### 样稿 2（B 线 · 节奏颗粒）：`1343 单吐tuku · tu`（`1343_tu_v2`）
- **文件候选名**：`1343_tu_v2_a.webp`、`1343_tu_v2_b.webp`
- **完整 Prompt**：
  > Square 1:1 full-bleed flat graphic design artwork for a modern independent music vinyl/CD label (top-down orthographic print file, NOT a 3D mockup, NOT a circular crop with outer background). Visual motif: a crisp, punchy single rhythmic pulse expressed through bold modernist graphic shapes — a vibrant radiating paper-cutout starburst and playful kinetic geometric arcs, sharp triangles, and floating rhythmic dots bursting cleanly across the upper half arc (representing a single crisp staccato musical note). Style: contemporary indie record-label graphic design inspired by Matisse paper cutouts, bold screenprint, and Swiss limited-palette printmaking. Flat solid spot colors with crisp graphic silhouettes and subtle tactile matte uncoated paper ink grain. Playful, iconic, modern, energetic, never childish. Strict color palette (4 colors ONLY): clean cool white uncoated paper background (#F6F7F9), bold electric cobalt blue (#1D4ED8), vivid coral vermilion red (#FF5A5F), and minimal crisp jet black (#16181D) graphic accents. Composition rules: Full-bleed edge-to-edge artwork filling the entire square canvas (no outer circular frame, no border, no drop shadow, no black corners). Concentrate the strongest bold graphic focal interest in the upper half arc (radius 38% to 76% from center) so it stands out immediately when half-inserted in a player slot. Keep the center 32% circular zone calm and continuous — DO NOT draw any center spindle hole or white circle in the middle. Keep the outer 14% rim visually clean and uncluttered for curved typography overlay. STRICTLY NO TEXT, NO LETTERS, NO CHINESE CHARACTERS, NO NUMBERS, NO WATERMARKS anywhere. Zero 3D shading, zero photorealism, zero traditional Chinese ink-wash or gongbi painting, zero yellowed aged paper.

#### 样稿 3（B 线 · 乐曲色块）：`1352 春耕曲 · 第1段`（`1352_seg1_v2`）
- **文件候选名**：`1352_seg1_v2_a.webp`、`1352_seg1_v2_b.webp`
- **完整 Prompt**：
  > Square 1:1 full-bleed flat graphic design artwork for a modern independent music vinyl/CD label (top-down orthographic print file, NOT a 3D mockup, NOT a circular crop with outer background). Visual motif: bright, lively spring vitality expressed through abstract modernist graphic forms — bold Matisse-style paper-cutout blooming sprout petals and sweeping organic topographic contour ribbons evoking fresh spring fields and flowing water, arranged dynamically with playful rhythm and balanced negative space. Style: contemporary indie record-label graphic design inspired by Matisse cutouts, psychedelic limited-color topographic vinyl sleeves, and matte screenprint art. Flat solid spot colors with crisp organic graphic shapes and subtle tactile uncoated paper grain. Fresh, cheerful, stylish, never old-fashioned or childish. Strict color palette (4 colors ONLY): clean fresh off-white uncoated paper background (#F7F5F0), bold brick terracotta red (#C84B31), vibrant spring pine green (#2D8A68), and bright cobalt blue (#2563EB). Composition rules: Full-bleed edge-to-edge artwork filling the entire square canvas (no outer circular frame, no border, no drop shadow, no black corners). Concentrate the strongest bold graphic focal interest in the upper half arc (radius 38% to 76% from center) so it stands out immediately when half-inserted in a player slot. Keep the center 32% circular zone calm and continuous — DO NOT draw any center spindle hole or white circle in the middle. Keep the outer 14% rim visually clean and uncluttered for curved typography overlay. STRICTLY NO TEXT, NO LETTERS, NO CHINESE CHARACTERS, NO NUMBERS, NO WATERMARKS anywhere. Zero 3D shading, zero photorealism, zero traditional Chinese ink-wash or gongbi painting, zero yellowed antique silk or aged paper, no literal cows or farmers.

---

## 7. dad 授权决策清单（透明可追溯）

以下 9 项均经 dad 明确授权由架构师（agy Neon High）直接拍板，标注了每项的理由与是否属于可随时推翻的默认值：

| 编号 | 决策项 | 定稿结论 | 核心理由 | 是否可推翻 |
|---|---|---|---|---|
| **1a** | 同科目能否跨 A/B 线 | **允许跨线**（按单张 session 情绪分配） | 贴合 dad Q1=B「按单张盘面情绪自由分配」；同厂牌平面语汇 + 统一 SVG 骨架已保证整体和谐，跨线让乐段反差更有换碟仪式感 | 可推翻默认值 |
| **1b** | 3 个边界样本归线 | `1034·吹高音6` → **A 线**（炽红金渐变）；`1352·第1段` → **B 线**；`1352·自由乐段` → **A 线** | 吹高音6本质是专注气息张力；春耕第1段明快行进且需与基本功拉开对比；自由乐段为全曲最舒展散板 | 可推翻默认值 |
| **1c** | 新增未标情绪项默认线 | **默认 B 线**（明确气息/静气类建项时手标 A 线） | 儿童练习曲目大多偏节奏明快，B 线色板辨识度高、扩展性强 | 可推翻默认值 |
| **2a** | 图字分工 | **文字 100% 归前端 SVG，Hermes 严禁生成任何文字** | 杜绝 AI 中文/数字乱码，保证曲名/环节随业务数据自动同步 | 架构硬约束（不建议推翻） |
| **2b** | 唱片装饰标记取舍 | **仅 A 线保留纯几何标记（左右细十字准星 + 水平分割线）**；不做条形码/`SIDE A` 文字生图；矢量工业标记列为后续可选 SVG 迭代 | 兼顾本轮不改管线红线与 Ref A 工业感，同时避免 AI 画英文/条形码乱码 | 可推翻默认值（后续可补 SVG） |
| **3a** | 限色规则与纯黑白盘 | **B 线严格 2–4 色（含底色）**，底色限定纯白/冷白/干净浅纸白/饱和实底；**允许纯黑白盘**（分配给 `1343·ku`） | 彻底消灭 v1 偏黄发旧感；引入纯黑白盘拉开系列视觉节奏 | 可推翻默认值 |
| **3b** | 题材自由度 | **现代平面符号化转译**（保留情绪/意象共鸣，彻底放弃具象课本直译） | 既有曲目归属感，又达到 Ref A/B 同级独立唱片设计水准 | 可推翻默认值 |
| **4a** | 首批样稿选品 | **3 张样稿 × 各 2 候选（共 6 图）**：`1034·正常长音`（A 线）、`1343·tu`（B 线几何节奏）、`1352·第1段`（B 线剪纸拓扑） | 最小额度同时验证 A 线黑白渐变、B 线高对比几何、B 线乐曲多色块三条核心子方向 | 可推翻默认值 |
| **4b** | 绝对禁区 | 禁国画笔触、禁发黄旧底、禁具象课本直译、禁 3D 假盘盒与假白孔、禁低幼卡通、禁一切内嵌文字与印章 | 封死 v1 失败根因与历史生图常见废片陷阱 | 风格红线（不建议放宽） |


---

## 8. 样稿挑定结论与剩余 9 项派发规格

> **评审基线**：已亲眼逐张评审 `review-grid-v2.png` 及 3 张高清单行审阅图（`review-row-1034_longtone_v2.png`、`review-row-1343_tu_v2.png`、`review-row-1352_seg1_v2.png`），均叠加圆形裁切、中心 `r=14/32` 轴环与准备态上半 50% 露出线模拟。
> **总体裁定**：**A 线与 B 线双线全部定案 ✅**（6/6 无假中心白孔、无圆外边框、无内嵌乱码文字、无 3D 假盘盒、彻底洗掉 v1 传统国画与偏黄旧底；3 张样稿各挑定 1 张进入最终池，直接放行剩余 9 项批量出图）。

---

### 8.1 首批 3 张样稿挑定结论

| 样稿 | 胜出文件 | 落选文件 | 技术参数 | 逐条对照 v2 规范的挑定理由 |
|---|---|---|---|---|
| **样稿 1（A 线）**<br>`1034 吸气长音 · 正常长音练习` | **`1034_longtone_v2_b.webp`** ✅<br>（转正名 `1034_longtone_v2.webp`） | `_a` | 39.9KB<br>`light / dark` | 1. `_b` 的黑线声波带从左到右**连续贯通**，精准对应「长音绵延不断」（`_a` 左右断开呈双瓣）；<br>2. 中央四芒星与两侧小菱形悬在 `r=32` 轴环与 `r=79` 曲名弧之间的绝对净空区（`_a` 星芒偏低贴近灰环）；<br>3. 水平分割线精准贴合准备态 50% 露出线，左右十字准星与下半「黑→深蓝→电青→暖金」颗粒渐变场高级克制。 |
| **样稿 2（B 线·节奏）**<br>`1343 单吐tuku · tu` | **`1343_tu_v2_a.webp`** ✅<br>（转正名 `1343_tu_v2.webp`） | `_b` | 34.6KB<br>`mid / dark` | 1. 4 色（冷白 + 电光钴蓝 + 珊瑚红 + 墨黑）严守限色，放射切片与圆点干净利落、极具单吐短促颗粒感；<br>2. 顶部 `r=79` 弧带留白呼吸感显著优于 `_b`（`_b` 顶部大色块顶死 12 点边缘，不利弧形曲名阅读）；<br>3. 中心 32% 留空自然无假孔。 |
| **样稿 3（B 线·乐曲）**<br>`1352 春耕曲 · 第1段` | **`1352_seg1_v2_b.webp`** ✅<br>（转正名 `1352_seg1_v2.webp`） | `_a` | 57.4KB<br>`mid / dark` | 1. 中心 32% 留白极度圆润干净，套上 `r=32` 透明夹环与 `r=14` 轴孔后零斩断花瓣与水波主体（`_a` 主花根部略侵入灰环）；<br>2. 12 点钟方向自然留出曲名呼吸槽，上下 360° 全盘（剪纸芽瓣 + 流动等高水纹）在完整赏析弹窗里饱满精致，4 色严守且毫无 v1 老气感。 |

### 8.2 从样稿沉淀的 3 条批量调优微调（已融入下方 9 条 Prompt）
1. **A 线线条清晰度**：在保持锐利单线的基础上强调 `crisp medium-fine jet-black lines`（避免过细在 iPad mini 缩小时变淡），并延续 `_b` 的**左右贯通感**与**中央星芒抬高避开 `r=32` 轴环**。
2. **B 线 360° 完整性**：吸取 `1352_seg1_v2_b` 的成功经验，明确要求 **360° 全盘平衡构图 + 上半弧为主焦点 + 中心 32% 环绕式干净留空**（避免类似 `1343_tu` 下半大片空白，同时确保中心不被 `r=32` 轴环斩断）。
3. **体积 60KB 门禁兜底**：复杂 B 线图在 quality 84 时接近 57–60KB，后处理脚本若超过 `60KB` 按 `quality 82 → 80 → 78` 自动阶梯压至 `≤ 60KB`。

---

### 8.3 12 项完整总清单与剩余 9 项派发状态

| # | item × session（规范化键） | 最终文件名 | 风格线 | 当前状态 |
|---|---|---|---|---|
| 1 | `1034 吸气长音 · 正常长音练习` | `1034_longtone_v2.webp` | A 线 | **已挑定 ✅（取 `_b`）** |
| 2 | `1343 单吐tuku · tu` | `1343_tu_v2.webp` | B 线 | **已挑定 ✅（取 `_a`）** |
| 3 | `1352 春耕曲 · 第1段` | `1352_seg1_v2.webp` | B 线 | **已挑定 ✅（取 `_b`）** |
| 4 | `1034 吸气长音 · 八度练习` | `1034_octave_v2.webp` | A 线 | **待本批出 2 候选** |
| 5 | `1034 吸气长音 · 吹高音6` | `1034_high6_v2.webp` | A 线 | **待本批出 2 候选** |
| 6 | `1352 春耕曲 · 自由乐段` | `1352_free_v2.webp` | A 线 | **待本批出 2 候选** |
| 7 | `1343 单吐tuku · ku` | `1343_ku_v2.webp` | B 线（纯黑白） | **待本批出 2 候选** |
| 8 | `1352 春耕曲 · 第3段（前2天）` | `1352_seg3_a_v2.webp` | B 线 | **待本批出 2 候选** |
| 9 | `1352 春耕曲 · 第3段（中间2天）` | `1352_seg3_b_v2.webp` | B 线 | **待本批出 2 候选** |
| 10 | `1352 春耕曲 · 第3段（后2天）` | `1352_seg3_c_v2.webp` | B 线 | **待本批出 2 候选** |
| 11 | `1352 春耕曲 · 第4段（前3天）` | `1352_seg4_a_v2.webp` | B 线 | **待本批出 2 候选** |
| 12 | `1352 春耕曲 · 第4段（后3天）` | `1352_seg4_b_v2.webp` | B 线 | **待本批出 2 候选** |

---

### 8.4 剩余 9 项完整派发规格（直接转 Hermes 执行）

#### 通用执行与门禁要求（9 项统一）
- **候选数量**：每项生成 **2 张候选**（`_a.webp`、`_b.webp`），合计 **18 张图**（`aspect_ratio="square"`）。
- **落盘目录**：`~/.hermes/profiles/coder/cache/scratch/disc-covers-v2/out/`（**不要**动 `scratch/disc-covers/` 的 v1 18 张旧候选，也不要直接写进 `src/`，待挑定后统一转正进 `src/kid_app/static/practice-dsh-assets/disc/covers/` 与 `disc-manifest.js`）。
- **门禁要求（逐张必过）**：
  1. `640×640` WebP，quality 84 起步，单张必须 **`≤ 60KB`**（超 60KB 按 `82 → 80 → 78` 自动降质）；
  2. 满出血：无外圆框/白边/黑角/阴影、**无画在中心的假白孔**；
  3. 零文字：0 汉字 / 0 字母 / 0 数字 / 0 印章 / 0 条形码；
  4. 自动按上半圆（`y < 0.5H`, `r ∈ [0.35R, 0.95R]`）Rec.709 均值标定 `tone`（`<0.38 dark / 0.38–0.68 mid / >0.68 light`）与 `ink`（`dark`→`light`，`mid/light`→`dark`）；
  5. 为这 9 项产出单行审阅图 `review-row-{slug}.png`（叠加圆形裁切 + `r=14/32` 轴环 + 50% 露出线），方便快速终挑。

---

#### 【A 线 · 第 1/3】`1034 吸气长音 · 八度练习`（`1034_octave_v2_a/b.webp`）
```text
Square 1:1 full-bleed flat graphic design artwork for a modern independent vinyl/CD record label (top-down orthographic print file, NOT a 3D mockup, NOT a circular crop with outer background). Layout split cleanly in half horizontally right at the vertical center (around 50% to 52% from top): - UPPER HALF (top 52%): crisp, clean pure white uncoated paper surface (#FAFAFA). Spanning smoothly from left to right across the upper middle arc (between 18% and 42% from top), place a sleek symmetric composition of two layered geometric arched sound-bridges (a lower arc and a higher echo arc connected by crisp vertical harmonic interval lines and paired tiny minimalist star-dots, representing a precise musical octave leap), drawn in crisp medium-fine jet-black monoline editorial vector illustration style with Swiss/indie vinyl sleeve precision. Keep the central focal star well above the center hub (above 34% from top) and leave the top 16% outer edge completely pure empty white for typography overlay. Add two tiny minimalist black geometric registration crosshairs (a small circle with a thin plus cross) near the far left and far right mid-horizon. - LOWER HALF (bottom 48%): separated by a crisp, straight horizontal dividing line across the full width, filled edge-to-edge with a rich, deep, atmospheric grainy gradient transitioning smoothly from obsidian black (#11121E) at the horizon line through deep indigo violet (#3B2F8F) and cool glacial blue (#5FA8D3) to a soft silver-mist glow (#D8E2DC) along the very bottom edge, with tactile fine print film grain texture. Strict constraints: Full-bleed edge-to-edge filling the entire square canvas. No circular outer frame, no border, no drop shadow, no black canvas corners, no jewel case. Keep the center 32% circular zone uncluttered and seamless — DO NOT draw any center hole or white circle in the middle. STRICTLY NO TEXT, NO LETTERS, NO CHINESE CHARACTERS, NO NUMBERS, NO BARCODES, NO SEALS, NO SIGNATURES, NO WATERMARKS anywhere. Never use traditional Chinese ink-wash, watercolor brushwork, yellowed vintage paper, or 3D glossy plastic shading.
```

#### 【A 线 · 第 2/3】`1034 吸气长音 · 吹高音6`（`1034_high6_v2_a/b.webp`）
```text
Square 1:1 full-bleed flat graphic design artwork for a modern independent vinyl/CD record label (top-down orthographic print file, NOT a 3D mockup, NOT a circular crop with outer background). Layout split cleanly in half horizontally right at the vertical center (around 50% to 52% from top): - UPPER HALF (top 52%): crisp, clean pure white uncoated paper surface (#FAFAFA). Spanning cleanly across the upper middle arc (between 18% and 42% from top), place a crisp symmetric editorial line-art composition of sleek upward-converging harmonic rays and sweeping symmetrical ascending curves culminating in a sharp geometric eight-point zenith starburst floating at top center (around 24% from top, representing focused energy reaching a piercing high musical note), drawn in crisp medium-fine jet-black monoline vector illustration style with Swiss/indie vinyl sleeve precision. Leave the top 16% outer edge completely pure empty white for typography overlay. Add two tiny minimalist black geometric registration crosshairs (a small circle with a thin plus cross) near the far left and far right mid-horizon. - LOWER HALF (bottom 48%): separated by a crisp, straight horizontal dividing line across the full width, filled edge-to-edge with a rich, high-energy atmospheric grainy gradient transitioning smoothly from deep charcoal-obsidian (#180C0E) at the horizon line through intense crimson vermilion (#B8292F) and glowing solar orange (#FF6B35) to radiant warm gold (#FFD166) along the very bottom edge, with tactile fine print film grain texture. Strict constraints: Full-bleed edge-to-edge filling the entire square canvas. No circular outer frame, no border, no drop shadow, no black canvas corners, no jewel case. Keep the center 32% circular zone uncluttered and seamless — DO NOT draw any center hole or white circle in the middle. STRICTLY NO TEXT, NO LETTERS, NO CHINESE CHARACTERS, NO NUMBERS, NO BARCODES, NO SEALS, NO SIGNATURES, NO WATERMARKS anywhere. Never use traditional Chinese ink-wash, watercolor brushwork, yellowed vintage paper, or 3D glossy plastic shading.
```

#### 【A 线 · 第 3/3】`1352 春耕曲 · 自由乐段`（`1352_free_v2_a/b.webp`）
```text
Square 1:1 full-bleed flat graphic design artwork for a modern independent vinyl/CD record label (top-down orthographic print file, NOT a 3D mockup, NOT a circular crop with outer background). Layout split cleanly in half horizontally right at the vertical center (around 50% to 52% from top): - UPPER HALF (top 52%): crisp, clean pure white uncoated paper surface (#FAFAFA). Spanning gracefully from left to right across the upper middle arc (between 18% and 42% from top), place a poetic minimalist symmetric line-art composition of two stylized geometric swallow silhouettes gliding effortlessly along continuous flowing wind-ribbon curves with tiny floating star-specks (modern graphic vector lines, NOT traditional brush birds, representing an airy free-tempo cadenza), drawn in crisp medium-fine jet-black monoline editorial illustration style with Swiss/indie vinyl sleeve precision. Keep the motif comfortably above the center hub (above 34% from top) and leave the top 16% outer edge completely pure empty white for typography overlay. Add two tiny minimalist black geometric registration crosshairs (a small circle with a thin plus cross) near the far left and far right mid-horizon. - LOWER HALF (bottom 48%): separated by a crisp, straight horizontal dividing line across the full width, filled edge-to-edge with a serene, expansive atmospheric grainy gradient transitioning smoothly from deep twilight slate (#0C1821) at the horizon line through clear sky blue (#1B6CA8) and fresh spring teal-emerald (#52B788) to a gentle sunlit pale gold (#F4D35E) along the very bottom edge, with tactile fine print film grain texture. Strict constraints: Full-bleed edge-to-edge filling the entire square canvas. No circular outer frame, no border, no drop shadow, no black canvas corners, no jewel case. Keep the center 32% circular zone uncluttered and seamless — DO NOT draw any center hole or white circle in the middle. STRICTLY NO TEXT, NO LETTERS, NO CHINESE CHARACTERS, NO NUMBERS, NO BARCODES, NO SEALS, NO SIGNATURES, NO WATERMARKS anywhere. Never use traditional Chinese ink-wash, watercolor brushwork, yellowed vintage paper, or 3D glossy plastic shading.
```

---

#### 【B 线 · 第 1/6（纯黑白盘）】`1343 单吐tuku · ku`（`1343_ku_v2_a/b.webp`）
```text
Square 1:1 full-bleed flat graphic design artwork for a modern independent music vinyl/CD label (top-down orthographic print file, NOT a 3D mockup, NOT a circular crop with outer background). Visual motif: a bold, punchy double-beat rhythmic impulse expressed in stark high-contrast monochrome screenprint graphics — interlocking twin concentric pulse rings, bold geometric zigzag acoustic waves, and crisp paired black-and-white halftone/woodcut rhythm wedges orbiting around a clean calm center in a balanced 360-degree graphic composition, with the sharpest paired rhythmic burst anchored in the upper half arc (radius 38% to 76% from center, representing crisp double articulation). Style: iconic stark black-and-white indie rock vinyl label graphic design (inspired by bold monochrome globe/geometric screenprint sleeves). Pure flat ink contrast with crisp edges and subtle uncoated matte paper grain. Striking, modern, never childish. Strict color palette (2 colors ONLY — PURE MONOCHROME): clean crisp white uncoated paper background (#FAFAFA) and deep jet black ink (#141619). ZERO other colors, zero gray gradients. Composition rules: Full-bleed edge-to-edge artwork filling the entire square canvas (no outer circular frame, no border, no drop shadow, no black corners). Balanced 360-degree circular graphic flow while keeping the center 32% circular zone clean calm white — DO NOT draw any center spindle hole or artificial black/white ring in the middle. Keep the top outer 14% rim visually uncluttered for curved typography overlay. STRICTLY NO TEXT, NO LETTERS, NO CHINESE CHARACTERS, NO NUMBERS, NO WATERMARKS anywhere. Zero 3D shading, zero photorealism, zero traditional Chinese brushwork, zero yellowed paper.
```

#### 【B 线 · 第 2/6】`1352 春耕曲 · 第3段（前2天）`（`1352_seg3_a_v2_a/b.webp`）
```text
Square 1:1 full-bleed flat graphic design artwork for a modern independent music vinyl/CD label (top-down orthographic print file, NOT a 3D mockup, NOT a circular crop with outer background). Visual motif: crisp early-morning rhythmic momentum expressed through bold modernist graphic forms — graphic diagonal furrow bands, crisp geometric sprouting chevron motifs, and playful scattered star-dots arranged in a balanced 360-degree orbiting layout around a calm center, with the boldest sprouting silhouette anchored in the upper half arc (radius 38% to 76% from center). Style: contemporary indie record-label graphic design inspired by stark two-ink screenprint on tinted stock (bold graphic silhouette on powder-blue label paper). Flat solid spot colors with crisp graphic shapes and subtle tactile matte uncoated paper ink grain. Cool, fresh, playful, modern, never childish. Strict color palette (3 colors ONLY): solid crisp powder sky-blue uncoated paper background (#93B7D5), bold jet black (#181A1F), and crisp pure white (#FAFAFA). Composition rules: Full-bleed edge-to-edge artwork filling the entire square canvas (no outer circular frame, no border, no drop shadow, no black corners). Balanced 360-degree composition with a clean calm center 32% circular zone in continuous powder-blue background — DO NOT draw any center spindle hole or white circle in the middle. Keep the top outer 14% rim uncluttered for curved typography overlay. STRICTLY NO TEXT, NO LETTERS, NO CHINESE CHARACTERS, NO NUMBERS, NO WATERMARKS anywhere. Zero 3D shading, zero photorealism, zero traditional Chinese brushwork, zero yellowed paper, no literal cows or farmers.
```

#### 【B 线 · 第 3/6】`1352 春耕曲 · 第3段（中间2天）`（`1352_seg3_b_v2_a/b.webp`）
```text
Square 1:1 full-bleed flat graphic design artwork for a modern independent music vinyl/CD label (top-down orthographic print file, NOT a 3D mockup, NOT a circular crop with outer background). Visual motif: energetic midday rhythm expressed through bold swirling abstract topographic marbling and layered organic map-like water-field contours orbiting dynamically in a full 360-degree spiral ring around a calm clean center, with crisp graphic crest waves peaking in the upper half arc (radius 38% to 76% from center). Style: contemporary indie record-label graphic design inspired by bold limited-color psychedelic topographic vinyl sleeves and matte flat screenprint art. Flat solid spot colors with crisp organic edges and subtle uncoated paper grain. Vivid, rhythmic, collectible, modern. Strict color palette (4 colors ONLY): crisp cobalt royal blue (#1E40AF), vivid vermilion red (#E63946), clean light off-white paper (#F4EFE6), and bright warm mustard ochre (#E9B44C). Composition rules: Full-bleed edge-to-edge artwork filling the entire square canvas (no outer circular frame, no border, no drop shadow, no black corners). Balanced 360-degree graphic flow while keeping the center 32% circular zone calm and uncluttered in continuous off-white paper — DO NOT draw any center spindle hole or artificial white circle in the middle. Keep the top outer 14% rim visually calm enough for curved typography overlay. STRICTLY NO TEXT, NO LETTERS, NO CHINESE CHARACTERS, NO NUMBERS, NO WATERMARKS anywhere. Zero 3D shading, zero photorealism, zero traditional Chinese brushwork, zero yellowed antique paper.
```

#### 【B 线 · 第 4/6】`1352 春耕曲 · 第3段（后2天）`（`1352_seg3_c_v2_a/b.webp`）
```text
Square 1:1 full-bleed flat graphic design artwork for a modern independent music vinyl/CD label (top-down orthographic print file, NOT a 3D mockup, NOT a circular crop with outer background). Visual motif: warm dusk calm and lyrical sway expressed through ultra-bold Matisse paper-cutout minimalism — sweeping oversized crisp white silhouette leaf-arcs, curving organic sprout stems, and floating graphic sunset seed-droplets curving gracefully around a clean calm center in a balanced 360-degree composition, with the largest iconic cutout petal sweep crowning the upper half arc (radius 38% to 76% from center). Style: iconic bold two-tone indie vinyl sleeve graphic design (oversized white paper-cutout graphic on rich matte terracotta red label stock). Flat solid spot colors with sharp, confident organic silhouettes and subtle tactile matte paper grain. Warm, refined, timeless, modern. Strict color palette (3 colors ONLY): rich solid matte brick terracotta red background (#B8422B), crisp pure white paper-cutout shapes (#FAFAFA), and tiny minimal deep charcoal accents (#1C1E22). Composition rules: Full-bleed edge-to-edge artwork filling the entire square canvas (no outer circular frame, no border, no drop shadow, no black corners). Keep the center 32% circular zone clean continuous terracotta red — DO NOT draw any center spindle hole or white circle in the middle. Keep the top outer 14% rim uncluttered for curved typography overlay. STRICTLY NO TEXT, NO LETTERS, NO CHINESE CHARACTERS, NO NUMBERS, NO WATERMARKS anywhere. Zero 3D shading, zero photorealism, zero traditional Chinese brushwork, zero yellowed antique silk.
```

#### 【B 线 · 第 5/6】`1352 春耕曲 · 第4段（前3天）`（`1352_seg4_a_v2_a/b.webp`）
```text
Square 1:1 full-bleed flat graphic design artwork for a modern independent music vinyl/CD label (top-down orthographic print file, NOT a 3D mockup, NOT a circular crop with outer background). Visual motif: accelerating tempo and exuberant growing energy expressed through bold painterly organic flat-color graphic collage — an iconic oversized hand-cut olive-green radial star-flower ring framing the calm center, accented by playful floating cobalt-blue and bright tangerine-orange organic color patches and crisp rhythmic dots dancing around the full 360-degree disc, with vibrant blossoming energy peaking in the upper half arc (radius 38% to 76% from center). Style: contemporary indie album vinyl label art inspired by bold organic screenprint collage and expressive flat paper-cutout graphics. Flat solid spot colors with confident tactile edges and subtle matte uncoated paper grain. Joyful, modern, artistic, never childish. Strict color palette (4 colors ONLY): clean fresh off-white uncoated paper background (#F7F5F0), bold olive-emerald green (#4F8A3D), vibrant tangerine orange (#F06428), and bright cobalt blue (#2B59C3). Composition rules: Full-bleed edge-to-edge artwork filling the entire square canvas (no outer circular frame, no border, no drop shadow, no black corners). Balanced 360-degree composition with a clean calm center 32% circular zone in continuous off-white paper — DO NOT draw any center spindle hole or artificial white circle in the middle. Keep the top outer 14% rim visually uncluttered for curved typography overlay. STRICTLY NO TEXT, NO LETTERS, NO CHINESE CHARACTERS, NO NUMBERS, NO WATERMARKS anywhere. Zero 3D shading, zero photorealism, zero traditional Chinese brushwork, zero yellowed antique paper.
```

#### 【B 线 · 第 6/6】`1352 春耕曲 · 第4段（后3天）`（`1352_seg4_b_v2_a/b.webp`）
```text
Square 1:1 full-bleed flat graphic design artwork for a modern independent music vinyl/CD label (top-down orthographic print file, NOT a 3D mockup, NOT a circular crop with outer background). Visual motif: joyful harvest finale and celebratory musical climax expressed through bold modernist graphic printmaking — dynamic radiating golden geometric grain-ray wedges, festive Matisse-cutout sunburst petals, and buoyant coral-red and pure-white confetti dots orbiting vibrantly in a full 360-degree festive ring around a clean calm center, with the brightest celebratory crown anchored in the upper half arc (radius 38% to 76% from center). Style: contemporary indie record-label graphic design with bold flat screenprint silhouettes on rich solid deep-blue stock and subtle tactile matte uncoated paper grain. Celebratory, crisp, high-contrast, modern, never old-fashioned. Strict color palette (4 colors ONLY): deep vibrant midnight-indigo blue background (#162B5C), radiant warm harvest yellow-gold (#F6C945), lively coral red (#FF5A5F), and crisp pure white (#FAFAFA). Composition rules: Full-bleed edge-to-edge artwork filling the entire square canvas (no outer circular frame, no border, no drop shadow, no black corners). Keep the center 32% circular zone clean continuous midnight-indigo blue — DO NOT draw any center spindle hole or white circle in the middle. Keep the top outer 14% rim uncluttered for curved typography overlay. STRICTLY NO TEXT, NO LETTERS, NO CHINESE CHARACTERS, NO NUMBERS, NO WATERMARKS anywhere. Zero 3D shading, zero photorealism, zero traditional Chinese brushwork, zero yellowed antique silk.
```

---

### 8.5 本轮替 dad 做的决策清单（可追溯）
1. **双线方向正式定案**：基于 6 张样稿实测效果，判定 A 线（极简黑白线稿 + 颗粒渐变场）与 B 线（2–4 色限色印刷平面）**全部通过验证、无需重出样稿**，直接放行剩余 9 项。
2. **首批 3 张样稿终选**：`1034_longtone_v2` 选 **`_b`**（贯通声波 + 星芒避环）、`1343_tu_v2` 选 **`_a`**（节奏干净 + 顶弧透气）、`1352_seg1_v2` 选 **`_b`**（中心 32% 留空完美 + 12 点曲名呼吸槽）。（若 dad 回看更偏爱另一候选，scratch 中 `_a/_b` 均保留，可随时秒换）
3. **批量 Prompt 调优**：A 线加重黑线可读性并固定 50–52% 水平切线；B 线统一要求 360° 环绕式平衡构图避免下半大块留白；体积超 60KB 时允许 `quality 82→80→78` 阶梯压缩。
4. **批次规模**：剩余 9 项每项出 2 候选（共 18 图）先落 `scratch/disc-covers-v2/out/` 并拼单行审阅图，待终挑后再统一转正入 `covers/` 与 `disc-manifest.js`。


---

## 9. 剩余 9 项终挑结论与全部 12 项转正清单

> **评审基线**：已亲眼逐张评审剩余 9 项全部 9 张高清审阅图（`review-row-*.png` 共 18 张候选）并复核 `out/*.webp` 最终体积与 `report-batch.json` 门禁。
> **总体裁定**：**剩余 9 项全部一次过关 ✅**（24/24 候选均 640×640、`≤ 60.0KB`、零假白孔、零外框、零乱码文字；**12/12 标杆封面已全部挑定完成**，可直接转正入库 `covers/` 与 `disc-manifest.js`）。

---

### 9.1 剩余 9 项逐项挑定结论

| # | 科目 · Session | 胜出候选 | 落选 | 实测大小 / `tone` / `ink` | 逐项挑定理由 |
|---|---|---|---|---|---|
| 4 | `1034 · 八度练习`（A 线） | **`1034_octave_v2_b.webp`** ✅ | `_a` | 22.3KB<br>`light / dark` | 单线双拱桥更清透利落，上下两条声桥均完整浮于 `r=32` 轴环之上零压边（`_a` 下桥略贴灰环），垂直音程刻度与顶星清晰耐看。 |
| 5 | `1034 · 吹高音6`（A 线） | **`1034_high6_v2_a.webp`** ✅ | `_b` | 34.9KB<br>`light / dark` | 向上聚束的几何射线更紧致挺拔，顶星位置精准落在黄金净空区，下半深玄→赤红→暖金高能渐变层次更亮透，左右准星距边缘留白更稳。 |
| 6 | `1352 · 自由乐段`（A 线） | **`1352_free_v2_a.webp`** ✅ | `_b` | 23.9KB<br>`light / dark` | 双燕对称面向居中，翼尖完全避开 `r=79` 顶部曲名弧与 `r=32` 轴环（`_b` 左燕翼尖侵入顶弧且构图偏斜），风线舒展空灵。 |
| 7 | `1343 · ku`（B 线·纯黑白） | **`1343_ku_v2_b.webp`** ✅ | `_a` | 56.8KB<br>`mid / dark` | 双脉冲闪电左右对称分开，12 点钟正中留出**干净纯白呼吸槽**供「单吐tuku」曲名弧清晰阅读，且双峰形态精准呼应「ku 双连击」（`_a` 中央尖刺直插 12 点顶弧）。 |
| 8 | `1352 · 第3段（前2天）`（B 线·粉蓝实底） | **`1352_seg3_a_v2_b.webp`** ✅ | `_a` | 34.0KB<br>`mid / dark` | 中央几何萌芽剪影更大更利落，左右黑白速度线动感极强，顶部 `r=79` 保留大片纯净粉蓝底确保深色曲名超高对比，下半放射耕纹比 `_a` 更轻盈。 |
| 9 | `1352 · 第3段（中间2天）`（B 线·拓扑流纹） | **`1352_seg3_b_v2_b.webp`** ✅ | `_a` | 57.3KB<br>`mid / dark` | 12 点顶冠留出**完整干净的浅米白月牙**给「春耕曲」曲名弧，下方钴蓝+朱红+暖芥黄流纹浪冠极具动势，中心 32% 留白圆润不斩断主体（`_a` 密集红蓝直接涌入顶弧）。 |
| 10 | `1352 · 第3段（后2天）`（B 线·砖陶红实底） | **`1352_seg3_c_v2_a.webp`** ✅ | `_b` | 39.0KB<br>`mid / dark` | 白色大剪纸禾叶沿中心优雅环抱，陶红留白克制高级如画廊黑胶（`_b` 左右中段偏碎）；深色字配浅描边在陶红与白叶上均保持清晰对比。 |
| 11 | `1352 · 第4段（前3天）`（B 线·有机星花） | **`1352_seg4_a_v2_b.webp`** ✅ | `_a` | 57.5KB<br>`mid / dark` | **顶冠干净米白月牙压倒性胜出**（`_a` 橙瓣直顶 12 点边缘且体积卡在 60.0KB 临界），中心 `r=32` 轴环稳居橄榄绿星花正中，360° 色彩欢快平衡。 |
| 12 | `1352 · 第4段（后3天）`（B 线·深蓝金穗高潮） | **`1352_seg4_b_v2_a.webp`** ✅ | `_b` | 58.1KB<br>`dark / light` | 12 点顶冠留出纯净深海蓝月牙，浅白曲名弧（`ink: 'light'`）对比度满分；金色几何麦穗与珊瑚红礼花环绕中心净空热烈而不杂乱，体积也更优（58.1KB vs 59.8KB）。 |

---

### 9.2 全部 12 项转正清单与 `disc-manifest.js` 精确映射规格（交接 hermes / grok 执行）

> **转正步骤**：
> 1. 清理 `src/kid_app/static/practice-dsh-assets/disc/covers/` 下旧的 12 张 `*_v1.webp`（v1 旧备份已完好保留在 `~/.hermes/profiles/coder/cache/scratch/disc-covers/` 不动）；
> 2. 从 `~/.hermes/profiles/coder/cache/scratch/disc-covers-v2/out/` 复制下表 12 张胜出候选至 `src/kid_app/static/practice-dsh-assets/disc/covers/` 并去 `_a`/`_b` 后缀重命名为「转正文件名」；
> 3. 按下表精确规范化键更新 `src/kid_app/static/practice-dsh-assets/disc/disc-manifest.js`（**保持 100% 纯数据零函数**，移除 `mock: true`；注意 `normalizeSessionKey()` 会剥离括号 `（）` 与 `「」`）：
>    - **兼容性必保 1**：`byItemSession` 同时保留 `'1034::正常长音练习'`（生产库真值）与 `'1034::正常长音'`（[test_practice_dsh_disc_surface.py:29](../../tests/test_practice_dsh_disc_surface.py) 契约键），均指向 `'1034_longtone_v2.webp'`；
>    - **兼容性必保 2**：`itemAliases` 中 `'春耕曲'` 从 `'1018'` 修正为生产库真值 **`'1352'`**；
>    - **科目级默认 `byItem`**：`1034` 指向 `1034_longtone_v2.webp`、`1343` 指向 `1343_tu_v2.webp`、`1352` 指向 `1352_seg1_v2.webp`。

| # | `byItemSession` 精确键（已通过 `disc-surface.js` 实测） | 源文件（`scratch/disc-covers-v2/out/`） | 转正文件名（`covers/`） | `tone` | `ink` | `theme` | `accent` |
|---|---|---|---|---|---|---|---|
| 1 | `1034::正常长音练习`（及兼容别名 `1034::正常长音`） | `1034_longtone_v2_b.webp` | `1034_longtone_v2.webp` | `light` | `dark` | `studio-mono` | `#18A0D8` |
| 2 | `1034::八度练习` | `1034_octave_v2_b.webp` | `1034_octave_v2.webp` | `light` | `dark` | `studio-mono` | `#5FA8D3` |
| 3 | `1034::吹高音6` | `1034_high6_v2_a.webp` | `1034_high6_v2.webp` | `light` | `dark` | `hall-gold` | `#FF6B35` |
| 4 | `1343::tu` | `1343_tu_v2_a.webp` | `1343_tu_v2.webp` | `mid` | `dark` | `playful-pop` | `#1D4ED8` |
| 5 | `1343::ku` | `1343_ku_v2_b.webp` | `1343_ku_v2.webp` | `mid` | `dark` | `studio-mono` | `#141619` |
| 6 | `1352::第1段` | `1352_seg1_v2_b.webp` | `1352_seg1_v2.webp` | `mid` | `dark` | `botanical` | `#C84B31` |
| 7 | `1352::第3段前2天` | `1352_seg3_a_v2_b.webp` | `1352_seg3_a_v2.webp` | `mid` | `dark` | `studio-mono` | `#93B7D5` |
| 8 | `1352::第3段中间2天` | `1352_seg3_b_v2_b.webp` | `1352_seg3_b_v2.webp` | `mid` | `dark` | `playful-pop` | `#1E40AF` |
| 9 | `1352::第3段后2天` | `1352_seg3_c_v2_a.webp` | `1352_seg3_c_v2.webp` | `mid` | `dark` | `hall-gold` | `#B8422B` |
| 10 | `1352::自由乐段` | `1352_free_v2_a.webp` | `1352_free_v2.webp` | `light` | `dark` | `ink-wash` | `#52B788` |
| 11 | `1352::第4段前3天` | `1352_seg4_a_v2_b.webp` | `1352_seg4_a_v2.webp` | `mid` | `dark` | `botanical` | `#4F8A3D` |
| 12 | `1352::第4段后3天` | `1352_seg4_b_v2_a.webp` | `1352_seg4_b_v2.webp` | `dark` | `light` | `hall-gold` | `#F6C945` |

#### `byItem` 三条科目级默认记录
| `itemId` | `art` | `tone` | `ink` | `theme` | `accent` |
|---|---|---|---|---|---|
| `'1034'` | `1034_longtone_v2.webp` | `light` | `dark` | `studio-mono` | `#18A0D8` |
| `'1343'` | `1343_tu_v2.webp` | `mid` | `dark` | `playful-pop` | `#1D4ED8` |
| `'1352'` | `1352_seg1_v2.webp` | `mid` | `dark` | `botanical` | `#C84B31` |

#### `theme` 与 CSS 结论
- **无需新增任何 `[data-disc-theme]` 规则**（`disc-slot.css` 零改动）：全部 12 项均直接复用 `disc-slot.css:540-544` 已落地的 5 个主题名（`studio-mono`、`hall-gold`、`playful-pop`、`botanical`、`ink-wash`）。

### 9.3 转正后必跑验证
```bash
# 1. 确认 covers/ 恰好 12 张 v2 WebP 且全部 640×640、≤60KB
python3 -c "
from pathlib import Path
from PIL import Image
files = sorted(Path('src/kid_app/static/practice-dsh-assets/disc/covers').glob('*.webp'))
assert len(files) == 12, [f.name for f in files]
for p in files:
    kb = p.stat().st_size / 1024
    w, h = Image.open(p).size
    assert (w, h) == (640, 640) and kb <= 60 and p.name.endswith('_v2.webp'), f'{p.name}: {w}x{h} {kb:.1f}KB'
    print(f'OK {p.name}: {w}x{h} {kb:.1f}KB')
"
# 2. JS 语法 + 143+ 项 practice-dsh 契约回归
node --check src/kid_app/static/practice-dsh-assets/disc/disc-manifest.js \
  && python3 -m pytest tests/test_practice_dsh*.py -q
```
