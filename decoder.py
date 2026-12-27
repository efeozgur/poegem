"""Build Çözümleyici (/cozumle, POST /api/decode): içe aktarılmış bir build'in NEDEN çalıştığını açıklar.

"Path of Building hesaplar, Exilepedia anlamlandırır." İkinci bir mekanik motoru değildir: kuşanım, hasar, döngü ve çiftler Bench'in (bench.py) kullandığı
motordan gelir, bir satırın anlamını yalnız linerules okur. Buradaki tek yeni yöntem ÇIKARMA ölçümüdür: parça çıkarılıp build yeniden okunur, hangi mekaniğin
gerçekten kaybolduğuna bakılır (snapshot / fall). "Zorunlu" sözü ancak bu ölçümden sonra söylenir.
DPS, EHP, puan, yüzde ve fiyat yoktur; PoB'un kendi hesap sonuçları sunucuya hiç gelmez, arayüz onları kaynağıyla gösterir. Metin okumasıdır, oyunda denenmedi.
"""
import re

import conditions
import decoderoles
import discovery
import gearrules
import linerules
import mechrules as rules
import relevance

# Bir sonucun ne kadar güvenilir olduğu (arayüzde renk + yazı). Zincir en zayıf halkası kadar güvenilirdir.
TRUST = ('text', 'rule', 'conditional', 'verify', 'unknown', 'conflict')
CLASSES = ('blocker', 'enabler', 'scaling', 'trigger', 'defence', 'stats', 'resource', 'utility', 'flexible', 'luxury', 'redundant', 'uncertain')
OF_CONF = {'text': 'text', 'data': 'rule', 'rule': 'rule', 'possible': 'conditional', 'verify': 'verify'}
CHAIN = {'equip', 'link', 'resource', 'trigger', 'convert', 'scale'}         # kopunca "zincir bozuldu" denenler
STATS = {'attribute', 'resist', 'life', 'mana', 'es', 'armour', 'evasion', 'stun', 'accuracy', 'spirit', 'find', 'maxres', 'ward'}
MAX_TRIES = 40
TREE_VERSION = '1_0'          # verimizdeki pasif ağacın Path of Building'deki adı; oyun yaması gelince güncellenir (tools/update_data.py ile birlikte)
# amaç -> (ad TR, ad EN, ne işe yarar TR, ne işe yarar EN)
PURPOSE = {
    'grant': ('Skill / kural verir', 'Grants a skill or rule', 'Eşya sana bunu kendisi verir; gem ya da pasif harcamazsın.', 'The item gives you this by itself; you spend no gem or passive.'),
    'trigger': ('Tetikleme', 'Trigger', 'Bir olay olunca başka bir etkiyi sen basmadan çalıştırır.', 'Runs another effect by itself when an event happens.'),
    'minion': ('Minion', 'Minion', 'Minion\'larını etkiler, kendi vuruşunu değil.', 'Affects your minions, not your own hits.'),
    'totem': ('Totem', 'Totem', 'Totem\'lerini etkiler.', 'Affects your totems.'),
    'penetration': ('Düşman savunmasını aşma', 'Enemy defence', 'Düşmanın direncini ya da zırhını azaltır; saldırı satırıdır.', 'Lowers or ignores enemy resistance or armour; an offensive line.'),
    'convert': ('Hasar dönüşümü', 'Conversion', 'Hasarın türünü değiştirir; hangi hasar artışlarının işlediğini belirler.', 'Changes the damage type, which decides what scales it.'),
    'gain': ('Ek hasar (gain as extra)', 'Gain as extra', 'Var olan bir değere göre üstüne ayrıca hasar ekler.', 'Adds more damage on top, based on a value you already have.'),
    'level': ('Gem seviyesi', 'Gem level', 'Skill\'inin seviyesini yükseltir: kendi değerleri büyür.', 'Raises the level of your skill, so its own values grow.'),
    'crit': ('Kritik', 'Critical Hits', 'Kritik vuruşu sıklaştırır ya da güçlendirir.', 'Makes critical hits more frequent or stronger.'),
    'ailment': ('Durum etkisi', 'Ailment', 'Bir durum etkisini verir ya da güçlendirir.', 'Inflicts an ailment or makes it stronger.'),
    'stun': ('Stun koruması', 'Stun protection', 'Sersemletilmeni zorlaştırır ya da Stun ile ilgilidir.', 'Makes you harder to stun, or concerns Stun.'),
    'speed': ('Hız', 'Speed', 'Skill\'i daha sık kullandırır.', 'Lets you use the skill more often.'),
    'added': ('Eklenen hasar', 'Added damage', 'Vuruşuna düz hasar ekler.', 'Adds flat damage to your hits.'),
    'taken': ('Alınan hasar', 'Damage taken', 'Sana gelen hasarı azaltır ya da başka yere aktarır.', 'Lowers the damage you take or moves it elsewhere.'),
    'maxres': ('Maksimum direnç', 'Maximum Resistance', 'Direncin üst sınırını oynatır.', 'Changes the cap of your resistance.'),
    'resist': ('Direnç', 'Resistance', 'O türden gelen hasarı azaltır.', 'Reduces the damage of that type.'),
    'damage': ('Hasar artışı', 'Damage increase', 'Belirtilen hasarı büyütür.', 'Raises the named damage.'),
    'area': ('Alan / projectile', 'Area / projectiles', 'Aynı anda daha çok düşmana ulaşmanı sağlar.', 'Lets you reach more enemies at once.'),
    'block': ('Block', 'Block', 'Bir Hit\'in hasarını tamamen durdurma şansı.', 'A chance to stop all damage of a Hit.'),
    'deflect': ('Deflect', 'Deflect', 'Hit hasarının bir kısmını savuşturma şansı.', 'A chance to deflect part of the damage of a Hit.'),
    'attribute': ('Nitelik', 'Attribute', 'Gem ve eşya gereksinimlerini karşılamana yardım eder.', 'Helps you meet gem and item requirements.'),
    'spirit': ('Spirit', 'Spirit', 'Sürekli açık skill\'lerin için yer ayırır.', 'Room for your persistent skills.'),
    'charge': ('Charge / özel kaynak', 'Charges / special resource', 'Bir kaynağı doldurur, harcar ya da ona bağlıdır.', 'Fills, spends or depends on a resource.'),
    'es': ('Energy Shield', 'Energy Shield', 'Life\'tan önce hasar alan kalkan.', 'A shield that takes damage before your Life.'),
    'evasion': ('Evasion', 'Evasion', 'Hit\'leri hiç yememe şansı.', 'A chance not to be Hit at all.'),
    'armour': ('Armour', 'Armour', 'Hit hasarını azaltır; kendiliğinden yalnız Physical\'a işler.', 'Reduces damage from Hits; by default only Physical.'),
    'ward': ('Runic Ward', 'Runic Ward', 'Ölümcül hasarı Life yerine karşılayan son koruma.', 'Last protection that absorbs fatal damage.'),
    'flask': ('Flask / charm', 'Flask / charm', 'Flask ya da charm\'larını etkiler.', 'Affects your flasks or charms.'),
    'mana': ('Mana', 'Mana', 'Mana havuzunu, yenilenmesini ya da bedelini etkiler.', 'Affects your Mana pool, recovery or costs.'),
    'life': ('Life', 'Life', 'Life havuzunu ya da yenilenmesini etkiler.', 'Affects your Life pool or recovery.'),
    'move': ('Hareket', 'Movement', 'Hareketini etkiler.', 'Affects your movement.'),
    'duration': ('Süre', 'Duration', 'Etkilerin ne kadar sürdüğünü değiştirir.', 'Changes how long effects last.'),
    'find': ('Ganimet / konfor', 'Loot / comfort', 'Savaşta işe yaramaz; ganimet ya da konfor satırıdır.', 'Does nothing in a fight; loot or comfort.'),
    'thorns': ('Thorns', 'Thorns', 'Sana vuran düşmana hasar geri döner.', 'Enemies that hit you take damage back.'),
    'accuracy': ('Accuracy', 'Accuracy', 'Attack\'larının isabet etme şansı.', 'The chance of your Attacks to land.'),
    'need': ('Gereksinim', 'Requirement', 'Eşya ya da gem gereksinimlerini değiştirir.', 'Changes item or gem requirements.'),
}
# Pasif ağaç grupları: amaç -> grup. Sıra arayüzdeki sıradır.
NODE_GROUPS = (('keystone', 'Keystone', 'Keystone'), ('scale', 'Hasara çevrilen kaynak', 'Resource turned into damage'), ('damage', 'Hasar', 'Damage'), ('ailment', 'Durum etkisi', 'Ailment'), ('speed', 'Hız', 'Speed'), ('crit', 'Kritik', 'Critical Hits'),
               ('minion', 'Minion', 'Minion'), ('defence', 'Savunma', 'Defence'), ('life', 'Life', 'Life'), ('mana', 'Mana', 'Mana'), ('es', 'Energy Shield', 'Energy Shield'), ('spirit', 'Spirit', 'Spirit'), ('recovery', 'Yenilenme', 'Recovery'),
               ('attribute', 'Nitelik', 'Attribute'), ('other', 'Diğer', 'Other'), ('connector', 'Bağlantı', 'Connector'))
GROUP_OF = {'penetration': 'damage', 'convert': 'damage', 'gain': 'damage', 'level': 'damage', 'added': 'damage', 'damage': 'damage', 'area': 'damage', 'accuracy': 'damage', 'totem': 'damage', 'charge': 'other', 'trigger': 'other', 'grant': 'other',
            'taken': 'defence', 'maxres': 'defence', 'resist': 'defence', 'block': 'defence', 'deflect': 'defence', 'evasion': 'defence', 'armour': 'defence', 'ward': 'defence', 'stun': 'defence'}
# Savunma katmanı -> (durdurduğu TR/EN, durdurmadığı TR/EN). Oyunun kendi sözlüğünden (data/keywords.json); sözlükte yazmayan şey yazılmaz.
LAYERS = {
    'armour': ('Hit hasarını azaltır; küçük Hit\'lerde daha etkilidir.', 'Reduces damage from Hits, more effective on smaller ones.', 'Kendiliğinden yalnız Physical\'a işler; zamanla gelen hasara (DoT) işlemez.', 'Physical only by default; it does nothing for damage over time.'),
    'evasion': ('Düşman Hit\'ini hiç yememe şansı verir.', 'A chance to avoid an enemy Hit completely.', 'Şanstır; isabet eden Hit\'in hasarını azaltmaz.', 'It is a chance; a Hit that lands is not reduced.'),
    'block': ('Gelen Hit\'in hasarını tamamen durdurur.', 'Stops all damage of the incoming Hit.', 'Stun\'ı yine yersin; sersemken ya da donmuşken çalışmaz, bazı boss skill\'leri Block edilemez.', 'You still take the Stun; no Block while Stunned or Frozen, and some boss skills cannot be blocked.'),
    'deflect': ('Savuşturulan Hit\'in hasarının bir kısmını önler.', 'Prevents part of the damage of a deflected Hit.', 'Şanstır; Hit\'in tamamını durdurmaz.', 'It is a chance and never stops the whole Hit.'),
    'es': ('Hasarı Life yerine o alır; bir süre hasar almazsan hızla dolar.', 'Takes damage instead of your Life and recharges when you are left alone.', 'Bleeding ve Poison onu atlar; Chaos hasarı iki kat götürür.', 'Bleeding and Poison bypass it; Chaos damage removes twice as much.'),
    'resist': ('Kendi türündeki hasarı üst sınıra kadar azaltır.', 'Reduces damage of its type, up to the maximum.', 'Physical hasara işlemez; üst sınırın üstü boşa gider.', 'Does nothing for Physical damage; anything above the maximum is wasted.'),
    'maxres': ('Direncin üst sınırını oynatır.', 'Moves the cap of your resistance.', 'Direncin sınırda değilse artışı hissedilmez.', 'A raise means nothing while your resistance is below the cap.'),
    'ward': ('Life\'ını bitirecek hasarı karşılar.', 'Absorbs damage that would finish your Life.', 'Hasar olmayan Life kaybını önlemez.', 'Does not protect against Life loss that is not damage.'),
    'stun': ('Sersemletilmeni zorlaştırır.', 'Makes you harder to stun.', 'Hasarı azaltmaz.', 'Does not reduce damage.'),
    'taken': ('Sana gelen hasarı azaltır ya da başka bir havuza aktarır.', 'Lowers the damage you take or moves it to another pool.', 'Yalnız satırda yazan hasara ve koşula işler.', 'Only for the damage and condition in the line.'),
    'life': ('Hasarı karşılayan asıl havuz.', 'The pool that takes the damage in the end.', 'Tek başına hasarı azaltmaz.', 'Does not reduce damage by itself.'),
}
LAYER_NAMES = {'life': ('Life', 'Life'), 'es': ('Energy Shield', 'Energy Shield'), 'armour': ('Armour', 'Armour'), 'evasion': ('Evasion', 'Evasion'), 'block': ('Block', 'Block'), 'deflect': ('Deflect', 'Deflect'), 'resist': ('Dirençler', 'Resistances'),
               'maxres': ('Maksimum direnç', 'Maximum Resistance'), 'taken': ('Alınan hasar', 'Damage taken'), 'ward': ('Runic Ward', 'Runic Ward'), 'stun': ('Stun koruması', 'Stun protection')}
COMPONENTS = (('added', 'Eklenen hasar', 'Added damage'), ('convert', 'Dönüşüm', 'Conversion'), ('gain', 'Ek hasar (gain as extra)', 'Gain as extra'), ('increased', 'Increased', 'Increased'), ('more', 'More', 'More'), ('crit', 'Kritik', 'Critical Hits'),
              ('speed', 'Hız', 'Speed'), ('ailment', 'Durum etkisi', 'Ailments'), ('penetration', 'Düşmanın savunması', 'Enemy defences'), ('area', 'Alan / projectile', 'Area / projectiles'), ('level', 'Gem seviyesi', 'Gem level'), ('trigger', 'Tetikleme', 'Trigger'), ('minion', 'Minion', 'Minion'), ('totem', 'Totem', 'Totem'))

# ---------- Configuration denetimi ----------
# PoB girdisinin adından (var) neyi varsaydığı. ('event', olay) build'de aranır, ('word', kelime) kendi satırlarında aranır, 'play' oynanışa bağlı, 'set' yalnız hesap ayarı, 'you' düşmanın sana yaptığı.
CONFIG_SET = re.compile(r'^quest|^enemy(?!Condition|Multiplier|InRF)|^resistancePenalty|Mode$|^EHP|^Disable|^ignore|BypassCD|^customMods|^delirious|^skill(?:Fork|Chain|Pierce)|Pvp|^monsterPower|^detonateDead|^EE|SizePreset|^EVBypass|Overlap|^conditionEnemyRareOrUnique|^warcryMode|^multiplierWarcryPower')
CONFIG_YOU = re.compile(r'^condition(?:Ignited|Shocked|Chilled|Frozen|Poisoned|Bleeding|Burning|Blinded|Scorched|Brittle|Sapped|Stunned|Been|HitBy|Taken|SelfChill|CanBe)|^multiplier(?:BeenHit|PoisonOnSelf|Stunned)|ResZero$')
CONFIG_EVENTS = [(re.compile(p), event) for p, event in (
    (r'HeavyStun', 'heavy_stun'), (r'Froze|Frozen|Freeze', 'freeze'), (r'Chill|Hoarfrost', 'chill'), (r'Shock', 'shock'), (r'Ignit|Burning', 'ignite'), (r'Bleed', 'bleed'), (r'Poison', 'poison'), (r'Electrocut', 'electrocute'), (r'Exposure', 'exposure'),
    (r'ArmourBro|ArmourBreak', 'armour_break'), (r'Pinned', 'pin'), (r'Parr', 'parried'), (r'PowerCharge', 'power'), (r'FrenzyCharge', 'frenzy'), (r'EnduranceCharge', 'endurance'), (r'Rage\b|Rage$|RageCount', 'rage'), (r'Combo', 'combo'), (r'Glory', 'glory'),
    (r'Corpse', 'corpse'), (r'Infusion|Infused', 'infusion'), (r'Curs', 'curse'), (r'Mark', 'mark'), (r'Stunned', 'stun'), (r'Block', 'block'), (r'Crit', 'crit'))]
