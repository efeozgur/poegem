/* Ana sayfa: skill sahnesi (video kendi boyutunda, çerçeve içinde); `?s=duzelt` build'ine bakan ekran.
   Cevaplar sunucudan gelir (POST /api/bench, op `fix`, `stage`, `start`, simple.py); burada kural yoktur. */
(() => {
  const at = id => document.getElementById(id), host = at('sm');
  const CLASS_ORDER = ['Warrior', 'Ranger', 'Huntress', 'Monk', 'Mercenary', 'Sorceress', 'Witch', 'Druid', 'Duelist', 'Shadow'];
  const query = () => new URLSearchParams(location.search);
  const go = params => navigate('/' + (params ? '?' + new URLSearchParams(params) : ''));
  const big = (text, onclick, className = 'primary') => el('button', { type: 'button', className: 'ds-btn sm-btn ' + className, textContent: text, onclick });
  const head = (title, text = '') => [el('h1', { textContent: title }), text && el('p', { className: 'sm-say', textContent: text })];
  const back = params => el('button', { type: 'button', className: 'sm-back', textContent: _('← Geri'), onclick: () => go(params) });
  const pop = at('hm-pop');                                  // popüler skill'ler: app.js doldurur, yalnız girişte görünür
  let turn = 0, result = null, keys = null;                               // result: { rows, main, index } = son bakılan build'in cevabı

  const draw = (name, ...nodes) => { at('sm-old').append(pop); host.className = 'sm sm-' + name; put(host, ...nodes); };
  const wait = text => draw('wait', el('div', { className: 'sm-spin', ariaHidden: 'true' }), el('p', { className: 'sm-say', textContent: text }));
  const ask = body => fetch('/api/bench', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ ...body, lang: SITE_LANG }) }).then(r => (r.ok ? r.json() : Promise.reject(new Error(r.status))));

  /* ---- sahne: solda skill, sağda oyun içi videosu; sınıf seç, sıradakine geç, beğendiğini oyna ---- */
  const PLACES = () => [
    ['/gemler', 'spark', '/icons/game/Art/2DArt/SkillIcons/4k/SorceressComet.webp', _('Gemler'), _('Bütün skill ve support\'lar')],
    ['/esyalar', 'bonecage', '/icons/items/Art/2DItems/Belts/Uniques/Headhunter.webp', _('Eşyalar'), _('Unique\'ler ve taban eşyalar')],
    ['/agac', 'entangle', '/icons/items/Art/2DItems/Jewels/EmeraldJewel.webp', _('Pasif ağaç'), _('Puanlarını burada planla')],
    ['/kombo', 'orbofstorms', '/icons/game/Art/2DArt/SkillIcons/4k/CastOnCritSkill.webp', _('Kombolar'), _('Birbirini tetikleyen skill\'ler')],
    ['/craft', 'flamewall', '/icons/craft/divine-orb.webp', _('Craft rehberi'), _('Hangi orb ne işe yarar')],
    ['/atolye', 'livingbomb', '/icons/craft/blacksmith-s-whetstone.webp', _('Atölye'), _('Build\'ini parça parça kur')],
    ['/sozluk', 'icenova', '/icons/craft/scroll-of-wisdom.webp', _('Sözlük'), _('Anlamadığın terimler')],
    ['/yenilikler', 'lunarassault', '/icons/craft/mirror-of-kalandra.webp', _('Yenilikler'), _('Son sürümle gelenler')],
  ];
  const LEVEL = 'poegems.mylevel';                             // seviye kutusu öteki sayfalarla ortak
  const myLevel = () => { try { const n = Number(localStorage.getItem(LEVEL)); return n >= 1 && n <= 100 ? Math.round(n) : 0; } catch { return 0; } };
  const still = matchMedia('(prefers-reduced-motion: reduce)').matches || navigator.connection?.saveData;
  const shuffle = list => { const a = [...list]; for (let i = a.length - 1; i > 0; i--) { const j = Math.floor(Math.random() * (i + 1)); [a[i], a[j]] = [a[j], a[i]]; } return a; };
  let treeWait = null, treeData = null;                        // ağaç verisi: yalnız 3. adıma gelince iner
  let skills = null, cls = '', line = [], place = 0;           // line: gösterilecek sıra; sınıfın alışılmış silahı önde
  const FIRST = /net-(arc|flamewall|icenova|spark|orbofstorms|electrocutingarrow|livingbomb|bonecage|vipersbite|moltenblast)\./;   // site bunlardan biriyle açılır
  const lineup = () => { const own = skills.filter(s => !cls || cls in s.classes); line = [...shuffle(own.filter(s => !cls || s.classes[cls])), ...shuffle(own.filter(s => cls && !s.classes[cls]))]; place = 0; const top = cls ? -1 : line.findIndex(s => FIRST.test(s.video)); if (top > 0) line.unshift(...line.splice(top, 1)); };

  /* son baktıkların: yalnız bu tarayıcıda, en yenisi önde */
  const seen = () => { try { const a = JSON.parse(localStorage.getItem('poegems.stageseen')); return Array.isArray(a) ? a : []; } catch { return []; } };
  const mark = id => { try { localStorage.setItem('poegems.stageseen', JSON.stringify([id, ...seen().filter(x => x !== id)].slice(0, 12))); } catch { /* kayıt kapalıysa liste yine çalışır */ } };
  async function start() {
    if (!skills) {
      wait(_('Açılıyor…'));
      try { skills = (await ask({ op: 'stage' })).skills; } catch { skills = null; }
      if (query().get('s') === 'duzelt') return;
      if (!skills?.length) { skills = null; draw('end', ...head(_('Şu an cevap alamadık'), _('Biraz sonra tekrar dene.')), big(_('Tekrar dene'), start)); return; }
      lineup();
    }
    // İki oynatıcı: biri görünürken öteki sıradakini hazırlar, geçişte siyah ekran olmaz.
    const films = [0, 1].map(() => {
      const v = el('video', { muted: true, loop: true, playsInline: true, ariaHidden: 'true', tabIndex: -1 });
      v.muted = true; v.preload = still ? 'none' : 'auto';
      v.addEventListener('playing', () => { if (v === films[front]) films.forEach(x => { x.classList.toggle('on', x === v); if (x !== v) x.pause(); }); if (v === films[front]) ready(); });
      v.addEventListener('error', () => { const spare = v.dataset.spare; if (!spare) return; v.dataset.spare = ''; v.src = spare; if (v === films[front] && !still) v.play().catch(() => {}); });      // tarayıcı çözemezse eski kopya
      return v;
    });
    let front = 0;
    const load = (v, s) => { if (v.dataset.id !== s.id) { v.dataset.id = s.id; v.poster = s.poster || ''; v.dataset.spare = s.spare || ''; v.src = s.video; } };
    const ready = () => { if (line.length > 1 && !matchMedia('(pointer: coarse)').matches) load(films[1 - front], line[(place + 1) % line.length]); };
    const roll = s => {
      scene.classList.remove('mapped');
      const spare = films[1 - front];
      if (films[front].dataset.id !== s.id) { front = 1 - front; load(spare, s); if (spare.readyState) spare.currentTime = 0; }
      const v = films[front];
      if (still) films.forEach(x => x.classList.toggle('on', x === v)); else v.play().catch(() => films.forEach(x => x.classList.toggle('on', x === v)));
      if (v.poster && !films[1 - front].classList.contains('on')) v.classList.add('on');       // ilk açılış: video inene kadar kapak karesi
    };
    const board = el('div', { className: 'st-map' });
    const words = el('div', { className: 'st-words', ariaLive: 'polite' }), faces = el('div', { className: 'st-faces', role: 'group', ariaLabel: _('Sınıf seç') });
    const scene = el('div', { className: 'st' }, words, el('div', { className: 'st-film' }, ...films, board), faces);
    const step = by => { place = (place + by + line.length) % line.length; show(); };
    const paintFaces = () => put(faces, ...['', ...CLASS_ORDER].map(name => el('button', { type: 'button', className: name === cls ? 'on' : '', ariaPressed: String(name === cls), onclick: () => { cls = name; lineup(); paintFaces(); show(); } },
      name ? el('img', { src: `/art/${name.toLowerCase()}.webp`, alt: '' }) : el('i', { textContent: '✦', ariaHidden: 'true' }), el('span', { lang: name ? 'en' : SITE_LANG, textContent: name || _('Hepsi') }))));
    /* açılır kutu: seçilen skill sahneye gelir, sayfa değişmez */
    const picker = now => {
      const mine = skills.filter(s => !cls || cls in s.classes), last = cls ? [] : seen().filter(id => id !== now.id).map(id => skills.find(s => s.id === id)).filter(Boolean);
      const group = (label, items) => items.length ? el('optgroup', { label }, ...items.map(s => el('option', { value: s.id, textContent: s.name }))) : null;
      const box = el('select', { className: 'st-pick', ariaLabel: _('Skill seç'), onchange: () => { place = line.findIndex(s => s.id === box.value); show(); words.querySelector('.st-pick').focus(); } });
      put(box, el('option', { value: '', textContent: _('Skill seç'), disabled: true, selected: true }), group(_('Son baktıkların'), last), ...(cls ? [group(_('{0} için en uygunlar', cls), mine.filter(s => s.classes[cls])), group(_('Bunlar da olur'), mine.filter(s => !s.classes[cls]))] : [group(_('Hepsi ({0})', mine.length), mine)]));
      return box;
    };
    function show() {
      const s = line[place];
      mark(s.id);
      roll(s);
      scene.classList.remove('open');
      put(words, el('h1', { lang: 'en', textContent: s.name }), el('p', { className: 'st-say', textContent: s.text }), el('p', { className: 'st-meta', textContent: _('{0} · {1}. seviyede açılır', s.weapon, s.level) }),
        el('div', { className: 'st-acts' }, big(_('Bunu oyna'), () => play(s)), big(_('Sıradaki'), () => step(1), 'ghosted')),
        picker(s),
        el('a', { className: 'st-own', href: L('/') + '?s=duzelt', textContent: _('Zaten build\'im var, ona bak') }));
    }
    /* silahtan sonrası: yardımcı skill'ler, ağaç, eşya, özet. Her adımda tek iş; cevap `next` (simple.py) */
    const own = s => cls || CLASS_ORDER.find(c => s.classes[c]) || Object.keys(s.classes)[0];
    const row = (img, name, text, lang, extra) => el('div', { className: 'sm-line' }, img ? el('img', { src: img, alt: '' }) : null, el('p', {}, el('b', { lang, textContent: name }), text ? el('span', { textContent: text }) : null, extra || null));
    const stepHead = (n, title, say, onback) => [el('button', { type: 'button', className: 'sm-back', textContent: _('← Geri'), onclick: onback }), el('p', { className: 'st-meta', textContent: _('Adım {0} / 5', n) }), el('h1', { textContent: title }), say && el('p', { className: 'st-say', textContent: say })];
    const go5 = onclick => el('div', { className: 'st-acts' }, big(_('Tamam, sıradaki'), onclick));
    async function after(s, got, now) {
      const mine = ++turn;
      let plan;
      try { plan = await ask({ op: 'next', id: s.id, level: got.level, cls: own(s) }); } catch { plan = null; }
      if (mine !== turn || line[place] !== s) return;
      const first = () => { roll(s); play(s, now); };
      if (!plan) { put(words, ...stepHead(2, _('Şu an cevap alamadık'), '', first), el('div', { className: 'st-acts' }, big(_('Tekrar dene'), () => after(s, got, now)))); return; }
      const crew = () => {
        const watch = c => { if (c.video) roll({ id: c.id, video: c.video, poster: c.poster }); };
        if (!plan.crew.length) { tree(first); return; }
        watch(plan.crew.find(c => c.video) || {});
        put(words, ...stepHead(2, _('Yanına bunları koy'), plan.crew.some(c => c.video) ? _('Üstüne dokun, videosu oynasın.') : '', first),
          ...plan.crew.map(c => { const r = row(c.img, c.name, '', 'en', el('span', {}, el('i', { textContent: c.role + '. ' }), c.why || c.text)); if (c.video) { r.classList.add('st-mate'); r.tabIndex = 0; r.setAttribute('role', 'button'); r.onclick = () => watch(c); r.onkeydown = ev => { if (ev.key === 'Enter') watch(c); }; }
            const more = [c.support && _('İçine {0} tak.', c.support.name), c.spirit && _('{0} Spirit ister.', c.spirit)].filter(Boolean).join(' '); if (more) r.lastChild.append(el('span', { className: 'st-tip', textContent: more })); return r; }),
          go5(() => tree(crew)));
      };
      const goals = plan.tree.goals;
      let map = null, at = 0, pick = () => {};       // at: listede ve haritada seçili durak
      const chart = async () => {                      // videonun yerinde ağacın kendisi; yol sarı, duraklar numaralı
        try { treeData = await (treeWait ||= fetch('/api/tree').then(r => { if (!r.ok) throw new Error(r.status); return r.json(); })); } catch { treeWait = null; return; }
        if (!scene.classList.contains('mapped') || mine !== turn) return;
        if (!map) {
          const c = treeData.classes.find(x => x.name === own(s)), stats = id => Planner.statsOf(treeData, c, null, id);
          map = MiniTree.create(treeData, c, null, { onPick: id => pick(id), stats, tooltip: id => [el('b', { lang: 'en', textContent: treeData.nodes[id].n }), ...stats(id).map(x => el('span', { textContent: x }))] });
          map.set(plan.tree.ids); map.route(goals, at);
          const sign = (kind, mark, text) => el('span', {}, el('i', { className: 'st-key ' + kind, textContent: mark, ariaHidden: 'true' }), text);
          map.node.append(el('div', { className: 'st-legend', role: 'note', ariaLabel: _('Haritadaki işaretler') }, sign('done', '✓', _('Geçilen')), sign('now', '1', _('Şu an seçili')), sign('next', '2', _('Sıradaki')), sign('far', '3', _('Henüz gidilmemiş')), plan.tree.attribute ? sign('attr', '', 'Attribute') : null));
        }
        put(board, map.node);
      };
      const tree = onback => {
        roll(s);
        if (goals.length) { scene.classList.add('mapped'); chart(); }
        const total = plan.tree.points, spent = i => goals.slice(0, i + 1).reduce((n, g) => n + g.way.length, 0);
        const bar = el('i'), count = el('b'), meter = el('div', { className: 'st-meter', role: 'progressbar', ariaLabel: _('Yoldaki yerin'), ariaValueMin: 0, ariaValueMax: total }, count, el('span', {}, bar));
        const notes = goals.map(() => el('span', { className: 'st-tip' }));
        // Terimlerin (.kw) üstüne gelince sözlük açıklaması çıkar; dokunmak pencere açmaz, durağı seçer.
        const rows = goals.map((g, i) => el('div', { className: 'sm-line st-mate st-stop', role: 'button', tabIndex: 0, onclick: ev => { ev.stopPropagation(); pick(g.id); }, onkeydown: ev => { if (ev.key === 'Enter' || ev.key === ' ') { ev.preventDefault(); pick(g.id); } } },
          el('p', {}, el('b', { lang: 'en', textContent: `${i + 1}. ${g.name}` }), el('span', {}, ...marked(g.text)), notes[i])));
        const later = rows.length > 5 ? el('details', { className: 'st-later' }, el('summary', {}, el('span', { textContent: _('Sonra bunlar ({0})', rows.length - 5) }), el('i', { className: 'show', textContent: _('Göster') }), el('i', { className: 'hide', textContent: _('Gizle') })), el('div', { className: 'st-list' }, ...rows.slice(5))) : null;
        const paint = () => {
          rows.forEach((r, i) => {
            const word = i < at ? '✓ ' + _('Geçilen') : i === at ? '● ' + _('Şu an seçili') : i === at + 1 ? _('Sıradaki') : '';
            r.classList.toggle('on', i === at); r.classList.toggle('done', i < at);
            if (i === at) r.setAttribute('aria-current', 'step'); else r.removeAttribute('aria-current');
            notes[i].textContent = [_p(goals[i].way.length, '{0} puan', goals[i].way.length), word].filter(Boolean).join(' · ');
          });
          count.textContent = _('{0} / {1} puan · {2} / {3} hedef', spent(at), total, at + 1, goals.length);
          meter.ariaValueNow = spent(at); meter.ariaValueText = count.textContent; bar.style.width = `${100 * spent(at) / total}%`;
        };
        pick = id => {
          const i = goals.findIndex(g => g.id === id);
          if (i < 0) { map?.mark(id); return; }         // yoldaki ara düğüm: yalnız haritada işaretlenir
          at = i; paint(); map?.route(goals, at, true);
          if (i > 4) { later.open = true; const list = rows[i].parentNode; list.scrollTop = rows[i].offsetTop - 8; }
          scene.querySelector('.st-film').scrollIntoView({ block: 'nearest' });
        };
        if (goals.length) paint();
        const next = go5(() => gear(() => tree(onback)));
        next.classList.add('st-stick');
        put(words, ...stepHead(3, _('Ağaçta buralara git'), goals.length ? _('Birine dokun, haritada yeri açılsın.') : _('Bu seviyede yakında belirgin bir hedef yok. Hasar ve can düğümlerini al.'), onback), goals.length ? meter : null,
          plan.tree.attribute ? el('div', { className: 'st-attr' }, el('i', { className: 'st-key attr', ariaHidden: 'true' }), el('p', {}, el('small', { textContent: _('ATTRIBUTE SEÇİMİ') }), el('b', { lang: 'en', textContent: plan.tree.attribute.replace(/ (?:ve|and) /g, ' + ') }), el('span', { textContent: _('Yoldaki Attribute düğümlerinde hangisi eksikse onu seç.') }))) : null,
          ...rows.slice(0, 5), later, next);
      };
      // Satışta ara: listedeki satırlardan can (botta hız da) zorunlu, ötekilerden en az ikisini taşıyan, bu seviyeye yakın ve sınıfın zırh türünden eşyalar (yalnız bağlantı).
      const market = g => {
        let league = 'Conquerors of Wraeclast';
        try { league = localStorage.getItem('poegems.league') || league; } catch { /* kayıt kapalı */ }
        const { mods, from, ...rest } = g.search;
        return Items.tradeUrl({ ...rest, rarity: 'nonunique', suffixes: [], prefixes: mods.filter(m => !m.must), must: mods.filter(m => m.must).map(m => ({ id: m.trade[0], min: m.min })) }, league, 2, { level: plan.level, from });
      };
      const gear = onback => {
        roll(s);
        const rows = plan.gear.rows.map((g, i) => el('div', { className: 'sm-line st-piece' }, g.img ? el('img', { src: g.img, alt: '' }) : null, el('div', {},
          el('p', { className: 'st-part' }, el('b', { textContent: `${i + 1}. ${g.name}` }), g.base ? el('small', { textContent: _('{0} taban', g.base) }) : null, el('a', { href: market(g), target: '_blank', rel: 'noopener', ariaLabel: _('{0}: satışta ara', g.name), textContent: _('Satışta ara') + ' ↗' })),
          el('ul', {}, ...g.lines.map(x => el('li', { className: x.own ? 'own' : '', title: x.own ? _('Skill\'ine işleyen satır') : '' }, ...marked(x.text)))))));
        const next = go5(() => done(() => gear(onback)));
        next.classList.add('st-stick');
        put(words, ...stepHead(4, _('Eşyada sırayla şunlara bak'), _('Bir parçada bu satırlardan en az ikisini ara. ★ skill\'ine işler.') + ' ' + plan.gear.note, onback), ...rows.slice(0, 4),
          rows.length > 4 ? el('details', { className: 'st-later' }, el('summary', {}, el('span', { textContent: _('Sonra bunlar ({0})', rows.length - 4) }), el('i', { className: 'show', textContent: _('Göster') }), el('i', { className: 'hide', textContent: _('Gizle') })), el('div', { className: 'st-list' }, ...rows.slice(4))) : null, next);
      };
      const done = onback => {
        const [move, mate, aura, hex] = ['move', 'boss', 'aura', 'hex'].map(k => plan.crew.find(c => c.key === k));
        const how = [aura && _('{0} sürekli açık dursun.', aura.name), hex && _('Kalabalığa ya da boss\'a önce {0} at.', hex.name), move && _('{0} ile yaklaş ya da kaç.', move.name), mate?.first && _('Önce {0} ile vur.', mate.name), mate?.first ? _('Hemen ardından {0} ile vur.', s.name) : _('{0} ile vur.', s.name), mate && !mate.first && _('Boss\'ta araya {0} kat.', mate.name)].filter(Boolean);
        const save = big(_('Build\'lerime kaydet'), async () => {
          save.disabled = true;
          const base = got.weapon.base;
          try { await Bench.receive(BenchData.clean({ char: { cls: own(s), level: got.level }, slots: base ? { main: { base } } : {}, skills: [{ gem: s.id, role: 'main', supports: got.supports.map(x => x.id) }, ...plan.crew.map(c => ({ gem: c.id, supports: c.support ? [c.support.id] : [] }))], nodes: plan.tree.ids }), { how: 'new', name: `${own(s)} · ${s.name}` }); save.replaceWith(el('a', { className: 'ds-btn sm-btn primary', href: L('/buildlerim'), textContent: _('Kaydettim, göster') })); } catch { save.disabled = false; }
        });
        put(words, ...stepHead(5, _('Böyle oyna'), '', onback), el('ol', { className: 'st-how' }, ...how.map(x => el('li', { textContent: x }))), el('div', { className: 'st-acts' }, save), el('p', { className: 'sm-foot', textContent: _('Oyunun kendi metinlerinden ve ağacından çıkarıldı, oyunda denenmedi. İyi bir başlangıçtır, en güçlü build demek değil.') }));
      };
      crew();
    }
    async function play(s, level = 0) {
      const mine = ++turn;
      let got;
      try { got = await ask({ op: 'start', id: s.id, level: level || myLevel() || s.level }); } catch { got = null; }
      if (mine !== turn || line[place] !== s) return;
      scene.classList.add('open');
      const close = el('button', { type: 'button', className: 'sm-back', textContent: _('← Geri'), onclick: show });
      if (!got) { put(words, close, el('p', { className: 'st-say', textContent: _('Şu an cevap alamadık') })); return; }
      const now = got.level, age = el('input', { type: 'number', min: 1, max: 100, inputMode: 'numeric', value: now, onchange: () => {
        const n = Math.min(100, Math.max(1, Math.round(Number(age.value)) || now));
        try { localStorage.setItem(LEVEL, n); } catch { /* kayıt kapalıysa yalnız bu ekranda geçer */ }
        play(s, n);
      } });
      const cap = text => el('p', { className: 'st-cap', textContent: text });
      put(words, close, el('p', { className: 'st-meta', textContent: _('Adım {0} / 5', 1) }), el('h1', { textContent: _('Ana skill\'ini kur') }),
        el('label', { className: 'st-level' }, _('Seviyen'), age),
        cap(_('Ana skill\'in')), row(s.img, s.name, _('En çok bunu kullanacaksın.'), 'en'),
        cap(_('Silahın')), row(got.weapon.img, got.weapon.name, got.weapon.base && _('En iyi taban: {0}', got.weapon.base), SITE_LANG),
        got.supports.length ? cap(_('{0} içine takılacak support\'lar', s.name)) : null, ...got.supports.map(x => row(x.img, x.name, x.text, 'en')),
        go5(() => after(s, got, now)), el('p', { className: 'sm-foot', textContent: _('Support\'lar oyunun kendi önerisi, seviyene göre en üst kademesi. Yardımcı skill\'ler, ağaç ve eşya sırada.') }));
    }
    let from = null;
    scene.addEventListener('touchstart', ev => { from = ev.touches[0]; }, { passive: true });
    scene.addEventListener('touchend', ev => { const to = ev.changedTouches[0], x = to.clientX - from.clientX; if (!scene.classList.contains('open') && !faces.contains(ev.target) && Math.abs(x) > 60 && Math.abs(x) > 2 * Math.abs(to.clientY - from.clientY)) step(x < 0 ? 1 : -1); });
    keys = ev => { if (scene.isConnected && scene.offsetParent && !scene.classList.contains('open') && !document.querySelector('dialog:modal')) { if (ev.key === 'ArrowRight') step(1); if (ev.key === 'ArrowLeft') step(-1); } };
    paintFaces();
    draw('start', scene, el('h2', { textContent: _('Siteyi gez') }),
      el('div', { className: 'sm-places' }, ...PLACES().map(([to, cover, image, name, text]) => el('a', { href: L(to), style: `--art:url("/video/net-${cover}.webp")` }, el('img', { src: image, alt: '', loading: 'lazy' }), el('b', { textContent: name }), el('span', { textContent: text })))), pop);
    show();
  }

  /* ---- build'im var ---- */
  const PROBLEM = () => ({ poe1: _('Bu bir Path of Exile 1 build\'i. Burada yalnız Path of Exile 2 build\'leri okunur.'), link: _('Bu adresi açamıyoruz. O sayfadaki "Copy" düğmesine bas, çıkan kodu buraya yapıştır.'), boş: _('Önce kodu yapıştır.') });
  async function read(text) {
    const D = BenchData, X = DecodeData, clean = text.trim();
    if (!clean) throw new Error('boş');
    const own = /#b=([\w-]+)$/.exec(clean);
    if (own) { const build = await D.decode(own[1]); if (!build) throw new Error('kod'); return { build }; }
    if (/^https?:/i.test(clean)) throw new Error('link');
    const code = clean.replace(/\s+/g, ''), xml = clean.startsWith('<') ? clean : Pob.isCode(code) ? await Pob.inflate(code) : null;
    if (!xml) throw new Error('kod');
    const pack = X.pack(Pob.read(xml, await Bench.kit.loadTree(), index, { maxSkills: 40, maxSupports: 6, stage: null, detail: true }), id => byId.get(id), BuildSummary.stageRange), stat = pack.saved ? pack.stats : {};
    return { build: X.full(pack), res: { fire: stat.FireResist, cold: stat.ColdResist, lightning: stat.LightningResist } };
  }
  async function look(got) {
    const mine = ++turn;
    wait(_('Build\'ine bakıyorum…'));
    try {
      const answer = await ask({ ...BenchData.payload(got.build, SITE_LANG), op: 'fix', ...(got.res && { res: got.res }) });
      if (mine !== turn) return;
      result = { ...answer, index: 0 };
      if (query().get('s') === 'duzelt') card();
    } catch { if (mine === turn) paste(_('Şu an bakamadık. Biraz sonra tekrar dene.')); }
  }
  function paste(problem = '') {
    const box = el('textarea', { rows: 3, placeholder: _('Kodu buraya yapıştır'), ariaLabel: _('Build kodu'), spellcheck: false }), said = el('p', { className: 'sm-bad', role: 'alert', textContent: problem });
    const send = async () => {
      said.textContent = '';
      try { await look(await read(box.value)); } catch (error) { said.textContent = PROBLEM()[error.message] || _('Bu kod okunamadı. Tamamını kopyaladığından emin ol.'); }
    };
    box.addEventListener('paste', () => setTimeout(() => { if (box.value.trim().length > 200) send(); }));
    const saved = BenchData.parse((() => { try { return localStorage.getItem('poegems.bench') || ''; } catch { return ''; } })()).filter(b => !BenchData.isEmpty(b) && b.skills.length).sort((a, b) => b.updated - a.updated).slice(0, 3);
    const nameOf = b => b.name || [b.char.cls, byId.get((b.skills.find(s => s.role === 'main') || b.skills[0]).gem)?.name].filter(Boolean).join(' · ');
    draw('paste', back(), ...head(_('Build kodunu yapıştır')), box, said, big(_('Bak'), send),
      saved.length ? el('div', { className: 'sm-saved' }, el('p', { textContent: _('ya da kayıtlı build\'ini seç') }), ...saved.map(b => big(nameOf(b), () => look({ build: b }), 'ghosted'))) : null,
      el('details', {}, el('summary', { textContent: _('Kodu nereden bulacağım?') }), el('p', { textContent: _('Path of Building\'de "Import/Export Build" bölümünü aç, "Generate" ve sonra "Copy" düğmesine bas. Bu sitedeki Atölye\'nin paylaşım bağlantısı da olur.') })));
  }
  function card() {
    const { rows, index: i, stop, main } = result;
    const again = () => { result = null; paste(); };
    if (!rows.length) return draw('end', ...head(stop ? _('Ana skill\'ini bulamadık') : _('Belirgin bir eksik göremedik'), stop || _('Bu, build\'in kusursuz demek değil; bizim görebildiğimiz büyük bir sorun yok.')), big(_('Başka build\'e bak'), again));
    if (i >= rows.length) return draw('end', ...head(_('Şimdilik bu kadar'), _('Bunları yapınca kodu yeniden yapıştır, sıradakine bakalım.')), big(_('Baştan göster'), () => { result.index = 0; card(); }), big(_('Başka build\'e bak'), again, 'ghosted'));
    const r = rows[i], first = i === 0;
    draw('card', el('p', { className: 'sm-step', textContent: first ? _('Önce bunu yap') : _('Sonra bunu') }),
      r.img ? el('img', { className: 'sm-pic', src: r.img, alt: '' }) : null, el('h1', { textContent: r.title }), el('p', { className: 'sm-say', textContent: r.why }),
      r.gain ? el('p', { className: 'sm-gain', textContent: _('Hesaba göre yaklaşık %{0} daha fazla hasar', r.gain) }) : null,
      r.more.length ? el('details', {}, el('summary', { textContent: _('Biraz daha anlat') }), ...r.more.map(text => el('p', { textContent: text }))) : null,
      el('div', { className: 'sm-acts' }, i ? big(_('Önceki'), () => { result.index--; card(); }, 'ghosted') : null, big(i + 1 < rows.length ? _('Tamam, sıradaki') : _('Bitti'), () => { result.index++; card(); })),
      el('p', { className: 'sm-dots', ariaLabel: _('{0} / {1}', i + 1, rows.length) }, ...rows.map((_unused, n) => el('i', { className: n === i ? 'on' : '' }))),
      main && first ? el('p', { className: 'sm-foot', textContent: _('Ana skill\'in {0} olarak alındı.', main.name) }) : null);
  }

  window.HomePage = {
    open() {
      const q = query(), s = q.get('s');
      at('nav-fix').classList.toggle('on', s === 'duzelt');
      if (s === 'duzelt') { if (result) card(); else paste(); return; }
      turn++;
      start();
    },
  };
  at('navfind').onclick = () => SiteSearch.openDialog();
  document.addEventListener('keydown', e => {
    const typing = /^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement?.tagName) || document.activeElement?.isContentEditable;
    if (!typing) keys?.(e);
    if ((e.key === '/' && !typing || e.key.toLowerCase() === 'k' && (e.ctrlKey || e.metaKey)) && !document.querySelector('dialog:modal')) { e.preventDefault(); SiteSearch.openDialog(); }
  });
})();
