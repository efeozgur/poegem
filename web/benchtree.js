/* Atölyenin pasif ağacında rota önizleme, çoklu seçim ve toplu kaldırma. Yol ve puan web/treepick.js'ten, etki sunucudan gelir (POST /api/bench, op: damagenodes; scaling.py): burada hasar kuralı yoktur.
   Geçici seçim (picked) ve plan build'in parçası DEĞİLDİR: kaydedilmez, paylaşılmaz, puan sayılmaz. Build yalnız commit() ile, tek bir geri alma adımında değişir. */
(() => {
  const signed = v => { const n = String(Math.round(Math.abs(v) * 10) / 10), s = v > 0 ? '+' : v < 0 ? '−' : ''; return SITE_LANG === 'en' ? `${s}${n}%` : `${s}%${n}`; };
  const span = h => (h ? String(Math.round(h[1] * 10) / 10) : '?');
  const WAIT = 160, KEEP = 60;

  /* ctx: { build, payload, clean, post, tree, graph, change, button, note, fold, nodeLine, nodeIcon, game, MAX, repaint } */
  function create(ctx) {
    const picked = new Set();
    let mode = '', plan = null, hover = '', map = null, model = null, from = null, who = null, box = null, spent = null, bar = null, mini = null, stats = null;
    const effects = new Map();
    let running = false, queued = null, timer = 0;

    const name = id => ctx.tree().nodes[id]?.n || id;
    // Alınanlar değişmedikçe aynı model kullanılır: imleç gezerken yol yeniden aranmaz.
    function current() {
      const build = ctx.build(), tree = ctx.tree(), cls = tree.classes.find(c => c.name === build.char.cls);
      if (!cls) return null;
      const key = [cls.name, build.char.asc, build.nodes.join(), JSON.stringify(build.extra?.sets || '')].join('|');
      if (from !== key) { model = TreePick.make({ data: tree, graph: ctx.graph(), cls, asc: cls.asc.find(a => a.id === build.char.asc) || null, nodes: build.nodes, sets: build.extra?.sets }); from = key; }
      return model;
    }
    const limit = () => ctx.build().char.points;
    const WHY = r => ({ owned: _('Zaten alınmış.'), start: _('Başlangıç noktası ve mastery alınamaz.'), asc: _('Başka bir Ascendancy\'ye ait ya da Ascendancy seçilmemiş.'), locked: _('Kilitli: önce şunu al: {0}.', (r.needs || []).map(name).join(', ')),
      set: _('Yolu yalnız silah setine bağlı pasiflerden geçiyor. Ortak bir pasif onlara dayanamaz; önce oraya ortak bir yol gerekir.'), choice: _('Aynı seçimden yalnız biri alınabilir.'), far: _('Buraya ulaşan geçerli bir yol yok.') })[r.why] || '';

    /* ---------- etki (sunucu) ---------- */
    const effectKey = (after, deep) => (deep ? 'd' : 'q') + '|' + JSON.stringify(ctx.payload(ctx.clean({ ...ctx.build(), nodes: after })));
    // Bir seferde bir istek gider; bu arada başka node'a geçildiyse yalnız sonuncusu sorulur.
    function effect(after, deep, done) {
      if (!after) return null;
      const key = effectKey(after, deep), got = effects.get(key);
      if (got) return got;
      queued = { key, deep, done, body: { op: 'damagenodes', lang: SITE_LANG, deep, before: ctx.payload(), after: ctx.payload(ctx.clean({ ...ctx.build(), nodes: after })) } };
      clearTimeout(timer);
      timer = setTimeout(run, WAIT);
      return null;
    }
    async function run() {
      if (running || !queued) return;
      const job = queued;
      queued = null; running = true;
      let answer;
      try { answer = await ctx.post(job.body); } catch { answer = { failed: true }; }
      running = false;
      if (!answer.failed) { if (effects.size > KEEP) effects.delete(effects.keys().next().value); effects.set(job.key, answer); }
      job.done(answer);
      if (queued) run();
    }

    /* ---------- parçalar ---------- */
    const linesOf = ids => ids.flatMap(id => stats(id).flatMap(s => String(s).split('\n')).filter(Boolean));
    const costText = b => [b.cost || !b.asc ? _p(b.cost, '{0} pasif puanı') : '', b.asc ? _p(b.asc, '{0} Ascendancy puanı') : ''].filter(Boolean).join(' + ');
    function money(b) {
      const out = [el('p', { className: 'tp-cost' }, el('b', { textContent: _('Maliyet: {0}', costText(b)) }))];
      if (b.cost && !b.known) out.push(ctx.note(_('Pasif puanını yazmadığın için kalan bilinmiyor.')));
      else if (b.over) out.push(el('p', { className: 'tp-over', textContent: '! ' + _('Bütçeyi {0} puan aşıyor. Uygulanmaz.', b.over) }));
      else if (b.cost) out.push(ctx.note(_('Alırsan kalan: {0} puan', b.rest)));
      return out;
    }
    const rowText = r => (r.times > 1 ? el('span', { className: 'tp-times', textContent: `×${r.times}` }) : null);
    const lineRow = r => el('li', {}, ctx.nodeLine(r.text), rowText(r));
    const GROUPS = () => [['hit', _('Ana skill\'in vuruşunu değiştirir'), 'ok'], ['reach', _('Ana skill\'e işler, tek vuruşu büyütmez (hız, alan, mermi...)'), 'info'], ['cond', _('Koşullu: yalnız şartı sağlanınca, sayıya katılmadı'), 'warn'], ['no', _('Ana skill\'e işlemiyor'), 'mute'], ['open', _('İşleyip işlemediği doğrulanamadı'), 'mute'],
      ['defence', _('Savunma'), 'info'], ['resource', _('Kaynak'), 'info'], ['other', _('Yardımcı ve diğer'), 'mute']];
    const groupOf = x => (x.kind !== 'damage' ? (['defence', 'resource'].includes(x.kind) ? x.kind : 'other') : x.state === 'yes' ? (x.hit ? 'hit' : 'reach') : x.state === 'no' ? 'no' : x.state === 'open' ? 'open' : 'cond');
    // Satırlar: sunucu cevaplayana dek düz toplam; sonra ne işe yaradıklarına göre ayrı.
    function lines(ids, got, short = 0) {
      const all = linesOf(ids);
      if (!all.length) return [ctx.note(_('Bu düğümlerin stat satırı yok.'))];
      if (!got?.lines || !got.main) {
        const rows = TreePick.sum(all), cut = short ? rows.slice(0, short) : rows;
        return [el('ul', { className: 'tp-lines' }, ...cut.map(lineRow)), rows.length > cut.length ? ctx.note(_('ve {0} satır daha', rows.length - cut.length)) : null];
      }
      const kinds = new Map(got.lines.map(x => [x.line, x])), out = [];
      let left = short || Infinity, hidden = 0;
      for (const [key, title, tone] of GROUPS()) {
        const rows = TreePick.sum(all.filter(s => groupOf(kinds.get(s) || { kind: 'other' }) === key)), shown = rows.slice(0, Math.max(0, left));
        left -= shown.length; hidden += rows.length - shown.length;
        if (shown.length) out.push(el('div', { className: 'tp-group t-' + tone }, el('h4', { textContent: title }), el('ul', { className: 'tp-lines' }, ...shown.map(lineRow))));
      }
      if (hidden) out.push(ctx.note(_('ve {0} satır daha', hidden)));
      return out;
    }
    function hit(got) {
      if (got?.full) return el('p', { className: 'tp-over', textContent: '! ' + _('Bir build en çok {0} pasif tutabiliyor.', ctx.MAX) });
      if (!got) return el('p', { className: 'wb-note', textContent: _('Etkisi hesaplanıyor…') });
      if (got.failed) return el('p', { className: 'wb-note bad', textContent: _('Etki hesabı alınamadı.') });
      if (got.invalid) return el('p', { className: 'tp-over', textContent: '! ' + got.invalid });
      if (!got.main) return ctx.note(_('Hasar tahmini için bir ana skill gerekli.'));
      if (got.ratio === null) return ctx.note(_('Vuruş hasarı için sayı verilemiyor.') + (got.why ? ' ' + got.why : ''));
      const moved = got.before && got.after && span(got.before) !== span(got.after) ? ` (${span(got.before)} → ${span(got.after)})` : '';
      return el('p', { className: 'tp-hit ' + (got.ratio > 0 ? 'up' : got.ratio < 0 ? 'down' : '') }, el('b', { textContent: got.ratio ? _('Tahmini vuruş hasarı değişimi: {0}', signed(got.ratio)) : _('Tahmini vuruş hasarı değişmiyor') }), el('small', { textContent: ` ${got.part}${moved}` }));
    }
    const honest = got => (got?.ratio ? ctx.note(_('Tek isabetin ortalamasıdır; vuruş sıklığı, düşman koruması ve koşullu satırlar katılmaz.')) : null);
    function chains(got) {
      if (!got?.chains) return [];
      const text = x => el('li', { textContent: x.text || x.name || String(x) }), sec = (title, rows, tone) => (rows.length ? el('div', { className: 'tp-group t-' + tone }, el('h4', { textContent: title }), el('ul', { className: 'tp-lines' }, ...rows.map(text))) : null);
      return [sec(_('Kopan mekanikler'), [...got.chains.lost, ...got.chains.broken], 'bad'), sec(_('Kazanılan mekanikler'), got.chains.gained, 'ok')].filter(Boolean);
    }
    const bads = rows => (rows.length ? el('ul', { className: 'tp-bad' }, ...rows.slice(0, 12).map(r => el('li', {}, el('b', { lang: 'en', textContent: '× ' + name(r.id) + ': ' }), WHY(r))), rows.length > 12 ? el('li', { textContent: _('ve {0} düğüm daha', rows.length - 12) }) : null) : null);
    const weigh = after => (full(after) ? { full: true } : effect(after, true, paint));      // sınırı aşan liste kırpılırdı: yarım listeye sayı verilmez
    const full = after => after.length > ctx.MAX && after.length > ctx.build().nodes.length;

    /* ---------- build'e yazma ---------- */
    function commit(after) {
      const have = new Set(after);
      plan = null; picked.clear(); hover = '';
      ctx.change(b => {
        b.nodes = after;
        // Kaldırılan node'un set ve nitelik kaydı da gider; yeniden alınırsa ortak pasif olarak gelir.
        if (b.extra?.sets) b.extra.sets = b.extra.sets.map(list => (list || []).filter(id => have.has(id)));
        if (b.extra?.attrs) b.extra.attrs = Object.fromEntries(Object.entries(b.extra.attrs).filter(([id]) => have.has(id)));
      });
      ctx.repaint();
    }
    /* Yolu alır; alınamıyorsa nedenini döner. Bütçe aşılıyorsa uygulanmaz. */
    function take(ids) {
      const m = current(), after = m.take(ids), b = m.budget(after, limit());
      if (b.over) return _('Pasif puanın yetmiyor: {0} puan eksik. Oyunda daha çok puanın varsa soldaki "Pasif puanı" kutusunu güncelle.', b.over);
      if (full(after)) return _('Bir build en çok {0} pasif tutabiliyor.', ctx.MAX);
      commit(after);
      return '';
    }

    /* ---------- imleçteki kart ---------- */
    function tip(id) {
      const m = hover === id && current();
      if (!m) return null;
      const r = m.route(id), head = el('b', { lang: 'en', textContent: name(id) });
      if (!r.ok) return [head, el('span', { textContent: (r.why === 'owned' ? '✓ ' : '× ') + WHY(r) }), ...(r.why === 'owned' ? lines([id], null) : [])];
      const after = m.take(r.ids), b = m.budget(after, limit()), got = effect(after, false, () => { map.retip(id); });
      return [head, ...money(b), r.swaps.length ? ctx.note(_('Bırakılır: {0}', r.swaps.map(name).join(', '))) : null, ...lines(r.ids, got, 7), hit(got), el('small', { textContent: b.over ? _('Yalnız önizleme') : _('Shift + tıkla: bu yolu al') })].filter(Boolean);
    }

    /* ---------- paneller ---------- */
    function pathPanel(m) {
      const r = m.route(plan.id), close = ctx.button(_('Vazgeç'), () => { plan = null; paint(); });
      if (!r.ok) return [el('h3', {}, _('Hedef: '), ctx.game(name(plan.id))), el('p', { className: 'tp-over', textContent: '× ' + WHY(r) }), el('div', { className: 'wb-row' }, close)];
      const after = m.take(r.ids), b = m.budget(after, limit()), got = weigh(after), said = el('p', { className: 'wb-note bad', role: 'status' });
      return [el('h3', {}, _('Hedef: '), ctx.game(name(plan.id))), ...money(b), r.swaps.length ? ctx.note(_('Bırakılır: {0}', r.swaps.map(name).join(', '))) : null, hit(got), honest(got),
        el('div', { className: 'wb-row' }, ctx.button(_('Bu yolu al ({0})', costText(b)), () => { said.textContent = take(r.ids); }, 'wb-btn gold', { disabled: Boolean(b.over || got?.full) }), close), said, ...lines(r.ids, got), ...chains(got),
        ctx.fold(_('Alınacak düğümler ({0})', r.ids.length), false, el('ul', { className: 'tp-names' }, ...r.ids.map(id => el('li', {}, ctx.nodeIcon(id), ctx.game(name(id))))))];
    }
    function pickPanel(m) {
      const ids = [...picked], old = ids.filter(id => m.own.has(id)), fresh = ids.filter(id => !m.own.has(id)), r = m.join(fresh), after = m.take(r.ids), b = m.budget(after, limit()), got = r.ok ? weigh(after) : null, said = el('p', { className: 'wb-note bad', role: 'status' });
      const extra = m.spend(r.extra);
      const row = id => { const own = m.own.has(id), way = own ? null : m.route(id); return el('li', {}, ctx.nodeIcon(id), el('div', {}, ctx.game(name(id)), el('small', { textContent: own ? '✓ ' + _('Alınmış') : way.ok ? _('Tek başına: {0} puan', m.spend(way.ids)) : '× ' + WHY(way) }), ...stats(id).flatMap(s => String(s).split('\n')).filter(Boolean).map(ctx.nodeLine)), ctx.button('✕', () => toggle(id), 'wb-x', { ariaLabel: _('{0}: seçimden çıkar', name(id)) })); };
      const acts = el('div', { className: 'wb-row' }, r.ok ? ctx.button(_('Seçilenleri uygula ({0})', costText(b)), () => { said.textContent = take(r.ids); }, 'wb-btn gold', { disabled: Boolean(b.over || got?.full) }) : null, old.length ? ctx.button(_('Alınmış olanları kaldır ({0})', old.length), () => { picked.clear(); ask(old); }) : null, ctx.button(_('Seçimi temizle'), clear));
      return [el('h3', { textContent: _('Geçici seçim: {0} düğüm', ids.length) }), ctx.note(old.length ? _('{0} yeni, {1} zaten alınmış. Uygulayana kadar build\'in değişmez.', fresh.length, old.length) : _('Uygulayana kadar build\'in değişmez.')),
        ...(r.ok ? [...money(b), r.extra.length ? el('p', { className: 'tp-extra', textContent: '+ ' + _('Bağlamak için seçmediğin {0} düğüm daha gerekiyor ({1} puan). Haritada açık mavi.', r.extra.length, extra) }) : ctx.note(_('Ek bağlantı gerekmiyor.')), r.swaps.length ? ctx.note(_('Bırakılır: {0}', r.swaps.map(name).join(', '))) : null] : []), bads(r.bad),
        ...(r.ok ? [hit(got), honest(got)] : []), acts, said,
        ...(r.ok ? [ctx.fold(_('Toplam getirisi'), true, ...lines(r.ids, got), ...chains(got))] : []),
        ctx.fold(_('Seçilenleri karşılaştır ({0})', ids.length), ids.length < 5, el('ul', { className: 'tp-names wide' }, ...ids.slice(0, 40).map(row)), ids.length > 40 ? ctx.note(_('ve {0} düğüm daha', ids.length - 40)) : null)];
    }
    function dropPanel(m) {
      const d = m.drop(plan.ids), b = m.budget(d.left, limit()), got = effect(d.left, true, paint), back = [b.cost ? _p(-b.cost, '{0} pasif puanı') : '', b.asc ? _p(-b.asc, '{0} Ascendancy puanı') : ''].filter(Boolean).join(' + '), big = d.ids.filter(id => ['notable', 'keystone'].includes(ctx.tree().nodes[id].t));
      return [el('h3', { textContent: d.ids.length === 1 ? _('{0} kaldırılsın mı?', name(d.ids[0])) : _('{0} düğüm kaldırılsın mı?', d.ids.length) }),
        d.cut.length ? el('p', { className: 'tp-over', textContent: '− ' + _('Bağlantısı kopacağı için {0} düğüm daha gidiyor. Haritada kırmızı.', d.cut.length) }) : ctx.note(_('Başka hiçbir düğümün bağlantısı kopmuyor.')),
        el('p', { className: 'tp-cost' }, el('b', { textContent: _('Geri kazanılan: {0}', back || _('puan yok')) })), big.length ? ctx.note(_('Giden büyük pasifler: {0}', big.map(name).join(', '))) : null, hit(got), honest(got), ...chains(got),
        el('div', { className: 'wb-row' }, ctx.button(d.ids.length === 1 ? _('Kaldırmayı onayla') : _('{0} düğümü kaldırmayı onayla', d.ids.length), () => commit(d.left), 'wb-btn tp-danger'), ctx.button(_('Vazgeç'), () => { plan = null; paint(); })), ctx.note(_('Tek adımda geri alabilirsin: üstteki "Geri al".')), ctx.fold(_('Kaybedilen satırlar'), true, ...lines(d.ids, got))];
    }

    /* ---------- çizim ---------- */
    function preview() {      // haritadaki işaretler ve önizlenen puan
      const m = current(), marks = {};
      let after = null;
      const way = (id, r = m.route(id)) => { if (!r.ok) { if (r.why !== 'owned') marks.bad = [id]; return; } after = m.take(r.ids); marks[m.budget(after, limit()).over ? 'over' : 'route'] = r.ids; };
      if (hover) { if (picked.size) marks.pick = [...picked]; way(hover); }
      else if (plan?.kind === 'drop') { const d = m.drop(plan.ids); marks.drop = d.ids; after = d.left; }
      else if (picked.size) { const r = m.join([...picked]); marks.pick = [...picked]; if (r.ok) after = m.take(r.ids); if (r.extra.length) marks[after && m.budget(after, limit()).over ? 'over' : 'route'] = r.extra; if (r.bad.length) marks.bad = r.bad.map(x => x.id); }
      else if (plan?.kind === 'path') way(plan.id);
      else if (ctx.road().length) marks.route = ctx.road().filter(id => !m.own.has(id));
      return { marks, after };
    }
    function paintMarks() {
      const m = current();
      if (!map || !m) return;
      const { marks, after } = preview(), b = m.budget(after || ctx.build().nodes, limit()), p = b.now, cell = (title, text, tone = '') => el('span', { className: 'tp-cell ' + tone }, el('small', { textContent: title }), el('b', { textContent: text }));
      map.overlay(marks);
      const change = (n, unit = '') => `${n > 0 ? '+' : n < 0 ? '−' : ''}${Math.abs(n)}${unit}`;
      put(spent, cell(_('Harcanan'), String(p.main), b.known && b.left < 0 ? 'bad' : ''), cell(_('Kalan'), b.known ? String(b.left) : _('bilinmiyor'), b.known && b.left < 0 ? 'bad' : ''), cell(_('Önizlenen'), after ? change(b.cost) + (b.over ? ' !' : '') : '–', b.over ? 'bad' : after ? 'info' : ''),
        cell('Ascendancy', String(p.asc) + (after && b.asc ? ` (${change(b.asc)})` : '')), ...(p.set1 || p.set2 ? [cell(_('1. silah seti'), String(p.set1)), cell(_('2. silah seti'), String(p.set2))] : []), p.extra ? cell(_('Ek hak'), '+' + p.extra) : null);
    }
    function paintBar() {
      const chip = (key, text, title) => ctx.button(text, () => { mode = mode === key ? '' : key; paintBar(); }, 'wb-chip' + (mode === key ? ' on' : ''), { ariaPressed: String(mode === key), title });
      const apply = () => { const m = current(), why = take(m.join([...picked].filter(id => !m.own.has(id))).ids); if (why) paint(); };
      const can = () => { const m = current(), r = m.join([...picked].filter(id => !m.own.has(id))); return r.ok && !m.budget(m.take(r.ids), limit()).over && !full(m.take(r.ids)); };
      const acts = () => [ctx.button(_('Seçilenleri uygula'), apply, 'wb-btn small gold', { disabled: !picked.size || !can() }), ctx.button(_('Seçimi temizle'), clear, 'wb-btn small', { disabled: !picked.size && !plan })];
      put(bar, chip('pick', _('Çoklu seçim modu'), _('Dokunduğun düğüm geçici seçime girer ya da çıkar.')), chip('path', _('Yol seçme modu'), _('Dokunduğun düğüme giden yol önizlenir; altta onaylarsın.')), ...acts());
      put(mini, picked.size ? el('span', { textContent: _('Geçici seçim: {0} düğüm', picked.size) }) : plan ? el('span', { textContent: _('Ayrıntı ve onay için büyük ekrandan çık.') }) : null, ...(picked.size ? acts() : []));
      mini.hidden = !picked.size && !plan;
    }
    function paint() {
      const m = current();
      if (!map || !m || !box) return;
      for (const id of [...picked]) if (!ctx.tree().nodes[id]) picked.delete(id);
      if (plan?.kind === 'drop') { plan.ids = plan.ids.filter(id => m.own.has(id)); if (!plan.ids.length) plan = null; }
      if (plan?.kind === 'path' && m.own.has(plan.id)) plan = null;
      const open = [...box.querySelectorAll('details')].map(d => d.open), kind = plan?.kind || (picked.size ? 'pick' : '');
      const body = plan?.kind === 'drop' ? dropPanel(m) : picked.size ? pickPanel(m) : plan?.kind === 'path' ? pathPanel(m) : null;
      put(box, ...(body || []));
      if (box.dataset.kind === kind) [...box.querySelectorAll('details')].forEach((d, i) => { if (open[i] !== undefined && open.length > i) d.open = open[i]; });
      box.dataset.kind = kind;
      box.className = 'tp-panel' + (kind ? ' k-' + kind : '');
      box.hidden = !body;
      paintMarks(); paintBar();
    }
    function clear() { picked.clear(); plan = null; paint(); }
    function toggle(id) { const n = ctx.tree().nodes[id]; if (!n || ['classStart', 'ascStart', 'mastery'].includes(n.t)) return; plan = null; if (!picked.delete(id)) picked.add(id); paint(); }
    function ask(ids) { plan = { kind: 'drop', ids }; paint(); box.scrollIntoView({ block: 'nearest' }); }

    const multi = {
      mode: () => mode,
      hover: id => { if (id === hover) return; hover = id; paintMarks(); },
      path(id, direct) {
        const m = current(), r = m.route(id);
        hover = ''; picked.clear();
        if (r.why === 'owned') { plan = null; paint(); return ctx.focus(id); }
        if (direct && r.ok && !take(r.ids)) return ctx.focus(id);
        plan = { kind: 'path', id };        // geçersiz, bütçe dışı ya da telefonda: uygulanmaz, neden ve etkisi panelde
        paint();
      },
      toggle,
      area(ids) { plan = null; ids.forEach(id => picked.add(id)); paint(); },
      count: ids => { const m = current(), old = ids.filter(id => m.own.has(id)).length; return old ? _('{0} düğüm ({1} alınmış)', ids.length, old) : _('{0} düğüm', ids.length); },
    };
    const help = () => ctx.fold(_('Kısayollar ve renkler'), false,
      el('ul', { className: 'tp-keys' }, ...[['Shift', _('üzerine gel: yolu, bedelini ve etkisini gör')], [_('Shift + tıkla'), _('en kısa yolu al')], [_('Shift + sürükle'), _('alandaki düğümleri seç')], [_('Ctrl + tıkla'), _('düğümü geçici seçime ekle ya da çıkar (Mac: ⌘)')], [_('Sürükle'), _('haritayı kaydır')]].map(([k, text]) => el('li', {}, el('kbd', { textContent: k }), ' ', text))),
      el('ul', { className: 'tp-legend' }, ...[['taken', '●', _('Alınmış')], ['route', '+', _('Rota önizlemesi')], ['pick', '✓', _('Geçici seçim')], ['drop', '−', _('Kaldırılacak')], ['bad', '×', _('Ulaşılamaz')], ['over', '!', _('Bütçeyi aşan rota')]].map(([k, sign, text]) => el('li', { className: 'l-' + k }, el('i', { textContent: sign, ariaHidden: 'true' }), text))));

    /* bench.js haritayı kurunca bağlar. key: sınıf + Ascendancy; değişince geçici seçim sıfırlanır. */
    function attach(next, readStats, key) {
      map = next; stats = readStats;
      if (who !== key) { who = key; picked.clear(); plan = null; hover = ''; }
      box = el('section', { className: 'tp-panel', hidden: true, ariaLive: 'polite' }); spent = el('div', { className: 'tp-spent', role: 'status' }); bar = el('div', { className: 'wb-chips tp-bar', role: 'group', ariaLabel: _('Ağaçta seçim') });
      mini = el('div', { className: 'mt-bar', hidden: true });
      map.node.append(mini);
      return { tools: el('div', { className: 'tp-tools' }, spent, bar, help()), panel: box };
    }
    return { multi, attach, paint, tip, take, ask, model: current, forget() { picked.clear(); plan = null; hover = ''; effects.clear(); } };
  }
  window.BenchTree = { create };
})();
