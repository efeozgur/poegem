/* Gem kurulumu planlayıcı (/kurulum): pasif ağaç olmadan skill + seviye + support seç, Spirit toplamını ve uyarıları gör, link ile paylaş.
   Ağaçtaki "Skiller" sekmesinin ayrı hali; aynı kuralları kullanır: yalnız güvenilir veriyi gösterir (taban Spirit, relevance.py uyarıları,
   oyunun support önerileri), support çarpanı ya da DPS hesaplamaz. Kendi kısa paylaşım kodu vardır (ağaç verisine bağlı değildir):
   bayt 1 = sürüm (1), 16 bit gem imzası, skill sayısı, her skill için [gem sırası 16 bit, seviye, support sayısı, support sıraları 16 bit]. */
(() => {
  const MAX_SKILLS = 16, MAX_SUPPORTS = 12, AUTO_SUPPORTS = 5, KEY = 'poegems.setup';
  const state = { skills: [], slot: null, query: '', loaded: false };
  const opened = new Set();      // açıklama paneli açık skill nesneleri (sıra değişse de doğru kalır)
  const details = new Map();     // gem kimliği -> /api/gem yanıtı
  let order = null, slotOf = null;

  /* ---- paylaşım kodu ---- */
  // Gem sıraları ağaç kodundakiyle aynı kuralla (sıralı kimlikler) üretilir; imza gem listesi değişince tutmaz.
  function gemOrder() {
    if (!order) {
      order = index.map(g => g.id).sort();
      slotOf = new Map(order.map((id, i) => [id, i]));
    }
    return order;
  }
  function signature() {
    let h = 5381;
    for (const ch of gemOrder().join(',')) h = (Math.imul(h, 33) ^ ch.charCodeAt(0)) >>> 0;
    return h & 0xFFFF;
  }
  const toBase64Url = bytes => btoa(String.fromCharCode(...bytes)).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
  const fromBase64Url = text => {
    const clean = text.replace(/-/g, '+').replace(/_/g, '/');
    return Uint8Array.from(atob(clean + '='.repeat((4 - clean.length % 4) % 4)), c => c.charCodeAt(0));
  };

  function encode() {
    gemOrder();
    const skills = state.skills.filter(s => slotOf.has(s.gem)).slice(0, MAX_SKILLS);
    const sig = signature();
    const bytes = [1, sig >> 8, sig & 255, skills.length];
    const put16 = value => bytes.push(value >> 8, value & 255);
    for (const skill of skills) {
      const supports = skill.supports.filter(id => slotOf.has(id)).slice(0, MAX_SUPPORTS);
      put16(slotOf.get(skill.gem));
      bytes.push(Math.min(255, skill.level), supports.length);
      supports.forEach(id => put16(slotOf.get(id)));
    }
    return toBase64Url(bytes);
  }

  function decode(text) {
    const bytes = fromBase64Url(text.trim());
    let pos = 0;
    const next = () => {
      if (pos >= bytes.length) throw new Error('geçersiz kod');
      return bytes[pos++];
    };
    const uint16 = () => (next() << 8) | next();
    if (next() !== 1) throw new Error('geçersiz kod');
    gemOrder();
    if (uint16() !== signature()) throw new Error('sürüm');
    const total = next();
    if (total > MAX_SKILLS) throw new Error('geçersiz kod');
    const skills = [];
    for (let i = 0; i < total; i++) {
      const gem = order[uint16()], level = next(), count = next();
      const supports = Array.from({ length: count }, () => order[uint16()]);
      if (!gem || !byId.has(gem)) throw new Error('geçersiz kod');
      skills.push({
        gem, level: Math.min(40, Math.max(1, level)),
        supports: [...new Set(supports.filter(id => id && byId.has(id)))].slice(0, MAX_SUPPORTS),
      });
    }
    return skills;
  }

  const save = () => localStorage.setItem(KEY, encode());
  const say = text => { $('setup-msg').textContent = text; };

  /* ---- gem ayrıntısı (Spirit ve uyumlu support'lar /api/gem'den gelir) ---- */
  function detail(id) {
    if (!details.has(id)) {
      details.set(id, null);
      getGem(id).then(gem => { details.set(id, gem); draw(); }, () => details.delete(id));
    }
    return details.get(id);
  }
  // Taban Spirit rezervasyonu (oyun verisindeki değer). Support çarpanları hesaba katılmaz, kasıtlı olarak.
  function spiritOf(gem, level) {
    const effect = gem?.effects[0];
    if (!effect) return 0;
    const lv = [...effect.levels].reverse().find(l => l <= level) ?? effect.levels[0];
    return effect.info[lv]?.spiritReservationFlat || 0;
  }

  /* ---- support kategorisi ---- */
  // Oyun bir skill'e aynı kategoriden yalnız bir support takmaya izin verir ("you already have 1 support of this category
  // socketed"). Sürümler (Elemental Armament I / II) aynı kategoridir; kategori adı sondaki romen rakamı atılmış addır.
  const family = id => {
    const name = byId.get(id)?.name || id;
    return name.replace(/ (?:I{1,3}|IV|V)$/, '');
  };
  const familiesOf = skill => new Set(skill.supports.map(family));
  const sameFamily = (skill, id) => skill.supports.find(other => other !== id && family(other) === family(id));

  /* ---- değişiklikler ---- */
  function changed() { save(); draw(); }
  function addGem(id, slot) {
    if (slot < 0) {
      if (state.skills.length >= MAX_SKILLS) return say(`En fazla ${MAX_SKILLS} skill eklenebilir.`);
      state.skills.push({ gem: id, level: 20, supports: [] });
    } else {
      const skill = state.skills[slot];
      const clash = sameFamily(skill, id);
      if (clash) return say(`Bu skill'de zaten aynı kategoriden bir support var (${byId.get(clash).name}); oyun ikincisine izin vermez.`);
      if (skill.supports.length >= MAX_SUPPORTS) return say(`Bir skill'e en fazla ${MAX_SUPPORTS} support eklenebilir.`);
      skill.supports.push(id);
    }
    state.slot = null;
    say('');
    changed();
  }
  // Oyunun bu skill için önerdiği support'lardan (uyarılı olmayanlar, uyumlu olanlar) ilk AUTO_SUPPORTS tanesini ekler.
  function addRecommended(slot) {
    const skill = state.skills[slot], gem = detail(skill.gem);
    if (!gem) return say('Skill bilgisi yükleniyor, birazdan tekrar dene.');
    // Aynı kategoriden (I / II / III sürümleri) yalnız biri alınır: oyunun listesinde önce gelen.
    const taken = familiesOf(skill), picks = [];
    for (const id of gem.recommended || []) {
      if (!byId.has(id) || gem.warn?.[id] || hidden(byId.get(id)) || taken.has(family(id))) continue;
      taken.add(family(id));
      picks.push(id);
    }
    if (!picks.length) return say('Bu skill için oyunun önerdiği (ve eklenmemiş) support yok.');
    const room = Math.min(AUTO_SUPPORTS, MAX_SUPPORTS - skill.supports.length);
    if (room <= 0) return say(`Bir skill'e en fazla ${MAX_SUPPORTS} support eklenebilir.`);
    skill.supports.push(...picks.slice(0, room));
    opened.add(skill);
    say(`${Math.min(room, picks.length)} önerilen support eklendi.`);
    changed();
  }

  /* ---- gem seçici ---- */
  function pickerBox(slot) {
    const skillGem = slot < 0 ? null : detail(state.skills[slot].gem);
    const input = el('input', {
      className: 'box', autocomplete: 'off', value: state.query,
      placeholder: slot < 0 ? 'Skill ara…' : 'Support ara…',
    });
    const list = el('div', { className: 'pickres' });
    const paint = () => {
      state.query = input.value;
      const q = foldTr(input.value.trim());
      let pool;
      if (slot < 0) pool = index.filter(g => !g.support);
      else if (!skillGem) { list.replaceChildren(el('p', { className: 'hint', textContent: 'Yükleniyor…' })); return; }
      else {
        const taken = familiesOf(state.skills[slot]);  // aynı kategoriden takılı olanın diğer sürümleri gösterilmez
        pool = rankSupports(skillGem.supports.map(id => byId.get(id)).filter(g => g && !taken.has(family(g.id))), skillGem);
      }
      const rows = pool.filter(g => !q || foldTr(g.name).includes(q)).slice(0, 40);
      list.replaceChildren(...(rows.length ? rows.map(g => {
        const warn = skillGem?.warn?.[g.id];
        const row = el('button', { className: 'pickrow' + (warn ? ' weak' : '') }, icon(g.icon), el('span', { textContent: g.name }),
          warn ? el('small', { textContent: `⚠ ${warn} hasarı gerekir`, title: 'Bu skill kendi başına bu hasarı vermiyor; support boşa gidebilir.' }) : null,
          g.video ? el('span', { className: 'vidbadge', textContent: '▶', title: 'Skill önizleme videosu var' }) : null,
          fitChip(g.id, skillGem));
        row.onclick = () => addGem(g.id, slot);
        return row;
      }) : [el('p', { className: 'hint', textContent: 'Sonuç yok.' })]));
    };
    input.oninput = paint;
    paint();
    if (slot < 0 || skillGem) queueMicrotask(() => input.focus());
    return el('div', { className: 'pick' }, input,
      slot < 0 ? el('p', { className: 'sub', textContent: '▶ işaretli skill\'lerin önizleme videosu var.' }) : null,
      slot >= 0 && skillGem?.fit && Object.keys(skillGem.fit).length ? el('p', { className: 'sub', textContent: FIT_NOTE }) : null, list);
  }

  /* ---- açıklama paneli: oyunun kendi metinleri (DPS ya da toplam katkı hesabı yok) ---- */
  function explainPanel(skill, gem) {
    const parts = [];
    if (!gem) return el('div', { className: 'explain' }, el('p', { className: 'hint', textContent: 'Yükleniyor…' }));
    parts.push(el('h3', { textContent: 'Bu skill ne yapar' }),
      el('div', { className: 'explain-text' }, gem.effects[0].description ? tx(gem, gem.effects[0].description) : el('em', { textContent: 'Açıklama yok.' })),
      ...effectBody(gem, gem.effects[0], skill.level));
    if (skill.supports.length) {
      parts.push(el('h3', { textContent: `Support'lar ne katıyor (${skill.supports.length})` }));
      for (const id of skill.supports) {
        const meta = byId.get(id), sup = detail(id), warn = gem.warn?.[id];
        parts.push(el('div', { className: 'explain-sup' + (warn ? ' weak' : '') },
          el('div', { className: 'explain-suphead' }, icon(meta?.icon), el('a', { href: meta ? href(id) : '#', textContent: meta?.name || id }),
            warn ? el('small', { textContent: `⚠ ${warn} hasarı gerekir`, title: 'Bu skill kendi başına bu hasarı vermiyor; support boşa gidebilir.' }) : null,
            fitChip(id, gem)),
          sup ? el('div', { className: 'explain-body' },
            sup.effects[0].description ? el('div', { className: 'explain-text' }, tx(sup, sup.effects[0].description)) : null,
            ...effectBody(sup, sup.effects[0], 1))
            : el('p', { className: 'hint', textContent: 'Yükleniyor…' })));
      }
    } else {
      parts.push(el('p', { className: 'hint', textContent: 'Henüz support yok. "+ Support" ya da "⭐ Önerilenleri ekle" ile ekle; her support\'un katkısı burada açıklanır.' }));
    }
    parts.push(el('p', { className: 'sub explain-note', textContent: 'Oyunun kendi metinleridir; toplam hasar ya da DPS hesabı değildir. Birden fazla "daha fazla hasar" çarpanı birbirini çarpar, burada toplanmaz.' }));
    const hasTr = Object.keys(gem.tr || {}).length;
    return el('div', { className: 'explain' }, hasTr ? langSwitch(draw) : null, ...parts);
  }

  /* ---- skill satırı ---- */
  function skillSlot(skill, i) {
    const meta = byId.get(skill.gem), gem = detail(skill.gem);
    const spirit = spiritOf(gem, skill.level);
    const level = el('input', { type: 'number', className: 'lvl', min: 1, max: gem?.maxLevel || 40, value: skill.level, title: 'Gem seviyesi' });
    level.onchange = () => { skill.level = Math.min(+level.max, Math.max(1, Math.round(+level.value) || 1)); changed(); };
    const mini = (text, title, onclick, disabled = false) => el('button', { className: 'mini', textContent: text, title, onclick, disabled });
    const swap = delta => () => { [state.skills[i], state.skills[i + delta]] = [state.skills[i + delta], state.skills[i]]; changed(); };
    const chips = skill.supports.map((id, j) => {
      const support = byId.get(id), warn = gem?.warn?.[id], clash = sameFamily(skill, id);
      return el('span', { className: 'supchip' + (warn || clash ? ' weak' : ''),
        title: clash ? `⚠ Aynı kategoriden iki support (${byId.get(clash).name}); oyun bunu kabul etmez.` : warn ? `⚠ ${warn} hasarı gerekir` : '' },
        el('a', { href: href(id), textContent: support?.name || id }),
        el('button', { textContent: '×', title: 'Kaldır', onclick: () => { skill.supports.splice(j, 1); changed(); } }));
    });
    const adding = state.slot === i;
    return el('div', { className: 'skillslot' },
      el('div', { className: 'skillhead' }, icon(meta?.icon), el('a', { href: href(skill.gem), textContent: meta?.name || skill.gem }),
        el('label', { className: 'sub' }, 'Sv ', level),
        mini('↑', 'Yukarı', swap(-1), i === 0), mini('↓', 'Aşağı', swap(1), i === state.skills.length - 1),
        mini('✕', 'Skill\'i kaldır', () => { state.skills.splice(i, 1); state.slot = null; changed(); })),
      spirit ? el('div', { className: 'spirit', textContent: `Spirit: ${spirit} (taban)` }) : null,
      el('div', { className: 'supchips' }, ...chips,
        el('button', { className: 'chip', textContent: adding ? 'Kapat' : '+ Support',
          onclick: () => { state.slot = adding ? null : i; state.query = ''; draw(); } }),
        gem?.recommended?.length ? el('button', { className: 'chip', textContent: '⭐ Önerilenleri ekle',
          title: `Oyunun bu skill için önerdiği support'lardan ilk ${AUTO_SUPPORTS} tanesini ekler (uyarılı olanlar hariç).`,
          onclick: () => addRecommended(i) }) : null),
      el('button', { className: 'chip explain-toggle', textContent: opened.has(skill) ? 'Açıklamayı gizle' : 'Açıklama',
        title: 'Skill ne yapar, support\'lar kuruluma ne katar',
        onclick: () => { opened.has(skill) ? opened.delete(skill) : opened.add(skill); draw(); } }),
      opened.has(skill) ? explainPanel(skill, gem) : null,
      adding ? pickerBox(i) : null);
  }

  function draw() {
    const total = state.skills.reduce((sum, s) => sum + spiritOf(details.get(s.gem), s.level), 0);
    const warned = state.skills.reduce((sum, s) => sum + s.supports.filter(id => details.get(s.gem)?.warn?.[id]).length, 0);
    const clashes = state.skills.reduce((sum, s) => sum + s.supports.filter(id => sameFamily(s, id)).length, 0);
    const supports = state.skills.reduce((sum, s) => sum + s.supports.length, 0);
    const adding = state.slot === -1;
    $('setup-count').textContent = state.skills.length ? `${state.skills.length} skill, ${supports} support` : '';
    put($('setup-list'),
      ...(state.skills.length ? [] : [el('p', { className: 'hint', textContent: 'Henüz skill yok. "+ Skill ekle" ile başla, sonra her skill\'e support seç.' })]),
      ...state.skills.map(skillSlot),
      el('button', { className: 'chip', textContent: adding ? 'Kapat' : '+ Skill ekle',
        onclick: () => { state.slot = adding ? null : -1; state.query = ''; draw(); } }),
      adding ? pickerBox(-1) : null,
      total ? el('div', { className: 'spirit total', textContent: `Toplam Spirit: ${total}` }) : null,
      total ? el('div', { className: 'sub', textContent: 'Taban değerler; support çarpanları ve ekipman dahil değildir.' }) : null,
      clashes ? el('div', { className: 'sub warn', textContent: `⚠ ${clashes} support aynı kategoriden başka bir support'la birlikte takılı; oyun bir skill'e kategori başına tek support kabul eder.` }) : null,
      warned ? el('div', { className: 'sub warn', textContent: `⚠ ${warned} support bu skill'de boşa gidebilir (kırmızı çerçeveli).` }) : null);
  }

  /* ---- paylaşım ve sıfırlama ---- */
  async function copy(text, done) {
    try {
      await navigator.clipboard.writeText(text);
      say(done);
    } catch {
      say('Panoya kopyalanamadı; adres çubuğundaki bağlantıyı elle kopyala.');
    }
  }
  async function shareLink() {
    if (!state.skills.length) return say('Paylaşmak için önce skill ekle.');
    const url = `${location.origin}/kurulum?k=${encode()}`;
    if (navigator.share && matchMedia('(pointer: coarse)').matches) {
      try { return await navigator.share({ title: 'Exilepedia gem kurulumu', url }); } catch { /* vazgeçildi */ }
    }
    copy(url, 'Bağlantı kopyalandı.');
  }
  $('setup-link').onclick = shareLink;
  $('setup-copy').onclick = () => {
    if (!state.skills.length) return say('Kopyalanacak skill yok.');
    copy(encode(), 'Kod kopyalandı.');
  };
  $('setup-paste').onclick = () => {
    const text = prompt('Kurulum kodunu ya da /kurulum?k= bağlantısını yapıştır:');
    if (!text) return;
    try {
      const code = text.includes('k=') ? new URLSearchParams(text.slice(text.indexOf('?') + 1)).get('k') || '' : text;
      state.skills = decode(code);
      state.slot = null;
      changed();
      say(`${state.skills.length} skill yüklendi.`);
    } catch (e) {
      say(e.message === 'sürüm' ? 'Bu kod başka bir gem sürümüne ait, yüklenemedi.' : 'Geçersiz kurulum kodu.');
    }
  };
  $('setup-reset').onclick = () => {
    if (state.skills.length && !confirm('Tüm skill\'ler silinsin mi?')) return;
    state.skills = [];
    state.slot = null;
    changed();
    say('');
  };

  /* app.js "/kurulum" rotasında çağırır; kayıtlı kurulum ya da ?k= bağlantısı ilk açılışta yüklenir. */
  window.openSetup = () => {
    if (!state.loaded) {
      state.loaded = true;
      try {
        const saved = localStorage.getItem(KEY);
        if (saved) state.skills = decode(saved);
      } catch { localStorage.removeItem(KEY); /* gem listesi değişmiş olabilir */ }
    }
    const shared = new URLSearchParams(location.search).get('k');
    if (shared) {
      try {
        const skills = decode(shared);
        if (!state.skills.length || confirm('Paylaşılan kurulum yüklensin mi? Mevcut kurulumun değişir.')) {
          state.skills = skills;
          save();
          say(`Paylaşılan kurulum yüklendi (${skills.length} skill).`);
        }
      } catch (e) {
        say(e.message === 'sürüm' ? 'Bu bağlantı başka bir gem sürümüne ait, yüklenemedi.' : 'Geçersiz kurulum bağlantısı.');
      }
      history.replaceState({}, '', '/kurulum');
    }
    draw();
  };
})();
