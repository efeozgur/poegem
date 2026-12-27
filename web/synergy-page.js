/* /sinerji sayfası: Harita (durum başına yaratan/kullanan), Gem ağı (akış grafiği), Kombo kurucu, Isı haritası.
   Hesaplar synergy-data.js'te, ortak yardımcılar synergy.js'te. Seçim adreste saklanır (?v=&gem=&c=), link paylaşılabilir. */
(() => {
  const D = SynergyData, S = Synergy;
  const VIEWS = ['harita', 'ag', 'kombo', 'isi'];
  const COMBO_KEY = 'poegems.syncombo';
  const emptyCombo = () => ({ skills: [], loose: [] });
  let states = null, view = 'ag', picked = '', openState = '', heatMode = 'gives', heatCell = null;
  let kind = 'all', stateFilter = '', query = '', sel = null, note = '', token = 0;
  let body = null, tabBar = null;
  let trail = [];   // Gem ağında "bunu merkeze al" ile geçilen gem'ler (geri dönüş için)

  const meta = id => byId.get(id);
  const slugOf = id => meta(id).slug;
  const idOf = slug => bySlug.get(slug)?.id;
  const isSupport = id => !!meta(id)?.support;
  const stateName = k => states[k]?.[0] || k;
  const fam = k => 'fam-' + (D.FAMILY[k] || 'other');
  const host = () => document.getElementById('synergy-body');
  const chip = (text, on, onclick) => el('button', { type: 'button', className: 'chip' + (on ? ' on' : ''), textContent: text, ariaPressed: String(on), onclick });
  const hint = text => el('p', { className: 'hint', textContent: text });

  /* ---------- kayıt ve adres ---------- */
  function readCombo(text) { return D.decode(text, idOf, isSupport); }
  function saveCombo() {
    try { localStorage.setItem(COMBO_KEY, D.encode(sel, slugOf)); } catch { /* kayıt kapalı olabilir */ }
  }
  function syncUrl() {
    const q = new URLSearchParams();
    if (view !== 'ag') q.set('v', view);
    if (view === 'ag' && picked) q.set('gem', slugOf(picked));
    if (view === 'kombo') { const c = D.encode(sel, slugOf); if (c) q.set('c', c); }
    const text = q.toString().replace(/%2C/g, ',').replace(/%7E/g, '~');
    history.replaceState(history.state, '', location.pathname + (text ? '?' + text : ''));
  }
  function readUrl() {
    const q = new URLSearchParams(location.search);
    if (sel === null) { let saved = ''; try { saved = localStorage.getItem(COMBO_KEY) || ''; } catch { /* boş */ } sel = readCombo(saved); }
    const v = q.get('v');
    if (v && VIEWS.includes(v)) view = v;
    if (q.get('gem') && idOf(q.get('gem'))) picked = idOf(q.get('gem'));
    if (q.get('c')) sel = readCombo(q.get('c'));   // yalnız bir şey değiştirilince kaydedilir
  }

  function go(next, gemId) {
    view = next;
    if (gemId) { picked = gemId; trail = []; }
    note = '';
    render();
    tabBar.scrollIntoView({ block: 'nearest' });
  }
  const copyLink = () => {
    const button = el('button', { type: 'button', className: 'chip', textContent: _('Linki kopyala') });
    button.onclick = () => navigator.clipboard.writeText(location.href)
      .then(() => { button.textContent = _('Kopyalandı'); }, () => { button.textContent = _('Kopyalanamadı'); });
    return button;
  };

  /* ---------- ortak parçalar ---------- */
  // Gem düğmesi: ikon, ad, (support ise rozet), isteğe bağlı kısa neden.
  const item = (g, why, onclick, title) => el('button', { type: 'button', className: 'syn-item', title: title || _('{0}: ağını göster', g.name), onclick },
    icon(g.icon), el('span', { className: 'syn-name', textContent: g.name }),
    g.support ? el('small', { className: 'syn-kind', textContent: 'Support' }) : null, why ? el('small', { className: 'syn-why', textContent: why }) : null);
  const grid = (list, why = () => '', onclick = g => go('ag', g.id), title) => el('div', { className: 'syn-grid' },
    ...list.map(g => item(g, why(g), () => onclick(g), title?.(g))));

  // Büyük gem kartı (boş durumlar ve öneriler): ikon, ad, bağlı olduğu iki durum.
  const stateHint = g => Object.keys({ ...g.gives, ...g.uses }).filter(k => states[k]).slice(0, 2).map(stateName).join(', ');
  const bigItem = (g, sub, onclick) => el('button', { type: 'button', className: 'sy-big', title: g.name, onclick },
    icon(g.icon), el('b', { textContent: g.name }), el('small', { textContent: sub ?? stateHint(g) }));
  // Örnek gem'ler: hem hazırlayan hem yararlanan skill'ler (boş durumlarda başlangıç noktası).
  const examples = () => S.gemsAll().filter(o => !o.support && Object.keys(o.uses || {}).length && Object.keys(o.gives || {}).length).sort(S.byName);
  const legend = () => el('div', { className: 'sy-legend' },
    ...[['w', _('Yalnız hasar türünden (zayıf)')], ['b', _('Support engelliyor')]]
      .map(([cls, text]) => el('span', {}, el('i', { className: cls }), el('span', { textContent: text }))));
  const how = text => el('p', { className: 'sy-how' }, el('b', { textContent: text[0] + ' ' }), el('span', { textContent: text[1] }));

  // Arama metni: ad, tür, etiketler ve bağlı olduğu durumların adları; büyük/küçük harf ve Türkçe karakter farkı yok.
  const haystack = new Map();
  const hay = g => {
    let text = haystack.get(g.id);
    if (text === undefined) {
      const keys = Object.keys({ ...g.gives, ...g.uses });
      text = foldTr([g.name, g.support ? 'support' : 'skill', g.type, ...(g.tags || []), ...keys.flatMap(k => [k, ...(states[k] || [])])].join(' '));
      haystack.set(g.id, text);
    }
    return text;
  };

  // Gem ağı ve Kombo sekmelerinin sol sütunu: arama + süzgeçler + liste. Döndürdüğü mark() seçili satırı yeniden işaretler.
  function picker(onPick, isOn) {
    const input = el('input', { type: 'search', className: 'box', value: query, autocomplete: 'off', ariaLabel: _('Gem ara'), placeholder: _('Gem ara (ad, etki, etiket)') });
    const kindBox = el('div', { className: 'syn-chips' }), count = el('p', { className: 'sub syn-count' }), listBox = el('div', { className: 'syn-listbox' });
    const matches = () => {
      const words = foldTr(query.trim()).split(/\s+/).filter(Boolean);
      return S.gemsAll().filter(g => (kind === 'all' || (g.support ? 'support' : 'skill') === kind) && (!stateFilter || g.gives?.[stateFilter] || g.uses?.[stateFilter])
        && words.every(w => hay(g).includes(w))).sort(S.byName);
    };
    const mark = () => {
      for (const row of listBox.children) row.classList.toggle('on', !!row.dataset.id && isOn(row.dataset.id));
      // Yalnız liste kutusu kayar (scrollIntoView sayfayı da kaydırırdı).
      const on = listBox.querySelector('.on');
      if (on) {
        const r = on.getBoundingClientRect(), b = listBox.getBoundingClientRect();
        if (r.top < b.top || r.bottom > b.bottom) listBox.scrollTop += (r.top - b.top) - (b.height - r.height) / 2;
      }
    };
    const paint = () => {
      const list = matches();
      count.textContent = _p(list.length, '{0} gem');
      put(listBox, ...(list.length ? list.map(g => { const row = item(g, '', () => onPick(g.id), g.name); row.dataset.id = g.id; return row; })
        : [hint(_('Eşleşen gem yok. Aramayı kısaltmayı ya da süzgeçleri kaldırmayı dene.'))]));
      mark();
    };
    const paintKinds = () => put(kindBox, ...[['all', _('Tümü')], ['skill', 'Skill'], ['support', 'Support']]
      .map(([id, text]) => chip(text, kind === id, () => { kind = id; paintKinds(); paint(); })));
    const keys = Object.keys(states).filter(k => S.gemsAll().some(g => g.gives?.[k] || g.uses?.[k]));
    const select = el('select', { className: 'syn-state', ariaLabel: _('Duruma göre süz'), title: _('Duruma göre süz') },
      el('option', { value: '', textContent: _('Tüm durumlar') }), ...keys.map(k => el('option', { value: k, textContent: stateName(k) })));
    select.value = stateFilter;
    select.onchange = () => { stateFilter = select.value; paint(); };
    input.oninput = () => { query = input.value; paint(); };
    paintKinds();
    const node = el('div', { className: 'syn-left' }, input, kindBox, select, count, listBox);
    return { node, mark, paint: () => { paint(); } };
  }

  /* ---------- 1) Harita ---------- */
  function drawMap(box) {
    const rows = D.stats(S.gemsAll(), Object.keys(states));
    const max = Math.max(1, ...rows.map(r => Math.max(r.givers.length + r.weak.length, r.users.length)));
    const tile = (value, label) => el('div', { className: 'syn-tile' }, el('strong', { textContent: String(value) }), el('span', { textContent: label }));
    const key = (cls, text) => el('span', { className: 'syn-key' }, el('i', { className: cls }), el('span', { textContent: text }));
    const bar = (cls, n) => {
      const node = el('i', { className: 'syn-bar ' + cls });
      node.style.width = (n / max * 100) + '%';
      return n ? node : null;
    };
    const list = el('div', { className: 'syn-chart' });
    const detail = r => el('div', { className: 'syn-detail' },
      ...[[_('Açıkça yaratanlar'), r.givers], [_('Yalnız hasar türünden yaratanlar'), r.weak], [_('Kullananlar'), r.users]].filter(([, l]) => l.length)
        .map(([label, l]) => el('div', {}, el('h4', { textContent: `${label} (${l.length})` }), grid(l, g => l === r.users ? S.useWord(g.uses[r.key]) : ''))),
      r.givers.length || r.weak.length ? null : hint(S.emptyHint(r.key)),
      r.users.length ? null : hint(_('Metinlerde bu durumu kullanan bir gem bulunamadı.')));
    const paint = () => put(list, ...rows.flatMap(r => {
      const made = r.givers.length + r.weak.length;
      const row = el('button', { type: 'button', className: 'syn-crow ' + fam(r.key) + (openState === r.key ? ' on' : ''), ariaExpanded: String(openState === r.key),
        title: _('{0}: {1} gem açıkça yaratır, {2} gem yalnız hasar türünden, {3} gem kullanır', stateName(r.key), r.givers.length, r.weak.length, r.users.length),
        onclick: () => { openState = openState === r.key ? '' : r.key; paint(); } },
      el('span', { className: 'syn-side gives' }, made ? el('b', { className: 't', textContent: _('{0} yaratır', made) }) : el('span', { className: 'sy-gap', textContent: _('yaratan yok') }), bar('weak', r.weak.length), bar('give', r.givers.length)),
      el('span', { className: 'syn-label' }, el('i', { className: 'syn-dot' }), el('span', { textContent: stateName(r.key) })),
      el('span', { className: 'syn-side uses' }, bar('use', r.users.length), r.users.length ? el('b', { className: 't', textContent: _('{0} kullanır', r.users.length) }) : el('span', { className: 'sy-gap', textContent: _('kullanan yok') })));
      return openState === r.key ? [row, detail(r)] : [row];
    }));
    paint();
    put(box, el('div', { className: 'syn-tiles' }, tile(S.gemsAll().length, _('sinerjisi olan gem')), tile(D.linkCount(rows), _('açık bağ (yaratan → kullanan)')),
      tile(rows.length, _('durum'))),
    el('div', { className: 'syn-legend' }, key('give', _('Açıkça yaratan')), key('weak', _('Yalnız hasar türünden')), key('use', _('Kullanan'))),
    how([_('Ne görüyorum?'), _('Her satır bir durum (Donma, Şok…). Solda onu yaratan, sağda onu kullanan gem sayısı var. Bir satıra tıkla: gem\'ler açılır, bir gem\'e tıklarsan ağını görürsün.')]), list);
  }

  /* ---------- 2) Gem ağı ---------- */
  const SVG = 'http://www.w3.org/2000/svg';
  const svg = (tag, attrs = {}, ...children) => {
    const node = document.createElementNS(SVG, tag);
    for (const k in attrs) node.setAttribute(k, attrs[k]);
    node.append(...children);
    return node;
  };
  const cut = (text, n) => text.length > n ? text.slice(0, n - 1) + '…' : text;
  const curve = (x1, y1, x2, y2) => `M${x1} ${y1} C${(x1 + x2) / 2} ${y1} ${(x1 + x2) / 2} ${y2} ${x2} ${y2}`;
  const press = (node, action) => {
    node.addEventListener('click', action);
    node.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); action(); } });
  };
  // Düğüm içindeki gem: ikon + ad.
  function gemBox(x, y, w, g, cls, chars) {
    const node = svg('g', { class: 'gn ' + cls, tabindex: '0', role: 'button', 'aria-label': g.name },
      svg('rect', { x, y: y - 16, width: w, height: 32, rx: 7, class: 'gbox' }));
    if (g.icon) node.append(svg('image', { href: g.icon, x: x + 5, y: y - 12, width: 24, height: 24 }));
    node.append(svg('text', { x: x + 34, y: y + 4, class: 'gname' }, cut(g.name, chars)), svg('title', {}, g.name));
    return node;
  }

  function flowSvg(g, flow, onPick, onMore) {
    const p = D.layout(flow);
    // Sütunlar (viewBox 880): gem 0-200, durum 232-352, merkez 372-508, durum 528-648, gem 680-880.
    const root = svg('svg', { viewBox: `0 0 880 ${p.height}`, class: 'syn-graph', role: 'group', 'aria-label': _('{0} için sinerji grafiği', g.name) });
    const edges = svg('g'), nodes = svg('g');
    root.append(edges, nodes);
    const parts = new Map();           // durum anahtarı ('L:freeze') -> o yoldaki öğeler
    let pinned = [null, null];          // tıklanan yol: fare ayrılınca ona dönülür
    const focus = (key, gemId) => {
      root.classList.toggle('hl', !!key);
      for (const [k, list] of parts) for (const [node, id] of list) node.classList.toggle('on', k === key && (!gemId || !id || id === gemId));
    };
    const side = (groups, isLeft) => groups.forEach(group => {
      const key = (isLeft ? 'L:' : 'R:') + group.state, cls = fam(group.state) + (group.blocked ? ' bad' : '') + (group.weak ? ' weak' : '');
      const list = [];
      parts.set(key, list);
      const add = (parent, node, id) => { parent.append(node); list.push([node, id]); };
      const sx = isLeft ? 232 : 528;
      add(edges, svg('path', { d: isLeft ? curve(352, group.y, 372, p.cy) : curve(508, p.cy, 528, group.y), class: 'ge ' + cls }), null);
      const pill = svg('g', { class: 'gstate ' + cls, tabindex: '0', role: 'button' },
        svg('rect', { x: sx, y: group.y - 15, width: 120, height: 30, rx: 15, class: 'gbox' }),
        svg('text', { x: sx + 60, y: group.y + 4, 'text-anchor': 'middle', class: 'gsub' }, cut((group.blocked ? '⛔ ' : '') + stateName(group.state).replace(/ \(.*\)$/, ''), 19)),
        svg('title', {}, group.blocked ? _('{0}: bu support engelliyor', stateName(group.state)) : stateName(group.state)));
      add(nodes, pill, null);
      const enter = gemId => () => focus(key, gemId);
      const leave = () => focus(...pinned);
      pill.addEventListener('pointerenter', enter(null));
      pill.addEventListener('focus', enter(null));
      pill.addEventListener('pointerleave', leave);
      press(pill, () => { pinned = [key, null]; focus(key, null); });
      for (const it of group.items) {
        const id = it.gem?.id || null;
        add(edges, svg('path', { d: isLeft ? curve(200, it.y, 232, group.y) : curve(648, group.y, 680, it.y), class: 'ge ' + cls }), id);
        let node;
        if (it.gem) {
          node = gemBox(isLeft ? 0 : 680, it.y, 200, it.gem, cls + (it.gem.support ? ' sup' : ''), 22);
          node.addEventListener('pointerenter', enter(id));
          node.addEventListener('focus', enter(id));
          node.addEventListener('pointerleave', leave);
          press(node, () => { pinned = [key, id]; focus(key, id); onPick(id, group, isLeft); });
        } else {
          node = svg('g', { class: 'gn more ' + cls, tabindex: '0', role: 'button' },
            svg('rect', { x: isLeft ? 110 : 680, y: it.y - 13, width: 90, height: 26, rx: 13, class: 'gbox' }),
            svg('text', { x: isLeft ? 155 : 725, y: it.y + 4, 'text-anchor': 'middle', class: 'gsub' }, _('+{0} tane daha', it.more)));
          press(node, () => onMore(group, isLeft));
        }
        add(nodes, node, id);
      }
    });
    side(p.left, true);
    side(p.right, false);
    // Bir taraf boşsa sütun boş kalmasın, nedeni yazsın.
    if (!p.left.length) nodes.append(svg('text', { x: 100, y: p.cy + 4, 'text-anchor': 'middle', class: 'gempty' }, _('Hazırlık gerektirmiyor')));
    if (!p.right.length) nodes.append(svg('text', { x: 780, y: p.cy + 4, 'text-anchor': 'middle', class: 'gempty' }, _('Hazırladığını kullanan yok')));
    const center = svg('g', { class: 'gcenter' }, svg('rect', { x: 372, y: p.cy - 36, width: 136, height: 72, rx: 12, class: 'gbox' }));
    if (g.icon) center.append(svg('image', { href: g.icon, x: 424, y: p.cy - 31, width: 32, height: 32 }));
    center.append(svg('text', { x: 440, y: p.cy + 22, 'text-anchor': 'middle', class: 'gname' }, cut(g.name, 19)), svg('title', {}, g.name));
    nodes.append(center);
    root.unpin = () => { pinned = [null, null]; focus(null); };
    return root;
  }

  // Dar ekranda aynı akış yukarıdan aşağıya: hazırlayanlar -> seçili gem -> yararlananlar.
  function flowStack(g, flow, onPick, onMore) {
    const group = (gr, isLeft) => el('div', { className: 'syn-fgroup ' + fam(gr.state) + (gr.blocked ? ' bad' : '') },
      el('span', { className: 'syn-pill', textContent: (gr.blocked ? '⛔ ' : '') + stateName(gr.state) }),
      el('div', { className: 'syn-grid' }, ...gr.gems.map(o => item(o, '', () => onPick(o.id, gr, isLeft), _('{0}: neden bağlı?', o.name))),
        gr.more ? el('button', { type: 'button', className: 'chip', textContent: _('+{0} tane daha', gr.more), onclick: () => onMore(gr, isLeft) }) : null));
    return el('div', { className: 'syn-stack' }, ...flow.left.map(gr => group(gr, true)),
      flow.left.length ? el('div', { className: 'syn-down', textContent: '↓' }) : null,
      el('div', { className: 'syn-core' }, icon(g.icon), el('strong', { textContent: g.name })),
      flow.right.length ? el('div', { className: 'syn-down', textContent: '↓' }) : null, ...flow.right.map(gr => group(gr, false)));
  }

  // Tıklanan bağın tek cümlelik açıklaması, oyundaki satırlar ve "merkeze al" düğmesi. Ekranın altına yapışır.
  function explainBox(center, onCenter, onClose) {
    const box = el('div', { className: 'syn-explain', hidden: true, ariaLive: 'polite' });
    let mine = 0;
    const close = () => { mine++; box.hidden = true; onClose(); };
    const show = (other, state, isLeft) => {
      const turn = ++mine;
      const from = isLeft ? other : center, to = isLeft ? center : other;
      const sentence = to.spare?.[state] === 'bypass' ? _('{0} {1} → {2} bunu harcayıp cooldown\'ını atlatabilir; onsuz da kullanılır.', from.name, states[state][1], to.name)
        : to.spare?.[state] ? _('{0} {1} → {2} bunu harcayıp ek etkisini açar; onsuz da çalışır.', from.name, states[state][1], to.name)
        : to.uses?.[state] === 'consume' ? _('{0} {1} → {2} bunu tüketir ya da ister.', from.name, states[state][1], to.name)
        : _('{0} {1} → {2} o durumda güçlenir.', from.name, states[state][1], to.name);
      const lines = el('div');
      box.hidden = false;
      put(box, el('button', { type: 'button', className: 'mini syn-close', textContent: '✕', title: _('Kapat'), onclick: close }),
        el('p', { className: 'syn-sentence ' + fam(state) }, el('i', { className: 'syn-dot' }), el('strong', { textContent: ' ' + sentence })),
        from.gives?.[state] === 1 ? el('p', { className: 'sub warn', textContent: _('Zayıf bağ: {0} bu durumu yalnız hasar türü sayesinde yaratabilir.', from.name) }) : null,
        lines,
        el('div', { className: 'syn-chips' }, chip(_('{0} merkeze alınsın', other.name), false, () => onCenter(other.id)),
          el('a', { className: 'chip', href: href(other.id), textContent: _('Gem kartı ↗') })));
      Promise.all([[from, 'gives'], [to, 'uses']].map(([o, field]) => getGem(o.id).then(gem => ({ gem, row: gem[field]?.[state]?.[1] }), () => null))).then(found => {
        if (turn !== mine) return;
        put(lines, ...found.filter(f => f?.row).map(f => el('p', { className: 'syn-line' }, el('b', { textContent: f.gem.name + ': ' }), tx(f.gem, f.row))));
      });
    };
    return { box, show };
  }

  // Oyun bir skill'e aynı kategoriden (I / II / III) yalnız bir support takmaya izin verir.
  const hasFamily = (skill, id) => skill.supports.some(x => BuildSummary.clash(meta(x), meta(id)));

  function addToCombo(g) {
    if (g.support) {
      if (sel.loose.includes(g.id) || sel.skills.some(s => s.supports.includes(g.id))) return Promise.resolve(_('{0} zaten komboda.', g.name));
      return Promise.all(sel.skills.map(s => getGem(s.id))).then(fulls => {
        const fits = sel.skills.filter((s, i) => fulls[i].supports?.includes(g.id));
        const target = fits.find(s => s.supports.length < 5 && !hasFamily(s, g.id));
        if (!target && fits.some(s => hasFamily(s, g.id))) return _('{0} takılamadı: uyumlu skill\'de aynı kategoriden bir support zaten var.', g.name);
        if (target) target.supports.push(g.id); else if (sel.loose.length < 5) sel.loose.push(g.id); else return _('Komboda boş support yeri yok.');
        saveCombo();
        return target ? _('{0} → {1} skill\'ine takıldı.', g.name, meta(target.id).name) : _('{0} eklendi; uyumlu bir skill ekleyince bağlayabilirsin.', g.name);
      });
    }
    if (sel.skills.some(s => s.id === g.id)) return Promise.resolve(_('{0} zaten komboda.', g.name));
    if (sel.skills.length >= 6) return Promise.resolve(_('En çok 6 skill eklenebilir.'));
    sel.skills.push({ id: g.id, supports: [] });
    saveCombo();
    return Promise.resolve(_('{0} komboya eklendi.', g.name));
  }

  // Oyun metni seçili dilde (çevirisi yoksa İngilizce).
  function about(id) {
    const box = el('p', { className: 'syn-about' });
    getGem(id).then(gem => { const text = gem.effects[0]?.description; if (text) box.textContent = shown(gem, text); }, () => {});
    return box;
  }

  function netPanel(right, mark) {
    const g = meta(picked), mine = ++token;
    if (!g) {
      const list = examples();
      return put(right, el('h3', { className: 'sy-h', textContent: _('Bir gem seçerek başla') }),
        hint(_('Soldan bir gem seç ya da aşağıdaki örneklerden birine bas: birlikte çalıştığı skill ve support\'lar grafik olarak burada görünür.')),
        el('div', { className: 'sy-bigs' }, ...list.slice(0, 8).map(o => bigItem(o, undefined, () => go('ag', o.id)))),
        el('div', { className: 'syn-chips' }, chip(_('🎲 Rastgele bir gem'), false, () => go('ag', list[Math.floor(Math.random() * list.length)].id))));
    }
    const content = el('div'), said = el('small', { className: 'sub', ariaLive: 'polite' });
    const summary = el('p', { className: 'sy-sum', hidden: true });
    const move = id => { picked = id; mark(); netPanel(right, mark); syncUrl(); right.scrollIntoView({ block: 'nearest' }); };
    const back = trail.length ? el('button', { type: 'button', className: 'chip syn-back', textContent: _('← Geri: {0}', meta(trail.at(-1)).name),
      onclick: () => move(trail.pop()) }) : null;
    put(right, el('div', {}, back), el('div', { className: 'syn-main' }, icon(g.icon),
      el('div', {}, el('strong', { className: 'syn-title', textContent: g.name }), el('small', { className: 'sub', textContent: ` · ${g.support ? 'Support' : 'Skill'} gem` }), summary, about(g.id),
        el('div', { className: 'syn-chips' }, chip(_('+ Komboya ekle'), false, () => addToCombo(g).then(text => { said.textContent = text; })),
          el('a', { className: 'chip', href: href(g.id), textContent: _('Gem kartı ↗') }), el('a', { className: 'chip', href: L('/mekanik') + '?' + new URLSearchParams({ id: 'gem:' + g.id }), textContent: _('Bununla build keşfet') }), copyLink(), said))), content);
    getGem(g.id).then(full => {
      if (mine !== token) return;
      const { needs, feeds, skipped } = S.collect(g, full);
      const sections = new Map();
      let explain = null, svgFlow = null;
      const groups = (list, why, state, isLeft) => [['Skill', list.filter(o => !o.support)], ['Support', list.filter(o => o.support)]].filter(([, l]) => l.length)
        .map(([label, l]) => el('div', { className: 'syn-sub' }, el('small', { className: 'sub', textContent: `${label} (${l.length})` }),
          grid(l, why, o => explain.show(o, state, isLeft), o => _('{0}: neden bağlı?', o.name))));
      const section = (key, title, cls, ...parts) => {
        const node = el('div', { className: 'syn-card ' + cls }, el('h4', { textContent: title }), ...parts);
        sections.set(key, node);
        return node;
      };
      const lists = el('div', { className: 'syn-full' },
        ...(needs.length ? [el('h3', { textContent: _('Önce bunlar işine yarar') }), ...needs.map(n => section('L:' + n.state, `${stateName(n.state)}: ${S.useWord(n.type)}`, fam(n.state),
          ...(n.list.length ? groups(n.list, () => states[n.state][1], n.state, true) : [hint(S.emptyHint(n.state))])))] : []),
        ...(feeds.length ? [el('h3', { textContent: _('Bununla birlikte bunlar güçlenir') }), ...feeds.map(f => section('R:' + f.state,
          `${g.name} ${states[f.state][1]}` + (f.strength < 2 ? _(' (zayıf: yalnız hasar türünden)') : ''), fam(f.state),
          ...groups(f.list, o => S.useWord(o.uses[f.state]), f.state, false)))] : []),
        skipped ? el('p', { className: 'sub', textContent: _('{0} gem, bu gem ile uyumlu olmadığı için listelenmedi.', skipped) }) : null);
      const blocks = (g.blocks || []).filter(k => states[k]);
      if (!needs.length && !feeds.length && !blocks.length) return put(content, hint(_('Bu gem için metinlerden okunabilen bir bağ yok.')));
      const count = list => new Set(list.flatMap(x => x.list.map(o => o.id))).size;
      const nPrep = count(needs), nFeed = count(feeds);
      summary.replaceChildren(el('span', { className: 'gv', textContent: _p(nPrep, '{0} gem bunu hazırlar') }), ' · ',
        el('span', { className: 'us', textContent: _p(nFeed, '{0} gem bununla güçlenir') }));
      summary.hidden = false;
      const flow = D.flow(needs, feeds, blocks);
      explain = explainBox(g, id => { trail.push(g.id); move(id); }, () => svgFlow.unpin());
      const fold = el('details', { className: 'sy-fold' }, el('summary', { textContent: _('Tam listeyi göster') }), lists);
      const more = (group, isLeft) => { fold.open = true; sections.get((isLeft ? 'L:' : 'R:') + group.state)?.scrollIntoView({ block: 'nearest', behavior: 'smooth' }); };
      const show = (id, group, isLeft) => explain.show(meta(id), group.state, isLeft);
      svgFlow = flowSvg(g, flow, show, more);
      put(content, el('div', { className: 'syn-canvas' },
        el('div', { className: 'syn-heads' }, el('span', { textContent: '◀ ' + _('Hazırlayanlar') }), el('span', { textContent: _('Seçili gem') }), el('span', { textContent: _('Yararlananlar') + ' ▶' })),
        svgFlow, flowStack(g, flow, show, more)),
      legend(), fold, explain.box);
    }, () => { if (mine === token) put(content, hint(_('Gem bilgisi yüklenemedi.'))); });
  }

  function drawNet(box) {
    const right = el('div', { className: 'syn-right' });
    const list = picker(id => {
      picked = id;
      trail = [];
      list.mark();
      netPanel(right, list.mark);
      syncUrl();
      if (matchMedia('(max-width: 900px)').matches) right.scrollIntoView({ block: 'start' });
    }, id => id === picked);
    put(box, el('div', { className: 'syn-layout' }, list.node, right));
    list.paint();
    netPanel(right, list.mark);
  }

  /* ---------- 3) Kombo ---------- */
  function comboSvg(result) {
    const gems = result.gems, W = 760, H = gems.length > 6 ? 520 : 400, cx = W / 2, cy = H / 2;
    const at = new Map(gems.map((g, i) => {
      const a = -Math.PI / 2 + (gems.length === 2 ? Math.PI / 2 : 0) + i / gems.length * Math.PI * 2;
      return [g.id, [cx + Math.cos(a) * (W / 2 - 105), cy + Math.sin(a) * (H / 2 - 40)]];
    }));
    const root = svg('svg', { viewBox: `0 0 ${W} ${H}`, class: 'syn-graph syn-ring', role: 'group', 'aria-label': _('Kombo grafiği') });
    root.append(svg('defs', {}, ...['arrow', 'arrow-bad'].map(id => svg('marker', { id: 'syn-' + id, viewBox: '0 0 10 10', refX: '8', refY: '5', markerWidth: '7', markerHeight: '7', orient: 'auto-start-reverse' },
      svg('path', { d: 'M0 0L10 5L0 10z', class: id })))));
    // Aynı iki gem arasındaki durumlar tek çizgide toplanır.
    const pairs = new Map();
    for (const l of result.links) {
      const key = l.a.id + '>' + l.b.id;
      if (!pairs.has(key)) pairs.set(key, []);
      pairs.get(key).push(l);
    }
    const labels = svg('g');
    for (const list of pairs.values()) {
      const [x1, y1] = at.get(list[0].a.id), [x2, y2] = at.get(list[0].b.id);
      const dx = x2 - x1, dy = y2 - y1, len = Math.hypot(dx, dy) || 1;
      const mx = (x1 + x2) / 2 - dy / len * 34, my = (y1 + y2) / 2 + dx / len * 34;
      // Ok ucu düğüm kutusunun dışında bitsin.
      const trim = Math.min(.45, 1 / Math.max(Math.abs(x2 - mx) / 96, Math.abs(y2 - my) / 22, 1));
      const ex = x2 + (mx - x2) * trim, ey = y2 + (my - y2) * trim;
      const bad = list.every(l => l.blocked), weak = list.every(l => l.strength < 2);
      const text = [...new Set(list.map(l => (l.blocked ? '⛔ ' : '') + stateName(l.state).replace(/ \(.*\)$/, '')))].join(', ');
      root.append(svg('path', { d: `M${x1} ${y1} Q${mx} ${my} ${ex} ${ey}`, class: `ge ${fam(list[0].state)}${bad ? ' bad' : ''}${weak ? ' weak' : ''}`, 'marker-end': `url(#syn-${bad ? 'arrow-bad' : 'arrow'})` },
        svg('title', {}, `${list[0].a.name} → ${list[0].b.name}: ${text}`)));
      labels.append(svg('text', { x: (x1 + 2 * mx + x2) / 4, y: (y1 + 2 * my + y2) / 4, 'text-anchor': 'middle', class: 'gedge' }, cut(text, 34)));
    }
    for (const g of gems) {
      const [x, y] = at.get(g.id);
      const node = gemBox(x - 92, y, 184, g, g.support ? 'sup' : '', 19);
      press(node, () => go('ag', g.id));
      root.append(node);
    }
    root.append(labels);
    return root;
  }

  function drawCombo(box) {
    const right = el('div', { className: 'syn-right' });
    const said = el('p', { className: 'sub syn-said', ariaLive: 'polite', textContent: note });
    const inCombo = id => sel.skills.some(s => s.id === id || s.supports.includes(id)) || sel.loose.includes(id);
    const changed = () => { saveCombo(); syncUrl(); paintTabs(); list.mark(); paint(); };
    const add = id => addToCombo(meta(id)).then(text => { said.textContent = note = text; changed(); });
    const list = picker(add, inCombo);

    function paint() {
      const mine = ++token;
      Promise.all(sel.skills.map(s => getGem(s.id))).then(fulls => {
        if (mine !== token) return;
        const result = D.combo(sel, byId, S.gemsAll());
        const all = sel.skills.map(s => s.id).concat(sel.skills.flatMap(s => s.supports), sel.loose);
        const supportCount = sel.skills.reduce((n, s) => n + s.supports.length, 0) + sel.loose.length;
        const step = (n, done, title, text) => el('div', { className: 'sy-step' + (done ? ' done' : '') }, el('span', { className: 'n', textContent: done ? '✓' : String(n) }),
          el('div', {}, el('b', { textContent: title }), el('small', { textContent: text })));
        const steps = el('div', { className: 'sy-steps' }, step(1, sel.skills.length > 0, _('Skill ekle'), sel.skills.length ? _p(sel.skills.length, '{0} skill eklendi (en çok 6)') : _('Soldan bir skill seç (en çok 6)')),
          step(2, supportCount > 0, _('Support tak'), supportCount ? _p(supportCount, '{0} support takıldı (skill başına 5)') : _('Skill\'in altındaki listeden support seç')),
          step(3, false, _('Sonucu oku'), _('Eksik halka ve öneriler aşağıda')));
        if (!all.length) return put(right, said, steps, hint(_('Soldan skill ve support ekle: aralarındaki bağlar, eksik halkalar ve tamamlayıcı öneriler burada görünür.')),
          el('h3', { className: 'sy-h', textContent: _('Hızlı başla') }), el('div', { className: 'sy-bigs' }, ...examples().slice(0, 8).map(o => bigItem(o, undefined, () => add(o.id)))));
        const remove = id => { sel.skills = sel.skills.filter(s => s.id !== id); for (const s of sel.skills) s.supports = s.supports.filter(x => x !== id); sel.loose = sel.loose.filter(x => x !== id); changed(); };
        const x = id => el('button', { type: 'button', className: 'mini', textContent: '✕', title: _('{0} çıkar', meta(id).name), onclick: () => remove(id) });
        const supportChip = id => el('span', { className: 'syn-chip' }, icon(meta(id).icon), el('a', { href: href(id), textContent: meta(id).name }), x(id));
        const slots = el('div', { className: 'syn-slots' }, ...sel.skills.map((s, i) => el('div', { className: 'syn-slot' },
          el('div', { className: 'syn-slothead' }, icon(meta(s.id).icon), el('a', { href: href(s.id), textContent: meta(s.id).name }), x(s.id)),
          el('div', { className: 'syn-chips' }, ...s.supports.map(supportChip)),
          s.supports.length < 5 ? (() => {
            const options = (fulls[i].supports || []).map(meta).filter(o => o && (!inCombo(o.id) || sel.loose.includes(o.id)) && !hasFamily(s, o.id)
              && (o.gives || o.uses || o.blocks?.length)).sort(S.byName);
            const pick = el('select', { className: 'syn-state', ariaLabel: _('{0} için support ekle', meta(s.id).name) },
              el('option', { value: '', textContent: _('+ support ekle') }), ...options.map(o => el('option', { value: o.id, textContent: o.name })));
            pick.onchange = () => { if (pick.value) { s.supports.push(pick.value); sel.loose = sel.loose.filter(x => x !== pick.value); changed(); } };
            return options.length ? pick : null;
          })() : null)),
        ...(sel.loose.length ? [el('div', { className: 'syn-slot loose' }, el('small', { className: 'sub', textContent: _('Skill\'e bağlanmamış support\'lar') }),
          el('div', { className: 'syn-chips' }, ...sel.loose.map(supportChip)))] : []));
        const meter = el('i');
        meter.style.width = (result.total ? result.met / result.total * 100 : 0) + '%';
        const MARK = { ok: ['✓', _('komboda açıkça yaratılıyor')], weak: ['◐', _('yalnız hasar türünden yaratılıyor')],
          open: ['✗', _('komboda yaratan yok')], spare: ['ℹ', _('zorunlu değil, onsuz da çalışır')], external: ['○', _('gem\'lerden gelmez (pasif, eşya ya da öldürme)')] };
        const needRows = result.needs.map(n => el('li', { className: 'need-' + n.status },
          el('b', { textContent: MARK[n.status][0] }), el('span', { textContent: _('{0} → {1}: {2}', meta(n.id).name, stateName(n.state), MARK[n.status][1]) })));
        const warnings = [...sel.skills.flatMap(s => Anti.check(meta(s.id), s.supports, byId)),
          ...Anti.build(sel.skills.map(s => ({ gem: s.id, supports: s.supports })), byId)];
        const compatible = new Set(fulls.flatMap(f => f.supports || []));
        const ideas = D.suggest(result, S.gemsAll(), o => !o.support || compatible.has(o.id));
        const openStates = [...new Set(result.needs.filter(n => n.status === 'open').map(n => stateName(n.state).replace(/ \(.*\)$/, '')))];
        const verdict = el('div', { className: 'sy-verdict' }, el('strong', { textContent: result.total ? `${result.met} / ${result.total}` : '—' }),
          el('div', {}, el('b', { textContent: !result.total ? _('Seçtiğin skill\'lerin yaratılmasını istediği bir durum yok.')
            : result.met === result.total ? _('İhtiyaçların hepsi karşılanıyor.') : _('{1} ihtiyaçtan {0} tanesi karşılanıyor.', result.met, result.total) }),
          el('div', { className: 'syn-meter' }, meter), openStates.length ? el('small', { textContent: _('Eksik: {0}', openStates.join(', ')) }) : null));
        put(right, said, steps, verdict, el('div', { className: 'syn-top' }, el('div', { className: 'syn-chips' }, copyLink(),
          chip(_('Komboyu temizle'), false, () => { sel = emptyCombo(); note = ''; said.textContent = ''; changed(); }))),
        slots,
        result.links.length ? el('div', { className: 'syn-canvas' }, comboSvg(result)) : hint(_('Seçtiğin gem\'ler arasında metinlerden okunabilen bir bağ yok.')),
        result.links.length ? el('ul', { className: 'syn-linklist' }, ...result.links.map(l => el('li', { className: fam(l.state) + (l.blocked ? ' bad' : '') },
          el('span', { textContent: `${l.blocked ? '⛔ ' : ''}${l.a.name} → ${l.b.name}` }), el('small', { className: 'sub', textContent: ' ' + stateName(l.state) })))) : null,
        ...warnings.map(w => el('p', { className: 'sub warn' + (w.level === 'block' ? ' anti-block' : ''), textContent: w.text })),
        needRows.length ? el('h3', { textContent: _('İhtiyaçlar') }) : null, needRows.length ? el('ul', { className: 'syn-needs' }, ...needRows) : null,
        ideas.length ? el('h3', { textContent: _('Komboyu tamamlayabilecek gem\'ler') }) : null,
        ideas.length ? el('div', { className: 'syn-grid syn-ideas' }, ...ideas.map(s => item(s.gem, [
          s.fills.length ? _('eksik: {0}', s.fills.map(stateName).join(', ')) : '',
          s.uses.length ? _('kullanır: {0}', s.uses.map(stateName).join(', ')) : ''].filter(Boolean).join(' · '), () => add(s.gem.id), _('{0}: komboya ekle', s.gem.name)))) : null);
      }, () => { if (mine === token) put(right, hint(_('Gem bilgisi yüklenemedi.'))); });
    }
    put(box, el('div', { className: 'syn-layout' }, list.node, right));
    list.paint();
    paint();
  }

  /* ---------- 4) Isı haritası ---------- */
  function drawHeat(box) {
    const rows = D.stats(S.gemsAll(), Object.keys(states));
    const out = el('div');
    const paint = () => {
      const m = D.matrix(rows, heatMode);
      const detail = el('div', { className: 'syn-detail' });
      const showCell = () => {
        const row = heatCell && m.rows.find(r => r.key === heatCell.state), list = row?.cols[m.columns.indexOf(heatCell?.tag)];
        put(detail, ...(list?.length ? [el('h4', { textContent: `${stateName(heatCell.state)} · ${heatCell.tag} (${list.length})` }), grid(list)] : []));
        for (const b of table.querySelectorAll('button')) b.classList.toggle('on', !!heatCell && b.dataset.cell === heatCell.state + '|' + heatCell.tag);
      };
      const table = el('table', { className: 'syn-heat' },
        el('thead', {}, el('tr', {}, el('th', { textContent: _('Durum') }), ...m.columns.map(c => el('th', { textContent: c })))),
        el('tbody', {}, ...m.rows.map(r => el('tr', {}, el('th', { scope: 'row', className: fam(r.key) }, el('i', { className: 'syn-dot' }), el('span', { textContent: stateName(r.key) })),
          ...r.cols.map((list, i) => {
            const n = list.length, tag = m.columns[i];
            if (!n) return el('td', { className: 'zero', textContent: '·' });
            const button = el('button', { type: 'button', textContent: String(n), title: `${stateName(r.key)} · ${tag}: ${n}`,
              onclick: () => { heatCell = { state: r.key, tag }; showCell(); detail.scrollIntoView({ block: 'nearest', behavior: 'smooth' }); } });
            button.dataset.cell = r.key + '|' + tag;
            button.style.setProperty('--a', (0.12 + 0.88 * Math.sqrt(n / m.max)).toFixed(2));
            if (Math.sqrt(n / m.max) > .55) button.classList.add('hot');
            return el('td', {}, button);
          })))));
      put(out, el('div', { className: 'syn-chips' },
        chip(_('Açıkça yaratanlar'), heatMode === 'gives', () => { heatMode = 'gives'; heatCell = null; paint(); }),
        chip(_('Kullananlar'), heatMode === 'uses', () => { heatMode = 'uses'; heatCell = null; paint(); })),
      el('div', { className: 'syn-heatwrap' }, table), detail);
      showCell();
    };
    put(box, how([_('Nasıl okunur?'), _('Satırlar durumlar, sütunlar etiketler. Örnek: "Donma" satırı ile "Cold" sütununun kesiştiği sayı, Cold etiketli kaç gem\'in donma yarattığını (ya da kullandığını) gösterir. Sayıya tıkla: gem\'ler listelenir.')]), out);
    paint();
  }

  /* ---------- sayfa ---------- */
  const TABS = [['ag', _('Gem\'in eşleri')], ['kombo', _('Kombo kontrolü')], ['harita', _('Genel bakış')], ['isi', _('Etiket tablosu · gelişmiş')]];
  const ASKS = [['ag', '🔎', _('Bir gem\'in eşlerini bul'), _('Bir skill seç, onunla çalışanları gör')],
    ['kombo', '🧩', _('Kombonu kontrol et'), _('Skill\'lerini ekle, eksik halkayı bul')],
    ['harita', '🗺️', _('Genel durumu gör'), _('Hangi durumu kim yaratıyor, kim kullanıyor')]];
  const HOW = {
    ag: [_('Ne görüyorum?'), _('Seçtiğin gem\'in solunda onu hazırlayanlar, sağında ondan yararlananlar var. Bir gem\'e tıklarsan neden bağlı olduklarını okursun.')],
    kombo: [_('Ne yapabilirim?'), _('Soldan skill\'lerini ekle, uyumlu support\'ları tak. Sağda kombonun eksiklerini ve önerileri görürsün. Kombon bu tarayıcıda saklanır.')],
    harita: null, isi: null };
  let askBox = null, howBox = null;
  function paintTabs() {
    if (askBox) put(askBox, ...ASKS.map(([id, emoji, title, text]) => el('button', { type: 'button', className: 'sy-ask' + (view === id ? ' on' : ''), onclick: () => go(id) },
      el('span', { className: 'ic', textContent: emoji }), el('span', {}, el('b', { textContent: title }), el('small', { textContent: text })))));
    if (howBox) put(howBox, ...(HOW[view] ? [how(HOW[view])] : []));
    put(tabBar, ...TABS.map(([id, text]) => {
      const tab = el('button', { type: 'button', className: 'syn-tab' + (view === id ? ' on' : '') + (id === 'isi' ? ' adv' : ''), textContent: id === 'kombo' && sel.skills.length + sel.loose.length
        ? `${text} (${sel.skills.length + sel.loose.length + sel.skills.reduce((n, s) => n + s.supports.length, 0)})` : text, onclick: () => go(id) });
      tab.setAttribute('aria-current', view === id ? 'page' : 'false');
      return tab;
    }));
  }
  function render() {
    token++;
    paintTabs();
    ({ harita: drawMap, ag: drawNet, kombo: drawCombo, isi: drawHeat })[view](body);
    syncUrl();
  }

  // Başlığın iki yanında gerçek gem simgeleri (süs).
  function paintHero() {
    const pick = names => names.map(n => S.gemsAll().find(g => g.name === n)).filter(g => g?.icon);
    const medal = ([g, size]) => el('span', { className: 'pl-hmedal', style: `--s:${size}px` }, el('img', { src: g.icon, alt: '' }));
    const side = (id, names, sizes) => put(document.getElementById(id), ...pick(names).map((g, i) => medal([g, sizes[i]])));
    side('syn-gems-l', ['Freezing Trap', 'Frost Bomb', 'Arc'], [44, 56, 70]);
    side('syn-gems-r', ['Concussive Trap', 'Fireball', 'Spark'], [70, 56, 44]);
  }
  // "Bu sayfa nasıl okunur?": her açılışta kapalı gelir, açık durumu saklanmaz. Örnek gerçek gem'lerle.
  function paintGuide() {
    const gem = n => S.gemsAll().find(g => g.name === n);
    const chipOf = g => g ? el('span', { className: 'syn-item' }, icon(g.icon), el('span', { className: 'syn-name', textContent: g.name })) : null;
    const key = (cls, text) => el('div', {}, el('i', { className: cls }), el('span', { textContent: text }));
    return el('details', { className: 'pl-guide sy-guide' }, el('summary', { textContent: _('Bu sayfa nasıl okunur?') }),
      el('p', { className: 'pl-lead', textContent: _('Bazı skill\'ler bir durum yaratır (dondurur, yakar, şoklar). Başkaları o durumu kullanır ya da o durumda güçlenir. Birbirini tamamlayan gem\'leri bulursan build\'in daha rahat çalışır.') }),
      el('div', { className: 'sy-example' }, chipOf(gem('Freezing Trap')), el('b', { textContent: '→' }), el('span', { className: 'sy-pill', textContent: stateName('freeze').replace(/ \(.*\)$/, '') }), el('b', { textContent: '→' }), chipOf(gem('Concussive Trap'))),
      el('h3', { textContent: _('Renkler ve çizgiler') }),
      el('div', { className: 'sy-keys' }, key('g', _('Altın çubuk (Genel bakış): bu durumu yaratır')), key('u', _('Mavi çubuk (Genel bakış): bu durumu kullanır')), key('w', _('Soluk: yalnız hasar türünden (zayıf bağ)')), key('b', _('Kırmızı kesikli: support engelliyor'))),
      el('p', { className: 'sub pl-note', textContent: _('Bağlar gem metinlerinden otomatik çıkarılır; oyunda doğrulanmadı. Bu sayfa DPS hesaplamaz ve en iyi komboyu sıralamaz.') }));
  }

  async function open() {
    try { await S.load(); } catch { return host().replaceChildren(hint(_('Sinerji verisi yüklenemedi.'))); }
    states = S.states();
    readUrl();
    askBox = el('div', { className: 'sy-asks' });
    tabBar = el('div', { className: 'syn-tabs' });
    howBox = el('div');
    body = el('div', { className: 'syn-view' });
    const guide = paintGuide();
    host().replaceChildren(askBox, tabBar, howBox, body, el('p', { className: 'sub syn-note', textContent: S.NOTE }), guide);
    paintHero();
    document.getElementById('syn-info').onclick = () => { guide.open = true; guide.scrollIntoView({ behavior: 'smooth', block: 'start' }); };
    render();
  }

  Synergy.open = open;
})();
