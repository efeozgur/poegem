"""PoB verisinden data/items.json üretir: slot başına çıkabilen modlar (kademeleriyle) ve ticaret sitesi arama kodları.

Dosyalar yalnızca veri olarak okunur, hiçbiri çalıştırılmaz. Kaynak commit'i build_data.py ile aynıdır.
Kapsam: yüzük, kolye, kemer, kask, gövde, eldiven, bot, silahlar (tür başına) ve yan el (odak, kalkan, ok kılıfı).
Bir modun hangi slota düştüğü PoB'un weightKey/weightVal kuralıyla bulunur: taban etiketleri sırayla bakılır,
ilk eşleşen anahtarın ağırlığı >0 ise mod çıkabilir ("default" 0 ise başka etiket yoksa çıkamaz).
Etiketler Data/Bases/*.lua'daki tabanların kendi etiketleridir: Wand, Sceptre ve Staff "weapon" taşımaz (silah vuruşu modları onlarda çıkmaz), kalkan ve
Focus "armour" taşır (direnç çıkar). Kademe alanları: text (ilk satır), more (iki satırlı modun kalan satırları), lvl (en düşük eşya seviyesi), on (zırh türü).
Mod alanları: local (eşyanın kendi değerini değiştirir), not (bu etiketi taşıyan tabanda çıkmaz; tabanların etiketi 'limits' bölümünde).
'corrupt': Vaal Orb'la gelebilen satırlar, yuva başına.
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import linerules  # noqa: E402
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
    'w_wand': ('Asa (wand)', ['wand', 'onehand'], 'weapon.wand'),
    'w_sceptre': ('Asa (sceptre)', ['sceptre', 'onehand'], 'weapon.sceptre'),
    'w_staff': ('Büyü asası (staff)', ['staff', 'twohand'], 'weapon.staff'),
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
    'w_trap': ('Tuzak (Trap)', ['trap', TWO, 'weapon'], 'weapon.trap'),
}
OFFHANDS = {
    'o_focus': ('Odak (focus)', ['focus', 'armour', 'int_armour'], 'armour.focus'),
    'o_shield': ('Kalkan', ['shield'], 'armour.shield'),
    'o_quiver': ('Ok kılıfı', ['quiver'], 'armour.quiver'),
}
for _id, (_name, _tags, _cat) in WEAPONS.items():
    SLOTS[_id] = (_name, _tags, False, _cat, 'weapon')
for _id, (_name, _tags, _cat) in OFFHANDS.items():
    SLOTS[_id] = (_name, _tags, _id == 'o_shield', _cat, 'offhand')
# Zırh türleri: saf (Zırh / Evasion / Enerji kalkanı) ve ikili tabanlar (ör. Armour + Energy Shield modları yalnız onlarda çıkar)
ARMOUR_KINDS = ['str', 'dex', 'int', 'str_dex', 'str_int', 'dex_int', 'str_dex_int']
SHIELD_KINDS = {'str': [], 'dex': ['buckler'], 'str_dex': ['targe'], 'str_int': ['crest']}      # Data/Bases/shield.lua

# Mücevherler (pasif ağaç soketleri): modlar Data/ModJewel.lua'da, kademe yok (hepsi seviye 1), nadir mücevherde en çok 4 mod (2 ön ek + 2 son ek;
# PoB Item.lua affixLimit). Taban etiketleri Data/Bases/jewel.lua'dan; "type" ticaret sitesinde taban adıyla aranır.
JEWELS = {
    'j_ruby': ('Ruby (Güç)', 'Ruby', ['jewel', 'strjewel']),
    'j_emerald': ('Emerald (Çeviklik)', 'Emerald', ['jewel', 'dexjewel']),
    'j_sapphire': ('Sapphire (Zeka)', 'Sapphire', ['jewel', 'intjewel']),
    'j_diamond': ('Diamond (her tür)', 'Diamond', ['jewel', 'strjewel', 'dexjewel', 'intjewel']),
    'j_tl_ruby': ('Time-Lost Ruby (Güç)', 'Time-Lost Ruby', ['jewel', 'radius_jewel', 'str_radius_jewel']),
    'j_tl_emerald': ('Time-Lost Emerald (Çeviklik)', 'Time-Lost Emerald', ['jewel', 'radius_jewel', 'dex_radius_jewel']),
    'j_tl_sapphire': ('Time-Lost Sapphire (Zeka)', 'Time-Lost Sapphire', ['jewel', 'radius_jewel', 'int_radius_jewel']),
    'j_tl_diamond': ('Time-Lost Diamond (her tür)', 'Time-Lost Diamond', ['jewel', 'radius_jewel', 'str_radius_jewel', 'dex_radius_jewel', 'int_radius_jewel']),
}
for _id, (_name, _type, _tags) in JEWELS.items():
    SLOTS[_id] = (_name, _tags, False, 'jewel', 'jewel')
# Flask ve Charm: Rare olamaz (en çok Magic: 1 ön ek + 1 son ek).
FLASKS = {'f_life': ('Life Flask', ['flask', 'life_flask'], 'flask.life', 'ModFlask'), 'f_mana': ('Mana Flask', ['flask', 'mana_flask'], 'flask.mana', 'ModFlask'), 'f_charm': ('Charm', ['flask', 'utility_flask'], 'flask.charm', 'ModCharm')}
for _id, (_name, _tags, _cat, _file) in FLASKS.items():
    SLOTS[_id] = (_name, _tags, False, _cat, 'flask')
JEWEL_AFFIX_CAP = 2    # nadir mücevherde ön ek ve son ek başına
NODE_TYPE = {1: 'Small', 2: 'Notable'}   # Time-Lost: "Small/Notable Passive Skills in Radius also grant ..."

# Açıklaması yalnız varyant satırlarında olan unique'lerin ortak cümlesi (seçenekler 'variants' alanında).
UNIQUE_LINES = {
    'Split Personality': ["Can Allocate Passive Skills from another class's starting point"],
    'Voices': ['Allocates Sinister Jewel sockets'],
}

# PoB'un kod ile ürettiği unique mücevherler (Data/Uniques/Special/Generated.lua): metinler oradaki üretici kodun özetidir.
GENERATED_UNIQUES = [
    {'name': 'Prism of Belief', 'base': 'Diamond', 'source': 'Drops from Arbiter of Ash in The Burning Monolith', 'limit': '1', 'radius': '',
     'lines': ['+(1-3) to Level of all (chosen) Skills'], 'variants': [], 'corrupted': True, 'generated': True, 'skillVariant': True},
    {'name': 'Megalomaniac', 'base': 'Diamond', 'source': 'Drops from Kosis, The Revelation', 'limit': '1', 'radius': '',
     'lines': ['Allocates three chosen Notable Passive Skills'], 'variants': [], 'corrupted': True, 'generated': True},
    {'name': 'From Nothing', 'base': 'Diamond', 'source': 'Drops from The King in the Mists in Crux of Nothingness', 'limit': '1', 'radius': 'Small',
     'lines': ['Passives in radius of a chosen Keystone can be Allocated without being connected to your tree'], 'variants': [], 'corrupted': True, 'generated': True},
    {'name': 'Against the Darkness', 'base': 'Time-Lost Diamond', 'source': 'Drops from Zarokh, the Temporal', 'limit': '1', 'radius': 'Small',
     'lines': ['Small Passive Skills in Radius also grant a chosen modifier', 'Notable Passive Skills in Radius also grant a second chosen modifier'],
     'variants': [], 'corrupted': False, 'generated': True},
]


def spawns(mod, tags):
    for key, weight in zip(mod['weightKey'].values(), mod['weightVal'].values()):
        if key in tags:
            return weight > 0
    return False


def tag_sets(slot):
    name, tags, armour, _cat, _group = SLOTS[slot]
    if not armour:
        return {'': set(tags) | {'default'}}
    if slot == 'o_shield':
        return {k: {*tags, 'armour', f'{k}_armour', f'{k}_shield', *more, 'default'} for k, more in SHIELD_KINDS.items()}
    return {k: set(tags) | {'armour', f'{k}_armour', 'default'} for k in ARMOUR_KINDS}


def limits():
    """{taban: ['no_fire_spell_mods', ...]}: bazı tabanlarda bir türün modları çıkmaz (Data/Bases etiketleri)."""
    out = {}
    for file in ('wand', 'sceptre', 'staff', 'focus', 'quiver', 'ring', 'amulet', 'belt', 'shield', 'helmet', 'body', 'gloves', 'boots'):
        for row in re.findall(r'name = "([^"]+)".*?tags = \{([^}]*)\}', pob(f'Data/Bases/{file}.lua'), re.S):
            tags = re.findall(r'\b(no_\w+) = true', row[1])
            if tags:
                out[row[0]] = tags
    return out


def lines_of(mod):
    return [mod[i] for i in range(1, 6) if isinstance(mod.get(i), str)]


def corrupted(slot, mods):
    """Vaal Orb'un bu eşyaya ekleyebildiği satırlar (Data/ModCorrupted.lua), en yüksek kademesiyle."""
    out = {}
    for m in mods.values():
        kinds = [k for k, tags in tag_sets(slot).items() if spawns(m, tags)] if m.get('weightKey') and m.get('type') == 'Corrupted' else []
        if kinds and lines_of(m):
            out[m['group'], re.sub(r'[\d.]+', '#', m[1])] = {'g': m['group'], 'lines': lines_of(m), 'lvl': m['level'], 'on': kinds if slot_is_armour(slot) else []}
    return sorted(out.values(), key=lambda r: r['g'])


