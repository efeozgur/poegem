"""Build keşfi: silahtan başlayan akış (/mekanik?s=silah) ve oynayış tarzları. mechanics.Index'in üstünde çalışır.

Silah uyumu gem'in kendi silah şartından gelir; hasar türü etiketten değil, dönüşüm satırlarından hesaplanır. DPS ya da güç sıralaması
yapılmaz: puanlar yalnız "bu yöne ne kadar değiniyor" sıralamasıdır. Bilinmeyen satır tahmin edilmez, 'okunamadı' diye döner.
"""
import functools
import re
from collections import deque

import conditions
import gearrules
import linerules
import mechrules as rules
import playloop
import relevance

# tür -> (Türkçe, İngilizce, el sayısı, yakın dövüş mü, martial mı, mod metnindeki sözcük)
WEAPONS = {
    'One Hand Mace': ('Tek elli topuz', 'One Hand Mace', 1, True, True, 'Mace'), 'Two Hand Mace': ('İki elli topuz', 'Two Hand Mace', 2, True, True, 'Mace'),
    'One Hand Sword': ('Tek elli kılıç', 'One Hand Sword', 1, True, True, 'Sword'), 'Two Hand Sword': ('İki elli kılıç', 'Two Hand Sword', 2, True, True, 'Sword'),
    'One Hand Axe': ('Tek elli balta', 'One Hand Axe', 1, True, True, 'Axe'), 'Two Hand Axe': ('İki elli balta', 'Two Hand Axe', 2, True, True, 'Axe'),
    'Spear': ('Mızrak', 'Spear', 1, True, True, 'Spear'), 'Quarterstaff': ('Quarterstaff', 'Quarterstaff', 2, True, True, 'Quarterstaff'),
    'Dagger': ('Hançer', 'Dagger', 1, True, True, 'Dagger'), 'Claw': ('Pençe', 'Claw', 1, True, True, 'Claw'), 'Flail': ('Flail', 'Flail', 1, True, True, 'Flail'),
    'Talisman': ('Talisman', 'Talisman', 2, True, True, 'Talisman'), 'Bow': ('Yay', 'Bow', 2, False, True, 'Bow'),
    'Crossbow': ('Arbalet', 'Crossbow', 2, False, True, 'Crossbow'), 'Wand': ('Wand', 'Wand', 1, False, False, 'Wand'),
    'Staff': ('Asa (Staff)', 'Staff', 2, False, False, 'Staff'), 'Sceptre': ('Sceptre', 'Sceptre', 1, False, False, 'Sceptre'),
    'Trap': ('Tuzak', 'Trap', 2, False, True, 'Trap'),
}
OFFHANDS = {'Shield': ('Kalkan', 'Shield'), 'Buckler': ('Buckler (Parry kalkanı)', 'Buckler'), 'Focus': ('Focus', 'Focus'), 'Quiver': ('Sadak (Quiver)', 'Quiver')}
CLASS_NAMES = {'Warstaff': 'Quarterstaff', 'TrapTool': 'Trap', 'TowerShield': 'Shield', 'CrestShield': 'Shield', 'Targe': 'Shield'}
GIANT = {'Two Hand Mace', 'Two Hand Axe', 'Two Hand Sword'}         # Giant's Blood'ın tek ele indirdikleri
DAMAGE = ('Physical', 'Fire', 'Cold', 'Lightning', 'Chaos')
IMMUNE = re.compile(r"^(?:You are )?Immune to |^(?:You )?[Cc]annot be (?:Frozen|Chilled|Ignited|Shocked|Poisoned|Stunned|Electrocuted|Cursed|Blinded|Maimed|Knocked|Heavy)|^Unaffected by |^(?:Bleeding|Poison|Corrupted Blood) cannot be inflicted on you")
LAW = re.compile(r'^(?:Your )?[Mm]aximum (Life|Mana|Energy Shield) is (\d+)|^You have no (?:maximum )?(Life|Mana|Energy Shield|Spirit)\b')
ELEMENTAL = ('Fire', 'Cold', 'Lightning')
ANY = '|'.join(DAMAGE)


def item_type(name):
    """Oyundaki 'Item Class' (Two Hand Maces, Quarterstaves...) ya da item_art sınıfı -> WEAPONS / OFFHANDS anahtarı, yoksa ''."""
    name = CLASS_NAMES.get(name, name or '')
    for key in (name, 'Quarterstaff' if name == 'Quarterstaves' else 'Staff' if name == 'Staves' else 'Focus' if name == 'Foci' else re.sub(r's$', '', name)):
        if key in WEAPONS or key in OFFHANDS:
            return key
    return ''


def kinds(classes, bases):
    """{taban adı: silah türü}. classes: item_art.json 'classes', bases: catalog.json 'bases'."""
    out = {b['name']: item_type('Quarterstaff' if b['type'] == 'Staff' and 'Quarterstaff' in b['name'] else b['type']) for b in bases if b.get('slot') in ('weapon', 'offhand')}
    out.update({name: item_type(kind) for name, kind in classes.items() if item_type(kind)})
    return {name: kind for name, kind in out.items() if kind}


def numbers(line):
    """Satırdaki aralıkların ortası: 'Adds (150-200) to (350-400)' -> [175, 375]."""
    return [(float(a) + float(b)) / 2 if b else float(a) for a, b in re.findall(r'(\d+(?:\.\d+)?)(?:-(\d+(?:\.\d+)?))?', line)]


# ---------- silah uyumu ----------
def usable(need, main, off='', dual=False):
    """Skill'in silah şartı bu kuşanımla sağlanıyor mu: 'yes', 'no' ya da eksik parça ('Shield', 'Buckler', 'dual', 'unarmed')."""
    if not need:
        return 'yes'
    melee, martial = main in WEAPONS and WEAPONS[main][3], main in WEAPONS and WEAPONS[main][4]
    missing = 'no'
    for part in re.split(r', | or ', need):
        part = part.strip()
        if part in ('Unarmed',):
            missing = 'unarmed' if missing == 'no' and not main else missing
            if not main:
                return 'yes'
        elif part.startswith('Any') and 'Shield' not in part:
            if martial and ('Melee' not in part or melee) and not ('non-Talisman' in part and main == 'Talisman'):
                return 'yes'
        elif 'Shield' in part and '&' not in part:
            if off == 'Shield' or (off == 'Buckler' and part == 'Any Shield'):
                return 'yes'
            if not off and main and WEAPONS.get(main, (0, 0, 2))[2] == 1:
                missing = 'Shield'
        elif '& Parrying Shield' in part:
            if main == part.split(' &')[0]:
                if off == 'Buckler':
                    return 'yes'
                missing = 'Buckler' if not off else missing
        elif part.startswith('Dual '):
            one = part[5:].rstrip('s')
            if main in (one, 'One Hand ' + one):
                if dual:
                    return 'yes'
                missing = 'dual' if not off else missing
        elif part == main:
            return 'yes'
    return missing


CATEGORIES = {     # anahtar -> (Türkçe, İngilizce); sıra ekrandaki sıradır
    'main': ('Ana saldırı', 'Main attack'), 'granted': ('Eşyanın verdiği', 'Granted by your gear'), 'burst': ('Kaynak ya da cooldown bekleyen', 'Waits for a resource or cooldown'),
    'payoff': ('Sonucu toplayan', 'Payoff'), 'producer': ('Kaynak üreten', 'Resource producer'), 'prep': ('Hazırlayıcı', 'Setup'), 'movement': ('Hareket', 'Movement'), 'defence': ('Savunma', 'Defence'),
    'spirit': ('Spirit skill\'i', 'Spirit skill'), 'buff': ('Buff', 'Buff'), 'curse': ('Curse / Mark', 'Curse / Mark'),
    'free': ('Silahtan bağımsız', 'Does not use your weapon'), 'conditional': ('Ek parça isteyen', 'Needs another piece'),
}
# Skill'in bu kuşanımdaki görevleri (birden çok olabilir).
ROLES = {'weapon': ('Silahın özel gücünden yararlanır', 'Uses the weapon\'s special power'), 'convert': ('Dönüşümden yararlanır', 'Uses the conversion'), 'producer': ('Kaynak üretir', 'Makes a resource'),
         'setup': ('Mekanik hazırlar', 'Sets up a mechanic'), 'main': ('Ana hasar', 'Main damage'), 'second': ('İkincil hasar', 'Secondary damage'), 'burst': ('Burst / cooldown', 'Burst / cooldown'),
         'defence': ('Savunma', 'Defence'), 'free': ('Silahtan bağımsız', 'Does not use your weapon')}
CHARGES = {'rage', 'power', 'frenzy', 'endurance', 'fire_infusion', 'cold_infusion', 'lightning_infusion', 'glory', 'combo', 'flask', 'charm'}


def waits(s):
    """Skill, kaynağı dolmadan hiç kullanılamıyor mu (Glory, charge)."""
    return any(set(events) & set(rules.RESOURCES) for events in conditions.must(s))


def made_by_text(s, events):
    return any(f['rel'] == 'produces' and f['event'] in events and f['conf'] == 'text' for f in s['facts'])


def category(s, status):
    """Skill'in listedeki yeri. s: Index kaynağı."""
    tags = set(s['tags'])
    if status not in ('yes', 'set2'):
        return 'conditional'
    if tags & {'Curse', 'Mark'} or s['type'] == 'Mark':
        return 'curse'
    if s['spirit']:
        return 'spirit'
    if s['type'] == 'Blocking':
        return 'defence'
    if s['type'] in ('Buff', 'Warcry', 'Banner', 'Link'):
        return 'buff'
    if 'Travel' in tags:
        return 'movement'
    if not s['weapon']:
        return 'free'
    if waits(s) or s['cooldown']:
        return 'burst'
    if any(f['rel'] == 'consumes' and f['event'] in rules.LASTING for f in s['facts']):
        return 'payoff'
    if made_by_text(s, CHARGES):
        return 'producer'
    return 'prep' if made_by_text(s, rules.LASTING - CHARGES) else 'main'


# ---------- hasar dönüşümü ----------
AID = re.compile(r'\bincreased\b|\bmore\b|\bGain|\bExtra\b|Penetrat|Resistance|Exposure')      # yardımcı skill'in sana verdiği fayda (kendi vurduğu hasar değil)
SKILL_CONVERT = re.compile(rf'(?:Converts? |^)(\d+)% of (?:[A-Z][a-z]+ )??({ANY}|Elemental) [Dd]amage (?:Converted )?to ({ANY})')      # "100% of Explosion Physical Damage Converted to Cold Damage" da aynı şeydir
ITEM_CONVERT = (re.compile(rf'\(?([\d.-]+)\)?% of (?:({ANY}|Elemental) )?[Dd]amage Converted to ({ANY})', re.I),
                re.compile(rf'Converts? \(?([\d.-]+)\)?% of (?:({ANY}|Elemental) )?Damage (?:with (\w+) Skills )?to ({ANY})', re.I))
SPELL_CONVERT = re.compile(rf'({ANY}) Spells Convert (\d+)% of ({ANY}) Damage to ({ANY})')
EXTRA = re.compile(rf'^(?:Attacks with this Weapon )?Gain \(?([\d.-]+)\)?% of (?:({ANY}|Elemental) )?[Dd]amage as Extra ({ANY}) [Dd]amage(.*)$', re.I)
EACH = re.compile(r'Gain \(?([\d.-]+)\)?% of Physical damage as extra damage of each Element', re.I)
LOCAL_ADD = re.compile(rf'^Adds (.+?) to (.+?) ({ANY}) Damage(?: to Attacks)?$')


def shift(pool, moves):
    """Eşzamanlı dönüşüm: [(kaynak tür, hedef, yüzde)]; bir türün toplamı %100'ü aşarsa oranla küçültülür."""
    out = dict.fromkeys(DAMAGE, 0.0)
    for kind, amount in pool.items():
        mine = [(to, share) for source, to, share in moves if source == kind and to != kind]
        total = sum(share for _, share in mine)
        scale = 100 / total if total > 100 else 1
        for to, share in mine:
            out[to] += amount * share * scale / 100
        out[kind] += amount * (1 - min(total, 100) / 100)
    return out


def shares(pool):
    total = sum(pool.values())
    return {kind: round(100 * amount / total) for kind, amount in pool.items() if total and amount / total >= 0.005}


def spread(kind, to, share):
    return [(source, to, share) for source in (ELEMENTAL if kind == 'Elemental' else (kind,) if kind else DAMAGE)]


def weapon_pool(weapon, mana=0, others=()):
    """(taban, eklenen, bilinen mi): silahın vuruş başına düz hasarı ve ona eklenenler, türlere göre. Yapıştırılan eşyada kendi sayıları, yoksa taban + mod ortası.
    others: diğer kuşanılanların satırları ('Adds ... to Attacks')."""
    base, added = dict.fromkeys(DAMAGE, 0.0), dict.fromkeys(DAMAGE, 0.0)
    if not weapon:
        return base, added, False
    if weapon.get('damage'):
        base.update({k: float(v) for k, v in weapon['damage'].items() if k in base})
        known = True
    else:
        low, high = weapon.get('values', {}).get('PhysicalMin'), weapon.get('values', {}).get('PhysicalMax')
        known = low is not None
        # Tabanın sayıları yoksa türün en iyi tabanı yer tutar: hangi türlerin çıktığı bilinir, oranı bilinmez (known=False).
        base['Physical'] = ((low or 0) + (high or 0)) / 2 if known else weapon.get('typical') or 0
        for line in weapon['lines']:
            found = LOCAL_ADD.match(line)
            if found:
                added[found.group(3)] += sum(numbers(line)) / 2
        grow = sum(numbers(line)[0] for line in weapon['lines'] if re.match(r'^\(?[\d.-]+\)?% increased Physical Damage$', line))
        polish = (1 + grow / 100) * (1 + (weapon.get('quality') or 0) / 100)          # silahın kendi artışı ve kalitesi, tabana ve silahın üstündeki eklenene birlikte işler (Path of Building 2, Item.lua)
        base['Physical'] *= polish
        added['Physical'] *= polish
        if 'No Physical Damage' in weapon['lines']:
            base['Physical'] = 0.0
    for line in others:
        found = LOCAL_ADD.match(line)
        if found and line.endswith('to Attacks'):
            added[found.group(3)] += sum(numbers(line)) / 2
    for line in weapon['lines']:                       # "Added Cold Damage equal to (6-8)% to (10-12)% of maximum Mana"
        found = re.search(rf'Added ({ANY}) Damage equal to .* of maximum Mana', line)
        if found:                                      # Mana girilmediyse tür yine çıkar ama oran bilinmez
            added[found.group(1)] += (mana or 100) * sum(numbers(line)) / 2 / 100
            known = known and bool(mana)
    return base, added, known


@functools.lru_cache(maxsize=4000)
def _inflicted(event, lines, kind):
    """Kuşanımın satırları bu durum için ne diyor (skill'den bağımsız): (besleyen, kapatan türler, verenler, yasak mı). Dönen sözlükler ortaktır."""
    gained, closed = linerules.feeders(event, [line for _, line in lines])      # "Cold Damage ... Contributes to Ignite instead of Freeze Buildup" Cold'un Freeze'ini kapatır
    worn = sorted((row for row in ((source, line, linerules.inflicts(line, event)) for source, line in lines) if row[2] and row[2]['to'] == 'enemy' and row[2]['by'] == 'you' and linerules.fits(row[1], kind)), key=lambda row: (row[2]['when'], row[2]['how'] != 'sure'))
    return frozenset(gained), frozenset(closed), tuple(worn), any(event in linerules.withheld(line) for _, line in lines)


def ailments(types, struck, parts, texts, lines, attack):
    """Son hasar türlerinin durum etkileri: [{name, event, how, ok, term, text, from, by, line}]. 'Verebilir' ile 'kesin verir' ayrıdır.
    struck: gerçekten Hit yapan bileşenlerin türleri; kendiliğinden oluşan etkiler (Cold -> Chill) yalnız bunlardan doğar. "Vurmuş gibi" etki veren bileşen ayrı söylenir.
    from: 'skill' kendi metni uygular, 'phantom' vurmadan uygular, 'item' giydiğin bir parça verir, 'natural' Hit'ten doğar, 'none' kaynağı yok. Satırın hedefi sensen kaynak sayılmaz (linerules.inflicts)."""
    out, kind = [], 'Attack' if attack else 'Spell'
    for name, event in rules.AILMENT_EVENT.items():
        kinds, how, term, tr, en = rules.INNATE[event]
        gained, closed, worn, banned = _inflicted(event, tuple(lines), kind)
        feeds = set(kinds) - closed | gained
        read = lambda label, line: (label, line, linerules.inflicts(line, event))
        own = [row for row in [read(p['label'], line) for p in parts for line in p['text']] + [read('', line) for line in texts] if row[2] and row[2]['to'] == 'enemy']
        own.sort(key=lambda row: (row[2]['how'] != 'as_though', row[2]['when'], not row[0]))
        fixed = any('as though dealing' in line for _, line, _ in own)              # kendi sabit hasarından hesaplanır, silahın türüne bakmaz
        if not feeds & set(types) and not fixed:
            continue
        if banned:              # giydiğin bir parça bu durumu vermeni yasaklıyor
            continue
        free = {k for p in parts if p['hits'] and not any(linerules.forbids(line, event) for line in p['text']) for k in p['types']}
        natural = how != 'source' and bool(feeds & free)
        row = {'name': name, 'event': event, 'how': how, 'term': term, 'ok': True, 'by': '', 'line': ''}
        if own:
            label, line, found = own[0]
            row['line'] = line
            if found['how'] == 'as_though':
                also = any(p['hits'] for p in parts)
                row.update({'from': 'phantom', 'text': (f'Skill bunu kendisi uygular. {label or "Bu parça"} Hit yapmaz, "vurmuş gibi" {name} verir: Hit\'e bağlı etkiler (Leech, Stun) o parçadan gelmez.' + (' Skill\'in vuran parçası ayrıdır.' if also else ''),
                                                        f'The skill applies it itself. {label or "This part"} does not Hit; it applies {name} as though it did, so effects that need a Hit (Leech, Stun) do not come from that part.' + (' The part that Hits is separate.' if also else ''))})
            elif found['how'] == 'chance':
                row.update({'from': 'skill', 'text': ('Skill\'in kendi metni şans verir; her vuruşta garanti değildir.', 'The skill\'s own text gives a chance; it is not guaranteed on every hit.')})
            else:
                row.update({'from': 'skill', 'text': ('Skill bunu kendisi uygular; ayrıca bir kaynak gerekmez.' + (' Metnindeki koşula bağlıdır.' if found['when'] else ''), 'The skill applies it itself; you need no other source.' + (' It depends on the condition in its text.' if found['when'] else ''))})
        elif natural:
            row.update({'from': 'natural', 'text': (tr, en)})
        elif worn and (feeds & free or not parts):
            source, line, found = worn[0]
            always = found['how'] == 'sure' and not found['when']
            row.update({'from': 'item', 'by': source, 'line': line, 'text': (f'Kaynağı {source}: ' + ('her uygun Hit\'te verir.' if always else 'şansla ya da koşulla verir, garanti değildir.'), f'It comes from {source}: ' + ('on every matching Hit.' if always else 'by chance or under a condition, not guaranteed.'))})
        elif how == 'source' and feeds & free:
            row.update({'from': 'none', 'ok': False, 'text': (tr, en)})
        else:                                        # hasar türü tutuyor ama vuran bileşen yok ya da metni yasaklıyor
            continue
        out.append(row)
    return out


