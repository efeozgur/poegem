"""Keşfet'in (explore.py) sözlüğü: oynanış tarzları, süzgeç seçenekleri, oyun sözlüğünün tanımladığı bağlar ve cümleden niyet okuma tablosu.

Burada mekanik motoru yoktur; olaylar ve kurallar mechrules.py'dedir. Bütün adlar (Türkçe, İngilizce). Hiçbir unique, skill ya da pasif adı geçmez:
bir parçanın nereye girdiğini her zaman kendi oyun metni söyler.
"""
import re

# ---------- oynanış tarzları: birbirinden bağımsız dört grup, çoklu seçim ----------
# as: aynı tarzın Build Atölyesi'ndeki karşılığı (discovery.STYLES). line: metin kanıtı (güç 2-3). events: motordaki olaylar.
GROUPS = {'control': ('Kontrol tarzı', 'How you control it'), 'damage': ('Hasar mekanizması', 'Damage mechanism'), 'boost': ('Güçlendirme yöntemi', 'What you scale'), 'goal': ('Oynanış hedefi', 'Goal')}
STYLES = {
    'walking': {'group': 'control', 'name': ('Walking Simulator', 'Walking Simulator'), 'say': ('Skill\'e basmadan, yürürken ya da kendiliğinden çalışan etkiler.', 'Effects that work while you walk or on their own, without pressing a skill.'), 'as': 'auto'},
    'one': {'group': 'control', 'name': ('One Button', 'One Button'), 'say': ('Hazırlık istemeden arka arkaya kullanılan tek skill.', 'One skill you can repeat without setting anything up.'), 'as': 'one'},
    'trigger': {'group': 'control', 'name': ('Auto Trigger', 'Auto Trigger'), 'say': ('Bir olay başka bir skill\'i senin yerine çalıştırır.', 'One event uses another skill for you.'), 'as': 'trigger'},
    'combo': {'group': 'control', 'name': ('Combo', 'Combo'), 'say': ('Bir skill hazırlar, öteki onu tüketir.', 'One skill sets up, another one cashes in.'), 'as': ''},
    'minion': {'group': 'control', 'name': ('Minion', 'Minion'), 'say': ('Hasarı minion\'ların verir.', 'Your minions deal the damage.'), 'as': 'minion'},
    'totem': {'group': 'control', 'name': ('Totem', 'Totem'), 'say': ('Totem dikersin, onlar vurur.', 'You place totems and they attack.'), 'as': 'totem'},
    'poison': {'group': 'damage', 'name': ('Poison', 'Poison'), 'say': ('Zehir üst üste biner ve zamanla öldürür.', 'Poison stacks and kills over time.'), 'as': 'poison', 'events': ('poison',)},
    'bleed': {'group': 'damage', 'name': ('Bleed', 'Bleed'), 'say': ('Kanama zamanla hasar verir.', 'Bleeding deals damage over time.'), 'as': 'bleed', 'events': ('bleed', 'blood_loss', 'corrupted_blood')},
    'ignite': {'group': 'damage', 'name': ('Ignite', 'Ignite'), 'say': ('Tutuşan düşman yanarak ölür.', 'Ignited enemies burn to death.'), 'as': 'ignite', 'events': ('ignite',)},
    'freeze': {'group': 'damage', 'name': ('Freeze & Shatter', 'Freeze & Shatter'), 'say': ('Dondurulan düşman ölünce parçalanır.', 'Frozen enemies Shatter when they die.'), 'as': 'freeze', 'events': ('freeze', 'shatter')},
    'crit': {'group': 'damage', 'name': ('Critical Strike', 'Critical Strike'), 'say': ('Kritik vuruşlar üstüne kurulur.', 'Built around Critical Hits.'), 'as': 'crit', 'events': ('crit',)},
    'thorns': {'group': 'damage', 'name': ('Thorns', 'Thorns'), 'say': ('Sana vuran düşman hasar alır.', 'Enemies that hit you take damage.'), 'as': 'auto', 'events': ('thorns',)},
    'chain': {'group': 'damage', 'name': ('Chain Explosion', 'Chain Explosion'), 'say': ('Ölen düşman patlar; patlama yenisini öldürürse sürer.', 'Killed enemies explode; it goes on if the explosion kills.'), 'as': 'chain', 'events': ('kill_explosion', 'chain_explosion', 'corpse_explosion')},
    'str': {'group': 'boost', 'name': ('Strength Stacking', 'Strength Stacking'), 'say': ('Strength arttıkça güçlenen parçalar.', 'Pieces that grow with Strength.'), 'as': 'attribute', 'events': ('str',)},
    'dex': {'group': 'boost', 'name': ('Dexterity Stacking', 'Dexterity Stacking'), 'say': ('Dexterity arttıkça güçlenen parçalar.', 'Pieces that grow with Dexterity.'), 'as': 'attribute', 'events': ('dex',)},
    'int': {'group': 'boost', 'name': ('Intelligence Stacking', 'Intelligence Stacking'), 'say': ('Intelligence arttıkça güçlenen parçalar.', 'Pieces that grow with Intelligence.'), 'as': 'attribute', 'events': ('int',)},
    'mana': {'group': 'boost', 'name': ('Mana Stacking', 'Mana Stacking'), 'say': ('Maximum Mana arttıkça güçlenen parçalar.', 'Pieces that grow with maximum Mana.'), 'as': 'resource', 'events': ('max_mana',)},
    'life': {'group': 'boost', 'name': ('Life Stacking', 'Life Stacking'), 'say': ('Maximum Life arttıkça güçlenen parçalar.', 'Pieces that grow with maximum Life.'), 'as': 'resource', 'events': ('max_life',)},
    'attribute': {'group': 'boost', 'name': ('Attribute Stacking', 'Attribute Stacking'), 'say': ('Birden çok niteliği birlikte büyütmek.', 'Growing several attributes together.'), 'as': 'attribute', 'events': ('str', 'dex', 'int')},
    'clear': {'group': 'goal', 'name': ('Map Clear', 'Map Clear'), 'say': ('Kalabalığa yayılan etkiler.', 'Effects that spread through packs.'), 'as': 'clear',
              'line': r'additional (?:Arrow|Projectile|Chain)|\bChains?\b|Pierc|[Ss]pread|Area of Effect|\bon Kill\b|per enemy killed|[Ee]nemies (?:you )?[Kk]ill'},
    'boss': {'group': 'goal', 'name': ('Boss Damage', 'Boss Damage'), 'say': ('Tek hedefte işe yarayan etkiler.', 'Effects that work on a single target.'), 'as': 'burst',
             'line': r'Rare (?:or|and) Unique|Unique [Ee]nem|Critical Damage Bonus|Culling Strike|Heavy Stun(?:ned|s)?\b|Exposure|Penetrat|[Mm]arked|Damage taken'},
    'tank': {'group': 'goal', 'name': ('Survivability', 'Survivability'), 'say': ('Hayatta kalmayı artıran satırlar.', 'Lines that help you stay alive.'), 'as': 'tank'},
    'speed': {'group': 'goal', 'name': ('Speed Farming', 'Speed Farming'), 'say': ('Hareket ve kullanım hızı.', 'Movement and use speed.'), 'as': 'clear', 'line': r'increased (?:Movement|Attack|Cast|Skill) Speed|Movement Speed'},
}

