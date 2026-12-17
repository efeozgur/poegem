/* Rehber (/rehber, /rehber/<konu>): sunucunun hazırladığı HTML'i gösterir (guide.py). Sol sütunda konular ve açık konunun başlıkları,
   sağda içerik, altta önceki/sonraki konu. İçerik sunucudaki guide/*.md dosyalarından gelir; burada ayrıca bir Markdown çevirici yoktur. */
let guideNav = null;      // /api/rehber: { version, nav: [{ slug, title, summary }] }
let guideToken = 0;       // art arda gezinmede eski yanıtın yenisini ezmesini önler

async function guideFetch(url) {
  const r = await fetch(url);
  if (!r.ok) throw new Error(r.status);
  return r.json();
}

function guideDrawNav(current, toc) {
  const links = guideNav.nav.map(p => {
    const open = p.slug === current;
    return el('li', { className: open ? 'on' : '' },
      el('a', { href: L(p.slug === 'index' ? '/rehber' : '/rehber/' + p.slug), textContent: p.title, ariaCurrent: open ? 'page' : null }),
      open && toc.length ? el('ul', { className: 'guide-toc' }, ...toc.filter(t => t.level === 2 || (t.level === 3)).map(t =>
        el('li', { className: 'lvl' + t.level }, el('a', { href: '#' + t.id, textContent: t.text })))) : null);
  });
  put($('guide-nav'), el('div', { className: 'guide-ver' }, el('a', { href: L('/rehber/' + guideNav.notes), textContent: _('Sürüm ') + guideNav.version, title: _('Sürüm notları') })),
    el('ul', { className: 'guide-topics' }, ...links));
}

async function openGuide(slug) {
  const token = ++guideToken;
  const body = $('guide-body');
  try {
    if (!guideNav) guideNav = await guideFetch('/api/rehber?lang=' + SITE_LANG);
    const page = await guideFetch(`/api/rehber?lang=${SITE_LANG}&slug=${encodeURIComponent(slug || 'index')}`);
    if (token !== guideToken) return;
    guideDrawNav(page.slug, page.toc);
    body.classList.toggle('wide', page.slug === guideNav.notes);   // tablo geniş sütun ister
    body.innerHTML = `<h1>${page.title.replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]))}</h1>` + page.html;
    const near = (p, label) => p ? el('a', { className: 'guide-near', href: L(p.slug === 'index' ? '/rehber' : '/rehber/' + p.slug) },
      el('small', { textContent: label }), el('b', { textContent: p.title })) : el('span');
    body.append(el('div', { className: 'guide-pager' }, near(page.prev, _('← Önceki')), near(page.next, _('Sonraki →'))));
    window.guideAlt = page.alt;      // menüdeki TR | EN bağlantıları öteki dildeki eşdeğer sayfaya gitsin
    updateLangLinks();
    document.title = page.slug === 'index' ? _('Rehber · Exilepedia') : _('{0} · Rehber · Exilepedia', page.title);
    const hash = decodeURIComponent(location.hash.slice(1));
    const target = hash && document.getElementById(hash);
    if (target) target.scrollIntoView(); else scrollTo(0, 0);
  } catch {
    if (token !== guideToken) return;
    put(body, el('h1', { textContent: _('Rehber sayfası bulunamadı') }),
      el('p', {}, _('Bu adreste bir rehber sayfası yok.') + ' ', el('a', { href: L('/rehber'), textContent: _('Rehberin başına dön') }), '.'));
    document.title = _('Rehber sayfası bulunamadı · Exilepedia');
  }
}
