/* Build görüntüleyicideki küçük pasif ağaç haritası (salt okunur): alınan node'lar altın, gerisi soluk. Ascendancy sol altta ayrı pencerede.
   Sürükle: kaydır; tekerlek ya da + / −: yakınlaştır; node'un üzerine gel: adı. Veri /api/tree'den (build.js verir). */
(() => {
  const SIZE = { small: 34, notable: 62, keystone: 84, jewel: 62, classStart: 90, ascStart: 50 };   // ağaç birimiyle yarıçap

  const ART_RADIUS = 1900;   // ağacın ortasındaki sınıf resmi (tree.js ile aynı)

  const FRAME = { notable: 'NotableFrame', keystone: 'KeystoneFrame', jewel: 'JewelFrame', small: 'PSSkillFrame' };
  const ASC_KEY = 'poegems.mtasc';   // ascendancy penceresi açık mı (kapalıysa 'off')

  // insetPick: ascendancy penceresindeki node'lar da seçilebilir (Build Atölyesi).
  function create(data, cls, asc, { onPick, tooltip, stats, insetPick }) {
    const art = cls.art ? Object.assign(new Image(), { src: `/tree/${cls.art.file}` }) : null;
    // Ağaçtaki gibi gerçek simgeler: ağacın sprite sayfaları (alınan: renkli, alınmayan: soluk) ve çerçeveler.
    const sheets = {};
    for (const name of ['skills', 'skills-disabled', 'frame']) sheets[name] = Object.assign(new Image(), { onload: () => draw(), src: `/tree/${name}.webp` });
    const sprite = (ctx, sheet, key, x, y, size, circle) => {
      const image = sheets[sheet], rect = data.sprites?.[sheet]?.[key];
      if (!rect || !image.complete || !image.naturalWidth) return false;
      if (circle) { ctx.save(); ctx.beginPath(); ctx.arc(x, y, size / 2, 0, 7); ctx.clip(); }
      ctx.drawImage(image, ...rect, x - size / 2, y - size / 2, size, size);
      if (circle) ctx.restore();
      return true;
    };
    const canvas = el('canvas', { className: 'mt-canvas', ariaLabel: _('Pasif ağaç haritası'), role: 'img' });
    const inset = asc ? el('canvas', { className: 'mt-inset', ariaLabel: asc.name, role: 'img', title: asc.name }) : null;
    const tip = el('div', { className: 'mt-tip', hidden: true });
    let taken = new Set(), found = new Set(), lit = new Set(), focus = '', cam = null, whole = false, frame = 0;
    let held = false;   // kullanıcı yakınlaştırdı/kaydırdıysa görünüm yerinde kalır (seviye değişse de)
    const refit = () => { held = false; cam = null; draw(); };
    let ascOpen = true;
    try { ascOpen = localStorage.getItem(ASC_KEY) !== 'off'; } catch { /* kayıt olmasa da çalışır */ }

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

    function paintOn(node, view, keep, dot, centre = false, icons = 'big') {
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
        let r = Math.max(on ? dot : dot * .55, (SIZE[n.t] || SIZE.small) * view.z);
        // Arama eşleşmesi: simge/noktadan bağımsız mavi halka (uzaktan da görünür boyda).
        if (found.has(id)) { ctx.beginPath(); ctx.arc(x, y, Math.max(r * 1.3, 4) + 2, 0, 7); ctx.lineWidth = 2; ctx.strokeStyle = '#8fa8ff'; ctx.stroke(); }
        if (lit.has(id)) { ctx.beginPath(); ctx.arc(x, y, Math.max(r * 1.3, big ? 5 : 3) + 2, 0, 7); ctx.lineWidth = 2; ctx.strokeStyle = '#6fd08c'; ctx.stroke(); }
        // Simge: alınan büyük node'lar (notable/keystone) her zoom'da okunur boyda; ascendancy penceresinde bütün node'lar.
        const wantIcon = (big || n.t === 'jewel' || icons === 'all') && n.t !== 'ascStart' && n.t !== 'classStart' && n.t !== 'mastery';
        if (wantIcon && (on || r >= 7)) {
          r = Math.max(r, on ? (icons === 'all' ? 11 : big ? 9 : 5) : 0);
          const group = n.t === 'keystone' ? 'keystone' : n.t === 'notable' ? 'notable' : 'normal';
          if (r >= 5 && sprite(ctx, on ? 'skills' : 'skills-disabled', `${group}${on ? 'Active' : 'Inactive'}:${n.i}`, x, y, r * 1.75, true)) {
            sprite(ctx, 'frame', `frame:${FRAME[n.t] || FRAME.small}${on ? 'Allocated' : 'Unallocated'}`, x, y, r * 2.1);
            if (id === focus) { ctx.beginPath(); ctx.arc(x, y, r + 6, 0, 7); ctx.lineWidth = 2.5; ctx.strokeStyle = '#fff'; ctx.stroke(); }
            continue;
          }
        }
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
      if (inset && ascOpen) {
        place();
        const ids = Object.keys(data.nodes).filter(id => inAsc(data.nodes[id]));
        if (ids.length) paintOn(inset, fitTo(inset, ids, 500), inAsc, 2.5, false, 'all');
      }
    }
    const draw = () => { frame ||= requestAnimationFrame(paint); };
    if (art) art.onload = draw;

    const zoom = factor => { if (cam) { cam.z *= factor; held = true; draw(); } };
    function nodeAt(node, view, keep, event) {
      const box = node.getBoundingClientRect();
      const x = (event.clientX - box.left - box.width / 2) / view.z + view.x, y = (event.clientY - box.top - box.height / 2) / view.z + view.y;
      let best = '', dist = Math.max(90, 12 / view.z);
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
        held ||= drag.moved;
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
    // Tekerlek (Ctrl gerekmez): imlecin altındaki nokta sabit kalacak biçimde yakınlaştır/uzaklaştır.
    canvas.addEventListener('wheel', e => {
      e.preventDefault();
      if (!cam) return;
      const box = canvas.getBoundingClientRect(), px = e.clientX - box.left - box.width / 2, py = e.clientY - box.top - box.height / 2;
      const wx = cam.x + px / cam.z, wy = cam.y + py / cam.z;
      cam.z = Math.min(1.5, Math.max(0.008, cam.z * (e.deltaY < 0 ? 1.18 : 1 / 1.18)));
      cam.x = wx - px / cam.z; cam.y = wy - py / cam.z;
      held = true;
      tip.hidden = true;
      draw();
    }, { passive: false });
    if (inset) {
      inset.onpointermove = e => {
        const ids = Object.keys(data.nodes).filter(id => inAsc(data.nodes[id]));
        showTip(ids.length ? nodeAt(inset, fitTo(inset, ids, 500), inAsc, e) : '', e);
      };
      if (insetPick) inset.onclick = e => {
        const ids = Object.keys(data.nodes).filter(id => inAsc(data.nodes[id])), id = ids.length ? nodeAt(inset, fitTo(inset, ids, 500), inAsc, e) : '';
        if (id) onPick(id);
      };
      inset.onpointerleave = () => { tip.hidden = true; };
    }
    new ResizeObserver(() => { if (!held) cam = null; draw(); }).observe(canvas);

    const button = (text, title, onclick) => el('button', { type: 'button', className: 'mini', textContent: text, title, ariaLabel: title, onclick });
    const toggle = el('button', { type: 'button', className: 'mini', textContent: _('Tüm ağaç'), ariaPressed: 'false', onclick: () => {
      whole = !whole; toggle.ariaPressed = String(whole); toggle.classList.toggle('on', whole); refit(); } });
    // Ascendancy penceresini aç/kapat (seçim bu tarayıcıda hatırlanır).
    const ascBtn = inset ? el('button', { type: 'button', className: 'mini' + (ascOpen ? ' on' : ''), textContent: asc.name, ariaPressed: String(ascOpen),
      title: _('Ascendancy penceresini aç/kapat'), onclick: () => {
        ascOpen = !ascOpen; inset.hidden = !ascOpen; ascBtn.ariaPressed = String(ascOpen); ascBtn.classList.toggle('on', ascOpen);
        try { localStorage.setItem(ASC_KEY, ascOpen ? 'on' : 'off'); } catch { /* yok say */ }
        tip.hidden = true; draw();
      } }) : null;
    if (inset) inset.hidden = !ascOpen;
    // Büyük ekran: tarayıcının tam ekranı; desteklemeyen cihazlarda (ör. iPhone) sayfayı kaplayan pencere. Esc kapatır.
    const fullBtn = el('button', { type: 'button', className: 'mini', textContent: '⛶', title: _('Büyük ekran'), ariaLabel: _('Büyük ekran'), ariaPressed: 'false' });
    const isBig = () => document.fullscreenElement === node || node.classList.contains('big');
    const sync = () => { const big = isBig(); fullBtn.ariaPressed = String(big); fullBtn.classList.toggle('on', big); fullBtn.title = fullBtn.ariaLabel = big ? _('Büyük ekrandan çık') : _('Büyük ekran'); refit(); };
    const leave = () => { if (document.fullscreenElement === node) document.exitFullscreen?.(); node.classList.remove('big'); document.body.classList.remove('mt-lock'); sync(); };
    fullBtn.onclick = () => {
      if (isBig()) return leave();
      const fallback = () => { node.classList.add('big'); document.body.classList.add('mt-lock'); sync(); };
      if (node.requestFullscreen) node.requestFullscreen().then(sync, fallback); else fallback();
    };
    document.addEventListener('fullscreenchange', () => { if (node.isConnected) sync(); });
    document.addEventListener('keydown', e => { if (e.key === 'Escape' && node.classList.contains('big')) leave(); });
    // Arama: ana ağaç ve seçili ascendancy'nin node'ları.
    const input = el('input', { type: 'search', className: 'box mt-search', placeholder: _('Node adı ya da stat ara…'), ariaLabel: _('Node adı ya da stat ara…'), autocomplete: 'off' });
    const search = TreeSearch.attach(input, {
      rows: () => Object.entries(data.nodes).filter(([, n]) => (inMain(n) || inAsc(n)) && !['classStart', 'ascStart'].includes(n.t))
        .map(([id, n]) => ({ id, name: n.n, kind: n.t, lines: stats(id) })),
      taken: id => taken.has(id),
      onPick: id => {
        const n = data.nodes[id];
        focus = id;
        if (cam && inMain(n)) { cam.x = n.x; cam.y = n.y; cam.z = Math.max(cam.z, 0.09); held = true; }
        else if (inset && !ascOpen) ascBtn.click();
        onPick(id);
        draw();
      },
      onFound: ids => { found = new Set(ids); if (!ids.length) focus = ''; draw(); },
    });
    const node = el('div', { className: 'mt' }, canvas, inset, el('div', { className: 'mt-find' }, input, search.node),
      el('div', { className: 'mt-tools' }, ...(ascBtn ? [ascBtn] : []), fullBtn, button('+', _('Yakınlaştır'), () => zoom(1.3)), button('−', _('Uzaklaştır'), () => zoom(1 / 1.3)), toggle), tip);

    return {
      node,
      set(ids) { taken = new Set(ids); if (!held) cam = null; draw(); },
      // Bir mekaniğe değen node'lar: yeşil halka.
      highlight(ids) { lit = new Set(ids); draw(); },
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
