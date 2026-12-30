"""Kombo Keşfi'nin (combo.py) sözlüğü: motorun henüz tanımadığı olaylar, etkiler, oynanış davranışları ve oyunun kendi tetikleme kuralları.

Burada hazır kombo YOKTUR ve hiçbir eşya, skill ya da pasif adı geçmez (testlidir). Bir parçanın nereye girdiğini her zaman kendi oyun metni söyler.
Olay adları mechrules.EVENTS'ten gelir; EVENTS buraya yalnız o tabloda olmayanları ekler. Bütün adlar (Türkçe, İngilizce).
"""
import re

RULES = '3'                                                                    # kurallar değişince artar: eski bağlantı ve önbellek kullanılmaz
LIMITS = {'stages': 5, 'width': 14, 'per_event': 26, 'grow': 7, 'proofs': 260, 'page': 9, 'family': 8, 'loop': 4}      # arama sınırları: tek yerden değişir

# ---------- olaylar: (tür, Türkçe, İngilizce, onu BEKLEYEN cümle, onu YAPAN) ----------
# Yapan: 'scope:X' = oyun verisinde bu türü taşıyan ve senin kullandığın skill; 'type:Spell'; 'eats:a,b' = bu kaynağı harcayan parça; 'you' = tuşla ya da kendiliğinden olan eylem.
_WHEN = r'(?:[Ww]hen(?:ever)?|[Ee]ach time|[Aa]fter|[Ii]f) (?:you|your [\w ]+?) (?:next )?'
EVENTS = {
    'use_slam': ('act', 'Slam kullanma', 'Using a Slam', rf'{_WHEN}use an? Slam|[Yy]our Slams [Tt]rigger|Supported Slams [Tt]rigger|Supports Slams', 'scope:Slam'),
    'use_strike': ('act', 'Strike kullanma', 'Using a Strike', rf'{_WHEN}use an? Strike\b|causes Strikes to [Tt]rigger', 'scope:Strike'),
    'use_warcry': ('act', 'Warcry kullanma', 'Using a Warcry', rf'{_WHEN}(?:use an? )?Warcry\b|Supports Warcries, [Tt]rigger', 'scope:Warcry'),
    'place_banner': ('act', 'Banner dikme', 'Placing a Banner', rf'{_WHEN}place an? Banner', 'scope:Banner'),
    'summon_totem': ('act', 'Totem dikme', 'Summoning a Totem', rf'{_WHEN}[Ss]ummon an? Totem', 'scope:SummonsTotem'),
    'fire_projectile': ('act', 'Projectile Attack atma', 'Firing a Projectile Attack', rf'\bfiring a Projectile Attack|{_WHEN}(?:fire|use) an? (?:Attack Projectile|Projectile Attack)', 'scope:RangedAttack'),
    'cast_spell': ('act', 'Spell kullanma', 'Casting a Spell', rf'{_WHEN}cast (?:an? )?Spells?\b|\bon casting a Spell', 'type:Spell'),
    'use_attack': ('act', 'Attack kullanma', 'Using an Attack', rf'{_WHEN}(?:use an )?Attack\b', 'type:Attack'),
    'use_skill': ('act', 'Skill kullanma', 'Using a Skill', rf'{_WHEN}use a (?:damaging )?Skill\b', 'type:any'),
    'mark_active': ('act', 'Mark\'ın etkinleşmesi', 'A Mark activating', r'[Ww]hen your Marks? [Aa]ctivate|Mark Skills[^.]* when they are Activated', 'scope:Mark'),
    'trap_set': ('act', 'Tuzağın tetiklenmesi', 'A Trap being triggered', r'[Ww]hen a Trap is Triggered', 'scope:ThrowsTrap'),
    'hazard': ('act', 'Hazard\'ın çalışması', 'A Hazard going off', r'[Ww]hen (?:one of )?your Hazards (?:detonate|are activated)', 'scope:Hazard'),
    'shapeshift': ('act', 'Biçim değiştirme', 'Shapeshifting', rf'{_WHEN}Shapeshift', 'scope:Shapeshift'),
    'reload': ('act', 'Crossbow doldurma', 'Reloading', rf'{_WHEN}Reload', 'scope:CrossbowAmmoSkill'),
    'landing': ('act', 'Sıçrayıp yere inme', 'Leaping and landing', r'\b[Ww]hen (?:you )?land(?:ing)?\b|[Tt]rigger [^.]* on landing', 'text:leap'),
    'remnant': ('act', 'Remnant toplama', 'Picking up a Remnant', r'picking up (?:a )?Remnants?', 'text:remnant'),
    'flask_use': ('you', 'Flask içme', 'Using a Flask', rf'{_WHEN}use an? (?:Life |Mana )?Flask|Using a (?:Life|Mana) Flask', 'you'),
    'charm_use': ('you', 'Charm\'ın çalışması', 'A Charm being used', r'when one of your Charms is used', 'you'),
    'minion_dies': ('act', 'Minion\'ının ölmesi', 'Your Minion dying', r'when one of your [\w ]*Minions is Killed|when an? Minion is [Kk]illed', 'text:minion'),
    'empowered': ('state', 'Empowered (güçlendirilmiş) vuruş', 'An Empowered attack', r'(?!x)x', 'empower'),
    'charge_used': ('resource', 'Charge harcama', 'Consuming a Charge', rf'{_WHEN}[Cc]onsume an? Charge', 'eats:power,frenzy,endurance'),
    'corpse_used': ('resource', 'Ceset tüketme', 'Consuming a Corpse', rf'{_WHEN}[Cc]onsume an? Corpse', 'eats:corpse'),
    'infusion_used': ('resource', 'Infusion harcama', 'Consuming an Infusion', rf'{_WHEN}[Cc]onsume an? Elemental Infusion', 'eats:fire_infusion,cold_infusion,lightning_infusion'),
}
EVENTS = {k: (kind, tr, en, re.compile(p), who) for k, (kind, tr, en, p, who) in EVENTS.items()}
MAKES_BY_TEXT = {'leap': re.compile(r'\b[Ll]eap(?:s|ing)?\b|\b[Jj]ump(?:s|ing)? (?:in|on|into)'), 'remnant': re.compile(r'\b(?:spawn|create|drop)\w* (?:an? )?(?:[\w-]+ )?Remnants?\b'), 'minion': re.compile(r'^(?:Raise|Summon|Reviv)', re.M)}

# Bir skill'in başka bir skill'i güçlendirmesi: hangisini güçlendirdiği cümlede yazar ("your next Melee Attacks").
EMPOWERS = re.compile(r"(?<!annot )\bEmpower(?:s|ing)? (?:one |(?:the |your |also )*(?:next |subsequent |additional )*(?:few |\d+ )*)(?P<what>attacks\b|[A-Z][\w-]*(?: (?:or |[A-Z])[\w-]*)*)")
NARROW = ('Repeatable', 'Cascadable', 'Mana-costing')                        # güçlendirilecek skill'de aranan ek nitelik
NOT_EMPOWERED = re.compile(r'\bCannot Empower (\w+) Skills\b|\bCannot Empower Skills with a (Cooldown)\b')
EXTRA = re.compile(r"\bon \w+ Ground\b|\bOverkill\b|\bif you(?: have|'ve)\b[^.]*")                 # öldürmeye eklenen, ayrıca sağlanması gereken şart

# Motorun bildiği olayları bekleyen ama mechrules'un atladığı yazımlar: (olay, cümle)
MORE = [(event, re.compile(p)) for event, p in (
    ('kill', r'\b[Tt]rigger[^.]*\bon kill\b'), ('enemy_hit', r'Energy Shield is damaged by Enemy Hits'),
    ('power', rf'{_WHEN}(?:gain|generate) an? Power Charge|Generating a Power Charge with|Generate a Power Charge with'), ('frenzy', rf'{_WHEN}(?:gain|generate) an? Frenzy Charge|Generating a Frenzy Charge with'),
    ('endurance', rf'{_WHEN}(?:gain|generate) an? Endurance Charge|Generating an Endurance Charge with'),
    ('hit_taken', r'^(?:Deal )?[\d(][\d() to-]* (?:\w+ )?Thorns damage'), ('crit', r'\bon (?:Melee )?Critical Hits?\b'), ('hit', r'[Tt]rigger\w* [^.]*\b(?:on (?:Attack Hit|Hitting)|when (?:they|a Hit from Supported Skills)? ?[Hh]it)|\bon Hit with (?:Spells|Attacks)\b'),
    ('armour_break', r'[Tt]rigger\w* [^.]*when they Fully Break|Hit an enemy with Fully Broken Armour'), ('curse', r'[Tt]rigger\w* [^.]*\b(?:each target (?:they curse|Cursed)|Cursed targets die|targets Cursed by)'),
    ('shock', r'^Shocking (?:or Electrocuting )?a target with|Skill when a Hit from Supported Skills Shocks'), ('electrocute', r'^(?:Shocking or )?Electrocuting a target with'))]

