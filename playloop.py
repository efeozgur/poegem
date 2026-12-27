"""Build keşfi: oynanış döngüsü (kaynağı kim üretiyor, kim harcıyor) ve build'in tamlık denetimi.

Bir skill Glory, charge ya da Freeze istiyorsa "bunu kim üretiyor?" sorusu cevaplanmadan build tamam sayılmaz. Kendiliğinden oluşan durumlar
(Cold Hit -> Chill gibi) mechrules.INNATE'ten, sayılar oyun metninden gelir. Her bağ kaynağını ve güvenini taşır.
"""
import re

import conditions
import linerules
import mechanics
import mechrules as rules
import relevance

VERDICTS = ('incompatible', 'experimental', 'missing', 'conditional', 'meets')      # ağırdan hafife
AMOUNT = re.compile(r'Requires (\d+) Glory')


def cost(gem):
    """Skill'in 20. seviyedeki Mana bedeli: (sayı, 'use' | 'second') ya da None (veride yok)."""
    for effect in gem['effects']:
        info = (effect.get('info') or {})
        row = info.get('20') or (info[max(info, key=int)] if info else {})
        if row.get('costMana'):
            return row['costMana'], 'use'
        if row.get('costManaPerMinute'):
            return round(row['costManaPerMinute'] / 60, 1), 'second'
    return None


# Mana ya da Life bedelini değiştiren satırlar. Kapsamı yazan satır ("of Attacks") yalnız o türe uygulanır; koşullu ya da aralıklı satır uygulanmaz, "hesaba katılmadı" diye söylenir.
_COSTS = re.compile(r'\bCosts?\b|to Level of (?:all|Supported)\b')
_NOT_COST = re.compile(r'^Grants Skill|per (?:# |\d+ )?Life Cost|equal to \S+ of their Life Cost|^Take \S+ of Mana Costs|Reservation|paid by you|Runic Ward|cost no Mana Flask|Upfront', re.I)
_EFF = re.compile(r'^(?:Supported Skills have )?(\d+)% (increased|reduced) (?:Mana )?Cost Efficiency(?: of (Attacks|Spells|Curses|Marks|Channelling Skills))?$')
_MORE = re.compile(r'^(?:Supported Skills have )?(\d+)% (increased|reduced|more|less) (?:Mana )?Cost(?: of Skills)?$')
_TO_LIFE = re.compile(r'^(?:(\d+)% of )?(?:Supported Skills have )?(Skill|Spell|)\s?Mana Costs? Converted to Life Costs?$')


def reach(edges):
    """{ad: {ulaştığı adlar}}: bağların geçişli kapanışı. "Önce şu, sonra bu" yalnız burada varsa söylenir."""
    to, out = {}, {}
    for e in edges:
        to.setdefault(e['from'], set()).add(e['to'])
    for name in to:
        seen, queue = set(), [name]
        while queue:
            for x in to.get(queue.pop(), ()):
                if x not in seen:
                    seen.add(x)
                    queue.append(x)
        out[name] = seen
    return out


