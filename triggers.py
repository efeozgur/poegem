"""Tetikleme sayfası (/tetikleme): "vurunca / öldürünce ... kendiliğinden çalışan" her şey ve metinlerde adı geçenlerin açıklaması.

Oyun yazılarında 'trigger' geçen cümlelere bakar (metin eşleşmesi, oyunda doğrulanmaz). data() saf bir işlevdir;
çeviri işlevi dışarıdan verilir (İngilizce sitede kimlik işlevi).
"""
import re

VERB = re.compile(r'\btrigger(s|ing)?\b', re.I)
NOISE = re.compile(r'cannot|triggered spells|triggered a skill|triggered recently|or trigger|triggered in the|refund|energy shield', re.I)
ARMED = re.compile(r'[Tt]raps? triggered|triggered by breaking')

# Grup adları Türkçedir ve aynı zamanda anahtardır (web/triggers.js çevirir). Sıra eşleşme önceliğidir.
WHEN = [('Kritik vurunca', r'critical'), ('Öldürünce', r'\bkill|dies|death'), ('Sersemletince veya kilitleyince', r'stun|\bpin\b|immobili'),
        ('Dondurma, yakma, şok gibi etki verince', r'ailment|freez|ignit|shock|bleed|poison'), ('Blok yapınca', r'\bblock'),
        ('Kaçınca, zıplayınca veya yürürken', r'dodg|\bland\b|travel|moving|sprint'), ('Büyü yapınca', r'cast(ing)? a spell|warcry|when you use a'),
        ('Charge, flask, charm kullanınca', r'charge|flask|charm'), ('Vurunca', r'\bhit|strike|attack|slam|projectile|melee'),
        ('Başka bir şartla', r'')]
ORDER = {'Eşya': 0, 'Skill': 1, 'Ascendancy': 2, 'Support': 3, 'Pasif ağaç': 4}
SKIP = {'Skill', 'Support', 'Attack', 'Spell', 'Hit', 'Level', 'Item', 'Gem', 'Damage'}   # her cümlede geçer, bağlantı yapılmaz

# Oyun teriminde de web/terimler.json'da da açıklaması olmayan gem etiketleri (elle yazılmış kısa notlar): (Türkçe, İngilizce).
TAG_NOTES = {
    'Duration': ('Etkisi belli bir süre devam eder.', 'Its effect lasts for a while.'),
    'Repeatable': ('Tekrarlanabilir: bazı etkiler onu arka arkaya yeniden çalıştırır.', 'Some effects can make it repeat.'),
    'Sustained': ('Bir kerede bitmez, bir süre boyunca sürer.', 'It keeps going over time instead of finishing at once.'),
    'Payoff': ('Hazır bir durumu (örneğin donmuş düşman) kullanınca güçlenir.', 'Gets stronger by using a prepared state, such as a frozen enemy.'),
    'Conditional': ('Yalnız belli bir şart sağlanınca işler.', 'Works only when a condition is met.'),
    'Travel': ('Karakterini bir yerden başka bir yere taşır.', 'Moves your character.'),
    'Hazard': ('Yerde bekleyen tehlike: düşman dokununca ya da yaklaşınca çalışır.', 'A trap-like thing on the ground that goes off when enemies reach it.'),
    'Staged': ('Kademe biriktirir; kademe arttıkça güçlenir.', 'Builds up stages and grows stronger with them.'),
    'Wind': ('Rüzgâr temalı skill.', 'A wind themed skill.'),
    'Detonator': ('Hazırda bekleyen patlayıcıları patlatabilir.', 'Can set off things that are waiting to explode.'),
    'Werewolf': ('Kurt adam biçimine girerek kullanılır.', 'Used by shapeshifting into a werewolf.'),
    'Bear': ('Ayı biçimine girerek kullanılır.', 'Used by shapeshifting into a bear.'),
    'Wyvern': ('Wyvern biçimine girerek kullanılır.', 'Used by shapeshifting into a wyvern.'),
    'Bone': ('Kemik temalı skill.', 'A bone themed skill.'),
    'Orb': ('Küre biçiminde bir şey oluşturur.', 'Creates an orb.'),
    'Banner': ('Yere dikilen sancak skill\'i.', 'A banner you plant on the ground.'),
}

# Oyun verisinde vereni yazmayan skill'ler (topluluk wiki'sinden, oyunda doğrulanmadı): skill -> birlikte gerekenler.
# Smash to Smithereens: https://www.poe2wiki.net/wiki/Smash_to_Smithereens
KNOWN_SOURCES = {'Smash to Smithereens': [('item', 'Facebreaker'), ('asc', 'Way of the Stonefist')]}


def hits(line):
    return bool(VERB.search(line)) and not NOISE.search(line) and not ARMED.search(line)


def when(text):
    return next(i for i, (_, pattern) in enumerate(WHEN) if re.search(pattern, text, re.I))