# ---------- oyuncunun kendi yaptığı ya da başına gelen başlangıçlar: olay -> (Türkçe, İngilizce, tuş gerekir mi, savaşta sürekli mi) ----------
ACTS = {
    'moving': ('Yürürsün', 'You walk', False), 'sprinting': ('Sprint atarsın', 'You Sprint', True), 'stationary': ('Yerinde durursun', 'You stand still', False), 'auto': ('Kendi kendine, belli aralıklarla', 'On its own, at intervals', False),
    'presence': ('Düşman Presence\'ına girer', 'An enemy enters your Presence', False), 'dodge': ('Dodge Roll atarsın', 'You Dodge Roll', True), 'hit_taken': ('Düşman sana vurur', 'An enemy hits you', False), 'enemy_hit': ('Düşman sana vurur', 'An enemy hits you', False),
    'damage_taken': ('Hasar alırsın', 'You take damage', False), 'block': ('Bir vuruşu bloklarsın', 'You Block a hit', False), 'evade': ('Bir vuruştan kaçarsın', 'You Evade a hit', False), 'deflect': ('Bir vuruşu Deflect edersin', 'You Deflect a hit', False),
    'flask_use': ('Flask içersin', 'You use a Flask', True), 'charm_use': ('Charm\'ın kendiliğinden çalışır', 'Your Charm is used by itself', False),
}
# Skill'inle yaptığın eylemler: olay -> (Türkçe, İngilizce)
DEEDS = {'hit': ('{0} ile vurursun', 'You hit with {0}'), 'crit': ('{0} ile kritik vurursun', 'You Critically Hit with {0}'), 'kill': ('{0} ile düşman öldürürsün', 'You kill an enemy with {0}'), 'killing_blow': ('{0} öldürücü vuruşu yapar', '{0} lands the Killing Blow'),
         'enemy_dies': ('{0} ile düşman ölür', 'An enemy dies to {0}'), 'shatter': ('{0} ile donmuş düşmanı öldürürsün', 'You kill a Frozen enemy with {0}')}
DEED = ('{0} kullanırsın', 'You use {0}')

# ---------- oyunun tetikleme kuralları: anahtar -> (sözlük terimi, sözlükte geçen cümle, Türkçe) ; İngilizcesi cümlenin kendisidir ----------
GAME = {
    'energy': ('Energy', 'Energy cannot be gained from direct effects of Triggered Skills.', 'Tetiklenen skill\'lerin doğrudan etkilerinden Energy kazanılmaz.'),
    'not_use': ('Triggered Skills', 'Triggering a Skill does not count as using it.', 'Bir skill\'in tetiklenmesi, onu kullanmak sayılmaz.'),
    'twice': ('Triggered Skills', 'If multiple methods of Triggering a Skill attempt to apply to the same skill, that skill will be disabled.', 'Aynı skill\'i iki ayrı şey tetiklemeye çalışırsa o skill devre dışı kalır.'),
    'channel': ('Triggered Skills', 'Channelled Skills cannot be Triggered.', 'Channelling skill\'ler tetiklenemez.'),
    'meta': ('Meta Gems', 'Meta Gems can never be socketed into other Meta Gems.', 'Meta gem başka bir meta gem\'in içine konamaz.'),
}
GAIN = re.compile(r'\b[Gg]ains? (?:[\d.]+ )?Energy\b')            # Energy ile çalışan meta gem
NEEDS_USE = {'use_slam', 'use_strike', 'use_warcry', 'place_banner', 'summon_totem', 'fire_projectile', 'cast_spell', 'use_attack', 'use_skill', 'reload', 'landing', 'shapeshift'}      # tetiklenen skill bunları yapmış sayılmaz
BY_HAND = re.compile(r'\b(?:you use yourself|you cast yourself|[Ss]kills you use yourself)\b')
RATE = re.compile(r'(?:no more than|at most) (?:once|one|\d+ times?)[^.,;]*|\bonce (?:every|per) [^.,;]*|\bevery [\d.()-]+ (?:seconds?|metres?)\b[^.,;]*|[Ll]imit(?:ed)? [^.,;]*')
CHANCE = re.compile(r'(?<![\d.])(?!100%)([\d.]+|\([\d.]+-[\d.]+\))% chance|\bchance to\b')

# ---------- etkiler (ters keşfin hedefleri): anahtar -> (Türkçe, İngilizce, desen) ; desen etkinin kendi cümlelerinde aranır ----------
EFFECTS = {
    'tornado': ('Kasırga (tornado, twister)', 'Tornadoes and twisters', r'\b[Tt]ornado(?:es)?\b|\b[Tt]wisters?\b|\b[Ww]hirlwinds?\b'), 'storm': ('Fırtına, yağmur, meteor', 'Storms, rains and meteors', r'\b(?:[Ss]torms?|[Mm]eteors?|[Cc]omets?|[Rr]ains? down|fall(?:s|ing)? from the sky)\b'),
    'blast': ('Patlama', 'Explosions', r'\b[Ee]xplo(?:de|sion|ding)\w*\b|\bbursts?\b|[Ss]hockwave'), 'bolt': ('Yıldırım düşürme', 'Lightning bolts and beams', r'\b[Ll]ightning [Bb](?:olts?|eams?)\b|\b[Bb]olts? of (?:[Ll]ightning|electricity)\b|\bChain(?:ing|ed)? Lightning\b'),
    'volley': ('Çoğalan ya da seken mermiler', 'Extra or chaining Projectiles', r'additional (?:Projectiles?|Arrows?)|\bChain(?:s|ing)?\b|\b[Ff]ires? (?:\d+|a (?:nova|spray|volley))|Fragments?\b|\bFork'), 'ground': ('Zemin etkisi', 'Ground effects', r'\b(?:Ignited|Chilled|Shocked|Consecrated|Cursed|Burning|Thorny|Blood) Ground\b|\bleaves? [^.]*(?:Ground|patch)'),
    'area': ('Sürekli alan hasarı', 'Continuous area damage', r'\b(?:[Dd]amages?|[Hh]its?|[Dd]eals? [^.]*damage|[Pp]ulses?|[Zz]aps?|[Dd]rops?)\b[^.]*\bevery [\d.()-]+ (?:seconds?|metres?)|damag\w+ (?:enemies|all enemies) (?:around|surrounding|near)'),
    'minion': ('Kendiliğinden çıkan yardımcı', 'Summoned helpers', r'\b(?:[Ss]ummon|[Cc]onjure|[Rr]aise|spawn|call(?:s|ed)? forth|[Cc]reate)\w* [^.]*\b(?:Minions?|Swarms?|Shades?|Spirits?|Apparitions?|Mirages?|Wolf|illusory copy|Remnants?|Mimic)'),
    'mirage': ('Skill\'ini senin yerine kullanan şey', 'Something that uses your skill for you', r'\bMirages?\b|\bMimic\b|socketed [\w ]*(?:Attacks|Spells|Skills)'),
    'charge': ('Charge ve kaynak kazanma', 'Gaining Charges and resources', r'\b(?:[Gg]ain|[Gg]rant|[Gg]enerate)\w*\b[^.]*\b(?:Charges?|Rage|Glory|Combo|Infusions?|Surges?|Seals?)\b'), 'heal': ('Life, Mana ya da Energy Shield kazanma', 'Recovering Life, Mana or Energy Shield', r'\b(?:[Rr]ecover|[Rr]egenerate|[Ll]eech|[Hh]eals?|[Rr]estore|[Rr]ecoup|gained when)\w*\b'),
    'guard': ('Savunma (Guard, kalkan, azaltma)', 'Defence (Guard, barriers, mitigation)', r'\bGuard\b|\bFortif|less [\w ]*[Dd]amage taken|\bbarrier\b|\babsorbs? (?:all |the |some )*(?:[\w ]+ )?[Dd]amage\b|(?:enter(?:s|ing)?|grants? you) Stealth\b|[Dd]amage [^.]*\bprevented\b'), 'speed': ('Hız kazanma', 'Speed', r'\bOnslaught\b|\bTailwind\b|\bincreased (?:Movement|Attack|Cast|Skill) Speed\b|\bArcane Surge\b|\bHaste\b'),
    'dot': ('Zamanla hasar', 'Damage over time', r'\b(?:Poison|Bleed|Ignit|Corrupted Blood|Decay|Burning|[Dd]amage over [Tt]ime)'), 'control': ('Düşmanı durdurma', 'Stopping enemies', r'\b(?:Freez(?:es?|ing)\b|Electrocut(?:es?|ing)\b|Pin(?:s|ning)\b|Heavy Stun(?:s|ning)?\b(?!ned)|Immobilis|Hinder|Slow(?:s|ing)?\b(?!ing Potency))'),
    'cooldown': ('Cooldown\'ı atlatma ya da sıfırlama', 'Skipping or resetting a cooldown', r'[Cc]ooldown[^.]*\b(?:bypass|reset|skip)|\b(?:reset|skip|bypass)\w*\b[^.]*[Cc]ooldown'), 'thorns': ('Karşılık hasarı (Thorns)', 'Thorns damage', r'\bThorns\b|\b[Rr]etaliat'), 'cast': ('Başka bir skill\'in çalışması', 'Another skill going off', r'\b[Tt]riggers? (?:the |a )?[A-Z]'),
    'extra': ('Kazanılmış ek vuruş ya da güçlendirme', 'Empowered or extra strikes', r'\bEmpower|\bAncestrally Boosted|\bVampirically Boosted|additional Strikes?|\bRepeat'),
}
EFFECTS = {k: (tr, en, re.compile(p)) for k, (tr, en, p) in EFFECTS.items()}
HURTS = {'thorns', 'tornado', 'storm', 'blast', 'bolt', 'volley', 'area', 'dot', 'minion', 'mirage'}
GOALS = ('tornado', 'blast', 'storm', 'bolt', 'volley', 'area', 'mirage', 'minion', 'charge', 'heal', 'guard', 'cooldown')          # ters keşif ekranında gösterilen sıra

