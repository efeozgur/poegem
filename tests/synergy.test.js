const test = require('node:test');
const assert = require('node:assert');
const S = require('../web/synergy-data.js');

const gem = (id, extra) => ({ id, name: id, support: false, tags: [], gives: {}, uses: {}, blocks: [], ...extra });
const gems = [
  gem('frost', { gives: { freeze: 2 }, tags: ['Cold', 'Spell'] }),
  gem('spark', { gives: { shock: 1 } }),
  gem('shatter', { uses: { freeze: 'consume', corpse: 'consume' } }),
  gem('nofreeze', { support: true, blocks: ['freeze'] }),
  gem('jolt', { uses: { shock: 'benefit' } }),
  gem('hidden', { tier: 0, gives: { freeze: 2 } }),
];
const byId = new Map(gems.map(g => [g.id, g]));

test('stats ayrımı ve tier 0 gizleme', () => {
  const [freeze, shock] = S.stats(gems, ['freeze', 'shock']);
  assert.deepStrictEqual(freeze.givers.map(g => g.id), ['frost']);
  assert.deepStrictEqual(shock.weak.map(g => g.id), ['spark']);
  assert.strictEqual(S.linkCount([freeze, shock]), 1);
});

test('ısı haritası etikete göre sayar', () => {
  const m = S.matrix(S.stats(gems, ['freeze']), 'gives');
  assert.strictEqual(m.rows[0].cols[m.columns.indexOf('Cold')].length, 1);
  assert.strictEqual(m.rows[0].cols[m.columns.indexOf('Fire')].length, 0);
});

test('akış: her duruma en az bir gem, kalan sayılır; engel görünür', () => {
  const list = n => Array.from({ length: n }, (_, i) => gem('g' + n + '_' + i));
  const f = S.flow([{ state: 'freeze', type: 'consume', list: list(10) }, { state: 'shock', type: 'benefit', list: list(2) }], [], ['ignite'], 6);
  assert.deepStrictEqual(f.left.map(g => [g.gems.length, g.more]), [[4, 6], [2, 0]]);
  assert.ok(f.right[0].blocked);
  const l = S.layout(f);
  assert.ok(l.left[0].items.at(-1).more === 6 && l.height > 0);
});

test('kombo: karşılanan, engellenen ve dışarıdan gelen ihtiyaç', () => {
  const sel = { skills: [{ id: 'frost', supports: [] }, { id: 'shatter', supports: [] }], loose: [] };
  let r = S.combo(sel, byId, gems);
  assert.deepStrictEqual([r.met, r.total], [1, 1]);
  assert.strictEqual(r.needs.find(n => n.state === 'corpse').status, 'external');
  sel.skills[0].supports = ['nofreeze'];
  r = S.combo(sel, byId, gems);
  assert.ok(r.links[0].blocked);
  assert.deepStrictEqual([r.met, r.total], [0, 1]);
});

test('kombo: aynı skill\'deki engel diğer support\'un sağladığını da kapatır', () => {
  const extra = gem('chill', { support: true, gives: { freeze: 2 } });
  const r = S.combo({ skills: [{ id: 'jolt', supports: ['nofreeze', 'chill'] }, { id: 'shatter', supports: [] }], loose: [] }, new Map([...byId, ['chill', extra]]), gems);
  assert.ok(r.links.find(l => l.a.id === 'chill' && l.b.id === 'shatter').blocked);
});

test('öneri açık ihtiyacı kapatanı bulur', () => {
  const r = S.combo({ skills: [{ id: 'shatter', supports: [] }], loose: [] }, byId, gems);
  assert.deepStrictEqual(S.suggest(r, gems).map(s => s.gem.id), ['frost']);
});

test('adres kodu gidiş dönüş ve geçersiz parçalar', () => {
  const sel = { skills: [{ id: 'frost', supports: ['nofreeze'] }], loose: ['nofreeze'] };
  const code = S.encode(sel, x => x);
  const id = x => (byId.has(x) ? x : null), sup = x => byId.get(x).support;
  assert.deepStrictEqual(S.decode(code, id, sup), sel);
  assert.deepStrictEqual(S.decode('yok~yok,,nofreeze~frost', id, sup), { skills: [], loose: [] });
});

test('kombo: zorunlu olmayan kaynak eksik sayılmaz, üreteni varsa bağ yine çizilir', () => {
  const bow = gem('bow', { uses: { freeze: 'consume' }, spare: { freeze: 'bypass' } }), all = new Map([...byId, ['bow', bow]]);
  const alone = S.combo({ skills: [{ id: 'bow', supports: [] }], loose: [] }, all, [...gems, bow]);
  assert.strictEqual(alone.needs.find(n => n.state === 'freeze').status, 'spare');
  assert.deepStrictEqual([alone.met, alone.total], [0, 0]);
  const pair = S.combo({ skills: [{ id: 'bow', supports: [] }, { id: 'frost', supports: [] }], loose: [] }, all, [...gems, bow]);
  assert.ok(pair.links.find(l => l.a.id === 'frost' && l.b.id === 'bow'));
});
