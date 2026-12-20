"""Craft rehberinin verisi: data/craft.json ve data/icons/craft/*.webp.

  python -I tools/build_craft.py
Kaynaklar: eşya listesi GGG ticaret sitesinin resmi listesi (trade2/data/static: oyundaki kategoriler), açıklamalar ve mod metinleri
repoe-fork (base_items, mods), essence / jewel / rune eşlemeleri PoB (Essence.lua, LiquidEmotions.lua, ModRunes.lua).
Alloy'ların verdiği mod'lar oyun verisi dosyalarında yoktur: ALLOYS tablosu topluluk kaynağındandır (sayfada böyle belirtilir).
"""
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import luadata  # noqa: E402
from build_data import pob  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'data'
ICONS = DATA / 'icons' / 'craft'
STATIC_URL = 'https://www.pathofexile.com/api/trade2/data/static'
REPOE = 'https://repoe-fork.github.io/poe2/'
CDN = 'https://cdn.poe2db.tw/image/'
AGENT = {'User-Agent': 'Exilepedia data build'}

# Ticaret listesindeki kategori -> sayfadaki grup. Listede olmayan kategoriler (parça, anahtar, waystone, uncut gem) craft değildir.
CATEGORIES = {'Currency': 'orb', 'Essences': 'essence', 'Ritual': 'omen', 'Abyss': 'abyss', 'Delirium': 'delirium', 'Breach': 'catalyst',
              'Vaal': 'vaal', 'Forgemarks': 'forge', 'Verisium': 'verisium', 'Expedition': 'flux', 'Runes': 'augment'}
SKIP = re.compile(r'Splinter$|Wombgift|Breachstone|Simulacrum$|Audience with|Head of the King|Call of the Shadows|Logbook|Saga$|Crest of')
# Oyun verisinde açıklaması olmayanlar: listeden düşmesin diye kendi satırlarıyla yazılır.
SHARD = 'Ten of these combine into one orb (community data).'
NO_TEXT = 'The game data has no description for this material.'

# u4n.com "PoE 2 List of Alloy Currency Items" (yama 0.5, 2026-12-20); Runic ve Swift poe2db ile de doğrulandı.
ALLOYS = {
    'Runic Alloy': [('Ring', '+(37-49) to maximum Runic Ward'), ('Amulet', '(6-10)% increased maximum Runic Ward'), ('Belt', '(15-20)% increased Runic Ward Regeneration Rate')],
    'Adaptive Alloy': [('Staff', 'Gain (42-52)% of Damage as Extra Fire Damage while you are missing Runic Ward'), ('Wand', 'Gain (21-26)% of Damage as Extra Fire Damage while you are missing Runic Ward'),
                       ('Sceptre', '(30-50)% Surpassing Chance to gain a Puppet Master stack whenever you use a Command Skill'), ('Gloves', '(10-15)% increased Attack Speed while missing Runic Ward')],
    'Protective Alloy': [('Weapon', '+(51-74) to maximum Runic Ward'), ('Shield', 'Recover (10-15) Runic Ward when you Block'), ('Belt', 'Recover (32-45) Runic Ward when a Charm is used')],
    'Expansive Alloy': [('Body Armour', '(35-50)% increased Presence Area of Effect'), ('Helmet', '(18-29)% increased Mana Cost Efficiency'), ('Gloves', 'Remnants can be collected from (35-50)% further away'),
                        ('Boots', 'Temporary Minion Skills have +(1-2) to Limit of Minions summoned')],
    'Swift Alloy': [('Shield or Focus', '(30-49)% increased Totem Placement speed'), ('Ring', '(7-9)% increased Attack Speed'), ('Gloves', '(9-12)% increased Cast Speed')],
    'Cyclonic Alloy': [('Body Armour', '(15-30)% reduced Slowing Potency of Debuffs on You'), ('Boots', '(15-19)% increased Skill Effect Duration'),
                       ('Gloves', '(20-25)% increased Duration of Damaging Ailments on Enemies'), ('Helmet', '(35-42)% increased Archon Buff duration')],
    'Prismatic Alloy': [('Martial Weapon', '(20-30)% increased Magnitude of Ailments you inflict'), ('Focus, Staff or Wand', '(40-50)% increased Exposure Effect'),
                        ('Sceptre', 'Minions have (40-49)% increased Magnitude of Damaging Ailments'), ('Gloves', 'Damage Penetrates (9-15)% Elemental Resistances')],
    'Mystic Alloy': [('Caster Weapon', '+1 to maximum number of Elemental Infusions'), ('Quiver', '(25-35)% chance to Chain an additional time'), ('Helmet', 'Spell Skills have (10-15)% increased Area of Effect'),
                     ('Gloves', '(10-15)% increased Area of Effect for Attacks'), ('Boots', '+(10-15) to Spirit')],
    'Sovereign Alloy': [('Weapon', '(20-30)% increased effect of Socketed Augment Items'), ('Armour', '(24-30)% increased Runic Ward'), ('Jewellery', '(20-30)% increased Explicit Resistance Modifier magnitudes')],
    'Celestial Alloy': [('Staff or Wand', '+(142-188) to maximum Mana'), ('Martial Weapon', '+(327-427) to Accuracy Rating')],
    'Transcendent Alloy': [('Focus, Staff or Wand', '(39-47)% increased Cast Speed'), ('Martial Weapon', '(15-20)% increased Physical Damage')],
    "The Runebinder's Alloy": [('Staff', "(25-50)% chance to gain Nature's Archon when your Plants Overgrow"), ('Wand', '+1 to Limit for Elemental Skills'), ('Sceptre', '+(4-5) maximum stacks of Puppet Master'),
                               ('Crossbow', '+2 to maximum number of Summoned Ballista Totems'), ('Bow', '(40-50)% increased Effect of your Mark Skills')],
    "The Runefather's Alloy": [('Mace', '(60-75)% chance for Skills to retain 40% of Glory on use'), ('Quarterstaff', 'Tempest Bells are destroyed after an additional (4-5) Hits'),
                               ('Spear', '+(8-10) to Weapon Range'), ('Talisman', 'Lightning Damage from Hits also Contributes to Flammability and Ignite Magnitudes')],
}

