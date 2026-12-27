/* Build Atölyesi'nin saf yarısı (web/benchdata.js). */
const test = require('node:test');
const assert = require('node:assert');
const B = require('../web/benchdata.js');

const BUILD = { name: 'Buz', char: { cls: 'Huntress', asc: 'Huntress3', level: 70, str: 40, evil: 1 }, style: 'resource', nodes: ['12', '12', 34, 'x'],
  slots: { main: { name: 'Twisted Empyrean' }, gloves: { name: 'Treefingers' }, ring1: { name: 'A', base: 'Ruby Ring', lines: ['+10 to maximum Mana'], req: { level: 20, luck: 3 }, damage: { Cold: 5, Holy: 9 } }, hat: { name: 'x' } },
  skills: [{ gem: 'a', role: 'main', supports: ['s1', 's1', 's2'] }, { gem: 'a' }, { gem: 'b', role: 'zzz' }] };

test('clean yalnız bilinen alanları bırakır', () => {
  const b = B.clean(BUILD);
  assert.deepEqual(b.char, { cls: 'Huntress', asc: 'Huntress3', level: 70, str: 40 });
  assert.deepEqual(b.nodes, ['12', '34']);
  assert.deepEqual(Object.keys(b.slots), ['main', 'gloves', 'ring1']);
  assert.deepEqual([b.slots.ring1.req, b.slots.ring1.damage], [{ level: 20 }, { Cold: 5 }]);
  assert.deepEqual(b.skills.map(s => [s.gem, s.role, s.supports]), [['a', 'main', ['s1', 's2']], ['b', '', []]]);
  assert.ok(B.isEmpty(B.clean(null)));
});

test('paylaşım kodu aynı build\'i geri verir; bozuk kod null', async () => {
  const b = B.clean(BUILD), back = await B.decode(await B.encode(b));
  assert.notEqual(back.id, b.id);
  assert.deepEqual({ ...back, id: 0, updated: 0 }, { ...b, id: 0, updated: 0 });
  for (const bad of ['', '%%%', 'abc', 'A'.repeat(30000)]) assert.equal(await B.decode(bad), null);
});

test('kayıt sınırı, çoğaltma ve bozuk depo', () => {
  assert.deepEqual(B.parse('{bozuk'), []);
  const first = B.save([], BUILD, 5);
  assert.equal(first.build.updated, 5);
  assert.notEqual(B.copy(first.build, 'Kopya').id, first.build.id);
  const full = Array.from({ length: B.MAX_BUILDS }, (_unused, i) => B.clean({ id: 'i' + i }));
  assert.ok(B.save(full, BUILD).full);
  assert.ok(!B.save(full, { ...BUILD, id: 'i3' }).full);
});

test('istek gövdesi elleri ve giyilenleri ayırır', () => {
  const p = B.payload(B.clean(BUILD), 'tr');
  assert.equal(p.loadout.main.name, 'Twisted Empyrean');
  assert.deepEqual(p.loadout.items.map(i => i.slot), ['gloves', 'ring']);
});

test('fark: kapanan ve açılan eksikler', () => {
  const side = (state, extra) => ({ verdict: 'missing', checks: [{ key: 'mana', name: 'Mana', state, text: '' }], strong: [], notes: [], ...extra });
  const d = B.diff(side('missing'), side('ok', { verdict: 'meets', notes: [{ level: 'risk', text: 'r' }, { level: 'info', text: 'i' }] }));
  assert.deepEqual([d.better.length, d.worse.length, d.warned.map(n => n.text), d.verdict], [1, 0, ['r'], ['missing', 'meets']]);
});

test('grafik: sıra korunur, döngüde takılmaz, kutular çakışmaz', () => {
  const nodes = ['a', 'b', 'c', 'd', 'e'].map(id => ({ id })), edges = [['a', 'b'], ['b', 'c'], ['c', 'a'], ['d', 'c'], ['a', 'e']].map(([from, to]) => ({ from, to }));
  const { at, W, H } = B.layout(nodes, edges);
  assert.ok(at.get('a').x < at.get('b').x && at.get('b').x < at.get('c').x);
  const all = [...at.values()];
  all.forEach((p, i) => all.slice(i + 1).forEach(q => assert.ok(Math.abs(p.x - q.x) >= W || Math.abs(p.y - q.y) >= H)));
});

