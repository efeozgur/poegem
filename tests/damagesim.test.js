/* Simülasyon (web/damage.js): deneme kopyada yapılır, "Vazgeç" build'e dokunmaz.  node --test tests/damagesim.test.js */
const test = require('node:test');
const assert = require('node:assert');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const el = (tag, attrs = {}, ...kids) => ({ tag, ...attrs, kids: kids.filter(Boolean), setAttribute() {}, append(...more) { this.kids.push(...more.filter(Boolean)); } });
const put = (node, ...kids) => { node.kids = kids.filter(Boolean); };
const all = node => (node && typeof node === 'object' ? [node, ...(node.kids || []).flat().flatMap(all)] : []);
const tick = () => new Promise(r => setTimeout(r, 5));

async function open() {
  const build = { skills: [{ gem: 'a', supports: [] }] }, sent = [], changed = [], host = el('div');
  let tools = null;
  const button = (textContent, onclick) => el('button', { textContent, onclick }), box = () => el('div');
  const kit = { button, note: t => el('p', { textContent: t }), fold: (t, o, ...k) => el('details', {}, ...k), SLOT: () => ({}), line: box, types: box, gate: box, icon: box, game: box };
  const none = { parts: [], gates: [], invalid: '', chains: { gained: [], lost: [], broken: [] }, costs: [], arms: [], conflicts: [], needs: [], unsure: [], missing: [], heads: { direct: [], chain: [], gains: [], relief: [], toll: [], needs: [], eased: [] }, foe: {} };
  const world = { el, put, _: t => t, _p: (n, t) => t, SITE_LANG: 'tr', byId: new Map(), getGem: async () => ({ supports: [] }), console, setTimeout,
    BenchBoss: { SCENES: () => [], open() {}, panel: (...args) => { tools = args.flat().find(x => x?.tryIt) || tools; return []; } } };
  world.window = world; world.Bench = { kit };
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../web/damage.js'), 'utf8'), world);
  const ctx = { build: () => build, clean: b => b, payload: b => b || build, change: f => { changed.push(1); f(build); }, post: async body => { sent.push(JSON.parse(JSON.stringify(body))); return none; }, repaint() {} };
  world.BenchDamage.look('boss');
  world.BenchDamage.panel(ctx);
  await tick();
  assert.ok(tools, 'boss ekranı deneme araçlarını alır');
  tools.tryIt(ctx, [{ text: 'Snipe ekle', work: b => b.skills.push({ gem: 'snipe', supports: [] }) }]);
  put(host, ...tools.sim(ctx, { main: { gem: 'eşyanın verdiği' }, comps: [] }, { scene: 'boss', foe: {}, view: () => [] }));
  await tick();
  return { build, sent, changed, press: name => all(host).find(n => n.tag === 'button' && n.textContent === name).onclick(), buttons: () => all(host).filter(n => n.tag === 'button').map(n => n.textContent) };
}

test('deneme kopyada yapılır; Vazgeç build\'i değiştirmez', async () => {
  const x = await open(), last = x.sent.at(-1);
  assert.deepEqual([last.op, last.before.skills.length, last.after.skills.length], ['bosstry', 1, 2]);
  assert.equal(x.build.skills.length, 1);
  x.press('Vazgeç');
  await tick();
  assert.deepEqual([x.build.skills.length, x.changed.length], [1, 0]);
  assert.ok(!x.buttons().includes('Build\'e uygula'));
});

test('build yalnız "Build\'e uygula" ile değişir', async () => {
  const x = await open();
  x.press('Build\'e uygula');
  assert.deepEqual([x.build.skills.length, x.changed.length], [2, 1]);
});