def unique_jewels(text):
    """Data/Uniques/jewel.lua: [[ ad / taban / üst bilgi satırları / mod satırları ]] blokları. Varyantlı satırlarda yalnız güncel varyantlar
    (adı "Pre ..." olmayanlar) alınır; tek varyanta bağlı satırlar atılır, seçenekler 'variants' adlarında görünür."""
    out = []
    for block in re.findall(r'\[\[\n(.*?)\n\]\]', text, re.S):
        lines = block.split('\n')
        name, base = lines[0].strip(), lines[1].strip()
        meta = {'source': '', 'limit': '', 'radius': ''}
        variants, body, corrupted = [], [], False
        for line in lines[2:]:
            m = re.match(r'^(Source|Limited to|Radius|Variant|Version|League|Selected Variant|Has Alt Variant\w*|Selected Alt Variant\w*|Historic|Corrupted|Requires\b.*)\s*:?\s*(.*)$', line)
            if m and not line.startswith('{'):
                key, value = m.group(1), m.group(2)
                if key == 'Source':
                    meta['source'] = re.sub(r'(?:unique|normal)\{([^}]*)\}', r'\1', value)
                elif key == 'Limited to':
                    meta['limit'] = value
                elif key == 'Radius':
                    meta['radius'] = value
                elif key == 'Variant':
                    variants.append(value)
                elif key == 'Corrupted':
                    corrupted = True
                continue
            body.append(line)
        current = {i + 1 for i, v in enumerate(variants) if not v.startswith('Pre ')}
        choice = [v for v in variants if not v.startswith('Pre ') and v != 'Current']
        texts = []
        for line in body:
            idx = re.match(r'^\{variant:([\d,]+)\}', line)
            if idx:
                nums = {int(n) for n in idx.group(1).split(',')}
                if not nums & current or (len(choice) >= 2 and len(nums) == 1):
                    continue
            clean = re.sub(r'^(\{[^}]*\})+', '', line).strip()
            if clean and clean not in texts:
                texts.append(clean)
        out.append({'name': name, 'base': base, 'source': meta['source'], 'limit': meta['limit'], 'radius': meta['radius'], 'lines': texts or UNIQUE_LINES.get(name, []),
                    'variants': choice if len(choice) >= 2 else [], 'corrupted': corrupted, 'generated': False})
    return out