# "Convert" yazan ama hasarı değiştirmeyen satırlar: linerules.converts türünü söyler, metin o türe göredir.
TURNS = {
    'leech': (('Leech\'in neyi doldurduğunu değiştirir. Hasarının türüne dokunmaz.', 'Leech miktarını artıran satırlar ve dolan havuzun büyüklüğü.', 'Leech yoksa ya da dolan havuz sende yoksa hiçbir şey yapmaz.', 'Leech ile başka bir havuzu doldurmak.'),
              ('Changes what your Leech refills. It does not touch your damage type.', 'Lines that raise the amount leeched, and the size of the pool it refills.', 'Does nothing without Leech, or without the pool it refills.', 'Refilling another pool with Leech.')),
    'cost': (('Skill bedelini başka bir kaynakla ödetir. Hasarının türüne dokunmaz.', 'Ödenen kaynağın havuzu ve geri kazanımı.', 'O kaynağı geri kazanamıyorsan seni zayıflatır.', 'Eski kaynağa yatırım yapmamak.'),
             ('Makes you pay skill costs with another resource. It does not touch your damage type.', 'The pool and the recovery of the resource you pay with.', 'It weakens you if you cannot recover that resource.', 'Not investing in the old resource.')),
    'recovery': (('Geri kazanımı başka bir havuza çevirir. Hasarının türüne dokunmaz.', 'O geri kazanımın kaynakları.', 'Geri kazanımın yoksa hiçbir şey yapmaz.', 'Bir yenilenmeyle başka bir havuzu doldurmak.'),
                 ('Turns one kind of recovery into another. It does not touch your damage type.', 'The sources of that recovery.', 'Does nothing without that recovery.', 'Refilling another pool with one kind of recovery.')),
    'pool': (('Bir havuzu ya da savunmayı başkasına çevirir: biri azalırken öteki büyür. Hasarının türüne dokunmaz.', 'Çevrilen değeri veren satırlar.', 'Çevrilen değer sende yoksa hiçbir şey yapmaz.', 'Bir savunmanın satırlarıyla ötekini büyütmek.'),
             ('Turns one pool or defence into another: one shrinks while the other grows. It does not touch your damage type.', 'Lines that give the value being converted.', 'Does nothing if you do not have that value.', 'Growing one defence with the lines of another.')),
    '': (('Bir şeyi başka bir şeye çevirir; hasarının türünü değiştirdiği yazmıyor.', 'Satırda yazan şeyi artırmak.', 'Satırda yazan şey sende yoksa işlemez.', '—'),
         ('Turns one thing into another; it does not say it changes your damage type.', 'Raising what the line names.', 'Does nothing if you do not have what the line names.', '—')),
}


class _Same:
    """Önbellek anahtarı: içeriği eşit olan iki istek aynıdır. value anahtarla birlikte yaşar, id() bu yüzden güvenlidir."""
    __slots__ = ('key', 'value', 'hash')

    def __init__(self, key, value):
        self.key, self.value, self.hash = key, value, hash(key)

    def __hash__(self):
        return self.hash

    def __eq__(self, other):
        return self.key == other.key


@functools.lru_cache(maxsize=20000)
def _turns(line):
    """Satır hasarın türüne dokunuyor mu (dönüşüm ya da ek hasar); dokunmayanlar _convert'te hiç denenmez."""
    return bool(any(p.search(line) for p in ITEM_CONVERT) or SPELL_CONVERT.search(line) or EXTRA.match(line) or EACH.search(line))


def convert(gem, weapon, lines, mana=0):
    """_convert'in önbellekli hali: bir öneri listesi aynı skill'i aynı kuşanımla binlerce kez sorar. Dönen sözlük ortaktır, DEĞİŞTİRİLMEZ."""
    rows = tuple((name, line) for name, line in lines)
    held = weapon and (weapon.get('name'), weapon.get('type'), weapon.get('quality'), weapon.get('typical'), tuple(weapon['lines']),
                       *(tuple(sorted((weapon.get(k) or {}).items())) for k in ('damage', 'values')))
    return _converted(_Same((id(gem), held or None, rows, mana), (gem, weapon, rows, mana)))


@functools.lru_cache(maxsize=1500)
def _converted(ask):
    return _convert(*ask.value)


def _convert(gem, weapon, lines, mana=0):
    """Skill'in son hasar türleri. Sıra: (1) skill'in kendi dönüşümü, (2) eşya/pasif dönüşümü ile 'ek hasar' aynı anda.
    lines: [(kaynak adı, satır)] kuşanılanların satırları. Etiketler ayrı döner: dönüşüm etiketi değiştirmiş sayılmaz.
    weapon / added / parts[].base-first-final: hasarın aşamaları; every: skill'in bütün alt bileşenleri ve son türleri."""
    attack = gem['type'] == 'Attack' or 'Attack' in gem['tags']
    word = WEAPONS[weapon['type']][5] if weapon and weapon.get('type') in WEAPONS else ''
    first_base, added, known = weapon_pool(weapon, mana, [line for name, line in lines if weapon and name != weapon.get('name')]) if attack else (dict.fromkeys(DAMAGE, 0.0), dict.fromkeys(DAMAGE, 0.0), False)
    base = {kind: first_base[kind] + added[kind] for kind in DAMAGE}
    if not attack:
        for kind in sorted(relevance.damage_types(gem)):
            base[kind] = 1.0
    elif not sum(base.values()):
        base['Physical'], known = 1.0, False
    moves, extra, notes, used = [], [], [], []
    for name, line in lines:
        if not _turns(line):
            continue
        for pattern in ITEM_CONVERT:
            found = pattern.search(line)
            if found:
                parts = found.groups()
                amount, kind, only, to = (*parts[:2], '', parts[2]) if len(parts) == 3 else parts
                if re.search(r'Bleed|Life|Mana|Spells', line) or (only and (only != word or not re.search(rf'\b{only}\b', gem.get('weapon') or ''))):
                    break
                moves += spread(kind and kind.title(), to.title(), numbers(amount)[0])
                used.append((name, line))
                break
        found = SPELL_CONVERT.search(line)
        if found and gem['type'] == 'Spell' and found.group(1) in gem['tags']:
            moves += spread(found.group(3), found.group(4), float(found.group(2)))
            used.append((name, line))
        found = EXTRA.match(line)
        if found and not (found.group(0).startswith('Attacks') and not attack):
            extra.append((spread(found.group(2) and found.group(2).title(), found.group(3).title(), numbers(found.group(1))[0]), name, line, found.group(4).strip()))
            used.append((name, line))
        found = EACH.search(line)
        if found and attack:
            extra += [([('Physical', to, numbers(found.group(1))[0])], name, line, '') for to in ELEMENTAL]
            used.append((name, line))
    # "Deal no Non-Fire Damage", "Deal no Elemental Damage": dönüşümden sonra geriye kalan yasak türler hiç verilmez.
    only = set(DAMAGE) - linerules.denied([line for _, line in lines])
    parts, every = [], []
    for effect in gem['effects']:
        for part in effect['sets']:
            rows = next(iter(part['lines'].values()), [])
            hit = linerules.lands(part, effect, rows)
            own = [(m.group(2), m.group(3), float(m.group(1))) for line in rows + [effect.get('description') or ''] for m in SKILL_CONVERT.finditer(line)]
            own = [move for kind, to, share in own for move in spread(kind, to, share)]
            first = shift(base, own)
            final = shift(first, moves)
            for gains, _, _, _ in extra:                # ek hasar, 2. adımdan önceki miktardan gelir ve o adımda dönüşmez
                for source, to, share in gains:
                    final[to] += first[source] * share / 100
            final = {kind: amount if kind in only else 0 for kind, amount in final.items()}
            row = {'label': part.get('label') or gem['name'], 'own': [[k, t, s] for k, t, s in own], 'base': shares(base), 'first': shares(first), 'final': shares(final)}
            if row['final']:
                every.append({'label': row['label'], 'types': list(row['final']), 'text': rows, 'hits': hit})
            if row['final'] and all(row['final'] != p['final'] or row['own'] != p['own'] for p in parts):
                parts.append(row)
        # Metni olmayan ama vuran bileşen (Poisonburst Arrow'un oku): türü skill'in ilk hali gibidir.
        if every and effect['sets'] and 'Hit' in (effect.get('kinds') or ()):
            named = {p.get('label') for p in effect['sets']}
            every += [{'label': label, 'types': [k for k in shares(shift(base, moves)) if k in only], 'text': [], 'hits': True} for label, hit in effect.get('parts') or () if hit and label not in named]
    types = [kind for kind in DAMAGE if any(kind in p['final'] for p in parts)]
    struck = [kind for kind in DAMAGE if any(p['hits'] and kind in p['types'] for p in every)]
    if moves and extra:
        notes.append('extra')
    if not known:
        notes.append('unknown')
    if any(cond for _, _, _, cond in extra):
        notes.append('conditional')
    tags = [t for t in gem['tags'] if t in DAMAGE]
    lost = [t for t in tags if t not in types]
    turned = {}                                         # skill'in kendi hasarından eşyaların çevirdiği: {tür: [yeni türler]}
    for kind, to, _ in moves:
        if any(p['first'].get(kind) for p in parts) and to not in turned.setdefault(kind, []):
            turned[kind].append(to)
    return {'tags': tags, 'types': types, 'lost': lost, 'moved': turned, 'known': known, 'parts': parts, 'notes': notes,
            'lines': list(dict.fromkeys(used)), 'weapon': shares(first_base) if attack and weapon else {}, 'added': shares(added) if attack else {}, 'every': every,
'struck': struck, 'hits': any(p['hits'] for p in every),
            'effects': (found := ailments(types, struck, every, [e.get('description') or '' for e in gem['effects']], lines, attack)),
            'ailments': [a['name'] for a in found if a['ok']]}


# ---------- silah modları ----------
MOD_CLASSES = {'damage': ('Hasar artışı', 'Damage scaling'), 'convert': ('Hasar dönüşümü', 'Conversion'), 'added': ('Ek hasar', 'Added damage'), 'crit': ('Kritik', 'Critical'),
               'resource': ('Kaynak', 'Resource'), 'speed': ('Hız', 'Speed'), 'ailment': ('Durum etkisi', 'Ailment'), 'trigger': ('Tetikleme', 'Trigger'),
               'granted': ('Verilen skill', 'Granted skill'), 'defence': ('Savunma', 'Defence'), 'pierce': ('Düşman savunmasını aşma', 'Bypassing enemy defences'), 'recovery': ('Yenilenme', 'Recovery'),
               'enabler': ('Kural açan', 'Enabler'), 'restrict': ('Kısıtlama', 'Restriction'), 'other': ('Diğer', 'Other')}
# (sınıf, düzenli ifade, etkilediği skill'ler, (ne yapar, ne güçlendirir, ne zaman işlemez, neyi açar) TR, aynısı EN). İlk uyan geçerlidir.
MODS = [(c, re.compile(p, re.I), who, tr, en) for c, p, who, tr, en in (
    ('granted', r'^Grants Skill', '', ('Silah bu skill\'i kendisi verir; gem olarak takılmaz.', 'Skill\'in kendi hasar türünü ve seviyesini artıran şeyler.', 'Silahı çıkarınca kaybolur. Kendi bedeli ve şartı varsa ayrıca sağlanmalı.', 'Ana skill\'in yanında ikinci bir hasar kaynağı.'),
     ('The weapon itself gives this skill; it is not socketed as a gem.', 'Anything that raises the damage type and level of that skill.', 'Gone when you take the weapon off. Its own cost and condition still apply.', 'A second damage source next to your main skill.')),
    ('convert', r'Convert', 'convert', ('Vurduğun hasarın türünü değiştirir.', 'Dönüşen kısım son türünün artışlarından yararlanır.', 'Yalnız Hit hasarına işler; Ignite gibi süreli hasarı çevirmez. Skill\'in kendi dönüşümünden sonra uygulanır.', 'Yeni türün durum etkileri ve artışları.'),
     ('Changes the type of the damage you hit with.', 'The converted part benefits from increases to its final type.', 'Applies to Hits only, not to damage over time such as Ignite. It comes after the skill\'s own conversion.', 'The ailments and increases of the new type.')),
    ('added', r'as Extra .*Damage|Added \w+ Damage equal|extra damage of each', 'attack', ('Vuruşuna ayrıca yeni türde hasar ekler.', 'Silahın hasarını ya da satırda yazan kaynağı artırmak.', 'Eklenen hasar aynı adımdaki dönüşümle bir daha dönüşmez.', 'Birden çok hasar türüyle oynama.'),
     ('Adds extra damage of another type to your hit.', 'More weapon damage, or more of the resource the line names.', 'The extra damage is not converted again by conversion in the same step.', 'Playing with more than one damage type.')),
    ('added', r'^Adds .*Damage', 'attack', ('Silahın her vuruşuna düz hasar ekler.', 'Saldırı hızı ve bu türün hasar artışları.', 'Silahı kullanmayan büyülere işlemez.', 'Bu türün durum etkileri.'),
     ('Adds flat damage to every hit of the weapon.', 'Attack speed and increases to this damage type.', 'Does nothing for spells, which do not use the weapon.', 'The ailments of this damage type.')),
    ('restrict', r'^No Physical|\bcannot\b|\breduced Spirit|reduced Attack Speed|^You take|damage taken', '', ('Bir bedel ya da kısıtlama getirir.', '—', 'Her zaman geçerlidir; planını buna göre yap.', '—'),
     ('A cost or restriction.', '—', 'Always applies; plan around it.', '—')),
    ('pierce', linerules.FOE.pattern, 'attack', ('Düşmanın direncini ya da zırhını aşmana yardım eder; seni korumaz.', 'Bu savunmanın azalttığı türde hasar vermek.', 'O türde hasar vermiyorsan işlemez.', 'Yüksek dirençli düşmanlara karşı daha çok hasar.'),
     ('Helps you get past enemy resistance or Armour; it does not protect you.', 'Dealing the damage type that defence reduces.', 'Does nothing if you do not deal that type.', 'More damage against enemies with high resistance.')),
    ('defence', r'taken from Mana before Life|Block|Armour|Evasion|Resistance|Stun Threshold', '', ('Daha zor ölmeni sağlar.', 'Aynı savunmanın diğer kaynakları.', 'Mana\'dan karşılanan hasar, skill bedeli için gereken Mana\'yı da yer.', 'Dayanıklı oynayış.'),
     ('Makes you harder to kill.', 'Other sources of the same defence.', 'Damage taken from Mana also eats the Mana you need for skill costs.', 'A sturdier play style.')),
    ('crit', r'Critical', 'attack', ('Kritik vuruşu güçlendirir ya da sıklaştırır.', 'Kritik şansı ile Critical Damage Bonus birbirini büyütür.', '"Cannot deal Critical Hits" yazan support ile işe yaramaz.', 'Kritikle tetiklenen skill\'ler.'),
     ('Makes critical hits stronger or more frequent.', 'Critical Hit Chance and Critical Damage Bonus feed each other.', 'Useless with a support that says "cannot deal Critical Hits".', 'Skills triggered by critical hits.')),
    ('resource', r'maximum (?:Mana|Life|Energy Shield)|\+.*Spirit|Mana Regeneration|per enemy killed|Rage|Charge|Glory', '', ('Kaynağını büyütür.', '"Kadar" ya da "of maximum" diyen her şey bu kaynakla büyür.', 'Tek başına hasar vermez; onu kullanan bir parça gerekir.', 'Kaynak biriktiren build\'ler.'),
     ('Grows one of your resources.', 'Anything that says "of maximum ..." grows with it.', 'Deals no damage alone; you need a piece that uses it.', 'Resource stacking builds.')),
    ('ailment', r'Bleed|Poison|Freez|Chill|Ignite|Shock|Flammab|Electrocut|Ailment|Exposure|Impale', '', ('Düşmana durum etkisi verir ya da onu güçlendirir.', 'Etkinin süresi, gücü ve verme şansı.', 'Doğru türde Hit hasarı vermiyorsan etki oluşmaz.', 'O durumu tüketen ya da ondan güçlenen skill\'ler.'),
     ('Inflicts an ailment or makes it stronger.', 'Its duration, magnitude and chance.', 'No ailment without Hit damage of the right type.', 'Skills that consume or benefit from that state.')),
    ('trigger', r'\bTrigger|\bon Hit\b|\bon Kill\b|when you|chance to', '', ('Bir şey olunca kendiliğinden çalışır.', 'Olayı daha sık yaratmak.', 'Cooldown\'ı varsa daha sık vurmak yetmez.', 'Kendiliğinden çalışan zincirler.'),
     ('Works on its own when something happens.', 'Causing the event more often.', 'With a cooldown, hitting faster is not enough.', 'Chains that run on their own.')),
    ('recovery', r'Leech|Life Regeneration|Recover|Life per', '', ('Vururken ya da zamanla iyileştirir.', 'Vuruş hasarı ve sıklığı.', 'Hasar vermediğin anda çoğu durur.', 'Yakın dövüşte ayakta kalma.'),
     ('Heals you as you hit or over time.', 'Damage per hit and hit rate.', 'Mostly stops while you deal no damage.', 'Staying alive in melee.')),
    ('speed', r'(?:Attack|Cast) Speed|Reload', 'attack', ('Daha sık vurursun.', 'Vuruş başına düz hasar.', 'Bedel de daha sık ödenir. Cooldown\'lı skill\'i hızlandırmaz.', 'Vuruş sayısına bağlı etkiler.'),
     ('You hit more often.', 'Flat damage per hit.', 'You also pay the cost more often. Does not shorten cooldowns.', 'Effects that count hits.')),
    ('enabler', r'one hand|instead|counts? as|Ignore|Contributes|Giant\'s Blood|You can|Level of all|additional (?:Arrow|Projectile)|fire .* additional', '', ('Oyunun normal kuralını değiştirir.', 'Bu kuralı kullanan skill\'ler ve eşyalar.', 'Kuralı kullanmayan build\'de boşa gider.', 'Normalde kurulamayan birleşimler.'),
     ('Changes a normal rule of the game.', 'Skills and items that use that rule.', 'Wasted in a build that does not use it.', 'Combinations that are normally impossible.')),
    ('damage', r'Damage', '', ('Verdiğin hasarı büyütür.', 'Silahın düz hasarı ile birlikte büyür.', 'Satırda yazan türden hasar vermiyorsan işlemez.', '—'),
     ('Raises the damage you deal.', 'Grows together with the flat damage of the weapon.', 'Does nothing if you do not deal that damage type.', '—')),
)]

