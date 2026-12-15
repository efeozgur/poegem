"""Gem adresleri (/gem/<slug>). server.py ve tools/update_data.py aynı kuralı kullanır."""
import re
import unicodedata


def slugify(name):
    """'Arohongui's Bloodmoon' -> 'arohonguis-bloodmoon' (adreste okunaklı ve ASCII)."""
    text = unicodedata.normalize('NFKD', name).encode('ascii', 'ignore').decode().lower().replace("'", '')
    return re.sub(r'[^a-z0-9]+', '-', text).strip('-') or 'gem'


def assign(gems):
    """{gem id: slug}. Aynı adı taşıyanlar (ör. 3 farklı "Mace Strike") id sırasıyla -2, -3 alır."""
    taken, result = set(), {}
    for gem in sorted(gems, key=lambda g: g['id']):
        base = slug = slugify(gem['name'])
        n = 1
        while slug in taken:
            n += 1
            slug = f'{base}-{n}'
        taken.add(slug)
        result[gem['id']] = slug
    return result