# ---------- motorun olaylarına eklenen, yalnız burada kullanılan olaylar: ad, onu yaratan satır, ondan yararlanan satır ----------
_ATTR = lambda name: (rf'to {name}\b|increased {name}\b|to all Attributes|increased Attributes', rf'(?:per|for every|for each) (?:[\d()-]+ )?{name}\b|\d% of (?:your )?{name}\b|equal to (?:your )?{name}\b|based on (?:your )?{name}\b')
EXTRA = {
    'str': ('Strength', 'Strength', *_ATTR('Strength')), 'dex': ('Dexterity', 'Dexterity', *_ATTR('Dexterity')), 'int': ('Intelligence', 'Intelligence', *_ATTR('Intelligence')),
    'max_life': ('Maximum Life', 'Maximum Life', r'to [Mm]aximum Life|(?:increased|more) [Mm]aximum Life', r'(?<![Rr]emoves )(?<![Ss]acrifice )(?<!\d)\d+% of (?:your )?[Mm]aximum Life(?! (?:each|per) second)|per [\d()-]+ [Mm]aximum Life'),
    'thorns': ('Thorns', 'Thorns', r'[\d)] (?:\w+ )?Thorns [Dd]amage|gain Thorns|Thorns damage equal', r'(?:increased|more) Thorns|deals? (?:your )?Thorns|Thorns (?:Damage|can|has|have)'),
}
EXTRA_RE = {k: (v[0], v[1], re.compile(v[2]), re.compile(v[3])) for k, v in EXTRA.items()}
# Life / nitelik satırı ancak sana bir şey kazandırıyorsa "büyür" sayılır; bedel, iyileşme ve düşmanın Life'ı sayılmaz.
NOT_SCALING = re.compile(r'[Ee]nem(?:y|ies)\'?s?\b[^.]*maximum Life|[Cc]orpse\'?s? [Mm]aximum Life|their maximum|its maximum|[Rr]ecover|[Rr]egenerate|[Ll]ose \d|Sacrifice|costs?\b|Minions?\b|[Tt]ake \d|[Rr]eserv|Leech|[Ll]ow Life')

