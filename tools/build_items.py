"""PoB verisinden data/items.json üretir: slot başına çıkabilen modlar (kademeleriyle) ve ticaret sitesi arama kodları.

Dosyalar yalnızca veri olarak okunur, hiçbiri çalıştırılmaz. Kaynak commit'i build_data.py ile aynıdır.
Kapsam: yüzük, kolye, kemer, kask, gövde, eldiven, bot, silahlar (tür başına) ve yan el (odak, kalkan, ok kılıfı).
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

# slot -> (Türkçe ad, taban etiketleri, zırh türüne göre mi, ticaret kategorisi, grup)
# Zırh slotlarında etiket kümesi zırh türüne (str/dex/int) göre değişir; diğerlerinde tek kümedir.
SLOTS = {
    'helmet': ('Kask', ['helmet'], True, 'armour.helmet', 'armour'),
    'body': ('Gövde zırhı', ['body_armour'], True, 'armour.chest', 'armour'),
    'gloves': ('Eldiven', ['gloves'], True, 'armour.gloves', 'armour'),
    'boots': ('Bot', ['boots'], True, 'armour.boots', 'armour'),
    'belt': ('Kemer', ['belt'], False, 'accessory.belt', 'armour'),
    'ring': ('Yüzük', ['ring'], False, 'accessory.ring', 'armour'),
    'amulet': ('Kolye', ['amulet'], False, 'accessory.amulet', 'armour'),
}
# Silahlar: PoB etiketi tür + el sayısı + genel 'weapon'. (Ticaret kategorileri trade2 filtre listesindendir.)
ONE, TWO = 'one_hand_weapon', 'two_hand_weapon'
WEAPONS = {
    'w_bow': ('Yay', ['bow', TWO, 'weapon'], 'weapon.bow'),
    'w_crossbow': ('Tatar yayı', ['crossbow', TWO, 'weapon'], 'weapon.crossbow'),
    'w_wand': ('Asa (wand)', ['wand', ONE, 'weapon'], 'weapon.wand'),
    'w_sceptre': ('Asa (sceptre)', ['sceptre', ONE, 'weapon'], 'weapon.sceptre'),
    'w_staff': ('Büyü asası (staff)', ['staff', TWO, 'weapon'], 'weapon.staff'),
    'w_warstaff': ('Quarterstaff', ['warstaff', TWO, 'weapon'], 'weapon.warstaff'),
    'w_spear': ('Mızrak', ['spear', ONE, 'weapon'], 'weapon.spear'),
    'w_sword1': ('Tek el kılıç', ['sword', ONE, 'weapon'], 'weapon.onesword'),
    'w_sword2': ('Çift el kılıç', ['sword', TWO, 'weapon'], 'weapon.twosword'),
    'w_axe1': ('Tek el balta', ['axe', ONE, 'weapon'], 'weapon.oneaxe'),
    'w_axe2': ('Çift el balta', ['axe', TWO, 'weapon'], 'weapon.twoaxe'),
    'w_mace1': ('Tek el gürz', ['mace', ONE, 'weapon'], 'weapon.onemace'),
    'w_mace2': ('Çift el gürz', ['mace', TWO, 'weapon'], 'weapon.twomace'),
    'w_dagger': ('Hançer', ['dagger', ONE, 'weapon'], 'weapon.dagger'),
    'w_claw': ('Pençe', ['claw', ONE, 'weapon'], 'weapon.claw'),
    'w_flail': ('Zincirli gürz (flail)', ['flail', ONE, 'weapon'], 'weapon.flail'),
    'w_talisman': ('Tılsım (talisman)', ['talisman', TWO, 'weapon'], 'weapon.talisman'),
}
OFFHANDS = {
    'o_focus': ('Odak (focus)', ['focus'], 'armour.focus'),
    'o_shield': ('Kalkan', ['shield'], 'armour.shield'),
    'o_quiver': ('Ok kılıfı', ['quiver'], 'armour.quiver'),
}
for _id, (_name, _tags, _cat) in WEAPONS.items():
    SLOTS[_id] = (_name, _tags, False, _cat, 'weapon')
for _id, (_name, _tags, _cat) in OFFHANDS.items():
    SLOTS[_id] = (_name, _tags, False, _cat, 'offhand')
ARMOUR_KINDS = ['str', 'dex', 'int']   # saf zırh türleri: Zırh / Evasion / Enerji kalkanı


def spawns(mod, tags):
    for key, weight in zip(mod['weightKey'].values(), mod['weightVal'].values()):
        if key in tags:
            return weight > 0
    return False


def tag_sets(slot):
    name, tags, armour, _cat, _group = SLOTS[slot]
    if not armour:
        return {'': set(tags) | {'default'}}
    return {k: set(tags) | {'armour', f'{k}_armour', 'default'} for k in ARMOUR_KINDS}


def main():
    mods = load_return(pob('Data/ModItem.lua'))
    stats = pob('Data/TradeSiteStats.lua')
    known = set(re.findall(r'\["id"\] = "(explicit\.stat_\d+)"', stats))
    out = {'slots': {}}
    for slot, (name, _tags, _armour, cat, group) in SLOTS.items():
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
        out['slots'][slot] = {'name': name, 'cat': cat, 'group': group, 'armour': slot_is_armour(slot), 'mods': sorted(mods_out, key=lambda g: g['g'])}
        print(f'{slot}: {len(mods_out)} mod grubu, {sum(len(g["tiers"]) for g in mods_out)} kademe')
    OUT.write_text(json.dumps(out, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    print('yazıldı:', OUT, OUT.stat().st_size // 1024, 'KB')


def slot_is_armour(slot):
    return SLOTS[slot][2]


if __name__ == '__main__':
    main()
