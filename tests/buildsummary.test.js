const test = require('node:test');
const assert = require('node:assert');
const { facts } = require('../web/buildsummary.js');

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