SLOTS = {'One Hand Sword': 'One Hand Weapon', 'One Hand Axe': 'One Hand Weapon', 'One Hand Mace': 'One Hand Weapon', 'Spear': 'One Hand Weapon', 'Dagger': 'One Hand Weapon',
         'Claw': 'One Hand Weapon', 'Flail': 'One Hand Weapon', 'Two Hand Sword': 'Two Hand Weapon', 'Two Hand Axe': 'Two Hand Weapon', 'Two Hand Mace': 'Two Hand Weapon',
         'Bow': 'Two Hand Weapon', 'Crossbow': 'Two Hand Weapon', 'Warstaff': 'Two Hand Weapon', 'Talisman': 'Two Hand Weapon', 'TrapTool': 'Two Hand Weapon',
         'TowerShield': 'Shield', 'CrestShield': 'Shield', 'Targe': 'Shield', 'Buckler': 'Shield'}


def clean(text):
    text = re.sub(r'\[(?:[^\]|]*\|)?([^\]]*)\]', r'\1', text or '').replace('\r', '')
    return re.sub(r'(\d)[—–](\d)', r'\1-\2', text).strip()


def fetch_json(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=AGENT), timeout=90) as r:
        return json.load(r)


def table(rel):
    return luadata.load_return(pob(rel))


def icon(dds, name):
    """Resmi data/icons/craft/ altına indirir; yoksa boş döner."""
    if not dds:
        return ''
    file = re.sub(r'[^a-z0-9]+', '-', name.lower()).strip('-') + '.webp'
    path = ICONS / file
    if not path.exists():
        try:
            url = CDN + urllib.parse.quote(dds.replace('.dds', '.webp'))
            with urllib.request.urlopen(urllib.request.Request(url, headers=AGENT), timeout=60) as r:
                body = r.read()
        except (urllib.error.URLError, OSError):
            return ''
        ICONS.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body)
    return file


def grouped(pairs):
    """[(slot, satır listesi)] -> aynı etkiyi veren slotlar tek satırda: [{'slots': [...], 'lines': [...]}]"""
    out = {}
    for slot, lines in pairs:
        if lines:
            out.setdefault(tuple(lines), [])
            if slot not in out[tuple(lines)]:
                out[tuple(lines)].append(slot)
    return [{'slots': slots, 'lines': list(lines)} for lines, slots in out.items()]


