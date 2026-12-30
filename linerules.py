"""Tek bir oyun satırını okuma kuralları (Build keşfi ve Build Atölyesi ortak kullanır; ikinci bir hesap yoktur).

- role(): satır seni mi koruyor, düşmanın savunmasını mı aşıyor?
- sustain(): Mana / Life'ı NASIL geri veriyor (vurunca, öldürünce, flask'la...) ve bu harita ile tek boss'ta işler mi?
- inflicts(): durum etkisini kim, kime, nasıl uyguluyor ("chance to be Poisoned" sana, "chance to Poison" düşmana).
- lands() / use(): bileşen gerçekten Hit yapıyor mu; skill'i sen mi kullanıyorsun, yoksa tetikleniyor ya da sürekli açık mı duruyor.
- sentences(): satırı bağımsız etkilerine böler ("Consumes Freeze ... Consumes Ignite ..." iki ayrı daldır).
- sway() / turns(): satır bu olayı büyütüyor mu, azaltıyor mu, engelliyor mu; yoksa birini kapatıp yerine başkasını mı koyuyor ("instead of")?
- shield(): savunma satırının türü (en yüksek Life, yenilenme, Leech, bedel, feda, dönüşüm...).
- scope() / within(): satır HANGİ skill'lere işler (Rain, Melee, Projectile sayısı, Area...); cevap ortak kelimeden değil, oyunun skill türlerinden gelir.
- drawback(): satır sana bir bedel mi ("40% less Attack Damage").
- demand(): satır bu kaynağı ya da durumu NEDEN anıyor: zorunlu mu, isteğe bağlı mı, cooldown'ı mı atlatıyor, hasar koşulu mu, tetik mi, harcama mı.
- unmet(): satırın işlemesi için gereken ama build'de olmayan mekanik (Herald of Ash, Necrotic Poison, Totem...).
Metinden çıkarılır, oyunda denenmedi; tanınmayan koşul "karşılanıyor" sayılmaz.
"""
import functools
import re

# ---------- bağımsız etkiler ----------
_ON = r'(?:Poisoned|Bleeding|Ignited|Burning|Frozen|Chilled|Shocked|Electrocuted|Pinned|Heavy Stunned|Parried)'
# Noktasız eklenmiş ikinci etki ("... icy blast Consumes Ignite on Hit ...") ya da kendi öznesi ve yüklemi olan virgüllü yan cümle.
_SPLIT = re.compile(rf"(?<=\.)\s+|\n|(?<=[a-z]) (?=Consumes [A-Z]\w+ (?:on|from|to)\b)|, (?=(?:and )?{_ON} (?:targets|enemies) (?!you\b|and\b|or\b)[a-zH])|, (?=and any \w+ \w+ in (?:the )?area are\b)")


def sentences(line):
    """Satırın bağımsız etkileri. Birinin koşulu ötekinin koşulu sayılmaz."""
    return [part for part in _SPLIT.split(line) if part and part.strip()]


# ---------- savunma mı, saldırı mı ----------
GUARD = re.compile(r'Armour|Evasion|Energy Shield|Block|Resistance|maximum Life|before Life|Stun Threshold')
OTHERS = re.compile(r'^(?:Your )?(?:Minions?|Totems?|Companions?|Allies|Banners?|Persistent|Reviving|Offerings?)\b')
# Düşmanın direncini / zırhını hedef alan satırlar: savunma kelimesi geçse de seni korumaz.
FOE = re.compile(r"Enem(?:y|ies)\b[^.]*\bResist|Resistances? of (?:Frozen )?Enem|[Ii]gnore[^.]*(?:Resistance|Enemy Armour)|Penetrat|Exposure"
                 r"|(?<!Hits against you )\bBreaks? (?!your)[^.]*Armour|Armour Break(?! taken)|Sunder|Fully Broken Armour you inflict|effect of Fully Broken Armour", re.I)
# Savunma kelimesini yalnız koşul ya da hasar ölçüsü olarak kullanan satırlar.
ASIDE = re.compile(r"\btheir maximum Life|\bon Block|when you Block|with Fully Broken Armour|Broken Armour$|dealing [^.]*maximum Life|Damage equal to [^.]*maximum Life|cannot (?:Recharge|Regenerate)|Penalties from Armour|you Fully Armour Break", re.I)
WORSE = re.compile(r"\breduced (?!.*(?:Critical Damage|taken))|\bless (?:Armour|Evasion|Energy Shield|maximum|Block|Elemental Res)|(?<!\d)-\(?[\d.]+[\d.-]*\)?% to|you Break|Break your|^Convert|Penetrat|\b(?:have|has|having) no |^(?:Lose|You lose|Sacrific|Cannot|Can't|Can only|Consume|Take|Leeches|Regenerate|Recover|Add |Drop|Spells you|Base Type|Excess)"
                   r"|\bis (?:zero|halved)|slower start|bypass|does not|cannot (?:Recover|have|change|be Converted)|costs? an additional|Damage[^.]* per [^.]*(?:Life|Block|Energy Shield|Armour)|per [^.]*(?:Energy Shield|maximum Life|Evasion)[^.]*$|Movement Speed|Thorns|consume \d|Body Armour grants (?!.*(?:Resistance|maximum Life|of Armour|Hits))|instead$|Fully Broken", re.I)


def role(line):
    """'guard' seni korur, 'pierce' düşmanın savunmasını aşar (saldırı), '' ikisi de değil."""
    if OTHERS.match(line) or re.match(r'^Enemies in your Presence have \+', line):
        return ''
    if FOE.search(line) and not re.search(r'^Your Armour|Break(?:s)? your', line):
        return 'pierce'
    if not GUARD.search(line) or ASIDE.search(line) or WORSE.search(line) or (converts(line) or {}).get('kind') == 'leech':      # Leech'in hedefini değiştirmek savunma vermez
        return ''
    return 'guard'


# ---------- kaynağı geri kazanma ----------
# anahtar -> (ad TR, ad EN, harita, boss, açıklama TR, açıklama EN). 'yes' işler, 'some' duruma bağlı, 'no' işlemez.
SOURCES = {
    'regen': ('Yenilenme (regeneration)', 'Regeneration', 'yes', 'yes', 'Zamanla kendiliğinden dolar.', 'Refills on its own over time.'),
    'leech': ('Leech', 'Leech', 'yes', 'yes', 'Vurduğun hasardan emer; vuramadığın anda durur.', 'Taken from the damage you deal; it stops when you cannot hit.'),
    'hit': ('Vuruş başına', 'On hit', 'yes', 'yes', 'Her vuruşta gelir; vuramadığın anda durur.', 'Comes with every hit; it stops when you cannot hit.'),
    'recoup': ('Recoup', 'Recoup', 'some', 'some', 'Yalnız hasar aldıktan sonra geri verir.', 'Only gives back after you take damage.'),
    'flask': ('Flask', 'Flask', 'yes', 'some', 'Flask hakkın bitince durur; uzun dövüşte hakların nasıl dolduğunu oyunda dene.', 'It stops when your flask charges run out; test in game how they refill in a long fight.'),
    'kill': ('Öldürünce', 'On kill', 'yes', 'no', 'Düşman öldürünce gelir. Tek başına duran boss\'ta hiç gelmez.', 'Comes when an enemy dies. A lone boss never triggers it.'),
    'event': ('Koşula bağlı', 'Conditional', 'some', 'some', 'Satırdaki koşul gerçekleşince gelir.', 'Comes only when the condition in the line happens.'),
    'cost': ('Bedeli azaltır', 'Lowers the cost', 'yes', 'yes', 'Mana kazandırmaz; harcadığını azaltır.', 'It restores nothing; you spend less.'),
}
CLAUSE = re.compile(r"\b(?:while|when|if|during|for each|per Hazard|per Fragile)\b", re.I)


def sustain(line, pool):
    """Satır bu kaynağı ('Mana' | 'Life') nasıl geri veriyor: SOURCES anahtarı ya da ''. Yalnız başka bir kaynağı büyüten satır sayılmaz."""
    if OTHERS.match(line) or not re.search(rf'\b{pool}\b', line):
        if pool == 'Mana' and re.search(r'(?:less|reduced) Cost\b', line):
            return 'cost'
        return ''
    if re.search(r"^Lose|^No |[Cc]annot|\bSacrifice|\(-[\d.]+-[\d.]+\)% |reduced (?:Flask )?(?:Mana|Life) Re|less (?:Mana|Life) Re|reduced maximum|instead of|before Life|^Increases and Reductions", line):
        return ''
    aim = re.search(r'\b(?:[Rr]ecover|Regenerate)s?\b(?!y)[^.]*?\b(Life and Mana|Life|Mana)\b', line)       # "Recover Life when you use a Mana Flask" Mana vermez
    if aim and pool not in aim.group(1) or re.search(r'% less |\bconsume \d', line):
        return ''
    if pool == 'Mana' and re.search(r'Mana Cost Efficiency|(?:less|reduced) (?:Mana )?Cost|Mana Costs? Converted to Life', line, re.I):
        return 'cost'
    if re.search(r'Flask', line) and not re.search(r'on Kill', line) and (re.search(rf'{pool} [^.]*Recovery from Flasks|Flask {pool} Recovery|Flasks? (?:also )?(?:gain|recover)|Flask Charges gained|Charges used from {pool}|{pool} Flask Charges', line) or 'Recover' in line):
        return 'flask' if not re.search(rf'also applies to (?!{pool})', line) else ''
    if re.search(rf'Recoup', line):
        return '' if re.search(r'Recoup Speed', line) else 'recoup'
    if re.search(rf'Leech', line):
        return 'leech' if re.search(rf'Damage as {pool}|{pool} equal to|Damage[^.]* as [^.]*{pool}', line) else ''
    if re.search(rf'(?:Recover|Gain|gained|Mana|Life)\b[^.]*(?:on Kill\b|per enemy killed|when you Kill|on Killing|Cull an Enemy|when an enemy dies|per Corpse)', line, re.I) and re.search(r'Recover|Gain', line, re.I):
        return 'kill'
    if re.search(rf'(?:Gain|Recover) [^.]*{pool} (?:per Enemy Hit|on Hit|when you Hit)|{pool} gained (?:on|for each) ', line, re.I):
        return 'hit'
    if re.search(rf'Regenerate [^.]*\b{pool}\b', line) or pool == 'Mana' and re.search(r'increased (?:Life and )?Mana (?:Regeneration|Recovery) rate', line, re.I) or re.search(rf'\d[^.]* {pool} Regeneration per second', line, re.I):
        return 'event' if CLAUSE.search(line) else 'regen'
    if re.search(rf'Recover [^.]*\b{pool}\b|{pool} gained when', line):
        return 'event'
    return ''


# ---------- kim, kime, nasıl uyguluyor ----------
# Durum etkisinin satırlardaki yazılışları: olay -> (isim, fiil, sıfat).
AILMENTS = {'bleed': ('Bleeding', 'Bleed', 'Bleeding'), 'poison': ('Poison', 'Poison', 'Poisoned'), 'ignite': ('Ignite', 'Ignite', 'Ignited'),
            'shock': ('Shock', 'Shock', 'Shocked'), 'chill': ('Chill', 'Chill', 'Chilled'), 'freeze': ('Freeze', 'Freeze', 'Frozen')}
# Hedefi SEN olan satırlar: "+25% chance to be Poisoned", "Ignites you cause are reflected back to you", "... on you".
TO_YOU = re.compile(r"(?<!Enemies )\bto be (?:Poison|Bleed|Ignit|Shock|Chill|Fro[zs]|Electro|inflicted|Hit\b|Critically|Stun|Curs|Pin|Maim|Blind)|\bon [Yy]ou\b|applied to you|reflected (?:back )?to you|^You (?:are|cannot be|take)\b|^[Cc]annot be |against you\b", re.I)
_GIVES = {}


def _gives(event):
    if event not in _GIVES:
        noun, verb, past = AILMENTS[event]
        _GIVES[event] = re.compile(rf"(?:\b(?:inflict|cause|appl)(?:s|es|ies|y|ing)?\b (?:\w+ ){{0,2}}{noun}\b|chance to (?:inflict |cause )?{verb}\b(?! Duration)"
                                   rf"|\b{verb}s? (?:targets|enem|the enem|on hit|as though)|burst of {noun} on hit|enem\w*[^.]* (?:are|is) {past} as though|^always {verb}s?\b)", re.I)
    return _GIVES[event]


@functools.lru_cache(maxsize=60000)
def inflicts(line, event):
    """Satır bu durumu gerçekten UYGULUYOR mu: None ya da {'to': 'enemy'|'you', 'by': 'you'|'ally', 'how': 'sure'|'chance'|'as_though', 'only': 'Attack'|'Spell'|'', 'when': koşullu mu}.
    Durumu yalnız anan, büyüten ("Magnitude of Poison inflicted"), koşul olarak kullanan ("when you inflict Bleeding") ya da yasaklayan satır None'dır."""
    noun, verb, past = AILMENTS[event]
    if verb.lower() not in line.lower() and past not in line:
        return None
    if TO_YOU.search(line):
        return {'to': 'you', 'by': 'enemy', 'how': 'chance', 'only': '', 'when': False} if re.search(rf'\b(?:{noun}s?|{past})\b', line) and re.search(r'chance to be|reflected', line) else None
    for found in _gives(event).finditer(line):
        before = line[:found.start()]
        if re.search(r"(?:\bcannot\b|\bcan't\b|\bnever\b|\bpreventing\b)[^.]*$|\bdoes not (?:\w+ ){0,2}$|(?:\bwhen|\bif|\bper|\beach|\bwhile)\b[^,.]*$", before, re.I) or not before.strip() and re.match(r'inflicting', found.group(0), re.I) \
                or re.search(r'\b(?:increased|more|reduced|less) $', before, re.I) or re.search(r'\b(?:more|extra|additional|powerful|potent)\b', found.group(0), re.I):
            continue
        percent = re.search(r'(\d+)\)?% chance', line)
        how = 'as_though' if 'as though' in line else 'chance' if re.search(r'chance to (?:\w+ ){0,2}$', before + found.group(0).split(noun)[0].split(verb)[0]) and not (percent and percent.group(1) == '100') else 'sure'
        only = 'Spell' if re.search(r'Spell Damage|(?:with|from) Spells', line) else 'Attack' if re.search(r'with Attacks|Attack Damage|with this [Ww]eapon', line) else ''
        return {'to': 'enemy', 'by': 'ally' if OTHERS.match(line) or line.startswith('Allies') else 'you', 'how': how, 'only': only,
                'when': bool(re.search(r'\bif\b|\bwhile\b|\bwhen\b|Critical Hit|^Blocking|^Hits that|^Ambushing|Extracted from|\bagainst\b|\bper\b', line))}
    return None


