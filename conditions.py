"""Zorunlu koşullar: bir oyun cümlesi olayı KİMİN, NASIL yapmasını istiyor ve bu, eldeki parçalarla sağlanıyor mu.

Olayın adı tutsa da bağ kurulmuş sayılmaz: "Shattering an enemy with a non-Herald Attack Hit" donmuş düşman (durum) + Herald olmayan bir Attack Hit'i
(eylem) ister. Cümleden iki şey okunur: act = eylemi yapanın nitelikleri (VEYA'larla ayrılmış VE listeleri), need = düşmanın üstünde hazır durması
gereken durumlar. Karar altı durumdan biridir (STATES) ve bütün ekranlar aynısını gösterir: mechanics.Index.link/relation bu modülü kullanır.
Burada hiçbir eşya, skill ya da pasif adı geçmez; yalnız cümle kalıpları vardır.
"""
import re

import linerules
import mechrules as rules

# Altı karar: anahtar -> (Türkçe, İngilizce)
STATES = {
    'verified': ('Oyun metniyle doğrulanan', 'Confirmed by game text'), 'conditional': ('Koşullu uyumlu', 'Works under conditions'), 'missing': ('Eksik mekanizma var', 'A mechanism is missing'),
    'supporting': ('Destekleyici ilişki', 'Supporting relation'), 'unverified': ('Doğrulanmamış hipotez', 'Unverified hypothesis'), 'incompatible': ('Uyumsuz', 'Incompatible'),
}
# Index.relation sınıfı -> karar
OF_RELATION = {'direct': 'verified', 'indirect': 'conditional', 'conditional': 'conditional', 'supporting': 'supporting', 'missing': 'missing', 'unverified': 'unverified', 'conflict': 'incompatible', 'incompatible': 'incompatible'}

_WEAPON = {'Mace': 'Mace', 'Axe': 'Axe', 'Sword': 'Sword', 'Bow': 'Bow', 'Crossbow': 'Crossbow', 'Spear': 'Spear', 'Quarterstaff': 'Quarterstaff', 'Quarterstave': 'Quarterstaff', 'Dagger': 'Dagger', 'Claw': 'Claw', 'Flail': 'Flail', 'Talisman': 'Talisman'}
_WORDS = {'Attack': 'attack', 'Spell': 'spell', 'Hit': 'hit', 'Hitting': 'hit', 'Melee': 'melee', 'Projectile': 'projectile', 'Unarmed': 'unarmed', 'Critical': 'crit', 'Totem': 'tag:Totem', 'Minion': 'tag:Minion',
          'Empowered': 'empowered', 'Boosted': 'boosted', 'Slam': 'tag:Slam', 'Strike': 'tag:Strike', 'Grenade': 'tag:Grenade', 'Warcry': 'tag:Warcry', 'Channelling': 'tag:Channelling', **{k: 'weapon:' + v for k, v in _WEAPON.items()}}
_TOKEN = r'(?:[Nn]on-[A-Z]\w+|(?:' + '|'.join(sorted(_WORDS, key=len, reverse=True)) + r')s?|Warcries|Critically Hit)'
_PHRASE = rf'{_TOKEN}(?:(?: or| and)? {_TOKEN})*'
_FORMS = [re.compile(p) for p in (
    rf'(?P<said>[Nn]on-[A-Z]\w+ {_PHRASE})\b',
    rf'\b(?P<said>{_PHRASE}) (?:land )?Killing Blows?\b',
    rf'(?<![Dd]amage )\b(?:with|by|from) (?:an? |your |any |other )*(?P<said>{_PHRASE})\b(?! (?:taken|[Dd]amage))',
    rf'\b(?:with|by) (?P<said>Unarmed Melee) [Dd]amage',
    r'\b[Kk]ill\w* [^.]*with (?P<said>Attack|Spell) damage',
    rf'\b[Oo]n (?P<said>{_PHRASE})\b',
    r'\b[Bb]y (?P<said>Attacking) enemies',
    r'\b(?P<said>(?:(?:Melee|Projectile) )?(?:Attack|Slam|Strike)s? Empowered)\b')]
# Support'un "hangi skill'e takılır" kısmı koşul değildir: uyum listesi (supports) onu zaten söyler.
_HOST = re.compile(r'^(?:Cannot Support|Can only [Ss]upport)[^.]*\.?|^Supports? [^.,]*[.,]?')
DETONATOR = re.compile(r'Detonator Skill')
ORELSE = re.compile(r'Detonator Skills? or if\b')