# ---------- oynanış davranışları: hazır build değil, zincirin NE YAPTIĞINA bakan süzgeç ----------
# start: başlangıç olayı | has: zincirde geçen olay | does: etki | tag: sorunun başka bir özelliği (combo.Finder.behaves)
STYLES = {
    'auto': (('Skill\'ler benim yerime çalışsın', 'Skills fire on their own'), ('Vururken, öldürürken ya da yürürken başka skill\'ler kendiliğinden çalışır.', 'Other skills go off by themselves while you hit, kill or walk.'), {'tag': 'auto'}),
    'walk': (('Sadece yürüyerek oynamak', 'Just walk'), ('Hareket ettikçe ya da belli aralıklarla kendi kendine işleyen etkiler.', 'Effects that work while you move or at intervals.'), {'start': ('moving', 'sprinting', 'auto', 'presence'), 'level': ('full', 'prep')}),
    'one': (('Neredeyse tek tuş', 'Almost one button'), ('Bir tuşa basarsın; gerisi zincirleme gelir.', 'You press one button and the rest follows.'), {'tag': 'one'}),
    'chain': (('Zincirleme patlama', 'Chain explosions'), ('Ölen düşman patlar, patlama yenilerini öldürebilir.', 'Dying enemies explode and may kill more.'), {'has': ('kill_explosion', 'chain_explosion', 'corpse_explosion')}),
    'storm': (('Ekranı mermi doldursun', 'Projectile storm'), ('Bir atıştan çoğalan, seken ya da parçalanan mermiler.', 'Projectiles that multiply, chain or split.'), {'does': ('volley',)}),
    'cascade': (('Büyüler büyüleri başlatsın', 'Spell cascade'), ('Bir olay, yuvaya koyduğun Spell\'leri çalıştırır.', 'An event casts the Spells you socketed.'), {'tag': 'spells'}),
    'freeze': (('Dondur ve parçala', 'Freeze and Shatter'), ('Freeze\'i harcayan ya da Shatter ile başlayan etkiler.', 'Effects that spend Freeze or start on Shatter.'), {'has': ('freeze', 'shatter')}),
    'crit': (('Kritik vuruş başlatsın', 'Critical trigger'), ('Her kritik vuruş başka bir şey başlatır.', 'Critical Hits start something else.'), {'has': ('crit',)}),
    'ignite': (('Yangını yay', 'Spreading fire'), ('Ignite\'tan doğan ya da onu yayan etkiler.', 'Effects born from Ignite.'), {'has': ('ignite',)}),
    'poison': (('Zehri zincirle', 'Poison chain'), ('Poison\'ı yayan, harcayan ya da patlatan etkiler.', 'Effects that spread, spend or detonate Poison.'), {'has': ('poison',)}),
    'revenge': (('Bana vuran pişman olsun', 'Hit me and regret it'), ('Hit ya da hasar alınca kendiliğinden karşılık verir.', 'Answers by itself when you are hit.'), {'start': ('hit_taken', 'enemy_hit', 'damage_taken')}),
    'dodge': (('Dodge Roll ile saldır', 'Fight by Dodge Rolling'), ('Yuvarlanmak bir şeyi başlatır.', 'Rolling starts something.'), {'start': ('dodge',)}),
    'block': (('Bloklayarak saldır', 'Fight by Blocking'), ('Blokladığın her vuruş işine yarar.', 'Every blocked hit works for you.'), {'start': ('block', 'evade', 'deflect')}),
    'charges': (('Charge motoru', 'Charge engine'), ('Charge biriktirip bir şeye çevirir.', 'Builds Charges and turns them into something.'), {'has': ('power', 'frenzy', 'endurance', 'charge_used')}),
    'loop': (('Kendini besleyen döngü', 'Self-feeding loop'), ('Zincirin sonu, başını yeniden besler. Ne zaman durduğu yazılır.', 'The end feeds the start again. When it stops is stated.'), {'tag': 'loop'}),
    'minion': (('Yardımcılar savaşsın', 'Let helpers fight'), ('Zincirin sonunda senin yerine savaşan bir şey çıkar.', 'The chain ends with something that fights for you.'), {'does': ('minion',)}),
    'cooldown': (('Cooldown\'ı atlat', 'Skip cooldowns'), ('Bir kaynak ya da olay cooldown\'ı kaldırır.', 'A resource or event removes a cooldown.'), {'does': ('cooldown',)}),
    'boss': (('Tek hedefe hazırlan', 'Set up for bosses'), ('Ölen düşman istemeyen, boss üstünde de kurulabilen zincirler.', 'Chains that need no dying enemy and can run on a boss.'), {'tag': 'boss'}),
    'clear': (('Ekranı temizle', 'Clear the screen'), ('Kalabalıkta büyüyen, öldürdükçe yayılan zincirler.', 'Chains that grow in packs and spread on kills.'), {'tag': 'clear'}),
    'defence': (('Savunma saldırıya dönsün', 'Defence that hits back'), ('Bloklamak, kaçmak ya da vurulmak hasara dönüşür.', 'Blocking, dodging or being hit turns into damage.'), {'tag': 'counter'}),
    'hybrid': (('Attack ile Spell birlikte', 'Attack and Spell together'), ('Attack\'ın bir Spell\'i, ya da Spell\'in bir Attack\'ı başlatır.', 'An Attack starts a Spell, or the other way round.'), {'tag': 'hybrid'}),
}
FRONT = ('auto', 'walk', 'one', 'chain', 'storm', 'cascade', 'freeze', 'revenge')      # ilk ekranda açık duranlar; ötekiler "daha fazla"da

# ---------- güven, döngü ve boyutların sözleri ----------
TRUST = {'verified': ('Metinle doğrulanmış', 'Confirmed by game text'), 'conditional': ('Koşullu', 'Conditional'), 'experimental': ('Deneysel', 'Experimental'), 'missing': ('Eksik zincir', 'Incomplete chain'), 'invalid': ('Geçersiz', 'Invalid')}
TRUST_SAY = {
    'verified': ('Her halka oyun metninde açıkça yazıyor. Oyunda denenmiş demek değildir.', 'Every link is stated in the game text. That does not mean it was tried in game.'),
    'conditional': ('Halkalar metinde yazıyor; ama şans, birikim ya da bir koşul gerekiyor.', 'The links are in the text, but they need luck, buildup or a condition.'),
    'experimental': ('En az bir halkayı metin açıkça söylemiyor. Oyunda denemeden güvenme.', 'The text does not clearly state at least one link. Try it in game before relying on it.'),
    'missing': ('Zincir kurulabilir; ama eksik bir parça var.', 'The chain can work, but a piece is missing.'), 'invalid': ('Bir oyun kuralı bu zinciri engelliyor.', 'A game rule blocks this chain.')}