# ---------- satır olayı hangi yöne itiyor ----------
# olay -> satırlardaki yazılışı. Yalnız adı geçiyor diye satır o olayı güçlendirmiş sayılmaz.
WORDS = {
    'freeze': r'Fre(?:eze|ezing)\b|\bFrozen', 'chill': r'\bChill', 'shock': r'\bShock', 'ignite': r'\bIgnit|\bFlammability', 'bleed': r'\bBleed', 'poison': r'\bPoison', 'electrocute': r'\bElectrocut',
    'stun': r'\bStun', 'heavy_stun': r'\bHeavy Stun', 'pin': r'\bPin(?:s|ned|ning)?\b|\bImmobilis', 'crit': r'\bCritical', 'armour_break': r'Armour Break|Broken Armour|Breaks? [^.,]*Armour', 'curse': r'\bCurse', 'mark': r'\bMark',
    'power': r'\bPower Charge', 'frenzy': r'\bFrenzy Charge', 'endurance': r'\bEndurance Charge', 'rage': r'\bRage\b', 'glory': r'\bGlory\b', 'combo': r'\bCombo\b', 'block': r'\bBlock', 'exposure': r'\bExposure',
    'max_mana': r'[Mm]aximum Mana', 'energy_shield': r'\bEnergy Shield', 'spirit': r'\bSpirit\b', 'corpse': r'\bCorpse', 'flask': r'\bFlask', 'charm': r'\bCharm', 'impale': r'\bImpal', 'blood_loss': r'Blood Loss',
}
_NAMED = {event: re.compile(word) for event, word in WORDS.items()}
WAYS = ('up', 'down', 'stop', 'mixed', 'away')          # olumlu, azaltır, engeller, karma, seninle ilgili (düşmana verdiğini büyütmez)
_AWAY = re.compile(r"\bagainst you\b|\bon [Yy]ou\b|\btaken\b(?! from)|^(?:You )?[Cc]annot be\b")
_ON_FOE = {'freeze', 'chill', 'shock', 'ignite', 'bleed', 'poison', 'electrocute', 'stun', 'heavy_stun', 'pin', 'crit', 'armour_break', 'curse', 'exposure', 'impale'}
_WORDY = r"(?:(?!and \(?\d|increased\b|more\b|are\b|is\b)[\w%'-]+,? ){0,5}?"


def named(text):
    """Metinde adı geçen olaylar."""
    return [event for event, word in _NAMED.items() if word.search(text) and not (event == 'stun' and _NAMED['heavy_stun'].search(text))]


# ---------- olay cümlede koşul mu, sonuç mu ----------
# Koşulu başlatan sözler ("when you Freeze", "on Shocking", "against", "per"). "if possible / if able" koşul değildir.
_IF = re.compile(r"\b(?:when(?:ever)?|if(?! (?:possible|able)\b)|while|after|once|against|per|each time|every time|for each|(?<!based )on(?=(?: (?:\w+ )?(?:or )?[A-Za-z]+ing\b| Culling| Critical| Kill| Hit\b)))\b", re.I)
# Koşulun bittiği yer: virgül (durum listesindeki virgül hariç) ya da yeni bir sonuç fiili. Öznesi koşulun içinde olan fiil ("when you inflict") bitirmez.
_THEN = re.compile(r"[.;:]|,(?! (?:or |and )?(?:Freez|Shock|Ignit|Electrocut|Chill|Poison|Bleed|Pin|Stun|Heavy|Daz|Maim|Blind))|\bto\b|\bwill\b|\band (?:you|is|has|can|releas\w*)\b"
                   r"|(?<!you )(?<!they )(?<!it )(?<!skill )(?<!skills )(?<!that )(?<!which )\b(?:creat(?:e|es|ing)|inflicts?|caus(?:e|es|ing)|gains?|grants?|appl(?:y|ies|ying)|triggers?|deals?|have|releases?|leaves?|generates?|are)\b", re.I)
_VERBS = r'(?:imbue|cause|grant|create|trigger|give|gain|restore|recover|deal|make|refund|reset|release|spread|generate|build|leave|spawn|applie|inflict|consume|ha|i)s\b|\b(?:will|can|create|causes)\b'
# "Shocking or Electrocuting targets with Supported Skills imbues ...": özne bir eylemdir, yani koşul.
_DOING = re.compile(rf"^(?:Fully |Heavy |Successfully )?[A-Z][a-z]+ing\b(?=[^.,]*?\b(?:{_VERBS}))")
# "Supports Skills which inflict Parried", "Hits that Freeze targets always ...", "Targets you Armour Break count as ...": kimin / neyin anlatıldığı, yapılan iş değil.
_WHO = re.compile(r"^(?:Supports? (?:[\w,-]+ ){0,6}?)?(?:[A-Z][\w-]+ ){0,3}(?:Skills?|Attacks?|Hits?|Spells?|Strikes?|enem(?:y|ies)|targets?) (?:that|which|you)\b", re.I)
_OWN = re.compile(r"^\w+s? you inflict\b")


AWAITED = {'freeze', 'ignite', 'shock', 'electrocute', 'bleed', 'poison', 'stun', 'parried', 'armour_break', 'pin'}        # düşmanda beklenen durumlar


@functools.lru_cache(maxsize=60000)
def asked(sentence, start):
    """Cümlenin bu yerinde adı geçen durum KOŞUL mu ("when you Freeze", "on Shocking or Electrocuting", "against", "Hits that Freeze ...")? False: cümlenin yaptığı iş.
    Bir durumu üretmek ile onu beklemek ayrı şeylerdir; bu ayrımı yalnız burası yapar."""
    before = sentence[:start]
    if sentence.startswith('Break', start) and not re.search(r'\b(?:you|they|it|fully|that|which|weapon) $', before, re.I):      # "Hits against targets ... Break Armour": cümlenin kendi fiili
        return False
    if re.search(r'\b(?:consum(?:e|es|ing)|removes?) (?:[a-z]+ ){0,2}$', before, re.I):          # "Consumes Freeze": harcar, yaratmaz
        return True
    for opener in (_IF, _WHO):
        last = None
        for m in opener.finditer(sentence):                       # cümlenin tamamında aranır: "on" sözünün koşul olduğunu ardındaki fiil söyler ("on Shocking")
            if m.end() > start:
                break
            last = m
        if last and not _THEN.search(sentence, last.end(), start):
            return True
    doing = _DOING.match(sentence)
    if doing:
        verb = re.compile(rf'\b(?:{_VERBS})').search(sentence, doing.end())
        if verb and start < verb.start():
            return True
    return bool(_OWN.match(sentence)) and start == 0


def makes(sentence, event, pattern=None):
    """Cümle bu durumu kendisi mi yaratıyor? True: en az bir yerde sonuç olarak geçer. False: yalnız koşul olarak geçer. None: adı geçmiyor."""
    word = _NAMED.get(event)
    spots = []
    for m in (pattern or word).finditer(sentence) if pattern or word else ():
        inner = [w.start() for w in word.finditer(sentence, m.start(), m.end())] if pattern and word else []
        spots += [inner[-1] if inner else m.start()] + ([w.start() for w in word.finditer(sentence)] if pattern and word else [])
    return any(not asked(sentence, at) for at in spots) if spots else None


@functools.lru_cache(maxsize=60000)
def sway(sentence, event):
    """Cümle bu olayı 'up' büyütür / yaratır, 'down' azaltır, 'stop' engeller, 'mixed' ikisini de yapar, 'away' seni ya da sana yapılanı anlatır; olay geçmiyorsa ''."""
    word = WORDS.get(event)
    if not word or not re.search(word, sentence):
        return ''
    if event in _ON_FOE and _AWAY.search(sentence):
        return 'away'
    if re.search(rf"(?<!which )(?<!that )(?:\b[Cc]annot|\b[Cc]an't|\b[Nn]ever|\bno longer|\bdo(?:es)? not|\b[Pp]revent(?:s|ing)?|\b[Dd]isables?)\b(?! already)[^.,]*(?:{word})", sentence):
        return 'stop'
    if event in ('max_mana', 'energy_shield') and re.search(r'\b(?:[Ll]oses?|[Ss]acrific\w+|[Rr]emoves?)\b', sentence):       # havuzun kendisi değil, içindeki azalır
        return 'away'
    lower = re.search(rf"\b(?:[Rr]educed|[Ll]ess|[Ff]ewer|[Nn]o|[Ww]ithout) {_WORDY}(?:{word})|\b(?:[Ll]oses?|[Ss]acrific\w+|[Rr]emoves?) {_WORDY}(?:{word})|(?:{word})[^.,]* is (?:zero|halved)|(?<![\d)])-\(?[\d.-]+\)?%? to [^.,]*(?:{word})", sentence)
    higher = re.search(rf"\b(?:[Ii]ncreased|[Mm]ore) {_WORDY}(?:{word})", sentence)
    return 'mixed' if lower and higher else 'down' if lower else 'up'


_TYPE = r'(?:All|Elemental|Physical|Fire|Cold|Lightning|Chaos)'
_FEEDS = re.compile(rf'({_TYPE}) [Dd]amage(?: from Hits)?(?: with this Weapon)? (?:also )?Contributes? to ([^.]+?)(?: instead of ([^.]+))?(?:\.|$)')
_MOVED = re.compile(r'^Modifiers to ([^.]+?) (?:instead )?apply to ([^.]+?)(?: instead\b[^.]*)?$')
_SPREAD = {'All': ('Physical', 'Fire', 'Cold', 'Lightning', 'Chaos'), 'Elemental': ('Fire', 'Cold', 'Lightning')}


@functools.lru_cache(maxsize=60000)
def turns(sentence):
    """Cümle bir mekaniği başka birine mi çeviriyor: None ya da {'by': hasar türleri (boş: hepsi), 'got': olaylar, 'lost': olaylar, 'mods': yalnız artışlar mı taşınıyor}.
    "Cold Damage from Hits Contributes to Ignite ... instead of ... Freeze Buildup": got ignite, lost freeze. Eskisini güçlendirmez, kapatır."""
    feeds = _FEEDS.search(sentence)
    if feeds:
        got = named(feeds.group(2))
        return {'by': _SPREAD.get(feeds.group(1), (feeds.group(1),)), 'got': got, 'lost': [e for e in named(feeds.group(3) or '') if e not in got], 'mods': False}
    if 'instead' not in sentence:
        return None
    moved = _MOVED.search(sentence)
    if moved:
        return {'by': (), 'got': named(moved.group(2)), 'lost': named(moved.group(1)), 'mods': True}
    if ' instead of ' in sentence and not re.search(r'\b(?:[Ss]pend|[Cc]onsum|[Ee]xpend|bypass|[Cc]osts?\b)', sentence):          # başka bir kaynak harcamak dönüşüm değildir
        new, old = sentence.split(' instead of ', 1)
        got, lost = named(new), named(old)
        return {'by': (), 'got': [e for e in got if e not in lost], 'lost': [e for e in lost if e not in got], 'mods': False} if lost and got else None
    given = re.search(r'^If you would gain (?:an? )?((?:\w+ )?Charge|Rage|Glory)s?, (?!you\b)[^.]*\binstead', sentence)
    if given:                                                    # kazanacağın şey sana değil başkasına gider
        return {'by': (), 'got': [], 'lost': named(given.group(1)) or ['power', 'frenzy', 'endurance'], 'mods': False}
    return None


def feeders(event, lines):
    """Durumu besleyen hasar türlerini satırlar nasıl değiştiriyor: (eklenen türler, kapanan türler)."""
    add, drop = set(), set()
    for line in lines:
        if 'Contribute' not in line:              # her öneride binlerce kez çağrılır: ilgisiz satır cümlelere bölünmez
            continue
        for sentence in sentences(line):
            turn = turns(sentence) if 'Contribute' in sentence else None
            if turn:
                add |= set(turn['by']) if event in turn['got'] else set()
                drop |= set(turn['by']) if event in turn['lost'] else set()
    return add, drop - add


