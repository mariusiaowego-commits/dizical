"""CD 贴皮：真跑 disc-surface.js 的兜底链 / uid / textContent / 脏检查，并锁 disc-slot 接线。"""
import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DSH = (ROOT / "src/kid_app/templates/practice-dsh.html").read_text(encoding="utf-8")
JS = (ROOT / "src/kid_app/static/practice-dsh-assets/disc/disc-slot.js").read_text(encoding="utf-8")
SURFACE = (ROOT / "src/kid_app/static/practice-dsh-assets/disc/disc-surface.js").read_text(encoding="utf-8")
MANIFEST = (ROOT / "src/kid_app/static/practice-dsh-assets/disc/disc-manifest.js").read_text(encoding="utf-8")


def _strip_comments(src):
    src = re.sub(r"/\*[\s\S]*?\*/", "", src)
    return re.sub(r"//.*?$", "", src, flags=re.M)


def _between(src, start, end):
    i = src.index(start)
    j = src.index(end, i + len(start))
    return src[i:j]


def test_surface_source_has_no_innerhtml_and_manifest_does_not_fetch():
    assert "innerHTML" not in _strip_comments(SURFACE)
    assert "fetch(" not in _strip_comments(MANIFEST)
    assert "__DSH_DISC_MANIFEST" in MANIFEST
    for key in ("1034::正常长音练习", "1034::吹高音6", "1343::tu", "1343::ku"):
        assert key in MANIFEST


