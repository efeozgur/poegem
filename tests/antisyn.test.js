// Ters sinerji kuralları (web/antisyn.js). Çalıştır: node --test tests/antisyn.test.js
const test = require('node:test');
const assert = require('node:assert');
globalThis._ = (s, ...a) => s.replace(/\{(\d+)\}/g, (_m, i) => a[i]);
const Anti = require('../web/antisyn.js');

const gem = (id, o = {}) => ({ id, name: id, type: 'Spell', tags: [], ...o });
const map = (...gems) => new Map(gems.map(g => [g.id, g]));

test('destek skill\'in açık yeteneğini kapatır: engel', () => {
  const ignite = gem('Fireball', { gives: { ignite: 2 } }), amb = gem('Innocence', { blocks: ['ignite'] });
  const r = Anti.check(ignite, ['Innocence'], map(ignite, amb));
  assert.equal(r.length, 1); assert.equal(r[0].level, 'block');
});
test('yalnız hasar türünden gelen yetenek: uyarı', () => {
  const s = gem('Spark', { gives: { shock: 1 } }), sup = gem('Eonyr', { blocks: ['shock'] });
  assert.equal(Anti.check(s, ['Eonyr'], map(s, sup))[0].level, 'warn');
});
test('Controlled Destruction + kritikten yararlanan support', () => {
  const s = gem('Arc'), cd = gem('CD', { blocks: ['crit'] }), inc = gem('CritDmg', { critUse: true });
  const r = Anti.check(s, ['CD', 'CritDmg'], map(s, cd, inc));
  assert.equal(r.length, 1); assert.deepEqual(r[0].ids, ['CD', 'CritDmg']);
});
test('iki support: biri engeller, öteki kullanır', () => {
  const s = gem('Hit'), a = gem('Immolate', { blocks: ['ignite'] }), b = gem('Solerai', { uses: { ignite: 'consume' } });
  assert.equal(Anti.check(s, ['Immolate', 'Solerai'], map(s, a, b)).length, 1);
});
test('tüketmeyi engelleyen support', () => {
  const s = gem('Nova', { uses: { cold_infusion: 'consume' } }), inh = gem('Inh', { blocks: ['consume:cold_infusion'] });
  assert.equal(Anti.check(s, ['Inh'], map(s, inh))[0].level, 'block');
});
test('çakışma yoksa sessiz', () => {
  const s = gem('Arc'), cd = gem('CD', { blocks: ['crit'] });
  assert.equal(Anti.check(s, ['CD'], map(s, cd)).length, 0);
});
test('build: Cast on Critical ve bütün skill\'lerde kritik engeli', () => {
  const coc = gem('CoC', { type: 'Buff', tags: ['Meta'], trigger: ['crit'] }), arc = gem('Arc'), cd = gem('CD', { blocks: ['crit'] });
  const by = map(coc, arc, cd);
  assert.equal(Anti.build([{ gem: 'CoC', supports: [] }, { gem: 'Arc', supports: ['CD'] }], by).length, 1);
  assert.equal(Anti.build([{ gem: 'CoC', supports: [] }, { gem: 'Arc', supports: [] }], by).length, 0);
});
test('build: hasar skill\'i yoksa uyarı verilmez', () => {
  const coc = gem('CoC', { type: 'Buff', tags: ['Meta'], trigger: ['crit'] });
  assert.equal(Anti.build([{ gem: 'CoC', supports: [] }], map(coc)).length, 0);
});

test('karakterde tek olan support iki skill\'de: engel', () => {
  const a = gem('A'), b = gem('B'), c = gem('Clarity I', { once: true });
  const r = Anti.build([{ gem: 'A', supports: ['Clarity I'] }, { gem: 'B', supports: ['Clarity I'] }], map(a, b, c));
  assert.equal(r.length, 1); assert.equal(r[0].level, 'block');
});