# ---------- savunma satırının türü ----------
# anahtar -> (ad TR, ad EN, açıklama TR, açıklama EN). 'cost', 'sacrifice' ve 'trade' koruma değil bedeldir.
SHIELDS = {
    'maxlife': ('En yüksek Life', 'Maximum Life', 'Can havuzunu büyütür; vuruşu küçültmez ve kaybettiğini geri vermez.', 'Makes your pool bigger; it does not shrink the hit or give back what you lost.'),
    'regen': ('Life yenilenmesi', 'Life regeneration', 'Zamanla geri verir; tek büyük vuruşu durdurmaz.', 'Gives Life back over time; does not stop one big hit.'),
    'leech': ('Life Leech', 'Life Leech', 'Verdiğin hasardan geri verir; vuramadığın anda durur.', 'Gives Life back from the damage you deal; it stops when you cannot hit.'),
    'recovery': ('Life geri kazanma', 'Life recovery', 'Satırdaki olay gerçekleşince Life geri verir; vuruşu küçültmez.', 'Gives Life back when the event in the line happens; does not shrink the hit.'),
    'cost': ('Life bedeli', 'Life cost', 'Skill ya da etki Life harcar: koruma değil, bedeldir.', 'A skill or effect spends Life: a price, not protection.'),
    'sacrifice': ('Life feda etme', 'Life sacrifice', 'Bir kazanç karşılığında Life kaybettirir: Life savunması değildir.', 'You lose Life in exchange for something: this is not Life defence.'),
    'convert': ('Kaynak dönüşümü', 'Resource conversion', 'Bir havuzu ya da geri kazanımı başkasına çevirir: biri artarken öteki azalır ya da çalışmaz.', 'Turns one pool or recovery into another: one goes up while the other drops or stops.'),
}
_SELF = re.compile(r'^(?!You\b|Your\b)[A-Z][\w\' -]*\b(?:has|have)\b|\bcount as\b|\breaches\b|\bequal to\b')       # başka bir varlığın Life'ı ya da yalnız ölçü


@functools.lru_cache(maxsize=40000)
def shield(line):
    """Life ile ilgili satır ne yapıyor: SHIELDS anahtarı ya da '' (Life'ını etkilemiyor / okunamadı)."""
    if OTHERS.match(line) or not re.search(r'\bLife\b', line) or re.search(r"\bEnem(?:y|ies)\b[^.]*\bLife\b|\btheir\b[^.]*Life|\bnearby\b[^.]*Life", line):
        return ''
    if re.search(r'\b[Ss]acrific\w+[^.]*\bLife|\b[Rr]emoves? \S+ of (?:your )?(?:maximum |current )?Life|\b[Ll]oses? [^.]*\bLife|\b(?:reduced|less) maximum Life|\bno Life Regeneration|^-[^.]*maximum Life', line):
        return 'sacrifice'
    if re.search(r'\bLife instead of Mana|\bcosts? [^.]*\bLife|\bLife Costs?\b|Costs? Converted to Life', line, re.I) and not re.search(r'less|reduced|Efficiency', line):
        return 'cost'
    if re.search(r'\bConverted to\b|\bas [Ee]xtra maximum\b|\bto Energy Shield instead|\bLife [^.]*\binstead\b', line):
        return 'convert'
    if _SELF.search(line) and not re.search(r'\b[Rr]ecover|Leech', line):
        return ''
    back = sustain(line, 'Life')
    if back:
        return {'regen': 'regen', 'leech': 'leech', 'cost': ''}.get(back, 'recovery')
    if re.search(r'Leech[^.]*Life|Life Leech', line) and sway_up(line):
        return 'leech'
    return 'maxlife' if re.search(r'(?:\bto|increased|more) (?:[A-Z]\w+ and )?maximum Life\b', line) and not re.search(r'\bper\b[^.]*maximum Life|applies? to', line) else ''


def sway_up(line):
    """Satır artış söylüyor ve azaltma söylemiyor."""
    return bool(re.search(r'\bincreased\b|\bmore\b|\d', line)) and not re.search(r'\breduced\b|\bless\b|\b[Cc]annot\b|\bno\b', line)


# ---------- kaynak neden isteniyor ----------
DEMANDS = ('required', 'optional', 'bypass', 'damage', 'trigger', 'spend', 'generate', 'open')
SPARE = ('optional', 'bypass')            # bunlar yokken parça olduğu gibi çalışır
_RESOURCE = {'power': r'Power(?: (?:and/)?or \w+)? Charge', 'frenzy': r'Frenzy(?: (?:and/)?or \w+)? Charge', 'endurance': r'Endurance(?: (?:and/)?or \w+)? Charge', 'rage': 'Rage', 'glory': 'Glory', 'combo': 'Combo', 'corpse': 'Corpse',
         'fire_infusion': '(?:Fire|Elemental) Infusion', 'cold_infusion': '(?:Cold|Elemental) Infusion', 'lightning_infusion': '(?:Lightning|Elemental) Infusion'}
# Kullanmanın şartı: "Requires 1 Frenzy Charge to use", "Can only be used while you have ...", "When you have maximum Glory, you may ...".
_USABLE = re.compile(r'\b[Rr]equires? (?:at least )?(?:[\d()-]+(?![\d()%-])|an?|one)\b[^.]*|\b[Cc]an only be (?:used|cast|activated)\b[^.]*|\b[Cc]annot be (?:used|cast|activated) (?:unless|without)\b[^.]*|\b[Ww]hen you have maximum \w+, you (?:may|can)\b')
_BYPASS = re.compile(r'\b[Cc]ooldowns?\b[^.]*\bbypass|\bbypass(?:es|ing)?\b[^.]*\b[Cc]ooldown')
# Varsa olur, yoksa da çalışır: "if possible", "can / may consume", "if you have one", "can be prolonged by spending".
_IF_ANY = re.compile(r'\bif (?:possible|able|you have|available|any)\b|\b(?:[Cc]an|[Mm]ay) (?:also |optionally |instead )?(?:consume|expend|spend|be \w+ by (?:consum|expend|spend)ing)', re.I)
_PAYS = r'(?:[Cc]onsum|[Ee]xpend|[Ss]pend)'
# Zaten çalışan bir şeyi büyüten harcama: "Consumes your Power Charges to cause much larger explosions", "expending a Frenzy Charge to use this Skill causes ...", "... and Consumes Freeze to ...".
_GROWS = re.compile(rf'\b{_PAYS}\w*\b[^.]*\b(?:additional(?:ly)?|extra|even more|more \w+s\b|larger|further|extend|prolong|increase|improve|empower the)\b|\bConsumes? your\b|\b[Ee]xpending\b|\band [Cc]onsumes?\b|\b[Cc]onsuming an? [A-Z][\w ]+ (?:creates|causes|grants)\b|\bRecently\b')
_ACTS = re.compile(rf'^(?:Channel to )?(?:Consume|Expend|Spend|Sacrifice)\b(?!s)|^(?:\w+ ){{2,8}}to consume (?:all|an?|your)\b')        # emir kipi: skill'in yaptığı işin kendisi
_BEGINS = re.compile(r"\b(?:[Ww]hen(?:ever)?|[Aa]fter|[Oo]n) (?:you(?:r \w+)? |they |it |an? |[A-Z]\w+ (?:Hits? )?|[a-z]*(?:ing|Kill|kill))|\b(?:[Kk]illing|[Ss]hattering|[Ff]ully [Bb]reaking|[Hh]itting)\b|\bKilling Blows?\b|\b[Tt]riggers? (?:when|on)\b")
_DAMAGE_IF = re.compile(r'\b(?:more|extra|increased|additional)\b[^.]*\b[Dd]amage\b|\b[Dd]amage\b[^.]*\b(?:against|to|per)\b|\bdeals? [^.]*\b[Dd]amage\b')


# Harcamanın kendisi etkinin ölçüsü: "for each Endurance Charge consumed", "Lose all Rage when ...", "whenever you Consume ...".
_MEASURED = re.compile(r'\bfor each\b|\bper\b|\b[Ll]ose all\b|\b(?:[Ww]hen(?:ever)?|[Oo]n|[Ee]very)\b')
# Kaynağın bedelini değiştiren satır kaynağı istemez: "require 50% less Glory to use".
_EASED = r'\brequir\w*\b[^.]*\b(?:less|more|reduced|increased|fewer)\b[^.]*\b'
# Kazanılan Charge'ı çoğaltan satırlar; (oran, "random" mı, hangi Charge). Sayı satırın kendisindedir.
_MORE_CHARGES = (re.compile(r'^Supported Skills have (?P<n>\d+)% chance to grant an additional (?P<any>random )?Charge$'),
                 re.compile(r'^(?P<n>\d+)% chance when you gain an? (?P<k>\w+) Charge to gain an additional (?P=k) Charge$'),
                 re.compile(r'^Gain an additional Charge when you gain a Charge$'))
_PACE = re.compile(r'\b(?:no more than once every|once every) (\d+(?:\.\d+)?) seconds?\b')


def eases(line, event):
    """Satır kaynağın yalnız MİKTARINI mı değiştiriyor (istemiyor)."""
    noun = _RESOURCE.get(event)
    return bool(noun and re.search(_EASED + noun, line))


def more_charges(line, event):
    """Satır bu Charge'ı kazanınca fazladan Charge veriyor mu: {'chance': yüzde, 'random': tür belli değil, 'socket': yalnız takılı olduğu skill} ya da None."""
    for pattern in _MORE_CHARGES if event in ('power', 'frenzy', 'endurance') else ():
        m = pattern.match(line)
        if m:
            row = m.groupdict()
            if not row.get('k') or row['k'].lower() == event:
                return {'chance': float(row.get('n') or 100), 'random': bool(row.get('any')), 'socket': line.startswith('Supported')}
    return None


def pace(lines):
    """Kaynağın en sık kaç saniyede bir verildiği (metin yazıyorsa); yoksa None."""
    return next((float(m.group(1)) for line in lines for m in [_PACE.search(line)] if m), None)


def must(line, event):
    """Satırın bu kaynağı KULLANMANIN şartı ya da skill'in yaptığı işin kendisi olarak yazan cümlesi; yoksa ''."""
    noun = _RESOURCE.get(event)
    for part in sentences(line) if noun else ():
        if any(re.search(rf'\b{noun}', m.group(0)) for m in _USABLE.finditer(part)) or re.search(rf'\b{noun}', part) and _ACTS.search(part) and not (_IF_ANY.search(part) or _BYPASS.search(part)):
            return part
    return ''


def demand(said, event, rel, lines=()):
    """Parça bu kaynağı ya da durumu neden anıyor (DEMANDS). Kelimenin geçmesi yetmez: cümlenin tamamı okunur, şart başka bir satırda yazıyorsa (lines) o geçerlidir.
    generate: kaynağı üretir | open: metin zorunlu olup olmadığını söylemiyor, kesin hüküm verilmez
    required: onsuz kullanılamaz | bypass: yalnız cooldown'ı atlatır | optional: varsa ek etki | damage: hasar koşulu | trigger: etkiyi başlatan olay | spend: etkisi onu harcayınca doğar."""
    if rel == 'produces':
        return 'generate'
    if any(must(line, event) for line in (said, *lines)):
        return 'required'
    if rel == 'consumes' and lines and _ACTS.search(said) and lines[0].startswith(said) and not _IF_ANY.search(said):         # açıklamanın ilk cümlesi: "Consume the elemental energy from a Frozen ... enemy, creating ..."
        return 'required'
    if _BYPASS.search(said):
        return 'bypass'
    if _IF_ANY.search(said):
        return 'optional'
    if rel == 'consumes':
        if event in _RESOURCE and _GROWS.search(said):
            return 'optional'
        if _DAMAGE_IF.search(said) and not re.search(r'\bdamage in an\b|\bexplo', said, re.I):
            return 'damage'
        return 'open' if event in _RESOURCE and event != 'corpse' and not _MEASURED.search(said) else 'spend'
    if rel in ('triggers_on', 'fills') or _BEGINS.search(said) and not re.search(r'\bmore [Dd]amage\b', said):
        return 'trigger'
    return 'damage' if _DAMAGE_IF.search(said) else 'optional'


def forbids(line, event):
    """Skill'in kendi satırı bu durumu yasaklıyor mu ("Cannot inflict Freeze, Shock or Ignite", "Cannot cause Freeze Buildup")."""
    return bool(re.search(rf"\bcannot (?:otherwise )?(?:inflict|cause)\b[^.]*\b{AILMENTS[event][0]}", line, re.I))


def thrives(line, event):
    """Satır, düşmanın üstünde HAZIR duran bu durumdan mı besleniyor ("killing a Poisoned enemy spreads its Poison", "Damage your Poisons are applying")."""
    noun, verb, past = AILMENTS[event]
    return bool(re.search(rf"\b{past} (?:enem|target)|\b{noun}s? affecting (?:enem|the enem|target)|\byour {noun}s?\b|\btaken from {noun}\b|\b{noun} damage taken\b", line, re.I)) and not TO_YOU.search(line)


# Kapsam sözü -> (gem etiketleri, oyunun skill türleri). Söz satırda geçiyorsa skill'in bunlardan birini taşıması şarttır.
SCOPES = {'Projectile': (('Projectile',), ('Projectile', 'ProjectileNumber', 'ProjectileSpeed')), 'Area': (('AoE',), ('Area',)), 'Melee': (('Melee',), ('Melee',)), 'Ranged': ((), ('RangedAttack',)), 'Strike': (('Strike',), ('Strike',)), 'Slam': (('Slam',), ('Slam',)),
          'Rain': ((), ('Rain',)), 'Storm': (('Storm',), ('Storm',)), 'Wind': (('Wind',), ('Wind',)), 'Nova': (('Nova',), ('Nova',)), 'Plant': (('Plant',), ('Plant',)), 'Fragment': (('Fragment',), ('Fragment',)), 'Grenade': (('Grenade',), ('Grenade',)),
          'Trap': (('Trap',), ('ThrowsTrap',)), 'Warcry': (('Warcry',), ('Warcry',)), 'Banner': (('Banner',), ('Banner',)), 'Offering': ((), ('Offering',)), 'Mark': (('Mark',), ('Mark',)), 'Curse': (('Curse',), ('AppliesCurse',)), 'Herald': (('Herald',), ('Herald',)),
          'Channelling': (('Channelling',), ('Channel',)), 'Totem': (('Totem',), ('SummonsTotem',)), 'Remnant': (('Remnant',), ('GeneratesRemnants',)), 'Hazard': (('Hazard',), ('Hazard',)), 'Ammunition': (('Ammunition',), ('CrossbowAmmoSkill',)),
          'Detonator': (('Detonator',), ('Detonator',)), 'Travel': (('Travel',), ('Travel',)), 'Bear': (('Bear',), ('Bear',)), 'Wolf': (('Werewolf',), ('Wolf',)), 'Wyvern': (('Wyvern',), ('Wyvern',)), 'Triggered': ((), ('Triggered',)), 'Meta': (('Meta',), ('Meta',))}
