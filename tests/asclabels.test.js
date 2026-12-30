const test = require('node:test'), assert = require('node:assert');
const { split, stack, place, choice, short } = require('../web/asclabels.js');
const measure = (t, px) => t.length * px * .55;

test('uzun ad ortadan iki satıra bölünür', () => {
  assert.deepEqual(split("Beidat's Gaze"), ["Beidat's Gaze"]);
  assert.deepEqual(split('Right Where We Want Them'), ['Right Where', 'We Want Them']);
});
test('üst üste duran seçeneklerden alınan görünür', () => {
  const rows = stack([{ id: 'a', x: 0, y: 0 }, { id: 'b', x: 1, y: 0, on: true }, { id: 'c', x: 0, y: 1 }, { id: 'd', x: 90, y: 0 }]);
  assert.deepEqual(rows.map(r => [r.id, r.count]), [['b', 3], ['d', 1]]);
  assert.equal(stack([{ id: 'a', x: 0, y: 0 }, { id: 'b', x: 0, y: 0, lock: true }, { id: 'c', x: 0, y: 1, lock: true }])[0].count, 2);
});
test('adlar birbirine ve küçük ad hiçbir şeye binmez', () => {
  const items = Array.from({ length: 12 }, (_unused, i) => ({ x: 80 + (i % 4) * 130, y: 60 + Math.floor(i / 4) * 110, r: 20, text: 'Notable Name ' + i, big: i % 3 > 0 }));
  const got = place(items, measure, 620, 400);
  assert.equal(got.filter(g => g.item.big).length, items.filter(i => i.big).length);
  const boxes = got.map(g => { const w = Math.max(...g.lines.map(t => measure(t, g.px))), x = g.align === 'left' ? g.x : g.align === 'right' ? g.x - w : g.x - w / 2; return [x, g.y, x + w, g.y + g.lines.length * (g.px + 2)]; });
  boxes.forEach((a, i) => boxes.slice(i + 1).forEach(b => assert.ok(a[2] <= b[0] || b[2] <= a[0] || a[3] <= b[1] || b[3] <= a[1])));
});

test('seçmeli düğümde build\'in seçtiği bulunur, bilinmiyorsa tahmin edilmez', () => {
  const nodes = { 1: { n: 'Formative Years', variants: [{ node: '7', s: ['Grants Skill: A'] }, { node: '8', s: ['Grants Skill: Blood of the Arena'] }] }, 2: { n: 'Forged in Pain', req: { nodes: ['7'] } }, 3: { n: 'Traditions' }, 4: { n: 'Karui', parent: '3', s: ['x'] }, 5: { n: 'Vaal', parent: '3', s: ['y'] } };
  assert.equal(choice(nodes, '1').picked, -1);
  assert.equal(choice(nodes, '1', { picks: { 1: '8' }, have: new Set(['2']) }).picked, 1);      // koddaki seçim önce gelir
  assert.equal(choice(nodes, '1', { have: new Set(['2']) }).picked, 0);
  assert.equal(choice(nodes, '1', { skills: new Set(['Blood of the Arena']) }).picked, 1);
  assert.equal(choice(nodes, '1', { skills: new Set(['A', 'Blood of the Arena']) }).picked, -1);
  assert.equal(choice(nodes, '3', { have: new Set(['5']) }).picked, 1);
  assert.equal(choice(nodes, '2'), null);
  assert.equal(short(choice(nodes, '1').rows[1]), 'Blood of the Arena');
});