ORDER = ('verified', 'conditional', 'experimental', 'missing', 'invalid')
LOOPS = {
    'steady': ('Kendini sürdürebilir', 'Can sustain itself'), 'conditional': ('Şartlara bağlı sürer', 'Keeps going under conditions'), 'starter': ('Başlatmak için ilk kaynak gerekir', 'Needs a first resource to start'),
    'drains': ('Kaynak tükenince durur', 'Stops when the resource runs out'), 'blocked': ('Oyun kuralı döngüyü keser', 'A game rule cuts the loop'), 'unknown': ('Sürüp sürmeyeceği metinden anlaşılmıyor', 'The text does not say whether it keeps going')}
SCORES = {
    'synergy': ('Mekanik uyum', 'Mechanical fit'), 'novel': ('Alışılmadıklık', 'Unusual'), 'auto': ('Kendiliğinden işleme', 'Automation'), 'damage': ('Hasar potansiyeli', 'Damage potential'), 'clear': ('Harita', 'Map clear'), 'boss': ('Boss', 'Bosses'),
    'sustain': ('Kaynağın yetmesi', 'Resource upkeep'), 'ease': ('Kurması kolay mı', 'Ease of setup'), 'buttons': ('Az tuş', 'Few buttons'), 'freedom': ('Eşya serbestliği', 'Gear freedom'), 'trust': ('Güvenilirlik', 'Reliability')}
LEVELS = (('düşük', 'low'), ('orta', 'medium'), ('yüksek', 'high'))
KINDS = {'skill': ('Skill', 'Skill'), 'support': ('Support', 'Support'), 'unique': ('Unique eşya', 'Unique item'), 'passive': ('Pasif', 'Passive'), 'ascendancy': ('Ascendancy', 'Ascendancy'), 'mod': ('Rare modu', 'Rare modifier'), 'base': ('Taban eşya', 'Base item'), 'rune': ('Rune ve soket', 'Rune or socketable')}
SLOTS = {'w_bow': 'weapon', 'w_': 'weapon', 'o_': 'offhand', 'j_': 'jewel', 'f_': 'flask'}
SCENES = {'normal': ('Normal düşmanlar', 'Normal enemies'), 'rare': ('Rare düşman', 'Rare enemy'), 'alone': ('Tek başına boss', 'Lone boss'), 'adds': ('Yanında düşman olan boss', 'Boss with adds'), 'resist': ('Yüksek dirençli boss', 'Boss with high resistances'), 'status': ('Durum etkisine dirençli boss', 'Boss resistant to ailments')}

