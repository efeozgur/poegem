// Silah DPS hesabı (web/weapondps.js). Çalıştır: node --test tests/weapondps.test.js
const test = require('node:test'), assert = require('node:assert');
const W = require('../web/weapondps.js');
const near = (got, want) => assert.ok(Math.abs(got - want) < 1e-9, `${got} != ${want}`);
const example = extra => ({ ...W.EXAMPLE, ...extra });

test('92-177 physical, 1.90 APS: 255.55 fiziksel DPS', () => {
  const r = W.calculate(example());
  near(r.averagePhysical, 134.5); near(r.physicalDps, 255.55);
});
test('31-56 cold, 1.90 APS: 82.65 cold DPS; toplam 338.20', () => {
  const r = W.calculate(example());
  near(r.averageCold, 43.5); near(r.coldDps, 82.65); near(r.rawDps, 338.2);
});
test('%15 crit ve 2.00 çarpan: beklenen crit çarpanı 1.15', () => {
  const r = W.calculate(example());
  near(r.expectedCritMultiplier, 1.15); near(r.criticalAdjustedDps, 338.2 * 1.15);
});
test('skill effectiveness 100 DPS’i değiştirmez', () => near(W.calculate(example()).skillAdjustedDps, W.calculate(example()).rawDps));
test('skill effectiveness 200 DPS’i iki katına çıkarır', () => {
  const r = W.calculate(example({ skillDamageEffectiveness: 200 }));
  near(r.skillAdjustedDps, r.rawDps * 2); near(r.skillAdjustedHit, r.rawHit * 2);
});
test('Brutality yalnız elemental hasarı yarıya indirir, fiziksele eklemez', () => {
  const w = example({ fireMin: 10, fireMax: 20, lightningMin: 1, lightningMax: 99 }), off = W.calculate(w), on = W.calculate(w, { brutality: true });
  for (const key of ['averageElemental', 'coldDps', 'fireDps', 'lightningDps']) near(on[key], off[key] / 2);
  near(on.physicalDps, off.physicalDps); near(on.rawHit, off.averagePhysical + off.averageElemental / 2);
});
test('boş alanlar 0 sayılır', () => {
  const r = W.calculate(example({ coldMin: '', coldMax: '  ', fireMin: undefined, fireMax: null, lightningMin: '', lightningMax: '' }));
  near(r.averageElemental, 0); near(r.rawDps, 255.55);
});
test('negatif, sayı olmayan ve 100’ü aşan kritik şansı reddedilir', () => {
  for (const field of W.FIELDS) assert.throws(() => W.calculate(example({ [field]: -1 })), RangeError);
  assert.throws(() => W.calculate(example({ coldMin: 'abc' })), RangeError);
  assert.deepEqual(W.read(example({ criticalChance: 101, coldMax: '-3' })).bad, ['coldMax', 'criticalChance']);
  near(W.calculate(example({ attacksPerSecond: '1,90' })).physicalDps, 255.55);
});
test('rune, quality ve increased physical ikinci kez uygulanmaz', () => {
  assert.deepEqual(W.calculate(example({ quality: 20, rune: 40, increasedPhysical: 150, flatPhysical: 30 })), W.calculate(example()));
});
test('karşılaştırma yüzdesi zayıf olana göredir', () => {
  const r = W.compare(100, 118.4);
  assert.equal(r.winner, 'b'); near(r.percent, 18.4);
  assert.equal(W.compare(150, 100).winner, 'a'); near(W.compare(150, 100).percent, 50);
  assert.deepEqual(W.compare(5, 5), { winner: null, percent: 0 });
  assert.deepEqual(W.compare(0, 0), { winner: null, percent: 0 });
  assert.deepEqual(W.compare(0, 7), { winner: 'b', percent: null });
});

const RARE = ['Item Class: Daggers', 'Rarity: Rare', 'Gale Thirst', 'Obsidian Dagger', '--------', 'Quality: +20% (augmented)', 'Physical Damage: 92-177 (augmented)', 'Elemental Damage: 31-56 (augmented) (cold), 1-1,268 (lightning)',
  'Critical Hit Chance: 15.00% (augmented)', 'Attacks per Second: 1.90 (augmented)', '--------', 'Requires: Level 65, 157 Dex', '--------', 'Item Level: 81', '--------', '40% increased Physical Damage (rune)',
  '{ Prefix Modifier "X" }', '150(140-160)% increased Physical Damage', 'Adds 31 to 56 Cold Damage', '+14(10-15)% to Critical Damage Bonus'];
test('oyundan kopyalanan silah: yalnız son değerler okunur', () => {
  const got = W.fromText(RARE.join('\r\n'));
  assert.deepEqual([got.name, got.base, got.chaos, got.untyped], ['Gale Thirst', 'Obsidian Dagger', false, false]);
  const { criticalHitMultiplier, ...rest } = got.values;
  assert.deepEqual(rest, { physicalMin: 92, physicalMax: 177, coldMin: 31, coldMax: 56, fireMin: 0, fireMax: 0, lightningMin: 1, lightningMax: 1268, attacksPerSecond: 1.9, skillDamageEffectiveness: 100, criticalChance: 15 });
  near(criticalHitMultiplier, 2.14);
  near(W.calculate(got.values).physicalDps, 255.55);
});
test('kopyalanan metin: ayrı element satırı, türsüz element, chaos, normal silah', () => {
  const own = W.fromText('Rarity: Normal\nGlass Shank\n--------\nPhysical Damage: 4-9\nCold Damage: 3-5\nAttacks per Second: 1.50\nItem Level: 3');
  assert.deepEqual([own.name, own.base, own.values.coldMax, own.values.criticalHitMultiplier], ['Glass Shank', '', 5, 2]);
  assert.equal(W.fromText('Elemental Damage: 3-5\nItem Level: 9\nAdds 3 to 5 Fire Damage').values.fireMax, 5);
  const odd = W.fromText('Physical Damage: 1-2\nElemental Damage: 3-5\nChaos Damage: 7-9');
  assert.deepEqual([odd.untyped, odd.chaos, odd.values.coldMax], [true, true, 0]);
});
test('silah olmayan metin okunmaz', () => {
  for (const text of ['', null, 'merhaba', 'Item Class: Boots\nRarity: Rare\nAd\nTaban\nEvasion Rating: 100\nItem Level: 80\nAdds 1 to 2 Cold Damage']) assert.equal(W.fromText(text), null);
});
