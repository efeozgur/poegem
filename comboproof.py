"""Kombo Keşfi'nin (combo.py) kanıt katmanı: "bir bağın bulunması, oyunda çalıştığını kanıtlamaz".

Bağın kurulup kurulmadığına burada KARAR VERİLMEZ (combo.Finder.edge + conditions verir). Burada kurulan zincir sözleşmeye dökülür (olay, yapan, hedef,
nitelik, yön), parçalar rollerine ayrılır, otomasyon düzeyi, Spirit / Energy / pasif puanı bütçesi ve boss koşulları hesaplanır.
Bilinmeyen sayı bilinmiyor kalır; hiçbir yerde sıklık, hasar ya da DPS uydurulmaz. Hiçbir eşya, skill ya da pasif adı geçmez.
"""
import math
import re

import comborules as book
import conditions as rule
import mechrules as rules

KILLS = {'kill', 'killing_blow', 'enemy_dies', 'shatter'}
DEEDS = {'hit', 'crit', *KILLS}
FIRED = 'fired'
POWER = {'normal': 1, 'magic': 2, 'rare': 5, 'unique': 20}                   # oyun sözlüğü, "Monster Power" (testli)
PER_POWER = re.compile(r'^Gains? ([\d.]+) Energy per Power of enemies you (.+?)(, modified by .*)?$')
FLAT = re.compile(r'^Gains? ([\d.]+) Energy (?!per)')
TOP = re.compile(r'^Has ([\d.]+) maximum Energy per ([\d.]+) seconds of base cast time')
VERB = {'freeze': 'Freeze', 'ignite': 'Ignite', 'shock': 'Shock', 'crit': 'Critically Hit', 'hit': 'Hit', 'kill': 'kill'}
CAP = re.compile(r'^Limit (\d+) ')
BASE = re.compile(r'^Deals? [\d.()-]+(?: to [\d.()-]+)? (?:base )?(Physical|Fire|Cold|Lightning|Chaos) damage\b', re.I)
TURN = re.compile(r'[Cc]onverts? ([\d.()-]+%|all) of (?:base )?(\w+) [Dd]amage to (?:\w+ )?(Physical|Fire|Cold|Lightning|Chaos)\b')
EXTRA = re.compile(r'(?:[Gg]ains? [\d.()-]+% of (?:[Dd]amage|\w+ [Dd]amage) as (?:[Ee]xtra )?(Physical|Fire|Cold|Lightning|Chaos)|extra (?:(Physical|Fire|Cold|Lightning|Chaos) )?damage)')
AILS = ('ignite', 'shock', 'chill', 'freeze', 'electrocute', 'poison', 'bleed')
THEME = ('Storm', 'Wind', 'Plant', 'Nova', 'Herald', 'Fire', 'Cold', 'Lightning', 'Physical', 'Chaos')


# ---------- otomasyon ----------
def level(x):
    """full: hiçbir tuş yok | prep: yalnız önceden açılan kalıcı skill var | semi: bir tuşa basarsın, işin sonu kendiliğinden gelir | manual: işi yapan son parçayı da sen kullanırsın."""
    if x['press'] or x['steps'][0].into in ('dodge', 'flask_use'):
        return 'semi' if x['autos'][-1] and len(x['steps']) - 1 not in x['hand'] else 'manual'
    return 'prep' if x['ready'] else 'full'


def job(F, x, i):
    """Parçanın bu zincirdeki tek asıl rolü (book.JOBS)."""
    st, s = x['steps'][i], F.sources[x['steps'][i].sid]
    if s['kind'] == 'skill':
        if i in x['hand']:
            return 'invoke'
        if st.sid in F.holds or s.get('use') == 'persistent' and st.into != FIRED:
            return 'aura'
        if st.into == FIRED or not F.manual(s):
            return 'auto'
        return 'detonate' if st.into == 'detonate' else 'press'
    if st.gem and st.gem != st.sid and st.rel == 'triggers_on':
        return 'starts'
    if s['kind'] == 'ascendancy':
        return 'asc'
    if s['kind'] == 'support':
        return 'support'
    if s['kind'] == 'passive':
        return 'effect' if st.rel == 'triggers_on' else 'boost'
    return 'effect' if st.rel == 'triggers_on' else 'gear'


