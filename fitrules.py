"""Bir support bir skill'e neden takılamaz: oyun verisindeki kuralın kendisi (requireSkillTypes / excludeSkillTypes).

Takılır / takılamaz kararını tools/compat.py veriyi üretirken verir; burada yalnız o kararın hangi kuraldan geldiği söylenir.
Kural gösterilemiyorsa "takılamaz" denmez, "belirsiz" denir. Veri: data/fitrules.json (tools/build_data.py yazar).
"""

# Oyunun iç tür adı -> okunur hali (TR, EN). Listede olmayan tür kendi adıyla yazılır; tahmin edilmez.
SAID = {
    'MinionsAreUndamagable': ('minion\'ları hasar almayan skill', 'skills whose minions cannot be damaged'),
    'CreatesMinion': ('minion çağıran skill', 'skills that create minions'), 'Triggered': ('kendiliğinden tetiklenen skill', 'triggered skills'),
    'HasReservation': ('Spirit ayıran skill', 'skills with a reservation'), 'Persistent': ('sürekli açık skill', 'persistent skills'),
}


def matches(expression, types, minion_types=()):
    """Postfix (ters Lehçe) tür ifadesi (PoB CalcTools.lua doesTypeExpressionMatch)."""
    stack = []
    for item in expression:
        if item in ('OR', 'AND') and len(stack) >= 2:
            a, b = stack.pop(), stack.pop()
            stack.append((a or b) if item == 'OR' else (a and b))
        elif item == 'NOT' and stack:
            stack.append(not stack.pop())
        else:
            stack.append(item in types or item in minion_types)
    return any(stack)


def refusal(rules, skill, support):
    """('blocked' | 'exclude' | 'require', [türler]) ya da None. None: verimizde takılmayı engelleyen açık bir kural yok; uyumsuz denemez."""
    active, plugs, found = (rules.get(skill) or {}).get('active'), (rules.get(support) or {}).get('support'), None
    for types, minion, closed in active or ():
        for require, exclude, own in plugs or ():
            if closed:
                now = ('blocked', [])
            elif exclude and matches(exclude, types):
                now = ('exclude', [x for x in dict.fromkeys(exclude) if x in types])
            elif require and not matches(require, types, () if own else minion):
                now = ('require', [x for x in dict.fromkeys(require) if x not in ('OR', 'AND', 'NOT') and x not in types])
            else:
                return None                                  # bir çift bile uyuyorsa engel yoktur
            found = found or now
    return found


def say(name, kind, types, n):
    """Kuralın cümlesi. n: 0 Türkçe, 1 İngilizce."""
    said = [f'{x} ({SAID[x][n]})' if x in SAID else x for x in types]
    if kind == 'blocked':
        return (f'Oyun verisi: {name} hiç support kabul etmiyor.', f'Game data: {name} accepts no supports.')[n]
    if kind == 'exclude':
        return (f'Oyun verisindeki kural: bu support şu türü dışlıyor: {", ".join(said)}. {name} bu türde.' if said else 'Oyun verisindeki dışlama kuralı bu skill\'i kapsıyor.',
                f'Rule in the game data: this support excludes the type {", ".join(said)}. {name} has it.' if said else 'An exclusion rule in the game data covers this skill.')[n]
    return (f'Oyun verisindeki kural: bu support\'un istediği türler {name} skill\'inde tamam değil. Eksik: {", ".join(said[:6])}.' if said else f'Oyun verisindeki tür kuralını {name} karşılamıyor.',
            f'Rule in the game data: {name} does not meet the types this support asks for. Not on it: {", ".join(said[:6])}.' if said else f'{name} does not meet the type rule in the game data.')[n]
