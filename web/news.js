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

  const nodeRow = node => el('a', { className: 'nw-node', href: L('/agac'), title: _('Pasif ağaçta aç') },
    el('b', { textContent: node.name }), ' ', el('span', { className: 'tag t', textContent: node.type === 'keystone' ? 'Keystone' : 'Notable' }),
    patchBadge({ patch: node.fresh ? 'new' : (node.dir || 'changed') }, true),
    node.old.length ? el('ul', { className: 'ptlines old' }, ...node.old.map(x => el('li', { textContent: x }))) : null,
    el('ul', { className: 'ptlines now' }, ...node.new.map(x => el('li', { textContent: x }))));

  const itemRow = item => el('a', { className: 'nw-row', href: L('/esyalar') + '?t=' + (item.kind === 'bases' ? 'bases' : 'uniques') + '&ara=' + encodeURIComponent(item.name) },
    el('span', { className: 'noicon' }), el('span', {}, el('b', { textContent: item.name }),
      el('small', { textContent: item.kind === 'bases' ? _('Taban eşya') : _('Unique') })),
    patchBadge({ patch: 'new' }, true));

  const draw = () => {
    const fresh = data.list.filter(g => g.fresh), changed = data.list.filter(g => !g.fresh);
    host().replaceChildren(
      el('header', { className: 'nw-head' }, el('h1', { textContent: _('Oyun {0} ile gelenler', data.game) }),
        el('p', { className: 'sub', textContent: _('Veri {0} tarihinde güncellendi.', data.date) }),
        data.gems.buff || data.gems.nerf ? el('p', { className: 'nw-dirs' }, el('span', { className: 'buff', textContent: '▲ ' + _('{0} gem güçlendi', data.gems.buff) }),
          data.gems.nerf ? el('span', { className: 'nerf', textContent: '▼ ' + _('{0} gem zayıfladı', data.gems.nerf) }) : null) : null,
        data.pending.length
          ? el('p', { className: 'pt-pending', textContent: _('⚠ Henüz veride yok: {0}', data.pending.join(', ')), title: _('Patch notlarında var, ama veri kaynağına (Path of Building) henüz eklenmemiş. Eklenince bir sonraki güncellemede gelir.') })
          : el('p', { className: 'pt-ok', textContent: _('✓ Veri bu sürümle güncel') })),
      section(_('Yeni gem\'ler'), fresh.length,
        fresh.length ? el('div', { className: 'nw-grid' }, ...fresh.map(gemRow).filter(Boolean)) : empty(_('Bu sürümde yeni gem yok.'))),
      section(_('Değişen gem\'ler'), changed.length,
        el('div', { className: 'nw-grid' }, ...changed.map(gemRow).filter(Boolean))),
      section(_('Pasif ağaç'), data.nodes.length,
        data.nodes.length ? el('div', { className: 'nw-nodes' }, ...data.nodes.map(nodeRow)) : empty(_('Pasif ağaçta değişiklik yok.'))),
      section(_('Eşyalar'), data.items.new.length + data.items.changed.length,
        data.items.new.length + data.items.changed.length
          ? el('div', { className: 'nw-grid' }, ...[...data.items.new, ...data.items.changed].map(itemRow))
          : empty(_('Eşyalarda değişiklik yok.'))));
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
