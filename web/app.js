const $ = id => document.getElementById(id);
let index = [], byId = new Map(), matches = [], selected = 0, keywords = [];

// Veri metinleri dışarıdan geldiği için HTML olarak değil, textContent olarak eklenir.
function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  Object.assign(node, attrs);
  node.append(...children.filter(c => c !== null && c !== undefined && c !== false));
  return node;
}
// replaceChildren() null/false değerlerini "null" yazısı olarak ekler; bu yardımcı el() gibi onları atlar.
const put = (node, ...children) => node.replaceChildren(...children.filter(c => c !== null && c !== undefined && c !== false));
// Oyun terimleri: metinde büyük harfle geçen ad -> açıklaması.
const termByName = new Map();
let termPattern = null, namePattern = null;

function setKeywords(list) {
  keywords = list;
  list.forEach(k => k.names.forEach(name => termByName.set(name, k)));
  // Uzun ad önce denenir: "Energy Shield", "Energy"den önce eşleşsin.
  const names = [...termByName.keys()].sort((a, b) => b.length - a.length)
    .map(name => name.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'));
  if (!names.length) return;
  const one = `(?:${names.join('|')})(?![A-Za-z])`;
  // Yan yana gelen terimler ("Triggered Spells") tek ifade sayılır.
  termPattern = new RegExp(`(?<![A-Za-z])(${one}(?:[ -]${one})*)`);
  namePattern = new RegExp(`(?<![A-Za-z])${one}`, 'g');
}

// Bir ifadedeki terimlerin açıklamaları (aynısı bir kez).
const termsIn = phrase => [...new Set((phrase.match(namePattern) || []).map(name => termByName.get(name)))];

// Metni, terimleri ayrı span olacak şekilde böler. textContent değişmez.
function marked(text) {
  if (!termPattern) return [text];
  return text.split(termPattern).map((part, i) =>
    i % 2 ? el('span', { className: 'kw', textContent: part }) : part).filter(Boolean);
}
const t = text => el('span', { className: 't' }, ...marked(text));

// Oyun metni dili sitenin diliyle aynıdır (üstteki TR | EN seçimi): 'en' oyundaki özgün metin, 'tr' Türkçe çeviri (yoksa İngilizce kalır).
// Eski sürümdeki ayrı "oyun metni" tercihi artık okunmaz, kayıtlıysa silinir.
const lang = SITE_LANG;
try { localStorage.removeItem('poegems.lang'); } catch { /* localStorage kapalı olabilir */ }

// textkey.py'nin karşılığı: sayılar {0}, {1} olunca kalıp seviyeden bağımsızdır; sunucu kalıbın
// Türkçesini (g.tr) verir, sayılar buradan geri doldurulur. Kalıp yoksa İngilizce satır olduğu gibi kalır.
function shown(g, text) {
  if (lang !== 'tr' || !g.tr) return text;
  const numbers = [];
  const template = text.replace(/\d+(?:\.\d+)?/g, m => '{' + (numbers.push(m) - 1) + '}');
  const found = g.tr[template];
  return found ? found.replace(/\{(\d+)\}/g, (m, i) => numbers[+i] ?? m) : text;
}
// Kart metni: oyun terimleri yine işaretlenir (tanım balonu), ama çeviri balonu açılmaz.
const tx = (g, text) => el('span', { className: 'tx' }, ...marked(shown(g, text)));

const icon = url => url ? el('img', { src: url, alt: '', loading: 'lazy' }) : el('span', { className: 'noicon' });
const kind = g => g.support ? 'Support Gem' : 'Skill Gem';
const href = id => L('/gem/' + byId.get(id).slug);
// Alt kenar rengi gem'in ana özelliğini gösterir (Str / Dex / Int).
const attribute = g => Object.keys(g.req).filter(k => g.req[k] > 0).sort((a, b) => g.req[b] - g.req[a])[0] || '';
// Son güncellemede (changes.json) yeni gelen ya da değişen gem'lerin rozeti; inline: listede satır içi.
let PATCH = {};
const PATCH_LABEL = { new: () => _('YENİ'), buff: () => '▲ ' + _('BUFF'), nerf: () => '▼ ' + _('NERF'), mixed: () => '▲▼ ' + _('KARIŞIK'), changed: () => _('DEĞİŞTİ') };
const PATCH_TITLE = { new: game => _('Oyun {0} ile geldi', game), buff: game => _('Oyun {0} ile güçlendi', game), nerf: game => _('Oyun {0} ile zayıfladı', game),
  mixed: game => _('Oyun {0} ile hem güçlendi hem zayıfladı', game), changed: game => _('Oyun {0} ile değişti', game) };
const ARROW = { buff: ' ▲', nerf: ' ▼' };
// game: rozetin ait olduğu oyun sürümü (Yenilikler sayfasında eski sürüm seçiliyken); verilmezse en yeni sürüm.
const patchBadge = (g, inline = false, game = PATCH.game) => g.patch ? el('span', {
  className: `pbadge ${g.patch}${inline ? ' inline' : ''}`,
  textContent: PATCH_LABEL[g.patch] ? PATCH_LABEL[g.patch]() : _('DEĞİŞTİ'),
  title: PATCH_TITLE[g.patch] ? PATCH_TITLE[g.patch](game || '') : _('Oyun {0} ile değişti', game || '') }) : null;
// Gem listesinin üstündeki şerit: verinin hangi oyun sürümüne ait olduğu ve PoB'da henüz olmayanlar.
const patchStrip = () => PATCH.game ? el('div', { className: 'pt-strip' },
  el('b', { textContent: _('Oyun sürümü {0}', PATCH.game) }),
  el('span', { textContent: _('{0} yeni, {1} değişen gem', PATCH.gems.new, PATCH.gems.changed) }),
  chip(_('Patch\'te değişenler'), () => filter.patch, () => { filter.patch = !filter.patch; }),
  el('a', { className: 'pt-more', href: L('/yenilikler'), textContent: _('Bu sürümle gelen her şey →') }),
  PATCH.pending?.length
    ? el('span', { className: 'pt-pending', textContent: _('⚠ Henüz veride yok: {0}', PATCH.pending.join(', ')), title: _('Patch notlarında var, ama veri kaynağına (Path of Building) henüz eklenmemiş. Eklenince bir sonraki güncellemede gelir.') })
    : el('span', { className: 'pt-ok', textContent: _('✓ Veri bu sürümle güncel') })) : null;
const tile = g => {
  const node = el('a', { className: `tile ${attribute(g)}${g.drop ? ' lineage' : ''}`, href: href(g.id) },
    icon(g.icon), g.name,
    el('span', { className: 'gm-meta' }, el('i', { className: 'k ' + (g.support ? 'sup' : 'skl'), textContent: g.support ? 'Support' : 'Skill' }),
      g.tier ? el('i', { className: 't', textContent: 'T' + g.tier, title: 'Tier ' + g.tier }) : null),
    g.drop ? el('small', { textContent: '◆ Lineage' }) : null,
    g.video ? el('span', { className: 'vidbadge', textContent: '▶', title: _('Skill önizleme videosu var') }) : null,
    patchBadge(g));
  node.onmouseenter = () => schedulePreview(g.id, node);
  node.onmouseleave = scheduleClose;
  return node;
};

/* ---- Lineage gem'ler: Uncut Support Gem'den işlenmez, düşer ---- */
const sources = drop => drop.from.map(name => name === 'Global' ? _('Genel drop') : name).join(', ') || 'bilinmiyor';
const dropLine = g => g.drop && el('small', { className: 'drop',
  textContent: '◆ Lineage · ' + (g.drop.level ? _('Sv {0} · ', g.drop.level) : '') + sources(g.drop) });
function dropSection(g) {
  if (!g.drop) return null;
  const url = g.drop.url?.startsWith('https://poe2db.tw/') ? g.drop.url : null;
  return el('section', { className: 'lineage' },
    el('h2', { textContent: _('◆ Lineage gem: nasıl bulunur') }),
    field(_('Kimden düşer'), g.drop.from.join() === 'Global' ? _('Genel drop (belirli bir boss yok)') : sources(g.drop)),
    field(_('Gereken seviye'), g.drop.level || 'bilinmiyor'),
    el('div', { className: 'sub' }, _('Uncut Support Gem\'den işlenmez. '),
      url ? el('a', { href: url, target: '_blank', rel: 'noopener noreferrer', textContent: _('Kaynak: poe2db') }) : null));
}

/* ---- favoriler ve son bakılanlar (tarayıcıda saklanır) ---- */
function load(key) {
  try {
    const value = JSON.parse(localStorage.getItem('poegems.' + key));
    return Array.isArray(value) ? value : [];
  } catch { return []; }
}
const save = (key, ids) => localStorage.setItem('poegems.' + key, JSON.stringify(ids));

function drawShelf(node, title, ids) {
  const gems = ids.map(id => byId.get(id)).filter(Boolean);
  node.replaceChildren(...(gems.length
    ? [el('h2', { className: 'title', textContent: title }), el('div', { className: 'gallery' }, ...gems.map(tile))] : []));
}

/* ---- arama ---- */
function search() {
  if (view === 'home') { closeSuggestions(); return SiteSearch.refresh(); }
  const q = $('search').value.trim().toLowerCase();
  const rank = g => g.name.toLowerCase().startsWith(q) ? 0 : 1;
  matches = q ? index.filter(g => g.name.toLowerCase().includes(q))
    .sort((a, b) => rank(a) - rank(b) || a.name.localeCompare(b.name)).slice(0, 10) : [];
  selected = 0;
  drawSuggestions();
}

function drawSuggestions() {
  $('suggest').replaceChildren(...matches.map((g, i) => el('li', {
    className: i === selected ? 'on' : '',
    onmousedown: e => { e.preventDefault(); open(g.id); },
  }, icon(g.icon), g.name, el('small', { textContent: kind(g) }))));
}

function closeSuggestions() {
  matches = [];
  drawSuggestions();
}

function open(id) {
  $('search').blur();
  closeSuggestions();
  navigate(href(id));
}

$('search').oninput = search;
$('search').onfocus = e => e.target.select();
$('search').onblur = closeSuggestions;
$('search').onkeydown = e => {
  if (view === 'home') {
    if (e.key === 'Enter') SiteSearch.first()?.click();
    else if (e.key === 'Escape') SiteSearch.clear();
    return;
  }
  if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
    e.preventDefault();
    if (!matches.length) return;
    selected = (selected + (e.key === 'ArrowDown' ? 1 : matches.length - 1)) % matches.length;
    drawSuggestions();
  } else if (e.key === 'Enter' && matches[selected]) {
    open(matches[selected].id);
  } else if (e.key === 'Escape') {
    closeSuggestions();
  }
};

