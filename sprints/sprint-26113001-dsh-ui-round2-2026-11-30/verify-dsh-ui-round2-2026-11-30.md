---
type: sprint
id: "26113001"
status: 进行中
branch: practice-frontend
version: v3.58
date: 2026-11-30
---

# VERIFY · 练习助手 UI 第二轮（v3.58）

环境：临时预览 `8797`（`/private/tmp/dizical-ui/serve.py`，独立 DB，auth stub user_id=7/student），
headless Chrome CDP `9223`，模板走 Jinja 自动重载。

## 一、字号与溢出（computed-style 实测）
命令：`/opt/homebrew/bin/python3 /private/tmp/dizical-ui/verify_type.py`（三视口）
```
744×1133  chip 11.5  hint 12  tag 13  title 19.344  session 15  bpm 17/13
          bar 612×149  sh=149 ch=149  tags 584×32  xOverflow=false
          document sh=1697 ch=1697
1133×744  chip 10  hint 10.5  tag 12  title 19  session 14  bpm 16/12
          bar 260×106  sh=106 ch=106   document sh=855 ch=855
440×956   chip 12  hint 13  tag 15  title 16  session 12  bpm 13.5/12
          bar 308×111  sh=111 ch=111   document sh=1718 ch=1718
```
`window.__errs` 三视口均为空。

## 二、刻度尺下移
命令：`probe_a.py`
```
744×1133  .ruler-wrap margin-block-start = 12px  top 266.3（原 254.2，+12.1）
1133×744  margin-block-start = 12px  top 225.3（原 210.3，+15；含 A 卡排版差异）
A 卡 overflow: 744/715 == clientHeight，未撑破
```
修复前实测为 `0px`（被 `margin: 0 auto !important` 覆盖）。

## 三、展开卡
命令：`verify_expand2.py`
```
wide 1133：popup 300×355.4  sh=353 ch=353  reqClipped=false
feed  744：popup 520×311.9  sh=310 ch=310  reqClipped=false
art：/static/badges/tech_chang_yin_v1.png（与所选 1034 一致）
```

## 四、封面跟随科目
```
1034 吸气长音 → tech_chang_yin_v1.png
1352 春耕曲   → rep_chun_geng_qu_v1.png
```

## 五、组合卡
命令：`verify_arqt744.py`
```
1133×744 5 卡：scrollLeft=0  A x=16 w=360（整卡可见） sw=1476 cw=1079 is-hscroll
1133×744 7 卡：A(360)@20 / R(330)@396 / Q(310)@742 / T(302)@1068  恰四张
744×1133 7 卡：A(712,716) → R(712,187) → Q(712,132) → T(712,300) 纵向堆叠
              sw=cw=712（无横滚） document 1449/1449
```

## 六、主题 token
命令：`verify_final2.py`
```
themes = light/ink/warm/night
--dash-page : #FFF8F0 / #1C2127 / #F6E6D0 / #161311
ink 实测：stage bg rgb(28,33,39) color rgb(222,215,205)
          .card-records-mini bg rgb(35,41,49) / color rgb(222,215,205)
          .mini-date color rgb(222,215,205)
（token 化前后取值逐项相同，无观感漂移）
```

## 七、默认 tab
```
/practice 无参 → activeTab = 练习助手，dshSrc = /practice-dsh?v=v3.58，dshOn = true
```

## 八、测试
```
pytest tests/test_practice_dsh.py tests/test_practice_dsh_save.py tests/test_practice_dsh_popout_data.py -q
→ 62 passed
node --check（13 段内联 JS）→ 0 fail
```

## 九、failed / skipped（分开记）
- **failed（既有，与本轮无关）**：全量 `pytest tests/` = 1232 passed / 8 skipped / 9 failed。
  9 条为 `test_achievements_card_no` ×1、`test_badge_store_p1` ×4、`test_calc_seasonal_count` ×1、
  `test_config_design` ×3。已在干净基线复现（`git archive cebb735` 解到 `/private/tmp/dizical-head`
  后同样 9 failed / 47 passed），确认非本轮引入。
- **skipped**：生产 8765 登录态实测（无 prod 凭据，且本轮不部署）；Obsidian 镜像写入
  （目标目录在沙箱可写范围外，见 handoff 记录）。