# Düşmanın üstünde hazır durması gereken durum: sözcük -> olay
_PAST = {'Poisoned': 'poison', 'Bleeding': 'bleed', 'Ignited': 'ignite', 'Burning': 'ignite', 'Frozen': 'freeze', 'Chilled': 'chill', 'Shocked': 'shock', 'Electrocuted': 'electrocute', 'Pinned': 'pin', 'Heavy Stunned': 'heavy_stun', 'Cursed': 'curse', 'Marked': 'mark'}
_ANY = '|'.join(_PAST)
_STATE = re.compile(rf'(?<!not )\b((?:{_ANY})(?:(?:, | or |, or )(?:{_ANY}))*) (?:[Ee]nem|[Tt]arget|[Mm]onster)')
_WITH = re.compile(r'\benem(?:y|ies) with (Blood Loss|Fully Broken Armour)|\b(?:while|on) (Frozen|Poisoned|Shocked|Ignited|Chilled) (?:enem|target)')
_WITHS = {'Blood Loss': 'blood_loss', 'Fully Broken Armour': 'armour_break'}

# Olayın kendisi bir eylemdir: onu yapan parça niteliği taşımıyorsa bağ hiç yoktur. Shatter ise durum (Freeze) + ayrı bir öldürme eylemidir.
OPEN_ACTS = {'shatter'}


# Olgunun sekiz ilişki türü. İngilizce oyun metninden okunan `rel` alanının okunur adı; çeviri motora girmez.
KINDS = {'produces': 'Produces', 'requires': 'Requires', 'consumes': 'Consumes', 'triggers_on': 'Triggers', 'fills': 'Triggers', 'scales': 'Modifies', 'lowers': 'Modifies', 'benefits': 'Modifies', 'prevents': 'Prevents', 'diverts': 'Prevents', 'turns': 'Produces', 'grants': 'Grants', 'enables': 'Modifies', 'restricts': 'Modifies', 'mitigates': 'Modifies'}


def kind(fact):
    """Produces | Requires | Consumes | Triggers | Modifies | Prevents | Removes | Grants. Yalnız Produces ve Grants bir şey yaratır; zincir ve öneri bunlara bakar."""
    if fact['rel'] in ('lowers', 'prevents', 'consumes', 'produces') and re.search(r'\bRemoves?\b', fact.get('said') or ''):
        return 'Removes'
    return KINDS.get(fact['rel'], 'Modifies')


def act(sentence, event=''):
    """Eylemi yapanın koşulu: {'ways': [[nitelik, ...], ...], 'said': cümledeki sözcükler} ya da None. '!' olumsuzdur."""
    if DETONATOR.search(sentence) and event in ('explosion', 'kill_explosion', 'chain_explosion'):
        return {'ways': [['tag:Detonator']] + ([['?']] if ORELSE.search(sentence) else []), 'said': 'Detonator Skill'}
    text = _HOST.sub('', sentence).strip()
    for n, form in enumerate(_FORMS):
        found = form.search(text)
        if not found:
            continue
        said, ways = found.group('said'), []
        for part in re.split(r' or ', said):
            tokens = []
            for word in part.split():
                if word == 'and':
                    continue
                if re.match(r'[Nn]on-', word):
                    name = word[4:]
                    tokens.append('!crit' if name == 'Critical' else '!tag:' + name.rstrip('s'))
                else:
                    key = 'hit' if word == 'Critically' else 'attack' if word == 'Attacking' else 'tag:Warcry' if word == 'Warcries' else _WORDS.get(word) or _WORDS.get(word[:-1]) or _WORDS.get(word[:-2])
                    tokens += ['crit'] if word == 'Critically' else [key] if key else []
            tokens = [x for x in dict.fromkeys(tokens) if not (x == 'crit' and event == 'crit')]
            if tokens:
                ways.append(tokens)
        # "on Hit": niteliği olmayan vuruş, olayın kendisidir; "Kill with Hits" ise zamanla hasarı dışarıda bırakır.
        if ways and (n == 2 and event in ('kill', 'killing_blow', 'shatter', 'enemy_dies') or any(set(w) - {'hit'} for w in ways)):
            return {'ways': ways, 'said': said}
    return None


def need(sentence):
    """Düşmanda hazır olması gereken durumlar: VE listesi, her öğe VEYA seçenekleri."""
    out = []
    for m in _STATE.finditer(sentence):
        out.append(tuple(dict.fromkeys(_PAST[w] for w in re.findall(_ANY, m.group(1)))))
    for m in _WITH.finditer(sentence):
        out.append((_WITHS.get(m.group(1)) or _PAST[m.group(2)],))
    return list(dict.fromkeys(out))


def strictest(facts, whole=False):
    """Bir skill'in kısa satırı ("Enemies you Shatter explode") koşulu yazmayabilir; koşulu en ayrıntılı yazan cümle bütün etkiyi bağlar.
    whole: kaynağın kendisi tek etkidir (gem). Eşya ve pasifte satırlar bağımsızdır; yalnız verdikleri skill'in satırları birbirini bağlar."""
    told, weight = {}, lambda rule: sum(map(len, rule['ways']))
    key = lambda f: (f.get('via', ''), f['rel'], f['event'])
    mine = [f for f in facts if (whole or f.get('via')) and f['owner'] == 'player' and (f['rel'] in ('triggers_on', 'fills', 'requires') or f['rel'] == 'produces' and f['event'] in ('kill_explosion', 'chain_explosion', 'explosion'))]
    for f in mine:
        if f.get('act') and (key(f) not in told or weight(f['act']) > weight(told[key(f)])):
            told[key(f)] = f['act']
    for f in mine:
        if key(f) in told:
            f['act'] = told[key(f)]
    return facts


