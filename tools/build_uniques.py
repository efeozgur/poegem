"""PoB verisinden unique ekipmanı (silah, zırh, takı) data/uniques.json'a yazar; Workshop sayfası kullanır.

  python -I tools/build_uniques.py
Kaynak commit'i build_data.py ile aynıdır. Dosyalar yalnız veri olarak okunur, çalıştırılmaz. Mücevherler items.json'dadır.
"""
import json
import re
import sys
import urllib.error
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_data import pob  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'data' / 'uniques.json'
# dosya adı -> yuva
FILES = {'helmet': 'helmet', 'body': 'body', 'gloves': 'gloves', 'boots': 'boots', 'belt': 'belt', 'ring': 'ring', 'amulet': 'amulet',
         'bow': 'weapon', 'crossbow': 'weapon', 'wand': 'weapon', 'sceptre': 'weapon', 'staff': 'weapon', 'spear': 'weapon', 'mace': 'weapon',
         'sword': 'weapon', 'axe': 'weapon', 'dagger': 'weapon', 'claw': 'weapon', 'flail': 'weapon', 'talisman': 'weapon', 'traptool': 'weapon',
         'shield': 'offhand', 'focus': 'offhand', 'quiver': 'offhand'}
META = re.compile(r'^(Variant|Source|League|Implicits|Requires|LevelReq|Sockets|Selected|Has Alt|Radius|Limited to|Quality|Item Level|Version|Upgrade)\b.*')
FLAGS = {'Corrupted', 'Mirrored', 'Desecrated', 'Sanctified'}


def chosen(rest, word):
    """'Variant:' ya da 'Version:' listesinde güncel olanın sırası (1'den); liste yoksa 0."""
    names = [r.split(':', 1)[1].strip() for r in rest if r.startswith(word + ':')]
    return names.index('Current') + 1 if 'Current' in names else len(names)


def parse(text, slot):
    """[[ ad / taban / bilgi satırları / mod satırları ]] blokları; varyantlı ya da sürümlüyse yalnız güncel olanın satırları alınır."""
    out = []
    for block in re.findall(r'\[\[\s*\n(.*?)\n\s*\]\]', text, re.S):
        rows = [r.strip() for r in block.split('\n') if r.strip()]
        if len(rows) < 3:
            continue
        name, base, rest = rows[0], rows[1], rows[2:]
        now = {'variant': chosen(rest, 'Variant'), 'version': chosen(rest, 'Version')}
        # "{version:1}{variant:2,3}{tags:..}satır": iki etiket de tutmalı. Listesi olmayan etiket süzmez.
        live = lambda row: all(not now[word] or str(now[word]) in ids.split(',') for word, ids in re.findall(r'\{(variant|version):([\d,]+)\}', row))
        # Taban sürümle değiştiyse satırlar "{version:1}Ironclad Vestments", "{version:2}Plated Vestments" diye gelir: güncel olan alınır.
        if base.startswith(('{variant:', '{version:')):
            bases = [base]
            while rest and rest[0].startswith(('{variant:', '{version:')):
                bases.append(rest.pop(0))
            base = next((b for b in bases if live(b)), bases[-1])
            base = re.sub(r'\{[^}]*\}', '', base).strip()
        level, lines = 0, []
        for row in rest:
            need = re.match(r'^(?:Requires Level|LevelReq:)\s*(\d+)', row)
            if need:
                level = int(need.group(1))
            if META.match(row) or row in FLAGS:
                continue
            if not live(row):
                continue
            clean = re.sub(r'\{[^}]*\}', '', row).strip()
            if clean and clean not in lines:
                lines.append(clean)
        out.append({'name': name, 'base': base, 'slot': slot, 'level': level, 'lines': lines})
    return out


def main():
    items = []
    for file, slot in FILES.items():
        try:
            items += parse(pob(f'Data/Uniques/{file}.lua'), slot)
        except urllib.error.HTTPError as error:
            if error.code != 404:
                raise
            print(f'yok: {file}.lua')
    OUT.write_text(json.dumps(items, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    print(f'{len(items)} unique -> {OUT}')


if __name__ == '__main__':
    main()
