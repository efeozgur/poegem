"""PoB verisinden data/items.json üretir: slot başına çıkabilen modlar (kademeleriyle) ve ticaret sitesi arama kodları.

Dosyalar yalnızca veri olarak okunur, hiçbiri çalıştırılmaz. Kaynak commit'i build_data.py ile aynıdır.
Kapsam: yüzük, kolye, kemer, kask, gövde, eldiven, bot (silahlar yok).
Bir modun hangi slota düştüğü PoB'un weightKey/weightVal kuralıyla bulunur: taban etiketleri sırayla bakılır,
ilk eşleşen anahtarın ağırlığı >0 ise mod çıkabilir ("default" 0 ise başka etiket yoksa çıkamaz).
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_data import pob  # noqa: E402
from luadata import load_return  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'data' / 'items.json'

# slot -> (Türkçe ad, taban etiketi, zırh mı)
SLOTS = {
    'helmet': ('Kask', 'helmet', True),
    'body': ('Gövde zırhı', 'body_armour', True),
    'gloves': ('Eldiven', 'gloves', True),
    'boots': ('Bot', 'boots', True),
    'belt': ('Kemer', 'belt', False),
    'ring': ('Yüzük', 'ring', False),
    'amulet': ('Kolye', 'amulet', False),
}
ARMOUR_KINDS = ['str', 'dex', 'int']   # saf zırh türleri: Zırh / Evasion / Enerji kalkanı


def spawns(mod, tags):
    for key, weight in zip(mod['weightKey'].values(), mod['weightVal'].values()):
        if key in tags:
            return weight > 0
    return False


def tag_sets(slot):
    name, tag, armour = SLOTS[slot]
    if not armour:
        return {'': {tag, 'default'}}
    return {k: {tag, 'armour', f'{k}_armour', 'default'} for k in ARMOUR_KINDS}


def main():
    mods = load_return(pob('Data/ModItem.lua'))
    stats = pob('Data/TradeSiteStats.lua')
    known = set(re.findall(r'\["id"\] = "(explicit\.stat_\d+)"', stats))
    out = {'slots': {}}
    for slot, (name, _tag, _armour) in SLOTS.items():
        groups = {}
        for mid, m in mods.items():
            kinds = [k for k, tags in tag_sets(slot).items() if spawns(m, tags)]
            if not kinds:
                continue
            g = groups.setdefault(m['group'], {'g': m['group'], 'k': m['type'][0].lower(), 'tiers': {}, 'tags': sorted(m.get('modTags', {}).values())})
            hashes = [f'explicit.stat_{h}' for h in m.get('tradeHashes', {})]
            hashes = [h for h in hashes if h in known]
            g['tiers'][mid] = {'lvl': m['level'], 'text': m[1], 'name': m.get('affix', ''), 'trade': hashes, 'on': kinds if slot_is_armour(slot) else []}
        mods_out = []
        for g in groups.values():
            tiers = sorted(g['tiers'].values(), key=lambda t: t['lvl'])
            g['tiers'] = tiers
            # kademe metinleri farklı satır sayısındaysa (ör. "Adds # to #") yine de olduğu gibi tut
            mods_out.append(g)
        out['slots'][slot] = {'name': name, 'armour': slot_is_armour(slot), 'mods': sorted(mods_out, key=lambda g: g['g'])}
        print(f'{slot}: {len(mods_out)} mod grubu, {sum(len(g["tiers"]) for g in mods_out)} kademe')
    OUT.write_text(json.dumps(out, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    print('yazıldı:', OUT, OUT.stat().st_size // 1024, 'KB')


def slot_is_armour(slot):
    return SLOTS[slot][2]


if __name__ == '__main__':
    main()