# ---------- değerlendirme ----------
ORDER = ('met', 'maybe', 'missing')


def able(ix, s, token):
    """Skill bu niteliği taşıyor mu: 'met', 'maybe' (şansa ya da silaha bağlı) veya 'missing'."""
    if token.startswith('!'):
        word = token[1:]
        if word == 'crit':
            return 'maybe'
        return 'missing' if word[4:] in s['tags'] or word[4:] == s['type'] else 'met'
    if token == '?':
        return 'maybe'
    if token.startswith('tag:'):
        return 'met' if token[4:] in s['tags'] or token[4:] == s['type'] else 'missing'
    if token.startswith('weapon:'):
        kinds = ix.weapon_needs(s)
        if not kinds:
            return 'maybe' if s['type'] == 'Attack' else 'missing'
        fit = [k for k in kinds if k.split()[-1] == token[7:]]
        return 'met' if len(fit) == len(kinds) else 'maybe' if fit else 'missing'
    if token in ('attack', 'spell', 'melee', 'projectile'):
        return 'met' if token.title() in s['tags'] or s['type'] == token.title() else 'missing'
    if token == 'hit':
        return 'met' if any(f['event'] == 'hit' and f['rel'] == 'produces' for f in s['facts']) else 'missing'
    if token == 'crit':
        return 'maybe' if any(f['event'] in ('hit', 'crit') and f['rel'] == 'produces' for f in s['facts']) else 'missing'
    if token in ('empowered', 'boosted'):                 # güçlendirmeyi başka bir skill yapar: olmuş sayılmaz. Boosted, Empowered sayılır; tersi değil (oyun sözlüğü)
        return 'met' if s.get('empowered') and token == 'empowered' else 'maybe' if s['type'] in ('Attack', 'Spell') else 'missing'
    if token == 'unarmed':
        return 'maybe' if not s['weapon'] or 'Unarmed' in s['weapon'] or s['weapon'].startswith('Any') else 'missing'
    return 'missing'


def fulfils(ix, s, act_):
    """Tek skill eylemi yapabiliyor mu (en iyi seçenek)."""
    if s['kind'] != 'skill' or s['use'] not in ('used', 'triggered') or able(ix, s, 'hit') == 'missing' and not any(t.startswith('tag:Det') for w in act_['ways'] for t in w):
        return 'missing'
    return min((max((able(ix, s, t) for t in way), key=ORDER.index) for way in act_['ways']), key=ORDER.index)


def actors(ix, ids):
    """Seçimde eylem yapabilen skill'ler: seçilenler ve eşya / pasiflerin verdikleri."""
    out = {}
    for sid in ids:
        s = ix.sources.get(sid)
        if not s:
            continue
        if s['kind'] == 'skill':
            out[sid] = s
        for name in s.get('grants') or ():
            gem = ix.sources.get(ix.gem_names.get(name, ''))
            if gem and gem['kind'] == 'skill':
                out[gem['id']] = gem
    return list(out.values())


def doer(ix, ids, act_):
    """(durum, skill adı): eylemi seçimdeki hangi skill yapıyor."""
    best = ('missing', '')
    for s in actors(ix, ids):
        got = fulfils(ix, s, act_)
        if ORDER.index(got) < ORDER.index(best[0]):
            best = (got, s['name'])
    return best


def made(ix, ids):
    """Seçimin metniyle ya da hasar türüyle yarattığı durumlar."""
    return {ev for sid in ids if sid in ix.sources for ev, _, _ in ix.outputs(sid)}


def private(s, fact):
    """Üretilen kaynak yalnız bu skill'in kendisine mi kalır ("This Skill generates 5 Glory"). Support takıldığı skill'e verir, eşya ve pasif hepsine."""
    return s['kind'] == 'skill' or bool(fact.get('via'))


# ---------- zorunlu kaynak ----------
RESOURCES = ('corpse', 'glory', 'power', 'frenzy', 'endurance', 'rage', 'combo', 'fire_infusion', 'cold_infusion', 'lightning_infusion', 'freeze', 'ignite', 'shock')
_ASKS = re.compile(r'(?:^|(?:passively|every [\d.()-]+ seconds?),? )Consumes? ')       # bütün işi harcamak olan cümle


def needed(f):
    """Olgu, parçanın kullanılabilmesi için şart mı. Rolü linerules.demand verir; başka modül kelime aramaz."""
    return f['rel'] in ('consumes', 'requires') and f.get('role') == 'required'


