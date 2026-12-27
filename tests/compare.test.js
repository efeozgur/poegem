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
  assert.deepStrictEqual([got.hit, got.grants], [{ Physical: 82, Cold: 33.5, Lightning: 134.5 }, ['Grants Skill: Shrapnel Trap']]);
  assert.strictEqual(Compare.parse('merhaba'), null);
});

test('hüküm yalnız silahta (kritik dahil DPS), diğer eşyalarda yok', () => {
  const weapon = (damage, mods) => item('Bows', [`Physical Damage: ${damage}`, 'Attacks per Second: 1.00'], mods);
  const one = Compare.compare(weapon('10-30', ['+1 to Level of all Projectile Skills', '+50 to Accuracy Rating']), weapon('40-60', []));
  assert.deepStrictEqual([one.by, one.winner], ['dps', 1]);
  const boots = mods => item('Boots', ['Evasion Rating: 100'], mods);
  const two = Compare.compare(boots(['+80 to maximum Life', '+30% to Cold Resistance', '+10% to all Elemental Resistances']), boots(['+20 to maximum Life']));
  assert.deepStrictEqual([two.by, two.winner, two.ahead], ['none', -1, [4, 0]]);  // silah dışında hüküm yok, farklar gösterilir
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

test('"reduced/less" ve maliyet gibi kötü yönlü satırlar artı sayılmaz', () => {
  const ring = mods => item('Rings', [], mods);
  // hüküm yok: hangisinin daha çok değerde önde olduğuna bakılır (0 = ilk, 1 = ikinci)
  const front = (a, b) => { const r = Compare.compare(a, b); assert.strictEqual(r.winner, -1); return r.ahead[0] > r.ahead[1] ? 0 : r.ahead[1] > r.ahead[0] ? 1 : -1; };
  const clean = ring(['+30% to Fire Resistance']), slow = ring(['+30% to Fire Resistance', '10% reduced Movement Speed']);
  assert.deepStrictEqual(Compare.marks(slow.mods, clean.mods).map(m => m.dir), ['same', 'down']);
  assert.strictEqual(front(clean, slow), 0);
  // yüksek olması kötü: pahalı olan geride; "reduced" maliyet iyi, "increased" kötü ve ikisi aynı stat olarak netleşir
  assert.strictEqual(front(ring(['20% increased Mana Cost of Skills']), ring(['10% increased Mana Cost of Skills'])), 1);
  assert.strictEqual(front(ring(['20% reduced Mana Cost of Skills']), ring(['10% increased Mana Cost of Skills'])), 0);
  assert.strictEqual(front(ring(['10% reduced Attribute Requirements']), ring([])), 0);
  // "Cooldown Recovery Rate" yüksekse iyidir
  assert.strictEqual(front(ring(['20% increased Cooldown Recovery Rate']), ring(['10% increased Cooldown Recovery Rate'])), 0);
});

test('silahta kritik şansı ve kritik hasar bonusu hükme girer', () => {
  const bow = (crit, mods = []) => item('Bows', ['Physical Damage: 50-100', `Critical Hit Chance: ${crit}%`, 'Attacks per Second: 1.20'], mods);
  const low = bow(5), high = bow(9);
  assert.strictEqual(low.props.dps, high.props.dps);
  assert.ok(Math.abs(low.props.cdps - 90 * 1.05) < 1e-9);
  const r = Compare.compare(low, high);
  assert.deepStrictEqual([r.by, r.winner], ['dps', 1]);
  // kritik hasar bonusu çarpanı büyütür; kritik şansı %100'ü geçmez
  assert.ok(Math.abs(bow(10, ['50% increased Critical Damage Bonus']).props.cdps - 90 * 1.15) < 1e-9);
  assert.ok(Math.abs(bow(150).props.cdps - 90 * 2) < 1e-9);
  // kritiği olmayan iki silah eskisi gibi DPS'e bakar
  const flat = item('Bows', ['Physical Damage: 10-30', 'Attacks per Second: 1.00'], []);
  assert.strictEqual(flat.props.cdps, flat.props.dps);
});

test('düz "+N% to Critical Damage Bonus" tabana eklenir, increased onu çarpar', () => {
  const bow = mods => item('Bows', ['Physical Damage: 50-100', 'Critical Hit Chance: 10%', 'Attacks per Second: 1.00'], mods);
  assert.ok(Math.abs(bow([]).props.cdps - 75 * 1.1) < 1e-9);
  assert.ok(Math.abs(bow(['+50% to Critical Damage Bonus']).props.cdps - 75 * 1.15) < 1e-9);
  assert.ok(Math.abs(bow(['+50% to Critical Damage Bonus', '20% increased Critical Damage Bonus']).props.cdps - 75 * (1 + 0.1 * 1.5 * 1.2)) < 1e-9);
});
