/* Build görüntüleyicideki küçük pasif ağaç haritası (salt okunur): alınan node'lar altın, gerisi soluk. Ascendancy sol altta ayrı pencerede.
   Sürükle: kaydır; + / − (ya da Ctrl + tekerlek): yakınlaştır; node'un üzerine gel: adı. Veri /api/tree'den (build.js verir). */
(() => {
  const SIZE = { small: 34, notable: 62, keystone: 84, jewel: 62, classStart: 90, ascStart: 50 };   // ağaç birimiyle yarıçap

  const ART_RADIUS = 1900;   // ağacın ortasındaki sınıf resmi (tree.js ile aynı)

  function create(data, cls, asc, { onPick, tooltip }) {
    const art = cls.art ? Object.assign(new Image(), { src: `/tree/${cls.art.file}` }) : null;
    const canvas = el('canvas', { className: 'mt-canvas', ariaLabel: _('Pasif ağaç haritası'), role: 'img' });
    const inset = asc ? el('canvas', { className: 'mt-inset', ariaLabel: asc.name, role: 'img', title: asc.name }) : null;
    const tip = el('div', { className: 'mt-tip', hidden: true });
    let taken = new Set(), focus = '', cam = null, whole = false, frame = 0;

    const inMain = n => !n.a && n.t !== 'mastery';
    const inAsc = n => asc && n.a === asc.id && n.t !== 'mastery';
    const bounds = ids => {
      const xs = ids.map(id => data.nodes[id].x), ys = ids.map(id => data.nodes[id].y);
      return [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)];
    };
    const fitTo = (node, ids, pad) => {
      const [x0, y0, x1, y1] = bounds(ids);
      return { x: (x0 + x1) / 2, y: (y0 + y1) / 2, z: Math.min(node.clientWidth / (x1 - x0 + pad), node.clientHeight / (y1 - y0 + pad)) };
    };
    const fit = () => {
      const all = Object.keys(data.nodes).filter(id => inMain(data.nodes[id]));
      const mine = [cls.start, ...[...taken].filter(id => inMain(data.nodes[id]))];
      // Build görünümünde ortadaki sınıf resmi de kadrajda kalsın.
      const ids = whole || mine.length < 2 ? all : mine, [x0, y0, x1, y1] = bounds(ids), pad = whole ? 600 : 900;
      const left = Math.min(x0, -ART_RADIUS), top = Math.min(y0, -ART_RADIUS), right = Math.max(x1, ART_RADIUS), bottom = Math.max(y1, ART_RADIUS);
      cam = { x: (left + right) / 2, y: (top + bottom) / 2, z: Math.min(canvas.clientWidth / (right - left + pad), canvas.clientHeight / (bottom - top + pad)) };
    };

    function paintOn(node, view, keep, dot, centre = false) {
      const ratio = devicePixelRatio || 1, w = node.clientWidth, h = node.clientHeight;
      if (!w || !h) return;
      node.width = Math.round(w * ratio);
      node.height = Math.round(h * ratio);
      const ctx = node.getContext('2d');
      ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
      const at = (x, y) => [(x - view.x) * view.z + w / 2, (y - view.y) * view.z + h / 2];
      const start = new Set([cls.start, asc?.start].filter(Boolean));
      const has = id => taken.has(id) || start.has(id);
      if (centre && art?.complete && art.naturalWidth) {
        const [x, y] = at(0, 0), radius = ART_RADIUS * view.z;
        ctx.save();
        ctx.beginPath();
        ctx.arc(x, y, radius, 0, 7);
        ctx.clip();
        ctx.globalAlpha = .9;
        ctx.drawImage(art, ...cls.art.rect, x - radius, y - radius, radius * 2, radius * 2);
        ctx.restore();
      }
      // Önce alınmayan çizgiler, sonra alınanlar (üstte kalsın).
      for (const on of [false, true]) {
        ctx.strokeStyle = on ? '#e0b860' : '#3a3122';
        ctx.lineWidth = on ? Math.max(1.5, 26 * view.z) : Math.max(.5, 9 * view.z);
        ctx.beginPath();
        for (const [a, b, cx, cy] of data.edges) {
          const p = data.nodes[a], q = data.nodes[b];
          if (!p || !q || !keep(p) || !keep(q) || (has(a) && has(b)) !== on) continue;
          if (cx === undefined) { ctx.moveTo(...at(p.x, p.y)); ctx.lineTo(...at(q.x, q.y)); continue; }
          const from = Math.atan2(p.y - cy, p.x - cx), to = Math.atan2(q.y - cy, q.x - cx);
          const sweep = ((to - from) % (2 * Math.PI) + 3 * Math.PI) % (2 * Math.PI) - Math.PI;
          const [ox, oy] = at(cx, cy), r = Math.hypot(p.x - cx, p.y - cy) * view.z;
          ctx.moveTo(ox + Math.cos(from) * r, oy + Math.sin(from) * r);
          ctx.arc(ox, oy, r, from, from + sweep, sweep < 0);
        }
        ctx.stroke();
      }
      for (const [id, n] of Object.entries(data.nodes)) {
        if (!keep(n)) continue;
        const [x, y] = at(n.x, n.y);
        if (x < -9 || y < -9 || x > w + 9 || y > h + 9) continue;
        const on = has(id), big = n.t === 'keystone' || n.t === 'notable';
        const r = Math.max(on ? dot : dot * .55, (SIZE[n.t] || SIZE.small) * view.z);
        ctx.beginPath();
        ctx.arc(x, y, r, 0, 7);
        ctx.fillStyle = on ? (n.t === 'keystone' ? '#fff0c0' : '#f0d490') : big ? '#4a3c25' : '#2b2317';
        ctx.fill();
        if (on && big) { ctx.lineWidth = 1; ctx.strokeStyle = '#7a5c22'; ctx.stroke(); }
        if (id === focus) { ctx.beginPath(); ctx.arc(x, y, r + 6, 0, 7); ctx.lineWidth = 2.5; ctx.strokeStyle = '#fff'; ctx.stroke(); }
      }
    }
    // Ascendancy penceresi en boş köşeye: alınan node'ları ve ortadaki sınıf resmini olabildiğince az örtsün (sağ üstte düğmeler var).
    function place() {
      const w = canvas.clientWidth, h = canvas.clientHeight, size = inset.offsetWidth || 160, pad = 8;
      const points = [...taken].filter(id => inMain(data.nodes[id])).map(id => data.nodes[id]);
      const at = (x, y) => [(x - cam.x) * cam.z + w / 2, (y - cam.y) * cam.z + h / 2];
      const [ax, ay] = at(0, 0), radius = ART_RADIUS * cam.z;
      const score = ([x, y]) => {
        const hidden = points.filter(n => { const [px, py] = at(n.x, n.y); return px >= x && px <= x + size && py >= y && py <= y + size; }).length;
        const overArt = Math.hypot(Math.max(x - ax, 0, ax - x - size), Math.max(y - ay, 0, ay - y - size)) < radius * .8;
        return hidden + (overArt ? 25 : 0);
      };
      const corners = [[pad, h - size - pad], [w - size - pad, h - size - pad], [pad, pad], [w - size - pad, 44]];
      const [x, y] = corners.reduce((best, c) => score(c) < score(best) ? c : best);
      Object.assign(inset.style, { left: x + 'px', top: y + 'px', bottom: 'auto' });
    }
    function paint() {
      frame = 0;
      if (!canvas.isConnected || !canvas.clientWidth) return;
      if (!cam) fit();
      paintOn(canvas, cam, inMain, 2, true);
      if (inset) {
        place();
        const ids = Object.keys(data.nodes).filter(id => inAsc(data.nodes[id]));
        if (ids.length) paintOn(inset, fitTo(inset, ids, 500), inAsc, 2.5);
      }
    }
    const draw = () => { frame ||= requestAnimationFrame(paint); };
    if (art) art.onload = draw;

    const zoom = factor => { if (cam) { cam.z *= factor; draw(); } };
    function nodeAt(node, view, keep, event) {
      const box = node.getBoundingClientRect();
      const x = (event.clientX - box.left - box.width / 2) / view.z + view.x, y = (event.clientY - box.top - box.height / 2) / view.z + view.y;
      let best = '', dist = Math.max(90, 9 / view.z);
      for (const [id, n] of Object.entries(data.nodes)) {
        const d = keep(n) ? Math.hypot(n.x - x, n.y - y) : Infinity;
        if (d < dist) { best = id; dist = d; }
      }
      return best;
    }
    const showTip = (id, event) => {
      tip.hidden = !id;
      if (!id) return;
      put(tip, ...tooltip(id));
      const box = tip.parentElement.getBoundingClientRect();
      tip.style.left = Math.min(event.clientX - box.left + 14, box.width - tip.offsetWidth - 6) + 'px';
      tip.style.top = Math.max(6, event.clientY - box.top - tip.offsetHeight - 10) + 'px';
    };

    let drag = null;
    canvas.onpointerdown = e => { drag = { x: e.clientX, y: e.clientY, moved: false }; canvas.setPointerCapture(e.pointerId); };
    canvas.onpointermove = e => {
      if (!cam) return;
      if (drag) {
        const dx = e.clientX - drag.x, dy = e.clientY - drag.y;
        drag.moved ||= Math.abs(dx) + Math.abs(dy) > 3;
        cam.x -= dx / cam.z; cam.y -= dy / cam.z; drag.x = e.clientX; drag.y = e.clientY;
        tip.hidden = true;
        draw();
        return;
      }
      showTip(nodeAt(canvas, cam, inMain, e), e);
    };
    canvas.onpointerup = e => {
      if (drag && !drag.moved && cam) { const id = nodeAt(canvas, cam, inMain, e); if (id) { showTip(id, e); onPick(id); } }
      drag = null;
    };
    canvas.onpointercancel = () => { drag = null; };
    canvas.onpointerleave = () => { tip.hidden = true; };
    canvas.addEventListener('wheel', e => { if (e.ctrlKey) { e.preventDefault(); zoom(e.deltaY < 0 ? 1.2 : 1 / 1.2); } }, { passive: false });
    if (inset) {
      inset.onpointermove = e => {
        const ids = Object.keys(data.nodes).filter(id => inAsc(data.nodes[id]));
        showTip(ids.length ? nodeAt(inset, fitTo(inset, ids, 500), inAsc, e) : '', e);
      };
      inset.onpointerleave = () => { tip.hidden = true; };
    }
    new ResizeObserver(() => { cam = null; draw(); }).observe(canvas);

    const button = (text, title, onclick) => el('button', { type: 'button', className: 'mini', textContent: text, title, ariaLabel: title, onclick });
    const toggle = el('button', { type: 'button', className: 'mini', textContent: _('Tüm ağaç'), ariaPressed: 'false', onclick: () => {
      whole = !whole; toggle.ariaPressed = String(whole); toggle.classList.toggle('on', whole); cam = null; draw(); } });
    const node = el('div', { className: 'mt' }, canvas, inset,
      el('div', { className: 'mt-tools' }, button('+', _('Yakınlaştır'), () => zoom(1.3)), button('−', _('Uzaklaştır'), () => zoom(1 / 1.3)), toggle), tip);

    return {
      node,
      set(ids) { taken = new Set(ids); cam = null; draw(); },
      // Listedeki bir node'un üzerine gelince haritada işaretle; görünmüyorsa oraya kaydır.
      mark(id) {
        focus = id || '';
        const n = data.nodes[focus];
        if (n && cam && inMain(n)) {
          const x = (n.x - cam.x) * cam.z, y = (n.y - cam.y) * cam.z;
          if (Math.abs(x) > canvas.clientWidth / 2 - 20 || Math.abs(y) > canvas.clientHeight / 2 - 20) { cam.x = n.x; cam.y = n.y; }
        }
        draw();
      },
    };
  }

  window.MiniTree = { create };
})();