/* ---- galeri ve filtreler ---- */
const filter = { kind: '', attrs: new Set(), tags: new Set(), weapon: '', tier: '', sort: '', favs: false, video: false, patch: false, text: '', textRank: null, cls: '', fit: 'easy' };
const PAGE_SIZE = 60;
let filtered = [], page = 1;

// Lineage gem'leri gizleme tercihi; Gemler sekmesinde ve support listesinde ortaktır.
let hideLineage = localStorage.getItem('poegems.hideLineage') === '1';
const hidden = g => hideLineage && Boolean(g.drop);
function lineageButton(onChange) {
  const button = el('button', { className: 'chip', title: _('Lineage gem\'leri göster / gizle') });
  const paint = () => {
    button.textContent = _('◆ Lineage gem\'ler: {0}', hideLineage ? _('gizli') : _('görünür'));
    button.classList.toggle('on', !hideLineage);
  };
  button.onclick = () => {
    hideLineage = !hideLineage;
    localStorage.setItem('poegems.hideLineage', hideLineage ? '1' : '0');
    paint();
    onChange();
  };
  paint();
  return button;
}

// Açıklama ve stat satırlarında arama: sunucu Türkçe/İngilizce metne bakar, sonuç sırası alaka sırasıdır.
let findCall = 0;
function findText(text) {
  const call = ++findCall;
  filter.text = text;
  if (!text.trim()) {
    filter.textRank = null;
    return applyFilters();
  }
  fetch('/api/find?q=' + encodeURIComponent(text))
    .then(r => r.json())
    .then(ids => {
      if (call !== findCall) return; // daha yeni bir sorgu başladı
      filter.textRank = new Map(ids.map((id, i) => [id, i]));
      applyFilters();
    })
    .catch(() => {});
}

function applyFilters() {
  const favs = new Set(load('fav'));
  filtered = index.filter(g =>
    (!filter.textRank || filter.textRank.has(g.id)) &&
    (!filter.favs || favs.has(g.id)) &&
    (!filter.video || g.video) &&
    (!filter.patch || g.patch) &&
    (!filter.cls || ClassFit.matches(g, filter.cls, filter.fit)) &&
    // "Lineage" etiketi seçiliyse gizleme uygulanmaz.
    (!hidden(g) || filter.tags.has('Lineage')) &&
    (!filter.kind || (filter.kind === 'support') === g.support) &&
    (!filter.attrs.size || [...filter.attrs].some(a => g.req[a] > 0)) &&
    [...filter.tags].every(tag => g.tags.includes(tag)) &&
    (!filter.weapon || (g.weapon || '').split(', ').includes(filter.weapon)) &&
    (!filter.tier || g.tier === +filter.tier));
  // Metin aramasında alaka sırası, aksi halde seçilen sıralama; varsayılan ad sırası (index sırası).
  if (filter.textRank) filtered.sort((a, b) => filter.textRank.get(a.id) - filter.textRank.get(b.id));
  else if (filter.sort === 'tier') filtered.sort((a, b) => (a.tier || 99) - (b.tier || 99) || a.name.localeCompare(b.name));
  page = 1;
  $('count').textContent = _p(filtered.length, '{0} gem');
  showPage();
  paintActive();
  paintStart();
}

function showPage() {
  closePreview();
  $('gallery').replaceChildren(...(filtered.length ? filtered.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE).map(tile)
    : [el('p', { className: 'gm-none' }, _('Bu filtrelerle gem bulunamadı. Bir filtreyi kaldırmayı dene.'), ' ',
      el('button', { type: 'button', className: 'chip', textContent: _('Temizle'), onclick: clearFilters })) ]));
  const pages = Math.ceil(filtered.length / PAGE_SIZE);
  const go = (label, target, disabled = false) => el('button', {
    textContent: label, disabled, className: label === String(page) ? 'on' : '',
    onclick: () => { page = target; showPage(); scrollTo(0, 0); },
  });
  // İlk, son ve bulunulan sayfanın iki komşusu; arası "…".
  const numbers = [...Array(pages)].map((_unused, i) => i + 1).filter(n => n === 1 || n === pages || Math.abs(n - page) <= 2);
  $('pager').replaceChildren(...(pages < 2 ? [] : [
    go('‹', page - 1, page === 1),
    ...numbers.flatMap((n, i) => [i && n - numbers[i - 1] > 1 ? el('span', { textContent: '…' }) : null, go(String(n), n)]),
    go('›', page + 1, page === pages),
  ].filter(Boolean)));
}

function chip(label, isOn, toggle, extraClass = '') {
  const button = el('button', { className: `chip ${extraClass}`, textContent: label });
  button.classList.toggle('on', isOn());
  button.onclick = () => { toggle(); drawFilters(); applyFilters(); };
  return button;
}
const flip = (set, value) => () => set.has(value) ? set.delete(value) : set.add(value);

// Etkiye göre hızlı arama: her düğme, sitenin diline göre arama kutusuna bir Türkçe kök ya da İngilizce terim yazar (esanlamlilar.json Türkçe kökleri genişletir).
// [etiket, Türkçe kök, İngilizce terim]
const EFFECTS = [
  [_('Dondurma'), 'donma', 'freeze'], [_('Yakma'), 'yanma', 'ignite'], [_('Şok'), 'sok', 'shock'], [_('Zehir'), 'zehir', 'poison'], [_('Kanama'), 'kanama', 'bleed'],
  [_('Kritik'), 'kritik', 'critical'], [_('Sersemletme'), 'sersem', 'stun'], [_('İyileşme'), 'iyiles', 'recovery'], [_('Minyon'), 'minyon', 'minion'],
  [_('Mermi'), 'mermi', 'projectile'], [_('Zincir'), 'zincir', 'chain'], [_('Alan hasarı'), 'area', 'area'], [_('Lanet'), 'lanet', 'curse'], [_('Totem'), 'totem', 'totem'],
  [_('Zırh'), 'zirh', 'armour'], [_('Kaçınma'), 'kacinma', 'evasion'], [_('Direnç'), 'direnc', 'resistance'], [_('Hız'), 'hiz', 'speed'], [_('Menzil'), 'menzil', 'range'],
];

const EFFECT_ICON = { freeze: '🧊', ignite: '🔥', shock: '⚡', poison: '☠', bleed: '🩸', critical: '🎯', stun: '💫', recovery: '💚', minion: '💀',
  projectile: '➶', chain: '⛓', area: '💥', curse: '🕯', totem: '🗿', armour: '🛡', evasion: '💨', resistance: '🔰', speed: '⏩', range: '📏' };

// Tüm filtreleri sıfırlar (Temizle düğmesi, boş sonuç mesajı ve etkin filtre çubuğu kullanır).
// /gemler?tur=skill|support: ana sayfadaki kısa yollar.
function gemsFromQuery() {
  const kind = new URLSearchParams(location.search).get('tur');
  if (!['skill', 'support'].includes(kind) || filter.kind === kind) return;
  clearFilters();
  filter.kind = kind;
  drawFilters();
  applyFilters();
}
function clearFilters() {
  Object.assign(filter, { kind: '', weapon: '', tier: '', sort: '', favs: false, video: false, patch: false, text: '', textRank: null, cls: '', fit: 'easy' });
  findCall++;
  filter.attrs.clear();
  filter.tags.clear();
  drawFilters();
  applyFilters();
}

// Etkin filtreler: [etiket, kaldır] listesi; çubuk ve telefondaki "Filtreler (n)" sayacı bunu kullanır.
function activeFilters() {
  const out = [];
  const drop = fn => () => { fn(); drawFilters(); applyFilters(); };
  if (filter.kind) out.push([filter.kind === 'support' ? 'Support' : 'Skill', drop(() => { filter.kind = ''; })]);
  if (filter.cls) out.push([_('Sınıf: {0}', filter.cls), drop(() => { filter.cls = ''; })]);
  for (const a of filter.attrs) out.push([a, drop(() => filter.attrs.delete(a))]);
  if (filter.text.trim()) out.push([_('Etki / arama: {0}', filter.text.trim()), () => { findText(''); drawFilters(); }]);
  if (filter.weapon) out.push([_('Silah: {0}', filter.weapon), drop(() => { filter.weapon = ''; })]);
  if (filter.tier) out.push(['Tier ' + filter.tier, drop(() => { filter.tier = ''; })]);
  if (filter.sort) out.push([_('Sırala: tier\'a göre'), drop(() => { filter.sort = ''; })]);
  if (filter.favs) out.push([_('★ Favoriler'), drop(() => { filter.favs = false; })]);
  if (filter.video) out.push([_('▶ Videolu'), drop(() => { filter.video = false; })]);
  if (filter.patch) out.push([_('Patch\'te değişenler'), drop(() => { filter.patch = false; })]);
  for (const t of filter.tags) out.push([t, drop(() => filter.tags.delete(t))]);
  return out;
}

function paintActive() {
  const list = activeFilters();
  $('gm-fcount').textContent = String(list.length);
  $('gm-fcount').hidden = !list.length;
  put($('gm-active'), ...(list.length ? [el('div', { className: 'gm-active' }, el('span', { className: 'lbl', textContent: _('Filtreler:') }),
    ...list.map(([label, remove]) => el('span', { className: 'pill' }, label, el('button', { type: 'button', textContent: '✕', title: _('Kaldır'), ariaLabel: _('Kaldır') + ': ' + label, onclick: remove }))),
    el('button', { type: 'button', className: 'chip', textContent: _('Temizle'), onclick: clearFilters }))] : []));
}

// "Buradan başla": filtre yokken, ilk sayfada sık kullanılan skill'ler ve rastgele gem.
const GEM_STARTERS = ['Fireball', 'Arc', 'Spark', 'Ice Nova', 'Freezing Trap', 'Boneshatter', 'Lightning Arrow', 'Contagion'];
function paintStart() {
  const idle = !activeFilters().length && page === 1;
  const list = GEM_STARTERS.map(name => index.find(g => g.name === name && !g.support && g.tier !== 0)).filter(Boolean);
  put($('gm-start'), ...(idle && list.length ? [el('section', { className: 'gm-start' }, el('h2', { textContent: _('Buradan başla') }),
    el('div', { className: 'strip' }, ...list.map(g => el('a', { className: 'st', href: href(g.id) }, icon(g.icon), el('b', { textContent: g.name, lang: 'en' }))),
      el('button', { type: 'button', className: 'chip', textContent: _('🎲 Rastgele bir gem'), onclick: () => {
        const pool = index.filter(g => g.tier !== 0 && !hidden(g));
        navigate(href(pool[Math.floor(Math.random() * pool.length)].id));
      } })))] : []));
}