# ---------- halkanın notları: kod -> (Türkçe, İngilizce) ----------
WHY = {
    'chance': ('Metin bir şans yazıyor: her seferinde olmaz.', 'The text states a chance: it does not happen every time.'),
    'kill': ('Bunun için bir düşmanın ölmesi gerekir.', 'An enemy has to die for this.'),
    'crit': ('Kritik vuruş gerekir; ne sıklıkta olacağı Critical Hit Chance değerine bağlıdır.', 'Needs a Critical Hit; how often depends on your Critical Hit Chance.'),
    'buildup': ('Bu durum vurdukça birikir; dirençli düşmanda geç olur ya da hiç olmaz.', 'This state builds up with hits; it comes late or never on resistant enemies.'),
    'ailment': ('Bu etki her vuruşta garanti değildir; hasarına ve düşmana bağlıdır.', 'This effect is not guaranteed on every hit; it depends on your damage and the enemy.'),
    'when': ('Metindeki koşul sürdüğü sürece çalışır.', 'Works only while the stated condition holds.'),
    'then': ('Parça bunu kendi cümlesindeki şart gerçekleşince yapar; cümleyi oku.', 'The piece does this once the condition in its own sentence is met; read the sentence.'),
    'again': ('Tetiklenen bir skill\'in bunu da başlatacağını metin açıkça söylemiyor. Oyunda dene.', 'The text does not clearly say that a triggered skill also starts this. Try it in game.'),
    'blast': ('Patlamanın öldürdüğü düşmanın senin öldürdüğün sayıldığını metin söylemiyor.', 'The text does not say that a kill by the explosion counts as yours.'),
    'optional': ('Skill bu olmadan da çalışır; bu halka ona ek bir iş yaptırır.', 'The skill works without it; this link adds something extra.'),
    'bypass': ('Skill bu olmadan da çalışır; bu halka yalnız cooldown\'ı atlatır.', 'The skill works without it; this link only skips the cooldown.'),
    'open': ('Metin bunun zorunlu olup olmadığını söylemiyor.', 'The text does not say whether this is mandatory.'),
    'energy': ('Her seferinde değil: olay Energy biriktirir, Energy dolunca yuvadaki skill\'ler çalışır.', 'Not every time: the event builds Energy, and the socketed skills fire when it is full.'),
    'fills': ('Birden çok kez gerekir: kaynak dolana kadar birikir.', 'Takes several times: the resource builds up until full.'),
    'own': ('Bu etki kendi özel kaynağını da harcar; onu nasıl kazandığını parçanın metninde oku.', 'This effect also spends a resource of its own; read the piece to see how you gain it.'),
    'socket': ('Meta gem, yuvasına koyduğun skill\'i kendisi çalıştırır. Oyun verisindeki tür kuralı bu skill\'i kabul ediyor.', 'The Meta gem fires the skill you socket. The type rule in the game data accepts this skill.'),
    'detonate': ('Bunu sen yaparsın: Detonator skill\'ini nesnenin üstüne kullanırsın, patlayan nesnedir. Nesne, skill\'ini başlatmaz.', 'You do this yourself: use the Detonator skill on the object, and the object explodes. The object does not start your skill.'),
    'empowered': ('Güçlendirme belli sayıda vuruş ya da kısa bir süre içindir; bitince yeniden kullanırsın.', 'The Empowerment covers a number of attacks or a short time; use it again when it ends.'),
    'narrow': ('Metin yalnız belli skill\'leri güçlendirir; seçtiğin skill\'in buna uyduğu veriden kesin değil.', 'The text only Empowers certain skills; the data does not make it certain that yours is one of them.'),
    'extra': ('Cümlede ayrıca sağlaman gereken ek bir şart yazıyor.', 'The sentence states one more condition you have to meet.'),
    'after': ('Bu etki bir düşman öldükten sonra doğar; ilk ölümü kendisi başlatamaz.', 'This effect is born after an enemy dies; it cannot cause that first death.'),
    'actor': ('Skill\'i senin yerine başka bir şey kullanıyor. Yaptığı vuruşun ya da öldürmenin senin sayıldığını metin söylemiyor.', 'Something else uses the skill for you. The text does not say its hits or kills count as yours.'),
    'spent': ('Bir önceki adım bu durumu düşmandan harcıyor. Oyun sözlüğü yalnız Freeze\'in Rare ve Unique düşmanda fazladan harcanabildiğini yazıyor; Normal düşmanda durumu yeniden yapman gerekir.', 'The step before spends this state. The game glossary only says Freeze can be spent again on Rare and Unique enemies; on Normal enemies you have to apply the state again.'),
    'proxy': ('Yuvaya koyduğun skill\'i senin yerine başka bir şey kullanır. Oyun verisindeki tür kuralı bu skill\'i kabul ediyor.', 'Something else uses the socketed skill for you. The type rule in the game data accepts this skill.'),
}
HANDS = ('Block şansı bir Shield ya da başka bir parça ister; bu silah iki eli de kullandığı için Shield takılamaz.', 'Block chance needs a Shield or another source; this weapon takes both hands, so a Shield does not fit.')
RELATION = {'bypass': ('cooldown\'ı atlatır', 'skips the cooldown of'), 'detonates': ('patlatabilir', 'can be detonated by'), 'empowers': ('güçlendirir', 'empowers'), 'adds': ('ek etkisini açar', 'adds an effect to'), 'opens': ('kullanılabilir kılar', 'makes usable'), 'triggers_on': ('başlatır', 'triggers'), 'consumes': ('harcanır', 'is consumed by'), 'requires': ('gerekir', 'is needed by'), 'fills': ('doldurur', 'fills'), 'fired': ('çalıştırır', 'fires'), 'proxy': ('senin yerine kullanır', 'uses for you')}
# Neden elendi: kod -> (Türkçe, İngilizce)
CUT = {
    'level': ('Zincirdeki bir parça, yazdığın seviyeden sonra açılıyor.', 'A piece in the chain unlocks after the level you entered.'),
    'not_use': (GAME['not_use'][2], GAME['not_use'][1]), 'energy': (GAME['energy'][2], GAME['energy'][1]), 'channel': (GAME['channel'][2], GAME['channel'][1]),
    'meta': (GAME['meta'][2], GAME['meta'][1]), 'by_hand': ('Metin "kendin kullandığın" skill istiyor; tetiklenen skill uymuyor.', 'The text asks for a skill you use yourself; a triggered one does not fit.'),
    'tag': ('Yalnız etiketi (ör. Detonator) olaya benziyor; metninde o olayla başladığı yazmıyor. Yön ters ya da bağ yok.', 'Only its tag (such as Detonator) resembles the event; its text does not say the event starts it. The direction is wrong or there is no link.'),
    'qualifier': ('Metin özel bir öldürme ya da vuruş istiyor (ör. Empowered Attack); zincirdeki olay o türden değil.', 'The text asks for a special kill or hit (such as an Empowered Attack); the event in the chain is not of that kind.'),
    'after': ('Etki, bir ölümün sonucu; aynı ölümün nedeni sayılamaz.', 'The effect is the result of a death; it cannot be the cause of that death.'),
    'automation': ('Seçtiğin oynanış kendiliğinden işlemeli; bu zincirde tuşa basman gerekiyor.', 'The chosen playstyle has to run by itself; this chain needs button presses.'),
    'needs': ('Zorunlu bir ön koşulu zincirde kimse sağlamıyor (eksik zincir olarak gösterilir).', 'No piece in the chain provides a mandatory condition (shown as an incomplete chain).'), 'budget': ('Kaynak yetmiyor (Spirit ya da seviye).', 'Not enough of a resource (Spirit or level).'),
    'style': ('Değiştirince oynanış bozuluyor: daha çok tuş gerekiyor.', 'The swap breaks the playstyle: it needs more buttons.'), 'worse': ('Değiştirince zincir eksik kalıyor.', 'The swap leaves the chain incomplete.'), 'result': ('Aynı işi yapmıyor.', 'It does not do the same job.'),
    'support': ('Support, zincirdeki skill\'e takılmıyor.', 'The support does not fit the skill in the chain.'), 'act': ('Olayı yapan skill, metnin istediği türde değil (Melee, Attack, Spell...).', 'The skill doing it is not of the kind the text asks for (Melee, Attack, Spell...).'),
    'owner': ('Olayı sen değil, minion ya da müttefik yapıyor.', 'A minion or ally does it, not you.'), 'doer': ('Olayı yapacak, hasar veren bir skill yok.', 'No damaging skill is there to do it.'), 'refused': ('Mekanik motoru bu bağı reddetti.', 'The mechanic engine refused this link.'),
    'conflict': ('İki parça birbirine zıt koşul istiyor (hareket ederken / dururken).', 'The two pieces need opposite conditions (moving / stationary).'), 'private': ('Skill\'in kendi Glory\'si başka skill\'i doldurmaz.', 'A skill\'s own Glory does not fill another skill.'),
    'holds': ('Meta gem\'in tür kuralı bu skill\'i almıyor.', 'The Meta gem\'s type rule does not accept this skill.'), 'gear': ('Parçalar aynı karaktere birlikte takılamıyor (yuva, silah ya da Ascendancy).', 'The pieces cannot be worn together (slot, weapon or Ascendancy).'),
    'giver': ('Skill\'i veren eşya ya da pasif, öteki parçalarla birlikte olmuyor.', 'The item or passive granting the skill does not go with the rest.'), 'prevented': ('Zincirdeki bir parça, ötekinin istediği olayı engelliyor.', 'A piece in the chain prevents what another needs.'),
    'diverted': ('Zincirdeki bir parça, gereken durumu başka bir şeye çeviriyor.', 'A piece in the chain turns the needed state into something else.'), 'slot': ('İki parça aynı yuvayı istiyor.', 'Two pieces need the same slot.'), 'ascendancy': ('Tek karakterde iki Ascendancy gerekiyor.', 'It needs two Ascendancies on one character.'),
    'unreachable': ('Başka bir Ascendancy\'nin düğümü.', 'A node of another Ascendancy.'), 'conditions': ('Koşullar aynı anda sağlanamıyor.', 'The conditions cannot hold at the same time.'), 'self_not_enemy': ('Kendine verdiğin hasar, düşman vuruşu sayılmaz.', 'Damage you deal to yourself is not an enemy hit.'),
    'weapon': ('Silahlar birbirine uymuyor.', 'The weapons do not match.'), 'nothing': ('Zincirin sonu bir işe yaramıyor.', 'The end of the chain does nothing useful.'), 'filter': ('Seçtiğin süzgeçlere uymuyor.', 'It does not match your filters.'), 'link': ('Bir halka kurulamadı.', 'A link could not be made.'),
}
LOOP_WHY = {
    'enemies': ('Ölecek düşman olduğu sürece sürer; tek başına bir boss\'ta durur.', 'Goes on while there are enemies to kill; stops on a lone boss.'), 'chance': ('Şansa, birikime ya da bir koşula bağlı; ara verebilir.', 'Depends on luck, buildup or a condition; it can pause.'),
    'amount': ('Üretilen ile harcanan miktarın eşit olup olmadığı metinden hesaplanamıyor.', 'Whether production covers the cost cannot be worked out from the text.'), 'text': ('Metin, sondaki etkinin baştakini yeniden başlattığını açıkça söylemiyor.', 'The text does not clearly say the last effect restarts the first.'),
    'energy': (GAME['energy'][2], GAME['energy'][1])}

ALSO = re.compile(r'\bto Human form\b|\bfor every [\d.()-]+ \w+ they lose\b')                                            # olaya eklenen, ayrıca senin yapman gereken şey
DAMAGING = re.compile(r'\bdamaging Skills?\b')
STRONG_ONLY = re.compile(r'\bRare (?:and|or) Unique [Ee]nem')                       # olay yalnız güçlü düşmanda oluyor
WEAK_ONLY = re.compile(r'\bnon-Unique [Ee]nem')                                     # boss'a işlemiyor

# ---------- kanıt katmanı (comboproof.py) ----------
# Silah şartı, açık build'in kuşanımıyla (comboready.Ready.arms)
ARMS = {
    'yes': ('Silah: {0} gerekiyor. Elindeki {1} uygun.', 'Weapon: needs {0}. Your {1} works.'),
    'set2': ('Silah: {0} gerekiyor. 2. silah setindeki {1} uygun; set değiştirmen gerekir.', 'Weapon: needs {0}. {1} in weapon set 2 works; you have to swap sets.'),
    'own': ('Silah: {0} gerekiyor. Zincirin kendi silahı {1} uygun.', 'Weapon: needs {0}. The chain\'s own weapon {1} works.'),
    'none': ('Silah: {0} gerekiyor. Takılı bir silahın yok.', 'Weapon: needs {0}. You hold no weapon.'), 'bare': ('Silah: {0}. Şu an sağlanıyor.', 'Weapon: {0}. Met right now.'),
    'off': ('Silah: {2} için {0} gerekiyor. {1} yanında bu şart tamamlanmıyor.', 'Weapon: {2} needs {0}. {1} alone does not complete it.'),
    'open': ('Silah: {0} gerekiyor. {1} silahının türü okunamadı.', 'Weapon: needs {0}. The type of {1} could not be read.'),
    'type': ('Silah: {2} için {0} gerekiyor. Elindeki {1} uymuyor.', 'Weapon: {2} needs {0}. Your {1} does not fit.'),
    'ban': ('Silah: türü uyuyor ama {0} bu silahla kullanılamaz: {1}. Engelleyen {2}: “{3}”', 'Weapon: the type fits, but {0} cannot be used with {1}. Blocked by {2}: “{3}”'),
}
LEVEL = {'full': ('Tam otomatik', 'Fully automatic'), 'prep': ('Hazırlık gerektiren otomatik', 'Automatic after setup'), 'semi': ('Yarı otomatik', 'Semi-automatic'), 'manual': ('Elle oynanan', 'Played by hand')}
LEVEL_SAY = {
    'full': ('Savaşta hiçbir skill tuşuna basmazsın.', 'You press no skill button in combat.'), 'prep': ('Kalıcı skill\'i bir kez açarsın; savaşta tuşa basmazsın.', 'You switch the persistent skill on once; no presses in combat.'),
    'semi': ('Başlangıcı sen yaparsın, işin sonu kendiliğinden gelir.', 'You start it; the end comes by itself.'), 'manual': ('Son işi yapan skill\'i de sen kullanırsın.', 'You also use the skill that does the final job.')}
