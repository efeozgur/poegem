/* Ana sayfa: üç ürün kartının önizlemesi ve "Kaldığın yerden devam et". Önizlemeler /api/home'dan gelir: aynı motorların örnek bir build için verdiği gerçek cevaplardır. */
(() => {
  const at = id => document.getElementById(id);
  const REL = () => ({ makes: _('Yaratır'), uses: _('Kullanır'), boosts: _('Güçlendirir') });
  const STATE = () => ({ ok: _('Tamam'), missing: _('Eksik'), conditional: _('Koşullu'), unknown: _('Bilinmiyor') });
  const art = (row, size = '') => (row.img ? el('img', { src: row.img, alt: '', title: row.name, loading: 'lazy', className: size }) : el('i', { textContent: '✦' }));
  function previews(data) {
    const { explore, decode, bench } = data, rel = REL(), state = STATE();
    at('hx-explore').replaceChildren(el('p', { className: 'hx-cap' }, _('Örnek mekanik: '), el('b', { lang: 'en', textContent: explore.name })),
      ...explore.groups.map(g => el('div', { className: 'hx-line' }, el('span', { textContent: rel[g.rel] || g.rel }), el('span', { className: 'hx-icons' }, ...g.cards.map(c => art(c))), el('b', { textContent: String(g.total) }))));
    at('hx-decode').replaceChildren(el('p', { className: 'hx-cap' }, art(decode.item), el('span', {}, el('b', { lang: 'en', textContent: decode.item.name }), ' ', _('çıkarsa ne olur?'))),
      el('ul', {}, ...decode.lost.map(x => el('li', { className: 'is-bad' }, el('b', { lang: 'en', textContent: x.name }), el('span', { textContent: _('kaybolur') })))), decode.total > decode.lost.length ? el('small', { textContent: _('ve {0} sonuç daha', decode.total - decode.lost.length) }) : '');
    at('hx-bench').replaceChildren(el('div', { className: 'hx-gear' }, ...bench.items.map(i => el('span', {}, art(i), el('small', { lang: 'en', textContent: i.name })))),
      el('p', { className: 'hx-chain' }, ...bench.chain.flatMap((name, i) => [i ? el('i', { textContent: '→', ariaHidden: 'true' }) : null, el('span', { textContent: name })]).filter(Boolean)),
      el('ul', {}, ...bench.checks.map(c => el('li', { className: c.state === 'ok' ? 'is-ok' : 'is-warn' }, el('b', { textContent: c.name }), el('span', { textContent: state[c.state] })))));
  }
  async function resume() {
    const host = at('hx-continue'), rows = window.MyBuilds.list().slice(0, 3);
    host.hidden = !rows.length;
    if (rows.length) host.replaceChildren(el('h2', {}, _('Kaldığın yerden devam et'), el('a', { href: L('/buildlerim'), textContent: _('Bütün build\'lerim') })), el('div', { className: 'bl-list' }, ...rows.map(e => window.MyBuilds.card(e))));
  }
  const VIEWS = () => ['hx-explore', 'hx-decode', 'hx-bench'].map(at);
  let drawn = false;
  window.HomePage = {
    async open() {
      resume();
      const data = await window.MyBuilds.ready();
      if (!drawn) {
        if (data) { drawn = true; previews(data); } else for (const box of VIEWS()) box.replaceChildren(el('p', { className: 'hx-none', textContent: _('Örnek şu an yüklenemedi. Aracın kendisi çalışıyor.') }));
        for (const box of VIEWS()) box.removeAttribute('aria-busy');
      }
      if (!data) return;
      resume();
    },
  };
  at('hx-mods').onclick = () => SiteSearch.openDialog('mod');
  at('navfind').onclick = () => SiteSearch.openDialog();
  document.addEventListener('keydown', e => {
    const typing = /^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement?.tagName) || document.activeElement?.isContentEditable;
    if ((e.key === '/' && !typing || e.key.toLowerCase() === 'k' && (e.ctrlKey || e.metaKey)) && !document.querySelector('dialog:modal')) { e.preventDefault(); SiteSearch.openDialog(); }
  });
})();