def main():
    listing = fetch_json(STATIC_URL)['result']
    bases = fetch_json(REPOE + 'base_items.min.json')
    mods = fetch_json(REPOE + 'mods.min.json')
    by_name = {}
    for base in bases.values():
        name = base.get('name')
        if name and (name not in by_name or base.get('release_state') == 'released'):
            by_name[name] = base

    def mod_lines(mod_id):
        return [line for line in clean((mods.get(mod_id) or {}).get('text')).split('\n') if line]

    essences = {e['name']: grouped((SLOTS.get(slot, slot), mod_lines(mod)) for slot, mod in e['mods'].items()) for e in table('Data/Essence.lua').values()}
    liquids = {}
    for e in table('Data/LiquidEmotions.lua').values():
        pairs = []
        for jewel, kinds in (e.get('mods') or {}).items():
            if isinstance(kinds, dict):
                pairs.append((jewel, [line for mod in kinds.values() for line in mod_lines(mod)]))
        liquids[e['name']] = grouped(pairs)
    runes = {}
    for name, slots in table('Data/ModRunes.lua').items():
        pairs = []
        for slot, entry in slots.items():
            lines = entry if isinstance(entry, list) else [entry[k] for k in sorted(k for k in entry if isinstance(k, int))]
            pairs.append((slot.title(), [clean(x) for x in lines if isinstance(x, str)]))
        runes[name] = grouped(pairs)

    items, seen = [], set()
    for category in listing:
        group = CATEGORIES.get(category['id'])
        if not group:
            continue
        for entry in category['entries']:
            name = entry.get('text')
            if not name or entry['id'] == 'sep' or name in seen or SKIP.search(name):
                continue
            base = by_name.get(name) or {}
            text = clean((base.get('properties') or {}).get('description'))
            kind = base.get('item_class')
            own = 'augment' if kind == 'SoulCore' else group
            details = essences.get(name) or liquids.get(name) or runes.get(name) or grouped((slot, [line]) for slot, line in ALLOYS.get(name, []))
            if own == 'augment':
                text = 'Place into an empty Augment Socket to apply its effect to that item. Once socketed it cannot be retrieved but can be replaced by other Augment items.'
            if not text and not details:
                text = SHARD if name.endswith(' Shard') else NO_TEXT
            if own == 'flux' and 'Flux' not in name:
                continue
            seen.add(name)
            items.append({'name': name, 'group': own, 'text': [' '.join(text.split())] if text else [],     # oyun cümleyi satıra böler
                          'img': icon((base.get('visual_identity') or {}).get('dds_file'), name), 'details': details,
                          'community': name in ALLOYS, 'level': base.get('drop_level') or 0})

    desecrated, known = [], set()
    for mod in mods.values():
        if mod.get('domain') != 'desecrated' or mod.get('generation_type') not in ('prefix', 'suffix'):     # unique jewel satırları craft değil
            continue
        tags = [w['tag'] for w in mod.get('spawn_weights', []) if w.get('weight')]
        if not tags or 'map' in tags:
            continue
        lich = next((t[:-4].title() for t in tags if t.endswith('_mod')), '')
        slots = [t for t in tags if not t.endswith('_mod')]
        lines = [line for line in clean(mod.get('text')).split('\n') if line]
        key = (tuple(lines), lich, tuple(slots))
        if lines and key not in known:
            known.add(key)
            desecrated.append({'lines': lines, 'lich': lich, 'slots': slots, 'kind': mod.get('generation_type', ''), 'level': mod.get('required_level', 0)})

    desecrated.sort(key=lambda m: (not m['lich'], m['lich'], m['slots']))      # efendi mod'ları başta
    out = DATA / 'craft.json'
    out.write_text(json.dumps({'items': items, 'desecrated': desecrated}, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    counts = {}
    for item in items:
        counts[item['group']] = counts.get(item['group'], 0) + 1
    print(f'{len(items)} eşya {counts}; {len(desecrated)} desecrated mod -> {out}')
    print('resimsiz:', [i['name'] for i in items if not i['img']][:20])
    print('açıklamasız:', [i['name'] for i in items if not i['text']][:30])


if __name__ == '__main__':
    main()
