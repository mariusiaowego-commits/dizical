/* 同步 CD 贴皮注册表。禁止 fetch(manifest.json)。
   art 为绝对路径时原样使用；否则拼到 base 后（covers/ 相对文件名）。
   封面均为 hermes image_gen 原创生成（sprint 26123101 v2），Prompt 严禁内嵌文字——
   曲名/环节/编号等可读文字 100% 由前端 SVG 渲染。 */
(function (root) {
  root.__DSH_DISC_MANIFEST = {
    base: '/static/practice-dsh-assets/disc/covers/',
    byItemSession: {
      /* 1034 吸气长音 · A 线（黑白线稿 + 颗粒渐变场） */
      '1034::八度练习': { art: '1034_octave_v2.webp', tone: 'light', ink: 'dark', theme: 'studio-mono', accent: '#5FA8D3' },
      '1034::正常长音练习': { art: '1034_longtone_v2.webp', tone: 'light', ink: 'dark', theme: 'studio-mono', accent: '#18A0D8' },
      '1034::吹高音6': { art: '1034_high6_v2.webp', tone: 'light', ink: 'dark', theme: 'hall-gold', accent: '#FF6B35' },
      /* 1343 单吐tuku · B 线（限色印刷） */
      '1343::tu': { art: '1343_tu_v2.webp', tone: 'mid', ink: 'dark', theme: 'playful-pop', accent: '#1D4ED8' },
      '1343::ku': { art: '1343_ku_v2.webp', tone: 'mid', ink: 'dark', theme: 'studio-mono', accent: '#141619' },
      /* 1352 春耕曲 · A/B 混线 */
      '1352::第1段': { art: '1352_seg1_v2.webp', tone: 'mid', ink: 'dark', theme: 'botanical', accent: '#C84B31' },
      '1352::第3段前2天': { art: '1352_seg3_a_v2.webp', tone: 'mid', ink: 'dark', theme: 'studio-mono', accent: '#93B7D5' },
      '1352::第3段中间2天': { art: '1352_seg3_b_v2.webp', tone: 'mid', ink: 'dark', theme: 'playful-pop', accent: '#1E40AF' },
      '1352::第3段后2天': { art: '1352_seg3_c_v2.webp', tone: 'mid', ink: 'dark', theme: 'hall-gold', accent: '#B8422B' },
      '1352::自由乐段': { art: '1352_free_v2.webp', tone: 'light', ink: 'dark', theme: 'ink-wash', accent: '#52B788' },
      '1352::第4段前3天': { art: '1352_seg4_a_v2.webp', tone: 'mid', ink: 'dark', theme: 'botanical', accent: '#4F8A3D' },
      '1352::第4段后3天': { art: '1352_seg4_b_v2.webp', tone: 'dark', ink: 'light', theme: 'hall-gold', accent: '#F6C945' }
    },
    byItem: {
      '1034': { art: '1034_longtone_v2.webp', tone: 'light', ink: 'dark', theme: 'studio-mono', accent: '#18A0D8' },
      '1343': { art: '1343_tu_v2.webp', tone: 'mid', ink: 'dark', theme: 'playful-pop', accent: '#1D4ED8' },
      '1352': { art: '1352_seg1_v2.webp', tone: 'mid', ink: 'dark', theme: 'botanical', accent: '#C84B31' }
    },
    itemAliases: {
      '吸气长音': '1034',
      '单吐tuku': '1343',
      '春耕曲': '1352',
      '茉莉花': '1032'
    },
    byCategory: {
      '基本功': { theme: 'studio-mono', accent: '#18A0D8', ring2: '#D4AF37' },
      '曲子': { theme: 'botanical', accent: '#C84B31', ring2: '#D4AF37' },
      '曲目': { theme: 'botanical', accent: '#C84B31', ring2: '#D4AF37' },
      '练习曲': { theme: 'playful-pop', accent: '#1D4ED8', ring2: '#2C3E50' }
    },
    empty: { art: null, artKind: 'empty', tone: 'light', ink: 'dark', theme: 'studio-mono', accent: '#D4AF37' },
    default: { art: null, artKind: 'proc', tone: 'light', ink: 'dark', theme: 'studio-mono', accent: '#FF6B6B' }
  };
})(typeof window !== 'undefined' ? window : globalThis);
