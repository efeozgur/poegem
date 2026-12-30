/* Build görüntüleyici (/build): bir Path of Building 2 kodunu okuyup (web/pob.js) tek sayfada gösterir: özet, skill'ler, ekipman, pasif ağaç.
   DPS, Path of Building motorundan gelir (server.py /api/dps-code; kod yalnız bunun için sunucuya gider, saklanmaz).
   Kayıt yalnız kodun kendisidir (localStorage['poegems.pobcode']). poe.ninja'dan veri çekilmez: yalnız süzülmüş listesine bağlantı verilir. */
(() => {
  const SAVES_KEY = 'poegems.pobsaves';
  const CODE_KEY = 'poegems.pobcode', LEAGUE_KEY = 'poegems.league', DEFAULT_LEAGUE = 'Conquerors of Wraeclast';
  let anoints = [];
  let data = null, graph = null, items = null, art = { bases: {}, uniques: {}, levels: {}, classes: {} }, loading = null;
  let weaponSet = 0;                 // silah seti I / II
  let code = '', view = null, problem = '', entering = false, picked = 0;
  let dps = null;                    // { result } | { msg } | null
  let run = 0;                       // eski DPS yanıtlarını ayırmak için
  let showSaves = false;             // üst şeritteki "Build'lerim" listesi açık mı
  let naming = false, renaming = '', saveNote = '';   // kayıt: ad kutusu açık mı, adı değiştirilen kayıt, uyarı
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
      fetch('/api/anoints').then(r => r.json()).catch(() => null),
    ]).then(([tree, itemData, itemArt, anointData]) => { anoints = anointData?.notables || []; data = tree; graph = Planner.makeGraph(tree); items = itemData; if (itemArt) art = itemArt; })
      .catch(error => { loading = null; throw error; });
    return loading;
  }

  // Metin İngilizce gelir; Türkçe sitede çeviri gelince yerine yazılır.
  function translated(node, text) {
    if (SITE_LANG === 'tr') translate(text).then(r => { if (r.tr) node.textContent = r.tr; }, () => {});
    return node;
  }

  /* ---------- kodu okuma ---------- */
  async function read(text, stage = null) {
    const clean = text.replace(/\s+/g, '');
    if (/^https?:/i.test(clean)) throw new Error('link');
    if (!Pob.isCode(clean)) throw new Error('pob');
    const xml = await Pob.inflate(clean);
    await resources();
    const got = Pob.read(xml, data, index, { maxSkills: 40, maxSupports: 6, stage });

    // Aynı skill iki grupta olabilir: en çok support'lu olan kalır; ana skill başa.
    const best = new Map();
    for (const k of got.skills) if (byId.has(k.gem) && (!best.has(k.gem) || best.get(k.gem).supports.length < k.supports.length)) best.set(k.gem, k);
    const skills = [...best.values()].sort((a, b) => (b.gem === got.mainGem) - (a.gem === got.mainGem) || b.supports.length - a.supports.length);

    // Ağaç: ikinci silah setine özel node'lar ayrılır; kalanı listede okunur olsun diye başlangıçtan bağlantılı sıraya konur.
    const second = new Set(got.weaponSet2);
    const taken = got.nodes.filter(id => !second.has(id));
    const cls = got.cls, asc = cls.asc.find(a => a.id === got.asc) || null;
    const weight = id => ({ keystone: 3, notable: 2, jewel: 1.5 })[data.nodes[id].t] || 0.1;
    const main = Planner.orderNodes(data, graph, cls.start, taken.filter(id => !data.nodes[id].a), weight);
    const ascOrder = asc ? Planner.orderNodes(data, graph, asc.start, taken.filter(id => data.nodes[id].a === asc.id), weight) : [];
    return { cls, asc, attrs: got.attrs, level: got.level || 90, mainGem: got.mainGem, skills, items: got.items, main, ascOrder,
      notes: got.notes, stages: got.stages, stage: got.stage, report: { ...got.report, second: got.nodes.length - taken.length } };
  }

  const ERRORS = {
    poe1: _('Bu bir Path of Exile 1 build\'i. Yalnız Path of Exile 2 (Path of Building 2) build\'leri yüklenebilir.'),
    link: _('Bu bir bağlantı. Sayfadaki kodu kopyalayıp onu yapıştır (poe.ninja\'da "Import code for Path of Building").'),
    tarayıcı: _('Tarayıcın bu kodu açamıyor, güncel bir tarayıcı dene.'),
    büyük: _('Kod çok büyük ya da açılınca olağandışı büyüyor; güvenlik için okunmadı.'),
  };
  let stageTurn = 0;
  async function open(text, stage = null) {
    const turn = ++stageTurn;
    problem = '';
    try {
      let next = await read(text, stage);
      // Aşamalı build en son baktığın aşamada açılır.
      const kept = stage === null ? stageOf(text.replace(/\s+/g, '')) : null;
      if (kept !== null && kept < next.stages.length && kept !== next.stage) next = await read(text, kept);
      if (turn !== stageTurn) return;
      code = text.replace(/\s+/g, '');
      view = next;
      entering = false;
      picked = 0;
      weaponSet = 0;
      naming = false;
      showSaves = false;
      saveNote = '';
      dps = null;
      store(CODE_KEY, code);
      if (stage !== null) remember();
      draw();
      if (stage === null) scrollTo(0, 0);
      calculate();
    } catch (error) {
      problem = ERRORS[error.message] || _('Path of Building kodu okunamadı.');
      draw();
    }
  }

  /* ---------- kaldığın aşama ---------- */
  const STATE_KEY = 'poegems.pobstate';
  function stageOf(text) {
    const saved = BuildSaves.find(saves(), text);
    if (saved) return saved.stage === null ? null : saved.stage;
    try { const last = JSON.parse(load(STATE_KEY, '{}')); return last?.code === text && Number.isInteger(last.stage) ? last.stage : null; } catch { return null; }
  }
  function remember() {
    if (!view.stages.length) return;
    store(STATE_KEY, JSON.stringify({ code, stage: view.stage }));
    if (BuildSaves.find(saves(), code)) keep(BuildSaves.progress(saves(), code, view.stage));
  }

  /* ---------- DPS ---------- */
  async function calculate() {
    const mine = code, stage = view.stages.length ? view.stage : null, turn = ++run;
    engine ||= fetch('/api/dps').then(r => r.json()).then(d => !!d.ok).catch(() => false);
    if (!(await engine)) { engine = null; return; }
    if (turn !== run) return;
    dps = { msg: _('Hesaplanıyor…') };
    draw();
    try {
      const response = await fetch('/api/dps-code', { method: 'POST', body: JSON.stringify({ code: mine, stage }) });
      const result = await response.json();
      if (!response.ok) throw new Error(result.error || _('hesaplanamadı'));
      if (turn === run) dps = { result };
    } catch { if (turn === run) dps = { msg: _('DPS hesaplanamadı.') }; }
    if (turn === run) draw();
  }
  const dpsText = k => k.minion !== null ? `minion DPS ${number(k.minion)}` : k.average ? _('vuruş başına {0}', number(k.dps)) : `DPS ${number(k.dps)}`;

  /* ---------- kayıtlar (yalnız bu tarayıcıda, buildsaves.js) ---------- */
  const saves = () => BuildSaves.parse(load(SAVES_KEY));
  function keep(list) {
    try { localStorage.setItem(SAVES_KEY, JSON.stringify(list)); return true; } catch { return false; }
  }
  const defaultName = () => [view.asc?.name || view.cls.name, byId.get(view.mainGem)?.name].filter(Boolean).join(' · ');
  // Ad kutusu (sayfa içinde): Enter kaydeder, Esc vazgeçer.
  function nameForm(value, submit, cancel) {
    const input = el('input', { className: 'box', value, maxLength: 60, ariaLabel: _('Build adı') });
    input.onkeydown = e => { if (e.key === 'Enter') submit(input.value); else if (e.key === 'Escape') cancel(); };
    setTimeout(() => { input.focus(); input.select(); });
    return el('span', { className: 'bv-name' }, input, el('button', { type: 'button', className: 'chip primary', textContent: _('Kaydet'), onclick: () => submit(input.value) }),
      el('button', { type: 'button', className: 'chip', textContent: _('Vazgeç'), onclick: cancel }));
  }
  function saveControl() {
    const saved = BuildSaves.find(saves(), code);
    if (!naming) return el('button', { type: 'button', className: 'chip bv-save' + (saved ? ' on' : ''), textContent: saved ? _('Kayıtlı ✓') : _('Kaydet'),
      title: saved ? saved.name : _('Bu build\'i tarayıcına kaydet'), onclick: () => { naming = true; saveNote = ''; draw(); } });
    return nameForm(saved?.name || defaultName(), name => {
      const made = BuildSaves.add(saves(), { code, name: name.trim() || defaultName(), cls: view.cls.name, asc: view.asc?.name || '', level: view.level, skill: byId.get(view.mainGem)?.name || '', stage: view.stages.length ? view.stage : null });
      saveNote = made.full ? _('En çok {0} build kaydedilebilir; önce birini sil.', BuildSaves.MAX) : keep(made.list) ? '' : _('Kaydedilemedi: tarayıcıda yer yok ya da kayıt kapalı.');
      naming = false;
      draw();
    }, () => { naming = false; draw(); });
  }
  function savedList() {
    const list = saves();
    if (!list.length) return null;
    const date = t => new Date(t).toLocaleDateString(SITE_LANG === 'en' ? 'en-GB' : 'tr-TR');
    const row = e => el('li', { className: e.code === code ? 'on' : '' },
      renaming === e.id
        ? nameForm(e.name, name => { keep(BuildSaves.rename(saves(), e.id, name)); renaming = ''; draw(); }, () => { renaming = ''; draw(); })
        : el('div', { className: 'bv-savedname' }, el('b', { textContent: e.name }),
          el('small', { className: 'sub', textContent: [e.asc || e.cls, e.level ? _('Sv {0}', e.level) : '', e.skill, date(e.date)].filter(Boolean).join(' · ') })),
      el('div', { className: 'bv-savedacts' },
        el('button', { type: 'button', className: 'chip primary', textContent: _('Aç'), onclick: () => open(e.code) }),
        el('button', { type: 'button', className: 'chip', textContent: _('Adını değiştir'), onclick: () => { renaming = e.id; draw(); } }),
        el('button', { type: 'button', className: 'chip', textContent: _('Sil'), onclick: () => { if (confirm(_('"{0}" kaydı silinsin mi?', e.name))) { keep(BuildSaves.remove(saves(), e.id)); draw(); } } })));
    return el('div', {}, el('h3', { textContent: _('Kayıtlı build\'ler') }), el('ul', { className: 'bv-saved' }, ...list.map(row)),
      el('p', { className: 'sub', textContent: _('Kayıtlar yalnız bu tarayıcıda; tarayıcı verisini silersen gider.') }));
  }

  /* ---------- kod giriş ekranı ---------- */
  /* poe.ninja'da arama: resimli seçim paneli. Seçimler poe.ninja'nın adres parametrelerine çevrilir (web/ninja.js); veri çekilmez,
     bağlantı yeni sekmede açılır. Sınıf resimleri, gem ikonları, eşya resimleri ve pasif ikonları (ağaç sprite'ı) kullanılır. */
  const NINJA_KEY = 'poegems.ninja', NINJA_TAB = 'poegems.ninjatab';
  // [poe.ninja adı, resim sınıfı, emoji yedeği]
  const NINJA_SLOTS = [['Rare Ring', 'Ring', '💍'], ['Rare Amulet', 'Amulet', '📿'], ['Rare Belt', 'Belt', '🎗️'], ['Rare Helmet', 'Helmet', '⛑️'],
    ['Rare Gloves', 'Gloves', '🧤'], ['Rare Boots', 'Boots', '👢'], ['Rare Body Armour', 'Body Armour', '🦺'], ['Rare Jewel', 'Jewel', '💎'],
    ['Magic Flask', 'LifeFlask', '🧪'], ['Magic Charm', '', '🔮']];
  // Adlar poe.ninja'nın Items listesinden doğrulandı (Axe, Flail, Claw orada eşya olarak yok; Quiver yalnız Magic).
  const NINJA_WEAPONS = [['Rare Bow', 'Bow', '🏹'], ['Rare Crossbow', 'Crossbow', '🎯'], ['Rare Staff', 'Staff', '🪄'], ['Rare Quarterstaff', 'Warstaff', '🪄'],
    ['Rare Wand', 'Wand', '🪄'], ['Rare Sceptre', 'Sceptre', '⚜️'], ['Rare Talisman', 'Talisman', '🐺'], ['Rare Spear', 'Spear', '🔱'], ['Rare Dagger', 'Dagger', '🗡️'],
    ['Rare One Handed Sword', 'One Hand Sword', '🗡️'], ['Rare Two Handed Sword', 'Two Hand Sword', '⚔️'], ['Rare One Handed Mace', 'One Hand Mace', '🔨'],
    ['Rare Two Handed Mace', 'Two Hand Mace', '🔨'], ['Rare Trap', 'TrapTool', '🪤']];
  const NINJA_OFFHANDS = [['Magic Quiver', 'Quiver', '🏹'], ['Rare Focus', 'Focus', '🔮'], ['Rare Shield', 'CrestShield', '🛡️'], ['Rare Buckler', 'Buckler', '🛡️']];
  const NINJA_TRAITS = [['Physical', '👊'], ['Fire', '🔥'], ['Cold', '❄️'], ['Lightning', '⚡'], ['Chaos', '☠️'], ['Crit', '💥'], ['No Crit', '🚫']];
  const NINJA_SLOTLIST = ['Amulet', 'Belt', 'Body Armour', 'Boots', 'Buckler', 'Charm', 'Flask', 'Focus', 'Gloves', 'Helmet', 'Jewel', 'Quiver', 'Ring', 'Shield', 'Weapon'];
  const NINJA_RANGES = [['⭐', _('Seviye'), 'level'], ['❤️', 'Life', 'life'], ['✨', 'Energy Shield', 'es'], ['🧱', 'EHP', 'ehp'], ['💥', 'DPS', 'dps']];
  const NINJA_CLASSES = ['Witch', 'Sorceress', 'Ranger', 'Huntress', 'Warrior', 'Mercenary', 'Monk', 'Druid', 'Duelist', 'Shadow'];
  const TAB_ICONS = { skills: '⚔️', passives: '🌳', items: '🎒', limits: '📊' };

  function ninjaRow() {
    let f = {};
    try { f = JSON.parse(load(NINJA_KEY, '{}')) || {}; } catch { f = {}; }
    f.league = load(LEAGUE_KEY, DEFAULT_LEAGUE);
    for (const k of ['skills', 'traits', 'passives', 'anointed', 'items', 'squire', 'bases', 'mods']) f[k] ||= [];
    f.linked ||= {};
    let tab = load(NINJA_TAB, 'skills');
    const saveF = () => store(NINJA_KEY, JSON.stringify({ ...f, league: undefined }));

    /* ---- ikon kaynakları ---- */
    const gemIcon = new Map(index.map(g => [g.name, g.icon]));
    const passives = new Map(), anoint = new Map();
    for (const n of Object.values(data.nodes)) if (['notable', 'keystone'].includes(n.t)) passives.set(n.n, { icon: `${n.t}Active:${n.i}`, keystone: n.t === 'keystone', stats: (n.s || []).slice(0, 2).join(' · ') });
    for (const a of anoints) anoint.set(a.name, { icon: `notableActive:${a.icon}`, stats: (a.stats || []).slice(0, 2).join(' · ') });
    const artOf = cls => { const base = Object.keys(art.classes || {}).find(b => art.classes[b] === cls && art.bases[b]); return base ? art.bases[base] : ''; };
    const sprite = key => {
      const r = data.sprites?.skills?.[key];
      if (!r) return el('span', { className: 'nj-sprite none' });
      const box = el('span', { className: 'nj-sprite' });
      box.append(el('i', { style: `width:${r[2]}px;height:${r[3]}px;background:url(/tree/skills.webp) -${r[0]}px -${r[1]}px;transform:scale(${34 / r[2]})` }));
      return box;
    };
    const imgOf = url => url ? el('img', { src: url, alt: '', loading: 'lazy' }) : el('span', { className: 'noicon' });
    const slotIcon = ([, cls, emoji]) => { const u = cls && artOf(cls); return u ? imgOf(u) : el('span', { className: 'nj-emoji', textContent: emoji }); };
    const slotOf = new Map([...NINJA_SLOTS, ...NINJA_WEAPONS, ...NINJA_OFFHANDS].map(s => [s[0], s]));
    // Bir filtre değerinin küçük resmi (alttaki seçim çubuğunda).
    const thumb = (kind, v) => {
      if (kind === 'skills' || kind === 'linked') return imgOf(gemIcon.get(v));
      if (kind === 'passives') return passives.has(v) ? sprite(passives.get(v).icon) : el('span', { className: 'noicon' });
      if (kind === 'anointed') return anoint.has(v) ? sprite(anoint.get(v).icon) : el('span', { className: 'noicon' });
      if (kind === 'items' || kind === 'squire') return slotOf.has(v) ? slotIcon(slotOf.get(v)) : el('span', { className: 'nj-emoji', textContent: '🎒' });
      if (kind === 'traits') return el('span', { className: 'nj-emoji', textContent: NINJA_TRAITS.find(t => t[0] === v)?.[1] || '•' });
      if (kind === 'cls') return imgOf(`/art/${(data.classes.find(c => c.name === v || c.asc.some(a => a.name === v))?.name || v).toLowerCase()}.webp`);
      if (kind === 'range') return null;
      return el('span', { className: 'nj-emoji', textContent: kind === 'name' ? '👤' : '🔎' });
    };

    /* ---- bağlantı ---- */
    const link = el('a', { className: 'chip primary nj-go', target: '_blank', rel: 'noopener' });
    const bar = el('div', { className: 'nj-bar' }), panel = el('div', { className: 'nj-panel' }), tabs = el('div', { className: 'nj-tabs', role: 'tablist' });
    let drawPanel = () => {};
    const changed = () => { saveF(); update(); };

    // Seçili her filtre: [tür, değer, kaldır işlevi, kısa etiket]
    const active = () => {
      const out = [];
      if (f.cls) out.push(['cls', f.cls, () => { f.cls = ''; }]);
      if (f.name?.trim()) out.push(['name', f.name.trim(), () => { f.name = ''; }]);
      for (const k of ['skills', 'passives', 'anointed', 'traits', 'items', 'squire', 'bases', 'mods'])
        for (const v of f[k]) out.push([k, v, () => { f[k] = f[k].filter(x => x !== v); if (k === 'skills') delete f.linked[v]; }]);
      for (const [skill, gems] of Object.entries(f.linked)) if (f.skills.includes(skill)) for (const v of gems) out.push(['linked', `${v} → ${skill}`, () => { f.linked[skill] = f.linked[skill].filter(x => x !== v); }]);
      if (f.weaponmode?.trim()) out.push(['weaponmode', f.weaponmode.trim(), () => { f.weaponmode = ''; }]);
      for (const [emoji, label, key] of NINJA_RANGES) {
        const lo = f[key + 'Min'], hi = f[key + 'Max'], has = v => v !== '' && v != null && Number.isFinite(Number(v));
        if (has(lo) || has(hi)) out.push(['range', `${emoji} ${label} ${has(lo) ? lo : '…'}–${has(hi) ? hi : '…'}`, () => { f[key + 'Min'] = ''; f[key + 'Max'] = ''; }]);
      }
      return out;
    };
    function update() {
      link.href = Ninja.url(f);
      const list = active(), n = Ninja.count(f);
      link.textContent = n ? _p(n, 'poe.ninja\'da ara ↗ ({0} filtre)') : _('poe.ninja\'da ara ↗');
      put(bar, el('div', { className: 'nj-active' }, ...(list.length ? list.map(([kind, v, remove]) => el('span', { className: 'nj-pill' }, ...[thumb(kind, v)].filter(Boolean), el('span', { textContent: v }),
        el('button', { type: 'button', textContent: '×', title: _('Kaldır'), ariaLabel: _('Kaldır'), onclick: () => { remove(); changed(); drawPanel(); drawHead(); } })))
        : [el('span', { className: 'sub', textContent: _('Henüz filtre seçmedin: istersen doğrudan ara, hepsi gelir.') })])),
        el('div', { className: 'nj-actions' }, list.length ? el('button', { type: 'button', className: 'chip', textContent: _('Temizle'),
          onclick: () => { const keep = f.league; f = { league: keep, linked: {}, skills: [], traits: [], passives: [], anointed: [], items: [], squire: [], bases: [], mods: [] }; changed(); drawPanel(); drawHead(); } }) : null, link));
    }

    /* ---- ortak: resimli seçim ızgarası ---- */
    // options: [{ name, icon: () => Node, hint }]; get/set: seçili liste; query kutusu ile süzülür.
    function grid(options, get, set, { placeholder = _('Ara…'), limit = 48, free = false } = {}) {
      let query = '';
      const search = el('input', { className: 'box nj-search', placeholder, ariaLabel: placeholder, type: 'search', autocomplete: 'off' });
      const tiles = el('div', { className: 'nj-tiles' });
      const toggle = name => { set(get().includes(name) ? get().filter(x => x !== name) : [...get(), name]); changed(); paint(); drawHead(); };
      function paint() {
        const q = query.trim().toLowerCase();
        const shown = options.filter(o => !q || o.name.toLowerCase().includes(q) || (o.hint || '').toLowerCase().includes(q))
          .sort((a, b) => (get().includes(b.name) - get().includes(a.name))).slice(0, limit);
        put(tiles, ...(shown.length ? shown.map(o => el('button', { type: 'button', className: 'nj-tile' + (get().includes(o.name) ? ' on' : ''), title: o.hint || o.name,
          ariaPressed: String(get().includes(o.name)), onclick: () => toggle(o.name) }, o.icon(), el('span', { textContent: o.name })))
          : [el('p', { className: 'sub', textContent: free && q ? _('Listede yok: Enter ile "{0}" adını olduğu gibi ekle.', search.value.trim()) : _('Eşleşen bir şey yok.') })]));
      }
      search.oninput = () => { query = search.value; paint(); };
      search.onkeydown = e => { if (free && e.key === 'Enter' && search.value.trim()) { const v = search.value.trim(); if (!get().includes(v)) set([...get(), v]); search.value = ''; query = ''; changed(); paint(); drawHead(); } };
      paint();
      return el('div', { className: 'nj-grid' }, search, tiles);
    }
    const gemOptions = pick => index.filter(g => pick(g) && g.tier !== 0).sort((a, b) => a.name.localeCompare(b.name))
      .map(g => ({ name: g.name, hint: (g.tags || []).slice(0, 4).join(' · '), icon: () => imgOf(g.icon) }));
    const section = (title, ...kids) => el('section', { className: 'nj-sec' }, el('h4', { textContent: title }), ...kids);

    /* ---- sekmeler ---- */
    const panels = {
      skills: () => {
        const linkedBox = el('div', { className: 'nj-linked' });
        let linkedSec = null;
        const drawLinked = () => { if (linkedSec) linkedSec.hidden = !f.skills.length; put(linkedBox, ...f.skills.map(skill => el('div', { className: 'nj-linkrow' }, el('div', { className: 'nj-linkhead' }, imgOf(gemIcon.get(skill)), el('b', { textContent: skill })),
          grid(gemOptions(g => g.support), () => f.linked[skill] || [], v => { f.linked[skill] = v; }, { placeholder: _('Bağlı support ara…'), limit: 24 })))); };
        const skills = grid(gemOptions(g => !g.support), () => f.skills, v => { f.skills = v; drawLinked(); }, { placeholder: _('Skill ara (ör. Fireball)…') });
        linkedSec = section(_('Skill\'e bağlı support (isteğe bağlı)'), linkedBox);
        drawLinked();
        return [section(_('Ana skill ya da Spirit skill'), el('p', { className: 'sub', textContent: _('Birden çok seçebilirsin; build\'de bunların hepsi olan karakterler listelenir.') }), skills),
          linkedSec];
      },
      passives: () => [
        section(_('Pasifler'), el('p', { className: 'sub', textContent: _('Keystone ve notable pasifler.') }),
          grid([...passives].sort((a, b) => b[1].keystone - a[1].keystone || a[0].localeCompare(b[0])).map(([name, p]) => ({ name, hint: p.stats, icon: () => sprite(p.icon) })), () => f.passives, v => { f.passives = v; }, { placeholder: _('Pasif ara (ör. Point Blank)…') })),
        section(_('Anoint edilmiş pasif'), grid([...anoint].sort((a, b) => a[0].localeCompare(b[0])).map(([name, p]) => ({ name, hint: p.stats, icon: () => sprite(p.icon) })), () => f.anointed, v => { f.anointed = v; }, { placeholder: _('Anoint ara…') })),
        section(_('Skill özelliği'), el('div', { className: 'nj-traits' }, ...NINJA_TRAITS.map(([name, emoji]) => el('button', { type: 'button', className: 'nj-tile small' + (f.traits.includes(name) ? ' on' : ''),
          ariaPressed: String(f.traits.includes(name)), onclick: () => { f.traits = f.traits.includes(name) ? f.traits.filter(x => x !== name) : [...f.traits, name]; changed(); drawPanel(); drawHead(); } },
          el('span', { className: 'nj-emoji', textContent: emoji }), el('span', { textContent: name })))))],
      items: () => {
        const picks = (list, key) => el('div', { className: 'nj-tiles slots' }, ...list.map(s => el('button', { type: 'button', className: 'nj-tile small' + (f[key].includes(s[0]) ? ' on' : ''), title: s[0],
          ariaPressed: String(f[key].includes(s[0])), onclick: () => { f[key] = f[key].includes(s[0]) ? f[key].filter(x => x !== s[0]) : [...f[key], s[0]]; changed(); drawPanel(); drawHead(); } }, slotIcon(s), el('span', { textContent: s[0].replace(/^(Rare|Magic) /, '') }))));
        const slot = el('select', { ariaLabel: _('Slot') }, ...NINJA_SLOTLIST.map(s => el('option', { value: s, textContent: s })));
        slot.value = f.baseSlot || 'Weapon'; slot.onchange = () => { f.baseSlot = slot.value; changed(); };
        const free = el('input', { className: 'box', value: f.weaponmode || '', placeholder: 'Bow / Quiver', ariaLabel: _('Silah düzeni'), title: _('poe.ninja\'daki "Weapon Configuration" değeri') });
        free.oninput = () => { f.weaponmode = free.value; changed(); drawHead(); };
        return [section(_('Ekipman'), picks(NINJA_SLOTS, 'items')), section(_('Silah'), picks(NINJA_WEAPONS, 'items')), section(_('Yan el'), picks(NINJA_OFFHANDS, 'items')),
          section(_('Silah düzeni'), free),
          el('details', { className: 'nj-more' }, el('summary', { textContent: _('Squire eşyaları') }), picks([...NINJA_SLOTS, ...NINJA_WEAPONS, ...NINJA_OFFHANDS], 'squire')),
          el('details', { className: 'nj-more' }, el('summary', { textContent: _('Belirli bir eşya: taban ve mod') }),
            el('div', { className: 'nj-slotrow' }, el('span', { className: 'sub', textContent: _('Slot:') }), slot),
            grid([], () => f.bases, v => { f.bases = v; }, { placeholder: _('Taban adı yaz, Enter (ör. Warmonger Bow)'), free: true }),
            grid([], () => f.mods, v => { f.mods = v; }, { placeholder: _('Mod yaz, Enter (ör. #% increased Physical Damage)'), free: true }))];
      },
      limits: () => [section(_('Sayısal sınırlar'), el('p', { className: 'sub', textContent: _('Boş bıraktığın sınır uygulanmaz.') }),
        el('div', { className: 'nj-ranges' }, ...NINJA_RANGES.map(([emoji, label, key]) => {
          const box = k => { const i = el('input', { className: 'box num', type: 'number', min: 0, placeholder: k === 'Min' ? _('En az') : _('En çok'), value: f[key + k] ?? '', ariaLabel: `${label} ${k}`,
            title: (k === 'Max' && key !== 'level') || key === 'dps' ? _('poe.ninja bu sınırı kabul etmezse yok sayar (doğrulanmadı)') : '' });
            i.oninput = () => { f[key + k] = i.value; changed(); }; i.onchange = () => { drawHead(); }; return i; };
          return el('div', { className: 'nj-range' }, el('span', { className: 'nj-emoji big', textContent: emoji }), el('b', { textContent: label }), box('Min'), el('span', { textContent: '–' }), box('Max'));
        })))],
    };
    const TAB_NAMES = { skills: _('Skill\'ler'), passives: _('Pasifler'), items: _('Eşyalar'), limits: _('Sınırlar') };
    drawPanel = () => {
      put(panel, ...panels[tab]());
      put(tabs, ...Object.keys(panels).map(k => {
        const count = { skills: f.skills.length + Object.values(f.linked).flat().length, passives: f.passives.length + f.anointed.length + f.traits.length,
          items: f.items.length + f.squire.length + f.bases.length + f.mods.length + (f.weaponmode?.trim() ? 1 : 0), limits: NINJA_RANGES.filter(([, , key]) => [f[key + 'Min'], f[key + 'Max']].some(v => v !== '' && v != null && Number.isFinite(Number(v)))).length }[k];
        return el('button', { type: 'button', role: 'tab', className: 'nj-tab' + (k === tab ? ' on' : ''), ariaSelected: String(k === tab), onclick: () => { tab = k; store(NINJA_TAB, k); drawPanel(); } },
          el('span', { className: 'nj-emoji', textContent: TAB_ICONS[k] }), el('span', { textContent: TAB_NAMES[k] }), count ? el('em', { textContent: String(count) }) : null);
      }));
    };

    /* ---- üst: sınıf resimleri, ad, lig ---- */
    const head = el('div', { className: 'nj-head' });
    const classes = data.classes.map(c => c.name).sort((a, b) => NINJA_CLASSES.indexOf(a) - NINJA_CLASSES.indexOf(b));
    const drawHead = () => {
      const root = data.classes.find(c => c.name === f.cls || c.asc.some(a => a.name === f.cls));
      const name = el('input', { className: 'box', value: f.name || '', placeholder: _('Karakter adı'), ariaLabel: _('Karakter adı') });
      name.oninput = () => { f.name = name.value; changed(); };
      const league = el('input', { className: 'box', value: f.league, ariaLabel: _('Lig'), title: _('Ticaret sitesindeki lig adı: lig değişince buradan güncelle') });
      league.oninput = () => { f.league = league.value.trim(); store(LEAGUE_KEY, f.league); update(); };
      put(head, el('div', { className: 'nj-classes' }, ...classes.map(c => el('button', { type: 'button', className: 'nj-class' + (root?.name === c ? ' on' : ''), title: c, ariaPressed: String(root?.name === c),
        onclick: () => { f.cls = root?.name === c && f.cls === c ? '' : c; changed(); drawHead(); } }, imgOf(`/art/${c.toLowerCase()}.webp`), el('span', { textContent: c })))),
        root ? el('div', { className: 'nj-asc' }, el('span', { className: 'sub', textContent: _('Ascendancy:') }), ...root.asc.map(a => el('button', { type: 'button', className: 'chip' + (f.cls === a.name ? ' on' : ''),
          onclick: () => { f.cls = f.cls === a.name ? root.name : a.name; changed(); drawHead(); } }, a.name))) : null,
        el('div', { className: 'nj-who' }, name, league));
    };

    drawHead(); drawPanel(); update();
    return el('div', { className: 'nj-box' },
      el('div', { className: 'nj-intro' }, el('h3', { textContent: _('Build mi arıyorsun?') }),
        el('p', { className: 'sub', textContent: _('Sınıfı seç, istediğin skill, pasif ve eşyaları işaretle; seçtiklerinle poe.ninja\'da arama açılır.') })),
      head, tabs, panel, bar);
  }

  function entry() {
    const box = el('textarea', { className: 'box', rows: 4, placeholder: _('Path of Building kodunu buraya yapıştır'), ariaLabel: _('Path of Building kodu') });
    const run = el('button', { type: 'button', className: 'chip primary bv-open', textContent: _('Aç'), onclick: () => { if (box.value.trim()) open(box.value); } });
    box.addEventListener('paste', () => setTimeout(() => { if (Pob.isCode(box.value.replace(/\s+/g, ''))) open(box.value); }, 0));
    return el('section', { className: 'bv-entry' }, box,
      el('div', { className: 'stepactions' }, run, view ? el('button', { type: 'button', className: 'chip', textContent: _('Vazgeç'), onclick: () => { entering = false; problem = ''; draw(); } }) : null),
      problem ? el('p', { className: 'sub warn', role: 'alert', textContent: problem }) : null,
      el('p', { className: 'sub', textContent: _('poe.ninja\'da bir karakter sayfasındaki "Import code for Path of Building" kodu ya da kendi Path of Building 2 kodun olur. Kod tarayıcında okunur; DPS hesabı için sunucumuza gönderilir, saklanmaz.') }),
      savedList(), data ? ninjaRow() : null);
  }

  /* ---------- özet ---------- */
  function header() {
    const main = byId.get(view.mainGem);
    const r = dps?.result;
    const top = topSkill();
    const stat = (value, label) => el('div', { className: 'bv-stat' }, el('strong', { textContent: value }), el('span', { textContent: label }));
    const stats = () => [
      top && (top.dps > 0 || top.minion !== null) ? stat(number(top.minion ?? top.dps),
        (top.minion !== null ? 'minion DPS' : top.average ? _('vuruş başına') : 'DPS') + (top.main ? '' : ` · ${top.name}`)) : null,
      r ? stat(number(r.life), 'Life') : null,
      r?.energyShield ? stat(number(r.energyShield), 'Energy Shield') : null];
    const head = el('header', { className: 'bv-head' },
      el('img', { src: `/art/${view.cls.name.toLowerCase()}.webp`, alt: '' }),
      el('div', { className: 'bv-who' }, el('h2', { textContent: view.asc?.name || view.cls.name, lang: 'en' }),
        el('span', { className: 'sub', textContent: [view.asc ? view.cls.name : '', _('Sv {0}', view.level), main?.name].filter(Boolean).join(' · ') })),
      el('div', { className: 'bv-stats' }, ...stats(),
        stat(view.ascOrder.length ? `${view.main.length} + ${view.ascOrder.length}` : String(view.main.length), _('pasif puan'))),
      saveControl(), el('button', { type: 'button', className: 'chip', textContent: _('Neden çalışıyor? Çözümle'), title: _('Build Çözümleyici\'de aç'), onclick: () => Decode.from(code, view.stages.length ? view.stage : null, BuildSaves.find(saves(), code)?.name || '') }),
      saves().length ? el('button', { type: 'button', className: 'chip' + (showSaves ? ' on' : ''), textContent: _('Build\'lerim ({0})', saves().length), ariaExpanded: String(showSaves),
        title: _('Kayıtlı build\'ler'), onclick: () => { showSaves = !showSaves; renaming = ''; draw(); } }) : null,
      el('button', { type: 'button', className: 'chip bv-new', textContent: _('Başka build aç'), onclick: () => { entering = true; problem = ''; draw(); scrollTo(0, 0); } }),
      saveNote ? el('p', { className: 'sub warn bv-msg', role: 'alert', textContent: saveNote }) : null,
      dps?.msg ? el('p', { className: 'sub bv-msg', role: 'status', textContent: dps.msg }) : null,
      r && view.stages.length ? el('p', { className: 'bv-final', textContent: _('DPS, Life ve Energy Shield, kodda yazan karakter seviyesiyle (Sv {0}) hesaplanır.', view.level) }) : null);
    // Sayfa aşağı kayınca görünen ince şerit: DPS, Life ve Energy Shield.
    if (entering) return head;
    dockAfter = head;
    return [head, el('div', { className: 'bv-dock' }, el('div', { className: 'bv-stats' }, ...stats()))];
  }

  let dockAfter = null;              // şerit, bu başlık üst menünün altında kaybolunca görünür
  function paintDock() {
    const dock = document.querySelector('.bv-dock');
    if (!dock) return;
    const top = document.querySelector('nav')?.offsetHeight || 0;
    dock.style.top = `${top}px`;
    dock.classList.toggle('on', dockAfter.isConnected && dockAfter.offsetParent !== null && dockAfter.getBoundingClientRect().bottom < top);
  }
  addEventListener('scroll', paintDock, { passive: true });
  addEventListener('resize', paintDock);

  // Kenardaki bölüm rayı: Özet, Skill'ler, Ekipman, Pasif ağaç arasında hızlı geçiş (telefonda alt çubuk).
  // Üst menünün `nav` stili uygulanmasın diye <div>.
  const RAIL_ICONS = {
    top: '<path d="M12 19V5M6 11l6-6 6 6"/>',
    skill: '<path d="M12 3l7 9-7 9-7-9z"/><path d="M5 12h14"/>',
    gear: '<path d="M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z"/>',
    tree: '<circle cx="12" cy="5" r="2.5"/><circle cx="5" cy="18" r="2.5"/><circle cx="19" cy="18" r="2.5"/><circle cx="12" cy="13" r="2"/><path d="M12 7.5V11M10.5 14.5L7 16.5M13.5 14.5l3.5 2"/>' };
  let railParts = [], railPeek = 0;

  function rail(parts) {
    railParts = parts;
    const fill = el('b');
    return el('div', { className: 'bv-rail', role: 'navigation', ariaLabel: _('Bölümler') }, el('i', {}, fill),
      ...parts.map(([key, name, node], i) => {
        const b = el('button', { type: 'button', onclick: () => {
          const above = (document.querySelector('nav')?.offsetHeight || 0) + (document.querySelector('.bv-dock')?.offsetHeight || 0) + 12;
          scrollTo({ top: i ? node.getBoundingClientRect().top + scrollY - above : 0, behavior: 'smooth' });
        } });
        b.innerHTML = `<svg viewBox="0 0 24 24" aria-hidden="true">${RAIL_ICONS[key]}</svg>`;
        b.append(el('span', { textContent: name }));
        return b;
      }));
  }

  // Bulunulan durak parlar, çizgi oraya kadar dolar; kaydırırken adı kısa süre görünür.
  function paintRail(scrolling) {
    const box = document.querySelector('.bv-rail');
    if (!box || host().hidden) return;
    const mark = innerHeight * .4;
    let on = 0;
    railParts.forEach(([, , node], i) => { if (i && node.getBoundingClientRect().top < mark) on = i; });
    if (scrollY && innerHeight + scrollY >= document.documentElement.scrollHeight - 4) on = railParts.length - 1;
    box.querySelectorAll('button').forEach((b, i) => {
      b.classList.toggle('on', i === on);
      b.classList.toggle('done', i < on);
      b.ariaCurrent = i === on ? 'true' : null;
    });
    box.querySelector('i b').style.height = `${on / (railParts.length - 1) * 100}%`;
    if (!scrolling) return;
    box.classList.add('peek');
    clearTimeout(railPeek);
    railPeek = setTimeout(() => box.classList.remove('peek'), 1100);
  }
  addEventListener('scroll', () => paintRail(true), { passive: true });
  addEventListener('resize', () => paintRail());

  const stageTabs = () => view.stages.length ? el('div', { className: 'bv-stages', role: 'group', ariaLabel: _('Aşama') },
    el('span', { className: 'sub', textContent: _('Aşama') }), ...view.stages.map((name, i) => el('button', { type: 'button', className: 'chip' + (view.stage === i ? ' on' : ''),
      textContent: name, ariaPressed: String(view.stage === i), onclick: () => open(code, i) }))) : null;

  // Taban adı: sihirli/normal eşyada ayrı yazmaz, eşya adının içinden bulunur.
  const baseOf = item => item.base || Object.keys(art.classes).filter(b => item.name.includes(b)).sort((a, b) => b.length - a.length)[0] || item.name;
  const match = item => Items.matchItem(items, { ...item, base: baseOf(item) }, art.classes[baseOf(item)]);
  // Eşyayı takmak için gereken seviye: koddaki LevelReq, yoksa tabanınki.
  function required(item) {
    return Math.max(item.req || 0, art.levels[baseOf(item)] || 0);
  }

  /* ---------- karakter değerleri (Path of Building motorundan; motor yoksa bölüm görünmez) ---------- */
  function statSheet(top) {
    const values = dps?.result?.stats;
    if (!values) return null;
    const locale = SITE_LANG === 'en' ? 'en-US' : 'tr-TR';
    const has = key => values[key] !== null && values[key] !== undefined;   // PoB sonsuz değeri (ör. chaos bağışıklığı) boş gelir
    const show = (key, suffix = '') => has(key) ? (key === 'move' && values[key] > 0 ? '+' : '') + number(values[key]) + suffix : '∞';
    const box = (cls, ...kids) => el('div', { className: cls }, ...kids);
    const value = (tag, text) => el(tag, { textContent: text });
    const title = text => el('h4', { textContent: text });
    const gem = top && view.skills.map(k => byId.get(k.gem)).find(g => g.name === top.name);
    const facts = top ? [top.speed ? _('Hız: {0}/s', top.speed.toLocaleString(locale)) : '', top.crit ? _('Kritik: %{0}', top.crit.toLocaleString(locale)) : ''].filter(Boolean).join(' · ') : '';
    const hero = top && (top.dps > 0 || top.minion !== null) ? box('bv-st-hero', gem ? icon(gem.icon) : null,
      box('', el('small', { textContent: top.name, lang: 'en' }), el('strong', { textContent: dpsText(top), lang: top.minion === null && top.average ? SITE_LANG : 'en' }), facts ? value('em', facts) : null)) : null;
    const attr = (key, name, colour) => box(`bv-st-attr c-${colour}`, value('b', show(key)), value('span', name));
    const pool = (key, name, colour) => box(`bv-st-pool p-${colour}`, value('span', name), value('b', show(key)));
    // Direnç çubuğu %75 sınırına göre dolar; eksi dirençte boş kalır, sayı yazılır.
    const resist = (key, name, colour) => box(`bv-st-res c-${colour}`, value('span', name),
      el('i', {}, el('u', { style: `width:${Math.max(0, Math.min(100, (values[key] || 0) / 75 * 100))}%` })), value('b', show(key, '%')));
    const line = ([key, name, suffix = '']) => box('bv-st-line', value('span', name), value('b', show(key, suffix)));
    const hit = ([key, name, colour]) => box(`bv-st-hit c-${colour}`, value('b', show(key)), value('span', name));
    return el('div', { className: 'bv-sheet', role: 'group', ariaLabel: _('Karakter değerleri') }, hero,
      box('bv-st-attrs', attr('str', 'Strength', 'str'), attr('dex', 'Dexterity', 'dex'), attr('int', 'Intelligence', 'int')),
      box('bv-st-pools', pool('life', 'Life', 'life'), pool('es', 'Energy Shield', 'es'), pool('mana', 'Mana', 'mana'), pool('spirit', 'Spirit', 'spirit')),
      title(_('Dirençler')),
      box('', resist('fire', 'Fire', 'fire'), resist('cold', 'Cold', 'int'), resist('lightning', 'Lightning', 'light'), resist('chaos', 'Chaos', 'chaos')),
      title(_('Savunma')),
      box('bv-st-lines', ...[['armour', 'Armour'], ['evasion', 'Evasion'], ['block', 'Block Chance', '%'], ['ward', 'Runic Ward'], ['move', 'Movement Speed', '%'], ['ehp', 'EHP']].map(line)),
      title(_('Tek vuruşta dayanılan')),
      box('bv-st-hits', ...[['hitPhysical', 'Physical', 'none'], ['hitFire', 'Fire', 'fire'], ['hitCold', 'Cold', 'int'], ['hitLightning', 'Lightning', 'light'], ['hitChaos', 'Chaos', 'chaos']].map(hit)));
  }
  // Ana skill; hesaplananlar arasında yoksa (ör. eşyadan gelen grup) en yüksek DPS'li skill.
  const topSkill = () => {
    const list = dps?.result?.skills || [];
    return list.find(k => k.main && (k.dps > 0 || k.minion !== null)) || [...list].sort((a, b) => (b.minion ?? b.dps) - (a.minion ?? a.dps))[0];
  };

  /* ---------- yazarın notu (koddaki PoB Notes; kendi yorumumuz eklenmez) ---------- */
  const authorNote = () => view.notes ? el('details', { className: 'bv-note' }, el('summary', { textContent: _('Yazarın notu') }), el('p', { textContent: view.notes })) : null;

  /* ---------- skill'ler ---------- */
  // Üzerine gelince (ya da klavyeyle odaklanınca) gem bilgi penceresi; tıklayınca gem kartı açılır.
  const peek = (node, id, level) => {
    node.onmouseenter = node.onfocus = () => schedulePreview(id, node, level);
    node.onmouseleave = node.onblur = scheduleClose;
    return node;
  };
  // Skill ve support'lar koddaki gibi gösterilir: yedek önerilmez, seviyeye göre değiştirilmez.
  function skills() {
    const byName = new Map((dps?.result?.skills || []).map(k => [k.name, k]));
    // Koddaki build aynı tekil support'u iki skill'e takmışsa oyun buna izin vermez.
    const copies = new Map();
    for (const k of view.skills) for (const id of k.supports) if (byId.get(id) && BuildSummary.once(byId.get(id))) copies.set(id, (copies.get(id) || 0) + 1);
    const card = k => {
      const g = byId.get(k.gem), r = byName.get(g.name);
      const support = id => {
        const s = byId.get(id);
        return el('li', {}, peek(el('a', { href: href(s.id) }, icon(s.icon), s.name,
          copies.get(s.id) > 1 ? el('small', { className: 'idea warn', textContent: '⚠', title: _('Karakterde yalnız bir skill\'e takılabilir; bu build\'de birden çok skill\'de görünüyor.') }) : null), s.id, 1));
      };
      const supports = k.supports.filter(id => byId.has(id));
      return el('article', { className: 'bv-skill' + (k.gem === view.mainGem ? ' main' : '') },
        peek(el('a', { className: 'bv-gem', href: href(k.gem) }, icon(g.icon), el('span', {}, el('b', { textContent: g.name }),
          el('small', { className: 'sub', textContent: _('Sv {0}', k.level) + (k.gem === view.mainGem ? _(' · ana skill') : '') }))), k.gem, k.level),
        BuildSummary.spiritGem(g) ? el('small', { className: 'bv-spirit', textContent: _('Uncut Spirit Gem (Level {0}) gerekir', g.tier),
          title: _('Spirit gem\'i: normal Uncut Skill Gem ile kesilmez.') }) : null,
        r && (r.dps > 0 || r.minion !== null) ? el('strong', { className: 'bv-dps', textContent: dpsText(r) }) : null,
        supports.length ? el('ul', {}, ...supports.map(support)) : null);
    };
    const need = BuildSummary.needText(BuildSummary.supportNeed(view.skills.flatMap(k => k.supports.map(id => byId.get(id)).filter(Boolean))));
    return el('section', { className: 'bv-block' }, el('h3', { textContent: _('Skill\'ler') }),
      need ? el('p', { className: 'sub bv-need', textContent: _('Bu support\'lar için en az {0} gerekir (her support rengindeki nitelikten 5 ister).', need) }) : null,
      el('div', { className: 'bv-skills' }, ...view.skills.map(card)));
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
  // Temple (Incursion) uzuvları: oyun verisinde kendi resimleri yok (hepsi aynı yedek harita resmi), bu yüzden emoji ile gösterilir.
  const LIMB = /(?:Arm|Leg)$|^Maligaro's Perfection$/;
  const limbIcon = item => LIMB.test(item.base || item.name) ? (/Leg$/.test(item.base || item.name) ? '🦵' : '💪') : '';
  const noPicture = item => el('span', { className: 'bv-fallback' }, el('em', { textContent: limbIcon(item) || '💎' }), el('small', { textContent: item.name }));
  // Boş yuvada silik simge
  const SLOT_GLYPH = { Weapon: '⚔', Helmet: '⛑', 'Body Armour': '🦺', Ring: '💍', Amulet: '📿', Gloves: '🧤', Belt: '🎗', Boots: '👢', Flask: '🧪', Charm: '🔮' };
  const slotName = item => { const slot = item.slot.replace(' Swap', ''); return SLOT_NAMES[slot] || slot.replace(/ \d+$/, ''); };

  // Eşyanın ticaret araması: unique ad ile; diğerlerinde eşleşen modların yarısı tutsa yeter.
  function trade(item) {
    const league = load(LEAGUE_KEY, DEFAULT_LEAGUE);
    if (item.rarity === 'UNIQUE') return { url: Items.uniqueUrl(item.name, item.base, league), unmatched: 0 };
    const rec = items ? match(item) : null;
    if (!rec?.prefixes.length) return { url: '', unmatched: 0 };
    return { url: Items.tradeUrl(rec, league, Math.max(1, Math.ceil(rec.prefixes.length / 2))), unmatched: rec.unmatched };
  }

  // Eşya kartı ("vitrin"): eşyanın kendi resminden bulanık arka plan, rarity renginde çerçeve ve köşeler, modlar cam panellerde.
  const RARITY_NAME = { UNIQUE: 'Unique', RARE: 'Rare', MAGIC: 'Magic', NORMAL: 'Normal' };
  function detail(item) {
    const line = (mod, cls) => translated(el('li', { className: cls, textContent: mod.text }), mod.text);
    const { url, unmatched } = trade(item);
    const pic = picture(item), need = required(item);
    const panel = (list, cls = '') => list.length ? el('div', { className: 'bvd-panel' }, el('ul', { className: cls }, ...list)) : null;
    return el('div', { className: 'bv-detail r-' + item.rarity.toLowerCase() },
      pic ? el('div', { className: 'bvd-bg', style: `background-image:url("${pic}")` }) : null, el('div', { className: 'bvd-shade' }),
      el('i', { className: 'bvd-corner tl' }), el('i', { className: 'bvd-corner tr' }), el('i', { className: 'bvd-corner bl' }), el('i', { className: 'bvd-corner br' }),
      el('div', { className: 'bvd-in' },
        el('div', { className: 'bvd-ribbon', textContent: limbIcon(item) ? _('Uzuvlar (Temple)') : `${RARITY_NAME[item.rarity] || item.rarity} · ${slotName(item)}` }),
        el('div', { className: 'bvd-art' }, pic ? el('img', { src: pic, alt: '' }) : limbIcon(item) ? el('span', { className: 'bv-emoji big', textContent: limbIcon(item) }) : null),
        el('div', { className: 'bvd-name', lang: 'en', textContent: item.name }),
        item.base && item.base !== item.name ? el('div', { className: 'bvd-base', textContent: item.base }) : null,
        item.runes.length ? el('div', { className: 'bvd-runes' }, ...item.runes.map(r => el('span', { textContent: r }))) : null,
        panel(item.implicits.map(m => line(m, '')), 'implicit'),
        panel(item.mods.map(m => line(m, m.tags.join(' ')))),
        el('div', { className: 'bvd-row' },
          el('span', { className: 'bvd-badges' },
            item.corrupted ? el('span', { className: 'bvd-badge bad', textContent: 'Corrupted' }) : null,
            need > 1 ? el('span', { className: 'bvd-badge req', textContent: _('Sv {0}', need) }) : null),
          url ? el('a', { className: 'chip', textContent: _('Ticarette ara'), target: '_blank', rel: 'noopener', href: url }) : null),
        url && unmatched ? el('small', { className: 'sub', textContent: _('{0} mod aramaya eklenemedi.', unmatched) }) : null,
        ...similar(item)));
  }

  // Ara seviye aramasında neyin aranacağını kullanıcı seçer; seçim eşya başına, sayfa açık kaldıkça hatırlanır.
  const criteria = new WeakMap();
  // Aralıklar çeviri için tek bir işaret sayıya iner (çeviri kalıbı sayıdan bağımsız), sonra '#' olur.
  const RANGE = /\(-?\d+(?:\.\d+)?--?\d+(?:\.\d+)?\)/g, MARK = '987654';
  async function modLabel(text) {
    const plain = text.replace(RANGE, '#');
    if (SITE_LANG !== 'tr') return plain;
    try { const r = await translate(text.replace(RANGE, MARK)); return r.tr ? r.tr.replaceAll(MARK, '#') : plain; } catch { return plain; }
  }
  const TOTAL_NAMES = {
    'pseudo.pseudo_total_resistance': _('Toplam direnç (ateş, soğuk, yıldırım, chaos)'),
    'pseudo.pseudo_total_elemental_resistance': _('Toplam element direnci (ateş, soğuk, yıldırım)'),
    'pseudo.pseudo_total_life': _('Toplam maksimum Life'),
    'pseudo.pseudo_total_energy_shield': _('Toplam maksimum Energy Shield'),
    'pseudo.pseudo_total_mana': _('Toplam maksimum Mana'),
  };

  // "+ Özellik ekle" kutusu: yazdıkça daralan liste. `taken` zaten listede olan kodlar.
  function adder(rec, taken, add) {
    const list = el('div', { className: 'bv-add-list', hidden: true });
    const input = el('input', { type: 'text', autocomplete: 'off', placeholder: _('+ Özellik ekle (örn. direnç, life, hız)'), ariaLabel: _('Özellik ekle') });
    const { totals, mods } = Items.addable(items, rec.slot);
    // Liste hemen açılır (önce özgün İngilizce satırlar); Türkçeler geldikçe yerine yazılır.
    const options = { totals: totals.map(t => ({ ...t, label: TOTAL_NAMES[t.id], number: true })),   // en az değer kutusu: sayılı özelliklerde
      mods: mods.map(m => ({ ...m, label: m.text.replace(RANGE, '#'), number: /\d/.test(m.text) })) };
    const sort = () => options.mods.sort((a, b) => a.label.localeCompare(b.label, SITE_LANG));
    const show = () => {
      list.hidden = false;
      const q = foldTr(input.value.trim()), used = taken();
      const section = (title, rows) => {
        const hit = rows.filter(o => !used.has(o.id) && Items.matches(q, foldTr(`${o.label} ${o.text}`)));
        return hit.length ? [el('small', { textContent: title }), ...hit.map(o => el('button', { type: 'button', textContent: o.label,
          onpointerdown: e => e.preventDefault(),   // tıklarken kutunun odağı (ve liste) kaybolmasın
          onclick: () => { add(o); input.value = ''; list.hidden = true; } }))] : [];
      };
      const found = [...section(_('Toplam aramaları'), options.totals), ...section(_('Bu eşyada çıkabilenler'), options.mods)];
      const top = list.scrollTop;
      put(list, ...(found.length ? found : [el('small', { textContent: _('Uyan özellik yok') })]));
      list.scrollTop = top;
    };
    const prepare = () => {
      if (prepare.done) return;
      prepare.done = true;
      sort();
      let timer = 0;
      Promise.all(options.mods.map(o => modLabel(o.text).then(label => {
        o.label = label;
        timer ||= setTimeout(() => { timer = 0; if (!list.hidden) show(); }, 300);   // her satırda değil, toplu yenile
      }))).then(() => { sort(); if (!list.hidden) show(); });
    };
    input.onfocus = input.oninput = input.onclick = () => { prepare(); show(); };
    const box = el('div', { className: 'bv-add' }, input, list);
    box.addEventListener('focusout', e => { if (!box.contains(e.relatedTarget)) list.hidden = true; });
    box.addEventListener('keydown', e => { if (e.key === 'Escape') { list.hidden = true; } });
    return box;
  }

  // Fiyat satırı: en yüksek fiyat + simgeli para birimi listesi (ticaret sitesindeki seçenekler).
  function pricer(c, update) {
    const label = ([id, name]) => (id === '' ? _('Fark etmez') : id === 'exalted_divine' ? _('Exalted veya Divine') : name);
    const face = o => [...o[2].map(i => el('img', { src: `/art/cur-${i}.webp`, alt: '' })), el('span', { textContent: label(o) })];
    const current = () => Items.CURRENCIES.find(o => o[0] === c.cur);
    const pick = el('button', { type: 'button', className: 'bv-pick', ariaExpanded: 'false' });
    const list = el('div', { className: 'bv-curlist', hidden: true });
    const open = on => { list.hidden = !on; pick.ariaExpanded = String(on); if (on) list.scrollIntoView({ block: 'nearest' }); };
    const paint = () => {
      put(pick, ...face(current()), el('i', { textContent: '▾' }));
      pick.title = pick.ariaLabel = `${_('Para birimi')}: ${label(current())}`;
    };
    put(list, ...Items.CURRENCIES.map(o => el('button', { type: 'button', className: o[0] === c.cur ? 'on' : '', onclick: e => {
      c.cur = o[0];
      list.querySelector('.on')?.classList.remove('on');
      e.currentTarget.classList.add('on');
      paint(); open(false); update(); pick.focus();
    } }, ...face(o))));
    list.onpointerdown = e => e.preventDefault();   // tıklarken odak kaçıp liste kapanmasın
    pick.onclick = () => { open(list.hidden); pick.focus(); };
    paint();
    const max = el('input', { type: 'number', min: '0', value: c.max ?? '', placeholder: '—', ariaLabel: _('En fazla fiyat'),
      oninput: e => { c.max = e.target.value === '' ? null : Number(e.target.value); update(); } });
    const box = el('div', { className: 'bv-price' }, el('span', { textContent: _('En fazla fiyat') }), max, pick, list);
    box.addEventListener('focusout', e => { if (!box.contains(e.relatedTarget)) open(false); });
    box.addEventListener('keydown', e => { if (e.key === 'Escape') open(false); });
    return box;
  }

  function chooser(item, rec) {
    const mods = rec.prefixes;
    // Seviye sınırının başlangıcı: aşama adında aralık varsa onun üstü, yoksa koddaki karakter seviyesi.
    if (!criteria.has(item)) criteria.set(item, { open: false, lvl: true, max_lvl: BuildSummary.stageRange(view.stages[view.stage])?.[1] || view.level, need: Math.ceil(mods.length / 2), on: mods.map(() => true), min: mods.map(() => null), extra: [], cur: 'exalted', max: null });
    const c = criteria.get(item), count = () => c.on.filter(Boolean).length;
    const go = el('a', { className: 'chip primary bv-go', textContent: _('Ticarette ara'), target: '_blank', rel: 'noopener' });
    const need = el('b'), less = el('button', { type: 'button', className: 'chip bv-step', textContent: '−', ariaLabel: '−' }),
      more = el('button', { type: 'button', className: 'chip bv-step', textContent: '+', ariaLabel: '+' });
    const update = () => {
      const n = count();
      c.need = n ? Math.max(1, Math.min(c.need, n)) : 0;
      need.textContent = `${c.need} / ${n}`;
      less.disabled = c.need <= 1;
      more.disabled = c.need >= n;
      const picked = mods.map((m, i) => ({ trade: m.trade, min: c.min[i] })).filter((_unused, i) => c.on[i]);
      go.href = Items.tradeUrl({ ...rec, prefixes: picked, must: c.extra.filter(x => x.on), price: { option: c.cur, max: c.max } }, load(LEAGUE_KEY, DEFAULT_LEAGUE), c.need, c.lvl && c.max_lvl ? c.max_lvl : undefined);
    };
    less.onclick = () => { c.need--; update(); };
    more.onclick = () => { c.need++; update(); };
    const rows = mods.map((m, i) => {
      const box = el('input', { type: 'checkbox', checked: c.on[i] });
      const row = el('div', { className: 'bv-crit-mod' + (c.on[i] ? '' : ' off') }, el('label', {}, box, translated(el('span', { textContent: m.text }), m.text)),
        /\d/.test(m.text) ? el('input', { type: 'number', min: '0', value: c.min[i] ?? '', placeholder: 'min', title: _('En az değer'), ariaLabel: `${_('En az değer')}: ${m.text}`,
          oninput: e => { c.min[i] = e.target.value === '' ? null : Number(e.target.value); update(); } }) : null);
      box.onchange = () => { c.on[i] = box.checked; row.classList.toggle('off', !box.checked); update(); };
      return row;
    });
    // Eklenen özellikler: işaretliyse her sonuçta bulunur.
    const added = el('div');
    const paintAdded = () => put(added, ...(c.extra.length ? [el('small', { className: 'sub', textContent: _('Eklediklerin her sonuçta bulunur.') })] : []), ...c.extra.map(x => {
      const box = el('input', { type: 'checkbox', checked: x.on });
      const row = el('div', { className: 'bv-crit-mod new' + (x.on ? '' : ' off') }, el('label', {}, box, el('span', { textContent: x.label })),
        x.number ? el('input', { type: 'number', min: '0', value: x.min ?? '', placeholder: 'min', title: _('En az değer'), ariaLabel: `${_('En az değer')}: ${x.label}`,
          oninput: e => { x.min = e.target.value === '' ? null : Number(e.target.value); update(); } }) : null,
        el('button', { type: 'button', className: 'bv-del', textContent: '✕', title: _('Kaldır'), ariaLabel: `${_('Kaldır')}: ${x.label}`,
          onclick: () => { c.extra.splice(c.extra.indexOf(x), 1); paintAdded(); update(); } }));
      box.onchange = () => { x.on = box.checked; row.classList.toggle('off', !box.checked); update(); };
      return row;
    }));
    paintAdded();
    const taken = () => new Set([...c.extra.map(x => x.id), ...mods.map(m => m.trade[0])]);
    const search = adder(rec, taken, o => {
      c.extra.push({ id: o.id, label: o.label, number: o.number, min: null, on: true });
      paintAdded();
      update();
      added.lastElementChild.querySelector('input[type=number]')?.focus();
    });
    const level = el('input', { type: 'checkbox', checked: c.lvl });
    level.onchange = () => { c.lvl = level.checked; update(); };
    const highest = el('input', { type: 'number', min: '1', max: '100', value: c.max_lvl, ariaLabel: _('En yüksek gereken seviye'),
      oninput: e => { c.max_lvl = Math.min(100, Math.max(0, Math.floor(Number(e.target.value)) || 0)); update(); } });
    const panel = el('div', { className: 'bv-crit', hidden: !c.open },
      el('h4', { textContent: _('Aranacak özellikler · en az değer') }), ...rows, added, search,
      el('div', { className: 'bv-crit-need' }, el('span', { textContent: _('Eşyanın özelliklerinden en az kaçı tutsun?') }), less, need, more),
      el('div', { className: 'bv-crit-lvl' }, el('label', {}, level, el('span', { textContent: _('Gereken seviyesi en fazla') })), highest),
      pricer(c, update),
      go,
      rec.rarity ? el('small', { className: 'sub', textContent: rec.unmatched
        ? _('Unique olmayan eşyalarda arar; bu eşyanın {0} özel özelliği aramaya eklenemedi.', rec.unmatched) : _('Unique olmayan eşyalarda arar.') }) : null,
      el('small', { className: 'sub', textContent: _('Değer boş bırakılırsa o özelliğin her değeri kabul edilir. Implicit ve rune özellikleri aramaya girmez.') }));
    const toggle = el('button', { type: 'button', className: 'chip', textContent: `⚙ ${_('Benzerini ara')}`, ariaExpanded: String(c.open),
      onclick: () => { c.open = !c.open; panel.hidden = !c.open; toggle.ariaExpanded = String(c.open); } });
    update();
    return [toggle, panel];
  }

  // Benzerini arama: kullanıcının seçtiği özelliklerle ticaret sitesinde arar (mücevher dışında her eşyada).
  function similar(item) {
    // Unique'te de açılır: sıradan özellikleriyle unique olmayan bir benzeri aranır (özel etkiler başka eşyada bulunmaz).
    const rec = items ? match(item) : null;
    if (rec && item.rarity === 'UNIQUE') {
      rec.rarity = 'nonunique';
      rec.prefixes = rec.prefixes.map(m => ({ ...m, tierMin: null }));   // unique'in yüksek değerleri rare'de çıkmaz, alt sınır konmaz
    }
    return rec?.cat && rec.group !== 'jewel' ? chooser(item, rec) : [];
  }

  function gear(sheet) {
    if (!view.items.length) return null;
    const panel = el('div', { className: 'bv-panel' }), box = el('div', { className: 'bv-equip' }), order = el('div', { className: 'bv-order' });
    box.style.setProperty('--portrait', `url(/art/${view.cls.name.toLowerCase()}.webp)`);   // arkada sınıfın solgun resmi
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
          url ? el('img', { src: url, alt: '', loading: 'lazy' }) : noPicture(item), el('em', { className: 'bv-lbl', textContent: slotName(item) }));
        // Seçim yalnız tıklamayla değişir: fare sağdaki bilgiye giderken başka yuvaların üstünden geçse de sabit kalır.
        button.onclick = () => { select(item, button); if (matchMedia('(max-width: 800px)').matches) panel.scrollIntoView({ block: 'nearest' }); };
        buttons.push(button);
        return button;
      };
      // Seçili silah setinin eşyaları "Weapon N" yuvasında gösterilir.
      const suffix = weaponSet ? ' Swap' : '';
      const doll = el('div', { className: 'bv-doll' }), extra = el('div', { className: 'bv-extra' }), limbsBox = el('div', { className: 'bv-extra' });
      for (const [place, [x, y, w, h]] of Object.entries(PLACES)) {
        const item = view.items.find(i => i.slot === (/^Weapon/.test(place) ? place + suffix : place));
        const node = item ? slot(item) : el('div', { className: 'bv-slot empty', title: slotName({ slot: place }) }, el('span', { textContent: SLOT_GLYPH[place.replace(/ \d+$/, '')] || '' }));
        Object.assign(node.style, { left: x / 4.79 + '%', top: y / 4.79 + '%', width: w / 4.79 + '%', height: h / 4.79 + '%' });
        doll.append(node);
      }
      const rest = view.items.filter(i => !PLACES[i.slot.replace(' Swap', '')]);
      const limbs = rest.filter(limbIcon), jewels = rest.filter(i => !limbIcon(i));
      for (const item of jewels) extra.append(slot(item));
      for (const item of limbs) limbsBox.append(slot(item));
      const sets = view.items.some(i => / Swap/.test(i.slot)) ? el('div', { className: 'bv-sets' }, ...['I', 'II'].map((text, n) =>
        el('button', { type: 'button', className: 'chip' + (weaponSet === n ? ' on' : ''), textContent: text, ariaPressed: String(weaponSet === n),
          title: _('{0}. silah seti', n + 1), onclick: () => { weaponSet = n; paint(); } }))) : null;
      // Alt şerit: solda sınıf plaketi, ortada mücevherler ve Temple uzuvları.
      const plate = el('div', { className: 'bv-plate', title: view.cls.name }, el('div', { className: 'th' }, el('img', { src: `/art/${view.cls.name.toLowerCase()}.webp`, alt: '' })),
        el('div', { className: 'tx' }, el('small', { textContent: _('Sınıf') }), el('b', { textContent: view.cls.name })));
      put(box, sets, doll, el('div', { className: 'bv-foot' }, plate,
        el('div', { className: 'bv-mid' }, jewels.length ? el('h4', { textContent: _('Mücevherler') }) : null, jewels.length ? extra : null,
          limbs.length ? el('h4', { textContent: _('Uzuvlar (Temple)') }) : null, limbs.length ? limbsBox : null), el('span')));
      const current = view.items[picked];
      const shown = buttons.find(b => current && b.title === current.name) || buttons[0];
      if (shown) select(view.items.find(i => i.name === shown.title), shown);
    };
    // Takma sırası: eşyalar gereken seviyeye göre; tıklayınca o eşyanın kartı açılır.
    const paintOrder = () => {
      const list = view.items.filter(i => required(i) > 1).sort((a, b) => required(a) - required(b));
      if (!list.length) return;
      put(order, el('h4', { textContent: _('Takma sırası') }), el('p', { className: 'sub', textContent: _('Eşyaların gereken seviyesine göre; tıklayınca kartı açılır.') }),
        el('ol', {}, ...list.map(item => {
          const url = picture(item);
          return el('li', {}, el('button', { type: 'button', onclick: () => {
            weaponSet = / Swap/.test(item.slot) ? 1 : 0;
            picked = view.items.indexOf(item);
            paint();
            panel.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
          } }, el('b', { textContent: _('Sv {0}', required(item)) }), url ? el('img', { src: url, alt: '', loading: 'lazy' }) : limbIcon(item) ? el('span', { className: 'bv-emoji', textContent: limbIcon(item) }) : null,
          el('span', { textContent: `${slotName(item)}: ${item.name}` })));
        })));
    };
    paint();
    paintOrder();
    return el('section', { className: 'bv-block' }, el('h3', { textContent: _('Ekipman') }), el('a', { className: 'chip cm-go', href: L('/karsilastir'), textContent: _('⚖ Eşya karşılaştır') }),
      el('button', { type: 'button', className: 'chip', textContent: _('Seviyeme göre eşya bul'), title: _('Bu eşyalara benzeyen, şu anki seviyende takabileceklerin'), onclick: () => Decode.gear(code, view.stages.length ? view.stage : null, BuildSaves.find(saves(), code)?.name || '') }), el('div', { className: 'bv-gear' + (sheet ? ' with-stats' : '') }, box, sheet, panel), order);
  }

  /* ---------- pasif ağaç ---------- */
  function passives() {
    const list = el('div', { className: 'bv-nodes' }), count = el('span', { className: 'sub' });
    const stats = id => Planner.statsOf(data, view.cls, view.asc, id).map(text => translated(el('span', { textContent: text }), text));
    // Listedeki simge: haritadakiyle aynı ağaç sprite'ından.
    const nodeIcon = node => {
      const rect = data.sprites?.skills?.[`${node.t === 'keystone' ? 'keystone' : 'notable'}Active:${node.i}`];
      return el('span', { className: 'bv-nicon' }, rect ? el('i', { style: `width:${rect[2]}px;height:${rect[3]}px;background:url(/tree/skills.webp) -${rect[0]}px -${rect[1]}px;transform:scale(${36 / rect[2]})` }) : null);
    };
    const rows = new Map();
    // Listede tıklanan node haritada işaretlenir; haritada tıklanan node listede gösterilir.
    const map = MiniTree.create(data, view.cls, view.asc, {
      picks: () => ({ picks: view.attrs }),
      stats: id => Planner.statsOf(data, view.cls, view.asc, id),
      tooltip: id => [el('b', { textContent: data.nodes[id].n }), ...stats(id)],
      onPick: id => {
        const row = rows.get(id);
        if (row) list.scrollTop += row.getBoundingClientRect().top - list.getBoundingClientRect().top - 8;
        mark(id);
      },
    });
    const mark = id => { map.mark(id); for (const [key, row] of rows) row.classList.toggle('on', key === id); };
    const paint = () => {
      const main = view.main, ascNodes = view.ascOrder;
      count.textContent = _('{0} pasif, {1} ascendancy puanı', main.length, ascNodes.length);
      map.set([...main, ...ascNodes]);
      const rank = id => data.nodes[id].t === 'keystone' ? 2 : data.nodes[id].a ? 1 : 0;
      const big = [...ascNodes, ...main].filter(id => ['keystone', 'notable'].includes(data.nodes[id].t)).sort((a, b) => rank(b) - rank(a));
      rows.clear();
      put(list, ...big.map(id => {
        const node = data.nodes[id];
        const row = el('div', { className: 'bv-node' + (node.t === 'keystone' ? ' key' : node.a ? ' asc' : ''), tabIndex: 0 },
          nodeIcon(node), el('div', {}, el('b', { textContent: node.n }), ...stats(id)));
        row.onfocus = row.onclick = () => mark(id);   // yalnız tıklama (ya da klavye): üzerinden geçmek haritayı oynatmasın
        rows.set(id, row);
        return row;
      }));
    };
    const show = el('button', { type: 'button', className: 'chip primary', textContent: _('Ağaçta göster'), onclick: () => {
      const main = view.main, ascNodes = view.ascOrder;
      Tree.pending = { cls: view.cls.name, asc: view.asc?.id || '', nodes: [...main, ...ascNodes],
        skills: view.skills.slice(0, 16).map(k => ({ gem: k.gem, level: k.level, supports: k.supports.slice(0, 5) })) };
      navigate('/agac');
    } });
    paint();
    const notes = [view.report.second ? _('İkinci silah setine özel {0} node gösterilmiyor.', view.report.second) : '',
      view.report.missing ? _('{0} node bu ağaç sürümünde yok, atlandı.', view.report.missing) : ''].filter(Boolean).join(' ');
    return el('section', { className: 'bv-block' }, el('h3', { textContent: _('Pasif ağaç') }),
      el('div', { className: 'bv-treebar' }, show, count),
      el('div', { className: 'bv-tree' }, el('div', {}, map.node, map.choices), list), notes ? el('p', { className: 'sub', textContent: notes }) : null);
  }

  function draw() {
    if (!host()) return;
    if (!view || entering) return put(host(), view ? header() : null, entry());
    const mine = showSaves ? savedList() : null;
    const top = header(), sheet = statSheet(topSkill()), skillPart = skills(), gearPart = gear(sheet), treePart = passives();
    // Eşyasız build'de karakter değerleri kendi bölümünde durur.
    const lone = !gearPart && sheet ? el('section', { className: 'bv-block' }, el('h3', { textContent: _('Karakter değerleri') }), sheet) : null;
    put(host(), ...top, mine ? el('section', { className: 'bv-mine' }, mine) : null, stageTabs(), authorNote(), lone, skillPart, gearPart, treePart,
      rail([['top', _('Özet'), top[0]], ['skill', _('Skill\'ler'), skillPart], ['gear', _('Ekipman'), gearPart], ['tree', _('Pasif ağaç'), treePart]].filter(p => p[2])),
      view.report.unknownGems ? el('p', { className: 'sub', textContent: _('{0} gem bulunamadı.', view.report.unknownGems) }) : null,
      dps?.result ? el('p', { className: 'sub', textContent: _('DPS, Path of Building motoruyla, koddaki eşyalar, ağaç ve ayarlarla hesaplanır. PoB her etkiyi hesaplamaz.') }) : null);
    paintDock();
    paintRail();
  }

  // Build'lerim: kayıtlı kodu görüntüleyicide açar.
  window.BuildView = { open: async code => { store(CODE_KEY, code); view = null; navigate('/build'); } };
  /* app.js "/build" rotasında çağırır. */
  window.openBuild = async () => {
    try { await resources(); } catch { return put(host(), el('p', { className: 'hint', textContent: _('Veri yüklenemedi, sayfayı yenile.') })); }
    // Ana sayfadan sınıf kartıyla gelindiyse: kod ekranını aç, poe.ninja aramasında o sınıfı seç ve oraya kaydır.
    const pick = window.ninjaClass || '';
    window.ninjaClass = '';
    if (pick) {
      try { const f = JSON.parse(load(NINJA_KEY, '{}')) || {}; f.cls = pick; store(NINJA_KEY, JSON.stringify(f)); } catch { /* yok say */ }
      entering = true; problem = '';
    } else if (!view) {
      const saved = load(CODE_KEY);
      if (saved) return open(saved);
    }
    draw();
    if (pick) setTimeout(() => document.querySelector('.nj-box')?.scrollIntoView({ block: 'start' }), 60);
  };
})();
