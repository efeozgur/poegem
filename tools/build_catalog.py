"""Eşyalar sayfasının verisi: PoB'dan unique eşyalar (mücevher, flask ve charm dahil) ve taban eşyalar -> data/catalog.json.

  python -I tools/build_catalog.py
Kaynak commit'i build_data.py ile aynıdır. Dosyalar yalnız veri olarak okunur, çalıştırılmaz.
"""
import json
import re
import sys
import urllib.error
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_data import pob  # noqa: E402
from build_uniques import FILES, parse  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'data' / 'catalog.json'
EXTRA = {'jewel': 'jewel', 'flask': 'flask'}                       # Workshop'un kullanmadığı unique dosyaları
BASE_FILES = [f for f in [*FILES, *EXTRA] if f != 'traptool'] + ['traptool']
# PoB "type" -> yuva; listede olmayan silahtır
TYPES = {'Helmet': 'helmet', 'Body Armour': 'body', 'Gloves': 'gloves', 'Boots': 'boots', 'Belt': 'belt', 'Ring': 'ring', 'Amulet': 'amulet',
         'Shield': 'offhand', 'Focus': 'offhand', 'Quiver': 'offhand', 'Jewel': 'jewel', 'Flask': 'flask', 'Charm': 'flask'}


def joined(lines):
    """PoB uzun bir cümleyi iki satıra bölebilir: küçük harfle başlayan satır öncekinin devamıdır."""
    out = []
    for line in lines:
        if out and line[:1].islower():
            out[-1] += ' ' + line
        else:
            out.append(line)
    return out


def bases(text):
    out = []
    for block in re.split(r'\nitemBases\[', text)[1:]:
        name = re.search(r'\bname = "([^"]+)"', block)
        kind = re.search(r'\btype = "([^"]+)"', block)
        if not kind or re.search(r'\bhidden = true', block):
            continue
        name = name.group(1) if name else None
        if not name:
            continue
        values = {}
        for table in re.findall(r'\b(?:armour|weapon) = \{([^}]*)\}', block):
            values.update({k: float(v) for k, v in re.findall(r'(\w+) = (-?[\d.]+)', table)})
        req = re.search(r'\breq = \{([^}]*)\}', block)
        implicit = re.search(r'\bimplicit = "((?:[^"\\]|\\.)*)"', block)
        out.append({'name': name, 'type': kind.group(1), 'slot': TYPES.get(kind.group(1), 'weapon'), 'values': values,
                    'req': {k: int(v) for k, v in re.findall(r'(\w+) = (\d+)', req.group(1))} if req else {},
                    'lines': joined(implicit.group(1).split('\\n')) if implicit else []})
    return out


def fetch(path):
    try:
        return pob(path)
    except urllib.error.HTTPError as error:
        if error.code != 404:
            raise
        print(f'yok: {path}')
        return ''


def main():
    uniques = []
    for file, slot in {**FILES, **EXTRA}.items():
        uniques += parse(fetch(f'Data/Uniques/{file}.lua'), slot)
    for item in uniques:
        item['lines'] = joined(item['lines'])
    found = []
    for file in dict.fromkeys(BASE_FILES):
        found += bases(fetch(f'Data/Bases/{file}.lua'))
    OUT.write_text(json.dumps({'uniques': uniques, 'bases': found}, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    print(f'{len(uniques)} unique, {len(found)} taban eşya -> {OUT}')


if __name__ == '__main__':
    main()
