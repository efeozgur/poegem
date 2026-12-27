"""Mekanik Keşfi'nin kural tablosu: olaylar ve oyun metninden onları tanıyan desenler (mechanics.py kullanır).

Hepsi METİN eşleşmesidir, oyunda doğrulanmaz. Yeni bir mekanik eklemek = EVENTS'e bir satır ve RULES'a desen.
Durum üretme/tüketme (freeze, shock, charge...) burada tekrar yazılmaz; synergy.py'nin sonuçları kullanılır.
"""
import re

# Grup anahtarları: web/mechanics.js rengi ve sırayı bunlardan alır.
CATEGORIES = {'attack': ('Saldırı olayları', 'Offence events'), 'defence': ('Savunma olayları', 'Defence events'),
              'movement': ('Hareket ve konum', 'Movement and position'), 'element': ('Elemental', 'Elemental'),
              'physical': ('Fiziksel ve diğer', 'Physical and other'), 'resource': ('Kaynaklar', 'Resources'),
              'damage': ('Hasar türleri', 'Damage types'), 'gear': ('Ekipman koşulları', 'Gear conditions')}

# anahtar: (kategori, Türkçe ad, İngilizce ad, arama sözcükleri). Sözcükler katlanmış (fold) sorguda sözcük başında aranır.
EVENTS = {
    'hit': ('attack', 'Vuruş (Hit)', 'Hit', 'vurunca|vurdugumda|on hit'),
    'crit': ('attack', 'Kritik vuruş', 'Critical Hit', 'kritik|critical|crit'),
    'kill': ('attack', 'Öldürme', 'Kill', 'oldur|olunce|on kill|kill'),
    'enemy_dies': ('attack', 'Düşmanın ölmesi', 'Enemy Death', 'dusman olunce|enemy dies'),
    'minion_hit': ('attack', 'Minion vuruşu', 'Minion Hit', 'minion vur|minion hit'),
    'ally_hit': ('attack', 'Müttefik vuruşu', 'Ally Hit', 'muttefik vur|ally hit'),
    'attack': ('attack', 'Saldırı', 'Attack', 'saldiri|attack'),
    'spell': ('attack', 'Büyü kullanma', 'Spell Cast', 'buyu|spell|cast'),
    'projectile': ('attack', 'Projectile vuruşu', 'Projectile Hit', 'projectile|mermi|ok at'),
    'melee': ('attack', 'Yakın dövüş vuruşu', 'Melee Hit', 'melee|yakin dovus'),
    'explosion': ('attack', 'Skill patlaması', 'Skill Explosion', 'patla|explo'),
    'kill_explosion': ('attack', 'Ölen düşmanın patlaması', 'Kill Explosion', 'patla|explo|olunce patla'),
    'corpse_explosion': ('attack', 'Ceset patlatma', 'Corpse Explosion', 'patla|explo|ceset|corpse'),
    'chain_explosion': ('attack', 'Zincirleme patlama', 'Chain Explosion', 'zincirleme|chain explosion|patla|explo'),
    'auto': ('attack', 'Kendi kendine tekrarlanan etki', 'Automatic Effect', 'otomatik|kendiliginden|automatic'),
    'presence_damage': ('attack', 'Presence içindekilere etki', 'Presence Damage', 'yakindaki|yakinimda|presence'),
    'killing_blow': ('attack', 'Killing Blow (öldüren Hit)', 'Killing Blow', 'killing blow|olduren vurus'),
    'trigger': ('attack', 'Kendiliğinden tetikleme', 'Trigger', 'tetik|otomatik|trigger|automatic|zero button'),
    'hit_taken': ('defence', 'Hit alma', 'Being Hit', 'hit aldi|when hit'),
    'self_hit': ('defence', 'Kendine Hit', 'Self Hit', 'kendime|kendine|kendim|self hit|self damage'),
    'self_damage': ('defence', 'Kendi verdiğin hasarı alma', 'Self-inflicted Damage', 'kendime|kendine|kendim|self damage'),
    'damage_taken': ('defence', 'Hasar alma', 'Taking Damage', 'hasar aldi|taking damage'),
    'enemy_hit': ('defence', 'Düşmandan Hit alma', 'Hit by an Enemy', 'dusman vur|hit by an enemy'),
    'block': ('defence', 'Block', 'Block', 'blok|block'),
    'evade': ('defence', 'Evade', 'Evade', 'kacin|evade|evasion'),
    'deflect': ('defence', 'Deflect', 'Deflect', 'deflect'),
    'stun': ('defence', 'Stun', 'Stun', 'sersem|stun'),
    'heavy_stun': ('defence', 'Heavy Stun', 'Heavy Stun', 'heavy stun|agir sersem'),
    'dodge': ('defence', 'Dodge Roll', 'Dodge Roll', 'dodge|yuvarlan'),
    'moving': ('movement', 'Hareket ederken', 'While Moving', 'yuru|hareket ederken|moving'),
    'stationary': ('movement', 'Dururken', 'While Stationary', 'dururken|sabit dur|stationary'),
    'sprinting': ('movement', 'Sprint sırasında', 'While Sprinting', 'sprint|kosarken|kosu'),
    'presence': ('movement', 'Presence içinde', 'In Presence', 'presence|yaklas|yakinimda'),
    'freeze': ('element', 'Freeze', 'Freeze', 'freeze|dondur|donmus|donma'),
    'chill': ('element', 'Chill', 'Chill', 'chill|usut'),
    'shatter': ('element', 'Shatter', 'Shatter', 'shatter|parcala'),
    'shock': ('element', 'Shock', 'Shock', 'shock|sokla|sok'),
    'electrocute': ('element', 'Electrocute', 'Electrocute', 'electrocute|elektrik carp'),
    'ignite': ('element', 'Ignite', 'Ignite', 'ignite|yakma|yanan|yaksin'),
    'exposure': ('element', 'Exposure', 'Exposure', 'exposure'),
    'ice_crystal': ('element', 'Ice Crystal', 'Ice Crystal', 'ice crystal|buz kristal|kristal'),
    'bleed': ('physical', 'Bleeding', 'Bleeding', 'bleed|kanama|kanat|kanayan'),
    'blood_loss': ('physical', 'Blood Loss', 'Blood Loss', 'blood loss|kan kayb'),
    'corrupted_blood': ('physical', 'Corrupted Blood', 'Corrupted Blood', 'corrupted blood'),
    'poison': ('physical', 'Poison', 'Poison', 'poison|zehir'),
    'impale': ('physical', 'Impale', 'Impale', 'impale|kazik'),
    'armour_break': ('physical', 'Armour Break', 'Armour Break', 'armour break|zirh kir'),
    'pin': ('physical', 'Pin / Immobilise', 'Pin / Immobilise', 'pin|sabitle|immobil'),
    'culling': ('physical', 'Culling Strike', 'Culling Strike', 'culling'),
    'parried': ('physical', 'Parried', 'Parried', 'parried|parry'),
    'mark': ('physical', 'Mark', 'Mark', 'mark|isaret'),
    'curse': ('physical', 'Curse', 'Curse', 'curse|lanet'),
    'corpse': ('physical', 'Ceset (Corpse)', 'Corpse', 'corpse|ceset'),
    'detonate': ('physical', 'Patlatılabilir nesne', 'Detonatable object', 'detonat'),
    'mana_spent': ('resource', 'Harcanan Mana', 'Mana Spent', 'mana harca|mana spent|spend mana'),
    'life_spent': ('resource', 'Harcanan Life', 'Life Spent', 'life harca|can harca|life spent'),
    'max_mana': ('resource', 'Maksimum Mana', 'Maximum Mana', 'maksimum mana|max mana|maximum mana'),
    'energy_shield': ('resource', 'Energy Shield', 'Energy Shield', 'energy shield'),
    'spirit': ('resource', 'Spirit', 'Spirit', 'spirit'),
    'rage': ('resource', 'Rage', 'Rage', 'rage'),
    'power': ('resource', 'Power Charge', 'Power Charge', 'power charge'),
    'frenzy': ('resource', 'Frenzy Charge', 'Frenzy Charge', 'frenzy'),
    'endurance': ('resource', 'Endurance Charge', 'Endurance Charge', 'endurance'),
    'fire_infusion': ('resource', 'Fire Infusion', 'Fire Infusion', 'fire infusion'),
    'cold_infusion': ('resource', 'Cold Infusion', 'Cold Infusion', 'cold infusion'),
    'lightning_infusion': ('resource', 'Lightning Infusion', 'Lightning Infusion', 'lightning infusion'),
    'glory': ('resource', 'Glory', 'Glory', 'glory'),
    'flask': ('resource', 'Flask Charge', 'Flask Charges', 'flask'),
    'charm': ('resource', 'Charm Charge', 'Charm Charges', 'charm'),
    'energy': ('resource', 'Energy (Meta)', 'Energy (Meta)', 'meta'),
    'combo': ('resource', 'Combo', 'Combo', 'combo|kombo'),
    'dmg_physical': ('damage', 'Physical hasar', 'Physical damage', 'physical|fiziksel'),
    'dmg_fire': ('damage', 'Fire hasarı', 'Fire damage', 'fire|ates'),
    'dmg_cold': ('damage', 'Cold hasarı', 'Cold damage', 'cold|soguk'),
    'dmg_lightning': ('damage', 'Lightning hasarı', 'Lightning damage', 'lightning|yildirim'),
    'dmg_chaos': ('damage', 'Chaos hasarı', 'Chaos damage', 'chaos|kaos'),
    'dmg_elemental': ('damage', 'Elemental hasar', 'Elemental damage', 'elemental'),
    'two_hand_one': ('gear', 'İki elli silahı tek elde kullanma', 'Two-handed weapon in one hand', 'iki elli|tek elle|tek elde|two hand|dual wield'),
    'str_req': ('gear', 'Silahın Strength gereksinimi', 'Weapon Strength requirement', 'strength gerek|guc gerek|strength requirement'),
}
# Her yerde geçen olaylar: listede gösterilir ama zincir kurmaz (yoksa her şey her şeye bağlanır).
BROAD = {'hit', 'attack', 'spell', 'projectile', 'melee', 'trigger', 'dmg_physical', 'dmg_fire', 'dmg_cold', 'dmg_lightning', 'dmg_chaos', 'dmg_elemental'}
# Bir olayın üretilmesi şunu da sağlar: olay -> ((sağlanan, güven), ...). Tersi geçerli değil: Self Hit, "düşman vurunca" şartını
# karşılamaz. "Hasar alırsın" yazan satır Hit demek değildir; "Hit alınca" için oyunda doğrulanması gerekir ('verify').
IMPLIES = {'self_hit': (('hit_taken', 'rule'), ('damage_taken', 'rule')), 'enemy_hit': (('hit_taken', 'rule'), ('damage_taken', 'rule')),
           'self_damage': (('damage_taken', 'rule'), ('hit_taken', 'verify')), 'heavy_stun': (('stun', 'rule'),), 'kill': (('enemy_dies', 'rule'), ('killing_blow', 'possible'))}
