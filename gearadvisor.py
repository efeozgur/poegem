"""Eşya danışmanı (Atölye'nin eşya penceresi): bir yuva için Rare mod öncelikleri, şablon, unique adayları, iki eşyanın farkı ve hangi yuvadan başlanacağı.

Mekanik kuralı burada YOKTUR: satırları linerules / Explorer.assess okur, hasar türünü Discovery.damage verir, gereksinimi Bench ve gearrules hesaplar. Bu dosya
yalnız o cevapları sınıflara ayırır. Eşya, skill ya da pasif adı yazılmaz. Puan, DPS, EHP ve fiyat verilmez.
Hangi modun hangi eşyada çıktığı data/items.json'dan gelir (tools/build_items.py: PoB ModItem + taban etiketleri).

Sınıflar (CLASSES): must (onsuz build çalışmıyor: karşılanmayan şart) · high · useful · maybe (koşulu var ya da bilgi eksik) · none · clash (build'in mekanizmasını bozar).
Dayanak (TRUST): text (oyun metni söylüyor) · rule (metin + kural) · cond (koşullu) · open (doğrulanmamış) · clash (uyumsuz).
"""
import json
import re

import conditions
import discovery
import gearrules
import i18n
import linerules

CLASSES = ('must', 'high', 'useful', 'maybe', 'none', 'clash')
CLASS_NAME = {'must': ('Zorunlu', 'Required'), 'high': ('Yüksek öncelik', 'High priority'), 'useful': ('Faydalı', 'Useful'), 'maybe': ('Duruma bağlı', 'Situational'), 'none': ('Gereksiz', 'Not needed'), 'clash': ('Çelişkili', 'Contradictory')}
ATTRS = (('str', 'Strength'), ('dex', 'Dexterity'), ('int', 'Intelligence'))
ELEMENTS = ('fire', 'cold', 'lightning', 'chaos')
RES_TARGET = 75                     # oyun sözlüğü, "Maximum Resistances": "The default maximum for Elemental or Chaos resistances is 75%"
GOALS = {'damage', 'tough', 'fast', 'boss', 'balanced', 'budget', 'own'}
LIFTS = {'damage': {'offence'}, 'tough': {'defence'}, 'fast': {'move', 'area'}, 'boss': {'defence'}}         # hedefin bir basamak yukarı aldığı işler
STYLES = {'armour': {'armour'}, 'evasion': {'evasion'}, 'es': {'es'}, 'hybrid': {'armour', 'evasion', 'es'}, 'block': {'block', 'armour', 'evasion', 'es'}, 'balanced': {'armour', 'evasion', 'es'}}
KIND_OF = {'str': {'armour'}, 'dex': {'evasion'}, 'int': {'es'}, 'str_dex': {'armour', 'evasion'}, 'str_int': {'armour', 'es'}, 'dex_int': {'evasion', 'es'}, 'str_dex_int': {'armour', 'evasion', 'es'}}
GUARD_WORD = (('armour', r'\bArmour\b'), ('evasion', r'\bEvasion\b'), ('es', r'\bEnergy Shield\b'))
# Atölye yuvası -> items.json yuvaları. Silahta ve yan elde hangisi olduğu eşyanın türünden gelir (TYPE_SLOT).
WORN = {'helmet': 'helmet', 'body': 'body', 'gloves': 'gloves', 'boots': 'boots', 'belt': 'belt', 'amulet': 'amulet', 'ring1': 'ring', 'ring2': 'ring'}
TYPE_SLOT = {'Bow': 'w_bow', 'Crossbow': 'w_crossbow', 'Wand': 'w_wand', 'Sceptre': 'w_sceptre', 'Staff': 'w_staff', 'Quarterstaff': 'w_warstaff', 'Spear': 'w_spear', 'One Hand Sword': 'w_sword1',
             'Two Hand Sword': 'w_sword2', 'One Hand Axe': 'w_axe1', 'Two Hand Axe': 'w_axe2', 'One Hand Mace': 'w_mace1', 'Two Hand Mace': 'w_mace2', 'Dagger': 'w_dagger', 'Claw': 'w_claw',
             'Flail': 'w_flail', 'Talisman': 'w_talisman', 'Trap': 'w_trap', 'Shield': 'o_shield', 'Buckler': 'o_shield', 'Focus': 'o_focus', 'Quiver': 'o_quiver'}
SLOT_TYPE = {v: k for k, v in TYPE_SLOT.items() if k != 'Buckler'}
HANDS = {'main': 'weapon', 'main2': 'weapon', 'off': 'offhand', 'off2': 'offhand'}
LOOSE = {'jewel': [('j_ruby', 'Ruby'), ('j_emerald', 'Emerald'), ('j_sapphire', 'Sapphire'), ('j_diamond', 'Diamond')], 'flask': [('f_life', 'Life Flask'), ('f_mana', 'Mana Flask'), ('f_charm', 'Charm')]}      # Atölyede yuvası yok; yalnız rehberi var
SLOT_NAME = {'main': ('Ana el', 'Main hand'), 'off': ('Yan el', 'Off hand'), 'main2': ('2. set ana el', 'Set 2 main hand'), 'off2': ('2. set yan el', 'Set 2 off hand'), 'helmet': ('Miğfer', 'Helmet'), 'body': ('Zırh', 'Body armour'),
             'gloves': ('Eldiven', 'Gloves'), 'boots': ('Bot', 'Boots'), 'belt': ('Kemer', 'Belt'), 'amulet': ('Kolye', 'Amulet'), 'ring1': ('Yüzük 1', 'Ring 1'), 'ring2': ('Yüzük 2', 'Ring 2')}
# Yuvanın işi: başlangıç önceliği (katı kural değildir). Eşit sınıftaki satırların sırasını belirler; hangi satırın çıkabildiğini mod listesi, işe yarayıp yaramadığını judge() söyler.
FOCUS = {'hand': ('need', 'offence', 'area', 'resource', 'defence', 'move'), 'helmet': ('need', 'defence', 'resource', 'offence', 'area', 'move'), 'body': ('need', 'defence', 'resource', 'offence', 'area', 'move'),
         'boots': ('need', 'move', 'defence', 'resource', 'offence', 'area'), 'gloves': ('need', 'offence', 'area', 'defence', 'resource', 'move'), 'worn': ('need', 'defence', 'resource', 'offence', 'area', 'move')}
JOB = {'hand': ('Silahın işi ana skill\'inin hasarıdır.', 'A weapon is there for the damage of your main skill.'), 'off': ('Yan elin işi savunma ya da ana skill\'ine destektir.', 'The off hand is for defence or for supporting your main skill.'),
       'helmet': ('Miğferin işi önce savunma, sonra build\'ini tamamlayan satırlardır.', 'A helmet is for defence first, then for lines that complete your build.'), 'body': ('Zırhın işi temel savunmadır.', 'Body armour carries your basic defence.'),
       'boots': ('Botun işi hareket hızı ve savunmadır.', 'Boots are for movement speed and defence.'), 'gloves': ('Eldivenin işi saldırıya destek ve savunmadır.', 'Gloves support your attacks and your defence.'),
       'worn': ('Yüzük, kolye ve kemerin işi nitelik, direnç ve kaynak eksiğini kapatmak, sonra hasardır.', 'Rings, amulets and belts cover attributes, resistances and resources first, then damage.')}
# Boş yuvaları doldurma sırası (hedefe göre); şart ve direnç eksikleri de önce bu sırayla dağıtılır.
SEQUENCE = {'': ('main', 'off', 'body', 'boots', 'helmet', 'gloves', 'belt', 'amulet', 'ring1', 'ring2', 'main2', 'off2'), 'damage': ('main', 'off', 'gloves', 'amulet', 'ring1', 'ring2', 'body', 'boots', 'helmet', 'belt', 'main2', 'off2'),
            'fast': ('main', 'boots', 'off', 'body', 'helmet', 'gloves', 'belt', 'amulet', 'ring1', 'ring2', 'main2', 'off2'), 'tough': ('main', 'body', 'helmet', 'boots', 'gloves', 'off', 'belt', 'amulet', 'ring1', 'ring2', 'main2', 'off2')}
SEQUENCE['boss'] = SEQUENCE['tough']
CRAFT_SLOTS = {'helmet': {'Armour', 'Helmet'}, 'body': {'Armour', 'Body Armour'}, 'gloves': {'Armour', 'Gloves'}, 'boots': {'Armour', 'Boots'}, 'belt': {'Belt'}, 'ring': {'Ring', 'Jewellery'}, 'amulet': {'Amulet', 'Jewellery'},
               'o_shield': {'Armour', 'Shield', 'Shield or Focus'}, 'o_focus': {'Armour', 'Focus', 'Caster', 'Shield or Focus', 'Focus, Staff or Wand'}, 'o_quiver': {'Quiver'},
               'w_wand': {'Wand', 'Caster', 'Caster Weapon', 'Staff or Wand', 'Focus, Staff or Wand'}, 'w_staff': {'Staff', 'Caster', 'Caster Weapon', 'Staff or Wand', 'Focus, Staff or Wand'}, 'w_sceptre': {'Sceptre', 'Caster', 'Caster Weapon'}}
# Satır yalnız belirli bir skill türüne ya da mekaniğe işler: (satır, build'de aranan söz, adı). Etikette ya da kendi metninde yoksa boşa gider.
SCOPED = [(re.compile(line), re.compile(want, re.I), name) for line, want, name in (
    (r'\bGrenade', r'\bGrenade', 'Grenade'), (r'\bTraps?\b', r'\bTraps?\b', 'Trap'), (r'\bWarcr', r'\bWarcr', 'Warcry'), (r'\bSlam Skills', r'\bSlam\b', 'Slam'), (r'\bFissures?\b', r'\bfissures?\b', 'Fissure'),
    (r'\bShapeshift', r'\bShapeshift', 'Shapeshift'), (r'\bCurse', r'\bCurse', 'Curse'), (r'\bWithered\b', r'\bWither', 'Withered'), (r'\bDecay\b', r'\bDecay\b', 'Decay'), (r'\bExposure\b', r'\bExposure\b', 'Exposure'),
    (r'\bInfusions?\b', r'\bInfus', 'Elemental Infusion'), (r'\bGlory\b', r'\bGlory\b', 'Glory'), (r'\bRage\b', r'\bRage\b', 'Rage'), (r'Frenzy Charge', r'Frenzy Charge', 'Frenzy Charge'), (r'Power Charge', r'Power Charge', 'Power Charge'),
    (r'Endurance Charge', r'Endurance Charge', 'Endurance Charge'), (r'\bThorns\b', r'\bThorns\b', 'Thorns'), (r'\bShade\b', r'\bShade', 'Shade'), (r'\bDarkness\b', r'\bDarkness\b', 'Darkness'), (r'^Loads \d', r'\bAmmunition\b|\bBolts?\b', 'Bolt'),
    (r'Break .*Armour|Armour Break', r'Armour Break|Breaks? [^.]*Armour|Broken Armour', 'Armour Break'), (r'\bPresence\b', r'\bPresence\b|\bAura\b', 'Presence'), (r'Pierce|Projectile', r'\bProjectile\b', 'Projectile'), (r'\bBow (?:Skills|Attacks)|with Bows?\b', r'\bBow\b', 'Bow'), (r'with Crossbows?\b|\bCrossbow (?:Skills|Attacks)', r'\bCrossbow\b', 'Crossbow'), (r'with Maces?\b|\bMace Skills', r'\bMace\b', 'Mace'), (r'with Spears?\b|\bSpear Skills', r'\bSpear\b', 'Spear'),
    (r'with Swords?\b', r'\bSword\b', 'Sword'), (r'with Axes?\b', r'\bAxe\b', 'Axe'), (r'with Flails?\b', r'\bFlail\b', 'Flail'), (r'with Daggers?\b', r'\bDagger\b', 'Dagger'), (r'with Quarterstaves\b', r'\bQuarterstaff\b', 'Quarterstaff'),
    (r'\bHeralds?\b', r'\bHerald\b', 'Herald'), (r'\bMark(?:s|ed)?\b', r'\bMark\b', 'Mark'), (r'\bBanner', r'\bBanner', 'Banner'), (r'\bParr(?:y|ied)', r'\bParr(?:y|ied)', 'Parry'), (r'\bChannelling', r'\bChannelling', 'Channelling'), (r'\bCompanion', r'\bCompanion', 'Companion'), (r'\bMelee (?:Damage|Hit|Attack|Strike)', r'\bMelee\b', 'Melee'), (r'\bEquipped Shield|\bActive Block', r'(?<!Energy )\bShield\b|\bBuckler\b', 'Shield'))]
WEAPON_WORDS = {'Bow', 'Crossbow', 'Mace', 'Spear', 'Sword', 'Axe', 'Flail', 'Dagger', 'Quarterstaff'}
NUMBER = re.compile(r'\(-?[\d.]+--?[\d.]+\)|-?\d+(?:\.\d+)?')
NAMES = {'spells': 'Spell', 'attacks': 'Attack'}


def shape(line):
    return re.sub(r'\s+', ' ', re.sub(r'[+-]?\(?-?[\d.]+(?:--?[\d.]+)?\)?', '#', line)).strip().casefold()


def values(line):
    """Satırdaki sayıların ortası: "(41-45)%" -> [43.0]."""
    out = []
    for part in NUMBER.findall(line):
        ends = re.match(r'\((-?[\d.]+)-(-?[\d.]+)\)', part)
        out.append((float(ends.group(1)) + float(ends.group(2))) / 2 if ends else float(part))
    return out


def amount(line):
    nums = values(line)
    return sum(nums) / len(nums) * (-1 if re.search(r'\b(?:reduced|less)\b', line) else 1) if nums else 0


def resists(lines):
    """{'fire': toplam, ...}: "+X% to Fire and Cold Resistances", "all Elemental Resistances". Azami direnç ve müttefik satırları girmez."""
    out = dict.fromkeys(ELEMENTS, 0)
    for line in lines:
        found = re.match(r'^([+-]?\(?-?[\d.]+(?:--?[\d.]+)?\)?)% to (all Elemental|[\w, ]+?) Resistances?$', line)
        if found:
            for el in ELEMENTS[:3] if 'all Elemental' in found.group(2) else [e for e in ELEMENTS if re.search(rf'\b{e}\b', found.group(2), re.I)]:
                out[el] += values(line)[0]
    return out


