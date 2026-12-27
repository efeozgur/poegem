/* Pasif ağaçta rota, toplu seçim ve kaldırma (web/treepick.js). Küçük elle kurulmuş ağaç + varsa gerçek ağaç. */
const test = require('node:test');
const assert = require('node:assert');
const fs = require('node:fs');
const path = require('node:path');
const Planner = require('../web/planner.js');
const T = require('../web/treepick.js');

/* S - a - b - c - d(notable)      S - e - f - g - h - d (uzun yol)      c - x - y;  Ascendancy: A - p(free) - q, A - r(+1 puan) ;  k kilitli: d ister;  o1/o2: q'nun seçenekleri */
const n = (t = 'small', more = {}) => ({ n: t, x: 0, y: 0, t, s: [], i: '', ...more });
const data = { nodes: { S: n('classStart'), a: n(), b: n(), c: n(), d: n('notable'), e: n(), f: n(), g: n(), h: n(), x: n(), y: n('notable'), k: n('small', { req: { nodes: ['d'], a: null } }), m: n('mastery'), z: n(),
  A: n('ascStart', { a: 'T1' }), p: n('notable', { a: 'T1', free: true }), q: n('notable', { a: 'T1' }), r: n('small', { a: 'T1', pts: 1 }), o1: n('small', { a: 'T1', parent: 'q' }), o2: n('small', { a: 'T1', parent: 'q' }), B: n('ascStart', { a: 'T2' }), u: n('small', { a: 'T2' }) },
  edges: ['Sa', 'ab', 'bc', 'cd', 'Se', 'ef', 'fg', 'gh', 'hd', 'cx', 'xy', 'yk', 'am', 'SA'].map(e => [...e]).concat([['A', 'p'], ['p', 'q'], ['A', 'r'], ['q', 'o1'], ['q', 'o2'], ['B', 'u']]) };
const graph = Planner.makeGraph(data), asc = { id: 'T1', start: 'A' };
const make = (nodes = [], more = {}) => T.make({ data, graph, cls: { start: 'S' }, asc, nodes, ...more });