# Koşullar: kendi başına bir mekanik değil, yazıldıkları cümledeki etkinin şartıdır (eşyanın bütününe yayılmaz).
CONDITIONS = {'moving', 'stationary', 'sprinting', 'presence'}
WIDER = {'sprinting': {'sprinting', 'moving'}}                       # koşarken hareket de ediyorsundur
EXCLUSIVE = ({'moving', 'stationary'}, {'sprinting', 'stationary'})  # aynı anda olamaz
# Düşmanın üstündeki durum ya da yerdeki nesne: kimin yarattığı fark etmez. Diğer olaylarda sahip (sen / minion / müttefik) aynı olmalı.
BLASTS = {'explosion', 'kill_explosion', 'corpse_explosion', 'chain_explosion'}
SHARED = {'kill_explosion', 'corpse_explosion', 'chain_explosion', 'freeze', 'chill', 'shock', 'electrocute', 'ignite', 'exposure', 'ice_crystal', 'bleed', 'blood_loss', 'corrupted_blood', 'poison', 'impale',
          'armour_break', 'pin', 'stun', 'parried', 'mark', 'curse', 'corpse', 'detonate', 'explosion', 'enemy_dies'}
# Her skill'in kendi havuzu (oyun sözlüğü, Glory: "Different Skills gain and lose their own Glory separately"): bir skill'in kendine ürettiği başka skill'i doldurmaz.
PRIVATE = {'glory'}
# Kalıcı durum: önce yaratılır, sonra kullanılır; iki etkinin koşulları aynı anda sağlanmak zorunda değildir.
LASTING = SHARED - BLASTS - {'enemy_dies'} | {'rage', 'power', 'frenzy', 'endurance', 'fire_infusion', 'cold_infusion', 'lightning_infusion',
                                                 'glory', 'flask', 'charm', 'combo', 'max_mana', 'energy_shield', 'spirit'}