def spare(f):
    """Kaynak yokken parça olduğu gibi çalışır mı (ek etki ya da cooldown'ı atlatma)."""
    return f.get('role') in linerules.SPARE


def lost(s, f):
    """Bu kaynak hiç yoksa ne olur: 'stop' = skill kullanılamaz ya da hiç başlamaz, 'effect' = parçanın (support, eşya, pasif) bu etkisi doğmaz, '' = skill çalışmaya devam eder."""
    if f['rel'] == 'requires' and linerules.eases(f.get('said') or f['line'], f['event']):        # bedeli azaltan satır kaynağı istemez
        return ''
    if s['kind'] != 'skill':                              # eşyanın verdiği skill de bir skill'dir: "if you have one" yokken çalışır
        return '' if f.get('via') and spare(f) else 'effect'
    if needed(f) or s['use'] in ('triggered', 'persistent') and f.get('role') in ('trigger', 'spend', 'damage'):
        return 'stop'
    return ''


def asks(s, via=None):
    """Parçanın çalışması için ZORUNLU kaynaklar: [(olaylar (biri yeter), satır, via)]. Metin zorunlu demiyorsa buraya girmez.
    Aynı parçanın birbirinden bağımsız dalları (branches) VE ile bağlanmaz: hiçbiri yoksa "biri gerekir" denir, biri varsa ötekiler isteğe bağlıdır."""
    rows = {}
    for f in s['facts']:
        if f['rel'] not in ('consumes', 'requires') or f['conf'] != 'text' or f['event'] not in RESOURCES or f['owner'] != 'player' or via is not None and f.get('via', '') != via:
            continue
        said = f.get('said') or f['line']
        if needed(f) or not spare(f) and _ASKS.search(said):
            key = (f['line'], f.get('via', ''), '') if needed(f) or _BRANCH.search(said) else (f['line'], f.get('via', ''), f['eff'])
            rows.setdefault(key, []).append(f['event'])
    return [(tuple(dict.fromkeys(events)), line, gem) for (line, gem, _), events in rows.items()]


# "Consumes Freeze on Hit to cause an icy blast": parça onsuz da çalışır, yalnız bu etkisi doğmaz.
_BRANCH = re.compile(r'\bConsumes? [\w ]+? (?:on Hit|from \w+|to (?:cause|create|deal|fire|release))\b')
_CLOUD = re.compile(r'\b([Gg]as clouds?)\b[^.]*\b(?:gain|are expanded|expand)')


def must(s):
    """Skill'in kullanma şartı olan kaynaklar: [olaylar (biri yeter)]. Ceset isteyenler girmez: cesedi öldürdüğün düşman bırakır, önceden biriktirilmez."""
    return [events for events, line, via in asks(s) if 'corpse' not in events and any(needed(f) and f['line'] == line and f['event'] in events for f in s['facts'])]


STORES = ('power', 'frenzy', 'endurance', 'rage', 'fire_infusion', 'cold_infusion', 'lightning_infusion')       # önceden biriktirilen, harcanan kaynaklar


