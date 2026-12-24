/* Oyunun son sürümüyle gelenler (/yenilikler): yeni ve değişen gem'ler, pasif ağaç notable'ları ve eşyalar.
   Veri: /api/patch (tools/patchdiff.py -> data/changes.json). Her satır ilgili sayfaya bağlanır. */
(() => {
  const host = () => $('news-body');
  const KIND = { desc: _('Açıklama'), stat: _('Stat satırları'), quality: _('Kalite'), info: _('Maliyet / değerler'), tags: _('Etiket'), req: _('Gereksinim') };
  let data = null;

  const section = (title, count, ...children) => el('section', { className: 'nw-sec' },
    el('h2', {}, title, el('small', { textContent: String(count) })), ...children);
  const empty = text => el('p', { className: 'hint', textContent: text });

  const gemRow = entry => {
    const g = byId.get(entry.id);
    if (!g) return null;
    return el('a', { className: 'nw-row', href: href(g.id) }, icon(g.icon),
      el('span', {}, el('b', { textContent: g.name }),
        el('small', { textContent: [kind(g), entry.fresh ? '' : entry.kinds.map(k => KIND[k]).filter(Boolean).join(' · ')].filter(Boolean).join(' · ') })),
      g.video ? el('span', { className: 'vidbadge', textContent: '▶', title: _('Skill önizleme videosu var') }) : null,
      patchBadge({ patch: entry.fresh ? 'new' : (entry.dir || 'changed') }, true));
  };

  const nodeRow = node => el('a', { className: 'nw-node', href: L('/agac') + '?n=' + encodeURIComponent(node.id), title: _('Pasif ağaçta göster') },
    el('b', { textContent: node.name }), ' ', el('span', { className: 'tag t', textContent: node.type === 'keystone' ? 'Keystone' : 'Notable' }),
    patchBadge({ patch: node.fresh ? 'new' : (node.dir || 'changed') }, true),
    node.old.length
      ? el('div', { className: 'ptpair stack' },
        el('div', { className: 'old' }, el('small', { textContent: _('Önce') }), el('ul', { className: 'ptlines' }, ...node.old.map(x => el('li', { textContent: x })))),
        el('div', { className: 'now' + (node.dir ? ' d-' + node.dir : '') }, el('small', { textContent: _('Şimdi') + (ARROW[node.dir] || '') }),
          el('ul', { className: 'ptlines' }, ...node.new.map(x => el('li', { textContent: x })))))
      : el('div', { className: 'ptadded' }, node.fresh ? null : el('small', { textContent: _('Eklenen satır') }),
        el('ul', { className: 'ptlines now' }, ...node.new.map(x => el('li', { textContent: x })))));

  const itemRow = item => el('a', { className: 'nw-row', href: L('/esyalar') + '?t=' + (item.kind === 'bases' ? 'bases' : 'uniques') + '&ara=' + encodeURIComponent(item.name) },
    el('span', { className: 'noicon' }), el('span', {}, el('b', { textContent: item.name }),
      el('small', { textContent: item.kind === 'bases' ? _('Taban eşya') : _('Unique') })),
    patchBadge({ patch: 'new' }, true));

  // Arama: ad, etiket, tür ve (node'larda) değişen satırlar; harf büyüklüğü ve Türkçe karakter farkı yok sayılır, her sözcük bulunmalı.
  let query = '';
  const words = () => foldTr(query).split(/\s+/).filter(Boolean);
  const hit = text => { const hay = foldTr(text); return words().every(w => hay.includes(w)); };
  const gemText = e => { const g = byId.get(e.id); return g ? [g.name, kind(g), g.type, ...g.tags, ...e.kinds.map(k => KIND[k])].filter(Boolean).join(' ') : ''; };
  const nodeText = n => [n.name, n.type, ...n.old, ...n.new].join(' ');
  const itemText = i => [i.name, i.slot, i.kind === 'bases' ? 'base taban' : 'unique'].join(' ');

  const results = () => {
    const search = words().length > 0;
    const fresh = data.list.filter(g => g.fresh && (!search || hit(gemText(g))));
    const changed = data.list.filter(g => !g.fresh && (!search || hit(gemText(g))));
    const nodes = data.nodes.filter(n => !search || hit(nodeText(n)));
    const items = [...data.items.new, ...data.items.changed].filter(i => !search || hit(itemText(i)));
    return [
      search && !fresh.length && !changed.length && !nodes.length && !items.length ? empty(_('Aramana uyan bir değişiklik yok.')) : null,
      fresh.length || !search ? section(_('Yeni gem\'ler'), fresh.length,
        fresh.length ? el('div', { className: 'nw-grid' }, ...fresh.map(gemRow).filter(Boolean)) : empty(_('Bu sürümde yeni gem yok.'))) : null,
      changed.length || !search ? section(_('Değişen gem\'ler'), changed.length,
        el('div', { className: 'nw-grid' }, ...changed.map(gemRow).filter(Boolean))) : null,
      nodes.length || !search ? section(_('Pasif ağaç'), nodes.length,
        nodes.length ? el('div', { className: 'nw-nodes' }, ...nodes.map(nodeRow)) : empty(_('Pasif ağaçta değişiklik yok.'))) : null,
      items.length || !search ? section(_('Eşyalar'), items.length,
        items.length ? el('div', { className: 'nw-grid' }, ...items.map(itemRow)) : empty(_('Eşyalarda değişiklik yok.'))) : null,
    ].filter(Boolean);
  };

  const draw = () => {
    const out = el('div', { id: 'nw-results' });
    const box = el('input', { type: 'search', className: 'box', value: query, autocomplete: 'off', ariaLabel: _('Yeniliklerde ara'),
      placeholder: _('Yeniliklerde ara: gem, pasif, eşya ya da etiket (örn. trap, cyclone, fire)') });
    let typing;
    box.oninput = () => { clearTimeout(typing); typing = setTimeout(() => { query = box.value; out.replaceChildren(...results()); }, 150); };
    out.replaceChildren(...results());
    host().replaceChildren(
      el('header', { className: 'nw-head' }, el('h1', { textContent: _('Oyun {0} ile gelenler', data.game) }),
        el('p', { className: 'sub', textContent: _('Veri {0} tarihinde güncellendi.', data.date) }),
        data.gems.buff || data.gems.nerf ? el('p', { className: 'nw-dirs' }, el('span', { className: 'buff', textContent: '▲ ' + _('{0} gem güçlendi', data.gems.buff) }),
          data.gems.nerf ? el('span', { className: 'nerf', textContent: '▼ ' + _('{0} gem zayıfladı', data.gems.nerf) }) : null) : null,
        data.pending.length
          ? el('p', { className: 'pt-pending', textContent: _('⚠ Henüz veride yok: {0}', data.pending.join(', ')), title: _('Patch notlarında var, ama veri kaynağına (Path of Building) henüz eklenmemiş. Eklenince bir sonraki güncellemede gelir.') })
          : el('p', { className: 'pt-ok', textContent: _('✓ Veri bu sürümle güncel') })),
      box, out);
  };

  window.openNews = async () => {
    if (!data) {
      host().replaceChildren(el('p', { className: 'hint', textContent: _('Yükleniyor…') }));
      try { data = await fetch('/api/patch').then(r => r.json()); } catch { return host().replaceChildren(el('p', { className: 'hint', textContent: _('Veri yüklenemedi, sayfayı yenile.') })); }
    }
    if (!data.game) return host().replaceChildren(empty(_('Bu veri için güncelleme farkı yok.')));
    draw();
  };
})();
