/* Skill sinerjisi arayüzü: kim bir durum yaratır, kim kullanır (veri: synergy.py; /api/index'teki gives/uses, kanıt satırı /api/gem'de).
   Synergy.panel: seçili skill'ler (/build, /kurulum) · Synergy.card: gem kartı · /sinerji sayfası: synergy-page.js. DPS hesabı değildir. */
(() => {
  let states = null, loading = null;
  const load = () => loading ||= fetch('/api/synergy?lang=' + SITE_LANG).then(r => r.json()).then(d => { states = d.states; }).catch(e => { loading = null; throw e; });
  const NOTE = _('Oyunun skill metinlerinden çıkarılmıştır; DPS hesabı ya da "en iyi kombo" sıralaması değildir. Charge gibi şeyler pasif ağaç ve eşyadan da gelebilir.');
  const meta = id => byId.get(id);
  const gemLink = id => el('a', { className: 'syn-gem', href: href(id) }, icon(meta(id).icon), el('span', { textContent: meta(id).name }));
  // Yalnız kesilebilir skill'ler; givers yalnız durumu açıkça yaratanlar (hasar türünden olanlar çok geniş kalır).
  const skillsAll = () => index.filter(g => !g.support && g.tier !== 0);
  const givers = state => skillsAll().filter(g => g.gives?.[state] === 2);
  const users = state => skillsAll().filter(g => g.uses?.[state]);
  const useWord = (type, spare) => spare === 'bypass' ? _('cooldown\'ını atlatmak için harcayabilir') : spare ? _('varsa harcar, onsuz da çalışır') : type === 'consume' ? _('tüketir / ister') : _('o durumda güçlenir');

  // Oyunun kendi satırı (seçili dilde); ayrıntı yüklenince dolar.
  function proof(id, field, state) {
    const box = el('small', { className: 'syn-proof' });
    getGem(id).then(gem => { const row = gem[field]?.[state]?.[1]; if (row) box.replaceChildren(tx(gem, row)); }, () => {});
    return box;
  }

  function chips(list, onAdd, limit = 12) {
    const box = el('div', { className: 'syn-list' });
    const paint = count => box.replaceChildren(...list.slice(0, count).map(g => el('span', { className: 'syn-chip' }, gemLink(g.id),
      onAdd ? el('button', { className: 'mini', textContent: '+', title: _('{0} skill\'ini ekle', g.name), onclick: () => onAdd(g.id) }) : null)),
      ...(list.length > count ? [el('button', { className: 'chip', textContent: _('+{0} tane daha', list.length - count), onclick: () => paint(list.length) })] : []));
    paint(limit);
    return box;
  }

  /* ---- bir gem'in ortakları (gem kartı ve /sinerji sayfası ortak kullanır) ---- */
  // Skill'ler ve support'lar birlikte; skill ile support arasında yalnız uyumlu olanlar sayılır (full: /api/gem yanıtı, skill'de supports, support'ta skills).
  const gemsAll = () => index.filter(g => g.tier !== 0 && (g.gives || g.uses));
  const byName = (a, b) => a.name.localeCompare(b.name);
  function collect(g, full) {
    const compatible = new Set((g.support ? full.skills : full.supports) || []);
    let skipped = 0;
    const pool = test => {
      const all = gemsAll().filter(o => o.id !== g.id && test(o)), ok = all.filter(o => o.support === g.support || compatible.has(o.id));
      skipped += all.length - ok.length;
      return ok.sort(byName);
    };
    return {
      needs: Object.entries(g.uses || {}).map(([state, type]) => ({ state, type, list: pool(o => o.gives?.[state] === 2) })),
      feeds: Object.entries(g.gives || {}).map(([state, strength]) => ({ state, strength, list: pool(o => o.uses?.[state]) })).filter(f => f.list.length),
      skipped,
    };
  }
  const emptyHint = state => state === 'corpse' ? _('Cesetler öldürdüğün düşmanlardan gelir.') : _('Bunu açıkça yaratan uyumlu bir gem bulunamadı; pasif ağaç ya da eşyadan gelebilir.');

  function card(g) {
    if (!Object.keys(g.uses || {}).length && !Object.keys(g.gives || {}).length) return null;
    const box = el('section', { className: 'syn' });
    const labelled = list => [['Skill', list.filter(o => !o.support)], ['Support', list.filter(o => o.support)]].filter(([, l]) => l.length)
      .map(([label, l]) => el('div', {}, el('small', { className: 'sub', textContent: `${label} (${l.length})` }), chips(l)));
    load().then(() => {
      const { needs, feeds } = collect(meta(g.id), g);
      if (!needs.length && !feeds.length) return;
      box.append(el('h3', { textContent: _('Birlikte iyi çalışır') }),
        ...(needs.length ? [el('h4', { textContent: _('Bunu hazırlayanlar') }), ...needs.map(n => el('div', { className: 'syn-row' },
          el('b', { textContent: `${states[n.state][2]} (${useWord(n.type, g.spare?.[n.state])})` }), proof(g.id, 'uses', n.state),
          ...(n.list.length ? labelled(n.list) : [el('p', { className: 'hint', textContent: emptyHint(n.state) })])))] : []),
        ...(feeds.length ? [el('h4', { textContent: _('Bunun hazırladığını kullananlar') }), ...feeds.map(f => el('div', { className: 'syn-row' },
          el('b', { textContent: `${g.name} ${states[f.state][1]}` + (f.strength < 2 ? _(' (zayıf: yalnız hasar türünden)') : '') }),
          f.strength < 2 ? null : proof(g.id, 'gives', f.state), ...labelled(f.list)))] : []),
        el('p', { className: 'sub', textContent: NOTE }));
    }, () => {});
    return box;
  }

  /* ---- seçili skill'ler arasındaki bağlar, eksikler ve öneriler (/build, /kurulum) ---- */
  function panel(host, getSkills, { add = null, filter = () => true } = {}) {
    const paint = () => {
      const chosen = [...new Set(getSkills().map(s => s.gem))].map(meta).filter(Boolean);
      if (!chosen.length) return host.replaceChildren();
      const links = [], missing = [], wanted = new Map();
      for (const b of chosen) {
        const open = [];       // skill'in istediği ama seçilenlerden kimsenin açıkça yaratmadığı durumlar
        let fed = false;       // isteklerinden en az biri karşılanıyor mu
        for (const [state, type] of Object.entries(b.uses || {})) {
          const from = chosen.filter(a => a.id !== b.id && a.gives?.[state]);
          for (const a of from) links.push({ a, b, state, type, strength: a.gives[state] });
          if (from.some(a => a.gives[state] === 2)) fed = true;
          else if (givers(state).length) { open.push(state); wanted.set(state, [...(wanted.get(state) || []), b.name]); }
        }
        const needed = open.filter(state => b.uses[state] === 'consume' && !b.spare?.[state]);
        if (!fed && needed.length) missing.push({ b, needed });
      }
      links.sort((x, y) => y.strength - x.strength);
      const have = new Set(chosen.map(g => g.id));
      const suggestions = [...wanted].map(([state, names]) => {
        const list = givers(state).filter(g => !have.has(g.id) && filter(g));
        return list.length ? el('div', { className: 'syn-row' }, el('b', { textContent: _('{0} hazırlayanlar', states[state][2]) }),
          el('small', { className: 'sub', textContent: _(' — {0} için', names.join(', ')) }), chips(list, add, 6)) : null;
      }).filter(Boolean);
      host.replaceChildren(el('div', { className: 'syn syn-panel' },
        el('h3', { textContent: _('Skill\'lerin birlikte nasıl çalışıyor') }),
        ...(links.length ? links.map(l => el('div', { className: 'syn-link' + (l.strength < 2 ? ' weak' : '') },
          el('div', { className: 'syn-pair' }, gemLink(l.a.id), el('span', { className: 'syn-arrow', textContent: `${states[l.state][1]} →` }), gemLink(l.b.id),
            el('small', { className: 'sub', textContent: useWord(l.type, l.b.spare?.[l.state]) + (l.strength < 2 ? _(' · zayıf: yalnız hasar türünden') : '') })),
          proof(l.b.id, 'uses', l.state))) : [el('p', { className: 'hint', textContent: _('Seçtiğin skill\'ler arasında metinlerden okunabilen bir bağ yok.') })]),
        ...missing.map(m => el('p', { className: 'sub warn', textContent: _('⚠ {0} şunlardan birini ister: {1}. Skill\'lerinde bunu açıkça yaratan yok.', m.b.name, m.needed.map(s => states[s][2]).join(', ')) })),
        ...(suggestions.length ? [el('h4', { textContent: _('Tamamlayabilecek skill\'ler') }), ...suggestions] : []),
        el('p', { className: 'sub', textContent: NOTE })));
    };
    if (states) paint(); else load().then(paint, () => {});
  }

  // /sinerji sayfası synergy-page.js'te; oradaki görünümler bu yardımcıları kullanır (Synergy.open'ı da o ekler).
  window.Synergy = { panel, card, load, collect, gemsAll, useWord, emptyHint, byName, NOTE, states: () => states };
})();