function drawFilters() {
  const counts = new Map();
  index.forEach(g => g.tags.forEach(tag => counts.set(tag, (counts.get(tag) || 0) + 1)));
  const tags = [...counts.keys()].sort((a, b) => counts.get(b) - counts.get(a));
  const tagChip = tag => chip(tag, () => filter.tags.has(tag), flip(filter.tags, tag));
  const kindChip = (value, label, sub) => {
    const button = chip(label, () => filter.kind === value, () => { filter.kind = value; }, 'big');
    if (sub) button.append(el('small', { textContent: sub }));
    return button;
  };
  const attrChip = (a, label) => chip(label, () => filter.attrs.has(a), flip(filter.attrs, a), 'big ' + a);

  const select = (key, placeholder, values, label = v => v) => {
    const node = el('select', {}, el('option', { value: '', textContent: placeholder }),
      ...values.map(v => el('option', { value: v, textContent: label(v) })));
    node.value = filter[key];
    node.onchange = () => { filter[key] = node.value; drawFilters(); applyFilters(); };
    return node;
  };
  const weapons = [...new Set(index.flatMap(g => g.weapon ? g.weapon.split(', ') : []))].sort();
  const tiers = [...new Set(index.map(g => g.tier).filter(Boolean))].sort((a, b) => a - b);

  const wasOpen = $('filters').querySelector('.gm-more')?.open;
  const box = el('input', {
    className: 'box', value: filter.text, autocomplete: 'off',
    placeholder: _('Açıklama ya da stat içinde ara… (Türkçe: donma, kritik, zehir; İngilizce de olur)'),
  });
  let typing;
  box.oninput = () => { clearTimeout(typing); typing = setTimeout(() => findText(box.value), 250); };
  const card = (n, title, hintText, ...children) => el('section', { className: 'gm-card' },
    el('h3', {}, el('span', { className: 'n', textContent: String(n) }), title, hintText ? el('small', { textContent: hintText }) : null), ...children);
  const moreOpen = Boolean(wasOpen || filter.weapon || filter.tier || filter.sort || filter.favs || filter.video || filter.tags.size);
  $('filters').replaceChildren(
    ...[patchStrip()].filter(Boolean),
    card(1, _('Ne arıyorsun?'), '', el('div', { className: 'row' },
      kindChip('', _('Hepsi')), kindChip('skill', 'Skill', _('saldırı, büyü')), kindChip('support', 'Support', _('skill\'e takılır')))),
    card(2, _('Etkiye göre'), '', box, el('div', { className: 'row eff' },
      ...EFFECTS.map(([label, trQuery, enQuery]) => {
        const query = SITE_LANG === 'en' ? enQuery : trQuery;
        return chip((EFFECT_ICON[enQuery] || '') + ' ' + label, () => filter.text === query, () => findText(filter.text === query ? '' : query));
      }))),
    card(3, _('Nitelik'), _('gem\'in gerektirdiği özellik'), el('div', { className: 'row' },
      attrChip('Strength', _('Strength · Güç')), attrChip('Dexterity', _('Dexterity · Çeviklik')), attrChip('Intelligence', _('Intelligence · Zeka')))),
    card(4, _('Sınıfıma uygun'), _('nitelik şartı kolay karşılanan gem\'ler'),
      el('div', { className: 'row cf-chips' }, ...ClassFit.CLASSES.map(c => {
        const button = chip(c + ' · ' + ClassFit.ATTRS[c].join('·'), () => filter.cls === c, () => { filter.cls = filter.cls === c ? '' : c; if (filter.cls) saveClass(c); });
        button.prepend(el('img', { src: `/art/${c.toLowerCase()}.webp`, alt: '' }));
        return button;
      })),
      filter.cls ? el('div', { className: 'row' }, ...[['easy', _('Kolay karşılananlar')], ['part', _('Kısmen olanlar da')], ['made', _('★ Sınıfa özgü ipucu')]]
        .map(([mode, label]) => chip(label, () => filter.fit === mode, () => { filter.fit = mode; }))) : null),
    el('details', { className: 'gm-more', open: moreOpen },
      el('summary', {}, _('Daha fazla filtre'), el('small', { textContent: _('silah, tier, sıralama, favori, video, etiketler') })),
      el('div', { className: 'row' },
        select('weapon', _('Silah: hepsi'), weapons),
        select('tier', _('Tier: hepsi'), tiers, v => 'Tier ' + v),
        select('sort', _('Sırala: ada göre'), ['tier'], () => _('Sırala: tier\'a göre')),
        chip(_('★ Favoriler'), () => filter.favs, () => { filter.favs = !filter.favs; }),
        chip(_('▶ Videolu ({0})', index.filter(g => g.video).length), () => filter.video, () => { filter.video = !filter.video; }),
        lineageButton(applyFilters)),
      el('div', { className: 'row' }, ...tags.slice(0, 16).map(tagChip)),
      el('details', { open: tags.slice(16).some(tag => filter.tags.has(tag)) },
        el('summary', { textContent: _('Diğer etiketler') }),
        el('div', { className: 'row' }, ...tags.slice(16).map(tagChip)))));
}

// Başlık: iki yanda gem simgeleri (süs) ve "Bu sayfa nasıl okunur?" paneli. Panel her açılışta kapalı gelir, açık durumu saklanmaz.
function paintGemsIntro() {
  const pick = names => names.map(n => index.find(g => g.name === n)).filter(g => g?.icon);
  const side = (id, names, sizes) => put($(id), ...pick(names).map((g, i) => el('span', { className: 'pl-hmedal', style: `--s:${sizes[i]}px` }, el('img', { src: g.icon, alt: '' }))));
  side('gm-gems-l', ['Ice Nova', 'Arc', 'Fireball'], [44, 56, 70]);
  side('gm-gems-r', ['Boneshatter', 'Freezing Trap', 'Lightning Arrow'], [70, 56, 44]);
  const box = (title, ...children) => el('div', { className: 'gm-box' }, el('b', { textContent: title }), ...children);
  const guide = el('details', { className: 'pl-guide gm-guide' }, el('summary', { textContent: _('Bu sayfa nasıl okunur?') }),
    el('div', { className: 'gm-boxes' },
      box(_('Skill ve Support'), el('p', { textContent: _('Skill gem\'ler ana yeteneğindir (ateş topu, ok…). Support gem\'ler bir skill\'in soketine takılıp onu değiştirir ya da güçlendirir. Kutucuktaki küçük rozet hangisi olduğunu söyler.') })),
      box(_('Alt çizgi rengi ve Tier'), el('p', { className: 'a-str', textContent: _('Kırmızı: Strength gerektirir') }), el('p', { className: 'a-dex', textContent: _('Yeşil: Dexterity gerektirir') }),
        el('p', { className: 'a-int', textContent: _('Mavi: Intelligence gerektirir') }),
        el('p', { textContent: _('T harfinden sonraki sayı gem\'in tier\'ıdır; yüksek tier daha ileri bir seviyeden açılır.') })),
      box(_('Nasıl bulurum?'), el('p', { textContent: _('Adını biliyorsan üstteki kutuya yaz. Bilmiyorsan "Etkiye göre" düğmelerini (dondurma, zehir…) kullan. Üç filtre birlikte çalışır: tür, etki, nitelik. Bir kutucuğa tıkla: gem kartı açılır.') }))));
  put($('gm-guide'), guide);
  $('gm-info').onclick = () => { guide.open = true; guide.scrollIntoView({ behavior: 'smooth', block: 'start' }); };
  $('gm-fbtn').onclick = () => $('filters').classList.toggle('open');
}

/* ---- kart ---- */
const num = n => Math.round(n * 100) / 100;
// PoB alan adı -> [etiket, biçim]
const INFO = {
  costMana: ['Mana', v => v],
  costLife: [_('Can maliyeti'), v => v],
  costES: [_('Energy Shield maliyeti'), v => v],
  costWard: [_('Ward maliyeti'), v => v],
  costManaPercent: ['Mana', v => '%' + v],
  costLifePercent: [_('Can maliyeti'), v => '%' + v],
  costManaPerMinute: ['Mana / sn', v => num(v / 60)],
  costManaPercentPerMinute: ['Mana / sn', v => '%' + num(v / 60)],
  costLifePerMinute: ['Can / sn', v => num(v / 60)],
  costLifePercentPerMinute: ['Can / sn', v => '%' + num(v / 60)],
  costESPercentPerMinute: [_('Energy Shield / sn'), v => '%' + num(v / 60)],
  costRagePerMinute: ['Rage / sn', v => num(v / 60)],
  costWardPerMinute: ['Ward / sn', v => num(v / 60)],
  spiritReservationFlat: ['Spirit', v => v],
  reservationMultiplier: [_('Rezervasyon çarpanı'), v => (v > 0 ? '+' : '') + v + '%'],
  manaMultiplier: [_('Maliyet çarpanı'), v => (100 + v) + '%'],
  levelRequirement: [_('Gereken seviye'), v => v],
  baseMultiplier: [_('Saldırı hasarı'), v => '%' + Math.round(v * 100)],
  attackSpeedMultiplier: [_('Saldırı hızı'), v => (v > 0 ? '+' : '') + v + '%'],
  attackTime: [_('Saldırı süresi'), v => num(v / 1000) + ' sn'],
  additionalAttackTime: [_('Ek saldırı süresi'), v => v + ' sn'],
  critChance: [_('Kritik şansı'), v => '%' + v],
  cooldown: [_('Bekleme süresi'), v => v + ' sn'],
  storedUses: [_('Kullanım hakkı'), v => v],
};

// Değeri 0 olunca anlamsız olan satırlar gösterilmez.
const HIDE_ZERO = new Set(['levelRequirement', 'costWard']);

function field(label, value) {
  return el('div', {}, label + ': ', el('b', { textContent: String(value) }));
}

function effectBody(g, effect, level) {
  // Seviyesi olmayan yetenekler (ör. ek etkiler) en yakın alt seviyeyi gösterir.
  const lv = [...effect.levels].reverse().find(l => l <= level) ?? effect.levels[0];
  const info = effect.info[lv] || {};
  const fields = Object.entries(INFO)
    .filter(([key]) => info[key] !== undefined && !(HIDE_ZERO.has(key) && !info[key]))
    .map(([key, [label, format]]) => field(label, format(info[key])));
  if (effect.castTime && !g.support && g.type !== 'Attack') {
    fields.push(field(_('Cast süresi'), num(effect.castTime) + ' sn'));
  }
  const stats = effect.sets.flatMap(set => [
    effect.sets.length > 1 ? el('h2', { textContent: set.label }) : null,
    ...set.lines[lv].map(line => el('div', { className: 'stat' }, tx(g, line))),
  ]).filter(Boolean);
  return [
    fields.length ? el('section', { className: 'grid' }, ...fields) : null,
    stats.length ? el('section', {}, ...stats) : null,
    effect.quality.length ? el('section', {}, el('h2', { textContent: _('Kalite %20 ile ek olarak') }),
      ...effect.quality.map(line => el('div', { className: 'stat' }, tx(g, line)))) : null,
  ].filter(Boolean);
}

