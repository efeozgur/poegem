/* Eşyalar (/esyalar): unique ve taban eşyalar; tür, seviye ve metin süzgeci, mod'lar Türkçe / İngilizce. Veri: /api/catalog. */
(() => {
  const PAGE = 30, LANG_KEY = 'poegems.cataloglang', LEAGUE_KEY = 'poegems.league', DEFAULT_LEAGUE = 'Conquerors of Wraeclast';
  const load = (key, fallback) => { try { return localStorage.getItem(key) || fallback; } catch { return fallback; } };
  const host = () => $('catalog-body');
  const SLOTS = [['', '✨', _('Hepsi')], ['weapon', '⚔', _('Silah')], ['offhand', '🛡', _('Yan el')], ['helmet', '⛑', _('Kask')], ['body', '🦺', _('Gövde zırhı')],
    ['gloves', '🧤', _('Eldiven')], ['boots', '👢', _('Bot')], ['belt', '🎗', _('Kemer')], ['amulet', '📿', _('Kolye')], ['ring', '💍', _('Yüzük')], ['jewel', '💎', _('Mücevher')], ['flask', '🧪', 'Flask']];
  const LEVELS = [[_('Her seviye'), 0, 999], [_('Sv {0}', '1-20'), 0, 20], [_('Sv {0}', '21-45'), 21, 45], [_('Sv {0}', '46+'), 46, 999]];
  const PROPS = [['Armour', 'Armour'], ['Evasion', 'Evasion'], ['EnergyShield', 'Energy Shield'], ['BlockChance', _('Blok şansı %')], ['CritChanceBase', _('Kritik şansı %')], ['AttackRateBase', _('Saniyede saldırı')]];

  let data = null, loading = null;
  let tab = 'uniques', slot = '', level = 0, query = '', shown = PAGE, lang = SITE_LANG === 'en' ? 'en' : load(LANG_KEY, 'tr');
  let grid = null, count = null, more = null;

  const resources = () => loading ||= fetch('/api/catalog').then(r => { if (!r.ok) throw new Error(r.status); return r.json(); }).then(d => {
    for (const kind of ['uniques', 'bases']) {
      // Arama metinleri: ad satırı + her mod (İngilizcesi ve Türkçesi birlikte).
      for (const x of d[kind]) { x.head = foldTr(`${x.name} ${x.base || x.type || ''}`); x.rows = x.lines.map((en, i) => foldTr(`${en} ${x.tr?.[i] || ''}`)); }
      d[kind].sort((a, b) => a.level - b.level || a.name.localeCompare(b.name));
    }
    data = d;
  }).catch(e => { loading = null; throw e; });

  // Arama: virgülle ayrılan her parça ayrı bir şart; parçanın kelimeleri aynı satırda (sıra önemsiz) geçmeli.
  const terms = () => foldTr(query).split(',').map(t => t.split(/\s+/).filter(Boolean)).filter(t => t.length);
  const hit = (row, words) => words.every(w => row.includes(w));
  const found = (item, wanted) => wanted.every(words => [item.head, ...item.rows].some(row => hit(row, words)));

  function lines(item) {
    const wanted = terms();
    return item.lines.map((en, i) => {
      const tr = item.tr?.[i];
      const mark = wanted.some(words => hit(item.rows[i], words)) ? 'ct-hit' : '';
      if (lang === 'en' || !tr) return el('li', { className: mark, textContent: en });
      // 'both': Türkçe üstte; 'enboth': İngilizce üstte. Alttaki küçük ve soluk yazılır.
      const [main, small] = lang === 'enboth' ? [en, tr] : [tr, en];
      return el('li', { className: mark }, el('span', { textContent: main }), lang === 'tr' ? null : el('span', { className: 'ct-en', textContent: small }));
    });
  }

  function card(item) {
    const unique = tab === 'uniques';
    const v = item.values || {};
    const props = [v.PhysicalMin !== undefined ? [_('Fiziksel hasar'), `${v.PhysicalMin}-${v.PhysicalMax}`] : null,
      ...PROPS.filter(([k]) => v[k]).map(([k, label]) => [label, v[k]])].filter(Boolean);
    const needs = [item.req?.str ? `${item.req.str} Str` : '', item.req?.dex ? `${item.req.dex} Dex` : '', item.req?.int ? `${item.req.int} Int` : ''].filter(Boolean).join(' · ');
    return el('article', { className: `bv-detail ct-card r-${unique ? 'unique' : 'normal'}` },
      el('i', { className: 'bvd-corner tl' }), el('i', { className: 'bvd-corner tr' }), el('i', { className: 'bvd-corner bl' }), el('i', { className: 'bvd-corner br' }),
      el('div', { className: 'bvd-shade' }),
      el('div', { className: 'bvd-in' },
        el('div', { className: 'bvd-ribbon', textContent: item.level ? _('Sv {0}', item.level) : _('Her seviye') }),
        el('div', { className: 'bvd-art' }, item.img ? el('img', { src: item.img, alt: '', loading: 'lazy' }) : el('span', { className: 'ct-glyph', textContent: '💎' })),
        el('div', { className: 'bvd-name', textContent: item.name }),
        el('div', { className: 'bvd-base', textContent: unique ? item.base : item.type }),
        needs ? el('div', { className: 'ct-needs', textContent: needs }) : null,
        props.length ? el('div', { className: 'ct-props' }, ...props.map(([label, value]) => el('span', {}, el('small', { textContent: label }), el('b', { textContent: value })))) : null,
        item.lines.length ? el('div', { className: 'bvd-panel' }, el('ul', {}, ...lines(item))) : null,
        el('div', { className: 'ct-go' }, el('a', { className: 'chip', target: '_blank', rel: 'noopener', textContent: _('Ticarette ara'),
          href: Items.uniqueUrl(unique ? item.name : undefined, unique ? item.base : item.name, load(LEAGUE_KEY, DEFAULT_LEAGUE)) }))));
  }

  // Yalnız liste yenilenir: arama kutusunun odağı kaybolmasın.
  function paint() {
    const wanted = terms(), [, low, high] = LEVELS[level];
    const list = data[tab].filter(x => (!slot || x.slot === slot) && x.level >= low && x.level <= high && found(x, wanted));
    count.textContent = _('{0} eşya', list.length);
    grid.replaceChildren(...list.slice(0, shown).map(card));
    more.hidden = list.length <= shown;
  }
  const change = () => { shown = PAGE; paint(); };

  function draw() {
    const pick = (className, items, on, chosen) => el('div', { className }, ...items.map(([value, ...content]) => el('button', { type: 'button', className: value === on ? 'on' : '',
      ariaPressed: String(value === on), onclick: () => { chosen(value); draw(); } }, ...content.map(c => (typeof c === 'string' ? el('span', { textContent: c }) : c)))));
    const search = el('input', { type: 'search', className: 'box', value: query, placeholder: _('Modda geçen kelimeler; virgülle birden çok şart (örn. cold resistance, life)'), ariaLabel: _('Eşya ara'),
      oninput: e => { query = e.target.value; change(); } });
    count = el('p', { className: 'sub' });
    grid = el('div', { className: 'ct-grid' });
    more = el('button', { type: 'button', className: 'chip primary ct-more', textContent: _('Daha fazla göster'), onclick: () => { shown += PAGE; paint(); } });
    host().replaceChildren(
      el('header', { className: 'pl-hero cm-hero' }, el('div', { className: 'pl-herotext' }, el('h1', { className: 'title', textContent: _('EŞYALAR') }),
        el('p', { className: 'sub', textContent: _('Unique eşyalar ve taban eşyalar: ara, süz, ne verdiğine bak.') }))),
      pick('ct-tabs', [['uniques', _('Unique')], ['bases', _('Taban eşyalar')]], tab, v => { tab = v; shown = PAGE; }),
      pick('ct-slots', SLOTS.map(([k, icon, name]) => [k, el('b', { textContent: icon }), name]), slot, v => { slot = v; shown = PAGE; }),
      ...(SITE_LANG === 'en' ? [] : [el('div', { className: 'ct-lang' }, el('span', { textContent: _('Mod dili:') }),
        pick('', [['tr', 'TR'], ['en', 'EN'], ['both', 'TR + EN'], ['enboth', 'EN + TR']], lang, v => { lang = v; try { localStorage.setItem(LANG_KEY, v); } catch { /* yok say */ } }))]),
      el('div', { className: 'ct-search' }, search, el('select', { ariaLabel: _('Seviye'), onchange: e => { level = Number(e.target.value); change(); } },
        ...LEVELS.map(([name], i) => el('option', { value: i, textContent: name, selected: i === level })))),
      count, grid, more);
    paint();
  }

  /* app.js "/esyalar" rotasında çağırır. */
  window.openCatalog = async () => {
    if (!data) {
      host().replaceChildren(el('p', { className: 'hint', textContent: _('Yükleniyor…') }));
      try { await resources(); } catch { return host().replaceChildren(el('p', { className: 'hint', textContent: _('Veri yüklenemedi, sayfayı yenile.') })); }
    }
    draw();
  };
})();