def test_disc_surface_runtime_contract():
    """在 vm 里执行真实 disc-manifest.js + disc-surface.js。innerHTML 赋值会抛。"""
    script = r"""
var fs = require('fs');
var vm = require('vm');
var PATHS = __PATHS__;

function makeNode(tag) {
  var attrs = {};
  var kids = [];
  var node = {
    tagName: String(tag || '').toUpperCase(),
    nodeType: 1,
    className: '',
    id: '',
    hidden: false,
    textContent: '',
    style: {},
    childNodes: kids,
    children: kids,
    parentNode: null
  };
  node.classList = {
    add: function () {
      var cur = String(node.className || '').split(/\s+/).filter(Boolean);
      var i;
      for (i = 0; i < arguments.length; i++) {
        if (cur.indexOf(arguments[i]) < 0) cur.push(arguments[i]);
      }
      node.className = cur.join(' ');
    },
    remove: function () {
      var ban = {};
      var i;
      for (i = 0; i < arguments.length; i++) ban[arguments[i]] = 1;
      node.className = String(node.className || '').split(/\s+/).filter(function (c) { return c && !ban[c]; }).join(' ');
    },
    contains: function (c) {
      return String(node.className || '').split(/\s+/).indexOf(c) >= 0;
    }
  };
  node.setAttribute = function (k, v) {
    attrs[k] = String(v);
    if (k === 'id') node.id = String(v);
    if (k === 'class') node.className = String(v);
  };
  node.setAttributeNS = function (ns, name, v) { attrs[name] = String(v); };
  node.getAttribute = function (k) { return Object.prototype.hasOwnProperty.call(attrs, k) ? attrs[k] : null; };
  node.removeAttribute = function (k) { delete attrs[k]; };
  node.appendChild = function (ch) {
    if (ch.parentNode && ch.parentNode !== node) {
      var prev = ch.parentNode.childNodes;
      var at = prev.indexOf(ch);
      if (at >= 0) prev.splice(at, 1);
    }
    ch.parentNode = node;
    kids.push(ch);
    return ch;
  };
  node.removeChild = function (ch) {
    var at = kids.indexOf(ch);
    if (at < 0) throw new Error('not a child');
    kids.splice(at, 1);
    ch.parentNode = null;
    return ch;
  };
  node.addEventListener = function () {};
  Object.defineProperty(node, 'firstChild', { get: function () { return kids[0] || null; } });
  Object.defineProperty(node, 'innerHTML', {
    set: function () { throw new Error('innerHTML forbidden'); },
    get: function () { throw new Error('innerHTML forbidden'); }
  });
  return node;
}

var imageCount = 0;
function ImageStub() {
  imageCount += 1;
  this.onload = null;
  this.onerror = null;
  this.decode = function () { return { then: function (ok) { ok(); } }; };
}
Object.defineProperty(ImageStub.prototype, 'src', {
  set: function (v) {
    this._src = String(v);
    if (this._src.indexOf('fail-art') >= 0) {
      if (this.onerror) this.onerror();
    } else if (this.onload) {
      this.onload();
    }
  }
});

var document = {
  createElement: function (tag) { return makeNode(tag); },
  createElementNS: function (ns, tag) { return makeNode(tag); },
  documentElement: makeNode('html')
};

var sandbox = {
  console: console,
  Math: Math,
  Object: Object,
  String: String,
  Number: Number,
  Array: Array,
  RegExp: RegExp,
  Promise: Promise,
  document: document,
  Image: ImageStub
};
sandbox.window = sandbox;
sandbox.globalThis = sandbox;
vm.createContext(sandbox);
vm.runInContext(fs.readFileSync(PATHS.manifest, 'utf8'), sandbox, { filename: PATHS.manifest });
vm.runInContext(fs.readFileSync(PATHS.surface, 'utf8'), sandbox, { filename: PATHS.surface });

var api = sandbox.__dshDiscSurface;
if (!api) throw new Error('missing __dshDiscSurface');

function assert(cond, msg) {
  if (!cond) throw new Error(msg);
}

assert(api.normalizeSessionKey('tu （♩=80）') === 'tu', 'bpm strip got ' + api.normalizeSessionKey('tu （♩=80）'));
assert(api.normalizeSessionKey('tu (♩=80)') === 'tu', 'ascii bpm');

var shipped = api.resolve({ id: 1034, name: '吸气长音' }, '正常长音练习', null);
assert(shipped.level === 1 && shipped.artKind === 'cover', 'shipped 1034 cover ' + JSON.stringify(shipped));
var shippedTu = api.resolve({ id: '1343', name: '单吐tuku' }, 'tu （♩=80）', null);
assert(shippedTu.level === 1 && shippedTu.artKind === 'cover', 'shipped tu ' + JSON.stringify(shippedTu));
assert(api.resolve(null, '正常长音', null).level === 0, 'shipped empty');
assert(api.resolve(null, '', null).artKind === 'empty', 'empty kind');

sandbox.__DSH_DISC_MANIFEST = {
  base: '/static/practice-dsh-assets/disc/covers/',
  byItemSession: {
    '1034::正常长音': { art: 'a.webp', tone: 'light', ink: 'dark', theme: 'ink-wash', accent: '#4ECDC4' },
    '1034::吹高音6': { art: 'b.webp', tone: 'mid', ink: 'light', theme: 'hall-gold', accent: '#FF6B6B' },
    '1343::tu': { art: 'tu.webp', tone: 'mid', ink: 'light', theme: 'playful-pop', accent: '#FF6B6B' }
  },
  byItem: {
    '1034': { art: 'item.webp', tone: 'light', ink: 'dark', theme: 'ink-wash', accent: '#4ECDC4' }
  },
  itemAliases: { '吸气长音': '1034', '单吐tuku': '1343' },
  byCategory: { '基本功': { theme: 'ink-wash', accent: '#4ECDC4', ring2: '#111111' } },
  empty: { art: null, artKind: 'empty', tone: 'light', ink: 'dark', theme: 'studio-mono', accent: '#D4AF37' },
  default: { art: null, artKind: 'proc', tone: 'light', ink: 'dark', theme: 'hall-gold', accent: '#FF6B6B' }
};

var l1 = api.resolve({ id: 1034, name: '别的名字' }, '正常长音', null);
assert(l1.level === 1 && l1.artKind === 'cover', 'L1 ' + l1.level + ' ' + l1.artKind);
assert(l1.artUrl === '/static/practice-dsh-assets/disc/covers/a.webp', l1.artUrl);

var alias = api.resolve({ id: 9999, name: '今日吸气长音' }, '正常长音', null);
assert(alias.level === 1 && alias.artKind === 'cover', 'alias ' + alias.level);
assert(alias.artUrl.indexOf('a.webp') >= 0, alias.artUrl);

var l2 = api.resolve({ id: '1034', name: '吸气长音' }, '自定义环节', null);
assert(l2.level === 2 && l2.artKind === 'cover', 'L2 ' + l2.level);
assert(l2.artUrl.indexOf('item.webp') >= 0, l2.artUrl);

sandbox.getSubjectHeroImg = function () { return '/static/badges/thumbs/tech_chang_yin_v1.webp'; };
var l3 = api.resolve({ id: 777, name: '没有封面', category: '基本功' }, '自由', null);
assert(l3.level === 3 && l3.artKind === 'badge', 'L3 ' + l3.level + ' ' + l3.artKind);
assert(l3.theme === 'ink-wash', 'L3 theme ' + l3.theme);

sandbox.getSubjectHeroImg = function () { return '/static/badges/thumbs/tech_chang_yin_v1.png'; };
var png = api.resolve({ id: 778, name: 'png', category: '基本功' }, '自由', null);
assert(png.level === 4 && png.artKind === 'proc', 'png must not be L3, got ' + png.level + ' ' + png.artKind);

sandbox.getSubjectHeroImg = function () { return '/static/other/foo.webp'; };
var outside = api.resolve({ id: 779, name: 'out' }, '自由', null);
assert(outside.artKind === 'proc' && outside.level === 4, 'non-thumb webp');

sandbox.getSubjectHeroImg = function () { return ''; };
var none = api.resolve({ id: 780, name: 'none' }, '', null);
assert(none.level === 4 && none.artKind === 'proc', 'no hero');

var empty = api.resolve(null, 'tu （♩=80）', null);
assert(empty.level === 0 && empty.artKind === 'empty', 'null cur');
assert(empty.normSession === 'tu', 'empty still normalizes, got ' + empty.normSession);

var slot = api.create(document, { uid: 'slot', variant: 'slot' });
var ov = api.create(document, { uid: 'ov', variant: 'overlay' });
assert(slot.ids.base !== ov.ids.base, 'uid base collision');
assert(slot.ids.base === 'dshDiscBase-slot', slot.ids.base);
assert(ov.ids.arcTitle === 'dshDiscArcTitle-ov', ov.ids.arcTitle);
assert(slot.ids.badgeClip === 'dshBadgeClip-slot', slot.ids.badgeClip);
assert(slot.titlePath.getAttribute('href') === '#dshDiscArcTitle-slot', slot.titlePath.getAttribute('href'));
assert(ov.titlePath.getAttribute('href') === '#dshDiscArcTitle-ov', ov.titlePath.getAttribute('href'));
assert(slot.faceSvg.getAttribute('data-uid') === 'slot', 'face uid');
assert(ov.faceSvg.getAttribute('data-uid') === 'ov', 'ov uid');

slot.mount = makeNode('div');
var hostile = '<img>';
api.update(slot, {
  cur: { id: 1034, name: hostile },
  session: '正常长音',
  skin: 'light',
  sizeTier: 'lg'
});
assert(slot.titlePath.textContent === hostile, 'textContent=' + slot.titlePath.textContent);
assert(slot.titlePath.childNodes.length === 0, 'textPath gained children');
var longName = '<img src=x onerror=alert(1)>';
api.update(slot, {
  cur: { id: 1034, name: longName },
  session: '正常长音',
  skin: 'light',
  sizeTier: 'lg'
});
assert(slot.titlePath.textContent.indexOf('<img') === 0, 'clipped text ' + slot.titlePath.textContent);
assert(slot.titlePath.childNodes.length === 0, 'long payload parsed');
assert(slot.titlePath.textContent.indexOf('<') >= 0, 'angle bracket survived as text');

var before = imageCount;
api.update(slot, {
  cur: { id: 1034, name: '吸气长音' },
  session: '吹高音6',
  skin: 'light',
  sizeTier: 'lg'
});
var afterArt = imageCount;
assert(afterArt === before + 1, 'art change should preload once, ' + before + ' -> ' + afterArt);
api.update(slot, {
  cur: { id: 1034, name: '吸气长音改名' },
  session: '吹高音6',
  skin: 'light',
  sizeTier: 'lg'
});
assert(imageCount === afterArt, 'text-only change reloaded art ' + imageCount);
assert(slot.titlePath.textContent === '吸气长音改名', slot.titlePath.textContent);
api.update(slot, {
  cur: { id: 1034, name: '吸气长音改名' },
  session: '吹高音6',
  skin: 'light',
  sizeTier: 'lg'
});
assert(imageCount === afterArt, 'identical update reloaded');

var skinSpec = api.resolve({ id: 1034, name: '吸气长音改名' }, '吹高音6', null);
function skinState(skin) {
  return {
    cur: { id: 1034, name: '吸气长音改名' },
    session: '吹高音6',
    skin: skin,
    sizeTier: 'lg',
    spec: skinSpec
  };
}
var kLight = api.artKey(skinState('light'));
var kInk = api.artKey(skinState('ink'));
var kNight = api.artKey(skinState('night'));
var skinImages = imageCount;
var skinSeq = slot.coverSeq;
api.update(slot, skinState('ink'));
api.update(slot, skinState('night'));
assert(
  kLight === kInk && kInk === kNight && imageCount === skinImages && slot.coverSeq === skinSeq,
  'skin switch reloaded artKey ' + kLight + ' / ' + kInk + ' / ' + kNight
    + ' images ' + skinImages + ' -> ' + imageCount
    + ' coverSeq ' + skinSeq + ' -> ' + slot.coverSeq
);

var seqBeforeBack = slot.coverSeq;
var keyBeforeBack = slot.artKey;
api.update(slot, {
  cur: { id: 1034, name: '吸气长音改名' },
  session: '正常长音',
  skin: 'light',
  sizeTier: 'lg'
});
assert(slot.artKey !== keyBeforeBack, 'session change should change artKey');
assert(slot.coverSeq === seqBeforeBack + 1, 'session change should bump coverSeq ' + seqBeforeBack + ' -> ' + slot.coverSeq);
assert(imageCount === afterArt, 'cached cover should not construct a new Image ' + afterArt + ' -> ' + imageCount);
assert(String(slot.artImg.getAttribute('href') || '').indexOf('a.webp') >= 0, 'cached cover should still paint ' + slot.artImg.getAttribute('href'));

sandbox.__DSH_DISC_MANIFEST.byItemSession['1034::坏图'] = {
  art: '/static/badges/thumbs/fail-art.webp', tone: 'light', ink: 'dark', theme: 'ink-wash', accent: '#4ECDC4'
};
api.update(slot, {
  cur: { id: 1034, name: '吸气长音改名' },
  session: '坏图',
  skin: 'light',
  sizeTier: 'lg'
});
assert(slot.faceSvg.getAttribute('data-art-kind') === 'error', 'onerror kind ' + slot.faceSvg.getAttribute('data-art-kind'));
assert(!slot.artImg.getAttribute('href'), 'failed art href should clear');

console.log('SURFACE_OK images=' + imageCount);
"""
    script = script.replace("__PATHS__", json.dumps({
        "manifest": str(ROOT / "src/kid_app/static/practice-dsh-assets/disc/disc-manifest.js"),
        "surface": str(ROOT / "src/kid_app/static/practice-dsh-assets/disc/disc-surface.js"),
    }))
    proc = subprocess.run(
        ["node", "-"],
        input=script,
        text=True,
        capture_output=True,
        cwd=str(ROOT),
        check=False,
    )
    assert proc.returncode == 0, proc.stdout + "\n" + proc.stderr
    assert "SURFACE_OK" in proc.stdout