_NOUN = r"(?:Skills?|Attacks?|Spells?|Hits?|Damage|Critical|Projectiles?|Strike Range|Area|Speed|Weapon)"
_SCOPED = [(name, re.compile(rf'(?<!Non-)\b{name}(?: [A-Z][\w-]+)*? {_NOUN}\b')) for name in SCOPES if name not in ('Projectile', 'Area')]
_LABEL = re.compile(r'^[•·]\s*([^:]{2,40}): ')
_CLAUSE = re.compile(r"^(?:When|While|If|During)\b[^,]*,\s*|\s*\b(?:if|while|when|during|unless|until|for each|for every|per|against|equal to)\b.*$")
_NO_SCOPE = re.compile(r'^Grants Skill|^Triggers?\b|^Cannot\b|\btaken\b|\b[Aa]void\b|chance to Block|Block chance|\bto you\b|\bon you\b|\b[Ee]nem(?:y|ies) |reflected|Requirements?\b')
_PLAIN_WORDS = {'Attack', 'Spell', 'Physical', 'Fire', 'Cold', 'Lightning', 'Chaos', 'Elemental', 'All', 'Your', 'No', 'Always', 'Passive', 'Critical', 'Base', 'Enemy', 'Minion', 'Added', 'Extra', 'Skill', 'Global', 'Can', 'That', 'Trigger',
                'Bow', 'Crossbow', 'Mace', 'Spear', 'Sword', 'Axe', 'Flail', 'Dagger', 'Quarterstaff', 'Shield', 'Weapon', 'Thorns', 'Persistent', 'Companion', 'Command', 'Invocation', 'Shapeshift', 'Buff', 'Socketed', 'Support', 'Gem', 'Small', 'Notable', 'Jewel', 'Socket', 'Allocate'}


@functools.lru_cache(maxsize=60000)
def scope(line):
    """Satırın işlediği skill'lerde aranacaklar: (sözler, sayı mı, tanınmayan sözler, olmaması gerekenler). "Rain Skills fire an additional Projectile" -> (('Rain', 'Projectile'), True, (), ()).
    Koşul bölümü ("if you've dealt a Melee Hit", "against ...") kapsam değildir; onu unmet() okur."""
    line = re.sub(r'^(?:Small|Notable) Passive Skills in Radius also grant ', '', line)
    if _NO_SCOPE.search(line) or OTHERS.match(line):
        return (), False, (), ()
    label = _LABEL.match(line)                                   # "•First Trap: 50% increased Damage": etiket de kapsamdır
    own = _CLAUSE.sub('', line[label.end():] if label else line)
    words = [name for name, pattern in _SCOPED if pattern.search(own)]
    words += [w for w in SCOPES if w not in words and w not in ('Projectile', 'Area', 'Curse') and (label and re.search(rf'\b{w}s?\b', label.group(1)) or re.search(rf'\bwith {w[:-1] + "ies" if w.endswith("y") else w + "s"}\b', own))]
    words += ['Curse'] if re.search(r'\bof Curses\b', own) and 'Curse' not in words else []
    many = bool(re.search(r'\badditional Projectiles?\b|\bnumber of Projectiles\b', own))
    words += ['Projectile'] if many or re.search(r'\bProjectiles?\b|\bPierce\b', own) else []
    words += ['Area'] if re.search(r'(?<!Presence )\bArea of Effect\b|\bArea Damage\b', own) else []
    known = {w for name in SCOPES for w in (name, name + 's')} | _PLAIN_WORDS
    odd = [w for w in re.findall(r'\b([A-Z][\w-]+) (?=(?:[A-Z][\w-]+ )*(?:Skills|Attacks|Spells)\b)', own) if w not in known and not w.startswith('Non-')]
    return tuple(words), many, tuple(odd), tuple(re.findall(r'\bNon-(Channelling|Instant)\b', own))


def within(line, skill):
    """Skill satırın kapsamına giriyor mu: {'miss': taşımadığı türler, 'open': verimizin söyleyemediği sözler, 'met': taşıdıkları}. Bütün sözler AYNI etkide bulunmalı (vuruş Melee, tetiklenen parça Projectile ise "Melee Projectile" sayılmaz)."""
    words, many, odd, bans = scope(line)
    parts, tags = skill.get('scope'), set(skill.get('tags') or ())
    if not (words or odd or bans) or skill.get('who') == 'minion':
        return {'miss': [], 'open': [], 'met': []}
    if not parts:
        return {'miss': [w for w in words if SCOPES[w][0] and not tags & set(SCOPES[w][0])], 'open': [w for w in words if not SCOPES[w][0]] + list(odd), 'met': []}
    all_ = frozenset().union(*parts)
    typed = lambda w, part: bool(part & set(SCOPES[w][1])) or not all_ & set(SCOPES[w][1]) and bool(tags & set(SCOPES[w][0]))      # hiçbir etkide türü yazmıyorsa gem etiketi geçerli
    miss = [w for w in words if not any(typed(w, part) for part in parts)]
    if many and not miss and not any(all(typed(w, part) for w in words) and 'ProjectilesNumberModifiersNotApplied' not in part for part in parts):
        miss = ['Projectile count']
    split = not miss and len(words) > 1 and not any(all(typed(w, part) for w in words) for part in parts)
    if 'Channelling' in bans and (all_ & {'Channel'} or 'Channelling' in tags):
        miss.append('Non-Channelling')
    said = '\n'.join(skill.get('text') or ())
    return {'miss': miss, 'open': [w for w in odd if not re.search(rf'\b{re.escape(w)}', said)] + ([' + '.join(words)] if split else []) + [f'Non-{b}' for b in bans if b != 'Channelling'], 'met': [] if miss else list(words)}


def outside(line, skill, lang='tr'):
    """Kapsam yüzünden işlemiyorsa ya da doğrulanamıyorsa cümlesi: ('no' | 'open' | '', cümle)."""
    row, en = within(line, skill), lang == 'en'
    if 'Projectile count' in row['miss']:
        return 'no', f'The game data says the projectile count of {skill["name"]} is not changed by lines like this.' if en else f'Oyun verisine göre {skill["name"]} mermi sayısını bu tür satırlarla artırmıyor.'
    if row['miss']:
        word = ', '.join(row['miss'])
        return 'no', f'It only applies to {word} skills; the game data does not list {skill["name"]} as one.' if en else f'Yalnız {word} skill\'lerine işler; {skill["name"]} oyun verisinde öyle değil.'
    if row['open']:
        word = ', '.join(row['open'])
        return 'open', f'Our data cannot confirm the "{word}" condition for {skill["name"]}.' if en else f'"{word}" koşulunun {skill["name"]} için sağlandığı verimizden doğrulanamıyor.'
    return '', ''


def headed(head, skill, kind):
    """Maddeli satır ("•...") başlığının kapsamına bağlıdır ("Storm and Plant Spells:", "Skills used by Overgrown Totems have:"). '' | başlığın istediği, skill'in olmadığı şey. Başlıktaki sözlerden biri yeter."""
    words = [w for w in SCOPES if re.search(rf'\b{w[:-1] + "(?:y|ies)" if w.endswith("y") else w + "s?"}\b', head) and w != 'Triggered']
    parts, tags = skill.get('scope') or (), set(skill.get('tags') or ())
    if words and not any(tags & set(SCOPES[w][0]) or any(part & set(SCOPES[w][1]) for part in parts) for w in words):
        return '/'.join(words)
    return '' if fits(head, kind) else 'Spell' if kind == 'Attack' else 'Attack'


def clause(line):
    """Satırın geçerli olması için oynarken sağlanması gereken an ("if you've Reloaded Recently", "while stationary"); yoksa ''. Build bunu garanti edemez."""
    found = re.search(r"\b(?:if you|while|when|during|if)\b[^,.]*", line, re.I)
    return found.group(0).strip() if found and not line.startswith('Grants Skill') else ''


def fits(line, kind, skill=None):
    """Satır bu tür skill'e ('Attack' | 'Spell') işler mi: "with Spell Damage", "Cast Speed" Attack'a, "Attack Damage" Spell'e işlemez. skill verilirse kapsamı da (within) aranır."""
    if skill is not None and within(line, skill)['miss']:
        return False
    spell, attack = re.search(r'\bSpells?\b|\bCast Speed', line), re.search(r'\bAttacks?\b', line)
    return bool(not spell and not attack or spell and attack or kind == ('Spell' if spell else 'Attack'))


# ---------- gerçek Hit mi, "vurmuş gibi" mi ----------
NO_HIT = re.compile(r'^Does not Hit\b|as though Hitting', re.I)
# Yalnız gerçekten vuran parçaya işleyen support etkileri. Durum etkisi satırları buraya girmez: "vurmuş gibi" verilen Poison da Poison'dır.
HIT_ONLY = re.compile(r'\bLeech|\bBuildup\b|\bStun|\bDaze|Knock ?[Bb]ack|Damage with Hits|with Hits\b|on Hitting')


def lands(part, effect, rows):
    """Bileşen Hit yapıyor mu. Önce oyun verisi (build_data.py: 'hit'); alan yoksa bileşenin kendi satırı."""
    if part.get('hit') is not None:
        return part['hit']
    return not any(NO_HIT.search(line) for line in rows)


def use(gem):
    """Skill nasıl çalışıyor: 'used' sen basarsın, 'triggered' bir olay tetikler, 'persistent' sürekli açık durur, 'buff' Hit yapmayan kısa süreli güçlendirme. Oyunun skill türlerinden; onlar yoksa metinden."""
    kinds = [e.get('kinds') for e in gem['effects']]
    if any(k is None for k in kinds):
        text = ' '.join(e.get('description') or '' for e in gem['effects'])
        return 'persistent' if 'Persistent' in gem['tags'] else 'triggered' if 'Trigger' in gem['tags'] and re.search(r'\bTriggers? (?:this|when)|chance to Trigger this|^When ', text) else 'used'
    if kinds and 'Persistent' in kinds[0]:
        return 'persistent'
    if kinds and 'Buff' in kinds[0] and not any('Hit' in k and 'Triggered' not in k for k in kinds):
        return 'buff'
    acts = [k for k in kinds if 'Hit' in k] or kinds
    return 'triggered' if acts and all('Triggered' in k for k in acts) and 'Triggered' in kinds[0] else 'used'


# ---------- bedel ----------
_FINE = re.compile(r"\btaken\b|\bon [Yy]ou\b|against you|Slowing Potency|Requirement|Charges [Uu]sed|Charges per use|\bCosts?\b|Light Radius|\bEnem(?:y|ies)\b|Penalt|Duration of|cannot be (?:Broken|Recharge)|^\(-|\breserve|additional Life Loss|\bMinions?\b|take \(?[\d-]+\)?% less|Hits have|Prevented by Deflection", re.I)
_LOSS = re.compile(r"\b(?:less|reduced) (?:[\w-]+ ){0,4}(?:Damage|Speed|Critical|Life|Mana|Energy Shield|Armour|Evasion|Spirit|Accuracy|Range|Block|Resistances?|Rating|Bonus|Attributes?|Magnitude)", re.I)
_WORSE = re.compile(r"^-\(?[\d.-]+\)?%? to (?!amount)|^No (?:Physical Damage|Mana|Life|inherent)|^(?:You )?[Cc]annot (?:use|deal|have|Regenerate|Block|Evade|inflict)|\bcannot (?:be Used|deal)|^Lose |costs? an additional|^You take|^Take (?!no\b|\(?[\d-]+\)?% less)"
                    r"|chance to be (?:Poison|Bleed|Ignit|Shock|Chill|Fro|inflicted)|increased (?:\w+ )?Damage [Tt]aken$")


@functools.lru_cache(maxsize=20000)
def drawback(line):
    """Satır sana bir bedel mi: '' değil, 'offence' verdiğin hasarı / hızı düşürür, 'other' başka bir bedel. "Take 30% less Damage", "reduced ... on you" bedel değildir."""
    if OTHERS.match(line) or line.startswith('Allies'):
        return ''
    if _WORSE.search(line):
        return 'offence' if re.search(r'^No Physical|to Accuracy|cannot deal|cannot inflict', line, re.I) else 'other'
    if _FINE.search(line) or not _LOSS.search(line):
        return ''
    return 'offence' if re.search(r'\b(?:less|reduced) (?:(?!and\b)[\w-]+ ){0,4}(?:Damage|(?:Attack|Cast|Skill|Projectile|Arrow|Reload) (?:and Cast )?Speed|Critical|Accuracy|Magnitude|Range)', line, re.I) else 'other'

