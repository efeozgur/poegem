/* Eşya karşılaştır (/karsilastir): oyundan Ctrl+C ile kopyalanan iki eşyayı birbiriyle kıyaslar. Karakter ya da build istemez;
   okuma ve hüküm compare.js'de, her şey tarayıcıda olur (eşya metni sunucuya gitmez; yalnız mod satırları çeviri için sorulur). */
(() => {
  const host = () => $('compare-body');
  const put = (box, ...children) => box.replaceChildren(...children.filter(Boolean));
  const number = n => n.toLocaleString(SITE_LANG === 'en' ? 'en-US' : 'tr-TR', { maximumFractionDigits: n < 20 ? 2 : 1 });

  let art = { bases: {}, uniques: {} }, loading = null;
  const texts = ['', ''];

  const PROP_NAMES = { dps: _('Toplam DPS'), pdps: _('Fiziksel DPS'), edps: _('Element DPS'), aps: _('Saniyede saldırı'), crit: _('Kritik şansı %'),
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

  function itemCard(item, at, { winner = -1, result = null, other = null } = {}) {
    const pic = picture(item), won = winner === at, marks = other ? Compare.marks(item.mods, other.mods) : [];
    const needs = [item.level ? _('Sv {0}', item.level) : '', item.str ? `${item.str} Str` : '', item.dex ? `${item.dex} Dex` : '', item.int ? `${item.int} Int` : ''].filter(Boolean);
    const own = Object.keys(PROP_NAMES).filter(k => item.props[k]);
    const card = frame(item.rarity.toLowerCase(), _('{0}. eşya', at + 1), won ? 'win' : winner >= 0 ? 'lose' : '',
      pic ? el('div', { className: 'bvd-bg', style: `background-image:url("${pic}")` }) : null, el('div', { className: 'bvd-shade' }),
      [el('div', { className: 'bvd-art' }, pic ? el('img', { src: pic, alt: '' }) : el('span', { className: 'cm-glyph', textContent: '💎' })),
        el('div', { className: 'bvd-name', textContent: item.name }),
        item.base && item.base !== item.name ? el('div', { className: 'bvd-base', textContent: item.base }) : null,
        won ? el('div', { className: 'cm-crown', textContent: result.unique ? _('👑 Sayılarda önde') : _('👑 Daha iyi') }) : null,
        result ? el('div', { className: 'cm-score' }, el('span', { className: 'up', textContent: `▲ ${result.ahead[at]}` }), el('span', { className: 'down', textContent: `▼ ${result.ahead[1 - at]}` })) : null,
        needs.length ? el('div', { className: 'cm-needs', textContent: needs.join(' · ') }) : null,
        own.length ? el('div', { className: 'cm-props' }, ...own.map(k => el('span', {}, el('small', { textContent: PROP_NAMES[k] }), el('b', { textContent: number(item.props[k]) })))) : null,
        item.mods.length ? el('div', { className: 'bvd-panel' }, el('ul', {}, ...item.mods.map((text, i) => modLine(text, marks[i])))) : null]);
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
  const tone = (value, other) => (value > other ? 'up' : value < other ? 'down' : 'flat');
  // Her değer tek satır: solda 1. eşya, ortada adı, sağda 2. eşya; çubuk büyüklüğü gösterir.
  function group(title, rows) {
    if (!rows.length) return null;
    return el('section', { className: 'cm-group' }, el('h4', { textContent: title }), ...rows.map(([name, v]) => {
      const top = Math.max(1, ...v.map(Math.abs));
      const cell = i => el('b', { className: tone(v[i], v[1 - i]), style: `--w:${Math.abs(v[i]) / top * 100}%`, textContent: number(v[i]) });
      return el('div', { className: 'cm-line' }, cell(0), name, cell(1));
    }));
  }

  const percent = v => { const n = Math.round((Math.max(...v) / Math.min(...v) - 1) * 100); return SITE_LANG === 'en' ? `${n}%` : `%${n}`; };
  function banner(result, items) {
    const { winner, by } = result;
    // Unique'lerin özel etkileri sayıya dökülemez: hüküm yumuşatılır ve uyarılır.
    const title = winner < 0 ? _('≈ İkisi arasında belirgin fark yok')
      : result.unique ? _('Sayılara göre {0}. eşya önde', winner + 1) : winner ? _('✔ 2. eşya daha iyi') : _('✔ 1. eşya daha iyi');
    const lead = winner < 0 ? 0 : winner;
    const why = by === 'dps'
      ? (winner < 0 ? _('Silah DPS\'leri neredeyse aynı.') : _('Silah DPS\'i {0} daha yüksek.', percent(result.props[0].values)))
      : _('{0} değerde önde, {1} değerde geride.', result.ahead[lead], result.ahead[1 - lead]);
    // Gereken seviye hükme girmez; farklıysa hangisinin daha erken takıldığı yazılır (leveling için).
    const levels = items.map(item => item.level || 1), early = levels[0] <= levels[1] ? 0 : 1;
    const sooner = levels[0] !== levels[1] ? el('p', { className: 'cm-level', textContent: _('⏱ {0}. eşya daha erken takılır: Sv {1}, diğeri Sv {2}.', early + 1, levels[early], levels[1 - early]) }) : null;
    return el('div', { className: 'cm-banner' }, el('h2', { textContent: title }),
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
    const cards = read.map((item, at) => (item ? itemCard(item, at, { winner: result?.winner ?? -1, result, other: result ? read[1 - at] : null })
      : emptyCard(at, !!texts[at].trim())));
    const hero = el('header', { className: 'pl-hero cm-hero' }, el('div', { className: 'pl-herotext' },
      el('h1', { className: 'title', textContent: _('EŞYA KARŞILAŞTIR') }),
      el('p', { className: 'sub', textContent: _('Oyunda bulduğun iki eşyayı yapıştır, hangisinin daha iyi olduğunu gör.') })));
    // Tür uyarısı kartların üstünde: farklı türde karşılaştırma yapılmaz; farklı silah türleri kıyaslanır ama belirtilir.
    const kinds = read[0] && read[1] && read[0].itemClass !== read[1].itemClass ? `1: ${read[0].itemClass} · 2: ${read[1].itemClass}` : '';
    const warning = kinds ? el('div', { className: 'cm-alert' + (mixed ? ' stop' : ''), role: 'alert' },
      el('b', { textContent: `⚠ ${mixed ? _('Bu iki eşya aynı türden değil, karşılaştırılamaz') : _('Silah türleri farklı')}` }),
      el('span', { textContent: kinds }),
      el('span', { textContent: mixed ? _('İki eşya aynı türden olmalı (ikisi de bot, ikisi de silah gibi).') : _('Skill\'lerin ikisinden yalnız biriyle çalışabilir.') })) : null;
    put(host(), hero, warning, el('div', { className: 'cm-arena' }, cards[0], el('div', { className: 'cm-vs', textContent: 'VS' }), cards[1]),
      texts.some(t => t.trim()) ? el('div', { className: 'cm-clear' }, el('button', { type: 'button', className: 'chip primary', textContent: _('🗑 Temizle, yeni karşılaştırma'),
        onclick: () => { texts.fill(''); draw(); host().querySelector('textarea')?.focus(); scrollTo(0, 0); } })) : null,
      result ? banner(result, read) : null,
      result ? el('div', { className: 'cm-table' },
        group(_('Silah hasarı ve savunma'), result.props.map(r => [el('span', { textContent: PROP_NAMES[r.key] }), r.values])),
        group(_('Modlar'), result.mods.map(r => [modName(r.text), r.values]))) : null,
      result ? el('p', { className: 'cm-note', textContent: _('Aralıklı hasar mod\'larında ortalama yazılır.') }) : null);
  }

  /* app.js "/karsilastir" rotasında çağırır. */
  window.openCompare = async () => { draw(); await resources(); draw(); };
})();