- 两处版本钉死测试随版本号同步更新：`test_asset_cache_version_follows_dsh_version`
  （21→22 处资源引用）、`test_version_is_v358`。

## 十、审计阶段发现并修掉的三处（合并后复检）
1. **计时态窄槽第二行被卡槽盖住**：1133 横屏票夹只有 260px 宽、计时态槽高 34px，
   两行 Now Playing（48px）放不下 —— 实测 `bar sh=48 / ch=34`，截图确认第二行
   （本次练习 · 八度练习）被卡槽边缘横向盖掉一半。
   修法：横屏档把两行摊平成一行（`display: contents` + `order` 排成
   状态签 / 科目 / session / BPM / 展开箭头），session `flex: 0 0 auto` 不许缩。
   修后实测 `sh=34 ch=34`，截图确认「吸气长音 八度练习 ♩60 BPM」全部完整。
2. **摊平档字号被更高特异性规则压住**：`#practiceStage.stage-running ... .pk-exposed-title`
   有两个 id，比 `#czTicketStage .pk-exposed-title` 特异性更高，光写后者不生效
   （实测科目名仍被截成「吸气...」）。补上计时态限定选择器后科目名完整。
3. **换科目会清掉用户手输的自定义 session**：原写法「content 不在新科目
   `activeSessionList()` 里就重置」，遇到没有环节表的科目会把自定义内容清空。
   改为只有新科目自己带环节表时才纠正。

## 十一、计时态复测（修完后）
```
744×1133  bar sh=77 ch=77（两行）        页面 sh=1806 ch=1806
1133×744  bar sh=34 ch=34（摊平成一行）  页面 sh=855  ch=855
```

## 十二、审计闸门现状
- **herdr 两个 pane 都没跑成**：agy（w5G:p1）返回 `There was a network issue connecting to
  the server`；grok（w5G:p2）持续 `Connection failed | Retrying`。均为上游网络故障，
  不是代码问题。
- 改用只读子 agent 复检（结论见下）。

## 十三、审计五条处置（P1×4 + P3×1）
只读子 agent 复检给出 5 条，逐条处置如下（编号沿用其 findings）：

1. **440 视口计时态被裁（P1）→ 已修，换机制**
   旧摊平只在 `@media (min-width:1024px)` 生效；但槽高是 A 卡宽度算出来的，和视口宽度无关
   （1133 槽高 34px、440 槽高 34–39px，都贴着 clamp 下限），媒体查询判不出来。
   现在把判定放进 `updateCardSlotGeometry()`：`exposedH < 52` → 给画布根加 `html.pk-run-flat`，
   样式块整体改为 `html.pk-run-flat ...` 前缀（`practice-dsh.html:3092` 起，判定在 `23397`）。
   依据：两行内容盒 ≈40px（title 15.5 / session 12.5 / label 9.5），加 padding 10px 需 ≈50px。
   744 的 exposedH 实测 68–77 → 不摊平，仍两行；1133 / 440 的 34 → 摊平。
2. **无 A 卡几何回退 46px（P1）→ 已修**
   兜底 `var(--pk-card-exposed-h-run, 46px)` → `62px`（`2861-2862`），两行仍装得下；
   并且 `updateCardSlotGeometry()` 找不到 A 卡时显式 `classList.remove('pk-run-flat')`，
   不让上一次的摊平状态残留。
3. **夜读/暖纸白块（P1）→ 已修，改成确定特异性**
   `__diziThemeCss()` 追加 `html[data-theme]{--surface-card / --pk-req-bg / --pk-tele-bg /
   --c-neutral / --text-on-cta}`（0,1,1），稳定压过画布内联
   `[data-theme="dizicute"]{--surface-card:var(--c-neutral)}`（0,1,0），不再靠注入顺序。
   `--text-on-cta` 钉白，避免 CTA 文字被 `--c-neutral` 带成深色。
   暖纸/夜读另补 `html[data-skin]{--dash-btn-face-hi/lo/glyph}` 给 A 卡微调按钮；
   **ink 不加**（A 卡自带 `[data-skin="ink"]` 值优先，保持已验收观感）。