JOBS = {
    'press': ('Senin kullandığın skill', 'Skill you use'), 'aura': ('Bir kez açtığın kalıcı skill', 'Persistent skill you switch on once'), 'invoke': ('Kendisi dolar, tuşuna sen basarsın', 'Fills by itself, you press it'), 'auto': ('Kendiliğinden tetiklenen skill', 'Skill triggered by itself'),
    'starts': ('Skill başlatan parça (takılı durur)', 'Piece that starts a skill (just wear it)'), 'effect': ('Koşullu otomatik etki (takılı durur)', 'Conditional automatic effect (just wear it)'), 'gear': ('Yalnız takılması gereken eşya', 'Item you only have to wear'), 'boost': ('Pasif güçlendirme', 'Passive boost'),
    'asc': ('Ascendancy gereksinimi', 'Ascendancy requirement'), 'support': ('Yardımcı: skill\'e takılan support', 'Helper: a support on your skill'), 'detonate': ('Etkileşimi sen tamamlarsın', 'You complete the interaction yourself')}
SKIPS = ('Cooldown\'dayken {0} harcar', 'Spends {0} while on cooldown')
MAKES, SPENDS = ('{0} üretir', 'Makes {0}'), ('{0} harcar', 'Spends {0}')
MARKS = {'attack': ('Attack', 'Attack'), 'spell': ('Spell', 'Spell'), 'melee': ('Melee', 'Melee'), 'projectile': ('Projectile', 'Projectile'), 'hit': ('Hit', 'Hit'), 'dot': ('zamanla hasar', 'damage over time'), 'minion': ('minion yapar', 'done by a minion'), 'empowered': ('Empowered', 'Empowered'), 'boosted': ('Boosted', 'Boosted'), 'crit': ('kritik', 'critical'), 'unarmed': ('Unarmed', 'Unarmed'), '?': ('başka bir yol', 'another way')}
PROOF = {'made': ('Üretilen olay', 'Event produced'), 'want': ('Beklenen olay', 'Event expected'), 'fit': ('Uyuşan', 'What matches'), 'odd': ('Kesin olmayan', 'What is not certain'), 'nature': ('Bağın türü', 'Kind of link'), 'odds': ('Hesap', 'The numbers'), 'way': ('Yön', 'Direction'), 'then': ('Oyundaki sonuç', 'Result in game'), 'how': ('Nasıl olur', 'How it happens')}
PROOF_SAY = {
    'type': ('Oyun verisindeki tür kuralı bu skill\'i yuvaya kabul ediyor.', 'The type rule in the game data accepts this skill in the socket.'), 'fits': ('Metnin istediği nitelikler tutuyor: {0}.', 'The kind the text asks for matches: {0}.'), 'event': ('Olay aynı.', 'The event is the same.'),
    'any': ('Olay aynı ve metin ek bir nitelik istemiyor.', 'The event is the same and the text asks for nothing more.'), 'unsure': ('Skill\'e ya da silahına bağlı: {0}.', 'Depends on the skill or your weapon: {0}.'), 'state': ('Düşmanda önceden {0} olmalı.', 'The enemy must already have {0}.'),
    'none': ('Uyuşmayan bir koşul okunmadı.', 'No condition was found that does not match.'), 'next': ('Bir sonraki halkayı hazırlar: {0}.', 'Prepares the next link: {0}.'), 'manual': ('Elle: tuşa sen basarsın.', 'By hand: you press the button.'), 'automatic': ('Kendiliğinden.', 'By itself.')}
DOUBTS = ('chance', 'kill', 'crit', 'buildup', 'ailment', 'when', 'then', 'again', 'blast', 'open', 'own', 'narrow', 'extra', 'after', 'actor', 'spent', 'fills')
# Şansın hesabı: "5% Surpassing Chance to gain a Frenzy Charge per Rage Consumed". {what} olayın İngilizce adıdır; "additional" kesin kazanılanın üstüne gelir, ona sayılmaz.
ODDS = r'(?P<pct>[\d.]+)%% (?P<over>Surpassing )?[Cc]hance (?:per enemy Power )?to (?:gain|grant|generate) (?:an? )?(?P<what>%s)s?(?: per (?P<per>[A-Z][\w]*(?: [A-Z][\w]*)*?) (?:Consumed|consumed|spent))?'
TOP = r'By default, you have (\d+) maximum %s\b'                                    # oyun sözlüğündeki taban üst sınır
STREAM = r'^Gains? ([\d.]+) %s per second\b'
ODDS_SAY = {
    'per': ('Harcanan her {0}, %{1} {2} şansı verir.', 'Each {0} consumed gives a {1}% chance of a {2}.'), 'flat': ('Her seferinde değil: %{0} şans.', 'Not every time: a {0}% chance.'),
    'full': ('{0} {1} harcanırsa şans %100 olur: 1 {2} kesin gelir. Daha azı yalnız şanstır, fazlası bir sonraki {2} için şans ekler.', 'Consuming {0} {1} makes it 100%: 1 {2} for certain. Less is only a chance, more adds a chance of the next {2}.'),
    'top': ('Taban üst sınır {0} {1}: tam doluyken şans %{2}.', 'The base maximum is {0} {1}: at full, the chance is {2}%.'), 'stream': ('{0} saniyede {1} {2} verir: {3} {2} için en az {4} saniye gerekir.', '{0} gives {1} {2} per second: {3} {2} takes at least {4} seconds.'),
    'open': ('Skill\'i kullandığın anda kaç {0} biriktiği bilinmiyor; bu yüzden halka kesin sayılmaz.', 'How much {0} you have when you use the skill is unknown, so the link is not certain.')}
NEXT = ('uyumlu bir skill ({0}), tuşuna sen basarsın', 'a compatible skill ({0}) that you use yourself')
NEXT_SAY = ('{0} tek başına vurmaz: etkisi ancak sıradaki uyumlu skill\'i sen kullanınca ortaya çıkar.', '{0} does not hit by itself: its effect only shows when you use the next compatible skill.')
# Halkanın türü: kaynak dolması, koşulun sağlanması ve skill'in başlaması üç ayrı şeydir.
NATURE = {'trigger': ('Otomatik tetikleme', 'Automatic trigger'), 'resource': ('Kaynak: üretilir, harcanır; skill başlatmaz', 'Resource: made and spent; starts no skill'), 'condition': ('Koşul: kullanılabilir kılar; skill başlatmaz', 'Condition: makes it usable; starts no skill'),
          'bypass': ('Cooldown atlatma: yeniden kullanabilirsin; kendi kendine kullanılmaz', 'Cooldown bypass: you may use it again; it is not used for you'), 'empower': ('Güçlendirme: sıradaki kullanımını güçlendirir', 'Empowerment: strengthens your next use'), 'extra': ('Ek etki: skill\'i sen kullanırsın, olay ona etki ekler', 'Added effect: you use the skill, the event adds to it'),
          'detonate': ('Patlatma: nesneyi sen patlatırsın', 'Detonation: you detonate the object'), 'effect': ('Otomatik etki: takılı ya da açık parça kendiliğinden işler', 'Automatic effect: the worn or active piece works by itself')}
WAYS = {'bypass': ('{0} kaynağı kazandırır. {1} cooldown\'dayken bu kaynağı harcayıp skill\'i yeniden kullanabilirsin; tuşa yine sen basarsın.', '{0} supplies the resource. While {1} is on cooldown you may spend it to use the skill again; you still press the button.'),
        'fuel': ('{0} kaynağı biriktirir; {1} skill\'ini sen kullanınca harcanır. Kaynağın dolması skill\'i başlatmaz.', '{0} builds the resource; it is spent when you use {1}. A full resource does not start the skill.'),
        'starts': ('{0} olayı yapar, {1} buna tepki verir. Tersi olmaz.', '{0} causes the event and {1} reacts to it. It does not work the other way round.'), 'hand': ('{0} ortamı hazırlar; {1} skill\'ini sen kullanırsın. {0} onu başlatmaz.', '{0} sets things up; you use {1} yourself. {0} does not start it.'),
        'detonates': ('{1}, {0} skill\'inin bıraktığı nesneyi patlatır. {0}, {1} skill\'ini başlatmaz.', '{1} detonates the object {0} leaves. {0} does not start {1}.'), 'empowers': ('{0} sıradaki vuruşunu güçlendirir; {1} skill\'ini sen kullanırsın.', '{0} Empowers your next attack; you use {1} yourself.')}