# ---------- oyunun kendi sözlüğünden gelen bağlar: (olay, ilişki, olay, terim, sözlükte geçen cümle parçası, koşul) ----------
DEFINED = [
    ('freeze', 'produces', 'shatter', 'Shatter', 'Frozen enemies Shatter when killed', ('Donmuş düşman ölmeli', 'The Frozen enemy has to die')),
    ('shatter', 'prevents', 'corpse', 'Shatter', 'destroying their corpse', None),
    ('kill', 'produces', 'corpse', 'Corpses', 'Corpses are left behind by slain Enemies', ('Düşman parçalanmadan (Shatter) ölmeli', 'The enemy has to die without Shattering')),
    ('enemy_hit', 'triggers', 'thorns', 'Thorns', 'you inherently Retaliate against Melee Attack Hits', ('Düşman sana yakın dövüş saldırısıyla vurmalı', 'The enemy has to hit you with a melee attack')),
]
# Zamanla hasar Killing Blow yapamaz (oyun sözlüğü, Killing Blow).
NO_BLOW = ('Killing Blow', 'Damage over time cannot cause Killing Blows')

# ---------- süzgeçler ----------
# tetikleyen olay -> motorun olayları
TRIGGERS = {
    'moving': (('Hareket etmek', 'Moving'), ('moving', 'sprinting')), 'interval': (('Belirli aralıklarla', 'On a timer'), ()), 'presence': (('Presence\'a düşman girmesi', 'Enemies in Presence'), ()),
    'hit_taken': (('Hit almak', 'Being Hit'), ('hit_taken', 'enemy_hit', 'damage_taken', 'thorns')), 'kill': (('Düşman öldürmek', 'Killing an enemy'), ('kill', 'enemy_dies', 'killing_blow')), 'shatter': (('Shatter', 'Shatter'), ('shatter',)),
    'crit': (('Critical Hit', 'Critical Hit'), ('crit',)), 'hit': (('Vurmak (Hit)', 'Hitting'), ('hit',)), 'freeze': (('Freeze', 'Freeze'), ('freeze',)), 'ignite': (('Ignite', 'Ignite'), ('ignite',)), 'shock': (('Shock', 'Shock'), ('shock',)),
    'block': (('Block', 'Block'), ('block',)), 'evade': (('Evade', 'Evade'), ('evade', 'deflect')), 'stun': (('Heavy Stun', 'Heavy Stun'), ('heavy_stun', 'stun')), 'dodge': (('Dodge Roll', 'Dodge Roll'), ('dodge',)),
    'mana_spent': (('Mana harcamak', 'Spending Mana'), ('mana_spent',)), 'self': (('Kendine hasar', 'Hurting yourself'), ('self_hit', 'self_damage')),
}
DEFENCES = {
    'armour': (('Armour', 'Armour'), r'\bArmour\b'), 'evasion': (('Evasion', 'Evasion'), r'Evasion|\bEvade\b'), 'es': (('Energy Shield', 'Energy Shield'), r'Energy Shield'), 'ward': (('Runic Ward', 'Runic Ward'), r'Runic Ward'),
    'block': (('Block', 'Block'), r'\bBlock'), 'deflect': (('Deflection', 'Deflection'), r'Deflect'), 'life': (('Life ve yenilenme', 'Life and recovery'), r'\bLife\b'),
    'mom': (('Mana\'nın Life\'ı koruması', 'Mana before Life'), r'from Mana before Life'), 'resist': (('Resistance', 'Resistance'), r'\+[^.]*Resistances?|maximum [^.]*Resistances?'), 'avoid': (('Hasar azaltma', 'Less damage taken'), r'(?:less|reduced) [^.]*[Dd]amage taken|Damage taken [^.]*(?:Recoup|before)|take \d+% less'),
    'manarec': (('Mana yenilenmesi', 'Mana recovery'), r'Mana Regeneration|[Rr]ecover [^.]*Mana|Regenerate [^.]*Mana|Mana Leech|Leech[^.]*Mana|Recoup[^.]*Mana'), 'as': (('Hasarı başka türe çevirip alma', 'Damage taken as another type'), r'[Dd]amage (?:from Hits )?(?:is )?taken as|taken as (?:Cold|Fire|Lightning|Chaos|Physical)'),
    'ailment': (('Durum etkisi koruması', 'Ailment protection'), r'Ailment Threshold|chance to Avoid [^.]*(?:Ailment|Ignit|Chill|Fr[eo]|Shock|Poison|Bleed)|(?:Immun\w+|[Cc]annot be) (?:to )?(?:Ignit|Chill|Fr[eo]|Shock|Poison|Bleed)|reduced (?:Duration of [^.]*on you|[^.]*Duration on you|Effect of [^.]*on you)'),
    'stun': (('Stun koruması', 'Stun protection'), r'Stun Threshold|[Cc]annot be (?:Light |Heavy )?Stunned|Stun Recovery'),
}
# Life kaybettiren, sana hasar veren ya da korumayı azaltan satır savunma önerilmez.
NOT_GUARD = re.compile(r'\b[Ll]ose\b|\b[Tt]ake \d|Sacrific|[Rr]eserv|cannot (?:Recover|Regenerate|gain)|\bno (?:Life|Mana|Armour|Evasion|Energy)|costs? Life|taken by|Enem(?:y|ies) (?:you|have|take)|Minion|Totem|Allies|[Ii]nstead')
# Savunma türü ne zaman işe yarar, neyi karşılamaz: oyun sözlüğünün tanımlarından kısaltma.
WHEN_USEFUL = {
    'armour': ('Physical Hit\'lere karşı; çok büyük tek vuruşta etkisi azalır. Zamanla hasara işlemez.', 'Against Physical Hits; weaker against one very big Hit. Does nothing against damage over time.'), 'evasion': ('Hit\'lerden kaçma şansıdır; kaçamadığın Hit tam vurur.', 'A chance to avoid Hits; a Hit you do not evade lands in full.'),
    'es': ('Hasar Life\'tan önce ona gelir; dolması için bir süre hasar almamalısın.', 'Damage hits it before Life; it needs a while without damage to recharge.'), 'ward': ('Life\'tan önce hasar alan ek bir katman.', 'An extra layer that takes damage before Life.'),
    'block': ('Yalnız bloklanabilen Hit\'lere karşı; zamanla hasarı durdurmaz.', 'Only against Hits that can be blocked; does not stop damage over time.'), 'deflect': ('Bazı Hit\'lerin hasarını azaltma şansı; zamanla hasara işlemez.', 'A chance to take less damage from some Hits; does nothing against damage over time.'),
    'life': ('Her hasar türüne karşı; vuruşu küçültmez, daha çok dayanmanı ya da toparlanmanı sağlar.', 'Against every damage type; it does not shrink the hit, it lets you survive or recover.'), 'mom': ('Hasarın bir kısmını Mana öder: Mana bitince işe yaramaz, skill\'lerinle aynı Mana\'yı paylaşır.', 'Mana pays part of the damage: it stops when Mana runs out and shares that Mana with your skills.'),
    'resist': ('Yalnız adı yazan hasar türüne karşı; üst sınırı vardır.', 'Only against the named damage type; it has a cap.'), 'avoid': ('Satırda yazan koşul sağlandığında alınan hasarı azaltır.', 'Lowers the damage you take while the condition in the line holds.'),
    'manarec': ('Mana harcayan skill\'leri ve Mana\'dan alınan hasarı sürdürmeye yarar; tek büyük vuruşu durdurmaz.', 'Keeps Mana skills and damage taken from Mana going; does not stop one big hit.'), 'as': ('Alınan hasarı başka türe çevirir: o türe karşı direncin yüksekse yararlıdır.', 'Turns the damage you take into another type: useful if you resist that type better.'),
    'ailment': ('Freeze, Shock, Ignite gibi durumlara karşı; vuruşun hasarını azaltmaz.', 'Against states such as Freeze, Shock and Ignite; does not lower the damage of the hit.'), 'stun': ('Yakın dövüşte ve uzun animasyonlu skill\'lerde kesilmemeni sağlar; hasarı azaltmaz.', 'Keeps melee and slow skills from being interrupted; does not lower damage.'),
}
# Durum etkisi satırı yalnız adını yazdığı duruma karşı korur: olay -> (Türkçe, İngilizce)
AILMENT_NAMES = {'freeze': 'Freeze', 'chill': 'Chill', 'shock': 'Shock', 'ignite': 'Ignite', 'poison': 'Poison', 'bleed': 'Bleeding', 'electrocute': 'Electrocute', 'curse': 'Curse'}
ONLY_AILMENT = ('Yalnız {0} etkisine karşı. Öteki durum etkilerini ve vuruşun kendi hasarını azaltmaz.', 'Only against {0}. It does not lower other ailments or the damage of the hit itself.')
THRESHOLD = ('Eşik yükseldikçe Elemental vuruşların sana durum etkisi verme ihtimali ve üstündeki Freeze / Electrocute birikimi azalır (oyun sözlüğü). Poison ve Bleeding için bir şey yazmıyor; vuruşun hasarını azaltmaz.', 'A higher threshold makes Elemental hits less likely to apply their ailment and lowers the Freeze / Electrocute buildup you receive (game glossary). It says nothing about Poison or Bleeding and does not lower the damage of the hit.')
ONLY_RESIST = ('Yalnız {0} hasarına karşı; üst sınırı vardır. Öteki türlere işlemez.', 'Only against {0} damage; it has a cap. Does nothing against other types.')
RESOURCES = {
    'max_mana': ('Mana', ('max_mana', 'mana_spent')), 'max_life': ('Life', ('max_life', 'life_spent')), 'energy_shield': ('Energy Shield', ('energy_shield',)), 'spirit': ('Spirit', ('spirit',)), 'rage': ('Rage', ('rage',)),
    'power': ('Power Charge', ('power',)), 'frenzy': ('Frenzy Charge', ('frenzy',)), 'endurance': ('Endurance Charge', ('endurance',)), 'infusion': ('Infusion', ('fire_infusion', 'cold_infusion', 'lightning_infusion')),
    'glory': ('Glory', ('glory',)), 'combo': ('Combo', ('combo',)), 'corpse': ('Corpse', ('corpse',)), 'flask': ('Flask Charge', ('flask',)), 'charm': ('Charm Charge', ('charm',)), 'str': ('Strength', ('str',)), 'dex': ('Dexterity', ('dex',)), 'int': ('Intelligence', ('int',)),
}
FOCUS = {'map': ('Harita', 'Maps'), 'boss': ('Boss', 'Boss')}

