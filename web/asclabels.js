/* Ascendancy görünümünün ortak parçası (arayüzsüz; tests/asclabels.test.js): düğüm adlarını çakışmadan yerleştirir ve yazar.
   web/minitree.js (Atölye, Çözümleyici, /build) ve web/tree.js (/agac) kullanır. */
(() => {
  const FONT = (size, big) => `${big ? 600 : 400} ${size}px "Segoe UI", sans-serif`;

  /* Uzun ad iki satıra, ortaya en yakın boşluktan bölünür. */
  function split(text, max = 16) {
    if (text.length <= max || !text.includes(' ')) return [text];
    const gaps = [...text].flatMap((c, i) => (c === ' ' ? [i] : [])), cut = gaps.reduce((a, b) => (Math.abs(b - text.length / 2) < Math.abs(a - text.length / 2) ? b : a));
    return [text.slice(0, cut), text.slice(cut + 1)];
  }

  /* Aynı noktada üst üste duran düğümler (seçenekler) tek yer sayılır: alınan varsa o, yoksa ilki görünür. rows: [{id, x, y, on}] -> [{...row, count}] */
  function stack(rows) {
    const out = [];
    for (const row of rows) {
      const same = out.find(o => Math.hypot(o.x - row.x, o.y - row.y) < 12);
      if (!same) out.push({ ...row, count: 1 });
      else { const count = same.count + 1; if (row.on && !same.on) Object.assign(same, row); same.count = count; }
    }
    // Kilitli seçenekler varken aynı yerdeki kilitsiz düğüm yalnız yer tutucudur (Warband: Introduction ...), sayılmaz.
    for (const o of out) { const locked = rows.filter(r => r.lock && Math.hypot(o.x - r.x, o.y - r.y) < 12).length; if (locked) o.count = locked; }
    return out;
  }

  /* Seçmeli düğüm (oyundaki "Select One"): seçenekleri oyundaki sırayla ve build'in seçtiği. Seçmeli değilse null; seçim bilinmiyorsa picked -1 (tahmin edilmez).
     picks: {düğüm: etki kimliği} (build kodu) · have: alınan düğümler · skills: build'deki skill adları. Dönen: {rows: [{name, lines}], picked, loose}; loose: seçenekler ağaçta ayrı düğüm, oyunda numarası yok. */
  function choice(nodes, id, { picks = {}, have = new Set(), skills = new Set() } = {}) {
    const list = nodes[id]?.variants;
    if (list?.length) {
      const unlocks = effect => [...have].some(n => nodes[n]?.req?.nodes?.includes(effect));      // Lessons in War: açtığı düğümlerden biri alınmışsa seçim bellidir
      const grants = v => v.s.some(line => { const m = /^Grants (?:Skill: )?(.+)$/.exec(line); return m && skills.has(m[1]); });
      const only = test => { const hits = list.filter(test); return hits.length === 1 ? list.indexOf(hits[0]) : -1; };
      return { rows: list.map(v => ({ name: '', lines: v.s })), picked: [v => v.node === picks[id], v => unlocks(v.node), grants].reduce((at, test) => (at >= 0 ? at : only(test)), -1) };
    }
    const kids = Object.keys(nodes).filter(k => nodes[k].parent === id);
    return kids.length ? { rows: kids.map(k => ({ name: nodes[k].n, lines: nodes[k].s })), picked: kids.findIndex(k => have.has(k)), loose: true } : null;
  }
  /* Seçeneğin haritaya sığan kısa adı. */
  const short = row => row.name || (/^Grants (?:Skill|Item): (.+)$/.exec(row.lines[0]) || [])[1] || '';

  /* items: [{x, y, r, text, big, on, sub}] (ekran pikseli). measure(satır, boy, big) -> genişlik. Önce büyükler; sığmayan küçük ad yazılmaz, büyük ad en az çakıştığı yere yazılır, orada da okunmuyorsa atlanır (adı bilgi kutusunda durur). */
  function place(items, measure, w, h, size = 13) {
    const boxes = items.map(i => [i.x - i.r, i.y - i.r, i.x + i.r, i.y + i.r]), out = [];
    const overlap = (a, b) => Math.max(0, Math.min(a[2], b[2]) - Math.max(a[0], b[0])) * Math.max(0, Math.min(a[3], b[3]) - Math.max(a[1], b[1]));
    for (const item of [...items].filter(i => i.text).sort((a, b) => b.big - a.big || (b.on ? 1 : 0) - (a.on ? 1 : 0))) {
      const px = item.big ? size : size - 2, lines = [...split(item.text), ...(item.sub ? split(item.sub, 24) : [])], tw = Math.max(...lines.map(t => measure(t, px, item.big))), th = lines.length * (px + 2), gap = 4;
      // [x, y, hiza]: alt, üst, sağ, sol; yer yoksa çaprazlar ve biraz daha uzağı.
      const near = item.r + gap, far = item.r + gap + 14, mid = item.x - tw / 2, right = item.x + near, left = item.x - near - tw, level = item.y - th / 2;
      const spots = [[mid, item.y + near, 'center'], [mid, item.y - near - th, 'center'], [right, level, 'left'], [left, level, 'right'],
        [right, item.y + item.r * .4, 'left'], [left, item.y + item.r * .4, 'right'], [right, item.y - item.r * .4 - th, 'left'], [left, item.y - item.r * .4 - th, 'right'],
        [mid, item.y + far, 'center'], [mid, item.y - far - th, 'center']];
      let best = null;
      spots.forEach(([x, y, align]) => {
        const box = [x, y, x + tw, y + th], out2 = Math.max(0, 2 - x) + Math.max(0, x + tw - w + 2) + Math.max(0, 2 - y) + Math.max(0, y + th - h + 2);
        const hit = boxes.reduce((sum, b) => sum + overlap(box, b), 0) + out2 * 100;
        if (!best || hit < best.hit) best = { hit, box, align };
      });
      if (best.hit > (item.big ? tw * th * .12 : 0)) continue;
      boxes.push([best.box[0] - 4, best.box[1], best.box[2] + 4, best.box[3]]);
      out.push({ item, lines, px, x: best.align === 'left' ? best.box[0] : best.align === 'right' ? best.box[2] : item.x, y: best.box[1], align: best.align });
    }
    return out;
  }

  function write(ctx, items, w, h, size) {
    ctx.save();
    const measure = (text, px, big) => { ctx.font = FONT(px, big); return ctx.measureText(text).width; };
    ctx.textBaseline = 'top';
    ctx.lineJoin = 'round';
    for (const { item, lines, px, x, y, align } of place(items, measure, w, h, size)) {
      ctx.font = FONT(px, item.big);
      ctx.textAlign = align;
      ctx.lineWidth = 4;
      ctx.strokeStyle = '#0b0907';
      const own = split(item.text).length;
      lines.forEach((text, i) => { ctx.fillStyle = i >= own ? (item.unsure ? '#f0a860' : '#8fe0a4') : item.on ? '#ffdf94' : item.big ? '#d5d0c4' : '#a19b8e'; ctx.strokeText(text, x, y + i * (px + 2)); ctx.fillText(text, x, y + i * (px + 2)); });
    }
    ctx.restore();
  }

  /* Alınan düğümün altın halkası. */
  function ring(ctx, x, y, r) {
    ctx.save();
    ctx.beginPath(); ctx.arc(x, y, r, 0, 7);
    ctx.lineWidth = Math.max(1.5, r * .12); ctx.strokeStyle = '#ffd670'; ctx.shadowColor = '#ffb52e'; ctx.shadowBlur = r * .6; ctx.stroke();
    ctx.restore();
  }

  const api = { split, stack, choice, short, place, write, ring };
  if (typeof module !== 'undefined') module.exports = api; else window.AscLabels = api;
})();