def perks(ix, ids, lang='tr', hosts=None, levels=None):
    """Zorunlu olmayan kaynaklar: skill onsuz da çalışır. [{'id', 'by', 'event', 'eventName', 'role', 'on' (seçimde kaynağı var), 'makers', 'text', 'line'}]
    hosts: support kimliği -> takılı olduğu skill kimliği. levels: skill kimliği -> gem seviyesi (yazılmamışsa seviyeyle değişen sayı verilmez). Sıklık ya da hasar sayısı verilmez: oyun verisi kaynağı ne hızla kazanacağını söylemez."""
    out, t = [], lambda tr, en: en if lang == 'en' else tr
    hosts, rows = hosts or {}, [ix.sources[i] for i in dict.fromkeys(ids) if i in ix.sources]
    swapped = {hosts[s['id']] for s in rows if s['id'] in hosts and any(f.get('role') == 'bypass' and 'instead of' in (f.get('said') or '') for f in s['facts'])}     # "spend Rage ..., instead of an Endurance Charge"
    for s in rows:
        if s['kind'] not in ('skill', 'support'):
            continue
        seen = {f['event'] for f in s['facts'] if needed(f)}
        for f in s['facts']:
            role, event = f.get('role'), f['event']
            if f['rel'] != 'consumes' or f['conf'] != 'text' or event not in STORES or event in seen or not (spare(f) or role == 'open') or s['kind'] == 'support' and role != 'bypass' or role == 'bypass' and s['id'] in swapped:
                continue
            seen.add(event)
            feeds = [o for o in rows if o['id'] != s['id'] and any(y['rel'] == 'produces' and y['event'] == event and y['conf'] == 'text' and y['owner'] == 'player' for y in o['facts'])]
            makers = list(dict.fromkeys(o['name'] for o in feeds))
            name, host, by = ix.name(event, lang), ix.sources.get(hosts.get(s['id'])), ', '.join(makers[:3])
            who = host['name'] if host else s['name']
            if role == 'bypass':
                text = t(f'{by} sana {name} kazandırıyor; {who} bunu harcayıp cooldown\'ını atlar, böylece daha sık kullanabilirsin. Ne kadar sık olacağı {name} kazanma hızına bağlı; bu oynayışına göre değiştiği için kesin sıklık ya da hasar artışı vermiyoruz.',
                         f'{by} gives you {name}; {who} spends it to skip its cooldown, so you can use it more often. How often depends on how fast you gain {name}; that changes with how you play, so we give no exact frequency or damage gain.') if makers else \
                    t(f'{who} normal cooldown süresiyle kullanılabilir. {name} üreterek cooldown süresini atlayabilir ve skill\'i daha sık kullanabilirsin.', f'{who} works on its normal cooldown. Generate {name} to skip the cooldown and use the skill more often.')
            elif role == 'open':
                text = t(f'{who} metninde {name} harcadığı yazıyor, ama onsuz kullanılıp kullanılamayacağı yazmıyor. Belirsiz: oyunda dene.', f'The text of {who} says it spends {name}, but not whether it works without it. Unverified: test it in game.')
            else:
                text = t(f'{by} sana {name} kazandırıyor; {who} bunu harcayıp ek etkisini açar. {name} yokken de çalışır.', f'{by} gives you {name}; {who} spends it for its extra effect. It works without {name} too.') if makers else \
                    t(f'{who} {name} olmadan da çalışır; {name} bulursa ek etkisini açar.', f'{who} works without {name}; with it, it gains its extra effect.')
            out.append({'id': s['id'], 'host': host['id'] if host else '', 'by': who, 'event': event, 'eventName': name, 'role': role, 'on': bool(makers), 'makers': makers, 'text': text, 'notes': income(ix, feeds, rows, hosts, event, lang, levels or {}), 'line': ix.row(f['line'], lang, s['name'])})
    return out


def interval(ix, s, level):
    """(en sık kaç saniyede bir, seviyeyle değişiyor mu). Gem'de sayı seviyeye bağlı olabilir; seviye bilinmiyorsa (None, True)."""
    gem = ix.gems.get(s.get('gem') or '') or {}
    steps = {}
    for effect in gem.get('effects') or ():
        for part in effect.get('sets') or ():
            for at, lines in part['lines'].items():
                if linerules.pace(lines):
                    steps.setdefault(str(at), linerules.pace(lines))
    if not steps:
        return linerules.pace(s.get('text') or ()), False
    return (next(iter(steps.values())), False) if len(set(steps.values())) == 1 else (steps.get(str(level)) if level else None, True)


def income(ix, feeds, rows, hosts, event, lang, levels):
    """Kaynağın geliri hakkında metnin söylediği her şey: en sık kaç saniyede bir geldiği, neyi beklediği ve fazladan Charge şansı. Bundan sıklık ya da DPS hesaplanmaz."""
    out, t, name = [], lambda tr, en: en if lang == 'en' else tr, ix.name(event, lang)
    num = lambda n: str(int(n) if n == int(n) else n).replace('.', ',' if lang != 'en' else '.')
    for o in feeds:
        waits = list(dict.fromkeys(ix.name(f['event'], lang) for f in o['facts'] if f['rel'] == 'requires' and f.get('role') == 'trigger' and f['owner'] == 'player'))
        level = levels.get(o['id'])
        every, grows = interval(ix, o, level)
        if every or grows or waits:
            wait = t(' ya da ', ' or ').join(waits)
            out.append(t(f'{o["name"]}: ' + (f'{wait} olunca verir' if waits else 'verir') + (f', en sık {num(every)} saniyede bir' + (f' (gem seviyesi {level}).' if grows else '.') if every else '; en sık kaç saniyede bir olduğu gem seviyesine bağlı, seviyeyi yazmadın.' if grows else '.'), f'{o["name"]}: ' + (f'gives it on {wait}' if waits else 'gives it') + (f', at most once every {num(every)} seconds' + (f' (gem level {level}).' if grows else '.') if every else '; how often at most depends on the gem level, which you have not entered.' if grows else '.')))
    for s in rows if feeds else ():
        for line in s.get('text') or ():
            more = linerules.more_charges(line, event)
            if not more or more['socket'] and hosts.get(s['id']) not in {o['id'] for o in feeds}:       # support yalnız takılı olduğu skill'in Charge'ını çoğaltır
                continue
            n = num(more['chance'])
            out.append(t(f'{s["name"]}: her kazanışta %{n} ihtimalle rastgele türde bir Charge daha; {name} olmayabilir.', f'{s["name"]}: {n}% chance of one more Charge of a random type each time; it may not be {name}.') if more['random'] else
                       t(f'{s["name"]}: her kazanışta %{n} ihtimalle bir {name} daha.', f'{s["name"]}: {n}% chance of one more {name} each time.'))
    return list(dict.fromkeys(out))