# Olayın sahibi (kimin yaptığı) ve hedefi.
ROLES = {'hit': ('player', 'enemy'), 'crit': ('player', 'enemy'), 'kill': ('player', 'enemy'), 'enemy_dies': ('any', 'enemy'),
         'minion_hit': ('minion', 'enemy'), 'ally_hit': ('ally', 'enemy'), 'hit_taken': ('any', 'player'), 'enemy_hit': ('enemy', 'player'),
         'self_hit': ('player', 'player'), 'self_damage': ('player', 'player'), 'damage_taken': ('any', 'player')}
# Oyuncunun zaten yaptığı şey: şansını artıran satır, onu bekleyen etkiyi besler.
BY_CHANCE = {'crit', 'block', 'evade', 'deflect'}
# "X'in kadar güçlenir" satırları X'i artıran kaynağı kullanır.
BY_AMOUNT = {'max_mana', 'energy_shield'}
OWNERS = ((re.compile(r'^(?:Your |Supported |Reviving )?(?:Minions?|Companions?|Spectres?|Skeletons?|Totems?)\b'), 'minion'),
          (re.compile(r'^Allies\b|^You and Allies'), 'ally'), (re.compile(r'^(?:\w+ )?Enemies\b(?! you)'), 'enemy'))
NOT = re.compile(r"\b(?:unless|while not|while you are not|if you (?:have not|haven't)|not (?:while|been))\b")
# "While active, Sprinting turns you into a locust swarm" -> sonraki "Swarm ..." cümleleri de aynı şarta bağlıdır.
ENTITY = re.compile(r"(?:turns? you into|[Cc]reates?|[Ss]ummons?|[Ll]eaves?) (?:an? |the )?([A-Za-z' -]+?)(?= (?:which|that|whenever|when|while|in|on|at|for|around|behind)\b|[.,]|$)")

