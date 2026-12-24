/* Eşya karşılaştır (/karsilastir): oyundan Ctrl+C ile kopyalanan iki eşyayı birbiriyle kıyaslar. Karakter ya da build istemez;
   okuma ve hüküm compare.js'de, her şey tarayıcıda olur (eşya metni sunucuya gitmez; yalnız mod satırları çeviri için sorulur). */
(() => {
  const host = () => $('compare-body');
  const put = (box, ...children) => box.replaceChildren(...children.filter(Boolean));
  const number = n => n.toLocaleString(SITE_LANG === 'en' ? 'en-US' : 'tr-TR', { maximumFractionDigits: n < 20 ? 2 : 1 });

  let art = { bases: {}, uniques: {} }, loading = null;
  const texts = ['', ''];

  const PROP_NAMES = { dps: _('Toplam DPS'), cdps: _('Kritik dahil DPS'), pdps: _('Fiziksel DPS'), edps: _('Element DPS'), aps: _('Saniyede saldırı'), crit: _('Kritik şansı %'),
    armour: 'Armour', evasion: 'Evasion', es: 'Energy Shield', block: _('Blok şansı %'), spirit: 'Spirit', res: _('Element dirençleri toplamı') };

  const resources = () => loading ||= fetch('/api/item-art').then(r => r.json()).then(a => { art = a; }).catch(() => { loading = null; });
  const picture = item => (item.rarity === 'UNIQUE' && art.uniques[item.name]) || art.bases[item.base || item.name] || '';

  function translated(node, text) {
    if (SITE_LANG === 'tr') translate(text).then(r => { if (r.tr) node.textContent = r.tr; }, () => {});
    return node;
  }
  // Mod'un sayıları yerine '#' konmuş adı (çeviri kalıbı sayıdan bağımsız olduğu için tek bir işaret sayıyla sorulur).
  const MARK = '987654';
  function modName(text) {
    const plain = text.replace(/[+-]?\d+(\.\d+)?/g, '#'), node = el('span', { textContent: plain });
    if (SITE_LANG === 'tr') translate(text.replace(/\d+(\.\d+)?/g, MARK)).then(r => { if (r.tr) node.textContent = r.tr.replaceAll(MARK, '#'); }, () => {});
    return node;
  }

  /* ---------- kartlar ---------- */
  // Sitedeki eşya vitrini (.bv-detail): bulanık arka plan, nadirlik renginde çerçeve, resim, paneller.
  function frame(rarity, ribbon, cls, ...children) {
    return el('article', { className: `bv-detail cm-card r-${rarity} ${cls}` }, el('i', { className: 'bvd-corner tl' }), el('i', { className: 'bvd-corner tr' }),
      el('i', { className: 'bvd-corner bl' }), el('i', { className: 'bvd-corner br' }), ...children.slice(0, -1),
      el('div', { className: 'bvd-in' }, el('div', { className: 'bvd-ribbon', textContent: ribbon }), ...[children.at(-1)].flat().filter(Boolean)));
  }

  // Mod satırı; iki eşya varsa yanında ▲ ▼ = (öteki eşyaya göre). Çeviri yalnız metni değiştirir, işaret kalır.
  function modLine(text, mark) {
    const label = translated(el('span', { textContent: text }), text);
    if (!mark) return el('li', {}, label);
    const title = mark.only ? _('Öteki eşyada yok') : mark.dir === 'up' ? _('Öteki eşyadan yüksek') : mark.dir === 'down' ? _('Öteki eşyadan düşük') : _('İki eşyada aynı');
    return el('li', { className: 'cm-mod ' + mark.dir }, label, el('i', { textContent: { up: '▲', down: '▼', same: '=' }[mark.dir], title, ariaLabel: title }));
  }

  // Tek eşya okunmuşken (ya da iki eşya karşılaştırılamazken) gösterilen kart. Karşılaştırma varsa duelHalf() çizilir.
  function itemCard(item, at) {
    const pic = picture(item);
    const needs = [item.level ? _('Sv {0}', item.level) : '', item.str ? `${item.str} Str` : '', item.dex ? `${item.dex} Dex` : '', item.int ? `${item.int} Int` : ''].filter(Boolean);
    const own = Object.keys(PROP_NAMES).filter(k => item.props[k]);
    const card = frame(item.rarity.toLowerCase(), _('{0}. eşya', at + 1), '',
      pic ? el('div', { className: 'bvd-bg', style: `background-image:url("${pic}")` }) : null, el('div', { className: 'bvd-shade' }),
      [el('div', { className: 'bvd-art' }, pic ? el('img', { src: pic, alt: '' }) : el('span', { className: 'cm-glyph', textContent: '💎' })),
        el('div', { className: 'bvd-name', textContent: item.name }),
        item.base && item.base !== item.name ? el('div', { className: 'bvd-base', textContent: item.base }) : null,
        needs.length ? el('div', { className: 'cm-needs', textContent: needs.join(' · ') }) : null,
        own.length ? el('div', { className: 'cm-props' }, ...own.map(k => el('span', {}, el('small', { textContent: PROP_NAMES[k] }), el('b', { textContent: number(item.props[k]) })))) : null,
        item.mods.length ? el('div', { className: 'bvd-panel' }, el('ul', {}, ...item.mods.map(text => modLine(text)))) : null]);
    card.append(el('button', { type: 'button', className: 'cm-x', textContent: '✕', title: _('Kaldır'), ariaLabel: _('Kaldır'), onclick: () => { texts[at] = ''; draw(); } }));
    return card;
  }

  function emptyCard(at, problem) {
    const area = el('textarea', { className: 'cm-text', value: texts[at], spellcheck: false, ariaLabel: _('{0}. eşya', at + 1),
      placeholder: _('Oyunda eşyanın üstündeyken Ctrl+C, sonra buraya Ctrl+V'), oninput: e => { texts[at] = e.target.value; } });
    area.addEventListener('paste', () => setTimeout(() => { texts[at] = area.value; draw(); }, 0));
    area.addEventListener('change', () => draw());
    return frame('normal', _('{0}. eşya', at + 1), 'empty', [el('div', { className: 'cm-drop', textContent: '⚔' }), area,
      problem ? el('p', { className: 'cm-warn', textContent: _('Eşya metni okunamadı. Oyunda eşyanın üstündeyken Ctrl+C ile kopyala.') }) : null]);
  }

  /* ---------- sonuç ---------- */
  // Renk kuralı: değeri daha iyi olan taraf yeşil, daha kötü olan kırmızı, eşitse gri. Dezavantaj mod'larının değeri compare.js'de eksi alındığı için aynı kural yeter.
  const tone = (value, other) => (value > other ? 'good' : value < other ? 'bad' : 'flat');
  // Her değer tek satır: solda 1. eşya, ortada adı, sağda 2. eşya; çubuk iki değerin oranını gösterir, eşyada olmayan değer "—" olur.
  function group(title, rows) {
    if (!rows.length) return null;
    return el('section', { className: 'cm-d-group' }, el('h4', { textContent: title }), ...rows.map(([name, v]) => {
      const top = Math.max(1e-9, ...v.map(Math.abs));
      const bar = (i, side) => el('div', { className: `cm-d-b ${side} ${tone(v[i], v[1 - i])}${v[i] === 0 ? ' none' : ''}` },
        el('i', { style: `width:${Math.abs(v[i]) / top * 100}%` }), el('em', { textContent: v[i] === 0 ? '—' : number(v[i]) }));
      return el('div', { className: 'cm-d-row' }, bar(0, 'l'), name, bar(1, 'r'));
    }));
  }

  const percent = v => { const n = Math.round((Math.max(...v) / Math.min(...v) - 1) * 100); return SITE_LANG === 'en' ? `${n}%` : `%${n}`; };

  // Karşılaştırma varken kartların yerine geçen "karşı karşıya" bölüm: iki yarı, ortada VS. Silahta büyük sayı kritik dahil DPS, yarılar buna göre yeşil/kırmızı.
  function duelHalf(item, at, result) {
    const weapon = result.by === 'dps', pic = picture(item);
    const state = weapon && result.winner >= 0 ? (result.winner === at ? 'good' : 'bad') : 'flat';
    const needs = [item.level ? _('Sv {0}', item.level) : '', item.str ? `${item.str} Str` : '', item.dex ? `${item.dex} Dex` : '', item.int ? `${item.int} Int` : ''].filter(Boolean);
    const own = Object.keys(PROP_NAMES).filter(k => item.props[k] && k !== 'cdps' && k !== 'dps');
    const gap = weapon ? percent(result.props.find(r => r.key === 'cdps').values) : '';
    const stat = weapon
      ? el('div', { className: 'cm-d-stat' }, el('b', { textContent: number(Math.round(item.props.cdps)) }), el('span', { textContent: PROP_NAMES.cdps }),
        state === 'flat' ? null : el('em', { textContent: state === 'good' ? _('{0} daha yüksek', gap) : _('{0} daha düşük', gap) }))
      : own.length ? el('div', { className: 'cm-props' }, ...own.map(k => el('span', {}, el('small', { textContent: PROP_NAMES[k] }), el('b', { textContent: number(item.props[k]) })))) : null;
    return el('div', { className: `cm-d-half ${at ? 'r' : 'l'} ${state} r-${item.rarity.toLowerCase()}` },
      pic ? el('img', { src: pic, alt: '' }) : null,
      el('button', { type: 'button', className: 'cm-x', textContent: '✕', title: _('Kaldır'), ariaLabel: _('Kaldır'), onclick: () => { texts[at] = ''; draw(); } }),
      el('h3', { textContent: item.name }),
      el('small', { textContent: [item.base && item.base !== item.name ? item.base : '', ...needs].filter(Boolean).join(' · ') }),
      stat);
  }
  const duel = (read, result) => el('div', { className: 'cm-duel' }, duelHalf(read[0], 0, result), duelHalf(read[1], 1, result), el('div', { className: 'cm-d-vs', textContent: 'VS' }));
  function banner(result, items) {
    const { winner, by } = result;
    // Unique'lerin özel etkileri sayıya dökülemez: hüküm yumuşatılır ve uyarılır.
    const title = winner < 0 ? _('≈ İkisi arasında belirgin fark yok')
      : result.unique ? _('Sayılara göre {0}. eşya önde', winner + 1) : winner ? _('✔ 2. eşya daha iyi') : _('✔ 1. eşya daha iyi');
    const why = winner < 0 ? _('Silah DPS\'leri neredeyse aynı.') : _('Silah DPS\'i {0} daha yüksek.', percent(result.props.find(r => r.key === 'cdps').values));
    // Gereken seviye hükme girmez; farklıysa hangisinin daha erken takıldığı yazılır (leveling için).
    const levels = items.map(item => item.level || 1), early = levels[0] <= levels[1] ? 0 : 1;
    const sooner = levels[0] !== levels[1] ? el('p', { className: 'cm-level', textContent: _('⏱ {0}. eşya daha erken takılır: Sv {1}, diğeri Sv {2}.', early + 1, levels[early], levels[1 - early]) }) : null;
    // Silah dışında hüküm yok: yalnız renklerin ne demek olduğu söylenir.
    if (by === 'none') {
      return el('div', { className: 'cm-banner cm-slim' }, el('p', { className: 'cm-why', textContent: _('Renkler yalnız sayıyı karşılaştırır; hangisinin sana uyduğu build\'ine göre değişir.') }), sooner);
    }
    return el('div', { className: 'cm-banner cm-slim' }, el('h2', { textContent: title }),
      winner >= 0 ? el('p', { textContent: items[winner].name }) : null, el('p', { className: 'cm-why', textContent: why }),
      sooner,
      result.unique ? el('p', { className: 'cm-unique', textContent: _('⚠ Unique eşyaların özel etkileri hükme katılmaz. Karar vermeden önce kartlardaki yazıları oku.') }) : null,
      el('p', { className: 'cm-why', textContent: _('Build\'ine bakılmaz: hangisinin sana uyduğu skill\'lerine göre değişebilir.') }));
  }

  /* ---------- sayfa ---------- */
  function draw() {
    if (!host()) return;
    const read = texts.map(t => (t.trim() ? Compare.parse(t) : null));
    const mixed = read[0] && read[1] && !Compare.comparable(read[0], read[1]);
    const result = read[0] && read[1] && !mixed ? Compare.compare(read[0], read[1]) : null;
    if (result) result.unique = read.some(item => item.rarity === 'UNIQUE');
    const cards = read.map((item, at) => (item ? itemCard(item, at) : emptyCard(at, !!texts[at].trim())));
    const hero = el('header', { className: 'pl-hero cm-hero' }, el('div', { className: 'pl-herotext' },
      el('h1', { className: 'title', textContent: _('EŞYA KARŞILAŞTIR') }),
      el('p', { className: 'sub', textContent: _('Oyunda bulduğun iki eşyayı yapıştır, hangisinin daha iyi olduğunu gör.') })));
    // Tür uyarısı kartların üstünde: farklı türde karşılaştırma yapılmaz; farklı silah türleri kıyaslanır ama belirtilir.
    const kinds = read[0] && read[1] && read[0].itemClass !== read[1].itemClass ? `1: ${read[0].itemClass} · 2: ${read[1].itemClass}` : '';
    const warning = kinds ? el('div', { className: 'cm-alert' + (mixed ? ' stop' : ''), role: 'alert' },
      el('b', { textContent: `⚠ ${mixed ? _('Bu iki eşya aynı türden değil, karşılaştırılamaz') : _('Silah türleri farklı')}` }),
      el('span', { textContent: kinds }),
      el('span', { textContent: mixed ? _('İki eşya aynı türden olmalı (ikisi de bot, ikisi de silah gibi).') : _('Skill\'lerin ikisinden yalnız biriyle çalışabilir.') })) : null;
    put(host(), hero, warning, result ? duel(read, result) : el('div', { className: 'cm-arena' }, cards[0], el('div', { className: 'cm-vs', textContent: 'VS' }), cards[1]),
      result ? banner(result, read) : null,
      result ? el('div', { className: 'cm-table' },
        group(result.by === 'dps' ? _('Silah hasarı ve savunma') : _('Temel değerler'), result.props.filter(r => r.key !== 'dps').map(r => [el('span', { textContent: PROP_NAMES[r.key] }), r.values])),
        group(_('Modlar'), result.mods.map(r => [modName(r.text), r.values])),
        el('div', { className: 'cm-d-legend' }, el('span', { className: 'good', textContent: _('Daha iyi değer') }), el('span', { className: 'bad', textContent: _('Daha kötü değer') }),
          el('span', { className: 'flat', textContent: _('Eşit') }))) : null,
      result ? el('p', { className: 'cm-note', textContent: _('Aralıklı hasar mod\'larında ortalama yazılır.') }) : null,
      texts.some(t => t.trim()) ? el('div', { className: 'cm-clear' }, el('button', { type: 'button', className: 'chip primary', textContent: _('🗑 Temizle, yeni karşılaştırma'),
        onclick: () => { texts.fill(''); draw(); host().querySelector('textarea')?.focus(); scrollTo(0, 0); } })) : null);
  }

  /* app.js "/karsilastir" rotasında çağırır. */
  window.openCompare = async () => { draw(); await resources(); draw(); };
})();