RARITY = {'normal': ('Normal', 'Normal'), 'magic': ('Magic', 'Magic'), 'rare': ('Rare', 'Rare'), 'unique': ('Unique boss', 'Unique boss')}
ENERGY = {
    'why': ('Her {1} olayında değil, {0} yeterli Energy biriktirince {2} tetiklenir.', '{2} does not fire on every {1}; it fires when {0} has built up enough Energy.'), 'need': ('{0} için gereken Energy: {1} (temel kullanma süresi {2} sn).', 'Energy needed for {0}: {1} (base cast time {2} s).'),
    'open': ('Gereken Energy miktarı metinden hesaplanamıyor.', 'The Energy needed cannot be worked out from the text.'), 'gain': ('Bir {0} şu kadar Energy verir: {1} (düşmanın gücü 1 sayılırsa).', 'One {0} gives this much Energy: {1} (for an enemy with a Power of 1).'),
    'less': ('Bir {0} en çok şu kadar Energy verir: {1}. Gerçek miktar vuruşunun düşmanın Ailment Threshold değerine oranıyla azalır; bu yüzden kaç kez gerektiği yazılmaz.', 'One {0} gives at most this much Energy: {1}. The real amount shrinks with how your hit compares to the enemy Ailment Threshold, so no count is given.'),
    'times': ('Bir tetikleme için gereken {0} sayısı: {1}.', '{0} needed for one trigger: {1}.'), 'flat': ('Her {1} {0} Energy verir: bir tetikleme için en az {2} kez gerekir.', 'Each {1} gives {0} Energy: at least {2} are needed for one trigger.'), 'cap': ('Aynı anda en çok {1} tane {0} durabilir; yeniden tetiklenmesi sayıyı artırmaz.', 'At most {1} {0} can exist at a time; triggering it again does not add more.')}
ABSORBED = ('emdiği Elemental Ground türünde (koşullu)', 'the type of the absorbed Elemental Ground (conditional)')
WEAPON_BASE = ('Silahının hasarı', 'Your weapon damage')
FACETS = {'base': ('Temel hasar', 'Base damage'), 'turned': ('Dönüşen hasar', 'Converted damage'), 'extra': ('Ek hasar', 'Extra damage'), 'state': ('Uyguladığı durum', 'State it applies'), 'control': ('Düşmana etkisi', 'Effect on enemies'), 'defence': ('Sana savunması', 'Your defence'), 'move': ('Hızına etkisi', 'Your speed'), 'shots': ('Mermi davranışı', 'Projectiles'), 'theme': ('Yalnız etiket', 'Tags only')}
BOSS = {
    'weak': ('Metin "non-Unique enemies" diyor: boss\'a işlemez.', 'The text says "non-Unique enemies": it does not affect bosses.'),
    'kill': ('Bir halka düşmanın ölmesini istiyor: yanında ölecek düşman yoksa kurulmaz.', 'A link needs an enemy to die: it does not start without other enemies to kill.'), 'nokill': ('Zincir ölen düşman ya da ceset istemiyor.', 'The chain needs no dying enemy and no corpse.'),
    'state': ('{0} boss\'ta geç ya da seyrek oluşabilir.', '{0} may come late or rarely on a boss.'), 'energy': ('{0}: Unique boss\'ta bir tetikleme için bu olaydan {1} tane gerekir. Ne sıklıkta olacağı hesaplanmaz.', '{0}: on a Unique boss one trigger needs {1} of these events. How often they happen is not calculated.'),
    'energy_open': ('{0}: Energy\'nin boss\'ta ne sıklıkta dolacağı bilinmiyor.', '{0}: how often its Energy fills on a boss is unknown.'), 'crit': ('Critical Hit Chance değerine bağlı.', 'Depends on your Critical Hit Chance.'), 'still': ('Yerinde durman gerekir; boss buna izin vermeyebilir.', 'You have to stand still; the boss may not allow it.'),
    'near': ('Boss Presence alanının içinde kalmalı.', 'The boss has to stay inside your Presence.'), 'object': ('Boss, bıraktığın nesnenin üstünde durmalı ve sen onu patlatmalısın.', 'The boss has to stand on the object you leave, and you have to detonate it.'), 'struck': ('Boss\'un sana vurması gerekir.', 'The boss has to hit you.'),
    'supply': ('Kaynağın boss dövüşü boyunca yetip yetmeyeceği metinden hesaplanamıyor.', 'Whether the resource lasts for a boss fight cannot be worked out from the text.'), 'strong': ('Güçlü olup olmadığı burada söylenmez: Atölye > Hasar > Boss bunu build\'inle hesaplar.', 'This does not say it is strong: Workshop > Damage > Boss works that out with your build.')}
SPIRIT = {
    'short': ('Spirit yetmiyor: toplam {0}, ayrılmış {1}, kullanılabilir {2}, bu kombo {3} istiyor, {4} eksik.', 'Not enough Spirit: total {0}, reserved {1}, available {2}, this combo needs {3}, short by {4}.'), 'ok': ('Spirit yetiyor: toplam {0}, ayrılmış {1}, kullanılabilir {2}, bu kombo {3} istiyor.', 'Enough Spirit: total {0}, reserved {1}, available {2}, this combo needs {3}.'),
    'open': ('Spirit: bu kombo {0} istiyor. Toplam ya da ayrılmış Spirit\'in bilinmediği için yetip yetmediği söylenemez.', 'Spirit: this combo needs {0}. Your total or reserved Spirit is unknown, so whether it is enough cannot be said.'), 'never': ('Spirit: bu kombo {0} istiyor, toplamın {1}. Başka hiçbir şey ayırmasan da yetmez.', 'Spirit: this combo needs {0} and your total is {1}. Not enough even with nothing else reserved.'),
    'over': ('Spirit yetmiyor: parçalar build\'inde duruyor ama toplam {0}, açık olması gerekenler {1} istiyor; {2} eksik. Hepsi aynı anda açık kalamaz.', 'Not enough Spirit: the pieces are in your build, but your total is {0} and everything switched on needs {1}, short by {2}. They cannot all stay on.'),
    'have': ('Spirit: {0} build\'inde zaten açık; ek Spirit gerekmiyor.', 'Spirit: {0} is already on in your build; no extra Spirit is needed.'), 'close': ('Yer açmak için şunlardan kapatman gerekir: {0}.', 'To make room you have to switch off some of: {0}.'), 'sets': ('Silah setlerinin Spirit\'i farklı olabilir; bu hesap tek toplamla yapılır.', 'Weapon sets can have different Spirit; this uses one total.')}
SPIRIT_ROWS = {'total': ('Toplam', 'Total'), 'held': ('Ayrılmış', 'Reserved'), 'free': ('Kullanılabilir', 'Available'), 'need': ('Bu kombo', 'This combo'), 'short': ('Eksik', 'Short')}
PASSIVE = {
    'taken': ('{0}: zaten alınmış.', '{0}: already taken.'), 'reach': ('{0}: mevcut puanla alınabilir ({1} puan gerekiyor, {2} puanın var).', '{0}: affordable now (needs {1} points, you have {2}).'), 'more': ('{0}: {1} puan gerekiyor, {2} puanın var; {3} puan daha lazım. Seviye atlayarak ya da başka düğümleri bırakarak bulunur.', '{0}: needs {1} points and you have {2}; {3} more are required. Gain levels or give up other nodes.'),
    'respec': ('{0}: {1} puan gerekiyor, boşta {2} puanın var; {3} puan eksik. Bunun için ağacındaki başka düğümleri bırakıp yeniden dağıtman gerekir.', '{0}: needs {1} points and you have {2} free; {3} short. You have to give up other nodes and respec for it.'), 'clash': ('{0}: mevcut sınıfın ya da ağacınla alınamıyor.', '{0}: cannot be taken with your class or tree.'),
    'open': ('{0}: {1} puan gerekiyor. Kaç pasif puanın olduğunu Atölye\'de yazmadığın için yetip yetmediği hesaplanamıyor.', '{0}: needs {1} points. You did not enter your passive points in the Workshop, so whether that is enough cannot be worked out.'), 'unknown': ('{0}: uzaklığı hesaplanamıyor, sınıfın ya da Ascendancy\'n bilinmiyor.', '{0}: the distance cannot be worked out; your class or Ascendancy is unknown.'),
    'asc': ('{0}: henüz alınmamış, {1} Ascendancy puanı gerekir (normal pasif puanından ayrıdır).', '{0}: not taken yet, needs {1} Ascendancy points (separate from normal passive points).'),
    'ascfull': ('{0}: {1} Ascendancy puanı gerekir ama {2} tanesi kaldı; {3} puan eksik. Ascendancy düğümlerini yeniden dağıtman gerekir.', '{0}: needs {1} Ascendancy points but only {2} are left; {3} short. You have to respec Ascendancy nodes.')}
