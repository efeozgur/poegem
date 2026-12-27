// Eşya danışmanının tarayıcı yarısı: node --test tests/gear.test.js
const test = require('node:test'), assert = require('node:assert');
const G = require('../web/geardata.js'), B = require('../web/benchdata.js'), Items = require('../web/items.js'), C = require('../web/compare.js');
const mod = (id, affix, group, extra = {}) => ({ id, affix, group, lines: [[id, '', '']], cls: 'high', on: [], locked: false, from: 1, pick: { min: 0, target: 1, high: 1 }, tiers: [{ lvl: 1, min: 5, text: [[id + ' a', '', '']], trade: ['explicit.stat_1'], on: [] }, { lvl: 50, min: 9, text: [[id + ' b', '', '']], trade: ['explicit.stat_1'], on: [] }], ...extra });
const guide = { cap: 3, cat: 'accessory.ring', group: '', template: ['a', 'x'], mods: [mod('a', 'p', 'A'), mod('b', 'p', 'B'), mod('c', 'p', 'C'), mod('d', 'p', 'D'), mod('a2', 'p', 'A'), mod('x', 's', 'X'), mod('low', 's', 'L', { locked: true, from: 80 }), mod('str', 's', 'S', { on: ['str'] }), mod('int', 's', 'I', { on: ['int'] })] };
const rows = (...ids) => ids.map(id => ({ id, step: 'target' }));

