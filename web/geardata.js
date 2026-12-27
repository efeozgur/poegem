/* Eşya danışmanının arayüzsüz yarısı (tests/gear.test.js): tercihlerin temizlenmesi, Rare şablonunun denetimi, ticaret araması ve kopyalanacak liste.
   Mod verisi ve öncelikler sunucudan gelir (gearadvisor.py); burada yeni kural ya da puan üretilmez. Tarayıcıda window.GearData, Node'da module.exports. */
(() => {
  const SLOTS = ['main', 'off', 'main2', 'off2', 'helmet', 'body', 'gloves', 'boots', 'belt', 'amulet', 'ring1', 'ring2'], LOOSE = /^[jf]_[a-z_]{2,20}$/;
  const GOALS = ['balanced', 'damage', 'tough', 'fast', 'boss', 'budget', 'own'], DEFENCES = ['armour', 'evasion', 'es', 'hybrid', 'block', 'balanced', 'own'], ITEMS = ['any', 'rare', 'unique'];
  const CLASSES = ['must', 'high', 'useful', 'maybe', 'clash', 'none'], STEPS = ['min', 'target', 'high'], ELEMENTS = ['fire', 'cold', 'lightning', 'chaos'];
  const text = (v, n) => (typeof v === 'string' ? v : '').trim().slice(0, n), whole = (v, a, b) => (Number.isFinite(v) && v >= a && v <= b ? Math.round(v) : null);
  const list = (v, n) => [...new Set((Array.isArray(v) ? v : []).map(x => text(x, 80)).filter(Boolean))].slice(0, n);

  /* build.gear: yalnız dolu alanlar durur. plan[yuva] = { kind, base, ilvl, rows: [{ id, step, cls?, min? }] } kullanıcının şablonudur; takılı eşya sayılmaz. */
  function clean(raw) {
    if (!raw || typeof raw !== 'object') return null;
    const out = {}, pick = (key, from, skip) => { if (from.includes(raw[key]) && raw[key] !== skip) out[key] = raw[key]; };
    pick('goal', GOALS); pick('defence', DEFENCES); pick('items', ITEMS, 'any');
    if (text(raw.note, 200)) out.note = text(raw.note, 200);
    if (raw.price?.max > 0 && raw.price.max < 1e6) out.price = { max: raw.price.max, cur: /^[a-z_]{0,20}$/.test(raw.price.cur) ? raw.price.cur : '' };
    const locks = list(raw.locks, 12).filter(s => SLOTS.includes(s)), ban = list(raw.ban, 60);
    if (locks.length) out.locks = locks;
    if (ban.length) out.ban = ban;
    const res = Object.fromEntries(ELEMENTS.map(e => [e, whole(raw.res?.[e], 0, 90)]).filter(([, v]) => v !== null && v !== 75));
    if (Object.keys(res).length) out.res = res;
    const plan = {};
    for (const [slot, p] of Object.entries(raw.plan && typeof raw.plan === 'object' ? raw.plan : {})) {
      if (!SLOTS.includes(slot) && !LOOSE.test(slot) || !p || typeof p !== 'object') continue;
      const rows = (Array.isArray(p.rows) ? p.rows : []).filter(r => text(r?.id, 300)).slice(0, 12).map(r => ({ id: text(r.id, 300), step: STEPS.includes(r.step) ? r.step : 'target', ...(CLASSES.includes(r.cls) && { cls: r.cls }) }));
      const row = { ...(text(p.kind, 30) && { kind: text(p.kind, 30) }), ...(text(p.base, 80) && { base: text(p.base, 80) }), ...(whole(p.ilvl, 1, 100) && { ilvl: whole(p.ilvl, 1, 100) }), ...(Array.isArray(p.rows) && { rows }) };
      if (Object.keys(row).length) plan[slot] = row;
    }
    if (Object.keys(plan).length) out.plan = plan;
    return Object.keys(out).length ? out : null;
  }
  // Sunucuya giden bölüm: şablon ve not gitmez.
  const prefs = gear => { const { plan, note, price, items, ...rest } = gear || {}; return rest; };

  const modOf = (guide, id) => guide.mods.find(m => m.id === id);
  const tierOf = (guide, row) => { const m = modOf(guide, row.id); return m?.pick ? m.tiers[m.pick[row.step]] : null; };
  const clsOf = (guide, row) => row.cls || modOf(guide, row.id)?.cls || 'maybe';
  // Şablonun satırları: kullanıcınınki, yoksa sunucunun önerdiği.
  const rowsOf = (guide, plan) => (plan?.rows ? plan.rows.filter(r => modOf(guide, r.id)) : guide.template.map(id => ({ id, step: 'target' })));

  /* Şablon gerçek bir eşya olabilir mi: ön ek ve son ek sayısı, aynı mod grubu, eşya seviyesi, zırh türü. [] = olabilir. */
  function problems(guide, rows) {
    const out = [], mods = rows.map(r => modOf(guide, r.id)).filter(Boolean);
    for (const affix of ['p', 's']) { const n = mods.filter(m => m.affix === affix).length; if (n > guide.cap) out.push({ code: 'cap', affix, have: n, max: guide.cap }); }
    const seen = new Map();
    for (const m of mods) { if (seen.has(m.group)) out.push({ code: 'group', a: seen.get(m.group).lines[0][0], b: m.lines[0][0], id: m.id }); else seen.set(m.group, m); }
    for (const m of mods) if (m.locked) out.push({ code: 'level', line: m.lines[0][0], need: m.from, id: m.id });
    let kinds = null;
    for (const m of mods.filter(x => x.on.length)) { const both = kinds ? kinds.filter(k => m.on.includes(k)) : m.on; if (!both.length) out.push({ code: 'kind', line: m.lines[0][0], id: m.id }); else kinds = both; }
    if (rows.length > mods.length) out.push({ code: 'gone', n: rows.length - mods.length });
    return out;
  }
  // Eklenirse şablon bozulur mu; bozulursa ilk neden.
  const blocked = (guide, rows, id) => { const was = problems(guide, rows).length, now = problems(guide, [...rows, { id, step: 'target' }]); return now.length > was ? now.find(p => p.id === id) || now[0] : null; };

  const VALID = /^(?:explicit|implicit|fractured|enchant|rune|desecrated|sanctum|skill|pseudo)\.(?:stat_\d+(?:\|\d+)?|pseudo_[a-z_]+)$/;
  /* Ticaret süzgeçleri: [{ id, line, cls, stat, min, on }]. Doğrulanmış kodu olmayan satır stat: null kalır ve aramaya girmez. */
  function filters(guide, rows) {
    return rows.map(r => {
      const m = modOf(guide, r.id), tier = tierOf(guide, r) || m?.tiers.at(-1), stat = (tier?.trade || []).find(id => VALID.test(id)) || null, cls = clsOf(guide, r);
      return m && { id: r.id, line: tier.text.map(l => l[0]).join(' / '), affix: m.affix, cls, stat, min: tier.min, on: Boolean(stat) && !m.locked && !['none', 'clash'].includes(cls) };
    }).filter(Boolean);
  }
  /* Items.tradeUrl için kayıt: zorunlular her sonuçta olmalı, ötekilerden en az `need` tanesi. */
  function search(guide, picked, { base, rarity = 'nonunique', ilvl, price, must = [] } = {}) {
    const good = picked.filter(f => f.on && f.stat), num = v => (Number.isFinite(v) ? Math.floor(v * 100) / 100 : null);
    const hard = good.filter(f => f.cls === 'must' || must.includes(f.id)), soft = good.filter(f => !hard.includes(f));
    return { cat: guide.cat, group: guide.group, type: guide.group === 'jewel' ? guide.type : base || undefined, rarity: rarity || undefined, avoid: (guide.avoid || []).flatMap(x => x.ids), ilvl: whole(ilvl, 1, 100) || undefined, price,
      prefixes: soft.map(f => ({ trade: [f.stat], min: num(f.min), tierMin: null })), suffixes: [], must: hard.map(f => ({ id: f.stat, min: num(f.min) })) };
  }
  /* Takma şartı süzgeçleri: guide.wearable (sunucu: gate.limits) -> { level, str, dex, int }. Yalnız bilinen sayılar; `off` = kullanıcının kapattıkları. */
  const caps = (guide, off = new Set()) => Object.fromEntries((guide.wearable || []).filter(r => r.state === 'ok' && Number.isFinite(r.max) && !off.has(r.key)).map(r => [r.key, r.max]));
  // Kopyalanacak düz liste (arama yapılamadığında da işe yarar).
  const asText = (guide, picked, head = []) => [...head, ...picked.filter(f => f.on || !f.stat).map(f => `- ${f.line}${f.min != null ? ` (≥ ${f.min})` : ''}`)].join('\n');

  const api = { SLOTS, GOALS, DEFENCES, ITEMS, CLASSES, STEPS, ELEMENTS, clean, prefs, modOf, tierOf, clsOf, rowsOf, problems, blocked, filters, search, caps, asText, VALID };
  if (typeof module !== 'undefined') module.exports = api; else window.GearData = api;
})();