def flows(F, x, i, lang):
    """Rolün yanında: hangi kaynağı üretir, hangisini harcar."""
    st, out = x['steps'][i], []
    made = x['path'][i][1]
    if made in rule.STORES or made in ('glory', 'combo'):
        out.append(F.t(book.MAKES, lang).format(F.label(made, lang)))
    if st.rel == 'consumes':
        out.append(F.t(book.SKIPS if (st.fact or {}).get('role') == 'bypass' else book.SPENDS, lang).format(F.label(st.into, lang)))
    return out


def odds(F, x, i, lang):
    """Kaynağı şansla veren adımın hesabı: yalnız metindeki yüzde, oyun sözlüğündeki üst sınır ve üreticinin yazdığı hız kullanılır."""
    event = x['path'][i][1]
    got = x['steps'][i].outs.get(event, {}).get('odds') if event else None
    if not got:
        return []
    say, num = lambda key, *a: F.t(book.ODDS_SAY[key], lang).format(*a), lambda v: f'{v:g}'
    pct, per, what = got['pct'], got['per'], F.label(event, lang)
    if not per:
        return [say('flat', num(pct))]
    out = [say('per', per, num(pct), what)]
    full = math.ceil(100 / pct) if got['over'] else 0
    if full:
        out.append(say('full', full, per, what))
    top = re.search(book.TOP % re.escape(per), F.terms.get(per, ''))
    if top:
        out.append(say('top', top.group(1), per, num(int(top.group(1)) * pct if got['over'] else min(100, int(top.group(1)) * pct))))
    stream = re.search(book.STREAM % re.escape(per), x['links'][i - 1]['made'].get('said') or x['links'][i - 1]['made']['line']) if i else None
    if stream and full:
        out.append(say('stream', F.sources[x['steps'][i - 1].sid]['name'], stream.group(1), per, full, num(math.ceil(full / float(stream.group(1))))))
    return [*out, say('open', per)]


def nature(link, b, manual):
    """Halkanın türü (book.NATURE). Kaynağın dolması ya da koşulun tutması skill başlatmaz; yalnız metnin tetiklediği şey kendiliğinden başlar."""
    if link['event'] == FIRED:
        return 'trigger'
    if 'bypass' in link['why']:
        return 'bypass'
    way = {'empowers': 'empower', 'detonates': 'detonate', 'consumes': 'resource', 'fills': 'resource', 'requires': 'condition', 'opens': 'condition', 'adds': 'extra'}.get(link['rel'])
    if way == 'condition' and link['event'] in rule.STORES:
        return 'resource'
    if way == 'condition' and not manual:                     # "when you Freeze, gain ...": koşul tutunca parça kendiliğinden işler
        return 'effect'
    return way or ('extra' if manual else 'trigger' if b.gem else 'effect')


# ---------- sözleşme ----------
def traits(F, st, event):
    """Eylemi yapanın nitelikleri: hangi tür skill, vuruş mu, güçlendirilmiş mi."""
    gem = F.sources.get(st.gem) or {}
    out = [k for k in ('attack', 'spell', 'melee', 'projectile') if gem and rule.able(F.ix, gem, k) == 'met']
    if gem:
        out.append('hit' if F.hits(gem) else 'minion' if gem.get('type') == 'Minion' else 'dot')
    if st.into == 'empowered':
        out.append('empowered')
    return out


def subtype(event, marks):
    """ON_EMPOWERED_ATTACK_KILL gibi: nitelikler + olay. Özel olay geneli karşılar, tersi olmaz (conditions.fulfils)."""
    order = ('empowered', 'minion', 'dot', 'melee', 'projectile', 'attack', 'spell')
    return '_'.join(['ON', *[m.upper() for m in order if m in marks], event.upper()])


