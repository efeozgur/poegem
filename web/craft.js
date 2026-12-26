/* Craft rehberi (/craft): temel bilgiler, adım adım yollar, craft eşyalarının tamamı, desecrated mod'lar ve sözlük.
   Veri: /api/craft (tools/build_craft.py); anlatım metinleri web/crafttext.json (TR / EN). */
(() => {
  const host = () => $('craft-body');
  const GROUPS = [['', _('Hepsi')], ['orb', _('Orb\'lar')], ['essence', 'Essence'], ['omen', 'Omen'], ['abyss', _('Abyss kemikleri')], ['catalyst', 'Catalyst'],
    ['delirium', 'Delirium'], ['rune', 'Rune'], ['soulcore', 'Soul Core'], ['idol', 'Idol'], ['augment', _('Diğer yuva eşyaları')], ['vaal', 'Vaal'], ['forge', 'Forgemark'], ['verisium', 'Alloy / Verisium'], ['flux', 'Flux']];
  const TABS = [['basics', _('Temel bilgiler')], ['paths', _('Adım adım yollar')], ['items', _('Tüm eşyalar')], ['desecrated', _('Desecrated mod\'lar')], ['glossary', _('Sözlük')]];
  // Veri dosyalarındaki slot adları -> ekranda görünen ad
  const SLOT = { 'one hand weapon': _('Tek el silah'), 'two hand weapon': _('Çift el silah'), weapon: _('Silah'), 'martial weapon': _('Dövüş silahı'), 'caster weapon': _('Büyü silahı'),
    armour: _('Zırh'), 'body armour': _('Gövde zırhı'), body_armour: _('Gövde zırhı'), helmet: _('Kask'), gloves: _('Eldiven'), boots: _('Bot'), belt: _('Kemer'), ring: _('Yüzük'), amulet: _('Kolye'),
    jewellery: _('Takı'), shield: _('Kalkan'), ruby: 'Ruby', sapphire: 'Sapphire', emerald: 'Emerald', diamond: 'Diamond', strjewel: 'Ruby', dexjewel: 'Emerald', intjewel: 'Sapphire' };
  const slotName = s => SLOT[s.toLowerCase()] || s.replace(/_/g, ' ').replace(/\b\w/g, c => c.toUpperCase());

  let data = null, texts = null, loading = null;
  // Mod dili: Eşyalar sayfasıyla aynı seçim (İngilizce sitede varsayılan EN, Türkçe sitede TR).
  const LANG_KEY = SITE_LANG === 'en' ? 'poegems.cataloglang.en' : 'poegems.cataloglang';
  const saved = () => { try { return localStorage.getItem(LANG_KEY); } catch { return null; } };
  let lang = SITE_LANG === 'en' ? 'en' : 'tr';
  let tab = 'items', group = '', query = '', lich = '', where = '', page = 0;

  // Yuvaya takılanlar veride tek grup; adına göre üçe ayrılır, kalanlar "diğer"de durur.
  const socketGroup = name => (/\bIdol\b/.test(name) ? 'idol' : /\bSoul Core\b/.test(name) ? 'soulcore' : /\bRune\b/.test(name) ? 'rune' : 'augment');
  const PAGE = 30;

  const resources = () => loading ||= Promise.all([fetch('/api/craft').then(r => { if (!r.ok) throw new Error(r.status); return r.json(); }), fetch('/crafttext.json').then(r => r.json())])
    .then(([d, t]) => {
      texts = t[SITE_LANG] || t.tr;
      for (const i of d.items) if (i.group === 'augment') i.group = socketGroup(i.name);
      for (const i of d.items) i.find = foldTr([i.name, ...i.text, ...(i.tr || []), ...i.details.flatMap(x => [...x.slots.map(slotName), ...x.lines, ...(x.tr || [])])].join(' '));
      for (const m of d.desecrated) m.find = foldTr([...m.lines, ...(m.tr || []), m.lich].join(' '));
      data = d;
    }).catch(e => { loading = null; throw e; });

  // Seçili mod diline göre satır: tek dil ya da biri üstte, öteki altında küçük.
  function line(en, tr) {
    const [main, small] = lang === 'en' || !tr ? [en] : lang === 'tr' ? [tr] : lang === 'enboth' ? [en, tr] : [tr, en];
    return [el('span', { textContent: main }), small ? el('small', { className: 'cr-en', textContent: small }) : null].filter(Boolean);
  }
  const langBar = () => el('div', { className: 'ct-lang' }, el('span', { textContent: _('Mod dili:') }),
    el('div', {}, ...[['tr', 'TR'], ['en', 'EN'], ['both', 'TR + EN'], ['enboth', 'EN + TR']].map(([v, name]) => el('button', { type: 'button', className: lang === v ? 'on' : '', textContent: name,
      ariaPressed: String(lang === v), onclick: () => { lang = v; try { localStorage.setItem(LANG_KEY, v); } catch { /* yok say */ } draw(); } }))));
  const words = () => foldTr(query).split(/\s+/).filter(Boolean);
  const matches = find => words().every(w => find.includes(w));
  const byName = name => data.items.find(i => i.name === name);
  const picture = (item, cls = '') => (item?.img ? el('img', { className: cls, src: `/icons/craft/${item.img}`, alt: '', loading: 'lazy' }) : el('i', { className: 'cr-noimg ' + cls }));

  function itemCard(i, open = !!words().length) {
    const details = i.details.length ? el('details', { className: 'cr-more', open }, el('summary', { textContent: i.group === 'delirium' ? _('Jewel\'da ne verir?') : _('Neye ne verir?') }),
      ...i.details.map(d => el('div', { className: 'cr-detail' }, el('b', { textContent: d.slots.map(slotName).join(', ') }), ...d.lines.map((en, n) => el('p', {}, ...line(en, d.tr?.[n])))))) : null;
    return el('article', { className: 'cr-card' }, picture(i), el('div', {}, el('b', { textContent: i.name, lang: 'en' }),
      ...i.text.map((en, n) => el('p', {}, ...line(en, i.tr?.[n]))),
      i.community ? el('em', { className: 'cr-community', textContent: _('Mod listesi topluluk kaynağından') }) : null, details));
  }

  // Açılıp kapanan satır: başlıkta yalnız resim ve ad; basınca açıklaması altında açılır. Açık olanlar yeniden çizimde açık kalır.
  const opened = new Set();
  function expander(id, item, rowClass, body) {
    const mark = el('em'), panel = el('div', { className: 'cr-open' });
    const row = el('button', { type: 'button', className: rowClass, onclick: () => {
      const was = opened.has(id);
      if (floating(id)) closeFloating();       // alttakilerin üstüne çıkan panellerden yalnız biri açık durur
      if (was) opened.delete(id); else opened.add(id);
      paint();
    } }, picture(item, 'cr-step'), body, mark);
    const paint = () => {
      const on = opened.has(id);
      row.ariaExpanded = String(on);
      mark.textContent = on ? '▴' : '▾';
      panel.hidden = !on;
      if (on && !panel.firstChild) panel.append(itemCard(item, true));
    };
    paint();
    if (floating(id)) painters.set(id, paint);
    return [row, panel];
  }
  // "Tüm eşyalar" listesindeki paneller yüzer: dışarı tıklayınca ya da Esc ile kapanır.
  const painters = new Map();
  const floating = id => id.startsWith('item:');
  function closeFloating() {
    for (const id of [...opened].filter(floating)) { opened.delete(id); painters.get(id)?.(); }
  }
  addEventListener('click', e => { if (!e.target.closest?.('.cr-item')) closeFloating(); });
  addEventListener('keydown', e => { if (e.key === 'Escape') closeFloating(); });
  const itemRow = i => el('article', { className: 'cr-item' }, ...expander(`item:${i.name}`, i, 'cr-row', el('div', {}, el('b', { textContent: i.name, lang: 'en' }))));

  function itemsTab() {
    const list = el('div', { className: 'cr-grid' }), count = el('p', { className: 'sub' });
    const pager = el('nav', { className: 'ct-pager', ariaLabel: _('Sayfalar') });
    const paint = () => {
      closeFloating();
      const found = data.items.filter(i => (!group || i.group === group) && matches(i.find));
      const pages = Math.ceil(found.length / PAGE);
      page = Math.max(0, Math.min(page, pages - 1));
      count.textContent = _('{0} eşya', found.length);
      list.replaceChildren(...found.slice(page * PAGE, (page + 1) * PAGE).map(itemRow));
      paintPager(pager, pages, n => { page = n; paint(); count.scrollIntoView({ block: 'start' }); scrollBy(0, -70); });
    };
    const search = el('input', { type: 'search', className: 'box', value: query, placeholder: _('Ara: ne yapmak istiyorsun? (örn. prefix, yıldırım, direnç, yuva)'), ariaLabel: _('Craft eşyası ara'),
      oninput: e => { query = e.target.value; page = 0; paint(); } });
    const chips = el('div', { className: 'cr-chips' }, ...GROUPS.map(([id, name]) => el('button', { type: 'button', className: 'chip' + (group === id ? ' on' : ''), textContent: name,
      ariaPressed: String(group === id), onclick: () => { group = id; page = 0; draw(); } })));
    paint();
    return [chips, search, count, list, pager];
  }

  // Sayfa düğmeleri (Eşyalar sayfasındaki gibi): ilk, son ve bulunulan sayfanın komşuları; aradaki boşluk "…".
  function paintPager(pager, pages, go) {
    const button = (text, n, label, on = false) => el('button', { type: 'button', className: on ? 'on' : '', textContent: text, ariaLabel: label, title: label,
      disabled: n < 0 || n >= pages, onclick: () => go(n) });
    const wanted = [...new Set([0, page - 2, page - 1, page, page + 1, page + 2, pages - 1])].filter(n => n >= 0 && n < pages).sort((a, b) => a - b);
    const numbers = wanted.flatMap((n, k) => [k && n - wanted[k - 1] > 1 ? el('span', { textContent: '…' }) : null, button(String(n + 1), n, _('Sayfa {0}', n + 1), n === page)]).filter(Boolean);
    pager.hidden = pages < 2;
    pager.replaceChildren(button('‹', page - 1, _('Önceki sayfa')), ...numbers, button('›', page + 1, _('Sonraki sayfa')));
  }

  function desecratedTab() {
    const list = el('div', { className: 'cr-mods' }), count = el('p', { className: 'sub' });
    const slots = [...new Set(data.desecrated.flatMap(m => m.slots.map(slotName)))].sort((a, b) => a.localeCompare(b, SITE_LANG));
    const paint = () => {
      const found = data.desecrated.filter(m => (!lich || m.lich === lich) && (!where || m.slots.map(slotName).includes(where)) && matches(m.find));
      count.textContent = _('{0} mod', found.length);
      list.replaceChildren(...found.map(m => el('div', { className: 'cr-mod' }, el('div', {}, ...m.lines.map((en, n) => el('p', {}, ...line(en, m.tr?.[n])))),
        el('div', { className: 'cr-tags' }, m.lich ? el('b', { textContent: m.lich }) : null, m.kind ? el('span', { textContent: m.kind }) : null, el('span', { textContent: m.slots.map(slotName).join(', ') })))));
    };
    const select = (label, value, options, set) => el('select', { ariaLabel: label, onchange: e => { set(e.target.value); paint(); } },
      ...[['', label], ...options.map(o => [o, o])].map(([v, t]) => el('option', { value: v, textContent: t, selected: v === value })));
    const search = el('input', { type: 'search', className: 'box', value: query, placeholder: _('Mod ara (örn. spirit, direnç, hız)'), ariaLabel: _('Mod ara'), oninput: e => { query = e.target.value; paint(); } });
    paint();
    return [el('p', { className: 'sub', textContent: _('Bu mod\'lar yalnızca Abyss kemikleriyle desecrate ederek gelir; Well of Souls\'ta 3 seçenekten biri seçilir.') }),
      el('div', { className: 'cr-filters' }, select(_('Her eşya'), where, slots, v => { where = v; }), select(_('Her efendi'), lich, ['Amanamu', 'Kurgal', 'Ulaman'], v => { lich = v; }), search), count, list];
  }

  const basicsTab = () => [el('div', { className: 'cr-basics' }, ...texts.basics.map(b => el('section', {}, el('h3', { textContent: b.title }), el('ul', {}, ...b.body.map(t => el('li', { textContent: t }))))))];
  // Yoldaki eşyanın açıklaması da satırın altında açılır.
  const pathsTab = () => texts.paths.map((p, k) => el('section', { className: 'cr-path' }, el('h3', { textContent: p.title }), el('p', { className: 'sub', textContent: p.note }),
    el('ol', {}, ...p.steps.map((s, n) => {
      const item = s.item ? byName(s.item) : null;
      const body = el('div', {}, s.item ? el('b', { textContent: s.item }) : null, el('p', { textContent: s.text }));
      return el('li', {}, ...(item ? expander(`${k}.${n}`, item, 'cr-row', body) : [el('div', { className: 'cr-row plain' }, picture(item, 'cr-step'), body)]));
    }))));
  const glossaryTab = () => [el('dl', { className: 'cr-glossary' }, ...texts.glossary.flatMap(([term, text]) => [el('dt', { textContent: term }), el('dd', { textContent: text })]))];

  function draw() {
    const body = { basics: basicsTab, paths: pathsTab, items: itemsTab, desecrated: desecratedTab, glossary: glossaryTab }[tab]();
    host().replaceChildren(...[
      el('header', { className: 'pl-hero cm-hero' }, el('div', { className: 'pl-herotext' }, el('h1', { className: 'title', textContent: _('CRAFT REHBERİ') }),
        el('p', { className: 'sub', textContent: _('Orb, essence, omen ve diğerleri ne işe yarar; bir eşya nasıl yapılır.') }))),
      el('div', { className: 'cr-tabs' }, ...TABS.map(([id, name]) => el('button', { type: 'button', className: tab === id ? 'on' : '', textContent: name, ariaPressed: String(tab === id),
        onclick: () => { tab = id; query = ''; page = 0; draw(); } }))),
      ['paths', 'items', 'desecrated'].includes(tab) ? langBar() : null,
      ...body,
      el('p', { className: 'cr-note', textContent: _('Eşya açıklamaları ve mod\'lar oyun verisindendir. "Topluluk verisi" yazan kurallar oyunda doğrulanmamıştır; yama ile değişebilir.') })].filter(Boolean));
  }

  /* app.js "/craft" rotasında çağırır. */
  window.openCraft = async () => {
    lang = saved() || lang;
    if (!data) {
      host().replaceChildren(el('p', { className: 'hint', textContent: _('Yükleniyor…') }));
      try { await resources(); } catch { return host().replaceChildren(el('p', { className: 'hint', textContent: _('Veri yüklenemedi, sayfayı yenile.') })); }
    }
    // /craft?ara=<ad>: aramadan bir craft eşyasına doğrudan bağlantı.
    const wanted = new URLSearchParams(location.search).get('ara');
    if (wanted) { tab = 'items'; group = ''; query = wanted; page = 0; }
    draw();
  };
})();
