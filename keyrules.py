"""Keystone Danışmanı'nın sözlüğü: kural değiştiren satırlar ne verir, ne alır, ne ister. Yalnız veri; hesap keystones.py'dedir.

Burada hiçbir keystone, eşya ya da skill adı YOKTUR: her kural satırın kendi kalıbına bakar, bu yüzden aynı satırı veren eşyada da geçerlidir.
Yeni yamada tanınmayan satır "okunamadı" diye söylenir, tahmin edilmez.

TOKENS: bir build'in sahip olabileceği şeyler. (ad TR, ad EN, kimlik mi, nereden gelir TR, nereden gelir EN)
  kimlik: olmaması "küçük bir eksik" değil, başka bir build demektir (totem, minion, silah türü). Kimlik olmayan eksik, bir eşya ya da pasifle tamamlanabilir.
RULES: (kalıp, işaret, konu, TR, EN, {asks, hurts, gives, kills, swap})
  işaret: gain kazanç · perm izin · swap kural değişimi · price bedel · guard bu build'e özel olmayan koruma
  asks : kazancın işe yaraması için metnin istediği (zorunlu); boşluk = ve, | = veya
  rests: metin istemez, ama build artık bunun üstünde durur: miktarı yetmeli (havuz ya da geri kazanım). Bilinmiyorsa karşılanmış sayılmaz
  over : yalnız bu türden BİRDEN ÇOK skill'in varsa işe yarar (ek hak, tek skill'le boşta kalır)
  helps: işi kolaylaştıran yollar; hiçbiri zorunlu değildir, biri kapalıysa ötekiler çözümdür
  hurts: bedelin dokunduğu şey (build'de yoksa bedel hissedilmez) · kills: tümüyle duran şey · gives: ortaya çıkan şey
  swap : duran şeyin yerine başkası geliyor
"""
import re

