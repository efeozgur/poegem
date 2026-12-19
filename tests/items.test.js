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