const side = (checks, extra) => ({ verdict: 'missing', checks, strong: [], notes: [], warnings: [], ...extra });
const row = (key, state) => ({ key, name: key, state, text: '' });

test('boş karaktere eşya: önceden olmayan eksik "kayıp" sayılmaz', () => {
  const d = B.diff(side([row('weapon', 'missing')], { needs: {} }), side([row('mana', 'missing'), row('life', 'missing'), row('move', 'missing')], { needs: { str: { need: 17, have: 10 }, level: { need: 70, have: null } } }));
  assert.deepEqual([d.worse, d.lost], [[], []]);
  assert.deepEqual(d.same.map(r => r.key), ['mana', 'life', 'move']);
  assert.deepEqual(d.better.map(r => r.key), ['weapon']);
  assert.deepEqual(d.needs.map(n => [n.key, n.from, n.to, n.short]), [['level', 0, 70, false], ['str', 0, 17, true]]);
});

test('gerçek kayıp, yeni risk ve kaybolan satır ayrı durur', () => {
  const d = B.diff(side([row('mana', 'conditional'), row('stun', 'missing'), row('boss', 'ok')], { strong: [{ text: 'eski bağ' }] }), side([row('mana', 'missing'), row('boss', 'conditional')], { notes: [{ level: 'risk', text: 'r' }] }));
  assert.deepEqual(d.worse.map(r => r.key), ['mana', 'boss']);
  assert.deepEqual(d.lost.map(r => r.text), ['eski bağ']);
  assert.deepEqual(d.better, []);                      // sorulmaz olan satır kazanç değildir
  assert.deepEqual(d.warned.map(n => n.text), ['r']);
});

test('sığdırma: bütün kutular ve oklar pencerenin içinde', () => {
  const ids = [...'abcdefghi'], nodes = ids.map(id => ({ id })), edges = [...ids.slice(1).map((to, i) => ({ from: ids[i], to })), { from: 'i', to: 'c' }, { from: 'a', to: 'f' }];
  for (const [w, h] of [[1200, 500], [700, 600], [340, 420], [2400, 1200]]) {
    const f = B.fit(nodes, edges, w, h), inside = (x, y) => x * f.z + f.x >= 0 && x * f.z + f.x <= w && y * f.z + f.y >= 0 && y * f.z + f.y <= h;
    for (const p of f.at.values()) assert.ok(inside(p.x, p.y) && inside(p.x + f.W, p.y + f.H), `${w}x${h}`);
    for (const p of f.paths) for (const [x, y] of [...p.points, p.mid]) assert.ok(inside(x, y), `${w}x${h}`);
  }
  assert.ok(B.fit(nodes, edges, 500, 900).down && !B.fit(nodes, edges, 2400, 500).down);
});

test('adım okları: ok yalnız bağımlılıkta, seçenek ve bağımsız adım ayrı', () => {
  assert.equal(B.arrow(undefined), '');
  assert.equal(B.arrow({ link: 'then' }), '');
  assert.equal(B.arrow({ joined: true }), '');
  assert.equal(B.arrow({ joined: false }), ' n-also');
  assert.equal(B.arrow({ link: 'or' }), ' n-or');
});

test('son değişiklik: eklenen, giden, durumu ve hasar türü değişen skill', () => {
  const s = (id, status, types = ['Physical']) => ({ id, name: id, status, types });
  const rows = B.touched({ main: 'a', skills: [s('a', 'ok'), s('b', 'ok'), s('c', 'ok')] }, { main: 'c', skills: [s('a', 'bad'), s('c', 'ok', ['Cold']), s('d', 'ok')] });
  assert.deepEqual(rows.map(r => r.kind + ':' + r.name), ['gone:b', 'status:a', 'types:c', 'main:c', 'new:d']);
  const same = { main: 'a', skills: [s('a', 'ok')] };
  assert.deepEqual(B.touched(same, same), []);
});

