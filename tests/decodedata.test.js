// Build Çözümleyici'nin saf yarısı: node --test tests/decodedata.test.js
const test = require('node:test');
const assert = require('node:assert');
const zlib = require('node:zlib');
const Data = require('../web/benchdata.js');
const X = require('../web/decodedata.js');
const Pob = require('../web/pob.js');

const code = text => zlib.deflateSync(Buffer.from(text)).toString('base64').replace(/\+/g, '-').replace(/\//g, '_');
const item = (slot, name, lines = ['+30 to Spirit'], more = {}) => ({ slot, name, base: 'Test Base', rarity: 'RARE', quality: 0, runes: [], implicits: [], mods: lines.map(text => ({ text, tags: [] })), corrupted: false, req: {}, ...more });
const group = (...gems) => ({ on: true, main: false, item: '', slot: '', label: '', gems: gems.map(([id, support = false]) => ({ id, name: id, support, on: true })) });
const GOT = () => ({
  cls: { name: 'Witch' }, asc: 'Witch1', level: 90, mainGem: 'b', attrs: {}, notes: '<img src=x onerror=alert(1)>', stages: ['Sv 1', 'Son'], stage: 1, nodes: ['1', '2', '3'],
  items: [item('Weapon 1', 'Club'), item('Body Armour', 'Robe'), item('Jewel 5', 'Gem'), item('Flask 1', 'Life'), item('Charm 1', 'Charm')],
  skills: [], report: { missing: 0, unknownGems: 0, cut: 0 },
  detail: { stats: { Str: 74.4, Dex: 52, Int: 167, Mana: 749, Spirit: 324 }, minion: {}, config: { conditionLowLife: true }, custom: [], set1: ['2'], set2: [], tree: '1_0', treeVersion: '1_0', saved: true, savedStage: 1,
    groups: [{ ...group(['a'], ['b'], ['s1', true], ['s2', true]), main: true, active: 2 }, ...[...'cdefghijk'].map(id => group([id])),
      { ...group(['meta'], ['in1'], ['in2'], ['s3', true]), item: 'Tree:77' }, { ...group(['given'], ['s4', true]), item: 'Item:9:Club, Test Base' }, { ...group(['shut']), on: false }] },
});
const TAGS = id => ({ tags: id === 'meta' ? ['Meta'] : [] }), RANGE = name => (/^Sv (\d+)$/.exec(name) ? [1, +name.slice(3)] : null);
const packed = got => X.pack(got || GOT(), TAGS, RANGE);

test('paketleme: ana skill başta, sığmayan skill birlikte taşınır, taşınamayan parçalar söylenir', () => {
  const p = packed();
  assert.strictEqual(p.build.skills[0].gem, 'b');
  assert.strictEqual(p.build.skills[0].role, 'main');
  assert.strictEqual(p.build.skills.length, Data.MAX_SKILLS);
  assert.strictEqual(p.more.length, 2);
  assert.deepStrictEqual(p.shared, [['a', 'b']]);
  assert.deepStrictEqual(p.build.char, { cls: 'Witch', asc: 'Witch1', level: 90, str: 74, dex: 52, int: 167, mana: 749, spirit: 324 });
  assert.deepStrictEqual(p.extras.map(e => e.key), ['jewel1', 'flask1', 'charm1']);
  const left = p.left.map(l => l.code);
  for (const key of ['stages', 'closed', 'stats', 'notes']) assert.ok(left.includes(key), key);
  for (const key of ['jewels', 'flasks', 'config', 'skills']) assert.ok(!left.includes(key), key + ' artık taşınıyor');
});

test('meta gem: içindekiler ayrı skill sayılmaz, veren node ya da eşya korunur', () => {
  const p = packed(), meta = p.granted.find(s => s.gem === 'meta'), given = p.granted.find(s => s.gem === 'given');
  assert.deepStrictEqual(meta.inside.map(i => i.gem), ['in1', 'in2']);
  assert.deepStrictEqual([meta.by, given.by], [{ node: '77' }, { item: 'Club' }]);
  assert.ok(![...p.build.skills, ...p.more, ...p.granted].some(s => s.gem === 'in1'));
  assert.ok(!X.edit(p, [{ type: 'slot', slot: 'main' }]).granted.some(s => s.gem === 'given'), 'eşya çıkınca verdiği skill de gider');
  assert.deepStrictEqual(X.edit(p, [{ type: 'inner', gem: 'meta', sub: 'in1' }]).granted.find(s => s.gem === 'meta').inside.map(i => i.gem), ['in2']);
});

test('aşama yalıtımı: kaydedilmemiş aşamaya final hesabı taşınmaz', () => {
  const got = GOT();
  got.stage = 0;
  Object.assign(got.detail, { stats: {}, saved: false, config: {}, configFrom: 'none' });
  const p = packed(got), codes = p.unknown.map(u => u.code);
  assert.strictEqual(p.saved, false);
  assert.deepStrictEqual(p.build.char, { cls: 'Witch', asc: 'Witch1', level: 1 }, 'seviye aşama adından, kalan sayılar bilinmiyor');
  for (const key of ['stagelevel', 'stagestats', 'stageconfig']) assert.ok(codes.includes(key), key);
  assert.strictEqual(X.payload(p, p.build, 'tr').saved, false);
});

test('eksik alan uydurulmaz, bilinmeyen diye yazılır', () => {
  const got = GOT();
  Object.assign(got, { cls: null, asc: '', level: 0, items: [], nodes: [] });
  got.detail.groups = [];
  got.detail.stats = {};
  got.detail.cls = 'Uydurma';
  const p = packed(got), codes = p.unknown.map(u => u.code);
  for (const key of ['class', 'level', 'stats', 'items', 'skills', 'nodes']) assert.ok(codes.includes(key), key);
  assert.deepStrictEqual(Object.keys(p.build.char).filter(k => p.build.char[k]), []);
});

test('istek gövdesi: atölyeye sığmayan skill de çözümlemeye girer, not metni gitmez', () => {
  const p = packed(), body = X.payload(p, p.build, 'tr');
  assert.strictEqual(body.skills.length, 11);
  assert.ok(body.skills.every(s => s.owned));
  assert.ok(!JSON.stringify(body).includes('onerror'));
});

test('denemeler özgün build\'e dokunmaz; geri alınabilir', () => {
  const p = packed(), was = JSON.stringify(p);
  const tried = X.edit(p, [{ type: 'slot', slot: 'main' }, { type: 'skill', gem: 'b' }, { type: 'node', id: '2' }, { type: 'extra', key: 'jewel1' }, { type: 'char', key: 'str', value: 10 }]);
  assert.strictEqual(JSON.stringify(p), was);
  assert.ok(!tried.build.slots.main && !tried.build.skills.some(s => s.gem === 'b'));
  assert.deepStrictEqual(tried.build.nodes, ['1', '3']);
  assert.ok(!tried.extras.some(e => e.key === 'jewel1'));
  assert.ok(X.same(X.edit(p, []).build, p.build));
  assert.deepStrictEqual(X.join(X.join([], { type: 'node', id: '2' }), { type: 'node', id: '2' }), []);
  assert.strictEqual(X.join([{ type: 'slot', slot: 'main' }], { type: 'slot', slot: 'main', item: { name: 'X' } }).length, 1);
});

test('atölyeye aktarım: seçilen parça gider, denetim farkı yakalar', () => {
  const p = packed(), gear = X.portion(p.build, 'gear');
  assert.deepStrictEqual([Object.keys(gear.slots).length, gear.skills.length, gear.nodes.length], [2, 0, 0]);
  assert.strictEqual(X.portion(p.build, 'skills').skills.length, 9);
  assert.deepStrictEqual(Object.keys(X.portion(p.build, 'chain', ['Club']).slots), ['main']);
  assert.ok(X.audit(p.build, p.build).every(r => r.ok));
  const broken = JSON.parse(JSON.stringify(p.build));
  broken.slots.main.lines = ['başka'];
  assert.ok(!X.audit(p.build, broken).find(r => r.key === 'slots').ok);
  const all = X.full(p), rows = X.audit(all, Data.clean(JSON.parse(JSON.stringify(all)))), of = Object.fromEntries(rows.map(r => [r.key, r.from]));
  assert.ok(rows.every(r => r.ok), 'atölyenin temizliği hiçbir alanı bozmaz');
  assert.deepStrictEqual([of.slots, of.extras, of.skills, of.granted, of.inner, of.supports, of.nodes, of.sets, of.config], [2, 3, 11, 2, 2, 4, 3, 1, 1], 'alt skill\'ler ve verilen skill\'ler ayrı sayılır');
  const thin = JSON.parse(JSON.stringify(all));
  delete thin.extra.granted.find(s => s.gem === 'meta').inside;
  assert.ok(!X.audit(all, thin).find(r => r.key === 'inner').ok, 'kaybolan alt skill gizlenmez');
  const back = X.fromBuild(all);
  assert.deepStrictEqual([back.more.length, back.granted.length, back.extras.length, back.config], [2, 2, 3, { conditionLowLife: true }]);
});

test('karşılaştırma: Configuration farkı söylenir, puan ve kazanan yoktur', () => {
  const p = packed(), q = packed(), needs = {};
  q.config = {};
  const out = keys => ({ needs, mechanics: keys.map(([key, kind]) => ({ key, kind, name: key })) });
  const c = X.compare({ pack: p, out: out([['a', 'scale'], ['b', 'guard'], ['s', 'support']]) }, { pack: q, out: out([['b', 'guard']]) });
  assert.deepStrictEqual([c.mechanics.a, c.mechanics.both, c.mechanics.b].map(r => r.map(m => m.key)), [['a'], ['b'], []]);
  assert.deepStrictEqual(c.config.map(r => r.key), ['conditionLowLife']);
  assert.ok(!('score' in c) && !('winner' in c));
  assert.deepStrictEqual(X.compare({ pack: p, out: out([['a', 'scale'], ['b', 'guard']]) }, { pack: q, out: out([]) }, 'defence').mechanics.a.map(m => m.key), ['b']);
});

test('karşılaştırma: eşya satırıyla, support bağlı olduğu skill ile eşlenir', () => {
  const a = packed(), other = GOT();
  other.items[0] = item('Weapon 1', 'Club', ['+99 to Spirit']);
  other.detail.groups[0] = { ...group(['b'], ['s1', true]), main: true };
  other.detail.groups[1] = group(['c'], ['s2', true]);
  const c = X.compare({ pack: a, out: { needs: {}, mechanics: [] } }, { pack: packed(other), out: { needs: {}, mechanics: [] } });
  assert.deepStrictEqual(c.items.differ, [{ name: 'Club', slot: 'main', a: ['+30 to Spirit'], b: ['+99 to Spirit'] }]);
  assert.ok(c.supports.a.some(s => s.gem === 's2' && s.on === 'a') && c.supports.b.some(s => s.gem === 's2' && s.on === 'c'), 'aynı support başka skill\'deyse aynı sayılmaz');
  assert.ok(c.skills.both.some(s => s.gem === 'in1' && s.in === 'meta'));
});

test('kod güvenliği: bomba, aşırı uzun, bozuk, DOCTYPE', async () => {
  await assert.rejects(Pob.inflate(code('a'.repeat(7000000))), /büyük/);
  await assert.rejects(Pob.inflate('e'.repeat(700000)), /büyük/);
  for (const bad of ['abc', '%%%%', code('<PathOfBuilding2>').slice(0, 9)]) await assert.rejects(Pob.inflate(bad));
  assert.throws(() => Pob.read('<!DOCTYPE x [<!ENTITY a "b">]><PathOfBuilding2/>', {}, []), /pob/);
  assert.throws(() => Pob.read('x'.repeat(6000001), {}, []), /büyük/);
  assert.strictEqual(await Pob.inflate(code('<PathOfBuilding2/>')), '<PathOfBuilding2/>');
});
