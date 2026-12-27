"""Tek hedef (Rare / Boss) analizinin tabloları: senaryolar, varsayımsal düşman profilleri, bir satırın haritada ve boss'ta ne işe yaradığı, skill rolleri.

Yalnız kelime dağarcığı ve sayılar buradadır; hesabı boss.py, satırın kime işlediğini linerules / scaling söyler. Eşya, skill, pasif ya da Keystone adı YAZILMAZ (tests/test_boss.py).
Düşman sayıları gerçek bir boss'un değeri değildir: Path of Building 2'nin varsayımlarıdır, kullanıcı değiştirir.
"""
import re

import linerules

SCENES = {'clear': ('Harita Temizleme', 'Map Clear'), 'rare': ('Rare Düşman', 'Rare Enemy'), 'boss': ('Boss Hasarı', 'Boss Damage')}

# res: elemental direnç, chaos: Chaos direnci, armour: aynı seviyedeki canavar zırhının katı, weak: Curse ve Exposure'ın bu düşmandaki kaybı (data/keywords.json "Curses", "Exposure"; test eder).
FOES = {
    'normal': {'name': ('Sıradan düşman', 'Normal enemy'), 'res': 0, 'chaos': 0, 'armour': 1, 'weak': 0, 'from': ('Path of Building 2\'nin sıradan düşman varsayımı: direnç yok, seviyesinin zırhı.', 'The normal enemy assumption of Path of Building 2: no resistance, the armour of its level.')},
    'rare': {'name': ('Rare düşman', 'Rare enemy'), 'res': 0, 'chaos': 0, 'armour': 1, 'weak': 30, 'from': ('Rare düşmanın direnci moduna göre değişir ve verimizde yok: 0 alındı. Gördüğün düşmana göre değiştir.', 'The resistance of a Rare enemy depends on its modifiers and is not in our data: 0 is used. Change it to match the enemy you face.')},
    'boss': {'name': ('Sıradan boss', 'Standard boss'), 'res': 30, 'chaos': 0, 'armour': 1, 'weak': 50, 'from': ('Path of Building 2\'nin "Standard Boss" varsayımı: %30 elemental direnç.', 'The "Standard Boss" assumption of Path of Building 2: 30% elemental resistance.')},
    'pinnacle': {'name': ('Pinnacle boss', 'Pinnacle boss'), 'res': 50, 'chaos': 0, 'armour': 0, 'weak': 50, 'from': ('Path of Building 2\'nin "Pinnacle Boss" varsayımı: %50 elemental direnç, daha yüksek zırh.', 'The "Pinnacle Boss" assumption of Path of Building 2: 50% elemental resistance and more armour.')},
}
EXPOSURE, SHOCK, BROKEN, REPEAT = 30, 20, 25, 5          # sözlük: Exposure -%30, Shock %20 fazla hasar, Fully Broken Armour %25 fazla Physical, her Repeat kullanımı %5 uzatır
RATIO = 10                                               # PoB ArmourRatio: azaltma = zırh / (zırh + 10 x vuruş)
STATES = {                                               # düşmanda açık sayılabilecek etkiler; yalnız build'de kaynağı varsa seçilebilir
    'exposure': ('Exposure altında', 'Affected by Exposure'), 'curse': ('Lanetli (Curse)', 'Cursed'), 'shock': ('Shock altında', 'Shocked'), 'broken': ('Zırhı tamamen kırık', 'Fully Broken Armour'),
}

