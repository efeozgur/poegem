/* Eşyalar (/esyalar): unique ve taban eşyalar; tür, seviye ve metin süzgeci, mod'lar Türkçe / İngilizce. Veri: /api/catalog. */
(() => {
  // Mod dili seçimi iki sitede ayrı hatırlanır: İngilizce sitede varsayılan EN, Türkçe sitede TR.
  const PAGE = 30, LANG_KEY = SITE_LANG === 'en' ? 'poegems.cataloglang.en' : 'poegems.cataloglang', LEAGUE_KEY = 'poegems.league', DEFAULT_LEAGUE = 'Conquerors of Wraeclast';
  const load = (key, fallback) => { try { return localStorage.getItem(key) || fallback; } catch { return fallback; } };
  const host = () => $('catalog-body');
  const SLOTS = [['', '✨', _('Hepsi')], ['weapon', '⚔', _('Silah')], ['offhand', '🛡', _('Yan el')], ['helmet', '⛑', _('Kask')], ['body', '🦺', _('Gövde zırhı')],
    ['gloves', '🧤', _('Eldiven')], ['boots', '👢', _('Bot')], ['belt', '🎗', _('Kemer')], ['amulet', '📿', _('Kolye')], ['ring', '💍', _('Yüzük')], ['jewel', '💎', _('Mücevher')], ['flask', '🧪', 'Flask']];
  // Özel etki sınıfları (catalogfx.py): eşyanın kendi başına yaptığı şeye göre süzme.
  const EFFECTS = [['creature', '🐾', _('Yanında savaşan yaratık')], ['auto', '⚡', _('Kendiliğinden saldıran')], ['aura', '🌀', _('Çevreni etkileyen')],
    ['event', '🎯', _('Vurunca / öldürünce')], ['skill', '✨', _('Skill veren')], ['explained', '🔮', _('Özel gücü olan')]];
  // Oyun verisinin açıklamadığı satırların notu (kimlikler catalogfx.NOTES'ta).
  const NOTES = { bodach: _('Bodach adlı hayalet yaklaşık 3 saniyede bir belirip yakınındaki düşmanlara saldırır (topluluk bilgisi).') };
  const LEVELS = [[_('Her seviye'), 0, 999], [_('Sv {0}', '1-20'), 0, 20], [_('Sv {0}', '21-45'), 21, 45], [_('Sv {0}', '46+'), 46, 999]];
  const PROPS = [['Armour', 'Armour'], ['Evasion', 'Evasion'], ['EnergyShield', 'Energy Shield'], ['BlockChance', _('Blok şansı %')], ['CritChanceBase', _('Kritik şansı %')], ['AttackRateBase', _('Saniyede saldırı')]];

  let data = null, loading = null;
  let tab = 'uniques', slot = '', effect = '', level = 0, query = '', page = 0, lang = load(LANG_KEY, SITE_LANG === 'en' ? 'en' : 'tr');
  let grid = null, count = null, pager = null;
  let advOpen = false, conditions = [], any = false, order = 'level';   // gelişmiş arama (catalogsearch.js)
  // Sık aranan özellikler: tek tıkla şart olur (sekmede yoksa düğmesi çıkmaz).
  const QUICK = [['# to maximum Life', 'Life'], ['# to maximum Mana', 'Mana'], ['#% to Fire Resistance', _('Ateş direnci')], ['#% to Cold Resistance', _('Soğuk direnci')],
    ['#% to Lightning Resistance', _('Yıldırım direnci')], ['#% increased Movement Speed', _('Hareket hızı')], ['#% increased Rarity of Items found', _('Eşya nadirliği')]];
  const statLists = {};
  const statList = () => statLists[tab] ||= CatalogSearch.catalog(data[tab]);
  // Özelliğin ekranda görünen adı: seçili mod dilinde, sayılar '#'.
  const label = e => (lang === 'en' || !e.tr ? e.key : e.tr.replace(/\(\s*%?\s*-?\d+(?:\.\d+)?\s*-\s*%?\s*-?\d+(?:\.\d+)?\s*\)|\d+(?:\.\d+)?/g, '#'));
  const reset = () => { conditions = []; any = false; order = 'level'; page = 0; };

  const resources = () => loading ||= fetch('/api/catalog').then(r => { if (!r.ok) throw new Error(r.status); return r.json(); }).then(d => {
    for (const kind of ['uniques', 'bases']) {
      // Arama metinleri: ad satırı + her mod (İngilizcesi ve Türkçesi birlikte).
      for (const x of d[kind]) { if (x.skills.some(s => !['Raise Shield', 'Parry'].includes(s.name)) || x.notes.length) x.fx.push('explained');   // temel kalkan hareketleri sayılmaz
        x.head = foldTr(`${x.name} ${x.base || x.type || ''}`); x.rows = x.lines.map((en, i) => foldTr(`${en} ${x.tr?.[i] || ''}`));
        // Verilen skill'in açıklaması ve satır notu da aranır.
        for (const s of x.skills) x.rows.push(foldTr(`${s.name} ${s.en} ${s.tr}`));
        for (const n of x.notes) x.rows.push(foldTr(NOTES[n] || '')); }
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
      const mark = wanted.some(words => hit(item.rows[i], words)) || conditions.some(c => !c.not && CatalogSearch.keys(en).includes(c.key)) ? 'ct-hit' : '';
      if (lang === 'en' || !tr) return el('li', { className: mark, textContent: en });
      // 'both': Türkçe üstte; 'enboth': İngilizce üstte. Alttaki küçük ve soluk yazılır.
      const [main, small] = lang === 'enboth' ? [en, tr] : [tr, en];
      return el('li', { className: mark }, el('span', { textContent: main }), lang === 'tr' ? null : el('span', { className: 'ct-en', textContent: small }));
    });
  }

  // Verdiği skill'in ne yaptığı ve satır notları: kapalı bir şerit, tıklayınca açılır. Açıklama seçili mod dilinde.
  const opened = new Set();          // liste yeniden çizilince açık olanlar açık kalsın
  function explain(item) {
    const pick = (en, tr) => (lang === 'en' || !tr ? [en] : lang === 'tr' ? [tr] : lang === 'enboth' ? [en, tr] : [tr, en]);
    const fold = (id, icon, title, ...body) => el('details', { className: 'ct-fx', open: opened.has(id),
      ontoggle: e => { if (e.target.open) opened.add(id); else opened.delete(id); } },
    el('summary', {}, el('i', { textContent: icon }), el('b', { textContent: title }), el('em', { textContent: _('Ne yapar?') })), el('div', {}, ...body));
    return [
      ...item.skills.map(s => {
        const [main, small] = pick(s.en, s.tr);
        return fold(`${item.name}|${s.name}`, '✨', s.name, el('p', { textContent: main }), small ? el('p', { className: 'ct-en', textContent: small }) : null,
          el('p', { className: 'ct-own', textContent: _('Bu skill eşyayı takınca gelir; ayrıca gem gerekmez.') }),
          el('a', { href: L(`/gem/${s.slug}`), textContent: _('Skill\'in ayrıntıları →') }));
      }),
      ...item.notes.map(n => fold(`${item.name}|${n}`, '👻', 'Bodach', el('p', { textContent: NOTES[n] }))),
    ];
  }

  // Kartın köşesindeki etki rozetleri: tıklayınca o etkiye göre süzer.
  function badges(item) {
    const own = EFFECTS.filter(([id]) => id !== 'explained' && item.fx.includes(id));
    return own.length ? el('div', { className: 'ct-badges' }, ...own.map(([id, icon, name]) => el('button', { type: 'button', textContent: icon, title: name, ariaLabel: name,
      className: effect === id ? 'on' : '', onclick: () => { effect = effect === id ? '' : id; page = 0; draw(); } }))) : null;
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
        el('div', { className: 'bvd-name', lang: 'en', textContent: item.name }),
        el('div', { className: 'bvd-base', textContent: unique ? item.base : item.type }),
        badges(item),
        needs ? el('div', { className: 'ct-needs', textContent: needs }) : null,
        props.length ? el('div', { className: 'ct-props' }, ...props.map(([label, value]) => el('span', {}, el('small', { textContent: label }), el('b', { textContent: value })))) : null,
        item.lines.length ? el('div', { className: 'bvd-panel' }, el('ul', {}, ...lines(item))) : null,
        ...explain(item),
        el('div', { className: 'ct-go' }, unique ? el('a', { className: 'chip', href: L('/mekanik') + '?' + new URLSearchParams({ id: 'unique:' + item.name }), textContent: _('Bununla build keşfet') }) : null, unique && window.Bench && !['flask', 'jewel'].includes(item.slot) ? Bench.sendButton({ item: item.name }) : null, el('a', { className: 'chip', target: '_blank', rel: 'noopener', textContent: _('Ticarette ara'),
          href: Items.uniqueUrl(unique ? item.name : undefined, unique ? item.base : item.name, load(LEAGUE_KEY, DEFAULT_LEAGUE)) }))));
  }

  // Yalnız liste yenilenir: arama kutusunun odağı kaybolmasın.
  function paint() {
    const wanted = terms(), [, low, high] = LEVELS[level];
    const list = data[tab].filter(x => (!slot || x.slot === slot) && (!effect || x.fx.includes(effect)) && x.level >= low && x.level <= high && found(x, wanted)
      && (!conditions.length || CatalogSearch.matches(x.stats ||= CatalogSearch.stats(x.lines), conditions, any)));
    if (order === 'name') list.sort((a, b) => a.name.localeCompare(b.name));
    else if (order !== 'level') list.sort((a, b) => (b.stats?.get(order) ?? -Infinity) - (a.stats?.get(order) ?? -Infinity));
    const pages = Math.max(1, Math.ceil(list.length / PAGE));
    page = Math.min(page, pages - 1);
    count.textContent = pages > 1 ? `${_('{0} eşya', list.length)} · ${_('Sayfa {0} / {1}', page + 1, pages)}` : _('{0} eşya', list.length);
    grid.replaceChildren(...list.slice(page * PAGE, (page + 1) * PAGE).map(card));
    paintPager(pages);
  }

  // Sayfa düğmeleri: ilk, son ve bulunulan sayfanın komşuları; aradaki boşluk "…".
  function paintPager(pages) {
    const go = n => { page = n; paint(); count.scrollIntoView({ block: 'start' }); scrollBy(0, -70); };
    const button = (text, n, label, on = false) => el('button', { type: 'button', className: on ? 'on' : '', textContent: text, ariaLabel: label, title: label,
      disabled: n < 0 || n >= pages, onclick: () => go(n) });
    const wanted = [...new Set([0, page - 2, page - 1, page, page + 1, page + 2, pages - 1])].filter(n => n >= 0 && n < pages).sort((a, b) => a - b);
    const numbers = wanted.flatMap((n, i) => [i && n - wanted[i - 1] > 1 ? el('span', { textContent: '…' }) : null,
      button(String(n + 1), n, _('Sayfa {0} / {1}', n + 1, pages), n === page)]).filter(Boolean);
    pager.hidden = pages < 2;
    pager.replaceChildren(button('‹', page - 1, _('Önceki sayfa')), ...numbers, button('›', page + 1, _('Sonraki sayfa')));
  }
  const change = () => { page = 0; paint(); };

  /* ---------- gelişmiş arama ---------- */
  function advanced() {
    const panel = el('div', { className: 'ct-adv', hidden: !advOpen });
    const add = e => { if (!conditions.some(c => c.key === e.key)) conditions.push({ key: e.key, min: null, not: false, positive: e.positive }); page = 0; build(); paint(); };
    const chip = (text, on, click) => el('button', { type: 'button', className: 'chip' + (on ? ' on' : ''), textContent: text, ariaPressed: String(on), onclick: click });
    function build() {
      const list = statList(), byKey = new Map(list.map(e => [e.key, e]));
      const drop = el('div', { className: 'bv-add-list', hidden: true });
      const input = el('input', { type: 'text', autocomplete: 'off', className: 'box', placeholder: _('+ Özellik ekle (yazarak ara)'), ariaLabel: _('Özellik ekle') });
      const show = () => {
        const words = foldTr(input.value).split(/\s+/).filter(Boolean);
        const hits = list.filter(e => !conditions.some(c => c.key === e.key) && words.every(w => foldTr(`${e.key} ${e.tr}`).includes(w))).slice(0, 60);
        drop.hidden = false;
        drop.replaceChildren(...(hits.length ? hits.map(e => el('button', { type: 'button', onpointerdown: ev => ev.preventDefault(), onclick: () => add(e) },
          el('span', { textContent: label(e) }), el('em', { textContent: ` (${e.count})` }))) : [el('small', { textContent: _('Uyan özellik yok') })]));
      };
      input.oninput = input.onfocus = input.onclick = show;
      const finder = el('div', { className: 'bv-add' }, input, drop);
      finder.addEventListener('focusout', ev => { if (!finder.contains(ev.relatedTarget)) drop.hidden = true; });
      finder.addEventListener('keydown', ev => { if (ev.key === 'Escape') drop.hidden = true; });

      const rows = conditions.map(c => {
        const e = byKey.get(c.key);
        return el('div', { className: 'ct-cond' + (c.not ? ' not' : '') }, el('span', { textContent: label(e) }),
          c.key.includes('#') ? el('input', { type: 'number', value: c.min ?? '', placeholder: 'min', disabled: c.not, ariaLabel: `${_('En az değer')}: ${label(e)}`,
            oninput: ev => { c.min = ev.target.value === '' ? null : Number(ev.target.value); page = 0; paint(); } }) : null,
          chip(c.not ? _('Olmasın') : _('Olsun'), true, () => { c.not = !c.not; if (c.not) c.min = null; page = 0; build(); paint(); }),
          el('button', { type: 'button', className: 'bv-del', textContent: '✕', title: _('Kaldır'), ariaLabel: `${_('Kaldır')}: ${label(e)}`,
            onclick: () => { conditions.splice(conditions.indexOf(c), 1); if (order === c.key) order = 'level'; page = 0; build(); paint(); } }));
      });
      const sortable = conditions.filter(c => !c.not && c.key.includes('#'));
      panel.replaceChildren(...[
        el('div', { className: 'ct-quick' }, el('small', { textContent: _('Sık arananlar:') }), ...QUICK.filter(([k]) => byKey.has(k)).map(([k, name]) => chip(name, conditions.some(c => c.key === k), () => {
          const at = conditions.findIndex(c => c.key === k);
          if (at < 0) return add(byKey.get(k));
          conditions.splice(at, 1); if (order === k) order = 'level'; page = 0; build(); paint();
        }))),
        finder, ...rows,
        conditions.length ? el('div', { className: 'ct-advrow' },
          chip(_('Hepsi olsun'), !any, () => { any = false; page = 0; build(); paint(); }),
          chip(_('En az biri'), any, () => { any = true; page = 0; build(); paint(); }),
          el('label', {}, el('span', { textContent: _('Sırala:') }), el('select', { onchange: ev => { order = ev.target.value; page = 0; paint(); } },
            ...[['level', _('Seviyeye göre')], ['name', _('Ada göre')], ...sortable.map(c => [c.key, _('En yüksek: {0}', label(byKey.get(c.key)))])]
              .map(([v, text]) => el('option', { value: v, textContent: text, selected: v === order })))),
          chip(_('Temizle'), false, () => { reset(); build(); paint(); })) : null,
        el('p', { className: 'sub', textContent: _('Değer, eşyada çıkabilecek en yüksek sayıdır. En az değer boşsa eksi veren mod\'lar sayılmaz.') })].filter(Boolean));
    }
    build();
    const toggle = el('button', { type: 'button', className: 'chip ct-advbtn', textContent: _('⚙ Gelişmiş arama'), ariaExpanded: String(advOpen),
      onclick: () => { advOpen = !advOpen; panel.hidden = !advOpen; toggle.ariaExpanded = String(advOpen); } });
    return [toggle, panel];
  }

  function draw() {
    const pick = (className, items, on, chosen) => el('div', { className }, ...items.map(([value, ...content]) => el('button', { type: 'button', className: value === on ? 'on' : '',
      ariaPressed: String(value === on), onclick: () => { chosen(value); draw(); } }, ...content.map(c => (typeof c === 'string' ? el('span', { textContent: c }) : c)))));
    const search = el('input', { type: 'search', className: 'box', value: query, placeholder: _('Eşya adı ya da mod ara (örn. Astramentis; cold resistance, life)'), ariaLabel: _('Eşya ara'),
      oninput: e => { query = e.target.value; change(); } });
    count = el('p', { className: 'sub' });
    grid = el('div', { className: 'ct-grid' });
    pager = el('nav', { className: 'ct-pager', ariaLabel: _('Sayfalar') });
    host().replaceChildren(
      el('header', { className: 'pl-hero cm-hero' }, el('div', { className: 'pl-herotext' }, el('h1', { className: 'title', textContent: _('EŞYALAR') }),
        el('p', { className: 'sub', textContent: _('Unique eşyalar ve taban eşyalar: ara, süz, ne verdiğine bak.') }))),
      pick('ct-tabs', [['uniques', _('Unique')], ['bases', _('Taban eşyalar')]], tab, v => { if (tab !== v) reset(); tab = v; }),
      pick('ct-slots', SLOTS.map(([k, icon, name]) => [k, el('b', { textContent: icon }), name]), slot, v => { slot = v; page = 0; }),
      el('div', { className: 'ct-effects' }, el('small', { textContent: _('Özel etki:') }), ...EFFECTS.map(([id, icon, name]) => el('button', { type: 'button', className: 'chip' + (effect === id ? ' on' : ''),
        textContent: `${icon} ${name}`, ariaPressed: String(effect === id), onclick: () => { effect = effect === id ? '' : id; page = 0; draw(); } }))),
      el('div', { className: 'ct-lang' }, el('span', { textContent: _('Mod dili:') }),
        pick('', [['tr', 'TR'], ['en', 'EN'], ['both', 'TR + EN'], ['enboth', 'EN + TR']], lang, v => { lang = v; try { localStorage.setItem(LANG_KEY, v); } catch { /* yok say */ } })),
      el('div', { className: 'ct-search' }, search, el('select', { ariaLabel: _('Seviye'), onchange: e => { level = Number(e.target.value); change(); } },
        ...LEVELS.map(([name], i) => el('option', { value: i, textContent: name, selected: i === level })))),
      ...advanced(), count, grid, pager);
    paint();
  }

  /* app.js "/esyalar" rotasında çağırır. */
  window.openCatalog = async () => {
    if (!data) {
      host().replaceChildren(el('p', { className: 'hint', textContent: _('Yükleniyor…') }));
      try { await resources(); } catch { return host().replaceChildren(el('p', { className: 'hint', textContent: _('Veri yüklenemedi, sayfayı yenile.') })); }
    }
    // /esyalar?ara=<ad>: dışarıdan bir eşyaya doğrudan bağlantı; süzgeçler sıfırlanır ki eşya görünsün.
    const wanted = new URLSearchParams(location.search).get('ara');
    if (wanted) { query = wanted; tab = 'uniques'; slot = ''; effect = ''; level = 0; reset(); }
    if (new URLSearchParams(location.search).get('t') === 'bases') tab = 'bases';
    draw();
  };
})();