const effects = (g, level, redraw = null) => g.effects.flatMap((effect, i) => [
  el('section', {},
    i ? el('h2', { textContent: effect.name }) : null,
    effect.description ? tx(g, effect.description) : el('em', { textContent: _('Açıklama yok.') })),
  ...effectBody(g, effect, level),
]);

const metaLine = g => [kind(g), !g.support && g.type, g.tier ? 'Tier ' + g.tier : null].filter(Boolean).join(' · ');
const gemHeader = (g, ...extra) => el('header', {}, icon(g.icon),
  el('div', {}, el('h1', { textContent: g.name, lang: 'en' }), el('div', { className: 'sub', textContent: metaLine(g) })), ...extra);
const tagSection = g => g.tags.length
  ? el('section', {}, ...g.tags.map(tag => el('span', { className: 'tag t', textContent: tag }))) : null;

// state.level: seçili seviye. Dil değişince de aynı seviyeyle yeniden çizilsin diye paint ortaktır.
// Oyun içi skill önizlemesi (yalnız videosu olan skill'lerde). ~1 MB olduğu için kendiliğinden inmez:
// oynat düğmesine basılınca yüklenir. Sessiz başlar, döngüde oynar, kontroller açıktır.
function videoSection(g) {
  if (!g.video) return null;
  const mb = (g.video.size / 1048576).toFixed(1).replace('.', ',');
  const frame = el('div', { className: 'vidframe' });
  const play = el('button', { className: 'playbtn', title: _('Skill önizlemesini oynat') },
    el('span', { textContent: '▶' }), el('small', { textContent: _('Skill önizlemesi · {0} MB', mb) }));
  play.onclick = () => {
    const video = el('video', { src: g.video.url, loop: true, muted: true, controls: true, playsInline: true });
    video.onerror = () => frame.replaceChildren(el('p', { className: 'hint', textContent: _('Video yüklenemedi.') }));
    frame.replaceChildren(video);
    video.play().catch(() => {}); // oynatma engellenirse kontroller yine de açık
  };
  frame.append(play);
  return el('section', { className: 'skillvideo' }, frame,
    el('div', { className: 'sub vidcap', textContent: _('Oyun içi önizleme · © Grinding Gear Games') }));
}

function levelSlider(g, state, paint) {
  const max = Math.max(...g.effects[0].levels);
  if (max <= 1) return null;
  const output = el('b', { textContent: '1' });
  const range = el('input', { type: 'range', min: 1, max, value: 1 });
  range.oninput = () => { output.textContent = range.value; state.level = +range.value; hideTip(); paint(); };
  return el('section', {}, el('label', {}, _('Gem seviyesi '), output,
    max > g.maxLevel ? el('span', { className: 'sub', textContent: _('  (normalde en fazla {0})', g.maxLevel) }) : null), range);
}

// Bir skill'in support'larını sıralar: önce oyunun önerdikleri, sonra benzer skill'lerde önerilme yüzdesine göre;
// uyarılı (soluk) olanlar kendi grubunun sonunda. detail: skill'in /api/gem yanıtı (fit, recommended, warn).
function rankSupports(list, detail) {
  const rec = new Set(detail?.recommended || []), fit = detail?.fit || {}, warn = detail?.warn || {};
  return [...list].sort((a, b) => (rec.has(b.id) - rec.has(a.id)) || (!!warn[a.id] - !!warn[b.id])
    || ((fit[b.id] ?? 0) - (fit[a.id] ?? 0)) || a.name.localeCompare(b.name));
}

// Satır sonundaki etiket: oyunun önerdiği support'a ⭐, diğerlerine "%72 önerilir" (benzer skill'lerde oyunun önerme oranı).
function fitChip(id, detail) {
  const pct = detail?.fit?.[id];
  if (pct === undefined) return null;
  return detail.recommended?.includes(id)
    ? el('span', { className: 'fitchip rec', textContent: _('⭐ Önerilen'),
      title: _('Oyunun bu skill için önerdiği support. Benzer skill\'lerin %{0}\'sinde de önerilir.', pct) })
    : el('span', { className: 'fitchip', textContent: _('%{0} önerilir', pct), title: _('Benzer skill\'lerin %{0}\'sinde oyun bu support\'u önerir.', pct) });
}
const FIT_NOTE = _('Sıra: oyunun önerdikleri, sonra benzer skill\'lerin önerilerine göre. DPS hesabı değildir.');

// Sağdaki uyumlu gem listesi: skill için support'lar, support için skill'ler.
// detail verilirse (skill kartı) support'lar önerilir sırasında ve yüzdeleriyle gelir; "A-Z" ile eski sıraya dönülür.
function gemPanel(gems, kindName, warn = {}, detail = null) {
  const ranked = Boolean(detail?.fit && Object.keys(detail.fit).length);
  const recIds = new Set(detail?.recommended || []);
  let sortMode = 'fit';
  try { if (localStorage.getItem('poegems.supsort') === 'az') sortMode = 'az'; } catch { /* localStorage kapalı olabilir */ }

  const rows = gems.map(g => {
    const note = warn[g.id] && (kindName === 'skill' ? _('⚠ {0} hasarı vermeyen skill', warn[g.id]) : _('⚠ {0} hasarı gerekir', warn[g.id]));
    const row = el('a', { className: note ? 'support weak' : 'support', href: href(g.id) }, icon(g.icon),
      el('span', {}, g.name, dropLine(g), note ? el('small', { textContent: note }) : null,
        g.once ? el('small', { textContent: _('Karakterde tek skill\'e takılır') }) : null),
      g.video ? el('span', { className: 'vidbadge', textContent: '▶', title: _('Skill önizleme videosu var') }) : null,
      patchBadge(g, true),
      fitChip(g.id, detail));
    row.onmouseenter = () => schedulePreview(g.id, row);
    row.onmouseleave = scheduleClose;
    row.onclick = closePreview;
    return row;
  });
  const rowOf = new Map(gems.map((g, i) => [g, rows[i]]));
  const recGems = gems.filter(g => recIds.has(g.id)), otherGems = gems.filter(g => !recIds.has(g.id));
  const sepRec = el('div', { className: 'sep' }), sepOther = el('div', { className: 'sep', textContent: _('Diğer uyumlu support\'lar') });
  const list = el('div', { className: 'supports' });
  list.onscroll = closePreview;

  // Satırlar bir kez kurulur; sıralama yalnızca DOM sırasını değiştirir, arama süzgeci olduğu gibi çalışır.
  const arrange = () => {
    const byFit = ranked && sortMode === 'fit';
    const ordered = byFit ? rankSupports(gems, detail) : gems;
    if (byFit && recGems.length) {
      list.replaceChildren(sepRec, ...ordered.filter(g => recIds.has(g.id)).map(g => rowOf.get(g)),
        sepOther, ...ordered.filter(g => !recIds.has(g.id)).map(g => rowOf.get(g)));
    } else {
      list.replaceChildren(...ordered.map(g => rowOf.get(g)));
    }
  };

  const input = el('input', { className: 'box', placeholder: _('{0} ara…', kindName[0].toUpperCase() + kindName.slice(1)), autocomplete: 'off' });
  const title = el('h2');
  const show = () => {
    const q = input.value.trim().toLowerCase();
    rows.forEach((row, i) => { row.hidden = hidden(gems[i]) || !gems[i].name.toLowerCase().includes(q); });
    title.textContent = _('Uyumlu {0} gem\'ler ({1})', kindName, gems.filter(g => !hidden(g)).length);
    const visible = group => group.filter(g => !rowOf.get(g).hidden).length;
    sepRec.textContent = _('Oyunun önerdikleri ({0})', visible(recGems));
    sepRec.hidden = !visible(recGems);
    sepOther.hidden = !visible(otherGems);
    closePreview();
  };
  input.oninput = show;
  // Listedeki tercih değişince arkadaki Gemler sekmesi de güncellensin.
  const toggle = gems.some(g => g.drop) ? lineageButton(() => { show(); drawFilters(); applyFilters(); }) : null;

  const modes = [['fit', _('Önerilen sıra')], ['az', 'A-Z']];
  const buttons = modes.map(([mode, label]) => {
    const button = el('button', { className: 'chip', textContent: label });
    button.onclick = () => {
      sortMode = mode;
      try { localStorage.setItem('poegems.supsort', mode); } catch { /* kalıcı olmasa da çalışır */ }
      paintModes();
      arrange();
      show();
      list.scrollTop = 0;
    };
    return button;
  });
  const paintModes = () => buttons.forEach((b, i) => b.classList.toggle('on', modes[i][0] === sortMode));
  paintModes();
  arrange();
  show();
  return el('aside', { className: 'side' },
    title,
    el('p', { className: 'hint', textContent: _('Üzerine gel: bilgisi açılır. Liste etiket kurallarına göredir; silah kısıtı hesaba katılmaz.') }),
    ranked ? el('p', { className: 'hint', textContent: FIT_NOTE }) : null,
    ranked && !recGems.length ? el('p', { className: 'hint', textContent: _('Bu skill için oyun öneri listesi yok; yüzdeler benzer skill\'lerden tahmindir.') }) : null,
    gems.some(g => g.video) ? el('p', { className: 'hint', textContent: _('▶ işaretli skill\'lerin önizleme videosu var.') }) : null,
    Object.keys(warn).length ? el('p', { className: 'hint', textContent: _('⚠ Soluk olanlar: skill kendi başına gereken hasarı vermiyor, bu yüzden support boşa gidebilir. Eşya ya da başka bir support ile çalışabilir. Tahmindir.') }) : null,
    toggle, ranked ? el('div', { className: 'row sortbar' }, ...buttons) : null, input, list);
}

function starButton(g) {
  const button = el('button', { className: 'star', title: _('Favorilere ekle / çıkar') });
  const paint = () => {
    const on = load('fav').includes(g.id);
    button.textContent = on ? '★' : '☆';
    button.classList.toggle('on', on);
  };
  button.onclick = () => {
    const favs = load('fav');
    save('fav', favs.includes(g.id) ? favs.filter(id => id !== g.id) : [g.id, ...favs]);
    paint();
  };
  paint();
  return button;
}