GOOD, PART, NONE = 'good', 'part', 'none'
# (anahtar, desen, haritada, tek hedefte, neden). İlk uyan satır geçer: özel olan üstte durur.
MECH = [(key, re.compile(p), clear, lone, tr, en) for key, p, clear, lone, tr, en in (
    ('strong', r'(?:Rare|Unique) (?:or|and) (?:Rare|Unique)|against (?:Rare|Unique)', PART, GOOD, 'Yalnız Rare ve Unique düşmanlara işler: asıl yeri boss.', 'It works only on Rare and Unique enemies: bosses are where it belongs.'),
    ('return', r'\bReturn if they', GOOD, PART, 'Geri dönmesi için merminin önce başka düşmanları delmesi gerekir.', 'The projectile must Pierce other enemies first before it Returns.'),
    ('pierced', r'(?:have|they) (?:have )?Pierced', GOOD, PART, 'Mermi önce bir düşmanı delmiş olmalı. Boss yalnızsa ilk isabette delinen kimse yoktur; araya başka düşman girerse ya da mermi geri dönüp yeniden vurursa işler.', 'The projectile must have Pierced an enemy first. Against a lone boss nothing is Pierced before the first hit; it works if other enemies stand in between or the projectile comes back and hits again.'),
    ('alone', r'no enem\w+ (?:are )?in your Presence', PART, PART, 'Boss Presence alanındaysa (varsayılan 4 metre) kapalıdır; yalnız uzaktan vururken açılır.', 'It is off while the boss is inside your Presence (4 metres by default); it is on only while you hit from further away.'),
    ('cull', r'Culling Strike|\bCulling\b', GOOD, PART, 'Rare düşmanı %10, Unique\'i %5 canın altında öldürür: yalnız dövüşün son anında yarar.', 'It kills a Rare enemy below 10% Life and a Unique one below 5%: it only helps at the very end of the fight.'),
    ('explode', r'(?:[Kk]ill|[Ss]lain|Shatter|[Dd]ie|dead)[^.]*(?:[Ee]xplo)|[Ee]xplo[^.]*(?:[Kk]ill|[Ss]lain|Shatter|when they die)', GOOD, NONE, 'Patlama için bir düşman ölmeli ya da parçalanmalı; yalnız duran boss\'ta olmaz.', 'The explosion needs an enemy to die or Shatter; it does not happen against a lone boss.'),
    ('shatter', r'\bShatter', GOOD, NONE, 'Shatter, donmuş düşman ölünce olur; boss ölene kadar oluşmaz.', 'Shatter happens when a Frozen enemy dies; it does not happen until the boss is dead.'),
    ('kill', r'\b[Oo]n Kill|\b[Kk]ill(?:ed|ing|s)?\b|\b[Ss]lain\b|\bCorpses?\b', GOOD, NONE, 'Ölen düşman ister. Boss\'un yanında ölecek başka düşman yoksa işlemez.', 'It needs an enemy to die. Without weaker enemies around the boss it does nothing.'),
    ('random', r'random directions?', PART, PART, 'Mermiler rastgele yönlere gider: kaçının boss\'a geleceği söylenemez.', 'Projectiles go in random directions: how many reach the boss cannot be stated.'),
    ('chain', r'\bChains?\b', GOOD, NONE, 'Zincirlenen mermi başka bir düşmana gider; aynı zincirde bir düşman ikinci kez hedef alınmaz.', 'A Chaining projectile moves on to another enemy; no enemy is targeted twice in the same Chain.'),
    ('return', r'\bReturns?\b', PART, PART, 'Geri dönen mermi aynı hedefe yeniden vurabilir, ama dönüş yolunda ona denk gelmesine bağlıdır; sayıya katılmaz.', 'A Returning projectile can hit the same target again, but only if its way back crosses the target; it is not in the number.'),
    ('fork', r'\bForks?\b', GOOD, NONE, 'Ayrılan mermiler hedefi geçip gider; aynı boss\'a dönmez.', 'Forked projectiles move on past the target; they do not come back to the same boss.'),
    ('split', r'\bSplits?\b', GOOD, NONE, 'Bölünen mermiler farklı hedeflere yönelir; tek düşmanda ek isabet sayılmaz.', 'Split projectiles aim at different targets; on one enemy they are not counted as extra hits.'),
    ('pierce', r'\bPierc', GOOD, NONE, 'Delip geçmek arkadaki düşmana ulaştırır; tek boss\'ta ek hasar vermez.', 'Piercing reaches the enemy behind; against a lone boss it adds no damage.'),
    ('count', r'additional (?:Projectile|Arrow|Bolt)|extra Projectile', GOOD, NONE, 'Birlikte atılan mermilerden bir hedefe yalnız biri isabet eder: daha çok düşman vurursun, boss\'a daha çok değil.', 'Only one projectile of a volley can hit each target: you hit more enemies, not the boss more often.'),
    ('repeat', r'\bRepeats?\b', GOOD, GOOD, 'Tekrar, ek mermi değildir: skill\'in atışı yeniden yapılır ve her atış aynı hedefe yeniden isabet edebilir.', 'A Repeat is not an extra projectile: the shot is made again, and every shot can hit the same target again.'),
    ('surround', r'[Nn]earby [Ee]nem|for each [Ee]nemy|[Ss]urrounded|other [Ee]nem', GOOD, PART, 'Çevrendeki düşman sayısına bağlıdır; boss yalnızsa en az düzeydedir.', 'It depends on how many enemies are around; with a lone boss it is at its lowest.'),
    ('area', r'Area of Effect(?! Damage)|\bLight Radius', GOOD, NONE, 'Daha geniş alan daha çok düşmana ulaşır; tek hedefte vuruşu büyütmez.', 'A larger area reaches more enemies; it does not raise the hit on one target.'),
    ('exposure', r'\bExposure\b', GOOD, PART, 'Direnci düşürür ama güçlü düşmanda zayıflar: Rare\'de %30, Unique\'te %50 daha az etki eder.', 'It lowers resistance but is weaker on strong enemies: 30% less effect on Rare and 50% less on Unique ones.'),
    ('curse', r'\bCurse|\bCursed\b', GOOD, PART, 'Curse güçlü düşmanda zayıflar: Rare\'de %30, Unique\'te %50 daha az etki eder.', 'Curses are weaker on strong enemies: 30% less effect on Rare and 50% less on Unique ones.'),
    ('control', r'\bFreeze|\bFrozen|\bFreez|Electrocut|Heavy(?:ily)? Stun|\bPin(?:s|ned|ning)?\b|Stun Buildup', GOOD, PART, 'Güçlü düşmanda bu durum birikerek dolar ve eşik daha yüksektir: olur, ama ne sıklıkla olacağı söylenemez.', 'On strong enemies this state builds up against a higher threshold: it can happen, but how often cannot be stated.'),
)]
TITLES = {'strong': ('Güçlü düşmana özel', 'Against strong enemies'), 'pierced': ('Delme bonusu', 'Pierced bonus'), 'alone': ('Presence koşulu', 'Presence condition'), 'cull': ('Culling Strike',) * 2, 'explode': ('Ölüm patlaması', 'Kill explosion'), 'shatter': ('Shatter',) * 2,
          'kill': ('Öldürünce', 'On kill'), 'random': ('Rastgele yön', 'Random direction'), 'chain': ('Chain',) * 2, 'return': ('Return',) * 2, 'fork': ('Fork',) * 2, 'split': ('Split',) * 2, 'pierce': ('Pierce',) * 2, 'count': ('Ek mermi', 'Additional projectiles'), 'repeat': ('Repeat',) * 2,
          'surround': ('Çevredeki düşmanlar', 'Enemies around you'), 'area': ('Alan', 'Area'), 'exposure': ('Exposure',) * 2, 'curse': ('Curse',) * 2, 'control': ('Freeze, Stun ve benzeri', 'Freeze, Stun and similar')}

