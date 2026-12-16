/* Skill + support düzenleyici (ortak parça): /kurulum ve /build adımları kullanır. Aynı kurallar:
   yalnız güvenilir veriyi gösterir (taban Spirit, relevance.py uyarıları, oyunun support önerileri), support çarpanı ya da DPS hesaplamaz.
   Bir skill'e en fazla 5 support, aynı kategoriden (I/II/III sürümleri) yalnız biri; slot sayısı 1-5; hedefe göre en iyileri ekle.
   Kullanım: SkillEditor.create(host, { skills: () => dizi, onChange, say, onDraw, charLevel }) -> { draw }.
   charLevel (isteğe bağlı): karakter seviyesi verilirse gem seviyesi şartı denetlenir ve yeni skill uygun seviyeyle eklenir.
   roles (isteğe bağlı, true): skill'e rol seçici eklenir (skill.role: main | side | utility); /build'in ağaç planlayıcısı kullanır. */
(() => {
  const MAX_SKILLS = 16, MAX_SUPPORTS = 5, DEFAULT_SLOTS = 5;
  // Hedefler; sıra paylaşım kodundaki bit sırasıdır ve goals.py'deki GOALS ile aynı anahtarları kullanır.
  const GOALS = [['ignite', 'Yakma (Ignite)'], ['freeze', 'Dondurma / Shatter'], ['shock', 'Şok'],
    ['bleed', 'Kanama'], ['poison', 'Zehir'], ['crit', 'Kritik']];
  const GOAL_NAME = new Map(GOALS);
  const ROLES = [['main', 'Ana skill'], ['side', 'Yan skill'], ['utility', 'Hasarsız (aura/buff)']];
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
  const familiesOf = skill => new Set(skill.supports.map(family));
  const sameFamily = (skill, id) => skill.supports.find(other => other !== id && family(other) === family(id));

  /* ---- hedefler ---- */
  // Support'un seçili hedeflerle eşleşen anahtarları (goals.py'nin etiketi, /api/index ile gelir).
  const hitsOf = (skill, id) => (byId.get(id)?.goals || []).filter(key => skill.goals.includes(key));
  const goalTitle = hits => `Seçtiğin hedefle eşleşiyor: ${hits.map(key => GOAL_NAME.get(key)).join(', ')} (oyun metnindeki sözcüklere göre)`;
  // Uyumlu support'ları sıralar: önce hedef eşleşmesi çok olanlar, sonra rankSupports'un sırası (oyun önerisi, %önerilir, ad).
  const rankFor = (skill, list, gem) => rankSupports(list, gem)
    .map((g, i) => [g, i]).sort((a, b) => hitsOf(skill, b[0].id).length - hitsOf(skill, a[0].id).length || a[1] - b[1]).map(([g]) => g);


  // Boş slotları en iyiden başlayarak doldurmak için seçilecek support'lar (UI'sız): önce seçili hedeflerle eşleşenler, sonra oyunun
  // önerdikleri, sonra benzer skill'lerde en sık önerilenler. Uyarılı olanlar ve aynı kategoriden ikinci sürümler alınmaz.
  function pickSupports(skill, gem) {
    const room = skill.slots - skill.supports.length;
    const rec = new Set(gem.recommended || []), taken = familiesOf(skill), have = new Set(skill.supports);
    const pool = gem.supports.map(id => byId.get(id)).filter(g => g && !have.has(g.id) && !gem.warn?.[g.id] && !hidden(g)
      // Hedefi, oyun önerisi ya da yüzdesi olmayan support boş yere eklenmez.
      && (hitsOf(skill, g.id).length || rec.has(g.id) || gem.fit?.[g.id] !== undefined));
    const picks = [], counts = { goal: 0, rec: 0, guess: 0 };
    for (const g of rankFor(skill, pool, gem)) {
      if (picks.length >= room) break;
      if (taken.has(family(g.id))) continue;
      taken.add(family(g.id));
      picks.push(g.id);
      counts[hitsOf(skill, g.id).length ? 'goal' : rec.has(g.id) ? 'rec' : 'guess']++;
    }
    return { picks, counts, room };
  }

  function create(host, opts) {
    const ui = { slot: null, query: '' };
    const opened = new Set();      // açıklama paneli açık skill nesneleri (sıra değişse de doğru kalır)
    const skills = () => opts.skills();
    const say = text => opts.say?.(text);
  /* ---- değişiklikler ---- */
  function changed() { opts.onChange?.(); draw(); }
  function addGem(id, slot) {
    if (slot < 0) {
      if (skills().length >= MAX_SKILLS) return say(`En fazla ${MAX_SKILLS} skill eklenebilir.`);
      const fresh = { gem: id, level: 20, supports: [], slots: DEFAULT_SLOTS, goals: [], role: 'main' };
      skills().push(fresh);
      // Karakter seviyesi biliniyorsa (build adımı) gem, o seviyede alınabilen en yüksek seviyeyle eklenir.
      if (opts.charLevel) getGem(id).then(gem => { fresh.level = bestLevel(gem, opts.charLevel()); opts.onChange?.(); draw(); }, () => {});
    } else {
      const skill = skills()[slot];
      const clash = sameFamily(skill, id);
      if (clash) return say(`Bu skill'de zaten aynı kategoriden bir support var (${byId.get(clash).name}); oyun ikincisine izin vermez.`);
      if (skill.supports.length >= skill.slots) return say(`Slot dolu (${skill.supports.length}/${skill.slots}); slot sayısını artır ya da bir support çıkar.`);
      skill.supports.push(id);
    }
    ui.slot = null;
    say('');
    changed();
  }
  // Boş slotları doldurur (pickSupports) ve ne kadarının hedeften, öneriden, tahminden geldiğini söyler. DPS sıralaması değildir.
  function autoFill(slot) {
    const skill = skills()[slot], gem = detail(skill.gem);
    if (!gem) return say('Skill bilgisi yükleniyor, birazdan tekrar dene.');
    const room = skill.slots - skill.supports.length;
    if (room <= 0) return say(`Slot dolu (${skill.supports.length}/${skill.slots}); slot sayısını artır ya da bir support çıkar.`);
    const { picks, counts } = pickSupports(skill, gem);
    if (!picks.length) return say('Eklenecek uygun support bulunamadı.');
    skill.supports.push(...picks);
    opened.add(skill);
    const parts = [counts.goal && `${counts.goal} hedefle eşleşen`, counts.rec && `${counts.rec} oyun önerisi`, counts.guess && `${counts.guess} benzer skill'lerden tahmin`].filter(Boolean);
    say(`${picks.length} support eklendi (${parts.join(' + ')})` + (picks.length < room ? `; yalnız ${picks.length} uygun support bulundu.` : '.'));
    changed();
  }

  // Slot sayısını değiştirir: azalırsa sondaki fazla support'lar çıkarılır (slotlar kapanır), artarsa yeni slotlar açılır.
  function setSlots(skill, count) {
    skill.slots = Math.min(MAX_SUPPORTS, Math.max(1, count));
    const cut = skill.supports.splice(skill.slots);
    say(cut.length ? `Slot ${skill.slots}'e düşürüldü; sondaki ${cut.length} support çıkarıldı (${cut.map(id => byId.get(id)?.name || id).join(', ')}).` : '');
    changed();
  }

  /* ---- gem seçici ---- */
  function pickerBox(slot) {
    const skillGem = slot < 0 ? null : detail(skills()[slot].gem);
    const input = el('input', {
      className: 'box', autocomplete: 'off', value: ui.query,
      placeholder: slot < 0 ? 'Skill ara…' : 'Support ara…',
    });
    const list = el('div', { className: 'pickres' });
    // Sınıfın nitelikleri (opts.attrs) verilmişse: niteliksiz gem'ler + baskın niteliği sınıfınkilerden biri olanlar. Kısıt değil, "Tümü" ile açılır.
    const mine = slot < 0 ? opts.attrs?.() : null;
    const dominant = g => { const top = Math.max(0, ...Object.values(g.req)); return top ? Object.keys(g.req).filter(k => g.req[k] === top) : []; };
    const fits = g => { const d = dominant(g); return !mine || !d.length || d.some(k => mine.includes(k)); };
    const total = mine ? index.filter(g => !g.support).length : 0, shown = mine ? index.filter(g => !g.support && fits(g)).length : 0;
    let saved = false; try { saved = localStorage.getItem('poegems.allskills') === '1'; } catch { /* kayıt yok */ }
    const all = el('input', { type: 'checkbox', checked: saved || !mine, onchange: () => { try { localStorage.setItem('poegems.allskills', all.checked ? '1' : '0'); } catch { /* kayıt yok */ } paint(); } });
    const paint = () => {
      ui.query = input.value;
      const q = foldTr(input.value.trim());
      let pool;
      if (slot < 0) pool = index.filter(g => !g.support && (all.checked || fits(g)));
      else if (!skillGem) { list.replaceChildren(el('p', { className: 'hint', textContent: 'Yükleniyor…' })); return; }
      else {
        const taken = familiesOf(skills()[slot]);  // aynı kategoriden takılı olanın diğer sürümleri gösterilmez
        pool = rankFor(skills()[slot], skillGem.supports.map(id => byId.get(id)).filter(g => g && !taken.has(family(g.id))), skillGem);
      }
      const rows = pool.filter(g => !q || foldTr(g.name).includes(q)).slice(0, 40);
      list.replaceChildren(...(rows.length ? rows.map(g => {
        const warn = skillGem?.warn?.[g.id], hits = slot >= 0 ? hitsOf(skills()[slot], g.id) : [];
        const row = el('button', { className: 'pickrow' + (warn ? ' weak' : '') }, icon(g.icon), el('span', { textContent: g.name }),
          hits.length ? el('span', { className: 'goalmark', textContent: '🎯', title: goalTitle(hits) }) : null,
          mine && !fits(g) ? el('small', { textContent: '⚠ nitelik uyumsuz', title: "Baskın niteliği sınıfınkilerden değil (gem'ler sınıfa bağlı değildir, yine de takılabilir)." }) : null,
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
      mine ? el('label', { className: 'sub allskills', title: "Skill gem'ler sınıfa bağlı değildir; bu yalnızca nitelik şartına göre bir süzgeçtir." }, all,
        ` Tüm skilleri göster (${total}); kapalıyken sınıfın niteliğine (${mine.map(k => ({ Strength: 'Str', Dexterity: 'Dex', Intelligence: 'Int' }[k])).join('+')}) uyan ${shown} skill`) : null,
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
            hitsOf(skill, id).length ? el('span', { className: 'goalmark', textContent: '🎯', title: goalTitle(hitsOf(skill, id)) }) : null,
            warn ? el('small', { textContent: `⚠ ${warn} hasarı gerekir`, title: 'Bu skill kendi başına bu hasarı vermiyor; support boşa gidebilir.' }) : null,
            fitChip(id, gem)),
          sup ? el('div', { className: 'explain-body' },
            sup.effects[0].description ? el('div', { className: 'explain-text' }, tx(sup, sup.effects[0].description)) : null,
            ...effectBody(sup, sup.effects[0], 1))
            : el('p', { className: 'hint', textContent: 'Yükleniyor…' })));
      }
    } else {
      parts.push(el('p', { className: 'hint', textContent: 'Henüz support yok. "+ Support" ya da "⭐ En iyileri ekle" ile ekle; her support\'un katkısı burada açıklanır.' }));
    }
    parts.push(el('p', { className: 'sub explain-note', textContent: 'Oyunun kendi metinleridir; toplam hasar ya da DPS hesabı değildir. Birden fazla "daha fazla hasar" çarpanı birbirini çarpar, burada toplanmaz. Otomatik seçim (🎯 hedef, ⭐ oyun önerisi, % tahmin) oyun metnindeki sözcüklere ve oyunun önerilerine dayanır, güç sıralaması değildir.' }));
    const hasTr = Object.keys(gem.tr || {}).length;
    return el('div', { className: 'explain' }, hasTr ? langSwitch(draw) : null, ...parts);
  }

  /* ---- skill satırı ---- */
  function skillSlot(skill, i) {
    const meta = byId.get(skill.gem), gem = detail(skill.gem);
    const spirit = spiritOf(gem, skill.level);
    const level = el('input', { type: 'number', className: 'lvl', min: 1, max: gem?.maxLevel || 40, value: skill.level, title: 'Gem seviyesi' });
    const slots = el('input', { type: 'number', className: 'lvl', min: 1, max: MAX_SUPPORTS, value: skill.slots,
      title: 'Bu skill\'de açık support slotu sayısı (ekipman ve pasiflerle değişir)' });
    slots.onchange = () => setSlots(skill, Math.round(+slots.value) || DEFAULT_SLOTS);
    level.onchange = () => { skill.level = Math.min(+level.max, Math.max(1, Math.round(+level.value) || 1)); changed(); };
    const mini = (text, title, onclick, disabled = false) => el('button', { className: 'mini', textContent: text, title, onclick, disabled });
    const swap = delta => () => { [skills()[i], skills()[i + delta]] = [skills()[i + delta], skills()[i]]; changed(); };
    const chips = skill.supports.map((id, j) => {
      const support = byId.get(id), warn = gem?.warn?.[id], clash = sameFamily(skill, id);
      const hits = hitsOf(skill, id);
      return el('span', { className: 'supchip' + (warn || clash ? ' weak' : ''),
        title: clash ? `⚠ Aynı kategoriden iki support (${byId.get(clash).name}); oyun bunu kabul etmez.` : warn ? `⚠ ${warn} hasarı gerekir` : hits.length ? goalTitle(hits) : '' },
        hits.length ? el('span', { className: 'goalmark', textContent: '🎯' }) : null,
        el('a', { href: href(id), textContent: support?.name || id }),
        el('button', { textContent: '×', title: 'Kaldır', onclick: () => { skill.supports.splice(j, 1); changed(); } }));
    });
    // Takılı olmayan slotlar: açıksa boş kutu (tıklayınca seçici açılır), kapalıysa soluk kutu (tıklayınca slot açılır).
    const boxes = Array.from({ length: MAX_SUPPORTS - skill.supports.length }, (_, k) => {
      const at = skill.supports.length + k;
      return at < skill.slots
        ? el('button', { className: 'slotbox', textContent: 'boş slot', title: 'Support eklemek için tıkla',
          onclick: () => { ui.slot = i; ui.query = ''; draw(); } })
        : el('button', { className: 'slotbox closed', textContent: '🔒 kapalı', title: `Tıkla: slot sayısını ${at + 1} yap`,
          onclick: () => setSlots(skill, at + 1) });
    });
    const adding = ui.slot === i;
    function roleSelect(skill) {
      const select = el('select', { className: 'rolesel', title: 'Pasif ağaç önerisinde bu skill\'in ağırlığı' },
        ...ROLES.map(([key, label]) => el('option', { value: key, textContent: label })));
      select.value = skill.role || 'main';
      select.onchange = () => { skill.role = select.value; changed(); };
      return select;
    }
    const levelWarning = (skill, gem) => {
      const limit = opts.charLevel?.(), need = limit && gem ? reqAt(gem, skill.level) : 0;
      return need > limit ? el('div', { className: 'sub warn' }, `⚠ Gem sv ${skill.level} için karakter sv ${need} gerekir (bu adım sv ${limit}'e kadar). `,
        el('button', { className: 'chip', textContent: `Sv ${bestLevel(gem, limit)}'e indir`, onclick: () => { skill.level = bestLevel(gem, limit); changed(); } })) : null;
    };
    return el('div', { className: 'skillslot' },
      el('div', { className: 'skillhead' }, icon(meta?.icon), el('a', { href: href(skill.gem), textContent: meta?.name || skill.gem }),
        el('label', { className: 'sub' }, 'Sv ', level), el('label', { className: 'sub' }, 'Slot ', slots),
        opts.roles ? roleSelect(skill) : null,
        mini('↑', 'Yukarı', swap(-1), i === 0), mini('↓', 'Aşağı', swap(1), i === skills().length - 1),
        mini('✕', 'Skill\'i kaldır', () => { skills().splice(i, 1); ui.slot = null; changed(); })),
      spirit ? el('div', { className: 'spirit', textContent: `Spirit: ${spirit} (taban)` }) : null,
      levelWarning(skill, gem),
      el('div', { className: 'goalbar' }, el('span', { className: 'sub', textContent: 'Hedefin:' }),
        ...GOALS.map(([key, label]) => el('button', { className: 'chip' + (skill.goals.includes(key) ? ' on' : ''), textContent: label,
          title: 'Seçince bu hedefle eşleşen support\'lar öne alınır (oyun metnindeki sözcüklere göre)',
          onclick: () => { skill.goals = skill.goals.includes(key) ? skill.goals.filter(k => k !== key) : [...skill.goals, key]; changed(); } }))),
      el('div', { className: 'supchips' }, ...chips, ...boxes, el('span', { className: 'sub slotcount', textContent: `${skill.supports.length}/${skill.slots}` }),
        el('button', { className: 'chip', textContent: adding ? 'Kapat' : '+ Support',
          onclick: () => { ui.slot = adding ? null : i; ui.query = ''; draw(); } }),
        gem?.supports?.length ? el('button', { className: 'chip', textContent: '⭐ En iyileri ekle',
          title: 'Boş slotları doldurur: önce seçtiğin hedefle eşleşenler, sonra oyunun önerdikleri, sonra benzer skill\'lerde en sık önerilenler. DPS sıralaması değildir.',
          onclick: () => autoFill(i) }) : null),
      el('button', { className: 'chip explain-toggle', textContent: opened.has(skill) ? 'Açıklamayı gizle' : 'Açıklama',
        title: 'Skill ne yapar, support\'lar kuruluma ne katar',
        onclick: () => { opened.has(skill) ? opened.delete(skill) : opened.add(skill); draw(); } }),
      opened.has(skill) ? explainPanel(skill, gem) : null,
      adding ? pickerBox(i) : null);
  }

  function draw() {
    const total = skills().reduce((sum, s) => sum + spiritOf(details.get(s.gem), s.level), 0);
    const warned = skills().reduce((sum, s) => sum + s.supports.filter(id => details.get(s.gem)?.warn?.[id]).length, 0);
    const clashes = skills().reduce((sum, s) => sum + s.supports.filter(id => sameFamily(s, id)).length, 0);
    const supports = skills().reduce((sum, s) => sum + s.supports.length, 0);
    const adding = ui.slot === -1;
    opts.onDraw?.({ skills: skills().length, supports });
    put(host,
      ...(skills().length ? [] : [el('p', { className: 'hint', textContent: 'Henüz skill yok. "+ Skill ekle" ile başla, sonra her skill\'e support seç.' })]),
      ...skills().map(skillSlot),
      el('button', { className: 'chip', textContent: adding ? 'Kapat' : '+ Skill ekle',
        onclick: () => { ui.slot = adding ? null : -1; ui.query = ''; draw(); } }),
      adding ? pickerBox(-1) : null,
      total ? el('div', { className: 'spirit total', textContent: `Toplam Spirit: ${total}` }) : null,
      total ? el('div', { className: 'sub', textContent: 'Taban değerler; support çarpanları ve ekipman dahil değildir.' }) : null,
      clashes ? el('div', { className: 'sub warn', textContent: `⚠ ${clashes} support aynı kategoriden başka bir support'la birlikte takılı; oyun bir skill'e kategori başına tek support kabul eder.` }) : null,
      warned ? el('div', { className: 'sub warn', textContent: `⚠ ${warned} support bu skill'de boşa gidebilir (kırmızı çerçeveli).` }) : null);
  }

    redraws.add(draw);
    return { draw, ui, opened, destroy: () => redraws.delete(draw) };
  }

  window.SkillEditor = { create, GOALS, MAX_SKILLS, MAX_SUPPORTS, DEFAULT_SLOTS, bestLevel, pickSupports };
})();
