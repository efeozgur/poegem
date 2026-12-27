/* Build Çözümleyici'nin arayüzsüz yarısı: PoB kodundan okunan veri -> Build Atölyesi'nin build modeli (BenchData) + atölyeye sığmayan ham alanlar.
   Tarayıcıda window.DecodeData, Node'da module.exports (tests/decodedata.test.js).
   Kural: kodda olmayan alan uydurulmaz, `unknown` listesine yazılır; atölyeye taşınamayan parça `left` listesine yazılır. Özgün build hiç değişmez: denemeler kopyada yapılır. */
(() => {
  const Data = typeof module !== 'undefined' ? require('./benchdata.js') : window.BenchData;
  const SLOT = { 'Weapon 1': 'main', 'Weapon 2': 'off', 'Weapon 1 Swap': 'main2', 'Weapon 2 Swap': 'off2', Helmet: 'helmet', 'Body Armour': 'body', Gloves: 'gloves', Boots: 'boots', Belt: 'belt', Amulet: 'amulet', 'Ring 1': 'ring1', 'Ring 2': 'ring2' };
  const HIDDEN = /^(?:Has Alt|Requires |Limited to|Radius|Unique ID)/;       // PoB'un başlık satırları mod değildir
  const PASTE = 40;

  // Sunucuya giden eşya: koddaki gerçek satırlar. Katalogdaki varsayılan değerler hiç kullanılmaz.
  function toItem(item) {
    const rows = [...item.implicits, ...item.mods].filter(m => !HIDDEN.test(m.text));
    const out = { name: item.name, base: item.base, rarity: item.rarity, lines: rows.map(m => m.text).slice(0, PASTE) };
    if (item.req) out.req = { level: item.req };
    if (item.quality) out.quality = item.quality;
    for (const key of ['corrupted', 'mirrored']) if (item[key]) out[key] = true;
    const runes = (item.runes || []).filter(r => r && r !== 'None');
    if (runes.length) out.runes = runes;
    return out;
  }
  /* PoB'un skill grupları -> skill satırları. Bir grubun başındaki meta gem (Cast on ..., Demon Magus) içindeki skill'leri kendisi kullanır: onlar ayrı skill değil, `inside` satırıdır.
     `source`: skill'i veren node ("Tree:123") ya da eşya ("Item:9:Ad, taban"). Aynı skill hem verilmiş hem elle açılmış grup olarak yazılıysa tek satırdır, vereni korunur.
     gemOf(id) -> { tags, tier }: gem listesindeki satır. Döner: { rows, shared, twice, named }. */
  function skillRows(groups, gemOf) {
    const rows = [], shared = [], twice = [];
    let named = null;
    for (const g of groups) {
      const live = g.gems.filter(x => x.id && x.on), actives = live.filter(x => !x.support), sups = live.filter(x => x.support);
      if (!g.on || !actives.length || g.item && !/^(?:Tree|Item):/.test(g.item)) continue;            // "Default Attack", "Thorns": PoB'un kendi satırları
      const from = /^Tree:(\d+)/.exec(g.item || ''), item = /^Item:\d+:(.+?)(?:, [^,]*)?$/.exec(g.item || ''), by = from ? { node: from[1] } : item ? { item: item[1] } : null;
      const meta = actives.length > 1 ? actives.find(x => gemOf(x.id)?.tags?.includes('Meta')) : null, info = x => ({ ...(x.level && { level: x.level }), ...(x.quality && { quality: x.quality }) });
      const supportLevels = Object.fromEntries(sups.map(x => [x.id, info(x)]).filter(([, r]) => Object.keys(r).length));
      const hand = g.set1 === false ? 2 : g.set2 === false ? 1 : 0;
      (meta ? [meta] : actives).forEach((x, i) => rows.push({ gem: x.id, role: '', supports: i ? [] : [...new Set(sups.map(s => s.id))], ...info(x), ...(meta && { inside: actives.filter(a => a !== meta).map(a => ({ gem: a.id, ...info(a) })) }), ...(by && { by }), ...(hand && { hand }), ...(g.full && { full: true }), ...(!i && Object.keys(supportLevels).length && { supportLevels }) }));
      if (!meta && actives.length > 1) shared.push(actives.map(x => x.id));
      if (g.main) { const pick = actives[(g.active || 1) - 1] || actives[0]; named = meta && pick !== meta ? { gem: meta.id, inner: pick.id } : { gem: pick.id }; }
    }
    const best = new Map(), size = r => r.supports.length + (r.inside?.length || 0);
    for (const row of rows) {
      const old = best.get(row.gem);
      if (!old) { best.set(row.gem, row); continue; }
      const [keep, drop] = size(row) > size(old) ? [row, old] : [old, row];
      if (size(drop)) twice.push(drop.gem);
      best.set(row.gem, { ...keep, ...((keep.by || drop.by) && { by: keep.by || drop.by }), ...((keep.full || drop.full) && { full: true }) });
    }
    return { rows: [...best.values()], shared, twice, named };
  }
  const isUnique = item => ['UNIQUE', 'RELIC'].includes(item?.rarity);

  /* got: Pob.read(..., { detail: true }) -> { build, extras, ... }.
     build: atölyenin modeli · extras: yuvası olmayanlar (jewel, flask, charm, üçüncü yüzük) · meta: eşya ayrıntıları (rune, quality, corrupted) yuvaya göre. */
  function pack(got, gemOf = () => null, rangeOf = () => null) {
    const d = got.detail, stat = key => (Number.isFinite(d.stats[key]) ? Math.round(d.stats[key]) : undefined), char = {}, slots = {}, extras = [], meta = {}, unknown = [], left = [];
    const miss = (code, ...args) => unknown.push({ code, args }), drop = (code, ...args) => left.push({ code, args });
    if (got.cls) char.cls = got.cls.name; else miss('class', d.cls);
    if (got.asc) char.asc = got.asc; else if (d.asc && d.asc !== 'None') miss('asc', d.asc);
    // Koddaki seviye ve hesap sonuçları yalnız PoB'da açık kaydedilen aşamaya aittir.
    const saved = d.saved !== false, stageName = got.stages[got.stage] || '', range = saved ? null : rangeOf(stageName);
    if (saved && got.level) char.level = got.level; else if (range) { char.level = Math.min(100, range[1]); miss('stagelevel', stageName, range[1]); } else miss('level');
    for (const [key, name] of [['str', 'Str'], ['dex', 'Dex'], ['int', 'Int'], ['mana', 'Mana'], ['spirit', 'Spirit']]) if (stat(name) !== undefined) char[key] = stat(name);
    if (!saved) miss('stagestats', stageName, got.stages[d.savedStage] || ''); else if (!Object.keys(d.stats).length) miss('stats'); else for (const [key, name] of [['attributes', 'Str'], ['mana', 'Mana'], ['spirit', 'Spirit']]) if (stat(name) === undefined) miss(key);

    const count = {};
    for (const item of got.items) {
      const slot = SLOT[item.slot], info = { rarity: item.rarity, quality: item.quality, runes: item.runes.filter(r => r && r !== 'None'), corrupted: item.corrupted, mirrored: Boolean(item.mirrored), ilvl: item.ilvl, req: item.req, bonded: item.bonded,
        tags: Object.fromEntries([...item.implicits.map(m => [m.text, ['implicit', ...m.tags]]), ...item.mods.map(m => [m.text, m.tags])].map(([line, tags]) => [line, tags.filter(tag => ['implicit', 'rune', 'enchant', 'crafted', 'fractured', 'desecrated', 'custom'].includes(tag))]).filter(([, tags]) => tags.length)) };
      if (slot) { slots[slot] = toItem(item); meta[slot] = info; continue; }
      const kind = /^Jewel/.test(item.slot) ? 'jewel' : /^Flask/.test(item.slot) ? 'flask' : /^Charm/.test(item.slot) ? 'charm' : /^Ring/.test(item.slot) ? 'ring' : 'other';
      count[kind] = (count[kind] || 0) + 1;
      const key = `${kind}${count[kind]}`;
      extras.push({ key, kind, ...toItem(item), ...(item.node && { node: item.node }) });
      meta[key] = info;
    }
    if (!got.items.length) miss('items');

    const { rows: found, shared, twice, named: chosen } = skillRows(d.groups, gemOf);
    if (chosen) for (const s of found) if (s.gem === chosen.gem && !chosen.inner) s.role = 'main';
    const rows = found.sort((a, b) => (b.role === 'main') - (a.role === 'main') || b.supports.length - a.supports.length);
    const granted = rows.filter(s => s.by), hand = rows.filter(s => !s.by), skills = hand.slice(0, Data.MAX_SKILLS), more = hand.slice(Data.MAX_SKILLS);        // more: atölyenin dokuz yuvasına sığmaz ama birlikte taşınır ve çözümlemeye girer
    if (!rows.length) miss('skills');
    if (!got.nodes.length) miss('nodes');
    const named = d.groups.flatMap(g => g.gems).filter(g => !g.id).map(g => g.name).filter(Boolean);
    if (named.length) miss('gems', [...new Set(named)].join(', '));
    if (got.report.missing) miss('tree', got.report.missing, (got.report.missingIds || []).join(', '));
    if (d.borrowed?.length) miss('borrowed', stageName, d.borrowed);
    if (d.configFrom === 'none') miss('stageconfig', stageName);
    // Taşınamayanlar: atölyenin modeli bunları tutmaz. Taşınan her şey Data.clean'in `extra` alanındadır (full).
    const closed = d.groups.filter(g => !g.on && g.gems.some(x => x.id && !x.support)), asleep = d.groups.filter(g => g.on).flatMap(g => g.gems.filter(x => x.id && !x.on));
    if (got.stages.length > 1) drop('stages', got.stages.length - 1);
    if (closed.length) drop('closed', closed.length, closed.flatMap(g => g.gems.filter(x => !x.support).map(x => x.name)));
    if (asleep.length) drop('asleep', asleep.length, asleep.map(x => x.name));
    if (twice.length) drop('twice', twice.length, twice);
    if (named.length) drop('gems', new Set(named).size, [...new Set(named)]);
    const over = rows.filter(s => s.supports.length > Data.MAX_SUPPORTS);
    if (over.length) drop('oversupport', over.reduce((n, s) => n + s.supports.length - Data.MAX_SUPPORTS, 0), over.map(s => s.gem));
    if (Object.keys(d.stats).length) drop('stats');
    if (got.notes) drop('notes');
    const build = Data.clean({ char, slots, skills, nodes: got.nodes });
    return { build, more: more.map(Data.cleanSkill), granted: granted.map(Data.cleanSkill), shared, named: chosen, owned: rows.map(s => s.gem), extras, meta, stats: d.stats, minion: d.minion, config: d.config, custom: d.custom, groups: d.groups, sets: [d.set1, d.set2], attrs: got.attrs, notes: got.notes, stages: got.stages, stage: got.stage,
      saved, savedStage: d.savedStage ?? got.stage, configFrom: d.configFrom || 'saved', configTitle: d.configTitle || '', levelFrom: range ? 'title' : char.level ? 'code' : '', tree: d.treeVersion, unknown, left };
  }

  // POST /api/decode gövdesi: atölyenin gövdesi + ham alanlar. Notlar, grup etiketleri ve PoB'un hesap sonuçları sunucuya gitmez (yorum için gerekmiyor).
  const payload = (pack, build, lang) => { const { extra: _unused, ...plain } = build; return { ...Data.payload(plain, lang), skills: [...build.skills, ...(pack.more || [])].map(s => ({ ...s, owned: Boolean(pack.owned?.includes(s.gem)) })), granted: pack.granted || [], ...(pack.named && { named: pack.named }), shared: pack.shared || [],
    extras: pack.extras.map(({ key, kind, name, base, rarity, lines }) => ({ key, kind, name, base, rarity, lines })), config: pack.config, custom: pack.custom, tags: Object.fromEntries(Object.entries(pack.meta).map(([key, m]) => [key, m.tags])), tree: pack.tree, saved: pack.saved !== false, ...(pack.levelFrom === 'title' && { char: { ...Data.payload(plain, lang).char, about: 1 } }) }; };

  /* ---- denemeler: build'in kopyasında tek değişiklik. Özgün kayda dokunmaz. ----
     change: { type: 'slot', slot, item|null } · { type: 'extra', key } · { type: 'skill', gem } · { type: 'inner', gem, sub } (meta gem'in içindeki skill) · { type: 'support', gem, from, to } · { type: 'node', id } · { type: 'nodes', ids } · { type: 'asc', asc } · { type: 'char', key, value } · { type: 'swap' } · { type: 'config', key, value } */
  function onSkills(rows, change) {
    if (change.type === 'skill') return rows.filter(s => s.gem !== change.gem);
    if (!['support', 'inner'].includes(change.type)) return rows;
    return rows.map(s => { if (s.gem !== change.gem) return s;
      if (change.type === 'support') return { ...s, supports: [...new Set([...s.supports.filter(i => i !== change.from), ...(change.to ? [change.to] : [])])].slice(0, Data.MAX_SUPPORTS) };
      const { inside, ...rest } = s, left = (inside || []).filter(x => x.gem !== change.sub);
      return left.length ? { ...rest, inside: left } : rest; });
  }
  function apply(build, change) {
    const next = JSON.parse(JSON.stringify(build));
    if (change.type === 'slot') { if (change.item) next.slots[change.slot] = Data.cleanItem(change.item); else delete next.slots[change.slot]; }
    next.skills = onSkills(next.skills, change);
    if (change.type === 'node') next.nodes = next.nodes.includes(change.id) ? next.nodes.filter(i => i !== change.id) : [...next.nodes, change.id];
    if (change.type === 'nodes') next.nodes = next.nodes.filter(i => !change.ids.includes(i));
    if (change.type === 'asc') { next.char.asc = change.asc; if (change.drop) next.nodes = next.nodes.filter(i => !change.drop.includes(i)); }
    if (change.type === 'char') next.char[change.key] = change.value;
    if (change.type === 'swap') for (const [a, b] of [['main', 'main2'], ['off', 'off2']]) { const was = next.slots[a]; if (next.slots[b]) next.slots[a] = next.slots[b]; else delete next.slots[a]; if (was) next.slots[b] = was; else delete next.slots[b]; }
    return next;
  }
  // Bütün denemeler sırayla, özgünün kopyasına. Yuvasız parçalar (jewel) `extras` içindedir.
  function edit(pack, changes) {
    const build = changes.reduce(apply, pack.build), extras = pack.extras.filter(e => !changes.some(c => c.type === 'extra' && c.key === e.key)), rows = list => changes.reduce(onSkills, list || []);
    const worn = new Set([...Object.values(build.slots), ...extras].map(i => i.name)), had = new Set([...Object.values(pack.build.slots), ...pack.extras].map(i => i.name));
    // Vereni giden skill de gider; vereni zaten hiç bulunamadıysa bu değişikliğin sonucu sayılmaz.
    const granted = rows(pack.granted).filter(s => !(s.by?.node && pack.build.nodes.includes(s.by.node) && !build.nodes.includes(s.by.node)) && !(s.by?.item && had.has(s.by.item) && !worn.has(s.by.item)));
    return { ...pack, build, more: rows(pack.more), granted, extras };
  }
  // Atölyeye giden bütün hal: atölyenin kendi alanları + yuvası olmayan parçalar.
  const full = pack => Data.clean({ ...pack.build, extra: { more: pack.more, granted: pack.granted, extras: pack.extras, config: pack.config, custom: pack.custom, sets: pack.sets, attrs: pack.attrs, tree: pack.tree, stage: pack.stages?.[pack.stage] || '' } });
  // Yeni deneme eskisini tekrar ediyorsa onun yerine geçer; aynı node'a ikinci kez basmak ve silah setini iki kez değiştirmek geri almaktır.
  const mark = c => [c.type, c.slot || c.key || c.gem || c.id || '', c.type === 'support' ? c.from : c.type === 'inner' ? c.sub : ''].join('|');
  function join(changes, change) {
    const had = changes.some(c => mark(c) === mark(change)), rest = changes.filter(c => mark(c) !== mark(change));
    return had && ['node', 'swap'].includes(change.type) ? rest : [...rest, change];
  }
  // Build Atölyesi'nin kendi build'i: PoB sonucu taşımaz, "yok" diye söylenir. İçe aktarılmış bir build ise taşınan parçalar geri okunur.
  function fromBuild(from) {
    const { extra: x = {}, ...build } = Data.clean(from), unknown = [{ code: 'stats', args: [] }];
    if (!build.char.cls) unknown.push({ code: 'class', args: ['–'] });
    for (const [code, ok] of [['level', build.char.level], ['items', Object.keys(build.slots).length], ['skills', build.skills.length || x.granted?.length], ['nodes', build.nodes.length]]) if (!ok) unknown.push({ code, args: [] });
    const meta = Object.fromEntries([...Object.entries(build.slots), ...(x.extras || []).map(e => [e.key, e])].map(([key, i]) => [key, { rarity: i.rarity, quality: i.quality || 0, runes: i.runes || [], corrupted: Boolean(i.corrupted), mirrored: Boolean(i.mirrored), tags: {} }]));
    return { build, more: x.more || [], granted: x.granted || [], shared: [], named: null, owned: x.tree || x.stage ? [...build.skills, ...(x.more || []), ...(x.granted || [])].map(s => s.gem) : [], extras: (x.extras || []).map(e => ({ lines: [], ...e })), meta, stats: {}, minion: {}, config: x.config || {}, custom: x.custom || [], groups: [], sets: x.sets || [[], []], attrs: x.attrs || {}, notes: '', stages: [], stage: 0,
      saved: true, savedStage: 0, configFrom: 'saved', configTitle: '', levelFrom: build.char.level ? 'code' : '', tree: x.tree || '', unknown, left: [] };
  }
  const same = (a, b) => JSON.stringify([a.slots, a.skills, [...a.nodes].sort(), a.char]) === JSON.stringify([b.slots, b.skills, [...b.nodes].sort(), b.char]);

  /* ---- atölyeye gidecek parça ---- parts: 'all' | 'gear' | 'skills' | 'tree' | 'chain' (names: zincirdeki parça adları). build: full() sonucu. */
  function portion(build, parts, names = [], nameOf = () => '') {
    const b = JSON.parse(JSON.stringify(build)), x = b.extra || {}, out = { char: {}, slots: {}, skills: [], nodes: [], style: '' }, put = extra => { const got = Data.cleanExtra(extra); if (got) out.extra = got; };
    if (parts === 'all') return b;
    if (parts === 'gear') { Object.assign(out, { slots: b.slots, char: { cls: b.char.cls, asc: b.char.asc, level: b.char.level } }); put({ extras: x.extras, tree: x.tree, stage: x.stage }); }
    if (parts === 'skills') { out.skills = b.skills; put({ more: x.more, granted: x.granted, tree: x.tree, stage: x.stage }); }
    if (parts === 'tree') { Object.assign(out, { nodes: b.nodes, char: { cls: b.char.cls, asc: b.char.asc } }); put({ sets: x.sets, attrs: x.attrs, tree: x.tree, stage: x.stage }); }
    if (parts === 'chain') { const mine = s => names.includes(nameOf(s.gem)); out.slots = Object.fromEntries(Object.entries(b.slots).filter(([, i]) => names.includes(i.name || i.base))); out.skills = b.skills.filter(mine); put({ more: (x.more || []).filter(mine), granted: (x.granted || []).filter(mine), extras: (x.extras || []).filter(i => names.includes(i.name || i.base)) }); }
    return out;
  }
  // Bir build'de sayılabilen her şey, tek tek imzasıyla: aktarımdan önce ve sonra aynı liste karşılaştırılır. Alt skill ve support'lar skill sayısının içine gizlenmez.
  function tally(build) {
    const x = build.extra || {}, rows = [...build.skills, ...(x.more || []), ...(x.granted || [])], text = i => JSON.stringify([i.name || '', i.base || '', i.lines || [], i.quality || 0, i.runes || []]);
    return { slots: Object.entries(build.slots).map(([slot, i]) => slot + text(i)), extras: (x.extras || []).map(i => i.kind + text(i)), skills: [...build.skills, ...(x.more || [])].map(s => s.gem), granted: (x.granted || []).map(s => s.gem + JSON.stringify(s.by || {})),
      inner: rows.flatMap(s => (s.inside || []).map(i => `${s.gem}>${i.gem}`)), supports: rows.flatMap(s => s.supports.map(i => `${s.gem}>${i}`)), levels: rows.flatMap(s => [[s.gem, s], ...(s.inside || []).map(i => [`${s.gem}>${i.gem}`, i]), ...Object.entries(s.supportLevels || {}).map(([id, r]) => [`${s.gem}+${id}`, r])].filter(([, r]) => r.level || r.quality).map(([id, r]) => `${id}:${r.level || 0}/${r.quality || 0}`)),
      nodes: build.nodes, sets: [...(x.sets?.[0] || []).map(i => '1:' + i), ...(x.sets?.[1] || []).map(i => '2:' + i)], attrs: Object.entries(x.attrs || {}).map(String), config: [...Object.entries(x.config || {}).map(([k, v]) => k + '=' + v), ...(x.custom || [])], char: Object.entries(build.char).filter(([, v]) => v !== undefined).map(([k, v]) => k + JSON.stringify(v)) };
  }
  function audit(build, saved) {
    const was = tally(build), now = tally(saved);
    return Object.keys(was).map(key => { const pool = [...now[key]], to = was[key].filter(v => { const at = pool.indexOf(v); if (at < 0) return false; pool.splice(at, 1); return true; }).length; return { key, from: was[key].length, to, ok: to === was[key].length }; });
  }

  /* ---- iki kodun karşılaştırması: hangisi "daha iyi" sorusuna cevap verilmez ---- a, b: { pack, out } (out = /api/decode cevabı). */
  const GOALS = { damage: ['scale', 'convert', 'gain', 'ailment', 'damage'], defence: ['guard', 'immune', 'law'], resource: ['sustain', 'resource'], trigger: ['trigger', 'link'], gear: ['equip', 'grant', 'keystone'] };
  // Eşleme her yerde kimlikledir: mekanik motorun anahtarıyla, skill gem kimliğiyle, support bağlı olduğu skill ile birlikte, eşya satırlarıyla. Aynı adlı ama satırları farklı eşya `differ` listesine girer.
  function compare(a, b, goal = '') {
    const pick = out => new Map(out.mechanics.filter(m => (goal ? GOALS[goal]?.includes(m.kind) : !['skill', 'support', 'damage'].includes(m.kind))).map(m => [m.key, m])), left = pick(a.out), right = pick(b.out);
    const split = (x, y) => ({ both: [...x.keys()].filter(k => y.has(k)).map(k => x.get(k)), a: [...x.keys()].filter(k => !y.has(k)).map(k => x.get(k)), b: [...y.keys()].filter(k => !x.has(k)).map(k => y.get(k)) });
    const sets = (x, y) => ({ both: x.filter(i => y.includes(i)), a: x.filter(i => !y.includes(i)), b: y.filter(i => !x.includes(i)) });
    const itemsOf = p => [...Object.entries(p.build.slots).map(([slot, i]) => ({ slot, ...i })), ...p.extras.map(i => ({ slot: i.key, ...i }))].map(i => ({ name: i.name || i.base, base: i.base || '', slot: i.slot, lines: i.lines || [], id: JSON.stringify([i.name || i.base, i.base || '', [...(i.lines || [])].sort()]), same: JSON.stringify([i.name || i.base, i.base || '']) }));
    const items = (() => { const [x, y] = [itemsOf(a.pack), itemsOf(b.pack)], out = { both: [], differ: [], a: [], b: [] };
      const take = key => { for (const i of [...x]) { const at = y.findIndex(j => j[key] === i[key]); if (at < 0) continue; const [j] = y.splice(at, 1); x.splice(x.indexOf(i), 1); if (key === 'id') out.both.push(i); else out.differ.push({ name: i.name, slot: i.slot, a: i.lines.filter(l => !j.lines.includes(l)), b: j.lines.filter(l => !i.lines.includes(l)) }); } };
      take('id'); take('same'); out.a = x; out.b = y; return out; })();
    const rowsOf = p => [...p.build.skills, ...(p.more || []), ...(p.granted || [])], skills = p => new Map(rowsOf(p).flatMap(s => [[s.gem, { gem: s.gem }], ...(s.inside || []).map(i => [`${s.gem}>${i.gem}`, { gem: i.gem, in: s.gem }])])), links = p => new Map(rowsOf(p).flatMap(s => s.supports.map(i => [`${s.gem}>${i}`, { gem: i, on: s.gem }])));
    const configs = [a.pack.config, b.pack.config], keys = [...new Set(configs.flatMap(Object.keys))].sort();
    return { mechanics: split(left, right), items, skills: split(skills(a.pack), skills(b.pack)), supports: split(links(a.pack), links(b.pack)), nodes: sets(a.pack.build.nodes, b.pack.build.nodes),
      config: keys.filter(k => JSON.stringify(configs[0][k]) !== JSON.stringify(configs[1][k])).map(key => ({ key, a: configs[0][key], b: configs[1][key] })),
      needs: ['level', 'str', 'dex', 'int', 'spirit'].map(key => ({ key, a: a.out.needs[key], b: b.out.needs[key] })).filter(r => r.a || r.b) };
  }

  const api = { SLOT, GOALS, pack, fromBuild, skillRows, payload, apply, edit, full, join, same, portion, tally, audit, compare, toItem, isUnique };
  if (typeof module !== 'undefined') module.exports = api; else window.DecodeData = api;
})();
