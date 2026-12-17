"""Sözlük verisi: oyunun terimleri + elle yazılmış temel kavramlar + hangi gem'lerde geçtikleri.

server.py başlangıçta build() çağırır; /sozluk sayfası, /api/terms ve sitemap buradan beslenir.
"""
import hashlib
import re

import slugs

GEM_GROUP = "Gem açıklamalarında"
CONTENT_GROUP = 'Oyun içeriği'
SENTENCE_END = re.compile(r'[.!?](?=\s|$)')


def summary(text, limit=150):
    """Açıklamanın ilk cümlesi (çok uzunsa kelime sınırında kesilir)."""
    text = ' '.join(text.split())
    if len(text) <= limit:
        return text
    for end in SENTENCE_END.finditer(text):
        if 40 <= end.end() <= limit:
            return text[:end.end()]
        if end.end() > limit:
            break
    return text[:limit - 1].rsplit(' ', 1)[0].rstrip(',;:') + '…'


def gem_texts(gem):
    """Terimlerin aranacağı metinler: açıklama, stat ve kalite satırları (ilk seviye), etiketler."""
    texts = list(gem['tags'])
    for effect in gem['effects']:
        if effect['description']:
            texts.append(effect['description'])
        for part in effect['sets']:
            texts += next(iter(part['lines'].values()), [])
        texts += effect['quality']
    return texts


def build(keywords, curated, gems):
    """keywords: [{term, names, text, tr}], curated: [[grup, ad, metin]], gems: {id: gem}.

    Döner: {'terms': liste (istemciye gider), 'usage': {slug: [gem id]}}
    """
    entries, by_name, seen = [], {}, set()
    for k in keywords:
        digest = hashlib.md5(k['text'].encode('utf-8')).hexdigest()[:6]
        # Geliştirici yer tutucuları ("[DNT-UNUSED] ...") ve birebir aynı kopyalar alınmaz.
        if k['term'].startswith('[DNT') or (k['term'], digest) in seen:
            continue
        seen.add((k['term'], digest))
        entry = {
            'id': k['term'] + '|' + digest, 'term': k['term'], 'names': [n for n in k['names'] if n],
            'text': k['text'], 'tr': k.get('tr') or '', 'group': None, 'short': None, 'order': None, 'en': '',
        }
        entries.append(entry)
        for name in entry['names'] or [k['term']]:
            by_name.setdefault(name.lower(), entry)

    # Elle yazılmış temel kavramlar: oyun verisinde varsa onu zenginleştirir, yoksa ayrı girdi olur.
    for order, row in enumerate(curated):
        group, name, text = row[:3]
        english = row[3] if len(row) > 3 else ''
        entry = by_name.get(name.lower())
        if entry is None:
            entry = {'id': name + '|elle', 'term': name, 'names': [name], 'text': '', 'tr': text,
                     'group': None, 'short': None, 'order': None, 'en': ''}
            entries.append(entry)
            by_name[name.lower()] = entry
        entry.update(group=group, short=text, order=order, en=english)

    # Hangi gem'lerin metninde geçiyor (arayüzdeki terim işaretlemesiyle aynı kural: büyük/küçük harf duyarlı).
    name_owner = {n: e for e in entries for n in e['names']}
    pattern = re.compile('(?<![A-Za-z])(?:' + '|'.join(
        re.escape(n) for n in sorted(name_owner, key=len, reverse=True)) + ')(?![A-Za-z])')
    usage = {e['id']: set() for e in entries}
    for gem in gems.values():
        for text in gem_texts(gem):
            for match in pattern.findall(text):
                usage[name_owner[match]['id']].add(gem['id'])

    count = {e['id']: len(usage[e['id']]) for e in entries}
    # Aynı adlı terimlerde düz adres anlamlı olana gider: önce adı tanımlı olan, sonra gem'lerde çok geçen.
    by_id = {e['id']: e for e in entries}
    order_key = {i: f"{e['term']}|{0 if e['names'] else 1}|{9999 - count[i]:04d}|{i}" for i, e in by_id.items()}
    assigned = slugs.assign([{'id': order_key[i], 'name': e['term']} for i, e in by_id.items()])
    slug_of = {i: assigned[order_key[i]] for i in by_id}

    def related(entry):
        found = {name_owner[m]['id'] for m in pattern.findall(entry['text'])} - {entry['id']}
        ranked = sorted(found, key=lambda i: (-count[i], by_id[i]['term']))[:10]
        return [slug_of[i] for i in ranked]

    # "Önerilen" sıra: önce temel kavramlar (yazıldıkları sırayla), sonra gem'lerde çok geçenler, sonra A-Z.
    ordered = sorted(entries, key=lambda e: (e['order'] is None, e['order'] or 0, -count[e['id']], e['term'].lower()))
    terms = []
    for rank, e in enumerate(ordered):
        group = e['group'] or (GEM_GROUP if count[e['id']] else CONTENT_GROUP)
        terms.append({
            'slug': slug_of[e['id']], 'term': e['term'],
            'aliases': [n for n in e['names'] if n != e['term']],
            'group': group, 'core': e['order'] is not None,
            'short': e['short'] or summary(e['tr'] or e['text']),
            'tr': e['tr'], 'text': e['text'], 'en': e['en'], 'short_en': summary(e['en'] or e['text'] or e['tr']),
            'gems': count[e['id']], 'related': related(e), 'rank': rank,
        })
    names = {g['id']: g['name'] for g in gems.values()}
    return {
        'terms': terms,
        'usage': {slug_of[i]: sorted(ids, key=lambda g: names[g].lower()) for i, ids in usage.items()},
    }