class Advisor:
    def __init__(self, bench, explorer, items, craft=None, tr=None, answer=None, prepare=None):
        """tr(satır) = hazır Türkçe; answer(istek) = Atölye'nin değerlendirmesi (önbellekli); prepare(istek) = içe aktarılmış build'in temizlenmiş hali."""
        self.b, self.d, self.ix, self.x = bench, bench.d, bench.ix, explorer
        self.kept = {}
        self.tr, self.answer, self.prepare = tr or self.ix.turkish, answer or bench.analyse, prepare or (lambda r: r)
        self.slots, self.limits, self.corrupt = items.get('slots') or {}, items.get('limits') or {}, items.get('corrupt') or {}
        self.bars = items.get('bars') or {}                   # kısıtlayan satır -> ticaret kodları (tools/build_items.py)
        self.where, self.known = {}, {}                       # satır kalıbı -> onu taşıyabilen yuvalar; -> nereden geldiği
        for key, slot in self.slots.items():
            for mod in slot['mods']:
                for tier in mod['tiers']:
                    for line in (tier['text'], *tier.get('more', ())):
                        self.where.setdefault(shape(line), set()).add(key)
                        for part in line.split('\n'):
                            self.known.setdefault(shape(part), 'mod')
        for rows in self.corrupt.values():
            for row in rows:
                for line in row['lines']:
                    self.known.setdefault(shape(line), 'corrupt')
        for base in self.d.bases.values():
            for line in base['lines']:
                self.known.setdefault(shape(line), 'implicit')
        self.crafts = {}                                      # yuva -> [(ad, grup, satır, seviye)]: rün ve essence'lar
        for thing in (craft or {}).get('items') or []:
            for part in thing.get('details') or []:
                for line in part['lines']:
                    self.known.setdefault(shape(line), 'rune' if thing['group'] == 'augment' else 'craft')
                if thing['group'] == 'augment':
                    for key in self.slots:
                        if set(part['slots']) & self.craft_names(key):
                            self.crafts.setdefault(key, []).append((thing['name'], part['lines'], thing.get('level') or 0, thing.get('img') or ''))
        for unique in self.d.uniques.values():
            for line in unique['lines']:
                self.known.setdefault(shape(line), 'unique')
        self.by_slot = {}
        for unique in self.d.uniques.values():
            self.by_slot.setdefault(unique['slot'], []).append(unique)

    @staticmethod
    def craft_names(key):
        if key in CRAFT_SLOTS:
            return CRAFT_SLOTS[key]
        kind = SLOT_TYPE.get(key, '')
        two = discovery.WEAPONS[kind][2] == 2 if kind in discovery.WEAPONS else None
        return {kind, 'Weapon', 'Martial Weapon', 'Two Hand Weapon' if two else 'One Hand Weapon', kind.split()[-1]} if two is not None else set()

    # ---------- build'in okunması ----------
    def recent(self, name, request, make):
        """Aynı build'i art arda soran işler için son sekiz cevap. Dönen sözlük ortaktır, DEĞİŞTİRİLMEZ."""
        key, kept = json.dumps(request, sort_keys=True), self.kept.get(name) or {}
        found = kept.get(key)
        if found is None:
            found = make(request)
        self.kept[name] = {**dict([x for x in kept.items() if x[0] != key][-7:]), key: found}
        return found

    def outline(self, work):
        """Build'in öneri listeleri kurulmamış değerlendirmesi (kıyas build'leri, Keystone danışmanı). work: prepare'den geçmiş istek."""
        return self.recent('plain', {k: v for k, v in work.items() if k != 'brief'}, lambda r: self.b.analyse(r, ideas=False))

    def ready(self, base):
        return self.recent('work', base, self.prepare) if base.get('full') else base

    def look(self, request, empty='', item=None, report=None):
        """Build bağlamı. empty: bu yuva boşken (yerine item konarak) okunur; böylece öneri, değişecek eşyanın kendisine dayanmaz."""
        lang = 'en' if request.get('lang') == 'en' else 'tr'
        base = {k: v for k, v in request.items() if k not in ('op', 'slot', 'item', 'gear', 'ilvl', 'kind', 'base', '_held')}         # _held yalnız hasar okumasını etkiler; değerlendirme önbellekten gelir
        work = self.ready(base)
        report = report or (self.outline(work) if base.get('brief') else self.answer(base))
        load0 = work.get('loadout') if isinstance(work.get('loadout'), dict) else {}
        was = None
        if empty:
            load1 = {k: v for k, v in load0.items() if k != 'items'}
            rows = [r for r in load0.get('items') or [] if isinstance(r, dict)]
            if empty in HANDS:
                was = load0.get(empty)
                load1.pop(empty, None)
                if item:
                    load1[empty] = item
            else:
                was = next((r for r in rows if r.get('part') == empty), None)
                rows = [r for r in rows if r is not was]
                if item:
                    rows.append({**item, 'slot': WORN.get(empty, empty), 'part': empty})
            work = {**work, 'loadout': {**load1, 'items': rows}}
        load, char, ids, picks, skills, given = self.b.setup(work, lang)
        main = self.ix.sources.get(report.get('main') or '')
        everyone = [p['s'] for p in picks + given]
        main = next((s for s in everyone if main and s['id'] == main['id']), main)
        if not main:                                             # ana skill'i takılı eşya kapatmışsa öneriler yine ona göre aranır (o eşyanın yerine)
            lead = self.b.gate.lead({'load': load, 'picks': picks, 'given': given, 'main': None})
            main = lead['s'] if lead and any(lead is p for p in picks + given) else None
        crew = [s for s in everyone if not main or s['id'] != main['id']]
        raw = request.get('char') if isinstance(request.get('char'), dict) else {}
        for key in ('life', 'es', *ELEMENTS):
            if isinstance(raw.get(key), (int, float)) and abs(raw[key]) < 1e6:
                char[key] = int(raw[key])
        old = self.d.item(was) if was else None
        prefs = request.get('gear') if isinstance(request.get('gear'), dict) else {}
        c = {'lang': lang, 't': (lambda tr, en: en if lang == 'en' else tr), 'load': load, 'char': char, 'picks': picks, 'given': given, 'main': main, 'crew': crew, 'report': report, 'was': old, 'slot': empty,
             'goal': prefs.get('goal') if prefs.get('goal') in GOALS else 'balanced', 'asked': prefs.get('goal') in GOALS, 'style': prefs.get('defence') if prefs.get('defence') in STYLES or prefs.get('defence') == 'own' else '',
             'locks': [s for s in prefs.get('locks') or [] if s in SLOT_NAME], 'ban': {str(n) for n in prefs.get('ban') or []}, 'targets': prefs.get('res') if isinstance(prefs.get('res'), dict) else {}}
        c['damage'] = self.d.damage(main, load, char) if main and main['type'] in ('Attack', 'Spell') else {'types': [], 'effects': [], 'hits': False}
        c['own'] = self.d.context(load, char, ([main] if main else []) + crew, lang, self.b.socket_lines(picks))
        c['lines'] = self.d.lines(load)
        c['pools'] = self.d.scaling(load)
        c['laws'] = self.d.laws(load)
        c['flows'] = self.d.flows(load)
        c['handed'] = self.d.handed(load)
        c['text'] = '\n'.join([line for _, line in c['lines']] + [line for s in ([main] if main else []) + crew for line in s['text']] + [' '.join([*s['tags'], s['weapon'] or '']) for s in ([main] if main else []) + crew] + [i['type'] for i in (load['main'], load['off'], load['main2'], load['off2']) if i] + [line for _, line in self.b.socket_lines(picks)])
        c['need'] = self.needs(c)
        c['res'] = self.resistance(c)
        c['guards'], c['guard_from'] = self.guards(c)
        c['memo'] = {}
        c['nature'] = self.nature(c)
        return c

    def nature(self, c):
        """Ana skill'in doğası (bölüm 5): her özellik verideki etiketten, skill türünden ya da kendi metninden."""
        s = c['main']
        if not s:
            return {}
        gem, tags, text = self.d.gems[s['gem']], set(s['tags']), '\n'.join(s['text'])
        info = [row for e in gem['effects'] for row in e['info'].values()]
        blocked = [line for _, line in self.b.socket_lines([p for p in c['picks'] if p['s']['id'] == s['id']])] + s['text'] + [line for _, line in c['lines']]
        nocrit = next((line for line in blocked if re.search(r'(?:cannot deal|never deal|Cannot) Critical(?:ly)? Hit', line, re.I) or (linerules.limit(line) or {}).get('area') == 'crit'), '')
        return {'attack': s['type'] == 'Attack', 'spell': s['type'] == 'Spell', 'minion': 'Minion' in tags or 'Companion' in tags or s.get('who') == 'minion', 'totem': 'Totem' in tags, 'melee': 'Melee' in tags, 'projectile': 'Projectile' in tags,
                'area': 'AoE' in tags, 'strike': 'Strike' in tags, 'slam': 'Slam' in tags, 'hits': bool(c['damage'].get('hits')), 'dot': bool(re.search(r'[Dd]amage per second|Damage over Time', text)) or not c['damage'].get('hits'),
                'crit': not nocrit, 'nocrit': nocrit, 'triggered': s['use'] == 'triggered', 'cooldown': s.get('cooldown') or 0, 'ails': bool(re.search(r'\bPoison|\bBleed|\bIgnite', text)), 'mana': any(row.get('costMana') for row in info), 'levels': len(gem['effects'][0]['levels']) > 1,
                'weapon': self.d.uses_weapon(s) and 'Minion' not in tags, 'words': tags | {s['type']} | set(re.split(r', | & | or ', s['weapon'] or ''))}

    def needs(self, c):
        """{'str': {need, have, short, who}, ..., 'spirit', 'level'}: karakterdeki sayı girilmediyse have None kalır. Boşaltılan yuvanın eşyası sayıdan düşülür."""
        char, was, now = dict(c['char']), c['was'], self.b.gate.have(c, c['slot'])
        out = {}
        for key, _ in ATTRS:
            if key in char:
                char[key] = now[key]
        rows = self.b.attributes(c['load'], char, c['picks'], self.d.gear.check(c['load'], char, c['lang']))
        for key, word in ATTRS:
            row = rows.get(key) or {'need': 0, 'have': char.get(key), 'who': ''}
            out[key] = {**row, 'name': word, 'have': char.get(key), 'short': max(0, row['need'] - char[key]) if key in char else None if row['need'] else 0}
        need, have, _ = self.b.spirit(c['load'], c['char'], c['picks'], c['given'])
        if have is not None and was:
            have -= round(sum(values(line)[0] for line in was['lines'] if re.search(r'^\+\S+ to Spirit$', line)))
        out['spirit'] = {'name': 'Spirit', 'need': need, 'have': have, 'who': '', 'short': max(0, need - have) if have is not None else None if need else 0}
        return out

    def resistance(self, c):
        """{'fire': {target, have, from, short}}: karakter ekranındaki değer yazıldıysa ondan ('char'), yoksa yalnız eşya ve pasif satırlarından ('gear'; bölüm cezası bilinmez)."""
        gear, was, out = resists([line for _, line in c['lines']]), resists(c['was']['lines'] if c['was'] else []), {}
        for el in ELEMENTS:
            target = c['targets'].get(el)
            target = int(target) if isinstance(target, (int, float)) and 0 <= target <= 90 else RES_TARGET
            known = el in c['char']
            have = round(c['char'][el] - was[el]) if known else round(gear[el])
            free = self.d.outlawed(f'+1% to {el.title()} Resistance', 'resist', c['laws'])                  # o hasara bağışıksan direncinin eksiği yoktur
            out[el] = {'name': el.title(), 'target': target, 'have': have, 'from': 'char' if known else 'gear', 'short': 0 if free else max(0, target - have), 'immune': free[0] if free else ''}
        return out

    def guards(self, c):
        """Build'in savunma türleri: kullanıcının seçimi, yoksa takılı zırhların tabanı, yoksa bilinmiyor."""
        if c['style'] in STYLES:
            return STYLES[c['style']], 'asked'
        found = {k for i in c['load']['items'] + [c['load']['off']] if i for k, key in (('armour', 'Armour'), ('evasion', 'Evasion'), ('es', 'EnergyShield')) if (i.get('values') or {}).get(key)}
        found |= {'es'} if any(pool == 'Life' and re.search(r'maximum Life is 1\b', law) for _, law in c['laws'] for pool in ['Life']) else set()
        return (found, 'worn') if found else (set(), '')

    def shift(self, request, c, slot='', item=None):
        """Alınmış Keystone'lar bir satırın önemini değiştirdi mi: (satır, yuva, yerel) -> {was, by, text} ya da None. Aynı hüküm (judge) Keystone'suz build'de yeniden sorulur; ayrı kural yoktur."""
        nodes = self.d.tree.get('nodes') or {}
        taken = [str(x) for x in request.get('nodes') or []]
        stones = [i for i in dict.fromkeys(taken) if (nodes.get(i) or {}).get('t') == 'keystone']
        if not stones:
            return lambda line, key, local=False: None
        seen, n, t = {}, 1 if c['lang'] == 'en' else 0, c['t']
        def bare(*gone):
            if gone not in seen:
                seen[gone] = self.look({**request, 'brief': True, 'nodes': [i for i in taken if i not in gone]}, slot, item)
            return seen[gone]
        def moved(line, key, local=False):
            now, was = self.judge(line, c, key, local)['cls'], self.judge(line, bare(*stones), key, local)['cls']
            if now == was:
                return None
            by = [i for i in stones if len(stones) == 1 or self.judge(line, bare(i), key, local)['cls'] != now] or stones
            names = ', '.join(nodes[i]['n'] for i in by)
            up = CLASSES.index(now) < CLASSES.index(was) if now in CLASSES and was in CLASSES else was == 'clash'
            return {'was': was, 'by': [nodes[i]['n'] for i in by], 'up': up, 'text': t(f'{names} yüzünden {"önemi arttı" if up else "önemi düştü"}: {CLASS_NAME[was][0]} → {CLASS_NAME[now][0]}.', f'{names} {"raises" if up else "lowers"} its importance: {CLASS_NAME[was][1]} → {CLASS_NAME[now][1]}.')}
        return moved

    def closed(self, line, c):
        """Eşyanın verdiği skill bu build'de kapalı mı: neden ya da ''. (Örnek: Spirit ayıran skill, Spirit'in yokken.)"""
        found = re.match(r'^Grants Skill: (?:Level \([\d-]+\) |Level \d+ )?(.+)$', line)
        s = found and next((x for x in self.ix.sources.values() if x['kind'] == 'skill' and x['name'] == found.group(1)), None)
        by = s and next(((name, law) for name, law in c['lines'] if linerules.shuts(law, s, True)), None)
        return c['t'](f'Verdiği {s["name"]} kullanılamaz: {by[0]} ("{by[1]}").', f'The {s["name"]} it grants cannot be used: {by[0]} ("{by[1]}").') if by else ''

    # ---------- tek satırın sınıfı ----------
    def judge(self, line, c, key='', local=False):
        """Satır -> {cls, trust, kind, why, affects, needs}. key: items.json yuvası (yerel modlar için)."""
        memo = (line, key, local)
        if memo not in c['memo']:
            row, when = self._judge(line, c, key, local), linerules.clause(line)
            if when and row['cls'] in ('high', 'useful') and row['kind'] != 'need':          # "if you've ... Recently": build bunu garanti edemez, kesin uyum yazılmaz
                c['memo'][memo] = {**row, 'cls': 'useful', 'trust': 'cond', 'why': row['why'] + c['t'](f' Yalnız koşulu sağlandığında işler: "{when}".', f' Works only while its condition holds: "{when}".')}
            else:
                c['memo'][memo] = self._goal(row, c)
        return c['memo'][memo]

    def _goal(self, row, c):
        """Kullanıcının hedefi yalnız "faydalı"yı bir basamak yükseltir; şartları ve çelişkileri değiştirmez."""
        if row['cls'] == 'useful' and row['kind'] in LIFTS.get(c['goal'], ()):
            say = {'damage': ('daha fazla hasar', 'more damage'), 'tough': ('daha fazla dayanıklılık', 'more toughness'), 'fast': ('hızlı harita temizleme', 'fast map clearing'), 'boss': ('boss savaşları', 'boss fights')}[c['goal']]
            return {**row, 'cls': 'high', 'why': row['why'] + c['t'](f' Seçtiğin hedef ({say[0]}) bunu öne aldı.', f' Your goal ({say[1]}) moves it up.')}
        return row

    def _judge(self, line, c, key, local):
        t, n = c['t'], c['nature']
        out = lambda cls, trust, kind, why, affects=(), needs=(): {'cls': cls, 'trust': trust, 'kind': kind, 'why': why, 'affects': [a for a in affects if a], 'needs': list(needs)}
        aim, main = linerules.purpose(line), c['main'] and c['main']['name']
        law = self.d.outlawed(line, aim, c['laws'])
        if law:
            return out('none', 'text', 'defence', t(f'{law[0]} yüzünden boşa gider: "{law[1]}".', f'Wasted because of {law[0]}: "{law[1]}".'), [law[0]])
        if key == 'amulet' and c['handed'] and not linerules.OTHERS.match(line):
            helpers = [s['name'] for s in ([c['main']] if main else []) + c['crew'] if {'Minion', 'Companion'} & {*s['tags'], s['type']}]
            said = f' {c["handed"][0]}: "{c["handed"][1]}".'
            if not helpers or re.search(r'Attribute|Strength|Dexterity|Intelligence|\bMana\b|Spirit|Rarity|Flask|Charm', line):
                return out('none', 'text', 'other', t('Kolyenin satırları sana değil minion\'larına gider; bu satır onlara yaramaz.', 'The lines of your amulet go to your minions, not to you; this one does nothing for them.') + said, [c['handed'][0]])
            return out('useful', 'cond', 'offence', t(f'Sana değil minion\'larına işler: {", ".join(helpers[:3])}.', f'It works for your minions, not for you: {", ".join(helpers[:3])}.') + said, helpers[:3])
        for step in (self._requirement, self._resist, self._flow, self._guard, self._pool):
            row = step(line, aim, c, out)
            if row:
                return row
        if re.search(r'Rarity|Light Radius|Items found', line):
            return out('none', 'text', 'other', t('Hasara ya da savunmaya etkisi yok; yalnız ganimet ya da görüş.', 'No effect on damage or defence; only loot or sight.'))
        if re.search(r'Movement Speed', line) and not linerules.drawback(line):
            return self._move(line, c, out)
        if key.startswith('f_') or aim == 'flask' or re.search(r'\bFlask\b|\bCharges? (?:per use|gained)|maximum Charges|Recover(?:y|ed)\b|when Used|Guard$|\bInstant', line) and key.startswith('f_'):
            return out('maybe', 'cond', 'resource', t('Flask ya da charm kullanırken işler; sürekli açık bir güç değildir.', 'Works while you use a flask or charm; it is not always on.'), ['Flask'])
        if not main:
            return out('maybe', 'open', 'offence', t('Ana skill seçilmeden bu satırın işe yarayıp yaramadığı söylenemez.', 'Without a main skill we cannot say whether this line does anything.'))
        return self._offence(line, aim, c, key, local, out)

    @staticmethod
    def _move(line, c, out):
        """Hareket hızı: her hedefte yüksek öncelik, nedeni hedefe göre. Hızı sabitleyen ya da yasaklayan bir kural varsa boşa gider."""
        t = c['t']
        stop = next(((name, said) for name, said in c['lines'] if re.search(r'Movement Speed (?:is |cannot |can\'t )|[Cc]annot (?:move\b|modify Movement)|[Mm]odifiers to Movement Speed (?:do not|instead)', said)), None)
        if stop:
            return out('none', 'text', 'move', t(f'{stop[0]} yüzünden boşa gider: "{stop[1]}".', f'Wasted because of {stop[0]}: "{stop[1]}".'), [stop[0]])
        if not re.search(r'^\S+ increased Movement Speed', line):
            return out('maybe', 'cond', 'move', t('Hareketle ilgili dar bir etki; düz hareket hızı değildir.', 'A narrow movement effect; it is not plain movement speed.'))
        why = {'fast': t('Seçtiğin hedef hızlı harita temizleme: hareket hızı bunun ilk satırıdır.', 'Your goal is fast map clearing: movement speed is the first line for it.'),
               'tough': t('Dayanıklılık için de önemlidir: saldırının dışına çıkmanı ve güvenli yerde durmanı kolaylaştırır. Savunma satırlarının yerine geçmez.', 'It matters for toughness too: you step out of attacks and stay in safe spots. It does not replace defence lines.'),
               'boss': t('Boss saldırılarının dışına çıkmanı kolaylaştırır; hasarı değiştirmez.', 'It helps you step out of boss attacks; it does not change damage.')}.get(c['goal'], t('Konum almanı, saldırıdan kaçmanı ve haritada ilerlemeni hızlandırır; hasarı değiştirmez.', 'You position, dodge and cross the map faster; it does not change damage.'))
        return out('high', 'text', 'move', why, [t('Hareket', 'Movement')])

    def _requirement(self, line, aim, c, out):
        t = c['t']
        if re.search(r'reduced Attribute Requirements', line):
            miss = [r for k, _ in ATTRS if (r := c['need'][k])['short']]
            return out('maybe', 'rule', 'need', t(f'Yalnız bu eşyanın kendi şartını düşürür. Eksiğin: {miss[0]["short"]} {miss[0]["name"]}.', f'Only lowers the requirement of this item. You are short of {miss[0]["short"]} {miss[0]["name"]}.')) if miss else out('none', 'rule', 'need', t('Karşılanmamış bir nitelik şartı bilinmiyor.', 'No unmet attribute requirement is known.'))
        words = [k for k, word in ATTRS if re.search(rf'^\+\S+ to (?:[\w ,]*\b)?{word}\b', line) or re.search(r'^\+\S+ to all Attributes', line)]
        if words:
            rows = [c['need'][k] for k in words]
            miss, blind = [r for r in rows if r['short']], [r for r in rows if r['short'] is None]
            if miss:
                r = max(miss, key=lambda r: r['short'])
                return out('must', 'rule', 'need', t(f'{r["name"]} eksiğin {r["short"]}: {r["who"]} {r["need"]} istiyor, bu yuvasız sende {r["have"]} var.', f'You are {r["short"]} {r["name"]} short: {r["who"]} needs {r["need"]}, you have {r["have"]} without this slot.'), [r['who']])
            feeds = next(((name, said) for name, said in c['lines'] for r in rows if re.search(rf'per [\d()-]+ (?:total )?(?:{r["name"]}|Attributes?)', said)), None)
            if feeds:
                return out('high', 'text', 'offence', t(f'{feeds[0]} bundan güç alıyor: "{feeds[1]}".', f'{feeds[0]} scales with it: "{feeds[1]}".'), [feeds[0]])
            if blind:
                r = blind[0]
                return out('maybe', 'cond', 'need', t(f'{r["who"]} {r["need"]} {r["name"]} istiyor; sende kaç olduğunu yazmadın.', f'{r["who"]} needs {r["need"]} {r["name"]}; you have not entered yours.'), [r['who']])
            return out('none', 'rule', 'need', t('Girdiğin eşya ve support\'ların nitelik şartı karşılanıyor; bu satıra ihtiyaç yok.', 'The attribute requirements of your items and supports are met; you do not need this line.'))
        if re.search(r'\bto Spirit$|increased Spirit$', line):
            r = c['need']['spirit']
            if r['short']:
                return out('must', 'rule', 'need', t(f'Seçtiğin skill\'ler {r["need"]} Spirit istiyor, bu yuvasız sende {r["have"]} var.', f'Your skills need {r["need"]} Spirit, you have {r["have"]} without this slot.'), ['Spirit'])
            return out('maybe', 'cond', 'need', t(f'Skill\'lerin {r["need"]} Spirit ayırıyor; sendeki toplamı yazmadın.', f'Your skills reserve {r["need"]} Spirit; you have not entered your total.'), ['Spirit']) if r['short'] is None else \
                out('none', 'rule', 'need', t('Spirit eksiğin yok; yalnız yeni bir kalıcı skill eklersen işe yarar.', 'You are not short of Spirit; only useful if you add another persistent skill.'))
        return None

    def _flow(self, line, aim, c, out):
        """Havuzu ya da geri kazanımı başka yere akıtan bir kural varsa satırın değeri gittiği yerdedir (Energy Shield -> Mana, Evasion -> Armour, Life yenilenmesi -> Energy Shield, bedel -> Life)."""
        t = c['t']
        if linerules.OTHERS.match(line) or linerules.drawback(line):
            return None
        name = {'armour': 'Armour', 'evasion': 'Evasion', 'es': 'Energy Shield', 'mana': 'Mana', 'life': 'Life', 'divinity': 'Divinity'}
        for giver, said, f in c['flows']:
            src, dst = name.get(f['from'], f['from']), name.get(f['to'], f['to'])
            quote = t(f' {giver}: "{said}".', f' {giver}: "{said}".')
            if f['how'] == 'pool' and re.search(rf'^\+\S+ to (?:maximum )?{src}(?: Rating)?$|increased (?:maximum )?(?:[\w ]+ and )?{src}(?: Rating)?(?: and [\w ]+)?$', line):
                fed = next(((n, x) for n, x, _, p in c['pools'] if p == dst), None)
                guard = f['to'] in ('armour', 'evasion', 'es', 'life') or any(g['how'] == 'before' and g['to'] == f['to'] for _, _, g in c['flows'])
                return out('high' if fed or guard else 'useful', 'text', 'offence' if fed else 'defence' if guard else 'resource', t(f'{src} sende {dst} olur; bu satır {dst} değerini büyütür.', f'Your {src} becomes {dst}; this line raises your {dst}.') + quote + (t(f' {fed[0]} de {dst} değerini hasara çeviriyor.', f' {fed[0]} also turns {dst} into damage.') if fed else ''), [giver, dst])
            if f['how'] == 'regen' and linerules.sustain(line, 'Life') == 'regen':
                return out('high' if 'es' in c['guards'] else 'maybe', 'text' if 'es' in c['guards'] else 'cond', 'defence', t('Life\'ın doluyken yenilenmenin fazlası Energy Shield\'ını doldurur.', 'While your Life is full, the extra regeneration refills your Energy Shield.') + quote, [giver, 'Energy Shield'])
            if f['how'] == 'cost' and f['to'] == 'life' and (how := linerules.sustain(line, 'Life')) not in ('', 'cost', 'flask', 'kill'):
                if how == 'leech' and not (c['nature'].get('attack') and c['nature'].get('hits')):      # leech'in sana işleyip işlemediğini _pool söyler
                    continue
                return out('high', 'text', 'resource', t('Skill\'lerini Life ile ödüyorsun; harcadığını geri kazandıran satır artık öncelikli.', 'You pay for skills with Life; lines that give it back come first now.') + quote, [giver, 'Life'])
        return None

    def _resist(self, line, aim, c, out):
        t = c['t']
        if aim not in ('resist', 'maxres') or not re.search(r'^\+', line):
            return None
        rows = [c['res'][el] for el in (ELEMENTS[:3] if re.search(r'all (?:Maximum )?Elemental', line) else [e for e in ELEMENTS if re.search(rf'\b{e}\b', line, re.I)])]
        if not rows:
            return None
        if aim == 'maxres':
            low = [r for r in rows if r['short']]
            return out('maybe', 'cond', 'defence', t(f'Üst sınırı yükseltir; önce {low[0]["name"]} Resistance hedefine ulaşmalısın ({low[0]["have"]}/{low[0]["target"]}).', f'Raises the cap; first reach your {low[0]["name"]} Resistance target ({low[0]["have"]}/{low[0]["target"]}).'), [r['name'] for r in low]) if low else \
                out('useful', 'rule', 'defence', t('Direncin hedefte; sınırı yükseltmek ancak üstünde fazlan varsa işe yarar.', 'Your resistance is on target; a higher cap only helps if you have a surplus.'), [r['name'] for r in rows])
        low, chaos = [r for r in rows if r['short']], rows[0]['name'] == 'Chaos'
        if values(line)[0] <= 0:
            return out('maybe', 'cond', 'defence', t('Değeri eksi de çıkabilir; ancak artı çıkan bir eşyada işe yarar.', 'It can also roll negative; only useful on an item where it is positive.'))
        if not low:
            return out('none', 'rule', 'defence', t(f'{", ".join(r["name"] for r in rows)} Resistance hedefin ({rows[0]["target"]}%) bu yuva olmadan da karşılanıyor.', f'Your {", ".join(r["name"] for r in rows)} Resistance target ({rows[0]["target"]}%) is met without this slot.'))
        firm = all(r['from'] == 'char' for r in low)
        said = ', '.join(f'{r["name"]} {r["have"]}% / {r["target"]}%' for r in low)
        why = t(f'Eksik direnç: {said}. ', f'Missing resistance: {said}. ') + (t('Karakter ekranında yazdığın değerden, bu yuvanın eşyası düşülerek hesaplandı.', 'From the value you entered, minus the item in this slot.') if firm else
              t('Yalnız eşya ve pasif satırların toplandı; bölüm ilerledikçe düşen direnç cezası dahil değil. Karakter ekranındaki değeri yazarsan kesinleşir.', 'Only item and passive lines are added up; the penalty that grows with the campaign is not included. Enter the value from your character screen to make this exact.'))
        return out('useful' if chaos else 'high', 'rule' if firm else 'cond', 'defence', why, [r['name'] + ' Resistance' for r in low])

    def _guard(self, line, aim, c, out):
        t = c['t']
        if linerules.OTHERS.match(line) or re.search(r'\bBreaks?\b|Broken Armour|\bEnemies with\b', line):
            return None
        if 'Equipped Shield' in line and not any(i and i['type'] in ('Shield', 'Buckler') for i in (c['load']['off'], c['load']['off2'])):
            return out('none', 'rule', 'defence', t('Takılı bir kalkanın yok.', 'You have no shield equipped.'))
        kinds = {k for k, p in GUARD_WORD if re.search(p, line)}
        name = {'armour': 'Armour', 'evasion': 'Evasion', 'es': 'Energy Shield', 'block': 'Block'}
        if re.search(r'Block chance', line):
            return out('high' if c['style'] == 'block' else 'useful', 'text', 'defence', t('Kalkanın bloklama şansını artırır.', 'Raises the block chance of your shield.') + ('' if c['style'] != 'block' else t(' Savunma tarzın Block.', ' Your defence style is Block.')), ['Block'])
        if kinds and re.search(r'^\+\S+ to|increased|applies to|equal to', line) and not linerules.drawback(line) and aim in ('es', 'evasion', 'armour', 'deflect', 'damage'):
            alone = next((law for law in c['laws'] if re.search(r'maximum Life is 1\b', law[1], re.I)), None)
            if alone and 'es' in kinds:                                                            # Life kalktı: seni ayakta tutan tek havuz bu
                return out('high', 'text', 'defence', t(f'{alone[0]} yüzünden Life\'ın 1: seni ayakta tutan havuz Energy Shield. "{alone[1]}".', f'{alone[0]} leaves you with 1 Life: Energy Shield is the pool that keeps you alive. "{alone[1]}".'), ['Energy Shield', alone[0]])
            if re.search(r'applies to|equal to|Recharge|^\S+ increased maximum', line):         # başka bir savunmanın üstüne biner
                has = kinds & c['guards']
                return out('useful', 'cond', 'defence', t(f'{name[sorted(has)[0]]} üstünden çalışır; o savunman ne kadar yüksekse o kadar iş görür.', f'It works on top of {name[sorted(has)[0]]}; the more you have, the more it does.'), [name[k] for k in sorted(has)]) if has else \
                    out('maybe' if not c['guards'] else 'none', 'cond', 'defence', t(f'{name[sorted(kinds)[0]]} olmadan etkisi yok; build\'inde {"görünmüyor" if c["guards"] else "savunma türü henüz belli değil"}.', f'It does nothing without {name[sorted(kinds)[0]]}; {"your build shows none" if c["guards"] else "your defence type is not known yet"}.'))
            if not c['guards']:
                return out('useful', 'cond', 'defence', t('Bu eşyanın kendi savunmasını artırır. Savunma tarzını seçmedin ve zırhından da belli değil; seçersen öncelik kesinleşir.', 'Raises the defence of this item. You have not chosen a defence style and your armour does not show one; choose it to settle the priority.'), [name[k] for k in sorted(kinds)])
            if kinds <= c['guards']:
                from_ = t('seçtiğin savunma tarzı', 'the defence style you chose') if c['guard_from'] == 'asked' else t('takılı zırhlarının türü', 'the kind of armour you wear')
                return out('high' if c['style'] in ('armour', 'evasion', 'es') else 'useful', 'rule', 'defence', t(f'{" + ".join(name[k] for k in sorted(kinds))}: {from_} ile aynı yönde.', f'{" + ".join(name[k] for k in sorted(kinds))}: in line with {from_}.'), [name[k] for k in sorted(kinds)])
            return out('none' if not kinds & c['guards'] else 'maybe', 'rule', 'defence', t(f'Savunman {" + ".join(name.get(k, k) for k in sorted(c["guards"]))}; bu satır {" + ".join(name[k] for k in sorted(kinds))} veriyor.', f'Your defence is {" + ".join(name.get(k, k) for k in sorted(c["guards"]))}; this line gives {" + ".join(name[k] for k in sorted(kinds))}.'))
        if re.search(r'\bon you\b|Stun Threshold|against you|Damage Reduction', line, re.I):
            say = next((self.x.useful(k, line, c['lang']) for k in self.x.shields(line)), '') or t('Sana verilen zararı ya da etkiyi azaltır.', 'Lowers damage or effects you receive.')
            return out('maybe' if re.search(r'\bon you\b', line, re.I) else 'useful', 'text', 'defence', say, [t('Savunma', 'Defence')])
        return None

    def _pool(self, line, aim, c, out):
        """Life ve Mana: havuz, geri kazanım. Yeterlik cevabı Atölye'nin kendi kontrolünden gelir."""
        t, n = c['t'], c['nature']
        if linerules.OTHERS.match(line) or re.match(r'^[A-Z]\w+s (?:have|deal|gain)\b', line) or not re.search(r'\bLife\b|\bMana\b', line) or re.search(r'\bFlask\b|when Used', line):
            return None
        pool = 'Life' if re.search(r'\bLife\b', line) and not re.search(r'\bas Mana\b', line) else 'Mana'
        fed = next(((name, said) for name, said, _, p in c['pools'] if p == pool), None)
        if re.search(rf'maximum {pool}$', line) and linerules.sway_up(line):
            if fed:
                return out('high', 'text', 'offence', t(f'Yalnız {pool} değil, hasar da artar. {fed[0]}: "{fed[1]}".', f'It raises damage too, not just {pool}. {fed[0]}: "{fed[1]}".'), [fed[0], *([c['main']['name']] if c['main'] else [])])
            if pool == 'Life':
                return out('useful' if c['goal'] == 'damage' else 'high', 'text', 'defence', t('Can havuzunu büyütür; her hasar türüne karşı işler.', 'A bigger life pool; it works against every damage type.'), ['Life'])
            before = next(((name, said) for name, said in c['lines'] if re.search(r'from Mana before Life', said)), None)
            if before:
                return out('high', 'text', 'defence', t(f'Hasarın bir kısmı Mana\'dan gidiyor. {before[0]}: "{before[1]}".', f'Part of the damage is taken from Mana. {before[0]}: "{before[1]}".'), [before[0]])
            return out('maybe', 'cond', 'resource', t('Mana\'dan hasar ya da savunma alan bir parçan yok. Skill\'lerini ödemeye yetmiyorsa işe yarar.', 'Nothing in your build turns Mana into damage or defence. Useful if you run out while casting.'), ['Mana']) if n.get('mana') or not c['main'] else \
                out('none', 'rule', 'resource', t('Ana skill\'inin Mana bedeli yazmıyor ve Mana\'yı kullanan bir parçan yok.', 'Your main skill states no Mana cost and nothing in your build uses Mana.'))
        how = linerules.sustain(line, pool) or ('hit' if re.match(r'^Grants \S+ \w+ per Enemy Hit', line) else '')
        if not how:
            return out('maybe', 'cond', 'resource', t(f'{pool} yenileyen başka bir satırını büyütür; tek başına yenilemez.', f'It boosts another source of {pool} recovery; alone it recovers nothing.'), [pool]) if re.search(r'^\S+ increased (?:amount of |Life |Mana )?(?:Life|Mana|Leech|Regeneration)', line) and re.search(r'Leech|Regeneration', line) else None
        if how == 'leech':
            if not n:
                return out('maybe', 'open', 'resource', t('Leech, vurduğun hasara bakar; ana skill seçilmedi.', 'Leech depends on the damage you hit with; no main skill is chosen.'))
            if not n['attack'] or not n['hits'] or 'Physical' in line and 'Physical' not in c['damage']['types']:
                return out('none', 'rule', 'resource', t(f'Physical Attack hasarından çalar; {c["main"]["name"]} son hasarı {"/".join(c["damage"]["types"]) or "bilinmiyor"} ({c["main"]["type"]}).', f'It leeches from Physical Attack damage; the final damage of {c["main"]["name"]} is {"/".join(c["damage"]["types"]) or "not known"} ({c["main"]["type"]}).'))
        check = next((r for r in c['report']['checks'] if r['key'] == pool.lower()), None)
        short = check and check['state'] in ('missing', 'conditional')
        if how == 'kill' and c['goal'] == 'boss':
            return out('none', 'text', 'resource', t('Yalnız düşman öldürünce işler; tek boss\'ta karşılığı yok.', 'Works only when you kill; nothing against a lone boss.'))
        base = t(f'{pool} geri kazandırır.', f'Recovers {pool}.') + (t(' Yalnız düşman öldürünce; tek boss\'ta durur.', ' Only on kill; it stops against a lone boss.') if how == 'kill' else '')
        return out('useful' if short and how != 'kill' else 'maybe', 'rule' if short else 'cond', 'resource', base + (t(f' Atölye bu build\'de {pool} yenilenmesini eksik ya da koşullu buluyor.', f' The workshop finds {pool} recovery missing or conditional in this build.') if short else ''), [pool])

    def _offence(self, line, aim, c, key, local, out):
        """Hasar ve skill satırları: önce kapsam (skill türü, silah, etiket), sonra ortak cevap (Explorer.assess)."""
        t, n, s = c['t'], c['nature'], c['main']
        kin = 'Attack' if n['attack'] else 'Spell'
        if linerules.OTHERS.match(line):
            word = linerules.OTHERS.match(line).group(0).split()[-1]
            mine = n['minion'] or n['totem'] and word.startswith('Totem')
            others = [x['name'] for x in c['crew'] if 'Minion' in x['tags'] or 'Companion' in x['tags']]
            return out('high', 'rule', 'offence', t(f'{s["name"]} hasarını minion\'ların veriyor; satır onlara işler.', f'Your minions deal the damage of {s["name"]}; the line applies to them.'), [s['name']]) if mine else \
                out('maybe', 'cond', 'offence', t(f'Ana skill\'ine değil, yardımcılarına işler: {", ".join(others[:3])}.', f'It applies to your helpers, not to your main skill: {", ".join(others[:3])}.'), others[:3]) if others else \
                out('none', 'rule', 'offence', t('Sana değil, minion, totem ya da müttefiklere işler; build\'inde öyle bir skill yok.', 'It affects minions, totems or allies, not you; your build has no such skill.'))
        level = re.search(r'to Level of all (.*?)\s?Skills', line)
        if level:
            words = level.group(1).split()
            miss = [w for w in words if w not in n['words']]
            if not miss:
                return out('high', 'rule', 'offence', t(f'{s["name"]} bu kapsama giriyor; gem seviyesi skill\'in kendi değerlerini yükseltir.', f'{s["name"]} is covered; gem level raises the values of the skill itself.'), [s['name']])
            other = [x['name'] for x in c['crew'] if all(w in {*x['tags'], x['type']} for w in words)]
            return out('maybe', 'cond', 'offence', t(f'Ana skill\'ine değil şunlara işler: {", ".join(other[:3])}.', f'Not your main skill, but: {", ".join(other[:3])}.'), other[:3]) if other else \
                out('none', 'text', 'offence', t(f'Yalnız {" ".join(words)} skill\'lerine işler; {s["name"]} öyle değil.', f'Only for {" ".join(words)} skills; {s["name"]} is not one.'))
        if n['minion']:
            return out('none', 'rule', 'offence', t(f'Senin vuruşuna işler; {s["name"]} hasarını minion\'ların veriyor.', f'It applies to your own hits; your minions deal the damage of {s["name"]}.'))
        state, said = linerules.outside(line, s, c['lang'])
        inside = linerules.within(line, s)
        if state == 'no':
            other = [x['name'] for x in c['crew'] if x['type'] in ('Attack', 'Spell') and 'Projectile count' not in inside['miss'] and inside['miss'] and linerules.fits(line, x['type'], x)]
            return out('maybe', 'cond', 'offence', said + t(f' {", ".join(other[:3])} öyle; ona işler.', f' {", ".join(other[:3])} is; it applies there.'), other[:3]) if other else out('none', 'rule', 'offence', said)
        if state == 'open':
            return out('maybe', 'open', 'offence', said)
        if local or re.search(r'\bthis Weapon\b', line):
            if not n['weapon']:
                return out('none', 'rule', 'offence', t(f'Yalnız bu silahla yapılan saldırıya işler; {s["name"]} silah hasarını kullanmıyor ({s["type"]}).', f'It only changes attacks with this weapon; {s["name"]} does not use weapon damage ({s["type"]}).'))
        for pattern, want, name in SCOPED:
            if pattern.search(line) and not want.search(c['text']):
                return out('none', 'rule', 'offence', t(f'Yalnız {name} ile işler; build\'inde {name} yok.', f'It only works with {name}; your build has none.'))
            if pattern.search(line) and (name in ('Projectile', 'Slam', 'Grenade', 'Trap', 'Melee') and not want.search('\n'.join([*s['tags'], *s['text']])) or name in WEAPON_WORDS and s['weapon'] and name not in s['weapon']):
                return out('maybe', 'cond', 'offence', t(f'{name} ister; ana skill\'in {s["name"]} öyle değil, başka bir skill\'inde işler.', f'It needs {name}; your main skill {s["name"]} is not one, another skill of yours is.'))
        bound = re.search(r'^([A-Z]\w+) Skills (?:deal|have|gain)|\bwith ([A-Z]\w+) Skills', line)
        word = bound and (bound.group(1) or bound.group(2))
        if word and word not in n['words'] and word not in inside['met'] and not re.search(rf'\b{word}', ' '.join([s['name'], *s['text']])):
            other = [x['name'] for x in c['crew'] if word in x['tags']]
            return out('maybe', 'cond', 'offence', t(f'Yalnız {word} skill\'lerine işler: {", ".join(other[:3])}.', f'Only for {word} skills: {", ".join(other[:3])}.'), other[:3]) if other else out('none', 'rule', 'offence', t(f'Yalnız {word} skill\'lerine işler; build\'inde öyle bir skill yok.', f'Only for {word} skills; your build has none.'))
        if re.search(r'\bAccuracy\b', line):
            return out('useful', 'text', 'offence', t('Attack\'ların isabet etmesini kolaylaştırır; vuruşu büyütmez.', 'Your Attacks hit more often; it does not make the hit bigger.'), [s['name']]) if n['attack'] else out('none', 'text', 'offence', t(f'Accuracy yalnız Attack içindir; {s["name"]} bir {s["type"]}.', f'Accuracy is only for Attacks; {s["name"]} is a {s["type"]}.'))
        if linerules.shuts(line, s, False):
            return out('clash', 'clash', 'offence', t(f'{s["name"]} kullanılamaz: "{line}".', f'{s["name"]} cannot be used: "{line}".'), [s['name']])
        if re.search(r'Projectile Speed|Bolt Speed|Arrow Speed', line):
            return out('useful', 'text', 'area', t('Mermi daha hızlı gider ve daha uzağa ulaşır; vuruşu büyütmez.', 'Projectiles travel faster and farther; the hit does not grow.'), [s['name']])
        if re.search(r'^\S+ increased (?:Crossbow )?Reload [Ss]peed$', line) and 'Ammunition' in s['tags']:
            return out('useful', 'text', 'offence', t(f'{s["name"]} mermi doldurur; daha hızlı doldurursun. Vuruşu büyütmez.', f'{s["name"]} loads bolts; you reload faster. The hit does not grow.'), [s['name']])
        if aim == 'trigger':
            needs = linerules.unmet(line, c['own'])
            return out('maybe', 'cond', 'offence', t('Koşulu gerçekleşince kendi etkisini başlatır; ne kadar katkı verdiği metinden söylenemez.', 'It starts its own effect when its condition happens; the text does not say how much it adds.') + (t(f' Önce şu gerekir: {", ".join(needs)}.', f' It first needs: {", ".join(needs)}.') if needs else ''), [], needs)
        if re.search(r'^\S+ (?:reduced|less) (?:Cooldown Recovery|Projectile Speed|Attack Speed|Cast Speed|Skill Speed|Damage|Area of Effect)', line):
            return out('none', 'text', 'offence', t('Bir bedel: bu değeri düşürür.', 'A price you pay: it lowers this value.'))
        if re.search(r'^\S+ increased Cooldown Recovery Rate$', line):
            return out('high' if n['cooldown'] else 'none', 'rule', 'offence', t(f'{s["name"]} {n["cooldown"]} saniye bekleme süreli; daha sık kullanırsın.', f'{s["name"]} has a cooldown of {n["cooldown"]} seconds; you use it more often.') if n['cooldown'] else t(f'{s["name"]} için bekleme süresi yazmıyor.', f'{s["name"]} states no cooldown.'), [s['name']] if n['cooldown'] else [])
        if 'Damaging Ailments' in line:
            mine = [name for key_, name in (('poison', 'Poison'), ('bleed', 'Bleeding'), ('ignite', 'Ignite')) if key_ in c['own']['events']]
            return out('high' if n['ails'] else 'useful', 'rule', 'offence', t(f'Damaging Ailment = Ignite, Bleeding, Poison. Build\'in {", ".join(mine)} oluşturuyor.', f'Damaging Ailments are Ignite, Bleeding and Poison. Your build applies {", ".join(mine)}.'), mine) if mine else out('none', 'rule', 'offence', t('Build\'in Ignite, Bleeding ya da Poison oluşturmuyor.', 'Your build applies no Ignite, Bleeding or Poison.'))
        if re.search(r'(?<!Elemental )Ailments? (?:you inflict|on Enemies)|inflict Ailments', line):
            mine = [e['name'] for e in c['damage']['effects'] if e['ok']]
            return out('useful', 'rule', 'offence', t(f'Build\'in şu ailment\'ları oluşturabiliyor: {", ".join(mine)}.', f'Your build can apply these ailments: {", ".join(mine)}.'), mine) if mine else out('none', 'rule', 'offence', t('Build\'in bir ailment oluşturmuyor.', 'Your build applies no ailment.'))
        if aim == 'crit' and n['nocrit']:
            return out('none', 'text', 'offence', t(f'Kritik vuramıyorsun: "{n["nocrit"]}".', f'You cannot deal critical hits: "{n["nocrit"]}".'))
        if not n['hits'] and (aim in ('crit', 'added') or re.search(r'\bHits?\b|Penetrat', line)):
            return out('none', 'rule', 'offence', t(f'Hit\'e işler; {s["name"]} Hit yapmıyor, zamanla hasar veriyor.', f'It applies to Hits; {s["name"]} does not Hit, it deals damage over time.'))
        if 'around' not in c:                                     # her satırda aynı: bağlam başına bir kez kurulur
            c['around'] = self.d.context(c['load'], c['char'], [s, *c['crew']], c['lang'])
            c['used'] = {f['event'] for x in [s, *c['crew']] for f in x['facts'] if conditions.breaks(f)} | {f['event'] for f in self.ix.reads([y for _, y in c['lines']]) if f['rel'] in ('consumes', 'requires', 'triggers_on')}
        row, used = self.x.assess(line, s, c['load'], c['char'], c['crew'], lang=c['lang'], own=c['around']), c['used']
        hard = [x for x in row['conflicts'] if x['sure'] and (x['how'] != 'converted' or x['key'] in used)]      # dönüşümle kaybolan ailment ancak onu kullanan bir parça varsa çelişkidir
        if hard and row['helps'] != 'direct':
            x = hard[0]
            return out('clash', 'clash', 'offence', t(f'Build\'inin kullandığı {x["event"]} mekaniğini bozar.', f'It breaks {x["event"]}, which your build uses.'), [x['event']])
        if hard:
            return out('clash', 'clash', 'offence', t(f'{row["why"]} Ama {hard[0]["event"]} gider.', f'{row["why"]} But you lose {hard[0]["event"]}.'), [hard[0]['event']])
        if (linerules.converts(line) or {}).get('kind') == 'damage' and row['damage'] and row['helps'] == 'direct':      # tür değiştirmek kendi başına artış değildir: eski türü büyüten satırlar dönüşen kısma işlemez
            return out('maybe', 'cond', 'offence', row['why'] + t(' Bu bir artış değil: eski türü artıran satırların dönüşen kısma işlemez; ancak eşyaların yeni türü büyütüyorsa kazandırır.', ' This is not an increase: lines that raise the old type do not apply to the converted part; it pays off only if your gear raises the new type.'), [s['name']])
        if row['helps'] == 'waits':
            return out('maybe', 'cond', 'offence', row['why'], [s['name']], row['needs'])
        if inside['met'] and row['helps'] in ('unknown', 'no') and row['aim'] not in ('damage', 'added', 'gain', 'penetration') and not row['toll'] and not row['needs']:
            word = ', '.join(inside['met'])
            return out('useful', 'rule', 'offence', t(f'{s["name"]} oyun verisinde {word} türünde; satırın istediği bu. Ne kadar etkilediği metinden söylenemez.', f'The game data lists {s["name"]} as {word}, which is what the line asks for. The text does not say how much it changes.'), [s['name']])
        mate = next((name for pattern, want, name in SCOPED if pattern.search(line) and want.search('\n'.join([*s['tags'], *s['text']])) and (name != 'Warcry' or 'Warcry' in s['tags'])), '')
        if mate and (row['helps'] == 'unknown' or row['helps'] == 'no' and row['aim'] not in ('damage', 'added', 'gain', 'penetration') and not row['toll'] and mate in ('Projectile', 'Bolt', 'Fissure', 'Slam')):
            return out('useful', 'cond', 'offence', t(f'{s["name"]} {mate} kullanıyor; satır ona işler. Ne kadar etkilediği metinden söylenemez.', f'{s["name"]} uses {mate}; the line applies to it. The text does not say how much it changes.'), [s['name']])
        if row['helps'] == 'unknown':
            return out('maybe', 'open', 'offence', row['why'])
        if row['helps'] == 'no':
            also = next((x['name'] for x in c['crew'] if x['type'] in ('Attack', 'Spell') and x['type'] != s['type'] and self.x.assess(line, x, c['load'], c['char'], (), lang=c['lang'])['helps'] == 'direct'), '') if aim in ('damage', 'speed', 'crit', 'gain') else ''
            return out('maybe', 'cond', 'offence', t(f'{s["name"]} için işe yaramaz ama {also} skill\'ine işler.', f'It does nothing for {s["name"]}, but it applies to {also}.'), [also]) if also else out('none', 'rule', 'offence', row['why'])
        if row['helps'] == 'indirect':
            event = row['why']
            seeks = [f['event'] for f in self.ix.reads([line]) if f['event'] in c['own']['events']]
            spend = [x['name'] for x in [s, *c['crew']] for f in x['facts'] if f['event'] in seeks and f['rel'] in ('consumes', 'requires', 'triggers_on', 'benefits')]
            return out('high' if spend else 'useful', 'rule', 'offence', event + (t(f' {spend[0]} bunu kullanıyor.', f' {spend[0]} uses it.') if spend else ''), list(dict.fromkeys([s['name'], *spend]))[:3])
        if aim == 'crit':
            spent = next((name for name, said in [*c['lines'], *self.b.socket_lines(c['picks'])] if re.search(r'Critical (?:Hit Chance|Damage Bonus)', said) and linerules.sway_up(said) and 'against you' not in said), '')
            return out('high' if spent else 'useful', 'rule', 'offence', t(f'{s["name"]} kritik vurabilir.', f'{s["name"]} can deal critical hits.') + (t(f' Zaten kritiğe yatırım var ({spent}).', f' You already invest in critical hits ({spent}).') if spent else t(' Başka kritik yatırımın görünmüyor; tek başına etkisi sınırlı.', ' No other critical investment is visible; alone it does little.')), [s['name']])
        if aim == 'speed':
            slow = n['cooldown'] or n['triggered']
            return out('useful' if slow else 'high', 'rule', 'offence', t(f'{s["name"]} bir {s["type"]}; hız ona işler.', f'{s["name"]} is {"an Attack" if n["attack"] else "a Spell"}; the speed applies.') + ((t(' Ama bekleme süresi ya da tetiklenmesi kullanım sayısını sınırlar.', ' But its cooldown or trigger limits how often you use it.')) if slow else ''), [s['name']])
        if local:
            kinds = [k for k in discovery.DAMAGE if re.search(rf'\b{k}\b', line)]
            final = c['damage']['types']
            straight = 'Physical' in kinds or bool(set(kinds) & set(final)) or not kinds
            return out('high' if straight else 'useful', 'rule', 'offence', t(f'{s["name"]} silahının kendi hasarıyla vurur; bu satır onu büyütür.', f'{s["name"]} hits with the damage of your weapon; this line raises it.') + ('' if straight else t(f' Ama son hasarın {"/".join(final)}; {"/".join(kinds)} için ayrı artış gerekir.', f' But your final damage is {"/".join(final)}; {"/".join(kinds)} needs its own increases.')), [s['name']])
        if aim == 'added':
            kinds = {k for k in discovery.DAMAGE if re.search(rf'\b{k}\b', line)}
            becomes = kinds | {x for k in kinds for x in (c['damage'].get('moved') or {}).get(k, ())}
            if kinds and not becomes & set(c['damage']['types']):
                return out('useful', 'rule', 'offence', t(f'Vuruşa {"/".join(sorted(kinds))} ekler; ama son hasarın {"/".join(c["damage"]["types"])}, bu tür için ayrı artış gerekir.', f'Adds {"/".join(sorted(kinds))} to the hit; but your final damage is {"/".join(c["damage"]["types"])}, this type needs its own increases.'), [s['name']])
            if becomes - kinds:
                return out('high', 'rule', 'offence', t(f'Eklenen {"/".join(sorted(kinds))} bu build\'de {"/".join(sorted(becomes - kinds))} olur.', f'The added {"/".join(sorted(kinds))} becomes {"/".join(sorted(becomes - kinds))} in this build.'), [s['name']])
        return out('high', 'rule', 'offence', row['why'], [s['name']])

    def cost(self, line, c, key=''):
        """Olumsuz satır: None ya da {'kind', 'hits': ana skill'e / build'e işliyor mu, 'why'}. "30% reduced Reload speed" yalnız mermi dolduran skill'e zarardır."""
        toll, t, s = linerules.drawback(line), c['t'], c['main']
        if not toll and not (re.search(r'^-|\breduced (?:maximum|Attack|Cast|Movement|Cooldown|Projectile|Reload|Rarity)', line) and linerules.role(line) != 'pierce' and not re.search(r'taken|Penalty|Requirement', line)):
            return None
        aim = linerules.purpose(line)
        kind = 'move' if re.search(r'Movement Speed', line) else 'offence' if toll == 'offence' or aim in ('speed', 'damage', 'crit', 'added') else 'defence' if aim in linerules.GUARDING or re.search(r'maximum Life|Regenerat', line) and 'Mana' not in line else 'resource' if aim in linerules.POOLING else 'other'
        if self.d.outlawed(line, aim, c['laws']):
            return {'kind': kind, 'hits': False, 'why': t('Başka bir kural bu değeri zaten geçersiz kılıyor.', 'Another rule already overrides this value.')}
        if kind != 'offence' or not s:
            return {'kind': kind, 'hits': True, 'why': {'move': t('Hareketini yavaşlatır.', 'It slows you down.'), 'defence': t('Savunmanı düşürür.', 'It lowers your defence.'), 'resource': t('Bir kaynağını düşürür.', 'It lowers a resource.')}.get(kind, t('Eşyanın bedeli.', 'The price of the item.'))}
        named = {k for k in discovery.DAMAGE if re.search(rf'\b{k}\b', line)}
        ok = linerules.fits(line, s['type'], s) and not (re.search(r'\b[Rr]eload', line) and 'Ammunition' not in s['tags']) and not (named and c['damage']['types'] and not named & set(c['damage']['types'])) and not c['nature'].get('minion')
        return {'kind': kind, 'hits': ok, 'why': t(f'{s["name"]} bundan zarar görür.', f'{s["name"]} suffers from it.') if ok else t(f'{s["name"]} bundan etkilenmez.', f'{s["name"]} is not affected.')}

    # ---------- yuva rehberi ----------
    @staticmethod
    def group(slot, key):
        return 'hand' if slot in HANDS or key[:2] in ('w_', 'o_') else slot if slot in FOCUS else 'worn'

    def focus(self, slot, key, goal):
        """Eşit sınıftaki satırların iş sırası: yuvanın görevi, hedefle ayarlanır."""
        order = list(FOCUS[self.group(slot, key) if not key.startswith('o_') or key == 'o_quiver' else 'worn'])
        first = {'damage': 'offence', 'tough': 'defence', 'fast': 'move'}.get(goal)
        if first and not (goal == 'tough' and key.startswith('w_')):
            order.remove(first)
            order.insert(1, first)
        return {k: i for i, k in enumerate(order)}

    def job(self, slot, key, lang):
        group = self.group(slot, key)
        return JOB['off' if slot.startswith('off') or key[:2] == 'o_' else group][1 if lang == 'en' else 0]

    def slot_key(self, request, c=None):
        """(Atölye yuvası, items.json yuvası). Silahta: istenen tür, yoksa takılı eşyanınki, yoksa ana skill'in istediği."""
        slot, asked = str(request.get('slot') or ''), str(request.get('kind') or '')
        if slot in WORN:
            return slot, WORN[slot]
        if slot not in HANDS:
            return ('', slot) if any(slot == k for rows in LOOSE.values() for k, _ in rows) else ('', '')
        choices = self.kinds(slot, request, c)
        return slot, asked if any(k == asked for k, *_ in choices) else next((k for k, _, state, on in choices if on), '') or next((k for k, _, state, _ in choices if state == 'yes'), '') or (choices[0][0] if choices else '')

    def kinds(self, slot, request, c):
        """Bu ele takılabilecek türler: [(items.json yuvası, ad, 'yes' | 'no', şu an takılı mı)]."""
        c = c or self.look(request)
        s, was = c['main'], c['was'] or c['load'].get(slot)
        want = [w for w in re.split(r', | & | or ', (s or {}).get('weapon') or '') if w in TYPE_SLOT]
        rows = []
        for kind, key in TYPE_SLOT.items():
            if kind == 'Buckler' or (kind in discovery.WEAPONS) != (HANDS[slot] == 'weapon') and not (HANDS[slot] == 'offhand' and kind in discovery.WEAPONS and discovery.WEAPONS[kind][4]):
                continue
            if HANDS[slot] == 'weapon':
                ok = kind in want if want else True
            else:
                main = c['load'].get('main' if slot == 'off' else 'main2')
                ok = main is None or all(p['ok'] for p in self.d.gear.check({**c['load'], 'main': main, 'off': {**self.plain(kind)}, 'main2': None, 'off2': None}, {}, c['lang'])[:1])
            rows.append((key, kind, 'yes' if ok else 'no', bool(was) and was['type'] in (kind, 'Buckler' if kind == 'Shield' else kind)))
        spell = bool(s) and s['type'] == 'Spell'
        fit = lambda key: spell and not any('Spell' in m['tiers'][-1]['text'] for m in self.slots.get(key, {'mods': ()})['mods'])      # büyü skill'inde önce büyü modu taşıyabilen silahlar
        return sorted(rows, key=lambda r: (not r[3], r[2] != 'yes', fit(r[0]), HANDS[slot] == 'offhand' and r[1] in discovery.WEAPONS))

    def plain(self, kind):
        """Özelliği olmayan, yalnız türü bilinen eşya."""
        return self.d.item({'name': kind, 'type': kind})

    def text(self, line, lang):
        return [line, self.tr(line) if lang == 'tr' else '', '']

    def rare(self, request):
        """{op: 'rare', slot, kind, base, ilvl}: yuvanın bütün modları, sınıfı, nedeni, kademeleri; şablon; tabanlar; yalnız Vaal Orb / rünle gelenler."""
        full = self.look(request)
        slot, key = self.slot_key(request, full)
        if key not in self.slots:
            return None
        blank = {'name': SLOT_TYPE[key], 'type': SLOT_TYPE[key]} if slot in HANDS else None
        c = self.look(request, slot, blank) if slot else full
        t, lang, info = c['t'], c['lang'], self.slots[key]
        ilvl = request.get('ilvl')
        ilvl = int(ilvl) if isinstance(ilvl, (int, float)) and 1 <= ilvl <= 100 else None
        base = self.d.bases.get(str(request.get('base') or '')) or (self.d.bases.get(c['was']['base']) if c['was'] and not request.get('kind') else None)
        base = base if base and self.base_key(base) == key else None
        on = self.armour_kind(base) if base else ''
        shut = set(self.limits.get(base['name'], ())) if base else set()
        cap = info.get('cap', 3)
        rows, moved = [], self.shift(request, c, slot, blank)
        for mod in info['mods']:
            tiers = [x for x in mod['tiers'] if (not x['on'] or not on or on in x['on'])]
            if not tiers or set(mod.get('not', ())) & shut:
                continue
            open_ = [x for x in tiers if ilvl is None or x['lvl'] <= ilvl]
            rows.append({**self.row(mod, tiers, open_, c, key, info), 'shift': moved(tiers[-1]['text'].split('\n')[0], key, mod.get('local', False))})
        rank, order = {k: i for i, k in enumerate(('must', 'high', 'useful', 'maybe', 'clash', 'none'))}, self.focus(slot, key, c['goal'])
        rows.sort(key=lambda r: (rank[r['cls']], not (c['goal'] == 'fast' and r['kind'] == 'move' and r['cls'] == 'high'), not (r['kind'] == 'offence' and r['trust'] == 'text' and r['cls'] == 'high'), order.get(r['kind'], 9), r['trust'] in ('cond', 'open'), r['locked']))
        bases = self.base_rows(key, c, on) if slot else []
        return {'slot': slot, 'key': key, 'name': SLOT_NAME.get(slot, (info['name'], SLOT_TYPE.get(key, info['name'])))[1 if lang == 'en' else 0], 'cat': info['cat'], 'group': info['group'], 'type': info.get('type', ''), 'cap': cap, 'ilvl': ilvl,
                'base': base and base['name'], 'on': on, 'guards': sorted(c['guards']), 'locked': slot in c['locks'], 'main': c['main'] and c['main']['name'], 'types': c['damage']['types'],
                'kinds': [{'key': k, 'name': n, 'ok': ok == 'yes', 'on': key == k} for k, n, ok, _ in self.kinds(slot, request, full)] if slot in HANDS else [], 'mods': rows, 'template': self.template(rows, cap, on, c), 'bases': bases, 'avoid': self.avoid(c, slot), 'wearable': self.b.gate.limits(c, slot, SLOT_TYPE.get(key, '')) if slot else [],
                'loses': self.loses(c, full), 'job': self.job(slot, key, lang) if slot else '', 'only': self.special(key, c), 'source': 'PoB ModItem'}

    def row(self, mod, tiers, open_, c, key, info):
        lang, top = c['lang'], (open_ or tiers)[-1]
        lines = [part for text in (top['text'], *top.get('more', ())) for part in text.split('\n')]
        judged = [self.judge(line, c, key, mod.get('local', False)) for line in lines]
        helps = any(j['cls'] in ('must', 'high', 'useful') for j in judged)          # tek bir ters satır, işe yarayan öteki satırı geçersiz kılmaz
        best = min(judged, key=lambda j: {'clash': 9 if helps else -1}.get(j['cls'], CLASSES.index(j['cls'])))
        if len(judged) > 1 and best['cls'] != 'clash':
            dead = [line for line, j in zip(lines, judged) if j['cls'] in ('none', 'clash')]
            if dead:
                best = {**best, 'why': best['why'] + c['t'](f' İkinci satırı sana yaramaz: "{dead[0]}".', f' Its other line does nothing for you: "{dead[0]}".')}
        if len(judged) > 1 and best['cls'] == 'high' and any(j['kind'] == 'defence' and j['cls'] != 'high' for j in judged):
            best = {**best, 'cls': 'maybe' if any(j['cls'] == 'none' for j in judged) and best['kind'] == 'defence' else 'useful'}
        steps = [{'lvl': x['lvl'], 'name': x['name'], 'text': [self.text(part, lang) for text in (x['text'], *x.get('more', ())) for part in text.split('\n')], 'min': self.low(x['text']), 'on': x['on'], 'trade': x['trade'], 'n': len(tiers) - i} for i, x in enumerate(tiers)]
        also = sorted({i18n.tr(self.slots[k]['name'], c['lang']) if k in WORN.values() else SLOT_TYPE.get(k, self.slots[k]['name']) for line in lines[:1] for k in self.where.get(shape(line), ()) if k != key and self.slots[k]['group'] not in ('jewel', 'flask')})
        usable = [i for i, x in enumerate(tiers) if x in open_]
        return {'id': f'{mod["g"]}|{mod["k"]}' + (f'|{shape(top["text"])}' if info['group'] == 'jewel' else ''), 'group': mod['g'], 'affix': mod['k'], 'lines': [self.text(line, lang) for line in lines], 'local': bool(mod.get('local')), **best, 'tiers': steps, 'pick': self.levels(usable, tiers, best, lines[0], c), 'locked': not usable,
                'from': min(x['lvl'] for x in tiers), 'on': sorted({o for x in tiers for o in x['on']}), 'also': also}

    @staticmethod
    def low(text):
        """Kademenin aranabilir alt değeri: tek sayılı satırda aralığın altı; iki sayılı (Adds X to Y) satırda ticaret sitesi ortalama kullanır."""
        found = NUMBER.findall(text.split('\n')[0])
        lows = [float(re.findall(r'\d+(?:\.\d+)?', part)[0]) for part in found]
        return None if not lows else lows[0] if len(lows) == 1 else sum(lows) / 2 if len(lows) == 2 and ' to ' in text else None

    def levels(self, usable, tiers, best, line, c):
        """En az / hedef / yüksek kalite: çıkabilen gerçek kademelerin sırasından. Direnç eksiğinde hedef, eksiği tek başına kapatan en düşük kademedir."""
        if not usable:
            return None
        n, shift = len(usable), 1 if c['goal'] == 'budget' else 0
        at = lambda share: usable[max(0, min(n - 1, round(share * (n - 1)) - shift))]
        pick = {'min': at(1 / 3), 'target': at(2 / 3), 'high': usable[-1]}
        short = max((c['res'][a.split()[0].lower()]['short'] for a in best['affects'] if a.endswith(' Resistance')), default=0) if best['kind'] == 'defence' else max((r['short'] or 0 for r in c['need'].values() if r['name'] in line), default=0) if best['cls'] == 'must' else 0
        if short:
            pick['target'] = next((i for i in usable if values(tiers[i]['text'])[0] >= short), usable[-1])
            pick['min'] = min(pick['min'], pick['target'])
        return pick

    def template(self, rows, cap, on, c):
        """Uygulanabilir başlangıç şablonu: en çok cap ön ek + cap son ek, her gruptan bir mod, aynı zırh türünde çıkabilenler. Koşullu ve çelişkili modlar girmez."""
        out, seen, count, same = [], set(), {'p': 0, 's': 0}, set()
        kinds = {on} if on else set()
        hits, most = {'p': 0, 's': 0}, cap if c['goal'] == 'damage' or c['slot'] in HANDS or not c['slot'] else max(1, cap - 1)       # zırh ve takıda hasar bütün yerleri almaz: en az bir ön ek ve son ek savunmaya kalır
        guard = {k for r in rows if r['kind'] in ('defence', 'need') and r['cls'] in ('must', 'high', 'useful') and not r['locked'] for k in r['affix']}
        for r in sorted(rows, key=lambda r: 0 if r['cls'] == 'must' else 1 if r['kind'] == 'move' and r['cls'] == 'high' else 2):        # hareket hızının yeri ayrılır (yalnız çıkabildiği yuvada, yani botta)
            what = shape(r['lines'][0][0])
            if r['kind'] == 'offence' and r['affix'] in guard and hits[r['affix']] >= most:
                continue
            if r['cls'] not in ('must', 'high', 'useful') or r['locked'] or r['group'] in seen or count[r['affix']] >= cap or what in same:
                continue
            can = set(r['on'])
            if can and kinds and not can & kinds:
                continue
            if can:
                kinds = kinds & can if kinds else can
            hits[r['affix']] += r['kind'] == 'offence'
            seen.add(r['group'])
            same.add(what)
            count[r['affix']] += 1
            out.append(r['id'])
        return out

    def loses(self, c, full):
        """Bu yuvadaki eşya giderse kaybolan mekanizmalar (Rare'e geçmeden önce bilinmeli)."""
        was, t = c['was'], c['t']
        if not was:
            return []
        out = []
        for line in was['lines']:
            grant = re.match(r'^Grants Skill: (?:Level \([\d-]+\) |Level \d+ )?(.+)$', line)
            if gearrules.scaling([(was['name'], line)]) or linerules.converts(line) or line in self.ix.keystones or grant:
                out.append({'line': self.text(line, c['lang']), 'why': t('Verdiği skill gider.', 'You lose the skill it grants.') if grant else t('Bu mekanizma Rare bir eşyada bu haliyle çıkmaz.', 'A Rare item cannot roll this mechanism.') if shape(line) not in self.where else ''})
        gone = [k for k in full['damage']['types'] if k not in c['damage']['types']]
        if gone:
            out.append({'line': None, 'why': t(f'Son hasarından {", ".join(gone)} çıkar; kalan: {", ".join(c["damage"]["types"]) or "bilinmiyor"}.', f'Your final damage loses {", ".join(gone)}; what is left: {", ".join(c["damage"]["types"]) or "not known"}.')})
        return out

    def special(self, key, c):
        """Rastgele mod olarak çıkmayan kaynaklar: Vaal Orb ve rünler. Yalnız işe yarayanlar; şablona girmezler."""
        rank, out = {'must': 0, 'high': 1, 'useful': 2}, []
        for row in self.corrupt.get(key, ()):
            j = self.judge(row['lines'][0], c, key, 'Local' in row['g'])
            if j['cls'] in rank:
                out.append((rank[j['cls']], 0, {'from': 'corrupt', 'name': 'Vaal Orb', 'lines': [self.text(x, c['lang']) for x in row['lines']], **j}))
        best = {}
        for name, lines, level, img in self.crafts.get(key, ()):
            if c['char'].get('level') and level > c['char']['level'] or not lines:
                continue
            j = self.judge(lines[0], c, key, key.startswith('w_') and bool(re.search(r'^\S+ increased Physical Damage$|^Adds .* Damage$|increased Attack Speed$', lines[0])))
            spot = shape(lines[0])
            if j['cls'] in rank and (spot not in best or amount(lines[0]) > amount(best[spot][2]['lines'][0][0])):
                best[spot] = (rank[j['cls']], 1, {'from': 'rune', 'name': name, 'img': img, 'lines': [self.text(x, c['lang']) for x in lines], **j})
        return [r for _, _, r in sorted([*out, *best.values()], key=lambda r: r[:2])][:16]

    # ---------- tabanlar ----------
    def base_key(self, base):
        kind = self.d.kinds.get(base['name'], '')
        return TYPE_SLOT.get(kind) or (base['slot'] if base['slot'] in self.slots else '')

    @staticmethod
    def armour_kind(base):
        v = base.get('values') or {}
        return '_'.join(k for k, name in (('str', 'Armour'), ('dex', 'Evasion'), ('int', 'EnergyShield')) if v.get(name))

    def avoid(self, c, slot):
        """Ana skill'ini kapatan satırların ticaret kodları: arama bunları taşıyan eşyaları (aynı tabanın Unique'ini ve o tabanın Rare'ini) dışarıda bırakır."""
        lead = self.b.gate.lead(c)
        return [{'line': line, 'ids': ids} for line, ids in self.bars.items() if slot in HANDS and lead and linerules.shuts(line, lead['s'], False)]

    def base_rows(self, key, c, on):
        """Seviyene ve niteliklerine uyan tabanlar; savunma türün belliyse o türde. En yüksek seviyeli birkaçı, tür başına."""
        out, level, t = {}, c['char'].get('level'), c['t']
        for base in self.d.bases.values():
            if self.base_key(base) != key or not base['req'] and key not in ('ring', 'amulet', 'belt'):
                continue
            kind, need = self.armour_kind(base), base['req']
            thing = self.d.item({'base': base['name']})
            if self.wear(thing, c['slot'] or self.b.gate.place(base['slot']), c)['ok'] is False:
                continue
            if c['guards'] and kind and not KIND_OF.get(kind, set()) & c['guards']:
                continue
            if self.b.gate.light(c, thing, c['slot'] or self.b.gate.place(base['slot'])):     # tabanın kendi satırı ana skill'i kapatıyorsa Rare'i de çalışmaz
                continue
            good = [j for line in base['lines'] if (j := self.judge(line, c, key, False))['cls'] in ('must', 'high', 'useful')]
            wrong = bool(kind) and bool(c['guards']) and not KIND_OF.get(kind, set()) <= c['guards']
            out.setdefault(kind, []).append(((wrong, -len(good), -need.get('level', 0), base['name'].startswith('Runeforged')), {'name': base['name'], 'kind': kind, 'req': need, 'values': base['values'], 'lines': [self.text(x, c['lang']) for x in base['lines']], 'why': good[0]['why'] if good else '', 'on': kind == on}))
        rows = [row for group in out.values() for row in sorted(group, key=lambda r: r[0])[:4 if len(out) > 1 else 8]]
        return [row for _, row in sorted(rows, key=lambda r: r[0])[:12]]

    # ---------- unique adayları ----------
    def uniques(self, request):
        """{op: 'uniques', slot}: build'in mekanizmasına ya da eksiğine gerçekten değen unique'ler; ortak etiket yetmez. Kilitli yuvada yalnız kilit bildirilir."""
        slot = str(request.get('slot') or '')
        if slot not in SLOT_NAME:
            return None
        full = self.look(request)
        t = full['t']
        worn = [i['name'] for part, i in [*((p, full['load'][p]) for p in HANDS)] if i] + [i['name'] for i in full['load']['items']]
        kinds = {k: ok for k, _, ok, _ in self.kinds(slot, request, full)} if slot in HANDS else {}
        contexts, moves, rows, off, shut = {}, {}, [], [], []
        pool = self.by_slot.get(WORN.get(slot) or HANDS.get(slot), []) + (self.by_slot.get('weapon', []) if HANDS.get(slot) == 'offhand' else [])
        for u in pool:
            item = self.d.item({'name': u['name']})
            key = WORN.get(slot) or TYPE_SLOT.get(item and item['type'] or '', '')
            if not item or not key or slot in HANDS and kinds.get(key) != 'yes':
                continue
            if u['name'] in full['ban']:
                off.append(u['name'])
                continue
            c = contexts.get(key) or contexts.setdefault(key, self.look(request, slot, {'name': SLOT_TYPE[key], 'type': SLOT_TYPE[key]} if slot in HANDS else None))
            row = self.unique(u, item, slot, key, c)
            hold = self.b.gate.see(c, item, slot, full['lang'], brief=not row) if row or self.b.gate.bars(item) else None
            if hold and (hold['status'] == 'blocked' or row and hold['critical']):      # ana skill'i ya da build'in kullandığı bir skill'i, zinciri kapatan eşya: hiçbir artısı onu öneri yapmaz
                hold = self.b.gate.see(c, item, slot, full['lang'])
                shut.append(hold | {'base': u['base'], 'img': (self.ix.sources.get(item['source']) or {}).get('img') or '', 'instead': self.b.gate.instead(c, item, slot, hold, full['lang'])})
                continue
            if row:
                row['gate'] = hold
                moved = moves.get(key) or moves.setdefault(key, self.shift(request, c, slot, {'name': SLOT_TYPE[key], 'type': SLOT_TYPE[key]} if slot in HANDS else None))
                rows.append({**row, 'shifts': [{'line': self.text(line, full['lang']), **x} for line in u['lines'] if not self.cost(line, c, key) and not line.startswith('Grants Skill') and line not in self.ix.keystones for x in [moved(line, key)] if x][:4], 'on': item['name'] in worn and c['was'] is not None and c['was']['name'] == item['name']})
        order = {'engine': 0, 'gap': 1, 'damage': 2, 'guard': 3}
        rows.sort(key=lambda r: (not r['on'], bool(r['clash']) or r['gate']['status'] == 'partial', order[r['job']], -len(r['pros'])))
        # Üç grup kapının hükmünden: now = şimdi takılır ve uyar · later = uyar ama seviye, nitelik ya da el yetmiyor · blocked = uymaz. Bilinmeyen sayı 'now' sayılmaz; ayrı durur (unsure).
        group = lambda r: 'later' if r['fit'] == 'no' else 'unsure' if r['fit'] == 'unknown' or r['gate']['status'] == 'unknown' else 'now'
        sets = {k: [r for r in rows if group(r) == k] for k in ('now', 'later', 'unsure')}
        sets['later'].sort(key=lambda r: (not r['on'], bool(r['block']), sum(x['short'] for x in r['missing'] if x['key'] == 'level'), sum(x['short'] for x in r['missing'])))          # en yakında takılabilecek olan önce
        shut.sort(key=lambda b: not b['instead'])
        return {'slot': slot, 'locked': slot in full['locks'], 'main': full['main'] and full['main']['name'], 'rows': sets['now'][:16], 'later': sets['later'][:12], 'unsure': sets['unsure'][:16], 'total': len(sets['now']),
                'totals': {**{k: len(v) for k, v in sets.items()}, 'blocked': len(shut)}, 'banned': off, 'blocked': shut[:12]}

    def unique(self, u, item, slot, key, c):
        """Tek unique: artıları, eksileri, koşulları, giyilebilirliği; Rare'de çıkmayan satırları. Artısı yoksa None."""
        t, lang = c['t'], c['lang']
        n, special = c['nature'], lambda line: shape(line) not in self.where or key not in self.where[shape(line)]
        pros, cons, conds, clash, job = [], [], [], [], ''
        for line in u['lines']:
            local = key.startswith('w_') and bool(re.search(r'^\S+ increased (?:Physical Damage|Attack Speed|Critical Hit Chance)$|^Adds .* (?:Physical|Fire|Cold|Lightning|Chaos) Damage$|^\+\S+ to (?:Accuracy|Critical)', line))
            view = self.text(line, lang)
            scale = gearrules.scaling([(u['name'], line)])
            toll = self.cost(line, c, key)
            if toll:
                cons.append({'line': view, 'why': toll['why']})
                continue
            stop = self.closed(line, c)
            if stop:
                cons.append({'line': view, 'why': stop})
                continue
            if re.match(r'^Grants Skill', line):
                conds.append({'line': view, 'why': t('Ek bir skill verir; kullanırsan işe yarar.', 'Gives an extra skill; it matters only if you use it.'), 'special': True})
                continue
            if line in self.ix.keystones:
                conds.append({'line': view, 'why': t('Bir Keystone verir: kuralını okumadan takma.', 'Gives a Keystone: read its rule before you wear it.'), 'special': True})
                continue
            j = self.judge(line, c, key, local)
            if scale and c['main'] and (not re.search(r'\bAttacks?\b', line) or n['attack']):
                j = {**j, 'cls': 'high', 'trust': 'text', 'kind': 'offence', 'why': t(f'{scale[0][3]} biriktirmeyi hasara çevirir.', f'Turns stacking {scale[0][3]} into damage.')}
            row = {'line': view, 'why': j['why'], 'special': special(line), 'kind': j['kind'], 'trust': j['trust']}
            if j['cls'] == 'clash':
                clash.append(row)
            elif j['cls'] in ('must', 'high', 'useful'):
                pros.append({**row, 'cls': j['cls']})
                rank = 'engine' if shape(line) not in self.where and j['kind'] == 'offence' and j['cls'] == 'high' else 'gap' if j['cls'] == 'must' or j['cls'] == 'high' and re.search('Resistance', line) else 'damage' if j['kind'] == 'offence' and j['cls'] == 'high' else 'guard' if j['cls'] == 'high' or j['kind'] == 'defence' else ''
                job = min((x for x in (job, rank) if x), key=('engine', 'gap', 'damage', 'guard').index, default='')
            elif j['cls'] == 'maybe':
                conds.append(row)
            elif self.d.outlawed(line, linerules.purpose(line), c['laws']):          # bir kural yüzünden boşa giden satır yazılır; eşyanın öteki satırları yine değerlendirilir
                cons.append({'line': view, 'why': j['why']})
        if not job or not any(p['cls'] in ('must', 'high') or p['special'] for p in pros):
            return None
        wear = self.wear(item, slot, c)
        covered = resists(u['lines'])
        left = [r for el, r in c['res'].items() if el != 'chaos' and r['short'] > covered[el]] if c['main'] else []
        own = [p['line'] for p in pros if p['special']]
        why = t('Bu satırları Rare bir eşyada bulamazsın.', 'You cannot find these lines on a Rare item.') if own else t('Satırları Rare bir eşyada da çıkabiliyor; iyi bir Rare aynı işi görebilir.', 'Its lines can also appear on a Rare item; a good Rare can do the same job.')
        fits = [r for r in left if key in self.where.get(shape(f'+1% to {r["name"]} Resistance'), ())]      # bu eşya türünde çıkamayan direnç, Rare'e geçme nedeni olamaz
        offer = self.offers(key, c, {shape(x) for x in u['lines']})
        left = fits
        back = t(f'Direncini ({", ".join(r["name"] for r in left)}) başka yuvadan kapatamıyorsan Rare daha uygun olabilir.', f'If you cannot cover your {", ".join(r["name"] for r in left)} Resistance in another slot, a Rare may suit you better.') if left else \
            t(f'Rare bir {SLOT_TYPE.get(key, self.slots[key]["name"])} üzerinde şunlar çıkabilir, bunda yok: {"; ".join(offer)}. Bunlara daha çok ihtiyacın varsa Rare\'e geç.', f'A Rare {SLOT_TYPE.get(key, self.slots[key]["name"])} can roll these, this one cannot: {"; ".join(offer)}. If you need them more, take a Rare.') if offer and slot in HANDS else \
            t('Artıları build\'inde karşılık bulmaz olursa (ana skill ya da silah değişirse) Rare\'e geç.', 'Go back to a Rare when its strengths stop working for you (a new main skill or weapon).')
        art = self.ix.sources.get(item['source'], {})
        return {'name': u['name'], 'base': u['base'], 'img': art.get('img') or '', 'level': item['level'], 'req': item['req'], 'job': job, 'pros': pros[:6], 'cons': cons[:4], 'conds': conds[:4], 'clash': clash[:3], 'wear': wear['ok'] is not False, 'fit': {True: 'yes', False: 'no', None: 'unknown'}[wear['ok']], 'open': wear['ok'] is None or bool(conds and not own), 'wearSay': wear['say'], 'missing': wear['missing'], 'need': wear['open'], 'block': wear['block'],
                'why': why, 'own': own[:4], 'rare': back, 'trust': 'clash' if clash else 'text' if any(p['trust'] == 'text' for p in pros) else 'cond' if all(p['trust'] == 'cond' for p in pros) else 'rule'}

    def offers(self, key, c, have):
        """Bu eşya türünün gerçek mod listesinden, build'e yüksek öncelikle işleyen ama unique'te bulunmayan ilk üç satır."""
        out, order = [], self.focus('', key, c['goal'])
        for mod in self.slots[key]['mods']:
            line = mod['tiers'][-1]['text'].split('\n')[0]
            j = self.judge(line, c, key, mod.get('local', False))
            if j['cls'] in ('must', 'high') and shape(line) not in have and shape(line) not in {shape(x) for _, x in out}:
                out.append((order.get(j['kind'], 9), line))
        return [line for _, line in sorted(out, key=lambda r: r[0])[:3]]

    def wear(self, item, slot, c):
        """Takılabilir mi: {ok: True | False | None (karakter sayısı yazılmamış), say: [neden]}. Silah kuralları gearrules'tan."""
        return self.b.gate.wear(c, item, slot, c['lang'])

    # ---------- iki eşya ----------
    def versus(self, request):
        """{op: 'versus', slot, item}: yeni eşya, takılı olana göre. Kayıtlı build değişmez; sayı uydurulmaz."""
        slot, raw = str(request.get('slot') or ''), request.get('item')
        if isinstance(raw, dict) and slot not in HANDS and not raw.get('slot'):      # tabanını tanımadığımız eşya da okunur: yerini takıldığı yuva söyler
            request = {**request, 'item': {**raw, 'slot': slot.rstrip('12')}}
        item = self.d.item(request.get('item'))
        if slot not in SLOT_NAME or not item:
            return None
        key = WORN.get(slot) or TYPE_SLOT.get(item['type'], '')
        blank = {'name': item['type'], 'type': item['type']} if slot in HANDS else None
        bare, now, then = self.look(request, slot, blank), self.look(request), self.look(request, slot, request['item'])
        then['need'] = self.after(bare['need'], item)
        then['res'] = {el: {**r, 'have': round(r['have'] + resists(item['lines'])[el]), 'short': 0 if r['immune'] else max(0, round(r['target'] - r['have'] - resists(item['lines'])[el]))} for el, r in bare['res'].items()}
        t, lang, was = bare['t'], bare['lang'], bare['was']
        view = lambda line, c, it: {'line': self.text(line, lang), **self.judge(line, c, key, self.is_local(line, key)), 'known': self.known.get(shape(line), 'unknown') if it is item else ''}
        old_lines, new_lines = [view(line, bare if not gearrules.scaling([('', line)]) else now, was) for line in (was['lines'] if was else [])], [view(line, bare, item) for line in item['lines']]
        for rows in (old_lines, new_lines):
            for r in rows:
                if gearrules.scaling([('', r['line'][0])]) and bare['main'] and (bare['nature']['attack'] or not re.search(r'\bAttacks?\b', r['line'][0])):
                    r.update({'cls': 'high', 'kind': 'offence', 'trust': 'text', 'why': t('Bir kaynağı hasara çeviren mekanizma.', 'A mechanism that turns a resource into damage.')})
        old, new = {}, {}
        for rows, into in ((old_lines, old), (new_lines, new)):
            for r in rows:
                spot = into.setdefault(shape(r['line'][0]), {**r, 'sum': 0})
                spot['sum'] += amount(r['line'][0])
        good = ('must', 'high', 'useful')
        tolls = lambda rows, c: {k: {**r, **toll} for k, r in rows.items() if (toll := self.cost(r['line'][0], c, key))}      # olumsuz satırlar ayrı tutulur: gelmesi kayıp, gitmesi kazançtır
        pains, pangs = tolls(old, bare), tolls(new, bare)
        relief, worse = [r for k, r in pains.items() if k not in new], [r for k, r in pangs.items() if k not in old]
        gained = [r for k, r in new.items() if r['cls'] in good and k not in old and k not in pangs]
        lost = [r for k, r in old.items() if r['cls'] in good and k not in new and k not in pains]
        moved = [{'line': new[k]['line'], 'old': old[k]['line'], 'kind': (pangs.get(k) or new[k])['kind'], 'cls': new[k]['cls'], 'dir': 'up' if new[k]['sum'] > old[k]['sum'] else 'down'} for k in new if k in old and (new[k]['cls'] in good or k in pangs and pangs[k]['hits']) and abs(new[k]['sum'] - old[k]['sum']) > 0.01]
        clash = [r for r in new.values() if r['cls'] == 'clash']
        solved = [r for r in old.values() if r['cls'] == 'clash']
        before, after = now['damage']['types'], then['damage']['types']
        events = lambda c: {e['event']: e['name'] for e in c['damage']['effects'] if e['ok']}
        gone = [name for e, name in events(now).items() if e not in events(then)]
        used = {f['event'] for s in [bare['main'], *bare['crew']] if s for f in s['facts'] if conditions.breaks(f)}
        broken = [name for e, name in events(now).items() if e not in events(then) and e in used]
        made = now['own']['events'] - then['own']['events']          # eşyayla giden buff, charge, durum: build'de onu bekleyen bir parça varsa zincir kopar
        for e in sorted(made & used):
            name = self.x.label(e, lang)
            if name not in broken and name not in gone:
                broken.append(name)
        drops = [r for r in self.loses(bare, now) if r['line'] and shape(r['line'][0]) not in new]
        wear, usable = self.wear(item, slot, bare), True
        if slot == 'main' and bare['main'] and bare['main']['weapon'] and item['type'] and not any(w == item['type'] for w in re.split(r', | & | or ', bare['main']['weapon'])):
            usable = False
        grants = [g for g in self.d.grants(now['load']) if g not in self.d.grants(then['load'])]
        worn = lambda c: {i['type'] for i in (c['load'][h] for h in HANDS) if i}
        fit = lambda x, c: not x['weapon'] or x['weapon'].startswith('Any') or bool(set(re.split(r', | & | or ', x['weapon'])) & worn(c))
        stuck = [{'name': x['name'], 'weapon': x['weapon']} for x in now['crew'] if slot in HANDS and x['use'] != 'triggered' and fit(x, now) and not fit(x, then)]
        reqs = [{'name': name, 'from': a, 'to': b, 'have': have, 'ok': None if have is None else have >= b} for k, name in (('level', t('Seviye', 'Level')), *ATTRS)
                if (a := int((was['level'] if k == 'level' else was['req'].get(k, 0)) or 0) if was else 0) != (b := int((item['level'] if k == 'level' else item['req'].get(k, 0)) or 0))
                for have in [bare['char'].get('level') if k == 'level' else bare['need'][k]['have']]]
        hold = self.b.gate.see(now, item, slot, lang)
        weapon = None if hold['invalid'] else self.weapon(request, slot, bare, was, item)
        if hold['invalid']:                                          # ana skill kapalıyken hasar satırlarının "kazancı" yoktur
            gained, moved = [r for r in gained if r['kind'] != 'offence'], [r for r in moved if r['kind'] != 'offence']
        numbers = []
        for el in ELEMENTS:
            a, b = resists(was['lines'] if was else [])[el], resists(item['lines'])[el]
            if round(a) != round(b):
                numbers.append({'key': el, 'name': f'{el.title()} Resistance', 'from': round(a), 'to': round(b), 'total': then['res'][el]['have'], 'target': then['res'][el]['target'], 'sure': then['res'][el]['from'] == 'char'})
        for name, pattern in (('Strength', r'\bStrength$|all Attributes$'), ('Dexterity', r'\bDexterity$|all Attributes$'), ('Intelligence', r'\bIntelligence$|all Attributes$'), ('Life', r'maximum Life$'), ('Mana', r'maximum Mana$'), ('Energy Shield', r'maximum Energy Shield$'), ('Spirit', r'\bto Spirit$')):
            a, b = (round(sum(values(line)[0] for line in (it['lines'] if it else []) if re.search(r'^[+-]\S+ to ', line) and '%' not in line and re.search(pattern, line))) for it in (was, item))
            if a != b:
                numbers.append({'key': name.lower(), 'name': name, 'from': a, 'to': b})
        for k, name in (('Armour', 'Armour'), ('Evasion', 'Evasion'), ('EnergyShield', 'Energy Shield')):          # tabanın kendi savunması
            a, b = (int(((it or {}).get('values') or {}).get(k) or 0) for it in (was, item))
            if a != b and (not was or was.get('base')) and item.get('base'):
                numbers.append({'key': 'base_' + k.lower(), 'name': name + t(' (taban)', ' (base)'), 'from': a, 'to': b})
        ranged = any(re.search(r'\(-?[\d.]+--?[\d.]+\)', line) for it in (was, item) if it for line in it['lines'])
        short = [{'name': r['name'], 'short': r['short'], 'who': r['who']} for r in then['need'].values() if r['short'] and not (now_ := now['need'][next(k for k, v in then['need'].items() if v is r)])['short']]
        open_ = [f'{r["name"]} Resistance' for el, r in then['res'].items() if r['short'] and not now['res'][el]['short']]
        unread = [r['line'] for r in new_lines if r['known'] == 'unknown']
        verdict = self.verdict(c=bare, wear=wear, usable=usable, clash=clash, broken=broken, grants=grants and bool(bare['main']) and bare['main']['name'] in grants, gained=gained, lost=lost, moved=moved, weapon=weapon, short=short, unread=unread, was=was, relief=relief, worse=worse, stuck=stuck)
        bad = [r['text'] for r in hold['reasons'] if r['level'] in ('hard', 'part')]
        if hold['status'] == 'blocked':
            verdict = 'blocked', hold['head'], list(dict.fromkeys(bad + [t('Hasar karşılaştırması geçersiz: ana skill\'in bu eşyayla çalışmıyor.', 'The damage comparison is not valid: your main skill does not work with this item.')]))
        elif hold['status'] == 'partial' and verdict[0] in ('better', 'guard', 'glass', 'shell', 'same', 'mixed', 'lack'):
            verdict = 'partial', hold['head'], list(dict.fromkeys(bad + list(verdict[2])))
        elif hold['status'] == 'unknown' and verdict[0] in ('better', 'guard', 'glass', 'shell', 'same'):
            verdict = 'unknown', hold['head'], [r['text'] for r in hold['reasons'] if r['level'] == 'open'] + list(verdict[2])
        stops = (wear['say'] if wear['ok'] is False else []) + ([t(f'{bare["main"]["name"]} bu silah türüyle kullanılamaz.', f'{bare["main"]["name"]} cannot be used with this weapon type.')] if not usable else []) \
            + [t(f'{g} skill\'i eşyayla gider.', f'The skill {g} leaves with the item.') for g in grants if g in {s['name'] for s in [bare['main'], *bare['crew'], *(p['s'] for p in now['picks'])] if s}] \
            + [t(f'{x} artık oluşmaz; build\'in onu kullanıyor.', f'{x} no longer happens; your build uses it.') for x in broken] + [r['why'] for r in clash] \
            + [t(f'{r["name"]} {r["short"]} eksik kalır ({r["who"]}).', f'You end up {r["short"]} {r["name"]} short ({r["who"]}).') for r in short if not (wear['ok'] is False and r['who'] == item['name'])] + [t(f'{r["name"]} kullanılamaz: {r["weapon"]} ister.', f'{r["name"]} cannot be used: it needs {r["weapon"]}.') for r in stuck]
        return {'slot': slot, 'gate': hold, 'invalid': hold['invalid'], 'locked': slot in bare['locks'], 'was': was and was['name'], 'name': item['name'], 'verdict': verdict[0], 'say': verdict[1], 'reasons': verdict[2], 'wear': wear, 'usable': usable, 'gained': gained, 'lost': lost, 'moved': moved, 'clash': clash, 'solved': solved, 'worse': worse, 'relief': relief, 'drops': drops, 'reqs': reqs, 'stops': list(dict.fromkeys(stops)), 'stuck': stuck,
                'types': {'before': before, 'after': after}, 'gone': gone, 'broken': broken, 'grants': grants, 'weapon': weapon, 'numbers': numbers, 'ranged': ranged, 'short': short, 'open': open_, 'unread': unread, 'lines': new_lines}

    @staticmethod
    def after(need, item):
        out = {}
        for key, r in need.items():
            add = round(sum(values(line)[0] for line in item['lines'] if re.search(rf'^[+-]\S+ to (?:all Attributes|[\w ,]*\b{r["name"]}\b[\w ,]*)$', line) and not (key == 'spirit' and 'all Attributes' in line)))
            ask = max(r['need'], item['req'].get(key, 0))
            have = None if r['have'] is None else r['have'] + add
            out[key] = {**r, 'need': ask, 'who': item['name'] if ask > r['need'] else r['who'], 'have': have, 'short': None if have is None and ask else max(0, ask - (have or 0)) if ask else 0}
        return out

    @staticmethod
    def is_local(line, key):
        return key.startswith('w_') and bool(re.search(r'^\S+ increased (?:Physical Damage|Attack Speed|Critical Hit Chance)$|^Adds .* (?:Physical|Fire|Cold|Lightning|Chaos) Damage$|^\+\S+ to Accuracy|^\+\S+ to Critical', line))

    @staticmethod
    def weapon(request, slot, c, was, item):
        """Silahın kendi yazan hasarı (vuruş × saniyedeki saldırı); yalnız ikisinde de varsa ve skill silah hasarını kullanıyorsa."""
        if not slot.startswith('main') or not c['nature'].get('weapon'):
            return None
        raw = (request.get('loadout') or {}).get(slot) or {}
        def own(row, it):
            aps = (row.get('props') or {}).get('aps') if isinstance(row, dict) and isinstance(row.get('props'), dict) else None
            return round(sum(it['damage'].values()) * aps, 1) if it and it['damage'] and isinstance(aps, (int, float)) and 0 < aps < 20 else None
        a, b = own(raw, was), own(request['item'], item)
        return {'from': a, 'to': b} if a and b else None

    def verdict(self, c, wear, usable, clash, broken, grants, gained, lost, moved, weapon, short, unread, was, relief=(), worse=(), stuck=()):
        """(anahtar, cümle, gerekçeler). Sıra: takılamaz, çelişir, bilinmiyor, sonra kazanç ve kayıpların yönü."""
        t = c['t']
        if wear['ok'] is False:
            return 'cannot', t('Gereksinimleri karşılamıyorsun.', 'You do not meet its requirements.'), wear['say']
        if not usable:
            return 'clash', t('Ana mekanizmanla çelişiyor.', 'It conflicts with your main mechanism.'), [t(f'{c["main"]["name"]} bu silah türüyle kullanılamaz ({c["main"]["weapon"]} ister).', f'{c["main"]["name"]} cannot be used with this weapon type (needs {c["main"]["weapon"]}).')]
        if grants:
            return 'clash', t('Ana mekanizmanla çelişiyor.', 'It conflicts with your main mechanism.'), [t(f'{c["main"]["name"]} şu anki eşyandan geliyor; değiştirirsen gider.', f'{c["main"]["name"]} comes from your current item; you lose it if you swap.')]
        if clash or broken:
            return 'clash', t('Ana mekanizmanla çelişiyor.', 'It conflicts with your main mechanism.'), [r['why'] for r in clash] + [t(f'{x} artık oluşmaz; build\'in onu kullanıyor.', f'{x} no longer happens; your build uses it.') for x in broken]
        if not c['main']:
            return 'unknown', t('Veri yetersiz olduğu için kesin karşılaştırma yapılamıyor.', 'There is not enough data for a firm comparison.'), [t('Ana skill seçilmedi.', 'No main skill is chosen.')]
        def way(kinds):
            up = [r for r in gained if r['kind'] in kinds] + [r for r in moved if r['kind'] in kinds and r['dir'] == 'up'] + [r for r in relief if r['kind'] in kinds and r['hits']]
            down = [r for r in lost if r['kind'] in kinds] + [r for r in moved if r['kind'] in kinds and r['dir'] == 'down'] + [r for r in worse if r['kind'] in kinds and r['hits']]
            return 'mixed' if up and down else 'up' if up else 'down' if down else 'same'
        hit, guard = way({'offence'}), way({'defence', 'need', 'move'})
        if weapon and weapon['from'] and abs(weapon['to'] / weapon['from'] - 1) > .03 and hit in ('mixed', 'same'):       # silahın kendi yazan hasarı karışık satırları çözer
            strong = [r for r in lost if r['kind'] == 'offence' and r['cls'] == 'high' and not re.search(r'Damage$|Attack Speed$', r['line'][0])]
            hit = 'mixed' if strong and weapon['to'] > weapon['from'] else 'up' if weapon['to'] > weapon['from'] else 'down'
        reasons = []
        if unread:
            reasons.append(t(f'{len(unread)} satır tanınmadı; hesaba katılmadı.', f'{len(unread)} lines were not recognised and are not counted.'))
        if short:
            reasons += [t(f'{r["name"]} {r["short"]} eksik kalır ({r["who"]}).', f'You end up {r["short"]} {r["name"]} short ({r["who"]}).') for r in short]
        reasons += [t(f'Bir bedel kalkıyor: "{r["line"][0]}".', f'A price goes away: "{r["line"][0]}".') for r in relief if r['hits']] + [t(f'Yeni bir bedel geliyor: "{r["line"][0]}".', f'It brings a new price: "{r["line"][0]}".') for r in worse if r['hits']]
        reasons += [t(f'{r["name"]} kullanılamaz: {r["weapon"]} ister.', f'{r["name"]} cannot be used: it needs {r["weapon"]}.') for r in stuck]
        key = 'lack' if short or stuck else {('up', 'up'): 'better', ('up', 'same'): 'better', ('same', 'up'): 'guard', ('up', 'down'): 'glass', ('down', 'up'): 'shell', ('same', 'down'): 'worse', ('down', 'same'): 'worse', ('down', 'down'): 'worse', ('same', 'same'): 'same'}.get((hit, guard), 'mixed')
        if key != 'lack' and unread and len(unread) * 2 >= max(1, len(gained) + len(lost) + len(moved) + len(unread)):
            key = 'unknown'
        say = {'better': ('Bu eşya mevcut build\'in için daha uygun.', 'This item suits your current build better.'), 'guard': ('Savunma için daha uygun ancak ana hasar mekanizmasına katkısı düşük.', 'Better for defence, but it adds little to your main damage.'),
               'glass': ('Hasarı güçlendiriyor fakat savunmayı zayıflatıyor.', 'It strengthens your damage but weakens your defence.'), 'shell': ('Savunmayı güçlendiriyor fakat hasarı zayıflatıyor.', 'It strengthens your defence but weakens your damage.'),
               'worse': ('Şu anki eşyan bu build için daha uygun.', 'Your current item suits this build better.'), 'same': ('Build\'in açısından belirgin bir fark yok.', 'No clear difference for your build.'),
               'mixed': ('Kazanç ve kayıp aynı alanda; hangisinin ağır bastığı metinden söylenemez.', 'You gain and lose in the same area; the text cannot tell which weighs more.'),
               'lack': ('Takarsan başka bir şartın karşılanmaz.', 'If you wear it, another requirement is no longer met.'), 'unknown': ('Veri yetersiz olduğu için kesin karşılaştırma yapılamıyor.', 'There is not enough data for a firm comparison.')}[key]
        return key, t(*say), reasons

    # ---------- genel özet ----------
    def overview(self, request):
        """{op: 'gear'}: build bağlamı, savunma dağılımı ve hangi yuvadan başlanacağı."""
        c = self.look(request)
        t, lang, n = c['t'], c['lang'], c['nature']
        shares = {}
        rows = [self.state(slot, request, c) for slot in SLOT_NAME if not slot.endswith('2') or slot.startswith('ring') or c['load'].get(slot)]
        rows = [r for r in rows if r]
        spread = self.spread(c, rows)
        self.order(c, rows, spread)
        facts = [{'key': k, 'name': name, 'value': c['char'].get(k)} for k, name in (('level', t('Seviye', 'Level')), ('life', 'Life'), ('mana', 'Mana'), ('es', 'Energy Shield'), ('spirit', 'Spirit'), *ATTRS)]
        words = {'attack': 'Attack', 'spell': 'Spell', 'melee': 'Melee', 'projectile': 'Projectile', 'area': 'AoE', 'strike': 'Strike', 'slam': 'Slam', 'hits': 'Hit', 'dot': 'Damage over Time', 'minion': 'Minion', 'totem': 'Totem', 'triggered': 'Trigger'}
        return {'main': c['main'] and {'name': c['main']['name'], 'weapon': c['main']['weapon'], 'types': c['damage']['types'], 'nature': [w for k, w in words.items() if n.get(k)], 'crit': n.get('crit'), 'cooldown': n.get('cooldown') or 0,
                                       'ailments': [e['name'] for e in c['damage']['effects'] if e['ok']]},
                'moved': {k: v for k, v in (c['damage'].get('moved') or {}).items()}, 'pools': [{'pool': p, 'who': name, 'line': self.text(line, lang)} for name, line, _, p in c['pools']], 'facts': facts, 'unknown': [f['name'] for f in facts if f['value'] is None],
                'guards': sorted(c['guards']), 'guardFrom': c['guard_from'], 'goal': c['goal'], 'needs': [r for r in c['need'].values() if r['need']], 'res': c['res'], 'spread': spread, 'slots': rows, 'loose': [{'key': k, 'name': name, 'group': g} for g, names in LOOSE.items() for k, name in names]}

    def state(self, slot, request, c):
        """Tek yuvanın durumu: rank 0 build çalışmıyor · 1 çelişki ya da şart eksik · 2-3 boş yuva · 3.5 dolu yuvada kapanması gereken eksik · 4 eşyanın çoğu boşa · 5 karışık · 8 build'in temeli · 9 iyi. Eksiklerin hangi yuvaya düştüğünü spread() / order() yazar."""
        t, item, locked = c['t'], c['load'].get(slot) if slot in HANDS else None, slot in c['locks']
        if slot not in HANDS:
            raw = (request.get('loadout') or {}).get('items') or []
            found = next((r for r in raw if isinstance(r, dict) and r.get('part') == slot), None)
            item = self.d.item(found) if found else None
        if slot == 'off' and not item and c['load']['main'] and not any(ok == 'yes' for _, _, ok, _ in self.kinds(slot, request, c)):
            return None                                          # iki elli silah: yan el zaten dolu
        key = WORN.get(slot) or (TYPE_SLOT.get(item['type'], '') if item else '')
        why, rank, judged = [], 9, []
        if item:
            judged = [(line, self.judge(line, c, key, self.is_local(line, key))) for line in item['lines']]
            wear = self.wear(item, slot, {**c, 'need': {k: {**v, 'have': c['char'].get(k)} for k, v in c['need'].items()}})
            if wear['ok'] is False:
                rank = 0
                why += wear['say']
        main = c['main']
        if slot == 'main' and main and main['weapon'] and (not item or item['type'] not in re.split(r', | & | or ', main['weapon'])):
            rank = 0
            why.append(t(f'{main["name"]} için {main["weapon"]} gerekiyor.', f'{main["name"]} needs {main["weapon"]}.'))
        has = resists(item['lines']) if item else dict.fromkeys(ELEMENTS, 0)
        bad = [line for line, j in judged if j['cls'] in ('none', 'clash')]
        good = [line for line, j in judged if j['cls'] in ('must', 'high', 'useful')]
        if not item:
            rank = min(rank, 3)
            why.insert(0, t('Yuva boş.', 'The slot is empty.'))
        elif item['lines'] and len(good) <= 1:
            rank = min(rank, 4)
            why.append(t(f'{len(item["lines"])} satırından {len(good)} tanesi build\'ine işliyor.', f'{len(good)} of its {len(item["lines"])} lines work for your build.'))
        elif bad and len(bad) >= len(good):
            rank = min(rank, 5)
            why.append(t(f'{len(bad)} satırı bu build\'de boşa gidiyor.', f'{len(bad)} of its lines are wasted in this build.'))
        clash = [j['why'] for _, j in judged if j['cls'] == 'clash']
        if clash:
            rank = min(rank, 1)
            why = clash + why
        hold = self.b.gate.see(c, item, slot, c['lang']) if item and self.b.gate.bars(item) else None
        if hold and hold['status'] in ('blocked', 'partial'):
            rank = 0 if hold['status'] == 'blocked' else min(rank, 1)
            why = [hold['text']] + why
        core = self.core(item, judged, slot, key, request, c) if item and not (hold and hold['status'] == 'blocked') else None
        if core:
            if rank == 0 and wear['ok'] is False:
                why.append(t(f'Build\'in temeli bu eşya ("{core}"): değiştirmek yerine önce şartını karşıla.', f'Your build is based on this item ("{core}"): meet its requirement before you think of replacing it.'))
            elif rank > 1:
                rank, why = 8, [t(f'Build\'in temeli: "{core}". Rare bir eşyada çıkmaz; değiştirmeni önermiyoruz.', f'Your build is based on it: "{core}". A Rare cannot roll this; we do not suggest replacing it.')]
        return {'slot': slot, 'core': core or '', 'open': not item, 'key': key or WORN.get(slot) or '', 'name': SLOT_NAME[slot][1 if c['lang'] == 'en' else 0], 'item': item and item['name'], 'rank': rank, 'level': 'block' if rank < 1 else 'need' if rank < 2 else 'gap' if rank < 4 else 'weak' if rank < 6 else 'core' if core else 'ok', 'why': why[:3],
                'good': len(good), 'bad': len(bad), 'weak': len(bad), 'total': len(judged), 'locked': locked, 'has': [el for el, v in has.items() if v], 'waste': [self.text(line, c['lang']) for line in bad[:4]]}

    def core(self, item, judged, slot, key, request, c):
        """Eşya build'in temeli mi: hasara çevirme, sonucu değiştiren dönüşüm, kullanılan skill'i veren satır ya da ana skill'e işleyen ve Rare'de çıkmayan bir mekanizma. Satırı döner, yoksa ''."""
        mine = {s['name'] for s in ([c['main']] if c['main'] else []) + [p['s'] for p in c['picks']]}
        for line, j in judged:
            if j['cls'] == 'none':
                continue
            grant = re.match(r'^Grants Skill: (?:Level \([\d-]+\) |Level \d+ )?(.+)$', line)
            if gearrules.scaling([(item['name'], line)]) and c['main'] or grant and grant.group(1) in mine or line in self.ix.keystones:
                return line
            if item['name'] in self.d.uniques and j['kind'] == 'offence' and j['trust'] in ('text', 'rule') and j['cls'] in ('must', 'high', 'useful') and shape(line) not in self.where and not re.match(r'^(?:[+-]|\S+ (?:increased|reduced|more|less) |Adds )', line):
                return line
        turn = next((line for line, j in judged if j['cls'] != 'none' and (linerules.converts(line) or {}).get('kind') == 'damage'), '')
        if turn and c['main']:
            bare = self.look(request, slot, {'name': item['type'], 'type': item['type']} if slot in HANDS else None)
            return turn if set(bare['damage']['types']) != set(c['damage']['types']) else ''
        return ''

    def spread(self, c, rows):
        """Eksik nitelik ve dirençlerin yuvalara dağılımı, bütün ekipmana birlikte bakarak: önce boş yuvalar, sonra çoğu satırı boşa giden eşyalar, sonra diğerleri.
        Kilitli ve build'in temeli olan eşyaya dokunulmaz. Karakter seviyesindeki en iyi kademenin ortası kadar. Bir öneridir, build'e yazılmaz."""
        t, level, used, out, wants = c['t'], c['char'].get('level'), {}, [], []
        line = SEQUENCE.get(c['goal'], SEQUENCE[''])
        free = [r for r in rows if not r['locked'] and not r['core'] and r['slot'] in WORN]
        free.sort(key=lambda r: (0 if r['open'] else 1 if r['rank'] <= 5 else 2, line.index(r['slot'])))
        left = {el: r['short'] for el, r in c['res'].items()}
        asks = [('need', k, r['name'], r['short'], rf'^\+\S+ to {r["name"]}$') for k, r in c['need'].items() if r['short']] + [('res', el, c['res'][el]['name'], left[el], rf'^\+\S+% to {el.title()} Resistance$') for el in sorted(left, key=lambda el: (el == 'chaos', -left[el])) if left[el] > 0]          # Chaos plana girer ama önce üç element kapanır
        for what, el, name, short, pattern in asks:
            for r in free:
                if short <= 0:
                    break
                if what == 'res' and el in r['has'] or used.get(r['slot'], 0) >= 2:       # üç son ekten biri başka işe kalsın
                    continue
                mod = next((m for m in self.slots[WORN[r['slot']]]['mods'] if re.search(pattern, m['tiers'][-1]['text'])), None)
                tiers = [x for x in (mod or {'tiers': []})['tiers'] if not level or x['lvl'] <= level]
                if tiers:
                    give = round(min(short, values(tiers[-1]['text'])[0]))
                    used[r['slot']] = used.get(r['slot'], 0) + 1
                    short -= give
                    out.append({'slot': r['slot'], 'name': r['name'], 'element': el, 'points': give, 'what': what, 'label': name})
            if what == 'res':
                left[el] = short
            elif short > 0:
                wants.append({'name': name, 'short': short})
        return {'rows': out, 'left': {el: v for el, v in left.items() if v > 0}, 'needs': wants, 'empty': sum(r['open'] for r in free), 'sure': all(r['from'] == 'char' for r in c['res'].values())}

    def order(self, c, rows, spread):
        """Dağılımı yuvaların nedenine yazar ve sırayı kurar: çalışmayan parça, eksik şart, boş yuva, sonra zayıf eşya; temel ve kilitli eşya en sonda."""
        t, line = c['t'], SEQUENCE.get(c['goal'], SEQUENCE[''])
        for r in rows:
            mine = [x for x in spread['rows'] if x['slot'] == r['slot']]
            for what, empty, full, tr, en in (('res', 2, 3.5, 'Eksik direncin burada kapanabilir', 'Your missing resistance can be covered here'), ('need', 1, 3.2, 'Karşılanmayan şart burada kapanabilir', 'An unmet requirement can be covered here')):
                part = [x for x in mine if x['what'] == what]
                if part:
                    r['rank'] = min(r['rank'], empty if r['open'] else full)
                    said = ', '.join(f'{x["label"]} +{x["points"]}' + ('%' if what == 'res' else '') for x in part)
                    r['why'].insert(1 if r['open'] else 0, t(f'{tr}: {said}.', f'{en}: {said}.') + ('' if r['open'] else t(' Boş yuvalar buna yetmiyor.', ' Your empty slots are not enough.') if spread['empty'] else t(' Boş yuvan yok.', ' You have no empty slot.')))
            if r['open']:
                r['why'].append(self.job(r['slot'], r['key'], c['lang']))
            elif r['rank'] == 9:
                r['why'] = r['why'] or [t('Belirgin bir eksik görünmüyor.', 'No clear gap is visible.')]
            r['why'] = r['why'][:3]
            r['level'] = 'block' if r['rank'] < 1 else 'need' if r['rank'] < 2 else 'gap' if r['rank'] < 4 else 'weak' if r['rank'] < 6 else 'core' if r['core'] else 'ok'
        rows.sort(key=lambda r: (r['locked'], r['rank'] if r['rank'] < 2 or not r['open'] else 2, -r['weak'], line.index(r['slot'])))

    def handle(self, request):
        return {'gear': self.overview, 'rare': self.rare, 'uniques': self.uniques, 'versus': self.versus, 'gate': self.gate, 'gates': self.gates}[request['op']](request)

    # ---------- uyumluluk kapısı ----------
    def gate(self, request):
        """{op: 'gate', slot, item}: tek eşyanın hükmü (gate.Gate.see), nedenleriyle."""
        slot = str(request.get('slot') or '')
        item = slot in SLOT_NAME and self.b.gate.item(request.get('item'), slot)
        return self.b.gate.see(self.look(request), item, slot, 'en' if request.get('lang') == 'en' else 'tr') if item else None

    def gates(self, request):
        """{op: 'gates', slot}: o yuvaya takılabilecek bütün unique ve tabanların durumu; listede uymayanlar gizlenir ya da işaretlenir. {'rows': {'unique:Ad' | 'base:Ad': durum}}."""
        slot = str(request.get('slot') or '')
        if slot not in SLOT_NAME:
            return None
        c, kinds, rows = self.look(request), {'weapon', 'offhand'} if HANDS.get(slot) == 'offhand' else {HANDS.get(slot) or WORN.get(slot)}, {}
        for key, pool, field in (('unique', self.d.uniques, 'name'), ('base', self.d.bases, 'base')):
            for name, u in pool.items():
                if u['slot'] in kinds:
                    item = self.b.gate.item({field: name}, slot)
                    if item and (HANDS.get(slot) or self.b.gate.bars(item)):
                        got = self.b.gate.see(c, item, slot, 'en', brief=True)['status']
                        if got in ('blocked', 'partial'):
                            rows[f'{key}:{name}'] = got
        return {'slot': slot, 'main': c['main'] and c['main']['name'], 'rows': rows}