# Oyun verisinde yazmayan açılma koşulları (topluluk rehberlerinden, oyunda doğrulanmadı): node adı -> (Türkçe, İngilizce, kaynak).
# https://mobalytics.gg/poe-2/guides/ritualist , https://conquestcapped.com/guides/path-of-exile-2/queens-procession/
KNOWN_LOCKS = {'Devotion to the King': (
    'Gizli Ascendancy pasifi: endgame Ritual\'da Queen in the Mists\'i yenip cesedine Ritual Sacrifice kullanmadan açılmaz. Eşyaya para harcamadan önce bunu aç.',
    'Hidden Ascendancy passive: locked until you defeat the Queen in the Mists in an endgame Ritual and use Ritual Sacrifice on the corpse. Unlock it before you spend currency on gear.',
    'https://conquestcapped.com/guides/path-of-exile-2/queens-procession/')}

_W = r'(?:\w+[ ,]+){0,4}?'
# (ilişki, olay, desen). İlişkiler: produces, triggers_on, fills (kaynağı doldurur), requires, consumes, scales, enables, mitigates, prevents, restricts.
RULES = [
    ('triggers_on', 'crit', rf'(?:[Ww]hen|[Ii]f|[Aa]fter|[Ww]henever) you {_W}Critically Hit|on Critical Hit'),
    ('scales', 'crit', r'Critical (?:Hit Chance|Damage Bonus|Hit Damage)'),
    ('triggers_on', 'kill', rf'(?:[Ww]hen|[Ii]f|[Aa]fter|[Ww]henever) you {_W}[Kk]ill|\bon Kill\b|[Ee]nemies (?:[^.,]* )?you (?:sufficiently )?(?:[Kk]ill|Overkill)|\b[Kk]illing (?:an? )?(?:\w+ )?enem(?:y|ies)'),
    ('triggers_on', 'hit', r'[Tt]rigger\w* [^.]*\bon Hit\b|[Ww]hen you Hit\b'),
    ('triggers_on', 'killing_blow', r'Killing Blows?\b'),
    ('produces', 'auto', r'[Tt]riggers? [^.]*\bevery [\d.()-]+ (?:metres|seconds)|^Drops? [^.]*while moving'),
    ('produces', 'presence_damage', r'[Ee]nemies in your Presence are (?:Ignited|Chilled|Shocked)|(?:Chills|Ignites|Shocks|Damages) enemies in your Presence'),
    ('produces', 'self_hit', r'\b[Yy]ou take \(?\d[\d()-]*(?: to \(?[\d()-]+)? (?:\w+ )?Hit\b|[Hh]its? yourself'),
    ('produces', 'self_damage', r'\b[Yy]ou take \(?\d[\d()-]*(?: to \(?[\d()-]+)? (?:\w+ )?[Dd]amage\b|[Yy]ou take damage and gain|[Dd]amage yourself'),
    ('triggers_on', 'damage_taken', r'(?:[Ww]hen|[Ii]f|[Ww]henever) you take (?:a )?(?:\w+ )?[Dd]amage\b'),
    ('triggers_on', 'enemy_dies', r'(?:[Ww]hen|[Ii]f|[Ww]henever) an? (?:\w+ )?[Ee]nemy (?:\w+ )*dies|[Ee]nemies (?:\w+ )*killed by anyone'),
    ('triggers_on', 'hit_taken', r'(?:[Ww]hen|[Ii]f|[Ww]henever) you(?: are|\'re) (?:\w+ )?Hit\b(?! by (?:an )?[Ee]nem)|\bwhen Hit\b(?! by (?:an )?[Ee]nem)|[Ww]hen you take a (?:\w+ )?Hit\b'),
    ('triggers_on', 'enemy_hit', r'you(?: are|\'re) Hit by (?:an )?[Ee]nem|[Ee]nem(?:y|ies) Hits? you\b'),
    ('triggers_on', 'block', rf'(?:[Ww]hen|[Ii]f|[Aa]fter|[Ww]henever) you {_W}Block\b|\bon Block'),
    ('scales', 'block', r'Block [Cc]hance'),
    ('triggers_on', 'evade', rf'(?:[Ww]hen|[Ii]f|[Aa]fter|[Ww]henever) you {_W}Evade|\bon Evad'),
    ('triggers_on', 'deflect', r'(?:[Ww]hen|[Ii]f|[Aa]fter|[Ww]henever) (?:you )?(?:\w+ )?Deflect'),
    ('triggers_on', 'heavy_stun', r'(?:[Ww]hen|[Ii]f|[Ww]henever) you (?:are )?(?:\w+ )?Heavy Stun|when you Heavy Stun'),
    ('triggers_on', 'dodge', r'(?:[Ww]hen|[Ww]henever|[Aa]fter) you [Dd]odge [Rr]oll'),
    ('requires', 'moving', r'[Ww]hile [Mm]oving|metres travelled'),
    ('requires', 'stationary', r'[Ww]hile (?:you are )?[Ss]tationary'),
    ('requires', 'sprinting', r'[Ww]hile (?:you are )?[Ss]printing|Sprinting turns you|[Ww]hen you [Ss]print|[Ii]f you are Sprinting'),
    ('requires', 'presence', r'in your Presence|enters? your Presence'),
    ('triggers_on', 'shatter', r'you Shatter|[Ss]hattering an enemy'),
    ('produces', 'chill', r'(?:[Ii]nflicts?|[Aa]ppl\w+) Chill|^Chills? |\b(?:[Cc]reat\w+|[Ll]eav\w+) (?:[a-z]+ ){0,4}Chilled Ground'),      # zemini kendisi yaratır
    ('requires', 'chill', r'\bChilled\b(?! Ground)|(?:on|[Ff]ractures?|[Cc]onverts?|areas of|boosted by|turn nearby) Chilled Ground'),
    ('produces', 'exposure', r'(?:[Ii]nflicts?|[Aa]ppl\w+)[^.]{0,30}Exposure'),
    ('requires', 'exposure', r'with (?:\w+ )?Exposure|Exposed enemies'),
    # Ice Crystal: yaratan skill, ona bağlanan support ("created by Supported Skills") ve onu kıran / patlatan etki ayrı işlerdir.
    ('produces', 'ice_crystal', r'^(?!Supports?\b)(?!.*\b(?:around|near|created by) )[^.]*\b(?:[Cc]reat(?:e|es|ing)|[Cc]all forth) (?:[a-z-]+ ){0,6}Ice Crystals?\b'),
    ('requires', 'ice_crystal', r'\bIce Crystals? created by Supported Skills|\bSkills? (?:which|that) creates? Ice Crystals'),
    ('triggers_on', 'ice_crystal', r'Ice Crystals? created by Supported Skills Trigger|on an Ice Crystal created by Supported Skills|\b(?:[Dd]estroy(?:s|ing)?|hit) (?:an? |enough )?Ice Crystals?\b|Ice Crystals hit by|cause Ice Crystals to explode'),
    ('produces', 'blood_loss', r'(?:[Ii]nflicts?|(?<!taken this way )causes?)\b[^.]{0,20}Blood Loss'),
    ('prevents', 'corrupted_blood', r'Immune to Corrupted Blood|cannot be inflicted with Corrupted Blood'),
    ('produces', 'corrupted_blood', r'[Ii]nflicts? (?:\w+ )?Corrupted Blood'),
    ('produces', 'impale', r'\bImpales\b|[Ii]nflicts? Impale|Impaling'),
    ('produces', 'culling', r'Culling Strike'),
    ('requires', 'mana_spent', r'(?:per|for each|every) [^.]*Mana (?:you )?(?:have )?[Ss]pen[dt]|[Ww]hen you (?:have )?[Ss]pen[dt] [^.]*Mana'),
    ('requires', 'life_spent', r'(?:per|for each|every) [^.]*Life (?:you )?(?:have )?[Ss]pen[dt]|[Ww]hen you (?:have )?[Ss]pen[dt] [^.]*Life'),
    ('scales', 'max_mana', r'of (?:your )?[Mm]aximum Mana|per [\d()-]+ [Mm]aximum Mana|taken from Mana before Life'),
    ('produces', 'max_mana', r'to [Mm]aximum Mana|(?:increased|more) [Mm]aximum Mana'),
    ('produces', 'energy_shield', r'to maximum Energy Shield|increased (?:maximum )?Energy Shield|Evasion and Energy Shield'),
    ('produces', 'spirit', r'to Spirit\b|(?:increased|more) Spirit\b'),
    ('produces', 'rage', r'[Gg]ains? [^.]{0,20}\bRage\b|[Gg]rants? [^.]{0,20}\bRage\b'),
    ('consumes', 'rage', r'(?:[Cc]onsum\w+|[Ss]pend\w*|[Ll]oses?) (?:(?!Life)[^.]){0,20}\bRage\b'),
    ('requires', 'glory', r'Glory to use'),
    ('produces', 'glory', r'[Gg]ains? (?!\d+ [A-Z]\w+ per)[^.]{0,20}Glory|[Gg]enerates? [\d()-]+ Glory (?:every|when)'),
    # Glory'yi dolduran şey: "Build Glory by Freezing...", "generates ... Glory when you Ignite ..." Doldurmak tetiklemek değildir: skill'i yine sen kullanırsın.
    *(('fills', event, rf'(?:[Bb]uild(?: up)? Glory by|Glory (?:gained by|when you|for each))[^.]*\b(?:{words})') for event, words in (
        ('freeze', 'Freez'), ('chill', 'Chill'), ('shock', 'Shock'), ('ignite', 'Ignit'), ('heavy_stun', 'Heavy Stun'), ('rage', 'Rage'))),
    ('produces', 'flask', r'[Gg]ains? [^.]{0,30}Flask Charges?'),
    ('produces', 'charm', r'[Gg]ains? [^.]{0,30}Charm Charges?'),
    ('consumes', 'combo', r'(?:[Cc]onsum\w+|[Ee]xpend\w+) [^.]{0,20}Combo'),
    ('produces', 'combo', r'(?:[Gg]ain|[Bb]uild)s? [^.]{0,20}Combo'),
    ('requires', 'dmg_elemental', r'Elemental Damage also Contributes'),
    ('scales', 'bleed', r'Contributes to Bleeding|Bleeding Magnitude|Magnitude of Bleeding'),
    ('scales', 'poison', r'Poison Magnitude|Magnitude of Poison'),
    ('enables', 'two_hand_one', r'wield Two-Handed [^.]* in one hand'),
    ('restricts', 'str_req', r'(?:Double|Triple) Attribute requirements'),
    ('mitigates', 'str_req', r'Ignore Strength Requirements'),
]
RULES = [(rel, event, re.compile(pattern)) for rel, event, pattern in RULES]
# Cümlenin sonucu bir kaynağın dolmasıysa olay "tetikler" değil "doldurur".
FILLS = re.compile(r'[Bb]uild(?: up)? Glory by|[Gg]enerat\w+ [^.]*\bGlory|Glory gained by')

