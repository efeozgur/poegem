"""Takılabilen bir support'un bir skill'de işe yarayıp yaramayacağının tahmini.

Yalnızca support'un bütün faydası belirli bir hasar türüne bağlıysa ve skill o türü
kendi başına vermiyorsa uyarılır. Satır metinlerine bakar; eşyaları hesaba katmaz.
"""
import re

TYPES = ('Physical', 'Fire', 'Cold', 'Lightning', 'Chaos')
TYPE = '(?:' + '|'.join(TYPES) + ')'

# Faydası bir duruma bağlı satırlar -> o durumu oluşturabilen hasar türleri.
NEEDS = (
    (r'Freeze (Duration|Buildup)|Chill Duration|Magnitude of Chill|when (they )?Freez|Freezing|inflicting Freeze'
     r'|Frozen by Supported', ('Cold',)),
    (r'Ignite (Duration|Magnitude)|Magnitude of Ignite|Flammability|Igniting|Ignites (from|inflicted)'
     r'|Ignited by Supported', ('Fire',)),
    (r'Shock Duration|chance to Shock|Magnitude of Shock|Shock(ing|s)? .*Supported|Shocking or|on Shocking'
     r'|Electrocut', ('Lightning',)),
    (r'Bleeding', ('Physical',)),
    (r'chance to Poison|Magnitude of Poison|Poisons? (Duration|from Supported)', ('Physical', 'Chaos')),
)


def lines(gem):
    """Gem'in bütün stat satırları (ilk seviyedeki haliyle)."""
    return [line for effect in gem['effects'] for part in effect['sets']
            for line in next(iter(part['lines'].values()), [])]


def granted_types(support_lines):
    """Support'un skill'e kendisinin eklediği hasar türleri."""
    found = set()
    for line in support_lines:
        found.update(re.findall(rf'(?:as (?:[Ee]xtra )?|to |added )({TYPE}) [Dd]amage', line))
    return found


def requirements(support):
    """Her faydalı satır için gereken türler; element'ten bağımsız fayda varsa boş liste."""
    needs = []
    for line in lines(support):
        # Olumsuz etkiler ("less", "Cannot") fayda sayılmaz.
        if re.search(r'\b(less|reduced|cannot)\b|on you\b', line, re.I):
            continue
        if 'Contributes to' in line:
            return []
        wanted = set()
        for pattern, types in NEEDS:
            if re.search(pattern, line):
                wanted.update(types)
        boosted = re.search(rf'\bmore (?:Melee |Maximum )?((?:{TYPE}(?: and )?)+) (?:Hit )?Damage', line)
        if boosted:
            wanted.update(boosted.group(1).split(' and '))
        if not wanted:
            return []
        needs.append(wanted)
    return needs


# Açıklamalardaki "Fire a charged arrow" / "fires ... at" fiili ateş hasarı değildir.
FIRE_VERB = re.compile(r'\b[Ff]ire(?= (?:a|an|the|your|this|out|one|two|three|multiple|several|at|into)\b)')


def damage_types(skill):
    """Skill'in kendi verdiği hasar türleri; bilinemiyorsa boş küme."""
    tags = set(skill['tags'])
    # Minion ve meta gem'lerde hasarı başka bir şey verir, tahmin yürütülmez.
    if tags & {'Minion', 'Meta'}:
        return set()
    found = tags & set(TYPES)
    converted = False
    text = lines(skill) + [e['description'] for e in skill['effects'] if e['description']]
    for line in text:
        if re.search(r'Resistance|\bcannot\b', line, re.I):
            continue
        line = FIRE_VERB.sub('shoot', line)
        conversion = re.search(rf'Converts (\d+)% of Physical damage to ({TYPE})', line)
        if conversion:
            found.add(conversion.group(2))
            converted = converted or conversion.group(1) == '100'
            continue
        found.update(re.findall(rf'\b{TYPE}\b', line))
        if re.search(r'Freeze Buildup', line):
            found.add('Cold')
    # Saldırılar silahın Physical hasarını kullanır.
    if skill['type'] == 'Attack' or 'Attack' in tags:
        found.add('Physical')
    if converted:
        found.discard('Physical')
    return found


def warnings(gems):
    """{(skill_id, support_id): 'Cold' ya da 'Cold ya da Lightning'}"""
    supports = {}
    for gem in gems.values():
        if gem['support']:
            needs = requirements(gem)
            if needs:
                supports[gem['id']] = (needs, granted_types(lines(gem)))
    result = {}
    for skill in gems.values():
        if skill['support']:
            continue
        own = damage_types(skill)
        if not own:
            continue
        for support_id in skill.get('supports') or []:
            if support_id not in supports:
                continue
            needs, granted = supports[support_id]
            if not any(need & (own | granted) for need in needs):
                wanted = [t for t in TYPES if any(t in need for need in needs)]
                result[skill['id'], support_id] = ' ya da '.join(wanted)
    return result
