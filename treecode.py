"""Paylaşılan pasif ağaç kodunun (v2) çözümü: bağlantı önizlemesi (başlık, açıklama) için.

Biçim web/tree.js içindeki encode() / decodeV2() ile aynıdır; birini değiştirirsen ikisini de değiştir.
Eski v1 kodları (base64 JSON) burada çözülmez, önizleme genel kalır.
"""
import base64

ASC_START = 'ascStart'


def decode(code, tree):
    """{'cls', 'asc', 'ids'} ya da None (geçersiz kod ya da başka bir ağaç sürümü)."""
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

        if next_byte() != 2:
            return None
        if ((next_byte() << 8) | next_byte()) != (len(tree['nodes']) * 31 + len(tree['edges'])) & 0xFFFF:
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
        return {'cls': cls, 'asc': asc, 'ids': [i for i in ids if i in tree['nodes']]}
    except (ValueError, IndexError, KeyError, TypeError):
        return None


def summary(code, tree):
    """(başlık, açıklama) ya da None."""
    info = decode(code, tree)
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
    parts = [f'{main} puanlık pasif ağaç build\'i' + (f' ve {asc} ascendancy puanı' if asc else '') + '.']
    for kind, label, limit in (('keystone', 'Keystone', 3), ('notable', 'Notable', 5)):
        picked = [n['n'] for n in nodes if n.get('t') == kind and n.get('n')]
        if picked:
            parts.append(f'{label}: ' + ', '.join(picked[:limit]) + (' …' if len(picked) > limit else '') + '.')
    return f'{name} pasif ağaç build\'i · PoeGems', ' '.join(parts)