def breaks(f):
    """Bu kaynağı kaybetmek parçadan bir şey götürür mü. Yalnız cooldown'ı atlatan kaynak gidince parça olduğu gibi kalır."""
    return f['rel'] in ('consumes', 'requires', 'triggers_on') and f.get('role') != 'bypass'


def branches(s, via=''):
    """Parçanın bağımsız dalları: [{'need': olaylar (biri yeter), 'name': veride olayı olmayan şart, 'line', 'said'}]. Her dal yalnız kendi şartını ister; biri çalışırken ötekinin yokluğu eksik değildir."""
    out = {}
    for f in s['facts']:
        if f.get('via', '') != via or f['owner'] != 'player' or f['conf'] != 'text':
            continue
        said = f.get('said') or f['line']
        needs = (f['event'],) if f['rel'] == 'consumes' and f['event'] in RESOURCES and _BRANCH.search(said) else f['need'][0] if f['event'] in ('explosion', 'kill_explosion') and f['rel'] == 'produces' and len(f.get('need') or ()) == 1 else None
        if needs:
            row = out.setdefault(said if f['rel'] == 'consumes' else needs, {'need': (), 'name': '', 'line': f['line'], 'said': said})      # aynı cümledeki durumlar ("Corpse or Power Charge") tek dalın seçenekleridir
            row['need'] = tuple(dict.fromkeys((*row['need'], *needs)))
    if out:                                                      # aynı şartın iki anlatımı (açıklama + stat satırı) tek daldır; tüketen satır kalır
        rows = {}
        for row in out.values():
            if row['need'] not in rows or _BRANCH.search(row['said']):
                rows[row['need']] = row
        out = rows
    if out:
        for line in s.get('text') or ():
            cloud = next((x for x in linerules.sentences(line) if _CLOUD.search(x)), None) if 'cloud' in line else None
            if cloud and len(line) < 160:
                out.setdefault('cloud', {'need': (), 'name': 'Gas Cloud', 'line': line, 'said': cloud})
    return list(out.values()) if len(out) > 1 else []


def open_branches(ix, ids):
    """Seçimin çalıştırmadığı ama zorunlu olmayan dallar: [{'by', 'need', 'name', 'line'}]. Yalnız en az bir dalı çalışan parça için."""
    out, have = [], None
    for sid in ids:
        s = ix.sources.get(sid)
        for via in dict.fromkeys(['', *(s.get('grants') or ())]) if s else ():
            rows = branches(s, via)
            if not rows:
                continue
            have = made(ix, ids) if have is None else have
            if any(set(r['need']) & have for r in rows):
                out += [{**r, 'by': via or s['name']} for r in rows if not set(r['need']) & have]
    return out


def idle(ix, ids, s, parts):
    """Skill'in yalnız çalışmayan bir dalla ortaya çıkan bileşenlerinin adları: metin "Ignited targets release Projectiles" diyor ve seçimde Ignite yoksa Projectiles."""
    shut = [r for r in open_branches(ix, ids) if r['need'] and r['by'] == s['name']]
    if not shut:
        return []
    out, have, lines = [], made(ix, ids), [x for line in s['text'] for x in linerules.sentences(line)]
    for part in parts:
        naming = [x for x in lines if part['label'] and re.search(rf'\b{re.escape(part["label"])}\b', x, re.I) and not re.match(r'^Fires |radius|duration', x)]
        needs = [[set(o) for o in need(x)] or [set(r['need']) for r in shut if r['said'] == x] for x in naming]
        if naming and all(n and not all(o & have for o in n) for n in needs):
            out.append(part['label'])
    return out


def diverted(ix, ids, events=None, sure=True):
    """Seçimin dayandığı ama bir parçanın başka bir şeye çevirdiği durumlar ("Cold Damage ... Contributes to Ignite instead of Freeze Buildup").
    [{'by', 'hurt': [adlar], 'event', 'kinds', 'to', 'line', 'sure'}]. Durumu Hit'inden değil kendi metninden veren ya da başka türden vuran kaynak etkilenmeyebilir: 'sure' False.
    sure: yalnız kesin olanlar."""
    out, pieces = [], [ix.sources[i] for i in dict.fromkeys(ids) if i in ix.sources]
    for a in pieces:
        for f in a['facts']:
            if f['rel'] != 'diverts' or events is not None and f['event'] not in events:
                continue
            fresh = {k for g in a['facts'] if g['rel'] == 'turns' and g['event'] == f['event'] for k in g['by']}       # bu durumu artık besleyen türler
            lost, kept = [], []
            for b in pieces:
                makes = [y for y in b['facts'] if b is not a and y['event'] == f['event'] and y['rel'] == 'produces' and (y['conf'] != 'possible' or b['kind'] == 'skill' and b['use'] == 'used')]
                if not makes:
                    continue
                kinds = {y['event'][4:].title() for y in b['facts'] if y['event'].startswith('dmg_') and y['rel'] == 'produces'}
                if f['by'] and kinds and not kinds & set(f['by']):
                    kept.append(b['name'])
                    continue
                own = f['by'] and any(y['conf'] == 'text' and not BY_HIT.search(y.get('said') or y['line']) for y in makes)
                (kept if own or kinds & fresh else lost).append(b['name'])
                if own or kinds & fresh:
                    lost.append(b['name']) if not sure else None
            if not lost:
                continue
            leans = any(y['event'] == f['event'] and y['conf'] == 'text' and y['rel'] in ('produces', 'scales', 'consumes', 'requires', 'triggers_on', 'fills') for b in pieces if b is not a for y in b['facts'])
            firm = leans and not kept and not re.search(r'\bchance\b|^If ', f.get('said') or f['line'])
            if firm or not sure:
                out.append({'by': a['name'], 'hurt': list(dict.fromkeys(lost)), 'event': f['event'], 'kinds': f['by'], 'to': f['to'], 'line': f['line'], 'sure': firm})
    return out


