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
  const LEVELS = () => [[1, _('Yeni başladım')], [30, _('Hikâyedeyim')], [70, _('Hikâyeyi bitirdim')]];
  const still = matchMedia('(prefers-reduced-motion: reduce)').matches || navigator.connection?.saveData;
  const shuffle = list => { const a = [...list]; for (let i = a.length - 1; i > 0; i--) { const j = Math.floor(Math.random() * (i + 1)); [a[i], a[j]] = [a[j], a[i]]; } return a; };
  let skills = null, cls = '', line = [], place = 0;           // line: gösterilecek sıra; sınıfın alışılmış silahı önde
  const FIRST = /net-(arc|flamewall|icenova|spark|orbofstorms|electrocutingarrow|livingbomb|bonecage|vipersbite|moltenblast)\./;   // site bunlardan biriyle açılır
  const lineup = () => { const own = skills.filter(s => !cls || cls in s.classes); line = [...shuffle(own.filter(s => !cls || s.classes[cls])), ...shuffle(own.filter(s => cls && !s.classes[cls]))]; place = 0; const top = cls ? -1 : line.findIndex(s => FIRST.test(s.video)); if (top > 0) line.unshift(...line.splice(top, 1)); };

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
      const spare = films[1 - front];
      if (films[front].dataset.id !== s.id) { front = 1 - front; load(spare, s); if (spare.readyState) spare.currentTime = 0; }
      const v = films[front];
      if (still) films.forEach(x => x.classList.toggle('on', x === v)); else v.play().catch(() => films.forEach(x => x.classList.toggle('on', x === v)));
      if (v.poster && !films[1 - front].classList.contains('on')) v.classList.add('on');       // ilk açılış: video inene kadar kapak karesi
    };
    const words = el('div', { className: 'st-words', ariaLive: 'polite' }), faces = el('div', { className: 'st-faces', role: 'group', ariaLabel: _('Sınıf seç') });
    const scene = el('div', { className: 'st' }, words, el('div', { className: 'st-film' }, ...films), faces);
    const step = by => { place = (place + by + line.length) % line.length; show(); };
    const paintFaces = () => put(faces, ...['', ...CLASS_ORDER].map(name => el('button', { type: 'button', className: name === cls ? 'on' : '', ariaPressed: String(name === cls), onclick: () => { cls = name; lineup(); paintFaces(); show(); } },
      name ? el('img', { src: `/art/${name.toLowerCase()}.webp`, alt: '' }) : el('i', { textContent: '✦', ariaHidden: 'true' }), el('span', { lang: name ? 'en' : SITE_LANG, textContent: name || _('Hepsi') }))));
    function show() {
      const s = line[place];
      roll(s);
      scene.classList.remove('open');
      put(words, el('h1', { lang: 'en', textContent: s.name }), el('p', { className: 'st-say', textContent: s.text }), el('p', { className: 'st-meta', textContent: _('{0} · {1}. seviyede açılır', s.weapon, s.level) }),
        el('div', { className: 'st-acts' }, big(_('Bunu oyna'), () => play(s)), big(_('Sıradaki'), () => step(1), 'ghosted')),
        el('a', { className: 'st-own', href: L('/') + '?s=duzelt', textContent: _('Zaten build\'im var, ona bak') }));
    }
    async function play(s, level = 0) {
      const mine = ++turn;
      let got;
      try { got = await ask({ op: 'start', id: s.id, level: level || s.level }); } catch { got = null; }
      if (mine !== turn || line[place] !== s) return;
      scene.classList.add('open');
      const close = el('button', { type: 'button', className: 'sm-back', textContent: _('← Geri'), onclick: show });
      if (!got) { put(words, close, el('p', { className: 'st-say', textContent: _('Şu an cevap alamadık') })); return; }
      const row = (img, name, text, lang) => el('div', { className: 'sm-line' }, img ? el('img', { src: img, alt: '' }) : null, el('p', {}, el('b', { lang, textContent: name }), text ? el('span', { textContent: text }) : null));
      const steps = LEVELS().filter(([n], i, all) => (all[i + 1]?.[0] || 101) > s.level), now = level || steps[0][0];
      const save = big(_('Build\'lerime kaydet'), async () => {
        const own = cls || CLASS_ORDER.find(c => s.classes[c]) || Object.keys(s.classes)[0];
        save.disabled = true;
        try { await Bench.receive(BenchData.clean({ char: { cls: own, level: got.level }, slots: got.weapon.base ? { main: { base: got.weapon.base } } : {}, skills: [{ gem: s.id, role: 'main', supports: got.supports.map(x => x.id) }], nodes: [] }), { how: 'new', name: `${own} · ${s.name}` }); save.replaceWith(el('a', { className: 'ds-btn sm-btn primary', href: L('/buildlerim'), textContent: _('Kaydettim, göster') })); } catch { save.disabled = false; }
      });
      put(words, close, el('h1', { lang: 'en', textContent: s.name }),
        el('div', { className: 'st-levels', role: 'group', ariaLabel: _('Neredesin?') }, ...steps.map(([n, name]) => el('button', { type: 'button', className: n === now ? 'on' : '', ariaPressed: String(n === now), textContent: name, onclick: () => play(s, n) }))),
        row(got.weapon.img, got.weapon.name, got.weapon.base && _('En iyi taban: {0}', got.weapon.base), SITE_LANG), ...got.supports.map(x => row(x.img, x.name, x.text, 'en')),
        el('div', { className: 'st-acts' }, save), el('p', { className: 'sm-foot', textContent: _('Support\'lar oyunun kendi önerisi. Başlangıç içindir, en güçlü build demek değil.') }));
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