def granted(line):
    m = re.match(r'Grants Skill: (?:Level \([\d-]+\) )?(.+)', line)
    return m.group(1) if m else None


def data(gems, uniques, tree, terms, art, tr, core=(), lang='tr', tag=None, bases=()):
    """gems: id -> gem (slug ve icon hazır), uniques: catalog.json listesi, terms: oyun terimleri ({names, text, tr}),
    art: {'uniques': ad -> adres, 'bases': ...}, core: web/terimler.json satırları. Dönen: {'groups', 'rows', 'entries', 'tags'}."""
    by_name = {}
    for g in gems.values():
        by_name.setdefault(g['name'], g)
    rows, seen, triggering = [], set(), set()

    def picture(u):
        return art.get('uniques', {}).get(u['name']) or art.get('bases', {}).get(u['base']) or ''

    def add(name, kind, english, text, grant=None):
        if (name, english) not in seen:
            seen.add((name, english))
            rows.append({'when': when(english), 'name': name, 'kind': kind, 'text': text, **({'grant': grant} if grant else {})})

    for g in gems.values():
        for effect in g['effects']:
            texts = [effect.get('description') or '']
            for part in effect.get('sets') or []:
                for block in (part.get('lines') or {}).values():
                    texts += block
            found = [t for t in texts if t and hits(t)]
            if found:
                triggering.add(g['name'])
                main = g['effects'][0].get('description') or ''
                english = main or found[0]
                text = tr(english)
                if not hits(english):
                    english, text = f'{english} {found[0]}', f'{text} {tr(found[0])}'
                add(g['name'], 'Support' if g['support'] else 'Skill', english, text)
                break

    for u in uniques:
        own = [line for line in u['lines'] if hits(line) and not line.startswith('Grants Skill')]
        gave = [n for n in map(granted, u['lines']) if n in triggering]
        if own:
            add(u['name'], 'Eşya', ' '.join(own), ' '.join(map(tr, own)))
        elif gave:
            english = by_name[gave[0]]['effects'][0].get('description') or ''
            add(u['name'], 'Eşya', english, tr(english), gave[0])

    nodes = tree.get('nodes', [])
    for node in (nodes.values() if isinstance(nodes, dict) else nodes):
        found = [line for line in node.get('s') or [] if hits(line)]
        if found:
            add(node['n'].replace('Target: ', ''), 'Ascendancy' if node.get('a') else 'Pasif ağaç', ' '.join(found),
                ' '.join(tr(line.lstrip('�• ')) for line in found))
    rows.sort(key=lambda r: (ORDER[r['kind']], r['name']))

    # Adı geçen her şey tıklanır. Terim adı gem adıyla çakışırsa ('Freeze') terim anlamı kazanır.
    known = {}
    for term in terms:
        for alias in term['names']:
            known.setdefault(alias, ('Terim', term))
    items = {u['name']: u for u in uniques}
    for u in uniques:
        known.setdefault(u['name'], ('Eşya', u))
    for name, g in by_name.items():
        known.setdefault(name, ('Support' if g['support'] else 'Skill', g))

    # Gem olmayan skill'leri (tier'i yok) kimin verdiği: eşya, ağaç düğümü ya da taban eşya.
    sources = {}

    def source(line, kind, name, obj):
        skill = granted(re.sub(r'^\{[^}]*\}', '', line))
        if skill and (kind, name) not in [(k, n) for k, n, _ in sources.get(skill, [])]:
            sources.setdefault(skill, []).append((kind, name, obj))

    for u in uniques:
        for line in u['lines']:
            source(line, 'item', u['name'], u)
    for node in (nodes.values() if isinstance(nodes, dict) else nodes):
        for line in node.get('s') or []:
            source(line, 'asc' if node.get('a') else 'tree', node['n'].replace('Target: ', ''), node)
    for base in bases:
        for line in base.get('lines') or []:
            source(line, 'base', base['name'], base)

    found_nodes = {n['n']: n for n in (nodes.values() if isinstance(nodes, dict) else nodes) if n.get('a')}
    both = set()                        # elle yazılanlar: hepsi birlikte gerekir
    for skill, needed in KNOWN_SOURCES.items():
        have = {'item': {u['name']: u for u in uniques}, 'asc': found_nodes}
        if skill not in sources and all(name in have[kind] for kind, name in needed):
            sources[skill] = [(kind, name, have[kind][name]) for kind, name in needed]
            both.add(skill)

    def origin(kind, name, obj):
        if kind == 'base':
            return {'type': kind, 'name': name}
        if kind == 'item':
            return {'type': kind, 'name': name, 'open': item_entry(obj)}
        lines = [tr(line.lstrip('\u2022 ')) for line in obj.get('s') or []]
        return {'type': kind, 'name': name, 'open': {'kind': 'Ascendancy' if kind == 'asc' else 'Pasif ağaç', 'pic': '', 'sub': '', 'desc': '', 'lines': lines, 'href': ''}}

    def texts(e):
        """Bir kayıtta adı bağlantı olabilecek bütün metinler (kaynak pencereleri dahil)."""
        return [e['desc'], *e['lines'], *(line for f in e.get('from', []) for line in (f.get('open') or {}).get('lines', []))]

    def gem_entry(g):
        needs = ', '.join(f'{v} {k}' for k, v in g['req'].items() if v)
        lines = []
        for effect in g['effects']:
            for part in effect.get('sets') or []:
                blocks = list((part.get('lines') or {}).values())
                if blocks:
                    for line in map(tr, blocks[-1 if g['support'] else 0]):
                        if line not in lines:
                            lines.append(line)
        main = g['effects'][0].get('description') if g['effects'] else ''
        more = {}
        if not g['support'] and not g['tier'] and g['name'] in sources:
            found = sources[g['name']]
            more = {'from': [origin(*f) for f in found[:6]], 'more': max(0, len(found) - 6), 'both': g['name'] in both}
        return {**more, 'kind': 'Support' if g['support'] else 'Skill', 'pic': g.get('icon') or '',
                'tags': g['tags'], 'tier': g['tier'], 'drop': (g.get('drop') or {}).get('level'), 'sub': ' · '.join(x for x in [f"Tier {g['tier']}" if g['tier'] else '', needs] if x),
                'desc': tr(main) if main else '', 'lines': lines, 'href': '/gem/' + g['slug']}

    def item_entry(u):
        return {'kind': 'Eşya', 'pic': picture(u), 'sub': u['base'], 'level': u.get('level') or art.get('levels', {}).get(u['base'], 0), 'desc': '', 'lines': [tr(line) for line in u['lines']], 'href': '/esyalar'}

    def entry(name):
        kind, obj = known[name]
        if kind == 'Terim':
            return {'kind': kind, 'pic': '', 'sub': '', 'desc': obj.get('tr') or obj['text'], 'lines': [], 'href': ''}
        return item_entry(obj) if kind == 'Eşya' else gem_entry(obj)

    names = sorted((n for n in known if len(n) > 2 and n not in SKIP), key=len, reverse=True)
    pattern = re.compile(r'(?<!\w)(' + '|'.join(map(re.escape, names)) + r')(?!\w)')
    # Etiket açıklamaları: elle yazılmış temel terim > oyun terimi > kısa not.
    notes = {name: note[lang == 'en'] for name, note in TAG_NOTES.items()}
    for term in terms:
        for alias in term['names']:
            notes[alias] = term.get('tr') or term['text']
    for _group, name, turkish, english in core:
        notes[name] = english if lang == 'en' else turkish
    def expand(entries, queue):
        """queue'daki metinlerde adı geçen her şeyi (ve onların metinlerindekileri) entries'e ekler."""
        while queue:
            for name in pattern.findall(queue.pop()):
                if name not in entries:
                    entries[name] = entry(name)
                    queue += texts(entries[name])

    if tag is not None:             # bir etiketi taşıyan skill, support ve eşyalar
        classes, word = art.get('classes', {}), re.compile(rf'(?<!\w){re.escape(tag)}(?!\w)')
        members = [(name, gem_entry(g)) for name, g in sorted(by_name.items()) if tag in g['tags']]
        for u in sorted(uniques, key=lambda u: u['name']):
            gave = any(tag in by_name[n]['tags'] for n in map(granted, u['lines']) if n in by_name)
            if gave or word.search(classes.get(u['base'], '')) or any(word.search(line) for line in u['lines']):
                members.append((u['name'], item_entry(u)))
        entries = {}
        expand(entries, [notes.get(tag, ''), *(t for _name, e in members for t in texts(e))])
        return {'desc': notes.get(tag, ''), 'members': [{'name': n, **e} for n, e in members], 'entries': entries}

    entries, queue = {}, []
    # Satırların kendisi (pencerede açılacak olanlar); kendi türündeki kayıt terimden önce gelir.
    for row in rows:
        if row['kind'] == 'Eşya' and row['name'] in items:
            row['open'] = item_entry(items[row['name']])
        elif row['kind'] in ('Skill', 'Support') and row['name'] in by_name:
            row['open'] = gem_entry(by_name[row['name']])
        own = row.get('open')
        row['pic'] = own['pic'] if own else ''
        queue += [row['text'], row.get('grant') or '', *(texts(own) if own else [])]
    expand(entries, queue)

    used = {t for e in [*entries.values(), *[r.get('open') or {} for r in rows]] for t in e.get('tags', [])}
    return {'groups': [name for name, _ in WHEN], 'rows': rows, 'entries': entries, 'tags': sorted(used)}
