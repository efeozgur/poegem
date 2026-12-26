const test = require('node:test');
const assert = require('node:assert');

test('skill açılma seviyesi uncut gem düşme seviyesidir; Spirit gem ayrılır', () => {
  const { unlockLevel, spiritGem } = require('../web/buildsummary.js');
  assert.deepStrictEqual([0, 1, 4, 8, 14].map(unlockLevel), [1, 1, 11, 27, 59]);
  assert.ok(spiritGem({ tags: ['Persistent'], tier: 4 }));
  assert.ok(!spiritGem({ tags: ['Persistent', 'Undead'], tier: 1 }));
  assert.ok(!spiritGem({ tags: ['AoE'], tier: 4 }));
});

test('nitelik: her support rengindeki nitelikten 5 ister', () => {
  const { supportNeed, needText } = require('../web/buildsummary.js');
  const need = supportNeed([{ color: 3 }, { color: 3 }, { color: 1 }, {}]);
  assert.deepEqual(need, { Strength: 5, Dexterity: 0, Intelligence: 10 });
  assert.equal(needText(need), '5 Strength · 10 Intelligence');
});

test('aşama adından seviye aralığı', () => {
  const { stageRange } = require('../web/buildsummary.js');
  assert.deepStrictEqual(stageRange('Level 1–10'), [1, 10]);
  assert.deepStrictEqual(stageRange('40-70'), [40, 70]);
  assert.strictEqual(stageRange('Act 1-2'), null);
});

test('aynı kategorideki support çakışır; Lineage karakterde tektir', () => {
  const { clash, once, supportAt } = require('../web/buildsummary.js');
  assert.ok(clash({ name: 'Brutality I', family: ['Brutality'] }, { name: 'Pure Brutality', family: ['Brutality'] }));
  assert.ok(clash({ name: 'Rapid I' }, { name: 'Rapid IV' }));
  assert.ok(!clash({ name: 'Rapid I' }, { name: 'Heft' }));
  assert.ok(once({ name: 'x', tags: ['Lineage'] }) && !once({ name: 'x', tags: [] }));
  assert.deepStrictEqual([supportAt({ tier: 1 }), supportAt({ tier: 5 }), supportAt({ tier: 2, drop: { level: 70 } })], [1, 55, 70]);
});
