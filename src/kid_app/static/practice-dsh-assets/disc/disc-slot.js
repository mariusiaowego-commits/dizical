/* A 卡光盘层。只驱动金框/光盘/槽口/龙爪/火星 + 顶部信息条（选科/选曲入口）。
   不重画 panel 内部，不替换旋钮与票卡 class。
   爪图缺失时不画 CSS 假爪，只警告一次。
   三套 slot：hall-parts（殿堂，默认）/ visor-glass（烟玻）/ blade-slot（细缝）。
   data-slot 可经 URL ?slot=xxx 或 window.__dshDisc.setSlot(name) 切换。 */
(function () {
  var dash = document.getElementById('dash');
  var panel = document.getElementById('panel');
  if (!dash || !panel) return;

  var gs = window.gsap;
  var reduced = false;
  try {
    reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  } catch (e) {}

  var DUR = {
    insertIn: 0.70,
    spinUp: 1.20,
    spinUpResume: 0.75,
    brake: 0.65,
    fastBrake: 0.50,
    ejectBrake: 0.22,
    eject: 0.72
  };
  var SPIN_PERIOD = 3.0;
  var PAW_BASE = '/static/practice-dsh-assets/paws/';
  /* 实测自 paw-dragon-master.png 1024×840（拇指对握 + 浅月牙指甲，见 review/thumb-nail-curve-verify.md）：
     root (0.100, 0.790) / discTip (0.9854, 0.4429) / thumbTip (0.7100, 0.8155)，
     图内 Δα = 19.79°、|V_thumb|/|V_disc| = 0.6562 */
  var PAW = {
    aspect: 840 / 1024,
    root: { x: 0.100, y: 0.790 },
    discTip: { x: 0.9854, y: 0.4429 },
    thumbTip: { x: 0.7100, y: 0.8155 },
    tiers: {
      sm: { maxW: 178, front: 'paw-dragon-front-sm.png', back: 'paw-dragon-back-sm.png' },
      md: { maxW: 215, front: 'paw-dragon-front-md.png', back: 'paw-dragon-back-md.png' },
      lg: { maxW: 260, front: 'paw-dragon-front-lg.png', back: 'paw-dragon-back-lg.png' },
      xl: { maxW: Infinity, front: 'paw-dragon-front-xl.png', back: 'paw-dragon-back-xl.png' }
    }
  };
  var PAW_ORDER = ['sm', 'md', 'lg', 'xl'];
  var SLOTS = ['hall-parts', 'visor-glass', 'blade-slot'];
  var PREP_EXPOSE = 0.50;
  var RUN_EXPOSE = 0.30;
  /* 火星形态/上限契约（数值集中此处，测试据此约束随机区间）：
     carrier ≈75%（粗亮主尾，可 fork），ember 细屑 ≈25%（短命+闪烁），fork 次级偏转。 */
  var SPARK_SPEC = {
    "capWide": 220, "capNarrow": 120, "narrowW": 380, "narrowRate": 0.78,
    "carrier": {"share": 0.75, "u": [0.65, 1.35], "divDeg": 11, "divMaxDeg": 26, "kn": [0.06, 0.28], "life": [0.24, 0.50], "w": [2.3, 4.2], "tail": [4, 10], "curl": [-2.8, 2.8], "forkProb": [0.28, 0.36], "forkN": [1, 3]},
    "ember": {"share": 0.25, "u": [0.35, 0.85], "angDeg": 45, "kn": [0.15, 0.45], "life": [0.12, 0.26], "w": [1.4, 2.6], "tail": [2, 4], "drag": 0.94, "flicker": [0.55, 0.95]},
    "fork": {"defDeg": [16, 46], "speed": [0.40, 0.78], "life": [0.10, 0.20], "w": [1.5, 2.7], "tail": [3, 6]}
  };
  var SPARK_BASE_DRAG = 0.975;
  var discY = 0;
  var warnedPaw = false;
  var tierCur = '';
  var mode = dash.dataset.mode || 'prep';
  var inserted = mode === 'run' || mode === 'pause';
  var insertTl = null;
  var ejectTl = null;
  var swapTl = null;
  var spinTween = null;
  var spinResetTween = null;
  var spinScale = 0;
  var sparkRAF = 0;
  var sparkLast = 0;
  var sparkParts = [];
  var sparkAcc = [0, 0];
  var clawT = { L: inserted ? 1 : 0.28, R: inserted ? 1 : 0.28 };
  var metrics = { d: 240, seam: 12, w: 420 };
  var moSkin = null;
  var moSession = null;
  var ro = null;
  var pollTimer = 0;
  var overlayCleanups = [];
  var slotHandle = null;
  var ovHandle = null;
  var zoomHandle = null;
  var hasMountedOnce = false;
  var surfaceReady = false;
  var modeChanging = false;
  var overlayWired = false;
  var swapPendingKey = '';
  var ovBtn = null;
  var ovZoom = null;
  var ovArt = null;
  var ovCaption = null;
  var ovClose = null;
  var ovHiddenImgs = [];

  function docOf(node) { return node.ownerDocument || document; }
  function el(doc, tag, cls) {
    var n = doc.createElement(tag);
    if (cls) n.className = cls;
    return n;
  }
  function parentMod() {
    try {
      var doc = window.parent && window.parent.document;
      if (!doc || doc === document) return null;
      var frames = doc.querySelectorAll('iframe');
      for (var i = 0; i < frames.length; i++) {
        if (frames[i].contentWindow === window) {
          var mod = frames[i].closest ? frames[i].closest('.cz-mod') : null;
          return mod;
        }
      }
    } catch (err) {}
    return null;
  }

  var mod = parentMod();
  var host = mod || dash;
  var doc = docOf(host);
  if (mod) mod.classList.add('has-disc-slot');

  /* ── 当前 slot（殿堂默认；可 URL ?slot= / API 切换） ── */
  function readSlotFromUrl() {
    var q = '';
    try {
      var w = window;
      for (var i = 0; i < 6 && w && w !== w.parent; i++) {
        w = w.parent;
        try {
          var s = (w.location && w.location.search) || '';
          if (/[?&]slot=/.test(s)) { q = s; break; }
          /* 外层页会把 URL 重写成 ?tab=dsh（丢额外参数）：从导航条目 / referrer 里找回原始 ?slot= */
          if (!q) {
            try {
              var nav = w.performance && w.performance.getEntriesByType ? w.performance.getEntriesByType('navigation') : null;
              var u = (nav && nav[0] && nav[0].name) || w.document.referrer || '';
              if (/[?&]slot=/.test(u)) q = u;
            } catch (e3) {}
          }
        } catch (e2) {}
      }
    } catch (e) {}
    var m = /[?&]slot=([^&#]+)/.exec(q || '');
    var v = m ? decodeURIComponent(m[1]) : '';
    return SLOTS.indexOf(v) >= 0 ? v : 'hall-parts';
  }
  var slotCur = readSlotFromUrl();

  function hideOldSlotChrome() {
    if (!mod) return;
    var pdoc = doc;
    if (pdoc.getElementById('dsh-disc-parent-css')) return;
    var ticket = pdoc.getElementById('czTicketStage');
    var slot = (ticket && ticket.parentElement) || pdoc.querySelector('.dash-integrated-slot');
    var sid = slot && slot.id ? slot.id : '';
    var style = pdoc.createElement('style');
    style.id = 'dsh-disc-parent-css';
    var idSel = sid ? ('#' + sid) : '.dash-integrated-slot';
    style.textContent =
      '.cz-mod.has-disc-slot > .cz-astack-crown{visibility:hidden!important;opacity:0!important;pointer-events:none!important;}' +
      '.cz-mod.has-disc-slot #czTicketStage,' +
      '.cz-mod.has-disc-slot #pkCardExposedBar{display:none!important;}' +
      '.cz-mod.has-disc-slot ' + idSel + '::before,' +
      '.cz-mod.has-disc-slot ' + idSel + '::after,' +
      '.cz-mod.has-disc-slot .pk-slot-cavity{opacity:0!important;}' +
      /* 生产准备态规则 #practiceStage.stage-prep:not(.cz-ticket-exit) #czTicketStage 的 !important
         特异性高于上面的样式表规则，会把旧票卡重新显示并盖住静态条（拦截点击）→ 用内联 !important 压死 */
      '#practiceStage #pkPunchSlotWrap #czTicketStage{display:none!important;}' +
      '#practiceStage #pkPunchSlotWrap #pkCardExposedBar{display:none!important;}';
    pdoc.head.appendChild(style);
    try {
      var tEl = pdoc.getElementById('czTicketStage');
      if (tEl) tEl.style.setProperty('display', 'none', 'important');
      var ebEl = pdoc.getElementById('pkCardExposedBar');
      if (ebEl) ebEl.style.setProperty('display', 'none', 'important');
    } catch (e) {}
  }

  /* 放开 A 卡 disc 模式的 .panel-foot（生产 R14 的隐藏规则只针对 A 卡，disc-slot 只在 A 卡运行）
     并收拢 .panel 顶部旧票卡空白带（--cz-panel-pt 90–130px → 12px）；放开后补一次 layoutArc 重排。 */
  function releasePanelFoot() {
    if (document.getElementById('dsh-panel-foot-css')) return;
    // A 项：底栏下移 8px + 按钮热区 ≥44px（仅 cz-land 非 feed；保留 30px foot / layoutArc / 手机 feed 原样）
    var st = document.createElement('style');
    st.id = 'dsh-panel-foot-css';
    st.textContent =
      'html.cz-fill.cz-mod-a .dash .panel-foot{display:block!important;}' +
      'html.cz-fill.cz-mod-a .dash .panel{padding-top:12px!important;}' +
      'html.cz-fill.cz-mod-a.cz-land:not(.cz-feed) .dash{--dsh-foot-drop:8px;}' +
      'html.cz-fill.cz-mod-a.cz-land:not(.cz-feed) .dash .panel-foot{top:calc(var(--cz-foot-top, auto) + var(--dsh-foot-drop, 8px))!important;}' +
      'html.cz-fill.cz-mod-a.cz-land:not(.cz-feed) .dash .panel-foot-link{min-height:22px;}' +
      'html.cz-fill.cz-mod-a.cz-land:not(.cz-feed) .dash .panel-foot-link::after{inset:-18px 0 -4px;}' +
      /* P0-2：仅方案 D 压缩后的矮卡（A 高 486 < 520）收紧读数/胶囊，腾出垂直净空避免压住「昨天练了」；
         @container dash (max-height:520px) 不命中 ≥540px 正常卡（744/768 等）。 */
      '@container dash (max-height: 500px) {' +
        'html.cz-fill.cz-mod-a.cz-land:not(.cz-feed) .dash .readout-line{--readout-digits-h:56px!important;}' +
        'html.cz-fill.cz-mod-a.cz-land:not(.cz-feed) .dash .hollow-digits-svg,' +
        'html.cz-fill.cz-mod-a.cz-land:not(.cz-feed) .dash .readout-digits .hollow-digits-svg,' +
        'html.cz-fill.cz-mod-a.cz-land:not(.cz-feed) .dash .ac-root#metaDigits .hollow-digits-svg{height:56px!important;}' +
        'html.cz-fill.cz-mod-a.cz-land:not(.cz-feed) .dash .ac-root#metaDigits{min-height:56px!important;font-size:28px!important;}' +
        'html.cz-fill.cz-mod-a.cz-land:not(.cz-feed) .dash .readout-unit{font-size:28px!important;}' +
        'html.cz-fill.cz-mod-a.cz-land:not(.cz-feed) .dash .panel-main{row-gap:4px!important;gap:4px!important;}' +
        'html.cz-fill.cz-mod-a.cz-land:not(.cz-feed) .dash .dash-session-chips{height:32px!important;padding-top:6px!important;box-sizing:border-box!important;}' +
      '}' +
      /* D-All：A_h=460（1133x650 combo 3–7）时再收一档，确保 chipsOverlapFoot ≤ -4（不碰 486 及以上卡） */
      '@container dash (max-height: 450px) {' +
        'html.cz-fill.cz-mod-a.cz-land:not(.cz-feed) .dash .readout-line{--readout-digits-h:48px!important;}' +
        'html.cz-fill.cz-mod-a.cz-land:not(.cz-feed) .dash .hollow-digits-svg,' +
        'html.cz-fill.cz-mod-a.cz-land:not(.cz-feed) .dash .readout-digits .hollow-digits-svg,' +
        'html.cz-fill.cz-mod-a.cz-land:not(.cz-feed) .dash .ac-root#metaDigits .hollow-digits-svg{height:48px!important;}' +
        'html.cz-fill.cz-mod-a.cz-land:not(.cz-feed) .dash .ac-root#metaDigits{min-height:48px!important;font-size:24px!important;}' +
        'html.cz-fill.cz-mod-a.cz-land:not(.cz-feed) .dash .readout-unit{font-size:24px!important;}' +
        'html.cz-fill.cz-mod-a.cz-land:not(.cz-feed) .dash .panel-main{row-gap:2px!important;gap:2px!important;}' +
        'html.cz-fill.cz-mod-a.cz-land:not(.cz-feed) .dash .dash-session-chips{height:28px!important;padding-top:4px!important;}' +
        'html.cz-fill.cz-mod-a.cz-land:not(.cz-feed) .dash .dsh-static-bar{min-height:28px!important;padding-top:0!important;padding-bottom:2px!important;}' +
      '}' +
      /* B 项：面板垂直居中补偿 —— prep/run/pause 全态统一，按卡高分两档（仅中高卡；cz-feed/手机/矮卡不生效） */
      '@container dash (min-height: 501px) and (max-height: 509px) {' +
        'html.cz-fill.cz-mod-a.cz-land:not(.cz-feed) .dash .panel-main{--dsh-main-pt:8px;padding-top:var(--dsh-main-pt, 8px)!important;}' +
      '}' +
      '@container dash (min-height: 510px) and (max-height: 680px) {' +
        'html.cz-fill.cz-mod-a.cz-land:not(.cz-feed) .dash .panel-main{--dsh-main-pt:16px;padding-top:var(--dsh-main-pt, 16px)!important;}' +
      '}';
    (document.head || document.documentElement).appendChild(st);
    if (window.requestAnimationFrame) {
      window.requestAnimationFrame(function () {
        try {
          if (typeof window.layoutArc === 'function') window.layoutArc();
          window.dispatchEvent(new Event('resize'));
        } catch (e) {}
      });
    }
  }
  releasePanelFoot();

  var root = el(doc, 'div', 'dsh-disc-root');
  root.setAttribute('data-paw-kind', 'dragon');
  root.setAttribute('data-slot', slotCur);
  root.setAttribute('data-mode', mode === 'run' ? 'run' : (mode === 'pause' ? 'pause' : 'prep'));
  root.appendChild(el(doc, 'div', 'dsh-gold-rim'));

  /* ── slot 结构（烟玻 / 细缝，移植自已确认 demo 的 SVG+CSS） ── */
  function buildSlotSkin(doc) {
    var back = el(doc, 'div', 'dsh-slot-back');
    back.setAttribute('aria-hidden', 'true');
    var visorBack = el(doc, 'div', 'dsh-slot-back--visor');
    visorBack.appendChild(el(doc, 'span', 'dsh-vb-cavity'));
    back.appendChild(visorBack);
    var bladeBack = el(doc, 'div', 'dsh-slot-back--blade');
    bladeBack.appendChild(el(doc, 'span', 'dsh-bb-edge'));
    bladeBack.appendChild(el(doc, 'span', 'dsh-bb-slit'));
    back.appendChild(bladeBack);
    root.appendChild(back);

    var front = el(doc, 'div', 'dsh-slot-front');
    front.setAttribute('aria-hidden', 'true');
    front.innerHTML =
      '<div class="dsh-sf dsh-sf--visor">' +
      '<svg class="dsh-vf-hood" viewBox="0 0 400 160" preserveAspectRatio="none" focusable="false">' +
      '<defs>' +
      '<path id="dshVisorArc" d="M 24 160 Q 200 -160 376 160"/>' +
      '<linearGradient id="dshVisorGlassGrad" x1="0" y1="0" x2="0.85" y2="1">' +
      '<stop class="dsh-visor-glass-a" offset="0"/><stop class="dsh-visor-glass-b" offset="0.55"/><stop class="dsh-visor-glass-c" offset="1"/>' +
      '</linearGradient>' +
      '<linearGradient id="dshVisorFrameGrad" x1="0" y1="0" x2="1" y2="0">' +
      '<stop class="dsh-deck-stop-c" offset="0"/><stop class="dsh-deck-stop-a" offset="0.22"/><stop class="dsh-deck-stop-b" offset="0.58"/><stop class="dsh-deck-stop-c" offset="1"/>' +
      '</linearGradient>' +
      '</defs>' +
      '<use class="dsh-visor-glass-fill" href="#dshVisorArc" fill="url(#dshVisorGlassGrad)"/>' +
      '<path class="dsh-visor-glass-sheen" d="M 54 160 Q 128 -68 188 -116 Q 152 -18 134 160 Z"/>' +
      '<use class="dsh-visor-frame-shadow" href="#dshVisorArc"/>' +
      '<use class="dsh-visor-frame" href="#dshVisorArc" stroke="url(#dshVisorFrameGrad)"/>' +
      '<path class="dsh-visor-frame-hi" d="M 30 158 Q 200 -148 370 158"/>' +
      '</svg>' +
      '<span class="dsh-vf-lip"></span>' +
      '<span class="dsh-vf-hinge dsh-vf-hinge--l"></span>' +
      '<span class="dsh-vf-hinge dsh-vf-hinge--r"></span>' +
      '<span class="dsh-vf-grip"></span>' +
      '</div>' +
      '<div class="dsh-sf dsh-sf--blade"><span class="dsh-bf-lip"></span></div>';
    root.appendChild(front);
  }
  buildSlotSkin(doc);

  var pawBack = el(doc, 'div', 'dsh-paw-clip dsh-paw-back');
  var pawFront = el(doc, 'div', 'dsh-paw-clip dsh-paw-front');
  function pawNode(id) {
    var n = el(doc, 'div', 'dsh-paw');
    n.id = id;
    var img = el(doc, 'img', '');
    img.alt = '';
    img.draggable = false;
    img.addEventListener('error', function () {
      if (!warnedPaw) {
        warnedPaw = true;
        console.warn('dsh disc: paw image missing, skip css claw');
      }
      if (img.parentNode) img.parentNode.removeChild(img);
    });
    n.appendChild(img);
    return n;
  }
  var clawLBack = pawNode('dshClawLBack');
  var clawRBack = pawNode('dshClawRBack');
  var clawL = pawNode('dshClawL');
  var clawR = pawNode('dshClawR');
  pawBack.appendChild(clawLBack);
  pawBack.appendChild(clawRBack);
  pawFront.appendChild(clawL);
  pawFront.appendChild(clawR);
  root.appendChild(pawBack);

  var bay = el(doc, 'div', 'dsh-disc-bay');
  var move = el(doc, 'div', 'dsh-disc-move');
  var spin;
  var spec;
  if (window.__dshDiscSurface && typeof window.__dshDiscSurface.create === 'function') {
    slotHandle = window.__dshDiscSurface.create(doc, { uid: 'slot', variant: 'slot' });
    slotHandle.mount = root;
    move.appendChild(slotHandle.edge);
    spin = slotHandle.spin;
    spec = slotHandle.spec;
  } else {
    move.appendChild(el(doc, 'div', 'dsh-disc-edge'));
    spin = el(doc, 'div', 'dsh-disc-spin');
    spec = el(doc, 'div', 'dsh-disc-spec');
  }
  var hit = el(doc, 'button', 'dsh-disc-hit');
  hit.type = 'button';
  hit.setAttribute('aria-label', '查看曲目完整信息');
  hit.addEventListener('click', function () { openSubjectEntry(); });
  move.appendChild(spin);
  move.appendChild(spec);
  bay.appendChild(move);
  /* 命中区挂 .dsh-disc-bay 直接子级（盒模型 = 露出弧；.dsh-disc-bay overflow:hidden 自然裁切） */
  bay.appendChild(hit);
  root.appendChild(bay);
  root.appendChild(el(doc, 'div', 'dsh-slot-seam'));
  root.appendChild(pawFront);
  var sparkCv = el(doc, 'canvas', 'dsh-spark');
  sparkCv.setAttribute('aria-hidden', 'true');
  root.appendChild(sparkCv);
  root.appendChild(el(doc, 'div', 'dsh-stop-rim'));
  host.appendChild(root);
  if (mod) hideOldSlotChrome();
  ensureCss(doc);

  var sparkCtx = sparkCv.getContext ? sparkCv.getContext('2d', { alpha: true }) : null;

  /* ── 顶部信息条（#panel 第一个子元素）：状态胶囊 + 当前科目 + 选一首/换一首 ── */
  function parentWin() { try { return window.parent && window.parent !== window ? window.parent : null; } catch (e) { return null; } }
  function getCur() {
    try {
      var p = parentWin();
      if (!p) return null;
      return p.cur || (p.__czCur || null);
    } catch (e) { return null; }
  }
  function openSubjectEntry() {
    var cur = getCur();
    try {
      var p = parentWin();
      if (!p) return;
      if (cur) {
        if (typeof p.openCardOverlay === 'function') { p.openCardOverlay(); return; }
      }
      if (typeof p.openFolio === 'function') p.openFolio();
    } catch (e) {}
  }
  function openFolioEntry() {
    try {
      var p = parentWin();
      if (p && typeof p.openFolio === 'function') p.openFolio();
    } catch (e) {}
  }
  function buildStaticBar() {
    var bar = el(document, 'div', 'dsh-static-bar');
    bar.id = 'dshStaticBar';
    bar.innerHTML =
      '<span class="dsh-status-pill"><span class="dsh-status-dot" aria-hidden="true"></span>' +
      '<span class="dsh-status-text" id="dshStatusText">待命</span></span>' +
      '<button type="button" class="dsh-subject-btn" id="dshSubjectBtn" title="查看曲目完整信息">' +
      '<span class="dsh-subject-name" id="dshSubjectName">未选择科目</span>' +
      '<span class="dsh-subject-chev" aria-hidden="true"></span></button>' +
      '<button type="button" class="dsh-swap-btn" id="dshSwapBtn">选一首</button>';
    panel.insertBefore(bar, panel.firstChild);
    var btn = bar.querySelector('#dshSubjectBtn');
    if (btn) btn.addEventListener('click', function () { openSubjectEntry(); });
    var swap = bar.querySelector('#dshSwapBtn');
    if (swap) swap.addEventListener('click', function () {
      if (mode === 'run' || mode === 'pause') return;
      openFolioEntry();
    });
    /* BPM 从 .panel-foot .c-right 搬入静态条：#dshSubjectBtn 与 #dshSwapBtn 之间（原节点直接搬，不克隆） */
    var bpmBtn = document.getElementById('bpmToggleBtn');
    if (bpmBtn && !bar.contains(bpmBtn)) {
      if (swap) bar.insertBefore(bpmBtn, swap); else bar.appendChild(bpmBtn);
    }
    return bar;
  }
  var staticBar = buildStaticBar();
  function updateStaticBar() {
    var cur = getCur();
    var pillTx = staticBar.querySelector('#dshStatusText');
    var nameEl = staticBar.querySelector('#dshSubjectName');
    var swap = staticBar.querySelector('#dshSwapBtn');
    if (pillTx) pillTx.textContent = mode === 'run' ? '计时中' : (mode === 'pause' ? '已暂停' : '待命');
    if (nameEl) {
      var nm = cur && cur.name ? String(cur.name) : '未选择科目';
      if (nameEl.textContent !== nm) nameEl.textContent = nm;
      nameEl.classList.toggle('is-empty', !cur);
    }
    if (swap) {
      var hidden = (mode === 'run' || mode === 'pause');
      swap.textContent = cur ? '换一首' : '选一首';
      swap.classList.toggle('is-hidden', hidden);
      swap.classList.toggle('is-empty', !cur);
      swap.disabled = hidden;
      swap.setAttribute('aria-hidden', hidden ? 'true' : 'false');
    }
    staticBar.setAttribute('data-state', cur ? 'has-cur' : 'no-cur');
    staticBar.setAttribute('data-mode', mode === 'run' ? 'run' : (mode === 'pause' ? 'pause' : 'prep'));
    if (surfaceReady) syncDiscSurface({ animate: true });
  }
  updateStaticBar();
  pollTimer = window.setInterval(function () { try { updateStaticBar(); } catch (e) {} }, 400);


  function ensureCss(doc) {
    if (doc.getElementById('dsh-disc-css')) return;
    var link = doc.createElement('link');
    link.id = 'dsh-disc-css';
    link.rel = 'stylesheet';
    var v = '';
    try { v = window.__DSH_ASSET_V ? ('?v=' + window.__DSH_ASSET_V) : ''; } catch (e) {}
    link.href = '/static/practice-dsh-assets/disc/disc-slot.css' + v;
    link.onload = function () { measure(); };
    doc.head.appendChild(link);
  }

  function localY(viewportY, hostTop, scale) {
    return (viewportY - hostTop) / scale;
  }
  /* 咬合线 = .panel 顶缘（相对 host 左上角，host 局部坐标） */
  function panelTopLine(hr, scale) {
    var pr = panel.getBoundingClientRect();
    var offset = -hr.top;
    try {
      if (window.frameElement) offset = window.frameElement.getBoundingClientRect().top - hr.top;
    } catch (e) {}
    var y = (pr.top + offset) / scale;
    if (!isFinite(y) || y < 0) y = 12;
    return y;
  }
  /* EGM 方案 B：龙爪裁切跟随金框圆角内弧。
     从宿主实测四角 border-radius（水平/垂直成对；plop 是非对称椭圆圆角），按金框厚度 --hall-stroke
     取内弧 (rx-s, ry-s)，竖边在 y=ry 处接回，沿内弧向上到顶边内侧 y=s，再用 --paw-clip-x 的短斜 45° 收口
     到 y=-6 去掉外角悬空残片。front 底到 H、back 底到咬合线 seam；左右镜像。
     CSS 的 inset 规则保留作 fallback（inline clip-path 拿不到圆角 token 时移除，回落 CSS）。 */
  function parseRadiusPair(str) {
    var parts = String(str || '').trim().split(/\s+/);
    var rx = parseFloat(parts[0]);
    var ry = parts.length > 1 ? parseFloat(parts[1]) : rx;
    if (!isFinite(rx) || rx < 0) rx = 0;
    if (!isFinite(ry) || ry < 0) ry = rx;
    return { x: rx, y: ry };
  }
  function pawRadii() {
    var cs = null;
    try { cs = getComputedStyle(host); } catch (e) { return null; }
    if (!cs) return null;
    var tl = parseRadiusPair(cs.borderTopLeftRadius);
    var tr = parseRadiusPair(cs.borderTopRightRadius);
    if (!(tl.x > 0 || tl.y > 0 || tr.x > 0 || tr.y > 0)) return null;
    var rootCs = null;
    try { rootCs = getComputedStyle(root); } catch (e2) {}
    var sRaw = rootCs ? parseFloat(rootCs.getPropertyValue('--hall-stroke')) : NaN;
    var s = isFinite(sRaw) && sRaw > 0 ? sRaw : 2;
    var qRaw = rootCs ? parseFloat(rootCs.getPropertyValue('--paw-clip-x')) : NaN;
    var qx = isFinite(qRaw) && qRaw > 0 ? qRaw : 8;
    return { tl: tl, tr: tr, s: s, qx: qx };
  }
  function buildPawClipPath(r, bottomY, W, H) {
    if (!r || !(W > 20) || !(H > 20)) return '';
    var s = r.s, qx = r.qx;
    var Y_CUT = -6;
    if (!(bottomY > s + 1)) return '';
    var rxL = Math.min(r.tl.x, W / 2), ryL = Math.min(r.tl.y, H / 2);
    var rxR = Math.min(r.tr.x, W / 2), ryR = Math.min(r.tr.y, H / 2);
    var M = 520;
    /* 45° 收口：从内弧起点 (rx, s) 斜到 (rx - seal, -6)，seal = max(--paw-clip-x, s+6)（标准 r=24,s=2 → 8px） */
    var seal = Math.max(qx, s + 6);
    var pts = [];
    function push(x, y) { pts.push([x, y]); }
    /* 右顶角：竖直边 x=W-s，在 y=ryR 处接入内弧 */
    var cxR = W - rxR;
    var riRx = Math.max(0, rxR - s), riRy = Math.max(0, ryR - s);
    var dxR = Math.min(seal, Math.max(0, rxR - s));
    var tEndR = Math.PI / 2;
    if (bottomY < ryR && riRy > 0) {
      var cR = (ryR - bottomY) / riRy;
      if (cR < -1) cR = -1; if (cR > 1) cR = 1;
      tEndR = Math.acos(cR);
    }
    push(s, -M);
    push(W - s, -M);
    push(W - s, Y_CUT);
    push(cxR + dxR, Y_CUT);
    var N = 12;
    for (var i = 0; i <= N; i++) {
      var t = tEndR * i / N;
      push(cxR + riRx * Math.sin(t), ryR - riRy * Math.cos(t));
    }
    var endYR = bottomY < ryR ? Math.max(bottomY, ryR - riRy * Math.cos(tEndR)) : ryR;
    if (endYR < bottomY) push(W - s, bottomY);
    /* 底边（back=seam，front=H） */
    /* 左顶角（反向：从底边向上沿内弧到 y=s，再斜向收口到 y=-6） */
    var cxL = rxL;
    var riLx = Math.max(0, rxL - s), riLy = Math.max(0, ryL - s);
    var dxL = Math.min(seal, Math.max(0, rxL - s));
    var tStartL = Math.PI / 2;
    if (bottomY < ryL && riLy > 0) {
      var cL = (ryL - bottomY) / riLy;
      if (cL < -1) cL = -1; if (cL > 1) cL = 1;
      tStartL = Math.acos(cL);
    }
    var startYL = bottomY < ryL ? Math.max(bottomY, ryL - riLy * Math.cos(tStartL)) : ryL;
    /* 仅当左竖边存在（bottomY > ryL）时才补左底角 (s, bottomY)；
       back 的 seam < ry 时底边直接水平连到左弧交点，不折返 x=s；左弧 j=0 自然落位，不额外 push 避免重复顶点。 */
    if (startYL < bottomY) push(s, bottomY);
    for (var j = 0; j <= N; j++) {
      var tL = tStartL * (1 - j / N);
      push(cxL - riLx * Math.sin(tL), ryL - riLy * Math.cos(tL));
    }
    push(cxL - dxL, Y_CUT);
    push(s, Y_CUT);
    var out = [];
    for (var k = 0; k < pts.length; k++) {
      out.push(pts[k][0].toFixed(2) + 'px ' + pts[k][1].toFixed(2) + 'px');
    }
    return 'polygon(' + out.join(',') + ')';
  }
  var pawClipKey = '';
  function applyPawClip(force) {
    if (!pawBack || !pawFront) return;
    var W = 0, H = 0;
    try { W = host.clientWidth || 0; H = host.clientHeight || 0; } catch (e) {}
    if (!(W > 20)) W = metrics.w || 0;
    if (!(H > 20)) { try { H = Math.round(host.getBoundingClientRect().height) || 0; } catch (e2) {} }
    var r = pawRadii();
    var key = r ? [W, H, r.s, r.qx, r.tl.x, r.tl.y, r.tr.x, r.tr.y, metrics.seam.toFixed(2)].join(',') : 'fallback';
    if (!force && key === pawClipKey) return;
    pawClipKey = key;
    if (!r) {
      pawBack.style.removeProperty('clip-path');
      pawFront.style.removeProperty('clip-path');
      return;
    }
    var pFront = buildPawClipPath(r, H, W, H);
    var pBack = buildPawClipPath(r, metrics.seam, W, H);
    if (pFront) pawFront.style.setProperty('clip-path', pFront);
    else pawFront.style.removeProperty('clip-path');
    if (pBack) pawBack.style.setProperty('clip-path', pBack);
    else pawBack.style.removeProperty('clip-path');
  }
  /* 皮肤/圆角切换（data-skin / --cz-card-radius 变更）时重算爪裁切，不残留旧路径 */
  function watchPawSkin() {
    if (!window.MutationObserver) return;
    try {
      moSkin = new MutationObserver(function () {
        applyPawClip();
        if (surfaceReady) syncDiscSurface({ animate: false });
      });
      if (doc.documentElement) moSkin.observe(doc.documentElement, { attributes: true, attributeFilter: ['data-skin', 'class', 'style'] });
      if (host && host !== doc.documentElement) moSkin.observe(host, { attributes: true, attributeFilter: ['style', 'class', 'data-skin'] });
    } catch (e) {}
  }
  function setVars() {
    root.style.setProperty('--d', metrics.d.toFixed(2) + 'px');
    root.style.setProperty('--hall-seam', metrics.seam.toFixed(2) + 'px');
    if (host && host.style) host.style.setProperty('--dsh-disc-d', metrics.d.toFixed(2) + 'px');
  }
  function prepY() { return (0.5 - PREP_EXPOSE) * metrics.d; }
  function runY() { return (0.5 - RUN_EXPOSE) * metrics.d; }
  /* 单页态 ownership 守卫：canvas 侧的首轮 updateCardSlotGeometry 可能在 .has-disc-slot 挂上之前
     写过 margin-top:-36/padding-top:36；这里盯住 #stageWrap 的 style/class，单页态一律拉回 0/0。 */
  var stageMO = null;
  function watchStage(stage) {
    if (stageMO || !window.MutationObserver || !stage) return;
    try {
      stageMO = new MutationObserver(function () {
        var parentDoc = host.ownerDocument;
        if (!parentDoc || parentDoc === document) return;
        var st = parentDoc.getElementById('stageWrap');
        if (!st || !st.classList) return;
        if (st.classList.contains('is-hscroll')) {
          /* 切回多页横滑必须清掉单页写上的 inline overflow:visible!important，
             否则会压住生产 .pk-stage-wrap{overflow-x:auto!important;overflow-y:visible!important}，翻页被锁死 */
          if (st.style.getPropertyValue('overflow')) st.style.removeProperty('overflow');
          return;
        }
        if (st.style.getPropertyValue('overflow') !== 'visible') st.style.setProperty('overflow', 'visible', 'important');
        if (st.style.getPropertyValue('margin-top') !== '0px') st.style.setProperty('margin-top', '0px', 'important');
        if (st.style.getPropertyValue('padding-top') !== '0px') st.style.setProperty('padding-top', '0px', 'important');
      });
      stageMO.observe(stage, { attributes: true, attributeFilter: ['style', 'class'] });
    } catch (e) { stageMO = null; }
  }
  /* 舞台：单页态放开 #stageWrap 裁切（overflow:visible）且 margin/padding 归 0（单点所有）；
     多页横滑态只把舞台按需上抬，且 G 夹在 A 卡到画布视口顶的真实余量内，绝不把内容顶出视口顶。 */
  function liftStage() {
    var parentDoc = host.ownerDocument;
    if (!parentDoc || parentDoc === document) return;
    var stage = parentDoc.getElementById('stageWrap');
    if (!stage) return;
    watchStage(stage);
    var pr = panel.getBoundingClientRect();
    var hr = host.getBoundingClientRect();
    var localW = host.clientWidth || hr.width || 420;
    var scale = (localW && hr.width) ? (hr.width / localW) : 1;
    if (!isFinite(scale) || scale <= 0.01) scale = 1;
    if (stage.classList && !stage.classList.contains('is-hscroll')) {
      stage.style.setProperty('overflow', 'visible', 'important');
      stage.style.setProperty('margin-top', '0px', 'important');
      stage.style.setProperty('padding-top', '0px', 'important');
      parentDoc.documentElement.style.setProperty('--dsh-over-top', '0px');
      return;
    }
    /* 多页横滑：让生产 overflow-x:auto / overflow-y:visible 生效（清掉单页遗留的 inline overflow） */
    if (stage.style.getPropertyValue('overflow')) stage.style.removeProperty('overflow');
    var discTop = metrics.seam + prepY() - metrics.d / 2;
    var left = clawFrame('L', 0.28);
    var right = clawFrame('R', 0.28);
    var top = Math.min(discTop, left.y, right.y);
    var need = Math.max(0, Math.ceil(-top + 12));
    /* 多页横滑态 .is-hscroll 的合法上抬上限 = 画布 body 顶内边距（cz-top-docked 实测 36px），
       不能拿 A 卡顶距（沉顶后 162px）当余量，否则会被拉成 -157px 顶出视口。 */
    var stageRoom = 36;
    try {
      var pwin = parentDoc.defaultView || window;
      var bodyPadTop = parseFloat(pwin.getComputedStyle(parentDoc.body).paddingTop);
      if (isFinite(bodyPadTop)) stageRoom = Math.max(0, Math.floor(bodyPadTop));
    } catch (eRoom) {}
    if (!(stageRoom > 0)) stageRoom = 36;
    var G = Math.min(need, stageRoom);
    parentDoc.documentElement.style.setProperty('--dsh-over-top', G + 'px');
    if (G > 0) {
      stage.style.setProperty('margin-top', (-G) + 'px', 'important');
      stage.style.setProperty('padding-top', G + 'px', 'important');
    }
  }
  function measure() {
    var pr = panel.getBoundingClientRect();
    var hr = host.getBoundingClientRect();
    var localW = host.clientWidth || hr.width || 420;
    if (!localW || localW < 10) localW = 420;
    var scale = (localW && hr.width) ? (hr.width / localW) : 1;
    if (!isFinite(scale) || scale <= 0.01) scale = 1;
    var panelW = pr.width / scale;
    if (!isFinite(panelW) || panelW < 40) panelW = localW;
    metrics.d = Math.max(120, panelW * 0.8);
    metrics.seam = panelTopLine(hr, scale);
    metrics.w = localW;
    setVars();
    var tierChanged = applyDiscSize();
    applyPawClip();
    if (insertTl || ejectTl || swapTl) applyClaws();
    else if (mode === 'run' || mode === 'pause') lockY(runY());
    else lockY(prepY());
    liftStage();
    if (tierChanged && surfaceReady) syncDiscSurface({ animate: false });
  }
  function applyDiscSize() {
    var tier = metrics.d >= 260 ? 'lg' : (metrics.d >= 180 ? 'md' : 'sm');
    var prev = root.getAttribute('data-disc-size');
    if (prev !== tier) root.setAttribute('data-disc-size', tier);
    return prev !== tier;
  }
  function tierFor(w) {
    for (var i = 0; i < PAW_ORDER.length; i++) {
      if (w <= PAW.tiers[PAW_ORDER[i]].maxW) return PAW_ORDER[i];
    }
    return 'xl';
  }
  function mirroredDeg(deg) {
    var r = deg * Math.PI / 180;
    return Math.atan2(Math.sin(r), -Math.cos(r)) * 180 / Math.PI;
  }
  function discModel(ty) {
    var d = metrics.d;
    var seam = metrics.seam;
    var w = metrics.w || 0;
    var y = (typeof ty === 'number') ? ty : discY;
    return { d: d, r: d / 2, cx: w / 2, cy: seam + y, w: w, seam: seam };
  }
  /* 刚体解算：pivot = 卡片外缘 (0 | modW)，y = seam + round(0.12·D)；
     第二根指甲尖（discTip）锁 11 点 -120° / 1 点 -60° 盘缘 r-3；wGrip 由该距离一次定死。 */
  function clawFrame(side, t) {
    var d = metrics.d;
    var seam = metrics.seam;
    var modW = metrics.w || 0;
    var flip = side === 'R';
    var pivot = { x: flip ? modW : 0, y: seam + Math.round(d * 0.12) };
    var rc = d / 2 - 3;
    var cy = seam + runY();
    var cx = modW / 2;
    var th = (flip ? -60 : -120) * Math.PI / 180;
    var tg = { x: cx + Math.cos(th) * rc, y: cy + Math.sin(th) * rc };
    var lx = PAW.discTip.x - PAW.root.x;
    var ly = (PAW.discTip.y - PAW.root.y) * PAW.aspect;
    var width = Math.hypot(tg.x - pivot.x, tg.y - pivot.y) / Math.hypot(lx, ly);
    if (!isFinite(width) || width < 48) width = 48;
    var height = width * PAW.aspect;
    var localAng = Math.atan2(ly, lx) * 180 / Math.PI;
    if (flip) localAng = mirroredDeg(localAng);
    var rotGrip = Math.atan2(tg.y - pivot.y, tg.x - pivot.x) * 180 / Math.PI - localAng;
    while (rotGrip > 180) rotGrip -= 360;
    while (rotGrip < -180) rotGrip += 360;
    var rot = rotGrip + (flip ? 10 : -10) * (1 - t);
    var ax = PAW.root.x * width;
    var ay = PAW.root.y * height;
    return {
      x: pivot.x - ax,
      y: pivot.y - ay,
      width: width,
      height: height,
      rotation: rot,
      scaleX: flip ? -1 : 1,
      transformOrigin: ax.toFixed(1) + 'px ' + ay.toFixed(1) + 'px'
    };
  }
  function applyTier(width) {
    var tier = tierFor(width);
    if (tier === tierCur) return;
    tierCur = tier;
    var spec = PAW.tiers[tier];
    var v = '';
    try { v = window.__DSH_ASSET_V ? ('?v=' + window.__DSH_ASSET_V) : ''; } catch (e) {}
    var map = [[clawL, spec.front], [clawR, spec.front], [clawLBack, spec.back], [clawRBack, spec.back]];
    for (var i = 0; i < map.length; i++) {
      var img = map[i][0].querySelector('img');
      if (img) img.src = PAW_BASE + map[i][1] + v;
    }
  }
  function paintPaw(node, vars) {
    if (!isFinite(vars.width) || !isFinite(vars.x) || vars.width < 1) return;
    node.style.width = vars.width + 'px';
    node.style.height = vars.height + 'px';
    node.style.transformOrigin = vars.transformOrigin;
    var sx = vars.scaleX || 1;
    node.style.transform = 'translate3d(' + vars.x + 'px,' + vars.y + 'px,0) rotate(' + vars.rotation + 'deg) scale(' + sx + ', 1)';
    node.style.display = 'block';
    node.style.visibility = 'visible';
  }
  function applyClaws() {
    var vL = clawFrame('L', clawT.L);
    var vR = clawFrame('R', clawT.R);
    applyTier(vL.width);
    paintPaw(clawL, vL);
    paintPaw(clawR, vR);
    paintPaw(clawLBack, vL);
    paintPaw(clawRBack, vR);
  }
  function lockY(y) {
    discY = y;
    if (gs) gs.set(move, { x: 0, y: y, scale: 1, force3D: true });
    else move.style.transform = 'translate3d(0,' + y + 'px,0)';
    applyClaws();
  }

  function killTl() {
    if (insertTl) { insertTl.kill(); insertTl = null; }
    if (ejectTl) { ejectTl.kill(); ejectTl = null; }
    if (swapTl) { swapTl.kill(); swapTl = null; }
  }
  function killSpinReset() {
    if (!spinResetTween) return;
    var tween = spinResetTween;
    spinResetTween = null;
    try { tween.kill(); } catch (e) {}
  }
  function spinResetToZero(dur) {
    killSpinReset();
    if (gs && spinTween) {
      try { gs.killTweensOf(spinTween); } catch (e) {}
      try { spinTween.kill(); } catch (e2) {}
    }
    spinTween = null;
    spinScale = 0;
    if (!gs) {
      spin.style.transform = 'rotate(0deg)';
      return;
    }
    var curRot = Number(gs.getProperty(spin, 'rotation'));
    if (!isFinite(curRot)) curRot = 0;
    var norm = ((curRot % 360) + 360) % 360;
    var delta = norm > 180 ? norm - 360 : norm;
    if (reduced || Math.abs(delta) < 0.5 || !(dur > 0)) {
      gs.set(spin, { rotation: 0 });
      return;
    }
    var tween = gs.to(spin, {
      rotation: curRot - delta,
      duration: dur,
      ease: 'power2.out',
      overwrite: true,
      onComplete: function () {
        if (spinResetTween === tween) spinResetTween = null;
        gs.set(spin, { rotation: 0 });
      }
    });
    spinResetTween = tween;
  }
  function spinStart(dur) {
    if (!gs) return;
    killSpinReset();
    if (!spinTween) {
      spinTween = gs.to(spin, {
        rotation: '+=360',
        duration: SPIN_PERIOD,
        ease: 'none',
        repeat: -1,
        paused: true
      });
    }
    spinTween.play();
    gs.to(spinTween, { timeScale: 1, duration: reduced ? 0.01 : dur, ease: 'power2.inOut', overwrite: true });
    spinScale = 1;
  }
  function spinBrake(dur, done) {
    if (!gs || !spinTween) { if (done) done(); return; }
    gs.to(spinTween, {
      timeScale: 0,
      duration: reduced ? 0.01 : dur,
      ease: 'power2.out',
      overwrite: true,
      onComplete: function () {
        spinTween.pause();
        spinScale = 0;
        if (done) done();
      }
    });
  }
  function tweenClaw(side, to, dur, ease, tl, pos) {
    var st = { t: clawT[side] };
    var vars = {
      t: to,
      duration: reduced ? 0.01 : dur,
      ease: ease,
      onUpdate: function () {
        clawT[side] = st.t;
        applyClaws();
      }
    };
    if (tl) tl.to(st, vars, pos);
    else if (gs) gs.to(st, vars);
    else { clawT[side] = to; applyClaws(); }
  }
  function playInsert() {
    killTl();
    stopSparks();
    var y = runY();
    if (!gs || reduced) {
      lockY(y);
      clawT.L = 1; clawT.R = 1;
      applyClaws();
      spinStart(0.01);
      startSparks();
      return;
    }
    var tl = gs.timeline({
      defaults: { overwrite: 'auto' },
      onComplete: function () { insertTl = null; }
    });
    insertTl = tl;
    tl.to(move, {
      x: 0, y: y, scale: 1, duration: DUR.insertIn, ease: 'power2.out',
      onUpdate: function () {
        discY = Number(gs.getProperty(move, 'y')) || 0;
        applyClaws();
      }
    }, 0);
    tweenClaw('L', 1, DUR.insertIn, 'power2.out', tl, 0);
    tweenClaw('R', 1, DUR.insertIn, 'power2.out', tl, 0);
    tl.call(function () {
      lockY(y);
      spinStart(DUR.spinUp);
      startSparks();
    }, null, DUR.insertIn);
  }
  function playPause(fast) {
    killTl();
    stopSparks();
    root.classList.add('is-stopping');
    window.setTimeout(function () { root.classList.remove('is-stopping'); }, 920);
    spinBrake(fast ? DUR.fastBrake : DUR.brake);
    tweenClaw('L', 0.9, 0.38, 'power2.out');
    tweenClaw('R', 0.9, 0.38, 'power2.out');
  }
  function playResume() {
    killTl();
    spinStart(DUR.spinUpResume);
    if (!gs || reduced) {
      clawT.L = 1; clawT.R = 1; applyClaws(); startSparks(); return;
    }
    var tl = gs.timeline();
    tweenClaw('L', 1, 0.25, 'sine.out', tl, 0.12);
    tweenClaw('R', 1, 0.25, 'sine.out', tl, 0.12);
    tl.call(startSparks, null, 0.4);
  }
  function playEject() {
    killTl();
    stopSparks();
    root.classList.add('is-stopping');
    window.setTimeout(function () { root.classList.remove('is-stopping'); }, 920);
    var y0 = prepY();
    if (!gs || reduced) {
      lockY(y0);
      clawT.L = 0.28; clawT.R = 0.28;
      applyClaws();
      spinResetToZero(0);
      return;
    }
    var tl = gs.timeline({
      defaults: { overwrite: 'auto' },
      onComplete: function () { ejectTl = null; }
    });
    ejectTl = tl;
    tl.call(function () { spinBrake(DUR.ejectBrake, function () { spinResetToZero(DUR.eject - DUR.ejectBrake); }); }, null, 0);
    tweenClaw('L', 0.28, 0.42, 'power2.inOut', tl, 0.06);
    tweenClaw('R', 0.28, 0.42, 'power2.inOut', tl, 0.06);
    tl.to(move, {
      x: 0, y: y0, scale: 1, duration: DUR.eject - 0.08, ease: 'power2.out',
      onUpdate: function () {
        discY = Number(gs.getProperty(move, 'y')) || 0;
        applyClaws();
      }
    }, DUR.ejectBrake + 0.06);
  }

  function mapPoint(vars, u, v, flip) {
    var w = vars.width, h = vars.height;
    var ax = PAW.root.x * w, ay = PAW.root.y * h;
    var ox = vars.x + ax, oy = vars.y + ay;
    var lx = (u - PAW.root.x) * w;
    var ly = (v - PAW.root.y) * h;
    if (flip) lx = -lx;
    var rad = vars.rotation * Math.PI / 180;
    var cs = Math.cos(rad), sn = Math.sin(rad);
    return { x: ox + lx * cs - ly * sn, y: oy + lx * sn + ly * cs };
  }
  function contacts() {
    var m = discModel();
    var vL = clawFrame('L', clawT.L);
    var vR = clawFrame('R', clawT.R);
    var pL = mapPoint(vL, PAW.discTip.x, PAW.discTip.y, false);
    var pR = mapPoint(vR, PAW.discTip.x, PAW.discTip.y, true);
    return [
      { x: pL.x, y: pL.y, dx: pL.x - m.cx, dy: pL.y - m.cy },
      { x: pR.x, y: pR.y, dx: pR.x - m.cx, dy: pR.y - m.cy }
    ];
  }
  function gauss() {
    var u = Math.max(1e-9, Math.random()), v = Math.random();
    return Math.sqrt(-2 * Math.log(u)) * Math.cos(6.283185307179586 * v);
  }
  function sparkRange(range) {
    return range[0] + (range[1] - range[0]) * Math.random();
  }
  function sparkCap() {
    return (metrics.w || 0) <= SPARK_SPEC.narrowW ? SPARK_SPEC.capNarrow : SPARK_SPEC.capWide;
  }
  function addSpark(o) {
    sparkParts.push(o);
    var cap = sparkCap();
    if (sparkParts.length > cap) sparkParts.splice(0, sparkParts.length - cap);
  }
  function sparkRimSpeed(spin, r) {
    return Math.max(0.15, spin) * (2 * Math.PI / SPIN_PERIOD) * r;
  }
  function sparkBasis(p) {
    var len = Math.hypot(p.dx, p.dy) || 1;
    return { N: { x: p.dx / len, y: p.dy / len }, T: { x: -p.dy / len, y: p.dx / len } };
  }
  function spawnCarrier(p, r) {
    var sp = SPARK_SPEC.carrier;
    var B = sparkBasis(p);
    var vRim = sparkRimSpeed(spinScale, r);
    var u = sparkRange(sp.u);
    var kn = sparkRange(sp.kn);
    var div = gauss() * (sp.divDeg * Math.PI / 180);
    var lim = sp.divMaxDeg * Math.PI / 180;
    if (div > lim) div = lim;
    if (div < -lim) div = -lim;
    var cs = Math.cos(div), sn = Math.sin(div);
    var tvx = B.T.x * cs - B.T.y * sn, tvy = B.T.x * sn + B.T.y * cs;
    var vx = u * vRim * tvx + kn * vRim * B.N.x;
    var vy = u * vRim * tvy + kn * vRim * B.N.y;
    var forkProb = sparkRange(sp.forkProb);
    addSpark({
      kind: 'carrier', N: B.N, T: B.T,
      x: p.x, y: p.y, vx: vx, vy: vy, vx0: vx, vy0: vy,
      age: 0, life: sparkRange(sp.life),
      w: sparkRange(sp.w),
      tail: Math.max(1, Math.round(sparkRange(sp.tail))),
      curl: sparkRange(sp.curl),
      birthX: p.x, birthY: p.y,
      hist: [p.x, p.y],
      forkAt: Math.random() < forkProb ? 0.04 + 0.06 * Math.random() : -1,
      forkN: Math.max(1, Math.round(sparkRange(sp.forkN))), forked: false
    });
  }
  function spawnEmber(p, r) {
    var sp = SPARK_SPEC.ember;
    var B = sparkBasis(p);
    var vRim = sparkRimSpeed(spinScale, r);
    var u = sparkRange(sp.u);
    var kn = sparkRange(sp.kn);
    var ja = (Math.random() * 2 - 1) * sp.angDeg * Math.PI / 180;
    var cs = Math.cos(ja), sn = Math.sin(ja);
    var tvx = B.T.x * cs - B.T.y * sn, tvy = B.T.x * sn + B.T.y * cs;
    var vx = u * vRim * tvx + kn * vRim * B.N.x;
    var vy = u * vRim * tvy + kn * vRim * B.N.y;
    addSpark({
      kind: 'ember', N: B.N, T: B.T,
      x: p.x, y: p.y, vx: vx, vy: vy, vx0: vx, vy0: vy,
      age: 0, life: sparkRange(sp.life),
      w: sparkRange(sp.w),
      tail: Math.max(1, Math.round(sparkRange(sp.tail))),
      curl: 0,
      flickPhase: Math.random() * 6.283185307179586,
      flickHz: 34 + 34 * Math.random(),
      birthX: p.x, birthY: p.y,
      hist: [p.x, p.y], forkAt: -1, forkN: 0, forked: false
    });
  }
  function spawnSpark(p, r) {
    if (Math.random() < SPARK_SPEC.carrier.share) spawnCarrier(p, r);
    else spawnEmber(p, r);
  }
  function spawnFork(s) {
    var n = s.forkN || 1;
    var sp = SPARK_SPEC.fork;
    var baseAng = Math.atan2(s.vy, s.vx);
    var spd0 = Math.hypot(s.vx, s.vy);
    for (var i = 0; i < n; i++) {
      var dir = Math.random() < 0.5 ? -1 : 1;
      var ang = baseAng + dir * sparkRange(sp.defDeg) * Math.PI / 180;
      var spd = spd0 * sparkRange(sp.speed);
      var vx = Math.cos(ang) * spd, vy = Math.sin(ang) * spd;
      addSpark({
        kind: 'fork', N: s.N, T: s.T,
        x: s.x, y: s.y, vx: vx, vy: vy, vx0: vx, vy0: vy,
        age: 0, life: sparkRange(sp.life),
        w: sparkRange(sp.w),
        tail: Math.max(2, Math.round(sparkRange(sp.tail))),
        curl: 0,
        birthX: s.birthX, birthY: s.birthY,
        hist: [s.x, s.y], forkAt: -1, forkN: 0, forked: true
      });
    }
  }
  function inkSkin() {
    try { return (doc.documentElement.getAttribute('data-skin') === 'ink'); } catch (e) { return false; }
  }
  function liveSpinScale() {
    try {
      if (spinTween && gs && typeof spinTween.timeScale === 'function') {
        var ts = Math.abs(Number(spinTween.timeScale()));
        if (isFinite(ts)) return Math.min(1, ts);
      }
    } catch (e) {}
    return Math.max(0, spinScale);
  }
  /* 单路径渐变细飘带（ribbon）：按 s.hist 局部切线/法向生成左右轮廓，closePath 后一次 fill，
     消除逐段 stroke 的钻孔接缝与高 stroke 次数；f∈[0,1] 为沿尾比例，f>=fMin 的点参与。
     短帧（n===2）不得把首点滤掉；fMin>0 时把局部进度 g 归一化到 [0,1] 再用作 taper。 */
  function sparkRibbon(s, fMin, widthMul, color, k) {
    var n = s.hist.length / 2;
    if (n < 2) return;
    var pts = [];
    for (var i = 0; i < n; i++) {
      var f = i / (n - 1);
      if (n > 2 && f < fMin) continue;
      var x = s.hist[i * 2], y = s.hist[i * 2 + 1];
      var pi = Math.max(0, i - 1), ni = Math.min(n - 1, i + 1);
      var tx = s.hist[ni * 2] - s.hist[pi * 2];
      var ty = s.hist[ni * 2 + 1] - s.hist[pi * 2 + 1];
      var tl = Math.hypot(tx, ty) || 1;
      var nx = -ty / tl, ny = tx / tl;
      var g = (fMin > 0 && n > 2) ? Math.max(0, (f - fMin) / (1 - fMin)) : f;
      var taper = 0.10 + 0.90 * Math.pow(g, 0.85);
      var hw = Math.max(0.25, 0.5 * s.w * widthMul * (1 - k * 0.42) * taper);
      pts.push({ x: x, y: y, nx: nx, ny: ny, hw: hw });
    }
    if (pts.length < 2) return;
    sparkCtx.fillStyle = color;
    sparkCtx.beginPath();
    sparkCtx.moveTo(pts[0].x + pts[0].nx * pts[0].hw, pts[0].y + pts[0].ny * pts[0].hw);
    for (var a = 1; a < pts.length; a++) {
      sparkCtx.lineTo(pts[a].x + pts[a].nx * pts[a].hw, pts[a].y + pts[a].ny * pts[a].hw);
    }
    var last = pts[pts.length - 1];
    sparkCtx.lineTo(last.x - last.nx * last.hw, last.y - last.ny * last.hw);
    for (var b = pts.length - 2; b >= 0; b--) {
      sparkCtx.lineTo(pts[b].x - pts[b].nx * pts[b].hw, pts[b].y - pts[b].ny * pts[b].hw);
    }
    sparkCtx.closePath();
    sparkCtx.fill();
  }
  function drawSparks(dt) {
    if (!sparkCtx) return;
    /* 火星发射速率跟随起转曲线：spinTween.timeScale() 0→1（起转 1.2s 内渐强） */
    spinScale = liveSpinScale();
    var pad = Math.round(metrics.d * 0.60);
    var w = root.clientWidth || metrics.w || 1;
    var h = (root.clientHeight || 400) + pad;
    var dpr = Math.min(2, window.devicePixelRatio || 1);
    var bw = Math.max(1, Math.round(w * dpr));
    var bh = Math.max(1, Math.round(h * dpr));
    if (sparkCv.width !== bw || sparkCv.height !== bh) {
      sparkCv.width = bw;
      sparkCv.height = bh;
    }
    sparkCtx.setTransform(dpr, 0, 0, dpr, 0, pad * dpr);
    sparkCtx.clearRect(0, -pad, w, h);
    if (mode === 'run' && slotCur === 'hall-parts' && !reduced && spinScale > 0.15 && !(doc && doc.hidden)) {
      var rateMul = (metrics.w || 0) <= SPARK_SPEC.narrowW ? SPARK_SPEC.narrowRate : 1;
      var pts = contacts();
      for (var c = 0; c < 2; c++) {
        sparkAcc[c] += dt * (24 + 14 * Math.random()) * spinScale * rateMul;
        var guard = 0;
        while (sparkAcc[c] >= 1 && guard++ < 4) {
          sparkAcc[c] -= 1;
          spawnSpark(pts[c], metrics.d / 2);
        }
        if (sparkAcc[c] > 3) sparkAcc[c] = 0;
      }
    }
    var g = 3 * (metrics.d / 2);
    var skin = inkSkin();
    sparkCtx.globalCompositeOperation = skin ? 'lighter' : 'source-over';
    sparkCtx.lineCap = 'butt';
    sparkCtx.lineJoin = 'round';
    for (var j = sparkParts.length - 1; j >= 0; j--) {
      var s = sparkParts[j];
      s.age += dt;
      if (s.age >= s.life) { sparkParts.splice(j, 1); continue; }
      if (s.curl) {
        var cr = Math.cos(s.curl * dt), sr = Math.sin(s.curl * dt);
        var nvx = s.vx * cr - s.vy * sr;
        s.vy = s.vx * sr + s.vy * cr;
        s.vx = nvx;
      }
      var drag = Math.pow(s.kind === 'ember' ? SPARK_SPEC.ember.drag : SPARK_BASE_DRAG, dt * 60);
      s.vy += g * dt;
      s.vx *= drag;
      s.vy *= drag;
      s.x += s.vx * dt;
      s.y += s.vy * dt;
      s.hist.push(s.x, s.y);
      var maxPts = (s.tail || 4) + 1;
      if (s.hist.length > maxPts * 2) s.hist.splice(0, s.hist.length - maxPts * 2);
      if (s.forkAt > 0 && !s.forked && s.age >= s.forkAt) {
        s.forked = true;
        spawnFork(s);
      }
      var k = s.age / s.life;
      var a = Math.pow(1 - k, 1.15);
      if (s.kind === 'ember') {
        var fl = SPARK_SPEC.ember.flicker;
        a *= fl[0] + (fl[1] - fl[0]) * (0.5 + 0.5 * Math.sin(s.flickPhase + s.age * s.flickHz));
      }
      if (skin) {
        sparkRibbon(s, 0.08, 2.25, 'rgba(255,110,24,' + (a * 0.38).toFixed(3) + ')', k);
        sparkRibbon(s, 0, 1.48, 'rgba(255,' + Math.round(236 - k * 90) + ',' + (k < 0.3 ? 190 : 70) + ',' + (a * 0.95).toFixed(3) + ')', k);
        sparkRibbon(s, 0.35, 1.00, 'rgba(255,248,214,' + (a * 0.98).toFixed(3) + ')', k);
      } else {
        sparkRibbon(s, 0.08, 2.25, 'rgba(232,93,4,' + (a * 0.62).toFixed(3) + ')', k);     /* #E85D04 朱橙外晕 */
        sparkRibbon(s, 0, 1.48, 'rgba(244,140,6,' + (a * 0.92).toFixed(3) + ')', k);      /* #F48C06 主尾：细尖尾→头 */
        sparkRibbon(s, 0.35, 1.00, 'rgba(255,253,240,' + (a * 0.98).toFixed(3) + ')', k); /* #FFFDF0 暖白亮芯 */
      }
      /* 头部双层亮核：橙金外核 + 暖白内核，沿速度方向轻微拉长；不依赖 shadowBlur/gradient */
      var hr = Math.max(1.1, s.w * 0.66 * (1 - k * 0.50));
      var spdNow = Math.hypot(s.vx, s.vy);
      var elong = 1 + Math.min(0.95, spdNow / 420);
      var ang = Math.atan2(s.vy, s.vx);
      sparkCtx.fillStyle = skin ? 'rgba(255,110,24,' + (a * 0.42).toFixed(3) + ')' : 'rgba(244,140,6,' + (a * 0.48).toFixed(3) + ')';
      sparkCtx.beginPath();
      if (sparkCtx.ellipse) sparkCtx.ellipse(s.x, s.y, hr * elong * 1.45, hr * 1.45, ang, 0, 6.2832);
      else sparkCtx.arc(s.x, s.y, hr * 1.45, 0, 6.2832);
      sparkCtx.fill();
      sparkCtx.fillStyle = skin ? 'rgba(255,248,214,' + (a * 0.97).toFixed(3) + ')' : 'rgba(255,253,240,' + (a * 0.99).toFixed(3) + ')';
      sparkCtx.beginPath();
      if (sparkCtx.ellipse) sparkCtx.ellipse(s.x, s.y, hr * elong, hr, ang, 0, 6.2832);
      else sparkCtx.arc(s.x, s.y, hr, 0, 6.2832);
      sparkCtx.fill();
    }
    sparkCtx.globalCompositeOperation = 'source-over';
  }
  function sparkFrame(ts) {
    var dt = sparkLast ? Math.min(0.05, (ts - sparkLast) / 1000) : 0.016;
    sparkLast = ts;
    drawSparks(dt);
    if (sparkParts.length || (mode === 'run' && !reduced && slotCur === 'hall-parts')) sparkRAF = window.requestAnimationFrame(sparkFrame);
    else { sparkRAF = 0; sparkLast = 0; }
  }
  function stopSparks() {
    if (sparkRAF) window.cancelAnimationFrame(sparkRAF);
    sparkRAF = 0;
    sparkLast = 0;
    sparkAcc[0] = 0;
    sparkAcc[1] = 0;
    sparkParts.length = 0;
    if (sparkCtx) {
      sparkCtx.setTransform(1, 0, 0, 1, 0, 0);
      sparkCtx.clearRect(0, 0, sparkCv.width || 1, sparkCv.height || 1);
    }
  }
  function startSparks() {
    if (reduced || mode !== 'run' || slotCur !== 'hall-parts') { stopSparks(); return; }
    spinScale = 1;
    if (!sparkRAF) {
      sparkLast = 0;
      sparkRAF = window.requestAnimationFrame(sparkFrame);
    }
  }

  function applyMode(next, prev) {
    modeChanging = true;
    mode = next;
    root.setAttribute('data-mode', next);
    updateStaticBar();
    if (next === 'run' && prev === 'pause') playResume();
    else if (next === 'run') playInsert();
    else if (next === 'pause') playPause(false);
    else playEject();
    modeChanging = false;
  }

  measure();
  watchPawSkin();
  if (inserted && mode === 'run') {
    spinStart(reduced ? 0.01 : 0.2);
    startSparks();
  }

  var mo = new MutationObserver(function () {
    var next = dash.dataset.mode || 'prep';
    if (next === mode) return;
    var prev = mode;
    applyMode(next, prev);
  });
  mo.observe(dash, { attributes: true, attributeFilter: ['data-mode'] });

  if (window.ResizeObserver) {
    ro = new ResizeObserver(function () { measure(); });
    ro.observe(panel);
    ro.observe(host);
  } else {
    window.addEventListener('resize', measure);
  }

  surfaceReady = true;
  wireOverlayDisc();
  syncDiscSurface({ animate: false });
  hasMountedOnce = true;
  watchSessionText();
  window.addEventListener('pagehide', cleanupDisc);

  /* session 真源是 __czPracticeReady().content。空串也用它，不回落到盘面占位符。 */
  function readSessionText() {
    try {
      var p = parentWin();
      if (p && typeof p.__czPracticeReady === 'function') {
        var ready = p.__czPracticeReady();
        if (ready && ready.content != null) return String(ready.content);
        return '';
      }
    } catch (eReady) {}
    var elSession = document.getElementById('dashSessionText');
    if (!elSession) return '';
    if (elSession.getAttribute('data-empty') === '1') return '';
    var raw = String(elSession.textContent || '').replace(/^\s+|\s+$/g, '');
    if (raw === '--' || raw === '—' || raw === '–') return '';
    return raw;
  }
  function readCategoriesMap() {
    try {
      var p = parentWin();
      if (p && p.ITEM_CATEGORIES) return p.ITEM_CATEGORIES;
    } catch (eCat) {}
    return null;
  }
  function buildSurfaceState(tier) {
    var skin = '';
    try {
      if (doc.documentElement) skin = doc.documentElement.getAttribute('data-skin') || '';
    } catch (eSkin) {}
    var cur = getCur();
    var session = readSessionText();
    var map = readCategoriesMap();
    var spec = null;
    if (window.__dshDiscSurface && typeof window.__dshDiscSurface.resolve === 'function') {
      spec = window.__dshDiscSurface.resolve(cur, session, map);
    }
    return {
      skin: skin,
      cur: cur,
      session: session,
      sizeTier: tier || 'lg',
      categoriesMap: map,
      spec: spec
    };
  }
  function paintHandles(slotState) {
    var api = window.__dshDiscSurface;
    if (!api || !slotState) return;
    if (slotHandle) api.update(slotHandle, slotState);
    var big = {
      skin: slotState.skin,
      cur: slotState.cur,
      session: slotState.session,
      sizeTier: 'lg',
      categoriesMap: slotState.categoriesMap,
      spec: slotState.spec
    };
    if (ovHandle) api.update(ovHandle, big);
    if (zoomHandle) api.update(zoomHandle, big);
  }
  function syncDiscSurface(opts) {
    if (!surfaceReady || !slotHandle || !window.__dshDiscSurface) return;
    var api = window.__dshDiscSurface;
    var tier = root.getAttribute('data-disc-size') || 'lg';
    var slotState = buildSurfaceState(tier);
    var next = api.artKey(slotState);
    if (swapTl && swapPendingKey === next) return;
    var wantAnim = !opts || opts.animate !== false;
    var prev = slotHandle.artKey;
    var animate = !!(wantAnim && !modeChanging && mode === 'prep' && !reduced && hasMountedOnce && prev && prev !== next);
    if (animate) {
      swapPendingKey = next;
      playSwapDisc(slotState);
      return;
    }
    swapPendingKey = '';
    paintHandles(slotState);
  }
  function playSwapDisc(state) {
    function paint() {
      paintHandles(state);
      spinResetToZero(0);
    }
    if (!gs || reduced) {
      paint();
      return;
    }
    killTl();
    var y0 = prepY();
    var tl = gs.timeline({
      onComplete: function () {
        if (swapTl === tl) swapTl = null;
      }
    });
    swapTl = tl;
    tl.to(move, {
      x: 0, y: y0 + 22, scale: 1, duration: 0.11, ease: 'power2.in',
      onUpdate: function () {
        discY = Number(gs.getProperty(move, 'y')) || 0;
        applyClaws();
      }
    }, 0);
    tl.call(paint, null, 0.11);
    tl.to(move, {
      x: 0, y: y0, scale: 1, duration: 0.15, ease: 'power2.out',
      onUpdate: function () {
        discY = Number(gs.getProperty(move, 'y')) || 0;
        applyClaws();
      }
    }, 0.11);
  }
  function bindOverlay(target, type, fn, capture) {
    if (!target || !target.addEventListener) return;
    target.addEventListener(type, fn, !!capture);
    overlayCleanups.push(function () {
      try { target.removeEventListener(type, fn, !!capture); } catch (eOff) {}
    });
  }
  function restoreOverlayArt() {
    var i;
    if (ovArt && ovArt.classList) {
      try { ovArt.classList.remove('is-disc-ready'); } catch (eCls) {}
    }
    for (i = 0; i < ovHiddenImgs.length; i++) {
      try {
        ovHiddenImgs[i].hidden = false;
        if (ovHiddenImgs[i].removeAttribute) ovHiddenImgs[i].removeAttribute('hidden');
      } catch (eImg) {}
    }
    ovHiddenImgs = [];
    if (ovBtn && ovBtn.parentNode) ovBtn.parentNode.removeChild(ovBtn);
    if (ovZoom && ovZoom.parentNode) ovZoom.parentNode.removeChild(ovZoom);
    ovBtn = null;
    ovZoom = null;
    ovArt = null;
    ovCaption = null;
    ovClose = null;
    ovHandle = null;
    zoomHandle = null;
    overlayWired = false;
  }
  function zoomCaptionText() {
    var cur = getCur();
    var name = cur && cur.name ? String(cur.name) : '未选择科目';
    var session = readSessionText();
    if (!session) return name;
    return name + ' · ' + session;
  }
  function openOvZoom() {
    if (!ovZoom) return;
    syncDiscSurface({ animate: false });
    ovZoom.hidden = false;
    if (ovZoom.removeAttribute) ovZoom.removeAttribute('hidden');
    ovZoom.setAttribute('aria-hidden', 'false');
    if (ovZoom.classList) ovZoom.classList.add('is-open');
    if (ovBtn) ovBtn.setAttribute('aria-expanded', 'true');
    if (ovCaption) ovCaption.textContent = zoomCaptionText();
    if (ovClose && ovClose.focus) {
      try { ovClose.focus(); } catch (eFocus) {}
    }
  }
  function closeOvZoom() {
    if (!ovZoom || ovZoom.hidden) return;
    ovZoom.hidden = true;
    ovZoom.setAttribute('hidden', '');
    ovZoom.setAttribute('aria-hidden', 'true');
    if (ovZoom.classList) ovZoom.classList.remove('is-open');
    if (ovBtn) {
      ovBtn.setAttribute('aria-expanded', 'false');
      if (ovBtn.focus) {
        try { ovBtn.focus(); } catch (eBack) {}
      }
    }
  }
  function onOvKey(ev) {
    if (!ovZoom || ovZoom.hidden) return;
    var key = ev && (ev.key || ev.keyCode);
    if (key !== 'Escape' && key !== 'Esc' && key !== 27) return;
    closeOvZoom();
    if (ev.stopImmediatePropagation) ev.stopImmediatePropagation();
    if (ev.preventDefault) ev.preventDefault();
  }
  function wireOverlayDisc() {
    if (overlayWired) return;
    if (!window.__dshDiscSurface || typeof window.__dshDiscSurface.create !== 'function') return;
    var overlay = doc.getElementById('czCardOverlay');
    if (!overlay || !overlay.querySelector) return;
    var art = overlay.querySelector('.cz-popup-art');
    if (!art) return;
    try {
      ovArt = art;
      if (art.classList) art.classList.add('is-disc-ready');
      var imgs = art.getElementsByTagName ? art.getElementsByTagName('img') : [];
      var i;
      ovHiddenImgs = [];
      for (i = 0; i < imgs.length; i++) {
        imgs[i].hidden = true;
        imgs[i].setAttribute('hidden', '');
        ovHiddenImgs.push(imgs[i]);
      }
      ovBtn = el(doc, 'button', 'dsh-ov-disc-btn');
      ovBtn.type = 'button';
      ovBtn.setAttribute('aria-expanded', 'false');
      ovBtn.setAttribute('aria-label', '放大查看完整光盘封面');
      var stage = el(doc, 'span', 'dsh-ov-disc-stage dsh-ov-disc-scope');
      ovHandle = window.__dshDiscSurface.create(doc, { uid: 'ov', variant: 'overlay' });
      ovHandle.mount = stage;
      stage.appendChild(ovHandle.edge);
      stage.appendChild(ovHandle.spin);
      stage.appendChild(ovHandle.spec);
      ovBtn.appendChild(stage);
      art.appendChild(ovBtn);

      ovZoom = el(doc, 'div', 'dsh-ov-zoom');
      ovZoom.id = 'dshOvDiscZoom';
      ovZoom.setAttribute('id', 'dshOvDiscZoom');
      ovZoom.hidden = true;
      ovZoom.setAttribute('hidden', '');
      ovZoom.setAttribute('aria-hidden', 'true');
      var scrim = el(doc, 'div', 'dsh-ov-zoom-scrim');
      var card = el(doc, 'div', 'dsh-ov-zoom-card');
      card.setAttribute('role', 'group');
      card.setAttribute('aria-label', '完整光盘封面赏析');
      var zoomDisc = el(doc, 'div', 'dsh-ov-zoom-disc dsh-ov-disc-scope');
      zoomHandle = window.__dshDiscSurface.create(doc, { uid: 'zoom', variant: 'zoom' });
      zoomHandle.mount = zoomDisc;
      zoomDisc.appendChild(zoomHandle.edge);
      zoomDisc.appendChild(zoomHandle.spin);
      zoomDisc.appendChild(zoomHandle.spec);
      ovCaption = el(doc, 'p', 'dsh-ov-zoom-caption');
      ovCaption.id = 'dshOvZoomCaption';
      ovCaption.setAttribute('id', 'dshOvZoomCaption');
      ovClose = el(doc, 'button', 'dsh-ov-zoom-close');
      ovClose.type = 'button';
      ovClose.setAttribute('aria-label', '收起大图');
      ovClose.textContent = '收起';
      card.appendChild(zoomDisc);
      card.appendChild(ovCaption);
      card.appendChild(ovClose);
      ovZoom.appendChild(scrim);
      ovZoom.appendChild(card);
      overlay.appendChild(ovZoom);

      bindOverlay(ovBtn, 'click', function (ev) {
        if (ev && ev.preventDefault) ev.preventDefault();
        openOvZoom();
      }, false);
      bindOverlay(ovClose, 'click', function (ev) {
        if (ev && ev.preventDefault) ev.preventDefault();
        closeOvZoom();
      }, false);
      bindOverlay(scrim, 'click', function () { closeOvZoom(); }, false);
      bindOverlay(doc, 'keydown', onOvKey, true);
      overlayWired = true;
    } catch (eWire) {
      restoreOverlayArt();
    }
  }
  function watchSessionText() {
    if (moSession || !window.MutationObserver) return;
    var elSession = document.getElementById('dashSessionText');
    if (!elSession) return;
    moSession = new MutationObserver(function () {
      syncDiscSurface({ animate: true });
    });
    moSession.observe(elSession, {
      childList: true,
      characterData: true,
      subtree: true,
      attributes: true,
      attributeFilter: ['data-empty']
    });
  }
  function cleanupDisc() {
    try { if (moSkin) { moSkin.disconnect(); moSkin = null; } } catch (e1) {}
    try { if (moSession) { moSession.disconnect(); moSession = null; } } catch (e2) {}
    try { if (stageMO) { stageMO.disconnect(); stageMO = null; } } catch (e3) {}
    try { if (mo) { mo.disconnect(); mo = null; } } catch (e4) {}
    try { if (ro) { ro.disconnect(); ro = null; } } catch (e5) {}
    try { window.removeEventListener('resize', measure); } catch (e6) {}
    if (pollTimer) { window.clearInterval(pollTimer); pollTimer = 0; }
    try { stopSparks(); } catch (e7) {}
    try { killTl(); } catch (e8) {}
    try { killSpinReset(); } catch (e9) {}
    var fns = overlayCleanups.splice(0, overlayCleanups.length);
    var i;
    for (i = 0; i < fns.length; i++) {
      try { fns[i](); } catch (e10) {}
    }
    restoreOverlayArt();
    try { window.removeEventListener('pagehide', cleanupDisc); } catch (e11) {}
  }
  function refreshSurface() {
    try { wireOverlayDisc(); } catch (eRefresh) {}
    syncDiscSurface({ animate: true });
  }

  function setSlot(name) {
    var v = SLOTS.indexOf(name) >= 0 ? name : 'hall-parts';
    slotCur = v;
    root.setAttribute('data-slot', v);
    if (v !== 'hall-parts') stopSparks();
    if (v === 'hall-parts' && mode === 'run') startSparks();
    updateStaticBar();
    return v;
  }
  window.__dshDisc = {
    layout: measure,
    mode: function () { return mode; },
    slot: function () { return slotCur; },
    setSlot: setSlot,
    paw: function () { return { root: PAW.root, discTip: PAW.discTip, thumbTip: PAW.thumbTip, aspect: PAW.aspect }; },
    metrics: function () { return { d: metrics.d, seam: metrics.seam, w: metrics.w, discY: discY }; },
    refreshSurface: refreshSurface
  };
})();
