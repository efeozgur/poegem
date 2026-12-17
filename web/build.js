/* Build görüntüleyici (/build): bir Path of Building 2 kodunu okuyup (web/pob.js) tek sayfada gösterir: özet, skill'ler, ekipman, pasif ağaç.
   DPS, Path of Building motorundan gelir (server.py /api/dps-code; kod yalnız bunun için sunucuya gider, saklanmaz).
   Kayıt yalnız kodun kendisidir (localStorage['poegems.pobcode']). poe.ninja'dan veri çekilmez: yalnız süzülmüş listesine bağlantı verilir. */
(() => {
  const CODE_KEY = 'poegems.pobcode', LEAGUE_KEY = 'poegems.league', DEFAULT_LEAGUE = 'Conquerors of Wraeclast';
  let data = null, graph = null, items = null, art = { bases: {}, uniques: {} }, loading = null;
  let weaponSet = 0;                 // silah seti I / II
  let code = '', view = null, problem = '', entering = false, picked = 0, treeLevel = 0, allNodes = false;
  let dps = null;                    // { result } | { msg } | null
  let engine = null;                 // Promise<boolean>: DPS motoru var mı

  const load = (key, fallback = '') => { try { return localStorage.getItem(key) || fallback; } catch { return fallback; } };
  const store = (key, value) => { try { localStorage.setItem(key, value); } catch { /* kalıcı olmasa da çalışır */ } };
  const host = () => $('build-body');
  const number = n => Math.round(n).toLocaleString(SITE_LANG === 'en' ? 'en-US' : 'tr-TR');
  const slug = text => text.toLowerCase().replace(/[^a-z0-9]+/g, '');

  function resources() {
    loading ||= Promise.all([
      fetch('/api/tree').then(r => r.json()),
      fetch('/api/items').then(r => r.json()).catch(() => null),
      fetch('/api/item-art').then(r => r.json()).catch(() => null),
    ]).then(([tree, itemData, itemArt]) => { data = tree; graph = Planner.makeGraph(tree); items = itemData; if (itemArt) art = itemArt; })
      .catch(error => { loading = null; throw error; });
    return loading;
  }

  // Metin İngilizce gelir; Türkçe sitede çeviri gelince yerine yazılır.
  function translated(node, text) {
    if (SITE_LANG === 'tr') translate(text).then(r => { if (r.tr) node.textContent = r.tr; }, () => {});
    return node;
  }

  /* ---------- kodu okuma ---------- */
  async function read(text) {
    const clean = text.replace(/\s+/g, '');
    if (/^https?:/i.test(clean)) throw new Error('link');
    if (!Pob.isCode(clean)) throw new Error('pob');
    const xml = await Pob.inflate(clean);
    await resources();
    const got = Pob.read(xml, data, index, { maxSkills: 40, maxSupports: 6 });

    // Aynı skill iki grupta olabilir: en çok support'lu olan kalır; ana skill başa.
    const best = new Map();
    for (const k of got.skills) if (byId.has(k.gem) && (!best.has(k.gem) || best.get(k.gem).supports.length < k.supports.length)) best.set(k.gem, k);
    const skills = [...best.values()].sort((a, b) => (b.gem === got.mainGem) - (a.gem === got.mainGem) || b.supports.length - a.supports.length);

    // Ağaç: ikinci silah setine özel node'lar ayrılır; kalanı (seviye kaydırıcısı için) bağlantılı bir sıraya konur.
    const second = new Set(got.weaponSet2);
    const taken = got.nodes.filter(id => !second.has(id));
    const cls = got.cls, asc = cls.asc.find(a => a.id === got.asc) || null;
    const weight = id => ({ keystone: 3, notable: 2, jewel: 1.5 })[data.nodes[id].t] || 0.1;
    const main = Planner.orderNodes(data, graph, cls.start, taken.filter(id => !data.nodes[id].a), weight);
    const ascOrder = asc ? Planner.orderNodes(data, graph, asc.start, taken.filter(id => data.nodes[id].a === asc.id), weight) : [];
    return { cls, asc, level: got.level || 90, mainGem: got.mainGem, skills, items: got.items, main, ascOrder,
      report: { ...got.report, second: got.nodes.length - taken.length } };
  }

  const ERRORS = {
    poe1: _('Bu bir Path of Exile 1 build\'i. Yalnız Path of Exile 2 (Path of Building 2) build\'leri yüklenebilir.'),
    link: _('Bu bir bağlantı. Sayfadaki kodu kopyalayıp onu yapıştır (poe.ninja\'da "Import code for Path of Building").'),
    tarayıcı: _('Tarayıcın bu kodu açamıyor, güncel bir tarayıcı dene.'),
  };
  async function open(text) {
    problem = '';
    try {
      const next = await read(text);
      code = text.replace(/\s+/g, '');
      view = next;
      entering = false;
      picked = 0;
      weaponSet = 0;
      treeLevel = next.level;
      dps = null;
      store(CODE_KEY, code);
      draw();
      scrollTo(0, 0);
      calculate();
    } catch (error) {
      problem = ERRORS[error.message] || _('Path of Building kodu okunamadı.');
      draw();
    }
  }

  /* ---------- DPS ---------- */
  async function calculate() {
    const mine = code;
    engine ||= fetch('/api/dps').then(r => r.json()).then(d => !!d.ok).catch(() => false);
    if (!(await engine)) { engine = null; return; }
    if (mine !== code) return;
    dps = { msg: _('Hesaplanıyor…') };
    draw();
    try {
      const response = await fetch('/api/dps-code', { method: 'POST', body: JSON.stringify({ code: mine }) });
      const result = await response.json();
      if (!response.ok) throw new Error(result.error || _('hesaplanamadı'));
      if (mine === code) dps = { result };
    } catch (error) { if (mine === code) dps = { msg: _('DPS hesaplanamadı.') }; }
    if (mine === code) draw();
  }
  const dpsText = k => k.minion !== null ? `minion DPS ${number(k.minion)}` : k.average ? _('vuruş başına {0}', number(k.dps)) : `DPS ${number(k.dps)}`;

  /* ---------- kod giriş ekranı ---------- */
  function ninjaRow() {
    const league = el('input', { className: 'box', value: load(LEAGUE_KEY, DEFAULT_LEAGUE), ariaLabel: _('Lig'), title: _('Ticaret sitesindeki lig adı: lig değişince buradan güncelle') });
    const who = el('select', { ariaLabel: _('Sınıf ya da ascendancy') }, el('option', { value: '', textContent: _('Tüm sınıflar') }),
      ...data.classes.flatMap(c => [el('option', { value: c.name, textContent: c.name }), ...c.asc.map(a => el('option', { value: a.name, textContent: `— ${a.name}` }))]));
    const names = [...new Set(index.filter(g => !g.support && g.tier !== 0).map(g => g.name))].sort();
    const skill = el('input', { className: 'box', ariaLabel: 'Skill', placeholder: _('Ana skill (isteğe bağlı)') });
    skill.setAttribute('list', 'ninja-skills');
    const link = el('a', { className: 'chip', textContent: _('poe.ninja\'da ara ↗'), target: '_blank', rel: 'noopener' });
    const update = () => {
      const query = new URLSearchParams();
      if (who.value) query.set('class', who.value);
      if (names.includes(skill.value.trim())) query.set('skills', skill.value.trim());
      const text = query.toString();
      link.href = `https://poe.ninja/poe2/builds/${slug(league.value) || 'standard'}` + (text ? '?' + text : '');
    };
    who.onchange = update;
    skill.oninput = update;
    league.oninput = () => { store(LEAGUE_KEY, league.value.trim()); update(); };
    update();
    return el('div', { className: 'bv-ninja' }, who, skill, league, link, el('datalist', { id: 'ninja-skills' }, ...names.map(n => el('option', { value: n }))));
  }

  function entry() {
    const box = el('textarea', { className: 'box', rows: 4, placeholder: _('Path of Building kodunu buraya yapıştır'), ariaLabel: _('Path of Building kodu') });
    const run = el('button', { type: 'button', className: 'chip primary bv-open', textContent: _('Aç'), onclick: () => { if (box.value.trim()) open(box.value); } });
    box.addEventListener('paste', () => setTimeout(() => { if (Pob.isCode(box.value.replace(/\s+/g, ''))) open(box.value); }, 0));
    return el('section', { className: 'bv-entry' }, box,
      el('div', { className: 'stepactions' }, run, view ? el('button', { type: 'button', className: 'chip', textContent: _('Vazgeç'), onclick: () => { entering = false; problem = ''; draw(); } }) : null),
      problem ? el('p', { className: 'sub warn', role: 'alert', textContent: problem }) : null,
      el('p', { className: 'sub', textContent: _('poe.ninja\'da bir karakter sayfasındaki "Import code for Path of Building" kodu ya da kendi Path of Building 2 kodun olur. Kod tarayıcında okunur; DPS hesabı için sunucumuza gönderilir, saklanmaz.') }),
      el('h3', { textContent: _('Build mi arıyorsun?') }), data ? ninjaRow() : null);
  }

  /* ---------- özet ---------- */
  function header() {
    const main = byId.get(view.mainGem);
    const r = dps?.result;
    // Ana skill hesaplananlar arasında yoksa (ör. eşyadan gelen grup) en yüksek DPS'li skill adıyla gösterilir.
    const top = r?.skills.find(k => k.main && (k.dps > 0 || k.minion !== null)) || [...r?.skills || []].sort((a, b) => (b.minion ?? b.dps) - (a.minion ?? a.dps))[0];
    const stat = (value, label) => el('div', { className: 'bv-stat' }, el('strong', { textContent: value }), el('span', { textContent: label }));
    return el('header', { className: 'bv-head' },
      el('img', { src: `/art/${view.cls.name.toLowerCase()}.webp`, alt: '' }),
      el('div', { className: 'bv-who' }, el('h2', { textContent: view.asc?.name || view.cls.name }),
        el('span', { className: 'sub', textContent: [view.asc ? view.cls.name : '', _('Sv {0}', view.level), main?.name].filter(Boolean).join(' · ') })),
      el('div', { className: 'bv-stats' },
        top && (top.dps > 0 || top.minion !== null) ? stat(number(top.minion ?? top.dps),
          (top.minion !== null ? 'minion DPS' : top.average ? _('vuruş başına') : 'DPS') + (top.main ? '' : ` · ${top.name}`)) : null,
        r ? stat(number(r.life), 'Life') : null,
        r?.energyShield ? stat(number(r.energyShield), 'Energy Shield') : null,
        stat(view.ascOrder.length ? `${view.main.length} + ${view.ascOrder.length}` : String(view.main.length), _('pasif puan'))),
      el('button', { type: 'button', className: 'chip bv-new', textContent: _('Başka build aç'), onclick: () => { entering = true; problem = ''; draw(); scrollTo(0, 0); } }),
      dps?.msg ? el('p', { className: 'sub bv-msg', role: 'status', textContent: dps.msg }) : null);
  }

  /* ---------- skill'ler ---------- */
  function skills() {
    const byName = new Map((dps?.result?.skills || []).map(k => [k.name, k]));
    const card = k => {
      const g = byId.get(k.gem), r = byName.get(g.name);
      return el('article', { className: 'bv-skill' + (k.gem === view.mainGem ? ' main' : '') },
        el('a', { className: 'bv-gem', href: href(k.gem) }, icon(g.icon), el('span', {}, el('b', { textContent: g.name }),
          el('small', { className: 'sub', textContent: _('Sv {0}', k.level) + (k.gem === view.mainGem ? _(' · ana skill') : '') }))),
        r && (r.dps > 0 || r.minion !== null) ? el('strong', { className: 'bv-dps', textContent: dpsText(r) }) : null,
        k.supports.length ? el('ul', {}, ...k.supports.filter(id => byId.has(id)).map(id => el('li', {}, el('a', { href: href(id) }, icon(byId.get(id).icon), byId.get(id).name)))) : null);
    };
    return el('section', { className: 'bv-block' }, el('h3', { textContent: _('Skill\'ler') }), el('div', { className: 'bv-skills' }, ...view.skills.map(card)));
  }

  /* ---------- ekipman ---------- */
  const SLOT_NAMES = { 'Weapon 1': _('Silah'), 'Weapon 2': _('Yan el'), Helmet: _('Kask'), 'Body Armour': _('Gövde zırhı'), Gloves: _('Eldiven'), Boots: _('Bot'),
    Amulet: _('Kolye'), 'Ring 1': _('Yüzük'), 'Ring 2': _('Yüzük'), Belt: _('Kemer'), Jewel: _('Mücevher') };
  // Oyundaki (poe.ninja benzeri) yerleşim: 479 x 479'luk alanda [x, y, genişlik, yükseklik].
  const PLACES = {
    'Weapon 1': [0, 0, 113, 235], Helmet: [182, 0, 115, 113], 'Weapon 2': [364, 0, 115, 235],
    'Body Armour': [182, 121, 115, 175], 'Ring 1': [121, 182, 54, 53], Amulet: [303, 121, 54, 53], 'Ring 2': [303, 182, 54, 53],
    Gloves: [60, 243, 115, 113], Belt: [182, 303, 115, 53], Boots: [303, 243, 115, 113],
    'Flask 1': [60, 364, 54, 115], 'Charm 1': [158, 395, 54, 53], 'Charm 2': [212, 395, 54, 53], 'Charm 3': [266, 395, 54, 53], 'Flask 2': [364, 364, 54, 115],
  };
  // Eşyanın resmi: unique ad ile, diğerleri taban adıyla; sihirli/normal eşyada taban adı eşya adının içinden bulunur.
  function picture(item) {
    if (item.rarity === 'UNIQUE' && art.uniques[item.name]) return art.uniques[item.name];
    if (art.bases[item.base]) return art.bases[item.base];
    const name = item.base || item.name;
    const found = Object.keys(art.bases).filter(base => name.includes(base)).sort((a, b) => b.length - a.length)[0];
    return found ? art.bases[found] : '';
  }
  const slotName = item => { const slot = item.slot.replace(' Swap', ''); return SLOT_NAMES[slot] || slot.replace(/ \d+$/, ''); };

  // Eşyanın ticaret araması: unique ad ile; diğerlerinde eşleşen modların yarısı tutsa yeter.
  function trade(item) {
    const league = load(LEAGUE_KEY, DEFAULT_LEAGUE);
    if (item.rarity === 'UNIQUE') return { url: Items.uniqueUrl(item.name, item.base, league), unmatched: 0 };
    const rec = items ? Items.matchItem(items, item) : null;
    if (!rec?.prefixes.length) return { url: '', unmatched: 0 };
    return { url: Items.tradeUrl(rec, league, Math.max(1, Math.ceil(rec.prefixes.length / 2))), unmatched: rec.unmatched };
  }

  function detail(item) {
    const line = (mod, cls) => translated(el('li', { className: cls, textContent: mod.text }), mod.text);
    const { url, unmatched } = trade(item);
    return el('div', { className: 'bv-detail r-' + item.rarity.toLowerCase() },
      picture(item) ? el('img', { src: picture(item), alt: '' }) : null,
      el('small', { className: 'sub', textContent: slotName(item) }), el('b', { textContent: item.name }), item.base ? el('span', { textContent: item.base }) : null,
      item.runes.length ? el('small', { className: 'sub', textContent: item.runes.join(' · ') }) : null,
      item.implicits.length ? el('ul', { className: 'implicit' }, ...item.implicits.map(m => line(m, ''))) : null,
      el('ul', {}, ...item.mods.map(m => line(m, m.tags.join(' ')))),
      item.corrupted ? el('small', { className: 'bv-corrupted', textContent: 'Corrupted' }) : null,
      url ? el('a', { className: 'chip', textContent: _('Ticarette ara'), target: '_blank', rel: 'noopener', href: url }) : null,
      url && unmatched ? el('small', { className: 'sub', textContent: _('{0} mod aramaya eklenemedi.', unmatched) }) : null);
  }

  function gear() {
    if (!view.items.length) return null;
    const panel = el('div', { className: 'bv-panel' }), box = el('div', { className: 'bv-equip' });
    const paint = () => {
      const buttons = [];
      const select = (item, button) => {
        picked = view.items.indexOf(item);
        buttons.forEach(b => { b.classList.toggle('on', b === button); b.ariaPressed = String(b === button); });
        put(panel, detail(item));
      };
      const slot = item => {
        const url = picture(item);
        const button = el('button', { type: 'button', className: 'bv-slot r-' + item.rarity.toLowerCase(), title: item.name, ariaLabel: `${slotName(item)}: ${item.name}` },
          url ? el('img', { src: url, alt: '', loading: 'lazy' }) : el('span', { textContent: item.name }));
        button.onmouseenter = button.onfocus = () => select(item, button);
        button.onclick = () => { select(item, button); if (matchMedia('(max-width: 800px)').matches) panel.scrollIntoView({ block: 'nearest' }); };
        buttons.push(button);
        return button;
      };
      // Seçili silah setinin eşyaları "Weapon N" yuvasında gösterilir.
      const suffix = weaponSet ? ' Swap' : '';
      const doll = el('div', { className: 'bv-doll' }), extra = el('div', { className: 'bv-extra' });
      for (const [place, [x, y, w, h]] of Object.entries(PLACES)) {
        const item = view.items.find(i => i.slot === (/^Weapon/.test(place) ? place + suffix : place));
        const node = item ? slot(item) : el('div', { className: 'bv-slot empty', title: slotName({ slot: place }) });
        Object.assign(node.style, { left: x / 4.79 + '%', top: y / 4.79 + '%', width: w / 4.79 + '%', height: h / 4.79 + '%' });
        doll.append(node);
      }
      const rest = view.items.filter(i => !PLACES[i.slot.replace(' Swap', '')]);
      for (const item of rest) extra.append(slot(item));
      const sets = view.items.some(i => / Swap/.test(i.slot)) ? el('div', { className: 'bv-sets' }, ...['I', 'II'].map((text, n) =>
        el('button', { type: 'button', className: 'chip' + (weaponSet === n ? ' on' : ''), textContent: text, ariaPressed: String(weaponSet === n),
          title: _('{0}. silah seti', n + 1), onclick: () => { weaponSet = n; paint(); } }))) : null;
      put(box, sets, doll, rest.length ? el('h4', { textContent: _('Mücevherler') }) : null, rest.length ? extra : null);
      const current = view.items[picked];
      const shown = buttons.find(b => current && b.title === current.name) || buttons[0];
      if (shown) select(view.items.find(i => i.name === shown.title), shown);
    };
    paint();
    return el('section', { className: 'bv-block' }, el('h3', { textContent: _('Ekipman') }), el('div', { className: 'bv-gear' }, box, panel));
  }

  /* ---------- pasif ağaç ---------- */
  function passives() {
    const list = el('div', { className: 'bv-nodes' }), count = el('span', { className: 'sub' });
    const SHOWN = 12;           // uzun listeler sayfayı boğmasın; keystone ve ascendancy önce gelir
    const more = el('button', { type: 'button', className: 'chip bv-more', onclick: () => { allNodes = !allNodes; paint(); } });
    const upTo = level => level >= view.level ? [view.main, view.ascOrder]
      : [view.main.slice(0, Planner.pointsAt(level)), view.ascOrder.slice(0, Planner.ascPointsAt(level))];
    const paint = () => {
      const [main, ascNodes] = upTo(treeLevel);
      count.textContent = _('Sv {0}: {1} pasif, {2} ascendancy puanı', treeLevel, main.length, ascNodes.length);
      const rank = id => data.nodes[id].t === 'keystone' ? 2 : data.nodes[id].a ? 1 : 0;
      const big = [...ascNodes, ...main].filter(id => ['keystone', 'notable'].includes(data.nodes[id].t)).sort((a, b) => rank(b) - rank(a));
      more.hidden = big.length <= SHOWN;
      more.textContent = allNodes ? _('Daha az göster') : _('Tümünü göster ({0})', big.length);
      put(list, ...big.slice(0, allNodes ? big.length : SHOWN).map(id => {
        const node = data.nodes[id];
        return el('div', { className: 'bv-node' + (node.t === 'keystone' ? ' key' : node.a ? ' asc' : '') }, el('b', { textContent: node.n }),
          ...Planner.statsOf(data, view.cls, view.asc, id).map(text => translated(el('span', { textContent: text }), text)));
      }));
    };
    const slider = el('input', { type: 'range', min: 1, max: view.level, value: treeLevel, ariaLabel: _('Seviye') });
    slider.oninput = () => { treeLevel = +slider.value; paint(); };
    const show = el('button', { type: 'button', className: 'chip primary', textContent: _('Ağaçta göster'), onclick: () => {
      const [main, ascNodes] = upTo(treeLevel);
      Tree.pending = { cls: view.cls.name, asc: view.asc?.id || '', nodes: [...main, ...ascNodes],
        skills: view.skills.slice(0, 16).map(k => ({ gem: k.gem, level: k.level, supports: k.supports.slice(0, 5) })) };
      navigate('/agac');
    } });
    paint();
    const notes = [view.report.second ? _('İkinci silah setine özel {0} node gösterilmiyor.', view.report.second) : '',
      view.report.missing ? _('{0} node bu ağaç sürümünde yok, atlandı.', view.report.missing) : ''].filter(Boolean).join(' ');
    return el('section', { className: 'bv-block' }, el('h3', { textContent: _('Pasif ağaç') }),
      el('div', { className: 'bv-treebar' }, show, el('label', {}, el('span', { className: 'sub', textContent: _('Seviyeye göre (sıra tahmindir)') }), slider), count),
      list, more, notes ? el('p', { className: 'sub', textContent: notes }) : null);
  }

  function draw() {
    if (!host()) return;
    if (!view || entering) return put(host(), view ? header() : null, entry());
    put(host(), header(), skills(), gear(), passives(),
      view.report.unknownGems ? el('p', { className: 'sub', textContent: _('{0} gem bulunamadı.', view.report.unknownGems) }) : null,
      dps?.result ? el('p', { className: 'sub', textContent: _('DPS, Path of Building motoruyla, koddaki eşyalar, ağaç ve ayarlarla hesaplanır. PoB her etkiyi hesaplamaz.') }) : null);
  }

  /* app.js "/build" rotasında çağırır. */
  window.openBuild = async () => {
    try { await resources(); } catch { return put(host(), el('p', { className: 'hint', textContent: _('Veri yüklenemedi, sayfayı yenile.') })); }
    if (!view) {
      const saved = load(CODE_KEY);
      if (saved) return open(saved);
    }
    draw();
  };
})();
