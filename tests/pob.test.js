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

test('karakterin eşyası ticaret aramasına eşlenir', () => {
  const data = { slots: { w_bow: { cat: 'weapon.bow', group: 'weapon', mods: [{ tiers: [{ text: '(17-19)% increased Attack Speed', trade: ['explicit.stat_1'] }] }] } } };
  const rec = globalThis.Items.matchItem(data, { slot: 'Weapon 1', ...Pob.parseItem(BOW) });
  assert.strictEqual(rec.cat, 'weapon.bow');
  assert.deepStrictEqual(rec.prefixes, [{ trade: ['explicit.stat_1'], tierMin: 14 }]);
  assert.strictEqual(rec.unmatched, 1);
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
