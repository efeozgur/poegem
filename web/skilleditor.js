/* Skill + support düzenleyici (ortak parça): /kurulum ve /build adımları kullanır. Aynı kurallar:
   yalnız güvenilir veriyi gösterir (taban Spirit, relevance.py uyarıları, oyunun support önerileri), support çarpanı ya da DPS hesaplamaz.
   Bir skill'e en fazla 5 support, aynı kategoriden (I/II/III sürümleri) yalnız biri; slot sayısı 1-5; hedefe göre en iyileri ekle.
   Kullanım: SkillEditor.create(host, { skills: () => dizi, onChange, say, onDraw, charLevel }) -> { draw }.
   charLevel (isteğe bağlı): karakter seviyesi verilirse gem seviyesi şartı denetlenir ve yeni skill uygun seviyeyle eklenir.
   roles (isteğe bağlı, true): skill'e rol seçici eklenir (skill.role: main | side | utility); /build'in ağaç planlayıcısı kullanır. */
(() => {
  const MAX_SKILLS = 16, MAX_SUPPORTS = 5, DEFAULT_SLOTS = 5;
  // Oyunda elle en fazla 9 skill gem takılır (rehber bilgisi); eski kayıtlar ve PoB kodları için okuma sınırı MAX_SKILLS kalır.
  const SKILL_LIMIT = 9;
  // Hedefler; sıra paylaşım kodundaki bit sırasıdır ve goals.py'deki GOALS ile aynı anahtarları kullanır.
  const GOALS = [['ignite', _('Yakma (Ignite)')], ['freeze', _('Dondurma / Shatter')], ['shock', _('Şok')],
    ['bleed', _('Kanama')], ['poison', _('Zehir')], ['crit', _('Kritik')]];
  const GOAL_NAME = new Map(GOALS);
  const ROLES = [['main', _('Ana skill')], ['side', _('Yan skill')], ['utility', _('Hasarsız (aura/buff)')]];
  const details = new Map();     // gem kimliği -> /api/gem yanıtı

  /* ---- gem ayrıntısı (Spirit ve uyumlu support'lar /api/gem'den gelir) ---- */
  // Düzenleyiciler arasında ortak önbellek; yüklenince ilgili düzenleyiciler yeniden çizilir.
  const redraws = new Set();
  function detail(id) {
    if (!details.has(id)) {
      details.set(id, null);
      getGem(id).then(gem => { details.set(id, gem); redraws.forEach(fn => fn()); }, () => details.delete(id));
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

  // Gem'in baskın niteliği (soket rengi: Strength kırmızı, Dexterity yeşil, Intelligence mavi); yoksa boş.
  const ATTR = { Strength: 'str', Dexterity: 'dex', Intelligence: 'int' };
  const attrOf = g => { const top = Object.entries(g?.req || {}).filter(([, v]) => v > 0).sort((a, b) => b[1] - a[1])[0]; return top ? ATTR[top[0]] || '' : ''; };
  // Support'un sabit Spirit eki (Precision, Clarity, Vitality ... oyun verisinde spiritReservationFlat); çoğu support 0.
  function supportSpirit(gem) {
    const effect = gem?.effects?.[0];
    return effect ? effect.info[effect.levels[0]]?.spiritReservationFlat || 0 : 0;
  }
  // Skill'in toplam sabit Spirit'i: taban + takılı support'ların ekleri.
  const skillSpirit = skill => spiritOf(details.get(skill.gem), skill.level) + skill.supports.reduce((sum, id) => sum + supportSpirit(details.get(id)), 0);
  // Spirit havuzu ve verimlilik yüzdesi: kullanıcı girdisi, yalnız bu tarayıcıda hatırlanır.
  const spiritPrefs = (() => { try { return JSON.parse(localStorage.getItem('poegems.spirit')) || {}; } catch { return {}; } })();
  const saveSpirit = () => { try { localStorage.setItem('poegems.spirit', JSON.stringify(spiritPrefs)); } catch { /* yok say */ } };

  // Gem seviyesine göre gereken KARAKTER seviyesi (oyun verisindeki levelRequirement) ve verilen karakter seviyesinde alınabilen en yüksek gem seviyesi.
  function reqAt(gem, level) {
    const effect = gem?.effects[0];
    if (!effect) return 0;
    const lv = [...effect.levels].reverse().find(l => l <= level) ?? effect.levels[0];
    return effect.info[lv]?.levelRequirement || 0;
  }
  function bestLevel(gem, charLevel) {
    const levels = gem?.effects[0]?.levels || [1];
    return [...levels].reverse().find(l => reqAt(gem, l) <= charLevel) ?? levels[0];
  }

  /* ---- support kategorisi ---- */
  // Oyun bir skill'e aynı kategoriden yalnız bir support takmaya izin verir ("you already have 1 support of this category
  // socketed"). Sürümler (Elemental Armament I / II) aynı kategoridir; kategori adı sondaki romen rakamı atılmış addır.
  const family = id => {
    const name = byId.get(id)?.name || id;
    return name.replace(/ (?:I{1,3}|IV|V)$/, '');
  };
  // Kategori: oyunun verdiği (bazı support'lar iki kategoride); family yalnız aynı gem'in sürümlerini birleştirir.
  const cats = id => byId.get(id)?.family?.length ? byId.get(id).family : [family(id)];
  const familiesOf = skill => new Set(skill.supports.flatMap(cats));
  const sameFamily = (skill, id) => skill.supports.find(other => other !== id && cats(other).some(c => cats(id).includes(c)));

  /* ---- hedefler ---- */
  // Support'un seçili hedeflerle eşleşen anahtarları (goals.py'nin etiketi, /api/index ile gelir).
  const hitsOf = (skill, id) => (byId.get(id)?.goals || []).filter(key => skill.goals.includes(key));
  const goalTitle = hits => _('Seçtiğin hedefle eşleşiyor: {0} (oyun metnindeki sözcüklere göre)', hits.map(key => GOAL_NAME.get(key)).join(', '));
  // Uyumlu support'ları sıralar: önce hedef eşleşmesi çok olanlar, sonra rankSupports'un sırası (oyun önerisi, %önerilir, ad).
  const rankFor = (skill, list, gem) => rankSupports(list, gem)
    .map((g, i) => [g, i]).sort((a, b) => hitsOf(skill, b[0].id).length - hitsOf(skill, a[0].id).length || a[1] - b[1]).map(([g]) => g);


  // Boş slotları en iyiden başlayarak doldurmak için seçilecek support'lar (UI'sız). Sıra: seçili hedeflerle eşleşenler, sonra
  // (kind verildiyse) o türdekiler, sonra güçlü adaylar (oyun önerisi ya da yüksek yüzde), aralarında başka skill'de TAKILI OLMAYANLAR.
  // others: diğer skill'ler (oyun aynı support'u birden çok skill'e takmaya izin verir, bu yalnız çeşitlilik içindir; `once` olanlar (Lineage, Spirit rezerve eden) hariç,
  // onlar ikinci kez hiç alınmaz). banned: alınmayacak aileler. Uyarılı olanlar ve aynı kategoriden ikinci sürümler alınmaz.
  function pickSupports(skill, gem, { others = [], kind = '', banned = new Set(), allow = () => true } = {}) {
    const room = skill.slots - skill.supports.length;
    const rec = new Set(gem.recommended || []), taken = familiesOf(skill), have = new Set(skill.supports);
    const used = new Set(others.flatMap(s => s.supports.map(family)));
    const single = g => g.once || g.tags.includes('Lineage');
    const good = (g, floor) => hitsOf(skill, g.id).length || rec.has(g.id) || (gem.fit?.[g.id] ?? 0) >= floor;
    const score = g => [hitsOf(skill, g.id).length, kind && g.kinds?.includes(kind) && good(g, 10) ? 1 : 0,
      good(g, 20) ? 1 : 0, used.has(family(g.id)) ? 0 : 1];
    const pool = gem.supports.map(id => byId.get(id)).filter(g => g && !have.has(g.id) && !gem.warn?.[g.id] && !hidden(g) && allow(g)
      && !banned.has(family(g.id)) && !(single(g) && used.has(family(g.id)))
      // Hedefi, oyun önerisi ya da yüzdesi olmayan support boş yere eklenmez.
      && (hitsOf(skill, g.id).length || rec.has(g.id) || gem.fit?.[g.id] !== undefined));
    const ranked = rankSupports(pool, gem).map((g, i) => ({ g, key: [...score(g), -i] }))
      .sort((a, b) => { const n = a.key.findIndex((v, j) => v !== b.key[j]); return n < 0 ? 0 : b.key[n] - a.key[n]; });
    const picks = [], counts = { goal: 0, rec: 0, guess: 0 };
    for (const { g } of ranked) {
      if (picks.length >= room) break;
      if (cats(g.id).some(c => taken.has(c))) continue;
      cats(g.id).forEach(c => taken.add(c));
      picks.push(g.id);
      counts[hitsOf(skill, g.id).length ? 'goal' : rec.has(g.id) ? 'rec' : 'guess']++;
    }
    return { picks, counts, room };
  }

  // Kombinasyon türleri; anahtarlar goals.py'deki KINDS ile aynı ('' = dengeli).
  const COMBOS = [['', _('Dengeli')], ['damage', _('Hasar')], ['ailment', _('Ailment (yakma, dondurma, şok…)')], ['utility', _('Kullanım (cooldown, maliyet, alan…)')]];

  // Silah şartı: build'de seçilen silahla (bow, crossbow, spear, quarterstaff, mace, sword, dagger, talisman, caster) kullanılabilir mi?
  // Gem'in weapon alanı virgüllü seçenek listesidir ("Spear, Bow"). Kalkan skill'leri tek el silahlarla sayılır.
  const MELEE = ['spear', 'quarterstaff', 'mace', 'sword', 'dagger', 'talisman'];
  function weaponOk(text, weapon) {
    return text.split(',').some(part => {
      if (/shield/i.test(part) && !/dagger/i.test(part)) return ['mace', 'sword', 'spear', 'dagger', 'caster'].includes(weapon);
      if (/martial/i.test(part)) {
        if (/non-Talisman/i.test(part) && weapon === 'talisman') return false;
        return /melee/i.test(part) ? MELEE.includes(weapon) : weapon !== 'caster';
      }
      return new RegExp(`\\b${weapon}`, 'i').test(part);
    });
  }

  // Bir skill gem'i bu karakter için önerilebilir mi: kesilebilir olmalı; silah istiyorsa seçili silaha, istemiyorsa niteliğe uymalı.
  function usable(g, { attrs = null, weapon = '' } = {}) {
    if (g.tier === 0) return false;
    if (weapon && g.weapon) return weaponOk(g.weapon, weapon);
    if (weapon === 'dagger' && g.tags.includes('Trap')) return true;
    const top = Math.max(0, ...Object.values(g.req));
    return !attrs || !top || Object.keys(g.req).some(k => g.req[k] === top && attrs.includes(k));
  }

  function create(host, opts) {
    const ui = { slot: null, query: '', combo: null, sets: null };
    const opened = new Set();      // açıklama paneli açık skill nesneleri (sıra değişse de doğru kalır)
    const skills = () => opts.skills();
    const say = text => opts.say?.(text);
  /* ---- değişiklikler ---- */
  function changed() { ui.sets = null; opts.onChange?.(); draw(); }
  // Spectre ve Companion'dan (farklı yaratıklarla) birden çok olabilir.
  const repeated = id => !/^(Spectre|Companion):/.test(byId.get(id)?.name || '') && skills().some(s => s.gem === id);
  const othersOf = skill => skills().filter(s => s !== skill);
  // Karakterde tek olan support'u (Lineage, Spirit rezerve eden) taşıyan başka skill; yoksa undefined.
  const holderOf = (skill, id) => byId.get(id)?.once ? othersOf(skill).find(s => s.supports.includes(id)) : undefined;
  const takenText = holder => _('Bu support karakterde yalnız bir skill\'e takılabilir; şu anda {0} üzerinde.', byId.get(holder.gem)?.name || holder.gem);
  function addGem(id, slot) {
    if (slot < 0) {
      if (skills().length >= SKILL_LIMIT) return say(_('En fazla {0} skill eklenebilir.', SKILL_LIMIT));
      if (repeated(id)) return say(_('Aynı skill gem karakterde iki kez takılamaz.'));
      const fresh = { gem: id, level: 20, supports: [], slots: DEFAULT_SLOTS, goals: [], role: opts.roles ? nextRole(skills()) : 'main' };
      skills().push(fresh);
      // Karakter seviyesi biliniyorsa (build adımı) gem, o seviyede alınabilen en yüksek seviyeyle eklenir.
      if (opts.charLevel) getGem(id).then(gem => { fresh.level = bestLevel(gem, opts.charLevel()); opts.onChange?.(); draw(); }, () => {});
    } else {
      const skill = skills()[slot];
      const clash = sameFamily(skill, id);
      if (clash) return say(_('Bu skill\'de zaten aynı kategoriden bir support var ({0}); oyun ikincisine izin vermez.', byId.get(clash).name));
      if (skill.supports.length >= skill.slots) return say(_('Slot dolu ({0}/{1}); slot sayısını artır ya da bir support çıkar.', skill.supports.length, skill.slots));
      const holder = holderOf(skill, id);
      if (holder) return say(takenText(holder));
      skill.supports.push(id);
    }
    ui.slot = null;
    say('');
    changed();
  }
  // Boş slotları doldurur (pickSupports) ve ne kadarının hedeften, öneriden, tahminden geldiğini söyler. DPS sıralaması değildir.
  function autoFill(slot) {
    const skill = skills()[slot], gem = detail(skill.gem);
    if (!gem) return say(_('Skill bilgisi yükleniyor, birazdan tekrar dene.'));
    const room = skill.slots - skill.supports.length;
    if (room <= 0) return say(_('Slot dolu ({0}/{1}); slot sayısını artır ya da bir support çıkar.', skill.supports.length, skill.slots));
    const { picks, counts } = pickSupports(skill, gem, { others: othersOf(skill) });
    if (!picks.length) return say(_('Eklenecek uygun support bulunamadı.'));
    skill.supports.push(...picks);
    opened.add(skill);
    const parts = [counts.goal && _('{0} hedefle eşleşen', counts.goal), counts.rec && _('{0} oyun önerisi', counts.rec), counts.guess && _('{0} benzer skill\'lerden tahmin', counts.guess)].filter(Boolean);
    say(_('{0} support eklendi ({1})', picks.length, parts.join(' + ')) + (picks.length < room ? _('; yalnız {0} uygun support bulundu.', picks.length) : '.'));
    changed();
  }

  // Slot sayısını değiştirir: azalırsa sondaki fazla support'lar çıkarılır (slotlar kapanır), artarsa yeni slotlar açılır.
  function setSlots(skill, count) {
    skill.slots = Math.min(MAX_SUPPORTS, Math.max(1, count));
    const cut = skill.supports.splice(skill.slots);
    say(cut.length ? _('Slot {0}\'e düşürüldü; sondaki {1} support çıkarıldı ({2}).', skill.slots, cut.length, cut.map(id => byId.get(id)?.name || id).join(', ')) : '');
    changed();
  }

  /* ---- kombinasyonlar: skill'in tüm slotları için birkaç alternatif set; "Bunu kullan" denmeden hiçbir şey değişmez ---- */
  const comboPicks = (skill, gem, kind, banned) => pickSupports({ ...skill, supports: [] }, gem, { others: othersOf(skill), kind, banned }).picks;
  function comboBox(i) {
    const skill = skills()[i], gem = detail(skill.gem);
    if (!gem) return el('div', { className: 'explain' }, el('p', { className: 'hint', textContent: _('Yükleniyor…') }));
    ui.sets ||= COMBOS.map(([kind, label]) => ({ kind, label, banned: new Set(), picks: comboPicks(skill, gem, kind, new Set()) }));
    const shown = new Set();
    const rows = ui.sets.map(set => {
      const key = [...set.picks].sort().join();
      if (!set.picks.length || shown.has(key)) return null;
      shown.add(key);
      const next = () => {
        set.picks.forEach(id => set.banned.add(family(id)));
        set.picks = comboPicks(skill, gem, set.kind, set.banned);
        if (set.picks.length < skill.slots) { set.banned.clear(); set.picks = comboPicks(skill, gem, set.kind, set.banned); }   // bitti: başa dön
        draw();
      };
      return el('div', { className: 'combo' }, el('b', { textContent: set.label }),
        el('div', { className: 'supchips' }, ...set.picks.map(id => el('span', { className: 'supchip' }, icon(byId.get(id)?.icon),
          el('a', { href: href(id), textContent: byId.get(id)?.name || id }), fitChip(id, gem)))),
        el('div', { className: 'supchips' },
          el('button', { className: 'chip primary', textContent: _('Bunu kullan'), title: _('Takılı support\'ların yerine bu seti takar'),
            onclick: () => { skill.supports = [...set.picks]; ui.combo = null; opened.add(skill); say(_('{0} seti takıldı.', set.label)); changed(); } }),
          el('button', { className: 'chip', textContent: _('↻ Başkası'), title: _('Bu türden farklı support\'larla yeni bir set'), onclick: next })));
    });
    return el('div', { className: 'explain' }, ...rows,
      el('p', { className: 'sub explain-note', textContent: _('Setler oyunun önerilerine ve metinlerindeki sözcüklere dayanır, DPS hesabı değildir. Başka skill\'de takılı support\'lar geri plana alınır.') }));
  }

  /* ---- gem seçici ---- */
  function pickerBox(slot) {
    const skillGem = slot < 0 ? null : detail(skills()[slot].gem);
    const input = el('input', {
      className: 'box', autocomplete: 'off', value: ui.query,
      placeholder: slot < 0 ? _('Skill ara…') : _('Support ara…'),
    });
    const list = el('div', { className: 'pickres' });
    // Sınıfın nitelikleri (opts.attrs) verilmişse: niteliksiz gem'ler + baskın niteliği sınıfınkilerden biri olanlar. Kısıt değil, "Tümü" ile açılır.
    const mine = slot < 0 ? opts.attrs?.() : null;
    const dominant = g => { const top = Math.max(0, ...Object.values(g.req)); return top ? Object.keys(g.req).filter(k => g.req[k] === top) : []; };
    const attrOk = g => { const d = dominant(g); return !mine || !d.length || d.some(k => mine.includes(k)); };
    // Build'de (opts.attrs): silah seçiliyse silah isteyen skill'de silaha, diğerlerinde niteliğe bakılır; tier 0 (kesilemeyen) gizlenir.
    const filtered = slot < 0 && Boolean(opts.attrs), weapon = filtered ? opts.weapon?.() || '' : '';
    // Seçilen silahın skill'leri listenin başına gelir. Trap'ler silah istemez ama oyunda "Dagger & Trap" grubundadır (hançer seçimi).
    const preferred = g => Boolean(weapon) && g.tier !== 0 && (g.weapon ? weaponOk(g.weapon, weapon) : weapon === 'dagger' && g.tags.includes('Trap'));
    // Sıra: silaha özel olanlar (adı şartta geçen ya da hançerde trap), sonra genel şartlılar (Any Martial, kalkan), sonra diğerleri.
    const order = g => !preferred(g) ? 0 : !g.weapon || new RegExp(`\\b${weapon}`, 'i').test(g.weapon) ? 2 : 1;
    const problem = g => !filtered || preferred(g) ? '' : g.tier === 0 ? 'kesilemez' : weapon && g.weapon ? (weaponOk(g.weapon, weapon) ? '' : 'silah') : attrOk(g) ? '' : 'nitelik';
    const fits = g => !problem(g);
    const total = filtered ? index.filter(g => !g.support).length : 0, shown = filtered ? index.filter(g => !g.support && fits(g)).length : 0;
    const PROBLEM = { 'kesilemez': [_('⚠ gem olarak kesilemez'), _('Silah, eşya ya da ascendancy ile gelen skill\'ler.')], silah: [_('⚠ silah uyumsuz'), _('Seçtiğin silahla kullanılamaz.')],
      nitelik: [_('⚠ nitelik uyumsuz'), _('Baskın niteliği sınıfınkilerden değil (gem\'ler sınıfa bağlı değildir, yine de takılabilir).')] };
    let saved = false; try { saved = localStorage.getItem('poegems.allskills') === '1'; } catch { /* kayıt yok */ }
    const all = el('input', { type: 'checkbox', checked: saved || !filtered, onchange: () => { try { localStorage.setItem('poegems.allskills', all.checked ? '1' : '0'); } catch { /* kayıt yok */ } paint(); } });
    const paint = () => {
      ui.query = input.value;
      const q = foldTr(input.value.trim());
      let pool;
      if (slot < 0) pool = index.filter(g => !g.support && (all.checked || fits(g))).sort((a, b) => order(b) - order(a));
      else if (!skillGem) { list.replaceChildren(el('p', { className: 'hint', textContent: _('Yükleniyor…') })); return; }
      else {
        const taken = familiesOf(skills()[slot]);  // aynı kategoriden takılı olanın diğer sürümleri gösterilmez
        pool = rankFor(skills()[slot], skillGem.supports.map(id => byId.get(id)).filter(g => g && !cats(g.id).some(c => taken.has(c))), skillGem);
      }
      const found = pool.filter(g => !q || foldTr(g.name).includes(q)), rows = found.slice(0, 40);
      list.replaceChildren(...(rows.length ? rows.map(g => {
        const warn = skillGem?.warn?.[g.id], hits = slot >= 0 ? hitsOf(skills()[slot], g.id) : [];
        const holder = slot >= 0 ? holderOf(skills()[slot], g.id) : undefined;
        const row = el('button', { className: 'pickrow' + (warn || holder ? ' weak' : '') }, icon(g.icon), el('span', { textContent: g.name }),
          holder ? el('small', { textContent: _('⚠ {0} üzerinde takılı', byId.get(holder.gem)?.name || holder.gem), title: takenText(holder) }) : null,
          hits.length ? el('span', { className: 'goalmark', textContent: '🎯', title: goalTitle(hits) }) : null,
          slot < 0 && !fits(g) ? el('small', { textContent: PROBLEM[problem(g)][0], title: PROBLEM[problem(g)][1] }) : null,
          warn ? el('small', { textContent: _('⚠ {0} hasarı gerekir', warn), title: _('Bu skill kendi başına bu hasarı vermiyor; support boşa gidebilir.') }) : null,
          g.video ? el('span', { className: 'vidbadge', textContent: '▶', title: _('Skill önizleme videosu var') }) : null,
          fitChip(g.id, skillGem));
        row.onclick = () => addGem(g.id, slot);
        return row;
      }) : [el('p', { className: 'hint', textContent: _('Sonuç yok.') })]),
        ...(found.length > rows.length ? [el('p', { className: 'hint', textContent: _('{0} sonuçtan ilk {1} tanesi; daraltmak için adını yaz.', found.length, rows.length) })] : []));
    };
    input.oninput = paint;
    paint();
    if (slot < 0 || skillGem) queueMicrotask(() => input.focus());
    return el('div', { className: 'pick' }, input,
      filtered ? el('label', { className: 'sub allskills', title: _('Skill gem\'ler sınıfa bağlı değildir; bu süzgeç silah ve nitelik şartına göredir.') }, all,
        _(' Tüm skilleri göster ({0}); kapalıyken {1} skill: ', total, shown) + [weapon && _('seçtiğin silaha uyanlar'),
          mine && _('{0}sınıfın niteliğine ({1}) uyanlar', weapon ? _('silah istemeyenlerden ') : '', mine.map(k => ({ Strength: 'Str', Dexterity: 'Dex', Intelligence: 'Int' }[k])).join('+')),
          _('kesilemeyenler gizli')].filter(Boolean).join(', ')) : null,
      slot < 0 ? el('p', { className: 'sub', textContent: _('▶ işaretli skill\'lerin önizleme videosu var.') }) : null,
      slot >= 0 && skillGem?.fit && Object.keys(skillGem.fit).length ? el('p', { className: 'sub', textContent: FIT_NOTE }) : null, list);
  }

  /* ---- açıklama paneli: oyunun kendi metinleri (DPS ya da toplam katkı hesabı yok) ---- */
  function explainPanel(skill, gem) {
    const parts = [];
    if (!gem) return el('div', { className: 'explain' }, el('p', { className: 'hint', textContent: _('Yükleniyor…') }));
    parts.push(el('h3', { textContent: _('Bu skill ne yapar') }),
      el('div', { className: 'explain-text' }, gem.effects[0].description ? tx(gem, gem.effects[0].description) : el('em', { textContent: _('Açıklama yok.') })),
      ...effectBody(gem, gem.effects[0], skill.level));
    if (skill.supports.length) {
      parts.push(el('h3', { textContent: _('Support\'lar ne katıyor ({0})', skill.supports.length) }));
      for (const id of skill.supports) {
        const meta = byId.get(id), sup = detail(id), warn = gem.warn?.[id];
        parts.push(el('div', { className: 'explain-sup' + (warn ? ' weak' : '') },
          el('div', { className: 'explain-suphead' }, icon(meta?.icon), el('a', { href: meta ? href(id) : '#', textContent: meta?.name || id }),
            hitsOf(skill, id).length ? el('span', { className: 'goalmark', textContent: '🎯', title: goalTitle(hitsOf(skill, id)) }) : null,
            warn ? el('small', { textContent: _('⚠ {0} hasarı gerekir', warn), title: _('Bu skill kendi başına bu hasarı vermiyor; support boşa gidebilir.') }) : null,
            fitChip(id, gem)),
          sup ? el('div', { className: 'explain-body' },
            sup.effects[0].description ? el('div', { className: 'explain-text' }, tx(sup, sup.effects[0].description)) : null,
            ...effectBody(sup, sup.effects[0], 1))
            : el('p', { className: 'hint', textContent: _('Yükleniyor…') })));
      }
    } else {
      parts.push(el('p', { className: 'hint', textContent: _('Henüz support yok. "+ Support" ya da "⭐ En iyileri ekle" ile ekle; her support\'un katkısı burada açıklanır.') }));
    }
    parts.push(el('p', { className: 'sub explain-note', textContent: _('Oyunun kendi metinleridir; toplam hasar ya da DPS hesabı değildir. Birden fazla "daha fazla hasar" çarpanı birbirini çarpar, burada toplanmaz. Otomatik seçim (🎯 hedef, ⭐ oyun önerisi, % tahmin) oyun metnindeki sözcüklere ve oyunun önerilerine dayanır, güç sıralaması değildir.') }));
    return el('div', { className: 'explain' }, ...parts);
  }

  /* ---- skill satırı ---- */
  function skillSlot(skill, i) {
    const meta = byId.get(skill.gem), gem = detail(skill.gem);
    const spirit = spiritOf(gem, skill.level);
    const level = el('input', { type: 'number', className: 'lvl', min: 1, max: gem?.maxLevel || 40, value: skill.level, title: _('Gem seviyesi') });
    const slots = el('input', { type: 'number', className: 'lvl', min: 1, max: MAX_SUPPORTS, value: skill.slots,
      title: _('Bu skill\'de açık support slotu sayısı (ekipman ve pasiflerle değişir)') });
    slots.onchange = () => setSlots(skill, Math.round(+slots.value) || DEFAULT_SLOTS);
    level.onchange = () => { skill.level = Math.min(+level.max, Math.max(1, Math.round(+level.value) || 1)); changed(); };
    const mini = (text, title, onclick, disabled = false) => el('button', { className: 'mini', textContent: text, title, onclick, disabled });
    const swap = delta => () => { [skills()[i], skills()[i + delta]] = [skills()[i + delta], skills()[i]]; changed(); };
    // Support soketleri (oyundaki gibi): dolu soket gem simgesiyle, boş soket "+" ile, kapalı soket 🔒 ile.
    const filled = skill.supports.map((id, j) => {
      const support = byId.get(id), warn = gem?.warn?.[id], clash = sameFamily(skill, id);
      const hits = hitsOf(skill, id);
      return el('div', { className: 'pl-socket filled attr-' + attrOf(support) + (warn || clash ? ' weak' : ''),
        title: clash ? _('⚠ Aynı kategoriden iki support ({0}); oyun bunu kabul etmez.', byId.get(clash).name) : warn ? _('⚠ {0} hasarı gerekir', warn) : hits.length ? goalTitle(hits) : (support?.name || id) },
        el('a', { className: 'pl-gem', href: href(id), title: support?.name || id }, icon(support?.icon), hits.length ? el('span', { className: 'goalmark', textContent: '🎯' }) : null),
        el('span', { className: 'pl-name', textContent: support?.name || id }),
        el('button', { type: 'button', className: 'pl-x', textContent: '×', title: _('Kaldır'), ariaLabel: _('Kaldır'), onclick: () => { skill.supports.splice(j, 1); changed(); } }));
    });
    const sockets = Array.from({ length: MAX_SUPPORTS - skill.supports.length }, (_unused, k) => {
      const at = skill.supports.length + k;
      return at < skill.slots
        ? el('button', { type: 'button', className: 'pl-socket empty', title: _('Support eklemek için tıkla'),
          onclick: () => { ui.slot = i; ui.query = ''; draw(); } }, el('span', { className: 'pl-gem', textContent: '+' }), el('span', { className: 'pl-name', textContent: _('boş slot') }))
        : el('button', { type: 'button', className: 'pl-socket closed', title: _('Tıkla: slot sayısını {0} yap', at + 1),
          onclick: () => setSlots(skill, at + 1) }, el('span', { className: 'pl-gem', textContent: '🔒' }), el('span', { className: 'pl-name', textContent: _('kapalı') }));
    });
    const adding = ui.slot === i;
    function roleSelect(skill) {
      const select = el('select', { className: 'rolesel', title: _('Pasif ağaç önerisinde bu skill\'in ağırlığı') },
        ...ROLES.map(([key, label]) => el('option', { value: key, textContent: label })));
      select.value = skill.role || 'main';
      select.onchange = () => { skill.role = select.value; changed(); };
      return select;
    }
    const levelWarning = (skill, gem) => {
      const limit = opts.charLevel?.(), need = limit && gem ? reqAt(gem, skill.level) : 0;
      return need > limit ? el('div', { className: 'sub warn' }, _('⚠ Gem sv {0} için karakter sv {1} gerekir (bu adım sv {2}\'e kadar). ', skill.level, need, limit),
        el('button', { className: 'chip', textContent: _('Sv {0}\'e indir', bestLevel(gem, limit)), onclick: () => { skill.level = bestLevel(gem, limit); changed(); } })) : null;
    };
    const tagLine = (meta?.tags || []).slice(0, 4).join(' · ');
    const main = el('div', { className: 'pl-main attr-' + attrOf(meta) },
      el('a', { className: 'pl-gem big', href: href(skill.gem), title: meta?.name || skill.gem }, icon(meta?.icon)), el('span', { className: 'pl-name', textContent: 'Skill' }));
    const labelled = (text, title, input) => el('label', { className: 'pl-field', title }, el('span', { textContent: text }), input);
    return el('div', { className: 'skillslot pl-card' },
      meta?.icon ? el('div', { className: 'pl-bg', style: `background-image:url("${meta.icon}")` }) : null, el('div', { className: 'pl-shade' }),
      el('i', { className: 'pl-corner tl' }), el('i', { className: 'pl-corner tr' }), el('i', { className: 'pl-corner bl' }), el('i', { className: 'pl-corner br' }),
      el('div', { className: 'pl-head' },
        el('div', { className: 'pl-title', lang: 'en' }, el('a', { href: href(skill.gem), textContent: meta?.name || skill.gem }), el('small', { className: 'sub', textContent: tagLine })),
        el('div', { className: 'pl-ctrls' },
          labelled(_('Gem seviyesi'), _('Gem seviyesi'), level), labelled(_('Açık slot'), _('Bu skill\'de açık support slotu sayısı (ekipman ve pasiflerle değişir)'), slots),
          opts.roles ? roleSelect(skill) : null,
          mini('↑', _('Yukarı'), swap(-1), i === 0), mini('↓', _('Aşağı'), swap(1), i === skills().length - 1),
          mini('✕', _('Skill\'i kaldır'), () => { skills().splice(i, 1); ui.slot = null; changed(); }))),
      el('div', { className: 'pl-block' },
        el('div', { className: 'pl-label' }, el('b', { textContent: _('Support soketleri') }), el('span', { className: 'sub slotcount', textContent: `${skill.supports.length}/${skill.slots}` })),
        el('div', { className: 'pl-chain' }, main, ...filled, ...sockets),
        el('div', { className: 'pl-actions' },
          el('button', { type: 'button', className: 'chip pl-btn', textContent: adding ? _('Kapat') : _('➕ Support ekle'),
            onclick: () => { ui.slot = adding ? null : i; ui.query = ''; draw(); } }),
          gem?.supports?.length ? el('button', { type: 'button', className: 'chip pl-btn', textContent: _('⭐ En iyileri ekle'),
            title: _('Boş slotları doldurur: önce seçtiğin hedefle eşleşenler, sonra oyunun önerdikleri, sonra benzer skill\'lerde en sık önerilenler. DPS sıralaması değildir.'),
            onclick: () => autoFill(i) }) : null,
          gem?.supports?.length ? el('button', { type: 'button', className: 'chip pl-btn', textContent: ui.combo === skill ? _('Kombinasyonları kapat') : _('🎲 Kombinasyonlar'),
            title: _('Bu skill için birkaç farklı support seti gösterir'),
            onclick: () => { ui.combo = ui.combo === skill ? null : skill; ui.sets = null; draw(); } }) : null,
          el('button', { type: 'button', className: 'chip pl-btn explain-toggle', textContent: opened.has(skill) ? _('Açıklamayı gizle') : _('📖 Açıklama'),
            title: _('Skill ne yapar, support\'lar kuruluma ne katar'),
            onclick: () => { opened.has(skill) ? opened.delete(skill) : opened.add(skill); draw(); } }))),
      ui.combo === skill ? comboBox(i) : null,
      spirit ? el('div', { className: 'spirit', textContent: skillSpirit(skill) > spirit ? _('Spirit: {0} (taban {1} + support {2})', skillSpirit(skill), spirit, skillSpirit(skill) - spirit) : _('Spirit: {0} (taban)', spirit) }) : null,
      ...Anti.check(meta, skill.supports, byId).map(p => el('div', { className: 'sub warn anti-' + p.level, textContent: p.text,
        title: _('Oyun metninden çıkarıldı; oyunda doğrulanmadı.') })),
      levelWarning(skill, gem),
      el('div', { className: 'goalbar pl-goal' }, el('span', { className: 'sub', textContent: _('Ne istiyorsun?') }),
        ...GOALS.map(([key, label]) => el('button', { type: 'button', className: 'chip' + (skill.goals.includes(key) ? ' on' : ''), textContent: label,
          title: _('Seçince bu hedefle eşleşen support\'lar öne alınır (oyun metnindeki sözcüklere göre)'),
          onclick: () => { skill.goals = skill.goals.includes(key) ? skill.goals.filter(k => k !== key) : [...skill.goals, key]; changed(); } }))),
      opened.has(skill) ? explainPanel(skill, gem) : null,
      adding ? pickerBox(i) : null);
  }

  // Spirit toplamı + havuz çubuğu. Verimlilik: toplam / (1 + yüzde/100) tahmini (oyunun yuvarlaması ve skill başına hesabı değil).
  function spiritBox(total) {
    const eff = Math.max(0, Math.min(500, +spiritPrefs.eff || 0)), pool = Math.max(0, Math.min(2000, +spiritPrefs.pool || 0));
    const used = Math.ceil(total / (1 + eff / 100));
    const input = (key, title, max) => {
      const i = el('input', { type: 'number', className: 'lvl', min: 0, max, value: spiritPrefs[key] || '', placeholder: '0', title });
      i.onchange = () => { spiritPrefs[key] = Math.max(0, Math.min(max, Math.round(+i.value) || 0)); saveSpirit(); draw(); };
      return i;
    };
    const over = pool && used > pool;
    // Spirit küresi: dolu kısım kullanılan / havuz; havuz girilmediyse tam dolu ve toplam yazılı.
    const ratio = pool ? Math.min(1, used / pool) : total ? 1 : 0;
    const orb = el('div', { className: 'pl-orb' + (over ? ' over' : '') + (pool ? '' : ' nopool'), title: pool ? _('{0} / {1} Spirit', used, pool) : _('Spirit havuzunu gir') },
      el('div', { className: 'fill', style: `height:${Math.round(ratio * 100)}%` }),
      el('div', { className: 'num' }, el('b', { textContent: String(used) }), el('small', { textContent: pool ? `/ ${pool}` : 'Spirit' })));
    return el('div', { className: 'spirit-box pl-spirit' },
      orb,
      el('div', { className: 'pl-spiritinfo' },
        el('div', { className: 'spirit total', textContent: eff ? _('Toplam Spirit: {0} (verimlilikle ≈{1})', total, used) : _('Toplam Spirit: {0}', total) }),
        el('div', { className: 'pl-inputs' },
          el('label', {}, _('Spirit havuzun '), input('pool', _('Toplam Spirit miktarın (kampanya, ekipman, pasifler)'), 2000)),
          el('label', {}, _('Spirit verimliliği % '), input('eff', _('Toplam "increased reservation efficiency" yüzden (ekipman ve pasiflerden)'), 500))),
        over ? el('div', { className: 'sub warn', textContent: _('⛔ Spirit havuzunu {0} aşıyor; bu kurulum oyunda çalışmaz.', used - pool) }) : null,
        el('div', { className: 'sub', textContent: _('Taban değerler ve support ekleri; ekipman ve pasif çarpanları dahil değildir, verimlilik tahmindir.') })));
  }

  // Takılı support'ların istediği nitelik toplamı.
  function needLine() {
    const text = BuildSummary.needText(BuildSummary.supportNeed(skills().flatMap(s => s.supports.map(id => byId.get(id)))));
    return text ? el('div', { className: 'sub', textContent: _('Support\'ların istediği nitelik: {0} (her support rengindeki nitelikten 5 ister).', text) }) : null;
  }

  function draw() {
    const total = skills().reduce((sum, s) => sum + skillSpirit(s), 0);
    skills().forEach(s => s.supports.forEach(detail));   // support Spirit eki için ayrıntıları yükle
    const warned = skills().reduce((sum, s) => sum + s.supports.filter(id => details.get(s.gem)?.warn?.[id]).length, 0);
    const clashes = skills().reduce((sum, s) => sum + s.supports.filter(id => sameFamily(s, id)).length, 0);
    const supports = skills().reduce((sum, s) => sum + s.supports.length, 0);
    const adding = ui.slot === -1;
    opts.onDraw?.({ skills: skills().length, supports });
    put(host,
      ...(skills().length ? [] : [el('p', { className: 'hint', textContent: _('Henüz skill yok. "+ Skill ekle" ile başla, sonra her skill\'e support seç.') })]),
      ...skills().map(skillSlot),
      el('button', { className: 'chip', textContent: adding ? _('Kapat') : _('+ Skill ekle'),
        onclick: () => { ui.slot = adding ? null : -1; ui.query = ''; draw(); } }),
      adding ? pickerBox(-1) : null,
      total ? spiritBox(total) : null,
      needLine(),
      clashes ? el('div', { className: 'sub warn', textContent: _('⚠ {0} support aynı kategoriden başka bir support\'la birlikte takılı; oyun bir skill\'e kategori başına tek support kabul eder.', clashes) }) : null,
      warned ? el('div', { className: 'sub warn', textContent: _('⚠ {0} support bu skill\'de boşa gidebilir (kırmızı çerçeveli).', warned) }) : null,
      ...Anti.build(skills(), byId).map(p => el('div', { className: 'sub warn anti-' + p.level, textContent: p.text })));
  }

    redraws.add(draw);
    return { draw, ui, opened, destroy: () => redraws.delete(draw) };
  }

  // Yeni eklenen skill'in rolü: listede Ana skill varsa Yan skill (her skill Ana olunca pasif ağaç puanları dağılıyordu).
  function nextRole(list) { return list.some(s => (s.role || 'main') === 'main') ? 'side' : 'main'; }

  // Planın toplam Spirit'i (taban + support ekleri); gem ayrıntıları yüklendikçe doğrulaşır.
  const totalSpirit = list => list.reduce((sum, s) => sum + skillSpirit(s), 0);
  window.SkillEditor = { totalSpirit, reqAt, nextRole, create, GOALS, MAX_SKILLS, MAX_SUPPORTS, DEFAULT_SLOTS, bestLevel, pickSupports, usable };
})();