CONFIG_WORDS = [(re.compile(p), word) for p, word in (
    (r'Onslaught', 'Onslaught'), (r'ArcaneSurge', 'Arcane Surge'), (r'UnholyMight', 'Unholy Might'), (r'ChaoticMight', 'Chaotic Might'), (r'Phasing', 'Phasing'), (r'Adrenaline', 'Adrenaline'), (r'Elusive', 'Elusive'), (r'Tailwind', 'Tailwind'), (r'Maim', 'Maim'), (r'Blind', 'Blind'),
    (r'Daze', 'Daze'), (r'Hinder', 'Hinder'), (r'Intimidat', 'Intimidat'), (r'Unnerv', 'Unnerv'), (r'Taunt', 'Taunt'), (r'Wither', 'Wither'), (r'Leech', 'Leech'), (r'Totem', 'Totem'), (r'Companion', 'Companion'), (r'[Mm]inion', 'Minion'), (r'Banner', 'Banner'), (r'Warcry', 'Warcry'),
    (r'Consecrated', 'Consecrated Ground'), (r'Shapeshift|DemonForm', 'Shapeshift|Demon Form'), (r'Archon', 'Archon'), (r'Fanaticism', 'Fanaticism'), (r'Lifetap', 'Lifetap'), (r'CriticalWeakness', 'Critical Weakness'), (r'Fortif', 'Fortif'), (r'Guard', 'Guard'), (r'Incision', 'Incision'),
    (r'Culled', 'Cull'), (r'Hazard', 'Hazard'), (r'Triggered', 'Trigger'), (r'Charm', 'Charm'), (r'Flask', 'Flask'), (r'Channel', 'Channel'), (r'Empower', 'Empower'), (r'Unbound', 'Unbound'), (r'Immobilised', 'Immobilis|Freeze|Pin|Heavy Stun|Electrocut'), (r'OpenWeakness', 'Open Weakness'))]
CONFIG_PLAY = re.compile(r'Moving|Stationary|Hit|Kill|Used|Attacked|Cast|DodgeRoll|FullLife|LowLife|FullMana|LowMana|HighMana|EnergyShield|CloseRange|Surrounded|Nearby|OpeningBlow|Sprinting|Reloaded|Presence|Current|Spent|Stealth|RunicWard|Isolated|TravelSkill|Seals|Stance|Stages?$')
CLASHES = (('conditionFullLife', 'conditionLowLife'), ('conditionFullMana', 'conditionLowMana'), ('conditionHighMana', 'conditionLowMana'), ('conditionFullEnergyShield', 'conditionLowEnergyShield'), ('conditionMoving', 'conditionStationary'), ('conditionEnemyFullLife', 'conditionEnemyLowLife'),
           ('conditionEnemyFrozen', 'conditionEnemyMoving'))


def bare(line):
    """Satırın sayılardan arınmış hali: iki satır yalnız değerce mi ayrılıyor sorusu için."""
    return re.sub(r'[+-]?\(?\d+(?:\.\d+)?(?:-\d+(?:\.\d+)?\))?', '#', line).strip().lower()