TOKENS = {
    'attack': ('Attack skill\'i', 'an Attack skill', True, 'Ana skill\'in Attack olmalı.', 'Your main skill must be an Attack.'),
    'spell': ('Spell skill\'i', 'a Spell skill', True, 'Ana skill\'in Spell olmalı.', 'Your main skill must be a Spell.'),
    'fire_spell': ('Fire Spell', 'a Fire Spell', True, 'Fire etiketli bir Spell.', 'A Spell with the Fire tag.'),
    'storm_spell': ('Storm ya da Plant Spell\'i', 'a Storm or Plant Spell', True, 'Storm ya da Plant etiketli bir Spell.', 'A Spell with the Storm or Plant tag.'),
    'minion': ('Minion skill\'i', 'a minion skill', True, 'Bir minion skill\'i.', 'A minion skill.'),
    'companion': ('Companion', 'a Companion', True, 'Bir Companion skill\'i.', 'A Companion skill.'),
    'totem': ('Totem skill\'i', 'a totem skill', True, 'Bir totem skill\'i.', 'A totem skill.'),
    'curse': ('Curse skill\'i', 'a Curse skill', False, 'Yardımcı skill olarak bir Curse.', 'A Curse as a helper skill.'),
    'grenade': ('Grenade skill\'i', 'a Grenade skill', True, 'Bir Grenade skill\'i.', 'A Grenade skill.'),
    'invocation': ('Invocation skill\'i', 'an Invocation skill', True, 'Bir Invocation (Meta) skill\'i ve içine bir Spell.', 'An Invocation (Meta) skill with a Spell inside.'),
    'bleed': ('Bleeding', 'Bleeding', True, 'Bleeding veren bir skill, support ya da eşya.', 'A skill, support or item that inflicts Bleeding.'),
    'ignite': ('Ignite', 'Ignite', False, 'Ignite veren bir vuruş.', 'A hit that can Ignite.'),
    'poison': ('Poison', 'Poison', True, 'Poison veren bir skill, support ya da eşya.', 'A skill, support or item that inflicts Poison.'),
    'wither': ('Withered', 'Withered', False, 'Withered uygulayan bir skill ya da support.', 'A skill or support that applies Withered.'),
    'chaos_hit': ('Chaos vuruşu', 'a Chaos hit', False, 'Son hasarında Chaos olan bir vuruş.', 'A hit whose final damage has Chaos.'),
    'dot': ('Zamanla hasar', 'damage over time', False, 'Poison, Bleeding, Ignite ya da saniye başına hasar.', 'Poison, Bleeding, Ignite or damage per second.'),
    'crit': ('Kritik vuruş yatırımı', 'critical hit investment', False, 'Critical Hit Chance ya da Critical Damage Bonus satırları.', 'Critical Hit Chance or Critical Damage Bonus lines.'),
    'nonfire': ('Fire dışı hasar', 'non-Fire damage', False, 'Fire dışında bir hasar türü.', 'A damage type other than Fire.'),
    'manacost': ('Mana bedeli olan skill', 'a skill with a Mana cost', False, 'Mana harcayan bir skill.', 'A skill that costs Mana.'),
    'mana': ('Büyük Mana havuzu', 'a large Mana pool', False, '"+X to maximum Mana" ve "increased maximum Mana" satırları.', '"+X to maximum Mana" and "increased maximum Mana" lines.'),
    'mana_back': ('Mana yenilenmesi', 'Mana recovery', False, 'Mana Regeneration, Mana Leech ya da öldürmeyle Mana.', 'Mana Regeneration, Mana Leech or Mana on kill.'),
    'life_back': ('Life geri kazanımı', 'Life recovery', False, 'Life Regeneration, Leech, vuruş, öldürme, Recoup ya da flask: hangisi olduğu fark etmez.', 'Life Regeneration, Leech, on hit, on kill, Recoup or a flask: any of them will do.'),
    'life_pool': ('Life havuzu', 'a Life pool', False, '"+X to maximum Life" satırları.', '"+X to maximum Life" lines.'),
    'life_regen': ('Life Regeneration', 'Life Regeneration', False, '"Life Regeneration per second" satırları.', '"Life Regeneration per second" lines.'),
    'life_leech': ('Life Leech', 'Life Leech', False, '"Leech ... Damage as Life" satırları (yüzük, eldiven, silah) ya da leech support\'u.', '"Leech ... Damage as Life" lines (ring, gloves, weapon) or a leech support.'),
    'life_flask': ('Life flask', 'a Life flask', False, 'Kemerinde bir Life flask.', 'A Life flask on your belt.'),
    'life_other': ('Başka Life kazanımı', 'other Life recovery', False, 'Vuruş, öldürme ya da Recoup ile Life.', 'Life on hit, on kill or by Recoup.'),
    'es': ('Energy Shield', 'Energy Shield', False, 'Energy Shield\'lı zırh, focus ve "+X to maximum Energy Shield".', 'Armour or a focus with Energy Shield, and "+X to maximum Energy Shield".'),
    'recharge': ('Energy Shield Recharge', 'Energy Shield Recharge', False, 'Energy Shield\'ın kendiliğinden dolması.', 'Energy Shield refilling by itself.'),
    'es_regen': ('Energy Shield Regeneration', 'Energy Shield Regeneration', False, 'Energy Shield yenileyen satırlar.', 'Lines that regenerate Energy Shield.'),
    'armour': ('Armour', 'Armour', False, 'Armour tabanlı zırhlar.', 'Armour pieces with an Armour base.'),
    'evasion': ('Evasion', 'Evasion', False, 'Evasion tabanlı zırhlar.', 'Armour pieces with an Evasion base.'),
    'deflect': ('Deflection', 'Deflection', False, '"Deflection Rating" satırları.', '"Deflection Rating" lines.'),
    'rage': ('Rage', 'Rage', False, 'Rage kazandıran bir skill, support ya da pasif.', 'A skill, support or passive that gives Rage.'),
    'rage_spend': ('Rage harcayan skill', 'a skill that spends Rage', False, 'Rage tüketen bir skill.', 'A skill that consumes Rage.'),
    'charge': ('Charge', 'Charges', False, 'Power, Frenzy ya da Endurance Charge kazandıran ve kullanan parçalar.', 'Pieces that gain and use Power, Frenzy or Endurance Charges.'),
    'infusion': ('Elemental Infusion', 'Elemental Infusions', False, 'Infusion Remnant yaratan bir skill ya da support.', 'A skill or support that creates Infusion Remnants.'),
    'spirit': ('Spirit', 'Spirit', False, 'Boş Spirit.', 'Free Spirit.'),
    'reserve': ('Sürekli açık (Spirit ayıran) skill', 'a persistent skill that reserves Spirit', False, 'Aura ya da herald gibi bir skill.', 'A skill such as an aura or herald.'),
    'charm': ('Charm', 'Charms', False, 'Kemerdeki charm\'lar.', 'Charms on your belt.'),
    'lowlife': ('Low Life\'ta kalmak', 'staying on Low Life', False, 'Life\'ını %35 ya da altında tutmanın bir yolu.', 'A way to keep your Life at or below 35%.'),
    'threshold': ('Energy Shield\'a bağlı Stun ya da Ailment Threshold satırı', 'a Stun or Ailment Threshold line based on Energy Shield', False, '"maximum Energy Shield" kadar eşik ekleyen satırlar.', 'Lines that add part of "maximum Energy Shield" to a threshold.'),
    'amulet': ('Güçlü bir kolye', 'a strong amulet', False, 'Satırları minion\'lara yarayan bir kolye.', 'An amulet whose lines help minions.'),
    'party': ('Yakınında müttefik', 'allies nearby', False, 'Parti ya da charge kullanan minion.', 'A party, or minions that use charges.'),
    'w_heavy': ('İki elli Axe, Mace ya da Sword', 'a two-handed Axe, Mace or Sword', True, 'İki elli bir melee silah.', 'A two-handed melee weapon.'),
    'w_talisman': ('Talisman', 'a Talisman', True, 'Ana elinde Talisman.', 'A Talisman in your main hand.'),
    'w_bow': ('Yay', 'a Bow', True, 'Ana elinde yay.', 'A Bow in your main hand.'),
    'w_martial': ('Martial silah', 'a martial weapon', True, 'Ana elinde martial bir silah.', 'A martial weapon in your main hand.'),
    'w_none': ('Boş eller', 'empty hands', True, 'İki elinin de boş olması ve Quarterstaff skill\'leri.', 'Both hands empty, and Quarterstaff skills.'),
    'offhand': ('Boşalan ikinci el', 'the freed off hand', False, 'İkinci eline bir silah ya da kalkan.', 'A weapon or shield for your off hand.'),
}
# Aynı silah setinde birlikte olamayanlar.
EXCLUSIVE = ('w_heavy', 'w_talisman', 'w_bow', 'w_none')
D = r'\(?[\d.,-]+\)?'


