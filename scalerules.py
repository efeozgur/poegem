"""Hasar katmanlarının kural tablosu (scaling.py kullanır): bir satır hasarın HANGİ basamağına girer ve sayısı nedir.

Satırın kime işlediğine burada karar verilmez; onu linerules okur (scope, within, fits, unmet). Eşya, skill, pasif ya da Keystone adı yazılmaz.
Her özel kuralın kaynağı ve doğrulanma durumu RULES'tadır; oyun sürümü değişince buradan gözden geçirilir (test: tests/test_scaling.py, alıntılar data/keywords.json ile karşılaştırılır).
"""
import functools
import re

TYPES = ('Physical', 'Fire', 'Cold', 'Lightning', 'Chaos')
ELEMENTAL = ('Fire', 'Cold', 'Lightning')

# Katman: anahtar -> (Türkçe ad, İngilizce ad, Türkçe öğretici cümle, İngilizcesi). Sıra, oyunun hesap sırasıdır.
LAYERS = {
    'base': ('Taban hasar', 'Base damage', 'Her şey bunun üstüne biner. Attack\'ta silahın, Spell\'de gem seviyesinin sayısıdır.', 'Everything multiplies this. For an Attack it is the weapon, for a Spell the gem level.'),
    'level': ('Gem seviyesi', 'Gem level', 'Skill\'in kendi çarpanını ya da taban hasarını yükseltir.', 'Raises the multiplier or the base damage of the skill itself.'),
    'added': ('Eklenen hasar', 'Added damage', 'Tabana düz sayı ekler; skill\'in çarpanı bunu da çarpar.', 'Adds a flat number to the base; the skill multiplier applies to it as well.'),
    'convert': ('Dönüşüm', 'Conversion', 'Hasarın türünü değiştirir, miktarını artırmaz. Dönüşen kısım artık yalnız yeni türün artışlarından yararlanır.', 'Changes the type, not the amount. The converted part only benefits from modifiers of the new type.'),
    'extra': ('Ek olarak kazanılan', 'Gained as extra', 'Mevcut hasarın bir yüzdesini başka türde ekler; eskisini azaltmaz.', 'Adds a percentage of your damage as another type without lowering the original.'),
    'increased': ('Increased', 'Increased', 'Hepsi kendi aralarında toplanır, sonra bir kez çarpılır. Çoğaldıkça her yenisinin katkısı azalır.', 'All of them add up and multiply once. The more you have, the less each new one gives.'),
    'more': ('More', 'More', 'Her biri tek başına çarpar; diğerleriyle toplanmaz.', 'Each one multiplies on its own; they do not add up.'),
    'crit_chance': ('Kritik şansı', 'Critical chance', 'Vuruşun kaçta kaçının kritik olduğunu belirler. Ancak kritik bonusuyla birlikte değer kazanır.', 'Decides how many hits are critical. It is worth something only together with the critical bonus.'),
    'crit_bonus': ('Kritik bonusu', 'Critical bonus', 'Yalnız kritik olan vuruşu büyütür. Kritik şansı düşükse etkisi de düşüktür.', 'Raises only the hits that are critical. With a low chance it does little.'),
    'enemy': ('Düşmanın koruması', 'Enemy mitigation', 'Direnci, zırhı ya da aldığı hasarı değiştirir. Boss\'ta dirençler yüksek olduğu için burada farkı büyüktür.', 'Changes resistance, armour or damage taken. Bosses resist more, so it matters more there.'),
    'speed': ('Vuruş sıklığı', 'Hit frequency', 'Vuruşu büyütmez; saniyede kaç kez vurduğunu değiştirir.', 'Does not make the hit bigger; changes how often you hit.'),
    'delivery': ('Vuruşun ulaşması', 'Delivery', 'Kaç mermi çıktığını, zincirlemeyi, delmeyi belirler. Çok mermi tek hedefte çok isabet demek değildir.', 'Projectile count, chaining, piercing. More projectiles does not mean more hits on one target.'),
    'area': ('Alan', 'Area', 'Kaç düşmana ulaştığını değiştirir; tek hedefteki vuruşu büyütmez.', 'Changes how many enemies you reach; it does not make a single hit bigger.'),
    'ailment': ('Durum etkisi', 'Ailment', 'Ignite, Poison, Bleeding gibi etkinin şansını, gücünü ya da süresini değiştirir; vuruşun kendisini büyütmez.', 'Changes the chance, magnitude or duration of an ailment, not the hit itself.'),
    'dot': ('Zamanla hasar', 'Damage over time', 'Yalnız saniyelik hasara işler, vuruşa işlemez.', 'Works only on damage per second, not on hits.'),
}
HIT_LAYERS = ('base', 'level', 'added', 'convert', 'extra', 'increased', 'more', 'crit_chance', 'crit_bonus')       # vuruşun büyüklüğünü değiştirenler

