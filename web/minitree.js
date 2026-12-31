/* Build görüntüleyicideki küçük pasif ağaç haritası (salt okunur): alınan node'lar altın, gerisi soluk. Ascendancy köşede ayrı pencerede; dokununca bütün alanı kaplar ve düğüm adları yazılır (adlar: web/asclabels.js).
   Sürükle: kaydır; tekerlek ya da + / −: yakınlaştır; node'un üzerine gel: adı. Veri /api/tree'den (build.js verir). */
(() => {
  const SIZE = { small: 34, notable: 62, keystone: 84, jewel: 62, classStart: 90, ascStart: 50 };   // ağaç birimiyle yarıçap

  const ART_RADIUS = 1900;   // ağacın ortasındaki sınıf resmi (tree.js ile aynı)

  const FRAME = { notable: 'NotableFrame', keystone: 'KeystoneFrame', jewel: 'JewelFrame', small: 'PSSkillFrame' };
  const ASC_KEY = 'poegems.mtasc';   // ascendancy penceresi açık mı (kapalıysa 'off')

  // Üst katmanın boyaları (route: alınacak yol, over: bütçeyi aşan yol, pick: geçici seçim, drop: kaldırılacak, bad: ulaşılamaz). Renk tek başına kalmasın diye her birinin çizgi deseni ve işareti ayrıdır.
  const MARK = { route: ['#6fc3f5', [], '+'], over: ['#6fc3f5', [3, 5], '!'], pick: ['#b691ea', [2, 3], '✓'], drop: ['#ec7268', [7, 5], '−'], bad: ['#b9bcc2', [1, 4], '×'] };

  // insetPick: ascendancy penceresindeki node'lar da seçilebilir (Build Atölyesi).
  // picks(): { picks: {düğüm: seçilen etki}, skills: build'deki skill adları }; seçmeli Ascendancy düğümünde build'in hangisini seçtiği buradan bulunur.
  // multi: çoklu seçim (yalnız Build Atölyesi): { mode(): '' | 'pick' | 'path', hover(id), path(id), toggle(id), area(ids), count(ids) }. Verilmezse harita eskisi gibi davranır.
  function create(data, cls, asc, { onPick, tooltip, stats, insetPick, multi, picks }) {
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
    const inset = asc ? el('canvas', { className: 'mt-inset', ariaLabel: asc.name, role: 'button', tabIndex: 0, title: _('Büyütmek için dokun') }) : null;
    const tip = el('div', { className: 'mt-tip', hidden: true });
    // Üst katman: imleç gezerken yalnız bu boyanır, ağacın kendisi yeniden çizilmez.
    const upper = multi ? el('canvas', { className: 'mt-over', ariaHidden: 'true' }) : null, upperInset = multi && inset ? el('canvas', { className: 'mt-over mt-inset', ariaHidden: 'true' }) : null;
    let marks = {}, box = null, overFrame = 0;
    let trail = null;   // adımlı yol (yalnız ana sayfa): { stops: [{ id, way }], at, of: düğüm -> durak sırası }
    let taken = new Set(), found = new Set(), lit = new Set(), focus = '', cam = null, whole = false, frame = 0;
    let wide = false;   // ascendancy penceresi haritayı kaplıyor mu
    let held = false;   // kullanıcı yakınlaştırdı/kaydırdıysa görünüm yerinde kalır (seviye değişse de)
    const refit = () => { held = false; cam = null; draw(); };
    let ascOpen = true;
    try { ascOpen = localStorage.getItem(ASC_KEY) !== 'off'; } catch { /* kayıt olmasa da çalışır */ }

    const choiceOf = id => (data.nodes[id]?.a ? AscLabels.choice(data.nodes, id, { have: taken, ...picks?.() }) : null);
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

    const subOf = id => { const c = choiceOf(id); return !c ? '' : c.picked < 0 ? _('seçim bilinmiyor') : c.loose ? '→ ' + c.rows[c.picked].name : `${c.picked + 1}. ${AscLabels.short(c.rows[c.picked])}`.replace(/\. $/, _('. seçenek')); };
    /* Seçeneklerin numaralı listesi (oyundaki pencereyle aynı sıra ve yazı; Türkçe sitede çevirisi altında). */
    const optionList = c => el('ol', { className: 'mt-options' + (c.loose ? ' loose' : '') }, ...c.rows.map((row, i) => {
      const said = el('small', {}), text = row.lines.join('\n');
      if (SITE_LANG !== 'en' && text && !/^Grants /.test(text)) Promise.all(row.lines.map(line => translate(line))).then(all => { const tr = all.map(r => r.tr).join('\n'); if (tr !== text) said.textContent = tr; }, () => {});
      return el('li', { className: i === c.picked ? 'on' : '' }, el('span', { lang: 'en' }, row.name ? el('b', { textContent: row.name + '\n' }) : null, text), i === c.picked ? el('strong', { textContent: '✓ ' + _('Bunu seç') }) : null, said);
    }));
    const choices = el('div', { className: 'mt-choices' });
    const paintChoices = () => {
      const rows = asc ? [...taken].filter(id => inAsc(data.nodes[id])).map(id => [id, choiceOf(id)]).filter(([, c]) => c) : [];
      put(choices, ...(rows.length ? [el('h4', { textContent: _('Ascendancy\'de yapacağın seçimler') }), ...rows.map(([id, c]) => el('section', {}, el('b', { lang: 'en', textContent: nameOf(id) }), c.picked < 0 ? el('p', { textContent: _('Bu build\'de hangisinin seçildiği yazmıyor. Build\'i bu özellikten önce yüklediysen kodunu yeniden yükle.') }) : null, optionList(c)))] : []));
    };

    const nameOf = id => asc?.overrides?.[id]?.n || data.nodes[id].n, iconOf = id => asc?.overrides?.[id]?.i || data.nodes[id].i;
    // Ascendancy penceresinin kadrajı: büyükken üstteki düğmelere, kenarlarda düğüm adlarına yer kalır.
    const ascView = () => {
      if (!wide) return fitTo(inset, ascIds(), 260);
      const [x0, y0, x1, y1] = bounds(ascIds()), top = 44, side = Math.min(70, inset.clientWidth * .11), foot = inset.clientWidth < 480 ? 62 : 44, z = Math.min((inset.clientWidth - side * 2) / (x1 - x0), (inset.clientHeight - top - foot - 74) / (y1 - y0), .42);
      return { x: (x0 + x1) / 2, y: (y0 + y1) / 2 - (top - foot) / 2 / z, z };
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
      const mine = icons === 'all';
      // Önce alınmayan çizgiler, sonra alınanlar (üstte kalsın).
      for (const on of trail ? [false] : [false, true]) {        // adımlı yolun çizgilerini paintTrail çizer
        ctx.strokeStyle = on ? '#e0b860' : mine ? '#75664a' : '#3a3122';
        ctx.lineWidth = on ? Math.max(1.5, 26 * view.z) : Math.max(mine ? 1.2 : .5, 9 * view.z);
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
      // Ascendancy'de üst üste duran seçeneklerden biri çizilir (alınan varsa o).
      const shown = mine ? AscLabels.stack(ascIds().map(id => ({ id, x: data.nodes[id].x, y: data.nodes[id].y, on: has(id), lock: Boolean(data.nodes[id].req) }))).map(row => [row.id, data.nodes[row.id], row.count]) : Object.entries(data.nodes), names = [];
      for (const [id, n, count] of shown) {
        if (!keep(n) || trail?.of.has(id)) continue;
        const [x, y] = at(n.x, n.y);
        if (x < -9 || y < -9 || x > w + 9 || y > h + 9) continue;
        const on = has(id), big = n.t === 'keystone' || n.t === 'notable';
        let r = Math.max(on ? dot : dot * .55, (SIZE[n.t] || SIZE.small) * view.z);
        if (mine) r = Math.max(r, big ? 8 : 4);
        if (mine && wide && n.t !== 'classStart') names.push({ x, y, r: r * 1.1, big: big || n.t === 'ascStart', on, sub: on ? subOf(id) : '', unsure: on && choiceOf(id)?.picked < 0, text: n.t === 'ascStart' ? asc.name : count > 1 && !on ? _('{0} seçenek', count) : nameOf(id) });
        // Arama eşleşmesi: simge/noktadan bağımsız mavi halka (uzaktan da görünür boyda).
        if (found.has(id)) { ctx.beginPath(); ctx.arc(x, y, Math.max(r * 1.3, 4) + 2, 0, 7); ctx.lineWidth = 2; ctx.strokeStyle = '#8fa8ff'; ctx.stroke(); }
        if (lit.has(id)) { ctx.beginPath(); ctx.arc(x, y, Math.max(r * 1.3, big ? 5 : 3) + 2, 0, 7); ctx.lineWidth = 2; ctx.strokeStyle = '#6fd08c'; ctx.stroke(); }
        // Simge: alınan büyük node'lar (notable/keystone) her zoom'da okunur boyda; ascendancy penceresinde bütün node'lar.
        const wantIcon = (big || n.t === 'jewel' || icons === 'all') && n.t !== 'ascStart' && n.t !== 'classStart' && n.t !== 'mastery';
        if (wantIcon && (on || r >= 7 || mine && wide)) {
          r = Math.max(r, on ? (mine && !big ? (wide ? 8 : 6) : mine ? 11 : big ? 9 : 5) : 0);
          const group = n.t === 'keystone' ? 'keystone' : n.t === 'notable' ? 'notable' : 'normal';
          const bright = on || mine;      // ascendancy'de alınmayan da renkli, yalnız soluk: ne olduğu seçilsin
          if (mine && !on) ctx.globalAlpha = .62;
          const drawn = r >= 5 && sprite(ctx, bright ? 'skills' : 'skills-disabled', `${group}${bright ? 'Active' : 'Inactive'}:${mine ? iconOf(id) : n.i}`, x, y, r * 1.75, true);
          ctx.globalAlpha = 1;
          if (drawn) {
            if (mine && on) AscLabels.ring(ctx, x, y, r * 1.12);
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
      if (names.length) AscLabels.write(ctx, names, w, h - (w < 480 ? 44 : 28), w < 480 ? 11 : 14);
      if (mine && !wide) {      // küçük pencerenin ne işe yaradığı kendi üstünde yazar
        ctx.font = '600 12px "Segoe UI", sans-serif'; ctx.textAlign = 'right'; ctx.textBaseline = 'bottom'; ctx.lineWidth = 4; ctx.strokeStyle = '#0b0907'; ctx.fillStyle = '#e0b860';
        ctx.strokeText('⤢ ' + _('Büyüt'), w - 6, h - 5); ctx.fillText('⤢ ' + _('Büyüt'), w - 6, h - 5);
      }
    }
    /* Üst katman: marks = { route, over, pick, drop, bad } (node kümeleri) ve sürüklenen kutu. */
    const links = new Map();
    if (multi) data.edges.forEach(e => { for (const id of [e[0], e[1]]) (links.get(id) || links.set(id, []).get(id)).push(e); });
    function paintOver(node, view, keep, big) {
      const ratio = devicePixelRatio || 1, w = node.clientWidth, h = node.clientHeight;
      if (!w || !h) return;
      if (node.width !== Math.round(w * ratio) || node.height !== Math.round(h * ratio)) { node.width = Math.round(w * ratio); node.height = Math.round(h * ratio); }
      const ctx = node.getContext('2d'), at = (x, y) => [(x - view.x) * view.z + w / 2, (y - view.y) * view.z + h / 2];
      ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
      ctx.clearRect(0, 0, w, h);
      for (const [kind, ids] of Object.entries(marks)) {
        if (!ids?.size) continue;
        const [colour, dash, sign] = MARK[kind], joined = id => ids.has(id) || (kind === 'pick' ? false : kind !== 'drop' && marks.pick?.has(id) || taken.has(id) || id === cls.start || id === asc?.start);
        ctx.strokeStyle = colour;
        ctx.setLineDash(dash);
        ctx.lineWidth = Math.max(2.5, 30 * view.z);
        ctx.beginPath();
        const seen = new Set();
        if (kind !== 'bad') for (const id of ids) for (const e of links.get(id) || []) {
          const [a, b, cx, cy] = e, p = data.nodes[a], q = data.nodes[b];
          if (seen.has(e) || !joined(a) || !joined(b) || !keep(p) || !keep(q)) continue;
          seen.add(e);
          if (cx === undefined) { ctx.moveTo(...at(p.x, p.y)); ctx.lineTo(...at(q.x, q.y)); continue; }
          const from = Math.atan2(p.y - cy, p.x - cx), to = Math.atan2(q.y - cy, q.x - cx), sweep = ((to - from) % (2 * Math.PI) + 3 * Math.PI) % (2 * Math.PI) - Math.PI, [ox, oy] = at(cx, cy), r = Math.hypot(p.x - cx, p.y - cy) * view.z;
          ctx.moveTo(ox + Math.cos(from) * r, oy + Math.sin(from) * r);
          ctx.arc(ox, oy, r, from, from + sweep, sweep < 0);
        }
        ctx.stroke();
        ctx.setLineDash([]);
        const badge = view.z > .035 || big;              // uzaktan bakınca işaretler üst üste biner; o zaman yalnız büyük node'larda
        for (const id of ids) {
          const n = data.nodes[id];
          if (!n || !keep(n)) continue;
          const [x, y] = at(n.x, n.y), r = Math.max((SIZE[n.t] || SIZE.small) * view.z * 1.15, big ? 9 : 4) + 2;
          if (x < -20 || y < -20 || x > w + 20 || y > h + 20) continue;
          ctx.beginPath(); ctx.arc(x, y, r, 0, 7); ctx.lineWidth = 2.5; ctx.strokeStyle = colour; ctx.stroke();
          if (!badge && n.t !== 'notable' && n.t !== 'keystone' && ids.size > 1) continue;
          const bx = x + r * .75, by = y - r * .75;
          ctx.beginPath(); ctx.arc(bx, by, 6.5, 0, 7); ctx.fillStyle = '#0b0907'; ctx.fill(); ctx.lineWidth = 1.5; ctx.stroke();
          ctx.fillStyle = colour; ctx.font = 'bold 11px sans-serif'; ctx.textAlign = 'center'; ctx.textBaseline = 'middle'; ctx.fillText(sign, bx, by + .5);
        }
      }
      if (box && !big) {
        const x = Math.min(box.x0, box.x1), y = Math.min(box.y0, box.y1), bw = Math.abs(box.x1 - box.x0), bh = Math.abs(box.y1 - box.y0);
        ctx.fillStyle = '#b691ea22'; ctx.fillRect(x, y, bw, bh);
        ctx.strokeStyle = '#b691ea'; ctx.lineWidth = 1.5; ctx.setLineDash([5, 4]); ctx.strokeRect(x, y, bw, bh); ctx.setLineDash([]);
        const text = multi.count(box.ids);
        ctx.font = '600 14px sans-serif'; ctx.textAlign = 'left'; ctx.textBaseline = 'middle';
        const tw = ctx.measureText(text).width + 12, tx = Math.max(2, Math.min(w - tw - 2, x)), ty = y > 28 ? y - 26 : y + 4;
        ctx.fillStyle = '#0b0907'; ctx.fillRect(tx, ty, tw, 22); ctx.fillStyle = '#d9c6f5'; ctx.fillText(text, tx + 6, ty + 11);
      }
    }
    function over() {
      overFrame = 0;
      if (!upper || !cam || !canvas.isConnected) return;
      paintOver(upper, cam, inMain, false);
      if (upperInset && ascOpen) {
        Object.assign(upperInset.style, { left: inset.style.left, top: inset.style.top, bottom: inset.style.bottom });
        const ids = ascIds();
        if (ids.length) paintOver(upperInset, ascView(), inAsc, true);
      }
    }
    const drawOver = () => { if (upper) overFrame ||= requestAnimationFrame(over); };
    let ascList = null;
    const ascIds = () => (ascList ||= Object.keys(data.nodes).filter(id => inAsc(data.nodes[id])));
    const inBox = b => {
      const x0 = Math.min(b.x0, b.x1), x1 = Math.max(b.x0, b.x1), y0 = Math.min(b.y0, b.y1), y1 = Math.max(b.y0, b.y1), w = canvas.clientWidth / 2, h = canvas.clientHeight / 2, out = [];
      for (const [id, n] of entries) { if (!inMain(n) || n.t === 'classStart') continue; const x = (n.x - cam.x) * cam.z + w, y = (n.y - cam.y) * cam.z + h; if (x >= x0 && x <= x1 && y >= y0 && y <= y1) out.push(id); }
      return out;
    };
    // Ascendancy penceresi en boş köşeye: alınan node'ları ve ortadaki sınıf resmini olabildiğince az örtsün (sağ üstte düğmeler var).
    function place() {
      if (wide) return void Object.assign(inset.style, { left: '', top: '', bottom: '' });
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
      if (trail) paintTrail();
      if (inset && ascOpen) {
        place();
        if (ascIds().length) paintOn(inset, ascView(), inAsc, 2.5, false, 'all');
        legend.textContent = _('{0} düğüm alındı · parlak: alınan, soluk: alınmayan · özelliği için dokun', [...taken].filter(id => inAsc(data.nodes[id]) && id !== asc.start).length);
      }
      if (upper) over();
    }
    /* Adımlı yol. Durum yalnız renkle anlatılmaz: geçilen ✓ ve düz çizgi, seçili büyük beyaz rozet, sıradaki nabız atan halka, uzaktakiler kesik çizgi ve boş rozet. */
    const pulse = el('i', { className: 'mt-pulse', hidden: true, ariaHidden: 'true' });
    const LOOK = { far: ['#c9a75f', .4, [4, 5]], next: ['#e0b860', 1, []], done: ['#6fd08c', .95, []], now: ['#d9ecff', 1, []] };
    function paintTrail() {
      const ctx = canvas.getContext('2d'), w = canvas.clientWidth, h = canvas.clientHeight, { stops, at, of } = trail;
      const spot = n => [(n.x - cam.x) * cam.z + w / 2, (n.y - cam.y) * cam.z + h / 2];
      const state = i => i < at ? 'done' : i === at ? 'now' : i === at + 1 ? 'next' : 'far';
      const step = id => id === cls.start ? -1 : of.get(id);
      const glow = on => { ctx.shadowColor = '#5aa9ff'; ctx.shadowBlur = on ? 14 : 0; };
      ctx.save();
      for (const kind of ['far', 'next', 'done', 'now']) {
        const [color, alpha, dash] = LOOK[kind];
        ctx.globalAlpha = alpha; ctx.strokeStyle = color; ctx.lineWidth = Math.max(kind === 'now' ? 3 : 2, 26 * cam.z); ctx.setLineDash(dash); glow(kind === 'now');
        ctx.beginPath();
        for (const [a, b, cx, cy] of data.edges) {
          const i = step(a), j = step(b);
          if (i === undefined || j === undefined || state(Math.max(i, j)) !== kind) continue;
          const p = data.nodes[a], q = data.nodes[b];
          ctx.moveTo(...spot(p));
          if (cx === undefined) { ctx.lineTo(...spot(q)); continue; }
          const from = Math.atan2(p.y - cy, p.x - cx), to = Math.atan2(q.y - cy, q.x - cx), sweep = ((to - from) % (2 * Math.PI) + 3 * Math.PI) % (2 * Math.PI) - Math.PI;
          ctx.arc(...spot({ x: cx, y: cy }), Math.hypot(p.x - cx, p.y - cy) * cam.z, from, from + sweep, sweep < 0);
        }
        ctx.stroke(); ctx.setLineDash([]); glow(false);
        for (const [id, i] of of) {
          if (state(i) !== kind) continue;
          const n = data.nodes[id], [x, y] = spot(n), big = n.t === 'notable' || n.t === 'jewel';
          const r = Math.max(big ? 9 : n.attr ? 5 : 3, (SIZE[n.t] || SIZE.small) * cam.z);
          ctx.beginPath();
          if (n.attr) { ctx.moveTo(x, y - r - 1); ctx.lineTo(x + r + 1, y); ctx.lineTo(x, y + r + 1); ctx.lineTo(x - r - 1, y); ctx.closePath(); } else ctx.arc(x, y, r, 0, 7);        // Attribute: turkuaz elmas
          ctx.fillStyle = n.attr ? '#56c9c4' : big ? '#14171c' : color; ctx.fill();
          if (n.attr) { ctx.lineWidth = 1.5; ctx.strokeStyle = '#0b0907'; ctx.stroke(); }
          if (big) {
            sprite(ctx, 'skills', `${n.t === 'notable' ? 'notable' : 'normal'}Active:${n.i}`, x, y, r * 1.75, true);
            sprite(ctx, 'frame', `frame:${FRAME[n.t]}Allocated`, x, y, r * 2.1);
            if (stops[i].id === id) { glow(kind === 'now'); ctx.beginPath(); ctx.arc(x, y, r + 4, 0, 7); ctx.lineWidth = kind === 'now' ? 3.5 : 2; ctx.strokeStyle = kind === 'now' ? '#fff' : color; ctx.stroke(); glow(false); }
          }
          if (id === focus) { ctx.beginPath(); ctx.arc(x, y, r + 7, 0, 7); ctx.lineWidth = 2; ctx.strokeStyle = '#fff'; ctx.stroke(); }
        }
      }
      // Rozetler: önce seçili ve sıradaki yer seçer; çakışan ya da kenardan taşan köşe atlanır.
      const used = [], order = stops.map((s, i) => i).sort((a, b) => Math.abs(a - at - .4) - Math.abs(b - at - .4));
      ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
      pulse.hidden = true;
      for (const i of order) {
        const kind = state(i), [x, y] = spot(data.nodes[stops[i].id]), size = kind === 'now' ? 15 : 11, off = Math.max(9, SIZE.notable * cam.z) + 9;
        if (x < 0 || y < 0 || x > w || y > h) continue;
        if (kind === 'next') { const d = off * 2 + 4; pulse.hidden = false; pulse.style.cssText = `left:${x - d / 2}px;top:${y - d / 2}px;width:${d}px;height:${d}px`; }
        const free = ([bx, by]) => bx > size && by > size && bx < w - size && by < h - size && used.every(([ux, uy, us]) => Math.hypot(ux - bx, uy - by) > us + size + 1);
        const place = [[1, -1], [-1, -1], [1, 1], [-1, 1], [0, -1.5], [1.5, 0], [0, 1.5], [-1.5, 0]].map(([a, b]) => [x + a * off, y + b * off]).find(free);
        if (!place) continue;                         // yer yoksa numara yazılmaz; yakınlaşınca çıkar
        used.push([...place, size]);
        ctx.globalAlpha = kind === 'far' ? .8 : 1;
        ctx.beginPath(); ctx.arc(...place, size, 0, 7);
        ctx.fillStyle = { done: '#6fd08c', now: '#fff', next: '#e0b860', far: '#14171c' }[kind]; ctx.fill();
        ctx.lineWidth = kind === 'now' ? 3 : 1.5; ctx.strokeStyle = { done: '#0b0907', now: '#5aa9ff', next: '#0b0907', far: '#8d7a4f' }[kind]; ctx.stroke();
        ctx.font = `700 ${kind === 'now' ? 17 : 13}px "Segoe UI", sans-serif`; ctx.fillStyle = kind === 'far' ? '#d9c79a' : '#0b0907';
        ctx.fillText(kind === 'done' ? '✓' : i + 1, place[0], place[1] + 1);
      }
      ctx.restore();
    }
    // Kamera seçilen parçaya kayar (hareketi azalt açıksa hemen geçer).
    let flight = 0;
    function glide(stop) {
      if (!canvas.clientWidth) return;
      if (!cam) fit();
      const goal = fitTo(canvas, stop.way, 1500), from = { ...cam }, mine = ++flight, began = performance.now(), time = matchMedia('(prefers-reduced-motion: reduce)').matches ? 1 : 350;
      goal.z = Math.min(goal.z, .16);
      held = true;
      const move = now => {
        if (mine !== flight || !cam || !held) return;
        const k = Math.min(1, Math.max(0, (now - began) / time)), e = k * k * (3 - 2 * k);
        cam = { x: from.x + (goal.x - from.x) * e, y: from.y + (goal.y - from.y) * e, z: from.z * (goal.z / from.z) ** e };
        draw();
        if (k < 1) requestAnimationFrame(move);
      };
      requestAnimationFrame(move);
    }
    const draw = () => { frame ||= requestAnimationFrame(paint); };
    if (art) art.onload = draw;

    const zoom = factor => { flight++; if (cam) { cam.z *= factor; held = true; draw(); } };
    const entries = Object.entries(data.nodes);
    function nodeAt(node, view, keep, event) {
      const box = node.getBoundingClientRect();
      const x = (event.clientX - box.left - box.width / 2) / view.z + view.x, y = (event.clientY - box.top - box.height / 2) / view.z + view.y;
      let best = '', dist = Math.max(90, 12 / view.z);
      for (const [id, n] of entries) {
        const d = keep(n) ? Math.hypot(n.x - x, n.y - y) - (taken.has(id) ? 2 : 0) : Infinity;      // üst üste duranlardan alınan seçilir
        if (d < dist) { best = id; dist = d; }
      }
      return best;
    }
    let spot = null, listen = () => {};
    const showTip = (id, event) => {
      tip.hidden = !id;
      if (!id) return;
      const c = choiceOf(id);
      put(tip, ...tooltip(id, event), ...(c ? [optionList(c)] : []));
      spot = event;
      const box = tip.parentElement.getBoundingClientRect();
      const px = event.clientX - box.left, wide = tip.offsetWidth, right = px + 14 + wide <= box.width - 6;
      // multi: kart sağa sığmazsa imlecin soluna geçer; hedefin ve yolun üstünü örtmez
      tip.style.left = (multi && !right && px - wide - 14 >= 6 ? px - wide - 14 : Math.max(6, Math.min(px + 14, box.width - wide - 6))) + 'px';
      tip.style.top = Math.max(6, event.clientY - box.top - tip.offsetHeight - 10) + 'px';
    };

    let drag = null, last = null;
    /* Çoklu seçim girdileri: Shift = yol, Ctrl/Cmd = geçici seçim, Shift + sürükle = alan. Telefonda aynı işi mod düğmeleri görür. */
    const intent = e => (!multi ? '' : e.shiftKey ? 'path' : e.ctrlKey || e.metaKey ? 'pick' : multi.mode());
    const point = e => { const b = canvas.getBoundingClientRect(); return [e.clientX - b.left, e.clientY - b.top]; };
    const hover = (id, e) => { if (multi) multi.hover(id && intent(e) === 'path' ? id : ''); };
    const press = (id, e) => { const want = intent(e); if (want === 'path') { multi.path(id, e.shiftKey); tip.hidden = true; } else if (want === 'pick') multi.toggle(id); else onPick(id); };
    if (multi) {
      const keys = e => {      // Shift'e imleç dururken basılınca da önizleme gelir, bırakılınca gider
        if (!node.isConnected) { if (joined) { removeEventListener('keydown', keys); removeEventListener('keyup', keys); joined = false; } return; }
        if (e.key === 'Escape' && box) { marks = { ...marks, pick: new Set(box.base) }; box = null; drag = null; drawOver(); return; }
        if (e.key !== 'Shift' || !last || drag || tip.hidden && e.type === 'keydown') return;
        const held2 = { clientX: last.e.clientX, clientY: last.e.clientY, shiftKey: e.type === 'keydown' };
        hover(last.id, held2); showTip(last.id, held2);
      };
      let joined = false;
      listen = () => { if (!joined) { addEventListener('keydown', keys); addEventListener('keyup', keys); joined = true; } };
    }
    canvas.onpointerdown = e => {
      if (multi && e.button) return;
      if (multi && e.shiftKey && cam) { const [x, y] = point(e); box = { x0: x, y0: y, x1: x, y1: y, ids: [], live: false, base: [...(marks.pick || [])] }; tip.hidden = true; e.preventDefault(); }
      drag = { x: e.clientX, y: e.clientY, moved: false }; canvas.setPointerCapture(e.pointerId); };
    canvas.onpointermove = e => {
      if (!cam) return;
      if (drag && box) {
        const [x, y] = point(e);
        box.x1 = x; box.y1 = y;
        drag.moved ||= Math.abs(x - box.x0) + Math.abs(y - box.y0) > 5;
        if (drag.moved) { if (!box.live) { box.live = true; multi.hover(''); } box.ids = inBox(box); marks = { ...marks, pick: new Set([...box.base, ...box.ids]) }; drawOver(); }
        return;
      }
      if (drag) {
        const dx = e.clientX - drag.x, dy = e.clientY - drag.y;
        drag.moved ||= Math.abs(dx) + Math.abs(dy) > 3;
        held ||= drag.moved;
        cam.x -= dx / cam.z; cam.y -= dy / cam.z; drag.x = e.clientX; drag.y = e.clientY;
        tip.hidden = true;
        draw();
        return;
      }
      const id = nodeAt(canvas, cam, inMain, e);
      last = { id, e };
      if (multi) { listen(); hover(id, e); }
      showTip(id, e);
    };
    canvas.onpointerup = e => {
      if (drag && !drag.moved && cam) { const id = nodeAt(canvas, cam, inMain, e); if (id) { if (multi && e.pointerType !== 'mouse') hover(id, e); showTip(id, e); press(id, e); } }
      else if (box?.live) { const ids = box.ids; box = null; multi.area(ids); }
      drag = null; box = null; drawOver();
    };
    canvas.onpointercancel = () => { drag = null; if (box) marks = { ...marks, pick: new Set(box.base) }; box = null; if (multi) multi.hover(''); drawOver(); };
    canvas.onpointerleave = () => { tip.hidden = true; last = null; if (multi && !drag) multi.hover(''); };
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
        const id = ascIds().length ? nodeAt(inset, ascView(), inAsc, e) : '';
        last = { id, e };
        if (multi) { listen(); hover(id, e); }
        showTip(id, e);
      };
      // Küçükken dokunmak yalnız büyütür (düğümler seçilemeyecek kadar sık); seçim büyük görünümde yapılır.
      inset.onclick = e => {
        if (!wide) return widen(true);
        const id = ascIds().length ? nodeAt(inset, ascView(), inAsc, e) : '';
        showTip(id, e);
        if (id && insetPick) press(id, e); else if (id) onPick(id);
      };
      inset.onkeydown = e => { if (!wide && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); widen(true); } };
      inset.onpointerleave = () => { tip.hidden = true; last = null; if (multi) multi.hover(''); };
    }
    new ResizeObserver(() => { if (!held) cam = null; draw(); }).observe(canvas);

    const button = (text, title, onclick) => el('button', { type: 'button', className: 'mini', textContent: text, title, ariaLabel: title, onclick });
    const toggle = el('button', { type: 'button', className: 'mini', textContent: _('Tüm ağacı göster'), title: _('Ağacın tamamını sığdır; tekrar basınca alınan yola dön'), ariaPressed: 'false', onclick: () => {
      whole = !whole; toggle.ariaPressed = String(whole); toggle.classList.toggle('on', whole); refit(); } });
    // Ascendancy penceresini aç/kapat (seçim bu tarayıcıda hatırlanır).
    const ascBtn = inset ? el('button', { type: 'button', className: 'mini' + (ascOpen ? ' on' : ''), textContent: asc.name, ariaPressed: String(ascOpen),
      title: _('Ascendancy penceresini aç/kapat'), onclick: () => {
        ascOpen = !ascOpen; inset.hidden = !ascOpen; if (upperInset) upperInset.hidden = !ascOpen; ascBtn.ariaPressed = String(ascOpen); ascBtn.classList.toggle('on', ascOpen);
        try { localStorage.setItem(ASC_KEY, ascOpen ? 'on' : 'off'); } catch { /* yok say */ }
        tip.hidden = true; draw();
      } }) : null;
    const legend = el('div', { className: 'mt-legend', hidden: true });
    const wideBtn = inset ? el('button', { type: 'button', className: 'mini', textContent: '← ' + _('Ana ağaç'), onclick: () => widen(false) }) : null;
    function widen(on) {
      wide = on;
      if (on && !ascOpen) ascBtn.click();
      for (const c of [inset, upperInset]) c?.classList.toggle('wide', on);
      node.classList.toggle('mt-asc', on);
      legend.hidden = !on;
      inset.title = on ? '' : _('Büyütmek için dokun');
      wideBtn.hidden = !on;
      tip.hidden = true;
      draw();
    }
    if (inset) inset.hidden = !ascOpen;
    if (upperInset) upperInset.hidden = !ascOpen;
    // Tam ekran: tarayıcının tam ekranı; desteklemeyen cihazlarda (ör. iPhone) sayfayı kaplayan pencere. Esc kapatır.
    const fullBtn = el('button', { type: 'button', className: 'mini', textContent: '⛶', title: _('Tam ekran'), ariaLabel: _('Tam ekran'), ariaPressed: 'false' });
    const isBig = () => document.fullscreenElement === node || node.classList.contains('big');
    const sync = () => { const big = isBig(); fullBtn.ariaPressed = String(big); fullBtn.classList.toggle('on', big); fullBtn.title = fullBtn.ariaLabel = big ? _('Tam ekrandan çık') : _('Tam ekran'); refit(); };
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
        else if (inset) widen(true);
        onPick(id);
        draw();
      },
      onFound: ids => { found = new Set(ids); if (!ids.length) focus = ''; draw(); },
    });
    const node = el('div', { className: 'mt' }, canvas, ...(upper ? [upper] : []), inset, ...(upperInset ? [upperInset] : []), el('div', { className: 'mt-find' }, input, search.node),
      el('div', { className: 'mt-tools' }, ...(ascBtn ? [ascBtn, wideBtn] : []), fullBtn, button('+', _('Yakınlaştır'), () => zoom(1.3)), button('−', _('Uzaklaştır'), () => zoom(1 / 1.3)), toggle), legend, tip);
    if (inset) widen(false);

    return {
      node,
      choices,
      set(ids) { taken = new Set(ids); paintChoices(); if (!held) cam = null; draw(); },
      // Üst katmanın işaretleri (yalnız multi ile): { route, over, pick, drop, bad } her biri kimlik listesi. Ağaç yeniden çizilmez.
      overlay(next) { marks = Object.fromEntries(Object.entries(next).filter(([k]) => MARK[k]).map(([k, ids]) => [k, new Set(ids)])); drawOver(); },
      // Açık bilgi kutusunun içini yenile (hasar tahmini sonradan gelir); kapalıysa bir şey yapmaz.
      retip(id) { if (last?.id === id && !tip.hidden) showTip(id, spot); },
      // Adımlı yol: stops sırayla gidilecek duraklar (way: oraya giden düğümler), at: seçili durak. move: kamera o parçaya gider.
      route(stops, at, move) {
        trail = { stops, at, of: new Map(stops.flatMap((s, i) => s.way.map(id => [id, i]))) };
        focus = '';
        if (!pulse.isConnected) canvas.after(pulse);
        if (move) { whole = false; toggle.ariaPressed = 'false'; toggle.classList.remove('on'); glide(stops[at]); }
        draw();
      },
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
