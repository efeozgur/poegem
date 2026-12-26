"""Ana sayfadaki site geneli arama: gem, unique ve taban eşya, eşya modu, pasif node, craft, sözlük, rehber.

build() açılışta bir kez kayıt listesi kurar; find() onun içinde arar (/api/search).
Eşleştirme: sorgudaki her sözcük (ya da esanlamlilar.json karşılığı) kaydın metninde geçmelidir.
Tırnak içindeki ifade aynen aranır: sözcükler o sırayla, bütün sözcük olarak; eş anlamlı eklenmez.
"""
import html
import re

import i18n
import textkey

CATS = ('gem', 'unique', 'mod', 'node', 'base', 'craft', 'term', 'guide')
PER_GROUP, ONE_GROUP = 6, 60
TAGS = re.compile(r'<[^>]+>')
QUOTED = re.compile(r'["“”]([^"“”]*)["“”]?')     # kapanış tırnağı henüz yazılmamış olabilir
# Mod kartındaki eşya türü resimleri: items.json yuvası -> item_art.json eşya sınıfı (jewel'larda taban adı).
SLOT_CLASS = {'helmet': 'Helmet', 'body': 'Body Armour', 'gloves': 'Gloves', 'boots': 'Boots', 'belt': 'Belt', 'ring': 'Ring',
              'amulet': 'Amulet', 'w_bow': 'Bow', 'w_crossbow': 'Crossbow', 'w_wand': 'Wand', 'w_sceptre': 'Sceptre',
              'w_staff': 'Staff', 'w_warstaff': 'Warstaff', 'w_spear': 'Spear', 'w_sword1': 'One Hand Sword',
              'w_sword2': 'Two Hand Sword', 'w_axe1': 'One Hand Axe', 'w_axe2': 'Two Hand Axe', 'w_mace1': 'One Hand Mace',
              'w_mace2': 'Two Hand Mace', 'w_dagger': 'Dagger', 'w_claw': 'Claw', 'w_flail': 'Flail',
              'w_talisman': 'Talisman', 'w_trap': 'TrapTool', 'o_focus': 'Focus', 'o_shield': 'TowerShield', 'o_quiver': 'Quiver'}


def build(gems, catalog, slots, nodes, asc_names, terms, craft, guides, done, glossary, fold, art=None):
    """done/glossary: hazır çeviriler; guides: {'tr': Guide, 'en': Guide}."""
    def turkish(line):
        template, numbers = textkey.split(line)
        return glossary.get(line) or (textkey.fill(done[template], numbers) if template in done else '')

    art = art or {}     # server.ITEM_ART: ad -> sunulan resim adresi
    records = []

    def add(cat, name, sub, lines, url='', only=None, hidden='', **extra):
        """lines: [İngilizce] ya da [(İngilizce, Türkçe)]; sub: metin ya da (Türkçe, İngilizce); only: yalnız bu dilde göster."""
        lines = [row if isinstance(row, tuple) else (row, turkish(row)) for row in lines if row]
        sub_tr, sub_en = sub if isinstance(sub, tuple) else (sub, sub)
        hay = '\n'.join([name, sub_tr, sub_en, hidden, *(text for row in lines for text in row)])
        records.append({'cat': cat, 'name': name, 'sub': {'tr': sub_tr, 'en': sub_en}, 'lines': lines, 'url': url,
                        'only': only, 'fname': fold(name), 'hay': fold(hay),
                        'folded': [(fold(en), fold(tr)) for en, tr in lines], **extra})

    for g in gems.values():
        texts = []
        for effect in g['effects']:
            if effect['description']:
                texts.append(effect['description'])
            for part in effect['sets']:
                texts += next(iter(part['lines'].values()), [])
        add('gem', g['name'], ' · '.join([('Support' if g['support'] else 'Skill'), ', '.join(g['tags'][:4])]),
            list(dict.fromkeys(texts)), '/gem/' + g['slug'], hidden=' '.join(g['tags']), img=g.get('icon') or '')

    for u in catalog.get('uniques', []):
        level = u.get('level') or 0
        sub = tuple(u['base'] + (' · ' + i18n.tr('Sv {0}', code, level) if level else '') for code in ('tr', 'en'))
        add('unique', u['name'], sub, u['lines'], '/esyalar', query={'ara': u['name']},
            img=art.get('uniques', {}).get(u['name']) or art.get('bases', {}).get(u['base'], ''))
    for b in catalog.get('bases', []):
        values = [(text, text) for text in (f'{k}: {v:g}' if isinstance(v, (int, float)) else f'{k}: {v}'
                                            for k, v in b.get('values', {}).items())]
        add('base', b['name'], b['type'], [*b.get('lines', []), *values], '/esyalar', query={'ara': b['name'], 't': 'bases'},
            img=art.get('bases', {}).get(b['name'], ''))

    # Her eşya sınıfını, resmi olan en yüksek seviyeli tabanı temsil eder.
    levels, pictures = art.get('levels', {}), {}
    for name, item_class in sorted(art.get('classes', {}).items(), key=lambda row: levels.get(row[0], 0)):
        if name in art.get('bases', {}):
            pictures[item_class] = art['bases'][name]

    mods = {}
    for key, slot in slots.items():
        picture = art.get('bases', {}).get(slot.get('type')) if slot.get('type') else pictures.get(SLOT_CLASS.get(key))
        for mod in slot['mods']:
            top = mod['tiers'][-1]
            row = mods.setdefault(textkey.split(top['text'])[0], {'text': top['text'], 'level': top['lvl'], 'slots': [],
                                                                 'prefix': mod['k'] == 'p', 'trade': top.get('trade') or [],
                                                                 'icons': {}})
            if slot['name'] not in row['slots']:
                row['slots'].append(slot['name'])
            if picture:
                # aynı resim bir kez; kategori, taban (jewel) ve modun o yuvadaki ticaret kimliği: simgeye tıklayınca arama açılır
                row['icons'].setdefault(picture, (slot['name'], slot.get('cat', ''), slot.get('type', ''),
                                                  (mod['tiers'][-1].get('trade') or [''])[0]))
    for row in mods.values():
        sub = tuple(' · '.join([i18n.tr('Ön ek', code) if row['prefix'] else i18n.tr('Son ek', code),
                                i18n.tr('en üst kademe Sv {0}', code, row['level']),
                                ', '.join(i18n.tr(name, code) for name in row['slots'])]) for code in ('tr', 'en'))
        icons = {code: [[url, i18n.tr(name, code), *search] for url, (name, *search) in row['icons'].items()] for code in ('tr', 'en')}
        add('mod', row['text'], sub, [row['text']], weight=len(row['slots']), trade=row['trade'][:1], icons=icons)

    seen = set()
    for node_id, node in nodes.items():
        kind = {'notable': 'Notable', 'keystone': 'Keystone'}.get(node.get('t'))
        if not kind or node['n'] in seen:
            continue
        seen.add(node['n'])
        asc = asc_names.get(node.get('a'))
        add('node', node['n'], kind + (' · ' + asc if asc else ''), node.get('s', []), '/agac', query={'n': node_id})

    for t in terms:
        for code, short, full in (('tr', t['short'], t['tr']), ('en', t['short_en'], t['text'] or t['en'])):
            add('term', t['term'], (t['group'], i18n.tr(t['group'], code)), [(short or '', short or '')],
                '/sozluk/' + t['slug'], only=code, hidden=' '.join([full or '', *t['aliases']]))

    for it in craft.get('items', []):
        details = [line for d in it.get('details', []) for line in d.get('lines', [])]
        add('craft', it['name'], 'Craft', [*it['text'], *details], '/craft', query={'ara': it['name']},
            img='/icons/craft/' + it['img'] if it.get('img') else '')

    for code, guide in guides.items():
        for slug, page in guide.pages.items():
            if slug == guide.notes_slug:
                continue
            add('guide', page['title'], (i18n.tr('Rehber', 'tr'), i18n.tr('Rehber', 'en')), [(page['summary'], page['summary'])],
                '/rehber' + ('' if slug == 'index' else '/' + slug), only=code,
                hidden=html.unescape(TAGS.sub(' ', page['html'])))
    return records


