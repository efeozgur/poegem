"""Oyunun terim açıklamalarını (repoe-fork keywords.json) indirip data/keywords.json'a yazar.

  python -I tools/build_keywords.py
"""
import json
import re
import urllib.request
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
URL = 'https://repoe-fork.github.io/poe2/keywords.json'
OUT = ROOT / 'data' / 'keywords.json'
# [Kimlik] ya da [Kimlik|Görünen metin]
LINK = re.compile(r'\[([^\[\]|]+)(?:\|([^\[\]]+))?\]')


# Başka bir terime bağlansa da metinlerde sıradan sözcük olarak geçenler.
GENERIC = {'Cast', 'Damage', 'Gain', 'Gains', 'Modifiers'}


def plain(text):
    text = LINK.sub(lambda m: m.group(2) or m.group(1), text)
    return text.replace('\r\n', '\n').strip()


def usable(name):
    """Metinlerde yalnız büyük harfle başlayan adlar aranır; küçük harfliler sıradan sözcüktür."""
    return len(name) > 2 and name[0].isupper()


def build(raw):
    # Renk/yazı tipi işaretli kayıtlar (canavar rünü pencereleri) terim açıklaması değildir.
    entries = {k: v for k, v in raw.items()
               if v.get('term') and v.get('definition') and '<<' not in v['definition']}
    labels = Counter()
    for value in raw.values():
        for m in LINK.finditer(value.get('definition') or ''):
            # [Minion] gibi etiketsiz bağlantılar da sayılır.
            labels[m.group(2) or m.group(1), m.group(1)] += 1
    # Bir ad birden çok kayda gidiyorsa: terimin kendisi önce, sonra en sık bağlanan.
    owner = {}
    for (name, key), count in labels.most_common():
        if key not in entries or name in GENERIC:
            continue
        # 'Life' -> 'Life Leech' gibi seyrek kısaltmalar yanlış açıklama gösterir.
        if count < 3 and name in entries[key]['term'].split() and name != entries[key]['term']:
            continue
        owner.setdefault(name, key)
    for key, value in reversed(list(entries.items())):
        owner[value['term']] = key
    names = {}
    for name, key in owner.items():
        if usable(name):
            names.setdefault(key, []).append(name)
    return [{'term': value['term'], 'names': sorted(names.get(key, [])), 'text': plain(value['definition'])}
            for key, value in entries.items()]


def main():
    request = urllib.request.Request(URL, headers={'User-Agent': 'Exilepedia'})
    with urllib.request.urlopen(request, timeout=60) as r:
        keywords = build(json.load(r))
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(keywords, ensure_ascii=False, indent=0), encoding='utf-8')
    print(f'{len(keywords)} terim açıklaması yazıldı: {OUT}')


if __name__ == '__main__':
    main()