def contract(F, x, i):
    """Tek halkanın tam kaydı. Alan adları sabittir; test ve ekran aynı kaydı okur."""
    link, a, b = x['links'][i], x['steps'][i], x['steps'][i + 1]
    event, y, used = link['event'], F.sources[b.sid], link['used']
    deed = event in DEEDS and link['made'].get('deed', False)
    marks = traits(F, a, event) if deed else []
    act = used.get('act') if event != FIRED else None
    asks, excludes, unmet = [], [], []
    for way in (act or {}).get('ways') or ():
        for token in way:
            (excludes if token.startswith('!') else asks).append(token.lstrip('!'))
    gem = {**(F.sources.get(a.gem) or {}), 'use': 'used', 'empowered': a.into == 'empowered'}
    if act and gem.get('kind'):
        best = min(act['ways'], key=lambda way: max(rule.ORDER.index(rule.able(F.ix, gem, t)) for t in way))
        unmet = [t.lstrip('!') for t in best if rule.able(F.ix, gem, t) == 'maybe']
        asks = [t for t in best if not t.startswith('!')]
    need = [list(o) for o in used.get('need') or ()] if event != FIRED else []
    manual = not x['autos'][i + 1] or i + 1 in x['hand']
    return {
        'eventType': subtype(event, marks) if deed else event.upper(), 'event': event, 'eventSource': a.gem or a.sid, 'eventActor': link['made'].get('owner') or 'player', 'eventTarget': 'enemy' if deed or event in rules.LASTING or event in rule.BUILDS else 'player',
        'eventQualifier': marks, 'producer': a.sid, 'consumer': b.sid, 'expected': subtype(event, asks) if deed and act else event.upper(), 'requiredConditions': {'act': asks, 'state': need, 'when': [w for w in link['when']]}, 'excludedConditions': excludes, 'unsure': unmet,
        'resultingEffect': b.pays[:4], 'activationMode': 'manual' if manual else 'automatic', 'causalityDirection': f'{a.sid}>{b.sid}', 'relation': link['rel'], 'nature': nature(link, b, manual),
        'evidence': [link['made'].get('said') or link['made'].get('line') or '', used.get('said') or used.get('line') or ''], 'validationStatus': book.ORDER[link['rank']], 'starts': not manual or b.into == FIRED and i + 1 not in x['hand'], 'kind': y['kind']}


def explain(F, x, i, lang):
    """Sözleşmenin okunur hali: [(başlık, durum, cümle)]. Açıklanamayan bağ doğrulanmış sayılmaz."""
    c, link, t = contract(F, x, i), x['links'][i], lambda pair: F.t(pair, lang)
    a, b = F.sources[c['producer']]['name'], F.sources[c['consumer']]['name']
    if F.sources[c['consumer']]['kind'] == 'mod':
        b = t(book.KINDS['mod'])
    words = lambda marks: ', '.join(t(book.MARKS[m]) if m in book.MARKS else m.split(':')[-1] for m in marks)
    label, rows = F.label(c['event'], lang), []
    made = label + (f' ({words(c["eventQualifier"])})' if c['eventQualifier'] else '')
    rows.append({'key': 'made', 'ok': 'yes', 'name': t(book.PROOF['made']), 'say': f'{a}: {made}'})
    asks = [*c['requiredConditions']['act'], *(f'state:{e}' for row in c['requiredConditions']['state'] for e in row[:1])]
    want = ', '.join([w for w in [words(c['requiredConditions']['act'])] if w] + [(' / '.join(F.label(e, lang) for e in row)) for row in c['requiredConditions']['state']])
    rows.append({'key': 'want', 'ok': 'yes', 'name': t(book.PROOF['want']), 'say': f'{b}: {label}' + (f' ({want})' if want else '')})
    if c['event'] == FIRED:
        fit = t(book.PROOF_SAY['type'])
    elif asks:
        good = [m for m in c['requiredConditions']['act'] if m not in c['unsure']]
        fit = t(book.PROOF_SAY['fits']).format(words(good)) if good else t(book.PROOF_SAY['event'])
    else:
        fit = t(book.PROOF_SAY['any'])
    rows.append({'key': 'fit', 'ok': 'yes', 'name': t(book.PROOF['fit']), 'say': fit})
    odd = [t(book.PROOF_SAY['unsure']).format(words(c['unsure']))] if c['unsure'] else []
    odd += [t(book.PROOF_SAY['state']).format(' / '.join(F.label(e, lang) for e in row)) for row in c['requiredConditions']['state'] if not set(row) & {e for st in x['steps'][:i + 1] for e in st.outs}]
    odd += [t(book.WHY[k]) for k in link['why'] if k in book.DOUBTS]
    rows.append({'key': 'odd', 'ok': 'some' if odd else 'yes', 'name': t(book.PROOF['odd']), 'say': ' '.join(dict.fromkeys(odd)) or t(book.PROOF_SAY['none'])})
    rows.append({'key': 'nature', 'ok': 'yes', 'name': t(book.PROOF['nature']), 'say': t(book.NATURE[c['nature']])})
    calc = odds(F, x, i, lang)
    if calc:
        rows.append({'key': 'odds', 'ok': 'some', 'name': t(book.PROOF['odds']), 'say': ' '.join(calc)})
    way = 'bypass' if c['nature'] == 'bypass' else 'fuel' if c['nature'] == 'resource' and c['activationMode'] == 'manual' else 'detonates' if c['relation'] == 'detonates' else 'empowers' if c['relation'] == 'empowers' else 'starts' if c['starts'] else 'hand'
    rows.append({'key': 'way', 'ok': 'yes', 'name': t(book.PROOF['way']), 'say': t(book.WAYS[way]).format(a, b)})
    pays = ', '.join(t(book.EFFECTS[k]) for k in c['resultingEffect'])
    rows.append({'key': 'then', 'ok': 'yes', 'name': t(book.PROOF['then']), 'say': pays or t(book.PROOF_SAY['next']).format(', '.join(F.label(e, lang) for e in [x['path'][i + 1][1]] if e) or b)})
    rows.append({'key': 'how', 'ok': 'yes', 'name': t(book.PROOF['how']), 'say': t(book.PROOF_SAY[c['activationMode']])})
    return rows