# ---------- satırın ön koşulu ----------
# (düzenli ifade, gereken şeyin adı, nasıl aranacağı). Arama: 'e:olay' build'de oluşabilen durum, 't:etiket' seçili bir skill'in etiketi,
# 'w:kelime' kendi satırlarında bunu yaratan metin, 'x' build'den okunamaz (her zaman "gerekir" denir).
ON_ENEMY = {'Bleeding': 'bleed', 'Poisoned': 'poison', 'Ignited': 'ignite', 'Burning': 'ignite', 'Chilled': 'chill', 'Frozen': 'freeze', 'Shocked': 'shock', 'Electrocuted': 'electrocute',
            'Heavy Stunned': 'heavy_stun', 'Fully Broken Armour': 'armour_break', 'Parried': 'parried'}
CHARGE = {'Endurance': 'endurance', 'Frenzy': 'frenzy', 'Power': 'power'}
RULES = [(re.compile(p, re.I if low else 0), name, how) for p, name, how, low in (
    (r'Shapeshift', 'Shapeshift', 't:Shapeshift', 0), (r'\bCompanion', 'Companion', 't:Companion', 0), (r'\bTotem', 'Totem', 't:Totem', 0), (r'\bMinion|\bAlly in your Presence|\bAllies\b', 'Minion', 't:Minion', 0),
    (r'\bBanner', 'Banner', 'w:Banner', 0), (r'\bWarcr', 'Warcry', 't:Warcry', 0), (r'\bOffering', 'Offering', 'w:Offering', 0), (r'\bPlant Skills?', 'Plant skill', 't:Plant', 0), (r'\bGrenade', 'Grenade', 't:Grenade', 0),
    (r'\bAmbushing', 'Ambushing skill', 'w:Ambush', 0), (r'\bCommand Skills?', 'Command skill', 't:Command', 0), (r'\bChannelling', 'Channelling skill', 't:Channelling', 0), (r'\bHazard', 'Hazard', 't:Hazard', 0),
    (r'\bMarks?\b|\bMarked\b', 'Mark', 't:Mark', 0), (r'\bCurse[ds]?\b', 'Curse', 't:Curse', 0), (r'\bMeta\b|\bInvocat', 'Meta gem', 't:Meta', 0), (r'\bProjectile', 'Projectile skill', 't:Projectile', 0), (r'\bSlam', 'Slam', 't:Slam', 0),
    (r'\bAttack (?:Damage|Skill)|\bAttacks\b', 'Attack', 't:Attack', 0), (r'\bSpells?\b', 'Spell', 't:Spell', 0), (r'\bHerald\b(?! of)', 'Herald', 't:Herald', 0),
    (r'Buried Blade', 'Buried Blade', 'w:Buried Blade', 0), (r'\bShades?\b', 'Shade', 'w:Shade', 0), (r'\bBoosted', 'Boosted skill', 'w:Boost', 0), (r'\bEmpower', 'Empower', 'w:Empower', 0), (r'\bRead(?:y Stance|ied)', 'Ready Stance', 'w:Ready Stance', 0),
    (r'\bRemnant', 'Remnant', 't:Remnant', 0), (r'\bCharms?\b', 'Charm', 'x', 0), (r'\bStealth', 'Stealth', 'w:Stealth', 0), (r'\bArcane Surge', 'Arcane Surge', 'w:Arcane Surge', 0), (r'\bArchon', 'Archon', 'w:Archon', 0),
    (r'\bUnbound', 'Unbound', 'w:Unbound', 0), (r'\bOnslaught', 'Onslaught', 'w:Onslaught', 0), (r'\bUnholy Might', 'Unholy Might', 'w:Unholy Might', 0), (r'Elemental Infusion', 'Elemental Infusion', 'w:Infusion', 0), (r'\bRage\b', 'Rage', 'e:rage', 0),
    (r'\bCorpse', 'Corpse', 'e:corpse', 0), (r'\bBlood Loss\b', 'Blood Loss', 'e:blood_loss', 0), (r'(?:^|while |on )(?:on )?Low Life', 'Low Life', 'x', 0), (r'Low Mana', 'Low Mana', 'x', 0), (r'Dual Wield', 'Dual Wield', 'dual', 0), (r'holding a Shield|while your Shield|Shield Skills|\bBlock(?:ed|ing)?\b(?= a|$| Recently)|when you Block', 'Shield', 'shield', 0),
    (r'dealt a Melee', 'Melee skill', 't:Melee', 0), (r'\b[Rr]eload', 'Ammunition', 't:Ammunition', 0),
    (r'\bParry(?:ing)?\b', 'Parry', 'w:Parry', 0), (r'Runic Ward', 'Runic Ward', 'w:Runic Ward', 0), (r'\bSeal(?:s|ed)?\b', 'Seal', 'w:Seal', 0), (r'\bEnergy Shield', 'Energy Shield', 'es', 0),
    (r'while (?:you are )?(?:Ignited|Shocked|Frozen|Chilled|Bleeding|Poisoned)\b', '', 'self', 0), (r'\b(Ignited|Chilled|Shocked|Jagged|Blood) Ground', '', 'ground', 0),
    (r'\b(?:Maimed|Blinded|Dazed|Hindered|Intimidated|Impal\w+|Pinned|Immobilised|Unnerved|Taunted)\b(?= |$)', '', 'state', 0), (r'\bagainst (?:Undead|Demons|Constructs|High Alert)', '', 'foe', 0), (r'Leeching', 'Leech', 'w:Leech', 0),
    (r'enemies with Exposure', 'Exposure', 'e:exposure', 1), (r'used a Skill that Requires Glory', 'Glory', 'w:Glory', 0),
)]
VERB = {'Maimed': 'Maim', 'Blinded': 'Blind', 'Dazed': 'Daze', 'Hindered': 'Hinder', 'Intimidated': 'Intimidat', 'Pinned': r'Pin(?:s|ned|ning)?\b', 'Immobilised': r'Pin(?:s|ned|ning)?\b|Freeze|Electrocut|Heavy Stun|Immobilis', 'Unnerved': 'Unnerv', 'Taunted': 'Taunt'}
# Normal oynarken herkesin sağladığı koşullar.
PLAY = re.compile(r"\b(?:moving|stationary|Sprinting|Surrounded|Dodge Roll\w*|on Kill\w*|Killed Recently|Critical Hits?|Hit Recently|Hit an Enemy Recently|not been|haven't|Full (?:Life|Mana)|not on Low Mana|Flask|Attacked Recently|Rare (?:or|and) Unique|Unique Enem\w+|further than|within|Stunned|Low Life|Immobilised|Melee Hit|Projectile Attack Hit|Mana Spent|affected by|Presence|Unreserved)\b", re.I)


@functools.lru_cache(maxsize=1000)
def _brings(word, text):
    """Build'in bütün metninde bu sözü veren bir satır var mı. Metin uzundur, aynı söz yüzlerce satır için sorulur."""
    plain = word.replace('\\ ', ' ')
    if re.fullmatch(r'[A-Za-z ]+', plain) and plain.lower() not in text.lower():          # söz hiç geçmiyorsa ağır arama yapılmaz
        return False
    return bool(re.search(rf'(?:gain|grant|inflict|caus|creat|appl|chance to|leav|spawn|enter|trigger|\b(?:have|has|maim|blind|daze|leech|parry|empower|boost)\w*)[^.]*{word}|^{word}', text, re.I | re.M))


@functools.lru_cache(maxsize=20000)
def _asks(line):
    """unmet'in yalnız satıra bakan yarısı (build'den bağımsız, bir kez okunur): ("affected by" sözleri, [(ad, tür, aranan, bulunan söz)], düşman durumları, Charge'lar, tanınmayan koşul)."""
    named = tuple(re.findall(r'affected by (?:an? |your )?([A-Z][\w\']+(?: (?:of )?[A-Z][\w\']+)*)', line))       # "affected by Herald of Ash / Necrotic Poison"
    rows = tuple((name, how.partition(':')[0], how.partition(':')[2], found.group(0)) for pattern, name, how in RULES for found in [pattern.search(line)] if found)
    foes = tuple((word, event) for word, event in ON_ENEMY.items()
                 if re.search(rf"(?:against|to|on|kill\w*|an?|with) (?:Enemies |targets |enemies |Rare and Unique )?(?:with |you )?{word}\b(?! Ground)", line) and not re.search(rf'while {word}|if .*been {word}', line))
    charges = tuple((word, event) for word, event in CHARGE.items() if re.search(rf'\b{word} Charge', line))
    clause = re.search(r"\b(?:while|if you|when|during)\b[^,.]*", line)
    odd = clause.group(0).strip() if clause and not (named or rows or foes or charges) and not PLAY.search(clause.group(0)) else ''      # tanımadığımız koşul: karşılanıyor demeyiz
    return named, rows, foes, charges, odd


def unmet(line, own):
    """Satırın istediği ama build'de olmayanlar: [ad]. own: Discovery.context() sonucu {names, events, tags, text, dual, shield, es, gems}."""
    named, rows, foes, charges, odd = _asks(line)
    out = []
    add = lambda name: name in out or out.append(name)
    makes = lambda word: _brings(word, own['text'])
    for word in named:
        if word not in own['names'] and not (word not in own['gems'] and makes(re.escape(word))) and not re.match(r'(?:Damaging |Elemental )?Ailments?$', word) and word != 'Herald':
            add(word)
    for name, kind, what, said in rows:
        if kind == 't':
            ok = what in own['tags']
        elif kind == 'e':
            ok = what in own['events']
        elif kind == 'w':
            ok = bool(makes(what)) or name in out
        elif kind in ('dual', 'shield', 'es'):
            ok = own[kind]
        elif kind in ('self', 'foe'):
            ok, name = False, said.replace('while ', '').replace('you are ', '').replace('against ', '')
            name = name + ' (' + own['you'] + ')' if kind == 'self' else name
        elif kind == 'ground':
            name = said
            ok = bool(makes(re.escape(name)))
        elif kind == 'state':
            name = said
            ok = bool(makes(VERB.get(name, name[:5])))
        else:
            ok = name in own.get('has', ())            # takılı flask / charm (Build Çözümleyici)
        if not ok:
            add(name)
    for word, event in foes:
        if event not in own['events']:
            add(word)
    for word, event in charges:
        if event not in own['events']:
            add(f'{word} Charge')
    if odd:
        add(odd)
    return out


# ---------- dönüşüm: neyi neye ----------
# "Convert" sözcüğü tek başına hasar dönüşümü demek değildir: Leech, bedel, havuz ve savunma dönüşümü ayrı şeylerdir. Bu ayrımı yapan tek yer converts().
_TO = re.compile(r'^(?:\S+ of |All )?(.+?) (?:is |are )?[Cc]onverted to (.+?)\.?$')
_INTO = re.compile(r'\b[Cc]onverts? (?:[\d().-]+% of |all |All )(.+?) to (.+?)\.?$')
POOL_WORDS = (('es', 'Energy Shield'), ('mana', 'Mana'), ('life', 'Life'), ('armour', 'Armour'), ('evasion', 'Evasion'), ('spirit', 'Spirit'))


def pool(text):
    """Metinde ilk geçen havuz ya da savunma: 'es' | 'mana' | 'life' | 'armour' | 'evasion' | 'spirit' | ''."""
    found = [(m.start(), key) for key, word in POOL_WORDS for m in [re.search(rf'\b{word}\b', text)] if m]
    return min(found)[1] if found else ''


@functools.lru_cache(maxsize=20000)
def converts(line):
    """{'kind', 'from', 'to'} ya da None. kind: 'damage' hasar türü, 'leech' / 'recovery' geri kazanım, 'cost' bedel, 'pool' havuz ya da savunma; '' tanınmadı (Ground, Darkness ...)."""
    found = _INTO.search(line) or _TO.search(line)
    if not found:
        return None
    a, b = found.groups()
    kind = 'leech' if 'Leech' in a else 'cost' if re.search(r'\bCosts?\b', a) else 'damage' if re.search(r'[Dd]amage', a) else 'recovery' if re.search(r'Recover|Regenerat|Recharge|Recoup', a) else 'pool' if pool(a) and pool(b) else ''
    return {'kind': kind, 'from': pool(a) if kind != 'damage' else a, 'to': pool(b) if kind != 'damage' else b}


def clauses(lines):
    """[tam cümle]: "X:" başlığı ile altındaki "• ..." satırları birleşir; tek başına "• cost 50% less" neyin ucuzladığını söylemez."""
    out, head = [], ''
    for line in lines:
        if line.startswith('•'):
            rest = line.lstrip('• ').strip()
            out.append(f'{head} {rest}' if head else rest)
        elif line.endswith(':'):
            head = line[:-1]
        else:
            head = ''
            out.append(line)
    return out


def flow(line):
    """Bir havuzun ya da geri kazanımın tümüyle başka yere akması: {'from', 'to', 'how'} ya da None. how: 'pool' havuz, 'regen' yenilenmenin fazlası, 'cost' bedel, 'before' hasarın önce gittiği havuz."""
    turn = converts(line)
    if turn and turn['kind'] == 'pool' and re.search(r'100%|\b[Aa]ll\b', line) or turn and turn['kind'] == 'cost' and re.match(r'^Skill ', line):
        return {'from': turn['from'], 'to': turn['to'], 'how': turn['kind']}
    if re.search(r'^Excess Life Recovery from Regeneration is applied to Energy Shield$', line):
        return {'from': 'life', 'to': 'es', 'how': 'regen'}
    if re.search(r'Damage is taken from Mana before Life$', line):
        return {'from': 'life', 'to': 'mana', 'how': 'before'}
    return None


