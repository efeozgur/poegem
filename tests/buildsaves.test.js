const test = require('node:test');
const assert = require('node:assert');
const S = require('../web/buildsaves.js');

const data = (code, name = 'x') => ({ code, name, cls: 'Ranger', asc: 'Deadeye', level: 97, skill: 'Lightning Arrow' });

test('ekle, aynı kodu güncelle, yeniden adlandır, sil', () => {
  let r = S.add([], data('a', 'İlk'), 1);
  r = S.add(r.list, data('b'), 2);
  assert.deepStrictEqual(r.list.map(e => e.code), ['b', 'a']);
  const id = r.list[1].id;
  r = S.add(r.list, data('a', 'Yeni ad'), 3);
  assert.deepStrictEqual(r.list.map(e => [e.code, e.name]), [['a', 'Yeni ad'], ['b', 'x']]);
  assert.strictEqual(r.entry.id, id);
  assert.strictEqual(S.rename(r.list, id, '  ').find(e => e.id === id).name, 'Yeni ad');   // boş ad yok sayılır
  assert.strictEqual(S.rename(r.list, id, 'Z'.repeat(100)).find(e => e.id === id).name.length, 60);
  assert.deepStrictEqual(S.remove(r.list, id).map(e => e.code), ['b']);
  assert.strictEqual(S.find(r.list, 'b').code, 'b');
});

test('sınır ve bozuk kayıt', () => {
  let list = [];
  for (let i = 0; i < S.MAX; i++) list = S.add(list, data('c' + i), i + 1).list;
  assert.strictEqual(S.add(list, data('fazla')).full, true);
  assert.ok(S.add(list, data('c3', 'güncel')).entry);                       // var olan güncellenebilir
  assert.deepStrictEqual(S.parse('bozuk'), []);
  assert.deepStrictEqual(S.parse('{"a":1}'), []);
  assert.strictEqual(S.parse(JSON.stringify([null, { id: 'q' }, { id: 'q', code: 'k' }])).length, 1);
});

test('kalınan aşama build başına saklanır; yeniden kaydetmek silmez', () => {
  let r = S.add(S.add([], data('a'), 1).list, data('b'), 2);
  let list = S.progress(r.list, 'a', 0);
  assert.deepStrictEqual(list.map(e => [e.code, e.stage, e.date]), [['b', null, 2], ['a', 0, 1]]);
  list = S.add(list, data('a', 'ad'), 3).list;                 // veri vermeden güncelleme: korunur
  assert.strictEqual(list[0].stage, 0);
  assert.strictEqual(S.parse(JSON.stringify(list))[0].stage, 0);
  assert.strictEqual(S.parse(JSON.stringify([{ id: 'q', code: 'k', stage: -1, at: 11 }]))[0].stage, null);
});
