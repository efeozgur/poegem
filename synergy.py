"""Skill'lerin birbirini nasıl tamamladığı: biri bir durum yaratır (gives), diğeri onu tüketir ya da ondan yararlanır (uses).

Oyunun kendi açıklama ve stat satırlarından, aşağıdaki elle yazılmış desen tablosuyla çıkarılır (relevance.py / goals.py gibi
METİN eşleşmesidir; DPS ya da "en iyi kombo" hesabı değildir). Her ilişki, kanıtı olan oyun satırıyla birlikte tutulur.
Yanlış ya da eksik eşleşme görülürse düzeltilecek tek yer burası.

Güç: gives 2 = metin durumu açıkça yaratıyor / güçlendiriyor, 1 = yalnız hasar türü sayesinde yaratabilir (ör. her ateş
vuruşu yakabilir). uses 'consume' = durumu tüketir ya da ona ihtiyaç duyar, 'benefit' = o durumda daha güçlüdür.
"""
import re

import linerules
import relevance

# anahtar: (Türkçe ad, "sağlayan" fiili, "kullanan" için isim)
STATES = {
    'freeze': ('Donma (Freeze)', 'dondurur', 'donmuş düşman'),
    'ignite': ('Yakma (Ignite)', 'yakar', 'yanan düşman'),
    'shock': ('Şok (Shock)', 'şoklar', 'şoklanmış düşman'),
    'electrocute': ('Elektrik çarpması (Electrocute)', 'elektrik çarpar', 'elektrik çarpmış düşman'),
    'bleed': ('Kanama (Bleed)', 'kanatır', 'kanayan düşman'),
    'poison': ('Zehir (Poison)', 'zehirler', 'zehirlenmiş düşman'),
    'stun': ('Sersemletme (Stun)', 'sersemletir', 'sersemlemiş düşman'),
    'parried': ('Parried', 'Parried yapar', 'Parried düşman'),
    'armour_break': ('Zırh kırma (Armour Break)', 'zırhı kırar', 'zırhı kırık düşman'),
    'pin': ('Sabitleme (Pin / Immobilise)', 'sabitler', 'hareketsiz düşman'),
    'mark': ('İşaret (Mark)', 'işaretler', 'işaretli düşman'),
    'curse': ('Lanet (Curse)', 'lanetler', 'lanetli düşman'),
    'frenzy': ('Frenzy Charge', 'Frenzy Charge kazandırır', 'Frenzy Charge'),
    'power': ('Power Charge', 'Power Charge kazandırır', 'Power Charge'),
    'endurance': ('Endurance Charge', 'Endurance Charge kazandırır', 'Endurance Charge'),
    'fire_infusion': ('Fire Infusion', 'Fire Infusion bırakır', 'Fire Infusion'),
    'cold_infusion': ('Cold Infusion', 'Cold Infusion bırakır', 'Cold Infusion'),
    'lightning_infusion': ('Lightning Infusion', 'Lightning Infusion bırakır', 'Lightning Infusion'),
    'corpse': ('Ceset (Corpse)', 'ceset sağlar', 'ceset'),
    'detonate': ('Patlatma (Detonate)', 'patlatılabilir nesne bırakır', 'patlatılacak nesne'),
}
STATES_EN = {
    'freeze': ('Freeze', 'freezes', 'frozen enemy'),
    'ignite': ('Ignite', 'ignites', 'ignited enemy'),
    'shock': ('Shock', 'shocks', 'shocked enemy'),
    'electrocute': ('Electrocute', 'electrocutes', 'electrocuted enemy'),
    'bleed': ('Bleed', 'causes bleeding', 'bleeding enemy'),
    'poison': ('Poison', 'poisons', 'poisoned enemy'),
    'stun': ('Stun', 'stuns', 'stunned enemy'),
    'parried': ('Parried', 'applies Parried', 'Parried enemy'),
    'armour_break': ('Armour Break', 'breaks armour', 'armour-broken enemy'),
    'pin': ('Pin / Immobilise', 'pins', 'immobilised enemy'),
    'mark': ('Mark', 'marks', 'marked enemy'),
    'curse': ('Curse', 'curses', 'cursed enemy'),
    'frenzy': ('Frenzy Charge', 'grants Frenzy Charges', 'Frenzy Charge'),
    'power': ('Power Charge', 'grants Power Charges', 'Power Charge'),
    'endurance': ('Endurance Charge', 'grants Endurance Charges', 'Endurance Charge'),
    'fire_infusion': ('Fire Infusion', 'leaves Fire Infusion', 'Fire Infusion'),
    'cold_infusion': ('Cold Infusion', 'leaves Cold Infusion', 'Cold Infusion'),
    'lightning_infusion': ('Lightning Infusion', 'leaves Lightning Infusion', 'Lightning Infusion'),
    'corpse': ('Corpse', 'provides corpses', 'corpse'),
    'detonate': ('Detonate', 'leaves a detonatable object', 'detonatable object'),
}
# Hasar türünün kendiliğinden yaratabildiği durumlar (zayıf sağlayıcı).
BY_DAMAGE = {'Cold': ('freeze',), 'Fire': ('ignite',), 'Lightning': ('shock',), 'Physical': ('bleed',)}
# Gem etiketi yeterli olan ilişkiler.
TAG_GIVES = {'Mark': 'mark', 'Curse': 'curse'}