TYPES = ('Physical', 'Fire', 'Cold', 'Lightning', 'Chaos')
ADDS = re.compile(rf'\b(?:Adds [^.]*?|Added |as (?:extra )?)({"|".join(TYPES)}) [Dd]amage')
CONVERT = re.compile(rf'Converts? [\d()-]*%? ?of ({"|".join(TYPES)}) [Dd]amage[^.]*? to ({"|".join(TYPES)})')
SCALE_TYPE = re.compile(rf'(?:increased|more) ({"|".join(TYPES)}|Elemental) (?:\w+ )?[Dd]amage')


# ---------- patlama türleri ----------
# "Patlama" tek bir mekanik değildir: alan hasarı, ölünce patlama, ceset patlatma ve zincir ayrı ayrı çalışır. İlk uyan geçerlidir.
_DIES = r'(?:\b[Kk]ill(?:s|ed|ing)?\b|\bOverkill\b|\bslain\b|Killing Blow|\bdies\b|\bon death\b|you Shatter|Shattering an enemy)'
BLAST = [(event, re.compile(pattern)) for event, pattern in (
    ('chain_explosion', r'[Ee]xplosions? (?:causes?|triggers?) further explosions'),
    ('corpse_explosion', r'[Cc]orpses?\b[^.]{0,40}\bexplod|[Ee]xplod\w* (?:a |the )?Corpse|[Dd]etonat\w* (?:a )?[Cc]orpse(?! affected by)|exploding Corpse'),
    ('kill_explosion', _DIES + r'[^.]*\b(?:[Ee]xplo[ds]|[Ss]hockwave)|\b[Ee]xplo[ds]\w*[^.]*' + _DIES),
    ('explosion', r'\b(?:[Ee]xplodes?|[Ss]hockwaves?)\b|(?:[Tt]rigger|[Cc]aus|[Cc]reat)\w*[^.]*\bexplosion|\bexplosion[^.]*(?:Triggered|caused)'))]
