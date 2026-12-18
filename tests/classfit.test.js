const test = require('node:test');
const assert = require('node:assert');
const C = require('../web/classfit.js');

const req = (s, d, i) => ({ Strength: s, Dexterity: d, Intelligence: i });

test('nitelik uyumu', () => {
  assert.strictEqual(C.fit(req(0, 0, 0), 'Witch'), 0);
  assert.strictEqual(C.fit(req(0, 100, 0), 'Ranger'), 3);
  assert.strictEqual(C.fit(req(0, 100, 0), 'Witch'), 1);
  assert.strictEqual(C.fit(req(0, 50, 50), 'Ranger'), 2);
  assert.strictEqual(C.fit(req(0, 50, 50), 'Monk'), 3);
});

test('ikon adından tasarım ipucu', () => {
  assert.strictEqual(C.designed('/x/4k/BruteBoneshatter.webp'), 'Warrior');
  assert.strictEqual(C.designed('/x/4k/SorceressGreaterFireball.webp'), 'Sorceress');
  assert.strictEqual(C.designed('/x/4k/HeraldOfIce.webp'), null);
  assert.strictEqual(C.designed(''), null);
});

test('süzgeç modları', () => {
  const g = { req: req(0, 50, 50), icon: 'RangerX.webp' };
  assert.ok(!C.matches(g, 'Ranger', 'easy'));
  assert.ok(C.matches(g, 'Ranger', 'part'));
  assert.ok(C.matches(g, 'Ranger', 'made'));
  assert.ok(!C.matches(g, 'Monk', 'made'));
});
