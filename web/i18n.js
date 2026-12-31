/* Site dili (TR / EN). Dil adrestir: /en ile başlayan yollar İngilizce, diğerleri Türkçe (i18n.py ile aynı eşleme).
   _('Türkçe kaynak {0}', arg): Türkçede kaynağı, İngilizcede EN sözlüğündeki karşılığını verir (EN: /en.js = web/en.json, yalnız /en sayfalarında yüklenir).
   _p(n, kaynak): çoğul; İngilizce değer 'tek|çoğul' biçimindedir. Karşılığı yoksa kaynak gösterilir ve konsola i18n:missing yazılır.
   Varsayılan dil İngilizce: seçim yapmamış ziyaretçi Türkçe adreslerden /en/'e geçer (bkz. aşağıda). L(yol): iç yolu (rota anahtarı Türkçe: /gemler) mevcut dilin adresine çevirir; stripLang() tersi. Dil değiştirme normal bağlantıdır (tam yükleme). */
(() => {
  const ROUTE_EN = { gemler: 'gems', agac: 'tree', kurulum: 'setup', sinerji: 'synergy', sozluk: 'glossary', rehber: 'guide', karsilastir: 'compare', esyalar: 'items', tetikleme: 'triggers', mekanik: 'mechanics', kombo: 'combos', cozumle: 'build-decoder', atolye: 'build-workshop', yenilikler: 'news', buildlerim: 'my-builds', hesaplayici: 'calculator', deneme: 'test-arena' };
  const ROUTE_TR = Object.fromEntries(Object.entries(ROUTE_EN).map(([k, v]) => [v, k]));
  const SAME = new Set(['build', 'instill', 'workshop', 'craft', 'gem', 'b']);
  const KEY = 'poegems.site';
  const isEn = path => path === '/en' || path.startsWith('/en/');
  const SITE_LANG = isEn(location.pathname) ? 'en' : 'tr';

  // '/en/gems/x' -> '/gemler/x'; Türkçe yol olduğu gibi; /en altında bilinmeyen ilk parça -> null
  function stripLang(path) {
    if (!isEn(path)) return path;
    const rest = path.slice(3).replace(/^\/+|\/+$/g, '');
    if (!rest) return '/';
    const [head, ...tail] = rest.split('/');
    const tr = ROUTE_TR[head] || (SAME.has(head) ? head : null);
    return tr ? '/' + [tr, ...tail].join('/') : null;
  }
  function toLang(path, lang) {
    if (lang !== 'en') return path;
    if (path === '/') return '/en/';
    const [head, ...tail] = path.slice(1).split('/');
    return '/en/' + [ROUTE_EN[head] || head, ...tail].join('/');
  }
  // Sorgu ve # korunur; zaten dilli yol bozulmaz.
  const L = (path, lang = SITE_LANG) => {
    const [, p, rest] = /^([^?#]*)(.*)$/.exec(path);
    return toLang(stripLang(p) ?? p, lang) + rest;
  };

  const missing = new Set();
  function lookup(source) {
    if (SITE_LANG !== 'en') return source;
    const hit = globalThis.EN?.[source];
    if (hit !== undefined) return hit;
    if (!missing.has(source)) { missing.add(source); console.warn('i18n:missing', source); }
    return source;
  }
  const fill = (text, args) => args.length ? text.replace(/\{(\d+)\}/g, (m, i) => args[+i] ?? m) : text;
  const _ = (source, ...args) => fill(lookup(source), args);
  const _p = (n, source, ...args) => {
    const text = lookup(source), parts = SITE_LANG === 'en' ? text.split('|') : [text];
    return fill(parts.length > 1 ? (n === 1 ? parts[0] : parts[1]) : text, args.length ? args : [n]);
  };

  // Menüdeki TR | EN bağlantıları: aynı sayfanın öteki dildeki adresi. Rehberde eşdeğer sayfa guide.js'in verdiği window.guideAlt'tan gelir.
  function updateLangLinks() {
    const p = stripLang(location.pathname);
    if (p === null) return;
    const alt = window.guideAlt;
    if (p.startsWith('/rehber/') && !alt) return;          // sunucu doğru bağlantıyı yazdı, rehber yüklenince güncellenir
    for (const code of ['tr', 'en']) {
      const a = document.getElementById('lang-' + code);
      if (!a) continue;
      const target = p.startsWith('/rehber/') && alt ? '/rehber/' + (alt[code] || '') : p;
      a.href = toLang(target.replace(/\/$/, '') || '/', code) + location.search + location.hash;
      a.classList.toggle('on', code === SITE_LANG);
    }
  }

  // Varsayılan dil İngilizcedir. Hiç seçim yapmamış (kayıt yok) ziyaretçi bir Türkçe adrese gelirse İngilizce karşılığına geçer; "TR" düğmesine
  // basan kişinin seçimi 'tr' diye hatırlanır ve bir daha yönlendirilmez. Arama motoru botları yönlendirilmez (Türkçe sayfalar Türkçe kalsın).
  let saved = '';
  try { saved = localStorage.getItem(KEY) || ''; } catch { /* kapalı olabilir */ }
  const isBot = /bot|crawl|spider|slurp/i.test(navigator.userAgent || '');
  if (SITE_LANG === 'tr' && saved !== 'tr' && !isBot && stripLang(location.pathname) !== null) {
    location.replace(toLang(location.pathname.replace(/\/$/, '') || '/', 'en') + location.search + location.hash);
  }
  document.addEventListener('click', e => {
    const a = e.target.closest?.('#lang-tr, #lang-en');
    if (a) try { localStorage.setItem(KEY, a.hreflang); } catch { /* kalıcı olmasa da çalışır */ }
  });

  // Tarayıcı dili Türkçe ve hiç seçim yapılmamışsa, İngilizce sayfada kapatılabilir tek satırlık Türkçe öneri (yönlendirme yok).
  if (SITE_LANG === 'en' && !saved && (navigator.language || '').toLowerCase().startsWith('tr') && !sessionStorage.getItem('poegems.suggest')) {
    document.addEventListener('DOMContentLoaded', () => {
      const bar = document.createElement('div');
      bar.id = 'langbar';
      const link = document.createElement('a');
      link.textContent = 'Bu siteyi Türkçe görüntüle';
      link.href = toLang(stripLang(location.pathname) || '/', 'tr');
      link.hreflang = 'tr';
      link.onclick = () => { try { localStorage.setItem(KEY, 'tr'); } catch { /* */ } };
      const close = document.createElement('button');
      close.textContent = '✕';
      close.setAttribute('aria-label', 'Kapat');
      close.onclick = () => { bar.remove(); try { sessionStorage.setItem('poegems.suggest', '1'); } catch { /* */ } };
      bar.append(link, close);
      document.body.prepend(bar);
    });
  }

  Object.assign(window, { SITE_LANG, stripLang, toLang, L, _, _p, updateLangLinks, i18nMissing: missing });
  document.documentElement.lang = SITE_LANG;
  document.addEventListener('DOMContentLoaded', updateLangLinks);
})();
