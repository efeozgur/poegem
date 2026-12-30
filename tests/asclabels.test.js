const test = require('node:test'), assert = require('node:assert');
const { split, stack, place } = require('../web/asclabels.js');
const measure = (t, px) => t.length * px * .55;

test('uzun ad ortadan iki satıra bölünür', () => {
  assert.deepEqual(split("Beidat's Gaze"), ["Beidat's Gaze"]);
  assert.deepEqual(split('Right Where We Want Them'), ['Right Where', 'We Want Them']);
});
test('üst üste duran seçeneklerden alınan görünür', () => {
  const rows = stack([{ id: 'a', x: 0, y: 0 }, { id: 'b', x: 1, y: 0, on: true }, { id: 'c', x: 0, y: 1 }, { id: 'd', x: 90, y: 0 }]);
  assert.deepEqual(rows.map(r => [r.id, r.count]), [['b', 3], ['d', 1]]);
});
test('adlar birbirine ve küçük ad hiçbir şeye binmez', () => {
  const items = Array.from({ length: 12 }, (_unused, i) => ({ x: 80 + (i % 4) * 130, y: 60 + Math.floor(i / 4) * 110, r: 20, text: 'Notable Name ' + i, big: i % 3 > 0 }));
  const got = place(items, measure, 620, 400);
  assert.equal(got.filter(g => g.item.big).length, items.filter(i => i.big).length);
  const boxes = got.map(g => { const w = Math.max(...g.lines.map(t => measure(t, g.px))), x = g.align === 'left' ? g.x : g.align === 'right' ? g.x - w : g.x - w / 2; return [x, g.y, x + w, g.y + g.lines.length * (g.px + 2)]; });
  boxes.forEach((a, i) => boxes.slice(i + 1).forEach(b => assert.ok(a[2] <= b[0] || b[2] <= a[0] || a[3] <= b[1] || b[3] <= a[1])));
});
