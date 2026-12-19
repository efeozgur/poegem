const test = require('node:test');
const assert = require('node:assert');
const Items = require('../web/items.js');

const query = url => JSON.parse(new URL(url).searchParams.get('q')).query;
const rec = { cat: 'accessory.ring', group: 'armour', suffixes: [], prefixes: [{ trade: ['a'], tierMin: 80 }, { trade: ['b'], min: 25 }] };

test('ticaret araması: seviye sınırında yalnız kullanıcının yazdığı alt değer kalır', () => {
  const q = query(Items.tradeUrl(rec, 'Standard', 2, 13));
  assert.deepStrictEqual(q.stats[0].filters.map(f => f.value), [undefined, { min: 25 }]);
  assert.strictEqual(q.stats[0].value.min, 2);
  assert.strictEqual(q.filters.req_filters.filters.lvl.max, 13);
});

test('ticaret araması: seviye sınırı yoksa eşyanın değerinden alt sınır konur', () => {
  const q = query(Items.tradeUrl(rec, 'Standard', 1));
  assert.deepStrictEqual(q.stats[0].filters.map(f => f.value), [{ min: 80 }, { min: 25 }]);
  assert.strictEqual(q.filters.req_filters, undefined);
});

test('ticaret araması: eklenen özellikler ayrı grupta ve zorunlu', () => {
  const q = query(Items.tradeUrl({ ...rec, must: [{ id: 'pseudo.pseudo_total_resistance', min: 40 }, { id: 'x' }] }, 'Standard', 1, 13));
  assert.deepStrictEqual(q.stats.map(g => g.type), ['count', 'and']);
  assert.deepStrictEqual(q.stats[1].filters, [{ id: 'pseudo.pseudo_total_resistance', disabled: false, value: { min: 40 } }, { id: 'x', disabled: false }]);
  const only = query(Items.tradeUrl({ ...rec, prefixes: [], must: [{ id: 'x' }] }, 'Standard', 0));
  assert.deepStrictEqual(only.stats.map(g => [g.type, g.filters.length]), [['and', 1]]);
});

test('özellik ekleme listesi: kod başına bir satır, toplamlar yalnız uygun yuvada', () => {
  const tier = (id, text) => ({ text, trade: [id] });
  const data = { slots: { ring: { mods: [{ tiers: [tier('r', '+(6-10)% to Fire Resistance'), tier('r', '+(11-15)% to Fire Resistance'), { text: 'y', trade: [] }] }] },
    w_wand: { mods: [{ tiers: [tier('s', '(10-20)% increased Spell Damage'), tier('a', 'Allies in your Presence have +(1-2)% to all Elemental Resistances')] }] } } };
  assert.deepStrictEqual(Items.addable(data, 'ring').mods, [{ id: 'r', text: '+(6-10)% to Fire Resistance' }]);
  assert.deepStrictEqual(Items.addable(data, 'ring').totals.map(t => t.id), ['pseudo.pseudo_total_resistance', 'pseudo.pseudo_total_elemental_resistance']);
  assert.deepStrictEqual(Items.addable(data, 'w_wand').totals, []);
});

test('özellik arama kutusu: Türkçe sözcük İngilizce terimi de bulur', () => {
  assert.ok(Items.matches('direnc', '+%# fire resistance'));
  assert.ok(Items.matches('ates diren', '+%# fire resistance'));
  assert.ok(Items.matches('hiz', '%# artirilmis attack speed'));
  assert.ok(!Items.matches('soguk', '+%# fire resistance'));
  assert.ok(Items.matches('', 'x'));
});

test('tradeUrl: para birimi ve en yüksek fiyat', () => {
  const query = price => JSON.parse(new URL(Items.tradeUrl({ cat: 'accessory.ring', prefixes: [], suffixes: [], price }, 'Standard', 1)).searchParams.get('q')).query;
  assert.equal(query({ option: '', max: null }).filters.trade_filters, undefined);
  assert.deepEqual(query({ option: 'divine', max: 5 }).filters.trade_filters.filters.price, { option: 'divine', max: 5 });
  assert.deepEqual(query({ option: '', max: 20 }).filters.trade_filters.filters.price, { max: 20 });
});

test('matchItem: aynı özellik iki satırsa tek satırda toplanır', () => {
  const data = { slots: { ring: { cat: 'accessory.ring', mods: [{ tiers: [{ text: '(10-20)% increased Spell Damage', trade: ['s'] }] },
    { tiers: [{ text: 'Adds (1-2) to (3-4) Fire Damage', trade: ['f'] }] }] } } };
  const mods = ['13% increased Spell Damage', 'Adds 1 to 3 Fire Damage', '46% increased Spell Damage', 'Adds 2 to 4 Fire Damage'].map(text => ({ text }));
  const rec = Items.matchItem(data, { slot: 'Ring 1', base: 'Gold Ring', mods });
  assert.deepStrictEqual(rec.prefixes, [{ trade: ['s'], text: '59% increased Spell Damage', tierMin: 47 }, { trade: ['f'], text: 'Adds 3 to 7 Fire Damage', tierMin: null }]);
});