BLAST_OWN = re.compile(r'\b(?:Minions?|Totems?|Werewolves|Shades?|Beetles|apparitions)\b')       # ölen düşman değil, senin yarattığın şey patlıyor
# Patlamanın kendisinin yeni patlama başlatmasını metni açıkça kapatanlar.
NO_REPEAT = re.compile(r'non-Herald|cannot Consume|cannot (?:be )?[Tt]rigger|with this Weapon|by your Melee Totems|Empowered Attacks')


def blast(sentence):
    """Cümledeki patlamanın türü ya da ''."""
    kind = next((event for event, pattern in BLAST if pattern.search(sentence)), '')
    return 'explosion' if kind == 'kill_explosion' and BLAST_OWN.search(sentence) and not re.search(r'[Ee]nem(?:y|ies)[^.]*' + _DIES, sentence) else kind


# ---------- oyunun terim açıklamalarından kurallar ----------
# Hit'in kendiliğinden yarattığı durumlar. olay -> (gereken hasar türleri, nasıl, sözlükteki terim, Türkçe, İngilizce).
# nasıl: 'default' eşik dışında kendiliğinden, 'buildup' birikir, 'chance' şansla, 'source' ayrıca bir kaynak ister. Metinler data/keywords.json'dan.
ANY_TYPE = ('Physical', 'Fire', 'Cold', 'Lightning', 'Chaos')
INNATE = {
    'chill': (('Cold',), 'default', 'Chill', 'Cold Hit\'i şans gerekmeden Chill verebilir; ama düşmanın eşiğine göre çok küçük Hit\'ler (%30\'un altındaki Chill) sayılmaz.',
              'Cold Hits can Chill without any chance, but very small Hits (a Chill below 30%) are ignored.'),
    'freeze': (('Cold',), 'buildup', 'Freeze', 'Cold Hit\'leri Freeze biriktirir; %100 olunca düşman donar. Tek vuruşta donacağı garanti değildir.',
               'Cold Hits build up Freeze; the enemy freezes at 100%. One hit is not guaranteed to freeze.'),
    'shock': (('Lightning',), 'chance', 'Shock', 'Lightning Hit\'i şansla Shock verir: hasarın düşmanın eşiğinin her %4\'ü için %1.',
              'Lightning Hits have a chance to Shock: 1% for every 4% of the enemy threshold dealt.'),
    'ignite': (('Fire',), 'chance', 'Flammability', 'Fire Hit\'i Flammability ekler ve şansla tutuşturur: düşmanın eşiğinin her %5\'i için %1.',
               'Fire Hits add Flammability and Ignite by chance: 1% for every 5% of the enemy threshold.'),
    'bleed': (('Physical',), 'source', 'Bleeding', 'Physical hasar kendiliğinden kanatmaz; ayrıca bir Bleeding şansı kaynağı gerekir.',
              'Physical damage does not cause Bleeding by itself; you need a source of Bleeding chance.'),
    'poison': (('Physical', 'Chaos'), 'source', 'Poison', 'Hasar Poison şansı vermez; ayrıca bir Poison şansı kaynağı gerekir.',
               'Damage gives no Poison chance; you need an explicit source of Poison chance.'),
    'heavy_stun': (ANY_TYPE, 'buildup', 'Heavy Stun', 'Her Hit Heavy Stun biriktirir; Physical ve Melee %50 daha fazla.', 'Every Hit builds up Heavy Stun; Physical and Melee 50% more.'),
}
# Durum etkisinin kendi verdiği hasar: olay -> (tür, oyun terimindeki ifade). Poison'ı Physical vuruş yaratsa da hasarı Chaos'tur.
OVER_TIME = {'poison': ('Chaos', 'deals Chaos damage over time'), 'bleed': ('Physical', 'deals Physical damage over time'), 'ignite': ('Fire', 'deals Fire damage over time')}
AILMENT_EVENT = {'Chill': 'chill', 'Freeze': 'freeze', 'Shock': 'shock', 'Ignite': 'ignite', 'Bleeding': 'bleed', 'Poison': 'poison'}
# Diğer dayanaklar: anahtar -> (terim, sözlük metninde geçmesi gereken parça, Türkçe, İngilizce). test_mechanics.py parçaları veriye karşı denetler.
TERMS = {
    'trap': ('Traps', 'Two-Handed ranged weapons', 'Tuzaklar iki elli bir silah türüdür; tuzak skill\'leri onu fırlatır.', 'Traps are a two-handed weapon type; trap skills throw it.'),
    'glory': ('Glory', 'generate Glory equal to the monster\'s Power', 'Glory, eylemi yaptığın düşmanın Power değeri kadar dolar; aynı düşmandan 0,5 saniyede bir kazanılır.',
              'Glory fills by the Power of the enemy you act on, once every 0.5 seconds per enemy.'),
    'glory_active': ('Glory', 'cannot gain Glory for a Skill while any instance of that Skill is active', 'Skill\'in kendisi sürerken o skill için Glory kazanılmaz.', 'You gain no Glory for a skill while that skill is still active.'),
    'glory_decay': ('Glory', 'lose 2 Glory per second', '15 saniye Glory kazanmazsan saniyede 2 Glory kaybedersin.', 'After 15 seconds without gaining Glory you lose 2 per second.'),
    'power': ('Monster Power', 'Unique monsters always have 20 Power', 'Unique düşman (boss) her zaman 20 Power, Rare yaklaşık 5, sıradan 1.', 'Unique enemies (bosses) always have 20 Power, Rares about 5, normal ones 1.'),
    'convert': ('Damage Conversion', 'Conversion inherent to Skills occurs first', 'Önce skill\'in kendi dönüşümü, sonra diğer bütün dönüşümler uygulanır. Süreli hasar dönüşmez.',
                'The skill\'s own conversion comes first, then all other conversion. Damage over time is not converted.'),
    'extra': ('Damage Gained as extra X', 'same two step process as Damage Conversion', '"Ek hasar" da aynı iki adımda eklenir ve yalnız yeni türünün artışlarından yararlanır.',
              'Extra damage is added in the same two steps and only scales with its new type.'),
    'spell': ('Spells', 'do not benefit from a weapon\'s inherent damage', 'Spell\'ler silahın hasarından, hızından ve kritik şansından yararlanmaz.', 'Spells do not use the weapon\'s damage, speed or Critical Hit chance.'),
    'sprint': ('Sprint', 'Hit while Sprinting you will be Heavily Stunned', 'Sprint sırasında Hit alırsan Heavy Stun yer, düşersin.', 'If you are Hit while Sprinting you are Heavily Stunned and fall over.'),
    'dual': ('Dual Wielding', 'two Martial Weapons', 'Dual Wield yalnız iki martial silahla olur; sceptre, wand ve kalkan sayılmaz.', 'Dual Wielding takes two Martial Weapons; sceptres, wands and shields do not count.'),
    'sets': ('Weapon Sets', 'automatically swap to your other Weapon Set', 'Skill gerektiriyorsa diğer silah setine kendiliğinden geçilir; iki setin Spirit\'i farklı olabilir.',
             'A skill swaps to the other weapon set by itself when it needs it; the two sets can have different Spirit.'),
    'killing_blow': ('Killing Blow', 'Damage over time cannot cause Killing Blows', 'Killing Blow yalnız Hit ile olur; süreli hasarla ölen düşman sayılmaz.', 'Only a Hit can be a Killing Blow; enemies killed by damage over time do not count.'),
}