# ---------- yasaklar ----------
# (kural, o kural varken boşa giden satır). Kural bir keystone'dan da eşyadan da gelebilir; ad yoktur. Kapsamlı yasaklar ("with Spells") buraya girmez: hangi satırı öldürdükleri kesin değildir.
_BACK = {'Life': re.compile(r'Life (?:Regeneration|Recovery) [Rr]ate|Life Recovery from Flasks'), 'Mana': re.compile(r'Mana (?:Regeneration|Recovery) [Rr]ate|Mana Recovery from Flasks')}
_back = lambda line, pool_, keep=(): bool(_BACK[pool_].search(line)) or sustain(line, pool_) not in ('', 'cost', *keep)
_BANS = (
    (re.compile(r'^(?:You |Your Hits )?(?:[Nn]ever|[Cc]annot) deal Critical(?:ly)? Hits?$'), lambda line, m: 'against you' not in line and bool(re.search(r'\bCritical (?:Hit Chance|Damage Bonus|Hits?\b)', line))),
    (re.compile(r'^(?:Your )?Energy Shield (?:does not|cannot) Recharge$'), lambda line, m: 'Energy Shield Recharge' in line),
    (re.compile(r'[Cc]annot (?:Recover Energy Shield from Regeneration|Regenerate Energy Shield)'), lambda line, m: bool(re.search(r'\bRegenerate[^.]*Energy Shield|Energy Shield Regeneration', line))),
    (re.compile(r'^(?:You )?[Cc]annot Recover Life other than from Leech$'), lambda line, m: _back(line, 'Life', ('leech',))),
    (re.compile(r'^(?:You )?[Cc]annot Regenerate (Life|Mana)$'), lambda line, m: sustain(line, m.group(1)) == 'regen' or f'{m.group(1)} Regeneration' in line),
    (re.compile(r'^You have no Mana$'), lambda line, m: _back(line, 'Mana')),
    (re.compile(r'^You have no Spirit$'), lambda line, m: bool(re.search(r'\bto Spirit$|(?:increased|more) Spirit$', line))),
    (re.compile(r'^Maximum Life is 1$'), lambda line, m: _back(line, 'Life', ('leech', 'regen')) and not re.search(r'Regeneration|Energy Shield', line)),
    (re.compile(r'^(?:You )?[Cc]annot use (Charm|Flask)s$'), lambda line, m: bool(re.search(rf'\b{m.group(1)}s?\b', line))),
    (re.compile(r'^(?:You )?[Dd]eal no Damage over Time$'), lambda line, m: bool(re.search(r'(?:increased|more) (?:Magnitude of (?:Bleed|Poison|Ignite|Damaging)|Damage over Time\b|(?:Bleeding|Poison|Ignite|Burning) Damage)|Damaging Ailments deal|Damage over Time Multiplier', line)) and 'taken' not in line),
    (re.compile(r'^You have no Critical Damage Bonus$'), lambda line, m: 'against you' not in line and 'Critical Damage Bonus' in line),
    (re.compile(r'^(?:You )?[Cc]annot Leech(?: (Life|Mana))?$'), lambda line, m: bool(re.search(rf'\bLeech[^.]*\b{m.group(1) or ""}', line))),
    (re.compile(r'^You have no (Life|Mana) Regeneration$'), lambda line, m: sustain(line, m.group(1)) == 'regen' or f'{m.group(1)} Regeneration' in line),
    (re.compile(r'^(?:You )?[Cc]annot gain (?:(Power|Frenzy|Endurance) )?Charges$'), lambda line, m: bool(re.search(rf'\b[Gg]ain[^.]*\b{m.group(1) or "(?:Power|Frenzy|Endurance)"} Charge', line))),
    (re.compile(r'^(?:You )?[Cc]annot Block$'), lambda line, m: bool(re.search(r'\bBlock chance\b|chance to Block|maximum Block', line))),
    (re.compile(r'^(?:You )?[Cc]annot have Energy Shield$'), lambda line, m: bool(re.search(r'(?:to|increased|more) maximum Energy Shield$|Energy Shield Recharge', line))),
    (re.compile(r'^You have no (?:Elemental Resistances|(Fire|Cold|Lightning|Chaos) Resistance)$'), lambda line, m: bool(re.match(rf'^[+-]\S+ to (?:{m.group(1)}|(?!)) Resistance$' if m.group(1) else r'^[+-]\S+ to (?:all Elemental|(?:Fire|Cold|Lightning)(?: and (?:Fire|Cold|Lightning))?) Resistances?$', line))),
    (re.compile(r'^Converts all Evasion Rating to Armour$'), lambda line, m: bool(re.search(r'Deflection Rating equal to[^.]*Evasion', line))),
    (re.compile(r'^Convert 100% of maximum Energy Shield to '), lambda line, m: bool(re.search(r'Energy Shield Recharge|\bRegenerate[^.]*Energy Shield|Leech[^.]*Energy Shield', line))),
)


def ban(line):
    """Satır başka satırları tümden boşa çıkaran bir yasak mı."""
    return any(law.search(line) for law, _ in _BANS)


@functools.lru_cache(maxsize=40000)
def stops(law, line):
    """law kuralı varken bu satır hiçbir şey yapmaz mı. Kesin olmayan hiçbir durumda True dönmez."""
    return law != line and not drawback(line) and any(m and test(line, m) for pattern, test in _BANS for m in [pattern.search(law)])


# Skill'i tümden kapatan kurallar: (kural, neden anahtarı, skill'e uyar mı). s: Index kaydı; worn: skill'i takılı bir eşya mı veriyor. Ad yoktur, yalnız verideki tür ve bedel.
_SHUTS = (
    (re.compile(r'^You have no Spirit$'), 'spirit', lambda s, worn: bool(s.get('spirit'))),
    (re.compile(r'^(?:You )?[Cc]annot use Skills granted by Equipment$'), 'granted', lambda s, worn: worn),
    (re.compile(r'^(?:You )?[Cc]annot use Projectile Attacks$'), 'type', lambda s, worn: s['type'] == 'Attack' and 'Projectile' in s['tags']),
    (re.compile(r'^(?:You )?[Cc]annot load(?: or fire)? Ammunition$'), 'ammo', lambda s, worn: 'Ammunition' in s['tags']),
    (re.compile(r'^(?:You )?[Cc]annot use Warcries$'), 'type', lambda s, worn: 'Warcry' in (s['type'], *s['tags'])),
    (re.compile(r'^(?:You )?[Cc]annot use Shield Skills$'), 'type', lambda s, worn: 'Shield' in (s.get('weapon') or '') or 'Shield' in s['tags']),
)


def shuts(law, skill, worn=False):
    """law kuralı varken bu skill hiç kullanılamaz mı: 'spirit' | 'granted' | 'type' | ''. Başka birinin (minion, totem) kullandığı skill senin yasağına girmez; onu çağıranla birlikte kapanır."""
    return next((why for pattern, why, test in _SHUTS if pattern.search(law) and test(skill, worn)), '') if not skill.get('host') else ''


@functools.lru_cache(maxsize=20000)
def shutter(line):
    """Satır bir skill'i kapatabilecek türden mi."""
    return any(pattern.search(line) for pattern, _, _ in _SHUTS)


# ---------- kısıtlamalar ----------
# Bir şeyi yasaklayan satırların sınıfı: (kalıp, alan, kapsam). Eşya, taban, pasif, Ascendancy ve Keystone satırları aynı tablodan okunur; ad yoktur.
# alan: skill | damage | base | ailment | crit | critbonus | leech | charge | resource | recovery | defence | curse | flask | equip | rarity | move
# kapsam: char (karakterin tamamı) | set (yalnız o silahın takılı olduğu silah seti) | weapon (yalnız o silahla yapılan vuruş)
_KIND = r'(?:Physical|Fire|Cold|Lightning|Chaos|Elemental)'
_LIMITS = tuple((re.compile(p), area, scope) for p, area, scope in (
    (r'^(?:You )?[Cc]annot load(?: or fire)? Ammunition$', 'skill', 'set'),
    (r'^(?:You )?[Cc]annot use (?:Projectile Attacks|Warcries|Shield Skills|Skills granted by Equipment)$', 'skill', 'set'),
    (rf'^(?:You |Supported (?:Skills|Attacks|Spells) )?(?:[Dd]eal no|[Cc]annot deal) (?P<what>(?:Non-)?{_KIND}) Damage$', 'damage', 'set'),
    (r'^(?:You )?[Dd]eal no Damage over Time$', 'damage', 'char'),
    (rf'^No (?P<what>{_KIND}) Damage$', 'base', 'weapon'),
    (r'^(?:You )?[Cc]annot (?:inflict|cause) (?P<what>(?:Elemental |Damaging )?Ailments|(?:(?:Freeze|Chill|Shock|Ignite|Electrocution|Bleeding|Poison|Pin|Heavy Stun)(?:, | or | and )?)+)$', 'ailment', 'char'),
    (r'^(?:You )?[Cc]annot (?P<what>Freeze|Chill|Shock|Ignite|Electrocute|Poison|Immobilise)(?: [Ee]nemies)?$', 'ailment', 'char'),
    (r'^(?:You |Your Hits )?(?:[Nn]ever|[Cc]annot) deal Critical(?:ly)? Hits?$|^(?:Your )?Hits cannot be Critical Hits$', 'crit', 'char'),
    (r'^(?:You|Your Hits) have no Critical Damage Bonus$', 'critbonus', 'char'),
    (r'^Hits with this Weapon have no Critical Damage Bonus$', 'critbonus', 'weapon'),
    (r'^(?:You )?[Cc]annot Leech(?: (?P<what>Life|Mana))?$', 'leech', 'char'),
    (r'^(?:You )?[Cc]annot gain (?:(?P<what>Power|Frenzy|Endurance) )?Charges$', 'charge', 'char'),
    (r'^You have no (?P<what>Spirit|Mana)$', 'resource', 'char'),
    (r'^(?:You )?[Cc]annot have (?P<what>Energy Shield)$', 'resource', 'char'),
    (r'^[Cc]annot gain (?P<what>Spirit) from Equipment$', 'resource', 'char'),
    (r'^Has [Nn]o (?P<what>Spirit)$', 'own', 'weapon'),
    (r'^You have no (?P<what>Life|Mana) Regeneration$|^No inherent (?P<what2>Mana) Regeneration$', 'recovery', 'char'),
    (r'^(?:You )?[Cc]annot (?:Recover|Regenerate) (?P<what>Life|Mana|Energy Shield)\b|^You cannot Recover (?P<what2>Energy Shield)\b', 'recovery', 'char'),
    (r'^(?P<what>Life|Mana) Recovery other than \w+ cannot Recover', 'recovery', 'char'),
    (r'^(?:Your )?(?P<what>Energy Shield) (?:does not|cannot) Recharge$', 'recovery', 'char'),
    (r'^(?:You )?[Cc]annot (?P<what>Block)$', 'defence', 'char'),
    (r'^(?:You )?[Cc]annot (?P<what>Evade)(?: Enemy Attacks)?$', 'defence', 'char'),
    (r'^You have no (?P<what>Elemental Resistances|(?:Fire|Cold|Lightning|Chaos) Resistance)$', 'defence', 'char'),
    (r'^(?P<what>(?:Fire|Cold|Lightning|Chaos) Resistance) is zero$', 'defence', 'char'),
    (r'^Maximum Life is 1$', 'resource', 'char'),
    (r'^Magnitudes of Curses you inflict are zero$', 'curse', 'char'),
    (r'^(?:You )?[Cc]annot use (?:Life |Mana )?(?P<what>Flask|Charm)s$|^(?P<what2>Charm|Flask)s cannot be Used$', 'flask', 'char'),
    (r"^Can(?:'t|not) use (?P<what>Body Armour|other Rings|Helmets?|Gloves|Boots)$|^Can only use a Normal (?P<what2>Body Armour)$", 'equip', 'char'),
    (r'^(?:You )?[Cc]annot Sprint$', 'move', 'char'),
    (r'^You cannot increase the Rarity of Items found$', 'rarity', 'char'),
))
# Kısıtlayan bir söz taşıyıp seni kısıtlamayan satırlar: sana yapılamayan etkiler, düşmana konan yasaklar, eşyanın kendi soketi, bedelsiz kullanım.
_HARMLESS = re.compile(r"cannot be (?:Blinded|Chilled|Frozen|Shocked|Ignited|Electrocuted|Poisoned|Knocked|Light|Heavy|Critically|inflicted|killed|damaged|Broken|Rerolled|Converted|Used|Instant|applied|modified)|\bcannot die\b"
                       r"|^(?:Enem|Targets|Minions?|Shades|Totems?|Strikes|Curses|Offerings|Pinned|Withered|Exposure|Corrupted|Undead|Damag|Deflected|Dodge|Your (?:Totems|Aura|Hits cannot be Evaded))|no (?:Charges|charge|Activation|Attribute|Accuracy Penalty|Movement|Extra Damage|more than)"
                       r"|Inherent loss|Socket|Requirements|while you have no|if you have no|if no |if you haven't", re.I)
_BARRING = re.compile(r"^(?:You |Your \w+ )?(?:[Cc]annot|[Cc]an't|[Cc]an only|[Hh]ave no|[Dd]eal no|[Nn]ever|[Hh]as [Nn]o|No)\b|\bcannot\b|\bhave no\b|\b(?:is|are) zero\b|does not (?:Recharge|affect)|\bdo not (?:apply|recover)\b")


@functools.lru_cache(maxsize=20000)
def limit(line):
    """Satır seni ya da bir parçanı kısıtlıyor mu: {'area', 'scope', 'what', 'line'} ya da None. Kısıtladığı belli ama sınıfını tanımadığımız satır area 'open' döner: etkisi yok sayılmaz."""
    for pattern, area, scope in _LIMITS:
        m = pattern.search(line)
        if m:
            named = m.groupdict()
            return {'area': area, 'scope': scope, 'what': named.get('what') or named.get('what2') or '', 'line': line}
    return {'area': 'open', 'scope': 'char', 'what': '', 'line': line} if _BARRING.search(line) and not _HARMLESS.search(line) and not line.startswith('Grants Skill') else None