# ---------- zincirin bütünü ----------
def whole(F, x):
    """Halkalar tek tek geçerliyken zincirin tamamını bozan şeyler: (engel kodu ya da '', [(halka, not, derece)])."""
    arms = [n for n in (F.ix.weapon_needs(F.sources[i]) for i in x['ids'] if F.sources[i]['kind'] in ('skill', 'unique', 'base')) if n]
    if arms and not set.intersection(*map(set, arms)):
        return 'weapon', []
    notes, steps = [], x['steps']
    for i, st in enumerate(steps):
        nxt = x['links'][i] if i < len(x['links']) else None
        if not nxt:
            continue
        # Durumu harcayan adımdan sonra aynı düşmanda aynı durum yeniden isteniyor.
        if st.rel == 'consumes' and st.into in rule.BUILDS | {'ignite', 'shock', 'chill', 'poison', 'bleed'}:
            wants = {e for row in nxt['used'].get('need') or () for e in row} | ({'freeze'} if nxt['event'] == 'shatter' else set())
            if st.into in wants and st.into not in st.outs:
                notes.append((i, 'spent', 1))
        # Skill'i senin yerine başka bir şey kullanıyor: "you kill" yazan parçaya sayıldığını metin söylemiyor.
        if i and nxt['event'] in DEEDS and 'proxy' in x['links'][i - 1]['why']:
            notes.append((i, 'actor', 2))
    for i, (a, b) in enumerate(zip(steps, steps[1:])):       # "Attacks Empowered by Supported Skills": support, güçlendiren skill'e takılır
        s = F.sources[b.sid]
        if s['kind'] == 'support' and x['links'][i].get('by_host'):
            host = F.sources[steps[i - 1].sid] if i else None
            if not host or host['kind'] != 'skill' or s['gem'] not in host['supports']:
                return 'support', []
    return '', notes


def audience(F, x):
    """Zincir kimde kurulabilir: 'strong' yalnız Rare ve Unique, 'weak' Unique dışındakiler, '' hepsi. Yalnız metin açıkça yazıyorsa."""
    if any(book.WEAK_ONLY.search(line) for i in x['ids'] for line in F.sources[i].get('text') or ()):
        return 'weak'
    return 'strong' if any(book.STRONG_ONLY.search(link['used'].get('said') or '') for link in x['links']) else ''


# ---------- bütçe ----------
def cast(F, s):
    gem = F.d.gems.get(s.get('gem')) or {}
    return next((e.get('castTime') for e in gem.get('effects') or () if e.get('castTime')), None)


