"""Build Çözümleyici'nin rol ve bağımlılık yarısı (decoder.Decoder bunu miras alır).

Buradaki tek ana hasar analizi (sourcing) her yerde kullanılır: sol panel, Build DNA, grafik, genel bakış ve hikâye aynı sonucu okur.
Skill ve eşya adı yazılmaz; kanıt PoB'un seçimleri, oyunun skill türleri, support uyumluluğu ve satır metnidir. Kanıt yetmezse tek ad söylenmez, adaylar gerekçeleriyle sayılır.
"""
import re

import discovery
import gearrules
import linerules
import mechrules as rules
import relevance

# rol -> (ad TR, ad EN)
ROLES = {'main': ('Ana hasar', 'Main damage'), 'candidate': ('Ana hasar adayı', 'Main damage candidate'), 'secondary': ('İkincil hasar', 'Secondary damage'), 'enabler': ('Hasarı güçlendiren', 'Damage enabler'), 'trigger': ('Tetikleyici', 'Trigger'),
         'triggered': ('Kendiliğinden çalışan', 'Triggered skill'), 'resource': ('Kaynak üreten', 'Resource generator'), 'defence': ('Savunma', 'Defensive'), 'movement': ('Hareket', 'Movement'), 'buff': ('Sürekli etki', 'Persistent buff'), 'utility': ('Yardımcı', 'Utility')}
OWNERS = {'player': ('senin vuruşun', 'your own hit'), 'minion': ('minion hasarı', 'minion damage'), 'totem': ('totem hasarı', 'totem damage'), 'triggered': ('tetiklenen hasar', 'triggered damage')}
WANTS_DAMAGE = re.compile(r'Supports? [^.]*?(?:\b[Hh]its?\b|deals? (?:\w+ )?damage|damaging)')          # vuran ya da hasar veren skill isteyen support
FIGHTS = 20                                                                                               # böyle support'lardan bu kadarını kabul eden minion skill'i kendisi hasar verir (veride 6 ile 93 arasında hiç değer yok)
RAISES = re.compile(r'\b(?:more|increased) (?:[\w-]+ ){0,3}[Dd]amage\b|harder hitting|added \w+ [Dd]amage|deal added|ignor\w+ (?:a portion of )?their (?:Armour|Resist)|[Tt]otal Armour|-\d+%? to [\w ]*Resistance|Exposure|take \w+ increased|increased Damage taken')
GUARDS = re.compile(r'Recharging Energy Shield|reducing the amount of damage|reduced damage|less damage taken|absorb|barrier|\bBlock\b|[Ss]hield your|Guard')
FEEDS = re.compile(r'restore your|recover (?:\d+% of )?(?:maximum )?(?:Life|Mana)|Remnant|[Gg]ain (?:a |an )?(?:Power|Frenzy|Endurance) Charge')
IMMUNE, LAW = discovery.IMMUNE, discovery.LAW
CLAUSE = re.compile(r'\b(?:while|when(?:ever)?|if|during|after|for each|per|against|on (?=Hit|Kill|Critical|Block|Freez|Shock|Ignit|Stun|Melee|death|use|reaching)|chance to)\b[^.;]*')