test('Keşfet hedefleri: yalnız bilinen yazı alanları kalır, paylaşımda durur, sunucuya gitmez', async () => {
  const goal = { styles: ['Freeze', 'Freeze', 5], events: ['Shatter'], weapon: 'İki elli topuz', gaps: ['x'.repeat(500)], evil: ['y'] };
  const b = B.clean({ ...BUILD, goal });
  assert.deepEqual([b.goal.styles, b.goal.events, b.goal.weapon, 'evil' in b.goal], [['Freeze'], ['Shatter'], 'İki elli topuz', false]);
  assert.ok(b.goal.gaps[0].length <= 200);
  assert.deepEqual((await B.decode(await B.encode(b))).goal, b.goal);
  assert.ok(!('goal' in B.payload(b, 'tr')));
  assert.ok(!('goal' in B.clean({ goal: { styles: [] } })) && !('goal' in B.clean({ goal: 'x' })));
  assert.ok(B.isEmpty(B.clean(null)) && !B.isEmpty(B.clean({ goal })));
});

test('Keşfet hedefleri birleşir: açık build\'in hedefi silinmez', () => {
  assert.deepEqual(B.mergeGoal({ styles: ['A'], weapon: 'Yay' }, { styles: ['B', 'A'], events: ['E'] }), { styles: ['A', 'B'], events: ['E'], weapon: 'Yay' });
  assert.equal(B.mergeGoal(undefined, {}), null);
});

test('planlanan Keystone: kaydedilir ve paylaşılır, hesaba gönderilmez, alınınca plandan düşer', async () => {
  const b = B.clean({ char: { cls: 'Witch' }, stones: ['51749', '51749', 'x', 7], nodes: ['7'] });
  assert.deepEqual(b.stones, ['51749']);
  assert.equal(JSON.stringify(B.payload(b, 'tr')).includes('51749'), false);
  assert.deepEqual((await B.decode(await B.encode(b))).stones, ['51749']);
  assert.equal(B.isEmpty(B.clean({ stones: ['51749'] })), false);
  assert.equal('stones' in B.clean({ ...b, nodes: ['51749'] }), false);
});

test('eski kayıt: stones alanı olmayan build aynen okunur', () => {
  const old = { id: 'a', name: 'Eski', updated: 5, char: { cls: 'Witch' }, slots: {}, skills: [], nodes: ['1', '2'], style: '' };
  assert.deepEqual(B.clean(old), old);
});

test('etkinleşen ve kalkan Keystone\'lar iki cevabın farkından okunur; planlanan sayılmaz', () => {
  const a = { stones: [{ id: '1', name: 'A' }] }, b = { stones: [{ id: '2', name: 'B' }] };
  assert.deepEqual(B.stoneMoves(a, b), [{ id: '2', name: 'B', on: true }, { id: '1', name: 'A', on: false }]);
  assert.deepEqual(B.stoneMoves(a, a), []);
  assert.deepEqual(B.stoneMoves({}, a).map(s => s.on), [true]);
});

test('Keystone kapatsa da skill, support ve gem seviyesi kayıtta kalır: kaydetme, çoğaltma, paylaşma', async () => {
  const build = B.clean({ char: { cls: 'Huntress' }, nodes: ['14793'], skills: [{ gem: 'a', role: 'main', level: 12, supports: ['s1'] }, { gem: 'herald', supports: ['s2'] }] });
  const saved = JSON.parse(JSON.stringify(B.save([], { ...build, id: 'x' }).list[0]));
  for (const b of [B.clean(saved), B.copy(build, 'kopya'), await B.decode(await B.encode(build))]) assert.deepEqual([b.skills, b.nodes], [build.skills, build.nodes]);
  assert.equal(B.payload(build, 'tr').skills[0].level, 12);
  const off = { ...build, nodes: [] };
  assert.deepEqual(B.payload(off, 'tr').skills, B.payload(build, 'tr').skills);
});

