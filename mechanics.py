"""Build keşfinin ortak motoru (/mekanik): gem, unique eşya ve pasiflerin etkileri ve aralarındaki yönlü ilişkiler.

Birim ETKİDİR (bir oyun cümlesi), eşya değil: olay, koşul ve sonuç aynı cümledeyse birbirine bağlanır. Eşyanın başka satırındaki
koşul ("while stationary") öteki etkilerin şartı olmaz. Index açılışta bir kez kurulur; discovery.py (silah, hasar dönüşümü, build
yönleri) aynı Index'i kullanır. Her olgu (fact) kanıtı olan satırı taşır.

Güven: 'data' yapılandırılmış veri, 'text' açık oyun metni, 'rule' kural tabanlı çıkarım, 'possible' koşullu / belirsiz,
'verify' oyun içi doğrulama gerekiyor, 'old' eski sürüm. 'verified' yalnız oyunda denenmiş kayıt içindir; şu an hiç yok.
"""
import re

import conditions as rule
import linerules
import mechrules as rules
import relevance
import synergy

DRIVES = ('triggers_on', 'fills', 'consumes', 'requires')     # fikri ilerleten ilişkiler
TRUST = ('text', 'data', 'rule', 'possible', 'verify', 'old')
PER_LIST, MAX_IDEAS, MAX_ALT = 40, 30, 8
# Kaynağı gerekmeyen, oyuncunun kendi yaptığı ya da başına gelen şeyler: tek parçalı fikrin başlangıcı olabilir.
PLAYER_DOES = ('kill', 'killing_blow', 'dodge', 'hit_taken', 'block', 'evade', 'stationary', 'moving', 'sprinting')
ON_YOU = re.compile(r'\bgain (?:Heavy )?Stun buildup|buildup to you\b')      # senin üstüne biner, düşmana değil
GRANT = re.compile(r'^(?:\{[^}]*\})?Grants Skill: (?:Level \([\d-]+\) |Level \d+ )?(.+)$')
CHANCE = re.compile(r'(?<!100)% chance|\bchance to\b')
LIMIT = re.compile(r'(?:no more than|once every|up to|[Ll]imit|maximum of) [^.,;]*')
SOFT = re.compile(r'\b(?:increased|more|chance|Magnitude|Duration)\b')      # durumu yaratmaz, yalnız büyütür
WEAPON_WORDS = ('Mace', 'Sword', 'Axe', 'Spear', 'Quarterstaff', 'Crossbow', 'Bow', 'Dagger', 'Claw', 'Flail', 'Talisman')
# Aramada anlam taşımayan sözcükler ("anlaşılmayan" listesine girmesin).
STOP = set('''hasarimi tek elle bir ve ile icin gibi daha cok ben bana beni istiyorum istedigim olsun olan vurunca skill skiller build hasar hasari
vermek versin alsin etsin ederken edince olunca dikce dukce kullanmak kullan silah silahi dusman dusmanlar dusmanlari guclenmek
artirmak birlikte baska yaklasinca avantajima cevirmek patlasin tetiklensin verdigim vurdugumda dondurdugum yururken harcadikca
i want to a an the my and with when damage use using enemies enemy make get more should'''.split())


def worst(*trust):
    return max(trust, key=TRUST.index)


def wide(events):
    return {w for e in events for w in rules.WIDER.get(e, {e})}


def clash(a, b):
    """İki koşul listesi (VE) aynı anda sağlanamıyorsa çakışan çift. Koşul: {'any': [...] (VEYA), 'not': bool}."""
    for x in a:
        for y in b:
            if x['not'] and y['not']:
                continue
            if x['not'] or y['not']:
                yes, no = (y, x) if x['not'] else (x, y)
                if all(wide([e]) & set(no['any']) for e in yes['any']):
                    return yes['any'][0], no['any'][0]
            elif all({e, f} in rules.EXCLUSIVE for e in x['any'] for f in y['any']):
                return x['any'][0], y['any'][0]
    return None


def merge(*lists):
    out = []
    for row in (c for found in lists for c in found):
        if row not in out:
            out.append(row)
    return out