class Loop:
    def __init__(self, discovery):
        self.d, self.ix = discovery, discovery.ix

    def own(self, load):
        """[(eşya, satır)]: seni etkileyen satırlar. "Allies in your Presence ..." sana işlemez, dayanıklılık sayılmaz."""
        return [(i['name'], line) for i, line in self.d.gear.rows(load, ('main', 'off')) if not line.startswith('Allies') and not (i['slot'] == 'amulet' and self.d.handed(load))]

    def sustain(self, load, pool, types, lang):
        """Kaynağı ('Mana' | 'Life') neler geri veriyor; harita ve tek boss ayrı: {'state', 'text', 'fights', 'sources'}. Miktar hesaplanmaz, hiçbiri 'ok' olmaz."""
        en = lang == 'en'
        t = lambda tr, english: english if en else tr
        sources, waste, dead, laws = [], [], [], self.d.laws(load)
        gone = next(((name, law) for name, law in laws if re.search(rf'^You have no {pool}$|^Maximum {pool} is 1$', law)), None)
        if gone:                                                 # havuz kuralla yok: "yenileyen satır yok" eksik değildir, ama Mana bedelini kimin ödediği söylenmeli
            swap = next((name for name, line in self.own(load) if (turn := linerules.converts(line)) and turn['kind'] == 'cost' and turn['from'] == pool.lower() and '%' not in line), '')
            other = linerules.converts(next((line for _, line in self.own(load) if (turn := linerules.converts(line)) and turn['kind'] == 'cost' and turn['from'] == pool.lower() and '%' not in line), '')) or {'to': ''}
            text = t(f'{gone[0]} yüzünden {pool} havuzun yok ya da sabit ("{gone[1]}"); doldurulacak bir şey yok.', f'{gone[0]} removes or fixes your {pool} pool ("{gone[1]}"); there is nothing to refill.')
            if pool == 'Mana':
                text += t(f' Skill bedellerini {other["to"].title()} öder ({swap}); onu yenileyebilmen gerekir.', f' {other["to"].title()} pays the skill costs ({swap}); you need a way to recover it.') if swap else \
                    t(' Mana bedeli olan skill\'ler kullanılamaz.', ' Skills with a Mana cost cannot be used.')
            state = 'conditional' if pool != 'Mana' or swap else 'missing'
            return {'state': state, 'text': text, 'more': '', 'fights': [{'key': k, 'name': name, 'state': state, 'text': text} for k, name in (('map', t('Harita', 'Maps')), ('boss', t('Tek boss', 'Lone boss')))], 'sources': []}
        for name, line in [*self.own(load), *load.get('sockets', [])]:
            kind = linerules.sustain(line, pool)
            law = kind and kind != 'cost' and next((row for row in laws if linerules.stops(row[1], line)), None)
            if law:
                dead.append((name, law))
                continue
            if not kind or any(row['line'][0] == line and row['line'][2] == name for row in sources):
                continue
            only = re.search(r'(Physical|Fire|Cold|Lightning|Chaos) (?:Attack )?Damage as', line)
            if kind == 'leech' and only and types and only.group(1) not in types:
                waste.append((name, only.group(1)))
                continue
            row = linerules.SOURCES[kind]
            sources.append({'kind': kind, 'name': row[1 if en else 0], 'by': name, 'map': row[2], 'boss': row[3], 'say': row[5 if en else 4], 'line': self.ix.row(line, lang, name)})
        gives, fights = [row for row in sources if row['kind'] != 'cost'], []
        for key, label in (('map', t('Harita', 'Maps')), ('boss', t('Tek boss', 'Lone boss'))):
            work, maybe = [r for r in gives if r[key] == 'yes'], [r for r in gives if r[key] == 'some']
            say = lambda rows: ', '.join(dict.fromkeys(f'{r["by"]} ({r["name"]})' for r in rows))
            idle = [r for r in gives if r[key] == 'no']
            text = say(work) + '.' if work else t(f'Yalnız koşula bağlı: {say(maybe)}.', f'Only under a condition: {say(maybe)}.') if maybe else \
                t(f'{say(idle)} burada işlemez; başka kaynak yok.', f'{say(idle)} does nothing here and there is no other source.') if idle else t('Yenileyen satır yok.', 'No line restores it.')
            fights.append({'key': key, 'name': label, 'state': 'conditional' if work or maybe else 'missing', 'text': text})
        less = [r for r in sources if r['kind'] == 'cost']
        text = t('Girdiğin parçalarda yenileyen satır yok; doğal yenilenme ve flask\'a kalırsın.', 'Nothing you entered restores it, so you rely on natural regeneration and your flask.') if not gives else ' '.join(f'{f["name"]}: {f["text"]}' for f in fights)
        head = len(text)
        if waste:
            text += t(f' {waste[0][0]} yalnız {waste[0][1]} hasardan emer, sen {waste[0][1]} vurmuyorsun.', f' {waste[0][0]} leeches from {waste[0][1]} damage only and you do not deal any.')
        if dead:
            text += t(f' {", ".join(dict.fromkeys(name for name, _ in dead))} satırları {dead[0][1][0]} yüzünden durur: "{dead[0][1][1]}".', f' Lines of {", ".join(dict.fromkeys(name for name, _ in dead))} stop because of {dead[0][1][0]}: "{dead[0][1][1]}".')
        if less:
            text += t(f' Bedeli azaltan: {", ".join(dict.fromkeys(r["by"] for r in less))}.', f' Lowers the cost: {", ".join(dict.fromkeys(r["by"] for r in less))}.')
        return {'state': 'missing' if any(f['state'] == 'missing' for f in fights) else 'conditional', 'text': text, 'more': text[head:].strip(), 'fights': fights, 'sources': sources}

    # --- ihtiyaç ve üretici ---
    def wants(self, s):
        """[{event, line, strict, feeders}]: skill'in istediği kaynaklar. strict: yoksa hiç kullanılamaz; feeders: Glory'yi dolduran olaylar."""
        out, must = {}, conditions.must(s)
        for f in s['facts']:
            if f['rel'] not in ('consumes', 'requires') or f['event'] not in rules.RESOURCES or f['conf'] == 'possible':
                continue
            either = next((events for events in must if f['event'] in events), ()) if conditions.needed(f) else ()
            strict = bool(either)
            row = out.setdefault(f['event'], {'event': f['event'], 'line': f['line'], 'strict': strict, 'role': f['role'], 'either': either, 'feeders': []})
            if strict and not row['strict']:
                row.update(line=f['line'], strict=True, role=f['role'], either=either)
        if 'glory' in out:
            out['glory']['feeders'] = [f for f in s['facts'] if f['rel'] == 'fills' and f['event'] in rules.RESOURCES]
        return list(out.values())

    def makes(self, s, event, load, char, lang):
        """Skill bu durumu yaratıyor mu: {conf, line, why, how} ya da None. Açık metin, yoksa son Hit hasar türünün kendiliğinden yaptığı."""
        fact = next((f for f in s['facts'] if f['event'] == event and f['rel'] == 'produces' and f['conf'] in ('text', 'data')), None)
        if fact:
            sure = fact['conf'] == 'text' and not re.search(r'chance', fact['line'])
            return {'conf': fact['conf'], 'how': 'text', 'sure': sure or self.strong(s, event), 'line': self.ix.row(fact['line'], lang, s['name']), 'why': ('Bunu yarattığı kendi metninde yazıyor.', 'Its own text says it creates this.')[lang == 'en']}
        row = rules.INNATE.get(event)
        if row and row[1] != 'source' and s['type'] in ('Attack', 'Spell') and set(row[0]) & set(self.d.damage(s, load, char)['struck']):      # yalnız gerçek Hit yapan bileşenler
            if any(f['event'] == event and f['rel'] == 'prevents' for f in s['facts']) or event in linerules.AILMENTS and not any(e['event'] == event and e['ok'] for e in self.d.damage(s, load, char)['effects']):
                return None
            best = next((line for line in s['text'] if event in rules.STRONG and rules.STRONG[event].search(line)), '')
            why = row[4 if lang == 'en' else 3]
            if event == 'freeze' and not best:              # Cold vurmak ile güvenle dondurmak ayrı şeyler
                why += (' Skill\'in Freeze\'i güçlendiren bir satırı yok.', ' The skill has no line that raises Freeze.')[lang == 'en']
            return {'conf': 'rule', 'how': row[1], 'sure': bool(best), 'line': self.ix.row(best, lang, s['name']) if best else ['', '', ''], 'why': why, 'term': row[2]}
        return None

    @staticmethod
    def strong(s, event):
        return event in rules.STRONG and any(rules.STRONG[event].search(line) for line in s['text'])

    def fillers(self, event, load, char, skills, lang, skip=(), limit=4):
        """Bu durumu yaratabilen, kendisi kaynak beklemeyen, bu kuşanımla kullanılabilen skill'ler (silahı kullananlar önde)."""
        rows = []
        for s, status, cat in skills:
            if status != 'yes' or s['id'] in skip or not s['tier'] or s['use'] != 'used' or cat in ('conditional', 'curse', 'buff', 'spirit', 'movement') or any(w['strict'] for w in self.wants(s)):
                continue
            made = self.makes(s, event, load, char, lang)
            if made:
                rows.append(((not self.d.uses_weapon(s), bool(s['cooldown']), not made['sure'], made['how'] != 'text', s['type'] != 'Attack', s['name']), s, made))
        rows.sort(key=lambda row: row[0])
        return [(s, made) for _, s, made in rows[:limit]]

    # --- döngü ---
    def plan(self, load, char, chosen, skills, lang, also=()):
        """{'steps', 'edges', 'answers', 'missing', 'fillers', 'state'}: seçilen skill ile silahın verdiği kaynak isteyen skill'in döngüsü.
        also: kullanıcının seçtiği diğer skill'ler (Build Atölyesi): önce onlar kullanılır, yoksa öneri yapılır."""
        en, sources = lang == 'en', self.ix.sources
        t = lambda tr, english: english if en else tr
        granted = [s for s, status, cat in skills if cat == 'granted' and any(w['strict'] for w in self.wants(s))]
        needy = [w for w in self.wants(chosen) if w['strict']]
        granted = [s for s in also if any(w['strict'] for w in self.wants(s))] + granted
        burst = chosen if needy else next((s for s in granted if s['id'] != chosen['id']), None)
        helpers = [s for s in also if not any(w['strict'] for w in self.wants(s)) and s['type'] in ('Attack', 'Spell') and s['use'] == 'used']      # kendiliğinden tetiklenen skill tekrar edilen saldırı değildir
        steps, edges, answers, missing, tips = [], [], [], [], []
        main, suggested = (chosen if not needy else None), False

        def edge(a, b, rel, why, conf, line=None, when=(), clash=''):
            edges.append({'from': a, 'to': b, 'rel': rel, 'why': why, 'conf': conf, 'line': line, 'when': list(when), 'clash': clash})

        want = next((w for w in self.wants(burst) if w['strict']), None) if burst else None
        feeders = list(dict.fromkeys(f['event'] for f in want['feeders'])) if want else []
        targets = feeders or (list(want['either']) if want else [])
        # Saldırı olmayan kaynaklar: sürekli açık skill (vuruşlarında charge veren) ve takılı eşya ya da pasif. Bunlar varken "üreten yok" denmez.
        aids = {event: s for event in reversed(targets if not feeders else []) for s in reversed(also) if s['use'] in ('persistent', 'buff', 'triggered') and s['id'] != burst['id'] and any(f['rel'] == 'produces' and f['event'] == event and f['conf'] == 'text' for f in s['facts'])}
        worn = [(i['name'], f['line']) for i in self.d.worn(load) if i.get('source') in sources for f in sources[i['source']]['facts'] if want and not feeders and f['rel'] == 'produces' and f['event'] in targets and f['conf'] == 'text' and f['owner'] == 'player']
        if want and not main and not aids and not worn:                       # seçilen skill kaynağı kendisi bekliyor: onu dolduracak bir saldırı şart
            main = next((s for s in helpers for event in targets if self.makes(s, event, load, char, lang)), None)
            for event in targets if not main else ():
                tips = tips or self.fillers(event, load, char, skills, lang, skip={burst['id']})
            if tips:
                main, suggested = tips[0][0], True
        made = {event: self.makes(main, event, load, char, lang) for event in targets} if main else {}
        made, who = {event: row for event, row in made.items() if row}, {}
        for event in targets if main else ():
            other = next((s for s in helpers if event not in made and s['id'] != main['id'] and self.makes(s, event, load, char, lang)), None)
            if other:
                made[event], who[event] = self.makes(other, event, load, char, lang), other
        for event, s in aids.items():
            if event not in made:
                made[event], who[event] = self.makes(s, event, load, char, lang), s
        made = {event: row for event, row in made.items() if row}
        if want and main and not made and not worn:
            for event in targets:
                tips = tips or self.fillers(event, load, char, skills, lang, skip={burst['id'], main['id']})
        name = lambda event: self.ix.name(event, lang)
        if main:
            scale = [row for row in self.d.scaling(load) if self.d.uses_weapon(main)]
            for source, line, kind, pool in scale[:1]:
                added = t(f'Ek {kind or "hasar"} hasarı' if kind else 'Ek hasar', f'Added {kind} damage' if kind else 'Added damage')
                edge(t(f'Maksimum {pool}', f'Maximum {pool}'), added, 'scales', t(f'Silahın kendi satırı: {pool} büyüdükçe vuruşa eklenen hasar büyür.', f'The weapon\'s own line: the more {pool}, the more damage is added to the hit.'), 'text', self.ix.row(line, lang, source))
                edge(added, main['name'], 'scales', t('Skill silahla vuran bir Attack; satır yalnız bu silahın Attack\'larına işler.', 'The skill is an Attack made with this weapon; the line only works on those.'), 'text', self.ix.row(line, lang, source))
            steps.append({'role': 'main', 'id': main['id'], 'name': main['name'], 'suggested': suggested, 'text': t('Kendiliğinden çalışır; sen basmazsın.', 'Runs by itself; you do not press it.') if main.get('use') == 'triggered' else
                          t('Minion\'ların kendileri vurur; sen onları ayakta tutar ve güçlendirirsin.', 'Your minions hit by themselves; you keep them up and strengthen them.') if main.get('use') == 'persistent' and 'Minion' in [main.get('type'), *main.get('tags', ())] else
                          t('Kaynak beklemeden tekrar tekrar kullandığın saldırı.', 'The attack you repeat without waiting for a resource.')})
        for other in {s['id']: s for s in who.values()}.values():
            steps.append({'role': 'main', 'id': other['id'], 'name': other['name'], 'text': t('Kaynağı doldurmaya yardım eder.', 'It helps to fill the resource.')})
        for event, row in made.items():
            steps.append({'role': 'state', 'event': event, 'name': name(event), 'conf': row['conf'], 'sure': row['sure'],
                          'text': t('Metni bunu güçlendiriyor; yine de her vuruşta garanti değil.', 'Its text makes this stronger; still not guaranteed on every hit.') if row['sure'] else t('Olabilir ama garanti değil: skill\'in bunu güçlendiren satırı yok.', 'Possible, not guaranteed: no line of the skill raises it.')})
            edge(who.get(event, main)['name'], name(event), 'produces', row['why'], row['conf'], row['line'] if row['line'][0] else None,
                 [t('birikerek dolar', 'builds up over hits')] if row['how'] == 'buildup' else [t('şansla', 'by chance')] if row['how'] == 'chance' else [])
        if want and want['event'] == 'glory':
            self.glory(load, char, burst, want, made, main, steps, edge, answers, lang)
        elif want:
            steps.append({'role': 'resource', 'event': want['event'], 'name': name(want['event']), 'text': (self.ix.row(want['line'], lang)[1] or want['line'])})
            if made:
                edge(name(want['event']), burst['name'], 'consumes', t('Metni bu kaynağı harcamadan çalışmıyor.', 'Its text spends this resource to work.'), 'text', self.ix.row(want['line'], lang, burst['name']))
        if want:
            passive = [(i['name'], line) for i, line in self.d.gear.rows(load, ('main', 'off')) if want['event'] == 'glory' and re.search(r'generates? .*Glory (?:every|per)', line)] + worn
            if not made and not passive:
                wanted = ' / '.join(name(e) for e in targets)
                missing.append({'event': want['event'], 'text': t(f'{burst["name"]} için {name(want["event"])} gerekiyor' + (f'; onu {wanted} doldurur' if feeders else '') + ', ama seçimde bunu üreten yok.',
                                                              f'{burst["name"]} needs {name(want["event"])}' + (f', filled by {wanted}' if feeders else '') + ', and nothing in your choice makes it.'), 'line': self.ix.row(want['line'], lang, burst['name'])})
            steps.append({'role': 'burst', 'id': burst['id'], 'name': burst['name'], 'text': t('Kaynak dolunca kullan, sonra ana saldırıya dön.', 'Use it when the resource is full, then go back to the main attack.')})
        # zorunlu olmayan ama güçlendiren kaynaklar
        for need in self.wants(chosen):
            if need['strict'] or need['event'] in made or len(steps) > 6:
                continue
            row = self.makes(chosen, need['event'], load, char, lang)
            who = [] if row else self.fillers(need['event'], load, char, skills, lang, skip={chosen['id']}, limit=3)
            text = (t(f'{name(need["event"])}: skill bunu kendisi yaratabilir. ', f'{name(need["event"])}: the skill can create this itself. ') + row['why']) if row else \
                t(f'{name(need["event"])} olunca ek bir şey yapar. Bunu yaratabilenler: {", ".join(s["name"] for s, _ in who)}.', f'It does more with {name(need["event"])}. These can create it: {", ".join(s["name"] for s, _ in who)}.') if who else \
                t(f'{name(need["event"])} ile ek bir şey yapar, ama bu kuşanımla onu açıkça yaratan bir skill bulamadık. O kısım boşta kalır.', f'It does more with {name(need["event"])}, but we found no skill for this gear that clearly creates it. That part goes unused.')
            if need['role'] == 'bypass':
                perk = next((p for p in conditions.perks(self.ix, [chosen['id'], *(s['id'] for s in also)], lang) if p['id'] == chosen['id'] and p['event'] == need['event']), None)
                if perk:
                    answers.append({'q': t('Cooldown\'ı atlatabilir misin?', 'Can you skip the cooldown?'), 'a': perk['text'], 'state': 'ok', 'line': perk['line'], 'bypass': True})
                continue
            answers.append({'q': t(f'{name(need["event"])} nereden geliyor?', f'Where does {name(need["event"])} come from?'), 'a': text, 'state': 'ok' if row and row['conf'] != 'rule' else 'conditional' if row or who else 'missing', 'line': self.ix.row(need['line'], lang, chosen['name'])})
        answers += self.mana(load, char, main or chosen, lang)
        return {'steps': steps, 'chain': self.chain(steps, edges, missing, lang), 'edges': edges, 'answers': answers, 'missing': missing, 'main': main and main['id'], 'burst': burst and burst['id'], 'suggested': suggested,
                'fillers': [{'id': s['id'], 'name': s['name'], 'why': row['why']} for s, row in tips], 'state': 'missing' if missing else 'conditional' if want or any(a['state'] != 'ok' for a in answers) else 'meets'}

    @staticmethod
    def chain(steps, edges, missing, lang):
        """Döngünün gösterilecek halkaları; sıra adımların yazılışından değil BAĞLARDAN (edges) okunur, mekanik grafiği de aynı bağları çizer.
        Aynı şeyi besleyen durumlar (Freeze, Chill -> Glory) tek halkadır: any = biri yeter. joined: önceki halkaya gerçekten bağlı."""
        t = lambda tr, en: en if lang == 'en' else tr
        node = lambda s: 'Glory' if s.get('event') == 'glory' else s['name']
        reached, out = reach(edges), []
        resource = {node(s) for s in steps if s['role'] == 'resource'}
        for s in steps:
            if s['role'] == 'state' and node(s) in resource:             # beklenen kaynağın kendisi: iki kez yazılmaz
                continue
            goes, last = {e['to'] for e in edges if e['from'] == node(s)}, out[-1] if out else None
            if last and last['role'] == s['role'] and s['role'] in ('main', 'state') and goes and last['goes'] and node(s) not in reached.get(last['nodes'][-1], ()) and (s['role'] == 'main' or goes & last['goes']):
                last['nodes'].append(node(s))
                last['goes'] |= goes
                last['rows'].append(s)
            else:
                out.append({'role': s['role'], 'nodes': [node(s)], 'goes': goes, 'rows': [s]})
        lacks = {m['event'] for m in missing}
        for i, stage in enumerate(out):
            rows, before = stage.pop('rows'), out[i - 1] if i else None
            texts = list(dict.fromkeys(s['text'] for s in rows))
            many, stage['goes'] = len(rows) > 1, sorted(stage['goes'])
            stage.update(name=t(' ya da ', ' or ').join(s['name'] for s in rows), names=[s['name'] for s in rows], any=many, ids=[s['id'] for s in rows if s.get('id')], sure=all(s.get('sure', True) for s in rows), suggested=any(s.get('suggested') for s in rows),
                         text=(t('Biri yeter; hepsi gerekmez. ', 'One of them is enough; you do not need all. ') if many else '') + (texts[0] if len(texts) == 1 else ' '.join(f'{s["name"]}: {s["text"]}' for s in rows)),
                         joined=bool(before) and (any(b in reached.get(a, ()) for a in before['nodes'] for b in stage['nodes']) or stage['role'] == 'burst' and before['role'] == 'resource' and bool(lacks)))
        return out

    def glory(self, load, char, burst, want, made, main, steps, edge, answers, lang):
        en, n = lang == 'en', 3 if lang == 'en' else 2
        t = lambda tr, english: english if en else tr
        name = lambda event: self.ix.name(event, lang)
        amount = int((AMOUNT.search(want['line']) or [0, 0])[1])
        row, text = self.ix.row(want['line'], lang, burst['name']), rules.TERMS
        steps.append({'role': 'resource', 'event': 'glory', 'name': f'{amount} Glory' if amount else 'Glory', 'text': text['glory'][n]})
        for feeder in want['feeders']:
            if feeder['event'] in made:
                edge(name(feeder['event']), 'Glory', 'fills', text['glory'][n], 'text', self.ix.row(feeder['line'], lang, burst['name']),
                     [t(f'{name(feeder["event"])} gerçekten oluşursa', f'only if {name(feeder["event"])} really happens')])
        if made:
            edge('Glory', burst['name'], 'consumes', t(f'Kullanmak için {amount} Glory dolmalı.', f'You need {amount} Glory to use it.'), 'text', row, [f'{amount} Glory'] if amount else [])
        feeders = ' / '.join(dict.fromkeys(name(f['event']) for f in want['feeders'])) or t('metninde yazmıyor', 'not in its text')
        line = self.ix.row(want['feeders'][0]['line'], lang, burst['name']) if want['feeders'] else row
        answers.append({'q': t('Glory nasıl doluyor?', 'How does Glory fill?'), 'a': f'{feeders}. {text["glory"][n]} {text["glory_decay"][n]}', 'state': 'conditional' if want['feeders'] else 'unknown', 'line': line})
        answers.append({'q': t('Dolana kadar ne kullanacağım?', 'What do I use until it is full?'), 'state': 'conditional' if made else 'missing',
                        'a': f'{main["name"]}: ' + ' '.join(r['why'] for r in made.values()) + t(' Bunlar oluşmadıkça Glory dolmaz; hızını hesaplamadık.', ' Without them Glory does not fill; we did not calculate how fast.') if made else t('Bu seçimde Glory dolduran bir skill yok.', 'Nothing in this choice fills Glory.'), 'line': None})
        answers.append({'q': t(f'{burst["name"]} ne zaman kullanılır?', f'When can I use {burst["name"]}?'), 'a': t(f'{amount} Glory olunca. ', f'At {amount} Glory. ') + text['glory_active'][n], 'state': 'ok', 'line': row})
        boss = (t('Kurala göre çalışır: ', 'By the rules it works: ') + text['power'][n] + ' ' + (t(f'Yani Unique\'te bir {feeders} eylemi {amount} Glory\'yi doldurabilir. Ama eşiği yüksek düşmanda Freeze birikimi yavaştır, küçük Chill hiç sayılmaz. Oyunda doğrulanmadı.', f'So one {feeders} on a Unique can fill {amount} Glory. But Freeze builds up slowly on enemies with a high threshold, and small Chills are ignored. Not tested in game.') if amount <= 20 else
                t(f'Yani {amount} Glory için birkaç kez gerekir. Oyunda doğrulanmadı.', f'So {amount} Glory takes several of them. Not tested in game.')))
        if any('less Glory from Unique' in line for line in burst['text']):
            boss += t(' Metni Unique\'lerden daha az Glory verdiğini söylüyor.', ' Its text gives less Glory from Uniques.')
        answers.append({'q': t('Boss\'a karşı işliyor mu?', 'Does it work against a boss?'), 'a': boss, 'state': 'conditional' if made else 'missing', 'line': None})

    # --- skill'in bedeli ---
    def price(self, pick, load, extra=(), without=''):
        """Skill'in şu anki bedeli ya da None (bedeli yok / verimizde yok).
        {state: 'calc' hesaplandı | 'about' tahmin (sayılamayan satır var) | 'unknown' (gem seviyesi bilinmiyor), value, per: 'use' | 'second', unit: 'Mana' | 'Life' | 'both', level, base, by: [(kim, ne)], open: [(kim, satır)]}.
        Gem seviyesi yazılmadan sayı verilmez: bütün seviyelerin aralığı şu anki bedel değildir. extra: henüz alınmamış bir kuralın satırları (deneme)."""
        s, gem = pick['s'], self.d.gems[pick['s']['gem']]
        effect = next((e for e in gem['effects'] if any(r.get('costMana') or r.get('costManaPerMinute') for r in (e.get('info') or {}).values())), None)
        if not effect or s.get('host'):
            return None
        plugs = [i for i in pick.get('supports', ()) if i in s['supports'] and i in self.d.gems]
        supported = [(self.d.gems[i]['name'], line) for i in plugs for line in relevance.lines(self.d.gems[i])]
        lines, by, open_, mult, inc, eff, life, unit = [*dict.fromkeys(x for x in self.d.lines(load) if x[0] != without), *extra], [], [], 1.0, 0, 0, 0, 'Mana'
        both = False
        for i in plugs:
            info = self.d.gems[i]['effects'][0].get('info') or {}
            row = info.get(str(pick.get('levels', {}).get(i) or 1)) or next(iter(info.values()), {})
            if row.get('manaMultiplier'):
                mult *= 1 + row['manaMultiplier'] / 100
                by.append((self.d.gems[i]['name'], f'×{1 + row["manaMultiplier"] / 100:g}'))
        for name, line in [*lines, *supported]:
            if not _COSTS.search(line) or _NOT_COST.search(line) or line.startswith('Cost') and name == s['name']:
                continue
            hit = _EFF.match(line)
            if hit:
                kind = hit.group(3)
                if kind and not {'Attacks': s['type'] == 'Attack', 'Spells': s['type'] == 'Spell', 'Curses': 'Curse' in s['tags'], 'Marks': 'Mark' in s['tags'], 'Channelling Skills': 'Channelling' in s['tags']}[kind]:
                    continue
                eff += int(hit.group(1)) * (1 if hit.group(2) == 'increased' else -1)
                by.append((name, line))
                continue
            hit = _MORE.match(line)
            if hit:
                part = int(hit.group(1)) / 100 * (1 if hit.group(2) in ('increased', 'more') else -1)
                if hit.group(2) in ('more', 'less'):
                    mult *= 1 + part
                else:
                    inc += part
                by.append((name, line))
                continue
            if line == 'Mana Costs are Doubled':
                mult *= 2
                by.append((name, '×2'))
                continue
            hit = _TO_LIFE.match(line)
            if hit and (hit.group(2) != 'Spell' or s['type'] == 'Spell'):
                life += int(hit.group(1) or 100)
                by.append((name, line))
                continue
            if hit:
                continue
            if line == 'Skills gain a Base Life Cost equal to Base Mana Cost':
                both = True
                by.append((name, line))
                continue
            if re.search(r'\b(?:Totems?|Minions?|Command)\b', line) or re.search(r'to Level of all', line) and not linerules.fits(line, s['type'], s):
                continue
            open_.append((name, line))
        unit = 'both' if both or 0 < life < 100 else 'Life' if life >= 100 else 'Mana'
        level = pick.get('level')
        row = (effect['info'].get(str(level)) or {}) if level else {}
        raw = row.get('costMana') or row.get('costManaPerMinute')
        out = {'state': 'unknown', 'value': None, 'per': 'use' if any(r.get('costMana') for r in effect['info'].values()) else 'second', 'unit': unit, 'level': level, 'base': None, 'by': by, 'open': open_[:6]}
        if not raw:
            return out
        base = raw if row.get('costMana') else raw / 60
        value = base * mult * (1 + inc) / max(0.01, 1 + eff / 100)
        return {**out, 'state': 'about' if open_ or eff or inc or unit == 'both' else 'calc', 'value': round(value) if out['per'] == 'use' else round(value, 1), 'base': base if out['per'] == 'use' else round(base, 1)}

    @staticmethod
    def price_say(name, price, lang):
        """Bedelin cümlesi: neye göre hesaplandığı ve neyin sayılmadığı."""
        t = lambda tr, en: en if lang == 'en' else tr
        unit = t('Mana ve Life', 'Mana and Life') if price['unit'] == 'both' else price['unit']
        if price['state'] == 'unknown':
            return t(f'{name} {unit} harcar; gem seviyesini yazmadığın için bedeli hesaplanamıyor.', f'{name} costs {unit}; its cost cannot be worked out because you did not enter the gem level.')
        steps = ', '.join(f'{who} {what}' if what[0] == '×' else f'{who} ("{what}")' for who, what in price['by'])
        per = t('her kullanımda' if price['per'] == 'use' else 'saniyede', 'per use' if price['per'] == 'use' else 'per second')
        text = t(f'{name} (gem seviyesi {price["level"]}) {per} {"yaklaşık " if price["state"] == "about" else ""}{price["value"]} {unit} ister: taban {price["base"]}' + (f', {steps}' if steps else ', maliyet çarpanı yok') + '.',
                 f'{name} (gem level {price["level"]}) costs {"about " if price["state"] == "about" else ""}{price["value"]} {unit} {per}: base {price["base"]}' + (f', {steps}' if steps else ', no cost multiplier') + '.')
        if price['open']:
            text += t(' Tahmindir; hesaba katamadığımız satırlar: ', ' This is an estimate; lines we could not count: ') + '; '.join(f'{who}: {line}' for who, line in price['open'][:3]) + '.'
        elif price['state'] == 'about':
            text += t(' Tahmindir: oyundaki yuvarlama küçük fark yaratabilir.', ' This is an estimate: rounding in the game may differ a little.')
        return text

    @staticmethod
    def price_uses(price, have, lang):
        """Havuz kaç kullanıma yeter; kesinleşmeyen bedelde sayı yok."""
        t = lambda tr, en: en if lang == 'en' else tr
        if price['state'] == 'unknown':
            return t('Gem seviyesi ve maliyet çarpanları kesinleşmediği için kullanım sayısı hesaplanamıyor.', 'The number of uses cannot be worked out because the gem level and the cost multipliers are not settled.')
        if not have or price['per'] != 'use' or price['unit'] == 'both' or not price['value']:
            return ''
        if have < price['value']:
            return t(f'Yazdığın {have} {price["unit"]} tek kullanıma yetmiyor' + (' görünüyor (tahmin).' if price['state'] == 'about' else '.'), f'The {have} {price["unit"]} you entered ' + ('does not seem to cover one use (estimate).' if price['state'] == 'about' else 'does not cover one use.'))
        return t(f'Yazdığın {have} {price["unit"]}, yenilenme sayılmadan yaklaşık {have // price["value"]} kullanıma yeter (tahmin).', f'The {have} {price["unit"]} you entered covers about {have // price["value"]} uses without recovery (estimate).')

    def mana(self, load, char, s, lang):
        en = lang == 'en'
        t = lambda tr, english: english if en else tr
        price, found = cost(self.d.gems[s['gem']]), self.sustain(load, 'Mana', self.d.damage(s, load, char)['types'], lang)
        if not price:
            return [{'q': t('Mana bedeli nasıl karşılanıyor?', 'How do I pay the Mana cost?'), 'a': t(f'{s["name"]} için verimizde Mana bedeli yok.', f'Our data has no Mana cost for {s["name"]}.'), 'state': 'unknown', 'line': None}]
        now = (load.get('prices') or {}).get(s['id']) or self.price({'s': s}, load)
        text = self.price_say(s['name'], now, lang) + ' ' if now else ''
        text += found['text']
        if found['sources']:
            text += t(' Kaynağın olması bedelin tamamen karşılandığı anlamına gelmez; miktarını hesaplamıyoruz.', ' Having a source does not mean the cost is fully covered; we do not calculate the amount.')
        if any('taken from Mana before Life' in line for _, line in self.d.lines(load)):
            text += t(' Aldığın hasar da aynı Mana\'yı yer; ama maksimum Mana düşmediği için ona bağlı ek hasar azalmaz.', ' Damage you take eats the same Mana, but maximum Mana does not drop, so damage based on it stays.')
        return [{'q': t('Mana bedeli nasıl karşılanıyor?', 'How do I pay the Mana cost?'), 'a': text, 'state': found['state'], 'line': found['sources'][0]['line'] if found['sources'] else None}]

    # --- tamlık ---
    def complete(self, load, char, chosen, skills, loop, equip, warnings, needs, lang):
        """Build'in eksikleri: {'verdict', 'rows': [{key, name, state, text}]}. Verisi olmayan alan 'unknown' kalır, tamam sayılmaz."""
        en, rows = lang == 'en', []
        t = lambda tr, english: english if en else tr
        add = lambda key, name, state, text: rows.append({'key': key, 'name': t(*name), 'state': state, 'text': text})
        lines = self.own(load)
        find = lambda pattern: next(((src, line) for src, line in lines if pattern.search(line)), None)
        shown = lambda hit: f'{hit[0]}: {self.ix.row(hit[1], lang)[1] or hit[1]}'
        main = self.ix.sources.get(loop['main'] or '')
        types = self.d.damage(chosen, load, char)['types']
        if not main:
            add('main', ('Ana hasar', 'Main damage'), 'missing', t(f'{chosen["name"]} kaynak dolmadan kullanılamaz; yanına tekrar edebileceğin bir saldırı gerekiyor.', f'{chosen["name"]} cannot be used before its resource is full; you need an attack you can repeat.'))
        elif not types and (chosen['type'] == 'Minion' or 'Minion' in chosen['tags']):
            add('main', ('Ana hasar', 'Main damage'), 'conditional', t(f'{chosen["name"]} bir minion skill\'i: hasarı sen değil minion\'ların verir.', f'{chosen["name"]} is a minion skill: your minions deal the damage, not you.'))
        elif not types:
            add('main', ('Ana hasar', 'Main damage'), 'missing', t('Seçilen skill hasar vermiyor.', 'The chosen skill deals no damage.'))
        else:
            add('main', ('Ana hasar', 'Main damage'), 'conditional' if loop['suggested'] or loop.get('assumed') else 'ok', t(f'{main["name"]} ({", ".join(types)}).', f'{main["name"]} ({", ".join(types)}).') + (t(' Bu bir öneri; sen seçmedin.', ' This is a suggestion; you did not pick it.') if loop['suggested'] else
                t(f' Bunu {loop["assumed"]} veriyor; ana saldırın olarak sen seçmedin. Yalnız onu görebildiğimiz için buna göre baktık.', f' {loop["assumed"]} grants it; you did not pick it as your main attack. We used it only because we see no other attack.') if loop.get('assumed') else ''))
        states_ = [step for step in loop['steps'] if step['role'] == 'state']
        if loop['burst'] and (states_ or loop['missing']):
            sure, made = any(step['sure'] for step in states_), ' / '.join(step['name'] for step in states_)
            giver = main['name'] if main else ', '.join(dict.fromkeys(e['from'] for e in loop['edges'] if e['rel'] == 'produces' and e['to'] in {step['name'] for step in states_}))
            add('feed', ('Kaynağı doldurma', 'Filling the resource'), 'missing' if loop['missing'] else 'conditional', loop['missing'][0]['text'] if loop['missing'] else
                t(f'{giver} {made} yaratabilir' + ('; metni bunu güçlendiriyor' if sure else ', ama bunu güçlendiren satırı yok') + '. Garanti sayma, oyunda dene.', f'{giver} can cause {made}' + ('; its text makes it stronger' if sure else ', but no line of its own raises it') + '. Do not count on it before testing.'))
        area = any(re.search(r'\bradius\b|\barea\b|Chain|Pierce|fissure', line, re.I) for line in chosen['text'])
        add('clear', ('Alan temizleme', 'Clearing packs'), 'conditional' if area else 'missing', t('Metni bir alana vurduğunu söylüyor; yeterli mi, oyunda görülür.', 'Its text hits an area; only the game shows whether that is enough.') if area else t('Skill\'in metninde alan etkisi yok.', 'Its text has no area effect.'))
        burst = self.ix.sources.get(loop['burst'] or '')
        kills = next((f for f in chosen['facts'] if f['event'] in ('kill', 'enemy_dies', 'corpse', 'killing_blow') and f['rel'] in mechanics.DRIVES), None)
        add('boss', ('Tek hedef', 'Single target'), 'missing' if loop['missing'] else 'conditional', t('Ölüm ya da ceset ister; tek başına duran boss\'ta o kısım çalışmaz.', 'It needs a death or a corpse; that part does nothing on a lone boss.') if kills else
            (t(f'{burst["name"]} kaynak dolunca kullanılan büyük vuruş; hasarını hesaplamadık.', f'{burst["name"]} is there as a burst; we did not calculate its damage.') if burst else t('Tekrarlanan bir vuruş var; hasarını hesaplamadık.', 'There is a repeatable hit; we did not calculate its damage.')))
        laws = self.d.laws(load)
        armour = [shown(row) for row in lines if linerules.role(row[1]) == 'guard' and not self.d.outlawed(row[1], linerules.purpose(row[1]), laws)]
        add('defence', ('Savunma', 'Defence'), 'conditional' if armour else 'missing', armour[0] if armour else t('Girdiğin eşyalarda savunma satırı yok.', 'Nothing you entered has a defensive line.'))
        for key, pool, name in (('life', 'Life', ('Life yenileme', 'Life recovery')), ('mana', 'Mana', ('Mana sürdürülebilirliği', 'Mana sustain'))):
            found = self.sustain(load, pool, types, lang)
            add(key, name, found['state'], found['text'])
            rows[-1].update(fights=found['fights'], sources=found['sources'], more=found['more'])
        spirit = [s for s in [chosen] if s['spirit']]
        add('spirit', ('Spirit', 'Spirit'), 'ok' if not spirit else 'unknown' if not char.get('spirit') else 'conditional', t('Seçtiklerin Spirit ayırmıyor.', 'Your picks reserve no Spirit.') if not spirit else t(f'{spirit[0]["name"]} {spirit[0]["spirit"]} Spirit ayırır.', f'{spirit[0]["name"]} reserves {spirit[0]["spirit"]} Spirit.'))
        worn = equip[0] if equip else {'needs': [], 'ok': True, 'state': 'meets'}
        short, open_ = [r for r in worn['needs'] if r['ok'] is False], [r for r in worn['needs'] if r['ok'] is None]
        text = ', '.join(f'{r["item"]}: {r["need"]} {r["attr"]}' for r in short or open_)
        add('attribute', ('Nitelik gereksinimleri', 'Attribute requirements'), 'missing' if short else 'unknown' if open_ or worn['state'] == 'conditional' else 'ok',
            text or (t('Silahın gereksinimi verimizde yok.', 'We have no requirement for this weapon.') if worn['state'] == 'conditional' else t('Bilinen gereksinimler karşılanıyor. Gem\'lerin gereksinimi ayrıca bakılmalı.', 'The known requirements are met. Check gem requirements separately.')))
        moves = [s['name'] for s, status, cat in skills if cat == 'movement' and status == 'yes' and s['weapon']] or [s['name'] for s, status, cat in skills if cat == 'movement' and status == 'yes']
        add('move', ('Hareket', 'Movement'), 'conditional' if moves else 'missing', t('Kullanabileceklerin: ', 'You could use: ') + ', '.join(moves[:3]) if moves else t('Bu kuşanımla kullanılan bir hareket skill\'i bulamadık.', 'We found no movement skill for this gear.'))
        worn_ids = [self.ix.sources[i['source']] for i in self.d.worn(load) if i['source'] in self.ix.sources]
        runs = any('sprinting' in c['any'] for s in worn_ids + [chosen] for f in s['facts'] for c in f['when'])
        stun = find(re.compile(r'Stun Threshold'))
        add('stun', ('Stun riski', 'Stun risk'), 'conditional' if runs or stun else 'unknown', rules.TERMS['sprint'][3 if en else 2] if runs else shown(stun) if stun else t('Eşiğini bilmiyoruz; yavaş ve şarjlı saldırılar kesilebilir.', 'We do not know your threshold; slow and charged attacks can be interrupted.'))
        locks = [w for w in warnings if w['code'] in ('hidden', 'locked', 'unreachable', 'ascendancy')]
        add('passive', ('Gereken Ascendancy / pasif', 'Required Ascendancy / passive'), 'missing' if any(w['level'] == 'block' for w in locks) else 'conditional' if locks else 'ok', ', '.join(dict.fromkeys(x for w in locks for x in w['names'])) if locks else t('Zorunlu bir pasif yok.', 'No passive is required.'))
        giver = self.d.grants(load).get(chosen['name']) or (burst and self.d.grants(load).get(burst['name']))
        add('item', ('Gereken özel eşya', 'Required item'), 'missing' if needs else 'conditional' if giver else 'ok', t('Biri şart: ', 'You need one of: ') + ', '.join(self.ix.sources[i]['name'] for i in needs) if needs else
            t(f'{giver} çıkarsa verdiği skill de gider.', f'Without {giver} its granted skill is gone.') if giver else t('Zorunlu bir eşya yok.', 'No item is required.'))
        states = {row['state'] for row in rows}
        levels = {w['level'] for w in warnings} | {note['level'] for part in equip for note in part['notes'] if part['set'] == 1}
        verdict = 'incompatible' if 'block' in levels else 'experimental' if any(w['code'] == 'damage_not_hit' for w in warnings) else 'missing' if 'missing' in states or loop['missing'] else 'conditional' if states - {'ok'} else 'meets'
        return {'verdict': verdict, 'rows': rows}