// Gem kartında: skill'i Skill planına (/kurulum) ekler; oyunun önerdiği support'larla gelir.
function setupAdd(g) {
  if (g.support || g.tier === 0 || typeof Setup === 'undefined') return null;
  const note = el('span', { className: 'sub' });
  const button = el('button', { type: 'button', className: 'chip', textContent: _('➕ Skill planına ekle'), title: _('Skill planlayıcıya ekler; oyunun önerdiği support\'larla dolar') });
  button.onclick = async () => {
    button.disabled = true;
    const result = await Setup.add(g.id);
    button.disabled = false;
    put(note, result === 'ok' ? _('Eklendi. ') : result === 'have' ? _('Zaten planında. ') : _('Plan dolu ({0} skill). ', 16),
      el('a', { href: L('/kurulum'), textContent: _('Planı aç') }));
  };
  return el('section', { className: 'setupadd' }, button, el('a', { className: 'chip', href: L('/mekanik') + '?' + new URLSearchParams({ id: 'gem:' + g.id }), textContent: _('Bununla build keşfet') }), window.Bench ? Bench.sendButton({ skills: [[g.id]] }) : null, note);
}

// Gem kartındaki "Sınıflara uyum": on sınıf portresi (halka rengi nitelik uyumu), seçili sınıfla poe.ninja araması.
const CLASS_KEY = 'poegems.class';
const savedClass = () => { try { const c = localStorage.getItem(CLASS_KEY); return ClassFit.CLASSES.includes(c) ? c : ''; } catch { return ''; } };
const saveClass = c => { try { localStorage.setItem(CLASS_KEY, c); } catch { /* kalıcı olmasa da çalışır */ } };
function classSection(g) {
  if (g.support) return null;
  const made = ClassFit.designed(g.icon);
  const list = [...ClassFit.CLASSES].sort((a, b) => (made === b) - (made === a) || ClassFit.fit(g.req, b) - ClassFit.fit(g.req, a));
  const easy = list.filter(c => ClassFit.fit(g.req, c) === 3);
  const say = list.every(c => !ClassFit.fit(g.req, c)) ? _('Bu gem nitelik istemiyor: her sınıf kullanabilir.')
    : easy.length ? _('{0} en kolay şu sınıflara oturur: {1}.', g.name, easy.join(', '))
      : _('Hiçbir sınıf tek başına tam karşılamıyor; iki niteliğe de yatırım gerekir.');
  const text = [_('Nitelik istemez'), _('Zor karşılanır'), _('Kısmen karşılanır'), _('Kolay karşılanır')];
  const host = el('div');
  let cls = savedClass() || made || list[0];
  const paint = () => {
    let league = '';
    try { league = localStorage.getItem('poegems.league') || ''; } catch { /* kayıt kapalı olabilir */ }
    put(host,
      el('div', { className: 'cf-cls' }, ...list.map(c => el('button', { type: 'button', className: `cf-c l${ClassFit.fit(g.req, c)}${c === cls ? ' on' : ''}`,
        ariaPressed: String(c === cls), onclick: () => { cls = c; saveClass(c); paint(); } },
      el('span', { className: 'cf-ring' }, el('img', { src: `/art/${c.toLowerCase()}.webp`, alt: '' })),
      el('b', { textContent: c + (made === c ? ' ★' : '') }), el('small', { textContent: text[ClassFit.fit(g.req, c)] })))),
      el('a', { className: 'chip cf-ninja', target: '_blank', rel: 'noopener', textContent: _('{0} + {1}: gerçek build\'leri poe.ninja\'da gör →', cls, g.name),
        href: Ninja.url({ league: league || 'Conquerors of Wraeclast', cls, skills: [g.name] }) }));
  };
  paint();
  return el('section', { className: 'classfit' }, el('h3', { textContent: _('Sınıflara uyum') }),
    el('div', { className: 'cf-say' }, say, el('small', { textContent: made
      ? _('★ {0} için tasarlanmış olabilir (oyunun ikon adından ipucu, resmi bilgi değil).', made)
      : _('Halka rengi nitelik şartının ne kadar kolay karşılandığını söyler; gem\'ler sınıfa kilitli değildir.') })),
    host);
}

// "Bu patch'te ne değişti": changes.json farkı, kartın en üstünde. Eski satırlar üstü çizili, yeniler vurgulu.
function patchSection(g) {
  const change = g.change;
  if (!change) return null;
  const game = change.game || PATCH.game || '';
  if (change.fresh) {
    return el('section', { className: 'ptsec new' }, el('h3', {}, el('span', { className: 'pbadge new inline', textContent: _('YENİ') }),
      _('Oyun {0} ile geldi', game)));
  }
  const lines = (list, cls) => el('ul', { className: 'ptlines ' + cls }, ...list.map(x => el('li', {}, tx(g, x))));
  const pair = (oldNode, newNode, dir) => el('div', { className: 'ptpair' },
    el('div', { className: 'old' }, el('small', { textContent: _('Önce') }), oldNode),
    el('div', { className: 'now' + (dir ? ' d-' + dir : '') }, el('small', { textContent: _('Şimdi') + (ARROW[dir] || '') }), newNode));
  const infoLabel = key => (INFO[key] ? INFO[key][0] : key);
  const infoValue = (key, v) => (v == null ? '—' : (INFO[key] ? INFO[key][1](v) : (key === 'baseMultiplier' ? Math.round(v * 100) + '%' : String(v))));
  const rows = change.c.map(c => {
    switch (c.k) {
      case 'desc': return pair(tx(g, c.old), tx(g, c.new), null);
      case 'stat': return el('div', {}, el('small', { className: 'ptwhere', textContent: _('Seviye {0}', c.lvl) }),
        pair(c.old.length ? lines(c.old, 'old') : el('em', { textContent: _('(yok)') }), c.new.length ? lines(c.new, 'now') : el('em', { textContent: _('(kalktı)') }), c.dir));
      case 'quality': return el('div', {}, el('small', { className: 'ptwhere', textContent: _('Kalite') }),
        pair(c.old.length ? lines(c.old, 'old') : el('em', { textContent: _('(yok)') }), c.new.length ? lines(c.new, 'now') : el('em', { textContent: _('(kalktı)') }), c.dir));
      case 'info': return el('div', { className: 'ptinfo' }, el('small', { className: 'ptwhere', textContent: _('Seviye {0}', c.lvl) }),
        el('b', { textContent: infoLabel(c.stat) }), ' ', el('span', { className: 'o', textContent: infoValue(c.stat, c.old) }), ' → ',
        el('span', { className: 'n ' + (c.dir || ''), textContent: infoValue(c.stat, c.new) + (ARROW[c.dir] || '') }));
      case 'tags': return el('div', { className: 'ptinfo' }, el('b', { textContent: _('Etiketler') }), ' ',
        ...c.add.map(x => el('span', { className: 'tag t ptadd', textContent: '+ ' + x })), ...c.del.map(x => el('span', { className: 'tag t ptdel', textContent: '− ' + x })));
      case 'req': return el('div', { className: 'ptinfo' }, el('b', { textContent: _('Gereksinim') }), ' ', _('Nitelik şartı ya da tier değişti'));
      default: return null;
    }
  }).filter(Boolean);
  if (!rows.length) return null;
  const dir = change.dir || 'changed';
  return el('section', { className: 'ptsec ' + dir }, el('h3', {}, el('span', { className: 'pbadge inline ' + dir, textContent: PATCH_LABEL[dir]() }),
    PATCH_TITLE[dir](game)), ...rows);
}

function drawCard(g) {
  const req = Object.entries(g.req).filter(([, v]) => v > 0).map(([k]) => k);
  const extra = [
    req.length ? field(_('Gereken özellik'), req.join(', ')) : null,
    g.weapon ? field(_('Silah'), g.weapon) : null,
  ].filter(Boolean);
  const state = { level: 1 };
  const body = el('div');
  const paint = () => body.replaceChildren(...effects(g, state.level, paint));
  paint();
  const info = el('div', { className: 'info' }, ...[
    gemHeader(g, starButton(g)),
    patchSection(g),
    videoSection(g),
    tagSection(g),
    setupAdd(g),
    dropSection(g),
    extra.length ? el('section', { className: 'grid' }, ...extra) : null,
    levelSlider(g, state, paint),
    g.once ? el('section', {}, el('div', { className: 'sub warn', textContent: _('Karakterde yalnız bir skill\'e takılabilir.') })) : null,
    body,
    classSection(g),
    Synergy.card(g),
  ].filter(Boolean));
  const related = ((g.support ? g.skills : g.supports) || []).map(id => byId.get(id)).filter(Boolean);
  $('modal').classList.toggle('wide', related.length > 0);
  $('card').replaceChildren(...[info, related.length ? gemPanel(related, g.support ? 'skill' : 'support', g.warn, g.support ? null : g) : null].filter(Boolean));
  $('card').scrollTop = 0;
  info.scrollTop = 0;
}

/* ---- gem verisi ---- */
const gemCache = new Map();
function getGem(id) {
  if (!gemCache.has(id)) {
    gemCache.set(id, fetch('/api/gem?id=' + encodeURIComponent(id)).then(r => {
      if (!r.ok) throw new Error(r.status);
      return r.json();
    }).catch(error => { gemCache.delete(id); throw error; }));
  }
  return gemCache.get(id);
}

/* ---- support önizlemesi ---- */
const preview = $('preview');
let openTimer, closeTimer, previewId = null;

function closePreview() {
  clearTimeout(openTimer);
  clearTimeout(closeTimer);
  previewId = null;
  preview.hidden = true;
  hideTip();
}

// Fare satırdan pencereye geçerken kapanmasın diye kısa bir gecikme.
function scheduleClose() {
  clearTimeout(openTimer);
  clearTimeout(closeTimer);
  closeTimer = setTimeout(closePreview, 250);
}

// level: pencerede gösterilecek gem seviyesi (build görüntüleyici skill'in kendi seviyesini verir).
function schedulePreview(id, row, level = 1) {
  clearTimeout(openTimer);
  clearTimeout(closeTimer);
  if (previewId === id && !preview.hidden) return;
  openTimer = setTimeout(async () => {
    previewId = id;
    let g;
    try { g = await getGem(id); } catch { return; }
    if (previewId !== id || !row.isConnected) return;
    hideTip();
    // Modal açıkken pencere modalın içinde, değilken sayfada durmalı.
    (row.closest('dialog') || document.body).append(preview);
    preview.replaceChildren(...[gemHeader(g), tagSection(g), dropSection(g), level > 1 ? el('section', {}, el('small', { className: 'sub', textContent: _('Sv {0} değerleri', level) })) : null, ...effects(g, level)].filter(Boolean));
    preview.hidden = false;
    preview.scrollTop = 0;
    const box = row.getBoundingClientRect(), width = preview.offsetWidth, height = preview.offsetHeight;
    const right = box.right + 8, left = box.left - width - 8;
    preview.style.left = Math.max(8, right + width <= innerWidth - 8 ? right : left) + 'px';
    preview.style.top = Math.max(8, Math.min(box.top - 20, innerHeight - height - 8)) + 'px';
  }, 300);
}