class Roles:
    # ---------- kim, ne ile vuruyor ----------
    def fights(self, s):
        """Minion skill'i: çağırdığı şey kendisi hasar veriyor mu. Offering ve iyileştiren minion vermez."""
        if not hasattr(self, 'hitters'):
            self.hitters = {g['id'] for g in self.d.gems.values() if g['support'] and WANTS_DAMAGE.match(next((e.get('description') or '' for e in g['effects']), ''))}
        return self.minion(s) and s['use'] != 'buff' and len(self.hitters & set(s['supports'])) >= FIGHTS

    def deals(self, s, load, char):
        return s['type'] in ('Attack', 'Spell') and not self.d.hexes(s) and bool(self.d.damage(s, load, char)['types'])

    def owner(self, s, load, char):
        """Hasarın sahibi: player | minion | totem | triggered | '' (hasar vermiyor). Üçü birbirine karıştırılmaz."""
        if self.deals(s, load, char):
            return s.get('who') or ('triggered' if s['use'] == 'triggered' else 'player')
        return 'minion' if self.fights(s) else ''

    def sourcing(self, st, request, lang):
        """Tek ana hasar analizi: {main, state: sure|likely|open|none, reason, named, candidates: [{name, gem, host, owner, reasons, against}]}.
        Sıralama kanıtların ağırlığıyla yapılır; ağırlık arayüze verilmez, çünkü bir ölçüm değildir."""
        t = lambda tr, en: en if lang == 'en' else tr
        load, char, picks = st['load'], st['char'], st['picks'] + st['given']
        chosen = request.get('named') if isinstance(request.get('named'), dict) else {}
        raw = {(r.get('gem'), r.get('host') or ''): r for r in request.get('skills') or []}
        aims = [(name, line, linerules.purpose(line)) for name, line in self.d.lines(load) if not linerules.drawback(line)]
        army = [line for _, line, aim in aims if aim == 'minion' or re.match(r'(?:Your )?Allies\b', line)]
        mine = [line for _, line, aim in aims if aim in linerules.DAMAGING and aim != 'minion' and line not in army]
        rows, told = [], ''
        for p in picks:
            s, row = p['s'], raw.get((p['s']['gem'], next((g for g in (r.get('host') for r in raw.values()) if g and self.ix.sources['gem:' + g]['name'] == p['s'].get('host')), '')), {})
            who = self.owner(s, load, char)
            inner = chosen.get('inner')
            named = row.get('role') == 'main' or bool(chosen) and (s['gem'] == inner and bool(p.get('host')) or not inner and s['gem'] == chosen.get('gem') and not p.get('host'))
            hosted = bool(chosen) and not named and p.get('host') and row.get('host') == chosen.get('gem')
            if not who or not p.get('host') and s['use'] == 'persistent' and who != 'minion' or 'Travel' in s['tags'] and not named:
                if named and not told:
                    told = t(f'Kodda seçili ana skill {s["name"]}, ama kendi hasarını vermiyor' if not who else f'Kodda seçili ana skill {s["name"]}, ama o sürekli açık duran bir skill', f'The main skill marked in the code is {s["name"]}, but it deals no damage of its own' if not who else f'The main skill marked in the code is {s["name"]}, but it is a persistent skill') + t('; hasarı başka bir skill veriyor.', '; another skill deals the damage.')
                continue
            if self.b.status(s, load, st['skills'])[0] in ('no', 'noweapon') and s['weapon']:
                continue
            weight, why, but = 0, [], []
            if named:
                weight += 6
                why.append(t('Kodda ana skill olarak seçili ve kendisi hasar veriyor.', 'Marked as the main skill in the code, and it deals damage itself.'))
            elif hosted:
                weight += 5
                why.append(t(f'Kodda seçili ana grubun ({p["host"]}) içinde.', f'It sits inside the main group marked in the code ({p["host"]}).'))
            if row.get('full'):
                weight += 4
                why.append(t('Yazar onu Full DPS hesabına katmış.', 'The author included it in Full DPS.'))
            fit = [i for i in p['supports'] if i in s['supports'] and self.raising(i)]
            state = [i for i in p['supports'] if i in s['supports'] and i not in fit and self.raising(i, 'ailment')]
            if p['supports']:
                weight += 0.3 * min(5, len(p['supports'])) + 0.4 * len(fit + state)
                why.append(t(f'{len(p["supports"])} support takılı; {len(fit)} tanesi hasarı doğrudan artırıyor' + (f', {len(state)} tanesi durum etkisini güçlendiriyor.' if state else '.'), f'{len(p["supports"])} supports socketed; {len(fit)} of them raise damage directly' + (f', {len(state)} strengthen an ailment.' if state else '.')))
            else:
                but.append(t('Hiç support\'u yok.', 'It has no supports.'))
            same = [name for name, line, _ in aims if re.search(rf'\b{re.escape(s.get("plain") or s["name"])}\b', line) and not line.startswith('Grants')]
            if same:
                weight += 2
                why.append(t(f'Şu parçalar onu adıyla büyütüyor: {", ".join(dict.fromkeys(same[:3]))}.', f'These pieces raise it by name: {", ".join(dict.fromkeys(same[:3]))}.'))
            pair = (army, mine) if who == 'minion' else (mine, army)
            if len(pair[0]) > len(pair[1]):
                weight += 2
                why.append(t(f'Eşya ve pasiflerin çoğu {"minion hasarına" if who == "minion" else "kendi hasarına"} yatırım yapıyor ({len(pair[0])} satır; öbür tarafa {len(pair[1])}).', f'Items and passives mostly invest in {"minion damage" if who == "minion" else "your own damage"} ({len(pair[0])} lines, against {len(pair[1])}).'))
            elif len(pair[1]) > len(pair[0]):
                weight -= 2
                but.append(t(f'Eşya ve pasiflerin çoğu öbür tarafa yatırım yapıyor ({len(pair[1])} satır; buna {len(pair[0])}).', f'Items and passives mostly invest in the other side ({len(pair[1])} lines, against {len(pair[0])}).'))
            if p.get('by') and not p.get('host'):
                weight += 1
                why.append(t(f'Gem değil: {p["by"]} veriyor.', f'Not a gem: granted by {p["by"]}.'))
            if load['main'] and self.d.gear.martial(load['main']) and who == 'player' and self.d.uses_weapon(s):
                weight += 1
                why.append(t('Silahının hasarıyla vuruyor.', 'It hits with your weapon damage.'))
            if s['use'] == 'triggered':
                weight -= 1
                but.append(t(f'Sen basmazsın: {s["host"]} kullanır.' if s.get('host') else 'Sen basmazsın; bir olay başlatır.', f'You do not press it: {s["host"]} uses it.' if s.get('host') else 'You do not press it; an event starts it.'))
            elif s['cooldown'] or discovery.waits(s):
                weight -= 1
                but.append(t('Cooldown ya da kaynak bekliyor; art arda kullanılamaz.', 'It waits for a cooldown or a resource, so it cannot be repeated freely.'))
            rows.append((weight, {'name': s['name'], 'gem': s['gem'], 'host': s.get('host', ''), 'owner': who, 'ownerName': OWNERS[who][lang == 'en'], 'named': bool(named), 'reasons': why, 'against': but}))
        rows.sort(key=lambda r: -r[0])
        if not rows:
            return {'main': '', 'state': 'none', 'reason': told or t('Kodda kendi hasarını veren bir skill bulamadık.', 'We found no skill in the code that deals its own damage.'), 'candidates': []}
        gap = rows[0][0] - rows[1][0] if len(rows) > 1 else 99
        top = rows[0][1]
        chose = [r for _, r in rows if r['named']]
        state = 'sure' if chose == [top] or len(rows) == 1 else 'likely' if gap >= 3 else 'open'
        close = [r for weight, r in rows if state == 'open' and rows[0][0] - weight < 3] or [top]
        reason = {'sure': t('Kodda seçili ana skill bu.', 'This is the main skill marked in the code.') if top['named'] else t('Hasar veren tek skill bu.', 'It is the only skill that deals damage.'),
                  'likely': t('Kodda işaretli değil; kanıtların çoğu bunu gösteriyor.', 'Not marked in the code; most of the evidence points to it.'),
                  'open': t('Kesinleşmiyor: aşağıdaki adayların kanıtları birbirine yakın. Path of Building\'de hangi skill\'in DPS\'ine baktığına göre karar ver.', 'Not settled: the candidates below have similar evidence. Decide by the skill whose DPS you look at in Path of Building.')}[state]
        return {'main': top['name'], 'state': state, 'reason': (told + ' ' + reason).strip(), 'candidates': [{**r, 'close': r in close} for _, r in rows][:8]}

    def effects(self, gem):
        """[(sınıf, satır)]: support'un etkileri, sınıf başına bir satır (linerules.effect). Doğrudan hasar ile durum etkisi, kaynak, savunma ve yardımcı etkiler ayrı tutulur."""
        out = {}
        for line in relevance.lines(self.d.gems[gem]):
            kind = linerules.effect(line)
            if kind:
                out.setdefault(kind, line)
        return [(kind, out[kind]) for kind in linerules.EFFECTS if kind in out]

    def raising(self, gem, kind='damage'):
        """Support bu sınıfta bir etki veriyor mu. Varsayılan: yalnız doğrudan hasar artışı."""
        return any(k == kind for k, _ in self.effects(gem))

    def roles(self, st, source, lang):
        """Her skill için roller, gerekçesi ve kanıt satırıyla: [{name, gem, host, owner, by, roles: [{key, name, why, line}]}]."""
        n, out = 1 if lang == 'en' else 0, []
        t = lambda tr, en: en if n else tr
        close = {r['name'] for r in source['candidates'] if r['close']}
        hurts = {r['name']: r for r in source['candidates']}
        for p in st['picks'] + st['given']:
            s, rows = p['s'], []
            words, tags = [x for x in self.words(s) if x], set(s['tags'])
            find = lambda pattern: next((x for x in words if pattern.search(x)), None)
            put = lambda key, why, line=None: rows.append({'key': key, 'name': ROLES[key][n], 'why': why, 'line': self.ix.row(line, lang, s['name']) if line else None})
            who = self.owner(s, st['load'], st['char'])
            if s['name'] == source['main'] and source['state'] != 'open':
                put('main', source['reason'])
            elif s['name'] in close and source['state'] == 'open':
                put('candidate', t('Kanıtı öbür adaylarla yakın; kesin değil.', 'Its evidence is close to the other candidates; not settled.'))
            elif s['name'] in hurts or who:
                put('secondary', t(f'Hasar veriyor ({OWNERS[who][0]}), ama yatırımın merkezi o görünmüyor.', f'It deals damage ({OWNERS[who][1]}), but the investment does not centre on it.') if who else t('Hasar veriyor.', 'It deals damage.'))
            if s['use'] == 'triggered':
                put('triggered', t(f'{s["host"]} kullanır, sen basmazsın.', f'{s["host"]} uses it, not you.') if s.get('host') else t('Bir olay başlatır, sen basmazsın.', 'An event starts it, not you.'))
            elif 'Meta' in tags:
                put('trigger', t('İçindeki skill\'leri kendisi kullanır ya da tetikler.', 'It uses or triggers the skills socketed inside.'), find(re.compile('ocketed')))
            line = find(RAISES)
            if self.d.hexes(s) or line and not who:
                put('enabler', t('Kendisi hasar vermez; başkasının hasarını büyütür.', 'It deals no damage itself; it raises the damage of others.'), line or (words[0] if words else None))
            guard = find(GUARDS)
            if s['type'] == 'Blocking' or guard and not s.get('host'):
                put('defence', t('Metni seni ya da minion\'larını koruyor.', 'Its text protects you or your minions.'), guard)
            feed = find(FEEDS)
            if discovery.made_by_text(s, discovery.CHARGES) or feed:
                put('resource', t('Bir kaynağı dolduruyor.', 'It fills a resource.'), feed)
            if 'Travel' in tags:
                put('movement', t('Yer değiştirtiyor.', 'It moves you.'))
            if s['use'] == 'persistent':
                put('buff', t('Açtıktan sonra açık kalır' + (f', {s["spirit"]} Spirit ayırır.' if s.get('spirit') else '.'), 'It stays on once enabled' + (f' and reserves {s["spirit"]} Spirit.' if s.get('spirit') else '.')))
            if not rows:
                put('utility', t('Metninde hasar, savunma ya da kaynak satırı bulamadık.', 'We found no damage, defence or resource line in its text.'), words[0] if words else None)
            out.append({'name': s['name'], 'gem': s['gem'], 'host': s.get('host', ''), 'by': p.get('by', ''), 'owner': who, 'ownerName': OWNERS[who][n] if who else '', 'roles': rows})
        return out

    # ---------- mekanik: kim sağlıyor, kim kullanıyor, neye bağlı ----------
    def explain(self, st, snap, falls, source, roles, lang):
        """Her mekaniğe altı sorunun cevabı. depends ve lost ÇIKARMA ölçümünden gelir (falls: {parça: {kaybolan anahtarlar}}); ölçülmeyen parça için uydurulmaz."""
        n = 1 if lang == 'en' else 0
        t = lambda tr, en: en if n else tr
        picks = st['picks'] + st['given']
        by = {p['s']['name']: p for p in picks}
        own = {name: self.owner(p['s'], st['load'], st['char']) for name, p in by.items()}
        army, hands = [name for name, who in own.items() if who == 'minion'], [name for name, who in own.items() if who in ('player', 'triggered', 'totem')]
        spends = [r['name'] for r in st['rows'] if r['mana'] and not r.get('host')]
        attacks = [name for name in hands if by[name]['s']['type'] == 'Attack']
        core = [r['name'] for r in source['candidates'] if r['close']]
        out = []
        for key, row in snap.items():
            kind, parts, raw = row['kind'], key.split(':', 1)[1], (row['line'] or [''])[0]
            users, boosts, need, who = [], '', [], ''
            head = next((name for name in sorted(by, key=len, reverse=True) if parts.startswith(name)), '')
            if kind == 'scale':
                users, who = (army, 'minion') if key == 'scale:minion' else ((attacks if 'Attack' in raw else hands), 'player')
                boosts = t('Minion\'larının hasarını, seviyesini ya da canını', 'The damage, level or life of your minions') if who == 'minion' else row['name']
            elif kind in ('skill', 'damage', 'gain', 'convert', 'ailment', 'support') and head:
                users, who = [head], own.get(head, '')
                boosts = {'support': t(f'{head} skill\'ini', head), 'gain': t('Vuruşuna eklenen hasarı', 'The damage added to its hit'), 'convert': t('Hasarın türünü: hangi artışların işlediğini', 'The type of the damage, so which increases work on it'), 'ailment': row['name'].split(': ')[-1]}.get(kind, '')
            elif kind == 'trigger' and '>' in parts and parts.split('>')[0] in by:
                users, who = [x for x in by if by[x]['s'].get('host') == parts.split('>')[0] and x.startswith(parts.split('>')[1])], ''
                who = own.get(users[0], '') if users else ''
                boosts = t('Basmadan kullanılan bir skill kazandırır', 'It gives you a skill used without pressing it')
            elif kind == 'link':
                pair = parts.rsplit(':', 1)[0].split('>')
                users, boosts = [pair[-1]], self.ix.name(parts.rsplit(':', 1)[1], lang)
                who = own.get(pair[-1], '')
            elif kind == 'equip':
                users, boosts = row['name'].split(' + '), t('İki parçanın birlikte takılabilmesini', 'Wearing both pieces together')
            elif kind == 'resource':
                users, boosts = [e['to'] for e in (st['loop'] or {'edges': []})['edges'] if e['from'] == row['name']], row['name']
            elif kind == 'sustain':
                users, boosts = (spends, 'Mana') if parts.startswith('Mana') else ([], 'Life')
            elif kind in ('keystone', 'grant'):
                users = [name for name in by if name == row['name'] or row['name'].startswith(name + ' ') or row['by'] and by[name].get('by') in row['by'] and kind == 'grant' and not by[name].get('host')]
                boosts = ' '.join(self.ix.row(x, lang)[1] or x for x in self.stones[row['name']]['text'][:3]) if row['name'] in self.stones else t('Sana ek bir skill verir', 'It gives you an extra skill')
                who = own.get(users[0], '') if users else ''
            elif kind in ('guard', 'immune', 'law'):
                boosts = row['text']
            if kind == 'skill' and head:
                jobs = {r['key'] for r in next((x['roles'] for x in roles if x['name'] == head), [])}
                text = [x for x in self.words(by[head]['s']) if x]
                boosts = OWNERS[who][n] if who else self.ix.row(text[0], lang)[1] or text[0] if text else ''
                users = list(core) if 'enabler' in jobs and core else [head]
            if head and kind not in ('skill', 'grant'):
                need.append(head)
            if head and by[head].get('host'):
                need.append(by[head]['host'])
            if head and by[head].get('by'):
                need.append(by[head]['by'])
            measured = [name for name, keys in falls.items() if key in keys and name not in row['by']]
            need = list(dict.fromkeys(x for x in [*need, *measured] if x and x not in row['by'] or x == head and kind == 'support'))
            sole = [name for name in row['by'] if name in falls and key in falls[name]]
            gone = list(dict.fromkeys(snap[k]['name'] for name in sole for k in snap if k in falls[name] and k != key and not snap[k]['minor']))
            clause = CLAUSE.search(raw)
            out.append({**self.brief(row), 'owner': who, 'ownerName': OWNERS[who][n] if who else '', 'users': list(dict.fromkeys(users))[:8], 'when': clause.group(0).strip() if clause else '', 'steady': not clause and row['conf'] in ('text', 'rule'), 'boosts': boosts, 'needs': need[:6],
                        'lost': gone[:6], 'spare': len(row['by']) > 1 and not sole and all(name in falls for name in row['by']), 'measured': bool(sole) or bool(measured)})
        for r in out:                                                 # ölçülmeyen parçada (skill, keystone) kaybolacak olan, ona bağlı yazılan diğer satırlardır
            if not r['lost']:
                r['lost'] = list(dict.fromkeys(x['name'] for x in out if x is not r and x['name'] != r['name'] and (r['name'] in x['needs'] or r['name'] in x['by'])))[:6]
        return out

    # ---------- yasa ve bağışıklık ----------
    def laws(self, st):
        """[(veren, satır)]: build'deki keystone ve eşyaların mutlak kuralları ("Maximum Life is 1", "Immune to Chaos Damage")."""
        return self.d.laws(st['load'])

    def outlawed(self, line, aim, st):
        """Satır, build'in kendi kuralı yüzünden boşa mı gidiyor: (kuralı veren, kural) ya da None."""
        return self.d.outlawed(line, aim, st['laws'])

    # ---------- öğretici cevaplar ----------
    @staticmethod
    def weight(row):
        """Satırların anlatım sırası: skill seviyesi, hasar, vuruş biçimi, gerisi. Bir güç ölçüsü değildir."""
        text = row['line'][0]
        return 0 if 'to Level' in text else 1 if re.search(r'[Dd]amage', text) else 2 if re.search(r'Speed|Critical|Projectile|Area', text) else 3

    def teach(self, st, items, source, roles, snap, lang):
        """Önemli her parça için altı cevap; hepsi bu build'in kendi bulgusundan. [{name, kind, key, why, swap, must, with, invest, waste}]."""
        n, out = 1 if lang == 'en' else 0, []
        t = lambda tr, en: en if n else tr
        core = {'equip', 'keystone', 'grant', 'scale', 'convert', 'trigger', 'immune', 'law', 'skill', 'resource'}
        every = [(i['name'], l) for i in items for l in i['lines']]
        idle = [(name, l) for name, l in every if l['state'] == 'idle']
        say = lambda pairs: [{'by': name, 'line': l['line'], 'why': l['why']} for name, l in pairs]
        for i in items:
            if i['classes'][0] not in ('enabler', 'scaling', 'trigger', 'defence', 'resource'):
                continue
            must = [m['name'] for m in i['lost'] if m['kind'] in core]
            live = [l for l in i['lines'] if l['state'] in ('works', 'conditional') and l['aim'] not in ('find', 'grant') and re.search(r'\d', l['line'][0])]
            helped = [r['name'] for r in source['candidates'] if any(l['aim'] == 'minion' for l in live) and r['owner'] == 'minion' or any(l['aim'] in linerules.DAMAGING for l in live) and r['owner'] not in ('minion', '')]
            out.append({'name': i['name'], 'kind': 'item', 'key': i['key'], 'why': i['role'], 'swap': i['replace'], 'must': list(dict.fromkeys(must))[:5], 'with': list(dict.fromkeys([*i['supports'], *i['needs'], *helped]))[:6],
                        'invest': say([(i['name'], l) for l in sorted(live, key=self.weight)][:4]), 'waste': say([(i['name'], l) for l in i['lines'] if l['state'] == 'idle'][:3])})
        for row in [r for r in source['candidates'] if r['close']][:3]:
            p = next(p for p in st['picks'] + st['given'] if p['s']['name'] == row['name'])
            army = row['owner'] == 'minion'
            kinds = self.d.damage(p['s'], st['load'], st['char'])['types'] if p['s']['type'] in ('Attack', 'Spell') else []
            fits = [(name, l) for name, l in every if l['state'] == 'works' and (l['aim'] == 'minion') == army and (army or l['aim'] in linerules.DAMAGING)]
            fits = sorted([x for x in fits if re.search(r'\d', x[1]['line'][0])], key=lambda x: self.weight(x[1]))
            role = next(r for r in roles if r['name'] == row['name'])
            out.append({'name': row['name'], 'kind': 'skill', 'key': row['gem'], 'why': ' '.join(row['reasons'][:3]),
                        'swap': t('Yerine başka bir minion skill\'i konabilir: minion satırların ona da işler. Taşıdığı support\'ların ona uyması gerekir.', 'Another minion skill can take its place: your minion lines work on it too. Its supports have to fit the new one.') if army
                        else t(f'Yerine gelen skill de {", ".join(kinds)} vurmalı ve {p["s"]["type"]} olmalı; yoksa hasar satırların boşa gider.', f'A replacement should also be {p["s"]["type"]} and deal {", ".join(kinds)}; otherwise your damage lines are wasted.'),
                        'must': [x for x in [p.get('by'), row['host']] if x], 'with': list(dict.fromkeys(b for m in snap.values() if m['kind'] in ('link', 'trigger') and row['name'] in m['by'] for b in m['by'] if b != row['name']))[:5] + [r['name'] for r in roles if r is not role and any(x['key'] == 'enabler' for x in r['roles'])][:3],
                        'invest': say(fits[:5]), 'waste': say([(name, l) for name, l in idle if l['aim'] in linerules.DAMAGING | {'minion', 'totem'}][:4])})
        for name in dict.fromkeys(m['name'] for m in snap.values() if m['kind'] == 'keystone'):
            text = self.stones[name]['text']
            broke = [m['name'] for k, m in snap.items() if m['kind'] in ('law', 'immune', 'equip') and name in m['by']]
            out.append({'name': name, 'kind': 'keystone', 'key': name, 'why': ' '.join(self.ix.row(x, lang)[1] or x for x in text[:3]), 'swap': t('Bir keystone\'un kuralını yalnız aynı keystone\'u veren bir eşya karşılar.', 'Only an item that grants the same keystone replaces its rule.'), 'must': broke[:5],
                        'with': list(dict.fromkeys(b for m in snap.values() if name in m['by'] for b in m['by'] if b != name))[:5], 'invest': [], 'waste': say([(who, l) for who, l in idle if l.get('law') == name][:5])})
        return out[:14]