CHARGE = {'frenzy': 'Frenzy', 'power': 'Power', 'endurance': 'Endurance'}
# Açıkça sağlama desenleri (satır "cannot" içeriyorsa ya da tüketme satırıysa sayılmaz).
GIVES = {
    'freeze': r'Freeze Buildup|(?:high|higher) .{0,30}(?:potential|chance) to Freeze|to Freeze targets|Freezes? (?:enemies|targets)',
    'ignite': r'(?:more|increased) (?:Ignite Magnitude|Flammability)|Flammability Magnitude|effective at Igniting|chance to Ignite|^Ignites ',
    'shock': r'chance to Shock|Magnitude of Shock|(?:more|increased) Shock|effective at Shocking|Creates Shocked Ground',
    'electrocute': r'Electrocute Buildup|Electrocut(?:es|ing) (?:enemies|targets)|to Electrocute',
    'bleed': r'[Ii]nflicts? (?:\w+ )?Bleeding|chance to (?:inflict )?Bleed|causes? Bleeding',
    'poison': r'[Ii]nflicts? (?:\w+ )?Poison|chance to (?:inflict )?Poison|^Poisons? ',
    'stun': r'more Stun [Bb]uildup|Stun buildup|Heavy Stuns? ',
    'parried': r'[Aa]pplies (?:the )?Parried|inflicts? (?:the )?Parried|to Parry',
    'armour_break': r'Breaks? (?:\d+% (?:of )?)?(?:the )?(?:enemy\'s )?Armour|Armour Break|Fully Break',
    'pin': r'Pinning|Pin buildup|Pins? [Ee]nemies|Immobilis(?:es|ing) (?:enemies|targets)|more Immobilisation|to Pin ',
    'fire_infusion': r'(?:leav\w+|creat\w+|drop\w*|gain\w*|grant\w*)[^.]*(?:Fire Infusion|an Infusion Remnant)',
    'cold_infusion': r'(?:leav\w+|creat\w+|drop\w*|gain\w*|grant\w*)[^.]*(?:Cold Infusion|an Infusion Remnant)',
    'lightning_infusion': r'(?:leav\w+|creat\w+|drop\w*|gain\w*|grant\w*)[^.]*(?:Lightning Infusion|an Infusion Remnant)',
    'corpse': r'(?:creat\w+|leav\w+|spawn\w*) (?:an? )?(?:\w+ )?Corpses?',
    'detonate': r'Detonation Time|will detonate if hit by a Detonator|Detonator skills will',
    **{key: rf'(?:[Gg]ain|[Gg]rant)(?:s|ing)? (?:you )?(?:an? |\d+ )?{name} Charge' for key, name in CHARGE.items()},
}
# Tüketme / ihtiyaç duyma desenleri. _EAT: tüketilen şey fiilin kendi nesnesidir; araya yeni bir iş girerse ("Consume a Corpse to create a cloud that
# inflicts Poison", "Consumes 5 Heat to gain Ignite Magnitude") sonraki sözcük tüketilmiş sayılmaz.
_EAT = r'Consum\w+(?:(?!\b(?:to|that|which|gain\w*|caus\w+|creat\w+|inflict\w*|Buff|not|from)\b)[^.])*'
CONSUMES = {
    'freeze': _EAT + r'\bFreeze\b|Freeze is Consumed|Consume the elemental energy from a [^.]*Frozen',
    'ignite': _EAT + r'\bIgnite\b|Consume the elemental energy from a [^.]*Ignited',
    'shock': _EAT + r'\bShock\b|Consume the elemental energy from a [^.]*Shocked',
    'electrocute': _EAT + r'\bElectrocution\b',
    'bleed': r'Consum\w+ (?:the |the target\'s )?(?:Bleeding|Blood Loss)|also Consume Bleeding',
    'poison': _EAT + r'\bPoison\b',
    'stun': _EAT + r'\bHeavy Stun\b',
    'parried': r'Consum\w+ (?:the )?Parried',
    'armour_break': _EAT + r'(?:Armour Break|Broken Armour)',
    'mark': r'Consum\w+ (?:the )?Mark\b',
    'curse': r'Detonate a Curse|Consum\w+[^.]*\bCurse\b',
    'fire_infusion': r'Consum\w+[^.]*(?:Fire Infusion|Fire-Infused|types of Elemental Infusion)',
    'cold_infusion': r'Consum\w+[^.]*(?:Cold Infusion|types of Elemental Infusion)',
    'lightning_infusion': r'Consum\w+[^.]*(?:Lightning Infusion|types of Elemental Infusion)',
    'corpse': r'Consum\w+(?:(?!\b(?:to|on|that|which|gain\w*|affected)\b)[^.])*\bCorpses?\b|[Dd]etonat\w+ (?:a |an )?(?:\w+ )?[Cc]orpse(?! affected by)|[Tt]arget(?:ing)? (?:a )?Corpse',
    'detonate': r'causing them to detonate|^Detonates? (?!a Curse|Corpses)',
    **{key: rf'(?:Consum\w+|[Ee]xpend\w+)(?:(?!\b(?:[Gg]ain|[Gg]rant))[^.])*\b{name} Charges?\b|{name} Charges? [Cc]onsumed'
       for key, name in CHARGE.items()},
}
# Durumdaki düşmana karşı daha güçlü olma desenleri.
ADJECTIVE = {'freeze': 'Frozen', 'ignite': 'Ignited|Burning', 'shock': 'Shocked', 'electrocute': 'Electrocuted', 'bleed': 'Bleeding',
             'poison': 'Poisoned', 'stun': 'Heavy Stunned|Primed for Stun', 'parried': 'Parried', 'armour_break': 'Armour Broken|Broken Armour',
             'pin': 'Pinned|Immobilised', 'mark': 'Marked', 'curse': 'Cursed'}