preview.onmouseenter = () => clearTimeout(closeTimer);
preview.onmouseleave = scheduleClose;
addEventListener('scroll', closePreview, { passive: true });

/* ---- sözlük ---- */
// Liste /api/terms'ten gelir (ilk açılışta bir kez); terim ayrıntısı /api/term ile.
const GROUP_DOT = {
  'Savunma ve kaynaklar': '#4f9f5a', 'Hasar': '#b4503f', 'Durum etkileri': '#d2a24a', 'Skill davranışları': '#4f7fc5',
  'Birikimler': '#9a6fc5', "Gem'ler": '#cfc8b8', 'Gem açıklamalarında': '#5f9fae', 'Oyun içeriği': '#7b6d52',
};
// Grup adları sunucudan Türkçe anahtar olarak gelir (kimlik); ekranda _() ile gösterilir.
const CORE_GROUPS = ['Durum etkileri', 'Hasar', 'Savunma ve kaynaklar', 'Skill davranışları', 'Birikimler', "Gem'ler"];
const GLOSS_CHIPS = [['', _('Hepsi')], ['core', _('Temel kavramlar')], ...CORE_GROUPS.map(g => [g, _(g)]),
  ['Gem açıklamalarında', _('Gem açıklamalarında')], ['Oyun içeriği', _('Oyun içeriği')]];
const GLOSS_PAGE = 60;
const gloss = { list: null, bySlug: new Map(), loading: null, q: '', group: '', sort: 'rank', letter: '', shown: GLOSS_PAGE, scroll: 0 };

// Büyük/küçük harf ve Türkçe karakter farkını yok sayar (sunucudaki fold() ile aynı): "Işık" = "ısık" = "isik".
const foldTr = text => text.replace(/İ/g, 'i').replace(/I/g, 'i').toLowerCase()
  .replace(/[çğıöşüâîû]/g, c => 'cgiosuaiu'['çğıöşüâîû'.indexOf(c)]);

function loadGlossary() {
  gloss.loading ??= fetch('/api/terms?lang=' + SITE_LANG).then(r => r.json()).then(list => {
    for (const t of list) {
      t.nameKey = foldTr(t.term);
      t.aliasKey = foldTr(t.aliases.join(' '));
      t.textKey = foldTr(`${t.short} ${t.tr}`);
      t.letter = /[a-z]/.test(t.nameKey[0]) ? t.nameKey[0].toUpperCase() : '#';
    }
    gloss.list = list;
    gloss.bySlug = new Map(list.map(t => [t.slug, t]));
  }).catch(error => { gloss.loading = null; throw error; });
  return gloss.loading;
}

const inGroup = (t, group) => !group || (group === 'core' ? t.core : t.group === group);
const dotOf = t => GROUP_DOT[t.group] || '#7b6d52';

// Aramaya uyanlar ve alaka puanı: ad ile başlıyor 0, ad içinde 1, takma ad 2, açıklama 3. Her sözcük bir yerde geçmeli.
function glossRows() {
  const words = foldTr(gloss.q.trim()).split(/\s+/).filter(Boolean), q = words.join(' ');
  const rows = [];
  for (const t of gloss.list) {
    if (words.length && !words.every(w => t.nameKey.includes(w) || t.aliasKey.includes(w) || t.textKey.includes(w))) continue;
    rows.push([!q ? 0 : t.nameKey.startsWith(q) ? 0 : t.nameKey.includes(q) ? 1 : t.aliasKey.includes(q) ? 2 : 3, t]);
  }
  return rows;
}

const termCard = t => el('a', { className: 'termcard', href: L('/sozluk/' + t.slug), style: `--dot:${dotOf(t)}` },
  el('h3', { textContent: t.term }),
  el('small', { className: 'sub', textContent: _(t.group) }),
  el('p', { textContent: t.short }),
  el('footer', {},
    el('span', { textContent: t.gems ? _('{0} gem\'de geçer', t.gems) : t.core ? _('Temel kavram') : '' }),
    t.aliases.length ? el('span', { textContent: t.aliases.slice(0, 2).join(', '), title: _('Diğer yazılışlar: ') + t.aliases.join(', ') }) : null));

function drawGlossary() {
  const base = glossRows();
  const chips = GLOSS_CHIPS.map(([value, label]) => {
    const n = base.filter(([, t]) => inGroup(t, value)).length;
    const chipNode = el('button', { className: 'chip' + (gloss.group === value ? ' on' : ''), disabled: !n && gloss.group !== value },
      label, el('small', { textContent: String(n) }));
    chipNode.onclick = () => { gloss.group = value; gloss.letter = ''; gloss.shown = GLOSS_PAGE; drawGlossary(); };
    return chipNode;
  });
  $('gloss-chips').replaceChildren(...chips);

  const grouped = base.filter(([, t]) => inGroup(t, gloss.group));
  const letters = new Map();
  grouped.forEach(([, t]) => letters.set(t.letter, (letters.get(t.letter) || 0) + 1));
  $('gloss-letters').replaceChildren(...[...'ABCDEFGHIJKLMNOPQRSTUVWXYZ#'].map(letter => {
    const button = el('button', { className: gloss.letter === letter ? 'on' : '', textContent: letter, disabled: !letters.has(letter) });
    button.onclick = () => { gloss.letter = gloss.letter === letter ? '' : letter; gloss.shown = GLOSS_PAGE; drawGlossary(); };
    return button;
  }));

  const rows = grouped.filter(([, t]) => !gloss.letter || t.letter === gloss.letter);
  const compare = {
    rank: (a, b) => a.rank - b.rank,
    az: (a, b) => a.nameKey.localeCompare(b.nameKey),
    used: (a, b) => b.gems - a.gems || a.rank - b.rank,
  }[gloss.sort];
  rows.sort((a, b) => a[0] - b[0] || compare(a[1], b[1]));

  const used = gloss.list.filter(t => t.gems).length;
  $('gloss-sub').textContent = _('{0} terim · {1} tanesi gem açıklamalarında geçiyor', gloss.list.length, used);
  $('gloss-count').textContent = rows.length === gloss.list.length ? '' : _p(rows.length, '{0} terim');
  $('termgrid').className = rows.length ? 'termgrid' : '';
  $('termgrid').replaceChildren(...(rows.length
    ? rows.slice(0, gloss.shown).map(([, t]) => termCard(t))
    : [el('p', { className: 'hint', textContent: _('Sonuç yok. Başka bir sözcük dene ya da süzgeçleri temizle.') })]));
  const left = rows.length - gloss.shown;
  $('gloss-more').hidden = left <= 0;
  $('gloss-more').textContent = _('Daha fazla göster ({0} terim daha)', left);
}

$('termsearch').oninput = () => { gloss.q = $('termsearch').value; gloss.letter = ''; gloss.shown = GLOSS_PAGE; drawGlossary(); };
$('gloss-sort').onchange = () => { gloss.sort = $('gloss-sort').value; gloss.shown = GLOSS_PAGE; drawGlossary(); };
$('gloss-more').onclick = () => { gloss.shown += GLOSS_PAGE; drawGlossary(); };

// Tek terimin sayfası: Türkçe anlatım, İngilizce özgün metin, ilişkili terimler, kullanan gem'ler.
function drawTermPage(t) {
  document.title = _('{0} nedir? · Exilepedia Sözlük', t.term);
  const related = t.related.map(slug => gloss.bySlug.get(slug)).filter(Boolean);
  const english = el('div'), gemsBox = el('div'), main = el('p', { textContent: SITE_LANG === 'en' ? t.short : (t.tr || t.short) });
  const badge = (text, extra = {}) => el('span', { className: 'badge', textContent: text, ...extra });
  put($('termpage'),
    el('div', { className: 'crumbs' }, el('a', { href: L('/sozluk'), textContent: _('Sözlük') }), ' › ', _(t.group), ' › ', t.term),
    el('h1', { textContent: t.term, lang: 'en' }),
    el('div', { className: 'badges' },
      badge(_(t.group), { style: `--dot:${dotOf(t)}` }),
      t.gems ? badge(_('{0} gem\'de geçer', t.gems), { className: 'badge plain' }) : null,
      ...t.aliases.map(alias => badge(alias, { className: 'badge plain', title: _('Diğer yazılış') }))),
    el('div', { className: 'termdef' },
      SITE_LANG !== 'en' && t.short && t.short !== t.tr ? el('p', { className: 'lead', textContent: t.short }) : null,
      main,
      english),
    related.length ? el('div', { className: 'termrel' }, el('h2', { textContent: _('İlişkili terimler') }),
      el('div', { className: 'row' }, ...related.map(r => el('a', { className: 'chip', href: L('/sozluk/' + r.slug), textContent: r.term })))) : null,
    t.gems ? el('div', { className: 'termrel' }, el('h2', { textContent: _('Bu terimi kullanan gem\'ler ({0})', t.gems) }), gemsBox) : null);
  fetch('/api/term?slug=' + encodeURIComponent(t.slug)).then(r => r.json()).then(data => {
    if (currentRoute() !== 'sozluk/' + t.slug) return; // bu arada başka sayfaya geçildi
    if (SITE_LANG === 'en') {
      main.textContent = data.text || data.en || t.short;   // İngilizce sitede tam metin asıl açıklamadır
    } else if (data.text) {
      english.replaceChildren(el('details', { className: 'en' },
        el('summary', { textContent: _('Oyundaki İngilizce açıklama') }), el('p', { lang: 'en', textContent: data.text })));
    }
    const found = data.gems.map(id => byId.get(id)).filter(Boolean);
    if (!found.length) return;
    const all = el('button', { className: 'chip', textContent: _('Gemler sayfasında "{0}" ara →', t.term) });
    all.onclick = () => { findText(t.term); drawFilters(); navigate('/gemler'); };
    gemsBox.replaceChildren(el('div', { className: 'gallery' }, ...found.slice(0, 48).map(tile)),
      el('div', { className: 'gloss-more' }, found.length > 48 ? el('p', { className: 'sub', textContent: _('İlk 48 gem gösteriliyor.') }) : null, all));
  }).catch(() => {});
}