# ---------- kendiliğinden çalışan etkilerin grupları (Walking Simulator) ----------
BEHAVIOUR = {
    'moving': ('Hareket ettikçe tetiklenen', 'Triggered as you move'), 'interval': ('Belirli aralıklarla tetiklenen', 'Triggered on a timer'), 'presence': ('Presence içindeki düşmanlara etki eden', 'Affects enemies in your Presence'),
    'hit_taken': ('Hit alındığında çalışan', 'Works when you are Hit'), 'kill': ('Düşman öldürüldüğünde çalışan', 'Works when an enemy is killed'), 'corpse': ('Ceset gerektiren', 'Needs a Corpse'),
    'setup': ('Ön hazırlık ya da kaynak birikimi gerektiren', 'Needs setup or a stored resource'), 'support': ('Kendi başına öldürmeyen, yalnız destekleyen', 'Does not kill on its own, only supports'),
}
ANSWERS = {      # soru -> {cevap: (Türkçe, İngilizce)}; 'unknown' her soruda vardır
    'skill': {'use': ('Evet, bu bir skill\'e bağlı: önce onu kullanmalısın.', 'Yes, it belongs to a skill you have to use first.'), 'no': ('Hayır, kendiliğinden çalışır.', 'No, it works on its own.'), 'hit': ('Hayır, ama düşmanın sana vurması gerekir.', 'No, but an enemy has to hit you.'), 'kill': ('Evet: ilk düşmanı öldürecek bir hasarın olmalı.', 'Yes: something of yours has to kill the first enemy.'),
              'setup': ('Hayır, ama önce hazırlık ister.', 'No, but it needs setup first.')},
    'first': {'self': ('Bu etkinin kendi hasarı var; ilk düşmanı öldürmeye yetip yetmediği bilinmiyor.', 'The effect deals its own damage; whether that is enough to kill the first enemy is unknown.'),
              'other': ('Başka bir hasar kaynağı gerekir.', 'You need another source of damage.')},
    'corpse': {'yes': ('Evet. İlk cesedi başka bir hasarın bırakmalı: öldürdüğün düşman ceset bırakır, Shatter olan bırakmaz.', 'Yes. Another source of damage has to leave the first one: enemies you kill leave a Corpse, Shattered ones do not.'), 'no': ('Hayır.', 'No.')},
    'spend': {'yes': ('Evet: {0}', 'Yes: {0}'), 'no': ('Metninde harcanan bir kaynak yok.', 'Its text spends no resource.')},
    'steady': {'moving': ('Hareket ettiğin sürece.', 'As long as you keep moving.'), 'timer': ('Evet, {0} saniyede bir.', 'Yes, every {0} seconds.'), 'presence': ('Düşman Presence\'ında durduğu sürece.', 'As long as the enemy stays in your Presence.'),
               'event': ('Hayır, yalnız olay gerçekleştiğinde.', 'No, only when the event happens.'), 'setup': ('Hayır, biriktirdiğin kaynak bitince durur.', 'No, it stops when the stored resource runs out.')},
    'boss': {'yes': ('Çalışabilir: ölen düşman ya da ceset istemez.', 'It can work: it needs no dying enemy or Corpse.'), 'hit': ('Boss sana vurdukça çalışabilir.', 'It can work whenever the boss hits you.'),
             'no': ('Tek başına duran boss\'ta çalışmaz; ölen düşman ya da ceset ister.', 'It does nothing against a lone boss; it needs a dying enemy or a Corpse.'), 'some': ('Hazırlığı dövüş içinde yapabilirsen çalışabilir.', 'It can work if you can set it up during the fight.')},
}
QUESTIONS = {'skill': ('Skill kullanmak gerekiyor mu?', 'Do you have to use a skill?'), 'first': ('İlk düşmanı ne öldürecek?', 'What kills the first enemy?'), 'corpse': ('Ceset gerekiyor mu?', 'Does it need a Corpse?'),
             'spend': ('Kaynak tüketiliyor mu?', 'Does it spend a resource?'), 'steady': ('Etki sürekli mi?', 'Is the effect continuous?'), 'boss': ('Tek hedefli boss\'ta çalışabilir mi?', 'Can it work on a lone boss?')}