4. **长 session 名挤出 BPM 胶囊与箭头（P1）→ 已修**
   摊平档 `.pk-np-session` 由 `flex:0 0 auto` 改成 `0 1 auto` + `min-width:0` +
   `max-width:45%`，复用基类已有的 `overflow:hidden / ellipsis`；title 同档 `max-width:60%`。
   长名字只会自己省略，BPM 与箭头是 `flex:0 0 auto` 不再被挤出。
5. **`__CZ_CSS` 的 ruler 规则空转（P3）→ 不成立，驳回**
   这两条（`practice-dsh.html:22202` / `22243`）并不在 `__CZ_CSS` 里，而在 `MODULE_SCOPE`
   （数组起于 `22022`，由 `moduleSource()` 注入每个模块 iframe 的 `cz-scope` / `cz-scope-tail`，
   见 `22332-22336`）。`.panel-main` 就在 A 卡文档（`10041`），规则命中，不是死代码。
   `__CZ_CSS` 实际从 `22584` 才开始。

## 十四、本轮可执行证据（无浏览器）
浏览器通道当时不可用（2026-12-01 已补跑，见 §十五）：沙箱禁止绑端口（`bind 127.0.0.1:8797 → [Errno 1] operation not permitted`），
提权审批通道整段时间超时（连 `echo ok` 都返回 "permission approval review did not finish before
its deadline"），沙箱内 Chrome headless 启动即 SIGABRT（exit=134）。
改用**进程内 ASGI 直调**（不监听端口）验证模板与产物：

```
/practice       → 200  (242,465 B)
/practice-dsh   → 200  (1,293,874 B；字节数随临时库内容浮动，判据是状态码 + 探针)
产物探针（/practice-dsh 响应体）：
  pk-run-flat                     → True
  html[data-theme]{--surface-card → True
  --pk-card-exposed-h-run, 62px   → True
  classList.toggle('pk-run-flat'  → True
<style> 块 10 个，花括号配平 → unbalanced 0
node --check 13 段内联 JS → 0 fail
pytest tests/test_practice_dsh.py tests/test_practice_dsh_save.py \
       tests/test_practice_dsh_popout_data.py -q → 62 passed
```

## 十五、补跑结果（2026-12-01，审批通道恢复后）
环境：预览 `8797`（PTY 常驻）+ headless Chrome `9223`。脚本
`/private/tmp/dizical-ui/verify_audit_findings.py`；三视口用 `verify_type.py`。

```
## A 440×956 计时态     flat=true  dir=row     bar 308×39  sh=39  ch=39  clipped=false
                       bpmInBar=true hintInBar=true   errs=[]
## B 1133×744 计时态    flat=true  dir=row     bar 260×34  sh=34  ch=34  clipped=false
                       bpmInBar=true hintInBar=true   errs=[]
## C 744×1133 计时态     flat=false dir=column  bar 612×77  sh=77  ch=77  clipped=false
                       （两行保留，未被顺带改坏）
## D 1133 无 A 组合      punch slot hidden（bar 0×0）→ 该组合本来就不显示露出条，
                       无裁切可能；62px 兜底仅作 JS 几何缺席时的保险
## E 440 长 session 名   flat=true  bar 308×39  sh=ch=39  bpmInBar=true hintInBar=true
                       session 127.8px 且自身省略（sesCut=true），科目名让位到 30.1px
## F 夜读                --surface-card #241E1A ; --c-neutral #241E1A ; .pk-req-card rgb(36,30,26)
                       Q 卡 .qc-shell rgb(69,60,52) / 纸面渐变 rgb(52,44,38)→rgb(36,30,26)
                       正文 rgb(243,230,212)
                        全文档亮底（面积 >6000px² 且 RGB>200）→ 0 处
## G 暖纸                --dash-page #F6E6D0 ；亮底扫描（RGB>248）→ 0 处
## light 回归            --surface-card #FFFFFF ; --text-on-cta #FFFFFF ; .pk-req-card rgb(255,255,255)
```
截图：`/private/tmp/dizical-ui/audit-A-440-run.png`、`audit-B-1133-run.png`、
`audit-C-744-run.png`、`audit-E-440-long.png`、`audit-F2-night.png`、`audit-G-warm.png`。
三视口准备态字号与露出条几何与上一轮逐项相同（744 chip 11.5 / name 19.344；1133 bar 260×106；
440 bar 308×111），本轮改动未影响准备态。