// /sozluk (liste) ya da /sozluk/<terim> (tek terim)
async function openGlossary(slug) {
  try {
    await loadGlossary();
  } catch {
    $('termgrid').replaceChildren(el('p', { className: 'hint', textContent: _('Sözlük yüklenemedi, sayfayı yenile.') }));
    return;
  }
  if (slug ? currentRoute() !== 'sozluk/' + slug : currentRoute() !== 'sozluk') return; // bu arada başka sayfaya geçildi
  const term = slug && gloss.bySlug.get(slug);
  const fromTerm = !$('termpage').hidden;
  if (!$('termlist-view').hidden && slug) gloss.scroll = scrollY; // listeye dönünce yerine gelinsin
  $('termlist-view').hidden = Boolean(slug);
  $('termpage').hidden = !slug;
  if (!slug) {
    document.title = TITLES.terms;
    drawGlossary();
    if (fromTerm) requestAnimationFrame(() => scrollTo(0, gloss.scroll));
  } else if (term) {
    drawTermPage(term);
    scrollTo(0, 0);
  } else {
    document.title = _('Terim bulunamadı · Exilepedia');
    $('termpage').replaceChildren(el('h1', { textContent: _('Terim bulunamadı') }),
      el('p', {}, _('Bu adreste bir sözlük terimi yok. '), el('a', { href: L('/sozluk'), textContent: _('Sözlüğe dön') }), '.'));
  }
}

/* ---- ana sayfa: sınıf kartları ---- */
const { CLASSES, ATTRS: CLASS_ATTR } = ClassFit;
const ATTR_COLOR = { Str: '#a8443a', Dex: '#3f8f4a', Int: '#3f6fb5' };
$('classes').replaceChildren(...CLASSES.map(name => {
  const attrs = CLASS_ATTR[name];
  const card = el('button', {
    className: 'frame class', lang: 'en',
    onclick: () => { window.ninjaClass = name; navigate('/build'); },   // /build'in poe.ninja arama bölümünde sınıf seçili açılır
  }, el('img', { src: `/art/${name.toLowerCase()}.webp`, alt: '' }), name,
  el('small', { textContent: attrs.join(' · ') + ' · ' + _('Build\'leri ara →'), lang: SITE_LANG }));
  card.style.setProperty('--c1', ATTR_COLOR[attrs[0]]);
  card.style.setProperty('--c2', ATTR_COLOR[attrs[attrs.length - 1]]);
  return card;
}));

// Ana sayfa: sürüm kartı, site yenilikleri ve popüler skill'ler (ürün kartları ve kayıtlı build'ler web/home.js'te).
const HOME_POPULAR = ['Fireball', 'Arc', 'Spark', 'Ice Nova', 'Freezing Trap', 'Boneshatter', 'Lightning Arrow', 'Contagion'];
// Ana sayfanın en üstündeki "yeni sürümde neler değişti" kartı: sayılar, yeni/değişen gem'lerin ikonları, Yenilikler sayfasına bağlantı.
function paintPatchCard() {
  const host = $('hm-patch');
  if (!PATCH.game || !PATCH.list) return put(host);
  const popular = new Set(HOME_POPULAR);
  const rank = e => (e.fresh ? 0 : popular.has(byId.get(e.id)?.name) ? 1 : 2);
  const shown = [...PATCH.list].filter(e => byId.get(e.id)?.icon).sort((a, b) => rank(a) - rank(b)).slice(0, 8);
  const stat = (n, label) => n ? el('span', { className: 'st' }, el('b', { textContent: String(n) }), label) : null;
  const items = (PATCH.items?.new?.length || 0) + (PATCH.items?.changed?.length || 0);
  put(host, el('a', { className: 'hm-patch', href: L('/yenilikler') },
    el('div', { className: 'tx' },
      el('small', { textContent: _('Oyun sürümü {0}', PATCH.game) }),
      el('h2', { textContent: _('Yeni sürümde neler değişti?') }),
      el('div', { className: 'stats' }, stat(PATCH.gems.new, _('yeni gem')), stat(PATCH.gems.changed, _('değişen gem')),
        stat(PATCH.nodes.length, _('pasif ağaç notable\'ı')), stat(items, _('eşya'))),
      PATCH.pending?.length ? el('p', { className: 'warn', textContent: _('⚠ Henüz veride yok: {0}', PATCH.pending.join(', ')) }) : null),
    el('div', { className: 'ic' }, ...shown.map(e => el('span', { className: 'pl-hmedal' + (e.fresh ? ' new' : ''), title: byId.get(e.id).name },
      el('img', { src: byId.get(e.id).icon, alt: '' })))),
    el('span', { className: 'go', textContent: _('Hepsini gör →') })));
}

function paintHome() {
  paintPatchCard();
  const pop = HOME_POPULAR.map(n => index.find(g => g.name === n && !g.support && g.tier !== 0)).filter(Boolean);
  put($('hm-pop'), el('h3', { textContent: _('Popüler skill\'ler') }),
    el('div', { className: 'hm-popgrid' }, ...pop.map(g => el('a', { href: href(g.id) }, icon(g.icon), g.name))));
  fetch('/api/rehber?lang=' + SITE_LANG).then(r => r.json()).then(info => {
    const list = info.recent || [];
    put($('hm-news'), el('h3', { textContent: _('Yenilikler') }),
      ...list.map(v => el('div', { className: 'it' }, el('span', { className: 'v', textContent: v.version }), v.title, el('span', { className: 'd', textContent: v.date }))),
      el('div', { className: 'more' }, el('a', { href: L('/rehber/' + info.notes), textContent: _('Tüm sürüm notları →') })));
  }).catch(() => put($('hm-news')));
}

/* ---- gezinme ---- */
// depth: modal açıldığından beri tarayıcı geçmişine eklenen adım sayısı.
let depth = 0, view = null;
const modal = $('modal');
let bySlug = new Map();
const PAGE_PATHS = new Set(['/', '/gemler', '/agac', '/kurulum', '/build', '/esyalar', '/craft', '/karsilastir', '/sinerji', '/instill', '/workshop', '/tetikleme', '/mekanik', '/kombo', '/atolye', '/cozumle', '/buildlerim', '/hesaplayici', '/deneme', '/yenilikler', '/sozluk', '/rehber']);

// Adresten rota: gem sayfasında gem id'si, diğerlerinde 'gemler' / 'agac' / 'sozluk', ana sayfada ''.
function currentRoute() {
  const path = (stripLang(decodeURIComponent(location.pathname).replace(/\/+$/, '')) ?? '/gem/__yok__').replace(/\/+$/, '');
  if (path.startsWith('/gem/')) return bySlug.get(path.slice(5))?.id ?? '';
  return path.slice(1);
}

// Yeni adrese sayfayı yeniden yüklemeden geçer; geri/ileri düğmeleri popstate ile çalışır.
// path ?sorgu içerebilir (/agac?n=123, /esyalar?ara=ad): sorgu dil önekinden ayrı tutulur ve adreste korunur.
function navigate(path) {
  const [bare, query = ''] = path.split('?');
  path = L(bare) + (query ? '?' + query : '');
  if (path !== location.pathname + location.search) history.pushState({}, '', path);
  render();
}