test('eski paylaşım kodu (1.57 biçimi) aynen açılır; dövüş koşulları kayda girmez', async () => {
  const b = await B.decode('TY6xCsJAEER_Raax2UINglwtqGBnKSnOc9Xg5i7cJkII-XdZFUk1MDsz-wZEXzMcDoFnp0dqQQgPn-EGBFE47LvYZlYFwWuYGAUIwi8WuM16JKikVq1X-yqa_paPVYrc81xnO_GZQbh4tQNGQrrdJtFtrkQih-c0ZNPPSgzmPODONRxOZuy4PgQ2aPdTEHISq30YCNo1TcqGdS7_tMvNWBJiurL5KBarokBJ0LaX78s3');
  assert.deepEqual([b.char.asc, b.nodes, b.slots.main.name, b.slots.off.name, b.skills[0].gem, b.skills[0].level], ['Huntress3', ['30233'], "Lioneye's Glare", 'Drillneck', 'SkillGemIceShot:IceShot', 18]);
  assert.ok(!('foe' in B.clean({ ...b, foe: { on: ['freeze'] }, count: { pierced: 2 } })));
});

/* Meta gem'in içindeki skill (inside): build kaydında ayrı skill ya da support olmaz, hiçbir işlemde kaybolmaz (1.63). */
const META = { name: 'Meta', char: { cls: 'Ranger', level: 90 }, skills: [{ gem: 'ice', role: 'main', supports: [] }, { gem: 'meta', supports: ['s1'], inside: [{ gem: 'tornado', level: 12 }] }] };
const inner = b => b.skills.find(s => s.gem === 'meta').inside;
test('meta ilişkisi: temizleme, kayıt, paylaşım kodu, çoğaltma ve geri alma onu korur', async () => {
  const b = B.clean(META), want = [{ gem: 'tornado', level: 12 }];
  assert.deepEqual(b.skills.map(s => s.gem), ['ice', 'meta']);                 // ayrı bir skill yuvası değil
  assert.deepEqual(b.skills[1].supports, ['s1']);                              // support da değil
  assert.deepEqual(inner(b), want);
  assert.deepEqual(inner(B.parse(JSON.stringify(B.save([], b).list))[0]), want);
  assert.deepEqual(inner(await B.decode(await B.encode(b))), want);
  assert.deepEqual(inner(B.copy(b, 'Kopya')), want);
  assert.deepEqual(inner(B.clean(JSON.parse(JSON.stringify(b)))), want);        // geri alma yığını JSON metnidir
  assert.deepEqual(inner(B.payload(b, 'tr')), want);
});
test('meta ilişkisi: eski kayıtta alan yoksa hiçbir şey eklenmez', () => {
  assert.ok(!('inside' in B.clean({ ...META, skills: [{ gem: 'meta', supports: [] }] }).skills[0]));
});
test('meta ilişkisi: açık build\'e eklerken yalnız boş yuva dolar, kopya oluşmaz', () => {
  const sent = { gem: 'meta', supports: [], inside: [{ gem: 'tornado' }] }, free = { gem: 'meta', supports: ['a'] };
  assert.deepEqual(B.seat(free, sent), ['tornado']);
  assert.deepEqual(B.seat(free, sent), []);                                     // ikinci aktarma kopya yaratmaz
  assert.deepEqual(free.inside, [{ gem: 'tornado' }]);
  const busy = { gem: 'meta', supports: [], inside: [{ gem: 'spark' }] };
  assert.deepEqual([B.seat(busy, sent), busy.inside], [[], [{ gem: 'spark' }]]);
  assert.deepEqual(B.seat({ gem: 'meta', supports: ['1', '2', '3', '4', '5'] }, sent), []);
});

test('iki sekme: öteki sekmede açılan build, bu sekmenin kaydıyla silinmez', () => {
  const here = B.save([], B.clean({ name: 'burada', skills: [{ gem: 'spark' }] })), stale = here.list;
  const there = B.save(stale, B.clean({ name: 'aktarılan', skills: [{ gem: 'meta', inside: [{ gem: 'tornado' }] }] }));
  const now = B.save(B.latest(JSON.stringify(there.list), stale), { ...here.build, name: 'değişti' }).list;
  assert.deepEqual(now.map(b => b.name).sort(), ['aktarılan', 'değişti']);
  assert.deepEqual(now.find(b => b.name === 'aktarılan').skills[0].inside.map(x => x.gem), ['tornado']);
  assert.equal(B.latest(null, stale), stale);
  assert.deepEqual(B.latest('[]', stale), []);
});