# Durumu vuruşun hasarından doğuran yazım; bunun dışındaki ("Freezes enemies") kendi metniyle verir.
BY_HIT = re.compile(r'\bBuildup\b|potential to|Magnitude|effective at|^[A-Z]\w+(?:, [A-Z]\w+)*$')


def leaves(ix, ids, skip=''):
    """Seçimde düşman öldürüp ceset bırakabilecek bir skill var mı: kendisi ceset istemeyen, kullanılan ve vuran bir skill."""
    return next((s['name'] for s in actors(ix, ids) if s['name'] != skip and s['use'] == 'used' and able(ix, s, 'hit') == 'met' and not any('corpse' in events for events, _, _ in asks(s))), '')


def lacking(ix, ids, only=None):
    """Seçimin karşılamadığı zorunlu kaynaklar: [{'code': 'resource', 'events', 'by', 'line'}]. only: {(kaynak, via)} yalnız bu etkiler."""
    out, have = [], None
    for sid in ids:
        s = ix.sources.get(sid)
        for events, line, via in asks(s) if s else ():
            if only is not None and (sid, via) not in only:
                continue
            name = via or s['name']
            have = made(ix, ids) if have is None else have
            if 'corpse' in events and leaves(ix, ids, name):
                continue
            fills = {f['event'] for f in s['facts'] if f['rel'] == 'fills' and f.get('via', '') == via} if 'glory' in events else set()
            if 'hit' in fills and actors(ix, ids):
                continue
            # Kaynağı kendisi üretiyorsa ya da onu dolduran olay seçimde varsa eksik değildir.
            mine = have
            if set(events) & have & rules.PRIVATE and not any(f['rel'] == 'produces' and f['event'] in events and f['conf'] != 'possible' and (i == sid and f.get('via', '') == via or not private(ix.sources[i], f)) for i in ids if i in ix.sources for f in ix.sources[i]['facts']):
                mine = have - rules.PRIVATE                      # başka skill'in kendi Glory'si bunu doldurmaz
            if (set(events) | fills) & mine:
                continue
            if any(set(events) & set(r['need']) for r in branches(s, via)) and any(set(r['need']) & have for r in branches(s, via)):
                continue                                     # bağımsız dallardan biri çalışıyor: bu dal isteğe bağlıdır (open_branches)
            out.append({'code': 'resource', 'events': list(events), 'fills': sorted(fills), 'by': name, 'line': line})
    return out


# Tek vuruşla değil birikimle oluşan durumlar: metin "Freeze" dese de her vuruş sağlamaz (oyun sözlüğü: Freeze Buildup, Stun Buildup).
BUILDS = {'freeze', 'electrocute', 'heavy_stun', 'pin'}


def unsure(ix, link, ids):
    """Bağ metinde yazıyor ama her zaman gerçekleşmez: Freeze birikimle olur, ceset ise önce bir düşmanın Shatter olmadan ölmesini ister."""
    made_, ends = link.get('made') or {}, link.get('ends') or (ids[0], ids[-1])
    if made_.get('event') in BUILDS and made_.get('rel') == 'produces' or not any(s['use'] == 'used' for s in actors(ix, ids)):       # birikimle olur; ya da ikisini de başlatacak bir saldırı yok
        return True
    return any('corpse' in events for sid, fact in zip(ends, (made_, link['used'])) if sid in ix.sources for events, _, _ in asks(ix.sources[sid], fact.get('via') or ''))