## 十六、审计第 3 条的延伸：Q 卡纸面
夜读截图里「老师要求」仍是浅色纸。定位到 Q 卡 iframe 的 `.qc-shell`（`background: var(--qc-edge-thick)`，实测 `rgb(223,218,209)`）——
`--qc-*` 纸面四件套
只写了浅色与 ink 两套，暖纸/夜读没有值。已在 `__diziThemeCss()` 里对 warm/night 追加
`html[data-skin]{--qc-paper/--qc-paper-hi/--qc-edge/--qc-edge-thick/--qc-edge-hi/--qc-frame-line}`，
ink 与 light 不动。修后 F/G 两项扫描均 0 处亮底。

## 十七、261201 追加：session 外移 + 三处「像没渲染」的修复

> 旧文档里「计时态摊平成一行（`html.pk-run-flat`）」的机制**已作废**：
> session 不再挤在卡面第二行，改为在下方计时区（A 卡读数下方 `.dash-session`）展示。
> 计时态露出条回落 46px，靠槽高驱动，不再需要 `pk-run-flat`。

### 17.1 读数（分钟 / MM:SS）不可见 —— 真 bug，非缓存
`#readoutDigits svg` 用的是 `var(--dash-panel-text)`（light 主题 = `#F7F4EF`），
而 A 卡面板已改成浅色卡面 → 米白压米白，对比度约 1.05:1。
改为 `var(--dash-text, var(--dash-panel-text))` 后实测：
```
1133×744  svg color rgb(44,62,80)  aria-label=10 / 00:02
580×956   svg color rgb(44,62,80)  aria-label=10 / 00:02
440×956   svg color rgb(44,62,80)  aria-label=10 / 00:02
```
命令：`/opt/homebrew/bin/python3 /private/tmp/dizical-ui/final_shots.py`（截图 `f-<vp>-prep.png` / `f-<vp>-run.png`）。

### 17.2 镜头里的「原生蓝滑杆 / 破图萨丽哈」= 旧构建，不是当前分支
用户截图里刻度尺退化成浏览器原生 range、封面破图显示 alt「萨丽哈」，两点在当前分支都不成立：
- 刻度尺：共享件 `ruler-production.css` 正常加载，580 宽实测 `.ruler` 203 个子元素、无 404（`probe_580.py`：`HTTP_FAILS []`）。
- 封面：`getSubjectHeroImg()` 已按科目映射，`#dashCoverImg` 实测 `tech_chang_yin_v1.png` naturalWidth=1024。
本轮另外补了两层兜底：
1. 封面 `onerror` 回落到默认票图，`alt` 改为动态科目名（不再写死「萨丽哈」）；
2. 模板内联一条 `.ruler-input{appearance:none;opacity:0}`，共享 CSS 万一没加载也不露原生滑杆。

### 17.3 `pk-exposed-tags` 离条底留白
`padding-bottom` 11→14（≥1024 档 6→10）。三视口实测 `bar.bottom - tags.bottom`：
```
440×956   28.0px   （原 26.5）
580×956   44.5px   （原 43.0）
744×1133  44.5px
1133×744  32.3px   （原 30.3）
```
命令：`probe_widths.py`。

### 17.4 计时态刻度尺「几乎空白」
计时刚开始时全部是 `.future` 刻度，共享件默认浅灰（`#C2C2CC/#DCDCE4`）在 `#FFFDFB` 上接近隐形。
A 卡内联覆盖 `--ruler-tick-major-future:#B6B1A9 / --ruler-tick-minor-future:#D5CFC7`（不动共享件，生产 practice 页不受影响）。
2x 截图实测刻度清晰（`ruler-2x.png` → `ruler-crop.png`）。

### 17.5 计时态回归（session 外移后）
命令：`verify_session_move.py`
```
440×956   bar 308×39  sh=ch=39   clipped=false   session=八度练习
1133×744  bar 360×46  sh=ch=46   clipped=false   session=八度练习
744×1133  bar 612×77  sh=ch=77   clipped=false   session=八度练习
```
`window.__errs` 均为空（上一轮 `dispContent is not defined` 已修：`syncRunMeta` / `syncRunRailCard`
各自取 `sessionRawText()` 局部值，`node --check` 13 段脚本全过）。