test('imkansız şablonlar yakalanır', () => {
  assert.deepEqual(G.problems(guide, rows('a', 'b', 'c', 'x')), []);
  assert.equal(G.problems(guide, rows('a', 'b', 'c', 'd'))[0].code, 'cap');
  assert.equal(G.problems(guide, rows('a', 'a2'))[0].code, 'group');
  assert.equal(G.problems(guide, rows('low'))[0].code, 'level');
  assert.equal(G.problems(guide, rows('str', 'int'))[0].code, 'kind');
  assert.equal(G.blocked(guide, rows('a', 'b', 'c'), 'd').code, 'cap');
  assert.equal(G.blocked(guide, rows('a'), 'x'), null);
});
test('ticaret: yalnız doğrulanmış kod, değerler değişebilir, kodsuz satır aramaya girmez', () => {
  const g = { ...guide, mods: [...guide.mods, mod('bad', 's', 'Q', { tiers: [{ lvl: 1, min: 1, text: [['bad', '', '']], trade: ['<script>'], on: [] }], pick: { min: 0, target: 0, high: 0 } })] };
  const f = G.filters(g, [{ id: 'a', step: 'target', cls: 'must' }, { id: 'x', step: 'min' }, { id: 'bad', step: 'target' }]);
  assert.deepEqual(f.map(r => [r.stat, r.min, r.on]), [['explicit.stat_1', 9, true], ['explicit.stat_1', 5, true], [null, 1, false]]);
  assert.equal(f[0].line, 'a b');
  f[0].min = 7;
  const q = JSON.parse(new URL(Items.tradeUrl(G.search(g, f, { base: 'Ruby Ring', ilvl: 78, price: { max: 5, option: 'exalted' } }), 'Standard', 1, 60)).searchParams.get('q')).query;
  assert.deepEqual(q.stats.find(s => s.type === 'and').filters, [{ id: 'explicit.stat_1', disabled: false, value: { min: 7 } }]);
  assert.equal(q.stats.find(s => s.type === 'count').filters.length, 1);
  assert.equal(q.type, 'Ruby Ring');
  assert.deepEqual(q.filters.type_filters.filters, { category: { option: 'accessory.ring' }, rarity: { option: 'nonunique' }, ilvl: { min: 78 } });
  assert.equal(q.filters.req_filters.filters.lvl.max, 60);
  assert.deepEqual(q.filters.trade_filters.filters.price, { option: 'exalted', max: 5 });
  assert.match(G.asText(g, f), /- a b \(≥ 7\)\n- x a \(≥ 5\)\n- bad/);
  const none = JSON.parse(new URL(Items.tradeUrl(G.search(g, [], {}), 'Standard', 0)).searchParams.get('q')).query;
  assert.deepEqual(none.stats, [{ type: 'and', filters: [] }]);
});
test('ticaret: ana skill\'i kapatan satırı taşıyanlar aramadan çıkar, Unique\'ler karışmaz', () => {
  const q = JSON.parse(new URL(Items.tradeUrl(G.search({ ...guide, avoid: [{ line: 'Cannot load or fire Ammunition', ids: ['implicit.stat_3663551379'] }] }, [], {}), 'Standard', 0)).searchParams.get('q')).query;
  assert.deepEqual(q.stats.find(s => s.type === 'not').filters, [{ id: 'implicit.stat_3663551379', disabled: false }]);
  assert.equal(q.filters.type_filters.filters.rarity.option, 'nonunique');
});
test('ticaret: takma şartı süzgeçleri yalnız bilinen sayılardan, tek tek kapatılabilir, avoid korunur', () => {
  const wearable = [{ key: 'level', max: 70, state: 'ok' }, { key: 'str', max: 81, state: 'ok' }, { key: 'dex', max: null, state: 'unknown' }, { key: 'int', max: 83, state: 'ok' }];
  const g = { ...guide, wearable, avoid: [{ line: 'x', ids: ['implicit.stat_3663551379'] }] };
  const query = (caps, over = {}) => JSON.parse(new URL(Items.tradeUrl(G.search({ ...g, ...over }, [], {}), 'Standard', 0, caps)).searchParams.get('q')).query;
  const q = query(G.caps(g));
  assert.deepEqual(q.filters.req_filters.filters, { lvl: { max: 70 }, str: { max: 81 }, int: { max: 83 } });   // yazılmamış Dexterity: ne 0 ne süzgeç
  assert.deepEqual(q.stats.find(s => s.type === 'not').filters, [{ id: 'implicit.stat_3663551379', disabled: false }]);
  assert.deepEqual(query(G.caps(g, new Set(['level', 'int']))).filters.req_filters.filters, { str: { max: 81 } });
  assert.equal(query(G.caps(g, new Set(['level', 'str', 'dex', 'int']))).filters.req_filters, undefined);
  assert.equal(query(G.caps({ wearable: [] })).filters.req_filters, undefined);
  assert.deepEqual(query({ level: NaN, str: undefined, dex: null, int: '5' }).filters.req_filters, undefined);
  assert.equal(query(G.caps(g), { group: 'jewel', type: 'Ruby' }).filters.req_filters, undefined);
  assert.deepEqual(query(60).filters.req_filters.filters, { lvl: { max: 60 } });                              // eski çağrı biçimi (/build)
  assert.equal(query(undefined).filters.req_filters, undefined);
});
test('tercihler temizlenir, takılı eşyaya karışmaz, eski build aynen açılır', () => {
  const old = B.clean({ id: 'x', char: { level: 5 }, slots: {}, skills: [], nodes: [] });
  assert.ok(!('gear' in old));
  const b = B.clean({ ...old, char: { level: 5, fire: -20, cold: 200, life: 900 }, gear: { goal: 'boss', defence: 'zz', locks: ['main', 'evil'], ban: ['A', 'A'], res: { fire: 60, cold: 75 }, note: 'n', plan: { ring1: { rows: [{ id: 'm', step: 'zz', cls: 'must' }], ilvl: 500 }, __proto__x: {}, f_life: { kind: 'k' } } } });
  assert.deepEqual(b.gear, { goal: 'boss', note: 'n', locks: ['main'], ban: ['A'], res: { fire: 60 }, plan: { ring1: { rows: [{ id: 'm', step: 'target', cls: 'must' }] }, f_life: { kind: 'k' } } });
  assert.deepEqual([b.char.fire, b.char.cold, b.char.life], [-20, undefined, 900]);
  assert.deepEqual(B.payload(b, 'tr').loadout, { items: [] });
  assert.deepEqual(G.prefs(b.gear), { goal: 'boss', locks: ['main'], ban: ['A'], res: { fire: 60 } });
  assert.deepEqual(B.clean(JSON.parse(JSON.stringify(b))).gear, b.gear);
});
test('eşya metni: seviye, kalite, soket, bozulma, silah değerleri', () => {
  const got = C.parse('Item Class: Crossbows\nRarity: Rare\nDoom Bolt\nSiege Crossbow\n--------\nQuality: +20% (augmented)\nPhysical Damage: 50-100 (augmented)\nCritical Hit Chance: 5.00%\nAttacks per Second: 1.60\n--------\nRequires: Level 70, 60 Str, 60 Dex\n--------\nSockets: S S \n--------\nItem Level: 81\n--------\n20% increased Physical Damage (rune)\n--------\n120% increased Physical Damage\nUnidentified\n--------\nCorrupted');
  assert.deepEqual([got.ilvl, got.quality, got.sockets, got.corrupted, got.unidentified, got.props.aps, got.mods.length], [81, 20, 2, true, true, 1.6, 2]);
  const item = B.cleanItem({ name: got.name, base: got.base, type: got.itemClass, lines: got.mods, ilvl: got.ilvl, props: got.props, rarity: got.rarity });
  assert.deepEqual([item.ilvl, item.props.aps], [81, 1.6]);
});
