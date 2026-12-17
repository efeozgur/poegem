"""Paylaşılan build kodunun çözümü: bağlantı önizlemesi (başlık, açıklama) için.

Biçim web/tree.js içindeki encode() / decodeCode() ile aynıdır; birini değiştirirsen ikisini de değiştir.
  v2: sürüm, ağaç imzası, sınıf, ascendancy, düğümler, attribute seçimleri
  v3: v2 + gem imzası, skill listesi (gem sırası, seviye, support'lar)
Eski v1 kodları (base64 JSON) burada çözülmez, önizleme genel kalır.
"""
import base64

import i18n

ASC_START = 'ascStart'


def gem_signature(gem_ids):
    """Gem listesinin 16 bitlik imzası (tree.js gemSignature ile aynı): liste değişince eski kodlar fark edilir."""
    h = 5381
    for ch in ','.join(gem_ids):
        h = ((h * 33) & 0xFFFFFFFF) ^ ord(ch)
    return h & 0xFFFF


def decode(code, tree, gem_ids=()):
    """{'cls', 'asc', 'ids', 'skills'} ya da None (geçersiz kod ya da başka bir ağaç sürümü).

    skills: [(gem kimliği, seviye, [support kimlikleri])]; gem listesi değişmişse boş kalır.
    """
    try:
        raw = base64.urlsafe_b64decode(code + '=' * (-len(code) % 4))
        pos = 0

        def next_byte():
            nonlocal pos
            value = raw[pos]  # taşarsa IndexError -> None
            pos += 1
            return value

        def varint():
            value = shift = 0
            while True:
                byte = next_byte()
                value |= (byte & 127) << shift
                shift += 7
                if not byte & 128 or shift >= 35:
                    return value

        def uint16():
            return (next_byte() << 8) | next_byte()

        version = next_byte()
        if version not in (2, 3):
            return None
        if uint16() != (len(tree['nodes']) * 31 + len(tree['edges'])) & 0xFFFF:
            return None
        cls = next((c for c in tree['classes'] if c['index'] == next_byte()), None)
        asc_pos = next_byte()
        count = varint()
        if cls is None or count > 2000:
            return None
        ids, last = [], 0
        for _ in range(count):
            last += varint()
            ids.append(str(last))
        asc = cls['asc'][asc_pos - 1] if 0 < asc_pos <= len(cls['asc']) else None
        picks = sum(1 for i in ids if tree['nodes'].get(i, {}).get('attr'))
        pos += (picks + 3) // 4  # attribute seçimleri: önizlemede gerekmez
        skills = []
        if version == 3:
            signature = uint16()
            for _ in range(next_byte()):
                gem, level, supports = uint16(), next_byte(), [uint16() for _ in range(next_byte())]
                if signature == gem_signature(gem_ids) and gem < len(gem_ids) and all(s < len(gem_ids) for s in supports):
                    skills.append((gem_ids[gem], level, [gem_ids[s] for s in supports]))
        return {'cls': cls, 'asc': asc, 'ids': [i for i in ids if i in tree['nodes']], 'skills': skills}
    except (ValueError, IndexError, KeyError, TypeError):
        return None


def summary(code, tree, gem_ids=(), gem_names=None, lang='tr'):
    """(başlık, açıklama) ya da None."""
    info = decode(code, tree, gem_ids)
    if not info:
        return None
    nodes = [tree['nodes'][i] for i in info['ids']]
    main = asc = 0
    for node in nodes:
        if node.get('free') or node.get('parent') or node.get('t') == ASC_START:
            continue
        if node.get('a'):
            asc += 1
        else:
            main += 1
    name = info['cls']['name'] + (' · ' + info['asc']['name'] if info['asc'] else '')
    parts = [i18n.tr('{0} puanlık pasif ağaç build\'i', lang, main) + (i18n.tr(' ve {0} ascendancy puanı', lang, asc) if asc else '') + '.']
    if info['skills'] and gem_names:
        shown = [gem_names.get(gem, gem) + (f' (+{len(sup)} support)' if sup else '') for gem, _, sup in info['skills'][:4]]
        parts.append(i18n.tr('Skiller', lang) + ': ' + ', '.join(shown) + (' …' if len(info['skills']) > 4 else '') + '.')
    for kind, label, limit in (('keystone', 'Keystone', 3), ('notable', 'Notable', 4)):
        picked = [n['n'] for n in nodes if n.get('t') == kind and n.get('n')]
        if picked:
            parts.append(f'{label}: ' + ', '.join(picked[:limit]) + (' …' if len(picked) > limit else '') + '.')
    return i18n.tr('{0} build\'i · Exilepedia', lang, name), ' '.join(parts)