def judge(ix, link, ids):
    """Bağın koşulları: {'met', 'missing', 'maybe'}; her koşul {'code': 'act'|'state', ...}. ids: birlikte kullanılan bütün parçalar."""
    out, seen, have = {'met': [], 'missing': [], 'maybe': []}, set(), None
    for fact in (link.get('made'), link['used']):
        rule = fact and fact.get('act')
        if rule and rule['said'] not in seen:
            seen.add(rule['said'])
            got, by = doer(ix, ids, rule)
            out[got].append({'code': 'act', 'said': rule['said'], 'ways': rule['ways'], 'by': by, 'line': fact['line']})
    for options in link['used'].get('need') or ():
        if {link['event'], (link.get('made') or {}).get('event')} & set(options):
            continue
        have = made(ix, ids) if have is None else have
        out['met' if have & set(options) else 'missing'].append({'code': 'state', 'events': list(options), 'by': '', 'line': link['used']['line']})
    return out


def refused(ix, a, ev, made_, used):
    """Olayı yapan skill, cümlenin istediği niteliği taşımıyorsa (Attack'ın Critical'ı "with Spells" isteyeni başlatmaz) bağ yoktur."""
    rule, s = used.get('act'), ix.sources[a]
    return bool(rule and used['rel'] in ('triggers_on', 'fills') and ev not in OPEN_ACTS and s['kind'] == 'skill' and s['use'] in ('used', 'triggered') and not made_.get('via') and fulfils(ix, s, rule) == 'missing')


def holds(ix, fact, ids):
    """Üretilen sonuç (ör. gaz bulutunun patlaması) seçimle gerçekten oluşuyor mu; ek eylem istemeyen sonuç her zaman oluşur."""
    if fact.get('need') and not all(set(options) & made(ix, ids) for options in fact['need']):       # sonucun kendi dalının durumu yok
        return False
    return not fact.get('act') or doer(ix, ids, fact['act'])[0] != 'missing'


def record(ix, link, ids, cls, lang='tr'):
    """İlişki kaydı: kaynak, hedef, tür, zorunlu koşullar, sağlanan, eksik, engelleyen, oyun metni, sürüm, karar."""
    got, n = judge(ix, link, ids), 1 if lang == 'en' else 0
    row = lambda c: {'code': c['code'], 'text': say(ix, c, lang), 'by': c['by'], 'line': ix.row(c['line'], lang)}
    state, ends = OF_RELATION[cls], link.get('ends') or (ids[0], ids[-1])
    short = [{'code': 'resource', 'text': (' or ' if lang == 'en' else ' ya da ').join(ix.name(e, lang) for e in h['events']), 'by': h['by'], 'line': ix.row(h['line'], lang)} for h in lacking(ix, ids, {(ends[0], link['made'].get('via') or ''), (ends[1], link['used'].get('via') or '')})]
    return {'from': ids[0], 'to': ids[-1], 'event': link['event'], 'rel': link['rel'], 'state': state, 'name': STATES[state][n], 'met': [row(c) for c in got['met']], 'maybe': [row(c) for c in got['maybe']], 'missing': [row(c) for c in got['missing']] + short,
            'when': ix.when(link['when'], lang), 'blocked': ix.when([{'any': [e], 'not': False} for e in link['conflict'] or ()], lang), 'lines': [ix.row(f['line'], lang, f.get('via', '')) for f in (link['made'], link['used'])], 'version': ix.version}


def say(ix, condition, lang):
    """Koşulun kısa adı: oyunun kendi sözcükleri."""
    if condition['code'] == 'act':
        return condition['said'][0].upper() + condition['said'][1:]
    return (' or ' if lang == 'en' else ' ya da ').join(ix.name(e, lang) for e in condition['events'])


# ---------- istisnalar ----------
LIMITS = (
    ('cannot', re.compile(r"\b[Cc]annot\b|\b[Cc]an't\b|does not work|\b[Nn]o longer\b"), ('Yapamaz', 'Cannot')), ('unless', re.compile(r'\b[Uu]nless\b'), ('Şu olmadıkça', 'Unless')), ('only', re.compile(r'\b[Oo]nly\b'), ('Yalnız', 'Only')),
    ('instead', re.compile(r'\binstead\b'), ('Yerine geçer', 'Instead')), ('optional', re.compile(r'\bif (?:possible|able)\b'), ('Varsa harcar, zorunlu değil', 'Uses it if there is one, not mandatory')),
)


def limits(lines):
    """Satırların istisna ve sınırları: [(anahtar, ad, cümle)]; hiçbiri atılmaz."""
    out = []
    for line in lines:
        for sentence in re.split(r'(?<=\.)\s+', line):
            for key, pattern, name in LIMITS:
                if pattern.search(sentence):
                    out.append((key, name, sentence))
                    break
    return list(dict.fromkeys(out))


def tail(ix, link, ids, lang):
    """Bağın cümlesine eklenen eksik: "Eksik: Non-Herald Attack Hit." Eksik yoksa ''."""
    short = list(dict.fromkeys(m['text'] for m in record(ix, link, ids, 'missing', lang)['missing']))
    return ((' Missing: ' if lang == 'en' else ' Eksik: ') + ', '.join(short) + '.') if short else ''
