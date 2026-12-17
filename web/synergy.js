/* Skill sinerjisi arayüzü: kim bir durum yaratır, kim kullanır (veri: synergy.py; /api/index'teki gives/uses, kanıt satırı /api/gem'de).
   Synergy.panel: seçili skill'ler (/build, /kurulum) · Synergy.card: gem kartı · Synergy.open: /sinerji sayfası (skill ve support aranır). DPS hesabı değildir. */
(() => {
  let states = null, loading = null, picked = '', graphOn = false;
  const load = () => loading ||= fetch('/api/synergy?lang=' + SITE_LANG).then(r => r.json()).then(d => { states = d.states; }).catch(e => { loading = null; throw e; });
  const NOTE = _('Oyunun skill metinlerinden çıkarılmıştır; DPS hesabı ya da "en iyi kombo" sıralaması değildir. Charge gibi şeyler pasif ağaç ve eşyadan da gelebilir.');
  const meta = id => byId.get(id);
  const gemLink = id => el('a', { className: 'syn-gem', href: href(id) }, icon(meta(id).icon), el('span', { textContent: meta(id).name }));
  // Yalnız kesilebilir skill'ler; givers yalnız durumu açıkça yaratanlar (hasar türünden olanlar çok geniş kalır).
  const skillsAll = () => index.filter(g => !g.support && g.tier !== 0);
  const givers = state => skillsAll().filter(g => g.gives?.[state] === 2);
  const users = state => skillsAll().filter(g => g.uses?.[state]);
  const useWord = type => type === 'consume' ? _('tüketir / ister') : _('o durumda güçlenir');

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
          el('b', { textContent: `${states[n.state][2]} (${useWord(n.type)})` }), proof(g.id, 'uses', n.state),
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
        const needed = open.filter(state => b.uses[state] === 'consume');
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
            el('small', { className: 'sub', textContent: useWord(l.type) + (l.strength < 2 ? _(' · zayıf: yalnız hasar türünden') : '') })),
          proof(l.b.id, 'uses', l.state))) : [el('p', { className: 'hint', textContent: _('Seçtiğin skill\'ler arasında metinlerden okunabilen bir bağ yok.') })]),
        ...missing.map(m => el('p', { className: 'sub warn', textContent: _('⚠ {0} şunlardan birini ister: {1}. Skill\'lerinde bunu açıkça yaratan yok.', m.b.name, m.needed.map(s => states[s][2]).join(', ')) })),
        ...(suggestions.length ? [el('h4', { textContent: _('Tamamlayabilecek skill\'ler') }), ...suggestions] : []),
        el('p', { className: 'sub', textContent: NOTE })));
    };
    if (states) paint(); else load().then(paint, () => {});
  }

  /* ---- /sinerji sayfası: solda gem listesi (arama + süzgeç), sağda seçilen gem'in sinerjili ortakları ---- */
  let kind = 'all', stateFilter = '', query = '';
  const haystack = new Map();
  // Arama metni: ad, tür, etiketler ve gem'in bağlı olduğu durumların Türkçe adları (Donma, dondurur, donmuş düşman…); büyük/küçük harf ve Türkçe karakter farkı yok.
  const hay = g => {
    let text = haystack.get(g.id);
    if (text === undefined) {
      const keys = Object.keys({ ...g.gives, ...g.uses });
      text = foldTr([g.name, g.support ? 'support' : 'skill', g.type, ...(g.tags || []), ...keys.flatMap(k => [k, ...(states[k] || [])])].join(' '));
      haystack.set(g.id, text);
    }
    return text;
  };

  // Türkçe sitede gem metni Türkçe gösterilir (çevirisi yoksa İngilizce), İngilizce sitede özgün metin.
  function turkish(gem, text) {
    if (SITE_LANG === 'en') return text;
    const numbers = [];
    const found = gem.tr?.[text.replace(/\d+(?:\.\d+)?/g, m => '{' + (numbers.push(m) - 1) + '}')];
    return found ? found.replace(/\{(\d+)\}/g, (m, i) => numbers[+i] ?? m) : text;
  }
  function about(id) {
    const box = el('p', { className: 'syn-about' });
    getGem(id).then(gem => { const text = gem.effects[0]?.description; if (text) box.textContent = turkish(gem, text); }, () => {});
    return box;
  }
  // Oyundaki kanıt satırı: kapalı durur, satır yüklenince görünür.
  function evidence(id, field, state) {
    const box = el('details', { className: 'syn-ev', hidden: true }, el('summary', { textContent: _('Oyundaki satır') }));
    getGem(id).then(gem => { const row = gem[field]?.[state]?.[1]; if (row) { box.append(el('div', { className: 'sub' }, tx(gem, row))); box.hidden = false; } }, () => {});
    return box;
  }
  // Liste satırı: ikon, ad, (support ise rozet), isteğe bağlı kısa neden. Tıklayınca bu sayfada o gem seçilir.
  const item = (g, why, onclick) => el('button', { className: 'syn-item', title: _('{0}: ortaklarını göster', g.name), onclick }, icon(g.icon), el('span', { className: 'syn-name', textContent: g.name }),
    g.support ? el('small', { className: 'syn-kind', textContent: 'Support' }) : null, why ? el('small', { className: 'syn-why', textContent: why }) : null);

  /* ---- grafik görünümü: seçili gem ortada, önce hazırlayanlar solda, birlikte güçlenenler sağda, engeller kırmızı kesikli ---- */
  const SVG = 'http://www.w3.org/2000/svg';
  function graph(g, needs, feeds, pick) {
    const svg = (tag, attrs = {}, text) => { const n = document.createElementNS(SVG, tag); for (const k in attrs) n.setAttribute(k, attrs[k]); if (text != null) n.textContent = text; return n; };
    const cut = s => s.length > 24 ? s.slice(0, 23) + '…' : s;
    // Her yönde en çok 8 düğüm: durum başına sırayla birer birer alınır.
    const take = rows => { const out = [], seen = new Set(); for (let i = 0; out.length < 8; i++) { let any = false;
      for (const r of rows) { const o = r.list[i]; if (!o) continue; any = true; if (!seen.has(o.id) && out.length < 8) { seen.add(o.id); out.push({ o, state: r.state }); } }
      if (!any) break; } return out; };
    const left = take(needs), right = take(feeds);
    // Engellenen durumlar (support'un "cannot" satırı): o durumu yaratan sağ düğümlere kırmızı kesikli çizgi.
    const blocked = new Set((g.blocks || []).filter(k => states[k]));
    const rows = Math.max(left.length, right.length, 1), H = rows * 44 + 20, cy = H / 2;
    const root = svg('svg', { viewBox: `0 0 700 ${H}`, class: 'syn-graph', role: 'img', 'aria-label': _('{0} için sinerji grafiği', g.name) });
    const node = (x, y, o, state, side) => {
      const grp = svg('g', { class: 'gn', tabindex: 0, role: 'button' });
      const bad = side === 'right' && blocked.has(state);
      const x1 = side === 'left' ? 210 : 490, x2 = side === 'left' ? 275 : 425;
      grp.append(svg('line', { x1, y1: y, x2, y2: cy, class: 'ge' + (bad ? ' bad' : '') }),
        svg('rect', { x: x - 100, y: y - 17, width: 200, height: 34, rx: 8, class: 'gbox' + (o.support ? ' sup' : '') + (bad ? ' bad' : '') }),
        svg('text', { x, y: y - 2, 'text-anchor': 'middle', class: 'gname' }, cut(o.name)),
        svg('text', { x, y: y + 11, 'text-anchor': 'middle', class: 'gsub' }, (bad ? '⛔ ' : '') + (states[state]?.[0] || state)));
      grp.onclick = () => pick(o.id);
      grp.onkeydown = e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); pick(o.id); } };
      return grp;
    };
    left.forEach((n, i) => root.append(node(110, 10 + (H - 20) / left.length * (i + .5), n.o, n.state, 'left')));
    right.forEach((n, i) => root.append(node(590, 10 + (H - 20) / right.length * (i + .5), n.o, n.state, 'right')));
    root.append(svg('rect', { x: 275, y: cy - 22, width: 150, height: 44, rx: 10, class: 'gcenter' }),
      svg('text', { x: 350, y: cy + 4, 'text-anchor': 'middle', class: 'gname' }, cut(g.name)));
    return root;
  }

  async function open() {
    const host = document.getElementById('synergy-body');
    try { await load(); } catch { return host.replaceChildren(el('p', { className: 'hint', textContent: _('Sinerji verisi yüklenemedi.') })); }
    const input = el('input', { className: 'box', value: query, autocomplete: 'off', ariaLabel: _('Gem ara'), placeholder: _('Gem ara (ad, etki, etiket)') });
    const kindBox = el('div', { className: 'syn-states' }), stateBox = el('div', { className: 'syn-states' });
    const count = el('p', { className: 'sub syn-count' }), listBox = el('div', { className: 'syn-listbox' }), right = el('div', { className: 'syn-right' });
    let token = 0;
    const chip = (text, on, onclick) => el('button', { className: 'chip' + (on ? ' on' : ''), textContent: text, ariaPressed: String(on), onclick });
    const matches = () => {
      const words = foldTr(query.trim()).split(/\s+/).filter(Boolean);
      return gemsAll().filter(g => (kind === 'all' || (g.support ? 'support' : 'skill') === kind) && (!stateFilter || g.gives?.[stateFilter] || g.uses?.[stateFilter])
        && words.every(w => hay(g).includes(w))).sort(byName);
    };
    // Seçili satırı işaretler ve (gerekirse) görünür kaydırır; liste yeniden çizilmez.
    const mark = () => {
      for (const row of listBox.children) row.classList.toggle('on', row.dataset.id === picked);
      // Yalnız liste kutusu kayar (scrollIntoView sayfayı da kaydırırdı).
      const on = listBox.querySelector('.on');
      if (on) {
        const r = on.getBoundingClientRect(), b = listBox.getBoundingClientRect();
        if (r.top < b.top || r.bottom > b.bottom) listBox.scrollTop += (r.top - b.top) - (b.height - r.height) / 2;
      }
    };
    const pick = id => {
      picked = id;
      mark();
      paintRight();
      if (matchMedia('(max-width: 800px)').matches) right.scrollIntoView({ block: 'start' });
    };
    const paintList = () => {
      const list = matches();
      count.textContent = _p(list.length, '{0} gem');
      put(listBox, ...(list.length ? list.map(g => { const row = item(g, '', () => pick(g.id)); row.dataset.id = g.id; return row; })
        : [el('p', { className: 'hint', textContent: _('Eşleşen gem yok. Aramayı kısaltmayı ya da süzgeçleri kaldırmayı dene.') })]));
      mark();
    };
    const paintChips = () => {
      put(kindBox, ...[['all', _('Tümü')], ['skill', 'Skill'], ['support', 'Support']].map(([id, text]) => chip(text, kind === id, () => { kind = id; paintChips(); paintList(); })));
      const keys = Object.keys(states).filter(k => gemsAll().some(g => g.gives?.[k] || g.uses?.[k]));
      const select = el('select', { className: 'syn-state', ariaLabel: _('Duruma göre süz'), title: _('Duruma göre süz') },
        el('option', { value: '', textContent: _('Tüm durumlar') }), ...keys.map(k => el('option', { value: k, textContent: states[k][0] })));
      select.value = stateFilter;
      select.onchange = () => { stateFilter = select.value; paintList(); };
      put(stateBox, select);
    };
    function paintRight() {
      const g = meta(picked), mine = ++token;
      if (!g) return put(right, el('p', { className: 'hint', textContent: _('Soldan bir gem seç; birlikte çalıştığı skill ve support\'lar burada listelenir.') }));
      const body = el('div');
      put(right, el('div', { className: 'syn-main' }, icon(g.icon), el('div', {}, el('strong', { className: 'syn-title', textContent: g.name }),
        el('small', { className: 'sub', textContent: ` · ${g.support ? 'Support' : 'Skill'} gem · ` }), el('a', { className: 'syn-cardlink', href: href(g.id), textContent: _('Gem kartı ↗') }), about(g.id))), body);
      getGem(g.id).then(full => {
        if (mine !== token) return;
        const { needs, feeds, skipped } = collect(g, full);
        const group = (label, list, why) => list.length ? el('div', { className: 'syn-sub' }, el('small', { className: 'sub', textContent: `${label} (${list.length})` }),
          el('div', { className: 'syn-items' }, ...list.map(o => item(o, why(o), () => pick(o.id))))) : null;
        const groups = (list, why) => [group('Skill', list.filter(o => !o.support), why), group('Support', list.filter(o => o.support), why)];
        const listView = [
          ...(needs.length ? [el('h4', { textContent: _('Önce bunlar işine yarar') }), ...needs.map(n => el('div', { className: 'syn-row' },
            el('b', { textContent: `${states[n.state][0]}: ${useWord(n.type)}` }), evidence(g.id, 'uses', n.state),
            ...(n.list.length ? groups(n.list, () => states[n.state][1]) : [el('p', { className: 'hint', textContent: emptyHint(n.state) })])))] : []),
          ...(feeds.length ? [el('h4', { textContent: _('Bununla birlikte bunlar güçlenir') }), ...feeds.map(f => el('div', { className: 'syn-row' + (f.strength < 2 ? ' weak' : '') },
            el('b', { textContent: `${g.name} ${states[f.state][1]}` + (f.strength < 2 ? _(' (zayıf: yalnız hasar türünden)') : '') }),
            f.strength < 2 ? null : evidence(g.id, 'gives', f.state), ...groups(f.list, o => `${states[f.state][2]}: ${useWord(o.uses[f.state])}`)))] : []),
          ...(needs.length || feeds.length ? [] : [el('p', { className: 'sub', textContent: _('Bu gem için metinlerden okunabilen bir bağ yok.') })]),
          skipped ? el('p', { className: 'sub', textContent: _('{0} gem, bu gem ile uyumlu olmadığı için listelenmedi.', skipped) }) : null];
        const view = el('div', {});
        const drawView = () => put(view, ...(graphOn && (needs.length || feeds.length) ? [
          graph(g, needs, feeds, pick),
          el('p', { className: 'sub', textContent: _('Soldaki gem\'ler bunu hazırlar, sağdakiler bunun hazırladığını kullanır; kırmızı kesikli çizgi support\'un engellediği durumdur. Bir düğüme tıklayınca o gem seçilir.') })] : listView));
        const toggle = el('button', { className: 'chip' + (graphOn ? ' on' : ''), textContent: _('Grafik'), ariaPressed: String(graphOn),
          onclick: () => { graphOn = !graphOn; toggle.classList.toggle('on', graphOn); toggle.ariaPressed = String(graphOn); drawView(); } });
        drawView();
        body.replaceChildren(...(needs.length || feeds.length ? [toggle] : []), view);
      }, () => { if (mine === token) body.replaceChildren(el('p', { className: 'hint', textContent: _('Gem bilgisi yüklenemedi.') })); });
    }
    input.oninput = () => { query = input.value; paintList(); };
    paintChips(); paintList(); paintRight();
    host.replaceChildren(el('div', { className: 'syn-layout' }, el('div', { className: 'syn-left' }, input, kindBox, stateBox, count, listBox), right),
      el('p', { className: 'sub syn-note', textContent: NOTE }));
  }

  window.Synergy = { panel, card, open };
})();
