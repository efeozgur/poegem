const test = require('node:test');
const assert = require('node:assert');
const Pob = require('../web/pob.js');
const Planner = require('../web/planner.js');
global._ = s => s;
require('../web/items.js');

const BOW = `
  Rarity: RARE
  Test Siege
  Warmonger Bow
  Item Level: 81
  Quality: 20
  Rune: Some Rune
  LevelReq: 77
  Implicits: 2
  {enchant}{rune}Bow Attacks fire an additional Arrow
  {enchant}{rune}Bonded: 50% increased Projectile Speed
  {fractured}Adds 6 to 233 Lightning Damage
  18% increased Attack Speed
  Corrupted`;

test('eşya metni: başlık, implicit ve mod ayrımı', () => {
  const item = Pob.parseItem(BOW);
  assert.strictEqual(item.base, 'Warmonger Bow');
  assert.deepStrictEqual(item.implicits.map(m => m.text), ['Bow Attacks fire an additional Arrow']);
  assert.deepStrictEqual(item.mods.map(m => [m.text, m.tags]), [['Adds 6 to 233 Lightning Damage', ['fractured']], ['18% increased Attack Speed', []]]);
  assert.ok(item.corrupted);
  assert.strictEqual(Pob.parseItem('boş'), null);
});

test('aşama seçimi: aynı başlık, yoksa aynı sıra; tek aşamada seçim yok', () => {
  const lists = [['Sv 20', 'Sv 60', 'Son'], ['Son', 'Sv 20'], ['']];
  assert.deepStrictEqual(Pob.stagePicks(lists, [2, 0, 0], null), { names: ['Sv 20', 'Sv 60', 'Son'], current: 2, picks: [2, 0, 0] });
  assert.deepStrictEqual(Pob.stagePicks(lists, [2, 0, 0], 0).picks, [0, 1, 0]);
  assert.deepStrictEqual(Pob.stagePicks(lists, [2, 0, 0], 1).picks, [1, 1, 0]);
  assert.deepStrictEqual(Pob.stagePicks([[''], [''], ['']], [0, 0, 0], 3).names, []);
});

test('ara seviye araması: gereken seviye sınırı, değer alt sınırı yok', () => {
  const rec = { cat: 'weapon.bow', group: 'weapon', prefixes: [{ trade: ['explicit.stat_1'], tierMin: 14 }], suffixes: [] };
  const query = JSON.parse(decodeURIComponent(globalThis.Items.tradeUrl(rec, 'Standard', 1, 30).split('q=')[1])).query;
  assert.deepStrictEqual(query.filters.req_filters.filters.lvl, { max: 30 });
  assert.strictEqual(query.status.option, 'securable');
  assert.strictEqual(query.stats[0].filters[0].value, undefined);
});

test('karakterin eşyası ticaret aramasına eşlenir', () => {
  const data = { slots: { w_bow: { cat: 'weapon.bow', group: 'weapon', mods: [{ tiers: [{ text: '(17-19)% increased Attack Speed', trade: ['explicit.stat_1'] }] }] } } };
  const rec = globalThis.Items.matchItem(data, { slot: 'Weapon 1', ...Pob.parseItem(BOW) });
  assert.strictEqual(rec.cat, 'weapon.bow');
  assert.deepStrictEqual(rec.prefixes, [{ trade: ['explicit.stat_1'], text: '18% increased Attack Speed', tierMin: 14 }]);
  assert.strictEqual(rec.unmatched, 1);
});

test('tuzak silahı sınıfından tanınır; eşleşen mod yoksa yalnız kategori ve seviye aranır', () => {
  const data = { slots: { w_trap: { cat: 'weapon.trap', group: 'weapon', mods: [] } } };
  const rec = globalThis.Items.matchItem(data, { slot: 'Weapon 1', base: 'Lethal Trap', mods: [{ text: 'x' }] }, 'TrapTool');
  assert.strictEqual(rec.cat, 'weapon.trap');
  const query = JSON.parse(decodeURIComponent(globalThis.Items.tradeUrl(rec, 'Standard', 1, 20).split('q=')[1])).query;
  assert.deepStrictEqual(query.stats, [{ type: 'and', filters: [] }]);
  assert.strictEqual(query.filters.type_filters.filters.category.option, 'weapon.trap');
});

test('node sırası bağlantılı, eksiksiz; bağlanamayan sona kalır', () => {
  const data = { nodes: Object.fromEntries(['s', 'a', 'b', 'c', 'd', 'x'].map(id => [id, {}])), edges: [['s', 'a'], ['a', 'b'], ['b', 'c'], ['a', 'd']] };
  const graph = Planner.makeGraph(data);
  const order = Planner.orderNodes(data, graph, 's', ['x', 'c', 'd', 'b', 'a'], id => (id === 'c' ? 5 : 0));
  assert.strictEqual(order.length, 5);
  assert.strictEqual(order.at(-1), 'x');
  assert.deepStrictEqual(order.slice(0, 3), ['a', 'b', 'c']);
  const have = new Set(['s']);
  for (const id of order.slice(0, -1)) { assert.ok(graph.get(id).some(n => have.has(n)), id); have.add(id); }
});