BENEFITS = {key: rf'(?:against|[Hh]itting an?|[Hh]it an?|that hit an?|enemies that are|targets that are) (?:\w+ )?(?:{words})\b'
            rf'|\b(?:{words}) (?:enemies|targets) (?:Hit|are|take)'
            for key, words in ADJECTIVE.items()}
# "Freeze ettiğinde / kıran ya da öldürdüğünde" tetiklenenler de o durumdan yararlanır.
VERBS = {'freeze': r'Freeze', 'ignite': r'Ignite', 'shock': r'Shock', 'electrocute': r'Electrocute', 'pin': r'Pin'}
for key, verb in VERBS.items():
    BENEFITS[key] += rf'|when you (?:\w+,? (?:or )?)*{verb}\b'
BENEFITS['freeze'] += r'|Shattering an enemy|you Shatter'
BENEFITS['armour_break'] += r'|(?:enemy|enemies|targets?) with (?:Fully )?Broken Armour'
# "per Power Charge": yükü harcamaz, elde tutunca güçlenir. "-10% ... per", "Take ... per" bedeldir, yararlanma değildir.
BENEFITS.update({key: rf'^(?!-|Take |Lose )[^.]*\bper {name} Charge\b(?! [Cc]onsumed)' for key, name in CHARGE.items()})
# Support'un neyi destekleyemediğini ya da neyin tüketilmediğini anlatan cümle tüketme değildir.
NOT_EATEN = re.compile(r'[Cc]annot Support Skills (?:that|which)|(?:does|do) not Consume|without [Cc]onsum')
BENEFITS['shock'] += r'|killing (?:a )?Shocked'

