/* Skill sinerjisi arayüzü: kim bir durum yaratır, kim kullanır (veri: synergy.py; /api/index'teki gives/uses, kanıt satırı /api/gem'de).
   Synergy.panel: seçili skill'ler (/build, /kurulum) · Synergy.card: gem kartı · Synergy.open: /sinerji sayfası. DPS hesabı değildir. */
(() => {
  let states = null, loading = null, picked = '';
  const load = () => loading ||= fetch('/api/synergy').then(r => r.json()).then(d => { states = d.states; }).catch(e => { loading = null; throw e; });
  const NOTE = 'Oyunun skill metinlerinden çıkarılmıştır; DPS hesabı ya da "en iyi kombo" sıralaması değildir. Charge gibi şeyler pasif ağaç ve eşyadan da gelebilir.';
  const meta = id => byId.get(id);
  const gemLink = id => el('a', { className: 'syn-gem', href: href(id) }, icon(meta(id).icon), el('span', { textContent: meta(id).name }));
  // Yalnız kesilebilir skill'ler; givers yalnız durumu açıkça yaratanlar (hasar türünden olanlar çok geniş kalır).
  const skillsAll = () => index.filter(g => !g.support && g.tier !== 0);
  const givers = state => skillsAll().filter(g => g.gives?.[state] === 2);
  const users = state => skillsAll().filter(g => g.uses?.[state]);
  const useWord = type => type === 'consume' ? 'tüketir / ister' : 'o durumda güçlenir';

  // Oyunun kendi satırı (seçili dilde); ayrıntı yüklenince dolar.
  function proof(id, field, state) {
    const box = el('small', { className: 'syn-proof' });
    getGem(id).then(gem => { const row = gem[field]?.[state]?.[1]; if (row) box.replaceChildren(tx(gem, row)); }, () => {});
    return box;
  }

  function chips(list, onAdd, limit = 12) {
    const box = el('div', { className: 'syn-list' });
    const paint = count => box.replaceChildren(...list.slice(0, count).map(g => el('span', { className: 'syn-chip' }, gemLink(g.id),
      onAdd ? el('button', { className: 'mini', textContent: '+', title: `${g.name} skill'ini ekle`, onclick: () => onAdd(g.id) }) : null)),
      ...(list.length > count ? [el('button', { className: 'chip', textContent: `+${list.length - count} tane daha`, onclick: () => paint(list.length) })] : []));
    paint(limit);
    return box;
  }

  /* ---- tek bir skill'in ortakları (kart ve sayfa) ---- */
  function partners(g) {
    const box = el('div');
    const block = (title, rows) => { if (rows.length) box.append(el('h4', { textContent: title }), ...rows); };
    block('Bunu hazırlayanlar', Object.entries(g.uses || {}).map(([state, type]) => {
      const list = givers(state).filter(o => o.id !== g.id);
      return el('div', { className: 'syn-row' }, el('b', { textContent: `${states[state][2]} (${useWord(type)})` }), proof(g.id, 'uses', state),
        list.length ? chips(list) : el('p', { className: 'hint', textContent: state === 'corpse' ? 'Cesetler öldürdüğün düşmanlardan gelir.' : 'Bunu açıkça yaratan skill bulunamadı; support, pasif ağaç ya da eşyadan gelebilir.' }));
    }));
    block('Bunun hazırladığını kullananlar', Object.entries(g.gives || {}).map(([state, strength]) => {
      const list = users(state).filter(o => o.id !== g.id);
      return list.length ? el('div', { className: 'syn-row' },
        el('b', { textContent: `${g.name} ${states[state][1]}` + (strength < 2 ? ' (zayıf: yalnız hasar türünden)' : '') }),
        strength < 2 ? null : proof(g.id, 'gives', state), chips(list)) : null;
    }).filter(Boolean));
    if (box.childElementCount) box.append(el('p', { className: 'sub', textContent: NOTE }));
    return box;
  }

  function card(g) {
    if (!Object.keys(g.uses || {}).length && !Object.keys(g.gives || {}).length) return null;
    const box = el('section', { className: 'syn' });
    load().then(() => {
      const body = partners(meta(g.id));
      if (body.childElementCount) box.append(el('h3', { textContent: 'Birlikte iyi çalışır' }), body);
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
        const needed = open.filter(state => b.uses[state] === 'consume');
        if (!fed && needed.length) missing.push({ b, needed });
      }
      links.sort((x, y) => y.strength - x.strength);
      const have = new Set(chosen.map(g => g.id));
      const suggestions = [...wanted].map(([state, names]) => {
        const list = givers(state).filter(g => !have.has(g.id) && filter(g));
        return list.length ? el('div', { className: 'syn-row' }, el('b', { textContent: `${states[state][2]} hazırlayanlar` }),
          el('small', { className: 'sub', textContent: ` — ${names.join(', ')} için` }), chips(list, add, 6)) : null;
      }).filter(Boolean);
      host.replaceChildren(el('div', { className: 'syn syn-panel' },
        el('h3', { textContent: 'Skill\'lerin birlikte nasıl çalışıyor' }),
        ...(links.length ? links.map(l => el('div', { className: 'syn-link' + (l.strength < 2 ? ' weak' : '') },
          el('div', { className: 'syn-pair' }, gemLink(l.a.id), el('span', { className: 'syn-arrow', textContent: `${states[l.state][1]} →` }), gemLink(l.b.id),
            el('small', { className: 'sub', textContent: useWord(l.type) + (l.strength < 2 ? ' · zayıf: yalnız hasar türünden' : '') })),
          proof(l.b.id, 'uses', l.state))) : [el('p', { className: 'hint', textContent: 'Seçtiğin skill\'ler arasında metinlerden okunabilen bir bağ yok.' })]),
        ...missing.map(m => el('p', { className: 'sub warn', textContent: `⚠ ${m.b.name} şunlardan birini ister: ${m.needed.map(s => states[s][2]).join(', ')}. Skill'lerinde bunu açıkça yaratan yok.` })),
        ...(suggestions.length ? [el('h4', { textContent: 'Tamamlayabilecek skill\'ler' }), ...suggestions] : []),
        el('p', { className: 'sub', textContent: NOTE })));
    };
    if (states) paint(); else load().then(paint, () => {});
  }

  /* ---- /sinerji sayfası: aynı anda tek konu. "Skill seç" = 1 önce ne yap → 2 seçtiğin skill → 3 sonra ne yap; "Durum seç" = yaratanlar → kullananlar. ---- */
  const TODO = { freeze: 'Düşmanı dondur', ignite: 'Düşmanı yak', shock: 'Düşmanı şokla', electrocute: 'Düşmana elektrik çarptır', bleed: 'Düşmanı kanat',
    poison: 'Düşmanı zehirle', stun: 'Düşmanı sersemlet', parried: 'Düşmanı Parried yap', armour_break: 'Düşmanın zırhını kır', pin: 'Düşmanı sabitle',
    mark: 'Düşmanı işaretle', curse: 'Düşmana lanet koy', frenzy: 'Frenzy Charge topla', power: 'Power Charge topla', endurance: 'Endurance Charge topla',
    fire_infusion: 'Fire Infusion topla', cold_infusion: 'Cold Infusion topla', lightning_infusion: 'Lightning Infusion topla', corpse: 'Yerde ceset olsun',
    detonate: 'Patlatılacak bir şey yerleştir' };
  let view = 'skill', stateKey = 'freeze';

  // Sayfa anlaşılır olsun diye gem metni dil ayarından bağımsız Türkçe gösterilir (çevirisi yoksa İngilizce).
  function turkish(gem, text) {
    const numbers = [];
    const found = gem.tr?.[text.replace(/\d+(?:\.\d+)?/g, m => '{' + (numbers.push(m) - 1) + '}')];
    return found ? found.replace(/\{(\d+)\}/g, (m, i) => numbers[+i] ?? m) : text;
  }
  function about(id) {
    const box = el('p', { className: 'syn-about' });
    getGem(id).then(gem => { const text = gem.effects[0]?.description; if (text) box.textContent = turkish(gem, text); }, () => {});
    return box;
  }

  // Büyük, tıklanınca sayfada o skill'i açan kutular.
  function tiles(list, onPick, limit = 8) {
    const box = el('div', { className: 'syn-tiles' });
    const paint = count => box.replaceChildren(...list.slice(0, count).map(g => el('button', { className: 'syn-tile', title: `${g.name}: bağlarını göster`,
      onclick: () => onPick(g.id) }, icon(g.icon), el('span', { textContent: g.name }))),
      ...(list.length > count ? [el('button', { className: 'syn-tile more', textContent: `Tümünü göster (${list.length})`, onclick: () => paint(list.length) })] : []));
    paint(limit);
    return box;
  }
  const step = (number, title, ...content) => el('section', { className: 'syn-step' },
    el('h3', {}, el('span', { className: 'syn-no', textContent: number }), el('span', { textContent: title })), ...content);
  const arrow = () => el('div', { className: 'syn-down', textContent: '↓' });

  function flow(g, pick) {
    const before = Object.keys(g.uses || {}).map(state => {
      const list = givers(state).filter(o => o.id !== g.id);
      return el('div', { className: 'syn-opt' }, el('b', { textContent: TODO[state] }),
        list.length ? tiles(list, pick) : el('p', { className: 'sub', textContent: state === 'corpse' ? 'Öldürdüğün düşmanlar ceset bırakır.' : 'Bunu yapan bir skill bulunamadı; support, pasif ağaç ya da eşyayla olabilir.' }));
    });
    const after = Object.entries(g.gives || {}).filter(([, strength]) => strength === 2).map(([state]) => {
      const list = users(state).filter(o => o.id !== g.id);
      return list.length ? el('div', { className: 'syn-opt' }, el('b', { textContent: `${g.name} ${states[state][1]}; bundan şunlar yararlanır:` }), tiles(list, pick)) : null;
    }).filter(Boolean);
    const needs = Object.values(g.uses || {}).includes('consume');
    const many = before.length > 1;
    const n = before.length ? 2 : 1;
    return el('div', { className: 'syn-flow' },
      ...(before.length ? [step(1, needs ? `Önce hazırlık yap${many ? ' (biri yeter)' : ''}` : `İstersen önce güçlendir${many ? ' (biri yeter)' : ''}`, ...before), arrow()] : []),
      step(n, before.length ? 'Sonra bu skill\'i kullan' : 'Bu skill\'i kullan',
        el('div', { className: 'syn-main' }, icon(g.icon), el('div', {}, el('a', { href: href(g.id), textContent: g.name }), about(g.id)))),
      ...(after.length ? [arrow(), step(n + 1, 'Ardından bunlarla devam edebilirsin', ...after)] : []),
      before.length || after.length ? null : el('p', { className: 'sub', textContent: 'Bu skill için metinlerden okunabilen bir bağ yok.' }));
  }

  async function open() {
    const host = document.getElementById('synergy-body');
    try { await load(); } catch { return host.replaceChildren(el('p', { className: 'hint', textContent: 'Sinerji verisi yüklenemedi.' })); }
    const list = skillsAll().filter(g => g.gives || g.uses).sort((a, b) => a.name.localeCompare(b.name));
    if (!meta(picked)) picked = list.find(g => g.name === 'Concussive Trap')?.id || list[0]?.id || '';
    const body = el('div');
    const pick = id => { picked = id; view = 'skill'; paint(); window.scrollTo(0, 0); };
    const tab = (id, text) => el('button', { className: 'syn-tab' + (view === id ? ' on' : ''), textContent: text, ariaPressed: String(view === id), onclick: () => { view = id; paint(); } });
    function skillView() {
      const input = el('input', { className: 'box', placeholder: 'Skill adı yaz (ör. Fire Trap)', autocomplete: 'off', ariaLabel: 'Skill ara' });
      const results = el('div', { className: 'syn-list' });
      input.oninput = () => {
        const q = foldTr(input.value.trim());
        results.replaceChildren(...(q ? list.filter(g => foldTr(g.name).includes(q)).slice(0, 12).map(g =>
          el('button', { className: 'syn-tile', onclick: () => pick(g.id) }, icon(g.icon), el('span', { textContent: g.name }))) : []));
      };
      return [input, results, meta(picked) ? flow(meta(picked), pick) : null];
    }
    function stateView() {
      const keys = Object.keys(states).filter(key => users(key).length);
      const [name] = states[stateKey];
      const from = givers(stateKey);
      return [el('div', { className: 'syn-states' }, ...keys.map(key => el('button', { className: 'chip' + (key === stateKey ? ' on' : ''), textContent: states[key][0],
        onclick: () => { stateKey = key; paint(); } }))),
      el('div', { className: 'syn-flow' },
        step(1, `${name}: bunu yapan skill'ler`, from.length ? tiles(from, pick, 30) : el('p', { className: 'sub', textContent: 'Bunu açıkça yapan skill bulunamadı.' })),
        arrow(),
        step(2, 'Bundan yararlanan skill\'ler', tiles(users(stateKey), pick, 30)))];
    }
    function paint() {
      body.replaceChildren(el('div', { className: 'syn-tabs' }, tab('skill', 'Skill seç'), tab('state', 'Durum seç')),
        ...(view === 'skill' ? skillView() : stateView()).filter(Boolean), el('p', { className: 'sub syn-note', textContent: NOTE }));
    }
    paint();
    host.replaceChildren(body);
  }

  window.Synergy = { panel, card, open };
})();