def main():
    mods = load_return(pob('Data/ModItem.lua'))
    jewel_mods = load_return(pob('Data/ModJewel.lua'))
    stats = pob('Data/TradeSiteStats.lua')
    known = set(re.findall(r'\["id"\] = "(explicit\.stat_\d+)"', stats))
    files = {name: load_return(pob(f'Data/{name}.lua')) for name in ('ModFlask', 'ModCharm', 'ModCorrupted')}
    out = {'slots': {}, 'corrupt': {}, 'bars': {}}
    # Bir skill'i kapatabilen satırların arama kodları ("Cannot load or fire Ammunition"): aramada "bu satırı taşımasın" diye kullanılır.
    for key, text in re.findall(r'\["id"\] = "((?:implicit|explicit)\.stat_\d+)",\s*\["text"\] = "([^"]+)"', stats):
        if linerules.shutter(text) and key not in out['bars'].setdefault(text, []):
            out['bars'][text].append(key)
    for slot, (name, _tags, _armour, cat, group) in SLOTS.items():
        groups = {}
        for mid, m in (jewel_mods if group == 'jewel' else files[FLASKS[slot][3]] if group == 'flask' else mods).items():
            kinds = [k for k, tags in tag_sets(slot).items() if spawns(m, tags)]
            if not kinds or m.get('type') not in ('Prefix', 'Suffix'):
                continue
            g = groups.setdefault(m['group'], {'g': m['group'], 'k': m['type'][0].lower(), 'tiers': {}, 'tags': sorted(m.get('modTags', {}).values())})
            if 'Local' in m['group'] or group == 'weapon' and re.fullmatch(r'Adds .* (?:Physical|Fire|Cold|Lightning|Chaos) Damage', m[1]):
                g['local'] = True
            closed = [key for key, weight in zip(m['weightKey'].values(), m['weightVal'].values()) if key.startswith('no_') and not weight]
            if closed:
                g['not'] = closed
            # tradeHashes: kod -> o koda ait satır(lar). İki özellikli modlarda arama trade[0] ile yapıldığı için
            # gösterilen satırın (m[1]) kodu başa alınır.
            by_hash = m.get('tradeHashes', {})
            order = sorted(by_hash, key=lambda h: m[1] not in by_hash[h].values())
            hashes = [f'explicit.stat_{h}' for h in order]
            hashes = [h for h in hashes if h in known]
            tier = {'lvl': m['level'], 'text': m[1], 'name': m.get('affix', ''), 'trade': hashes, 'on': kinds if slot_is_armour(slot) else []}
            if len(lines_of(m)) > 1 and group != 'jewel':
                tier['more'] = lines_of(m)[1:]
            if group == 'jewel' and m.get('nodeType') in NODE_TYPE:
                # Time-Lost: "Small/Notable Passive Skills in Radius also grant ..."; puanlama için yalın metin 'st' alanında kalır
                tier['st'] = m[1]
                tier['text'] = f'{NODE_TYPE[m["nodeType"]]} Passive Skills in Radius also grant {m[1]}'
            g['tiers'][mid] = tier
        mods_out = []
        for g in groups.values():
            tiers = sorted(g['tiers'].values(), key=lambda t: t['lvl'])
            g['tiers'] = tiers
            # kademe metinleri farklı satır sayısındaysa (ör. "Adds # to #") yine de olduğu gibi tut
            mods_out.append(g)
        out['slots'][slot] = {'name': name, 'cat': cat, 'group': group, 'armour': slot_is_armour(slot), 'mods': sorted(mods_out, key=lambda g: g['g'])}
        if group == 'jewel':
            out['slots'][slot].update({'type': JEWELS[slot][1], 'cap': JEWEL_AFFIX_CAP})
        elif group == 'flask':
            out['slots'][slot]['cap'] = 1
        if group != 'flask':
            out['corrupt'][slot] = corrupted(slot, files['ModCorrupted'])
        print(f'{slot}: {len(mods_out)} mod grubu, {sum(len(g["tiers"]) for g in mods_out)} kademe')
    out['limits'] = limits()
    out['uniques'] = unique_jewels(pob('Data/Uniques/jewel.lua')) + GENERATED_UNIQUES
    print(f'unique mücevher: {len(out["uniques"])}  ({", ".join(u["name"] for u in out["uniques"])})')
    OUT.write_text(json.dumps(out, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    print('yazıldı:', OUT, OUT.stat().st_size // 1024, 'KB')


def slot_is_armour(slot):
    return SLOTS[slot][2]


if __name__ == '__main__':
    main()