# Dövüş koşulları (linerules.FIGHT / ON_ENEMY anahtarları): (grup, TR, EN). Varsayılan hepsi kapalıdır; yalnız build'inde onu soran bir satır varsa sorulur.
GROUPS = {'foe': ('Düşman', 'Enemy'), 'you': ('Sen', 'You'), 'place': ('Konum', 'Position'), 'shot': ('Atış', 'The shot')}
FIGHT = {
    'chill': ('foe', 'Chill altında', 'Chilled'), 'freeze': ('foe', 'Donmuş (Frozen)', 'Frozen'), 'shock': ('foe', 'Shock altında', 'Shocked'), 'ignite': ('foe', 'Ignite altında', 'Ignited'), 'electrocute': ('foe', 'Electrocute altında', 'Electrocuted'),
    'bleed': ('foe', 'Kanıyor (Bleeding)', 'Bleeding'), 'poison': ('foe', 'Zehirli (Poisoned)', 'Poisoned'), 'exposure': ('foe', 'Exposure altında', 'Affected by Exposure'), 'curse': ('foe', 'Lanetli (Curse)', 'Cursed'), 'broken': ('foe', 'Zırhı tamamen kırık', 'Fully Broken Armour'),
    'dying': ('foe', 'Boss Low Life\'ta (%35 ve altı)', 'Enemy on Low Life (35% or less)'), 'fresh': ('foe', 'Boss Full Life\'ta', 'Enemy on Full Life'),
    'full': ('you', 'Full Life\'tasın', 'You are on Full Life'), 'low': ('you', 'Low Life\'tasın', 'You are on Low Life'), 'frenzy': ('you', 'Frenzy Charge', 'Frenzy Charges'), 'power': ('you', 'Power Charge', 'Power Charges'), 'endurance': ('you', 'Endurance Charge', 'Endurance Charges'),
    'inside': ('place', 'Boss Presence alanında (4 metre)', 'Enemy in your Presence (4 metres)'), 'alone': ('place', 'Presence alanında düşman yok', 'No enemies in your Presence'), 'near': ('place', 'Yakında bir düşman var', 'An enemy is nearby'),
    'perfect': ('shot', 'Perfect Timing tuttu', 'Released with Perfect Timing'), 'pierced': ('shot', 'Mermi daha önce kaç düşman deldi', 'Enemies the projectile has already Pierced'),
}
COUNTED = {'pierced': 5, 'frenzy': 3, 'power': 3, 'endurance': 3}      # en çok sayı: Charge sınırı varsayılan 3; artıran satır varsa boss.py ekler
AGAINST = (('full', 'low'), ('inside', 'alone'), ('dying', 'fresh'))      # aynı anda olamayanlar
KINDS = {'attack': ('Elle kullanılan saldırı', 'Manual Attack'), 'spell': ('Elle kullanılan büyü', 'Manual Spell'), 'manual': ('Elle açılır', 'Activated by you'), 'triggered': ('Tetiklenen skill', 'Triggered Skill'), 'channel': ('Channelling',) * 2, 'persistent': ('Sürekli açık', 'Persistent Skill'),
         'cooldown': ('Cooldown\'lu', 'Has a cooldown'), 'charge': ('Kaynak harcar', 'Spends a resource'), 'extra': ('İsteğe bağlı kaynak', 'Optional resource'), 'bypass': ('Kaynakla cooldown atlar', 'A resource bypasses its cooldown'), 'granted': ('Eşya ya da pasif veriyor', 'Granted by an item or passive'), 'secondary': ('İkincil hasar doğurur', 'Causes secondary damage')}