# Düşman tarafı tek tür değildir: her birinin yeri ayrı.
ENEMY = {
    'pen': ('Direnç delme', 'Penetration', 'Yalnız Hit\'te, direnci o vuruş için düşürür.', 'Lowers resistance for that hit only; needs a Hit.'),
    'exposure': ('Exposure', 'Exposure', 'Elemental dirençleri düşürür; güçlü düşmanlarda etkisi azalır.', 'Lowers elemental resistances; weaker on strong enemies.'),
    'resist': ('Direnç düşürme', 'Lower resistance', 'Düşmanın direncini bir süre düşürür (Curse gibi).', 'Lowers enemy resistance for a while (a Curse, for example).'),
    'armour': ('Zırh kırma', 'Armour Break', 'Zırhı düşürür; tamamen kırılınca Physical Hit\'ler daha çok vurur.', 'Lowers armour; once fully broken, Physical Hits deal more.'),
    'taken': ('Daha çok hasar alma', 'Damage taken', 'Düşman her kaynaktan daha çok hasar alır.', 'The enemy takes more damage from every source.'),
    'shock': ('Shock', 'Shock', 'Shocked düşman daha çok hasar alır.', 'A Shocked enemy takes more damage.'),
}

# Kural -> (kaynak, durum, Türkçe, İngilizce). Durum: 'data' oyun verisi, 'glossary' oyunun kendi terim açıklaması, 'pob' Path of Building 2 hesabı, 'text' satırın kendisi. Hiçbiri oyunda tarafımızca ölçülmedi.
RULES = {
    'order': ('PoB CalcOffence.lua', 'pob', 'Hesap sırası: (taban + eklenen) × skill çarpanı → dönüşüm → ek olarak kazanılan → increased toplamı → more çarpımı → kritik → düşmanın koruması.',
              'Order: (base + added) × skill multiplier → conversion → gained as extra → sum of increased → product of more → critical → enemy mitigation.'),
    'final_type': ('keywords.json', 'glossary', 'Dönüşen hasar yalnız son türünün artışlarından yararlanır; eski türünkiler işlemez.', 'Converted damage scales only with modifiers of its final type, not of the old one.'),
    'local': ('PoB / catalog.json', 'data', 'Silahın üstündeki "increased Physical Damage" ve "Adds ... Damage" silahın kendi hasarına dahildir; ikinci kez sayılmaz.', '"increased Physical Damage" and "Adds ... Damage" on the weapon are part of the weapon damage; they are not counted twice.'),
    'one_projectile': ('keywords.json', 'glossary', 'Birlikte atılan mermilerden bir hedefe yalnız biri isabet eder; skill aksini söylüyorsa değişir.', 'Only one projectile of a group can hit each target, unless the skill says otherwise.'),
    'dot_no_gain': ('keywords.json', 'glossary', 'Zamanla hasar "ek olarak kazanılan" hasardan yararlanmaz.', 'Damage over time cannot benefit from Gain modifiers.'),
    'ailment_hit': ('keywords.json', 'glossary', 'Ignite, Poison ve Bleeding\'in gücü onları başlatan Hit\'in düşman korumasından önceki hasarından gelir.', 'Ignite, Poison and Bleeding are based on the damage of the Hit before mitigation.'),
    'crit_default': ('PoB CalcOffence.lua', 'pob', 'Kritik vuruş varsayılan olarak %100 fazla vurur; "increased Critical Damage Bonus" bu bonusu büyütür.', 'A critical hit deals 100% extra by default; "increased Critical Damage Bonus" raises that bonus.'),
    'component_mult': ('PoB skill verisi (statSet)', 'data', 'Çarpan, skill\'in her parçası için ayrıdır.', 'Each part of a skill has its own multiplier.'),
}