class Index:
    def __init__(self, gems, uniques, tree, version, fold, art=None, turkish=None, kinds=None):
        """gems: id -> gem (synergy.attach çalışmış), uniques: catalog.json listesi, tree: tree.json, art: server.ITEM_ART,
        kinds: taban adı -> silah türü (discovery.kinds)."""
        self.version, self.fold = version, fold
        self.turkish = turkish or (lambda line: '')
        self.gems, self.sources, self.gem_names, self.granters = gems, {}, {}, {}
        self._seen = {}                                          # reads(): satırlar -> olgular; yalnız metne bağlı, sürüm boyunca değişmez
        kinds = kinds or {}
        for g in gems.values():
            if g['name'] not in self.gem_names or g.get('tier'):
                self.gem_names[g['name']] = 'gem:' + g['id']
        for g in gems.values():
            self._gem(g)
        nodes = tree.get('nodes') or {}
        self.node_names = {key: n['n'] for key, n in nodes.items()}
        self.asc_names = {a['id']: (a['name'], c['name']) for c in tree.get('classes') or [] for a in c['asc']}
        self.keystones = {}
        for key, node in nodes.items():
            if node.get('t') in ('notable', 'keystone') or node.get('a'):
                source = self._node(key, node)
                if source and node.get('t') == 'keystone':
                    self.keystones[node['n']] = source
        for u in uniques:
            self._unique(u, art or {}, kinds)
        self.by_event = {}
        for source in self.sources.values():
            for fact in source['facts']:
                self.by_event.setdefault(fact['event'], {}).setdefault(fact['rel'], {}).setdefault(source['id'], []).append(fact)

    # --- kurulum ---
    def _add(self, sid, kind, name, facts, **extra):
        seen, unique = set(), []
        for fact in facts:
            key = (fact['rel'], fact['event'], fact['eff'], fact['owner'])
            if key not in seen:
                seen.add(key)
                unique.append(fact)
        if not unique and kind == 'passive' and not extra.get('keystone'):          # keystone, kural tablosunda olgusu olmasa da kaynaktır: eşya onu verebilir, yasası okunur
            return None
        for name_ in extra.get('grants', ()):
            self.granters.setdefault(name_, []).append(sid)
        for fact in unique:                        # kaynak neden anılıyor: bütün modüller bu tek cevabı okur (linerules.demand)
            if fact['rel'] in ('consumes', 'requires', 'triggers_on', 'fills') or fact['rel'] == 'produces' and fact['event'] in rule.STORES + ('glory', 'combo'):
                fact.setdefault('role', linerules.demand(fact.get('said') or fact['line'], fact['event'], fact['rel']))
        rule.strictest(unique, whole=kind in ('skill', 'support'))
        self.sources[sid] = {'id': sid, 'kind': kind, 'name': name, 'facts': unique, 'version': self.version, **extra}
        return self.sources[sid]

    @staticmethod
    def _fact(rel, event, line, conf='text', via='', eff='', when=(), owner='player'):
        return {'rel': rel, 'event': event, 'line': line, 'conf': conf, 'eff': eff, 'when': list(when), 'owner': owner, **({'via': via} if via else {})}

    @staticmethod
    def conditions(sentence):
        """Cümledeki koşullar: VE ile bağlı liste; aralarında 'or' olanlar tek koşulun seçenekleri; 'while not / unless' olumsuzdur."""
        found = sorted((m.start(), m.end(), event) for rel, event, pattern in rules.RULES if event in rules.CONDITIONS
                       for m in [pattern.search(sentence)] if m)
        out, last = [], 0
        for m in re.finditer(r'\b(?:while|if|when)(?: you are)? not (moving|sprinting|stationary)', sentence, re.I):
            out.append({'any': [m.group(1).lower()], 'not': True})
        for start, end, event in found:
            if out and re.fullmatch(r'[\s,]*or[\s,]*(?:while )?', sentence[last:start]):
                out[-1]['any'].append(event)
            else:
                out.append({'any': [event], 'not': bool(rules.NOT.search(sentence[max(0, start - 25):end]))})
            last = end
        # "while moving or sprinting": ikinci sözcük "while" tekrarlamaz
        for word, event in (('[Mm]oving', 'moving'), ('[Ss]printing', 'sprinting'), ('[Ss]tationary', 'stationary')):
            if re.search(rf'[Ww]hile \w+ or {word}\b', sentence) and out and event not in out[0]['any']:
                out[0]['any'].append(event)
        return out

    def _sentences(self, lines):
        """[(satır, cümle, etki kimliği, koşullar)]: kaynağın yarattığı varlığın (ör. Swarm) sonraki cümleleri onun koşulunu taşır."""
        out, entities = [], {}
        for n, line in enumerate(lines):
            for k, sentence in enumerate(linerules.sentences(line)):
                when = self.conditions(sentence)
                if not when:
                    when = next((w for word, w in entities.items() if re.search(rf'\b{re.escape(word)}s?\b', sentence, re.I)), [])
                made = rules.ENTITY.search(sentence)
                if made and when:
                    entities[made.group(1).split()[-1]] = when
                out.append((line, sentence, f'{n}.{k}', when))
        return out

    def _read(self, lines, via=''):
        """Oyun satırlarından olgular (mechrules.RULES + hasar ekleme/dönüştürme)."""
        out = []
        for line, sentence, eff, when in self._sentences(lines):
            if re.search(r'\b[Cc]annot\b', sentence) and 'Corrupted Blood' not in sentence:
                continue
            owner = next((who for pattern, who in rules.OWNERS if pattern.search(sentence)), 'player')

            def add(rel, event):
                if rel == 'triggers_on' and rules.FILLS.search(sentence):
                    rel = 'fills'
                if owner == 'enemy' and event not in rules.SHARED and event not in ('kill', 'presence', 'presence_damage'):
                    return                       # düşmanın kendi özelliği senin kaynağın değildir
                if event == 'hit' and owner in ('minion', 'ally'):
                    event = owner + '_hit'
                out.append(self._fact(rel, event, line, via=via, eff=via + eff, when=[] if event in rules.CONDITIONS else when,
                                      owner='player' if owner == 'enemy' else owner))
                out[-1]['said'] = sentence
                how = owner in ('player', 'enemy') and event not in rules.CONDITIONS and rule.act(sentence, event)
                if how:
                    out[-1]['act'] = how

            for rel, event, pattern in rules.RULES:
                if pattern.search(sentence):
                    add(rel, event)
            burst = rules.blast(sentence)
            if burst:
                add('produces', burst)
            converted = rules.CONVERT.search(sentence)
            if converted:
                add('consumes', 'dmg_' + converted.group(1).lower())
                add('produces', 'dmg_' + converted.group(2).lower())
            for kind in rules.ADDS.findall(sentence):
                add('produces', 'dmg_' + kind.lower())
            for kind in rules.SCALE_TYPE.findall(sentence):
                add('scales', 'dmg_' + kind.lower())
            # "killing a Poisoned enemy": durum da zorunludur; aynı etkinin tetik ve patlama olgularına yazılır.
            mine = [f for f in out if f['eff'] == via + eff and (f['rel'] in ('triggers_on', 'fills') or f['event'] in rules.BLASTS)]
            states = rule.need(sentence) if mine and owner in ('player', 'enemy') else []
            for f in mine:
                f['need'] = states
            for options in states:
                for event in options:
                    if not any(f['eff'] == via + eff and f['event'] == event for f in out):
                        add('requires', event)
        return out

    def _states(self, gives, uses, lines, via='', soft=False, tags=''):
        """synergy.py'nin durumları (freeze, charge...), geçtiği cümlenin koşullarıyla."""
        rows = self._sentences(lines)

        def scope(row, *patterns):
            mine = [(eff, when, sentence) for line, sentence, eff, when in rows if line == row and any(p and p.search(sentence) for p in patterns)]
            return (via + mine[0][0], *mine[0][1:]) if mine else (via + '*', [], row or '')

        out = []
        for state, (strength, row) in gives.items():
            eff, when, said = scope(row, synergy.GIVES_RE.get(state))
            if row and any(ON_YOU.search(s) and synergy.GIVES_RE.get(state) and synergy.GIVES_RE[state].search(s) for line, s, _, _ in rows if line == row):
                continue
            rel = 'scales' if soft and row and SOFT.search(row) else 'produces'
            out.append(self._fact(rel, state, row or tags, 'text' if strength == 2 and row else 'data' if strength == 2 else 'possible', via, eff, when))
            out[-1]['said'] = said
        for state, (use, row) in uses.items():
            eff, when, said = scope(row, synergy.CONSUMES_RE.get(state), synergy.BENEFITS_RE.get(state))
            out.append(self._fact('consumes' if use == 'consume' else 'requires', state, row or tags, 'text' if row else 'data', via, eff, when))
            out[-1]['said'] = said
        for f in out:                          # durumu isteyen cümle eylemi de tarif ediyorsa ("killing Shocked enemies with a non-Herald Attack Hit")
            said = next((sentence for line, sentence, eff, _ in rows if f['eff'] == via + eff), '')
            how = said and not re.search(r'^(?:Minions|Allies)', said) and rule.act(said, f['event'])
            if how:
                f['act'] = how
        return out

    def _turned(self, facts, lines, via='', own=False):
        """Olgunun yönü: adı geçen olay azalıyor, engelleniyor ya da başka bir şeye çevriliyorsa "üretir / büyütür" sayılmaz (linerules.sway, turns).
        lowers = azaltır; diverts = bu olay artık oluşmaz ('by': yalnız bu türden hasarla oluşanı); turns = yerine geçen olay."""
        out = []
        for f in facts:
            said = f.get('said') or ''
            if re.match(r'(?:Cannot|Can only) [Ss]upport', said):           # support'un takılamayacağı skill'in tarifi, kendi etkisi değil
                continue
            if f['event'] == 'detonate' and re.search(r'Detonation Time', said):      # süreyi değiştirir, patlatmaz
                continue
            turn = f['rel'] in ('produces', 'scales') and linerules.turns(said)
            if turn and turn['lost'] and f['event'] in (*turn['lost'], *turn['got']):
                continue
            if f['rel'] == 'produces' and f['conf'] == 'text' and said and (linerules.makes(said, f['event']) is False or f['event'] in linerules.AWAITED and re.search(r'\bon you\b|\byou (?:have|are)\b', said) and not re.search(r'\benem|\btarget', said, re.I)):      # adı yalnız koşulda geçiyor: üretici değil, bekleyen
                if not any(x['event'] == f['event'] and x['rel'] in ('requires', 'consumes', 'triggers_on', 'fills') and x['eff'] in (f['eff'], via + '*') for x in facts + out):
                    if not re.search(r'\bon you\b|\byou (?:have|are)\b', said):          # senin üstündeki durum (Heavy Stun birikimi) düşmandaki durumu beklemek değildir
                        out.append({**f, 'rel': 'requires'})
                continue
            way = linerules.sway(said, f['event']) if f['rel'] in ('produces', 'scales') and f['conf'] != 'possible' else ''
            if way == 'away':
                continue
            if way in ('down', 'stop'):
                f = {**f, 'rel': 'lowers' if way == 'down' else 'prevents'}
            elif way == 'mixed':
                f = {**f, 'mixed': True}
            out.append(f)
        for f in list(out):                                        # "on Shocking a target", "when you Freeze", "Shocking or Electrocuting": cümlenin beklediği durum da yazılır
            said = f.get('said') or ''
            if f['conf'] != 'text' or f['rel'] not in ('produces', 'requires', 'grants') or re.search(r'\bon you\b|\byou (?:have|are)\b|\bkilled or\b|\bcan (?:also )?Consume\b', said):      # "killed or ...", "can Consume": zorunlu değil
                continue
            for event in linerules.named(said):
                if event in linerules.AWAITED and event != f['event'] and linerules.makes(said, event) is False and not any(x['event'] == event and x.get('said') == said for x in facts + out) and not any(x['event'] == event and x['rel'] in DRIVES and x['eff'] in (f['eff'], via + '*') for x in out):
                    out.append({**f, 'rel': 'requires', 'event': event})
        for line, sentence, eff, when in self._sentences(lines):
            turn = linerules.turns(sentence)
            for rel, events in (('diverts', turn['lost'] if not turn['mods'] else ()), ('turns', turn['got'])) if turn else ():
                for event in events:
                    out.append({**self._fact(rel, event, line, via=via, eff=via + eff, when=when), 'said': sentence, 'by': turn['by'], 'to': turn['got']})
            if own and not re.search(r'\b(?:while|if|unless|already|from)\b', sentence) and re.match(r'(?:You )?[Cc]annot (?:cause|inflict|gain|deal|apply)\b', sentence):       # eşya ya da pasif bütün karakterini kısıtlar
                out += [{**self._fact('prevents', event, line, via=via, eff=via + eff), 'said': sentence} for event in linerules.named(sentence)]
        return out

    def reads(self, lines):
        """Tek tek satırların olguları (dizinde kayıtlı olmayan bir eşya satırı için de aynı okuyucu)."""
        key = tuple(lines)
        found = self._seen.get(key)
        if found is None:
            if len(self._seen) >= 20000:
                self._seen.clear()
            found = self._seen[key] = self._lines('', list(key))
        return [dict(fact) for fact in found]

    def _gem(self, g):
        lines, label = list(synergy.texts(g)), ', '.join(g['tags'])
        g = {**g, 'name': g['name'].replace(': {0}', '')}          # "Spectre: {0}": yaratığın adı oyunda seçilir
        facts = self._states(g.get('gives') or {}, g.get('uses') or {}, lines, soft=g['support'], tags=label)
        for event in g.get('trigger') or []:
            facts.append(self._fact('triggers_on', event, lines[0] if lines else '', eff='meta'))
            facts.append(self._fact('produces', 'trigger', lines[0] if lines else '', eff='meta'))
        for event, evidence in (g.get('blocks') or {}).items():
            if not event.startswith('consume:'):
                facts.append(self._fact('prevents', event, evidence))
        facts = self._turned(facts + self._read(lines), lines)
        for f in facts:                            # gem tek bir iştir: kullanma şartı başka bir satırında yazıyor olabilir
            if f['rel'] in ('consumes', 'requires'):
                f['role'] = linerules.demand(f.get('said') or f['line'], f['event'], f['rel'], lines)
                if f['role'] == 'required' and not linerules.must(f.get('said') or f['line'], f['event']) and any(linerules.must(line, f['event']) for line in lines):      # kanıt olarak şartı yazan satır gösterilir
                    f['line'], f['said'] = next((line, linerules.must(line, f['event'])) for line in lines if linerules.must(line, f['event']))
        tags, known = set(g['tags']), all('parts' in e for e in g['effects'])
        if not g['support']:
            for tag, event in (('Attack', 'attack'), ('Spell', 'spell'), ('Projectile', 'projectile'), ('Melee', 'melee')):
                if tag in tags or g['type'] == tag:
                    facts.append(self._fact('produces', event, label, 'data'))
            for kind in sorted(relevance.damage_types(g)):        # etiket değil, metindeki gerçek hasar türü
                facts.append(self._fact('produces', 'dmg_' + kind.lower(), label, 'data'))
            if g['type'] in ('Attack', 'Spell') and (not known or any(hit for e in g['effects'] for _, hit in e.get('parts') or ())):      # "vurmuş gibi" etki veren skill Hit sayılmaz
                facts.append(self._fact('produces', 'hit', label, 'data'))
                facts.append(self._fact('produces', 'crit', label, 'possible'))
        info = next(iter(g['effects'][0].get('info', {}).values()), {}) if g['effects'] else {}
        self._add('gem:' + g['id'], 'support' if g['support'] else 'skill', g['name'], facts, slug=g.get('slug', ''), gem=g['id'],
                  img=g.get('icon') or '', tags=g['tags'], use=linerules.use(g), scope=[frozenset(e['scope']) for e in g['effects'] if e.get('scope') is not None], weapon=g.get('weapon') or ('Trap' if any(rules.TRAP_SKILL.search(e.get('description') or '') for e in g['effects']) else ''), req=g.get('req') or {}, type=g['type'],
                  tier=g.get('tier') or 0, spirit=info.get('spiritReservationFlat') or 0, level=info.get('levelRequirement') or 0,
                  cooldown=info.get('cooldown') or 0, supports=frozenset(g.get('supports') or ()), family=g.get('family') or '', text=lines)

    def _granted(self, lines):
        """'Grants Skill: X' satırlarındaki gem'lerin olguları; kaynağa 'X üzerinden' diye geçer."""
        out, names = [], []
        for line in lines:
            found = GRANT.match(line)
            if not found:
                continue
            name = found.group(1).strip()
            names.append(name)
            gem = self.sources.get(self.gem_names.get(name, ''))
            if gem:
                out += [{**fact, 'via': name, 'eff': f'{name}:{fact["eff"]}'} for fact in gem['facts'] if fact['event'] not in ('hit', 'crit')]
        return out, names

    def _lines(self, name, lines, via=''):
        """Unique ve pasif satırları: kural tablosu + durumlar (yalnız 'increased' diyen satır durumu yaratmış sayılmaz)."""
        gives, uses = synergy.analyse({'name': name, 'type': 'Item', 'tags': [], 'effects': [{'sets': [{'lines': {'1': lines}}]}]})
        return self._turned(self._read(lines, via) + self._states(gives, uses, lines, via, soft=True), lines, via, own=not via)

    def _node(self, key, node):
        lines = node.get('s') or []
        granted, grants = self._granted(lines)
        skill = node.get('skill')          # gem listesinde olmayan verilmiş skill'in metni (build_tree.py)
        facts = self._lines(node['n'], lines) + granted + (self._lines(skill['n'], skill['s'], via=skill['n']) if skill else [])
        req = node.get('req') or {}
        return self._add('node:' + key, 'ascendancy' if node.get('a') else 'passive', node['n'], facts, keystone=node.get('t') == 'keystone',
                         asc=node.get('a') or '', node=key, grants=grants, unlock=req.get('nodes') or [], icon=node.get('i') or '',
                         lock=rules.KNOWN_LOCKS.get(node['n']), text=lines + (skill['s'] if skill else []), img='')

    def _unique(self, u, art, kinds):
        granted, grants = self._granted(u['lines'])
        for line in u['lines']:
            keystone = self.keystones.get(line)
            if keystone:                   # eşya bir keystone'u veriyor
                granted += [{**fact, 'via': line, 'eff': f'{line}:{fact["eff"]}'} for fact in keystone['facts']]
                grants.append(line)
        self._add('unique:' + u['name'], 'unique', u['name'], self._lines(u['name'], u['lines']) + granted,
                  slot=u.get('slot') or '', level=u.get('level') or 0, base=u.get('base') or '', grants=grants, text=u['lines'],
                  type=kinds.get(u.get('base'), ''),
                  img=art.get('uniques', {}).get(u['name']) or art.get('bases', {}).get(u.get('base'), ''))

    # --- ilişki ---
    def current(self, sid):
        """Kaynak var ve güncel oyun sürümüne ait mi (eski sürümün olgusu güncelmiş gibi önerilmez)."""
        source = self.sources.get(sid)
        return bool(source) and source['version'] == self.version

    def offered(self, sid):
        """Fikirlerde kendi başına önerilebilir mi: kesilemeyen (tier 0) skill, onu veren eşya ya da pasifle temsil edilir."""
        s = self.sources[sid]
        return self.current(sid) and not (s['kind'] == 'skill' and not s['tier'])

    def outputs(self, sid):
        """[(olay, olgu, güven)]: kaynağın sağladıkları. Geniş olaylar ve yalnız hasar türünden gelen ihtimaller hariç."""
        out = []
        for fact in self.sources[sid]['facts']:
            feeds = fact['rel'] == 'produces' and fact['conf'] != 'possible' or fact['rel'] == 'scales' and fact['event'] in rules.BY_CHANCE
            if not feeds or fact['event'] in rules.BROAD:
                continue
            out.append((fact['event'], fact, fact['conf'] if fact['rel'] == 'produces' else 'rule'))
            out += [(event, fact, worst(fact['conf'], conf)) for event, conf in rules.IMPLIES.get(fact['event'], ())]
        return out

    def users(self, event):
        """{kaynak: [olgu]}: olayla tetiklenen / onu tüketen / gerektiren (ya da miktarıyla güçlenen) kaynaklar."""
        out = {}
        for rel in DRIVES + (('scales',) if event in rules.BY_AMOUNT else ()):
            for sid, facts in self.by_event.get(event, {}).get(rel, {}).items():
                out.setdefault(sid, []).extend(facts)
        return out

    def fits(self, a, b):
        """İki kaynak aynı karakterde birlikte kullanılabilir mi (yuva, ascendancy, silah, support uyumu)."""
        a, b = self.sources[a], self.sources[b]
        if a['kind'] == b['kind'] == 'unique' and a['slot'] == b['slot'] and a['slot'] not in ('ring', 'jewel', 'flask'):
            return False
        if a.get('asc') and b.get('asc') and a['asc'] != b['asc']:
            return False
        for x, y in ((a, b), (b, a)):
            if x['kind'] == 'support':
                return y['kind'] == 'skill' and x['gem'] in y['supports']
        for x, y in ((a, b), (b, a)):                             # eşyanın kendi satırı skill'i kullanılamaz yapıyorsa birlikte olmazlar
            if x['kind'] == 'unique' and y['kind'] == 'skill' and any(linerules.shutter(line) and linerules.shuts(line, y, False) for line in x['text']):
                return False
        needs = [self.weapon_needs(s) for s in (a, b)]
        return not all(needs) or bool(needs[0] & needs[1])

    @staticmethod
    def weapon_needs(source):
        """Kaynağın istediği (skill) ya da olduğu (unique ya da taban silah) silah türleri; boş küme: silaha bağlı değil."""
        if source['kind'] in ('unique', 'base'):
            return {source['type']} if source['slot'] == 'weapon' and source.get('type') else set()
        need = source.get('weapon') or ''
        if source['kind'] != 'skill' or not need or need.startswith('Any'):
            return set()
        return {part.strip() for part in re.split(r', | & | or ', need)}

    def link(self, a, b, event=None, loose=False):
        """a'nın sağladığı bir olayı b kullanıyorsa en sağlam ilişki, yoksa None. Koşullar yalnız bu iki etkiden gelir.
        gaps: metnin istediği ama bu ikisinde olmayan halkalar (conditions.judge). loose: niteliği tutmayan bağ 'refused' ile yine de döner (karşılaştırma)."""
        best = None
        for ev, made, conf in self.outputs(a):
            if event and ev != event:
                continue
            for used in self.users(ev).get(b, ()):
                if ev not in rules.SHARED and made['owner'] != used['owner'] or (a == b and made['eff'] == used['eff']):
                    continue
                if ev in rules.PRIVATE and a != b and rule.private(self.sources[a], made):
                    continue
                refused = rule.refused(self, a, ev, made, used)
                if refused and not loose:
                    continue
                conflict = None if ev in rules.LASTING else clash(made['when'], used['when'])
                results = [f for f in self.sources[b]['facts'] if f['rel'] == 'produces' and f['conf'] != 'possible' and f['event'] != ev
                           and f['event'] not in rules.BROAD and (f['eff'] == used['eff'] or self.sources[b]['kind'] == 'skill' and not f['when']) and (not f.get('need') and f.get('act') == used.get('act') or rule.holds(self, f, (a, b)))]
                results.sort(key=lambda f: (f['event'] not in rules.BLASTS, f['eff'] != used['eff']))
                row = {'event': ev, 'rel': used['rel'], 'conf': worst(conf, used['conf']), 'made': made, 'used': used, 'conflict': conflict,
                       'when': merge(made['when'], used['when']), 'results': list(dict.fromkeys(f['event'] for f in results))[:2], 'ends': (a, b)}
                row['refused'], row['gaps'] = refused, rule.judge(self, row, (a, b))['missing']
                rank = (bool(conflict), refused, bool(row['gaps']), TRUST.index(row['conf']), used['rel'] == 'scales', DRIVES.index(used['rel']) if used['rel'] in DRIVES else 9, -len(results))
                if best is None or rank < best[0]:
                    best = (rank, row)
        return best[1] if best else None

    def relation(self, link, warnings=(), ids=None):
        """Bağın sınıfı (web/mechanics.js RELATION). Zincir en zayıf halkası kadar güvenilirdir; ortak etiket tek başına bağ sayılmaz.
        ids: birlikte kullanılan bütün parçalar; iki parçada eksik olan halkayı üçüncüsü tamamlayabilir."""
        levels, codes = {w['level'] for w in warnings}, {w['code'] for w in warnings}
        if link['conflict'] or link.get('refused') or 'block' in levels:
            return 'incompatible'
        if ids and rule.diverted(self, ids, {link['event'], link['made']['event']}):
            return 'incompatible'
        if link['conf'] == 'verify':
            return 'unverified'
        if 'same_consume' in codes:
            return 'conflict'
        got = rule.judge(self, link, ids) if ids else {'missing': link.get('gaps') or [], 'maybe': []}
        if got['missing'] or ids and link.get('ends') and rule.lacking(self, ids, {(link['ends'][0], link['made'].get('via', '')), (link['ends'][1], link['used'].get('via', ''))}):
            return 'missing'
        if link['made']['rel'] == 'scales' or link['rel'] == 'scales':
            return 'supporting'
        if got['maybe'] or ids and rule.unsure(self, link, ids) or link['conf'] == 'possible' or link['when'] or 'conditional' in levels or CHANCE.search(link['made']['line'] + link['used']['line']):
            return 'conditional'
        return 'indirect' if link['event'] != link['made']['event'] else 'direct'

    def verdict(self, link, ids, lang='tr', warnings=()):
        """İlişki kaydı (conditions.record): bütün ekranların kullandığı tek karar."""
        return rule.record(self, link, ids, self.relation(link, warnings, ids), lang)

    def satisfies(self, a, b, event=None):
        """A'nın ürettiği olay B'nin ihtiyacını gerçekten karşılıyor mu: yes / conditional / unverified / no."""
        link = self.link(a, b, event)
        if not link:
            return {'answer': 'no', 'cls': 'incompatible', 'link': None}
        cls = self.relation(link, (), (a, b))
        return {'answer': {'incompatible': 'no', 'missing': 'missing', 'unverified': 'unverified', 'conditional': 'conditional'}.get(cls, 'yes'), 'cls': cls, 'link': link}

    def effects(self, sid, lang):
        """Kaynağın her etkisi parçalarıyla: ne başlatır, hangi koşulda, ne üretir / tüketir, kim yapar, kime, sınırı, kanıt satırı."""
        s, groups = self.sources[sid], {}
        for f in s['facts']:
            if f['conf'] != 'data' or f['event'] not in rules.BROAD:
                groups.setdefault((f.get('via', ''), f['line'], tuple(self.when(f['when'], lang))), []).append(f)
        out = []
        for (via, line, when), facts in groups.items():
            pick = lambda *rels: list(dict.fromkeys(self.name(f['event'], lang) for f in facts if f['rel'] in rels and f['event'] not in rules.CONDITIONS))
            limit = LIMIT.search(line)
            gem = self.sources.get(self.gem_names.get(via, sid), s)
            out.append({'trigger': pick('triggers_on'), 'when': list(when), 'makes': pick('produces'), 'eats': pick('consumes'), 'needs': pick('requires'), 'grows': pick('scales'),
                        'stops': pick('prevents'), 'owner': facts[0]['owner'], 'target': next((rules.ROLES[f['event']][1] for f in facts if f['event'] in rules.ROLES), 'enemy' if any(f['event'] in rules.SHARED for f in facts) else ''),
                        'mode': gem.get('type') if gem.get('type') in ('Attack', 'Spell') else '', 'dot': bool(re.search(r'over time|per second', line)), 'chance': bool(CHANCE.search(line)),
                        'limit': limit.group(0) if limit else '', 'conf': worst(*(f['conf'] for f in facts)), 'line': self.row(line, lang, via)})
        return out

    def blasts(self, sid, lang):
        """Kaynağın patlamaları: türü, ne başlatır, patlamanın öldürmesi yenisini başlatır mı, sahibi, boss'ta işler mi."""
        s, out = self.sources[sid], []
        for f in s['facts']:
            if f['event'] not in rules.BLASTS | {'auto', 'presence_damage'} or f['rel'] != 'produces':
                continue
            kind = f['event']
            repeat = 'text' if kind == 'chain_explosion' else 'no' if rules.NO_REPEAT.search(f['line']) else 'verify' if kind == 'kill_explosion' else 'none'
            out.append({'kind': kind, 'repeat': repeat, 'owner': f['owner'], 'boss': kind not in ('kill_explosion', 'corpse_explosion', 'chain_explosion'), 'chance': bool(CHANCE.search(f['line'])),
                        'when': self.when(f['when'], lang), 'line': self.row(f['line'], lang, f.get('via', ''))})
        return out

    def blast_groups(self, lang, limit=8):
        """Patlama ve kendiliğinden çalışan etkiler, mekaniğine göre ayrı ayrı (Zincirleme patlama tarzı ve patlama araması)."""
        out = []
        for kind in ('auto', 'presence_damage', 'kill_explosion', 'chain_explosion', 'corpse_explosion'):
            rows = []
            for sid in self.by_event.get(kind, {}).get('produces', {}):
                if self.offered(sid):
                    info = next((b for b in self.blasts(sid, lang) if b['kind'] == kind), None)
                    if info:
                        rows.append({'id': sid, **info})
            rows.sort(key=lambda r: (r['repeat'] == 'no', self.sources[r['id']]['kind'] == 'support', self.sources[r['id']]['name']))
            # Ölünce patlayanların bir kısmı kendini tekrarlayamaz: zincir adayı değil, yardımcıdır.
            for again in (True, False) if kind == 'kill_explosion' else (True,):
                part = [r for r in rows if (r['repeat'] != 'no') == again] if kind == 'kill_explosion' else rows
                if part:
                    tier = 'direct' if kind == 'chain_explosion' else 'maybe' if kind == 'kill_explosion' and again else 'helper'
                    out.append({'kind': kind, 'tier': tier, 'name': self.name(kind, lang), 'list': part[:limit], 'total': len(part)})
        makers = {r['id'] for g in out if g['tier'] == 'direct' for r in g['list']}
        for g in out:                               # zinciri kendisi kuran, yardımcılar arasında bir daha sayılmaz
            if g['tier'] != 'direct' and any(r['id'] in makers for r in g['list']):
                g['list'] = [r for r in g['list'] if r['id'] not in makers]
                g['total'] -= 1
        out = [g for g in out if g['list']]
        out.sort(key=lambda g: ('direct', 'maybe', 'helper').index(g['tier']))
        return out

    def _rank(self, a, b, link):
        """Anlamlı fikir önce: çelişkisiz, açık metinli, aynı koşulu paylaşan, sonucu belli. Güç ya da DPS ölçüsü değildir."""
        x, y = self.sources[a], self.sources[b]
        share = any(c in link['used']['when'] for c in link['made']['when'])
        same = bool(self.weapon_needs(x) & self.weapon_needs(y))
        return (bool(link.get('gaps')), TRUST.index(link['conf']) - 2 * share, link['rel'] not in ('triggers_on', 'consumes'), not rules.BLASTS & set(link['results']),
                not (same or not self.weapon_needs(x) or not self.weapon_needs(y)), not same, not link['results'], y['kind'] == 'support', y['name'], x['name'])

    def ideas(self, pairs, by='end', limit=MAX_IDEAS):
        """[(a, b)] çiftlerinden fikirler. Aynı mekanizmayı paylaşanlar tek fikirde toplanır: by='end' kullanan sabit, sağlayanlar
        seçenek; by='start' sağlayan sabit. Verilen skill ile onu veren eşya iki ayrı fikir olmaz (offered)."""
        groups = {}
        for a, b in dict.fromkeys(pairs):
            if not (a == b or self.fits(a, b)):
                continue
            link = self.link(a, b)
            if not link or link['conflict']:
                continue
            fixed, other = (b, a) if by == 'end' else (a, b)
            mechanism = (link['used'] if by == 'end' else link['made']).get('via') or self.sources[fixed]['name']
            key = (mechanism, link['event'], link['rel']) + ((self.sources[b]['name'],) if by == 'start' else ())
            groups.setdefault(key, []).append((self._rank(a, b, link), a, b, link, other))
        out = []
        for rows in groups.values():
            rows.sort(key=lambda row: row[0])
            rank, a, b, link, other = rows[0]
            alt = [i for i in dict.fromkeys(row[4] for row in rows[1:]) if i != other and self.sources[i]['name'] != self.sources[other]['name']]
            out.append((rank, {'ids': [a] if a == b else [a, b], 'link': link, 'alt': alt[:MAX_ALT], 'altSide': 'start' if by == 'end' else 'end'}))
        out.sort(key=lambda row: row[0])
        return [idea for _, idea in out[:limit]]

    def solo(self, event, limit=MAX_IDEAS):
        """Oyuncunun kendi yaptığı olayla (öldürme, kaçınma, koşma...) çalışan tek parçalı fikirler."""
        rows = []
        for sid, facts in self.by_event.get(event, {}).items():
            if sid not in ('triggers_on', 'requires'):
                continue
            for source, found in facts.items():
                if not self.offered(source):
                    continue
                for used in found:
                    results = [f['event'] for f in self.sources[source]['facts'] if f['rel'] == 'produces' and f['conf'] != 'possible'
                               and f['eff'] == used['eff'] and f['event'] not in rules.BROAD | {event}]
                    if sid == 'requires' and not results:
                        continue             # yalnız "koşarken %x artar": fikir değil
                    made = self._fact('player', event, used['line'], when=[], via='')
                    link = {'event': event, 'rel': used['rel'], 'conf': used['conf'], 'made': made, 'used': used, 'conflict': None,
                            'when': used['when'], 'results': list(dict.fromkeys(results))[:2]}
                    s = self.sources[source]
                    rows.append(((not results, not rules.BLASTS & set(results), s['kind'] == 'support', s['name']), {'ids': [source], 'link': link, 'alt': [], 'altSide': 'start'}))
        rows.sort(key=lambda row: row[0])
        return list({i['ids'][0]: i for _, i in reversed(rows)}.values())[::-1][:limit]

    def pairs(self, event, a=None, b=None):
        """Olayı sağlayan x kullanan çiftleri (önerilebilir kaynaklar)."""
        makers = [a] if a else [sid for sid in self.makers(event) if self.offered(sid)]
        users = [b] if b else [sid for sid in self.users(event) if self.offered(sid)]
        return [(x, y) for y in users for x in makers if x != y]

    def makers(self, event):
        if not hasattr(self, '_makers'):
            self._makers = {}
            for sid in self.sources:
                for ev, _, _ in self.outputs(sid):
                    self._makers.setdefault(ev, {})[sid] = 1
        return list(self._makers.get(event, ()))

    # --- sorgular ---
    def by_job(self, event):
        """Mekanik sayfası: bu olayı kim yaratır / kullanır / güçlendirir / engeller, kaynak türüne göre; her kayıt kendi oyun satırıyla."""
        rows, out = self.by_event.get(event, {}), []
        for job, rels in (('makes', ('produces', 'grants')), ('uses', ('consumes', 'triggers_on', 'fills', 'requires')), ('boosts', ('scales',)), ('stops', ('prevents', 'diverts', 'lowers'))):
            kinds = {}
            for rel in rels:
                for sid, facts in rows.get(rel, {}).items():
                    told = [f for f in facts if f['conf'] != 'possible']      # yalnız etiketten gelen olasılık burada kaynak sayılmaz
                    if told and self.offered(sid):
                        kinds.setdefault(self.sources[sid]['kind'], {}).setdefault(sid, told[0])
            for kind, found in kinds.items():
                out.append({'job': job, 'kind': kind, 'total': len(found), 'list': [(sid, fact['line'], fact['conf']) for sid, fact in list(found.items())[:PER_LIST]]})
        return out

    def explore_event(self, event, limit=MAX_IDEAS):
        rows = self.by_event.get(event, {})
        groups = {rel: [sid for sid in found if self.current(sid)] for rel, found in rows.items()}
        if event in rules.CONDITIONS:       # koşul: o koşul altında bir şey üreten etkilerden başla
            ideas = []
            for sid in self.sources:
                if not self.offered(sid):
                    continue
                for ev, made, _ in self.outputs(sid):
                    if any(event in c['any'] and not c['not'] for c in made['when']):
                        ideas += self.pairs(ev, a=sid)
            found = self.ideas(ideas, limit=limit)
            found = [i for i in found if any(event in c['any'] for c in i['link']['when'])]
        else:
            events = [event] if event not in rules.BROAD else []
            pairs = [p for e in events for p in self.pairs(e)]
            for wider, _ in rules.IMPLIES.get(event, ()):     # Self Hit seçildi: "Hit alınca" bekleyenler de onu kullanır
                pairs += [(a, b) for a in rows.get('produces', {}) if self.offered(a) for b in self.users(wider) if self.offered(b) and a != b]
            found = self.ideas(pairs, limit=limit)
        if event in PLAYER_DOES:
            found = self.mix(found, self.solo(event))[:limit]
        return {'event': event, 'groups': groups, 'ideas': found, 'facts': self.by_job(event)}

    def explore_source(self, sid, limit=MAX_IDEAS):
        """Bir kaynaktan başla: ürettiğini kullananlar (after), ihtiyacını karşılayanlar (before), engelleyenler."""
        source = self.sources[sid]
        outs = dict.fromkeys(ev for ev, _, _ in self.outputs(sid))
        after = self.ideas([p for ev in outs for p in self.pairs(ev, a=sid)], by='start', limit=limit)
        needs = dict.fromkeys(f['event'] for f in source['facts'] if f['rel'] in DRIVES or f['rel'] == 'scales' and f['event'] in rules.BY_AMOUNT)
        before = self.ideas([p for ev in needs if ev not in rules.BROAD and ev not in rules.CONDITIONS for p in self.pairs(ev, b=sid)], limit=limit)
        blockers = {ev: [i for i in self.by_event.get(ev, {}).get('prevents', {}) if i != sid] for ev in needs}
        helps = {ev: [i for i in self.by_event.get(ev, {}).get('mitigates', {}) if i != sid] for ev in {f['event'] for f in source['facts'] if f['rel'] == 'restricts'}}
        return {'id': sid, 'ideas': self.mix(after, before), 'blockers': {k: v for k, v in blockers.items() if v}, 'helps': {k: v for k, v in helps.items() if v}}

    @staticmethod
    def mix(*lists):
        """Listeleri sırayla karıştırır ki ilk sonuçlar tek tipte olmasın."""
        out = []
        for i in range(max(map(len, lists), default=0)):
            out += [found[i] for found in lists if i < len(found)]
        return out

    def ascendancy(self, asc):
        ids = [s['id'] for s in self.sources.values() if s.get('asc') == asc]
        pairs = [p for sid in ids for ev in dict.fromkeys(e for e, _, _ in self.outputs(sid)) for p in self.pairs(ev, a=sid)]
        needs = [p for sid in ids for f in self.sources[sid]['facts'] if f['rel'] in DRIVES and f['event'] not in rules.BROAD | rules.CONDITIONS
                 for p in self.pairs(f['event'], b=sid)]
        return {'ids': ids, 'ideas': self.varied(self.mix(self.ideas(pairs, by='start', limit=200), self.ideas(needs)))[:MAX_IDEAS]}

    @staticmethod
    def varied(ideas, side=None):
        """Önce her ana parçadan bir fikir, sonra kalanlar."""
        seen, first, rest = set(), [], []
        for idea in ideas:
            key = idea['ids'][0 if idea['altSide'] == 'end' else -1] if side is None else idea['ids'][side]
            (rest if key in seen else first).append(idea)
            seen.add(key)
        return first + rest

    def search(self, query):
        """Sözcük tablosuyla olay bulur (yapay zekâ yok); tanımadığı sözcükleri açıkça bildirir."""
        text = ' '.join(self.fold(query).split())
        events, used = [], []
        for key, (_, tr, en, words) in rules.EVENTS.items():
            found = [word for word in [*words.split('|'), self.fold(tr), self.fold(en)]
                     if re.search(r'(?<!\w)' + re.escape(word), text)]
            if found:
                events.append(key)
                used += found
        names = [sid for sid, s in self.sources.items() if len(text) >= 3 and text in self.fold(s['name'])]
        unknown = [] if names else [w for w in text.split() if w not in STOP and len(w) > 2
                                    and not any(part in w or w in part for u in used for part in u.split())]
        specific = [e for e in events if e not in rules.BROAD]
        lists = [self.explore_event(e)['ideas'] for e in specific]
        found = {(tuple(i['ids']), i['link']['event']): i for i in self.mix(*lists)}
        if len(specific) > 1:               # birden çok mekanik: hepsine dokunan fikir öne
            def touches(idea):
                link = idea['link']
                here = {link['event'], link['made']['event'], *link['results'], *(e for c in link['when'] for e in c['any'])}
                return -len(here & set(specific))
            found = dict(sorted(found.items(), key=lambda row: touches(row[1])))
        return {'blast': bool(rules.BLASTS & set(events)), 'events': events, 'ids': sorted(names, key=lambda i: self.sources[i]['name'])[:PER_LIST],
                'unknown': unknown, 'ideas': list(found.values())[:MAX_IDEAS]}

    def live(self, query, lang, per=6):
        """Yazarken gösterilen sonuçlar: mekanikler ve adına göre skill, support, eşya, pasif, Ascendancy; adı uymayan ama o mekaniği metninde
        açıkça kullananlar arkadan gelir. Türkçe ve İngilizce sözcükler aynı sonucu verir."""
        text = ' '.join(self.fold(query).split())
        if len(text) < 2:
            return {'groups': [], 'total': 0}
        starts = lambda words: any(re.search(r'(?<!\w)' + re.escape(text), self.fold(w)) for w in words) or any(len(w) > 2 and re.search(r'(?<!\w)' + re.escape(w), text) for w in words)
        events = [key for key, (_, tr, en, words) in rules.EVENTS.items() if self.by_event.get(key) and starts([*words.split('|'), self.fold(tr), self.fold(en)])]
        events.sort(key=lambda e: (self.fold(rules.EVENTS[e][2]) != text, not self.fold(rules.EVENTS[e][2]).startswith(text)))
        count = lambda key, rels: len({sid for rel in rels for sid in self.by_event[key].get(rel, {}) if self.offered(sid)})
        groups = [{'key': 'mechanic', 'total': len(events), 'list': [{'e': key, 'name': self.name(key, lang), 'makes': count(key, ('produces',)), 'uses': count(key, DRIVES)} for key in events[:12]]}]
        named, related = {}, {}
        for s in self.sources.values():
            if self.offered(s['id']) and re.search(r'(?<!\w)' + re.escape(text) if len(text) < 4 else re.escape(text), self.fold(s['name'])):
                named.setdefault(s['kind'], {})[s['id']] = 'name'
        exact = [e for e in events if text in (self.fold(rules.EVENTS[e][1]), self.fold(rules.EVENTS[e][2])) or text in rules.EVENTS[e][3].split('|')]
        for event in (exact or events)[:4]:      # tam karşılığı varsa yalnız o mekaniğin kaynakları ('hit' yazınca 'crit' değil)
            for rel in ('triggers_on', 'produces', 'consumes', 'requires'):
                for sid, facts in self.by_event[event].get(rel, {}).items():
                    if self.offered(sid) and any(f['conf'] == 'text' for f in facts):
                        related.setdefault(self.sources[sid]['kind'], {}).setdefault(sid, event)
        for kind in ('skill', 'support', 'unique', 'ascendancy', 'passive'):
            found = {**dict(sorted(named.get(kind, {}).items(), key=lambda r: self.sources[r[0]]['name'])),
                     **{k: v for k, v in sorted(related.get(kind, {}).items(), key=lambda r: self.sources[r[0]]['name']) if k not in named.get(kind, {})}}
            groups.append({'key': kind, 'total': len(found), 'list': [{**self.card(sid, lang), 'by': '' if why == 'name' else self.name(why, lang)} for sid, why in list(found.items())[:per]]})
        groups = [g for g in groups if g['total']]
        return {'groups': groups, 'total': sum(g['total'] for g in groups)}

    def check(self, ids, me=None):
        """Seçilen kaynakların sorunları: [{'level': block|conditional|uncertain|risk|info, 'code', 'names', ...}].
        me: karakter ({spirit, level, asc, mana, unlocked: [node adı]}); boş alan denetlenmez. Uyarı çıkmaması çalıştığının kanıtı değildir."""
        me = me or {}
        picked = [self.sources[i] for i in dict.fromkeys(ids) if i in self.sources]
        out = []

        def warn(level, code, names, **extra):
            row = {'level': level, 'code': code, 'names': names, **extra}
            if row not in out and not (code == 'no_doer' and any(w['code'] == code and w['names'] == names and w.get('said') == extra.get('said') for w in out)):      # aynı şart iki satırda yazıyorsa bir kez söylenir
                out.append(row)

        slots = {}
        for s in picked:
            if s['kind'] == 'unique':
                slots.setdefault(s['slot'], []).append(s['name'])
        for slot, names in slots.items():
            if slot not in ('jewel', 'flask') and len(names) > (2 if slot == 'ring' else 1):
                warn('conditional' if slot == 'weapon' else 'block', 'slot', names, slot=slot)
        for a in picked:
            for fact in a['facts']:
                if fact['rel'] != 'prevents':
                    continue
                for b in picked:
                    if b is not a and any(f['event'] == fact['event'] and f['rel'] in DRIVES for f in b['facts']):
                        warn('block', 'prevented', [a['name'], b['name']], event=fact['event'], line=fact['line'])
        for row in rule.diverted(self, [s['id'] for s in picked], sure=False):       # seçimin dayandığı durum başka bir şeye çevriliyor
            warn('block' if row['sure'] else 'conditional', 'diverted', [row['by'], *row['hurt']], event=row['event'], kinds=list(row['kinds']), to=[self.name(e, 'en') for e in row['to']], line=row['line'])
        for a in picked:
            for fact in a['facts']:
                if fact['rel'] == 'lowers' and fact['event'] not in rules.BROAD:
                    hurt = [b['name'] for b in picked if b is not a and any(f['event'] == fact['event'] and (f['rel'] in DRIVES or f['rel'] == 'scales') and f['conf'] == 'text' for f in b['facts'])]
                    if hurt:
                        warn('risk', 'lowers', [a['name'], *hurt], event=fact['event'], line=fact['line'])
        ascendancies = {s['asc'] for s in picked if s.get('asc')}
        if len(ascendancies) > 1:
            warn('block', 'ascendancy', [self.asc_names.get(a, (a,))[0] for a in sorted(ascendancies)])
        for s in picked:
            if s.get('asc') and me.get('asc') and s['asc'] != me['asc']:
                warn('block', 'unreachable', [s['name'], self.asc_names.get(s['asc'], (s['asc'],))[0]])
            if s.get('lock') and s['name'] not in (me.get('unlocked') or []):
                warn('conditional', 'hidden', [s['name']], text=list(s['lock'][:2]), url=s['lock'][2])
            if me.get('level') and (s.get('level') or 0) > me['level']:
                warn('block', 'level', [s['name']], need=s['level'], have=me['level'])
        chosen = {s.get('node') for s in picked}
        for s in picked:
            missing = [n for n in s.get('unlock') or [] if n not in chosen]
            if missing:
                warn('conditional', 'locked', [s['name']], needs=[self.node_names.get(n, n) for n in missing])
        total = sum(s.get('spirit') or 0 for s in picked)
        if total:
            names = [s['name'] for s in picked if s.get('spirit')]
            if me.get('spirit') is not None and total > me['spirit']:
                warn('block', 'spirit', names, total=total, have=me['spirit'])
            else:
                warn('info', 'spirit_total', names, total=total)
        armed = [s for s in picked if self.weapon_needs(s)]
        for i, a in enumerate(armed):
            for b in armed[i + 1:]:
                if not self.weapon_needs(a) & self.weapon_needs(b):
                    skills = a['kind'] == b['kind'] == 'skill'
                    warn('conditional' if skills else 'block', 'weapon', [a['name'], b['name']],
                         weapons=[', '.join(sorted(self.weapon_needs(s))) for s in (a, b)])
        for i, a in enumerate(picked):
            for b in picked[i + 1:]:
                links = [link for link in (self.link(a['id'], b['id']), self.link(b['id'], a['id'])) if link]
                if links and all(link['conflict'] for link in links):
                    warn('block', 'conditions', [a['name'], b['name']], events=list(links[0]['conflict']))
                for link in links:
                    if link['conf'] == 'verify' and not link['conflict']:
                        warn('uncertain', 'damage_not_hit', [a['name'], b['name']], line=link['made']['line'])
        ids = [s['id'] for s in picked]
        if any(x['use'] == 'used' for x in rule.actors(self, ids)):      # metnin istediği eylemi (Attack Hit, Melee, Spell...) yapan skill seçimde var mı
            for s in picked:
                for f in s['facts']:
                    if f.get('act') and (f['rel'] in ('triggers_on', 'fills') or f['event'] in rules.BLASTS and f['rel'] == 'produces') and rule.doer(self, ids, f['act'])[0] == 'missing':
                        warn('conditional', 'no_doer', [s['name']], said=f['act']['said'], line=f['line'])
        for s in picked:                    # düşman Hit'i isteyen, seçimde yalnız Self Hit varsa
            if any(f['event'] == 'enemy_hit' and f['rel'] == 'triggers_on' for f in s['facts']):
                selfers = [o['name'] for o in picked if o is not s and any(f['event'] in ('self_hit', 'self_damage') and f['rel'] == 'produces' for f in o['facts'])]
                if selfers:
                    warn('block', 'self_not_enemy', [s['name'], *selfers])
        states = ('freeze', 'ignite', 'shock', 'power', 'frenzy', 'endurance', 'rage', 'combo', 'glory')
        made = {f['event'] for s in picked for f in s['facts'] if f['rel'] == 'produces'}
        for state in states:
            eaters = [s['name'] for s in picked if any(f['event'] == state and f['rel'] == 'consumes' for f in s['facts'])]
            if len(eaters) > 1:
                warn('risk', 'same_consume', eaters, event=state)
        for s in picked:                    # tükettiklerinden hiçbiri üretilmiyorsa (biri varsa o yeter)
            eats = {state: any(rule.lost(s, f) for f in s['facts'] if f['event'] == state and f['rel'] == 'consumes') for state in states if any(f['event'] == state and f['rel'] == 'consumes' for f in s['facts'])}
            if eats and not made & set(eats):
                hard = [state for state in eats if eats[state]]
                warn('conditional' if hard else 'info', 'no_source' if hard else 'no_bonus', [s['name']], events=hard or list(eats))
        for s in picked:
            if any(f['event'] in ('self_hit', 'self_damage') and f['rel'] == 'produces' for f in s['facts']):
                warn('risk', 'self_cost', [s['name']], stun=any('Stun buildup' in f['line'] for f in s['facts']) or any('Stun buildup' in row for row in s.get('text') or []))
            if s.get('cooldown') and any(f['rel'] == 'triggers_on' for f in s['facts']):
                warn('info', 'cooldown', [s['name']], cooldown=s['cooldown'])
        for a, b in self._cycles(picked):
            warn('risk', 'loop', [a['name'], b['name']], cooldown=max(a.get('cooldown') or 0, b.get('cooldown') or 0))
        order = ('block', 'conditional', 'uncertain', 'risk', 'info')
        return sorted(out, key=lambda row: order.index(row['level']))

    def _cycles(self, picked):
        """İki kaynak birbirini tetikliyorsa (A -> B -> A). Sonsuz hasar demek değildir."""
        def feeds(a, b):
            link = self.link(a['id'], b['id'])
            return bool(link) and link['rel'] == 'triggers_on' and not link['conflict']
        return [(a, b) for i, a in enumerate(picked) for b in picked[i + 1:] if feeds(a, b) and feeds(b, a)]

    # --- tarayıcıya giden hal ---
    def name(self, event, lang):
        return rules.EVENTS[event][2 if lang == 'en' else 1]

    def row(self, line, lang, via=''):
        return [line, self.turkish(line) if lang == 'tr' else '', via]

    def card(self, sid, lang, full=False):
        s = self.sources[sid]
        card = {'id': sid, 'kind': s['kind'], 'name': s['name']}
        for key in ('img', 'icon', 'slug', 'gem', 'node', 'asc', 'slot', 'level', 'spirit', 'weapon', 'cooldown', 'grants', 'type', 'tier', 'base', 'keystone'):
            if s.get(key):
                card[key] = s[key]
        if s.get('asc'):
            card['ascName'], card['cls'] = self.asc_names.get(s['asc'], (s['asc'], ''))
        if s.get('unlock'):
            card['unlock'] = [self.node_names.get(n, n) for n in s['unlock']]
        if s.get('lock'):
            card['lock'] = s['lock'][1 if lang == 'en' else 0]
        if s['kind'] == 'skill' and not s['tier'] and self.granters.get(s['name']):
            card['givers'] = self.granters[s['name']]
        if full:
            card['text'] = [self.row(line, lang) for line in s.get('text') or []]
            card['parts'], card['blasts'] = self.effects(sid, lang), self.blasts(sid, lang)
            card['effects'] = [{'rel': f['rel'], 'event': f['event'], 'name': self.name(f['event'], lang), 'conf': f['conf'], 'owner': f['owner'],
                                'when': self.when(f['when'], lang), 'line': self.row(f['line'], lang, f.get('via', ''))} for f in s['facts']]
        return card

    def when(self, conditions, lang):
        """Koşullar okunur metin olarak: VEYA seçenekleri ' / ' ile, olumsuzlar 'değilken' diye."""
        en = lang == 'en'
        out = []
        for c in conditions:
            text = ' / '.join(self.name(e, lang) for e in c['any'])
            out.append((f'not: {text}' if en else f'şu olmamalı: {text}') if c['not'] else text)
        return out

    def idea(self, idea, lang, me=None):
        """Fikir kartının verisi: ad, tek cümle, koşullar, işlem sırası (flow), uyarılar, kanıt satırları."""
        link, ids = idea['link'], idea['ids']
        a, b = self.sources[ids[0]], self.sources[ids[-1]]
        made, used, en = link['made'], link['used'], lang == 'en'
        start, end = made.get('via') or a['name'], used.get('via') or b['name']
        alone = made['rel'] == 'player'
        warnings = self.localize(self.check(ids, me), en)
        proof = lambda fact, conf, why, when=(): {'line': self.row(fact['line'], lang, fact.get('via', '')), 'conf': conf, 'why': why, 'when': self.when(when, lang)}
        flow = [] if alone else [{'kind': a['kind'], 'text': a['name'], 'id': a['id']}]
        if made.get('via'):
            flow.append({'edge': 'grants', 'kind': 'skill', 'text': made['via']})
        flow += [{'edge': 'requires', 'kind': 'condition', 'text': text} for text in self.when(made['when'], lang)]
        flow.append({'edge': '' if alone else 'produces', 'kind': 'event', 'text': self.name(made['event'], lang),
                     **({} if alone else {'proof': proof(made, made['conf'], ('Its own text creates this.', 'Metninde bunu yarattığı yazıyor.')[not en], made['when'])})})
        if link['event'] != made['event']:
            why = (('The text says "you take damage", not "you take a Hit". Whether it counts as a Hit is not confirmed.', 'Metin "hasar alırsın" diyor, "Hit alırsın" demiyor. Hit sayılıp sayılmadığı doğrulanmadı.') if link['conf'] == 'verify'
                   else ('By definition this also counts as that.', 'Tanımı gereği bu, öteki olay da sayılır.'))[not en]
            flow.append({'edge': 'counts', 'kind': 'event', 'text': self.name(link['event'], lang), 'conf': link['conf'], 'proof': proof(made, link['conf'], why)})
        flow += [{'edge': 'requires', 'kind': 'condition', 'text': text} for text in self.when([c for c in used['when'] if c not in made['when']], lang)]
        flow.append({'edge': link['rel'], 'kind': 'skill' if used.get('via') else b['kind'], 'text': end, 'id': b['id'], 'by': b['name'] if used.get('via') else '',
                     'proof': proof(used, used['conf'], ('Its own text asks for this event.', 'Metni bu olayı istiyor.')[not en], used['when'])})
        flow += [{'edge': 'produces', 'kind': 'event', 'text': self.name(event, lang)} for event in link['results'][:1]]
        extra = [(ids[0] if idea['altSide'] == 'start' else ids[-1])]
        cls = self.relation(link, warnings, ids)
        # Zincir en zayıf halkası kadar güvenilir: doğrulanmamış tek halka bütün fikri deneysel yapar ve kesin bir build adı verilmez.
        status = {'unverified': 'experimental', 'incompatible': 'incompatible', 'conditional': 'conditional', 'conflict': 'conditional', 'missing': 'missing'}.get(cls, 'text')
        if link['conf'] == 'verify':
            status = 'experimental' if status != 'incompatible' else status
        return {'cls': cls, 'status': status, 'boss': not {'kill', 'enemy_dies', 'killing_blow', 'corpse'} & {made['event'], link['event']}, 'ids': ids, 'alt': idea['alt'], 'altSide': idea['altSide'], 'event': link['event'], 'rel': link['rel'], 'conf': link['conf'],
                'title': ('Experimental: needs testing in game' if en else 'Deneysel: oyun içinde doğrulama gerekli') if status == 'experimental' else self.title(idea), 'say': self.say(link, start, end, lang), 'when': self.when(link['when'], lang), 'flow': flow, 'fixed': extra,
                'chips': list(dict.fromkeys([*self.when(link['when'], lang), self.name(made['event'], lang), *(self.name(e, lang) for e in link['results'][:1])])),
                'damage': self.damage_of(b, used) or self.damage_of(a, made), 'warnings': warnings,
                'lines': [self.row(f['line'], lang, f.get('via', '')) for f in ((used,) if alone else (made, used))]}

    @staticmethod
    def localize(warnings, en):
        for row in warnings:
            if isinstance(row.get('text'), list):
                row['text'] = row['text'][1 if en else 0]
        return warnings

    def damage_of(self, source, fact):
        """Kaynağın (ya da verdiği skill'in) metindeki hasar türleri; bilinmiyorsa boş."""
        gem = self.sources.get(self.gem_names.get(fact.get('via', ''), source['id']))
        found = [f['event'][4:].title() for f in (gem or source)['facts'] if f['rel'] == 'produces' and f['event'].startswith('dmg_') and f['event'] != 'dmg_elemental']
        return list(dict.fromkeys(found))[:3]

    def title(self, idea):
        """Kısa ad (oyun terimleri İngilizce kalır): koşul ya da olay + sonuç + ascendancy / silah / ana skill."""
        link = idea['link']
        ends = [self.sources[i] for i in (idea['ids'][0], idea['ids'][-1])]
        word = lambda e: re.sub(r'^(?:While|In) | \(.*\)$', '', rules.EVENTS[e][2])
        first = word(link['when'][0]['any'][0]) if link['when'] and not link['when'][0]['not'] else word(link['event'])
        first = {'Sprinting': 'Sprint', 'Being Hit': 'Counter', 'Maximum Mana': 'Mana Stacking'}.get(first, first)
        result = next((word(e) for e in link['results'] if word(e) != first), '')
        asc = next((self.asc_names.get(s['asc'], ('',))[0] for s in ends if s.get('asc')), '')
        weapon = next((w for s in ends for w in sorted(self.weapon_needs(s))), '')
        main = next((s['name'] for s in reversed(ends) if s['kind'] == 'skill'), ends[-1]['name'])
        return ' '.join(dict.fromkeys(w for w in (first, result, asc or re.sub(r'(One|Two) Hand ', '', weapon) or main) if w))

    def say(self, link, start, end, lang):
        en, made, rel = lang == 'en', link['made'], link['rel']
        when = ', '.join(self.when(made['when'], lang))
        if made['rel'] == 'player':
            name, result = self.name(made['event'], lang), self.name(link['results'][0], lang) if link['results'] else ''
            return (f'“{name}”: {end} works on its own' if en else f'“{name}”: {end} bununla çalışır') + (f' → {result}.' if result else '.')
        event, result = self.name(made['event'], lang), self.name(link['results'][0], lang) if link['results'] else ''
        if start == end:
            return f'{end} creates “{event}” and uses it itself.' if en else f'{end} “{event}” durumunu hem yaratır hem kendisi kullanır.'
        lead = (f'{start} raises your {event} chance' if made['rel'] == 'scales' else f'{start} creates “{event}”' + (f' ({when})' if when else '')) if en else \
            (f'{start} {event} şansını artırır' if made['rel'] == 'scales' else f'{start} “{event}” yaratır' + (f' ({when})' if when else ''))
        verb = {'fills': ('fills its Glory from it', 'bununla Glory doldurur'), 'triggers_on': ('is triggered by it', 'bununla tetiklenir'), 'consumes': ('consumes it', 'onu tüketir'),
                'requires': ('needs it or is stronger with it', 'buna ihtiyaç duyar ya da bununla güçlenir'), 'scales': ('scales with it', 'onunla güçlenir')}[rel][0 if en else 1]
        role = link['used'].get('role')
        if rel == 'consumes' and role in linerules.SPARE:
            result = '' if role == 'bypass' else result
            verb = {'bypass': ('can spend it to skip its cooldown, so you can use it more often', 'bunu harcayıp cooldown\'ını atlayabilir, böylece daha sık kullanılır'), 'optional': ('spends it for an extra effect and works without it too', 'bulursa harcayıp ek etkisini açar, onsuz da çalışır')}[role][0 if en else 1]
        if link['conf'] == 'verify':
            verb = 'may be triggered by it' if en else 'bununla tetiklenebilir'
        return f'{lead}; {end} {verb}' + (f' → {result}.' if result else '.')

    def payload(self, result, lang, me=None):
        """Sorgu sonucunu tarayıcıya hazırlar; kimlikler tek 'cards' sözlüğünde, listeler kısaltılmış."""
        ids = []
        out = dict(result)
        if 'ideas' in result:
            out['ideas'] = [self.idea(i, lang, me) for i in result['ideas']]
            ids += [x for i in out['ideas'] for x in i['ids'] + i['alt']]
        for key in ('groups', 'blockers', 'helps'):
            if key in result:
                out[key] = [{'event': k if key != 'groups' else '', 'rel': k if key == 'groups' else '', 'name': '' if key == 'groups' else self.name(k, lang),
                             'ids': v[:PER_LIST], 'total': len(v)} for k, v in result[key].items()]
                ids += [i for row in out[key] for i in row['ids']]
        if 'facts' in result:
            out['facts'] = [{**row, 'list': [{'id': sid, 'line': self.row(line, lang), 'conf': conf} for sid, line, conf in row['list']]} for row in result['facts']]
            ids += [x['id'] for row in out['facts'] for x in row['list']]
        if out.get('blast'):
            out['blast'] = self.blast_groups(lang)
            ids += [row['id'] for group in out['blast'] for row in group['list']]
        ids += result.get('ids') or []
        cards = {i: self.card(i, lang) for i in dict.fromkeys(ids)}
        if 'id' in result:
            cards[result['id']] = self.card(result['id'], lang, full=True)
        for card in list(cards.values()):
            for giver in card.get('givers') or []:
                cards.setdefault(giver, self.card(giver, lang))
        out['cards'] = cards
        if 'event' in result:
            out['name'] = self.name(result['event'], lang)
        if 'events' in result:
            out['events'] = [{'key': e, 'name': self.name(e, lang)} for e in result['events']]
        return out

    def overview(self, lang):
        en = lang == 'en'
        events = [{'key': key, 'name': row[2] if en else row[1], 'cat': row[0]} for key, row in rules.EVENTS.items() if self.by_event.get(key)]
        used = {s['asc'] for s in self.sources.values() if s.get('asc')}
        return {'version': self.version, 'events': events, 'categories': {k: v[1 if en else 0] for k, v in rules.CATEGORIES.items()},
                'ascendancies': [{'id': a, 'name': n, 'cls': c} for a, (n, c) in self.asc_names.items() if a in used]}