### 17.6 测试
```
/usr/local/bin/python3 -m pytest tests/test_practice_dsh.py tests/test_practice_dsh_save.py \
  tests/test_practice_dsh_popout_data.py -q -p no:cacheprovider
62 passed, 5 warnings in 1.25s
```
`test_asset_cache_version_follows_dsh_version` 的资源引用数 22→23（新增封面 onerror 兜底那一条，带 `?v=`）。

### 17.7 skipped / 未覆盖
- WKWebView（DizicalMac.app）未复测 —— 上述「没渲染」结论只在浏览器 8797 验证；mac app 需用户确认打开方式后再补。
- 夜读/暖纸皮肤下新读数色只在 light 回归过，未逐一截图。

## 十八、261201 第二条：缩略图 + 曲名（专辑封面式）

改动：
- `.dash-session` 从 `.title-col` 移到 `.cover-col`（封面正下方），纵向排列、居中对齐，名字最多 2 行。
- `.cover-col` 改为 `justify-content:flex-start; align-self:start`，不再垂直居中。
- 新增 `applyCoverSize()`：读 `#readoutDigits svg` 的实际高度写进 `--cover-w`；
  `.cover-frame` / `.grille-6x8` 的字面尺寸全部改为 `var(--cover-w, <原值>)`（6 处，含 cz-fill / cz-land / 容器查询档）。
- `alignReadoutWithCover()` 由「中心对齐」改为「顶边对齐」：用 `DOMMatrixReadOnly(transform).m42` 反推当前 translateY，避免累积误差。

实测（`probe_cover.py`，4 视口 × 准备/计时）：
```
1133×744   cover 76×76  svg h=76  topDiff=0  hDiff=0  coverVar=76.0px
744×1133   cover 66×66  svg h=66  topDiff=0  hDiff=0  coverVar=66.0px
580×956    cover 66×66  svg h=66  topDiff=0  hDiff=0  coverVar=66.0px
440×956    cover 66×66  svg h=66  topDiff=0  hDiff=0  coverVar=66.0px
计时态 1133 / 440 同样 topDiff=0
```
曲名块：封面底 → 曲名顶 6px（`.cover-col` gap），块高 28px，1 行（`八度练习`）。
面板无裁切：`panel.scrollHeight - clientHeight = 0`，四个视口均无元素越出 `panel` 底边（`probe_clip.py`）。

### 18.1 缩略图覆盖度（回答 dad 第 2 问）
`getSubjectHeroImg()` 不是每个 item 一张图，是「名字关键词 → 14 张 badge 图」+ 2 类兜底 + 1 张默认票图。
按预览库 53 个 item 实际落桶（键名匹配顺序即函数顺序）：
```
NAME:长音           3   长音 / 长音多练低音 / 基本功长音
NAME:单吐           4   单吐 / 单吐练习 / 单吐tuku / 单吐基本练习（四级）
NAME:颤音           3   颤音 / 颤音练习 / 双手无名指颤音
NAME:双吐           2   双吐 / 双吐tuku
NAME:茉莉花         2   唱茉莉花（二）/ 茉莉花（二）
NAME:西藏舞曲       2   唱西藏舞曲 / 西藏舞曲
NAME:吸气长音/回娘家/采茶扑蝶/萨丽哈/萨利哈/紫竹调/小看戏/春耕曲  各 1
CAT:基本功类       21   基本功、右手持笛、吹 e1、深呼吸 …（共用 tech_ji_ben_gong_v1.png）
DEFAULT:默认票图    8   歌曲-唱、歌曲-吹、歌曲-小节、曲-单音、全按作低音re、全按开、回课、考试
```
即：8 个 item 目前显示的是通用票图，21 个按大类共用一张。要「每个 item 一张专属图」需要另做生图批次，不在本轮范围。

### 18.2 测试
```
pytest tests/test_practice_dsh.py tests/test_practice_dsh_save.py tests/test_practice_dsh_popout_data.py -q
62 passed
node --check 13 段脚本 0 失败
```