def energy(F, x, lang):
    """Meta gem'in Energy hesabı: oyun metnindeki sayılardan; miktar düşmanın eşiğine göre azalıyorsa kesin sayı verilmez."""
    out, t = [], lambda pair: F.t(pair, lang)
    for i, st in enumerate(x['steps'][1:], 1):
        if st.into != FIRED or st.sid == x['steps'][i - 1].sid:
            continue
        host, meta = x['steps'][i - 1], F.sources[x['steps'][i - 1].sid]
        if not F.energy(meta):
            continue
        spell, lines, time = F.sources[st.sid], meta.get('text') or [], cast(F, F.sources[st.sid])
        top = next((TOP.match(line) for line in lines if TOP.match(line)), None)
        full = round(float(top.group(1)) * time / float(top.group(2)), 1) if top and time else None
        gain = next((m for m in map(PER_POWER.match, lines) if m and VERB.get(host.into) and m.group(2).startswith(VERB[host.into])), None)
        flat = next((m for m in map(FLAT.match, lines) if m), None)
        row = {'host': meta['name'], 'spell': spell['name'], 'need': full, 'rows': [], 'exact': False, 'cap': next((int(m.group(1)) for m in map(CAP.match, spell.get('text') or ()) if m), None)}
        say = [t(book.ENERGY['why']).format(meta['name'], F.label(host.into, lang), spell['name'])]
        if full:
            say.append(t(book.ENERGY['need']).format(spell['name'], f'{full:g}', f'{time:g}'))
        else:
            say.append(t(book.ENERGY['open']))
        if gain:
            each, less = float(gain.group(1)), bool(gain.group(3))
            row['exact'] = bool(full) and not less
            for kind, power in POWER.items():
                row['rows'].append({'kind': kind, 'name': t(book.RARITY[kind]), 'gain': each * power, 'times': math.ceil(full / (each * power)) if full and not less else None})
            say.append(t(book.ENERGY['less' if less else 'gain']).format(F.label(host.into, lang), ', '.join(f'{r["name"]} {r["gain"]:g}' for r in row['rows'])))
            if row['exact']:
                say.append(t(book.ENERGY['times']).format(F.label(host.into, lang), ', '.join(f'{r["name"]}: {r["times"]}' for r in row['rows'])))
        elif flat and full:
            row['exact'] = True
            say.append(t(book.ENERGY['flat']).format(f'{float(flat.group(1)):g}', F.label(host.into, lang), math.ceil(full / float(flat.group(1)))))
        if row['cap']:
            say.append(t(book.ENERGY['cap']).format(spell['name'], row['cap']))
        out.append({**row, 'say': say})
    return out


def spirit(F, ids, me):
    """Spirit bütçesi: {total, held, free, need, short, close}. Build'de zaten açık olan parça ikinci kez sayılmaz; toplam bilinmiyorsa free None kalır."""
    cost = lambda i: (F.sources.get(i) or {}).get('spirit') or 0
    own = set(me.get('held') if me.get('held') is not None else me.get('own') or ())
    held, need, total = sum(map(cost, own)), sum(cost(i) for i in ids if i not in own), me.get('spirit')
    free = None if total is None or not me.get('known') else total - held
    short = None if free is None else max(0, need - free)
    return {'total': total, 'held': held if me.get('known') else None, 'free': free, 'need': need, 'short': short, 'have': [F.sources[i]['name'] for i in ids if i in own and cost(i)],
            'close': sorted((F.sources[i]['name'] for i in own if i not in ids and cost(i)), key=str) if short else []}


def passives(F, ids, me):
    """Pasif puanı bütçesi, ağaç ve Ascendancy ayrı: [{name, asc, state, cost, free, short}] + toplam. Ortak yol iki kez sayılmaz."""
    rows, taken = [], [n for n in me.get('nodes') or () if n in F.nodes]
    sets = me.get('sets') or {}
    price = lambda n: not F.nodes[n].get('free') and not F.nodes[n].get('parent') and F.nodes[n].get('t') not in ('classStart', 'ascStart', 'mastery')      # web/treepick.js `price` ile aynı
    normal = [n for n in taken if not F.nodes[n].get('a') and price(n)]
    inner = sum(1 for n in taken if F.nodes[n].get('a') and price(n))
    pairs = [sum(1 for n in normal if sets.get(n) == k) for k in (1, 2)]
    spent, points = len(normal) - min(pairs), me.get('points')
    for asc in (False, True):
        want = [F.sources[i] for i in ids if F.sources[i]['kind'] == ('ascendancy' if asc else 'passive') and F.sources[i].get('node') and F.nodes.get(F.sources[i]['node'], {}).get('t') != 'ascStart']
        if not want:
            continue
        fresh = [s for s in want if s['node'] not in taken]
        out = {'asc': asc, 'names': [s['name'] for s in want], 'missing': [s['name'] for s in fresh], 'cost': 0, 'free': None, 'short': None, 'state': 'taken'}
        if fresh:
            code = want[0].get('asc') or ''
            if asc and me.get('asc') and me['asc'] != code:
                out['state'] = 'clash'
            elif not me.get('cls') or asc and not me.get('asc'):
                out['state'], out['cost'] = 'unknown', None
            else:
                path = F.bench.route(me['cls'], taken, [s['node'] for s in fresh], code if asc else '')
                if path is None:
                    out['state'], out['cost'] = 'clash', None
                else:
                    out['cost'], out['path'] = sum(map(price, path)), path
                    if asc:
                        out['free'] = max(0, book.ASC_POINTS - inner)
                        out['short'] = max(0, out['cost'] - out['free'])
                        out['state'] = 'ascfull' if out['short'] else 'asc'
                    elif points is None:
                        out['state'] = 'open'
                    else:
                        out['free'] = max(0, points - spent)
                        out['short'] = max(0, out['cost'] - out['free'])
                        clean = out['short'] and F.bench.route(me['cls'], [], [s['node'] for s in want], '')      # aynı puanla sıfırdan dağıtılsa yeter mi
                        out['state'] = 'reach' if not out['short'] else 'respec' if me.get('level') == 100 or clean and sum(map(price, clean)) <= points else 'more'
        rows.append({**out, 'total': points, 'spent': spent})
    return rows