ROLES = {'clear': ('Harita temizleme', 'Main clear'), 'single': ('Tek hedef', 'Single target'), 'burst': ('Büyük vuruş', 'Burst damage'), 'debuff': ('Düşmanı zayıflatır', 'Debuff'), 'source': ('Kaynak üretir', 'Resource generator'), 'spend': ('Kaynak harcar', 'Resource consumer'),
         'guard': ('Savunma', 'Defensive'), 'move': ('Hareket', 'Movement'), 'boost': ('Vuruşu güçlendirir', 'Empowers your hits'), 'luck': ('Rastgele güçlendirme', 'Random empowerment')}
CHARGES = {'power', 'frenzy', 'endurance', 'rage', 'glory', 'fire_infusion', 'cold_infusion', 'lightning_infusion', 'combo'}
AILS = {'freeze', 'shock', 'ignite', 'chill', 'electrocute', 'bleed', 'poison', 'pin', 'heavy_stun', 'stun', 'daze'}


WAYS = {'corpse': ('ceset', 'a Corpse'), 'rare': ('Rare bir düşmanın cesedi', 'the Corpse of a Rare monster'), 'life': ('kendi Life\'ın', 'your own Life'), 'mana': ('Mana\'n', 'your Mana'), 'charge': ('Charge',) * 2, 'infusion': ('Infusion',) * 2}
BUILDUP = {'freeze', 'electrocute', 'pin', 'heavy_stun', 'stun'}


def kind_of(event, rel, eats, role=''):
    """İki parça arasındaki bağın türü (kullanıcıya yazılan ad)."""
    if role == 'bypass':
        return ('Kaynak → cooldown atlatma', 'Resource → cooldown bypass')
    if role == 'optional':
        return ('Kaynak → ek etki', 'Resource → extra effect')
    if event in ('armour_break', 'fully_broken', 'broken_armour'):
        return ('Zırh kırma → fazla Physical hasar', 'Armour Break → increased damage taken')
    if event in ('curse', 'exposure', 'mark'):
        return ('Zayıflatma → hasar', 'Debuff → damage')
    if event in CHARGES:
        return ('Kaynak üretimi → tüketimi', 'Charge generation → consumption')
    if event in AILS and eats:
        return (f'{event.replace("_", " ").title()} → tüketimi', f'{event.replace("_", " ").title()} → consumption')
    if rel == 'triggers_on' or role == 'trigger':
        return ('Tetikleyici → etkisi', 'Trigger → its effect')
    return ('Hazırlık → büyük vuruş', 'Setup → burst') if event in AILS else ('Üretici → kullanıcı', 'Producer → consumer')


def scene_of(line):
    if linerules.target(line)[1] in ('immune', 'guard'):          # seni koruyan satır ("You cannot be Frozen") düşmana yapılan bir şey değildir
        return None
    """Satırın haritadaki ve tek hedefteki yeri ya da None (tablo onu tanımıyor)."""
    return next((row for row in MECH if row[1].search(line)), None)