def find(records, query, lang, alternatives, fold, cat=None):
    """{'total', 'words', 'counts': {tür: n}, 'groups': [{'cat', 'total', 'items'}]}; en alakalı grup önce."""
    folded = fold(query)
    exact = [' '.join(text.split()) for text in QUOTED.findall(folded) if text.strip()]
    terms = QUOTED.sub(' ', folded).split()
    if len(''.join(terms + exact)) < 2:
        return {'total': 0, 'words': [], 'counts': {}, 'groups': []}
    options = [alternatives(term) for term in terms]
    words = exact + [word for alts in options for word in alts]
    patterns = [re.compile(r'(?<!\w)' + re.escape(text) + r'(?!\w)') for text in exact]
    terms = exact + terms
    phrase = ' '.join(terms)
    found = {}
    for r in records:
        if (r['only'] not in (None, lang) or not all(any(alt in r['hay'] for alt in alts) for alts in options)
                or not all(p.search(r['hay']) for p in patterns)):
            continue
        name = r['fname']
        rank = 0 if name == phrase else 1 if name.startswith(phrase) else 2 if all(t in name for t in terms) else 3
        found.setdefault(r['cat'], []).append((rank, -r.get('weight', 0), name, len(found.get(r['cat'], ())), r))
    if cat not in found:
        cat = None
    groups = []
    for key in sorted(found, key=lambda k: (min(found[k])[0], CATS.index(k))):
        if cat and key != cat:
            continue
        rows = sorted(found[key])[:ONE_GROUP if cat else PER_GROUP]
        groups.append({'cat': key, 'total': len(found[key]), 'items': [public(r, lang, words) for *_, r in rows]})
    return {'total': sum(map(len, found.values())), 'words': words,
            'counts': {key: len(rows) for key, rows in found.items()}, 'groups': groups}


def public(r, lang, words):
    """Kaydın tarayıcıya giden hali: eşleşen satırlar önce, en çok 3."""
    hits = [row for row, folded in zip(r['lines'], r['folded']) if any(w in side for w in words for side in folded)]
    lines = [(tr or en) if lang == 'tr' else en for en, tr in (hits or r['lines'])[:3]]
    if r['cat'] == 'mod':      # başlık zaten İngilizce satır; altında yalnız Türkçesi
        lines = [tr for _, tr in r['lines'] if tr] if lang == 'tr' else []
    out = {'name': r['name'], 'sub': r['sub'][lang], 'lines': lines, 'url': r['url']}
    if r.get('icons'):
        out['icons'] = r['icons'][lang]
    for key in ('query', 'img', 'trade'):
        if r.get(key):
            out[key] = r[key]
    return out
