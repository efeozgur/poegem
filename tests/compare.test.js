// node --test tests/compare.test.js
const test = require('node:test');
const assert = require('node:assert');
const Compare = require('../web/compare.js');

const item = (cls, props, mods) => Compare.parse([`Item Class: ${cls}`, 'Rarity: Rare', 'Ad', 'Taban', '--------', ...props, '--------',
  'Requires: Level 61, 54 Dex, 64 Int', '--------', 'Item Level: 78', '--------', ...mods].join('\r\n'));

test('oyundan kopyalanan silah okunur ve DPS hesaplanır', () => {
  const got = item('Traps', ['Physical Damage: 63-101 (augmented)', 'Elemental Damage: 24-43 (cold), 1-268 (lightning)', 'Critical Hit Chance: 10.00%', 'Attacks per Second: 2.00'],
    ['18% increased Physical Damage (rune)', '{ Implicit Modifier }', 'Grants Skill: Shrapnel Trap', 'Adds 24(23-28) to 43(35-43) Cold Damage', 'Corrupted', 'Note: ~price 1 exalted']);
  assert.deepStrictEqual([got.name, got.base, got.level, got.dex, got.int], ['Ad', 'Taban', 61, 54, 64]);
  assert.deepStrictEqual([got.props.pdps, got.props.edps, got.props.dps, got.props.crit], [164, 336, 500, 10]);
  assert.deepStrictEqual(got.mods, ['18% increased Physical Damage', 'Adds 24 to 43 Cold Damage']);
  assert.strictEqual(Compare.parse('merhaba'), null);
});

test('silahta hüküm DPS, diğerlerinde öndeki değer sayısı', () => {
  const weapon = (damage, mods) => item('Bows', [`Physical Damage: ${damage}`, 'Attacks per Second: 1.00'], mods);
  const one = Compare.compare(weapon('10-30', ['+1 to Level of all Projectile Skills', '+50 to Accuracy Rating']), weapon('40-60', []));
  assert.deepStrictEqual([one.by, one.winner], ['dps', 1]);
  const boots = mods => item('Boots', ['Evasion Rating: 100'], mods);
  const two = Compare.compare(boots(['+80 to maximum Life', '+30% to Cold Resistance', '+10% to all Elemental Resistances']), boots(['+20 to maximum Life']));
  assert.deepStrictEqual([two.by, two.winner, two.ahead], ['count', 0, [4, 0]]);
  assert.deepStrictEqual(two.props.map(r => [r.key, ...r.values]), [['evasion', 100, 100], ['res', 60, 0]]);
  assert.strictEqual(Compare.compare(boots(['+10 to maximum Life']), boots(['+10 to maximum Mana'])).winner, -1);
});

test('mod satırları öteki eşyaya göre işaretlenir', () => {
  const got = Compare.marks(['Adds 1 to 268 Lightning Damage', '+2 to Level of all Trap Skills', '+1 to Trap Limit', '-10% to Cold Resistance', '23% increased Critical Hit Chance'],
    ['Adds 1 to 133 Lightning Damage', '+4 to Level of all Trap Skills', '23% increased Critical Hit Chance']);
  assert.deepStrictEqual(got.map(m => m.dir + (m.only ? '*' : '')), ['up', 'down', 'up*', 'down*', 'same']);
});

test('yalnız aynı türden eşyalar kıyaslanır', () => {
  const bow = item('Bows', ['Physical Damage: 1-2', 'Attacks per Second: 1.00'], []), trap = item('Traps', ['Physical Damage: 1-2', 'Attacks per Second: 1.00'], []);
  assert.strictEqual(Compare.comparable(bow, trap), true);
  assert.strictEqual(Compare.comparable(item('Quivers', [], []), item('Quivers', [], [])), true);
  assert.strictEqual(Compare.comparable(item('Boots', [], []), item('Helmets', [], [])), false);
});