GIVES_RE = {k: re.compile(v) for k, v in GIVES.items()}
CONSUMES_RE = {k: re.compile(v) for k, v in CONSUMES.items()}
BENEFITS_RE = {k: re.compile(v) for k, v in BENEFITS.items()}


def texts(gem):
    """Açıklama ve seviye-1 stat satırları (çeviri birimleriyle aynı)."""
    for effect in gem['effects']:
        if effect.get('description'):
            yield effect['description']
        for part in effect.get('sets') or []:
            yield from next(iter(part['lines'].values()), [])


def analyse(gem):
    """({durum: (güç, kanıt ya da None)}, {durum: (tür, kanıt ya da None)})"""
    gives, uses = {}, {}
    rows = list(texts(gem))
    for row in rows:
        for sentence in re.split(r'(?<=\.)\s+|\n', row):
            consumed = set()
            for state, pattern in CONSUMES_RE.items():
                if NOT_EATEN.search(sentence):
                    break
                if pattern.search(sentence):
                    consumed.add(state)
                    if uses.get(state, ('',))[0] != 'consume':   # tüketme, "yararlanır"dan önceliklidir
                        uses[state] = ('consume', row)
            for state, pattern in BENEFITS_RE.items():
                if pattern.search(sentence):
                    uses.setdefault(state, ('benefit', row))
            if re.search(r'\b[Cc]annot\b|\bless\b', sentence):
                continue
            for state, pattern in GIVES_RE.items():
                if state in consumed:
                    continue
                made = linerules.makes(sentence, state, pattern)
                if made:
                    gives.setdefault(state, (2, row))
                elif made is False and state in linerules.AWAITED and not re.search(r'\bon you\b|you have Heavy Stun', sentence):           # "Shocking or Electrocuting targets ... imbues": yaratmaz, bekler
                    uses.setdefault(state, ('benefit', row))
    tags = set(gem['tags'])
    for tag, state in TAG_GIVES.items():
        if tag in tags:
            gives.setdefault(state, (2, None))
    if gem['type'] == 'Mark':   # işaret skill'i kendi işaretini tüketir; bu başka skill'den beklenen bir şey değil
        gives.setdefault('mark', (2, None))
        uses.pop('mark', None)
    if 'Detonator' in tags:
        uses.setdefault('detonate', ('consume', None))
    # Hasar türü: yalnız vuran skill'ler (Attack / Spell / Trap ...), aura ve buff'lar değil.
    if gem['type'] in ('Attack', 'Spell'):
        for damage in sorted(relevance.damage_types(gem)):
            for state in BY_DAMAGE.get(damage, ()):
                # Kendi tükettiği durumu "sağlıyor" sayılmaz; fiziksel saldırılar (silah hasarı) kanamayı kendiliğinden yapmaz.
                if state != 'bleed' and uses.get(state, ('',))[0] != 'consume':
                    gives.setdefault(state, (1, None))
    return gives, uses