_ALL = ('Physical', 'Fire', 'Cold', 'Lightning', 'Chaos')


def denied(lines):
    """Bu satırlar varken hiç verilemeyen hasar türleri ("Deal no Elemental Damage", "Deal no Non-Fire Damage")."""
    out = set()
    for line in lines:
        got = limit(line)
        if got and got['area'] == 'damage' and got['what']:
            word = got['what'].removeprefix('Non-')
            named = {'Fire', 'Cold', 'Lightning'} if word == 'Elemental' else {word}
            out |= set(_ALL) - named if got['what'].startswith('Non-') else named
    return out


_GROUPS = {'Elemental Ailments': ('freeze', 'chill', 'shock', 'ignite', 'electrocute'), 'Damaging Ailments': ('ignite', 'bleed', 'poison'), 'Ailments': ('freeze', 'chill', 'shock', 'ignite', 'electrocute', 'bleed', 'poison'), 'Immobilise': ('freeze', 'electrocute', 'pin', 'heavy_stun')}
_STEMS = (('Freeze', 'freeze'), ('Chill', 'chill'), ('Shock', 'shock'), ('Ignite', 'ignite'), ('Electrocut', 'electrocute'), ('Bleed', 'bleed'), ('Poison', 'poison'), ('Pin', 'pin'), ('Heavy Stun', 'heavy_stun'))


@functools.lru_cache(maxsize=20000)
def withheld(line):
    """Bu satır varken senin veremediğin durumlar: {'freeze', ...}. Oyunda "Immobilise" = Freeze, Electrocute, Pin ve Heavy Stun."""
    got = limit(line)
    if not got or got['area'] != 'ailment':
        return frozenset()
    return frozenset(_GROUPS.get(got['what']) or (event for word, event in _STEMS if word in got['what']))


_MUTE = re.compile(r'^Supported (?:Skills|Attacks|Spells) (cannot|deal no) (?:themselves )?(.+?)(?: themselves)?\.?$')

@functools.lru_cache(maxsize=20000)
def muted(line):
    """Support'un takılı olduğu skill'e koyduğu hasar türü ya da Ailment yasağı, eşya satırıyla aynı kalıpta ("Cannot inflict Freeze"); yasak yoksa ''."""
    found = _MUTE.match(line)
    if not found:
        return ''
    plain = re.sub(r'^build up (.+)$', r'cause \1', re.sub(r' [Bb]uild-?up$', '', found.group(2)))
    plain = f'{"Cannot" if found.group(1) == "cannot" else "Deal no"} {plain}'
    return plain if withheld(plain) or denied([plain]) else ''


# ---------- satırın amacı ----------
# Tek satırın hangi işe ait olduğu (Build Çözümleyici: eşya, pasif ve support açıklaması). Sıra önemlidir: ilk uyan geçerlidir. Build'e uyup uymadığı ayrı sorudur (unmet / fits).
AIMS = [(key, re.compile(p)) for key, p in (
    ('grant', r'^Grants Skill'), ('trigger', r'\bTriggers?\b|\btriggers\b|\bTriggered\b'), ('thorns', r'Thorns'),
    ('minion', r'\bMinions?\b|\bCompanions?\b|\bSpectres?\b'), ('totem', r'\bTotems?\b'),
    ('penetration', r'Penetrat|Exposure|Enem\w+[^.]*Resist|ignore[^.]*Resist|Break[^.]*Armour|Armour Break'),
    ('convert', r'(?:Converted|Convert) |[Dd]amage (?:from Hits )?(?:also )?Contributes to'), ('gain', r'as [Ee]xtra|Damage[^.]*equal to [^.]*maximum'),
    ('level', r'to Level of|Skill Gem|Limit\b.*Skill'), ('crit', r'Critical (?!Hits? against you)(?!.*against you)'),
    ('ailment', r'Poison|Bleed|Ignit|Flammab|Freez|Chill|Shock|Electrocut|Ailment|Magnitude|Wither|Impal|Daze|Stun Buildup|Heavy Stun|\bPin'),
    ('stun', r'Stun Threshold|Stun(?:ned)?\b'), ('speed', r'(?:Attack|Cast|Skill|Reload|Projectile|Warcry) [Ss]peed|Cooldown'),
    ('added', r'^Adds? .*[Dd]amage|[Aa]dded .*Damage'), ('taken', r'[Dd]amage taken|Damage is taken|taken from Mana|taken as|Critical Hits? against you|less Damage|against you'),
    ('maxres', r'[Mm]aximum (?:Fire |Cold |Lightning |Chaos |all |Elemental )*(?:Elemental )?Resist'), ('resist', r'Resistances?\b'),
    ('damage', r'Damage\b'), ('area', r'Area of Effect|\bradius\b|additional (?:Arrow|Projectile)|Chain|Pierce|Fork|additional Target'),
    ('block', r'\bBlock'), ('deflect', r'Deflect'), ('attribute', r'(?:to|increased|reduced) (?:Strength|Dexterity|Intelligence|all Attributes|Attributes)|to Strength|Attribute'),
    ('spirit', r'\bSpirit\b'), ('charge', r'(?:Power|Frenzy|Endurance) Charge|\bRage\b|Glory|Infusion|Combo\b'),
    ('es', r'Energy Shield'), ('evasion', r'Evasion|Evade'), ('armour', r'Armour'), ('ward', r'Runic Ward'),
    ('flask', r'Flask|Charm'), ('mana', r'\bMana\b|\bCosts?\b'), ('life', r'\bLife\b|Recoup|Leech'),
    ('move', r'Movement Speed|Dodge Roll|Sprint|Phasing|Slow'), ('duration', r'Duration'), ('find', r'Rarity|Gold|Experience|Light Radius|Items found|Quantity'),
    ('accuracy', r'Accuracy'), ('need', r'Requirement'),
)]
DAMAGING = {'penetration', 'convert', 'gain', 'level', 'crit', 'ailment', 'speed', 'added', 'damage', 'area', 'accuracy'}
GUARDING = {'maxres', 'resist', 'block', 'deflect', 'es', 'evasion', 'armour', 'ward', 'stun', 'taken'}
POOLING = {'mana', 'life', 'spirit', 'charge', 'flask'}

# ---------- support satırının etkisi ----------
# Beş sınıf: 'damage' skill'in verdiği hasarı doğrudan büyütür; 'ailment' durum etkisini / buildup'ı; 'resource' kaynak; 'defence' savunma; 'utility' yardımcı (hız, alan, ek etki...).
# '' bedel ya da sınıflanamayan satır. Koşul ("against Ignited enemies") sınıfı değiştirmez: satırın büyüttüğü şeye bakılır.
EFFECTS = ('damage', 'ailment', 'resource', 'defence', 'utility')
_STATE = r'(?:Ailment|Ignite|Bleed(?:ing)?|Poison|Burning|Freeze|Shock|Chill|Electrocut\w*|Stun)'
_RAISES = re.compile(r'\b(?:more|increased) (?!Armour|Thorns)(?:[\w-]+ ){0,4}damage\b|\bof (?:[\w-]+ )?damage as\b|\badded (?:\w+ )?damage|to level of supported|penetrates?\b|critical (?:hit chance|damage bonus)', re.I)
_STATEFUL = re.compile(rf'(?:more|increased) (?:\w+ )?{_STATE} Damage|Magnitude|(?<!have Stun )Buildup|Contributes to', re.I)
_TAKEN = re.compile(r'\btakes? \(?[\d.-]+\)?% (less|reduced|more|increased) (?:[\w-]+ )*damage|\b(more|increased) (?:[\w-]+ )*damage taken', re.I)
_WEAKER = re.compile(r'\bcannot\b|^No |\b(?:less|reduced) (?:[\w-]+ ){0,3}(?:damage|speed|area|duration|magnitude|chance|buildup|recovery|frequency)\b', re.I)
_FIXED = re.compile(r'\b(?:radius|duration|length|range) is\b|^Maximum .* is\b|^Limit\b|^\d+ maximum\b', re.I)        # etkinin kendi ölçüsü: güçlendirme değil
_MAKES = re.compile(r'\b(?:gains?|generates?|grants?)\b (?:\S+ ){0,7}?(?:charges?|rage|glory|combo|infusions?)\b|\b(?:recovers?|recovered|recoup|regenerates?|leech)\b.*\b(?:mana|life|energy shield)\b|(?:life|mana) recovered|(?:mana|life|energy shield) regeneration rate|recovery from \w+ flasks|\bless cost\b|mana cost efficiency|insufficient mana', re.I)


@functools.lru_cache(maxsize=20000)
def effect(line):
    """Support satırının sınıfı (EFFECTS) ya da ''."""
    taken = _TAKEN.search(line)
    if taken:                                                    # düşman daha çok alırsa yardımcı etki, senin tarafın az alırsa savunma, çok alırsa bedel
        if re.search(r'\b(?:Enem(?:y|ies)|Targets?)\b', line):
            return 'utility'
        return 'defence' if (taken.group(1) or '').lower() in ('less', 'reduced') else ''
    if re.search(r'\bon you\b|\b(?:Stun|Ailment) Threshold|\bGuard\b', line) and not re.search(r'\benem', line, re.I) or re.search(r'\bgain (?:\S+ )?Guard\b', line, re.I):
        return 'defence'
    if _FIXED.search(line):
        return ''
    if re.search(r'\bThorns\b', line):
        return 'utility'
    if _RAISES.search(line) and not _STATEFUL.search(line):
        return 'damage'
    if _MAKES.search(line) and not re.search(r'\breduced Life regeneration', line, re.I):
        return 'resource'
    if drawback(line) or _WEAKER.search(line):
        return ''
    if re.search(r'\bspeed\b|cooldown (?:recovery|uses)', line, re.I):
        return 'utility'
    aim = next((key for key, pattern in AIMS if key not in ('minion', 'totem') and pattern.search(line)), '')
    if _STATEFUL.search(line) or aim == 'ailment':
        return 'utility' if re.search(r'\bCurses?\b', line) and not re.search(_STATE, line) else 'ailment'
    if re.search(r'maximum Life\b', line) and re.search(r'\bmore maximum Life', line):
        return 'defence'
    if aim in POOLING:                                           # kaynağı yalnız harcıyor ya da istiyor: üretim değildir
        return ''
    return 'defence' if aim in GUARDING and not re.search(r'inflict|[Tt]argets?|Evaded|Broken|\bSeal\b|\bCosts?\b', line) else 'utility' if aim else ''


@functools.lru_cache(maxsize=40000)
def purpose(line):
    """Satırın işi: AIMS anahtarı ya da '' (okunamadı). Leech / regen gibi geri kazanım satırları hasar türünü ansa da kaynak sayılır."""
    back = next((p for p in ('Mana', 'Life') if sustain(line, p)), '')
    if back and not re.match(r'^Grants|.*\bTrigger', line):
        return back.lower()
    turn = converts(line)
    if turn and turn['kind'] not in ('', 'damage') and turn['to'] and not OTHERS.match(line):
        return turn['to']
    return next((key for key, pattern in AIMS if pattern.search(line)), '')


# ---------- nitelik: verilen ve istenen ----------
_ATTR = '(?:Strength|Dexterity|Intelligence)'
_BONUS = re.compile(rf'^([+-])(?:\((-?[\d.]+)-(-?[\d.]+)\)|([\d.]+)) to (all Attributes|{_ATTR}(?:(?:,| and|, and) {_ATTR})*)$')
_DEMAND = re.compile(rf'^(?:(?P<pct>[\d.]+|\([\d.]+-[\d.]+\))% (?P<way>increased|reduced) (?P<all>Attribute|{_ATTR}) Requirements?|(?P<flat>[+-]\d+) (?P<one>{_ATTR}) Requirement)$')
_ATTRS = {'str': 'Strength', 'dex': 'Dexterity', 'int': 'Intelligence'}


def attributes(lines):
    """Satırların karaktere verdiği nitelik: {'str','dex','int', 'about'}. about: aralıklı değer (ortası alınır) ya da yüzde artış var, sonuç yaklaşıktır."""
    out = {'str': 0, 'dex': 0, 'int': 0, 'about': False}
    for line in lines:
        got = _BONUS.match(line)
        if got:
            sign, low, high, plain, names = got.groups()
            amount = (float(low) + float(high)) / 2 if low else float(plain)
            out['about'] = out['about'] or bool(low)
            for key, word in _ATTRS.items():
                if names == 'all Attributes' or word in names:
                    out[key] += amount if sign == '+' else -amount
        elif re.search(rf'% increased (?:{_ATTR}|Attributes)$', line):
            out['about'] = True
    return out


def required(req, lines):
    """Tabanın şartından eşyanın gerçek şartı: "Has no Attribute Requirements", "50% increased Strength Requirement", "+150 Strength Requirement" yalnız bu eşyaya işler."""
    if 'Has no Attribute Requirements' in lines:
        return {'level': req.get('level', 0)}
    out = dict(req)
    for flat in (False, True):                                # önce yüzde, sonra düz sayı
        for line in lines:
            got = _DEMAND.match(line)
            if not got or bool(got['flat']) != flat:
                continue
            for key, word in _ATTRS.items():
                if flat and got['one'] == word:
                    out[key] = max(0, out.get(key, 0) + int(got['flat']))
                elif not flat and got['all'] in ('Attribute', word) and out.get(key):
                    ends = [float(x) for x in re.findall(r'[\d.]+', got['pct'])]
                    out[key] = int(out[key] * (1 + (1 if got['way'] == 'increased' else -1) * sum(ends) / len(ends) / 100))
    return out


