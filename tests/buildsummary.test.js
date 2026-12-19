const test = require('node:test');
const assert = require('node:assert');
const { facts, supportsAt } = require('../web/buildsummary.js');

const gem = (id, extra) => ({ id, name: id, support: false, type: 'Attack', tags: [], gives: {}, uses: {}, blocks: [], ...extra });
const all = [
  gem('arrow', { tags: ['Lightning', 'Projectile'], uses: { frenzy: 'consume' }, gives: { shock: 1 } }),
  gem('mark', { type: 'Mark', tags: ['Mark'], gives: { frenzy: 2 } }),
  gem('rod', { uses: { shock: 'benefit' } }),
  gem('nofrenzy', { support: true, blocks: ['frenzy'] }),
];
const byId = new Map(all.map(g => [g.id, g]));
const skills = [{ gem: 'arrow', supports: [] }, { gem: 'mark', supports: [] }, { gem: 'rod', supports: [] }];

test('ana saldırı, zincir ve yardımcı skill', () => {
  const f = facts({ skills, main: 'arrow', byId, all, pool: { life: 1400, es: 3000 } });
  assert.deepStrictEqual(f.attack, { id: 'arrow', kind: 'Attack', elements: ['Lightning'], shapes: ['Projectile'] });
  assert.deepStrictEqual(f.chains, [{ from: 'mark', state: 'frenzy', type: 'consume', to: ['arrow'] }]);   // yalnız hasar türünden gelen şok yazılmaz
  assert.deepStrictEqual(f.helpers, ['mark']);
  assert.strictEqual(f.defense, 'es');
});

test('engellenen bağ yazılmaz; veri yoksa bölüm boş', () => {
  const f = facts({ skills: [{ gem: 'arrow', supports: [] }, { gem: 'mark', supports: ['nofrenzy'] }], main: '', byId, all, pool: null });
  assert.deepStrictEqual(f.chains, []);
  assert.strictEqual(f.attack, null);
  assert.strictEqual(f.defense, '');
});

test('seviyeye göre support: alt sürüm, uygun yedek, aday yoksa boş', () => {
  const sup = (id, tier, extra) => ({ id, name: id, support: true, tier, tags: [], ...extra });
  const list = [sup('Rapid I', 1), sup('Rapid IV', 4), sup('Radiance', 5), sup('Lineage', 1, { drop: { level: 1 } }), sup('Late', 4), sup('Used', 1), sup('Free', 1), sup('Foreign', 1)];
  const map = new Map(list.map(g => [g.id, g]));
  const args = { ids: ['Rapid IV', 'Radiance'], level: 38, byId: map, all: list, compatible: ['Rapid I', 'Lineage', 'Late', 'Used', 'Free'],
    recommended: ['Foreign', 'Lineage', 'Rapid I', 'Late', 'Used'], fit: { Free: 40 } };
  let r = supportsAt({ ...args, used: new Set(['Used']) });
  assert.deepStrictEqual(r.shown, [{ id: 'Rapid I', from: 'Rapid IV' }, { id: 'Free', instead: 'Radiance' }]);   // uyumsuz, Lineage, geç ve kullanılmış olanlar atlanır
  assert.deepStrictEqual(r.later, ['Rapid IV', 'Radiance']);
  assert.deepStrictEqual(supportsAt({ ...args, compatible: ['Rapid I'] }).shown, [{ id: 'Rapid I', from: 'Rapid IV' }]);
  assert.deepStrictEqual(supportsAt({ ...args, level: 60 }).shown, [{ id: 'Rapid IV' }, { id: 'Radiance' }]);
});

test('sınıfa uymayan support gösterilmez, yerine uyan yedek gelir', () => {
  const sup = (id, tier, dex) => ({ id, name: id, support: true, tier, tags: [], dex });
  const list = [sup('Rapid I', 1, true), sup('Rapid II', 4, true), sup('Heft', 1, false), sup('Swift', 1, true), sup('Gorge', 1, false), sup('Late', 5, false)];
  const map = new Map(list.map(g => [g.id, g]));
  const r = supportsAt({ ids: ['Rapid II', 'Late'], level: 4, byId: map, all: list, compatible: list.map(g => g.id),
    recommended: ['Swift', 'Heft', 'Gorge'], suits: s => !s.dex });
  assert.deepStrictEqual(r.shown, [{ id: 'Heft', instead: 'Rapid II' }, { id: 'Gorge', instead: 'Late' }]);
});

