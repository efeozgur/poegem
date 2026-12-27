/* Site geneli arama: ana sayfadaki kutu (#search; sonuç varken #home gizlenir) ve her sayfadan açılan pencere (openDialog; üst menüdeki Ara, / ya da Ctrl+K).
   İkisi de aynı make() ile kurulur. Veri: /api/search (sitesearch.py). */
(() => {
  const NAMES = () => ({ gem: _('Gem'), unique: _('Unique eşya'), mod: _('Eşya modu'), node: _('Pasif node'), base: _('Taban eşya'),
    craft: _('Craft'), term: _('Sözlük'), guide: _('Rehber') });
  const EXAMPLES = ['maximum life', SITE_LANG === 'en' ? 'freeze' : 'donma', 'spirit', 'headhunter', 'chaos resistance', 'exalted'];
  const fold = s => s.replace(/İ/g, 'i').toLowerCase().replace(/ı/g, 'i').normalize('NFD').replace(/[̀-ͯ]/g, '');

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

  function make({ host, box, toggle, keep = false }) {
    let only = '', shown = '', timer = 0, call = 0;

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
      toggle(on);
      clearTimeout(timer);
      if (!on) { shown = ''; if (!keep) only = ''; call++; return host().replaceChildren(); }
      if (q === shown && host().childElementCount) return;
      if (shown && q !== shown && !keep) only = '';
      shown = q;
      timer = setTimeout(load, 180);
    }
    return { refresh, first: () => host().querySelector('a.ss-item'), choose: cat => { only = cat; }, clear: () => { box().value = ''; refresh(); } };
  }

  const page = make({ host: () => document.getElementById('sitesearch'), box: () => document.getElementById('search'), toggle: on => document.getElementById('home').classList.toggle('ss-off', on) });

  /* Arama penceresi. cat verilirse yalnız o türde arar ('mod': eşya modları). */
  function openDialog(cat = '') {
    const names = NAMES(), field = el('input', { type: 'search', autocomplete: 'off', placeholder: cat ? _('{0} içinde ara…', names[cat]) : _('Gem, unique eşya, mod, pasif node, terim…'), ariaLabel: _('Sitede ara') });
    const list = el('div', { className: 'ds-found' }), tries = cat ? ['maximum life', 'spirit', 'chaos resistance'] : EXAMPLES;
    const hints = el('div', { className: 'ds-hints' }, el('small', { textContent: _('Örnek:') }), ...tries.map(text => el('button', { type: 'button', className: 'chip', textContent: text, onclick: () => { field.value = text; find.refresh(); field.focus(); } })));
    const find = make({ host: () => list, box: () => field, toggle: on => { hints.hidden = on; }, keep: Boolean(cat) });
    find.choose(cat);
    const win = el('dialog', { className: 'ds-search', ariaLabel: _('Sitede ara') }, el('header', {}, field, el('button', { type: 'button', className: 'ds-x', textContent: '✕', ariaLabel: _('Kapat'), onclick: () => win.close() })), hints, list);
    field.oninput = () => find.refresh();
    field.onkeydown = e => { if (e.key === 'Escape') { e.preventDefault(); win.close(); } else if (e.key === 'Enter') { e.preventDefault(); find.first()?.click(); } else if (e.key === 'ArrowDown') { e.preventDefault(); find.first()?.focus(); } };
    win.addEventListener('close', () => win.remove());
    win.addEventListener('click', e => { if (e.target === win || e.target.closest('a[href]') && !e.target.closest('a[target]')) win.close(); });
    document.body.append(win);
    win.showModal();
    field.focus();
  }

  window.SiteSearch = { refresh: page.refresh, first: page.first, clear: page.clear, openDialog };
})();