# ---------- satırın hedefi ----------
_STATUS = r'(?:Chill|Fr(?:ozen|eeze)|Shock|Ignit|Electrocut|Poison|Bleed|(?:Light |Heavy )?Stun|Pin|Curs|Maim|Blind|Daze|Hinder|Slow|Critically|Knocked)'
_IMMUNE = re.compile(rf'^(?:You )?[Cc]annot be {_STATUS}|^(?:You are )?[Ii]mmun\w* to|\bcannot be inflicted on you\b|^(?:You are )?[Uu]naffected by|\b(?:you|You) cannot be {_STATUS}')
_FOES = re.compile(r"\b[Ee]nem(?:y|ies)\b|\b[Tt]argets?\b|\b[Mm]onsters?\b")
_THRESHOLD = re.compile(r'\b(?:Stun|Freeze|Ailment|Electrocute|Pin|Poison|Ignite|Shock|Chill) Threshold\b')


def target(line):
    """(kime, ne): satır kimi değiştiriyor. kime: player / enemy / minion / totem / ally / projectile / around / weapon / skill.
    ne: immune (bağışıklık) · guard (senin savunman) · buildup (düşmanda birikme) · against (düşmanın durumuna bağlı çarpan) · inflict (düşmana verilen etki) · ''. Savunma satırı hiçbir zaman hücum mekaniği sayılmaz."""
    if OTHERS.match(line) or re.search(r'\bMinions? (?:deal|have|gain)\b', line):
        return ('totem' if 'Totem' in line else 'minion' if re.search(r'Minion|Companion|Reviving', line) else 'ally'), ''
    foes = bool(re.match(r'(?:Nearby )?Enem', line))
    if not foes and _IMMUNE.search(line):
        return 'player', 'immune'
    if not foes and (TO_YOU.search(line) or _THRESHOLD.search(line) or _AWAY.search(line) and not re.search(r'\b[Ee]nem\w+ (?:take|you)', line)):
        return 'player', 'guard'
    if re.search(r'\bBuildup\b', line):
        return 'enemy', 'buildup'
    if re.search(r'\b(?:[Nn]earby|[Ss]urrounding|other) [Ee]nem', line):
        return 'around', 'inflict'
    if re.search(rf'\b(?:against|to) (?:\S+ ){{0,4}}?(?:[Ee]nem|[Tt]argets?|[Mm]onsters?)', line) and re.search(r'\b(?:Damage|Critical|Penetrat|damage)', line):
        return 'skill', 'against'
    if re.match(r'(?:Attack |Bow |Spell )?(?:Projectiles?|Arrows?|Bolts?)\b', line):
        return 'projectile', ''
    if foes or re.search(r'\b[Ii]nflict|\bPenetrat|\bExposure\b|\bCurse', line) or _FOES.search(line) and re.search(r'\b(?:Freez|Shock|Ignit|Chill|Electrocut|Pin|Stun|Maim|Blind|Daz)', line):
        return 'enemy', 'inflict'
    if re.search(r'\bwith this Weapon\b|\bwith this Bow\b', line):
        return 'weapon', ''
    return ('skill', '') if re.match(r'Supported |Skills?\b', line) else ('player', 'guard' if GUARD.search(line) and not re.search(r'Damage', line) else '')


# ---------- skill nasıl kullanılıyor ----------
def kinds(gem, source, charges=()):
    """Skill'in bütün kullanım türleri: [(anahtar, ayrıntı)]. Bir skill birden çok türde olabilir; ad ya da tek bir etiketle karar verilmez.
    Elle kullanım ile o kullanımın doğurduğu ikincil hasar ('secondary') ayrı yazılır; kaynak harcaması, isteğe bağlı kaynak ve cooldown atlatma da birbirine karışmaz (demand)."""
    how, out = use(gem), []
    first = set(gem['effects'][0].get('kinds') or ())
    if source.get('host') or how == 'triggered':
        out.append(('triggered', ''))
    elif how == 'persistent':
        out.append(('persistent', ''))
    else:
        kind = source.get('type') if 'Hit' in first or len(gem['effects']) == 1 and how == 'used' else ''
        out.append(({'Attack': 'attack', 'Spell': 'spell'}.get(kind, 'manual'), ''))
    if 'Channelling' in gem['tags']:
        out.append(('channel', ''))
    if source.get('cooldown'):
        out.append(('cooldown', f'{source["cooldown"]:g}'))
    for f in source.get('facts') or ():
        if f['rel'] == 'consumes' and f['event'] in charges:
            key = {'required': 'charge', 'spend': 'charge', 'bypass': 'bypass', 'optional': 'extra'}.get(f.get('role'))
            if key and (key, f['event']) not in out:
                out.append((key, f['event']))
    if source.get('via') or source.get('by'):
        out.append(('granted', ''))
    names = list(dict.fromkeys(e['name'] for e in gem['effects'][1:] if {'Hit', 'Triggered'} <= set(e.get('kinds') or ()) and not e['name'].startswith('Support')))
    if names and how != 'triggered':
        out.append(('secondary', ', '.join(names)))
    return out


# ---------- birden çok kullanma yolu ----------
_EITHER = re.compile(r',? or (?=(?:gain|cast|use|consume|sacrifice|target|spend|expend|activate)\b)', re.I)
_WAY = (('corpse', re.compile(r'\bCorpses?\b')), ('life', re.compile(r'\byour own life\b|\bat the cost of [^.]*\blife\b|\bof (?:your )?maximum Life\b', re.I)), ('mana', re.compile(r'\bat the cost of [^.]*\bmana\b', re.I)),
        ('charge', re.compile(r'\b(?:Power|Frenzy|Endurance) Charges?\b')), ('infusion', re.compile(r'\bInfusions?\b')))


def ways(lines):
    """Aynı skill'in birbirinin yerine geçen kullanma yolları (VEYA): [{'text', 'needs', 'random', 'pct', 'pool', 'line'}]; tek yolluysa []. Bir yol kapalıyken öbürü yeter."""
    for line in lines:
        for sentence in sentences(line):
            rows = []
            for part in _EITHER.split(sentence):
                needs = [k for k, p in _WAY if p.search(part)]
                rows.append({'text': part.strip(' .'), 'needs': needs, 'rare': 'Rare Monster' in part, 'random': bool(re.search(r'\brandom\b', part)), 'pct': None, 'pool': '', 'line': ''})
            if len(rows) < 2 or not all(r['needs'] for r in rows) or len({tuple(r['needs']) for r in rows}) < 2:
                continue
            for r in rows:
                for said in lines:
                    m = re.search(r'\bremoves (\d+)% of maximum (Life|Mana)\b', said)
                    if m and m.group(2).lower() in r['needs']:
                        r.update(pct=int(m.group(1)), pool=m.group(2), line=said)
            return rows
    return []


def enhanced(text):
    """"Consuming Freeze enhances the explosion." -> 'Freeze': durum tüketilince parçanın güçlü hali onun YERİNE çıkar."""
    m = re.search(r'\bConsuming (\w+) enhances the \w+', text)
    return m.group(1) if m else ''


def opened(text, label):
    """Çok parçalı bir skill'in adı `label` olan parçası neyle çıkar: (tür, ad, başka yolu var mı) ya da None. Yalnız metnin açıkça söylediği; parça adı metinle doğrulanır."""
    m = re.match(r'(\w+)-(Infused|Charged|Enhanced)$', label)
    if m and m.group(2) == 'Infused' and re.search(rf'\b{m.group(1)} Infusion', text):
        return 'spend', f'{m.group(1)} Infusion', False
    if m and m.group(2) == 'Charged' and re.search(rf'\b(?:Consum\w+|[Ee]xpending) (?:an?|your|all) {m.group(1)} Charges?\b', text):
        return 'spend', f'{m.group(1)} Charge', False
    if m and m.group(2) == 'Enhanced' and re.search(rf'from (?:\w+ or )?{m.group(1)}(?: or \w+)? Stances?\b', text):
        return 'stance', f'{m.group(1)} Stance', bool(re.search(rf'\b{m.group(1)}-Enhanced\b', text))
    m = re.match(r'Vs (Frozen|Shocked|Ignited)$', label)
    if m and re.search(rf'\b{m.group(1)}\b', text):
        return 'state', m.group(1), False
    word = (label.split() or [''])[-1].lower()                          # "Icy Blast" -> blast
    for said in re.split(r'(?<=\.)\s+', text):
        if len(word) < 5 or not re.search(rf'\b{word}\b|\b{word[:-3]}(?:des?|ding)\b' if word == 'explosion' else rf'\b{word}\b', said, re.I):
            continue
        if re.search(rf'\b[Aa]t maximum [Ss]tages\b.*\bwill\b.*\b{word}\b', said, re.I):
            return 'stages', '', False
        states = set(re.findall(r'\b(Parried|Frozen|Shocked|Ignited)\b', said))
        if len(states) == 1 and re.search(r'\bConsum', said) and re.search(r'\bHit|\btarget\b', said):
            return 'state', states.pop(), bool(re.search(r'\bCharge to (?:use|cause)\b', text))
    return None


# ---------- dövüş koşulları ----------
_WORDS_ON = '|'.join(sorted(ON_ENEMY, key=len, reverse=True))
_ON_FOES = re.compile(rf"\s*\b(?:against|to|with|of) (?:[Ee]nem(?:y|ies) that are |targets that are )?((?:{_WORDS_ON})(?:(?:, or |, | or | and )(?:{_WORDS_ON}))*)(?: (?:[Ee]nem(?:y|ies)|[Tt]argets?|[Mm]onsters?))")
_FOE = r'(?:[Ee]nem(?:y|ies)|[Tt]argets?|[Mm]onsters?)'
FIGHT = [(key, re.compile(p), counted) for key, p, counted in (
    ('exposure', rf'\s*\b(?:against|to) {_FOE} (?:affected by|with|that have) (?:\w+ )?Exposure', False),
    ('curse', rf'\s*\b(?:against|to) (?:Cursed {_FOE}|{_FOE} (?:affected by|with) (?:an? |your )?(?:Curses?|Marks?))', False),
    ('strong', rf'\s*\b(?:against|to) (?:Rare (?:or|and) Unique|Unique (?:or|and) Rare) {_FOE}', False),
    ('unique', rf'\s*\b(?:against|to) Unique {_FOE}', False),
    ('full', r"\s*\b(?:while|when|if)(?: you(?: are|'re))? on Full Life", False),
    ('low', r"\s*\b(?:while|when|if)(?: you(?: are|'re))? on Low Life", False),
    ('dying', rf'\s*\b(?:against|to) {_FOE} (?:that are )?on Low Life', False),
    ('fresh', rf'\s*\b(?:against|to) {_FOE} (?:that are )?on Full Life', False),
    ('inside', rf'\s*\b(?:against|to) {_FOE} in your Presence', False),
    ('alone', r'\s*\b(?:if|while) (?:there are )?no [Ee]nem\w+ (?:are )?in your Presence', False),
    ('near', r'\s*\b(?:if|while|when) (?:there is )?(?:an|another|at least one) [Ee]nem\w+ (?:is )?(?:nearby|within [\d.]+ metres(?: of you)?)', False),
    ('perfect', r'\s*\b(?:when released )?with Perfect Timing\b(?! window)|\s*\b(?:when|if) Perfectly Timed', False),
    ('pierced', r"\s*\bfor each time (?:they have|it has|they've) Pierced", True),
    ('pierced', r"\s*\bif they(?: have|'ve) Pierced an [Ee]nemy", False),
    ('frenzy', r'\s*\b(?:per|for each) Frenzy Charge\b(?! [Cc]onsumed)', True),
    ('power', r'\s*\b(?:per|for each) Power Charge\b(?! [Cc]onsumed)', True),
    ('endurance', r'\s*\b(?:per|for each) Endurance Charge\b(?! [Cc]onsumed)', True),
)]


def wanted(line):
    """Satırın tanıdığımız dövüş koşulları: {anahtar: sayılı mı}. Düşman durumlarında "Frozen or Chilled" ikisini de yazar; biri yeter."""
    out = {key: counted for key, p, counted in FIGHT if p.search(line)}
    m = _ON_FOES.search(line)
    if m:
        out.update({ON_ENEMY[w]: False for w in re.findall(_WORDS_ON, m.group(1))})
    return out


def suppose(line, held):
    """Kullanıcı bu koşulları açık saydığında satırın hali: (koşulsuz satır, kaç kat, [anahtar]) ya da None. held: {anahtar: sayı}. Kalan koşul varsa satır yine koşullu okunur."""
    plain, times, used = line, 1, []
    m = _ON_FOES.search(plain)
    if m:
        hit = [ON_ENEMY[w] for w in re.findall(_WORDS_ON, m.group(1)) if held.get(ON_ENEMY[w])]
        if hit:
            plain, used = plain[:m.start()] + plain[m.end():], [hit[0]]
    for key, p, counted in FIGHT:
        if held.get(key) and p.search(plain):
            plain = p.sub('', plain, count=1)
            times *= held[key] if counted else 1
            used.append(key)
    return (plain.strip(), times, used) if used else None


def returns(line):
    """Return için gereken delme sayısı (en az): "Return if they Pierced at least (2-4) times" -> (2, 4); koşulsuz Return -> (0, 0); Return satırı değilse None."""
    if not re.search(r'\b(?:Projectiles?|Arrows?)\b[^.]*\bReturn\b', line):
        return None
    m = re.search(r'Pierced at least \(?(\d+)(?:-(\d+)\))? times?', line)
    return (int(m.group(1)), int(m.group(2) or m.group(1))) if m else (1, 1) if 'Pierced' in line else (0, 0)