UNKNOWN = ('Bilinmiyor: oyun metninden anlaşılmıyor.', 'Unknown: the game text does not say.')

# ---------- cümleden niyet (katlanmış metinde aranır; yapay zekâ yok) ----------
# (desen, ne ekler). Aynı cümleden birden çok niyet çıkar; tek bir sözcük eşleşmesi sonuç sayılmaz, zinciri explore.py kurar.
INTENTS = [
    (r'yuru(?:r|ye|me|du|dukce)|gezer|gezin|dolas|hareket et|hareket halinde|kosar(?:ken|ak)|\bwalk|while moving|moving around|run around', {'style': 'walking', 'trigger': 'moving'}),
    (r'tek tus|tek buton|tek (?:bir )?skill|one button|single button|one skill|1 button', {'style': 'one'}),
    (r'vuruldu|vurulunca|vurulurken|hasar al(?:di|in|ir)|dayak y|bana vur|when (?:i am |i\'m |im |you are )?(?:being )?hit\b|get(?:ting)? hit|taking (?:damage|hits)|hits? me', {'style': 'thorns', 'trigger': 'hit_taken'}),
    (r'thorns|diken', {'style': 'thorns'}),
    (r'kendiliginden|otomatik|tetikle|automatic|auto ?trigger|on its own|by itself|\btrigger', {'style': 'trigger'}),
    (r'\bcombo|kombo', {'style': 'combo'}), (r'minion|minyon|\bordu|yaratik cagir|summon|\barmy\b', {'style': 'minion'}), (r'\btotem', {'style': 'totem'}),
    (r'zehir|poison', {'style': 'poison'}), (r'kanama|kanat(?:a|i|ma)|bleed', {'style': 'bleed'}), (r'yak(?:a|i|ma|mak|sin)|yanan|tutus|ignit|burn', {'style': 'ignite'}),
    (r'dondur|donmus|donan|donma|freez|frozen|shatter|parcala', {'style': 'freeze'}), (r'kritik|\bcrit', {'style': 'crit'}),
    (r'oldurdukce|oldurunce|olunce|olen dusman|oldukce|on kill|when (?:i |you )?kill|killed enem|kills? enem|as i kill', {'trigger': 'kill'}),
    (r'zincirleme|chain(?:ed|ing)? (?:explo|react)|chain reaction', {'style': 'chain'}),
    (r'(?:strength|guc) (?:birik|stack|uzerinden|ile hasar)|strength stack', {'style': 'str'}), (r'(?:dexterity|ceviklik) (?:birik|stack|uzerinden)|dexterity stack', {'style': 'dex'}), (r'(?:intelligence|zeka) (?:birik|stack|uzerinden)|intelligence stack', {'style': 'int'}),
    (r'mana (?:uzerinden|birik|ile hasar|stack|ne kadar|artt?ikca|arttir)|mana\w* hasar|(?:damage|scale|stack)\w*[^.]* (?:my |with |from |using )?mana|mana stack', {'style': 'mana', 'resource': 'max_mana'}),
    (r'(?:life|can) (?:uzerinden|birik|stack|ile hasar)|life stack|(?:damage|scale)\w*[^.]* (?:my |with |from )life', {'style': 'life', 'resource': 'max_life'}),
    (r'nitelik|attribute stack', {'style': 'attribute'}),
    (r'dayanikli|\btank|olmek istemi|zor ol|olmeyen|saglam|surviv|tanky|sturdy|durable|hard to kill|don.?t (?:want to )?die', {'style': 'tank'}),
    (r'harita|\bmaps?\b|kalabalik|\bpacks?\b', {'focus': 'map'}), (r'\bboss|patron', {'focus': 'boss'}), (r'hizli (?:farm|gez|temizle)|speed ?farm|fast farm', {'style': 'speed'}),
    (r'\bblok|\bblock', {'defence': 'block'}), (r'energy shield', {'defence': 'es'}), (r'evasion|kacinma', {'defence': 'evasion'}), (r'\barmour\b|\bzirh', {'defence': 'armour'}),
    (r'\brage\b|\bofke', {'resource': 'rage'}), (r'power charge', {'resource': 'power'}), (r'frenzy', {'resource': 'frenzy'}), (r'endurance', {'resource': 'endurance'}), (r'\bspirit\b', {'resource': 'spirit'}), (r'\bglory\b', {'resource': 'glory'}), (r'infusion', {'resource': 'infusion'}),
    (r'ceset|corpse', {'resource': 'corpse'}),
    (r'\bcold\b|soguk|\bbuz', {'damage': 'Cold'}), (r'\bfire\b|\bates', {'damage': 'Fire'}), (r'lightning|yildirim|simsek', {'damage': 'Lightning'}), (r'\bchaos\b|\bkaos', {'damage': 'Chaos'}), (r'physical|fiziksel', {'damage': 'Physical'}),
]
INTENTS = [(re.compile(p), out) for p, out in INTENTS]
BLAST = re.compile(r'patla|explo|infilak|blow up')
# Silah adları: Türkçe ve günlük İngilizce karşılıkları (katlanmış). Uzun olan önce denenir.
WEAPON_WORDS = [
    (r'(?:iki|cift|2) elli? (?:topuz|gurz|cekic)|two.?hand(?:ed)? mace', ['Two Hand Mace']), (r'tek elli? (?:topuz|gurz|cekic)|one.?hand(?:ed)? mace', ['One Hand Mace']), (r'topuz|gurz|cekic|\bmaces?\b|\bhammer', ['One Hand Mace', 'Two Hand Mace']),
    (r'(?:iki|cift|2) elli? kilic|two.?hand(?:ed)? sword', ['Two Hand Sword']), (r'tek elli? kilic|one.?hand(?:ed)? sword', ['One Hand Sword']), (r'kilic|\bswords?\b', ['One Hand Sword', 'Two Hand Sword']),
    (r'(?:iki|cift|2) elli? balta|two.?hand(?:ed)? axe', ['Two Hand Axe']), (r'tek elli? balta|one.?hand(?:ed)? axe', ['One Hand Axe']), (r'balta|\baxes?\b', ['One Hand Axe', 'Two Hand Axe']),
    (r'quarterstaff|savas asasi|uzun sopa', ['Quarterstaff']), (r'tatar yayi|arbalet|crossbow', ['Crossbow']), (r'\byay(?:la|li|ini|i)?\b|\bbows?\b|\bokcu', ['Bow']), (r'mizrak|\bspears?\b', ['Spear']), (r'hancer|\bdaggers?\b', ['Dagger']), (r'\bpence\b|\bclaws?\b', ['Claw']),
    (r'\bflails?\b', ['Flail']), (r'talisman|tilsim', ['Talisman']), (r'\bwands?\b|degnek', ['Wand']), (r'\bstaff\b|\basa(?:yla|li|si)?\b', ['Staff']), (r'sceptre|scepter', ['Sceptre']),
]
WEAPON_WORDS = [(re.compile(p), kinds) for p, kinds in WEAPON_WORDS]
# Cümlede geçip aramaya bir şey katmayan sözcükler (katlanmış kökler).
FILLER = re.compile(r'^(?:bir|ve|ile|icin|cok|en|de|da|bu|su|o|ben|benim|bana|ki|gibi|olan|olsun|olus\w*|ister\w*|istiyor\w*|istedi\w*|yap\w*|kullan\w*|oyna\w*|kur\w*|ver\w*|art\w*|dusman\w*|build\w*|hasar\w*|uzerinden|the|a|an|and|with|to|want|i|my|me|of|on|in|for|that|make|play|use|using|build|enem\w*|damage|deal\w*|do|is|are|very|when|while|vurmak|elli?|iki|tek|skill\w*|tus\w*|oyun\w*|have|get|would|like|kill\w*|oldur\w*)$')