NUM = r'\(?-?[\d.]+(?:--?[\d.]+)?\)?'
_KIND = rf'(?P<kind>(?:{"|".join(TYPES)}|Elemental)(?:(?:, | and |, and )(?:{"|".join(TYPES)}))*)'
# "Damage" sözcüğü hasarın kendisi değil, başka bir şeyin ölçüsü olan satırlar.
NOT_DAMAGE = re.compile(r'^Grants Skill|damage taken|Damage is taken|taken from|Recouped|(?<!while )Leech|also applies to|against you\b|Thorns|(?<!Curse )\bon you\b|Requirement|Threshold|(?:You|Minions?[^.]*) take|Reflect|\bto you\b|per second to you|cannot be Damaged|deal no Damage$|Armour (?:is|applies)|less Damage from', re.I)

# (katman, alt tür, desen). İlk uyan geçerlidir; sayı 'n' grubundan okunur. more/less ve increased/reduced işareti 'way' grubundan.
PATTERNS = [(layer, sub, re.compile(p, re.I if low else 0)) for layer, sub, p, low in (
    ('level', '', rf'\+(?P<n>{NUM}) to Level of (?:all |Supported )?', 0),
    ('enemy', 'pen', rf'Penetrates? (?P<n>{NUM})% (?:of (?:Enemy )?)?(?:{_KIND} )?Resist', 0),
    ('enemy', 'pen', rf'Penetrates? (?P<n>{NUM})%', 0),
    ('enemy', 'exposure', rf'(?P<n>{NUM})% (?P<way>increased|reduced) Exposure Effect', 0),
    ('enemy', 'exposure', r'inflicts? [^.]*Exposure|have Exposure', 1),
    ('enemy', 'resist', rf'Enem[^.]*(?P<n>-{NUM})% to (?:{_KIND}|all \w+) Resist|(?:lower|reduc)\w* [^.]*Resistances? of|Resistance values as inverted|ignore[^.]*Resist', 0),
    ('enemy', 'shock', rf'(?P<n>{NUM})% (?P<way>increased|more|less|reduced) (?:chance to Shock|Magnitude of Shocks?|Shock)', 0),
    ('enemy', 'taken', rf'(?:Enem|Targets?)[^.]*take (?P<n>{NUM})% (?P<way>increased|more) (?:{_KIND} )?Damage|increases [^.]*Damage Taken', 0),
    ('enemy', 'armour', r'Break(?:s|ing)? [^.]*Armour|Armour Break|Broken Armour (?:inflicted|you inflict)', 0),
    ('extra', '', rf'Gains? (?P<n>{NUM})% of (?:{_KIND} )?Damage (?:Gained )?as (?:extra )?(?P<to>{"|".join(TYPES)}|Damage of a random Element)', 1),
    ('extra', '', rf'(?P<n>{NUM})% of Damage Gained as extra (?P<to>{"|".join(TYPES)})', 1),
    ('convert', '', rf'Converts? {NUM}% of [^.]*Damage[^.]* to |Damage (?:is )?Converted to ', 1),
    ('crit_bonus', '', rf'\+(?P<flat>{NUM})% to Critical Damage Bonus', 0),
    ('crit_bonus', '', rf'(?P<n>{NUM})% (?P<way>increased|reduced|more|less) (?:\w+ )?Critical (?:\w+ )?(?:Damage Bonus|Hit Damage)', 0),
    ('crit_chance', '', rf'\+(?P<flat>{NUM})% to Critical Hit Chance', 0),
    ('crit_chance', '', rf'(?P<n>{NUM})% (?P<way>increased|reduced|more|less) (?:\w+ )?Critical (?:Hit )?[Cc]hance', 0),
    ('crit_chance', 'never', r'(?:cannot deal|never deal|Cannot) Critical(?:ly)? Hit', 1),
    ('ailment', '', rf'(?P<n>{NUM})% (?P<way>increased|reduced|more|less) (?:(?!Damage\b)\w+ )*(?:Magnitude|Flammability|Ignite|Poison|Bleeding|Freeze|Electrocute|Pin|Stun|Daze|Ailments?|Chill|Withered)\b(?! Damage)|(?:inflict|have)[^.]*(?:Magnitude|chance to (?:inflict|Poison|cause Bleed|Ignite))|deal damage {NUM}% faster', 1),
    ('ailment', '', rf'(?P<n>{NUM})% (?P<way>increased|reduced|more|less) chance to (?:inflict|Poison|Ignite|Freeze)|{NUM}% chance to (?:Poison|inflict Bleeding|cause Bleeding|Ignite)|duration of (?:\w+ )*(?:Ailments?|Ignite|Poison|Bleeding)|(?:Ignite|Poison|Bleeding|Ailments?|Chill|Shock|Freeze) duration', 1),
    ('added', '', rf'Adds? (?P<n>{NUM}) to (?P<n2>{NUM}) (?P<kind>{"|".join(TYPES)}) Damage', 1),
    ('added', 'pool', rf'(?:Adds?|Added) [^.]*?(?P<kind>{"|".join(TYPES)}) Damage equal to', 1),
    ('added', 'pool', rf'Added [^.]*(?P<kind>{"|".join(TYPES)}) Damage', 0),
    ('dot', '', rf'^Damage over time .*?(?P<n>{NUM})% (?P<way>increased|reduced|more|less) damage', 1),
    ('more', 'edge', rf'(?P<n>{NUM})% (?P<way>more|less) (?:maximum|minimum) (?:{_KIND} )?(?:\w+ )*Damage', 1),
    ('dot', '', rf'(?P<n>{NUM})% (?P<way>increased|reduced|more|less) (?:non-Ailment )?(?:{_KIND} )?Damage over Time', 1),
    ('more', '', rf'(?P<n>{NUM})% (?P<way>more|less) (?:{_KIND} )?(?:[A-Z][\w-]+ |melee |attack |hit |trap |projectile |area )*damage\b(?! Bonus)', 1),
    ('increased', '', rf'(?P<n>{NUM})% (?P<way>increased|reduced) (?:{_KIND} )?(?:[A-Z][\w-]+ )*?(?:{_KIND.replace("kind", "kind2")} )?Damage\b(?! Bonus)', 0),
    ('speed', 'reload', rf'(?P<n>{NUM})% (?P<way>increased|reduced|more|less) (?:Crossbow )?Reload [Ss]peed', 0),
    ('speed', 'cooldown', rf'(?P<n>{NUM})% (?P<way>increased|reduced|more|less) (?:\w+ )?Cooldown Recovery', 0),
    ('speed', 'cooldown', r'Cooldown Uses|Cooldown of', 0),
    ('speed', '', rf'(?P<n>{NUM})% (?P<way>increased|reduced|more|less) (?:Melee |Spell )?(?P<act>Attack and Cast|Attack|Cast|Skill) [Ss]peed', 0),
    ('area', '', rf'(?P<n>{NUM})% (?P<way>increased|reduced|more|less) (?!Presence )(?:\w+ )*?Area of Effect', 0),
    ('delivery', 'count', r'additional (?:Projectile|Arrow|Bolt)|fire \S+ additional', 1),
    ('delivery', 'chain', r'\bChains?\b', 0), ('delivery', 'fork', r'\bFork', 0), ('delivery', 'pierce', r'\bPierc', 0), ('delivery', 'split', r'\bSplit', 0),
    ('delivery', 'speed', rf'(?P<n>{NUM})% (?P<way>increased|reduced|more|less) (?:Projectile|Bolt|Arrow) Speed', 0),
)]
# Hasarın koşulu düşmanda ya da oyun sırasında: "against Bleeding Enemies", "with Hits against ...", "per 10 Strength", "on Low Life".
WHEN = re.compile(r"\b(?:against (?!you\b)|per \d|per (?!second\b)|for each|if |while |when |when\b|within \d|further than|closer|up to |Recently|for \S+ seconds|on (?:Culling|Hitting|Killing|Critically)|Consumes? |expended|spend |scaling (?:down|up)|between |after |if possible|\bnext\b|below |above |on (?:inflicting|Freezing|Shocking|Igniting|Stunning|Blocking|Consuming)|in Radius|on full-life)", re.I)
# Büyüklüğü sayılabilir ama sabit olmayan artışlar: sayı hesaba katılmaz.
VARIES = re.compile(r'\bper \d|\bper (?!second)|for each|up to |scaling|between |expended|every second|each second|per second spent', re.I)
HITS_ONLY = re.compile(r'\bHits?\b(?! by)|\bHit [Dd]amage')
EMPOWER = re.compile(r'^(?:Empowered|Ancestrally Boosted|Boosted|Echoed|Invocated|Invocation|Charged Shots|Sand Disks|Detonations) |\bBuff\b|\b[Gg]rants? ')          # yalnız başka bir şeyle güçlendirilmiş vuruşa ya da süreli bir Buff'tan işler


