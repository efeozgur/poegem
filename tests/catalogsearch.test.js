// node --test tests/catalogsearch.test.js
const test = require('node:test');
const assert = require('node:assert');
const S = require('../web/catalogsearch.js');

test('mod satırı özelliğe ve değere ayrılır', () => {
  assert.strictEqual(S.key('+(40-60) to maximum Life'), '# to maximum Life');
  assert.strictEqual(S.value('+(40-60) to maximum Life'), 60);
  assert.strictEqual(S.value('-(15-10)% to Cold Resistance'), -15);
  assert.strictEqual(S.value('Adds (16-20) to (23-27) Physical Damage'), 23.5);
  assert.strictEqual(S.value('Cannot be Frozen'), null);
  assert.strictEqual(S.key('-(15-10)% to Cold Resistance'), S.key('+30% to Cold Resistance'));
});

test('şartlar: en az değer, olmasın, hepsi ya da biri', () => {
  const owned = S.stats(['+(40-60) to maximum Life', '-(15-10)% to Cold Resistance', 'Cannot be Frozen']);
  const life = { key: '# to maximum Life', min: null, positive: true }, cold = { key: '#% to Cold Resistance', min: null, positive: true };
  const frozen = { key: 'Cannot be Frozen', min: null };
  assert.ok(S.matches(owned, [life, frozen]));
  assert.ok(!S.matches(owned, [life, cold]));                       // eksi direnç sayılmaz
  assert.ok(S.matches(owned, [life, cold], true));
  assert.ok(!S.matches(owned, [{ ...life, min: 70 }]));
  assert.ok(!S.matches(owned, [life, { ...frozen, not: true }]));
  assert.ok(S.matches(owned, [{ ...cold, not: true }]));
});

test('tüm element dirençleri her elemente sayılır', () => {
  const owned = S.stats(['+(10-15)% to all Elemental Resistances', '+20% to Cold Resistance']);
  assert.deepStrictEqual([owned.get('#% to Cold Resistance'), owned.get('#% to Fire Resistance')], [35, 15]);
});

test('özellik listesi sıklığa göre', () => {
  const list = S.catalog([{ lines: ['+10 to maximum Life'], tr: ['+10 maksimum Life'] }, { lines: ['+(1-5) to maximum Life', 'Cannot be Frozen'], tr: ['', ''] }]);
  assert.deepStrictEqual(list.map(e => [e.key, e.count]), [['# to maximum Life', 2], ['Cannot be Frozen', 1]]);
});