test('skill açılma seviyesi uncut gem düşme seviyesidir; Spirit gem ayrılır', () => {
  const { unlockLevel, spiritGem } = require('../web/buildsummary.js');
  assert.deepStrictEqual([0, 1, 4, 8, 14].map(unlockLevel), [1, 1, 11, 27, 59]);
  assert.ok(spiritGem({ tags: ['Persistent'], tier: 4 }));
  assert.ok(!spiritGem({ tags: ['Persistent', 'Undead'], tier: 1 }));
  assert.ok(!spiritGem({ tags: ['AoE'], tier: 4 }));
});

test('support soketi sayısı orb düşme seviyelerine göre', () => {
  const { socketsAt } = require('../web/buildsummary.js');
  assert.deepStrictEqual([1, 24, 25, 45, 65, 100].map(socketsAt), [2, 2, 3, 4, 5, 5]);
});

test('karakterde tek olan support ikinci skill\'e önerilmez, alt sürüm olarak da verilmez', () => {
  const g = (id, name, tier, o = {}) => ({ id, name, tier, support: true, tags: [], ...o });
  const all = [g('c1', 'Clarity I', 1, { once: true }), g('c2', 'Clarity II', 4, { once: true }), g('x', 'Other I', 1)];
  const byId = new Map(all.map(s => [s.id, s]));
  const base = { level: 5, byId, all, compatible: ['c1', 'x'], recommended: ['c1', 'x'] };
  const stand = supportsAt({ ...base, ids: ['c2'], used: new Set(['Clarity']), claimed: new Set(['c1']) });
  assert.deepEqual(stand.shown, [{ id: 'x', instead: 'c2' }]);
  const free = supportsAt({ ...base, ids: ['c2'] });
  assert.deepEqual(free.shown, [{ id: 'c1', from: 'c2' }]);
});

test('oyun kategorisi: adı farklı ama aynı kategorideki support birlikte önerilmez', () => {
  const g = (id, name, family) => ({ id, name, family, tier: 1, support: true, tags: [] });
  const all = [g('b', 'Brutality I', ['Brutality']), g('p', 'Pure Brutality', ['Brutality']), g('x', 'Other I', ['Other']), g('h', 'Hidden', ['Z'])];
  const r = supportsAt({ ids: ['b', 'h'], level: 5, byId: new Map(all.map(s => [s.id, s])), all, compatible: ['p', 'x'], recommended: ['p', 'x'], suits: s => s.id !== 'h' });
  assert.deepEqual(r.shown, [{ id: 'b' }, { id: 'x', instead: 'h' }]);
});

test('nitelik: her support rengindeki nitelikten 5 ister', () => {
  const { supportNeed, needText } = require('../web/buildsummary.js');
  const need = supportNeed([{ color: 3 }, { color: 3 }, { color: 1 }, {}]);
  assert.deepEqual(need, { Strength: 5, Dexterity: 0, Intelligence: 10 });
  assert.equal(needText(need), '5 Strength · 10 Intelligence');
});

test('aşama adından seviye aralığı ve seviyenin aşaması', () => {
  const { stageRange, stageFor } = require('../web/buildsummary.js');
  assert.deepStrictEqual(stageRange('Level 1–10'), [1, 10]);
  assert.deepStrictEqual(stageRange('40-70'), [40, 70]);
  assert.strictEqual(stageRange('Act 1-2'), null);
  const names = ['Level 1–10', 'Level 10–20', 'Level 20–30', 'Lategame Final'];
  assert.deepStrictEqual([1, 10, 11, 30, 55, 90].map(l => stageFor(names, l, 90)), [0, 0, 1, 2, 2, 3]);
  assert.strictEqual(stageFor(['Act 1', 'Act 2'], 5, 90), null);
});