def attach(gems):
    """Bütün gem'lere (skill ve support) gem['gives'] ve gem['uses'] ekler. Support'larda hasar türü kuralı çalışmaz (type Attack/Spell değil);
    yalnız metinleri durumu açıkça yaratıyor ya da ondan yararlanıyorsa sayılır."""
    for gem in gems.values():
        gem['gives'], gem['uses'] = analyse(gem)
        rows = list(texts(gem))                 # tüketir ama onsuz da çalışır: {durum: 'optional' | 'bypass'}
        gem['spare'] = {state: role for state, (use, row) in gem['uses'].items() if use == 'consume' and row for said in [next((x for x in linerules.sentences(row) if CONSUMES_RE[state].search(x)), row)]
                        for role in [linerules.demand(said, state, 'consumes', rows)] if role in linerules.SPARE}
    attach_anti(gems)


# --- Anti-sinerji: support'un "engellediği" şeyler (oyun metni: "Supported Skills cannot ...") ---
# Anahtarlar durum anahtarlarıyla aynıdır ('freeze', 'ignite'...); 'crit' kritik vuruş, 'consume:<durum>' tüketmeyi engeller.
ELEMENTAL = r'Elemental Ailments|Freeze, Shock or Ignite'
BLOCKS = {
    'crit': r'cannot deal Critical Hits',
    'freeze': rf'cannot (?:cause|inflict) Freeze|{ELEMENTAL}',
    'shock': rf'cannot inflict Shock|{ELEMENTAL}',
    'ignite': rf'cannot (?:inflict )?Ignite|{ELEMENTAL}',
    'bleed': r'cannot inflict Bleeding',
    'stun': r'cannot (?:cause )?(?:Heavy )?Stun|Stun buildup[^.]*cannot reach',
    'pin': r'cannot cause Pin buildup',
    'armour_break': r'cannot Break Armour',
    'parried': r'cannot apply Parried',
    'consume:fire_infusion': r'cannot consume (?:Fire |all )?Infusions?',
    'consume:cold_infusion': r'cannot consume (?:Cold |all )?Infusions?',
    'consume:lightning_infusion': r'cannot consume (?:Lightning |all )?Infusions?',
    'consume:frenzy': r'cannot consume Charges',
    'consume:power': r'cannot consume Charges',
    'consume:endurance': r'cannot consume Charges',
}
BLOCKS_RE = {k: re.compile(v, re.I) for k, v in BLOCKS.items()}
CRIT_USE = re.compile(r'Critical (?:Hit|Damage|Strike|Bonus)|Critically')
# Meta gem'in enerji kazandığı olay -> engellenirse tetiklenmez (açıklama metninden).
TRIGGERS = (('crit', r'Critically Hit'), ('freeze', r'\bFreeze'), ('shock', r'\bShock'), ('ignite', r'\bIgnite'),
            ('stun', r'Stun enemies'))


def stat_lines(gem):
    for effect in gem['effects']:
        for part in effect.get('sets') or []:
            yield from next(iter(part['lines'].values()), [])


def blocks_of(gem):
    """Support'un engellediği şeyler: [{anahtar: kanıt satırı}]. Yalnız stat satırlarına ("Supported ..." geçen) bakılır."""
    found = {}
    for row in stat_lines(gem):
        if 'Supported' not in row or 'Aftershock' in row:
            continue
        for key, pattern in BLOCKS_RE.items():
            if pattern.search(row):
                found.setdefault(key, row)
    return found


def trigger_of(gem):
    """Meta gem'in enerji olayları: ['crit'] ya da ['freeze', 'shock', 'ignite'] ..."""
    if 'Meta' not in gem['tags'] or gem['support']:
        return []
    text = next((e['description'] for e in gem['effects'] if e.get('description')), '') or ''
    if 'gains Energy' not in text:
        return []
    event = re.split(r'gains Energy when', text, maxsplit=1)[-1].split(' and triggers', 1)[0].split(', and', 1)[0]
    return [key for key, pattern in TRIGGERS if re.search(pattern, event)]


def attach_anti(gems):
    for gem in gems.values():
        gem['blocks'] = blocks_of(gem) if gem['support'] else {}
        gem['critUse'] = bool(gem['support'] and any(CRIT_USE.search(r) and not re.search(r'cannot|less', r, re.I) for r in stat_lines(gem)))
        gem['trigger'] = trigger_of(gem)