## 十九、手绘皮肤（plop-ui A 方案，2026-12-01）

采用 `@plop-ui/tokens@0.7.0` 的 poster 浅色面作为第 5 套皮肤 `plop`，不动 React 组件层。

- 资产：`src/kid_app/static/practice-dsh-assets/shared/plop-tokens.css`
  （上游 `dist/tokens.css` 原样，sha256 `bd3ae2f3e0952e636fdb4e144944122eb755d9ec1494c24c35575cfd4cd4a59c`）
  + `shared/fonts/sketchpop-{regular,bold}.woff2`（32,140 / 34,148 B）。
- 注册：`window.__DIZI_THEMES.plop` / `__diziThemeIds` 第 5 项；`__diziThemeCss('plop')` 输出
  btn face、Q 卡纸面、`--cz-card-radius: 20px 14px 22px 13px / 14px 22px 13px 20px`、
  平印投影 `4px 5px 0 -1px rgba(18,36,120,.22)`、纸面颗粒 `--plop-surface-image`、Sketchpop `@font-face`。
- 切换入口：画布顶栏「主题 · X」按钮循环 5 套皮肤（`light→ink→warm→night→plop`），写 `localStorage.dizical_theme`。
  外层 practice.html 的浅/深回推在 `opt.fromParent` 且本页钉了自定义主题时直接 return，刷新后不回弹。
- 资源可达：`/static/.../plop-tokens.css?v=v3.58` 200；`.../sketchpop-regular.woff2?v=v3.58` 200（32,140 B）。

实测（`probe_plop_final.py`，DSF=2）：
```
1133×744  skins=plop/plop/plop  radius=20px 14px 22px 13px / 14px 22px 13px 20px
          bpmFont="Sketchpop, system-ui…"  bpm=60  ratio=10.9  topH=44  overflow=false  errs=0/0/0
744×1133  同上  topH=44   overflow=false  errs=0/0/0
440×956   同上  topH=111  overflow=false  errs=0/0/0
```

顶栏按钮加前/加后高度不变（隐藏按钮再量：440=111→111、744=44→44、1133=44→44），未挤压布局。

## 二十、收尾 3-1-1（2026-12-01）

### 3 条证据

1. **端测**：`/opt/homebrew/bin/python3 scripts/e2e/practice_dsh_e2e.py --base http://127.0.0.1:8797 --cdp 9223`
   → 11 项 × 3 视口 = 33/33 PASS，`ALL PASS`（报告 `/private/tmp/dizical-ui/e2e-plop.json`，含手绘皮肤态复跑）。
2. **单测**：`.venv/bin/python -m pytest tests/test_practice_dsh.py tests/test_practice_dsh_save.py tests/test_practice_dsh_popout_data.py -q`
   → `62 passed`。资源引用计数断言同步改 23 → 28（三处 `plop-tokens.css` + 两个 woff2），并确认全部带 `?v=`。
3. **语法**：模板内联 `<script>` 14 段 `node --check` → `scripts=14 fails=0`。

### 1 件没做

- iPad Safari 真机未验（本机只有 Chromium），`skipped`；plop-ui 的 B/C 方案未落地。

### 1 条 next

- 已合并。PR #414 squash → `168e2c62a70406dde7a44801000d56e203970c74`（2026-12-01 16:09 CST）。合并前 `origin/main` `0abf13d` 是祖先，`mergeable=MERGEABLE`。`git diff origin/practice-frontend origin/main` 为空。tag `sprint-26113001-dsh-ui-round2-complete` 打在 closeout 提交上。8765 未重启，未部署。

## Sprint 26113001 Closeout

**What shipped (3 bullets):**
1. 计时区改成专辑封面加曲名，封面高度等于读数、顶边对齐，BPM 胶囊常驻。
2. 侧栏「练习」默认进练习助手 NEW；5 卡左对齐、ARQT 四卡、展开卡可滚动。
3. plop-ui 只搬 token 和 Sketchpop，做成第 5 套手绘皮肤，顶栏可来回切。

**1 thing we learned:**
- 外层浅/深回推会在刷新后盖掉自定义皮肤。自定义主题要单独记住，回推进来时不要覆盖。