ASC_POINTS = 8                                                                  # bir karakterin toplam Ascendancy puanı
PASSIVE_OK = {'taken': 'yes', 'reach': 'yes', 'more': 'no', 'respec': 'no', 'clash': 'no', 'open': 'unknown', 'unknown': 'unknown', 'asc': 'no', 'ascfull': 'no'}
RISK = {'experimental': ('Bu kombo deneyseldir: en az bir halkasını metin açıkça söylemiyor. Asıl build\'ine değil, ayrı bir deneme build\'ine aktar.', 'This combo is experimental: the text does not clearly state at least one link. Move it to a separate trial build, not your main one.'), 'missing': ('Bu zincir eksik: aşağıdaki ihtiyaçlar karşılanmadan çalışmaz. Eksikler hedef olarak gider.', 'This chain is incomplete: it does not work until the needs below are met. They travel as goals.')}
OLD = ('Bu çok eski bağlantı parça adlarını taşımıyor, bu yüzden hangi kombo olduğu okunamıyor. Aşağıdan yeniden ara.', 'This very old link does not carry the names of the pieces, so we cannot tell which combo it was. Search again below.')

# ---------- hazırlık: kendi karakterinde kurmak (comboready.py) ----------
READY = {      # (ad tr, ad en, açıklama tr, açıklama en)
    'ready': ('Şu anda kullanıma hazır', 'Ready to use now', 'Bütün parçalar build\'inde ve çalışır durumda.', 'Every piece is in your build and working.'),
    'fits': ('Karakterine uygun, parçaları eksik', 'Fits your character, pieces missing', 'Yerleri boş ve gereksinimleri karşılıyorsun; listedeki parçaları edinmen yeter.', 'The places are free and you meet the requirements; you only need to get the pieces listed.'),
    'change': ('Değişiklik gerektiriyor', 'Needs changes', 'Takılı bir eşyanı çıkarman gerekiyor. Çıkanın verdikleri de gider; takmadan önce aşağıdan bak.', 'You have to take off an item you wear. What it gives goes too; check below before you swap.'),
    'missing': ('Eksik gereksinimleri var', 'Requirements are missing', 'Şu anki karakterinle kurulamaz; önce aşağıdaki eksikler giderilmeli.', 'It cannot be set up with your character as it is; the gaps below come first.'),
    'unknown': ('Doğrulanamıyor', 'Cannot be verified', 'Bildiklerimiz uyuyor ama bazı bilgiler eksik; bilinmeyen, karşılanmış sayılmaz.', 'What we know fits, but some information is missing; unknown never counts as met.'),
    'theory': ('Mekanik olarak geçerli', 'Mechanically valid', 'Zincir metne göre kuruluyor. Atölyede açık bir build\'in olmadığı için sana uyup uymadığını söyleyemeyiz.', 'The chain works by the text. No build is open in the Workshop, so we cannot say whether it fits you.')}
PIECE = {'worn': ('Zaten takılı', 'Already equipped'), 'have': ('Zaten build\'inde', 'Already in your build'), 'wear': ('Takılması gerekiyor', 'Has to be equipped'), 'clash': ('Mevcut eşya ile slot çakışması var', 'Slot is taken by another item'),
         'unable': ('Karakter gereksinimlerini karşılamıyor', 'You do not meet its requirements'), 'buy': ('Kullanabilirsin ama edinmen gerekiyor', 'You can use it but have to get it'), 'unknown': ('Uyumluluk bilinmiyor', 'Fit unknown'),
         'get': ('Edinmen gerekiyor', 'You have to get it'), 'take': ('Pasif ağaçtan alınmalı', 'To be taken on the tree'), 'off': ('Build\'inde ama şu an çalışmıyor', 'In your build but not working now'), 'move': ('Sende var, bu skill\'e takılı değil', 'You have it, but not on this skill')}
READY_SAY = {'comes': ('{0} ile kendiliğinden gelir; ayrıca almazsın.', 'Comes with {0}; you do not get it separately.'), 'move': ('Şu an takılı olduğu skill: {0}.', 'Now socketed in: {0}.'), 'mod': ('Rare bir eşyada aranacak mod ({0}).', 'A modifier to look for on a Rare item ({0}).'),
             'law': ('{0} kapalı: {1} buna izin vermiyor.', '{0} is off: {1} does not allow it.'), 'nobuild': ('Atölyede açık bir build yok; takılı olup olmadığını bilmiyoruz.', 'No build is open in the Workshop; we do not know whether you wear it.'),
             'noslot': ('Atölyede bu eşya için yuva yok (jewel, flask) ya da yuva zincirin başka eşyasına gerekiyor; oyunda bak.', 'The Workshop has no slot for it (jewel, flask), or another item of the chain needs the slot; check in game.'),
             'unread': ('Eşyanın gereksinimleri okunamadı.', 'The requirements of the item could not be read.'), 'breaks': ('Takınca şu skill\'lerin çalışmaz: {0}.', 'Wearing it stops these skills: {0}.')}
GEM_CAN = {'yes': ('{0}: yazdığın nitelikler ve seviyenle en çok {1}. seviye kullanabilirsin.', '{0}: with the attributes and level you entered you can use it up to level {1}.'), 'no': ('{0}: seviyen ya da niteliklerin 1. seviyesine bile yetmiyor.', '{0}: your level or attributes are not enough even for level 1.'),
           'mana': ('Mana: {0} her kullanımda {1} Mana harcar, toplam Mana\'n {2}. Tek kullanım için yeter; ne kadar sürdürebileceğin hesaplanmaz.', 'Mana: {0} costs {1} Mana per use and you have {2} in total. Enough for one use; how long you can keep it up is not worked out.'),
           'dry': ('Mana: {0} her kullanımda {1} Mana harcar, toplam Mana\'n {2}: bir kez bile kullanamazsın.', 'Mana: {0} costs {1} Mana per use and you have {2} in total: not enough for a single use.')}
READY_ITEM = {'have': ('{0} takılı.', '{0} is equipped.'), 'clash': ('{0} takılı değil; yuvasında {1} var.', '{0} is not equipped; its slot holds {1}.'), 'none': ('{0} takılı değil, yuvası boş.', '{0} is not equipped; its slot is free.'), 'open': ('{0} gerekli.', '{0} is needed.')}
HAND = {'ready': ('{0}: savaştan önce bir kez aç.', '{0}: switch it on once before the fight.'), 'press': ('{0}: tuşuna sen basarsın.', '{0}: you press it yourself.')}
FILLED = {'sure': ('{0} bu gereksinimi karşılıyor.', '{0} meets this requirement.'), 'maybe': ('{0} bu gereksinimi karşılayabilir ama her seferinde kesin değil.', '{0} can meet this requirement, but not for certain every time.')}
LINKS = {'gone': ('{0} artık oyun verisinde yok.', '{0} is no longer in the game data.'), 'job': ('{0} artık bu işi yapmıyor: {1}.', '{0} no longer does this: {1}.'), 'trust': ('{0} → {1}: eskiden "{2}", şimdi "{3}".', '{0} → {1}: was "{2}", now "{3}".'),
         'link': ('{0} → {1} bağı artık kurulamıyor ({2}).', 'The link {0} → {1} no longer works ({2}).'), 'bad': ('Bu bağlantıdaki zincir bugünkü oyun verisi ve kurallarla kurulamıyor.', 'The chain in this link cannot be built with today\'s game data and rules.'),
         'same': ('Bağlantı eski bir sürümden ({0}). Zincir yeniden doğrulandı, hâlâ geçerli.', 'This link comes from an older version ({0}). The chain was checked again and still holds.'), 'changed': ('Bağlantı eski bir sürümden ({0}). Zincir hâlâ kuruluyor ama bazı halkaları değişti:', 'This link comes from an older version ({0}). The chain still holds, but some links changed:')}
