/* 跨端 CD 贴皮渲染器。一次建树，update 只改 href / textContent / 属性。
   defs id 一律带 -${uid}。用户文案只走 textContent。 */
(function (root) {
  var SVGNS = 'http://www.w3.org/2000/svg';
  var XLINK = 'http://www.w3.org/1999/xlink';

  function bpmRe() {
    return /[（(]?\s*[♩♪♬]\s*[=＝]\s*\d+\s*[）)]?/g;
  }

  function manifest() {
    return root.__DSH_DISC_MANIFEST || {
      base: '/static/practice-dsh-assets/disc/covers/',
      byItemSession: {},
      byItem: {},
      itemAliases: {},
      byCategory: {},
      empty: { art: null, artKind: 'empty', tone: 'light', ink: 'dark', theme: 'studio-mono', accent: '#D4AF37' },
      default: { art: null, artKind: 'proc', tone: 'light', ink: 'dark', theme: 'hall-gold', accent: '#FF6B6B' }
    };
  }

  function normalizeSessionKey(raw) {
    var s = String(raw == null ? '' : raw);
    s = s.replace(bpmRe(), '');
    s = s.replace(/[\s\u3000]+/g, '');
    s = s.replace(/[，。、·・,.\-_/|:：;；!！?？"'“”‘’「」『』（）()\[\]【】]/g, '');
    return s;
  }

  function stripBpm(raw) {
    return String(raw == null ? '' : raw).replace(bpmRe(), ' ').replace(/\s+/g, ' ').replace(/^\s+|\s+$/g, '');
  }

  function hashStr(str) {
    var h = 2166136261;
    var s = String(str || '');
    var i;
    for (i = 0; i < s.length; i++) {
      h ^= s.charCodeAt(i);
      h = Math.imul ? Math.imul(h, 16777619) : ((h * 16777619) >>> 0);
      h >>>= 0;
    }
    return h >>> 0;
  }

  function copyFields(src, extra) {
    var o = {};
    var k;
    if (src) {
      for (k in src) {
        if (Object.prototype.hasOwnProperty.call(src, k)) o[k] = src[k];
      }
    }
    if (extra) {
      for (k in extra) {
        if (Object.prototype.hasOwnProperty.call(extra, k)) o[k] = extra[k];
      }
    }
    return o;
  }

  function artUrl(art, man) {
    if (!art) return '';
    var s = String(art);
    if (!(s.charAt(0) === '/' || /^https?:/i.test(s))) {
      var base = man.base || '/static/practice-dsh-assets/disc/covers/';
      if (base.charAt(base.length - 1) !== '/') base += '/';
      s = base + s;
    }
    if (/^https?:/i.test(s) || s.indexOf('?') >= 0) return s;
    var v = root.__DSH_ASSET_V;
    if (v == null || v === '') return s;
    return s + '?v=' + encodeURIComponent(String(v));
  }

  function aliasId(cur, man) {
    if (!cur) return '';
    var aliases = man.itemAliases || {};
    var id = cur.id != null ? String(cur.id) : '';
    if (id && aliases[id]) return String(aliases[id]);
    var name = cur.name ? String(cur.name) : '';
    var keys = Object.keys(aliases);
    var i;
    for (i = 0; i < keys.length; i++) {
      if (name && name.indexOf(keys[i]) >= 0) return String(aliases[keys[i]]);
    }
    return '';
  }

  function categoryOf(cur, categoriesMap) {
    if (!cur) return '';
    if (cur.category) return String(cur.category);
    if (!categoriesMap || cur.id == null) return '';
    if (categoriesMap[cur.id] != null) return String(categoriesMap[cur.id]);
    if (categoriesMap[String(cur.id)] != null) return String(categoriesMap[String(cur.id)]);
    return '';
  }

  function categorySpec(cat, man) {
    var table = man.byCategory || {};
    if (cat && table[cat]) return table[cat];
    var keys = Object.keys(table);
    var i;
    for (i = 0; i < keys.length; i++) {
      if (cat && cat.indexOf(keys[i]) >= 0) return table[keys[i]];
    }
    return null;
  }

  function heroImg(cur) {
    var fn = null;
    try {
      if (typeof root.getSubjectHeroImg === 'function') fn = root.getSubjectHeroImg;
      else if (root.parent && root.parent !== root && typeof root.parent.getSubjectHeroImg === 'function') fn = root.parent.getSubjectHeroImg;
    } catch (e) { fn = null; }
    if (!fn) return '';
    try { return fn(cur) || ''; } catch (e2) { return ''; }
  }

  function isThumb(url) {
    return typeof url === 'string' && url.indexOf('/static/badges/thumbs/') >= 0 && /\.webp(\?|#|$)/.test(url);
  }

  function resolve(cur, rawSession, categoriesMap) {
    var man = manifest();
    var norm = normalizeSessionKey(rawSession);
    if (!cur) {
      var empty = copyFields(man.empty, { artKind: 'empty', artUrl: '', normSession: norm, level: 0, seed: 0 });
      empty.art = null;
      return empty;
    }
    var id = cur.id != null ? String(cur.id) : '';
    var aid = aliasId(cur, man);
    var table = man.byItemSession || {};
    var hit = table[id + '::' + norm];
    if (!hit && aid) hit = table[aid + '::' + norm];
    if (hit && hit.art) {
      return copyFields(hit, { artKind: 'cover', artUrl: artUrl(hit.art, man), normSession: norm, level: 1, seed: hashStr(id + norm) });
    }
    var items = man.byItem || {};
    var itemHit = items[id] || (aid ? items[aid] : null);
    if (itemHit && itemHit.art) {
      return copyFields(itemHit, { artKind: 'cover', artUrl: artUrl(itemHit.art, man), normSession: norm, level: 2, seed: hashStr(id + norm) });
    }
    var badge = heroImg(cur);
    if (isThumb(badge)) {
      var cat = categoryOf(cur, categoriesMap);
      var catSpec = categorySpec(cat, man) || {};
      var def = man.default || {};
      return {
        art: badge,
        artUrl: badge,
        artKind: 'badge',
        tone: 'light',
        ink: 'dark',
        theme: catSpec.theme || def.theme || 'hall-gold',
        accent: catSpec.accent || def.accent || '#FF6B6B',
        ring2: catSpec.ring2 || '#D4AF37',
        normSession: norm,
        level: 3,
        seed: hashStr(id + norm)
      };
    }
    var proc = copyFields(man.default, {
      art: null,
      artUrl: '',
      artKind: 'proc',
      normSession: norm,
      level: 4,
      seed: hashStr(id + norm)
    });
    return proc;
  }

  function clipText(s, n) {
    s = String(s || '');
    if (s.length <= n) return s;
    return s.slice(0, Math.max(0, n - 1)) + '…';
  }

  function labelTexts(state) {
    var cur = state && state.cur;
    var tier = (state && state.sizeTier) || 'lg';
    var titleMax = tier === 'md' ? 7 : 9;
    var title = cur && cur.name ? clipText(String(cur.name), titleMax) : '';
    var sessionShown = stripBpm(state && state.session != null ? state.session : '');
    var no = cur && cur.id != null && String(cur.id) !== '' ? ('No.' + cur.id) : '';
    var sub = sessionShown && no ? (sessionShown + ' · ' + no) : (sessionShown || no);
    sub = clipText(sub, 14);
    if (tier === 'md') sub = '';
    if (tier === 'sm') { title = ''; sub = ''; }
    return { title: title, sub: sub };
  }

  function makeArtKey(state) {
    var spec = (state && state.spec) || {};
    var cur = state && state.cur;
    var id = cur && cur.id != null ? String(cur.id) : 'empty';
    if (!cur) id = 'empty';
    return id + '|' + (spec.normSession || '') + '|' + (spec.artUrl || '') + '|' + (spec.artKind || '');
  }

  function makeThemeKey(spec, tier) {
    spec = spec || {};
    return (spec.tone || 'light') + '|' + (spec.ink || 'dark') + '|' + (spec.theme || '') + '|' + (tier || 'lg');
  }

  function makeTextKey(state) {
    var t = labelTexts(state || {});
    return t.title + '|' + t.sub + '|' + ((state && state.sizeTier) || 'lg');
  }

  function svgEl(doc, name) {
    return doc.createElementNS(SVGNS, name);
  }

  function arcPath(r, a0, a1) {
    var tor = Math.PI / 180;
    var x0 = r * Math.cos(a0 * tor);
    var y0 = r * Math.sin(a0 * tor);
    var x1 = r * Math.cos(a1 * tor);
    var y1 = r * Math.sin(a1 * tor);
    var delta = a1 - a0;
    var large = Math.abs(delta) > 180 ? 1 : 0;
    var sweep = delta > 0 ? 1 : 0;
    return 'M ' + x0.toFixed(2) + ' ' + y0.toFixed(2) + ' A ' + r + ' ' + r + ' 0 ' + large + ' ' + sweep + ' ' + x1.toFixed(2) + ' ' + y1.toFixed(2);
  }

  function setHref(node, url) {
    node.setAttribute('href', url);
    try { node.setAttributeNS(XLINK, 'href', url); } catch (e) { node.setAttribute('href', url); }
  }

  function clearChildren(node) {
    while (node.firstChild) node.removeChild(node.firstChild);
  }

  function paintProc(handle, seed, kind) {
    var g = handle.proc;
    var doc = handle.doc;
    clearChildren(g);
    var n = kind === 'empty' ? 2 : 4;
    var i;
    for (i = 0; i < n; i++) {
      var path = svgEl(doc, 'path');
      var r = 48 + ((seed >>> (i * 3)) & 28);
      var a0 = -150 + ((seed >>> (i + 1)) & 40);
      var span = 36 + ((seed >>> (i + 4)) & 50);
      path.setAttribute('d', arcPath(r, a0, a0 + span));
      path.setAttribute('fill', 'none');
      path.setAttribute('class', i % 2 ? 'dsh-fallback-arc dsh-fallback-arc-b' : 'dsh-fallback-arc');
      path.setAttribute('stroke-width', kind === 'empty' ? '1.2' : '2.4');
      g.appendChild(path);
    }
  }

  function placeArt(handle, kind) {
    var img = handle.artImg;
    if (kind === 'badge') {
      img.setAttribute('x', '-22');
      img.setAttribute('y', '-77');
      img.setAttribute('width', '44');
      img.setAttribute('height', '44');
      img.setAttribute('clip-path', 'url(#' + handle.ids.badgeClip + ')');
    } else {
      img.setAttribute('x', '-100');
      img.setAttribute('y', '-100');
      img.setAttribute('width', '200');
      img.setAttribute('height', '200');
      img.setAttribute('clip-path', 'url(#' + handle.ids.discClip + ')');
    }
    img.setAttribute('preserveAspectRatio', 'xMidYMid slice');
  }

  function applyMount(handle, spec, tier) {
    if (!handle.mount || !handle.mount.setAttribute) return;
    handle.mount.setAttribute('data-disc-ink', spec.ink || 'dark');
    handle.mount.setAttribute('data-disc-tone', spec.tone || 'light');
    if (spec.theme) handle.mount.setAttribute('data-disc-theme', spec.theme);
    if (tier && handle.variant === 'slot') handle.mount.setAttribute('data-disc-size', tier);
  }

  function showProc(handle, kind, seed) {
    handle.faceSvg.setAttribute('data-art-kind', kind || 'proc');
    handle.plate.setAttribute('display', 'none');
    paintProc(handle, seed || 1, kind || 'proc');
    handle.proc.removeAttribute('display');
    handle._silence = true;
    setHref(handle.artImg, '');
    handle._silence = false;
    handle.artImg.classList.remove('is-shown');
  }

  function create(targetDoc, opts) {
    opts = opts || {};
    var uid = String(opts.uid || 'slot');
    var doc = targetDoc;
    var ids = {
      base: 'dshDiscBase-' + uid,
      discClip: 'dshDiscClip-' + uid,
      badgeClip: 'dshBadgeClip-' + uid,
      arcTitle: 'dshDiscArcTitle-' + uid,
      arcSub: 'dshDiscArcSub-' + uid,
      sheen: 'dshDiscSheen-' + uid
    };
    var edge = doc.createElement('div');
    edge.className = 'dsh-disc-edge';
    var spin = doc.createElement('div');
    spin.className = 'dsh-disc-spin';
    var specWrap = doc.createElement('div');
    specWrap.className = 'dsh-disc-spec';

    var face = svgEl(doc, 'svg');
    face.setAttribute('class', 'dsh-disc-face-svg');
    face.setAttribute('data-uid', uid);
    face.setAttribute('viewBox', '-100 -100 200 200');
    face.setAttribute('aria-hidden', 'true');
    var defs = svgEl(doc, 'defs');
    var base = svgEl(doc, 'radialGradient');
    base.setAttribute('id', ids.base);
    base.setAttribute('cx', '42%');
    base.setAttribute('cy', '38%');
    base.setAttribute('r', '68%');
    var stops = [['0%', 'var(--disc-edge-hi, #FFFDF8)'], ['68%', 'var(--disc-edge-mid, #F6EFE2)'], ['100%', 'var(--disc-edge-lo, #E7DEC9)']];
    var si;
    for (si = 0; si < stops.length; si++) {
      var st = svgEl(doc, 'stop');
      st.setAttribute('offset', stops[si][0]);
      st.setAttribute('stop-color', stops[si][1]);
      base.appendChild(st);
    }
    var discClip = svgEl(doc, 'clipPath');
    discClip.setAttribute('id', ids.discClip);
    var discCircle = svgEl(doc, 'circle');
    discCircle.setAttribute('r', '97');
    discClip.appendChild(discCircle);
    var badgeClip = svgEl(doc, 'clipPath');
    badgeClip.setAttribute('id', ids.badgeClip);
    var badgeCircle = svgEl(doc, 'circle');
    badgeCircle.setAttribute('r', '22');
    badgeCircle.setAttribute('cy', '-55');
    badgeClip.appendChild(badgeCircle);
    var arcTitle = svgEl(doc, 'path');
    arcTitle.setAttribute('id', ids.arcTitle);
    arcTitle.setAttribute('d', arcPath(79, -112, -68));
    var arcSub = svgEl(doc, 'path');
    arcSub.setAttribute('id', ids.arcSub);
    arcSub.setAttribute('d', arcPath(47, -142, -38));
    defs.appendChild(base);
    defs.appendChild(discClip);
    defs.appendChild(badgeClip);
    defs.appendChild(arcTitle);
    defs.appendChild(arcSub);
    face.appendChild(defs);

    var fallback = svgEl(doc, 'g');
    fallback.setAttribute('class', 'dsh-layer-fallback');
    var plate = svgEl(doc, 'circle');
    plate.setAttribute('class', 'dsh-badge-plate');
    plate.setAttribute('r', '97');
    plate.setAttribute('display', 'none');
    var proc = svgEl(doc, 'g');
    proc.setAttribute('class', 'dsh-proc-marks');
    proc.setAttribute('display', 'none');
    fallback.appendChild(plate);
    fallback.appendChild(proc);

    var art = svgEl(doc, 'g');
    art.setAttribute('class', 'dsh-layer-art');
    art.setAttribute('clip-path', 'url(#' + ids.discClip + ')');
    var artImg = svgEl(doc, 'image');
    artImg.setAttribute('class', 'dsh-disc-art-img');
    placeArt({ artImg: artImg, ids: ids }, 'cover');
    art.appendChild(artImg);

    var ring = svgEl(doc, 'g');
    ring.setAttribute('class', 'dsh-layer-ring');
    var ringA = svgEl(doc, 'circle');
    ringA.setAttribute('class', 'dsh-ring-deco dsh-ring-primary');
    ringA.setAttribute('r', '91');
    ringA.setAttribute('fill', 'none');
    var ringB = svgEl(doc, 'circle');
    ringB.setAttribute('class', 'dsh-ring-deco dsh-ring-secondary');
    ringB.setAttribute('r', '96');
    ringB.setAttribute('fill', 'none');
    ring.appendChild(ringA);
    ring.appendChild(ringB);

    var typo = svgEl(doc, 'g');
    typo.setAttribute('class', 'dsh-layer-typo');
    var titleNode = svgEl(doc, 'text');
    titleNode.setAttribute('class', 'dsh-disc-title');
    titleNode.setAttribute('font-size', '11.5');
    titleNode.setAttribute('font-weight', '700');
    titleNode.setAttribute('letter-spacing', '0.06em');
    titleNode.setAttribute('text-anchor', 'middle');
    var titlePath = svgEl(doc, 'textPath');
    titlePath.setAttribute('href', '#' + ids.arcTitle);
    titlePath.setAttribute('startOffset', '50%');
    try { titlePath.setAttributeNS(XLINK, 'href', '#' + ids.arcTitle); } catch (e1) {}
    titleNode.appendChild(titlePath);
    var subNode = svgEl(doc, 'text');
    subNode.setAttribute('class', 'dsh-disc-sub');
    subNode.setAttribute('font-size', '7.5');
    subNode.setAttribute('font-weight', '600');
    subNode.setAttribute('text-anchor', 'middle');
    var subPath = svgEl(doc, 'textPath');
    subPath.setAttribute('href', '#' + ids.arcSub);
    subPath.setAttribute('startOffset', '50%');
    try { subPath.setAttributeNS(XLINK, 'href', '#' + ids.arcSub); } catch (e2) {}
    subNode.appendChild(subPath);
    typo.appendChild(titleNode);
    typo.appendChild(subNode);

    var hub = svgEl(doc, 'g');
    hub.setAttribute('class', 'dsh-layer-hub');
    var hubOuter = svgEl(doc, 'circle');
    hubOuter.setAttribute('class', 'dsh-hub-outer');
    hubOuter.setAttribute('r', '32');
    var hubInner = svgEl(doc, 'circle');
    hubInner.setAttribute('class', 'dsh-hub-inner');
    hubInner.setAttribute('r', '19');
    var hole = svgEl(doc, 'circle');
    hole.setAttribute('class', 'dsh-hub-hole');
    hole.setAttribute('r', '14');
    hub.appendChild(hubOuter);
    hub.appendChild(hubInner);
    hub.appendChild(hole);

    face.appendChild(fallback);
    face.appendChild(art);
    face.appendChild(ring);
    face.appendChild(typo);
    face.appendChild(hub);
    spin.appendChild(face);

    var specSvg = svgEl(doc, 'svg');
    specSvg.setAttribute('class', 'dsh-disc-spec-svg');
    specSvg.setAttribute('data-uid', uid);
    specSvg.setAttribute('viewBox', '-100 -100 200 200');
    specSvg.setAttribute('aria-hidden', 'true');
    var specDefs = svgEl(doc, 'defs');
    var sheen = svgEl(doc, 'linearGradient');
    sheen.setAttribute('id', ids.sheen);
    sheen.setAttribute('x1', '15%');
    sheen.setAttribute('y1', '5%');
    sheen.setAttribute('x2', '85%');
    sheen.setAttribute('y2', '95%');
    var sheenStops = [
      ['0%', '0.46'],
      ['28%', '0.06'],
      ['52%', '0.04'],
      ['76%', '0.22'],
      ['100%', '0']
    ];
    for (si = 0; si < sheenStops.length; si++) {
      var sh = svgEl(doc, 'stop');
      sh.setAttribute('offset', sheenStops[si][0]);
      sh.setAttribute('stop-color', '#FFFFFF');
      sh.setAttribute('stop-opacity', sheenStops[si][1]);
      sheen.appendChild(sh);
    }
    specDefs.appendChild(sheen);
    specSvg.appendChild(specDefs);
    var veil = svgEl(doc, 'circle');
    veil.setAttribute('class', 'dsh-spec-veil');
    veil.setAttribute('r', '56');
    veil.setAttribute('fill', 'none');
    veil.setAttribute('stroke-width', '84');
    var sheenC = svgEl(doc, 'circle');
    sheenC.setAttribute('class', 'dsh-spec-sheen');
    sheenC.setAttribute('r', '98');
    sheenC.setAttribute('fill', 'url(#' + ids.sheen + ')');
    var rim = svgEl(doc, 'circle');
    rim.setAttribute('class', 'dsh-spec-rim');
    rim.setAttribute('r', '97.2');
    specSvg.appendChild(veil);
    specSvg.appendChild(sheenC);
    specSvg.appendChild(rim);
    specWrap.appendChild(specSvg);

    var handle = {
      uid: uid,
      variant: opts.variant || 'slot',
      doc: doc,
      edge: edge,
      spin: spin,
      spec: specWrap,
      faceSvg: face,
      specSvg: specSvg,
      artImg: artImg,
      titleNode: titleNode,
      subNode: subNode,
      titlePath: titlePath,
      subPath: subPath,
      plate: plate,
      proc: proc,
      ids: ids,
      mount: opts.host || null,
      coverSeq: 0,
      artKey: '',
      textKey: '',
      themeKey: '',
      _seed: 1,
      _silence: false,
      _shownOnce: false
    };

    artImg.addEventListener('error', function () {
      if (handle._silence) return;
      if (!handle.artImg.getAttribute('href')) return;
      showProc(handle, 'error', handle._seed || 1);
    });
    return handle;
  }

  var loadedUrls = {};

  function preload(url, done) {
    if (url && loadedUrls[url]) { done(true); return; }
    var Img = root.Image;
    if (typeof Img !== 'function') { done(false); return; }
    var img = new Img();
    var finished = false;
    function finish(ok) {
      if (finished) return;
      finished = true;
      if (ok && url) loadedUrls[url] = 1;
      done(!!ok);
    }
    img.onload = function () {
      var p = null;
      try { p = img.decode ? img.decode() : null; } catch (e) { p = null; }
      if (p && typeof p.then === 'function') p.then(function () { finish(true); }, function () { finish(true); });
      else finish(true);
    };
    img.onerror = function () { finish(false); };
    try { img.src = url; } catch (e2) { finish(false); }
  }

  function update(handle, state) {
    if (!handle) return;
    state = state || {};
    var spec = state.spec;
    if (!spec) spec = resolve(state.cur, state.session, state.categoriesMap);
    state.spec = spec;
    var tier = state.sizeTier || 'lg';
    if (handle.variant !== 'slot') tier = 'lg';
    state.sizeTier = tier;
    var nextArt = makeArtKey(state);
    var nextText = makeTextKey(state);
    var nextTheme = makeThemeKey(spec, tier);
    var texts = labelTexts(state);
    if (handle.textKey !== nextText) {
      handle.titlePath.textContent = texts.title;
      handle.subPath.textContent = texts.sub;
      handle.titleNode.setAttribute('font-size', tier === 'md' ? '12.5' : '11.5');
      handle.textKey = nextText;
    }
    if (handle.themeKey !== nextTheme) {
      applyMount(handle, spec, tier);
      handle.themeKey = nextTheme;
    }
    if (handle.artKey === nextArt) return;
    handle.artKey = nextArt;
    handle.coverSeq += 1;
    var seq = handle.coverSeq;
    handle._seed = spec.seed || 1;
    handle.faceSvg.setAttribute('data-art-kind', spec.artKind || 'proc');
    var kind = spec.artKind || 'proc';
    if ((kind === 'cover' || kind === 'badge') && spec.artUrl) {
      handle.plate.setAttribute('display', kind === 'badge' ? 'inline' : 'none');
      preload(spec.artUrl, function (ok) {
        if (seq !== handle.coverSeq) return;
        if (!ok) {
          showProc(handle, 'error', handle._seed);
          return;
        }
        placeArt(handle, kind);
        setHref(handle.artImg, spec.artUrl);
        handle.artImg.classList.add('is-shown');
        handle._shownOnce = true;
        handle.proc.setAttribute('display', 'none');
        handle.faceSvg.setAttribute('data-art-kind', kind);
        handle.plate.setAttribute('display', kind === 'badge' ? 'inline' : 'none');
      });
      return;
    }
    showProc(handle, kind === 'empty' ? 'empty' : 'proc', handle._seed);
  }

  root.__dshDiscSurface = {
    normalizeSessionKey: normalizeSessionKey,
    stripBpm: stripBpm,
    resolve: resolve,
    create: create,
    update: update,
    artKey: makeArtKey,
    textKey: makeTextKey,
    themeKey: makeThemeKey
  };
})(typeof window !== 'undefined' ? window : globalThis);