def R(pattern, sign, topic, tr, en, asks='', hurts='', gives='', kills='', swap=False, rests='', helps='', over=''):
    return {'re': re.compile(pattern), 'sign': sign, 'topic': topic, 'say': (tr, en), 'asks': [part.split('|') for part in asks.split()], 'hurts': hurts.split(), 'gives': gives.split(), 'kills': kills.split(), 'swap': swap, 'rests': rests.split(), 'helps': helps.split(), 'over': over}


RULES = (
    # --- hasar türü ---
    R(rf'^{D}% of Damage Converted to (\w+) Damage$', 'swap', 'type', 'Hasarının büyük kısmı {1} olur: seni artık {1} artıran satırlar büyütür.', 'Most of your damage becomes {1}: from now on {1} lines are what scale you.', asks='attack|spell', gives='fire'),
    R(r'^Deal no Non-(\w+) Damage$', 'price', 'type', '{1} dışındaki hasarın sıfırlanır; dönüşmeyen kısım kaybolur.', 'All your damage other than {1} becomes zero; whatever is not converted is lost.', hurts='nonfire', kills='nonfire'),
    R(r'^(\w+) Spells Convert 100% of (\w+) Damage to (\w+) Damage$', 'swap', 'type', '{1} Spell\'lerinin {2} hasarı {3} olur; {2} artıran satırlar o kısma artık işlemez.', 'The {2} damage of your {1} Spells becomes {3}; lines that raise {2} no longer apply to it.', asks='fire_spell', gives='nonfire chaos_hit'),
    R(r'Contributes to (?:Flammability and )?Ignite Magnitudes?$', 'gain', 'ignite', 'Dönüşen hasar yine Ignite kurabilir.', 'The converted damage can still build Ignite.', asks='fire_spell'),
    R(r'^Ignite inflicted with \w+ Spells deals (\w+) Damage instead of (\w+) Damage$', 'swap', 'ignite', 'Ignite {2} yerine {1} hasarı verir: düşmanın {1} direnci önem kazanır.', 'Ignite deals {1} instead of {2}: the enemy\'s {1} resistance is what matters.', asks='fire_spell ignite'),
    R(r'^Withered you inflict also increases Chaos Hit Damage Taken$', 'gain', 'wither', 'Withered artık Chaos vuruşlarını da büyütür.', 'Withered now makes your Chaos hits bigger too.', asks='wither chaos_hit'),
    R(r'^(?:You )?[Dd]eal no Damage over Time$', 'price', 'dot', 'Poison, Bleeding, Ignite ve saniye başına hasar veren her şey durur.', 'Poison, Bleeding, Ignite and everything that deals damage per second stops.', hurts='dot', kills='dot poison bleed ignite'),
    R(r'^Bleeding you inflict is Aggravated$', 'gain', 'bleed', 'Bleeding, düşman kıpırdamasa da tam hasar verir.', 'Bleeding deals its full damage even when the enemy stands still.', asks='bleed'),
    R(r'^Base Bleeding Duration is 1 second$', 'price', 'bleed', 'Bleeding çok kısa sürer: hasarı sürdürmek için sık vurmalısın.', 'Bleeding is very short: you must hit often to keep it up.', hurts='bleed'),
    R(rf'^{D}% more Magnitude of Bleeding you inflict$', 'gain', 'bleed', 'Her Bleeding daha büyük hasar verir.', 'Every Bleeding deals more damage.', asks='bleed'),
    # --- kritik, isabet ---
    R(r'^Accuracy Rating is Doubled$', 'gain', 'accuracy', 'Attack\'ların çok daha az ıskalar; Accuracy satırlarına ihtiyacın azalır.', 'Your Attacks miss far less; you need fewer Accuracy lines.', asks='attack'),
    R(r'^Never deal Critical Hits$', 'price', 'crit', 'Kritik şansı ve kritik hasarı veren her satır boşa gider.', 'Every line that gives critical chance or critical damage does nothing.', hurts='crit', kills='crit'),
    # --- Mana, Life, bedel ---
    R(r'^You have no Mana$', 'price', 'mana', 'Mana havuzun kalkar: Mana\'ya bağlı hasar, savunma ve yenilenme durur.', 'Your Mana pool is gone: damage, defence and recovery based on Mana stop.', hurts='mana mana_back', kills='mana mana_back manacost'),
    R(r'^Skill Mana Costs Converted to Life Costs$', 'swap', 'cost', 'Skill\'lerini Life ile ödersin: Mana aramaktan kurtulursun, ama Life\'ını geri alabilmen gerekir.', 'You pay for skills with Life: you no longer look for Mana, but you must be able to recover Life.', asks='manacost', rests='life_back', helps='life_regen life_leech life_other life_flask'),
    R(r'^All Damage is taken from Mana before Life$', 'gain', 'mana', 'Mana havuzun ikinci bir can olur: hasar önce ondan gider.', 'Your Mana pool becomes a second life bar: damage takes it first.', asks='mana', hurts='manacost', rests='mana mana_back'),
    R(rf'^{D}% less Mana Recovery Rate$', 'price', 'mana', 'Mana daha yavaş dolar; hem bedelleri hem gelen hasarı karşılaması zorlaşır.', 'Mana refills more slowly, so paying costs and absorbing damage both get harder.', hurts='mana_back manacost', rests='mana_back'),
    R(r'^Convert 100% of maximum Energy Shield to maximum Mana$', 'swap', 'mana', 'Energy Shield\'ın Mana olur: Energy Shield veren satırlar artık Mana havuzunu büyütür.', 'Your Energy Shield becomes Mana: Energy Shield lines now grow your Mana pool.', asks='es', gives='mana', kills='es recharge es_regen', swap=True),
    R(r'^Mana Costs are Doubled$', 'price', 'cost', 'Her skill iki kat Mana ister.', 'Every skill costs twice the Mana.', hurts='manacost', rests='mana_back'),
    # --- Life kazanımı ---
    R(rf'^{D}% more amount of Life Leeched$', 'gain', 'leech', 'Life Leech daha çok Life verir.', 'Life Leech gives more Life.', asks='life_leech'),
    R(r'^Life Leech is Converted to Energy Shield Leech$', 'swap', 'leech', 'Emdiğin Life yerine Energy Shield dolar; Life Leech\'e bağlı satırlar Life vermez.', 'What you leech refills Energy Shield instead of Life; lines that rely on Life Leech give no Life.', asks='life_leech es', kills='life_leech', swap=True),
    R(rf'^Leech Life {D}% less quickly$', 'price', 'leech', 'Emilen Life daha yavaş gelir: ani hasarda geç yetişir.', 'Leeched Life arrives more slowly, which is late against burst damage.', hurts='life_leech'),
    R(r'^Cannot Recover Life other than from Leech$', 'price', 'life', 'Life Regeneration, flask, vuruş ve öldürmeyle gelen Life tamamen durur.', 'Life Regeneration, flasks, and Life on hit or on kill stop completely.', hurts='life_regen life_flask life_other', kills='life_regen life_flask life_other', rests='life_leech'),
    R(r'^Life Leech effects are not removed when Unreserved Life is Filled$', 'gain', 'leech', 'Life\'ın doluyken de emme sürer: hasar yediğin an hazır olur.', 'Leech keeps running at full Life, so it is ready the moment you take damage.', asks='life_leech'),
    R(r'^Excess Life Recovery from Regeneration is applied to Energy Shield$', 'swap', 'es', 'Life\'ın doluyken Life Regeneration, Energy Shield\'ını doldurur.', 'While your Life is full, Life Regeneration refills your Energy Shield.', asks='life_regen es', gives='es_regen'),
    R(r'^Life Recharges instead of Energy Shield$', 'swap', 'life', 'Kısa süre hasar almayınca Energy Shield yerine Life kendiliğinden dolar.', 'After a short time without damage your Life refills by itself instead of your Energy Shield.', asks='life_pool', gives='life_other', kills='recharge', swap=True),
    R(rf'^{D}% less Life Recovery from Flasks$', 'price', 'flask', 'Life flask\'ların daha az iyileştirir.', 'Your Life flasks heal less.', hurts='life_flask'),
    R(r'^Maximum Life is 1$', 'price', 'life', 'Life veren bütün satırlar boşa gider; seni yalnız Energy Shield (ya da başka bir havuz) korur.', 'Every Life line does nothing; only Energy Shield (or another pool) protects you.', hurts='life_pool', kills='life_pool life_other life_flask', rests='es', helps='recharge es_regen'),
    R(r'^Immune to Chaos Damage and Bleeding$', 'gain', 'immune', 'Chaos hasarı ve Bleeding sana işlemez: Chaos Resistance aramana gerek kalmaz.', 'Chaos damage and Bleeding do nothing to you: you no longer need Chaos Resistance.', asks='es'),
    # --- Energy Shield ---
    R(r'^Energy Shield does not Recharge$', 'price', 'es', 'Energy Shield kendiliğinden dolmaz; başka bir yenileme yolu gerekir.', 'Energy Shield no longer refills by itself; you need another way to recover it.', hurts='recharge', kills='recharge', swap=True, helps='es_regen'),
    R(r'Physical Damage prevented Recouped as Energy Shield', 'gain', 'es', 'Armour\'un durdurduğu Physical hasarın bir kısmı Energy Shield olarak döner.', 'Part of the Physical damage your Armour prevents comes back as Energy Shield.', asks='armour es'),
    R(r'^You cannot Recover Energy Shield from Regeneration$', 'price', 'es', 'Energy Shield Regeneration durur.', 'Energy Shield Regeneration stops.', hurts='es_regen', kills='es_regen'),
    R(r'^You cannot Recover Energy Shield to above Armour$', 'price', 'es', 'Energy Shield\'ın, Armour değerinden yukarı dolmaz.', 'Your Energy Shield never refills above your Armour value.', hurts='es'),
    R(r'Energy Shield to your Stun or Ailment Threshold.*maximum Mana.*instead$', 'swap', 'threshold', 'Energy Shield\'dan eşik veren satırlar bunun yerine Mana\'ndan verir.', 'Lines that take a threshold from Energy Shield take it from Mana instead.', asks='mana threshold'),
    # --- zırh, kaçınma ---
    R(r'^Converts all Evasion Rating to Armour$', 'swap', 'armour', 'Bütün Evasion\'ın Armour olur: hiç kaçınmazsın ama her Physical vuruşu küçültürsün.', 'All your Evasion becomes Armour: you never evade, but you reduce every Physical hit.', asks='evasion', gives='armour', kills='evasion deflect', swap=True),
    R(r'^Chance to Evade is Unlucky$', 'price', 'evasion', 'Vuruşlardan daha seyrek kaçınırsın.', 'You evade hits less often.', hurts='evasion'),
    R(r'^Chance to Deflect is Lucky$', 'gain', 'deflect', 'Deflect daha sık gerçekleşir.', 'You Deflect more often.', asks='deflect'),
    R(rf'^Hits against you have {D}% more Critical Damage Bonus$', 'price', 'defence', 'Düşmanın kritik vuruşları seni daha çok yaralar.', 'Critical hits against you hurt more.'),
    R(r'^Cannot be Light Stunned$', 'guard', 'stun', 'Küçük sersemletmeler skill\'ini kesmez.', 'Small stuns never interrupt you.'),
    R(r'^Hits taken while Sprinting only cause', 'guard', 'stun', 'Koşarken seni yere düşürmek zorlaşır.', 'It is harder to knock you down while sprinting.'),
    R(r'^Movement Speed bonus from Sprinting is halved$', 'price', 'move', 'Koşarken daha az hızlanırsın.', 'Sprinting speeds you up less.'),
    R(r'^Dodge Roll cannot Avoid Damage$', 'price', 'dodge', 'Yuvarlanmak hasardan kaçırmaz; zamanlama yerine dayanıklılık gerekir.', 'Rolling no longer avoids damage; you need toughness instead of timing.'),
    R(rf'^Take {D}% less Damage from Hits while Dodge Rolling$', 'guard', 'dodge', 'Yuvarlanırken gelen vuruşlar küçülür.', 'Hits are smaller while you roll.'),
    R(rf'^Take {D}% less Damage over Time if', 'guard', 'dottaken', 'Yeni başlayan zamanla hasar (yanma, zehir) az yaralar.', 'Fresh damage over time (burning, poison) hurts less.'),
    R(rf'^Take {D}% more Damage over Time if', 'price', 'dottaken', 'Üzerinde uzun kalan zamanla hasar daha çok yaralar.', 'Damage over time that stays on you hurts more.'),
    R(r'^You have no Spirit$', 'price', 'spirit', 'Spirit ayıran hiçbir skill açamazsın (aura, herald, kalıcı minion).', 'You cannot use any skill that reserves Spirit (auras, heralds, persistent minions).', hurts='reserve', kills='spirit reserve'),
    R(r'^Base Maximum (\w+) is', 'gain', 'pool', 'Yeni bir koruma havuzu alırsın: {1}.', 'You get a new protective pool: {1}.', gives='nightguard'),
    R(r'to Maximum (\w+) per Level$', 'gain', 'pool', 'Bu havuz seviyenle büyür.', 'That pool grows with your level.'),
    R(r'^If you would lose Energy Shield or Life from taking Damage, Reserve that much \w+ instead', 'gain', 'pool', 'Yediğin hasar önce bu havuzdan karşılanır.', 'Damage you take is covered by that pool first.'),
    R(r'^(?:\w+ )?(?:reservation )?lasts? (?:for )?\d+ seconds?|Reservation lasts', 'price', 'pool', 'Ayrılan kısım birkaç saniye geri gelmez: arka arkaya vuruşlarda havuz biter.', 'The reserved part does not return for a few seconds, so quick hits in a row empty the pool.'),
    # --- Rage, Charge, Infusion ---
    R(rf'^{D}% more Maximum Rage$', 'gain', 'rage', 'Daha çok Rage biriktirirsin.', 'You can hold more Rage.', asks='rage rage_spend'),
    R(r'^Regenerate \d+ Rage per second', 'gain', 'rage', 'Rage harcadıkça kendiliğinden dolar.', 'Rage refills by itself as you spend it.', asks='rage rage_spend'),
    R(r'^No Rage effect$', 'price', 'rage', 'Rage\'in kendi hasar artışı kalkar; Rage yalnız harcanacak bir kaynak olur.', 'Rage gives no damage by itself any more; it is only a resource to spend.', hurts='rage'),
    R(r'^If you would gain a Charge, Allies in your Presence gain that Charge instead$', 'swap', 'charge', 'Kazandığın Charge\'lar sana değil yanındakilere gider.', 'Charges you gain go to those near you, not to you.', asks='charge party', hurts='charge', kills='charge'),
    R(r'^Gain (\w+) Charges instead of (\w+) Charges$', 'swap', 'charge', '{2} Charge yerine {1} Charge kazanırsın: build\'in hangisini kullanıyorsa ona göre iyi ya da kötüdür.', 'You gain {1} Charges instead of {2} Charges: good or bad depending on which one your build uses.', asks='charge'),
    R(r'^Create (\w+) Infusion Remnants instead of (\w+)$', 'swap', 'infusion', '{2} Infusion yerine {1} Infusion oluşur.', 'You create {1} Infusions instead of {2}.', asks='infusion'),
    # --- skill sınıfları ---
    R(rf'Spells deal {D}% more damage$', 'gain', 'skill', 'Bu skill\'lerin hasarı büyür.', 'These skills deal more damage.', asks='storm_spell'),
    R(rf'Spells cost {D}% less$', 'gain', 'skill', 'Bu skill\'leri daha ucuza kullanırsın.', 'These skills are cheaper to use.', asks='storm_spell'),
    R(rf'Spells have {D}% less duration$', 'price', 'skill', 'Yerde çok daha kısa kalırlar: toplam hasarları ve alan kontrolleri azalabilir.', 'They last far shorter, which can lower their total damage and control.', hurts='storm_spell'),
    R(r'^Your Totem Limit is doubled$', 'gain', 'totem', 'Aynı anda iki kat totem dikersin.', 'You can have twice as many totems.', asks='totem spirit'),
    R(r'^No Charge requirement for placing Totems$', 'gain', 'totem', 'Totem dikmek için Charge biriktirmen gerekmez.', 'You need no Charges to place totems.', asks='totem'),
    R(r'^Totems reserve \d+ Spirit each$', 'price', 'spirit', 'Her totem Spirit ayırır: aura ve minion\'larla aynı havuzu paylaşır.', 'Each totem reserves Spirit, from the same pool as your auras and minions.', hurts='spirit reserve'),
    R(r'^All bonuses from Equipped Amulet apply to your Minions instead of you$', 'swap', 'minion', 'Kolyen seni değil minion\'larını güçlendirir; kolyedeki Life, direnç ve nitelik sana gelmez.', 'Your amulet helps your minions, not you; its Life, resistance and attributes no longer reach you.', asks='minion amulet', hurts='amulet'),
    R(r'^You can have two Companions of different types$', 'perm', 'companion', 'Aynı anda iki farklı Companion taşıyabilirsin.', 'You can have two different Companions at once.', asks='companion spirit', over='companion'),
    R(rf'^{D}% more Reservation Efficiency of Companion Skills$', 'gain', 'spirit', 'Companion\'lar daha az Spirit ayırır.', 'Companions reserve less Spirit.', asks='companion'),
    R(rf'^{D}% less Reservation Efficiency of (?:non-Companion )?Skills$|^Non-Minion Skills have {D}% less Reservation Efficiency$', 'price', 'spirit', 'Öteki sürekli açık skill\'lerin daha çok Spirit ister.', 'Your other persistent skills need more Spirit.', hurts='reserve'),
    R(rf'^{D}% less Spirit$', 'price', 'spirit', 'Spirit\'in azalır: açık tuttuğun skill\'ler sığmayabilir.', 'You have less Spirit: your persistent skills may not fit.', hurts='reserve spirit'),
    R(r'^Your Companions use your Life Flasks when reaching Low Life$', 'gain', 'companion', 'Companion\'ın ölmeden önce senin Life flask\'ınla iyileşir; flask yükün de ona gider.', 'Your Companion heals with your Life flask before it dies; it also uses up your flask charges.', asks='companion life_flask'),
    R(r'^You can apply an additional Curse$', 'gain', 'curse', 'Bir düşmana aynı anda bir Curse daha koyarsın.', 'You can put one more Curse on an enemy.', asks='curse', over='curse'),
    R(r'^Double Activation Delay of Curses$', 'price', 'curse', 'Curse\'ler iki kat geç etki eder: hızlı ölen düşmanda yetişmeyebilir.', 'Curses take twice as long to start, which may be too late on enemies that die fast.', hurts='curse'),
    R(r'^Invocation Skills instead Trigger Spells every \d+ seconds$', 'swap', 'trigger', 'Invocation, içindeki Spell\'leri sen basmadan düzenli aralıkla kullanır.', 'Invocations use the Spells inside at a steady pace, without you pressing them.', asks='invocation'),
    R(r'^Invocation Skills cannot gain Energy while Triggering Spells$', 'price', 'trigger', 'Tetikleme sürerken Energy dolmaz; arada boşluk oluşur.', 'No Energy is gained while it triggers, so there is a gap in between.', hurts='invocation'),
    R(rf'^Invoked Spells consume {D}% less Energy$', 'gain', 'trigger', 'Aynı Energy ile daha çok Spell çıkar.', 'The same Energy triggers more Spells.', asks='invocation'),
    R(r'^You can use Grenade Skills with any Main Hand Martial Weapon$', 'perm', 'weapon', 'Grenade için Crossbow gerekmez.', 'Grenades no longer need a Crossbow.', asks='grenade w_martial'),
    R(r'^Grenade Skills require consuming \d+ Mana Flask charges$', 'price', 'flask', 'Her Grenade Mana flask yükü yer: flask yükü kazanman gerekir.', 'Every Grenade eats Mana flask charges, so you need a way to gain them.', hurts='grenade'),
    # --- kuşanma izinleri ---
    R(r'^You can equip a non-Unique Sceptre while wielding a Talisman$', 'perm', 'weapon', 'Talisman\'ın yanına Rare bir Sceptre takabilirsin.', 'You can hold a Rare Sceptre beside your Talisman.', asks='w_talisman offhand'),
    R(r'^You can equip a Wand while wielding a Bow$', 'perm', 'weapon', 'Yayın yanına Wand takabilirsin; sadağın yerini alır.', 'You can hold a Wand beside your Bow; it takes the place of the quiver.', asks='w_bow offhand'),
    R(rf'^{D}% less bonuses gained from Equipped Wand$', 'price', 'weapon', 'Wand\'in satırları yarım işler.', 'The lines of the Wand count for less.'),
    R(r'^You can wield Two-Handed Axes, Maces and Swords in one hand$', 'perm', 'weapon', 'İki elli melee silahı tek elde taşır, öteki eline bir silah ya da kalkan alırsın.', 'You hold a two-handed melee weapon in one hand and use a weapon or shield in the other.', asks='w_heavy offhand'),
    R(r'^(?:Triple|Double) Attribute requirements of Martial Weapons$', 'price', 'attribute', 'Silahların nitelik gereksinimi katlanır.', 'The attribute requirements of your weapons are multiplied.', hurts='w_martial'),
    R(r'^Inherent Life granted by Strength is halved$', 'price', 'life', 'Strength\'ten gelen Life yarıya iner.', 'You get half the Life from Strength.', hurts='life_pool'),
    R(r'^Can Attack as though using a Quarterstaff while both', 'perm', 'weapon', 'Silahsızken Quarterstaff skill\'lerini kullanırsın.', 'You can use Quarterstaff skills without a weapon.', asks='w_none'),
    R(r'Base Unarmed \w+ damage replaced with damage based on', 'gain', 'weapon', 'Vuruşunun taban hasarı silahtan değil skill seviyesinden gelir.', 'The base damage of your hit comes from the skill level, not from a weapon.', asks='w_none'),
    R(r'Attack Speed per \d+ Item Evasion', 'gain', 'speed', 'Zırhlarındaki Evasion saldırı hızı verir.', 'Evasion on your armour pieces gives attack speed.', asks='w_none evasion'),
    R(r'Critical Hit Chance per \d+ Item Energy Shield', 'gain', 'crit', 'Zırhlarındaki Energy Shield kritik şansı verir.', 'Energy Shield on your armour pieces gives critical chance.', asks='w_none es'),
    # --- flask, charm, low life ---
    R(r'^Cannot use Charms$', 'price', 'flask', 'Charm\'ların hiçbiri çalışmaz: donma, zehir ve benzeri etkilere başka çözüm gerekir.', 'None of your charms work: you need another answer to freeze, poison and the like.', hurts='charm', kills='charm'),
    R(rf'^{D}% more Recovery from Flasks$', 'gain', 'flask', 'Life ve Mana flask\'ların daha çok doldurur.', 'Your Life and Mana flasks restore more.', gives='life_flask'),
    R(rf'^Deal {D}% (?:more|increased) Damage .*when on Low Life$', 'gain', 'lowlife', 'Low Life\'tayken vurulunca bir süre daha çok hasar verirsin.', 'When you are hit on Low Life you deal more damage for a while.', asks='lowlife'),
)
# Bir şartın önemi. Keystone'un metni istemiyorsa hiçbir şey "zorunlu" yazılmaz.
ROLES = {'must': ('Zorunlu koşul', 'Required'), 'invest': ('Önerilen yatırım', 'Suggested investment'), 'support': ('Olası destekleyici mekanik', 'Possible supporting mechanic'), 'other': ('Alternatif çözüm', 'Alternative solution'), 'ban': ('Yasaklanan mekanik', 'Forbidden mechanic')}
# Seçilen hedefe ters düşen bedel konuları.
GOAL_COST = {'tough': {'life', 'es', 'evasion', 'dodge', 'defence', 'dottaken', 'flask'}, 'fast': {'move', 'trigger', 'curse'}, 'boss': {'dodge', 'dottaken', 'defence'}, 'damage': {'dot', 'crit', 'type', 'skill'}}
# Simülasyonun "savunma" ve "bedel" başlıkları.
GUARD_TOPICS = {'life', 'es', 'armour', 'evasion', 'deflect', 'dodge', 'defence', 'stun', 'dottaken', 'immune', 'pool', 'threshold', 'leech', 'mana'}
SIGN = {'gain': ('Kazanç', 'Gain'), 'perm': ('İzin', 'Permission'), 'swap': ('Kural değişimi', 'Changed rule'), 'price': ('Bedel', 'Price'), 'guard': ('Genel koruma', 'General protection'), '': ('Okunamadı', 'Not understood')}