# ---------- oynayış tarzları ----------
# anahtar -> ad ve açıklama (TR, EN), çekirdek olaylar, uygun son hasar türleri, 'proof': eşyanın bu yönü gerçekten desteklediğini gösteren satır,
# 'line': pasif/eşya önerirken bakılan satır, 'is': skill'in ne olduğu (basılı tutulan, minion). Ortak etiket hiçbir yerde puan getirmez.
STYLES = {
    'auto': {'name': ('Kendiliğinden hasar (Walking Simulator)', 'Walking Simulator'), 'say': ('Yürürken ya da vurulurken hasar kendiliğinden çıkar.', 'Damage happens on its own while you move or get hit.'),
             'core': ('auto', 'presence_damage', 'hit_taken'), 'proof': r'\bTrigger|when you are Hit|while moving,|Thorns', 'line': r'\bTrigger|when you are Hit|while moving|Thorns'},
    'one': {'name': ('Tek tuş (One Button)', 'One Button'), 'say': ('Tek bir skill\'e basarsın, gerisini support\'lar yapar.', 'You press one skill; supports do the rest.'),
            'core': ('hit', 'projectile', 'melee'), 'line': r'Attack Speed|Cast Speed|Level of all|additional', 'proof': r'(?:Attack|Cast) Speed|additional (?:Arrow|Projectile)', 'is': ('Repeatable', 'Sustained', 'Channelling')},
    'chain': {'name': ('Zincirleme patlama (Chain Explosion)', 'Chain Explosion'), 'say': ('Ölen ya da hazırlanan düşman patlar, patlama yayılır.', 'Dead or prepared enemies explode and it spreads.'),
              'core': ('kill_explosion', 'chain_explosion', 'corpse_explosion', 'corpse'), 'line': r'[Ee]xplo|on Kill|per enemy killed'},
    'freeze': {'name': ('Dondur ve parçala (Freeze & Shatter)', 'Freeze & Shatter'), 'say': ('Düşmanı dondurup savunmasızken vurursun.', 'Freeze enemies, then hit them while they are helpless.'),
               'core': ('freeze', 'chill', 'shatter', 'cold_infusion'), 'types': ('Cold',), 'line': r'Freez|Chill|Cold Damage|to Cold', 'proof': r'Freez|Chill'},
    'crit': {'name': ('Kritik vuruş (Critical Hit)', 'Critical Hit'), 'say': ('Seyrek ama çok güçlü vuruşların peşindesin.', 'You chase rare but huge hits.'),
             'core': ('crit',), 'line': r'Critical'},
    'bleed': {'name': ('Kanama (Bleeding)', 'Bleeding'), 'say': ('Vurup kanatır, düşman kaçtıkça erir.', 'Make them bleed; they melt as they move.'),
              'core': ('bleed', 'blood_loss', 'corrupted_blood'), 'types': ('Physical',), 'line': r'Bleed|Blood Loss|Physical Damage', 'proof': r'Bleed|Blood Loss'},
    'poison': {'name': ('Zehir (Poison)', 'Poison'), 'say': ('Zehir üst üste biner, sen uzaklaşırsın.', 'Poison stacks up while you walk away.'),
               'core': ('poison',), 'types': ('Physical', 'Chaos'), 'line': r'Poison|Chaos Damage', 'proof': r'Poison'},
    'ignite': {'name': ('Yakma (Ignite)', 'Ignite'), 'say': ('Güçlü tek bir vuruşla tutuşturur, yanmasını izlersin.', 'One strong hit sets them on fire.'),
               'core': ('ignite', 'fire_infusion'), 'types': ('Fire',), 'line': r'Ignit|Flammab|Fire Damage|Burning', 'proof': r'Ignit|Flammab|Burning'},
    'trigger': {'name': ('Otomatik tetikleme (Auto Trigger)', 'Auto Trigger'), 'say': ('Bir olay başka bir skill\'i senin yerine çalıştırır.', 'One event casts another skill for you.'),
                'core': ('trigger', 'energy'), 'line': r'\bTrigger|\bon Hit\b|\bon Kill\b|when you', 'proof': r'\bTrigger'},
    'minion': {'name': ('Minion ordusu (Minion Army)', 'Minion Army'), 'say': ('Sen geride durursun, ordun savaşır.', 'You stay back; your army fights.'),
               'core': ('minion_hit', 'corpse'), 'line': r'Minion|Companion|Spirit|Allies', 'proof': r'Minion|Companion', 'is': ('Minion', 'Companion')},
    'resource': {'name': ('Mana / Life biriktirme (Mana Stacking)', 'Mana Stacking'), 'say': ('Mana, Life ya da Energy Shield büyüdükçe hasarın büyür.', 'Your damage grows with Mana, Life or Energy Shield.'),
                 'core': ('max_mana', 'energy_shield', 'mana_spent', 'life_spent'), 'line': r'maximum (?:Mana|Life|Energy Shield)'},
    'heavy': {'name': ('Ağır vuruşlar (Heavy Hits)', 'Heavy Hits'), 'say': ('Yavaş ama yeri sarsan vuruşlar, sersemleyen düşmanlar.', 'Slow, crushing hits and stunned enemies.'),
              'core': ('stun', 'heavy_stun', 'armour_break'), 'line': r'Stun|Break Armour|Armour Break|increased Physical Damage|Melee Damage', 'proof': r'Stun|Break Armour|Armour Break'},
    'tank': {'name': ('Dayanıklılık (Survivability)', 'Survivability'), 'say': ('Zor ölürsün, savunman da işe yarar.', 'Hard to kill, and your defence does work too.'),
             'core': ('block', 'evade', 'deflect', 'endurance', 'hit_taken'), 'line': r'Block|Armour|before Life|Resistance|maximum Life|Life Regeneration|Leech', 'proof': r'Block|Armour|before Life|maximum Life'},
    'clear': {'name': ('Hızlı farm (Speed Farming)', 'Speed Farming'), 'say': ('Kalabalığı geçerken biçersin.', 'Mow packs down on the way.'),
              'core': ('kill', 'kill_explosion', 'frenzy'), 'line': r'additional (?:Arrow|Projectile)|Chain|Movement Speed|per enemy killed|Pierc|area', 'proof': r'additional (?:Arrow|Projectile)|Chain|Movement Speed|Pierc|per enemy killed'},
    'burst': {'name': ('Boss hasarı (Boss Damage)', 'Boss Damage'), 'say': ('Hazırlanır, biriktirir ve boss\'a tek büyük vuruş yaparsın.', 'You set up, build up and land one huge hit on the boss.'),
              'core': ('heavy_stun', 'glory', 'power', 'culling'), 'line': r'Critical Damage Bonus|Heavy Stun|Power Charge|Culling|more Damage', 'proof': r'Critical Damage Bonus|Heavy Stun|Culling'},
    'attribute': {'name': ('Nitelik biriktirme (Attribute Stacking)', 'Attribute Stacking'), 'say': ('Strength, Dexterity ya da Intelligence büyüdükçe güçlenirsin.', 'You grow stronger with Strength, Dexterity or Intelligence.'),
                  'core': (), 'line': r'per \d+ (?:Strength|Dexterity|Intelligence)|\+.*to (?:Strength|Dexterity|Intelligence|all Attributes)|increased Attributes', 'proof': r'per \d+ (?:Strength|Dexterity|Intelligence)'},
    'totem': {'name': ('Totem', 'Totem'), 'say': ('Totem dikersin, senin yerine onlar vurur.', 'You place totems and they attack for you.'),
              'core': (), 'line': r'Totem|Ballista', 'proof': r'Totem|Ballista', 'is': ('Totem',)},
    'self': {'name': ('Kendine hasar (Self Damage)', 'Self Damage'), 'say': ('Kendine verdiğin hasarı bir tetikleyiciye ya da güce çevirirsin.', 'You turn the damage you deal to yourself into a trigger or power.'),
             'core': ('self_damage', 'self_hit', 'damage_taken', 'life_spent'), 'line': r'[Yy]ou take|Life Cost|Sacrifice|of your (?:maximum )?Life|when you lose', 'proof': r'[Yy]ou take|Sacrifice|costs? Life'},
}
# Skill'i olmayan tarzların listedeki resmi (yalnız görsel).
STYLE_ART = {'minion': 'Raging Spirits', 'resource': 'Twisted Empyrean', 'tank': 'Aegis Aurora', 'attribute': 'Pillar of the Caged God', 'self': 'Blistering Bond'}
# Tarzın bedeli ya da şartı (oynayış sayfasında ve atölyede yazar).
STYLE_PRICE = {
    'auto': ('Hasar olayın sıklığına ve cooldown\'a bağlıdır; vurulmayı bekleyenler dayanıklılık ister.', 'The damage depends on how often the event happens and on cooldowns; the ones that wait for hits need toughness.'),
    'one': ('Tek skill\'in Mana bedeli ve boss hasarı bütün build\'i taşır.', 'One skill has to carry the Mana cost and the boss damage.'),
    'chain': ('Zinciri başlatacak ilk ölüm gerekir; tek başına duran boss\'ta çalışmaz.', 'Something must cause the first kill; it does nothing against a lone boss.'),
    'freeze': ('Cold vurmak yetmez: Freeze birikerek dolar ve boss\'larda eşik yüksektir.', 'Dealing Cold is not enough: Freeze builds up, and bosses have a high threshold.'),
    'crit': ('Kritik şansı düşükken hasar çok dalgalanır.', 'With low Critical Hit chance the damage swings a lot.'),
    'bleed': ('Bleeding\'i verecek bir kaynak şart; Physical vurmak tek başına kanatmaz.', 'You need a source of Bleeding; Physical hits alone do not cause it.'),
    'poison': ('Poison\'ı verecek bir kaynak şart; hasar zamanla çıkar, sen bu sırada hayatta kalmalısın.', 'You need a source of Poison; the damage comes over time while you have to survive.'),
    'ignite': ('Ignite tek büyük vuruşa göre hesaplanır; sık ve küçük vuruşlar onu büyütmez.', 'Ignite is based on one big hit; many small hits do not make it stronger.'),
    'trigger': ('Cooldown ve Energy, tetiklemenin sıklığını sınırlar; Meta skill\'ler çok Spirit ister.', 'Cooldowns and Energy limit how often it triggers; Meta skills need a lot of Spirit.'),
    'minion': ('Spirit\'in ordunun büyüklüğünü belirler; senin vuruşunu büyüten satırlar minion\'lara işlemez.', 'Your Spirit sets the size of the army; lines that raise your own hits do not affect minions.'),
    'resource': ('Kaynağı hasara çeviren bir satır şart; yalnız Mana ya da Life biriktirmek hasar vermez.', 'You need a line that turns the resource into damage; Mana or Life alone deals none.'),
    'heavy': ('Yavaş saldırılar kesilebilir; Stun Threshold ve konumlanma önemlidir.', 'Slow attacks can be interrupted; Stun Threshold and positioning matter.'),
    'tank': ('Savunmaya giden her yuva hasardan gider; savunmanı hasara çeviren bir parça ara.', 'Every slot spent on defence costs damage; look for a piece that turns defence into damage.'),
    'clear': ('Kalabalıkta iyi olan boss\'ta yetmeyebilir; tek hedef için ayrı bir plan gerekir.', 'What clears packs may fall short on bosses; plan single target separately.'),
    'burst': ('Kaynak dolmadan büyük vuruş yok; ıskalar ya da kesilirsen döngü baştan başlar.', 'No big hit before the resource is full; if you miss or get interrupted, you start over.'),
    'attribute': ('Niteliği hasara ya da savunmaya çeviren bir satır şart; yalnız nitelik toplamak az kazandırır.', 'You need a line that turns the attribute into damage or defence; attributes alone give little.'),
    'totem': ('Totem\'ler dikilmeyi bekler ve ölebilir; hareketli dövüşlerde yeniden dikmen gerekir.', 'Totems need placing and can die; in moving fights you have to place them again.'),
    'self': ('Kendi hasarın seni öldürebilir. Kendine verdiğin hasar düşmandan Hit almak sayılmaz.', 'Your own damage can kill you. It does not count as being Hit by an enemy.'),
}
# Support'un ne kattığı: (satır, Türkçe, İngilizce); ilk uyan geçerlidir. Tabloda olmayan support önerilmez.
SUPPORT_GAINS = [(re.compile(p), tr, en) for p, tr, en in (
    (r'Critical', 'Kritik vuruşunu güçlendirir ya da sıklaştırır.', 'Makes your critical hits stronger or more frequent.'),
    (r'additional Projectile|more Projectiles|Projectiles? (?:Chain|Fork|Pierce)|additional time.*Chain|Chain', 'Projectile sayısını ya da ulaştığı düşmanı artırır.', 'Projectile count or the enemies they reach goes up.'),
    (r'Freeze|Chill|Shock|Ignite|Flammability|Bleed|Poison|Electrocut|Ailment|Exposure', 'Durum etkisini verir ya da güçlendirir.', 'Inflicts an ailment or makes it stronger.'),
    (r'Stun|Break\w* .*Armour|Armour Break', 'Düşmanı sersemletmeyi ya da zırhını kırmayı kolaylaştırır.', 'Helps to stun the enemy or break its Armour.'),
    (r'Penetrat|Resistance', 'Düşmanın direncini aşmana yardım eder.', 'Helps you get past enemy resistance.'),
    (r'as Extra|as extra|Convert|Adds? .*Damage|added .*Damage', 'Vuruşuna başka türde hasar katar ya da türünü değiştirir.', 'Adds damage of another type or changes its type.'),
    (r'(?:more|increased) .*Damage', 'Vuruşunun hasarını büyütür.', 'Raises the damage of your hit.'),
    (r'(?:more|increased) .*(?:Attack|Cast|Skill) Speed', 'Daha sık vurmanı sağlar.', 'Lets you hit more often.'),
    (r'Area of Effect|radius|Aftershock', 'Etkilediğin alanı büyütür.', 'Makes the area you hit larger.'),
    (r'Cooldown', 'Skill\'i daha sık kullandırır.', 'Lets you use the skill more often.'),
    (r'Leech|Recover|Life|Mana', 'Life ya da Mana kazandırır.', 'Restores Life or Mana.'),
    (r'\bTrigger', 'Kendiliğinden ek bir etki çalıştırır.', 'Runs an extra effect by itself.'),
    (r'Duration|duration', 'Etkinin süresini değiştirir.', 'Changes how long the effect lasts.'),
)]
STOPS = {'freeze': re.compile(r'[Cc]annot (?:inflict )?Freeze'), 'chill': re.compile(r'[Cc]annot (?:inflict )?Chill'), 'ignite': re.compile(r'[Cc]annot (?:inflict )?Ignite'), 'shock': re.compile(r'[Cc]annot (?:inflict )?Shock')}
SUPPORT_IF = re.compile(r'\bagainst\b|\bwhile\b|\bif you|\bwhen (?:you|they)|\bfor each\b|\bper\b|Recently')
SUPPORT_COST = re.compile(r'\bless\b|\breduced\b|[Cc]annot|(?:more|increased) .*Cost|Reservation|Glory to use')
GROUPS = (   # pasif grupları: anahtar, (TR, EN), satır
    ('damage', ('Hasar', 'Damage'), r'Damage'), ('crit', ('Kritik', 'Critical'), r'Critical'), ('ailment', ('Durum etkisi', 'Ailment'), r'Bleed|Poison|Freez|Chill|Ignite|Shock|Flammab|Ailment'),
    ('resource', ('Kaynak', 'Resource'), r'maximum Mana|Mana Regeneration|Spirit|Charge|Rage|Glory|Mana Cost'), ('defence', ('Savunma', 'Defence'), r'Armour|Evasion|Energy Shield|Block|Resistance|Stun Threshold'),
    ('recovery', ('Yenilenme', 'Recovery'), r'Leech|Life Regeneration|Recover|Flask'), ('attribute', ('Nitelik', 'Attribute'), r'Strength|Dexterity|Intelligence|Attribute'))