// Uygulama içi bağlantılar sayfayı yenilemez. Yeni sekmede açma (Ctrl/orta tık) tarayıcıda olduğu gibi çalışır.
document.addEventListener('click', e => {
  const link = e.target.closest?.('a[href]');
  if (!link || e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || link.target) return;
  const url = new URL(link.href, location.href);
  if (url.origin !== location.origin || link.dataset.lang || link.hreflang) return;   // dil bağlantıları sayfayı baştan yükler
  const inner = stripLang(url.pathname);
  if (inner === null || !(PAGE_PATHS.has(inner.replace(/(.)\/$/, '$1')) || /^\/(gem|sozluk|rehber|b)\//.test(inner)) || /^\/rehber\/img\//.test(inner)) return;
  if (url.hash && url.pathname === location.pathname) return;   // sayfa içi bağlantı (içindekiler): tarayıcı kaydırsın
  e.preventDefault();
  navigate(url.pathname + url.search);
});

function drawShelves() {
  drawShelf($('favs'), _('FAVORİLER'), load('fav'));
  drawShelf($('recents'), _('SON BAKILANLAR'), load('recent'));
}

const VIEWS = { gemler: 'gems', agac: 'tree', kurulum: 'setup', build: 'build', karsilastir: 'compare', esyalar: 'catalog', craft: 'craft', sinerji: 'synergy', instill: 'instill', workshop: 'workshop', tetikleme: 'triggers', mekanik: 'mechanics', kombo: 'combos', atolye: 'bench', cozumle: 'decode', buildlerim: 'mybuilds', hesaplayici: 'calc', deneme: 'lab', yenilikler: 'news', sozluk: 'terms', rehber: 'guide', b: 'shared' };
const TITLES = {
  home: _('Exilepedia · Path of Exile 2 Türkçe Gem, Ağaç ve Build Rehberi'),
  gems: _('Gemler · Exilepedia'),
  tree: _('Pasif Ağaç · Exilepedia'),
  setup: _('Skill Planlayıcı · Exilepedia'),
  build: _('Build Görüntüleyici · Exilepedia'),
  compare: _('Eşya Karşılaştır · Exilepedia'),
  catalog: _('Eşyalar · Exilepedia'),
  craft: _('Craft Rehberi · Exilepedia'),
  news: _('Oyunun Son Sürümüyle Gelenler · Exilepedia'),
  synergy: _('Skill Sinerjisi · Exilepedia'),
  instill: _('Instilling Hesaplayıcı · Exilepedia'),
  workshop: _('Workshop · Exilepedia'),
  triggers: _('Tetikleme · Exilepedia'),
  mechanics: _('Mekanik Keşfi · Exilepedia'),
  combos: _('Kombo Keşfi · Exilepedia'),
  bench: _('Build Atölyesi · Exilepedia'),
  decode: _('Build Çözümleyici · Exilepedia'),
  mybuilds: _('Build\'lerim · Exilepedia'),
  lab: _('Deneme Alanı · Exilepedia'),
  calc: _('Silah DPS Hesaplayıcı · Exilepedia'),
  terms: _('Sözlük · Exilepedia'),
  guide: _('Rehber · Exilepedia'),
  shared: _('Build · Exilepedia'),
};

function reloadStalePage() {
  try {
    if (sessionStorage.getItem('poegems.reloaded')) return;       // sonsuz yenileme olmasın
    sessionStorage.setItem('poegems.reloaded', '1');
  } catch { return; }
  location.reload();
}

/* Üst menü: gruplar tıklayınca (masaüstünde üzerine gelince de) açılır; dışarı tıklayınca, Esc'ye basınca ya da sayfa değişince kapanır.
   860 px altında ☰ düğmesi tüm menüyü açar, gruplar akordeon olur (CSS). */
function closeMenus(except) {
  document.querySelectorAll('nav .dd').forEach(group => {
    if (group === except) return;
    group.classList.remove('open');
    group.querySelector('button').setAttribute('aria-expanded', 'false');
  });
  if (!except) { $('burger')?.setAttribute('aria-expanded', 'false'); document.querySelector('nav')?.classList.remove('show'); }
}
document.querySelectorAll('nav .dd > button').forEach(button => button.addEventListener('click', event => {
  event.stopPropagation();
  const group = button.parentElement, open = !group.classList.contains('open');
  closeMenus(group);
  group.classList.toggle('open', open);
  button.setAttribute('aria-expanded', String(open));
}));
$('burger')?.addEventListener('click', event => {
  event.stopPropagation();
  const show = document.querySelector('nav').classList.toggle('show');
  $('burger').setAttribute('aria-expanded', String(show));
});
document.addEventListener('click', () => closeMenus());
document.addEventListener('keydown', event => { if (event.key === 'Escape') closeMenus(); });

function showView(name) {
  if (view !== null && view !== name) scrollTo(0, 0);
  view = name;
  for (const id of ['home', 'gems', 'tree', 'setup', 'build', 'catalog', 'craft', 'compare', 'synergy', 'instill', 'workshop', 'triggers', 'mechanics', 'combos', 'bench', 'decode', 'mybuilds', 'calc', 'lab', 'news', 'terms', 'guide', 'shared']) {
    // Tarayıcı eski index.html'i önbellekten açıp yeni app.js'i yüklerse yeni sayfaların kutusu yoktur: atlanır, sayfa bir kez yenilenir.
    if (!$(id)) { reloadStalePage(); continue; }
    $(id).hidden = view !== id;
    const tab = $('nav-' + id);
    tab?.classList.toggle('on', view === id);
    if (tab) tab.ariaCurrent = view === id ? 'page' : null;   // yayınlanan build'in menü sekmesi yok
  }
  // Açık sayfanın bulunduğu menü grubu da vurgulanır; sayfa değişince açık menüler kapanır.
  document.querySelectorAll('nav .dd').forEach(group => group.classList.toggle('on', !!group.querySelector('a.on')));
  closeMenus();
  // Veritabanı düğmesi, içindeki hangi sayfada olduğunu da yazar.
  $('nav-here').textContent = document.querySelector('nav .menu a.on')?.firstChild.textContent || '';
  // Ana sayfada büyük başlık, gem listesinde yalnızca arama.
  $('hero').hidden = view !== 'home';
  if (view === 'gems') $('gm-search').append($('searchbox')); else $('hero').insertBefore($('searchbox'), $('hm-hint'));   // gem adı kutusu: Gemler'de başlığın altında
  $('search').placeholder = view === 'gems' ? _('Gem adı yaz…') : _('Ne arıyorsun?');
  if (view === 'home') { closeSuggestions(); SiteSearch.refresh(); } else $('sitesearch').hidden = true;
  document.body.classList.toggle('treeview', view === 'tree');
}

async function render() {
  const route = currentRoute();
  if (!/^rehber\//.test(route)) window.guideAlt = null;
  updateLangLinks();
  closePreview();
  closeSuggestions();
  if (!byId.has(route)) {
    depth = 0;
    const wasOpen = modal.open;
    if (wasOpen) modal.close();
    document.body.classList.remove('modal');
    const [head, rest] = route.split('/');
    showView(VIEWS[head] || 'home');
    document.title = TITLES[view];
    if (view === 'tree') openTree();
    if (view === 'setup') openSetup();
    if (view === 'build') openBuild();
    if (view === 'compare') openCompare();
    if (view === 'catalog') openCatalog();
    if (view === 'craft') openCraft();
    if (view === 'news') openNews();
    if (view === 'synergy') Synergy.open();
    if (view === 'instill') openInstill();
    if (view === 'workshop') openWorkshop();
    if (view === 'triggers') openTriggers();
    if (view === 'mechanics') openMechanics();
    if (view === 'combos') openCombos();
    if (view === 'bench') openBench();
    if (view === 'decode') openDecode();
    if (view === 'mybuilds') openMyBuilds();
    if (view === 'calc') openCalculator();
    if (view === 'lab') openLab();
    if (view === 'gems') gemsFromQuery();
    if (view === 'home') { drawShelves(); HomePage.open(); }
    if (view === 'terms') openGlossary(rest);
    if (view === 'guide') openGuide(rest);
    if (view === 'shared') openShared(rest);
    return;
  }
  // Yeni geçmiş girişinde state boştur; geri/ileri ile dönüldüğünde kayıtlı gelir.
  if (history.state?.depth === undefined) {
    depth = view === null ? 0 : depth + 1;
    history.replaceState({ depth }, '');
  } else {
    depth = history.state.depth;
  }
  if (view === null) {
    showView('home');
    drawShelves();
    HomePage.open();
  }
  let g;
  try { g = await getGem(route); } catch { return; }
  if (currentRoute() !== route) return;
  save('recent', [route, ...load('recent').filter(id => id !== route)].slice(0, 12));
  drawCard(g);
  document.title = `${g.name} · Exilepedia`;
  if (view === 'home') drawShelves();
  if (view !== 'home') $('search').value = '';   // ana sayfada arama sonuçları kartın arkasında kalsın
  $('back').hidden = depth < 2;
  document.body.classList.add('modal');
  if (!modal.open) modal.showModal();
}

function closeModal() {
  if (depth > 0) {
    history.go(-depth);
  } else {
    history.replaceState(null, '', L('/'));
    render();
  }
}

$('close').onclick = closeModal;
$('back').onclick = () => history.back();
modal.addEventListener('keydown', e => {
  if (e.key !== 'Escape') return;
  e.preventDefault();
  if (preview.hidden) closeModal(); else closePreview();
});
modal.addEventListener('cancel', e => { e.preventDefault(); closeModal(); });
// Yalnızca hem basılıp hem bırakılan yer pencerenin dışıysa kapat (kaydırıcı sürüklerken kapanmasın).
let pressedOutside = false;
modal.addEventListener('mousedown', e => { pressedOutside = e.target === modal; });
modal.addEventListener('click', e => { if (pressedOutside && e.target === modal) closeModal(); });

/* ---- hover çevirisi ---- */
const cache = new Map();
const tip = $('tip');
let timer, current;

function hideTip() {
  clearTimeout(timer);
  current = null;
  tip.style.display = 'none';
  tip.classList.remove('term');
}

function place(x, y) {
  tip.style.left = Math.max(8, Math.min(x + 14, innerWidth - tip.offsetWidth - 8)) + 'px';
  const top = y + 18 + tip.offsetHeight > innerHeight ? y - tip.offsetHeight - 12 : y + 18;
  tip.style.top = Math.max(8, Math.min(top, innerHeight - tip.offsetHeight - 8)) + 'px';
}

async function translate(text) {
  if (!cache.has(text)) {
    const r = await fetch('/api/translate?q=' + encodeURIComponent(text));
    if (!r.ok) throw new Error(r.status);
    cache.set(text, await r.json());
  }
  return cache.get(text);
}

// Önbellekte hazır çeviri (yoksa undefined): ağaç paneli TR modunda yeniden çizilirken beklemeden gösterir.
const cachedTr = text => cache.get(text)?.tr;

// Terim balonu: Türkçe sitede Türkçe anlatım (varsa), İngilizce sitede oyunun özgün İngilizce metni.
const termText = k => SITE_LANG === 'en' ? (k.text || k.tr) : (k.tr || k.text);
document.addEventListener('mouseover', e => {
  const target = e.target.closest?.('.kw, .t');
  if (target === current) return;
  hideTip();
  if (!target) return;
  if (SITE_LANG === 'en' && !target.classList.contains('kw')) return;   // İngilizce sitede metin zaten özgün İngilizce: çeviri balonu yok
  current = target;
  // Modal açıkken balon modalın içinde, değilken sayfada durmalı.
  (target.closest('dialog') || document.body).append(tip);
  const { clientX: x, clientY: y } = e;
  timer = setTimeout(async () => {
    if (target.classList.contains('kw')) {
      const parts = termsIn(target.textContent);
      // Tek terimde açıklamanın tamamı, birleşik ifadede her terimin ilk paragrafı.
      tip.classList.add('term');
      tip.replaceChildren(...(parts.length === 1
        ? [el('b', { textContent: parts[0].term }), termText(parts[0])]
        : [el('b', { textContent: target.textContent }), ...parts.flatMap((k, i) =>
          [i ? '\n\n' : '', el('i', { textContent: k.term + ': ' }), termText(k).split('\n')[0]])]));
      tip.style.display = 'block';
      place(x, y);
      return;
    }
    tip.textContent = _('Çevriliyor…');
    tip.style.display = 'block';
    place(x, y);
    let result;
    try { result = await translate(target.textContent); } catch { result = { tr: _('Çeviri alınamadı.') }; }
    if (current !== target) return;
    tip.replaceChildren(result.tr, ...(result.source === 'google' ? [el('small', { textContent: _('Google çevirisi') })] : []));
    place(x, y);
  }, 250);
});
document.addEventListener('scroll', hideTip, { passive: true, capture: true });

history.scrollRestoration = 'manual';
// İlk çizimden önce sonraki betikler (tree.js) de yüklenmiş olmalı.
const scriptsReady = new Promise(resolve => document.addEventListener('DOMContentLoaded', resolve, { once: true }));
Promise.all([...['/api/index', '/api/keywords', '/api/patch'].map(url => fetch(url).then(r => r.json()).catch(() => url === '/api/patch' ? {} : Promise.reject())), scriptsReady]).then(([gems, words, patch]) => {
  setKeywords(words);
  PATCH = patch || {};
  index = gems;
  byId = new Map(gems.map(g => [g.id, g]));
  bySlug = new Map(gems.map(g => [g.slug, g]));
  paintGemsIntro();
  paintHome();
  drawFilters();
  applyFilters();
  // Eski "#..." bağlantıları (önceki sürümde paylaşılanlar) yeni adrese çevrilir.
  if (location.hash.length > 1 && stripLang(location.pathname) === '/') {   // eski #gemler / #agac bağlantıları; /rehber/..#başlık gibi sayfa içi hash'ler dokunulmaz
    const old = decodeURIComponent(location.hash.slice(1));
    history.replaceState(null, '', byId.has(old) ? href(old) : PAGE_PATHS.has('/' + old) ? L('/' + old) : L('/'));
  }
  addEventListener('popstate', render);
  // Sunucunun arama motorları için yazdığı içerik, uygulama çizmeye başlayınca gereksizdir.
  render().finally(() => $('seo')?.remove());
});