test('tek pasif: komşu node bir puan, alınmış node yol üretmez', () => {
  assert.deepEqual(make().route('a').ids, ['a']);
  assert.equal(make(['a']).route('a').why, 'owned');
});
test('en kısa geçerli yol: alınanlar yeniden sayılmaz, yan dal yok', () => {
  assert.deepEqual(make().route('d').ids, ['a', 'b', 'c', 'd']);
  assert.deepEqual(make(['a', 'b']).route('d').ids, ['c', 'd']);
  assert.deepEqual(make(['e', 'f', 'g', 'h']).route('d').ids, ['d']);
  assert.deepEqual(make(['a', 'b']).route('d').extra, ['c']);
});
test('geçersiz hedefler nedeniyle döner', () => {
  const m = make();
  assert.deepEqual([m.route('k').why, m.route('k').needs], ['locked', ['d']]);
  assert.deepEqual([m.route('u').why, m.route('z').why, m.route('m').why, m.route('S').why, m.route('yok').why], ['asc', 'far', 'start', 'start', 'far']);
  assert.equal(make([], { asc: null }).route('q').why, 'asc');
});
test('birkaç hedef: ortak yol bir kez, ek bağlantılar ayrı', () => {
  const r = make().join(['d', 'y']);
  assert.deepEqual([...r.ids].sort(), ['a', 'b', 'c', 'd', 'x', 'y']);
  assert.deepEqual([...r.extra].sort(), ['a', 'b', 'c', 'x']);
  assert.deepEqual(make(['a']).join(['a', 'b']).ids, ['b']);
});
test('birkaç hedef: kilidi açan hedefle birlikte seçilen kilitli node alınır, ulaşılamayan ayrı söylenir', () => {
  const r = make().join(['k', 'd', 'y', 'z', 'u']);
  assert.ok(r.ids.includes('k') && r.ids.indexOf('d') < r.ids.indexOf('k'));
  assert.deepEqual(r.bad.map(x => [x.id, x.why]).sort(), [['u', 'asc'], ['z', 'far']]);
});
test('kaldırma: bağlantısı kopanlar da gider, başka yoldan bağlı kalan kalır', () => {
  assert.deepEqual(make(['a', 'b', 'c', 'd', 'x']).drop(['b']).cut.sort(), ['c', 'd', 'x']);
  const ring = make(['a', 'b', 'c', 'd', 'e', 'f', 'g', 'h']).drop(['b']);
  assert.deepEqual([ring.ids, ring.cut], [['b'], []]);
  assert.deepEqual(make(['a', 'b', 'c', 'd', 'x', 'y', 'k']).drop(['d']).cut, ['k']);
});
test('kaldırma: önceden bağlı olmayan node\'a (mücevherle açılmış) dokunulmaz', () => {
  const r = make(['a', 'b', 'y']).drop(['b']);
  assert.deepEqual([r.ids, r.left], [['b'], ['a', 'y']]);
  assert.deepEqual(make(['a', 'y']).loose(), ['y']);
});
test('puan: Ascendancy ayrı, bedelsiz node sayılmaz, puan veren node hakkı artırır', () => {
  const m = make(['a', 'p', 'q', 'r', 'o1']);
  assert.deepEqual([m.points().main, m.points().asc, m.points().extra], [1, 2, 1]);
  assert.equal(make().spend(make().route('q').ids), 1);
  const b = m.budget(m.take(['b', 'c']), 2);
  assert.deepEqual([b.cost, b.asc, b.left, b.rest, b.over], [2, 0, 2, 0, 0]);
});
test('yetersiz puan: aşım miktarı söylenir; puan yazılmadıysa kalan bilinmez', () => {
  const m = make(['a']), ids = m.route('d').ids;
  assert.deepEqual([m.budget(m.take(ids), 3).over, m.budget(m.take(ids), 3).rest], [1, -1]);
  assert.deepEqual([m.budget(m.take(ids), undefined).over, m.budget(m.take(ids), undefined).rest], [0, null]);
  assert.equal(make(['a', 'b', 'c']).budget(['a', 'b'], 1).over, 0);        // zaten aşan build'den pasif bırakmak engellenmez
});
test('silah seti: ortak pasif tek sette açık olan yola dayanmaz; puanlar ayrı', () => {
  const m = make(['a', 'b', 'c'], { sets: [['b', 'c'], []] });
  assert.deepEqual(m.route('d').ids, ['e', 'f', 'g', 'h', 'd']);
  assert.equal(m.route('y').why, 'set');
  const both = make(['a', 'b', 'e', 'f', 'g'], { sets: [['b'], ['e', 'f']] }).points();
  assert.deepEqual([both.common, both.set1, both.set2, both.main], [2, 1, 2, 4]);
  assert.deepEqual(make(['a', 'b', 'c'], { sets: [['b', 'c'], []] }).drop(['a']).cut.sort(), ['b', 'c']);
  assert.deepEqual(make(['a', 'b', 'c'], { sets: [['b', 'c'], []] }).drop(['c']).ids, ['c']);
});
test('silah seti: başka yolu olmayan hedefin nedeni yazılır', () => {
  assert.equal(make(['e', 'f', 'g', 'h', 'd', 'a'], { sets: [['a'], []] }).route('m').why, 'start');
  const small = { nodes: { S: n('classStart'), a: n(), b: n() }, edges: [['S', 'a'], ['a', 'b']] };
  assert.equal(T.make({ data: small, graph: Planner.makeGraph(small), cls: { start: 'S' }, nodes: ['a'], sets: [['a'], []] }).route('b').why, 'set');
});
test('çoktan seçmeli seçenek: ötekinin yerini alır, ikisi birden alınmaz', () => {
  const m = make(['p', 'q', 'o1']);
  assert.deepEqual([m.route('o2').ids, m.route('o2').swaps, m.take(['o2'])], [['o2'], ['o1'], ['p', 'q', 'o2']]);
  assert.deepEqual(make(['p', 'q']).join(['o1', 'o2']).bad.map(x => x.why), ['choice']);
});
test('satır toplama: aynı satırlar toplanır; more, koşul ve çok sayılı satırlar karışmaz', () => {
  const r = T.sum(['10% increased Cold Damage', '12% increased Cold Damage', '10% increased Cold Damage if you have Frozen', '+5 to any Attribute', '+5 to any Attribute', '10% more Damage', '10% more Damage', 'Gain 5 Life per 10 Rage', '10% increased Cold Damage']);
  assert.deepEqual(r.map(x => [x.text, x.times]), [['32% increased Cold Damage', 1], ['10% increased Cold Damage if you have Frozen', 1], ['+10 to any Attribute', 1], ['10% more Damage', 2], ['Gain 5 Life per 10 Rage', 1]]);
});

const file = path.join(__dirname, '..', 'data', 'tree.json');
test('gerçek ağaç: rota, eski genişlik aramasıyla aynı uzunlukta; hız', { skip: !fs.existsSync(file) }, () => {
  const tree = JSON.parse(fs.readFileSync(file, 'utf8')), g = Planner.makeGraph(tree);
  for (const cls of tree.classes) {
    const m = T.make({ data: tree, graph: g, cls, asc: cls.asc[0] }), dist = new Map([[cls.start, 0]]), queue = [cls.start];
    for (const at of queue) for (const next of g.get(at)) { const x = tree.nodes[next]; if (dist.has(next) || x.a || x.req || ['classStart', 'mastery'].includes(x.t)) continue; dist.set(next, dist.get(at) + 1); queue.push(next); }
    const big = Object.keys(tree.nodes).filter(id => !tree.nodes[id].a && ['notable', 'keystone'].includes(tree.nodes[id].t));
    for (const id of big) { const r = m.route(id); if (r.ok) { assert.equal(r.ids.length, dist.get(id), id); let at = null; for (const x of r.ids) { assert.ok(at === null ? g.get(cls.start).includes(x) : g.get(at).includes(x)); at = x; } } else assert.ok(!dist.has(id) || r.why === 'locked', id + r.why); }
  }
  const cls = tree.classes[0], m = T.make({ data: tree, graph: g, cls }), all = Object.keys(tree.nodes).filter(id => m.route(id).ok).slice(0, 250), start = Date.now(), r = m.join(all);
  assert.ok(all.every(id => r.ids.includes(id)));
  assert.ok(T.make({ data: tree, graph: g, cls, nodes: r.ids }).loose().length === 0);
  assert.ok(Date.now() - start < 3000, 'toplu bağlantı yavaş: ' + (Date.now() - start));
  console.log('250 hedef', Date.now() - start, 'ms');
});