def number(text, pick='mid'):
    """'(41-45)' -> 43; pick: 'low' | 'mid' | 'high'."""
    ends = re.match(r'\((-?[\d.]+)-(-?[\d.]+)\)$', text or '')
    if ends:
        a, b = float(ends.group(1)), float(ends.group(2))
        return {'low': min(a, b), 'high': max(a, b)}.get(pick, (a + b) / 2)
    return float(re.sub(r'[()]', '', text)) if text else None


def _kinds(text):
    if not text:
        return ()
    return tuple(k for k in TYPES if re.search(rf'\b{k}\b', text, re.I) or 'elemental' in text.lower() and k in ELEMENTAL)


def read(line):
    """_read'in önbellekli hali; her çağıran kendi kopyasını alır."""
    found = _read(line)
    return found and dict(found)


@functools.lru_cache(maxsize=30000)
def _read(line):
    """Satır -> {'layer', 'sub', 'value' (işaretli yüzde ya da düz sayı), 'low', 'high', 'types', 'to', 'when' (koşullu mu), 'varies', 'hits', 'mult' (more mu), 'flat'} ya da None (hasar satırı değil / okunamadı)."""
    if NOT_DAMAGE.search(line):
        return None
    for layer, sub, pattern in PATTERNS:
        m = pattern.search(line)
        if not m:
            continue
        g = m.groupdict()
        way = (g.get('way') or '').lower()
        sign = -1 if way in ('less', 'reduced') else 1
        raw = g.get('n') or g.get('flat')
        out = {'layer': layer, 'sub': sub, 'value': None, 'low': None, 'high': None, 'flat': bool(g.get('flat')), 'mult': way in ('more', 'less'), 'types': _kinds(g.get('kind')) or _kinds(g.get('kind2')),
               'to': (g.get('to') or '').title() if (g.get('to') or '').title() in TYPES else '', 'act': g.get('act') or '', 'when': bool(WHEN.search(line)), 'varies': bool(VARIES.search(line)), 'hits': bool(HITS_ONLY.search(line)), 'way': way}
        if raw:
            for key, pick in (('low', 'low'), ('value', 'mid'), ('high', 'high')):
                n = number(raw, pick)
                out[key] = sign * ((n + number(g['n2'], pick)) / 2 if g.get('n2') else n)
            if sign < 0:
                out['low'], out['high'] = out['high'], out['low']
        return out
    return None
