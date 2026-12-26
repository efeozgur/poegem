/* Ana sayfadaki site geneli arama. Kutu (#search) app.js'indir; ana sayfadayken yazılan buraya gelir.
   Sonuç varken ana sayfanın kartları (#home) gizlenir, kutu boşalınca geri gelir. Veri: /api/search (sitesearch.py). */
(() => {
  const NAMES = () => ({ gem: _('Gem'), unique: _('Unique eşya'), mod: _('Eşya modu'), node: _('Pasif node'), base: _('Taban eşya'),
    craft: _('Craft'), term: _('Sözlük'), guide: _('Rehber') });
  const EXAMPLES = ['maximum life', SITE_LANG === 'en' ? 'freeze' : 'donma', 'spirit', 'headhunter', 'chaos resistance', 'exalted'];
  const fold = s => s.replace(/İ/g, 'i').toLowerCase().replace(/ı/g, 'i').normalize('NFD').replace(/[̀-ͯ]/g, '');
  const host = () => document.getElementById('sitesearch');
  const box = () => document.getElementById('search');
  let only = '', shown = '', timer = 0, call = 0;

  // Eşleşen ilk sözcük işaretlenir; katlama harf sayısını değiştirirse (nadir) düz metin kalır.
  function marked(text, words) {
    const flat = fold(text);
    if (flat.length === text.length) {
      for (const w of words) {
        const i = flat.indexOf(w);
        if (i >= 0) return [text.slice(0, i), el('mark', { textContent: text.slice(i, i + w.length) }), text.slice(i + w.length)];
      }
    }
    return [text];
  }

  function tradeUrl(ids, cat, type) {
    let league = 'Conquerors of Wraeclast';
    try { league = JSON.parse(localStorage.getItem('poegems.league')) || league; } catch { /* varsayılan lig */ }
    return Items.tradeUrl({ prefixes: ids.map(id => ({ trade: [id] })), suffixes: [], cat, type }, league);
  }

  const tradeLink = ids => el('a', { className: 'chip ss-trade', href: tradeUrl(ids), target: '_blank', rel: 'noopener', textContent: _('Ticarette ara') });

  // Eşya türü simgesi: tıklayınca ticaret sitesinde o türde, bu modu taşıyan eşyalar açılır.
  function slotIcon([src, name, cat, type, id]) {
    const img = el('img', { src, alt: name, loading: 'lazy' });
    if (!id) { img.title = name; return img; }
    const text = _('{0}: ticarette ara', name);
    return el('a', { href: tradeUrl([id], cat, type || undefined), target: '_blank', rel: 'noopener', title: text, ariaLabel: text }, img);
  }

  function result(item, cat, words) {
    const params = item.query ? '?' + new URLSearchParams(item.query) : '';
    const node = el(item.url ? 'a' : 'div', { className: 'ss-item' },
      item.img ? el('img', { src: item.img, alt: '', loading: 'lazy' }) : null,
      el('div', {}, el('b', {}, ...marked(item.name, words)), el('small', { textContent: item.sub }),
        ...item.lines.map(line => el('p', {}, ...marked(line, words))),
        item.icons ? el('span', { className: 'ss-slots' }, ...item.icons.map(slotIcon)) : null,
        cat === 'mod' && item.trade ? tradeLink(item.trade) : null));
    if (item.url) node.href = L(item.url) + params;
    return node;
  }

  function paint(data) {
    const names = NAMES();
    const chip = (key, text) => el('button', { type: 'button', className: 'chip' + (only === key ? ' on' : ''), textContent: text,
      ariaPressed: String(only === key), onclick: () => { only = key; load(); } });
    if (!data.total) return host().replaceChildren(el('p', { className: 'ss-none', textContent: _('Sonuç yok.') }));
    host().replaceChildren(
      el('div', { className: 'ss-chips' }, chip('', _('Hepsi {0}', data.total)),
        ...Object.keys(names).filter(k => data.counts[k]).map(k => chip(k, `${names[k]} ${data.counts[k]}`))),
      ...data.groups.flatMap(g => [
        el('h2', {}, names[g.cat], ' ', el('small', { textContent: String(g.total) })),
        el('div', { className: 'ss-grid' }, ...g.items.map(item => result(item, g.cat, data.words))),
        !only && g.total > g.items.length ? el('button', { type: 'button', className: 'chip ss-more', textContent: _('Daha fazla göster ({0})', g.total),
          onclick: () => { only = g.cat; load(); } }) : null,
      ].filter(Boolean)));
  }

  async function load() {
    const q = box().value.trim(), mine = ++call;
    let data;
    try {
      const response = await fetch(`/api/search?lang=${SITE_LANG}&q=${encodeURIComponent(q.slice(0, 100))}${only ? '&cat=' + only : ''}`);
      if (!response.ok) throw new Error(response.status);
      data = await response.json();
    } catch {
      if (mine === call) host().replaceChildren(el('p', { className: 'ss-none', textContent: _('Arama yapılamadı, sayfayı yenile.') }));
      return;
    }
    if (mine !== call || box().value.trim() !== q) return;   // daha yeni bir sorgu var
    paint(data);
  }

  const active = () => box().value.trim().length >= 2;

  /* app.js ana sayfa görünümüne geçince ve kutuya yazıldıkça çağırır. */
  function refresh() {
    const on = active(), q = box().value.trim();
    host().hidden = !on;
    document.getElementById('home').classList.toggle('ss-off', on);
    clearTimeout(timer);
    if (!on) { shown = ''; only = ''; call++; return host().replaceChildren(); }
    if (q === shown && host().childElementCount) return;
    if (q !== shown) only = '';
    shown = q;
    timer = setTimeout(load, 180);
  }

  function examples() {
    return el('div', { className: 'ss-try' }, ...EXAMPLES.map(text => el('button', { type: 'button', textContent: text,
      onclick: () => { box().value = text; refresh(); } })));
  }

  window.SiteSearch = {
    refresh, examples,
    first: () => host().querySelector('a.ss-item'),
    clear: () => { box().value = ''; refresh(); },
  };
})();