# ---------- kuşanım kuralları ----------
# Eşyanın verdiği keystone'un satırları da okunur; bu yüzden eşya adı geçmez (Treefingers yalnız "Giant's Blood" veren eşyalardan biridir).
EQUIP = {key: re.compile(pattern) for key, pattern in {
    'one_hand': r'wield Two-Handed Axes, Maces and Swords in one hand', 'triple': r'Triple Attribute requirements', 'double': r'Double Attribute requirements',
    'no_str': r'Ignore Strength Requirements of main hand', 'half_life': r'Life granted by Strength is halved', 'spirit': r'(\d+)% (?:reduced|less) Spirit\b',
    'bow_wand': r'equip a Wand while wielding a Bow', 'talisman_sceptre': r'equip a non-Unique Sceptre while wielding a Talisman', 'any_grenade': r'use Grenade Skills with any Main Hand Martial Weapon',
    'palm': r'Attack as though using a Quarterstaff while both', 'to_minions': r'^All bonuses from Equipped Amulet apply to your Minions instead of you$'}.items()}

# Oyun sözlüğü: "Traps are Two-Handed ranged weapons"; tuzak skill'i o silahı fırlatır. PoB verisinde bu şart boş gelir.
TRAP_SKILL = re.compile(r'^Throws? (?:a Trap|all Socketed Traps)\b')
# Durumu birikimle değil gerçekten güvenle yaratmaya yakın yapan açık satırlar (yine de garanti değil).
STRONG = {'freeze': re.compile(r'\d+% more Freeze Buildup|(?:high|significant) (?:potential to Freeze|Freeze Buildup)', re.I), 'chill': re.compile(r'more Magnitude of Chill|Chill(?:ing|s) (?:enemies|targets|the)|Chilled Ground', re.I),
          'heavy_stun': re.compile(r'\d+% more Stun buildup|significant Heavy Stun', re.I), 'ignite': re.compile(r'effective at Igniting|more (?:chance to Ignite|Flammability)', re.I), 'shock': re.compile(r'more (?:chance to Shock|Magnitude of Shock)', re.I)}

# ---------- kaynaklar ----------
RESOURCES = ('glory', 'rage', 'power', 'frenzy', 'endurance', 'fire_infusion', 'cold_infusion', 'lightning_infusion', 'combo', 'freeze', 'chill', 'shock', 'ignite',
             'bleed', 'poison', 'heavy_stun', 'armour_break', 'corpse', 'parried')
STRICT = re.compile(r'Requires [\d()-]+ Glory|^Consumes? [\d()-]+ |[Cc]annot be used (?:unless|without)|[Cc]an only be used')      # yoksa skill hiç kullanılamaz
OPTIONAL = re.compile(r'if possible|\bmore\b|\badditional\b|\bincreased\b')
