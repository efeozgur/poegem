/* Build Atölyesi'nin arayüzsüz yarısı: build kaydı, temizleme, paylaşım kodu, istek gövdesi, iki değerlendirmenin farkı, grafik yerleşimi.
   Tarayıcıda window.BenchData, Node'da module.exports (tests/bench.test.js). Dışarıdan gelen her build (link, depo) clean()'den geçer. */
(() => {
  const MAX_BUILDS = 30, MAX_SKILLS = 9, MAX_SUPPORTS = 5, MAX_NODES = 200;
  const HANDS = ['main', 'off', 'main2', 'off2'];
  const SLOTS = [...HANDS, 'helmet', 'body', 'gloves', 'boots', 'belt', 'amulet', 'ring1', 'ring2'];
  const ROLES = ['main', 'clear', 'boss', 'resource', 'burst', 'utility', 'defence', 'mobility'];
  const NUMBERS = { level: 100, str: 5000, dex: 5000, int: 5000, spirit: 5000, mana: 50000, points: 200, life: 50000, es: 50000 };
  const RESISTS = { fire: 'Fire', cold: 'Cold', lightning: 'Lightning', chaos: 'Chaos' };       // karakter ekranındaki direnç; eksi olabilir, yazılmadıysa bilinmiyor
  const Gear = typeof module !== 'undefined' ? require('./geardata.js') : window.GearData;
  const TYPES = ['Physical', 'Fire', 'Cold', 'Lightning', 'Chaos'];
  const text = (value, limit) => (typeof value === 'string' ? value : '').trim().slice(0, limit);
  const texts = (value, count, limit) => (Array.isArray(value) ? value : []).map(v => text(v, limit)).filter(Boolean).slice(0, count);
  const uid = () => Date.now().toString(36) + Math.random().toString(36).slice(2, 7);
  // Yuvanın kabul ettiği eşya yuvası (katalogdaki ad).
  const kindOf = slot => (HANDS.includes(slot) ? (slot.startsWith('main') ? 'weapon' : 'offhand') : slot.replace(/\d$/, ''));

  /* Eşya: { name } unique · { base } taban · { name, base, type, lines, damage, req, rarity } oyundan yapıştırılan. */
  function cleanItem(raw) {
    if (!raw || typeof raw !== 'object') return null;
    const out = { name: text(raw.name, 80), base: text(raw.base, 80) }, lines = texts(raw.lines, 40, 300);
    if (!out.name && !out.base) return null;
    if (lines.length) {
      out.lines = lines;
      out.type = text(raw.type, 40);
      out.rarity = text(raw.rarity, 20);
      for (const [key, keys, max] of [['damage', TYPES, 1e6], ['req', ['level', 'str', 'dex', 'int'], 1e4]]) {
        const rows = keys.map(k => [k, Number(raw[key]?.[k])]).filter(([, v]) => v > 0 && v < max);
        if (rows.length) out[key] = Object.fromEntries(rows);
      }
    }
    if (lines.length && raw.ilvl >= 1 && raw.ilvl <= 100) out.ilvl = Math.round(raw.ilvl);
    const props = lines.length && raw.props && typeof raw.props === 'object' ? ['aps', 'crit', 'armour', 'evasion', 'es', 'block'].map(k => [k, Number(raw.props[k])]).filter(([, v]) => v > 0 && v < 1e5) : [];
    if (props.length) out.props = Object.fromEntries(props);
    if (raw.quality > 0 && raw.quality <= 100) out.quality = Math.round(raw.quality);
    for (const key of ['corrupted', 'mirrored']) if (raw[key] === true) out[key] = true;
    const runes = texts(raw.runes, 8, 80);
    if (runes.length) out.runes = runes;
    return out;
  }
  /* Skill: { gem, role, supports } + yalnız varsa: level, quality, inside (meta gem'in içindeki alt skill'ler, onları sen kullanmazsın), by (onu veren node ya da eşya), hand (yalnız 1. ya da 2. silah seti). */
  const gemRow = raw => { const out = {}; if (raw.level >= 1 && raw.level <= 40) out.level = Math.round(raw.level); if (raw.quality > 0 && raw.quality <= 100) out.quality = Math.round(raw.quality); return out; };
  function cleanSkill(raw) {
    const gem = text(raw?.gem, 120);
    if (!gem) return null;
    const out = { gem, role: ROLES.includes(raw.role) ? raw.role : '', supports: [...new Set(texts(raw.supports, MAX_SUPPORTS, 120))], ...gemRow(raw) };
    const seen = new Set([gem]), inside = [];
    for (const s of Array.isArray(raw.inside) ? raw.inside : []) { const id = text(s?.gem, 120); if (id && !seen.has(id) && inside.length < 6) { seen.add(id); inside.push({ gem: id, ...gemRow(s) }); } }
    if (inside.length) out.inside = inside;
    const node = String(raw.by?.node || ''), item = text(raw.by?.item, 80);
    if (/^\d{1,7}$/.test(node)) out.by = { node }; else if (item) out.by = { item };
    if (raw.hand === 1 || raw.hand === 2) out.hand = raw.hand;
    if (raw.full === true) out.full = true;
    if (raw.off === true) out.off = true;                 // kullanıcı kapattı: build'de durur, hiçbir hesaba girmez
    const levels = raw.supportLevels && typeof raw.supportLevels === 'object' ? out.supports.map(id => [id, gemRow(raw.supportLevels[id] || {})]).filter(([, r]) => Object.keys(r).length) : [];
    if (levels.length) out.supportLevels = Object.fromEntries(levels);
    return out;
  }
  /* İçe aktarılan build'in, atölyenin kendi yuvalarına sığmayan parçaları (Path of Building kodundan gelir). Elle kurulan build'de hiç yoktur.
     more: dokuzdan sonraki skill'ler · granted: ağacın ya da eşyanın verdiği skill'ler, support'larıyla · extras: jewel, flask, charm, ek yüzük · config / custom: Configuration · sets: silah setine bağlı node'lar · attrs: nitelik node'larının ve seçmeli Ascendancy düğümlerinin seçimi (s/d/i ya da etki kimliği). */
  const KIND = ['jewel', 'flask', 'charm', 'ring', 'other'];
  function cleanExtra(raw) {
    if (!raw || typeof raw !== 'object') return null;
    const out = {}, rows = (list, count) => (Array.isArray(list) ? list : []).map(cleanSkill).filter(Boolean).slice(0, count), nodes = list => (Array.isArray(list) ? list : []).map(String).filter(id => /^\d{1,7}$/.test(id)).slice(0, MAX_NODES);
    const more = rows(raw.more, 24), granted = rows(raw.granted, 12);
    if (more.length) out.more = more;
    if (granted.length) out.granted = granted;
    const extras = (Array.isArray(raw.extras) ? raw.extras : []).filter(e => KIND.includes(e?.kind)).map(e => { const item = cleanItem(e); return item && { key: text(e.key, 20) || e.kind, kind: e.kind, ...item, ...(/^\d{1,7}$/.test(String(e.node || '')) && { node: String(e.node) }) }; }).filter(Boolean).slice(0, 40);
    if (extras.length) out.extras = extras;
    const config = Object.entries(raw.config && typeof raw.config === 'object' && !Array.isArray(raw.config) ? raw.config : {}).filter(([k, v]) => /^[\w .:-]{1,80}$/.test(k) && k !== '__proto__' && (typeof v === 'boolean' || Number.isFinite(v) || typeof v === 'string')).slice(0, 200).map(([k, v]) => [k, typeof v === 'string' ? v.slice(0, 300) : v]);
    if (config.length) out.config = Object.fromEntries(config);
    const custom = texts(raw.custom, 40, 300), sets = [nodes(raw.sets?.[0]), nodes(raw.sets?.[1])];
    if (custom.length) out.custom = custom;
    if (sets[0].length || sets[1].length) out.sets = sets;
    const attrs = Object.entries(raw.attrs && typeof raw.attrs === 'object' ? raw.attrs : {}).filter(([k, v]) => /^\d{1,7}$/.test(k) && (['s', 'd', 'i'].includes(v) || /^\d{1,7}$/.test(v))).slice(0, MAX_NODES);
    if (attrs.length) out.attrs = Object.fromEntries(attrs);
    for (const [key, limit] of [['tree', 20], ['stage', 60]]) if (text(raw[key], limit)) out[key] = text(raw[key], limit);
    return Object.keys(out).some(k => !['tree', 'stage'].includes(k)) ? out : null;
  }
  /* Keşfet'ten gelen hedefler: yalnız yazı (tarz, mekanik, silah türü, istenen düğümler, eksikler). Build'in parçası sayılmaz, sunucuya gitmez. */
  const GOAL = { styles: 12, events: 12, nodes: 12, gaps: 10 };
  function cleanGoal(raw) {
    if (!raw || typeof raw !== 'object') return null;
    const out = {};
    for (const [key, count] of Object.entries(GOAL)) { const rows = [...new Set(texts(raw[key], count, 200))]; if (rows.length) out[key] = rows; }
    if (text(raw.weapon, 80)) out.weapon = text(raw.weapon, 80);
    return Object.keys(out).length ? out : null;
  }
  const mergeGoal = (a, b) => cleanGoal({ weapon: b?.weapon || a?.weapon, ...Object.fromEntries(Object.keys(GOAL).map(k => [k, [...(a?.[k] || []), ...(b?.[k] || [])]])) });
  const MAX_STONES = 12, ids = list => [...new Set((Array.isArray(list) ? list : []).map(String).filter(id => /^\d{1,7}$/.test(id)))];
  function clean(raw) {
    const from = raw && typeof raw === 'object' ? raw : {}, char = {}, slots = {}, c = from.char || {};
    if (text(c.cls, 30)) char.cls = text(c.cls, 30);
    if (char.cls && text(c.asc, 30)) char.asc = text(c.asc, 30);
    for (const [key, max] of Object.entries(NUMBERS)) if (Number.isFinite(c[key]) && c[key] >= 0 && c[key] <= max) char[key] = Math.round(c[key]);
    for (const key of Object.keys(RESISTS)) if (Number.isFinite(c[key]) && c[key] >= -300 && c[key] <= 90) char[key] = Math.round(c[key]);
    if (Array.isArray(c.unlocked)) char.unlocked = texts(c.unlocked, 5, 60);
    for (const slot of SLOTS) { const item = cleanItem(from.slots?.[slot]); if (item) slots[slot] = item; }
    const skills = [], seen = new Set();
    for (const s of Array.isArray(from.skills) ? from.skills : []) {
      const row = cleanSkill(s);
      if (!row || seen.has(row.gem) || skills.length >= MAX_SKILLS) continue;
      seen.add(row.gem);
      skills.push(row);
    }
    const extra = cleanExtra(from.extra), goal = cleanGoal(from.goal), gear = Gear.clean(from.gear), nodes = ids(from.nodes).slice(0, MAX_NODES);
    const stones = ids(from.stones).filter(id => !nodes.includes(id)).slice(0, MAX_STONES);      // planlanan Keystone: alınınca plandan düşer, hesaba girmez
    return { id: text(from.id, 40) || uid(), name: text(from.name, 60), updated: Number(from.updated) || 0, char, slots, skills,
      nodes, style: text(from.style, 20), ...(stones.length && { stones }), ...(extra && { extra }), ...(goal && { goal }), ...(gear && { gear }) };
  }

  /* ---- kayıtlar (liste, en yeni üstte) ---- */
  function parse(stored) {
    try { const list = JSON.parse(stored || '[]'); return Array.isArray(list) ? list.filter(b => b && typeof b === 'object').map(clean).slice(0, MAX_BUILDS) : []; } catch { return []; }
  }
  const save = (list, build, now = Date.now()) => {
    const next = { ...clean(build), updated: now }, rest = list.filter(b => b.id !== next.id);
    return rest.length >= MAX_BUILDS ? { list, full: true } : { list: [next, ...rest], build: next };
  };
  // Tarayıcıdaki son liste. Okunamıyorsa (kayıt kapalı) eldeki liste kalır.
  const latest = (text, held) => (text == null || text === '' ? held : parse(text));
  // Aktarılan meta gem build'de zaten varsa: içi boşsa ve yuvası yetiyorsa skill'i içine alır, dolu yuvaya dokunmaz. Döner: içine giren gem'ler.
  function seat(now, sent) {
    const sink = (sent.inside || []).filter(x => !(now.inside || []).some(k => k.gem === x.gem));
    if (!sink.length || now.inside?.length || sink.length + (now.supports || []).length > MAX_SUPPORTS) return [];
    now.inside = sink.map(x => ({ ...x }));
    return sink.map(x => x.gem);
  }
  const copy = (build, name) => ({ ...clean(JSON.parse(JSON.stringify(build))), id: uid(), name: text(name, 60) });
  const isEmpty = b => !b.skills.length && !Object.keys(b.slots).length && !b.nodes.length && !b.char.cls && !b.goal && !b.stones;

  /* ---- sunucuya giden gövde ---- */
  function payload(build, lang) {
    const loadout = { items: [] };
    for (const slot of SLOTS) {
      const item = build.slots[slot];
      if (!item) continue;
      if (HANDS.includes(slot)) loadout[slot] = item; else loadout.items.push({ ...item, slot: kindOf(slot), part: slot });
    }
    const x = build.extra;           // içe aktarılan parçalar yalnız varsa gider; elle kurulan build'in isteği eskisiyle aynıdır
    return { lang, loadout, char: build.char, skills: [...build.skills, ...(x?.more || [])].map(s => (x && s.level ? { ...s, owned: true } : s)), nodes: build.nodes, style: build.style,
      ...(x && { full: true, granted: x.granted || [], extras: (x.extras || []).map(({ key, kind, name, base, rarity, lines }) => ({ key, kind, name, base, rarity, lines })) }) };
  }

  /* ---- paylaşım kodu: sıkıştırılmış JSON, base64url. Bağlantının # kısmında durur, sunucuya gitmez. ---- */
  const MAX_CODE = 60000, MAX_JSON = 200000;
  const toUrl = bytes => { let s = ''; for (const b of bytes) s += String.fromCharCode(b); return btoa(s).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, ''); };
  const fromUrl = code => Uint8Array.from(atob(code.replace(/-/g, '+').replace(/_/g, '/')), c => c.charCodeAt(0));
  async function encode(build) {
    const { id, updated, ...rest } = clean(build);
    const stream = new Blob([JSON.stringify(rest)]).stream().pipeThrough(new CompressionStream('deflate-raw'));
    return toUrl(new Uint8Array(await new Response(stream).arrayBuffer()));
  }
  async function decode(code) {
    if (!code || code.length > MAX_CODE || !/^[\w-]+$/.test(code)) return null;
    try {
      const reader = new Blob([fromUrl(code)]).stream().pipeThrough(new DecompressionStream('deflate-raw')).getReader();
      const parts = [];
      let size = 0;
      for (let row = await reader.read(); !row.done; row = await reader.read()) {
        size += row.value.length;
        if (size > MAX_JSON) { reader.cancel(); return null; }
        parts.push(row.value);
      }
      const build = JSON.parse(await new Blob(parts).text());
      return build && typeof build === 'object' && !Array.isArray(build) ? { ...clean(build), id: uid(), updated: 0 } : null;
    } catch { return null; }
  }

  /* ---- iki değerlendirmenin farkı: "bunu eklesem ne değişir" ----
     gained: yeni kazanılan · lost: önceden VARDI, artık yok · same: önceden de eksikti, hâlâ eksik (kayıp değildir) · risks: yeni uyarı ve belirsizlik · needs: değişen gereksinim sayıları. */
  const RANK = { missing: 0, unknown: 1, conditional: 2, ok: 3 };
  const NEED_ROWS = ['spirit', 'attribute', 'item', 'passive'];       // gereksinim ve bilgi satırları: kazanç ya da kayıp sayılmaz
  function diff(before, after) {
    const old = new Map(before.checks.map(c => [c.key, c])), better = [], lost = [], same = [], risks = [];
    for (const row of after.checks) {
      const was = old.get(row.key), out = { key: row.key, name: row.name, from: was?.state || '', to: row.state, text: row.text };
      if (row.key === 'item') continue;        // "gereken eşya" bir bilgi satırı
      if (NEED_ROWS.includes(row.key)) { if (row.state === 'missing' && was?.state !== 'missing') risks.push(out); continue; }
      if (row.state === 'missing') { if (!was || was.state === 'missing') same.push(out); else if (was.state === 'unknown') risks.push(out); else lost.push(out); continue; }
      if (row.key === 'main' && after.loop?.suggested && was?.state === 'missing') { same.push(out); continue; }       // önerilen skill henüz sende değil: kazanç değildir
      if (was && RANK[row.state] > RANK[was.state]) better.push(out);
      else if (was && RANK[row.state] < RANK[was.state]) (row.state === 'unknown' ? risks : lost).push(out);
    }
    for (const row of before.checks) if (row.key === 'weapon' && row.state === 'missing' && !after.checks.some(c => c.key === 'weapon')) better.push({ key: row.key, name: row.name, from: 'missing', to: 'ok', text: '' });
    const fresh = (a, b, key) => b.filter(x => !a.some(y => key(y) === key(x))), warns = r => [...r.notes, ...(r.warnings || [])].filter(n => n.level !== 'info'), idOf = n => n.text || JSON.stringify([n.code, n.args, n.a, n.b]);
    const needs = [], keys = ['level', 'str', 'dex', 'int', 'spirit'], was = before.needs || {}, now = after.needs || {};
    for (const key of keys) if ((was[key]?.need || 0) !== (now[key]?.need || 0)) { const have = (now[key] || was[key]).have; needs.push({ key, from: was[key]?.need || 0, to: now[key]?.need || 0, have, short: have !== null && have !== undefined && have < (now[key]?.need || 0) }); }
    return { verdict: [before.verdict, after.verdict], better, gained: fresh(before.strong, after.strong, r => r.text), worse: lost, lost: fresh(after.strong, before.strong, r => r.text), same,
      gates: fresh(before.gates || [], after.gates || [], g => `${g.slot}|${g.item}|${g.status}`), risks, warned: fresh(warns(before), warns(after), idOf), solved: fresh(warns(after), warns(before), idOf), needs };
  }

  // İki değerlendirme arasında etkinleşen (on) ya da kalkan Keystone'lar; eşyanın verdikleri de sayılır. Planlanan burada görünmez.
  const stoneMoves = (before, after) => { const was = before.stones || [], now = after.stones || [], lacks = (list, s) => !list.some(x => x.id === s.id); return [...now.filter(s => lacks(was, s)).map(s => ({ ...s, on: true })), ...was.filter(s => lacks(now, s)).map(s => ({ ...s, on: false }))]; };

  // Değişiklikten etkilenen skill'ler: gelen, giden, hasar türü ya da kullanılabilirliği değişen, ana skill'i devralan.
  function touched(before, after) {
    const was = new Map(before.skills.map(s => [s.id, s])), now = new Map(after.skills.map(s => [s.id, s])), out = [];
    for (const [id, s] of was) if (!now.has(id)) out.push({ kind: 'gone', name: s.name });
    for (const [id, s] of now) {
      const old = was.get(id);
      if (!old) { out.push({ kind: 'new', name: s.name }); continue; }
      if (old.status !== s.status) out.push({ kind: 'status', name: s.name, from: old.status, to: s.status });
      if (old.types.join() !== s.types.join()) out.push({ kind: 'types', name: s.name, from: old.types, to: s.types });
      const price = r => (r.cost ? (r.cost.value === null ? '?' : (r.cost.state === 'about' ? '≈ ' : '') + r.cost.value) + ' ' + (r.cost.unit === 'both' ? 'Mana + Life' : r.cost.unit) : '–');
      if (s.status !== 'shut' && old.status !== 'shut' && price(old) !== price(s)) out.push({ kind: 'cost', name: s.name, from: price(old), to: price(s) });
      if (after.main === id && before.main !== id && before.main) out.push({ kind: 'main', name: s.name, from: was.get(before.main)?.name || '' });
    }
    return out;
  }

  /* ---- grafik yerleşimi: katmanlar soldan sağa ya da (down) yukarıdan aşağı; döngü geri kenar sayılır ---- */
  const W = 196, H = 54, GX = 70, GY = 18, DX = 26, DY = 38;
  function layout(nodes, edges, down = false) {
    const ids = nodes.map(n => n.id), out = new Map(ids.map(id => [id, []])), into = new Map(ids.map(id => [id, []]));
    for (const e of edges) if (out.has(e.from) && out.has(e.to)) { out.get(e.from).push(e.to); into.get(e.to).push(e.from); }
    const back = new Set(), mark = new Map();
    const walk = id => { mark.set(id, 1); for (const to of out.get(id)) { if (mark.get(to) === 1) back.add(id + '>' + to); else if (!mark.has(to)) walk(to); } mark.set(id, 2); };
    ids.forEach(id => { if (!mark.has(id)) walk(id); });
    const level = new Map();
    const depth = id => {
      if (!level.has(id)) level.set(id, Math.max(0, ...into.get(id).filter(from => !back.has(from + '>' + id)).map(from => depth(from) + 1)));
      return level.get(id);
    };
    ids.forEach(depth);
    // Yalnız başlayan düğüm, beslediği düğümün hemen soluna gelir: uzun ok çizilmez.
    for (const id of ids) if (!into.get(id).length && out.get(id).length) level.set(id, Math.max(0, Math.min(...out.get(id).map(to => level.get(to))) - 1));
    const columns = [];
    for (const id of ids) (columns[level.get(id)] ||= []).push(id);
    const row = new Map();
    const rows = columns.filter(Boolean);
    rows.forEach((column, i) => {
      if (i) { const pull = id => { const from = into.get(id).filter(x => row.has(x)); return from.length ? from.reduce((s, x) => s + row.get(x), 0) / from.length : 99; }; column.sort((a, b) => pull(a) - pull(b)); }
      column.forEach((id, n) => row.set(id, n - (column.length - 1) / 2));
    });
    const wide = Math.max(1, ...rows.map(c => c.length)), at = new Map(), along = down ? H + DY : W + GX, across = down ? W + DX : H + GY;
    rows.forEach((column, i) => column.forEach(id => { const far = i * along, side = (row.get(id) + (wide - 1) / 2) * across; at.set(id, down ? { x: side, y: far } : { x: far, y: side }); }));
    const long = rows.length * along - (down ? DY : GX), thick = wide * across - (down ? DX : GY);
    return { at, width: down ? thick : long, height: down ? long : thick, W, H, down };
  }
  // Okun yolu ve ortası (tıklanacak nokta). Katman atlayan ok aradaki kutunun dışından dolaşır.
  function route(edge, at, down) {
    const flip = p => (down ? { x: p.y, y: p.x } : p), a = flip(at.get(edge.from)), b = flip(at.get(edge.to)), long = down ? H : W, thick = down ? W : H;      // hesap soldan sağa yapılır, gerekirse çevrilir
    let p;
    if (b.x > a.x) {
      const x1 = a.x + long, y1 = a.y + thick / 2, x2 = b.x, y2 = b.y + thick / 2, dx = Math.max(24, (x2 - x1) / 2), bow = x2 - x1 > long + (down ? DY : GX) ? (a.y >= b.y ? 1 : -1) * (thick + 14) : 0;
      p = [[x1, y1], [x1 + dx, y1 + bow], [x2 - dx, y2 + bow], [x2, y2]];
    } else if (b.x === a.x) {
      const way = a.y < b.y ? 1 : -1, y1 = a.y + (way > 0 ? thick : 0), y2 = b.y + (way > 0 ? 0 : thick), x = a.x + long / 2;
      p = [[x, y1], [x, y1 + (y2 - y1) / 3], [x, y2 - (y2 - y1) / 3], [x, y2]];
    } else {
      const drop = Math.max(a.y, b.y) + thick + 44, x1 = a.x + long / 2, x2 = b.x + long / 2;
      p = [[x1, a.y + thick], [x1, drop], [x2, drop], [x2, b.y + thick]];
    }
    if (down) p = p.map(([x, y]) => [y, x]);
    const mid = [0, 1].map(i => (p[0][i] + 3 * p[1][i] + 3 * p[2][i] + p[3][i]) / 8);
    return { d: `M${p[0].join(' ')}C${p[1].join(' ')} ${p[2].join(' ')} ${p[3].join(' ')}`, mid, points: p };
  }
  // Bütün kutuları ve okları içine alan yakınlık: yön (yatay / dikey) hangisi daha büyük gösteriyorsa o.
  function fit(nodes, edges, w, h, pad = 24) {
    const tries = [false, true].map(down => {
      const plan = layout(nodes, edges, down), box = [0, 0, plan.width, plan.height];
      const paths = edges.filter(e => plan.at.has(e.from) && plan.at.has(e.to)).map(e => { const r = route(e, plan.at, down); for (const [x, y] of r.points) { box[0] = Math.min(box[0], x); box[1] = Math.min(box[1], y); box[2] = Math.max(box[2], x); box[3] = Math.max(box[3], y); } return { edge: e, ...r }; });
      const z = Math.min(1.15, (w - pad * 2) / Math.max(1, box[2] - box[0]), (h - pad * 2) / Math.max(1, box[3] - box[1]));
      return { ...plan, paths, box, z: Math.max(.05, z), x: (w - (box[2] - box[0]) * z) / 2 - box[0] * z, y: (h - (box[3] - box[1]) * z) / 2 - box[1] * z };
    });
    return tries[1].z > tries[0].z ? tries[1] : tries[0];
  }

  /* Adım listesinde bir sonrakine geçiş: ok yalnız gerçek bağımlılıkta çizilir; 'or' seçenek, 'also' birbirinden bağımsız. Dönen değer li'ye eklenen sınıftır. */
  const arrow = next => { const how = next?.link || (next?.joined === false ? 'also' : 'then'); return how === 'then' ? '' : ' n-' + how; };

  const api = { mergeGoal, seat, latest, MAX_BUILDS, MAX_SKILLS, MAX_SUPPORTS, MAX_NODES, HANDS, SLOTS, ROLES, NUMBERS, RESISTS, kindOf, clean, cleanItem, parse, save, copy, isEmpty, payload, cleanSkill, cleanExtra, encode, decode, diff, stoneMoves, touched, layout, route, fit, arrow };
  if (typeof module !== 'undefined') module.exports = api; else window.BenchData = api;
})();