class Decoder(decoderoles.Roles):
    def __init__(self, bench, tree_version=''):
        self.b, self.d, self.ix, self.loop, self.tree_version = bench, bench.d, bench.ix, bench.loop, tree_version
        self.stones = {n['n']: {'text': n.get('s') or []} for n in (self.d.tree.get('nodes') or {}).values() if n.get('t') == 'keystone' and n.get('n')}
        self.catalog = {name: {bare(line) for line in u['lines']} for name, u in self.d.uniques.items()}

    # ---------- build'in o anki hali ----------
    def state(self, request, lang):
        """Motorun bir okuması: kuşanım, skill'ler, ana saldırı, döngü. Öneri üretmez."""
        load, char, ids, picks, skills, given = self.b.setup(request, lang)
        rows = [self.b.skill(p, load, char, skills, lang, light=True) for p in picks + given]
        main = self.b.main(picks, given, rows, load)
        load['sockets'] = self.b.sockets(main, picks)
        also = [p['s'] for p in picks + given if not main or p['s']['id'] != main['id']]
        loop = self.loop.plan(load, char, main, skills, lang, also) if main else None
        st = {'load': load, 'char': char, 'ids': ids, 'picks': picks, 'skills': skills, 'given': given, 'rows': rows, 'main': main, 'loop': loop, 'equip': self.d.gear.check(load, char, lang), 'lang': lang, 'minion': bool(main and self.owner(main, load, char) == 'minion'), 'assumed': request.get('assumed') or '',
                'kinds': {'Charm' if x.get('kind') == 'charm' else 'Flask' for x in request.get('extras') or [] if isinstance(x, dict) and x.get('kind') in ('flask', 'charm')}}
        st['dark'] = [self.b.dark(x, load, char, skills, lang) for x in load['shut']]          # kuralın kapattıkları: gösterilir, hiçbir mekaniğe katılmaz
        st['laws'] = self.laws(st)
        return st

    def snapshot(self, st):
        """{anahtar: {key, kind, name, text, line, by, conf}}: build'de gerçekten var olan mekanikler. by: onu sağlayan parçalar; biri kalkınca diğeri yeterse mekanik kaybolmaz."""
        lang, load, char, main, loop = st['lang'], st['load'], st['char'], st['main'], st['loop']
        t, out, all_ = (lambda tr, en: en if lang == 'en' else tr), {}, st['picks'] + st['given']
        n = 1 if lang == 'en' else 0

        def put(key, kind, name, text, by, line=None, conf='text', minor=False):
            row = out.setdefault(key, {'key': key, 'kind': kind, 'name': name, 'text': text, 'line': line, 'by': [], 'conf': conf, 'minor': minor})
            row['by'] += [b for b in ([by] if isinstance(by, str) else by) if b and b not in row['by']]
            if TRUST.index(conf) < TRUST.index(row['conf']):          # daha sağlam bir kaynak bulunduysa o gösterilir
                row.update(conf=conf, line=line, text=text)

        for part, hands in zip(('main', 'main2'), gearrules.SETS):
            big, other = (load.get(h) for h in hands)
            gift = self.d.gear.effects(load, hands).get('one_hand') if big and other else None
            if gift and big['type'] in gearrules.ONE_HANDED:
                put(f'equip:{part}', 'equip', f'{big["name"]} + {other["name"]}', t(f'{big["name"]} tek elde taşınır; {other["name"]} bu sayede yan ele takılır.', f'{big["name"]} is held in one hand, so {other["name"]} fits in the off hand.'), gift[0]['name'], self.ix.row(gift[1], lang, gift[0]['name']))
        for name, by in self.d.grants(load).items():
            stone = name in self.stones
            line = next((x for i, x in self.d.lines(load) if i == by and name in x), name)
            put(('keystone:' if stone else 'grant:') + name, 'keystone' if stone else 'grant', name, t(f'{by} bunu veriyor.', f'Granted by {by}.'), by, self.ix.row(line, lang, by))
        for i in load['items']:
            if i['slot'] == 'tree' and i['name'] in self.stones:
                put('keystone:' + i['name'], 'keystone', i['name'], t('Pasif ağaçtan alınmış.', 'Taken on the passive tree.'), t('Pasif ağaç', 'Passive tree'), self.ix.row((i['lines'] or [''])[0], lang, i['name']))
        for name, line in st['laws']:
            immune = decoderoles.IMMUNE.search(line)
            put(('immune:' if immune else 'law:') + line, 'immune' if immune else 'law', self.ix.row(line, lang)[1] or line, t('Bağışıklık: bu etki sana hiç işlemez.', 'Immunity: this does nothing to you at all.') if immune else t('Kural değişimi: bu değer başka bir değere dönüşür; eskisine bağlı satırlar durur.', 'Changed rule: this value turns into another one; lines that depend on the old one stop.') if linerules.flow(line) else t('Mutlak yasak: ona bağlı satırlar bu kural varken hiçbir şey yapmaz.', 'Absolute ban: lines that depend on it do nothing while this rule holds.') if linerules.ban(line) and not decoderoles.LAW.search(line) else t('Mutlak kural: başka satırlar bu değeri değiştiremez.', 'Absolute rule: other lines cannot change this value.'), name, self.ix.row(line, lang, name))
        for source, line, kind, pool in self.d.scaling(load):
            put(f'scale:{pool}>{kind}', 'scale', t(f'Maksimum {pool} → {kind or ""} hasar', f'Maximum {pool} → {kind or ""} damage').replace('  ', ' '), t(f'Maksimum {pool} büyüdükçe hasar büyür.', f'The more maximum {pool}, the more damage.'), source, self.ix.row(line, lang, source))
        for p, row in zip(all_, st['rows']):
            s = p['s']
            minor = bool(main) and s['name'] != main['name']          # yardımcı skill'in ayrıntısı: raporlarda ana skill'inki gösterilir
            if row['status'] in ('yes', 'set2'):
                put('skill:' + s['name'], 'skill', s['name'], t('Bu kuşanımla kullanılabiliyor.', 'Usable with this gear.'), p.get('by') or s['name'])
            if (s['use'] == 'triggered' or 'Meta' in s['tags']) and not s.get('host'):
                put('trigger:' + s['name'], 'trigger', s['name'], t('İçindeki skill\'leri çağırdığın şey kullanır, sen basmazsın.', 'What it summons uses the skills inside; you do not press them.') if s['type'] in ('Minion', 'Totem') else t('Sen basmadan, bir olayla çalışır.', 'Runs by itself on an event.'), p.get('by') or s['name'], self.ix.row(next((x for x in s['text'] if re.search(r'[Tt]rigger|Energy|when|every', x)), (s['text'] or [''])[0]), lang, s['name']))
            if s['type'] in ('Attack', 'Spell') and not self.d.hexes(s):
                damage = self.d.damage(s, load, char)
                for kind, to in damage['moved'].items():
                    by = [(name, line) for name, line in damage['lines'] if any(pattern.search(line) for pattern in (*discovery.ITEM_CONVERT, discovery.SPELL_CONVERT))]
                    if by:
                        put(f'convert:{s["name"]}:{kind}>{"+".join(to)}', 'convert', f'{s["name"]}: {kind} → {", ".join(to)}', t(f'Skill\'in {kind} hasarı dönüşüyor.', f'The {kind} damage of the skill is converted.'), [name for name, _ in by], self.ix.row(by[0][1], lang, by[0][0]), 'rule', minor)
                for kind in damage['types']:
                    put(f'damage:{s["name"]}:{kind}', 'damage', f'{s["name"]}: {kind}', t('Son hasarın türlerinden biri.', 'One of its final damage types.'), s['name'], None, 'rule', minor)
                for name, line in damage['lines']:
                    if discovery.EXTRA.match(line) or discovery.EACH.search(line):
                        put(f'gain:{s["name"]}:{bare(line)}', 'gain', f'{s["name"]}: ' + t('ek hasar', 'extra damage'), t('Vuruşuna ayrıca hasar ekliyor.', 'Adds extra damage to its hits.'), name, self.ix.row(line, lang, name), 'text', minor)
                for e in damage['effects']:
                    if e['ok']:
                        soft = e['from'] in ('natural', 'item') or e['how'] in ('chance', 'buildup')
                        put(f'ailment:{s["name"]}:{e["event"]}', 'ailment', f'{s["name"]}: {e["name"]}', e['text'][n], e['by'] or s['name'], self.ix.row(e['line'], lang, e['by'] or s['name']) if e['line'] else None, 'conditional' if soft else 'text', minor)
            for sup in row['supports']:
                if sup['fit'] in ('works', 'part', 'if', 'open', 'unsure') and not sup['bad']:
                    put(f'support:{s["name"]}:{sup["name"]}', 'support', f'{sup["name"]} → {s["name"]}', sup['fitWhy'], sup['name'], sup['line'], {'works': 'rule', 'part': 'rule', 'if': 'conditional', 'unsure': 'verify'}.get(sup['fit'], 'unknown'))
        minions = [p for p in all_ if self.minion(p['s'])]
        for name, line in self.d.lines(load) if minions else ():
            if linerules.purpose(line) == 'minion' and not linerules.drawback(line):
                put('scale:minion', 'scale', t('Minion güçlendirmeleri', 'Minion bonuses'), t('Bu satırlar senin vuruşunu değil, minion\'larının seviyesini, hasarını ya da canını büyütür.', 'These lines raise the level, damage or life of your minions, not your own hits.'), name, self.ix.row(line, lang, name))
        for p in st['picks']:                                       # meta gem, içindeki skill'leri kendisi kullanır
            meta = p['host'] and next((x['s'] for x in st['picks'] if x['s']['name'] == p['host'] and not x['host']), None)
            if meta:
                line = next((x for x in self.words(meta) if 'ocketed' in x), (self.words(meta) or [''])[0])
                put(f'trigger:{meta["name"]}>{p["s"]["plain"]}', 'trigger', f'{meta["name"]} → {p["s"]["plain"]}', t(f'{p["s"]["plain"]} bu gem\'in içinde: onu sen değil {meta["name"]} kullanır.', f'{p["s"]["plain"]} sits inside this gem: {meta["name"]} uses it, not you.'), [meta['name'], p['s']['name']], self.ix.row(line, lang, meta['name']))
        own = self.context(st)
        for name, line in self.loop.own(load):
            aim = linerules.purpose(line)
            if aim in linerules.GUARDING and linerules.role(line) == 'guard':
                put('guard:' + aim, 'guard', LAYER_NAMES[aim][n], LAYERS[aim][n], name, self.ix.row(line, lang, name), 'conditional' if re.search(r'\b(?:while|when|if|during|for each)\b', line) else 'text')
            if aim == 'trigger' and not line.startswith('Grants'):
                put('trigger:' + bare(line), 'trigger', line, t('Eşyanın kendi tetiklemesi.', 'The item\'s own trigger.'), name, self.ix.row(line, lang, name), 'conditional' if linerules.unmet(line, own) else 'text')
        types = self.d.damage(main, load, char)['types'] if main else []
        for pool in ('Mana', 'Life'):
            if self.fixed(pool, st):
                continue
            for row in self.loop.sustain(load, pool, types, lang)['sources']:
                if row['kind'] == 'cost' or linerules.unmet(row['line'][0], own):          # Attack'ı olmayana Attack leech'i kaynak değildir
                    continue
                put(f'sustain:{pool}:{row["kind"]}', 'sustain', f'{pool}: {row["name"]}', row['say'], row['by'], row['line'], 'conditional' if 'some' in (row['map'], row['boss']) or row['boss'] == 'no' else 'text')
        chosen = self.b.chosen(load, all_)
        for a, b, link in self.b.pairs(chosen):
            cls = self.ix.relation(link, (), [s['id'] for s in chosen])
            if cls not in ('incompatible', 'conflict', 'missing'):
                conf = 'verify' if cls == 'unverified' else 'conditional' if cls == 'conditional' else OF_CONF.get(link['conf'], 'rule')
                put(f'link:{a["name"]}>{b["name"]}:{link["event"]}', 'link', f'{a["name"]} → {b["name"]}', self.ix.say(link, link['made'].get('via') or a['name'], link['used'].get('via') or b['name'], lang), [a['name'], b['name']], self.ix.row(link['made']['line'], lang, a['name']), conf)
        for step in (loop or {'steps': []})['steps']:
            if step['role'] == 'state' and not loop['missing'] and not loop['suggested']:
                put('resource:' + step['event'], 'resource', step['name'], step['text'], [e['from'] for e in loop['edges'] if e['to'] == step['name']], next((e['line'] for e in loop['edges'] if e['to'] == step['name'] and e['line']), None), 'conditional')
        return out

    @staticmethod
    def minion(s):
        return not s.get('host') and (s['type'] == 'Minion' or 'Minion' in s['tags'])

    def words(self, s):
        """Skill'in açıklaması ve satırları (İngilizce)."""
        return [e.get('description') or '' for e in self.d.gems[s['gem']]['effects']] + s['text']

    def context(self, st):
        own = self.d.context(st['load'], st['char'], [p['s'] for p in st['picks'] + st['given']], st['lang'], self.b.socket_lines(st['picks']))
        return {**own, 'has': st['kinds']}

    @staticmethod
    def without(request, slot):
        """İsteğin, bir yuvası boş kopyası. slot: el adı ya da ('items' | 'extras', sıra)."""
        load = {**(request.get('loadout') or {})}
        if isinstance(slot, str):
            load.pop(slot, None)
            return Decoder.alive({**request, 'loadout': load})
        where, at = slot
        if where == 'items':
            load['items'] = [i for k, i in enumerate(load.get('items') or []) if k != at]
            return Decoder.alive({**request, 'loadout': load})
        return Decoder.alive({**request, 'extras': [i for k, i in enumerate(request.get('extras') or []) if k != at]})

    @staticmethod
    def worn_names(request):
        load = request.get('loadout') or {}
        return {(i if isinstance(i, str) else i.get('name') or i.get('base') or '') for i in [*(load.get(k) for k in discovery.SLOT_PARTS), *(load.get('items') or []), *(request.get('extras') or [])] if i}

    @staticmethod
    def alive(request):
        """Vereni (eşya ya da node) artık build'de olmayan skill de gider; içindekilerle birlikte."""
        names, nodes = Decoder.worn_names(request), {str(i) for i in request.get('nodes') or []}
        return {**request, 'skills': [r for r in request.get('skills') or [] if not r.get('giver') or (r['giver'][5:] in nodes if r['giver'].startswith('node:') else r['giver'][5:] in names)]}

    @staticmethod
    def wearable(st, number=1):
        """İki el birlikte tutulabiliyor mu. Yetmeyen nitelik ayrı bir sorundur, burada sayılmaz."""
        part = next((p for p in st['equip'] if p['set'] == number), None)
        return not part or sum(n['level'] == 'block' for n in part['notes']) <= sum(r['ok'] is False for r in part['needs'])

    def settle(self, request, st, was, lang):
        """Değişiklikten sonra silah + yan el birlikte takılamıyorsa yan el çıkar: (istek, durum, çıkan parça). Zincirleme kaybın ikinci halkası budur."""
        for number, hand in ((1, 'off'), (2, 'off2')):
            off = st['load'][hand]
            if off and self.wearable(was, number) and not self.wearable(st, number):
                less = self.without(request, hand)
                after = self.state(less, lang)
                if self.wearable(after, number):
                    return less, after, off['name']
        return request, st, ''

    @staticmethod
    def fall(before, after, skip=''):
        """Kaybolan mekanikler: yardımcı skill'lerin ayrıntısı ve aynı adın tekrarı (verilen skill + kullanılabilen skill) yazılmaz. skip: kendisi çiftin parçasıysa kuşanım satırı kayıp sayılmaz."""
        out, seen = [], set()
        for key, row in before.items():
            if key in after or row['minor'] or skip and row['kind'] == 'equip' and skip in row['name'].split(' + ') or row['name'] in seen:
                continue
            seen.add(row['name'])
            out.append(row)
        return out

    # ---------- satırın bu build'deki işi ----------
    def read_line(self, line, name, st, own, pools, types, kinds, lang, tags=()):
        """{line, aim, state, why, tags}. state: works | conditional | idle (bu build'de işe yaramıyor) | cost | unread (okunamadı, "etkisiz" denmez)."""
        n = 1 if lang == 'en' else 0
        t = lambda tr, en: en if n else tr
        row = {'line': self.ix.row(line, lang), 'aim': '', 'name': t('Okunamadı', 'Not understood'), 'state': 'unread', 'why': t('Bu satırı kural tablomuz tanımıyor; etkisiz olduğu anlamına gelmez.', 'Our rule table does not know this line; that does not mean it does nothing.'), 'needs': [], 'tags': list(tags)}
        if line in self.stones:
            return {**row, 'aim': 'grant', 'name': 'Keystone', 'state': 'works', 'why': t('Eşya bu keystone\'u veriyor: ', 'The item grants this keystone: ') + ' '.join(self.ix.row(x, lang)[1] or x for x in self.stones[line]['text'][:2])}
        aim = linerules.purpose(line)
        if aim and re.match(r'Allies in your Presence|Your? ?Allies', line) and any(self.minion(p['s']) for p in st['picks'] + st['given']):
            return {**row, 'aim': 'minion', 'name': 'Minion', 'state': 'works', 'why': t('"Allies" seni değil, yanındaki minion\'larını ve parti arkadaşlarını kapsar.', '"Allies" means your minions and party members nearby, not you.')}
        if not aim:
            return row
        label = PURPOSE[aim]
        row.update(aim=aim, name=label[n], state='works', why=label[2 + n])
        law = self.outlawed(line, aim, st)
        if law:
            row.update(state='idle', law=law[0], why=t(f'{law[0]} yüzünden boşa gidiyor: “{law[1]}”.', f'Wasted because of {law[0]}: “{law[1]}”.'))
            return row
        if aim == 'minion' and not any(self.minion(p['s']) for p in st['picks'] + st['given']):
            row.update(state='idle', why=t('Minion\'un yok; bu satır sende bir işe yaramaz.', 'You have no minions; this line does nothing for you.'))
            return row
        feed = gearrules.POOL_ADD.search(line)
        if gearrules.scaling([(name, line)]):
            pool = gearrules.scaling([(name, line)])[0][3]
            attack = 'Attack' in kinds or 'Attack' not in line
            row.update(state='works' if attack else 'idle', why=t(f'Maksimum {pool} değerini hasara çevirir. Build\'in büyüme yolu budur.', f'Turns maximum {pool} into damage. This is how the build grows.') if attack else t('Yalnız Attack\'lara işler; skill\'lerin arasında Attack yok.', 'Works on Attacks only and you have none.'))
            return row
        if linerules.drawback(line):
            row.update(state='cost', why=t('Bu eşyanın bedeli.', 'The price of this item.'))
            return row
        if feed and feed.group(1) in pools and line.startswith('+'):
            row.update(why=t(f'{feed.group(1)} bu build\'de hasara çevriliyor: bu satır hasarını da büyütür.', f'{feed.group(1)} is turned into damage in this build, so this line raises your damage too.'))
            return row
        needs = linerules.unmet(line, own)
        named = {k for k in discovery.DAMAGE if re.search(rf'\b{k}\b', line)} | (set(discovery.ELEMENTAL) if 'Elemental' in line else set())
        if aim in linerules.DAMAGING and aim not in ('convert', 'gain') and kinds:
            if not any(linerules.fits(line, kind) for kind in kinds):
                row.update(state='idle', why=t(f'Skill\'lerin {"/".join(sorted(kinds))}; bu satır onlara işlemez.', f'Your skills are {"/".join(sorted(kinds))}; this line does not work on them.'))
                return row
            deals = [p['s'] for p in st['picks'] + st['given'] if p['s']['type'] in kinds]
            outside = [linerules.within(line, s) for s in deals]
            if deals and all(w['miss'] for w in outside):
                word = ', '.join(dict.fromkeys(x for w in outside for x in w['miss']))
                row.update(state='idle', why=t(f'Yalnız {word} skill\'lerine işler; senin skill\'lerinden hiçbiri öyle değil.', f'It only works on {word} skills; none of yours is one.'))
                return row
            if named and types and not named & types and aim in ('damage', 'penetration'):
                row.update(state='idle', why=t(f'Sen {", ".join(k for k in discovery.DAMAGE if k in types)} vuruyorsun; bu satır başka bir türü büyütür.', f'You deal {", ".join(k for k in discovery.DAMAGE if k in types)}; this line raises another type.'))
                return row
        if needs:
            row.update(state='conditional', needs=needs, why=label[2 + n] + t(f' Çalışması için gereken: {", ".join(needs)}. Build\'de kaynağını bulamadık.', f' It needs: {", ".join(needs)}. We found no source of it in the build.'))
        elif re.search(r'\b(?:while|when|if|during|for each|Recently)\b', line):
            row.update(state='conditional', why=label[2 + n] + t(' Satırdaki koşul gerçekleşince.', ' Once the condition in the line happens.'))
        return row

    def reading(self, st):
        """Satır okurken gereken ortak bağlam: (own, pools, types, kinds)."""
        hits = [p['s'] for p in st['picks'] + st['given'] if p['s']['type'] in ('Attack', 'Spell') and not self.d.hexes(p['s']) and p['s'].get('who') != 'minion']          # minion'un kullandığı spell senin satırlarınla büyümez
        return self.context(st), {pool for _, _, _, pool in self.d.scaling(st['load'])}, {k for s in hits for k in self.d.damage(s, st['load'], st['char'])['types']}, {s['type'] for s in hits}

    # ---------- eşyalar ----------
    def pieces(self, request, load):
        """Kuşanılan her parça: [(yuva anahtarı, arayüz adı, motorun eşyası, istek konumu)]."""
        out = [(part, part, load[part], part) for part in discovery.SLOT_PARTS if load[part]]
        raw, rings, at = (request.get('loadout') or {}).get('items') or [], 0, iter(load['items'])
        for k, item in enumerate(raw[:12]):
            got = self.d.item({'name': item} if isinstance(item, str) else item)
            if not got:
                continue
            got = next(at, got)
            rings += got['slot'] == 'ring'
            part = str(item.get('part') or '')[:20] if isinstance(item, dict) else ''
            out.append((part or got['slot'] + (str(rings) if got['slot'] == 'ring' else ''), got['slot'], got, ('items', k)))
        for k, row in enumerate(request.get('extras') or []):        # jewel, üçüncü yüzük: motorun okuduğu hali (Bench.extras) sırayla aynıdır
            if row.get('kind') in ('jewel', 'ring', 'other') and any(isinstance(x, str) for x in row.get('lines') or []):
                name = str(row.get('name') or row.get('base') or row['kind'])[:80]
                lines = [str(x)[:300] for x in row['lines'] if isinstance(x, str)][:40]
                source = 'unique:' + name if 'unique:' + name in self.ix.sources else ''
                out.append((str(row.get('key') or f'{row["kind"]}{k}')[:20], row['kind'], {'name': name, 'base': str(row.get('base') or '')[:80], 'type': '', 'slot': 'jewel', 'lines': lines, 'source': source, 'pasted': True, 'req': {}}, ('extras', k)))
        return out

    def items(self, request, st, snap, lang):
        """Her eşya için: rol (çıkarma ölçümüyle), satırlarının işi, kime bağlı, kim ona bağlı."""
        t = lambda tr, en: en if lang == 'en' else tr
        own, pools, types, kinds = self.reading(st)
        tags, out, falls = request.get('tags') if isinstance(request.get('tags'), dict) else {}, [], {}
        for key, slot, item, where in self.pieces(request, st['load']):
            marks = tags.get(key) if isinstance(tags.get(key), dict) else {}
            lines = [self.read_line(line, item['name'], st, own, pools, types, kinds, lang, marks.get(line) or ()) for line in item['lines']]
            less = self.without(request, where)
            now = self.state(less, lang)
            less, now, fell = self.settle(less, now, st, lang) if not key.startswith('off') else (less, now, '')
            after = self.snapshot(now)
            lost = self.fall(snap, after, item['name'])
            spare = [row for k, row in snap.items() if k in after and item['name'] in row['by'] and row['kind'] in ('keystone', 'grant', 'scale', 'guard', 'sustain', 'immune', 'law')]
            falls[item['name']] = lost
            st.setdefault('falls', {}).setdefault(item['name'], set()).update(k for k in snap if k not in after)
            card = self.ix.card(item['source'], lang) if item['source'] in self.ix.sources else None
            classes, why = self.classify(item, key, lines, lost, fell, st, lang)
            hurt = list(dict.fromkeys(b for row in lost for b in row['by'] if b != item['name'] and row['kind'] in CHAIN | {'grant'} and b in {i['name'] for i in self.d.worn(st['load'])}))
            out.append({'key': key, 'slot': slot, 'name': item['name'] or item['base'] or item['type'], 'base': item['base'], 'type': item['type'], 'card': card, 'unique': bool(card), 'lines': lines, 'classes': classes, 'role': why, 'fell': fell,
                        'lost': [self.brief(row) for row in lost if row['kind'] != 'damage' or row['name'].startswith((st['main'] or {'name': '\0'})['name'])][:12], 'spare': [self.brief(row) for row in spare][:6], 'supports': hurt[:6],
                        'drift': self.drift(item, marks) if card else [], 'known': item['source'] in self.ix.sources or bool(item['base']),
                        'replace': t('Yerine gelen parça şu mekaniği de vermeli: ', 'A replacement must also give: ') + ', '.join(row['name'] for row in lost if row['kind'] in ('equip', 'keystone', 'grant', 'scale', 'convert', 'trigger'))[:300] if classes[0] in ('enabler', 'scaling', 'trigger') and any(row['kind'] in ('equip', 'keystone', 'grant', 'scale', 'convert', 'trigger') for row in lost)
                        else t('Verdiği bir mekanik kaybolmuyor; yerine konacak parçanın sayılarını Path of Building\'de karşılaştır.', 'No mechanic is lost; compare the numbers of a replacement in Path of Building.')})
        for row in out:                                          # tersten: bu eşyanın bir işi hangi başka parçaya bağlı
            row['needs'] = [name for name, lost in falls.items() if name != row['name'] and any(row['name'] in x['by'] and x['kind'] in CHAIN for x in lost)][:6]
        return out

    @staticmethod
    def brief(row):
        return {k: row[k] for k in ('key', 'kind', 'name', 'text', 'line', 'by', 'conf')}

    def classify(self, item, key, lines, lost, fell, st, lang):
        """Sınıf(lar) ve tek cümlelik rol. İlk sınıf asıl roldür. 'enabler' yalnız çıkarınca başka bir parça ya da skill çalışmaz olunca verilir."""
        t = lambda tr, en: en if lang == 'en' else tr
        kinds, main, out, say = {row['kind'] for row in lost}, st['main'], [], ''
        gave = [row for row in lost if row['kind'] in ('grant', 'skill') and row['by'] == [item['name']]]        # kendisinin verdiği skill
        broke = [row for row in lost if row['kind'] == 'skill' and row not in gave and key != 'main']               # silahsız kalan skill başka bir silahla yine çalışır
        deep = [row for row in lost if row['kind'] in ('equip', 'scale', 'convert') or row['kind'] == 'damage' and main and row['name'].startswith(main['name'])]
        if fell or 'equip' in kinds and 'one_hand' in self.d.gear.effects({**st['load'], 'items': [item] if key not in discovery.SLOT_PARTS else []}, ('main', 'off')) or any(main and row['name'] == main['name'] for row in broke + gave):
            out.append('enabler')
            say = t(f'Bu olmadan {fell} takılamaz; ona bağlı mekanikler de gider.', f'Without it {fell} cannot be worn, and everything tied to it goes too.') if fell else \
                t(f'Ana hasar skill\'in {main["name"]} buna bağlı.', f'Your main damage skill {main["name"]} depends on it.') if any(main and row['name'] == main['name'] for row in broke + gave) else t('Bu olmadan kuşanımın bugünkü hali mümkün değil.', 'Your current setup is impossible without it.')
        elif broke:
            out.append('enabler')
            say = t(f'Bu olmadan {", ".join(row["name"] for row in broke[:3])} kullanılamaz.', f'Without it {", ".join(row["name"] for row in broke[:3])} cannot be used.')
        if any(row['kind'] in ('scale', 'convert') for row in deep) or any(l['state'] == 'works' and l['aim'] in ('gain', 'convert') for l in lines) and deep:
            out.append('scaling')
            say = say or t(f'Hasarın buna dayanıyor: {deep[0]["name"]}.', f'Your damage rests on it: {deep[0]["name"]}.')
        elif key == 'main' and main and self.d.uses_weapon(main):
            out.append('scaling')
            say = say or t(f'{main["name"]} bu silahın hasarıyla vuruyor: hasarının temeli budur. Mekaniğini aynı türden başka bir silah da taşır.', f'{main["name"]} hits with the damage of this weapon: it is the base of your damage. Another weapon of the same type would carry the mechanic too.')
        if 'trigger' in kinds or any(row['kind'] == 'link' and row['conf'] != 'verify' for row in lost) and any(l['aim'] == 'trigger' for l in lines):
            out.append('trigger')
            say = say or t('Kendiliğinden çalışan bir etkiyi bu eşya başlatıyor.', 'It starts an effect that runs by itself.')
        guard = [row for row in lost if row['kind'] == 'guard' or row['kind'] == 'keystone' and any(linerules.purpose(x) in linerules.GUARDING for x in self.stones[row['name']]['text'])]
        if guard:
            out.append('defence')
            say = say or t(f'Şu savunmayı yalnız bu eşya veriyor: {", ".join(row["name"] for row in guard[:3])}.', f'Only this item gives this defence: {", ".join(row["name"] for row in guard[:3])}.')
        if 'keystone' in kinds and not out:
            out.append('enabler')
            say = t(f'{next(row["name"] for row in lost if row["kind"] == "keystone")} kuralını bu eşya veriyor.', f'It gives you the rule {next(row["name"] for row in lost if row["kind"] == "keystone")}.')
        if kinds & {'sustain', 'resource'}:
            out.append('resource')
            say = say or t(f'Kaynağını o sağlıyor: {", ".join(row["name"] for row in lost if row["kind"] in ("sustain", "resource"))}.', f'It provides: {", ".join(row["name"] for row in lost if row["kind"] in ("sustain", "resource"))}.')
        if gave and not out:
            out.append('utility')
            say = t(f'{", ".join(row["name"] for row in gave[:3])} skill\'ini bu eşya veriyor.', f'This item grants {", ".join(row["name"] for row in gave[:3])}.')
        live = [l for l in lines if l['state'] in ('works', 'conditional')]
        unread = [l for l in lines if l['state'] == 'unread']
        feeds = [l for l in live if l['aim'] in linerules.DAMAGING or st['minion'] and l['aim'] == 'minion']
        level = next((l for l in live if l['aim'] in ('minion', 'level') and 'to Level of' in l['line'][0]), None)
        if level and (st['minion'] or level['aim'] == 'level') and 'scaling' not in out:
            out.insert(0 if not out or out[0] in ('defence', 'resource', 'utility') else 1, 'scaling')
            boost = t('Skill seviyesini yükseltiyor: hasarı doğrudan büyüten satır bu. Mekaniği değil sayıyı taşır, aynı satırı veren başka bir eşya da olur.', 'It raises skill level, the line that grows your damage directly. It carries numbers, not a mechanic: another item with the same line works too.')
            say = boost if out[0] == 'scaling' else say
        stats = [l for l in live if l['aim'] in STATS]
        moves = [l for l in live if l['aim'] in ('move', 'find', 'flask', 'duration')]
        if not out:
            if unread and not live:
                return ['uncertain'], t('Satırlarını kural tablomuz okuyamadı; rolü hakkında kesin bir şey söyleyemeyiz.', 'Our rule table could not read its lines, so we cannot name its role.')
            if not live:
                return ['redundant'], t('Okuyabildiğimiz satırlardan hiçbiri bu build\'de işe yaramıyor.', 'None of the lines we can read do anything in this build.')
            if feeds and len(feeds) >= len(stats):
                out.append('luxury' if self.ix.sources.get(item['source']) else 'flexible')
                say = t('Hasarının sayılarını büyütüyor; çıkarınca hiçbir mekanik kopmuyor.', 'It raises your damage numbers; no mechanic breaks without it.')
            elif stats:
                out.append('stats')
                say = t(f'Build\'in ihtiyaç duyduğu değerleri veriyor: {", ".join(dict.fromkeys(l["name"] for l in stats[:4]))}.', f'It supplies values the build needs: {", ".join(dict.fromkeys(l["name"] for l in stats[:4]))}.')
            elif moves:
                out.append('utility')
                say = t('Hareket ya da konfor sağlıyor.', 'It gives movement or comfort.')
            if out and out[0] != 'luxury' and 'flexible' not in out:
                out.append('flexible')
        elif len(stats) >= 3:
            out.append('stats')
        if not out:
            out, say = ['uncertain'], t('Bağ ağı eksik: rolünü kesin söyleyemeyiz.', 'The relation net is incomplete; we cannot name its role for sure.')
        elif unread and out[0] in ('stats', 'utility', 'flexible', 'luxury'):
            say += t(f' {len(unread)} satırını okuyamadık.', f' We could not read {len(unread)} of its lines.')
        return list(dict.fromkeys(out)), say

    def drift(self, item, marks):
        """İçe aktarılan unique'in, bugünkü katalogda hiç olmayan satırları (eski sürüm olabilir). Rune, enchant gibi sonradan eklenenler sayılmaz; satır değiştirilmez, yalnız söylenir."""
        known = self.catalog.get(item['name'])
        if not known or not item['pasted']:
            return []
        added = {'rune', 'enchant', 'crafted', 'custom', 'desecrated'}
        return [line for line in item['lines'] if bare(line) not in known and not added & set(marks.get(line) or ()) and not line.startswith('Grants Skill')][:6]

    # ---------- support'lar ----------
    # Support etkisinin sınıfı -> ne demek (linerules.EFFECTS). "Hasarı büyütür" yalnız doğrudan artış için söylenir.
    GIVES = {'damage': ('Doğrudan hasar', 'Direct damage', 'verilen hasarı artırır', 'raises the damage dealt'),
             'ailment': ('Durum etkisi', 'Ailment', 'durum etkisini ya da birikimini etkiler; vuruşun hasarını artırmaz', 'affects an ailment or its buildup; it does not raise hit damage'),
             'resource': ('Kaynak', 'Resource', 'kaynak kazandırır ya da harcamayı azaltır', 'gives a resource or lowers its cost'),
             'defence': ('Savunma', 'Defence', 'seni ya da minion\'larını korur', 'protects you or your minions'),
             'utility': ('Yardımcı etki', 'Utility', 'hız, alan, süre ya da ek bir etki; doğrudan hasar artışı değildir', 'speed, area, duration or an extra effect; not a direct damage increase')}

    HELPS = [(re.compile(p, re.I), tr, en) for p, tr, en in (
        (r'Trigger', 'ek bir etkiyi kendiliğinden çalıştırır', 'runs an extra effect by itself'), (r'Cooldown', 'cooldown\'u değiştirir: skill daha sık kullanılabilir', 'changes the cooldown: the skill can be used more often'),
        (r'(?:Attack|Cast|Skill|Reload)(?: and Cast)? speed', 'daha sık vurmayı sağlar; tek vuruşun hasarı değişmez', 'lets it hit more often; the damage of one hit stays the same'),
        (r'additional Projectile|\bChain|\bFork|\bPierce', 'projectile sayısını ya da ulaştığı düşmanı artırır', 'raises the projectile count or the enemies reached'), (r'Area of Effect|\bradius\b', 'etkilenen alanı büyütür', 'makes the affected area larger'),
        (r'Armour|Exposure|take \S+ increased', 'düşmanı zayıflatır', 'weakens the enemy'), (r'\bCurses?\b', 'curse\'ün etkisini büyütür', 'makes the curse stronger'), (r'Convert', 'hasarın türünü değiştirir; miktarını artırmaz', 'changes the damage type, not the amount'),
        (r'Duration', 'etkinin süresini uzatır', 'makes the effect last longer'))]

    def gives(self, gem, lang):
        n = 1 if lang == 'en' else 0
        rows = [self.GIVES[kind][n] + ': ' + (next((row[1 + n] for row in self.HELPS if kind == 'utility' and row[0].search(line)), '') or self.GIVES[kind][2 + n]) + ((' (koşulu var)', ' (has a condition)')[n] if discovery.SUPPORT_IF.search(line) else '') + '.' for kind, line in self.effects(gem)]
        return ' '.join(rows) or ('Etkisini kendi metninden oku; kural tablomuzda karşılığı yok.', 'Read its own text; our rule table has no entry for it.')[n]

    def supports(self, st, lang):
        t, out = (lambda tr, en: en if lang == 'en' else tr), []
        for p, row in [*zip(st['picks'], st['rows']), *((x['pick'], row) for x, row in zip(st['load']['shut'], st['dark']))]:
            for sup in row['supports']:
                g = self.d.gems[sup['gem']]
                lines = relevance.lines(g)
                cost = [line for line in lines if linerules.drawback(line) or re.search(r'(?:more|increased) (?:\w+ )?Cost|\bless\b|[Cc]annot', line)]
                text = next((e.get('description') or '' for e in g['effects']), '')
                out.append({'skill': row['name'], 'skillId': row['id'], 'gem': sup['gem'], 'id': sup['id'], 'name': sup['name'], 'img': sup.get('img', ''), 'host': p.get('host', ''), 'state': 'no' if sup['bad'] else sup['fit'], 'why': sup['bad'] or sup['fitWhy'],
                            'gives': self.gives(sup['gem'], lang), 'effects': [kind for kind, _ in self.effects(sup['gem'])],
                            'converted': bool(row['moved']) and sup['fit'] in ('works', 'part') and t(f'Evet: değerlendirme dönüşümden sonraki hasara ({", ".join(row["types"])}) göre yapıldı.', f'Yes: judged on the damage after conversion ({", ".join(row["types"])}).') or '',
                            'text': self.ix.row(text, lang) if text else None, 'lines': [self.ix.row(line, lang) for line in lines[:6]], 'cost': [self.ix.row(line, lang) for line in cost[:3]], 'recommended': sup['gem'] in (self.d.gems[p['s']['gem']].get('recommended') or [])})
        return out

    # ---------- pasifler ----------
    def passives(self, st, lang):
        """Alınan node'lar gruplara ayrılmış; başlangıca bağlı olmayanlar ayrıca. Seviyeleme sırası söylenmez."""
        nodes, char, n = self.d.tree.get('nodes') or {}, st['char'], 1 if lang == 'en' else 0
        t = lambda tr, en: en if n else tr
        own, pools, types, kinds = self.reading(st)
        cls = next((c for c in self.d.tree.get('classes') or [] if c['name'] == char['cls']), {})
        over, out = cls.get('overrides') or {}, []
        for i in st['ids']:
            node = nodes[i]
            lines = (over.get(i) or {}).get('s') or node.get('s') or []
            read = [self.read_line(line, node.get('n') or '', st, own, pools, types, kinds, lang) for line in lines]
            live = [r for r in read if r['state'] in ('works', 'conditional')]
            feeds = [r for r, line in zip(read, lines) if (m := gearrules.POOL_ADD.search(line)) and m.group(1) in pools]
            aims = [('recovery' if r['aim'] in ('life', 'mana') and linerules.sustain(r['line'][0], r['aim'].capitalize()) not in ('', 'cost') else GROUP_OF.get(r['aim'], r['aim'])) for r in live or read if r['aim']]
            names = {g[0] for g in NODE_GROUPS}
            group = 'keystone' if node.get('t') == 'keystone' else 'scale' if feeds else 'connector' if not lines else next((a if a in names else 'other' for a in aims), 'other')
            idle = bool(read) and all(r['state'] == 'idle' for r in read)
            best = next((r for r in live if r['aim'] not in ('find', 'attribute')), live[0]) if live else None
            say = best and (t('Bu node sana bir skill ya da kural verir; gem harcamazsın.', 'This node gives you a skill or rule; you spend no gem.') if best['aim'] == 'grant' else best['why'])
            why = t('Metni bu build\'in vurduğu hasara değmiyor: bir yere ulaşmak için geçilen bir node olabilir.', 'Its text does not touch the damage of this build: it may just be on the way.') if idle else say if live else \
                t('Satırı yok: yalnız bağlantı.', 'No lines: only a connection.') if not lines else read[0]['why']
            out.append({'id': i, 'name': (over.get(i) or {}).get('n') or node.get('n') or '', 'type': node.get('t') or 'normal', 'asc': node.get('a') or '', 'group': 'connector' if idle and node.get('t') == 'normal' else group, 'why': why, 'state': live[0]['state'] if live else 'idle' if idle else read[0]['state'] if read else 'works',
                        'lines': [r['line'] for r in read][:6]})
        loose = self.loose(char, st['ids'])
        return {'nodes': out, 'groups': [{'key': k, 'name': (tr, en)[n], 'count': sum(r['group'] == k for r in out)} for k, tr, en in NODE_GROUPS if any(r['group'] == k for r in out)], 'loose': loose,
                'points': sum(not nodes[i].get('a') for i in st['ids']), 'ascPoints': sum(bool(nodes[i].get('a')) for i in st['ids'])}

    def loose(self, char, ids):
        """Sınıf başlangıcına (ya da Ascendancy başlangıcına) bağlanmayan alınmış node'lar."""
        cls = next((c for c in self.d.tree.get('classes') or [] if c['name'] == char['cls']), None)
        if not cls:
            return []
        asc = next((a for a in cls.get('asc') or [] if a['id'] == char['asc']), {})
        mine, queue = set(ids), [cls['start'], *([asc['start']] if asc.get('start') else [])]
        seen = set(queue)
        while queue:
            for to in self.d.links.get(queue.pop(), ()):
                if to in mine and to not in seen:
                    seen.add(to)
                    queue.append(to)
        return [i for i in ids if i not in seen]

    # ---------- hasar, savunma, kaynak ----------
    def damages(self, st, lang):
        """Hasar veren her skill için bileşenler; Attack / Spell, Hit / Hit olmayan ve alt parçalar ayrı. Sayı üretilmez."""
        n, out, load = 1 if lang == 'en' else 0, [], st['load']
        t = lambda tr, en: en if n else tr
        own, pools, _, _ = self.reading(st)
        for p, row in zip(st['picks'] + st['given'], st['rows']):
            s = p['s']
            if s['type'] not in ('Attack', 'Spell') or not row['types'] or self.d.hexes(s):
                continue
            damage, groups = self.d.damage(s, load, st['char']), {}
            lines = ([] if s.get('who') == 'minion' else self.d.lines(load)) + [(self.d.gems[i]['name'], line) for i in p['supports'] if i in s['supports'] for line in relevance.lines(self.d.gems[i])]
            for name, line in lines:
                aim = linerules.purpose(line)
                if not aim or linerules.drawback(line):
                    continue
                if aim == 'damage':
                    aim = 'more' if re.search(r'\bmore\b', line) else 'increased'
                elif gearrules.scaling([(name, line)]):
                    aim = 'gain'
                if aim not in {c[0] for c in COMPONENTS}:
                    continue
                got = self.read_line(line, name, st, own, pools, set(row['types']), {s['type']}, lang)
                rows = groups.setdefault(aim, [])
                if got['state'] != 'idle' and not any(r['line'][0] == line and r['by'] == name for r in rows):
                    rows.append({'line': got['line'], 'by': name, 'state': got['state'], 'needs': got['needs']})
            out.append({'id': s['id'], 'name': s['name'], 'img': row.get('img', ''), 'main': bool(st['main'] and st['main']['name'] == s['name']), 'host': s.get('host', ''), 'owner': self.owner(s, load, st['char']), 'ownerName': decoderoles.OWNERS[self.owner(s, load, st['char']) or 'player'][n], 'type': s['type'], 'use': s['use'], 'by': p.get('by', ''), 'types': row['types'], 'moved': row['moved'], 'known': damage['known'],
                        'weapon': self.d.uses_weapon(s), 'parts': [{'label': x['label'], 'hits': x['hits'], 'types': x['types']} for x in damage['every']], 'effects': [{'name': e['name'], 'ok': e['ok'], 'text': e['text'][n], 'from': e['from']} for e in damage['effects']],
                        'components': [{'key': k, 'name': (tr, en)[n], 'rows': groups[k][:14], 'more': max(0, len(groups[k]) - 14)} for k, tr, en in COMPONENTS if groups.get(k)]})
        return sorted(out, key=lambda r: not r['main'])

    def defences(self, request, st, lang):
        n, groups = 1 if lang == 'en' else 0, {}
        own = self.context(st)
        for name, line in self.loop.own(st['load']):
            aim = linerules.purpose(line)
            if self.outlawed(line, aim, st):
                continue
            if aim == 'life' and re.search(r'maximum Life$', line) and not linerules.drawback(line) or aim in linerules.GUARDING and linerules.role(line) == 'guard':
                rows = groups.setdefault(aim, [])
                needs = linerules.unmet(line, own)
                if not any(r['line'][0] == line and r['by'] == name for r in rows):
                    rows.append({'line': self.ix.row(line, lang), 'by': name, 'needs': needs, 'always': not needs and not re.search(r'\b(?:while|when|if|during|for each|Recently|chance)\b', line)})
        cost = [{'line': self.ix.row(line, lang, name), 'by': name} for name, line in self.loop.own(st['load']) if linerules.drawback(line) == 'other' and linerules.purpose(line) in linerules.GUARDING | {'life', 'mana'}]
        life = self.loop.sustain(st['load'], 'Life', self.d.damage(st['main'], st['load'], st['char'])['types'] if st['main'] else [], lang)
        belt = [{'name': str(x.get('name') or x.get('base') or '')[:80], 'kind': x['kind'], 'lines': [self.ix.row(str(line)[:300], lang) for line in (x.get('lines') or [])[:8]]} for x in request.get('extras') or [] if isinstance(x, dict) and x.get('kind') in ('flask', 'charm')][:8]
        return {'layers': [{'key': k, 'name': LAYER_NAMES[k][n], 'stops': LAYERS[k][n], 'fails': LAYERS[k][2 + n], 'rows': groups[k][:14], 'more': max(0, len(groups[k]) - 14)} for k in LAYER_NAMES if groups.get(k)],
                'none': [LAYER_NAMES[k][n] for k in ('es', 'armour', 'evasion', 'block', 'resist') if not groups.get(k)], 'cost': cost[:6], 'life': life, 'belt': belt, 'laws': [{'by': name, 'line': self.ix.row(line, lang)} for name, line in st['laws']]}

    @staticmethod
    def fixed(pool, st):
        """Havuzun üst sınırı bir kuralla sabit mi (Chaos Inoculation: Life 1): doldurmanın anlamı yok; kuralın kendisi "Mutlak kurallar"da yazar."""
        return any(re.fullmatch(rf'Maximum {pool} is \d+', law) for _, law in st['laws'])

    def resources(self, st, lang):
        """Kaynak kaynak: üreten, harcayan, ne zaman durur; harita ile tek boss ayrı. Miktar hesaplanmaz, hiçbir satır "tamam" demez."""
        t, out, load = (lambda tr, en: en if lang == 'en' else tr), [], st['load']
        types = self.d.damage(st['main'], load, st['char'])['types'] if st['main'] else []
        for pool in ('Mana', 'Life'):
            if self.fixed(pool, st):
                continue
            row = self.loop.sustain(load, pool, types, lang)
            own = self.context(st)
            pays = [r['name'] for r in st['rows'] if r['mana'] and not r.get('host')] if pool == 'Mana' else []
            out.append({'key': pool.lower(), 'name': pool, 'state': row['state'], 'text': row['more'], 'fights': row['fights'], 'makers': [{'by': r['by'], 'how': r['name'], 'say': r['say'], 'line': r['line'], 'map': r['map'], 'boss': r['boss'], 'needs': linerules.unmet(r['line'][0], own)} for r in row['sources']], 'users': pays})
        need, have, _ = self.b.spirit(load, st['char'], st['picks'], st['given'])
        if need or have:
            out.append({'key': 'spirit', 'name': 'Spirit', 'state': 'unknown' if have is None else 'missing' if have < need else 'conditional', 'text': t(f'Skill\'lerin ve support\'ların {need} Spirit ayırıyor' + (f'; elinde {have} var.' if have is not None else '; toplamın kodda yok.') + ' Spirit harcanmaz, ayrılır: dövüşte bitmez.',
                                                                                                                                                                                                                                             f'Your skills and supports reserve {need} Spirit' + (f'; you have {have}.' if have is not None else '; the code does not hold your total.') + ' Spirit is reserved, not spent: it does not run out in a fight.'),
                        'fights': [], 'makers': [], 'users': [r['name'] for p, r in zip(st['picks'] + st['given'], st['rows']) if p['s'].get('spirit') and not p.get('host')]})
        parts = self.sources(st)
        for event in ('rage', 'power', 'frenzy', 'endurance', 'glory', 'combo', 'fire_infusion', 'cold_infusion', 'lightning_infusion', 'corpse'):
            users = [(name, f) for name, f in parts if f['event'] == event and f['rel'] in ('consumes', 'requires', 'scales') and f['conf'] != 'possible']
            worn = {i['name'] for i in self.d.worn(load)}
            users = [(name, f) for name, f in users if name not in worn or not any(other != name and g['line'] == f['line'] for other, g in users)]        # verilen skill varsa eşyanın kendisi ikinci kez yazılmaz
            makers = self.makers(st, event, lang)
            if event == 'glory' and st['loop'] and not st['loop']['missing']:         # Glory'yi skill'in kendi koşulu doldurur (playloop)
                makers += [{'by': e['from'], 'sure': False, 'kill': False, 'how': ', '.join(e['when']), 'why': e['why'], 'line': e['line']} for e in st['loop']['edges'] if 'Glory' in e['to'] and e['rel'] in ('fills', 'produces')]
            if not users and not makers:
                continue
            kill = [m for m in makers if m['kill']]
            spare = users and not makers and all(f['rel'] == 'scales' or conditions.spare(f) or f['rel'] == 'consumes' and not conditions.needed(f) for _, f in users)            # yalnız harcayan/yararlanan: skill onsuz da çalışır
            skips = spare and all(f.get('role') == 'bypass' for _, f in users)
            text = t('Bunu üreten bir parça bulamadık. Kullanan skill\'ler normal cooldown süresiyle çalışır; bu kaynak yalnız daha sık kullanmayı sağlar.', 'We found nothing that makes it. The skills that use it work on their normal cooldown; this only lets you use them more often.') if skips else t('Bunu üreten bir parça bulamadık; skill\'ler çalışır ama bu ek etkileri görülmez.', 'We found nothing that makes it; the skills still work, without this extra effect.') if spare else t('Bunu üreten bir parça bulamadık.', 'We found nothing that makes it.') if not makers else t('Üretiliyor ama harcayan bir skill\'in yok.', 'It is made, but none of your skills spend it.') if not users else ''
            boss = 'missing' if not makers or len(kill) == len(makers) else 'conditional'
            out.append({'key': event, 'name': self.ix.name(event, lang), 'state': 'missing' if users and not makers and not spare else 'conditional', 'text': text,
                        'fights': [{'key': 'map', 'name': t('Harita', 'Maps'), 'state': 'conditional' if makers else 'missing', 'text': ''}, {'key': 'boss', 'name': t('Tek boss', 'Lone boss'), 'state': boss, 'text': t('Yalnız öldürünce geliyor: tek boss\'ta hiç gelmez.', 'Only comes from kills: a lone boss never gives it.') if makers and boss == 'missing' else ''}],
                        'makers': [{'by': m['by'], 'how': m['how'], 'say': m['why'], 'line': m['line'], 'map': 'some', 'boss': 'no' if m['kill'] else 'some'} for m in makers[:6]], 'users': list(dict.fromkeys(name for name, _ in users))[:6], 'uses': [self.ix.row(f['line'], lang, name) for name, f in users[:3]]})
        return out

    def sources(self, st):
        """[(ad, olgu)]: seçilen skill, support, eşya ve pasiflerin motordaki olguları."""
        ids = [i['source'] for i in self.d.worn(st['load'])] + [p['s']['id'] for p in st['picks'] + st['given'] if not (p.get('host') and p['s'].get('who') == 'minion')] + ['gem:' + i for p in st['picks'] for i in p['supports'] if i in p['s']['supports']]
        return [(self.ix.sources[i]['name'], f) for i in dict.fromkeys(ids) if i in self.ix.sources for f in self.ix.sources[i]['facts']]

    def makers(self, st, event, lang):
        """Bir durumu yaratanlar: [{by, sure, kill, how, why, line}]. Önce açık metin, sonra Hit'in kendiliğinden yaptığı."""
        out = []
        t = lambda tr, en: en if lang == 'en' else tr
        for name, f in self.sources(st):
            if f['event'] == event and f['rel'] == 'produces' and f['conf'] in ('text', 'data', 'rule') and not any(r['by'] == name for r in out):
                sure = f['conf'] == 'text' and not f['when'] and not re.search(r'chance|\bif\b|\bwhen\b|\bwhile\b', f['line'])
                kill = 'kill' in f['when'] or bool(re.search(r'on Kill|when you kill|killing', f['line'], re.I))
                out.append({'by': name, 'sure': sure, 'kill': kill, 'how': ', '.join(self.ix.when(f['when'], lang)) or t('metninde yazıyor', 'in its text'), 'why': '', 'line': self.ix.row(f['line'], lang, name)})
        for p in st['picks'] + st['given']:
            made = p['s']['name'] not in {r['by'] for r in out} and self.loop.makes(p['s'], event, st['load'], st['char'], lang)
            if made:
                out.append({'by': p['s']['name'], 'sure': False, 'kill': False, 'how': t('vuruşun doğal sonucu', 'natural result of the hit'), 'why': made['why'], 'line': made['line'] if made['line'][0] else None})
        for i, line in self.d.lines(st['load']):
            found = event in linerules.AILMENTS and i not in {r['by'] for r in out} and linerules.inflicts(line, event)
            if found and found['to'] == 'enemy':
                out.append({'by': i, 'sure': found['how'] == 'sure' and not found['when'], 'kill': False, 'how': t('şansla ya da koşulla', 'by chance or condition') if found['how'] != 'sure' or found['when'] else t('metninde yazıyor', 'in its text'), 'why': '', 'line': self.ix.row(line, lang, i)})
        return sorted(out, key=lambda r: not r['sure'])

    # ---------- Configuration ----------
    def config(self, request, st, lang):
        """PoB'da açık olan her varsayım: {key, name, value, state, text, by}. state: setting | supported | conditional | none | unverified | conflict."""
        raw = {str(k)[:80]: v for k, v in list((request.get('config') if isinstance(request.get('config'), dict) else {}).items())[:200]}
        on = {k: v for k, v in raw.items() if v not in (False, 0, '', None)}
        t = lambda tr, en: en if lang == 'en' else tr
        own = self.d.lines(st['load']) + self.b.socket_lines(st['picks']) + [(p['s']['name'], line) for p in st['picks'] + st['given'] for line in p['s']['text']]
        clash = {a: b for x, y in CLASHES if x in on and y in on for a, b in ((x, y), (y, x))}
        out = []
        for key, value in on.items():
            if key == 'customMods':
                continue
            row = {'key': key, 'name': self.label(key, lang), 'value': value if isinstance(value, (bool, int, float)) else str(value)[:80], 'state': 'unverified', 'by': [], 'line': None,
                   'text': t('Bu ayarın neye bağlı olduğunu tablomuz bilmiyor; doğrulayamayız.', 'Our table does not know what this setting depends on, so we cannot verify it.')}
            event = next((e for pattern, e in CONFIG_EVENTS if pattern.search(key)), '')
            word = next((w for pattern, w in CONFIG_WORDS if pattern.search(key)), '')
            mine = next((p['s']['name'] for p in st['picks'] + st['given'] if len(p['s']['name']) > 4 and key.lower().startswith(re.sub(r'\W', '', p['s']['name']).lower())), '')
            if mine:
                row.update(state='conditional', by=[mine], text=t(f'{mine} skill\'inin ayarı: etkisinin açık olduğunu varsayıyor.', f'A setting of {mine}: it assumes the effect is active.'))
            elif key in clash:
                row.update(state='conflict', text=t(f'“{self.label(clash[key], lang)}” ile aynı anda doğru olamaz; PoB sayıları bu haliyle gerçekçi değil.', f'It cannot be true together with “{self.label(clash[key], lang)}”; the PoB numbers are not realistic this way.'))
            elif CONFIG_SET.search(key):
                row.update(state='setting', text=t('Yalnız hesap ayarı: build\'in bir mekaniğini varsaymaz.', 'Only a calculation setting: it assumes no mechanic of the build.'))
            elif CONFIG_YOU.search(key):
                row.update(state='conditional', text=t('Düşmanın sana yaptığına bağlı; sen oluşturamazsın.', 'Depends on what enemies do to you; you cannot cause it yourself.'))
            elif event:
                made = [m for e in (('fire_infusion', 'cold_infusion', 'lightning_infusion') if event == 'infusion' else (event,)) for m in self.makers(st, e, lang)]
                if event in ('crit', 'block', 'stun') and not made:
                    row.update(state='conditional', text=t('Oynarken olabilir, ama build\'de bunu özellikle sağlayan bir satır bulamadık.', 'It can happen in play, but we found no line that provides it on purpose.'))
                elif not made:
                    row.update(state='none', text=t(f'PoB bunu hep var sayıyor, ama build\'de kaynağını bulamadık. PoB\'daki değerler buna göre yüksek görünebilir.', f'PoB treats this as always on, but we found no source of it in the build. The PoB values may look higher because of it.'))
                else:
                    sure = made[0]['sure']
                    row.update(state='supported' if sure else 'conditional', by=[m['by'] for m in made[:4]], line=made[0]['line'], text=t(f'Kaynağı: {", ".join(m["by"] for m in made[:4])}.', f'Source: {", ".join(m["by"] for m in made[:4])}.') + ('' if sure else t(' Her an açık değildir; PoB ise sürekli açık sayıyor.', ' It is not always up, while PoB treats it as always on.'))
                               + (t(' Yalnız öldürünce gelir: tek boss\'ta yoktur.', ' It only comes from kills: not on a lone boss.') if all(m['kill'] for m in made) else ''))
            elif word:
                gifts = self.d.grants(st['load'])
                calm = lambda line: '' if line.startswith('Grants Skill') else re.sub('|'.join(map(re.escape, gifts)) or '$^', '', line)        # "Starborn Onslaught" adı Onslaught vermez
                found = next(((name, line) for name, line in own if re.search(rf'(?:gain|grant|inflict|caus|creat|appl|chance to|summon|place|use|\b(?:have|has|maim|blind|daze|leech|hinder|intimidat|unnerv|taunt|wither|empower)\w*)[^.]*(?:{word})|^(?:{word})|(?:{word})\w*s? (?:enem|targets|on)', calm(line), re.I)), None)
                tagged = next((p['s']['name'] for p in st['picks'] + st['given'] if any(re.fullmatch(word, tag) for tag in [*p['s']['tags'], p['s']['type']])), '')
                if found or tagged:
                    row.update(state='conditional', by=[tagged or found[0]], line=self.ix.row(found[1], lang, found[0]) if found and not tagged else None, text=t(f'Kaynağı: {tagged or found[0]}. PoB sürekli açık sayıyor; oyunda koşuluna bağlı.', f'Source: {tagged or found[0]}. PoB treats it as always on; in game it depends on its condition.'))
                else:
                    row.update(state='none', text=t('PoB bunu açık sayıyor, ama build\'de kaynağını bulamadık. PoB\'daki değerler buna göre yüksek görünebilir.', 'PoB treats this as on, but we found no source in the build. The PoB values may look higher because of it.'))
            elif CONFIG_PLAY.search(key):
                row.update(state='conditional', text=t('Oynanışına bağlı: bazen doğrudur. PoB sürekli doğru sayıyor.', 'Depends on how you play: true at times. PoB treats it as always true.'))
            want = (('fire_infusion', 'cold_infusion', 'lightning_infusion') if event == 'infusion' else (event,)) if event else ()
            users = [(name, f['line']) for name, f in self.sources(st) if f['event'] in want and f['rel'] in ('consumes', 'requires', 'scales') and f['conf'] != 'possible'] if want else \
                [(name, line) for name, line in own if re.search(rf'\b(?:while|if|when|against|per|for each|with|during)\b[^.]*(?:{word})', line)] if word else []
            row['uses'] = [self.ix.row(line, lang, name) for name, line in dict.fromkeys(users)][:8]          # bu varsayım kapanınca çalışmayacak satırlar
            out.append(row)
        order = ('conflict', 'none', 'unverified', 'conditional', 'supported', 'setting')
        return sorted(out, key=lambda r: order.index(r['state']))

    @staticmethod
    def label(key, lang):
        """PoB değişken adından okunur ad: conditionEnemyShocked -> "Düşman: Shocked"."""
        named = {'enemyIsBoss': ('Boss türü', 'Boss type'), 'enemyLevel': ('Düşman seviyesi', 'Enemy level'), 'resistancePenalty': ('Direnç cezası', 'Resistance penalty')}.get(key)
        if named:
            return named[lang == 'en']
        foe = re.match(r'(?:condition|multiplier|enemyCondition|enemyMultiplier)?Enemy|^enemy', key)
        body = re.sub(r'^(?:condition|multiplier|override|use|buff|config)?(?:Enemy)?(?=[A-Z])', '', re.sub(r'^enemy(?:Condition|Multiplier)?', '', key))
        words = re.sub(r'(?<=[a-z0-9])(?=[A-Z])', ' ', body).strip()
        return (('Düşman: ', 'Enemy: ')[lang == 'en'] if foe else '') + (words[:1].upper() + words[1:] or key)

    # ---------- kimlik ve hikâye ----------
    def dna(self, base, st, snap, items, supports, lang):
        """[{key, name, values: [{text, conf, line}]}]: build'in kimliği. Boş kalan başlık yazılmaz."""
        t, main, out = (lambda tr, en: en if lang == 'en' else tr), st['main'], []
        n = 1 if lang == 'en' else 0
        put = lambda key, name, values: out.append({'key': key, 'name': name, 'values': values[:6]}) if values else None
        val = lambda text, conf='text', line=None: {'text': text, 'conf': conf, 'line': line}
        trust = {'direct': 'text', 'converter': 'rule', 'supporting': 'rule', 'indirect': 'conditional', 'conditional': 'conditional'}
        ways = [val(d['name'], trust.get(d['cls'], 'conditional'), (d['why'] or [None])[0]) for d in base['directions'] if d['cls'] in ('direct', 'converter')]
        used = discovery.STYLES.get(base['style']) if not st['minion'] else None
        if st['minion']:
            ways = [val('Minion', 'text', self.ix.row((self.words(main) or [''])[0], lang, main.get('host') or main['name']))]
        if used and not any(used['name'][1] in w['text'] or w['text'] in used['name'][1] for w in ways) and not (ways and base['style'] == 'resource'):
            ways.append(val(used['name'][n], 'rule'))
        fired = [p for p in st['picks'] + st['given'] if p['s'].get('who') != 'minion' and (p['s']['use'] == 'triggered' or 'Meta' in p['s']['tags'] and p['s']['type'] not in ('Minion', 'Totem'))]
        if fired and not any('Trigger' in w['text'] for w in ways):
            ways.append(val(discovery.STYLES['trigger']['name'][n], 'text', self.ix.row(next((x for x in fired[0]['s']['text'] if 'rigger' in x), fired[0]['s']['text'][0] if fired[0]['s']['text'] else ''), lang, fired[0]['s']['name'])))
        put('style', t('Oynanış türü', 'Play style'), ways)
        if main:
            found = st['source']
            put('main', t('Ana hasar skill\'i', 'Main damage skill') if found['state'] != 'open' else t('Ana hasar adayları (kesin değil)', 'Main damage candidates (not settled)'),
                [val(f'{r["name"]}: {r["ownerName"]}', {'sure': 'text', 'likely': 'rule', 'open': 'conditional'}[found['state']]) for r in found['candidates'] if r['close'] or r['name'] == found['main']])
            kinds = {'Attack': 'Attack', 'Spell': 'Spell', 'Minion': 'Minion'}.get(main['type'], main['type'])
            put('types', t('Hasar türü', 'Damage types'), [val('Minion' if st['minion'] else kinds, 'text')] + [val(k, 'rule') for k in (base['damage'] or {'types': []})['types']])
        put('scaling', t('Nasıl büyüyor', 'How it scales'), [val(row['name'], row['conf'], row['line']) for row in snap.values() if row['kind'] in ('scale', 'convert')] + [val(row['line'][1] or row['line'][0], 'text', row['line']) for row in base['overview']['scale'] if not st['minion'] and row['line'] and row.get('kind') != 'cost' and not row['text']][:3])
        guards = [row for row in snap.values() if row['kind'] == 'guard']
        put('laws', t('Mutlak kurallar', 'Absolute rules'), [val(f'{row["by"][0]}: {row["name"]}', row['conf'], row['line']) for row in snap.values() if row['kind'] in ('law', 'immune')])
        put('defence', t('Ana savunma', 'Core defence'), [val(row['name'], row['conf'], row['line']) for row in sorted(guards, key=lambda r: (('taken', 'es', 'block', 'evasion', 'armour', 'deflect', 'ward', 'maxres', 'resist', 'stun').index(r['key'][6:]), -len(r['by'])))])
        put('resource', t('Kaynak yönetimi', 'Resources'), [val(row['name'], row['conf'], row['line']) for row in snap.values() if row['kind'] in ('sustain', 'resource')])
        put('trigger', t('Tetikleme sistemi', 'Trigger system'), [val(row['name'], row['conf'], row['line']) for row in snap.values() if row['kind'] == 'trigger'])
        put('loop', t('Oynanış döngüsü', 'Play loop'), [val(''.join((' → ' if s['joined'] else ' · ' if i else '') + s['name'] for i, s in enumerate(st['loop']['chain'])), 'conditional')] if st['loop'] and len(st['loop']['chain']) > 1 else [])
        put('chain', t('Zorunlu zincirler', 'Mandatory chains'), [val(f'{i["name"]}: {i["role"]}', 'text') for i in items if i['classes'][0] == 'enabler'])
        put('weak', t('Zayıf noktalar', 'Weak points'), [val(f'{c["name"]}: {c["text"]}', 'unknown' if c['state'] == 'unknown' else 'text') for c in base['checks'] if c['state'] == 'missing'][:4])
        return out

    def story(self, base, st, snap, items, lang):
        """Build'in kısa mekanik özeti: her cümle gerçek bir halkadan, kanıtı ve güvenilirliğiyle. Emin olunmayan cümle kesin dille yazılmaz."""
        t, main, out = (lambda tr, en: en if lang == 'en' else tr), st['main'], []
        say = lambda text, conf='text', line=None, names=(): out.append({'text': text, 'conf': conf, 'line': line, 'names': list(names)}) if not any(r['text'] == text for r in out) else None
        if not main:
            say(t('Kodda kendi hasarını veren bir skill bulamadık; build\'in nasıl hasar verdiğini söyleyemeyiz.', 'We found no skill that deals its own damage, so we cannot tell how the build deals damage.'), 'unknown')
        elif st['minion']:
            close = [r['name'] for r in st['source']['candidates'] if r['close'] and r['owner'] == 'minion']
            say(t('Hasarı kendin değil minion\'ların veriyor. ', 'Your minions deal the damage, not you. ') + (t(f'Hangisinin asıl kaynak olduğu koddan kesinleşmiyor; adaylar: {", ".join(close)}.', f'The code does not settle which one is the main source; candidates: {", ".join(close)}.') if st['source']['state'] == 'open' else t(f'Asıl kaynak {main["name"]} görünüyor.', f'{main["name"]} looks like the main source.')), 'conditional' if st['source']['state'] == 'open' else 'rule', self.ix.row((self.words(main) or [''])[0], lang, main['name']), [main['name']])
        elif st['source']['state'] == 'open':
            close = [r['name'] for r in st['source']['candidates'] if r['close']]
            say(t(f'Asıl hasar kaynağı koddan kesinleşmiyor; adaylar: {", ".join(close)}.', f'The code does not settle the main damage source; candidates: {", ".join(close)}.'), 'conditional', None, close)
        else:
            types = (base['damage'] or {'types': []})['types']
            say(t(f'Hasarın çoğunu {main["name"]} ile vermen bekleniyor' + (f'; bu kuşanımla {", ".join(types)} vuruyor.' if types else '.'), f'{main["name"]} is meant to deal most of your damage' + (f'; with this gear it deals {", ".join(types)}.' if types else '.')), 'rule', self.ix.row((main['text'] or [''])[0], lang, main['name']), [main['name']])
        for i in [i for i in items if i['classes'][0] == 'enabler'][:2]:
            proof = next((row['line'] for row in i['lost'] if row['kind'] in ('equip', 'keystone', 'grant') and row['line']), None)
            say(f'{i["name"]}: {i["role"]}', 'text', proof, [i['name'], *i['supports']])
        for row in snap.values():
            if row['key'] == 'scale:minion':
                say(t(f'Bunu en çok şunlar büyütüyor: {", ".join(row["by"][:4])}.', f'These raise it the most: {", ".join(row["by"][:4])}.'), row['conf'], row['line'], row['by'][:4])
            elif row['kind'] == 'keystone':
                text = self.stones[row['name']]['text']
                say(f'{row["name"]}: {" ".join(self.ix.row(x, lang)[1] or x for x in text[:3])}', 'text', self.ix.row(text[0], lang, row['name']) if text else None, [row['name']])
            elif row['kind'] == 'scale':
                feed = [name for name, line in self.d.lines(st['load']) if name not in row['by'] and (m := gearrules.POOL_ADD.search(line)) and m.group(1) in row['name'] and line.startswith('+')]
                say(t(f'{row["by"][0]} {row["name"].split(" → ")[0].lower()} değerini hasara çeviriyor', f'{row["by"][0]} turns {row["name"].split(" → ")[0].lower()} into damage') + (t(f'; onu en çok {", ".join(dict.fromkeys(feed[:3]))} besliyor.', f', fed by {", ".join(dict.fromkeys(feed[:3]))}.') if feed else '.'), row['conf'], row['line'], [*row['by'], *feed[:3]])
            elif row['kind'] == 'convert' and main and row['name'].startswith(main['name']):
                say(t(f'{", ".join(row["by"][:2])} sayesinde {row["name"]} dönüşümü var: hasar artışlarını son türe göre seç.', f'Thanks to {", ".join(row["by"][:2])} there is a conversion, {row["name"]}: pick damage increases for the final type.'), row['conf'], row['line'], [main['name'], *row['by']])
        for row in snap.values():
            if row['kind'] == 'ailment' and main and row['name'].startswith(main['name'] + ':') and row['conf'] == 'text':
                say(f'{row["name"]}. {row["text"]}', row['conf'], row['line'], [main['name'], *row['by']])
        links = [row for row in snap.values() if row['kind'] in ('link', 'trigger')]
        for row in sorted(links, key=lambda r: (TRUST.index(r['conf']), not (main and main['name'] in r['by'])))[:3]:
            say(row['text'] if row['kind'] == 'link' else f'{row["name"]}: {row["text"]}', row['conf'], row['line'], row['by'])
        for m in (st['loop'] or {'missing': []})['missing'][:1]:
            say(m['text'], 'text', m['line'])
        guards = sorted((row for row in snap.values() if row['kind'] == 'guard' and row['key'] not in ('guard:resist', 'guard:stun')), key=lambda r: -len(r['by']))
        if guards:
            say(t(f'Hayatta kalmak için dayandığı katmanlar: {", ".join(row["name"] for row in guards[:3])}.', f'To stay alive it leans on: {", ".join(row["name"] for row in guards[:3])}.'), guards[0]['conf'], guards[0]['line'], guards[0]['by'][:2])
        return out[:9]

    def learn(self, base, st, snap, items, supports, lang):
        """Bu build'den öğrenilecek "neden" soruları: cevap motorun kendi bulgusudur. link: ilgili mekanik olayı."""
        t, out = (lambda tr, en: en if lang == 'en' else tr), []
        ask = lambda q, a, conf, line=None, event='', term='': out.append({'q': q, 'a': a, 'conf': conf, 'line': line, 'event': event, 'term': term}) if a else None
        told = set()
        for i in items:
            if i['classes'][0] in ('enabler', 'scaling', 'trigger') and i['role'] not in told:         # aynı cevabı veren ikinci eşya sorulmaz
                told.add(i['role'])
                ask(t(f'Neden {i["name"]} takıyor?', f'Why does it wear {i["name"]}?'), i['role'], 'text', next((row['line'] for row in i['lost'] if row['line']), None))
        for row in snap.values():
            if row['kind'] == 'convert':
                ask(t(f'{row["name"]} ne demek?', f'What does {row["name"]} mean?'), t('Skill\'in kendi hasarı başka bir türe dönüşür. Dönüşümden sonra eski türü büyüten satırlar o kısma işlemez; yeni türün artışları işler.', 'The skill\'s own damage becomes another type. After that, increases to the old type no longer work on that part; increases to the new type do.'), row['conf'], row['line'])
            elif row['key'] == 'scale:minion':
                ask(t('Kendi hasar satırların neden önemsiz?', 'Why do your own damage lines not matter?'), t('Minion\'lar kendi hasarlarıyla vurur; "increased Damage" gibi satırlar seni büyütür, onları değil. Onlara yalnız "Minions", "Allies" ya da minion skill seviyesi diyen satırlar işler.', 'Minions hit with their own damage; lines like "increased Damage" raise yours, not theirs. Only lines that say "Minions", "Allies" or minion skill level work on them.'), 'rule', row['line'])
            elif row['kind'] == 'scale':
                ask(t(f'Neden {row["name"].split(" → ")[0]} topluyor?', f'Why does it stack {row["name"].split(" → ")[0]}?'), t('Çünkü bir satır o havuzu doğrudan hasara çeviriyor. Tek başına havuz hasar değildir; o satır çıkarsa bütün yatırım hasar vermez olur.', 'Because one line turns that pool into damage. The pool is not damage by itself; without that line the whole investment deals none.'), row['conf'], row['line'])
            elif row['kind'] == 'keystone':
                stone = self.stones[row['name']]['text']
                ask(t(f'{row["name"]} ne değiştiriyor?', f'What does {row["name"]} change?'), ' '.join(self.ix.row(x, lang)[1] or x for x in stone[:3]), 'text', self.ix.row(stone[0], lang, row['by'][0] if row['by'] else row['name']))
            elif row['kind'] == 'link' and row['conf'] in ('text', 'rule'):
                ask(t(f'{row["name"]}: bu ikisi neden birlikte?', f'{row["name"]}: why are these two together?'), row['text'], row['conf'], row['line'], row['key'].rsplit(':', 1)[1])
        for sup in [s for s in supports if st['main'] and s['skill'] == st['main']['name'] and s['state'] in ('works', 'part')][:3]:
            ask(t(f'Neden {sup["name"]} takılı?', f'Why is {sup["name"]} socketed?'), f'{sup["gives"]} {sup["why"]}'.strip(), 'rule', (sup['lines'] or [None])[0])
        for event in dict.fromkeys(row['key'].rsplit(':', 1)[1] for row in snap.values() if row['kind'] in ('ailment', 'resource')):
            made = self.makers(st, event, lang) if len(out) < 14 else []
            if made:
                ask(t(f'{self.ix.name(event, lang)} nereden geliyor?', f'Where does {self.ix.name(event, lang)} come from?'), (made[0]['why'] or t(f'{made[0]["by"]}: {made[0]["how"]}.', f'{made[0]["by"]}: {made[0]["how"]}.')), 'text' if made[0]['sure'] else 'conditional', made[0]['line'], event)
        return out[:14]

    def reads(self, request, items, lang):
        """Koddaki sürüm bizim veriden farklıysa söylenir; satırlar değiştirilmez."""
        theirs, out = str(request.get('tree') or '')[:20], []
        if theirs and self.tree_version and theirs != self.tree_version:
            out.append({'code': 'tree', 'args': [theirs.replace('_', '.'), self.tree_version.replace('_', '.')]})
        for i in items:
            if i['drift']:
                out.append({'code': 'lines', 'args': [i['name'], ' · '.join(i['drift'][:2])]})
        return out[:8]

    # ---------- istekler ----------
    def analyse(self, request):
        """POST /api/decode: atölyenin gövdesi + extras, config, custom, tags, tree -> bütün sekmelerin verisi."""
        lang = 'en' if request.get('lang') == 'en' else 'tr'
        request = self.clean(request)
        base, st = self.b.analyse(request, ideas=False), self.state(request, lang)
        source = st['source'] = self.sourcing(st, {**request, 'skills': request['asked']}, lang)
        roles, snap = self.roles(st, source, lang), self.snapshot(st)
        items, supports, gates = self.items(request, st, snap, lang), self.supports(st, lang), self.b.gate.worn(st, lang)
        for i in items:                                            # ana skill'i kapatan eşya "yükseltme" diye anılamaz; hükmü kapı verir
            stop = next((g for g in gates if g['status'] == 'blocked' and g['item'] == i['name'] and i['key'].startswith(g['slot'])), None)
            if stop:
                i.update(classes=['blocker'], role=stop['text'])
        out = {k: base[k] for k in ('stones', 'verdict', 'sets', 'notes', 'warnings', 'skills', 'main', 'loop', 'checks', 'graph', 'rotations', 'directions', 'style', 'title', 'overview', 'needs', 'damage')}
        for e in out['graph']['edges']:
            e['trust'] = {'conflict': 'conflict', 'unverified': 'verify', 'conditional': 'conditional', 'missing': 'unknown'}.get(e['cls'], OF_CONF.get(e['conf'], 'rule'))
        kept = [self.d.item({'name': x} if isinstance(x, str) else x) for x in request['loadout']['items']]
        lost = [x if isinstance(x, str) else x.get('name') or x.get('base') or '?' for x, got in zip(request['loadout']['items'], kept) if not got] + \
               [x.get('name') or x.get('base') or '?' for k in discovery.SLOT_PARTS if isinstance(x := request['loadout'].get(k), dict) and not st['load'][k] and (x.get('name') or x.get('base'))]
        return {**out, 'dropped': [str(x)[:80] for x in lost], 'dna': self.dna(base, st, snap, items, supports, lang), 'story': self.story(base, st, snap, items, lang), 'items': items, 'supports': supports, 'passives': self.passives(st, lang), 'damages': self.damages(st, lang),
                'defences': self.defences(request, st, lang), 'resources': self.resources(st, lang), 'config': self.config(request, st, lang), 'gates': gates, 'learn': self.learn(base, st, snap, items, supports, lang), 'mechanics': self.explain(st, snap, st.get('falls', {}), source, roles, lang), 'source': source, 'roles': roles, 'teach': self.teach(st, items, source, roles, snap, lang), 'versions': self.reads(request, items, lang)}

    def workshop(self, request):
        """POST /api/bench, içe aktarılmış build (full): atölyenin cevabı, ama ana hasar ve roller çözümleyiciyle aynı kararla. Kullanıcının işaretlediği skill hasar veriyorsa o kazanır."""
        lang = 'en' if request.get('lang') == 'en' else 'tr'
        request = self.clean(request, mine=True)
        out, st = self.b.analyse(request), self.state(request, lang)
        source = st['source'] = self.sourcing(st, {**request, 'skills': request['asked']}, lang)
        jobs = {r['name']: r['roles'][0]['name'] for r in self.roles(st, source, lang) if r['roles']}
        return {**out, 'source': source, 'skills': [{**r, 'job': jobs.get(r['name'], '')} for r in out['skills']]}

    def clean(self, request, mine=False):
        """Elle yazılmış PoB satırları da bir parça gibi okunur (adıyla); kaynağı build değildir."""
        rows = lambda key: request[key] if isinstance(request.get(key), list) else []
        words = lambda row: [x for x in row.get('lines') or [] if isinstance(x, str)] if isinstance(row.get('lines'), list) else []
        part = lambda x: {**x, 'lines': words(x)} if isinstance(x, dict) else x if isinstance(x, str) else None
        load = request.get('loadout') if isinstance(request.get('loadout'), dict) else {}
        load = {**{k: part(v) for k, v in load.items() if k != 'items'}, 'items': [p for p in map(part, load['items'] if isinstance(load.get('items'), list) else []) if p]}
        custom = [str(x)[:300] for x in rows('custom') if isinstance(x, str)][:40]
        extras = [part(x) for x in rows('extras') if isinstance(x, dict)][:40]
        skills = [{**r, 'supports': r['supports'] if isinstance(r.get('supports'), list) else []} for r in rows('skills') if isinstance(r, dict) and isinstance(r.get('gem'), str)]
        request = {**request, 'loadout': load, 'skills': skills, 'extras': extras, 'nodes': rows('nodes'), 'shared': [[g for g in team if isinstance(g, str)] for team in rows('shared') if isinstance(team, list)],
                   'config': request['config'] if isinstance(request.get('config'), dict) else {}}
        named = request.get('named') if isinstance(request.get('named'), dict) else None
        request = {**request, 'full': True, 'extras': extras, 'granted': [{**r, 'supports': r['supports'] if isinstance(r.get('supports'), list) else [], 'owned': True} for r in rows('granted') if isinstance(r, dict) and isinstance(r.get('gem'), str)],
                   'named': named and {k: str(named[k])[:120] for k in ('gem', 'inner') if named.get(k)}}
        request = {**request, 'skills': self.unfold({**request, 'skills': self.settled(request)})}
        request = {**request, 'extras': extras + ([{'kind': 'custom', 'name': 'PoB: Custom Modifiers', 'lines': custom}] if custom else [])}
        return self.focus(request, mine)

    def unfold(self, request):
        """Skill satırları düz listeye açılır: meta gem'in içindekiler `host` ile ayrı satır olur, support'lar gruptaki her skill'e oyunun kuralıyla dağıtılır, veren node ya da eşya `giver` / `by` olur.
        Grupta hiçbir skill'in kabul etmediği support meta gem'de `unsure` kalır: o gem'in özel kuralı verimizde olmayabilir, 'takılamaz' denmez."""
        nodes, taken, worn, out = self.d.tree.get('nodes') or {}, {str(i) for i in request['nodes']}, self.worn_names(request), []
        rows = [{**r} for r in [*request['skills'], *request['granted']]][:40]
        meta = lambda gem: 'Meta' in (self.d.gems.get(gem) or {'tags': []})['tags']
        for team in request['shared']:                              # eski gövde: meta gem ile içindekiler ayrı satır yazılmış
            host = next((r for r in rows if r['gem'] in team and meta(r['gem'])), None)
            inside = [r for r in rows if host and r is not host and r['gem'] in team]
            if inside:
                host['inside'] = [*(host.get('inside') or []), *({'gem': r['gem']} for r in inside)]
                host['supports'] = list(dict.fromkeys([*host['supports'], *(i for r in inside for i in r['supports'])]))
                rows = [r for r in rows if r not in inside]
        for r in rows:
            by, extra = r.get('by') if isinstance(r.get('by'), dict) else {}, {'owned': bool(r.get('owned')), 'full': r.get('full') is True}
            if str(by.get('node') or '') in nodes:
                extra.update(by=nodes[str(by['node'])].get('n') or '', **({'giver': 'node:' + str(by['node'])} if str(by['node']) in taken else {}))
            elif isinstance(by.get('item'), str):
                extra.update(by=by['item'][:80], **({'giver': 'item:' + by['item']} if by['item'] in worn else {}))
            extra.update({'off': True} if r.get('off') is True else {})
            depth = {x['gem']: x['level'] for x in r.get('inside') or [] if isinstance(x, dict) and isinstance(x.get('gem'), str) and isinstance(x.get('level'), (int, float))} if isinstance(r.get('inside'), list) else {}
            inside = [x['gem'] for x in r.get('inside') or [] if isinstance(x, dict) and isinstance(x.get('gem'), str) and x['gem'] in self.d.gems][:6] if isinstance(r.get('inside'), list) else []
            sups = list(dict.fromkeys(str(i) for i in r['supports']))
            loose = r['gem'] in self.d.gems and (meta(r['gem']) or '{0}' in self.d.gems[r['gem']]['name'] or not self.d.gems[r['gem']]['supports'])
            takes = {g: [i for i in sups if i in (self.d.gems[g].get('supports') or [])] for g in [r['gem'], *inside] if g in self.d.gems}
            for g, able in takes.items():
                able += self.b.opened(g, sups, able)
            left = [i for i in sups if not any(i in able for able in takes.values())]
            role = r.get('role') if isinstance(r.get('role'), str) else ''
            out.append({'gem': r['gem'], 'role': role, 'supports': [i for i in sups if not inside or i in takes.get(r['gem'], ()) or i in left], 'unsure': left if loose else [], **extra, **{k: r[k] for k in ('level', 'supportLevels') if k in r}})
            out += [{'gem': g, 'host': r['gem'], 'role': '', 'supports': [i for i in sups if i in takes[g]], **extra, **({'level': depth[g]} if g in depth else {})} for g in inside]
        return out

    def settled(self, request):
        """Bir PoB grubunda birden çok skill varsa support, onu kabul eden bütün skill'lere işler. Hiçbiri kabul etmiyorsa yazıldığı yerde kalır."""
        rows = [{**r, 'supports': [str(i) for i in r.get('supports') or []]} for r in request.get('skills') or [] if isinstance(r, dict)][:40]
        by = {r.get('gem'): r for r in rows}
        for group in request.get('shared') or []:
            team = [by[g] for g in group if g in by] if isinstance(group, list) else []
            for sup in dict.fromkeys(i for r in team for i in r['supports']):
                able = [r for r in team if sup in (self.d.gems.get(r['gem'], {}).get('supports') or [])]
                for r in team if able else ():
                    r['supports'] = [i for i in r['supports'] if i != sup] + ([sup] if r in able else [])
        return rows

    def focus(self, request, mine=False):
        """Ana skill tek yerde seçilir (sourcing) ve bütün motora aynı satır olarak verilir. Kesin değilse 'assumed' yazılır; adaylar cevapta durur."""
        load, char, ids, picks, skills, given = self.b.setup(request, 'en')
        found = self.sourcing({'load': load, 'char': char, 'picks': picks, 'given': given, 'skills': skills}, request, 'en')
        if mine and (own := next((c for c in found['candidates'] if c['named']), None)):
            found = {**found, 'main': own['name'], 'state': 'sure', 'candidates': [own]}
        if any(x['pick']['role'] == 'main' for x in load['shut']):                                 # seçilen ana skill kapalı: yerine başkası geçirilmez
            return {**request, 'asked': request['skills'], 'assumed': ''}
        if mine and not any(c['named'] for c in found['candidates']) and any(p['role'] == 'main' and load['avail'][p['at']]['code'] == 'noweapon' for p in picks):
            return {**request, 'asked': request['skills'], 'assumed': ''}                          # silah henüz seçilmedi: kullanıcının ana skill'i yine odur, tetiklenen skill onun yerine geçmez
        asked, rows = request['skills'], [{**r, 'role': ''} for r in request['skills']]
        top = next((p for p in picks + given if p['s']['name'] == found['main']), None)
        if top:
            host = next((r.get('host') for r in rows if r.get('host') and r['gem'] == top['s']['gem'] and self.ix.sources['gem:' + r['host']]['name'] == top['s'].get('host')), None)
            row = next((r for r in rows if r['gem'] == top['s']['gem'] and r.get('host') == host), None) or {'gem': top['s']['gem'], 'supports': [], 'by': top.get('by', ''), 'owned': True}
            rows = [{**row, 'role': 'main'}, *(r for r in rows if r is not row)]
        return {**request, 'asked': asked, 'assumed': '' if found['state'] == 'sure' and found['candidates'][0]['named'] else found['main'] or 'auto', 'skills': rows}

    @staticmethod
    def pin(first, second):
        """Ana skill'i kullanıcı seçmediyse biz tahmin ederiz; tahmin iki halde ayrı yapılırsa ilgisiz bir skill "değişti" görünür. İlk halin ana skill'i ikincide de duruyorsa orada da o kullanılır."""
        spot = lambda r: (r['gem'], r.get('host'))
        lead = next((spot(r) for r in first['skills'] if r.get('role') == 'main'), None)
        if not lead or not second.get('assumed') or lead not in [spot(r) for r in second['skills']]:
            return second
        return {**second, 'assumed': first.get('assumed') or second['assumed'], 'skills': sorted(({**r, 'role': 'main' if spot(r) == lead else '' if r.get('role') == 'main' else r.get('role', '')} for r in second['skills']), key=lambda r: spot(r) != lead)}

    def whatif(self, request):
        """{op: 'whatif', before, after, lang}: iki hal arasındaki fark, zincirleme sonuçlarıyla. DPS farkı söylenmez."""
        lang = 'en' if request.get('lang') == 'en' else 'tr'
        t = lambda tr, en: en if lang == 'en' else tr
        first, second = (self.clean({**(request.get(k) if isinstance(request.get(k), dict) else {}), 'lang': lang}) for k in ('before', 'after'))
        # Eşya ya da node çıkınca verdiği skill de gider. Vereni özgün build'de de bulunamayan skill'e dokunulmaz: o bu değişikliğin sonucu değildir.
        givers = {(r['gem'], r.get('host')): r['giver'] for r in first['skills'] if r.get('giver')}
        first, second = self.alive(first), self.pin(first, second)          # iki taraf da aynı hazırlıktan geçer: önceden var olan bir sorun "yeni sonuç" diye çıkmaz
        second = self.alive({**second, 'skills': [{**r, **({'giver': givers[(r['gem'], r.get('host'))]} if (r['gem'], r.get('host')) in givers else {})} for r in second['skills']]})
        was, now = self.state(first, lang), self.state(second, lang)
        first, was, _ = self.settle(first, was, was, lang)
        steps = []
        gone = [i['name'] for i in self.d.worn(was['load']) if i['slot'] != 'tree' and i['name'] not in {x['name'] for x in self.d.worn(now['load'])}]
        old, direct = self.snapshot(was), self.snapshot(now)
        settled, now, fell = self.settle(second, now, was, lang)
        new = self.snapshot(now) if fell else direct
        lost = self.fall
        if gone:
            steps.append({'text': t(f'{", ".join(gone)} artık takılı değil.', f'{", ".join(gone)} is no longer worn.'), 'names': gone})
        for row in [r for r in lost(old, direct) if r['kind'] in ('keystone', 'grant', 'equip', 'law', 'immune')][:6]:
            who = ', '.join(row['by'])
            steps.append({'text': t(f'{row["name"]} kayboldu: onu veren {who} artık yok.', f'{row["name"]} is lost: {who}, which granted it, is gone.') if row['kind'] == 'grant' else t(f'{row["name"]} kayboldu.', f'{row["name"]} is lost.'), 'names': row['by'], 'line': row['line']})
        falls = self.departures(was, now, self.holders(settled), lang)
        told = {name for s in steps for name in [s['text'].split(' kayboldu')[0].split(' is lost')[0]]}
        steps += [{'text': f'{name}: {text}', 'names': [name]} for name, text in falls['lost'].items() if name not in told]
        for row in falls['off']:
            if row['giver']:
                steps.append({'text': row['text'], 'names': [row['name']]})
        for host, inner in falls['hosts'].items():
            steps.append({'text': t(f'{host} olmadığı için onun kullandığı {", ".join(inner)} da kullanılamaz.', f'Without {host}, the skills it used go too: {", ".join(inner)}.'), 'names': [host]})
        if fell:
            steps.append({'text': t(f'Silah iki el istiyor: {fell} artık yan elde kalamaz.', f'The weapon needs both hands: {fell} can no longer stay in the off hand.'), 'names': [fell]})
            more = [r for r in lost(direct, new) if r['kind'] != 'damage']
            if more:
                steps.append({'text': t(f'{fell} ile birlikte şunlar da gider: {", ".join(r["name"] for r in more[:5])}.', f'With {fell} these go too: {", ".join(r["name"] for r in more[:5])}.'), 'names': [fell]})
        # Yan el geri takılabilir hale geldiyse bu da bir çözümdür.
        a, b = self.b.analyse(first, ideas=False), self.b.analyse(settled, ideas=False)
        raw = self.b.analyse(second, ideas=False) if fell else b
        nodes = self.d.tree.get('nodes') or {}
        loose = [i for i in self.loose(now['char'], now['ids']) if i not in self.loose(was['char'], was['ids'])]
        if loose:
            steps.append({'text': t(f'{len(loose)} node başlangıçla bağını kaybetti; oyunda onları da bırakman gerekir.', f'{len(loose)} nodes lose their link to the start; in game you would have to give them up too.'), 'names': [nodes[i].get('n') or i for i in loose[:6]]})
        text = lambda n: n.get('text') or f'{n.get("code")}:{n.get("names") or n.get("args")}'
        bad = lambda r: [n for n in [*r['notes'], *r['warnings']] if n['level'] != 'info']
        seen, fresh = {text(n) for n in bad(a)}, {text(n) for n in bad(raw)}
        alive = {i['name'] for i in self.d.worn(now['load'])} | {p['s']['name'] for p in now['picks'] + now['given']}
        gaps = {c['key']: c for c in a['checks']}
        out = {'heads': self.heads(first, second, was, now, old, new, fell, a, b, falls, lang), 'lost': [self.brief(r) for r in lost(old, new) if r['kind'] not in CHAIN], 'broken': [self.brief(r) for r in lost(old, new) if r['kind'] in CHAIN], 'gained': [self.brief(r) for r in lost(new, old)],
               'kept': [{**self.brief(new[k]), 'was': [x for x in row['by'] if x not in new[k]['by']]} for k, row in old.items() if k in new and set(row['by']) - set(new[k]['by']) and row['kind'] in ('keystone', 'grant', 'equip', 'scale', 'guard', 'sustain', 'trigger')],
               'needs': [{'key': k, 'from': (a['needs'].get(k) or {}).get('need', 0), 'to': (b['needs'].get(k) or {}).get('need', 0), 'have': (b['needs'].get(k) or a['needs'].get(k) or {}).get('have')} for k in ('level', 'str', 'dex', 'int', 'spirit') if (a['needs'].get(k) or {}).get('need', 0) != (b['needs'].get(k) or {}).get('need', 0)],
               'solved': [n for n in bad(a) if text(n) not in fresh], 'conflicts': [n for n in bad(raw) if text(n) not in seen and n['level'] == 'block'], 'warned': [n for n in bad(raw) if text(n) not in seen and n['level'] != 'block'],
               'gates': [g for g in b['gates'] if (g['slot'], g['item'], g['status']) not in {(x['slot'], x['item'], x['status']) for x in a['gates']}],
               'same': [{'key': c['key'], 'name': c['name'], 'text': c['text']} for c in b['checks'] if c['state'] == 'missing' and (gaps.get(c['key']) or {}).get('state') == 'missing'],
               'missing': [{'key': c['key'], 'name': c['name'], 'text': c['text']} for c in b['checks'] if c['state'] == 'missing' and (gaps.get(c['key']) or {}).get('state') != 'missing'],
               'unsure': [self.brief(r) for k, r in new.items() if r['conf'] in ('verify', 'unknown') and (k not in old or old[k]['conf'] not in ('verify', 'unknown'))], 'steps': steps, 'fell': fell, 'loose': loose, 'verdict': [a['verdict'], raw['verdict']], 'alive': sorted(alive)[:40]}
        return out

    def holders(self, request):
        """İstekte duran eşya ve node adları: bir skill'i verenin hâlâ build'de olup olmadığı buradan okunur."""
        nodes = self.d.tree.get('nodes') or {}
        return self.worn_names(request) | {nodes[str(i)].get('n') or '' for i in request.get('nodes') or [] if str(i) in nodes}

    def departures(self, was, now, worn, lang):
        """Giden skill'ler ve nedenleri; bütün rapor (adımlar, doğrudan, zincirleme, değişmeyenler) bu tek listeyi okur.
        off: kendisi kapatılan (giver: onu hâlâ veren parça); lost: vereni giden {ad: cümle}; chain: çağıranı (host) ya da silahı gittiği için kullanılamaz olan; hosts: {çağıran: [içindekiler]}."""
        t = lambda tr, en: en if lang == 'en' else tr
        mine = {p['s']['name'] for p in was['picks']}               # kapatılan ama vereni duran skill `given` içinde yine görünür: o, kullanılıyor demek değildir
        here = {p['s']['name'] for p in now['picks']} | {p['s']['name'] for p in now['given']} - mine
        gone = {p['s']['name']: p for p in was['picks'] + was['given'] if p['s']['name'] not in here}
        out = {'names': set(gone), 'off': [], 'lost': {}, 'chain': [], 'hosts': {}}
        row = lambda name, text, by, **more: {'key': 'gone:' + name, 'kind': 'skill', 'name': name, 'text': text, 'line': None, 'by': by, 'conf': 'rule', 'giver': '', **more}
        dark = {r['name']: r['off'] for r in now['dark']}
        for name, p in gone.items():
            if name in dark:                                       # çıkarılmadı: yeni bir kural kapattı
                out['chain'].append(row(name, t('Build\'de duruyor ama artık kullanılamaz: ', 'Still in the build, but no longer usable: ') + dark[name]['why'], [dark[name]['by'] or name]))
                continue
            host, by = p.get('host') or '', p.get('by') or ''
            if host and host in gone:
                plain, giver = p['s']['plain'], gone[host].get('by') or ''
                out['hosts'].setdefault(host, []).append(plain)
                out['chain'].append(row(name, t(f'Artık kullanılamaz: {plain} skill\'ini {host} kullanıyordu, ', f'No longer usable: {host} was the one using {plain}, ') +
                                        (t(f'{host} ise kapalı. {giver} duruyor: {host} yeniden açılırsa bu da geri gelir.', f'and {host} is switched off. {giver} is still there: switch {host} on again and this returns.') if giver and giver in worn else
                                         t(f'onu veren {giver} ise artık yok.', f'and {giver}, which granted it, is gone.') if giver else t(f'{host} ise artık build\'de değil.', f'and {host} is no longer in the build.')), [host]))
            elif host:
                out['off'].append(row(name, t(f'{host} içinden çıkarıldı; {host} kalan skill\'lerini kullanmaya devam eder.', f'Taken out of {host}; {host} keeps using its other skills.'), [name]))
            elif by and by not in worn:
                out['lost'][name] = t(f'Onu veren {by} artık yok: bu skill\'i hiç kullanamazsın, yeniden açamazsın.', f'{by}, which granted it, is gone: you cannot use this skill at all, nor switch it back on.')
            else:
                out['off'].append(row(name, t(f'{name} kapatıldı. Onu veren {by} duruyor: skill\'i istediğinde yeniden açabilirsin.', f'{name} is switched off. {by}, which grants it, is still there: you can switch it on again.') if by else t('Skill build\'den çıkarıldı.', 'The skill was taken out of the build.'), [name], giver=by))
        able = {r['name']: r['status'] for r in now['rows']}
        for r in was['rows']:
            if r['name'] in here and r['status'] in ('yes', 'set2') and able.get(r['name']) not in ('yes', 'set2', None):
                need = next((x.get('weapon', '') for x in now['rows'] if x['name'] == r['name']), '')
                out['chain'].append(row(r['name'], t('Build\'de duruyor ama bu kuşanımla kullanılamaz' + (f'; istediği: {need}.' if need else '.'), 'Still in the build, but not usable with this gear' + (f'; it needs: {need}.' if need else '.')), [r['name']]))
        return out

    def bits(self, request, st):
        """{(tür, ad): [satır]}: build'in tek tek parçaları. İki hal arasında neyin çıktığı buradan bulunur."""
        out = {('item' if i['slot'] != 'tree' else 'node', i['name']): list(i['lines']) for i in self.d.worn(st['load'])}
        out.update({('skill', p['s']['name']): [] for p in st['picks'] + st['given']})
        out.update({('support', self.d.gems[i]['name'] + ' → ' + p['s']['name']): relevance.lines(self.d.gems[i]) for p in st['picks'] for i in p['supports']})
        return out

    def heads(self, first, second, was, now, old, new, fell, a, b, falls, lang):
        """What If'in sekiz başlığı. Doğrudan: çıkan parçanın kendi verdiği. Zincirleme: ona bağlı olduğu için giden. Yeni sayı uydurulmaz; kod taşımıyorsa söylenir."""
        n = 1 if lang == 'en' else 0
        t = lambda tr, en: en if n else tr
        before, after = self.bits(first, was), self.bits(second, now)
        gone = {key: [x for x in lines if x not in after.get(key, ())] for key, lines in before.items() if key not in after or set(lines) - set(after[key])}
        came = {key: [x for x in lines if x not in before.get(key, ())] for key, lines in after.items() if key not in before or set(lines) - set(before[key])}
        names = {name.split(' → ')[0] if kind == 'support' else name for kind, name in gone} - {fell} | {t('Pasif ağaç', 'Passive tree') for kind, _ in gone if kind == 'node'}
        lost = self.fall(old, new)
        ties = {'link', 'support', 'skill', 'convert', 'trigger', 'resource'}
        own = [r for r in lost if r['kind'] not in ties | {'immune', 'damage'} and r['by'] and set(r['by']) <= names]
        tied = [r for r in lost if r['kind'] in ties]
        chain = [r for r in lost if r not in own and r not in tied and r['kind'] != 'immune']
        # Vereni kendisi değil yan el düştüğü için giden skill de zincirleme kayıptır; giden skill'in cümlesi her başlıkta aynıdır.
        own, chain = ([{**r, 'text': falls['lost'].get(r['name'], r['text'])} for r in rows] for rows in (own, chain))
        said = {r['name'] for r in own + chain}
        own += falls['off'] + [{'key': 'gone:' + name, 'kind': 'skill', 'name': name, 'text': text, 'line': None, 'by': [name], 'conf': 'rule'} for name, text in falls['lost'].items() if name not in said]
        chain = falls['chain'] + chain
        kept = falls['names'] | {r['name'] for r in chain}
        context, pools, types, kinds = self.reading(was)
        weaker, relief = [], []
        for (kind, name), lines in gone.items():
            for line in lines:
                if linerules.drawback(line):
                    relief.append({'by': name, 'line': self.ix.row(line, lang)})
                    continue
                read = self.read_line(line, name, was, context, pools, types, kinds, lang)
                if read['state'] in ('works', 'conditional') and read['aim'] in linerules.DAMAGING | linerules.GUARDING | linerules.POOLING | {'minion', 'totem', 'damage', 'life', 'mana', 'spirit', 'attribute'} and re.search(r'\d', line) and not decoderoles.LAW.search(line):
                    weaker.append({'by': name, 'line': read['line'], 'name': read['name']})
        awake = [{'by': name, 'line': self.ix.row(line, lang)} for name, line in self.d.lines(now['load']) if self.outlawed(line, linerules.purpose(line), was) and not self.outlawed(line, linerules.purpose(line), now)]
        price = [{'by': name, 'line': self.ix.row(line, lang)} for (_, name), lines in came.items() for line in lines if linerules.drawback(line)]
        needs = []
        pool = lambda st: {(m.group(1) or m.group(3)): (name, line) for name, line in st['laws'] if (m := decoderoles.LAW.search(line))}
        for key, (name, line) in pool(was).items():
            if key not in pool(now):
                needs.append({'text': t(f'“{line}” kuralı ({name}) artık yok: maksimum {key} yeniden taban değerinden ve satırlarından gelir. Yeni {key} değerini kod taşımıyor, biz de uydurmuyoruz; Path of Building\'de bu değişikliği yapıp bak.', f'The rule “{line}” ({name}) no longer applies: maximum {key} comes from its base and your lines again. The code does not hold the new {key} and we do not invent one; make this change in Path of Building to see it.')})
        for key, (name, line) in pool(now).items():
            if key not in pool(was):
                needs.append({'text': t(f'Yeni kural: “{line}” ({name}). {key} satırların artık bir şey yapmaz.', f'New rule: “{line}” ({name}). Your {key} lines no longer do anything.')})
        for number, (main, off) in enumerate((('main', 'off'), ('main2', 'off2')), 1):
            big, other = now['load'][main], now['load'][off]
            if big and (was['load'][main] or {}).get('name') != big['name']:
                two = discovery.WEAPONS[big['type']][2] == 2
                if other and self.wearable(now, number):
                    needs.append({'text': t(f'{big["name"]} ile {other["name"]} birlikte takılabiliyor.', f'{big["name"]} and {other["name"]} can be worn together.')})
                elif other:
                    needs.append({'text': t(f'{big["name"]} ile {other["name"]} birlikte takılamaz; birini değiştirmen gerekir.', f'{big["name"]} and {other["name"]} cannot be worn together; one of them has to change.')})
                elif two:
                    needs.append({'text': t(f'{big["name"]} iki el ister: yan el boş kalır' + (f', {fell} çıkar.' if fell else '.'), f'{big["name"]} needs both hands: the off hand stays empty' + (f' and {fell} comes off.' if fell else '.'))})
        eased = []
        said = {'level': t('Seviye', 'Level'), 'str': 'Strength', 'dex': 'Dexterity', 'int': 'Intelligence', 'spirit': 'Spirit'}
        for k in said:
            x, y = (a['needs'].get(k) or {}).get('need', 0), (b['needs'].get(k) or {}).get('need', 0)
            if x != y:                                      # artan gereksinim yeni bir şarttır, azalan ise rahatlama
                (needs if y > x else eased).append({'text': f'{said[k]}: {x} → {y}', 'name': said[k], 'was': x, 'now': y})
        missing = {c['key'] for c in a['checks'] if c['state'] == 'missing'}
        needs += [{'text': f'{c["name"]}: {c["text"]}'} for c in b['checks'] if c['state'] == 'missing' and c['key'] not in missing]
        steady = [r for k, r in old.items() if k in new and not r['minor'] and r['kind'] in ('keystone', 'grant', 'equip', 'scale', 'convert', 'gain', 'ailment', 'trigger', 'guard', 'sustain', 'resource', 'immune', 'law') and r['by'] == new[k]['by'] and r['name'] not in kept]
        gained = [r for r in self.fall(new, old) if r['kind'] not in ('support', 'damage')]
        return {'direct': [self.brief(r) for r in own], 'chain': [self.brief(r) for r in chain if r['kind'] != 'damage'], 'numbers': weaker[:30], 'gains': [self.brief(r) for r in gained], 'relief': relief[:12], 'eased': eased, 'awake': awake[:20], 'toll': price[:12], 'immune': [self.brief(r) for r in lost if r['kind'] == 'immune'],
                'links': [self.brief(r) for r in tied if r['name'] not in kept][:30], 'needs': needs[:12], 'steady': list(dict.fromkeys(r['name'] for r in steady))[:30]}

    def alternatives(self, request):
        """{op: 'alternatives', slot, build}: aynı yuvaya giren unique'ler, eşyanın GERÇEK işlevine göre. Fiyat ve "daha iyi" iddiası yoktur."""
        lang = 'en' if request.get('lang') == 'en' else 'tr'
        t = lambda tr, en: en if lang == 'en' else tr
        build = self.clean({**(request.get('build') if isinstance(request.get('build'), dict) else {}), 'lang': lang})
        st = self.state(build, lang)
        found = next((p for p in self.pieces(build, st['load']) if p[0] == request.get('slot')), None)
        if not found:
            return None
        key, slot, item, where = found
        full, bare_ = self.snapshot(st), None
        less = self.without(build, where)
        now = self.state(less, lang)
        _, now, fell = self.settle(less, now, st, lang) if not key.startswith('off') else (less, now, '')
        bare_ = self.snapshot(now)
        jobs = {row['key']: row for row in self.fall(full, bare_, item['name']) if row['kind'] != 'damage'}
        core = {k for k, row in jobs.items() if row['kind'] in ('equip', 'keystone', 'grant', 'scale', 'convert', 'trigger', 'skill', 'resource', 'link')}
        own, pools, types, kinds = self.reading(st)
        read = lambda lines, name: [r for line in lines for r in [self.read_line(line, name, st, own, pools, types, kinds, lang)]]
        aims = {r['aim'] for r in read(item['lines'], item['name']) if r['state'] in ('works', 'conditional')} - {'find', ''}
        heart = next((r['aim'] for r in read(item['lines'], item['name']) if r['state'] == 'works' and r['aim'] in ('minion', 'level') and 'to Level of' in r['line'][0]), '')

        def place(raw):
            if isinstance(where, str):
                return {**build, 'loadout': {**build['loadout'], where: raw}}
            return {**build, 'loadout': {**build['loadout'], 'items': [raw if k == where[1] else i for k, i in enumerate(build['loadout']['items'])]}}
        hand = {'main': 'weapon', 'main2': 'weapon', 'off': 'offhand', 'off2': 'offhand'}.get(key)
        tries = []
        for name, u in self.d.uniques.items():
            source = self.ix.sources.get('unique:' + name)
            fits = u['slot'] == slot or hand == 'weapon' and u['slot'] == 'weapon' and item['type'] == self.d.kinds.get(u['base'], '') or hand == 'offhand' and u['slot'] == 'offhand'
            if not source or not fits or name in {i['name'] for i in self.d.worn(st['load'])}:
                continue
            rows = read(u['lines'], name)
            share = {r['aim'] for r in rows if r['state'] in ('works', 'conditional')} & aims
            grants = {line for line in u['lines'] if line in self.stones or line.startswith('Grants Skill')} & set(item['lines'])
            if not grants and heart and heart not in share:             # sayıyı taşıyan asıl satır (minion / skill seviyesi) yoksa aynı işi görmez
                continue
            if self.b.gate.light(st, self.d.item({'name': name}), key if hand else self.b.gate.place(slot)):          # ana skill'i kapatan eşya alternatif değildir
                continue
            tries.append((-3 * len(grants), -len(share), name, rows, share))
        out = []
        for _, _, name, rows, share in sorted(tries, key=lambda r: r[:3])[:MAX_TRIES]:
            after = self.state(place({'name': name, **({'slot': slot} if not hand else {})}), lang)
            _, after, off = self.settle(place({'name': name}), after, st, lang)
            snap = self.snapshot(after)
            kept, missed = [r for k, r in jobs.items() if k in snap], [r for k, r in jobs.items() if k not in snap]
            fresh = [r for r in self.fall(snap, full) if r['kind'] not in ('damage', 'support')]
            if core and not any(r['key'] in core for r in kept):        # eşyanın asıl işini hiç görmüyorsa alternatif değildir
                continue
            if not kept and not {r['aim'] for r in rows if r['state'] == 'works'} & aims:
                continue
            level, source = self.ix.sources['unique:' + name]['level'], self.ix.sources['unique:' + name]
            wear = self.b.gate.wear(st, self.d.item({'name': name}), key if hand else self.b.gate.place(slot), lang)
            whole = not [r for r in missed if r['key'] in core]
            blocked = bool(off) or not self.wearable(after)
            out.append((not (whole and not blocked), len([r for r in missed if r['key'] in core]), len(missed), -len(kept), -len(share), name, {
                'same': [PURPOSE[a][1 if lang == 'en' else 0] for a in sorted(share) if a in PURPOSE][:6],
                'gate': self.b.gate.see(st, self.d.item({'name': name}), key if hand else self.b.gate.place(slot), lang), 'name': name, 'card': self.ix.card(source['id'], lang), 'whole': whole and not blocked, 'kept': [self.brief(r) for r in kept][:8], 'lost': [self.brief(r) for r in missed][:8], 'gained': [self.brief(r) for r in fresh][:6],
                'cost': [r['line'] for r in rows if r['state'] == 'cost'][:4], 'idle': [r['line'] for r in rows if r['state'] == 'idle'][:3], 'level': level, 'tooHigh': any(r['key'] == 'level' for r in wear['missing']), 'short': [f'{r["need"]} {r["name"]}' for r in wear['missing'] if r['key'] != 'level'],
                'change': t(f'{off} ile birlikte takılamaz; onu da değiştirmen gerekir.', f'It cannot be worn with {off}; you would have to change that too.') if off else '', 'state': 'conflict' if blocked else 'text' if whole and kept else 'conditional'}))
        rows = [row for *_, row in sorted(out, key=lambda r: r[:6])][:8]
        stones = [line for line in item['lines'] if line in self.stones]
        far = self.b.distance(st['char']['cls'], st['ids']) if stones and st['char']['cls'] else {}
        tree = [{'node': i, 'name': node['n'], 'cost': far.get(i), 'line': self.ix.row((node.get('s') or [''])[0], lang)} for i, node in (self.d.tree.get('nodes') or {}).items() if node.get('t') == 'keystone' and node.get('n') in stones and i not in st['ids']]
        gives = [re.sub(r'^Grants Skill: (?:Level \S+ )?', '', line) for line in (self.d.bases.get(item['base']) or {}).get('lines') or [] if line.startswith('Grants Skill')] if not item['source'] else []
        return {'slot': key, 'name': item['name'], 'base': {'name': item['base'], 'gives': gives} if gives else None, 'jobs': [self.brief(r) for r in jobs.values()][:12], 'core': len(core), 'rows': rows, 'full': any(r['whole'] and r['kept'] for r in rows), 'tree': tree[:3], 'fell': fell}