# ---------- etkiler ----------
def facets(F, st, lang):
    """Birbirinden bağımsız sınıflar: temel hasar, dönüşen, koşullu ek, uygulanan durum, savunma, hareket, mermi, tema. Anahtar kelime değil, satırın kendi işi."""
    s = F.sources.get(st.gem) or F.sources[st.sid]
    lines, out = s.get('text') or [], {}
    def put(key, value):
        if value and value not in out.setdefault(key, []):
            out[key].append(value)
    for line in lines:
        m = BASE.match(line)
        if m:
            put('base', m.group(1).title())
        for m in TURN.finditer(line):
            put('turned', f'{m.group(2)} → {m.group(3)} ({m.group(1)})')
        m = EXTRA.search(line)
        if m:
            put('extra', m.group(1) or m.group(2) or F.t(book.ABSORBED, lang))
        m = re.match(r'^Deals [\d.]+ damage per second of each absorbed', line)
        if m:
            put('extra', F.t(book.ABSORBED, lang))
    if s['kind'] == 'skill' and s['type'] == 'Attack' and F.hits(s):
        put('base', F.t(book.WEAPON_BASE, lang))
    for e in (*AILS, 'pin', 'heavy_stun', 'curse', 'mark', 'armour_break'):
        if e in st.outs and (e not in AILS or not F.luck(e, st.outs[e]) or st.outs[e].get('said')):
            put('state', F.label(e, lang))
    for key, effect in (('control', 'control'), ('defence', 'guard'), ('defence', 'heal'), ('move', 'speed'), ('shots', 'volley')):
        if effect in st.pays:
            put(key, F.t(book.EFFECTS[effect], lang))
    for tag in s.get('tags') or ():
        if tag in THEME and s['kind'] == 'skill':
            put('theme', tag)
    return [{'key': k, 'name': F.t(book.FACETS[k], lang), 'list': out[k]} for k in book.FACETS if out.get(k)]


# ---------- boss ----------
def boss(F, x, lang):
    """Tek başına bir boss'ta zincirin her koşulu: [{ok, say}]. Mekanik olarak kurulabilmek, güçlü olmak demek değildir."""
    t, rows, ev = lambda pair: F.t(pair, lang), [], set(x['events'])
    def add(ok, key, *args):
        rows.append({'ok': ok, 'code': key, 'say': t(book.BOSS[key]).format(*args)})
    if x['only'] == 'weak':
        add('no', 'weak')
    if x['boss'] == 'no' and x['only'] != 'weak':
        add('no', 'kill')
    else:
        add('yes', 'nokill')
    built = [e for e in x['events'] if e in rule.BUILDS or e in AILS or e == 'stun']
    if built:
        add('some', 'state', ', '.join(dict.fromkeys(F.label(e, lang) for e in built)))
    for row in energy(F, x, lang):
        times = next((r['times'] for r in row['rows'] if r['kind'] == 'unique'), None)
        if times:
            add('some', 'energy', row['host'], times)
        else:
            add('unknown', 'energy_open', row['host'])
    if 'crit' in ev:
        add('some', 'crit')
    if ev & {'stationary'}:
        add('some', 'still')
    if 'presence' in ev:
        add('some', 'near')
    if 'detonate' in ev:
        add('some', 'object')
    if ev & {'hit_taken', 'enemy_hit', 'damage_taken', 'block', 'evade', 'deflect'}:
        add('some', 'struck')
    if any(st.rel in ('consumes', 'fills') and st.into in rule.STORES + ('glory',) for st in x['steps']):
        add('unknown', 'supply')
    add('unknown', 'strong')
    return rows