SLOT_PARTS = ('main', 'off', 'main2', 'off2')
WEAR = ('helmet', 'body', 'gloves', 'boots', 'belt', 'amulet', 'ring')


class Discovery:
    def __init__(self, index, gems, catalog, tree, fit=None, art=None):
        self.ix, self.gems, self.fit, self.tree, self.art = index, gems, fit, tree, art or {}
        self.uniques = {u['name']: u for u in catalog.get('uniques') or []}
        self.bases = {b['name']: b for b in catalog.get('bases') or []}
        self.kinds = kinds(self.art.get('classes') or {}, catalog.get('bases') or [])
        self.typical = {}
        for b in self.bases.values():
            value = b.get('values') or {}
            kind = self.kinds.get(b['name'])
            self.typical[kind] = max(self.typical.get(kind, 0), (value.get('PhysicalMin', 0) + value.get('PhysicalMax', 0)) / 2)
        self.links = {}
        for a, b, *_ in tree.get('edges') or []:
            self.links.setdefault(str(a), []).append(str(b))
            self.links.setdefault(str(b), []).append(str(a))
        self.paths, self.cache = {}, {}
        # "Elemental hasar da Bleeding yapar" gibi, durum etkisinin hasar türü kuralını açan kaynaklar
        self.openers = {}
        for s in index.sources.values():
            for line in s.get('text') or []:
                found = re.search(r'(Elemental|Fire|Cold|Lightning|Physical|Chaos|All) Damage.* Contributes? to (Bleeding|Poison|Freeze|Ignite|Shock|Chill|Flammability)', line)
                if found:
                    self.openers.setdefault(found.group(2).replace('Flammability', 'Ignite'), []).append((s['id'], found.group(1), line))
        self.rows = [s for s in index.sources.values() if s['kind'] == 'skill']
        self.gear = gearrules.Gear(index, WEAPONS, OFFHANDS, [{**b, 'type': self.kinds.get(b['name'])} for b in self.bases.values()])
        self.loop = playloop.Loop(self)

    # --- girdiler ---
    def available(self, lang):
        """Silah türleri: verideki bir skill onu istiyorsa ya da o türden unique varsa etkin."""
        need = {part for s in self.rows if s['tier'] for part in re.split(r', | & | or ', s['weapon']) if part}
        have = {self.kinds.get(u['base']) for u in self.uniques.values()}
        out = []
        for key, row in WEAPONS.items():
            bases = [b for b in self.bases.values() if self.kinds.get(b['name']) == key]
            images = self.art.get('bases') or {}
            img = next((images[b['name']] for b in reversed(bases) if b['name'] in images), '')
            count = sum(1 for u in self.uniques.values() if self.kinds.get(u['base']) == key)
            if bases:
                out.append({'key': key, 'name': row[1 if lang == 'en' else 0], 'img': img, 'uniques': count, 'hands': row[2], 'martial': row[4], 'ready': key in need or key in have})
        return sorted(out, key=lambda row: not row['ready'])

    def styles(self, lang):
        n = 1 if lang == 'en' else 0
        out = []
        for key, s in STYLES.items():
            icon = next((r['img'] for r in self.rows if r['tier'] and r['img'] and (set(r['tags']) & set(s.get('is', ())) if not s['core'] else False)), '') or next((r['img'] for r in self.rows if s['core'] and r['tier'] and r['img'] and any(f['event'] == s['core'][0] and f['rel'] in ('produces', 'consumes', 'triggers_on', 'fills') and f['conf'] != 'possible' for f in r['facts'])), '')
            icon = icon or next((self.ix.sources[i].get('img', '') for i in (self.ix.gem_names.get(STYLE_ART.get(key)), 'unique:' + STYLE_ART.get(key, '')) if i in self.ix.sources), '')
            out.append({'key': key, 'name': s['name'][n], 'say': s['say'][n], 'img': icon, 'core': [self.ix.name(e, lang) for e in s['core'][:4]]})
        return out

    def list_uniques(self, kind, lang):
        """Bir silah / yan el türünün unique'leri (kart olarak), gereken seviyeye göre."""
        found = [u for u in self.uniques.values() if self.kinds.get(u['base']) == kind]
        return sorted((self.ix.card('unique:' + u['name'], lang) for u in found if 'unique:' + u['name'] in self.ix.sources), key=lambda c: (c.get('level', 0), c['name']))

    def item(self, raw):
        """İstekteki eşya -> {'name','type','lines','values','damage','source'}; unique adı verilirse satırlar bizim veriden, yapıştırılmışsa kendisinden."""
        if not isinstance(raw, dict):
            return None
        name, base = str(raw.get('name') or '')[:80], str(raw.get('base') or '')[:80]
        known = self.uniques.get(name)
        lines = [str(line)[:300] for line in raw.get('lines') or [] if isinstance(line, str)][:40]
        base = base or (known or {}).get('base', '')
        if not base and lines and name not in self.kinds and name not in self.bases:      # Magic eşyanın adı tabanını içerir: "Hexing Attuned Wand of Ice"
            base = max((b for b in (*self.kinds, *self.bases) if re.search(rf'\b{re.escape(b)}\b', name)), key=len, default='')
        kind = item_type(str(raw.get('type') or '')) or self.kinds.get(base, '')
        if not known and base in self.bases:                         # tabanın kendi satırı eşyanın her kopyasında vardır: taban seçildiyse hepsi, mod yazıldıysa kısıtlayan satırları eksikse eklenir
            own = self.bases[base].get('lines') or []
            lines = [line for line in own if line not in lines and linerules.limit(line)] + lines if lines else list(own)
        slot = (known or {}).get('slot') or (self.bases.get(base) or {}).get('slot') or (raw.get('slot') if raw.get('slot') in WEAR else '')
        if not kind and slot not in WEAR and not known:
            return None
        damage = raw.get('damage') if isinstance(raw.get('damage'), dict) else {}
        row = self.bases.get(base) or {}
        return {'name': name or base or kind, 'base': base, 'type': kind, 'pasted': bool(raw.get('lines')), 'lines': lines or list((known or {}).get('lines', [])),
                'values': row.get('values') or {}, 'typical': self.typical.get(kind, 0), 'req': self.asked(raw) or linerules.required(row.get('req') or {}, lines or (known or {}).get('lines', [])), 'level': int((known or {}).get('level') or (self.art.get('levels') or {}).get(base) or row.get('req', {}).get('level') or 0),
                'quality': min(100, max(0, raw['quality'])) if isinstance(raw.get('quality'), (int, float)) and not isinstance(raw.get('quality'), bool) and raw['quality'] == raw['quality'] and not damage else 0,          # yapıştırılan sayılarda kalite zaten vardır
                'damage': {k: v for k, v in damage.items() if k in DAMAGE and isinstance(v, (int, float)) and 0 <= v < 1e6},
                'source': 'unique:' + name if known else '', 'slot': slot or ('weapon' if kind in WEAPONS else 'offhand')}

    @staticmethod
    def asked(raw):
        """Yapıştırılan eşyanın kendi yazdığı gereksinimler."""
        req = raw.get('req') if raw.get('lines') and isinstance(raw.get('req'), dict) else {}
        return {k: int(v) for k, v in req.items() if k in ('level', 'str', 'dex', 'int') and isinstance(v, (int, float)) and 0 < v < 10000}

    def read(self, request):
        """İstek gövdesi -> temiz kuşanım ve karakter. Tanınmayan alan yok sayılır."""
        load = request.get('loadout') if isinstance(request.get('loadout'), dict) else {}
        out = {part: self.item(load.get(part)) for part in SLOT_PARTS}
        out['items'] = [i for i in (self.item({'name': n} if isinstance(n, str) else n) for n in (load.get('items') or [])[:12]) if i]
        raw = request.get('char') if isinstance(request.get('char'), dict) else {}
        char = {k: int(raw[k]) for k in ('level', 'about', 'str', 'dex', 'int', 'spirit', 'mana', 'points') if isinstance(raw.get(k), (int, float)) and 0 <= raw[k] < 100000}
        char['cls'] = raw.get('cls') if any(c['name'] == raw.get('cls') for c in self.tree.get('classes') or []) else ''
        char['asc'] = raw.get('asc') if raw.get('asc') in self.ix.asc_names else ''
        if char['asc']:
            char['cls'] = self.ix.asc_names[char['asc']][1]
        char['unlocked'] = [n for n in raw.get('unlocked') or [] if isinstance(n, str)][:10]
        return out, char

    @staticmethod
    def worn(load, second=False):
        """Aynı anda takılı olanlar (silah seti 1 ya da 2 + giyilenler)."""
        return [i for i in ([load['main2'] or None, load['off2'] or None] if second else [load['main'], load['off']]) + load['items'] if i]

    # ---------- mutlak kurallar (Chaos Inoculation gibi) ----------
    def laws(self, load):
        """[(veren, satır)]: build'deki keystone ve eşyaların mutlak kuralları ("Maximum Life is 1", "Immune to Chaos Damage")."""
        out = []
        for name, line in self.lines(load):
            if LAW.search(line) or IMMUNE.search(line) or linerules.ban(line):
                out.append((name, line))
        return list(dict.fromkeys(out))

    def flows(self, load):
        """[(veren, satır, {'from','to','how'})]: build'de bir havuzu ya da geri kazanımı başka yere akıtan kurallar."""
        return [(name, line, found) for name, line in dict.fromkeys(self.lines(load)) for found in [linerules.flow(line)] if found]

    @staticmethod
    def outlawed(line, aim, laws):
        """Satır, build'in kendi kuralı yüzünden boşa mı gidiyor: (kuralı veren, kural) ya da None."""
        if aim in ('minion', 'totem') or re.search(r'\b(?:Minions?|Allies|Totems?|Companions?)\b', line):          # kural senindir; minion'un kendi Life'ı ve direnci ona bağlı değil
            return None
        for name, law in laws:
            fixed, immune = LAW.search(law), IMMUNE.search(law)
            pool = fixed and (fixed.group(1) or fixed.group(3))
            if pool and re.search(rf'\b(?:to|increased|more) (?:\w+ )?maximum {pool}\b', line):
                return name, law
            if linerules.stops(law, line):
                return name, law
            named = {k for k in DAMAGE if re.search(rf'\b{k}\b', line)}
            if immune and aim in ('resist', 'maxres') and len(named) == 1 and 'Elemental' not in line and re.search(rf'\b{next(iter(named))} Damage\b', law) and re.search(r'Resistance$', line):
                return name, law
        return None

    def lines(self, load, second=False):
        """[(parça, satır)]. Eşyanın verdiği keystone'un kuralları da keystone'un kendi adıyla eklenir; ağaçtan ayrıca alınmışsa iki kez yazılmaz."""
        return list(self.read_once(load, second)[1])

    def read_once(self, load, second=False):
        """(takılılar, satırlar, {skill hasarları}): kuşanım değişmedikçe bir kez okunur. Eşya eklenir, çıkarılır ya da değişirse (load'un kopyasında da) yeniden okunur."""
        worn, keep = [load['main'], load['off'], *self.worn(load, second)], load.setdefault('_read', {})
        if second not in keep or keep[second][0] != worn:
            keep = load['_read'] = {**keep, second: (worn, self._lines(load, second), {})}
        return keep[second]

    def contributing(self, load):
        """Bir hasar türünün hangi durumu beslediğini değiştiren satırlar; support uyumu her support için bunlara bakar."""
        _, rows, done = self.read_once(load)
        if 'contributing' not in done:
            done['contributing'] = [line for _, line in rows if 'Contribute' in line]
        return done['contributing']

    def _lines(self, load, second):
        out, seen = [], {i['name'] for i in self.worn(load, second) if i['slot'] == 'tree'}
        mine = not self.handed(load)
        for i in self.worn(load, second):
            for line in i['lines'] if mine or i['slot'] != 'amulet' else ():
                out.append((i['name'], line))
                if line in self.ix.keystones and line not in seen:
                    seen.add(line)
                    out += [(line, x) for x in self.ix.keystones[line]['text']]
        return out

    def handed(self, load):
        """Kolyenin satırları sana değil minion'larına mı gidiyor: (veren, satır) ya da None."""
        found = self.gear.effects(load, ('main', 'off')).get('to_minions')
        return found and (found[0]['name'], found[1])

    def wearing(self, load, lang):
        """Yuvalarda ne var: {'main': {name, img, unique}, ..., 'items': [...]}."""
        n = 1 if lang == 'en' else 0
        def show(i):
            card = self.ix.card(i['source'], lang) if i and i['source'] in self.ix.sources else None
            return i and {'name': i['name'] or (WEAPONS[i['type']][n] if i['type'] in WEAPONS else i['type']), 'type': i['type'], 'id': card and card['id'], 'img': card and card.get('img') or (self.art.get(i['type']) if isinstance(self.art.get(i['type']), str) else '') or ''}
        return {**{part: show(load[part]) for part in SLOT_PARTS}, 'items': [show(i) for i in load['items']]}

    def scaling(self, load):
        """Azami Mana / Life gibi bir kaynağı hasara çeviren satırlar. "+maximum Mana" tek başına buraya girmez."""
        _, rows, done = self.read_once(load)
        if 'scaling' not in done:
            done['scaling'] = gearrules.scaling(rows)
        return list(done['scaling'])

    @staticmethod
    def hexes(s):
        """Lanet: etiketinde hasar türü yazsa da kendisi hasar vermez."""
        return 'Curse' in s['tags']

    def uses_weapon(self, s):
        """Skill silahın hasarıyla mı vuruyor (Attack ve metni aksini söylemiyor). Spell'ler vurmaz."""
        return s['type'] == 'Attack' and not any(re.search(r"not based on your [Ww]eapon", line) for line in s['text'])

    def roles(self, s, load, status, cat, damage):
        out = []
        if status in ('yes', 'set2') and self.uses_weapon(s) and status == 'yes':
            out += ['weapon'] * any(c['state'] == 'yes' and c['scale'] for c in self.carries(s, load, damage)) + ['convert'] * bool(damage['moved'])
        if made_by_text(s, CHARGES):
            out.append('producer')
        if made_by_text(s, rules.LASTING - CHARGES):
            out.append('setup')
        if s['type'] in ('Attack', 'Spell') and cat not in ('curse', 'buff', 'movement', 'conditional'):
            out.append('second' if s['use'] != 'used' else 'burst' if waits(s) or s['cooldown'] else 'main' if self.uses_weapon(s) or not self.gear.martial(load['main']) else 'second')
        if cat == 'defence':
            out.append('defence')
        if s['type'] in ('Attack', 'Spell') and not self.uses_weapon(s) and self.gear.martial(load['main']):
            out.append('free')
        return out

    def carries(self, s, load, damage, lang='tr'):
        """Silahın özel satırları (hasara çeviren, dönüştüren) bu skill'e işliyor mu: [{line, state yes|no|verify, why, scale}]. 'Yararlanır' demek için satır şart."""
        n, out, main = 1 if lang == 'en' else 0, [], load['main']
        scale = {line for _, line, _, _ in self.scaling(load)}
        word = WEAPONS[main['type']][5] if main['type'] in WEAPONS else ''
        for line in main['lines']:
            turns = next((p.search(line) for p in ITEM_CONVERT if p.search(line)), None)
            if line not in scale and not turns or turns and re.search('Bleed|Life|Mana', line) and line not in scale:
                continue
            only = re.search(r'with (\w+) Skills', line)
            say = lambda state, tr, en: out.append({'line': self.ix.row(line, lang, main['name']), 'state': state, 'why': (tr, en)[n], 'scale': line in scale})
            if s['type'] == 'Spell' and 'Spell' not in line:
                say('no', 'Skill bir Spell; bu satır silahla yapılan Attack\'lara işler.', 'The skill is a Spell; this line works on Attacks made with the weapon.')
            elif not self.uses_weapon(s):
                say('no', 'Skill silahın hasarıyla vurmuyor.', 'The skill does not hit with the weapon\'s damage.')
            elif only and (only.group(1) != word or not re.search(rf'\b{word}\b', s['weapon'])):
                say('no', f'Satır yalnız {only.group(1)} skill\'lerine işler; {s["name"]} bir {only.group(1)} skill\'i değil.', f'The line only works on {only.group(1)} skills; {s["name"]} is not one.')
            elif not s['weapon']:
                say('verify', 'Skill\'in metninde silah şartı yok; vuruşun "bu silahla yapılan Attack" sayılıp sayılmadığı oyunda doğrulanmalı.', 'The skill names no weapon; whether its hit counts as an "Attack with this Weapon" needs testing in game.')
            elif line in scale:
                say('yes', 'Skill bu silahla vuran bir Attack: ek hasarı her vuruşta taşır.', 'The skill is an Attack made with this weapon: every hit carries the added damage.')
            elif any((name, text) == (main['name'], line) for name, text in damage['lines']) and damage['moved']:
                say('yes', f'Skill\'in kendi {", ".join(damage["moved"])} hasarı bu satırla dönüşüyor.', f'This line converts the skill\'s own {", ".join(damage["moved"])} damage.')
            else:
                say('no', 'Skill bu satırın dönüştüreceği türde hasar vermiyor.', 'The skill deals none of the damage this line converts.')
        return out

    # --- silah ---
    def grants(self, load):
        """Kuşanılanların verdiği skill'ler ve keystone'lar: {ad: veren eşya}."""
        out = {}
        for i in self.worn(load):
            for line in i['lines']:
                found = re.match(r'^Grants Skill: (?:Level \([\d-]+\) |Level \d+ )?(.+)$', line)
                if found:
                    out[found.group(1).strip()] = i['name']
                elif line in self.ix.keystones:
                    out[line] = i['name']
        return out

    def barred(self, s, load, second=False, granted=False, lines=None):
        """Bu silah setinde skill'i kapatan kural: (neden, veren, satır) ya da None. Silahın kendi yasağı yalnız o silahın takılı olduğu sette geçerlidir."""
        if s.get('host'):
            return None
        rows = self.shutters(load, second) if lines is None else lines
        return next(((why, name, line) for name, line in rows for why in [linerules.shuts(line, s, granted)] if why), None)

    def shutters(self, load, second=False):
        return [(name, line) for name, line in dict.fromkeys(self.lines(load, second)) if linerules.shutter(line)]

    def halted(self, s, load, granted=False, rows=None):
        """Skill hiçbir silah setinde kullanılamıyor mu, bir kural yüzünden: (neden, veren, satır) ya da None. Öteki sette serbestse kapalı sayılmaz."""
        one, two = rows or (self.shutters(load), self.shutters(load, True))
        first, second = self.barred(s, load, False, granted, one), self.barred(s, load, True, granted, two)
        if not load['main2'] and not load['off2']:
            return first
        able = lambda main, off: s.get('who') == 'minion' or usable(s['weapon'], (main or {}).get('type', ''), (off or {}).get('type', ''), self.gear.martial(off)) == 'yes'
        sets = [hit for fit, hit in ((able(load['main'], load['off']), first), (able(load['main2'], load['off2']), second)) if fit]
        return first if not sets else None if None in sets else sets[0]

    def wield(self, s, load, on=None, shut=(None, None)):
        """Skill bu kuşanımla kullanılabiliyor mu: 'yes' | 'set2' | 'no' | eksik parça. Silah şartını yalnız burası karara bağlar."""
        main, off, main2, off2 = (load[k] for k in ('main', 'off', 'main2', 'off2'))
        on = self.gear.effects(load, ('main', 'off')) if on is None else on
        status = usable(s['weapon'], (main or {}).get('type', ''), (off or {}).get('type', ''), self.gear.martial(off))
        if status != 'yes' and s['weapon'] and ('any_grenade' in on and 'Grenade' in s['tags'] and self.gear.martial(main) or 'palm' in on and not main and not off and 'Quarterstaff' in s['weapon']):
            status = 'yes'                                              # silah şartını kaldıran bir kural var (keystone ya da eşya)
        barred = lambda second=False: self.barred(s, load, second, lines=shut[second])      # shut: (set 1, set 2) kapatan satırlar hazırsa
        if (status != 'yes' or barred()) and main2 and usable(s['weapon'], main2['type'], (off2 or {}).get('type', ''), self.gear.martial(off2)) == 'yes' and not barred(True):
            status = 'set2'
        elif status == 'yes' and barred():
            status = 'no'                                               # silah türü uyuyor ama takılı bir kural bu skill'i kapatıyor
        return status

    def skills(self, load):
        """[(kaynak, durum, görev)]: bu kuşanımla kullanılabilen skill'ler; hiç uymayanlar düşer."""
        grants, out, on = self.grants(load), [], self.gear.effects(load, ('main', 'off'))
        given = {}                              # aynı adda birkaç skill olabilir (Spark ve kendiliğinden tetiklenen Spark): eşya elle kullanılanı verir
        auto = {name for name in grants for i in self.worn(load) for line in i['lines'] if re.search(rf'\bTriggers? (?:Level \d+ )?{re.escape(name)}\b', line)}      # "Trigger Decompose every 1.2 metres travelled"
        for s in sorted((s for s in self.rows if s['name'] in grants), key=lambda s: ((s['use'] == 'triggered') != (s['name'] in auto), not s['tier'])):
            given.setdefault(s['name'], s['id'])
        shut = self.shutters(load), self.shutters(load, True)
        for s in self.rows:
            if given.get(s['name']) == s['id']:
                out.append(({**s, 'use': 'triggered'} if s['name'] in auto and s['use'] == 'used' else s, 'yes', 'granted'))
                continue
            if not s['tier']:
                continue
            status = self.wield(s, load, on, shut)
            if status != 'no' and status != 'unarmed':
                out.append((s, status, category(s, status)))
        return out

    def mods(self, load, skills, lang, item=None):
        """Silahın her satırı: sınıfı, ne yaptığı, etkilediği skill'ler. Kural tablosunda olmayan satır 'okunamadı' olarak döner."""
        n, out = 1 if lang == 'en' else 0, []
        weapon, item = load['main'], item or load['main']          # item: silah olmayan bir eşyanın satırları da açıklanabilir
        pools = {pool for _, _, _, pool in self.scaling(load)}
        for line in item['lines']:
            row = next((m for m in MODS if m[0] == 'restrict'), None) if linerules.drawback(line) else next((m for m in MODS if m[1].search(line)), None)
            if not row:
                key, rank = gearrules.mechanism('other', line, pools)
                out.append({'line': self.ix.row(line, lang), 'cls': 'other', 'mech': key, 'rank': 2, 'name': gearrules.MECHANISMS[key][n], 'text': None, 'skills': []})
                continue
            who, names = row[2], []
            pool = [s for s, status, cat in skills if status == 'yes' and s['weapon'] and s['type'] == 'Attack']
            if who == 'convert':
                kind = next((k for k in (*DAMAGE, 'Elemental') if re.search(rf'% of {k} ', line)), '')
                names = [s['name'] for s in pool if (not kind or kind in convert(self.gems[s['gem']], weapon, [])['types'])]
            elif who == 'attack':
                names = [s['name'] for s in pool]
            text = row[4 if n else 3]
            turn = linerules.converts(line) if row[0] == 'convert' else None
            if row[0] == 'convert' and (turn or {'kind': ''})['kind'] != 'damage':           # Leech, bedel, havuz ve geri kazanım dönüşümü hasar dönüşümü değildir
                kind = turn['kind'] if turn else ''
                out.append({'line': self.ix.row(line, lang), 'cls': 'recovery' if kind in ('leech', 'recovery') else 'resource', 'mech': 'turn_' + (kind or 'other'), 'rank': 0, 'name': gearrules.MECHANISMS['turn_' + (kind or 'other')][n], 'skills': [], 'count': 0,
                            'text': dict(zip(('what', 'scales', 'fails', 'opens'), TURNS[kind][n]))})
                continue
            if row[0] == 'granted' and item['type'] not in WEAPONS:                          # zırhın ya da takının verdiği skill "silahın verdiği" değildir
                text = [x.replace('Silah bu', 'Bu eşya').replace('Silahı', 'Eşyayı').replace('The weapon itself', 'This item itself').replace('the weapon', 'the item') for x in text]
            key, rank = gearrules.mechanism(row[0], line, pools)
            feed = gearrules.POOL_ADD.search(line)
            if key == 'scale':
                pool = gearrules.scaling([('', line)])[0][3]
                text = ((f'Maksimum {pool} değerini doğrudan hasara çevirir: {pool} büyüdükçe her vuruşa eklenen hasar büyür.', f'Maksimum {pool} veren her şey ve eklenen türün hasar artışları.', 'Yalnız bu silahla yapılan Attack\'larda işler; Spell\'lere eklenmez.' if 'Attacks with this Weapon' in line else 'Metindeki şart sağlanmıyorsa işlemez.', f'{pool} biriktirme (stacking): bu silahın kendine özgü ölçeklenme yolu.'),
                        (f'Turns maximum {pool} straight into damage: the more {pool}, the more damage is added to every hit.', f'Anything that gives maximum {pool}, and increases to the added damage type.', 'Works only for Attacks made with this weapon, not for Spells.' if 'Attacks with this Weapon' in line else 'Does nothing when its condition is not met.', f'{pool} stacking: the scaling path that belongs to this weapon.'))[n]
            elif feed and feed.group(1) in pools:
                text = ((f'Maksimum {feed.group(1)} değerini büyütür. Kendisi hasar değildir; silahın "{feed.group(1)} kadar ek hasar" satırını besler.', text[1], text[2], '—'), (f'Raises maximum {feed.group(1)}. It is not damage itself; it feeds the weapon line that adds damage from {feed.group(1)}.', text[1], text[2], '—'))[n]
            if key == 'defence' and 'Mana' not in line:           # Mana bedeli uyarısı yalnız hasarı Mana'dan karşılayan satırındır
                text = (*text[:2], '—', text[3])
            out.append({'line': self.ix.row(line, lang), 'cls': row[0], 'mech': key, 'rank': rank, 'name': gearrules.MECHANISMS[key][n], 'skills': names[:6], 'count': len(names),
                        'text': dict(zip(('what', 'scales', 'fails', 'opens'), text))})
        order = list(gearrules.MECHANISMS)
        return sorted(out, key=lambda m: (m['rank'], order.index(m['mech'])))

    # --- yön ---
    def evidence(self, style, load, skills, lang):
        """Bir oynayışın bu kuşanımla kanıtları: (puan, [satır], [skill]). Etiket kanıt değildir: ya eşyanın satırı ya skill'in kendi metni gerekir."""
        rule, lines = STYLES[style], []
        for name, line in self.lines(load):
            if re.search(r'^Grants|\breduced\b|^No ', line):
                continue
            if style == 'resource':
                hit = bool(gearrules.scaling([(name, line)]))
            elif style == 'chain':
                hit = rules.blast(line) in ('kill_explosion', 'corpse_explosion', 'chain_explosion')
            else:
                hit = bool(re.search(rule['proof'] if 'proof' in rule else rule['line'], line))
            if hit:
                lines.append((name, line))
        found = [(self.touch(s, style), s) for s, status, cat in skills if status == 'yes' and cat not in ('conditional', 'curse', 'spirit', 'buff', 'movement')]
        found = sorted((row for row in found if row[0] > 0), key=lambda row: (-row[0], not row[1]['weapon'], row[1]['name']))
        caster = not self.gear.martial(load['main'])            # wand, staff, sceptre: silah şartı olmayan büyüler asıl skill'lerdir
        own = [s for _, s in found if s['weapon'] or caster or s['name'] in self.grants(load)]
        return 6 * min(len(lines), 2) + min(len(own), 4) + (6 if style == 'resource' and lines else 0), lines, [s for _, s in found], own

    def touch(self, s, style):
        """Skill bu oynayışın olayını metninde açıkça üretiyor ya da kullanıyor mu: 3 metin, 2 oyun verisi, 0 değil. Etiket sayılmaz."""
        rule = STYLES[style]
        if 'is' in rule:                     # tarzın kendisi skill'in ne olduğudur (basılı tutulan / tekrarlayan skill, minion)
            return 3 if set(s['tags']) & set(rule['is']) or s['type'] in rule['is'] else 0
        found = [f for f in s['facts'] if f['conf'] != 'possible' and (f['event'] in rule['core'] and f['event'] not in rules.BROAD or style == 'trigger' and f['event'] == 'trigger')
                 and f['rel'] in ('produces', 'consumes', 'triggers_on', 'fills', 'requires', 'scales')]
        return max((3 if f['conf'] == 'text' else 2 for f in found), default=0)

    def damage(self, s, load, char):
        if s.get('who') == 'minion':                    # minion'un kullandığı spell: senin silahın, dönüşüm satırların ve Mana'n ona işlemez
            return convert(self.gems[s['gem']], None, [], 0)
        own = (load.get('muted') or {}).get(s['id']) or []           # takılı support'un yalnız bu skill'e koyduğu yasaklar
        second = bool(load.get('main2')) and self.wield(s, load) == 'set2'      # yalnız ikinci silah setiyle kullanılabilen skill o setin silahıyla vurur
        _, rows, done = self.read_once(load, second)
        key = (s['gem'], tuple(own), char.get('mana', 0))
        if key not in done:
            done[key] = convert(self.gems[s['gem']], load['main2' if second else 'main'], rows + own, char.get('mana', 0))
        return done[key]

    def directions(self, load, char, skills, lang):
        n, out = 1 if lang == 'en' else 0, []
        martial = WEAPONS[load['main']['type']][4]
        attacks = [s for s, status, cat in skills if status == 'yes' and cat != 'movement' and (s['weapon'] and s['type'] == 'Attack' if martial else s['type'] == 'Spell')]
        final = {}
        for s in attacks:
            for kind in self.damage(s, load, char)['types']:
                final[kind] = final.get(kind, 0) + 1
        for style, rule in STYLES.items():
            score, lines, found, own = self.evidence(style, load, skills, lang)
            wanted, opener = rule.get('types'), []
            if wanted:
                fits = [k for k in wanted if k in final]
                changed = [m for name, m in self.lines(load) if any(p.search(m) and re.search(rf'to {k}\b', m) for p in ITEM_CONVERT for k in wanted)]
                if changed:
                    score += 6
                    lines = lines + [(name, m) for name, m in self.lines(load) if m in changed and (name, m) not in lines]
                elif fits and style in ('freeze', 'ignite') and final[fits[0]] >= len(attacks) / 2:
                    score += 3                      # saldırıların çoğu bu türle vuruyor
                if attacks and not fits:            # tür yok: yalnız kuralı açan eşya/pasif varsa
                    ailment = {'bleed': 'Bleeding', 'freeze': 'Freeze', 'ignite': 'Ignite', 'poison': 'Poison'}[style]
                    opener = [(i, line) for i, kind, line in self.openers.get(ailment, []) if kind in final or kind == 'All' or (kind == 'Elemental' and set(final) & set(ELEMENTAL))]
                    if not opener:
                        continue
            if not (score >= 4 and lines or len(own) >= 2):
                continue
            out.append({'key': style, 'score': score, 'lines': lines, 'found': found, 'opener': opener})
        if 'bleed' in STYLES and set(final) & set(ELEMENTAL):          # Elemental Bleeding: kuralı açan bir kaynak varsa ayrı yön
            opener = [(i, line) for i, kind, line in self.openers.get('Bleeding', []) if kind in ('Elemental', 'All')]
            lines = [(name, line) for name, line in self.lines(load) if re.search(r'Added (?:Fire|Cold|Lightning)|(?:Fire|Cold|Lightning) Damage$|to (?:Cold|Fire|Lightning) Damage', line)]
            found = [s for s, status, _ in skills if status == 'yes' and self.touch(s, 'bleed') > 0]
            if opener and lines and any(s['weapon'] for s in found):
                out.append({'key': 'elebleed', 'score': 9, 'lines': lines, 'found': found, 'opener': opener})
        main = max((k for k in final if k != 'Physical' or len(final) == 1), key=lambda k: final[k], default='')
        rows = []
        for d in out[:9]:
            key = d['key']
            rule = STYLES['bleed' if key == 'elebleed' else key]
            name, say = rule['name'][n], rule['say'][n]
            if key == 'crit' and main and d['lines']:
                name = f'{main} {rule["name"][1]}'
            elif key == 'resource' and gearrules.scaling(d['lines']):        # harcanan Life/Mana'dan gelen güçte azami kaynak satırı yoktur: genel ad kalır
                _, _, kind, what = gearrules.scaling(d['lines'])[0]
                name = f'{what} Stacking'
                say = (f'Maksimum {what} büyüdükçe silahın her Attack\'ına eklenen {kind or ""} hasar büyür. +{what} satırları tek başına hasar değildir, bu mekanizmayı besler.', f'The more maximum {what}, the more {kind} damage every Attack with the weapon gains. +{what} lines are not damage themselves; they feed this mechanism.')[n].replace('  ', ' ')
            elif key == 'elebleed':
                name, say = 'Elemental Bleeding', ('Elemental vuruşların da kanatır. Bunun için kuralı açan eşya ya da pasif şart.', 'Your elemental hits cause Bleeding too. You need an item or passive that opens this rule.')[n]
            best = self.rank(load, char, skills, key, lang)
            if len(best) < (1 if d['lines'] else 2):
                continue
            cls = 'conditional' if d['opener'] else 'direct' if key == 'resource' else 'converter' if any(p.search(line) for _, line in d['lines'] for p in ITEM_CONVERT) else 'supporting' if d['lines'] else 'indirect'
            rows.append({'key': key, 'name': name, 'say': say, 'cls': cls, 'img': next((c['card']['img'] for c in best if c['card'].get('img')), ''), 'count': len(best),
                         'why': [self.ix.row(line, lang, src) for src, line in d['lines'][:3]], 'skills': [c['card']['name'] for c in best[:4]],
                         'needs': [{'id': i, 'name': self.ix.sources[i]['name'], 'kind': self.ix.sources[i]['kind'], 'line': self.ix.row(line, lang)} for i, line in d['opener'][:4]],
                         'conf': 'possible' if d['opener'] else 'rule' if d['lines'] else 'data', 'score': d['score']})
        # Silahın kendi mekanizması önce, sonra dönüşümü, sonra satırları; ek bir kaynağa bağlı yönler sonda.
        rows.sort(key=lambda row: (('direct', 'converter', 'supporting', 'indirect', 'conditional').index(row['cls']), -row['score']))
        return rows

    def rank(self, load, char, skills, style, lang):
        """Seçilen yön için ana skill adayları, mekanik nedenleriyle. Güç sırası değildir; ortak etiket neden sayılmaz."""
        key, n = ('bleed' if style == 'elebleed' else style), 1 if lang == 'en' else 0
        rule, rows, martial, scale = STYLES[key], [], self.gear.martial(load['main']), self.scaling(load)
        goal = next((w for s, _, cat in skills if cat == 'granted' for w in self.loop.wants(s) if w['strict'] and w['feeders']), None)      # silahın verdiği skill'in beklediği kaynak
        giver = next((s['name'] for s, _, cat in skills if cat == 'granted' and any(w['strict'] for w in self.loop.wants(s))), '')
        for s, status, cat in skills:
            touch = self.touch(s, key)
            if cat in ('curse', 'spirit', 'buff', 'conditional') or status != 'yes' or (cat == 'movement' and touch < 3):
                continue
            if s['use'] != 'used' and s['type'] in ('Attack', 'Spell') and key not in ('auto', 'trigger'):      # sen basmıyorsun: ana skill adayı olamaz
                continue
            if s['weapon'] == '' and cat != 'granted' and touch < 3:
                continue
            uses = self.uses_weapon(s)
            if martial and not uses and key in ('resource', 'crit', 'heavy'):       # bu yönler silahın vuruşunu büyütür: Spell yararlanmaz
                continue
            damage, why, score = self.damage(s, load, char), [], 0
            say = lambda points, code, tr, en: why.append((points, code, (tr, en)[n]))
            events = [f for f in s['facts'] if f['event'] in rule['core'] and f['event'] not in rules.BROAD and f['conf'] != 'possible']
            made = next((f for f in events if f['rel'] == 'produces'), None)
            used = next((f for f in events if f['rel'] in ('consumes', 'requires', 'triggers_on', 'fills', 'scales')), None)
            if made:
                name = self.ix.name(made['event'], lang)
                say(4, 'makes:' + made['event'], f'Metninde {name} yarattığı yazıyor.', f'Its text creates {name}.')
            if used:
                name = self.ix.name(used['event'], lang)
                say(4, 'uses:' + used['event'], f'{name} durumunu kullanıp ek bir sonuç alıyor.', f'It uses {name} for an extra result.')
            wanted = [k for k in rule.get('types') or () if k in damage['types']]
            if rule.get('types') and style != 'elebleed' and s['type'] in ('Attack', 'Spell'):
                if not wanted:
                    continue
                effect = next((e for e in damage['effects'] if e['event'] == rule['core'][0]), None)
                if effect and not effect['ok'] and not made:
                    continue                        # tür doğru ama bu durumu verecek kaynak yok (Bleeding, Poison)
                share = max((p['final'].get(k, 0) for p in damage['parts'] for k in wanted), default=0) if damage['known'] else 50
                say(1 + share / 40, 'type', f'Son hasarında {", ".join(wanted)} var; {effect["name"] if effect else name} buna bağlı.' if effect else f'Son hasarında {", ".join(wanted)} var.', f'Its final damage includes {", ".join(wanted)}, which {effect["name"]} needs.' if effect else f'Its final damage includes {", ".join(wanted)}.')
            if damage['moved']:
                source, to = ', '.join(damage['moved']), ', '.join(dict.fromkeys(k for row in damage['moved'].values() for k in row))
                say(2, 'convert', f'Kendi {source} hasarı kuşandıklarınla {to} oluyor; dönüşümü boşa harcamıyor.', f'Your gear turns its own {source} damage into {to}, so the conversion is not wasted.')
            strong = next((line for e in {'freeze': ('freeze', 'chill'), 'heavy': ('heavy_stun',), 'ignite': ('ignite',)}.get(key, ()) for line in s['text'] if rules.STRONG[e].search(line)), '')
            if key == 'freeze' and wanted and not strong and not made and s['type'] in ('Attack', 'Spell'):
                say(-0.5, 'weak', 'Cold vuruyor ama Freeze\'i güçlendiren bir satırı yok: güvenilir dondurucu sayma.', 'It hits with Cold, but no line of its own raises Freeze: do not count on it to freeze reliably.')
            if strong:
                say(2, 'strong', f'Kendi satırı bu birikimi büyütüyor: {self.ix.row(strong, lang)[1] or strong}', f'Its own line raises that buildup: {strong}')
            if uses and scale and s['weapon']:
                _, _, kind, pool = scale[0]
                say(4 if key == 'resource' else 1, 'scale', f'Silahla vuran bir Attack: maksimum {pool}\'dan gelen ek {kind} hasarını her vuruşta taşır.'.replace('  ', ' '), f'An Attack made with the weapon: every hit carries the added {kind} damage from maximum {pool}.'.replace('  ', ' '))
            if key == 'crit' and uses:
                fast = not s['cooldown'] and not waits(s)
                if fast:
                    say(1, 'crit', 'Silahın kritik şansını kullanır ve cooldown beklemeden vurur.', 'It uses the weapon\'s Critical Hit chance and hits without waiting for a cooldown.')
            if key == 'one' and touch:
                say(3, 'one', 'Aynı tuşla tekrar tekrar ya da basılı tutarak kullanılır.', 'You repeat it or hold it with one button.')
            if key == 'minion' and touch:
                say(3, 'minion', 'Senin yerine savaşan bir minion çağırır ya da yönetir.', 'It summons or commands a minion that fights for you.')
            if key in ('auto', 'trigger') and touch and not made and not used:
                say(3, 'auto', 'Kendiliğinden tetiklenir.', 'It triggers by itself.')
            if goal and cat != 'granted' and why:
                feeds = next((e for e in dict.fromkeys(f['event'] for f in goal['feeders']) if self.loop.makes(s, e, load, char, lang)), None)
                if feeds and not waits(s):
                    say(2, 'feeds', f'{self.ix.name(feeds, lang)} yaratabildiği için {giver} skill\'inin Glory\'sini doldurabilir; her vuruşta garanti değil.', f'It can {self.ix.name(feeds, lang)}, which can fill the Glory of {giver}; not guaranteed on every hit.')
            if not why:
                continue
            if waits(s):
                need = next(w for w in self.loop.wants(s) if w['strict'])
                say(-3, 'waits', f'Tek başına ana saldırı olamaz: önce {self.ix.name(need["event"], lang)} dolmalı.', f'It cannot be your only attack: {self.ix.name(need["event"], lang)} has to fill first.')
            elif s['cooldown']:
                say(-1.5, 'cooldown', f'{s["cooldown"]} saniye cooldown\'ı var; arada başka saldırı gerekir.', f'It has a {s["cooldown"]} second cooldown; you need another attack in between.')
            score = sum(points for points, _, _ in why) + (1 if s['weapon'] and not s['weapon'].startswith('Any') else 0)
            if martial and not uses and s['type'] in ('Attack', 'Spell'):
                score -= 5                          # silahın hasarını kullanmıyor: seçenek olarak kalır, öne geçmez
                say(0, 'free', 'Silahının hasarını ve özel satırlarını kullanmaz (Spell).' if s['type'] == 'Spell' else 'Silahının hasarını kullanmaz.', 'It does not use your weapon\'s damage or special lines (Spell).' if s['type'] == 'Spell' else 'It does not use your weapon\'s damage.')
            roles = self.roles(s, load, status, cat, damage)
            rows.append((score, s, why, {'card': self.ix.card(s['id'], lang), 'cat': cat, 'catName': CATEGORIES[cat][n], 'roles': [{'key': k, 'name': ROLES[k][n]} for k in roles], 'damage': damage,
                                         'spell': s['type'] == 'Spell', 'carries': self.carries(s, load, damage, lang), 'text': self.ix.row((s['text'] or [''])[0], lang)}))
        rows.sort(key=lambda row: (martial and not self.uses_weapon(row[1]), -row[0], row[1]['name']))      # silahı kullananlar önde
        rows, count = rows[:12], {}
        for _, _, why, _ in rows:
            for points, code, _ in why:
                count[code] = count.get(code, 0) + (points > 0)
        out = []
        for _, s, why, row in rows:                 # diğer seçeneklerden farkı: listede en az skill'in yapabildiği şey
            good = sorted((w for w in why if w[0] > 0), key=lambda w: (count[w[1]], -w[0]))
            rare = good[0] if good and count[good[0][1]] <= len(rows) / 2 else None
            row['versus'] = '' if not rare else ((f'Bu listedeki {len(rows)} skill\'den yalnız {count[rare[1]]} tanesi bunu yapıyor: ' if count[rare[1]] > 1 else f'Bu listede bunu yapan tek skill: ') if not n else
                                                 (f'Only {count[rare[1]]} of the {len(rows)} skills here do this: ' if count[rare[1]] > 1 else 'The only skill here that does this: ')) + rare[2]
            named = ('scale', 'convert') if any(c['state'] == 'yes' for c in row['carries']) else ()      # aynı şeyi "Yararlandığı satır" söylüyor
            shown = sorted((w for w in why if w is not rare and w[0] >= 0 and w[1] not in named), key=lambda w: -w[0])
            row['why'], row['but'] = [w[2] for w in shown][:3], [w[2] for w in why if w[0] < 0]
            out.append(row)
        return out

    # --- plan ---
    @staticmethod
    def dealt(support, damage, extra=()):
        """Support'un istediği hasar türünü skill SON haliyle veriyor mu (eşya dönüşümleri ve ek hasar dahil; alt bileşenler ayrı ayrı).
        extra: diğer support'ların ve \"Contributes to\" satırlarının kattığı türler. {'wants', 'hits', 'ok', 'parts'}; öneri ve seçilmiş support aynı cevabı alır."""
        wanted, parts = relevance.requirements(support), damage['every']
        flat = set().union(*wanted) if wanted else set()
        have = set(damage['types']) | set(extra) | relevance.granted_types(relevance.lines(support))
        hits = [k for k in DAMAGE if k in flat & have]
        lands = relevance.lines(support)
        strikes = any(linerules.HIT_ONLY.search(line) for line in lands) and not any(re.search(r'Poison|Bleed|Ignite', line) for line in lands)      # etkisi gerçek bir Hit ister
        parts = [p for p in parts if flat & set(p['types'])] if flat & set(damage['types']) else parts
        if strikes and parts:
            parts = [p for p in parts if p['hits']]
        return {'wants': flat, 'hits': hits, 'ok': (not flat or bool(hits)) and (not strikes or bool(parts) or not damage['every']), 'nohit': strikes and not parts and bool(damage['every']), 'parts': parts}

    def context(self, load, char, skills, lang, lines=()):
        """Satır koşullarının (linerules.unmet) karşılaştırılacağı build: seçili skill'ler, oluşabilen durumlar, kendi metinleri."""
        own = [(name, line) for name, line in self.lines(load)] + list(lines) + [(s['name'], line) for s in skills for line in s['text']]
        grants, tags = self.grants(load), {t for s in skills for t in [*s['tags'], s['type']]}
        events = set().union(*(self.reachable(s, load, char, [], lang) for s in skills)) if skills else set()
        events |= {'blood_loss'} if 'bleed' in events else set()      # oyunun terimi: Bleeding hasarı Blood Loss olarak birikir
        return {'names': {s['name'] for s in skills} | set(grants), 'gems': self.ix.gem_names, 'events': events, 'tags': tags, 'text': '\n'.join(line for _, line in own),
                'dual': bool(load['main'] and load['off'] and load['off']['type'] in WEAPONS), 'shield': bool(load['off'] and load['off']['type'] in ('Shield', 'Buckler')),
                'es': any(re.search(r'\+.*maximum Energy Shield', line) for _, line in own), 'you': 'on you' if lang == 'en' else 'sende'}

    def passive_fit(self, s, load, char, style, lang, far, own, left=None, others=(), skip=()):
        """Pasifleri dört gruba ayırır: 'now' hemen işler, 'needs' build'de olmayan bir mekanik ister, 'other' başka yön ya da kural değiştiren keystone,
        'unfit' bu build'e ters. Sıra: işleyen satırların puanı / ulaşım maliyeti. Uymayan satır puan getirmez."""
        en, types = lang == 'en', self.damage(s, load, char)['types']
        t, attack, pools = (lambda tr, english: english if en else tr), s['type'] == 'Attack', self.pools(load)
        score, grants = self.interest(types, style, load['main'], pools, s), self.grants(load)
        turns = [(key, STYLES[key]['name'][1 if en else 0], self.interest(types, key, load['main'], pools, s)) for key in others if key in STYLES and key != style]
        word = WEAPONS[load['main']['type']][5] if load['main'] and load['main']['type'] in WEAPONS else ''
        words = {row[5] for row in WEAPONS.values()} - {word}
        groups = {'now': [], 'needs': [], 'other': [], 'unfit': []}
        for source in self.ix.sources.values():
            if source['kind'] != 'passive' or source['name'] in grants or source['node'] in skip:
                continue
            cost = far.get(source['node'])
            if far and cost is None:
                continue
            rows = [(score(line, attack), line, linerules.unmet(line, own)) for line in source['text']]
            good, locked = [r for r in rows if r[0] and not r[2]], [r for r in rows if r[0] and r[2]]
            harm = next((line for line in source['text'] for pool in pools if re.search(rf'(?:less|reduced) maximum {pool}|You have no {pool}\b', line)), '')
            foreign = next(((w, line) for line in source['text'] for w in sorted(words) if re.search(rf'\bwith (?:Two[- ]Handed |One[- ]Handed )?{w}s?\b|wielding an? {w}\b', line)), None) if word else None
            row = {'id': source['id'], 'node': source['node'], 'name': source['name'], 'cost': cost, 'needs': [], 'over': bool(left is not None and cost and cost > left)}
            if harm and sum(r[0] for r in good + locked) >= 2:
                groups['unfit'].append((cost or 0, {**row, 'line': self.ix.row(harm, lang), 'why': t(f'Hasarını büyüten maksimum {"/".join(pools)} azalır.', f'It lowers maximum {"/".join(pools)}, which scales your damage.')}))
            elif foreign and not good and (cost or 0) <= 15 and any(re.search(rf'\b{k}\b', foreign[1]) or re.search(r'Damage|Critical|Speed', foreign[1]) for k in types):
                groups['unfit'].append((cost or 0, {**row, 'line': self.ix.row(foreign[1], lang), 'why': t(f'{foreign[0]} ister; senin silahın {word}.', f'It wants a {foreign[0]}; your weapon is a {word}.')}))
            elif sum(r[0] for r in good) >= 2:
                best = max(good, key=lambda r: r[0])
                value = (best[0] + .35 * (sum(r[0] for r in good) - best[0])) / ((cost or 0) + 3)      # aynı vuruşun farklı türlerini artıran satırlar toplanmaz: en iyisi tam, gerisi az sayılır
                named = [k for k in types if re.search(rf'\b{k}\b', best[1])]
                why = t(f'Hasarında {", ".join(named)} var.', f'Your hit deals {", ".join(named)}.') if named else t(f'Hasarın maksimum {"/".join(pools)} ile büyüyor.', f'Your damage grows with maximum {"/".join(pools)}.') if any(gearrules.POOL_ADD.search(best[1]) for _ in pools) or any(re.search(rf'increased maximum {p}', best[1]) for p in pools) else \
                    t(f'{word} kullanıyorsun.', f'You use a {word}.') if word and re.search(rf'\b{word}', best[1]) else t('Seçtiğin yöndeki satırı, build\'inde koşulu karşılanıyor.', 'Its line fits your direction and its condition is met in your build.')
                rest = sorted({n for r in locked for n in r[2]})
                row.update(line=self.ix.row(best[1], lang), needs=rest, why=why)
                if source['keystone']:
                    groups['other'].append((-value, {**row, 'why': t('Keystone: oyunun bir kuralını değiştirir. Almadan önce bütün satırlarını oku.', 'Keystone: it changes a rule of the game. Read all of its lines first.')}))
                else:
                    groups['now'].append((-value, row))
            elif sum(r[0] for r in locked) >= 2:
                best = max(locked, key=lambda r: r[0])
                need = best[2]
                groups['needs'].append((-sum(r[0] for r in locked) / ((cost or 0) + 3), {**row, 'line': self.ix.row(best[1], lang), 'needs': need, 'gem': next((self.ix.gem_names[n] for n in need if n in self.ix.gem_names), ''),
                                                                                       'why': t(f'Önce şu gerekir: {", ".join(need)}. Build\'inde yok.', f'It first needs: {", ".join(need)}. Your build does not have it.')}))
            else:
                for key, name, rate in turns:
                    hit = [(rate(line, attack), line) for line in source['text'] if not linerules.unmet(line, own)]
                    total = sum(p for p, _ in hit)
                    if total >= 3:
                        groups['other'].append((-total / ((cost or 0) + 3), {**row, 'line': self.ix.row(max(hit)[1], lang), 'why': t(f'Yön: {name}. Şu an build\'in buna dayanmıyor.', f'Direction: {name}. Your build does not rely on it now.')}))
                        break
        limits = {'now': 8, 'needs': 6, 'other': 5, 'unfit': 4}
        return {key: [row for _, row in sorted(rows, key=lambda r: (r[1]['over'], r[0], r[1]['name']))[:limits[key]]] for key, rows in groups.items()}

    def supports(self, s, load, char, style, lang, have=()):
        """Support önerileri. Her biri: neyi büyüttüğü, skill'in hangi parçasına işlediği, şartı ve bedeli. Uyumluluk PoB kurallarından; şartı karşılanmayan
        ya da son hasar türünü tutmayan ayrı listede nedeniyle döner. have: bu seçimde üretilebilen durumlar."""
        n, gem = 1 if lang == 'en' else 0, self.gems[s['gem']]
        damage, rule = self.damage(s, load, char), STYLES['bleed' if style == 'elebleed' else style]
        types, tags, parts = set(damage['types']), set(damage['tags']), damage['every']
        recommended, percent = set(gem.get('recommended') or []), self.fit.percent(gem['id']) if self.fit and gem['id'] in self.fit.compatible else {}
        needs = {f['event'] for f in s['facts'] if f['rel'] in ('consumes', 'requires', 'triggers_on', 'fills')} | set(rule['core'])
        good, bad, fed = [], [], {kind for _, _, kind, _ in self.scaling(load)}      # fed: silahın kaynaktan büyüttüğü hasar türü
        for sid in s['supports']:
            support = self.gems.get(sid)
            source = self.ix.sources.get('gem:' + sid)
            if not support or not source or (char.get('level') and source['level'] > char['level']):
                continue
            rows, score = relevance.lines(support), 0
            stop = next((e for e in support.get('blocks') or {} if e in needs or (e == 'crit' and style == 'crit')), None)
            stop = stop or next((e for e, word in STOPS.items() if e in needs and any(word.search(line) for line in rows)), None)
            deal = self.dealt(support, damage)
            flat = deal['wants']
            if stop:
                bad.append((sid in recommended, support, ('{0} yapmanı engeller.', 'Prevents {0}.')[n].format(self.ix.name(stop, lang))))
                continue
            if deal['nohit']:
                if sid in recommended:
                    bad.append((True, support, ('Etkisi gerçek bir Hit ister; bu skill Hit yapmadan durum etkisi verir.', 'Its effect needs a real Hit; this skill applies its ailment without Hitting.')[n]))
                continue
            if not deal['ok']:
                if flat & tags or sid in recommended:
                    bad.append((True, support, ('{0} hasarı ister; bu kuşanımla skill\'in {1} vuruyor.', 'Wants {0} damage; with this gear the skill hits as {1}.')[n].format('/'.join(sorted(flat)), ', '.join(damage['types']))))
                continue
            lacking = next((f for f in source['facts'] if f['rel'] in ('requires', 'consumes') and f['event'] in rules.RESOURCES and f['event'] not in have and f['conf'] == 'text'), None)
            if lacking:                             # "Ignited düşmanlara karşı" gibi: bu seçimde o durum hiç oluşmuyor
                if sid in recommended:
                    bad.append((True, support, ('{0} ister; bu seçimde onu üreten bir şey yok.', 'It needs {0}, and nothing in your choice makes it.')[n].format(self.ix.name(lacking['event'], lang))))
                continue
            hurt = {k: next((int(m.group(1)) for line in rows if (m := re.search(r'(\d+)% less (.*)Damage', line)) and k in m.group(2)), 0) for k in types}
            loss = sum(p['final'].get(k, 0) * hurt[k] for p in damage['parts'] for k in types) / 100 / max(len(damage['parts']), 1)
            if any(hurt.values()) and (loss > 20 or not damage['known'] and any(hurt[k] and k in fed for k in types)):
                bad.append((True, support, ('Vuruşunun büyük kısmı olan {0} hasarını azaltır.', 'It lowers {0} damage, which is most of your hit.')[n].format('/'.join(k for k in damage['types'] if hurt[k]))))
                continue
            line, gain = next(((line, row) for row in SUPPORT_GAINS for line in rows if row[0].search(line) and not re.search(r'\bless\b|\breduced\b|[Cc]annot', line)), ('', None))
            if not gain:
                continue
            matters = False
            if flat & types - {'Physical'}:
                share = max(p['final'].get(k, 0) for p in damage['parts'] for k in flat & types)      # çok olan tür daha önemli (sayı bilinmiyorsa yalnız sıra için)
                if share < 35 and sid not in recommended:
                    continue
                score += share / 25 + (2 if flat & fed else 0)
                matters = True
            event = next((f for f in source['facts'] if f['event'] in rule['core'] and f['event'] not in rules.BROAD and f['rel'] in ('produces', 'scales', 'consumes', 'requires')), None)
            if event:
                score, matters = score + 3, True
            if style == 'crit' and any(re.search(r'Supported Skills? .*(?:increased|more|\bto) .*Critical', row) for row in rows):
                score, matters = score + 4, True
            if sid in recommended:
                score, matters = score + 2, True
            if not matters:
                continue
            touched = deal['parts']
            if re.search(r'Projectiles?\b', line) and gain[1].startswith('Projectile'):
                touched = [p for p in touched if not any('Number of Projectiles cannot be modified' in row for row in p['text'])]
            if not touched:
                bad.append((sid in recommended, support, ('Skill\'in hiçbir parçasına işlemiyor.', 'It affects no part of the skill.')[n]))
                continue
            why = [gain[2 if n else 1]]
            if flat & types:
                why.append(('Son hasar türün {0} olduğu için geçerli.', 'It applies because your final damage type is {0}.')[n].format(', '.join(sorted(flat & types))))
            if len(parts) > 1 and len(touched) < len(parts):
                why.append(('Yalnız şu parçaya işler: {0}.', 'Works only on this part: {0}.')[n].format(', '.join(dict.fromkeys(p['label'] for p in touched))))
            if event:
                why.append(('Bu yönün mekaniğini besler: {0}.', 'Feeds the mechanic of this direction: {0}.')[n].format(self.ix.name(event['event'], lang)))
            score += percent.get(sid, 0) / 40 - (3 if 'Lineage' in support['tags'] else 0)      # nadir Lineage support'lar geride
            needs_line = next((row for row in rows if SUPPORT_IF.search(row)), '')
            price = [row for row in rows if SUPPORT_COST.search(row) and row != line][:2]
            risks = [self.ix.row(row, lang)[1] or row for row in price]
            if source['spirit']:
                risks.append(('{0} Spirit ayırır.', 'Reserves {0} Spirit.')[n].format(source['spirit']))
            good.append((score, support, source, {'why': why, 'if': self.ix.row(needs_line, lang) if needs_line else None, 'risks': risks, 'line': self.ix.row(line, lang), 'game': sid in recommended,
                                                  'cls': 'conditional' if needs_line else 'supporting', 'parts': [p['label'] for p in touched] if len(parts) > 1 else []}))
        good.sort(key=lambda row: (-row[0], row[1]['name']))
        out, taken = [], set()
        for score, support, source, row in good:
            family = set(support.get('family') or [re.sub(r' (?:I{1,3}|IV|V)$', '', support['name'])])
            if family & taken:
                continue
            taken |= family
            out.append({'card': self.ix.card(source['id'], lang), **row})
            if len(out) == 8:
                break
        bad.sort(key=lambda row: (not row[0], row[1]['name']))
        return {'good': out, 'bad': [{'name': support['name'], 'why': why} for _, support, why in bad[:4]]}

    def distance(self, cls):
        """Sınıf başlangıcından her pasife gereken puan (en kısa yol; ascendancy pasifleri hariç)."""
        if cls not in self.paths:
            start = next((c['start'] for c in self.tree.get('classes') or [] if c['name'] == cls), None)
            nodes, seen, queue = self.tree.get('nodes') or {}, {start: 0} if start else {}, deque([start] if start else [])
            while queue:
                at = queue.popleft()
                for to in self.links.get(at, ()):
                    node = nodes.get(to)
                    if to in seen or not node or node.get('a') or node.get('t') in ('classStart', 'ascStart'):
                        continue
                    seen[to] = seen[at] + 1
                    queue.append(to)
            self.paths[cls] = seen
        return self.paths[cls]

    def pools(self, load):
        return sorted({pool for _, _, _, pool in self.scaling(load)})

    def interest(self, types, style, weapon, pools=(), skill=None):
        """Bir satırın bu plana değme puanı."""
        rule = STYLES['bleed' if style == 'elebleed' else style]
        line_rule = re.compile(rf'maximum (?:{"|".join(pools)})' if style == 'resource' and pools else rule['line'])
        word = WEAPONS[weapon['type']][5] if weapon and weapon['type'] in WEAPONS else ''
        hands = {1: 'One', 2: 'Two'}[WEAPONS[weapon['type']][2]] if word else ''

        def score(line, attack):
            if style != 'tank' and re.search(r'^Deals [\d.]+ to|^Time Freeze|Ground duration|\bon you\b|against you|by an Enemy|by Enemies|\bto you\b|[Yy]ou take|Rarity|taken|Damage Reduction|Thorns|Avoid', line) or style not in ('tank', 'resource') and linerules.role(line) == 'guard':
                return 0                     # sana yapılanla ilgili satır, verdiğin hasara yardım etmez
            if re.search(r'\bMinions?\b|\bCompanion|\bTotem|\bAllies\b', line) and style != 'minion':
                return 0
            other = [w for w in {row[5] for row in WEAPONS.values()} if w != word and re.search(rf'\b{w}s?\b', line)]
            if other or not linerules.fits(line, 'Attack' if attack else 'Spell', skill) or linerules.drawback(line):
                return 0
            kin = re.search(rf'\b({ANY}|Elemental) (?:Skills|Spells|Attacks)\b', line)       # "Critical Hit Chance with Lightning Skills"
            if kin and not (set(ELEMENTAL) if kin.group(1) == 'Elemental' else {kin.group(1)}) & set(types):
                return 0
            named = [k for k in DAMAGE if re.search(rf'\b{k} Damage', line)]
            if named and not set(named) & set(types) and not re.search(r'taken|Resistance', line):
                return 0
            back = style == 'resource' and any(linerules.sustain(line, pool) for pool in ('Mana', 'Life'))      # "Recover 2% of maximum Mana": havuzu büyütmez, geri verir
            points = (1 if back else 3) * bool(line_rule.search(line)) + 2 * bool(set(named) & set(types)) + 2 * bool(word and re.search(rf'\b{word}s?\b', line))
            points += 2 * any((gives := linerules.inflicts(line, event)) and gives['to'] == 'enemy' for event in rule['core'] if event in linerules.AILMENTS)      # durumu gerçekten veren satır, onu yalnız anandan önde
            points += bool('Elemental Damage' in line and set(types) & set(ELEMENTAL)) + bool(hands and f'{hands}' in line and 'Handed' in line)
            return points
        return score

    def passives(self, s, load, char, style, lang, far=None):
        """Gruplanmış notable ve keystone adayları. Yol değildir: maliyet yalnız sınıf başlangıcından en kısa uzaklıktır."""
        n, types = 1 if lang == 'en' else 0, self.damage(s, load, char)['types']
        score, attack = self.interest(types, style, load['main'], self.pools(load), s), s['type'] == 'Attack'
        far, grants = far or (self.distance(char['cls']) if char['cls'] else {}), self.grants(load)
        groups = {key: [] for key, _, _ in GROUPS}
        keys, own = [], self.context(load, char, [s] + [self.ix.sources[self.ix.gem_names[g]] for g in grants if self.ix.gem_names.get(g) in self.ix.sources], lang)
        for source in self.ix.sources.values():
            if source['kind'] != 'passive' or source['name'] in grants:
                continue
            points = [(score(line, attack) if not linerules.unmet(line, own) else 0, line) for line in source['text']]
            total, best = sum(p for p, _ in points), max(points, default=(0, ''))
            cost = far.get(source['node'])
            if total < 2 or not best[1] or (far and cost is None) or (char.get('points') and cost and cost > char['points']):
                continue
            row = {'id': source['id'], 'node': source['node'], 'name': source['name'], 'cost': cost, 'line': self.ix.row(best[1], lang), 'score': total}
            if source['keystone']:
                keys.append(row)
                continue
            group = next((key for key, _, pattern in GROUPS[1:] if re.search(pattern, best[1])), 'damage')
            groups[group].append(row)
        order = lambda row: (row['cost'] is None, -row['score'] * 6 + (row['cost'] or 0), row['name'])
        out = [{'key': key, 'name': name[n], 'nodes': sorted(groups[key], key=order)[:4]} for key, name, _ in GROUPS if groups[key]]
        if keys:
            out.append({'key': 'keystone', 'name': ('Keystone (kural değiştirir, bedelini oku)', 'Keystone (changes a rule, read its drawback)')[n], 'nodes': sorted(keys, key=order)[:4]})
        return out

    def ascendancies(self, s, load, char, style, lang):
        types, rows = self.damage(s, load, char)['types'], {}
        score, attack = self.interest(types, style, load['main'], self.pools(load), s), s['type'] == 'Attack'
        for source in self.ix.sources.values():
            if source['kind'] != 'ascendancy' or (char['asc'] and source['asc'] != char['asc']) or source['asc'] not in self.ix.asc_names or (char['cls'] and self.ix.asc_names[source['asc']][1] != char['cls']):
                continue
            points = [(score(line, attack), line) for line in source['text']]
            link = self.ix.link(source['id'], s['id']) or self.ix.link(s['id'], source['id'])
            total = sum(p for p, _ in points) + (4 if link and not link['conflict'] and link['event'] not in rules.BROAD else 0)
            if total >= 3:
                rows.setdefault(source['asc'], []).append((total, source, max(points, default=(0, ''))[1]))
        out = []
        for asc, found in rows.items():
            found.sort(key=lambda row: (-row[0], row[1]['name']))
            name, cls = self.ix.asc_names[asc]
            out.append((-sum(row[0] for row in found[:3]), {'id': asc, 'name': name, 'cls': cls, 'nodes': [
                {**self.ix.card(source['id'], lang), 'line': self.ix.row(line, lang)} for _, source, line in found[:3]]}))
        out.sort(key=lambda row: (row[0], row[1]['name']))
        return [row for _, row in out[:4]]

    def lacks(self, row, own):
        """Yardımcı skill'in kendi çalışma koşullarından bu build'de karşılanmayanlar: [ad]. Kendi türü (Curse, Warcry, Herald...) koşul sayılmaz; metninin ilk cümleleri neye bağlı olduğunu söyler."""
        makes = {f['event'] for f in row['facts'] if f['rel'] == 'produces'}
        mine = {**own, 'names': own['names'] | {row['name']}, 'events': own['events'] | makes, 'text': own['text'] + '\n' + '\n'.join(row['text']), 'tags': own['tags'] | set(row['tags']) - {'Slam', 'Attack', 'Spell', 'Projectile', 'Minion', 'Totem', 'Companion'} | {'Curse', 'Mark', 'Meta', 'Herald', 'Warcry'} & {row['type'], *row['tags']}}
        out = [n for e in self.gems[row['gem']]['effects'][:1] for n in linerules.unmet(e.get('description') or '', mine) if not any(conditions.spare(f) and self.ix.name(f['event'], 'en').lower().startswith(n.lower()) for f in row['facts'])]
        for f in row['facts']:
            if f['rel'] in ('consumes', 'requires', 'triggers_on', 'fills') and f['conf'] == 'text' and f['event'] in (*rules.RESOURCES, 'blood_loss') and f['event'] not in own['events'] \
                    and not conditions.spare(f):
                out.append(self.ix.name(f['event'], 'en'))
        return list(dict.fromkeys(out)), mine

    def ready(self, row, own, event, before):
        """Zincir önerisi bu build'de çalışır mı. Ana skill'den sonra gelen skill'in istediği olay zaten ana skill'den gelir; geri kalan koşulları build karşılamalı."""
        missing, _ = self.lacks(row, own if before else {**own, 'events': own['events'] | {event}})
        return not missing

    def helps(self, row, s, load, own, score, types, lang, focus=()):
        """(puan, satır): curse / buff / Spirit skill'inin ANA skill'in hasarını gerçekten büyüten satırı; yoksa None. Metinde aynı hasar türünün geçmesi yetmez:
        yardımcının kendi vurduğu hasar ya da build'de olmayan bir mekaniğe (Blood Loss, Slam) bağlı etkisi ana skill'e yaramaz."""
        missing, mine = self.lacks(row, own)
        if missing:
            return None
        # Ana skill'in uyguladığı durum etkisinden beslenen yardımcı (Poison'ı yayan Herald of Plague).
        made = [e for e in linerules.AILMENTS if self.loop.makes(s, e, load, {}, lang)]
        feeds = next((line for line in row['text'] if any(linerules.thrives(line, e) for e in made) and not linerules.unmet(line, mine)), '')
        best = (4, feeds) if feeds else None
        types = {*types, *(rules.OVER_TIME[e][0] for e in made if e in rules.OVER_TIME and e in focus)}      # Poison yönünde asıl hasar Chaos'tur: Chaos Resistance düşüren Curse işe yarar
        for line in row['text']:
            if not AID.search(line) or linerules.unmet(line, mine) or not linerules.fits(line, s['type'], s if row['id'] != s['id'] and re.search(r'^(?:Your )?[A-Z]\w+ (?:Skills|Attacks|Spells)', line) else None):
                continue
            points = score(line, s['type'] == 'Attack')
            foe = re.search(rf'({ANY}|Elemental)[^.]* Resistances?', line)
            if foe and (linerules.role(line) == 'pierce' or {'Curse', 'Mark'} & set(row['tags'])) and set(ELEMENTAL if foe.group(1) == 'Elemental' else (foe.group(1),)) & set(types):
                points += 3
            if points >= 2 and (not best or points > best[0]):
                best = (points, line)
        return best

    def partners(self, s, load, skills, lang, style=''):
        """Ana skill'in yanına: ondan önce / sonra gelenler, curse, buff, hareket. Yalnız bu kuşanımla kullanılabilenler."""
        usable_ids = {row['id']: cat for row, status, cat in skills if status in ('yes', 'set2')}
        out, seen, struck = [], {s['name']}, set(self.damage(s, load, {})['struck'])
        own = self.context(load, {}, [s] + [row for row, _, cat in skills if cat == 'granted'], lang)
        score = self.interest(self.damage(s, load, {})['types'], style or 'one', load['main'], self.pools(load), s)
        for idea in self.ix.explore_source(s['id'], limit=60)['ideas']:
            ids = idea['ids']
            other = [i for i in (ids[-1] if ids[0] == s['id'] else ids[0], *idea['alt']) if i in usable_ids and self.ix.sources[i]['name'] not in seen]
            if len(ids) < 2 or not other:
                continue
            caused = idea['link']['made']['event']
            if ids[0] == s['id'] and caused in rules.AILMENT_EVENT.values() and rules.INNATE[caused][1] != 'source' and not set(rules.INNATE[caused][0]) & struck:
                continue                            # skill'in metni Ignite der ama bu kuşanımla Fire vurmuyor
            before = ids[0] != s['id']
            other = [i for i in other if self.ready(self.ix.sources[i], own, idea['link']['event'], before)]      # kendi koşulu sağlanmayan yardımcı önerilmez
            if not other:
                continue
            pick = other[0]
            row = {'ids': [pick, s['id']] if before else [s['id'], pick], 'link': self.ix.link(*([pick, s['id']] if before else [s['id'], pick]), idea['link']['event']), 'alt': other[1:5], 'altSide': 'start' if before else 'end'}
            if not row['link'] or row['link']['conflict']:
                continue
            seen.add(self.ix.sources[pick]['name'])
            out.append({'role': 'before' if before else 'after', 'cat': usable_ids[pick], 'idea': self.ix.idea(row, lang)})
        types = self.damage(s, load, {})['types']
        extras = []
        for row, status, cat in skills:
            if status != 'yes' or cat not in ('curse', 'buff', 'spirit', 'movement') or row['name'] in seen:
                continue
            if cat == 'movement':
                if row['weapon'] and not row['weapon'].startswith('Any'):
                    extras.append((cat, 0, {'card': self.ix.card(row['id'], lang), 'cat': cat, 'line': self.ix.row((row['text'] or [''])[0], lang)}))
                continue
            gain = self.helps(row, s, load, own, score, types, lang, STYLES[style]['core'] if style in STYLES else ('bleed',) if style else ())
            if gain:
                extras.append((cat, -gain[0], {'card': self.ix.card(row['id'], lang), 'cat': cat, 'line': self.ix.row(gain[1], lang)}))
        if style == 'crit':
            for sid in self.ix.users('crit'):
                if usable_ids.get(sid) and self.ix.sources[sid]['name'] not in seen:
                    extras.append(('payoff', 0, {'card': self.ix.card(sid, lang), 'cat': 'payoff', 'line': self.ix.row((self.ix.sources[sid]['text'] or [''])[0], lang)}))
        few = []
        for cat in ('payoff', 'curse', 'buff', 'spirit', 'movement'):
            few += [row for c, _, row in sorted(extras, key=lambda e: (e[1], e[2]['card']['name'])) if c == cat][:2]
        return out[:8], few

    def items(self, s, load, char, style, lang):
        """Bu yöne ve skill'e değen, boş yuvalardaki unique'ler."""
        types, attack = self.damage(s, load, char)['types'], s['type'] == 'Attack'
        score, worn = self.interest(types, style, load['main'], self.pools(load), s), {i['slot'] for i in self.worn(load)}
        rows = []
        for name, u in self.uniques.items():
            source = self.ix.sources.get('unique:' + name)
            if not source or u['slot'] in worn or u['slot'] in ('weapon', 'offhand', 'flask', 'jewel') or (char.get('level') and source['level'] > char['level']):
                continue
            points = [(score(line, attack), line) for line in u['lines']]
            link = self.ix.link(source['id'], s['id']) or self.ix.link(s['id'], source['id'])
            total = sum(p for p, _ in points) + (4 if link and not link['conflict'] and link['event'] not in rules.BROAD else 0)
            if total >= 4:
                rows.append((-total, name, {'card': self.ix.card(source['id'], lang), 'line': self.ix.row(link['made']['line'] if link and not max(points)[0] else max(points)[1], lang)}))
        rows.sort(key=lambda row: row[:2])
        out, slots = [], {}
        for _, _, row in rows:
            slot = row['card'].get('slot')
            if slots.get(slot, 0) < 2:
                slots[slot] = slots.get(slot, 0) + 1
                out.append(row)
        return out[:8]

    # --- birlikte ne oluyor ---
    def interactions(self, load, char, lang):
        """Kuşanılanların birbirine etkisi ve bedelleri: [{level, text, line}]. Seviyeler Index.check ile aynı."""
        n, out = 1 if lang == 'en' else 0, []
        rows, main = self.lines(load), load['main']
        say = lambda level, tr, en, line='', src='': out.append({'level': level, 'text': (tr, en)[n], 'line': self.ix.row(line, lang, src) if line else None})
        find = lambda pattern: next(((src, line) for src, line in rows if re.search(pattern, line)), None)
        for part in self.gear.check(load, char, lang):
            lead = '' if part['set'] == 1 else ('2. set: ', 'Set 2: ')[n]
            out += [{**note, 'text': lead + note['text']} for note in part['notes']]
        moves = [(src, line) for src, line in rows if any(p.search(line) for p in ITEM_CONVERT) and 'Damage' in line and not re.search('Life|Mana', line)]
        gains = [(src, line) for src, line in rows if EXTRA.match(line)]
        for src, line in gains:
            other = next((m for m in moves if re.search(rf'of (?:{EXTRA.match(line).group(3)}|Elemental) Damage', m[1], re.I)), None)
            if other:
                kind = EXTRA.match(line).group(3)
                say('uncertain', f'{src} eklediği {kind} hasarı, {other[0]} dönüşümüyle aynı adımda hesaplanır (oyunun terim açıklaması); buna göre bir daha dönüşmez ve {kind} kalır. Oyunda doğrula.',
                    f'The extra {kind} damage from {src} is worked out in the same step as the conversion from {other[0]} (the game\'s own term text), so it is not converted again and stays {kind}. Check it in game.', line, src)
        mana, before = find(r'maximum Mana$|of maximum Mana'), find(r'taken from Mana before Life')
        if before:
            say('risk', 'Aynı Mana hem hasarı karşılar hem skill bedelini öder' + (' hem de vuruş hasarını büyütür' if mana and 'of maximum Mana' in ' '.join(line for _, line in rows) else '') + ': Mana yenilenmesi olmadan bitebilir.',
                'The same Mana absorbs damage and pays for skills' + (' and feeds your hit damage' if mana and 'of maximum Mana' in ' '.join(line for _, line in rows) else '') + ': without recovery it can run dry.', before[1], before[0])
        allies = find(r'^Allies in your Presence (?!.*\byou\b)')
        if allies:
            say('info', f'{allies[0]}: "Allies" diyen satırlar minion ve parti arkadaşların içindir; senin vuruşuna sayma.', f'{allies[0]}: lines that say "Allies" are for minions and party members; do not count them for your own hits.', allies[1], allies[0])
        lowest = find(r'Resist Elemental Damage based on their Lowest')
        if lowest:
            say('info', 'Presence\'ındaki düşmanlar en zayıf dirençleriyle korunur: tek bir elementin direncini kırman yeter.', 'Enemies in your Presence defend with their lowest resistance: lowering one element is enough.', lowest[1], lowest[0])
        slots = {}
        for i in load['items']:
            slots.setdefault(i['slot'], []).append(i['name'])
        for slot, names in slots.items():
            if len(names) > (2 if slot == 'ring' else 99 if slot in ('jewel', 'flask', 'tree') else 1):
                say('block', f'Aynı yuvaya giriyorlar, birini seçmelisin: {", ".join(names)}', f'They go in the same slot, pick one: {", ".join(names)}')
        for i in self.worn(load):
            if char.get('about') and i['level'] > char['level']:             # seviye aşama adından tahmin: engel denmez
                say('info', f'{i["name"]} {i["level"]}. seviye ister. Aşamanın seviyesi yaklaşık olduğu için takılıp takılamayacağını kesin söyleyemeyiz.', f'{i["name"]} needs level {i["level"]}. The level of this stage is approximate, so we cannot say for sure whether it can be worn.')
            elif char.get('level') and i['level'] > char['level']:
                say('block', f'{i["name"]} {i["level"]}. seviye ister, sen {char["level"]}. seviyedesin.', f'{i["name"]} needs level {i["level"]}; you are level {char["level"]}.')
        return out

    # --- yanıt ---
    def discover(self, request):
        """POST /api/discover: her aşamada yalnız o aşamanın bilgisi. {loadout, char, style, skill, lang}"""
        lang = 'en' if request.get('lang') == 'en' else 'tr'
        load, char = self.read(request)
        if not load['main']:
            return None
        skills, n = self.skills(load), 1 if lang == 'en' else 0
        main = load['main']
        out = {'weapon': {'name': main['name'], 'base': main['base'], 'type': main['type'], 'typeName': WEAPONS[main['type']][n] if main['type'] in WEAPONS else main['type'], 'pasted': main['pasted'],
                          'card': self.ix.card(main['source'], lang) if main['source'] in self.ix.sources else None, 'level': main['level']},
               'notes': self.interactions(load, char, lang), 'worn': self.wearing(load, lang), 'sets': [{k: part[k] for k in ('set', 'main', 'off', 'ok', 'state', 'needs')} for part in self.gear.check(load, char, lang)], 'grants': [{'name': k, 'by': v, 'id': self.ix.gem_names.get(k, '')} for k, v in self.grants(load).items()]}
        if main['type'] not in WEAPONS:
            return None
        style = request.get('style') if request.get('style') in STYLES or request.get('style') == 'elebleed' else ''
        chosen = self.ix.sources.get(str(request.get('skill') or '')) if style else None
        if not style:
            out['mods'] = self.mods(load, skills, lang)
            out['directions'] = self.directions(load, char, skills, lang)
            groups = {}
            for s, status, cat in skills:
                groups.setdefault(cat, []).append({'id': s['id'], 'name': s['name'], 'slug': s['slug'], 'img': s['img'], 'need': '' if status == 'yes' else status})
            out['skills'] = [{'key': key, 'name': name[n], 'list': sorted(groups[key], key=lambda r: r['name'])} for key, name in CATEGORIES.items() if key in groups]
            return out
        out['style'] = style
        if not chosen or chosen['kind'] != 'skill':
            out['choices'] = self.rank(load, char, skills, style, lang)
            return out
        found = next(((status, cat) for s, status, cat in skills if s['id'] == chosen['id']), None)
        if not found:
            out['blocked'] = chosen['name']
            return out
        before, extras = self.partners(chosen, load, skills, lang, style)
        loop = self.loop.plan(load, char, chosen, skills, lang)
        # Silah ve yuva denetimi burada interactions() ile yapılır (yan el, Giant's Blood); Index.check'e yalnız giyilenler ve skill gider.
        ids = [i['source'] for i in self.worn(load) if i['source'] and i is not load['off']] + [chosen['id']]
        out.update(skill=self.ix.card(chosen['id'], lang, full=True), damage=self.damage(chosen, load, char), cat=CATEGORIES[found[1]][n], carries=self.carries(chosen, load, self.damage(chosen, load, char), lang), status=found[0], partners=before, extras=extras,
                   loop=loop,
                   supports=self.supports(chosen, load, char, style, lang, self.reachable(chosen, load, char, skills, lang)), passives=self.passives(chosen, load, char, style, lang),
                   ascendancies=self.ascendancies(chosen, load, char, style, lang), items=self.items(chosen, load, char, style, lang),
                   warnings=self.ix.localize([w for w in self.ix.check(ids, char) if w['code'] not in ('slot', 'level')], n == 1), title=self.title(style, chosen, load, char))
        needs = [i for i, _ in self.need(style, load, char, skills)]
        out['needs'] = [self.ix.card(i, lang) for i in needs]
        equip = self.gear.check(load, char, lang)
        out['complete'] = self.loop.complete(load, char, chosen, skills, loop, equip, out['warnings'], needs, lang)
        if out['complete']['verdict'] == 'experimental':
            out['title'] = ('Deneysel: oyun içinde doğrulama gerekli', 'Experimental: needs testing in game')[n]
        return out

    def reachable(self, s, load, char, skills, lang):
        """Bu seçimde oluşabilen durumlar: skill'in kendisi, giyilenler ve silahın verdiği skill'ler."""
        worn = [self.ix.sources[i['source']] for i in self.worn(load) if i['source'] in self.ix.sources] + [row for row, _, cat in skills if cat == 'granted']
        return {e for e in rules.RESOURCES if self.loop.makes(s, e, load, char, lang) or any(f['event'] == e and f['rel'] == 'produces' and f['conf'] in ('text', 'data') for w in worn for f in w['facts'])}

    def need(self, style, load, char, skills):
        if style != 'elebleed':
            return []
        return [(i, line) for i, kind, line in self.openers.get('Bleeding', []) if kind in ('Elemental', 'All')][:4]

    @staticmethod
    def leading(damage):
        """Son hasar türleri, payı büyükten küçüğe."""
        return sorted(damage['types'], key=lambda k: -max((p['final'].get(k, 0) for p in damage['parts']), default=0))

    def title(self, style, s, load, char):
        """Kısa build adı: 'Cold Critical Perfect Strike'."""
        types = self.leading(self.damage(s, load, char))
        pools = self.pools(load)
        name = 'Elemental Bleeding' if style == 'elebleed' else f'{pools[0]} Stacking' if style == 'resource' and pools else STYLES[style]['name'][1]
        return ' '.join(dict.fromkeys(w for w in (types[0] if types and style in ('crit', 'heavy', 'one', 'clear', 'resource') else '', name, s['name'], self.ix.asc_names[char['asc']][0] if char['asc'] else '') if w))

    def explore_style(self, style, lang, me=None, limit=24):
        """Silahsız başlangıç: tarza uyan fikirler ve silah türüne göre ana skill'ler."""
        lists = [self.ix.explore_event(e, limit=12)['ideas'] for e in STYLES[style]['core'] if e not in rules.BROAD]
        if style == 'chain':                 # zincir ancak ölümle beslenen patlamadan doğar: herhangi bir "patlayan" skill yetmez
            lists = [[i for i in self.ix.explore_event(e, limit=80)['ideas'] if {'kill_explosion', 'corpse_explosion', 'chain_explosion'} & {i['link']['event'], *i['link']['results']}][:12] for e in ('kill', 'killing_blow', 'corpse', 'shatter')]
        if style == 'trigger':               # tetikleme bir sonuç değil bağın kendisidir: "olay olunca çalışır" bağları toplanır
            lists = [[i for i in self.ix.explore_event(e, limit=60)['ideas'] if i['link']['rel'] == 'triggers_on'][:6]
                     for e in ('crit', 'freeze', 'ignite', 'shock', 'kill', 'block', 'hit_taken', 'heavy_stun', 'dodge')]
        ideas = list({tuple(i['ids']): i for i in self.ix.mix(*lists)}.values())
        by = {}
        for s in self.rows:
            if s['tier'] and (s['type'] in ('Attack', 'Spell', 'Minion') or style == 'trigger' and 'Meta' in s['tags']) and 'Travel' not in s['tags']:
                points = self.touch(s, style)
                types = STYLES[style].get('types')
                if points >= (2 if types or style not in ('one', 'crit', 'trigger') else 1) and (not types or not s['weapon'] or set(types) & set(convert(self.gems[s['gem']], None, [])['types'])):
                    for kind in ([p for p in re.split(r', | or ', s['weapon']) if p in WEAPONS] or ['']) if s['weapon'] else ['']:
                        by.setdefault(kind, []).append((-points, s['name'], s['id']))
        n = 1 if lang == 'en' else 0
        strict = re.compile(STYLES[style].get('proof') or STYLES[style]['line'])
        fits = lambda line: bool(strict.search(line)) and not re.search(r'^Grants|\breduced\b|^No |^Cannot be|^Lose |by an Enemy|\bon you\b', line)
        def proven(kind):
            rows = []
            for s in self.ix.sources.values():
                if s['kind'] == kind and s.get('slot') not in ('flask', 'jewel'):
                    line = next((row for row in s.get('text') or [] if (gearrules.scaling([('', row)]) if style == 'resource' else rules.blast(row) in ('kill_explosion', 'corpse_explosion', 'chain_explosion') if style == 'chain' else fits(row))), '')
                    core = next((f['line'] for f in s['facts'] if f['event'] in STYLES[style]['core'] and f['rel'] in ('produces', 'consumes', 'triggers_on', 'fills') and f['conf'] in ('text', 'data')), '')
                    if line:
                        rows.append((not core, s['name'], {**self.ix.card(s['id'], lang), 'line': self.ix.row(line, lang)}))
            return [row for _, _, row in sorted(rows, key=lambda r: r[:2])]
        items, nodes = proven('unique'), proven('ascendancy')
        extra = {'price': STYLE_PRICE[style][n], 'core': [{'key': e, 'name': self.ix.name(e, lang), 'makes': len(self.ix.by_event.get(e, {}).get('produces', {})), 'uses': len(self.ix.users(e))} for e in STYLES[style]['core'] if self.ix.by_event.get(e)],
                 'items': items[:9], 'ascs': nodes[:9]}
        skills = [{'type': kind, 'name': WEAPONS[kind][n] if kind else ('Silah şartı yok', 'No weapon needed')[n], 'cards': [self.ix.card(i, lang) for _, _, i in sorted(rows)[:6]]} for kind, rows in by.items()]
        skills.sort(key=lambda row: (not row['type'], -len(row['cards'])))
        return {**self.ix.payload({'ideas': ideas[:limit], 'blast': style in ('chain', 'auto', 'clear')}, lang, me), 'style': style, 'name': STYLES[style]['name'][n], 'say': STYLES[style]['say'][n], 'byWeapon': skills, **extra}