def test_slot_wires_surface_without_touching_red_lines():
    assert "function readSessionText()" in JS
    assert "function syncDiscSurface(" in JS
    assert "function playSwapDisc(" in JS
    assert "function wireOverlayDisc()" in JS
    assert "function cleanupDisc()" in JS
    assert "function spinResetToZero(" in JS
    assert "refreshSurface: refreshSurface" in JS
    assert "contentLine" not in JS
    assert "querySelector('.dash-session" not in JS
    assert 'querySelector(".dash-session' not in JS
    assert "createLinearGradient" not in JS
    assert "createRadialGradient" not in JS

    measure = _between(JS, "function measure()", "function applyDiscSize()")
    assert "if (insertTl || ejectTl || swapTl) applyClaws();" in measure
    assert "metrics.d = Math.max(120, panelW * 0.8);" in measure

    eject = _between(JS, "function playEject()", "function mapPoint(")
    assert "onComplete: function () { ejectTl = null; }" in eject
    assert "spinBrake(DUR.ejectBrake, function () { spinResetToZero(DUR.eject - DUR.ejectBrake); })" in eject
    assert "spinResetToZero(0);" in eject

    pause = _between(JS, "function playPause(", "function playResume()")
    assert "spinResetToZero" not in pause

    start = _between(JS, "function spinStart(", "function spinBrake(")
    assert start.index("killSpinReset()") < start.index("spinTween")

    reset = _between(JS, "function spinResetToZero(", "function spinStart(")
    assert "norm > 180 ? norm - 360 : norm" in reset
    assert "if (spinResetTween === tween) spinResetTween = null;" in reset

    swap = _between(JS, "function playSwapDisc(", "function bindOverlay(")
    assert "if (swapTl === tl) swapTl = null;" in swap
    assert "duration: 0.11" in swap
    assert "duration: 0.15" in swap
    assert "power2.in" in swap
    assert "power2.out" in swap
    assert "y0 + 22" in swap

    assert "window.addEventListener('pagehide', cleanupDisc);" in JS
    assert "moSkin.disconnect()" in JS
    assert "moSession.disconnect()" in JS
    assert "stageMO.disconnect()" in JS
    assert "stopImmediatePropagation" in JS
    assert "放大查看完整光盘封面" in JS
    assert "uid: 'ov'" in JS
    assert "uid: 'zoom'" in JS
    assert "bay.appendChild(hit);" in JS

    ribbon = JS.index("function sparkRibbon(")
    draw = JS.index("function drawSparks(")
    frame = JS.index("function sparkFrame(")
    contacts = JS.index("function contacts()")
    gauss = JS.index("function gauss()")
    assert ribbon < draw < frame
    assert contacts < gauss < ribbon
    assert "function " not in JS[ribbon + len("function sparkRibbon("):draw]
    assert "function " not in JS[contacts + len("function contacts()"):gauss]

    card_start = DSH.index('<html lang="zh-CN" class="cz-mod-a">')
    card_end = DSH.index("</html>", card_start)
    card = DSH[card_start:card_end]
    manifest_at = card.index("practice-dsh-assets/disc/disc-manifest.js?v={{ dsh_v }}")
    surface_at = card.index("practice-dsh-assets/disc/disc-surface.js?v={{ dsh_v }}")
    slot_at = card.index("practice-dsh-assets/disc/disc-slot.js?v={{ dsh_v }}")
    assert manifest_at < surface_at < slot_at
    assert DSH.count("disc-slot.js") == 1
    sync = _between(DSH, "function syncRunRailCard()", "function openCardOverlay()")
    assert "aFrame?.contentWindow?.__dshDisc?.refreshSurface?.()" in sync
    assert "var DSH_VERSION = 'v3.79';" in DSH
