/* Terim kartı: metindeki noktalı terime (.kw) dokununca açılan küçük pencere. Ne demek, onu hangi eşya / skill / pasif veriyor, ayrıntı sayfası.
   Açıklama app.js'in terim listesinden (termByName), kaynaklar /api/mechanics?term= (bench.py term). Üzerine gelince çıkan kısa balon app.js'te kalır. */
(() => {
  const KIND = () => ({ unique: _('Eşyalar'), skill: _('Skill\'ler'), support: _('Support\'lar'), passive: _('Pasifler'), ascendancy: _('Ascendancy düğümleri') });
  async function open(word) {
    hideTip();
    const known = termsIn(word)[0] || termByName.get(word), name = known?.term || word;
    document.querySelector('.tk-card')?.close();
    const box = el('dialog', { className: 'tk-card wb-dialog small' }), body = el('div', { className: 'tk-body' }, el('p', { className: 'wb-note', textContent: _('Kaynaklar aranıyor…') }));
    box.append(el('header', {}, el('h2', { textContent: name, lang: 'en' }), el('button', { type: 'button', className: 'wb-x', textContent: '✕', ariaLabel: _('Kapat'), onclick: () => box.close() })),
      ...(known ? [el('p', { className: 'tk-text' }, ...marked(termText(known)))] : []), body);
    box.addEventListener('close', () => box.remove());
    box.addEventListener('click', e => { if (e.target === box) box.close(); });
    document.body.append(box);
    box.showModal();
    let data = null;
    try { const r = await fetch('/api/mechanics?' + new URLSearchParams({ lang: SITE_LANG, term: name })); data = r.ok ? await r.json() : null; } catch { /* aşağıda söylenir */ }
    const path = c => (c.slug ? '/gem/' + c.slug : c.kind === 'unique' ? '/esyalar?ara=' + encodeURIComponent(c.name) : c.node ? '/agac?n=' + c.node : '/mekanik?id=' + encodeURIComponent(c.id));
    const row = c => el('div', { className: 'wb-idea' }, c.img ? el('img', { className: 'wb-ico', src: c.img, alt: '', loading: 'lazy' }) : el('span', { className: 'wb-ico none', textContent: '✦', ariaHidden: 'true' }),
      el('div', {}, el('a', { href: L(path(c)), lang: 'en', textContent: c.name, onclick: () => box.close() }), c.ascName ? el('small', { textContent: ' ' + c.ascName }) : null, el('p', {}, ...marked(c.line[1] || c.line[0]))),
      window.Bench && (c.kind === 'unique' || c.kind === 'skill' && c.tier) ? Bench.sendButton(c.kind === 'unique' ? { item: c.name } : { skills: [[c.gem]] }, '⚒', 'wb-btn small') : null);
    const groups = data?.groups || [];
    put(body, groups.length ? el('h3', { textContent: _('Nasıl elde edilir, kim kullanır?') }) : el('p', { className: 'wb-note', textContent: data ? _('Bunu verdiğini açıkça yazan bir eşya, gem ya da pasif bulamadık.') : _('Kaynaklar alınamadı.') }),
      ...groups.map((g, i) => el('details', { className: 'wb-fold', open: i === 0 }, el('summary', { textContent: `${KIND()[g.kind]} (${g.total})` }), ...g.list.map(row))),
      el('div', { className: 'wb-row' }, data?.slug ? el('a', { className: 'wb-btn', href: L('/sozluk/' + data.slug), textContent: _('Sözlükte aç'), onclick: () => box.close() }) : null,
        data?.event ? el('a', { className: 'wb-btn', href: L('/mekanik') + '?e=' + data.event, textContent: _('Bununla kurulabilecek fikirler'), onclick: () => box.close() }) : null));
  }
  document.addEventListener('click', e => {
    const word = e.target.closest?.('.kw');
    if (word && !word.closest('a,button,summary,label')) open(word.textContent);
  });
  window.TermCard = { open };
})();
