"""Kombo Keşfi (/kombo): oyundaki parçalardan çok aşamalı zincirler bulur.

Kendi mekanik motoru YOKTUR. Satırı linerules/mechrules okur, bağın çalışıp çalışmadığına conditions + mechanics.Index karar verir;
burada yalnız (1) dizinde olmayan kaynaklar (Rare modu, taban, rune, küçük pasif) aynı okuyucuyla eklenir, (2) her etki "şu olay girer,
şu olay çıkar" diye bir ADIM olur, (3) adımlar yönlü çizgede sınırlı aramayla zincire dizilir, (4) zincir doğrulanır ve açıklanır.
Hazır kombo listesi yoktur; sonuç aynı veri + aynı istek için hep aynıdır. Hasar, DPS ya da fiyat hesaplanmaz.
"""
import copy
import hashlib
import re
from collections import Counter

import combolink
import comborules as book
import comboproof as proof
import comboready
import conditions as rule
import fitrules
import linerules
import mechrules as rules
from discovery import WEAPONS
from levelskill import LevelSkill
from mechanics import CHANCE, DRIVES, clash

ON_KILL = {'kill', 'killing_blow', 'enemy_dies', 'shatter'}
DEEDS = {'hit', 'crit', *ON_KILL}
FIRED = 'fired'
RANK = {'text': 0, 'data': 0, 'rule': 1, 'possible': 1, 'verify': 2, 'old': 2}
FIRES = re.compile(r"\b[Tt]riggers?(?:ed)? (?:a )?(?:Level \(?[\d-]+\)? )?([A-Z][\w'-]*(?: (?:of|the|[A-Z][\w'-]*))*?)(?: Skill)?(?= (?:on|when|if|every|after|while|at|from|against|once)\b|[.,]|$)")
KNOWN = ('Power', 'Frenzy', 'Endurance', 'Charge', 'Rage', 'Glory', 'Corpse', 'Energy', 'Freeze', 'Shock', 'Ignite', 'Chill', 'Mana', 'Life', 'Fire', 'Cold', 'Lightning', 'Elemental', 'Infusion', 'Combo', 'Mark', 'Curse', 'Poison', 'Parried', 'Bleed', 'Armour', 'Broken', 'Fully', 'Electrocut', 'Pin', 'Detonat', 'Decay', 'Heavy')
DEAD = re.compile(r'\bKilling Blow|\b[Kk]ill(?:s|ed|ing)?\b|\bdies?\b|\bon death\b')
TRIGGERISH = re.compile(r'\b[Tt]rigger|\b[Ww]hen(?:ever)? you\b|\bon (?:Kill|Hit|Critical Hit)\b|\bevery [\d.()-]+ (?:seconds?|metres?)\b')
STRONG = book.HURTS - {'dot'}
HURT_ME = ('hit_taken', 'enemy_hit', 'damage_taken')
NOT_ME = re.compile(r"\b(?:[Tt]argets?|[Ee]nem(?:y|ies)|[Bb]lades?|[Cc]rystals?|[Tt]hey|[Ii]t|[A-Z][\w']+s?) (?:[\w-]+ ){0,8}?when Hit\b(?! by (?:an )?[Ee]nem)")      # vurulan sen değilsin
OF_ATTACK = {'fire_projectile', 'use_attack', 'use_slam', 'use_strike', 'hit', 'crit'}
INVOKE = re.compile(r'\bUsing the Invocation\b')
CUTS = re.compile(r'(?<=[.!?])\s+')
CAUSE = re.compile(r',?\s*\b(?:[Ww]hen(?:ever)?|[Ii]f|[Aa]fter|[Ww]hile|[Oo]n(?= (?:[A-Z]|[a-z]+ing\b))|against)\b[^,.;]*')
OWN = re.compile(r'\b(?:[Ee]xpend|[Cc]onsum|[Ss]pend)(?:s|es|e|ing)? (?:all |an? |your |\d+ )*([A-Z][\w\']+(?: [A-Z][\w\']+)*)')
REAL = ('skill', 'support', 'unique', 'passive', 'ascendancy', 'mod', 'base', 'rune')
WEAPON = {'w_bow': 'Bow', 'w_crossbow': 'Crossbow', 'w_wand': 'Wand', 'w_sceptre': 'Sceptre', 'w_staff': 'Staff', 'w_warstaff': 'Quarterstaff', 'w_spear': 'Spear', 'w_sword1': 'One Hand Sword', 'w_sword2': 'Two Hand Sword', 'w_axe1': 'One Hand Axe',
          'w_axe2': 'Two Hand Axe', 'w_mace1': 'One Hand Mace', 'w_mace2': 'Two Hand Mace', 'w_dagger': 'Dagger', 'w_claw': 'Claw', 'w_flail': 'Flail', 'w_talisman': 'Talisman', 'w_trap': 'Trap'}


HANDS = {k: v[2] for k, v in WEAPONS.items()}


def base36(n):
    out = ''
    while True:
        n, r = divmod(n, 36)
        out = '0123456789abcdefghijklmnopqrstuvwxyz'[r] + out
        if not n:
            return out


class Step:
    """Bir parçanın tek işi: `into` olayı girer, `outs` olayları çıkar, `pays` = doğrudan yaptığı şeyler (book.EFFECTS)."""
    __slots__ = ('n', 'sid', 'group', 'into', 'rel', 'fact', 'outs', 'pays', 'hurts', 'line', 'said', 'conf', 'chance', 'when', 'gem', 'worth', 'rate', 'also', 'dead', 'own', 'dies', 'lent')

    def __init__(self, **k):
        for key in self.__slots__:
            setattr(self, key, k.get(key))


def pressed(s, gems):
    """Tuşuna senin bastığın skill: vuranlar ve kısa süreli güçlendirmeler (sıradaki vuruşunu güçlendiren, kaynak harcayan ...). Bir olayın tetiklediği güçlendirme değildir."""
    if s['kind'] != 'skill' or s.get('use') not in ('used', 'buff'):
        return False
    kinds = [e.get('kinds') or [] for e in (gems.get(s.get('gem')) or {}).get('effects') or ()]
    return s['use'] == 'used' or not (kinds and 'Triggered' in kinds[0]) and not re.match(r'(?:Using|When) [^.]*\bTriggers\b', (s.get('text') or [''])[0])


class Field:
    """Dizinin geniş hali: ek kaynaklar ve ek olaylar. Asıl Index değişmez, öteki sayfalar etkilenmez."""

    def __init__(self, ix, tree=None, slots=None, craft=None, bases=(), gems=None):
        self.ix = field = copy.copy(ix)
        field.sources = {k: {**s, 'facts': list(s['facts'])} for k, s in ix.sources.items()}
        field.granters = {k: list(v) for k, v in ix.granters.items()}
        self.unread, self.seen, self.skipped = [], Counter(), {}
        for s in field.sources.values():
            self.seen[s['kind']] += 1
            s['tap'] = pressed(s, gems or {})
        self._more(tree or {}, slots or {}, craft or {}, bases)
        for s in field.sources.values():
            s['facts'] = [f for f in s['facts'] if not (f['event'] in HURT_ME and f['rel'] == 'triggers_on' and NOT_ME.search(f.get('said') or f['line']) and not re.search(r'\byou(?: are|\'re| have been)? Hit\b', f.get('said') or f['line']))]
            s['facts'] += self._extra(s)
        field.by_event = {}
        for sid, s in field.sources.items():
            for f in s['facts']:
                field.by_event.setdefault(f['event'], {}).setdefault(f['rel'], {}).setdefault(sid, []).append(f)

    def _more(self, tree, slots, craft, bases):
        """Rare modları (en üst kademe), taban eşya satırları, rune'lar ve küçük pasifler. Olay bağı kurmayan satır düğüm olmaz; sayısı tanıya yazılır."""
        def add(sid, kind, name, lines, **extra):
            self.seen[kind] += 1
            facts = self.ix.reads(lines)
            source = {'id': sid, 'kind': kind, 'name': name, 'facts': facts, 'version': self.ix.version, 'text': lines, 'grants': [], 'img': '', **extra}
            if kind == 'base':
                for line in lines:
                    m = re.match(r'Grants Skill: (?:Level \(?[\d-]+\)? )?(.+)$', line)
                    if m:
                        source['grants'].append(m.group(1).strip())
                        self.ix.granters.setdefault(m.group(1).strip(), []).append(sid)
            if source['grants'] or self._extra(source) or any(f['rel'] in DRIVES or f['rel'] == 'produces' and f['event'] not in rules.BROAD for f in facts):
                self.ix.sources[sid] = source
            else:
                self.skipped[kind] = self.skipped.get(kind, 0) + 1
        mods = {}
        for slot, row in slots.items():
            for mod in row.get('mods') or ():
                top = mod['tiers'][-1] if mod.get('tiers') else None
                if top:
                    mods.setdefault(top['text'], []).append((slot, top.get('lvl') or 0))
        for text, where in sorted(mods.items()):
            add('mod:' + hashlib.md5(text.encode()).hexdigest()[:8], 'mod', text, [x for x in text.split('\n') if x], slots=[w[0] for w in where], level=min(w[1] for w in where))
        for b in bases:
            if b.get('lines'):
                add('base:' + b['name'], 'base', b['name'], list(b['lines']), type=b.get('type') or '', slot=b.get('slot') or '', level=b.get('level') or 0, img=b.get('img') or '')
        for x in craft.get('items') or ():
            if x.get('group') == 'augment':
                for n, d in enumerate(x.get('details') or ()):
                    add(f'rune:{x["name"]}:{n}', 'rune', x['name'], list(d['lines']), slots=d['slots'], level=x.get('level') or 0)
        known = {s.get('node') for s in self.ix.sources.values()}
        for key, node in (tree.get('nodes') or {}).items():
            if node.get('s') and key not in known and node.get('t') in ('small', 'notable', 'keystone', 'jewel', 'mastery'):
                add('node:' + key, 'ascendancy' if node.get('a') else 'passive', node['n'], list(node['s']), node=key, asc=node.get('a') or '', icon=node.get('i') or '')

    def _extra(self, s):
        """Sözlükteki ek olaylar: metin bekliyorsa `triggers_on`, oyun verisi yaptığını söylüyorsa `produces`."""
        out, whole = [], s['kind'] in ('skill', 'support')
        have = {(f['rel'], f['event']) for f in s['facts']}
        for line, sentence, eff, when in self.ix._sentences(s.get('text') or []):
            waits = [(e, p) for e, (_, _, _, p, _) in book.EVENTS.items()] + book.MORE
            for event, pattern in waits:
                if ('triggers_on', event) in have or not pattern.search(sentence) or re.search(r'\b[Cc]annot\b', sentence):
                    continue
                owner = next((who for p, who in rules.OWNERS if p.search(sentence)), 'player')
                f = {**self.ix._fact('triggers_on', event, line, eff=eff, when=when, owner='player' if owner == 'enemy' else owner), 'said': sentence, 'role': 'trigger', 'extra': True, 'need': rule.need(sentence) if owner != 'minion' else []}
                act = rule.act(sentence, event)
                if act:
                    f['act'] = act
                out.append(f)
        text, types = '\n'.join(s.get('text') or []), set().union(*s.get('scope') or [()]) if s['kind'] == 'skill' else set()
        for event, (_, _, _, _, who) in book.EVENTS.items():
            how, _, what = who.partition(':')
            made = None
            if s.get('tap'):
                made = how == 'scope' and what in types or how == 'type' and (s['type'] == what or what == 'any')
            if how == 'text' and s['kind'] == 'skill':
                made = bool(book.MAKES_BY_TEXT[what].search(text))
            if how == 'eats':
                ate = next((f for f in s['facts'] if f['rel'] == 'consumes' and f['event'] in what.split(',') and f['conf'] == 'text'), None)
                made = bool(ate)
            if made:
                row = ate if how == 'eats' else None
                out.append({**self.ix._fact('produces', event, row['line'] if row else (s.get('text') or [''])[0], 'text' if row else 'rule' if how == 'text' else 'data', eff=row['eff'] if row and not whole else '0.0', owner=row['owner'] if row else 'player'),
                            'said': row.get('said') or row['line'] if row else '', 'extra': True, **({'eats': what.split(',')} if row else {})})
        if s['kind'] == 'skill' and s.get('use') != 'persistent':
            for line, sentence, eff, when in self.ix._sentences(s.get('text') or []):
                m = book.EMPOWERS.search(sentence)
                what = m.group('what') if m else ''
                act = rule.act('with ' + re.sub(r'^(?:%s) ' % '|'.join(book.NARROW), '', what[0].upper() + what[1:])) if what else None
                if act:
                    off = [x or y for row in (s.get('text') or []) for x, y in book.NOT_EMPOWERED.findall(row)]
                    out.append({**self.ix._fact('produces', 'empowered', line, 'text', eff='0.0', when=when), 'said': sentence, 'extra': True, 'act': act, 'narrow': next((w for w in book.NARROW if what.startswith(w)), ''), 'off': off})
                    break
        return out

    def name(self, event, lang):
        row = book.EVENTS.get(event)
        return row[2 if lang == 'en' else 1] if row else self.ix.name(event, lang)


class Finder:
    def __init__(self, engine, bench, tree, slots, craft, bases, fit=None, terms=()):
        self.d, self.bench, self.fit = engine, bench, fit or {}
        self.field = Field(engine.ix, tree, slots, craft, bases, engine.gems)
        self.ix, self.sources = self.field.ix, self.field.ix.sources
        self.nodes = {k: v for k, v in (tree.get('nodes') or {}).items()}
        self.base_at = {b['name']: (b.get('req') or {}).get('level') or 0 for b in bases}
        self.terms = {t.get('term') or t.get('name'): t.get('text') or '' for t in terms}
        self.types = {}                                       # skill kimliği -> [(oyun türleri, minion türleri)]
        for gid, row in self.fit.items():
            if row.get('active'):
                self.types['gem:' + gid] = [(set(t), set(m)) for t, m, *_ in row['active']]
        self.holds = {'gem:' + gid: row['holds'] for gid, row in self.fit.items() if row.get('holds')}
        self.steps, self.by_in, self.by_sid, self.by_out = [], {}, {}, {}
        self.memo, self.cut, self.sample = {}, Counter(), {}
        for sid in sorted(self.sources):
            s = self.sources[sid]
            if self.ix.current(sid) and (s['kind'] != 'skill' or s.get('tier') or self.givers(sid)):
                for step in self._steps(s):
                    step.n = len(self.steps)
                    self.steps.append(step)
                    self.by_in.setdefault(step.into, []).append(step)
                    self.by_sid.setdefault(sid, []).append(step)
                    for e in step.outs:
                        self.by_out.setdefault(e, []).append(step)
        self.events = sorted({e for st in self.steps for e in (*st.outs, st.into) if e} | set(book.ACTS))
        self.common = Counter((st.into, e) for st in self.steps for e in (st.outs or ['']))
        self.stamp = hashlib.md5(('rules' + book.RULES + '|').encode() + '|'.join(f'{s.sid}{s.group}{s.into}{",".join(sorted(s.outs))}' for s in self.steps).encode()).hexdigest()[:5]
        self.cache = {}
        self.bench_fold = str.lower
        self.names, self.legacy, self.ready = combolink.Names(self.sources, self.by_sid), combolink.Legacy(), comboready.Ready(self)      # server.py eşya ve hasar danışmanını bağlar
        self.arts = {}

    # ---------- adımlar ----------
    def givers(self, sid):
        return self.ix.granters.get(self.sources[sid]['name'], ())

    def fired(self, line):
        """Satırın adını verip tetiklediği skill ("Trigger X on Kill"); listede yoksa None."""
        for m in FIRES.finditer(line):
            gem = self.sources.get(self.ix.gem_names.get(m.group(1).strip(), ''))
            if gem and gem['kind'] == 'skill':
                return gem
        return None

    def called(self, s):
        """Skill'i veren satır onu bir olayla mı başlatıyor ("Trigger X on Critical Hit")? O zaman kendi kendine başlamaz."""
        return any(re.search(rf'[Tt]rigger\w* (?:Level \(?[\d-]+\)? )?{re.escape(s["name"])}', line) for g in self.givers(s['id']) for line in self.sources.get(g, {}).get('text') or ())

    @staticmethod
    def hits(s):
        return s['type'] in ('Attack', 'Spell') and any(f['event'] == 'hit' and f['rel'] == 'produces' for f in s['facts'])

    def deals(self, s):
        return s['kind'] == 'skill' and (self.hits(s) or any(f['rel'] == 'produces' and (f['event'].startswith('dmg_') or f['event'] in rules.BLASTS) for f in s['facts']))

    def _steps(self, s):
        """Kaynağın adımları. Gem tek bir iştir; eşya ve pasifte her satır ayrı iştir: iki satır birbirinin koşulunu ödünç almaz."""
        whole, groups = s['kind'] in ('skill', 'support'), {}
        for f in s['facts']:
            if f.get('via') or f['event'] == 'trigger' or f['owner'] != 'player' and s['kind'] not in ('skill', 'support'):
                continue                                      # verilen skill kendi adıyla ayrı adımdır (givers)
            if f['rel'] in DRIVES and s.get('tags') and f['line'] == ', '.join(s['tags']) and not (f['event'] == 'detonate' and s['kind'] == 'skill' and s.get('use') == 'used'):
                self.no('tag', s, f['line'])                  # etiket olay değildir: "Detonator" yazan skill patlatabilir, patlayanla başlamaz
                continue
            groups.setdefault('' if whole else f['eff'].split('.')[0], []).append(f)
        for group, facts in sorted(groups.items()):
            ins, outs = {}, {}
            for f in facts:
                if f['rel'] in DRIVES and f['event'] not in rules.BROAD - {'hit'} and f['conf'] != 'possible':
                    old = ins.get(f['event'])
                    if not old or DRIVES.index(f['rel']) < DRIVES.index(old['rel']):
                        ins[f['event']] = f
                elif f['rel'] == 'produces' and f['conf'] != 'possible' and (f['event'] not in rules.BROAD):
                    outs.setdefault(f['event'], f)
                    for e, conf in rules.IMPLIES.get(f['event'], ()):
                        outs.setdefault(e, {**f, 'conf': conf})
            lines = list(dict.fromkeys(f['line'] for f in facts)) if not whole else s.get('text') or []
            text = '\n'.join(lines)
            gem = s if s['kind'] == 'skill' else self.fired(text)
            body = '\n'.join(gem['text']) if gem and gem is not s else text
            if gem and gem is not s:
                for f in gem['facts']:
                    if f['rel'] == 'produces' and f['conf'] in ('text',) and f['event'] not in rules.BROAD and f['event'] not in book.EVENTS:
                        outs.setdefault(f['event'], f)
            said = [x for x in re.split(r'(?<=\.)\s+|\n', body if gem and gem is not s else text) if not re.search(r'^(?:Cannot|Can only|Supports? (?!.*[Tt]rigger))', x) or whole and s['kind'] == 'support']
            paid = lambda rows: [k for k, (_, _, p) in book.EFFECTS.items() if any(self._pays(k, p, x) for x in rows)]
            pays, used = paid(said), self.manual(s)
            mine = {f['event'] for f in facts if f['rel'] == 'produces' and f['conf'] != 'possible'} | ({'mark'} if s['kind'] == 'skill' and any('Mark' in t for t in s.get('scope') or ()) else set())
            for e in [e for e in ins if s['kind'] == 'skill' and (e in mine or used and e in ('hit', 'crit', 'attack'))]:      # kendi yaptığını kendisi kullanıyor: dışarıdan bir halka beklemez
                ins.pop(e)
            deaths = {f.get('said') or f['line'] for f in facts if f['rel'] == 'triggers_on' and f['event'] in ON_KILL}
            for e in [e for e, f in ins.items() if e not in ON_KILL and f['rel'] == 'requires' and (f.get('said') or f['line']) in deaths]:
                ins.pop(e)                                     # "Shattering an enemy with an Attack Hit": Freeze yetmez, etkiyi o öldürme başlatır
            for f in [f for f in ins.values() if f['event'] == 'presence' and not re.search(r'\b[Ee]nem\w+ (?:in|enter\w*|within) your Presence', f.get('said') or f['line'])]:
                ins.pop(f['event'])
            for f in ins.values():                             # "enemy Poisoned by ... dies": Poison şarttır
                for word, e in linerules.ON_ENEMY.items():
                    if e != f['event'] and f['rel'] == 'triggers_on' and re.search(rf'\b{word}\b', f.get('said') or '') and not any(e in row for row in f.get('need') or ()) and not re.search(rf'\b(?:or|and) {word}\b|\b{word},? (?:or|and)\b', f['said']):
                        f['need'] = [*(f.get('need') or []), [e]]
            for e in ('mark', 'curse') if s['kind'] == 'support' else ():      # "Supports Mark Skills": support Mark koymaz
                if e in outs and re.search(r'\b(?:Mark|Curse) Skills|\bMarks?\b(?=[^.]*Activat)', outs[e].get('said') or outs[e]['line']):
                    outs.pop(e)
            for e in {e for f in ins.values() for row in f.get('need') or () for e in row} & set(outs):      # "Poisoned düşman ölünce": Poison şarttır, sonuç değil
                outs.pop(e)
            for e in set(ins) & set(outs):                    # aynı şeyi hem bekleyip hem üretiyorsa çıkış sayılmaz (kendi kendini beslemez)
                if e not in rules.BLASTS:
                    outs.pop(e)
            hurts = bool(gem and self.deals(gem) or set(outs) & rules.BLASTS or re.search(r'\bdeal(?:s|ing)? (?:[\w%()-]+ ){0,8}[Dd]amage\b', text) and not whole)
            strikes = gem and self.deals(gem)
            for e in ('hit', 'crit') if strikes and self.hits(gem) else ():
                outs.setdefault(e, {'event': e, 'line': '', 'said': '', 'conf': 'data' if e == 'hit' else 'possible', 'eff': '', 'when': [], 'owner': 'player', 'rel': 'produces', 'deed': True})
            for e in sorted(ON_KILL - {'shatter'} - (set() if not strikes or self.hits(gem) else {'killing_blow'})) if strikes or set(outs) & rules.BLASTS else ():      # Killing Blow yalnız Hit'ten olur (oyun sözlüğü)
                outs.setdefault(e, {'event': e, 'line': '', 'said': '', 'conf': 'possible' if strikes else 'verify', 'eff': '', 'when': [], 'owner': 'player', 'rel': 'produces', 'deed': True})
            late = bool(strikes and not self.hits(gem) and any(DEAD.search(x) and set(paid([x])) & book.HURTS for x in said))
            if strikes and gem.get('type') == 'Minion':
                for e in ON_KILL - {'enemy_dies'}:
                    if outs.get(e, {}).get('deed'):
                        outs.pop(e)
                if 'enemy_dies' in outs:
                    outs['enemy_dies']['owner'] = 'minion'
            lent = bool(used and s['kind'] == 'skill' and s.get('use') == 'buff' and outs.get('empowered', {}).get('act'))
            for e, f in list(outs.items()):                    # vuruş, patlama ve durum güçlendirilen skill'indir: bu skill onları tek başına yapmaz
                said_ = f.get('said') or f['line']
                if e == 'empowered' or e in rule.STORES or not (lent and (f.get('deed') or e in rules.BLASTS or e in OF_ATTACK or 'Empower' in said_) or e in rules.BLASTS and book.EMPOWERS.search(said_)):
                    continue
                other = None if lent else next((o for o in facts if o['event'] == e and o['rel'] == 'produces' and o['conf'] != 'possible' and not book.EMPOWERS.search(o.get('said') or o['line'])), None)
                outs.pop(e)
                if other:
                    outs[e] = other
            hurts = hurts and not lent
            for e in set(outs) & set(rule.STORES) if s['kind'] == 'skill' else ():      # açıklama "kazanırsın" der, sayı satırı bunun şans olduğunu söyler
                odds = next((m for t in s.get('text') or () for m in [re.search(book.ODDS % re.escape(self.label(e, 'en')), t)] if m and not (float(m['pct']) >= 100 and not m['per'])), None)
                if odds:
                    outs[e] = {**outs[e], 'odds': {'pct': float(odds['pct']), 'per': odds['per'] or '', 'over': bool(odds['over']), 'line': odds.string}}
            if gem and 'Totem' in (gem.get('tags') or ()):     # saldıran sen değil, Totem'dir
                for e in ('use_attack', 'fire_projectile', 'use_slam', 'use_strike', 'cast_spell'):
                    if outs.get(e, {}).get('extra'):
                        outs.pop(e)
            if 'freeze' in outs and strikes and self.hits(gem):
                outs.setdefault('shatter', {'event': 'shatter', 'line': outs['freeze']['line'], 'said': outs['freeze'].get('said') or '', 'conf': 'possible', 'eff': '', 'when': [], 'owner': 'player', 'rel': 'produces', 'deed': True})
            if s['kind'] == 'skill' and s['id'] in self.holds:
                outs = {FIRED: {'event': FIRED, 'line': text.split('\n')[0], 'said': text.split('\n')[0], 'conf': 'text', 'eff': '', 'when': [], 'owner': 'player', 'rel': 'produces'}}
                pays, hurts = ['mirage'], False
            if s['kind'] == 'support' and not (s['id'] and (ins and (pays or outs))):
                continue
            entries = [('', None)] if self.manual(s) and not any(f['rel'] in ('consumes', 'requires') and rule.needed(f) and f['event'] not in rules.BROAD for f in ins.values()) else []
            if s['kind'] == 'skill' and s['id'] not in self.holds:
                entries.append((FIRED, None))
            pulse = next((x for x in said if re.search(r'\bevery [\d.()-]+ seconds?\b|\b(?:regularly|periodically)\b', x) and set(paid([x])) & book.HURTS), '')
            if s['kind'] == 'skill' and (s.get('use') == 'persistent' or s.get('use') == 'triggered' and not self.called(s)) and not ins and pulse:
                ins = {'auto': {'event': 'auto', 'rel': 'triggers_on', 'line': pulse, 'conf': 'text', 'eff': '', 'when': [], 'owner': 'player'}}
            entries += sorted(ins.items())
            for event, f in entries:
                if f and f['rel'] == 'requires' and s['kind'] != 'skill' and not (set(pays) - {'speed', 'heal', 'guard', 'control', 'dot'} or outs):
                    continue                                   # "Frozen düşmana daha çok hasar" bir aşama değil, güçlendirmedir
                if f and s['kind'] not in ('skill', 'support') and not pays and not outs:
                    continue
                sentence = f and (f.get('said') or f['line']) or (lines[0] if lines else '')
                got, gives, harm = pays, {k: v for k, v in outs.items() if (k != event or k in rules.BLASTS) and (not v.get('eats') or event in v['eats'])}, hurts
                if late and event not in ON_KILL:              # hasarı yalnız bir ölümden doğuyor: ilk ölümü bu parça başlatamaz
                    gives = {k: v for k, v in gives.items() if not v.get('deed')}
                if event == 'detonate' and s['kind'] == 'skill':  # Detonator: iş, senin bıraktığın nesnenin patlamasıdır; bu adım başka bir şey başlatmaz
                    got, harm, gives = ['blast'], True, {}
                elif used and f and not rule.needed(f):          # skill'i zaten sen kullanıyorsun: bu olay yalnız kendi cümlesindeki işi ekler
                    got = paid([sentence])
                    harm = bool(set(got) & book.HURTS)
                    gives = {k: v for k, v in gives.items() if v.get('eats') or v.get('said') == sentence or v.get('deed') and k in ON_KILL and 'blast' in got or k == 'empowered' and lent and f['rel'] in ('consumes', 'requires')}      # kaynağı harcayarak kullanmak da kullanmaktır
                    if not got and not gives:
                        continue
                also = [(x['event'], x.get('said') or x['line']) for x in facts if s['kind'] != 'skill' and f and x is not f and (x.get('said') or x['line']) == sentence and (f['rel'] in ('triggers_on', 'fills') and x['rel'] in ('consumes', 'requires') and x.get('role') not in ('optional', 'bypass', 'damage'))
                        and x['event'] not in rules.BROAD | {'corpse'} and x['owner'] == 'player']      # aynı cümle iki şeyi birden istiyor: "Consume the Parried Debuff on Hit"
                chance = bool(CHANCE.search(sentence)) and not re.search(r'\b100% chance', sentence)
                own = OWN.search(sentence) if event not in ('', FIRED) else None
                yield Step(lent=lent, dies=late, own=own.group(1) if own and not own.group(1).startswith(KNOWN) else '', also=also, dead=bool(DEAD.search(sentence)) or s['kind'] == 'skill' and any(x['event'] == 'corpse' and x['rel'] in ('consumes', 'requires') and x.get('role') not in ('optional', 'bypass') for x in s['facts']) and event != 'corpse' or s['kind'] == 'skill' and bool(re.search(r'\b(?:[Aa]|[Tt]arget(?:ed)?|[Nn]earby) Corpses?\b', (lines or [''])[0])),
                           sid=s['id'], group=group, into=event, rel=f['rel'] if f else 'use', fact=f, outs=gives, pays=got, hurts=harm, line=f['line'] if f else sentence, said=sentence,
                           conf=RANK.get(f['conf'], 1) if f else 0, chance=chance, when=(f or {}).get('when') or [], gem=gem['id'] if gem else '', rate=next((m.group(0) for row in text.split('\n') for m in book.RATE.finditer(row)), ''),
                           worth=(3 if f and f['rel'] == 'triggers_on' else 1) + 2 * bool(set(got) & book.HURTS) + bool(gives) + (s['kind'] in ('unique', 'skill')) + bool(gem and gem is not s) - 2 * (s['kind'] in ('mod', 'rune')))

            if used and s['kind'] == 'skill' and self.hits(s) and 'Totem' not in s['tags']:      # aynı skill, başka bir skill'in güçlendirdiği vuruş olarak
                yield Step(own='', also=[], dead=False, dies=False, sid=s['id'], group=group, into='empowered', rel='empowers', outs={k: v for k, v in outs.items() if v.get('deed')}, pays=pays, hurts=hurts, line=lines[0], said=lines[0], conf=0, chance=False, when=[], gem=s['id'], rate='', worth=1,
                           fact={'event': 'empowered', 'rel': 'empowers', 'owner': 'player', 'line': lines[0], 'said': lines[0], 'conf': 'data', 'eff': '', 'when': [], 'extra': True})

    @staticmethod
    def _pays(key, pattern, sentence):
        m = pattern.search(CAUSE.sub('', sentence))
        if not m or re.search(r'\b[Cc]annot\b|\b[Rr]efresh|\bno longer\b|\bNo \w+ (?:Regeneration|Recovery)', sentence):
            return False
        if key == 'bolt' and re.search(r'charged by|if a |\bcan Chain to\b', sentence) or key == 'control' and re.search(r'^Consumes?\b|\b(?:chance to|build ?up)\b', sentence):
            return False
        if key in ('charge', 'heal', 'guard', 'speed') and (re.search(r'\b(?:reduced|less|[Ll]ose)\b', sentence) or re.search(r'^\d+%? (?:increased|chance|to)|^\(', sentence) and key != 'charge'):
            return False
        return not (key in ('control', 'dot', 'minion') and re.search(r'\b(?:increased|more|against|to) (?:[\w ]+ )?(?:Damage|Magnitude|Duration|Buildup)\b', sentence))

    # ---------- halkalar ----------
    def edge(self, a, b, event, auto=False):
        """a'nın `event` çıkışı b'nin girişine oturuyor mu: None ya da {'rank', 'why', 'rel', 'when', 'made', 'used', 'code'}. auto: a kendiliğinden (tetiklenerek) çalıştı."""
        key = (a.n, b.n, event, auto)
        if key not in self.memo:
            if len(self.memo) > 400000:
                self.memo.clear()
            self.memo[key] = self._edge(a, b, event, auto)
        return self.memo[key]

    @staticmethod
    def manual(s):
        """Bu skill'in tuşuna sen mi basarsın (pressed; kaynak kurulurken bir kez hesaplanır)."""
        return bool(s.get('tap'))

    def no(self, code, a=None, b=None):
        """Eleme: sayılır, her nedenin ilk gerçek örneği tanıda gösterilir."""
        self.cut[code] += 1
        if code not in self.sample and a is not None:
            name = lambda v: v if isinstance(v, str) else (self.sources[v.sid] if isinstance(v, Step) else v)['name'].split('\n')[0][:80]
            self.sample[code] = (name(a), name(b), (b.said or '')[:200] if isinstance(b, Step) else '')
        return None

    def _edge(self, a, b, event, auto):
        x, y = self.sources[a.sid], self.sources[b.sid]
        made = a.outs.get(event)
        if not made or a.sid == b.sid:
            return None
        if event == FIRED:
            return self._holds(x, y, b)
        used, gem = b.fact, self.sources.get(a.gem)
        if used is None or b.into != event:
            return None
        text = used.get('said') or used['line']
        if book.DAMAGING.search(text) and not auto and not self.hits(gem or x):
            return self.no('act', a, b)                       # "damaging Skill" istiyor, bu skill hasar vermiyor
        for word, e in linerules.ON_ENEMY.items():             # "Chilled Ground" zemindir, Chill'li düşman değil
            ground = f'{word} Ground'
            if e == event and ground in text and word not in text.replace(ground, '') and ground not in (made.get('said') or made['line']):
                return self.no('act', a, b)
        asked = {t for way in (used.get('act') or {}).get('ways') or () for t in way}
        if event == 'empowered':
            return self._empowers(a, b, x, y, made, used, auto)
        if a.into == 'empowered' and 'empowered' not in asked:
            return None                                       # güçlendirme istemeyen parça için bu halka gereksizdir
        if asked & {'empowered', 'boosted'} and not (a.into == 'empowered' and 'boosted' not in asked):
            return self.no('qualifier', a, b)
        by_host = bool(asked & {'empowered'} and re.search(r'Empowered by Supported', used.get('said') or ''))
        if auto and event in book.NEEDS_USE:
            return self.no('not_use', a, b)
        if auto and self.energy(y) and event in DEEDS | {'freeze', 'shock', 'ignite', 'chill'}:
            return self.no('energy', a, b)
        if auto and book.BY_HAND.search(b.line):
            return self.no('by_hand', a, b)
        if y['kind'] == 'support':
            host = x                                           # eşyanın kendiliğinden tetiklediği skill'e support takılmaz
            if host['kind'] != 'skill' or y['gem'] not in host['supports'] and not by_host:
                return self.no('support', a, b)
        elif x['kind'] != 'support' and not self.pair(x, y):
            return None
        rank, why, when = max(RANK.get(made['conf'], 1), b.conf), [], []
        link = None
        if made.get('deed') or event in DEEDS:
            if used['owner'] != 'player':
                return self.no('owner', a, b)
            if not gem:
                if made['conf'] != 'verify':
                    return self.no('doer', a, b)
                why.append('blast')
            elif used.get('act'):
                got = rule.fulfils(self.ix, {**gem, 'use': 'used', 'empowered': a.into == 'empowered'}, used['act'])
                if gem['type'] == 'Spell' and 'Attack' in gem['tags'] and all('spell' in way for way in used['act']['ways']):      # Spell ile kullanılır ama Attack etiketlidir: vuruşu Spell vuruşu sayılmaz
                    return self.no('act', a, b)
                if got == 'missing':
                    return self.no('act', a, b)
                if got == 'maybe':
                    rank = max(rank, 1)
            if made.get('owner') == 'minion' and re.search(r'\b[Yy]ou\b', used.get('said') or used['line']):
                return self.no('owner', a, b)
            if gem and event in DEEDS and 'Totem' in (gem.get('tags') or ()) and re.search(r'\byou\b', used.get('said') or used['line']):
                rank, why = 2, [*why, 'actor']
            if event in DEEDS - {'hit'}:
                rank = max(rank, 1)
                why.append('kill' if event in ON_KILL else 'crit')
        else:
            if made['owner'] != used['owner'] and event not in rules.SHARED:
                return self.no('owner', a, b)
            if gem and gem is not x:                           # etkiyi yapan, parçanın tetiklediği skill
                link = self.ix.link(gem['id'], b.sid, event)
            else:
                link = self.ix.link(a.sid, b.sid, event)
            if not link and not made.get('extra') and not used.get('extra'):
                return self.no('refused', a, b)
            if link and link['conflict']:
                return self.no('conflict', a, b)
            if link:
                rank = max(rank, RANK.get(link['conf'], 1), 1 if link['when'] or link['gaps'] else 0)
            if event in rules.PRIVATE and rule.private(x, made):
                return self.no('private', a, b)
            if self.luck(event, made) and event not in rule.BUILDS:
                rank, why = max(rank, 1), [*why, 'ailment']
            if event in rule.BUILDS:
                rank = max(rank, 1)
                why.append('buildup')
        if re.search(r'\b[Bb]uild ?up\b', made.get('said') or '') and not made.get('deed') and 'buildup' not in why:
            rank, why = max(rank, 1), [*why, 'buildup']
        if book.ALSO.search(text):
            rank, why = max(rank, 1), [*why, 'extra']
        if made.get('said') and made['said'] != a.said and not made.get('deed') and (CAUSE.search(made['said']) or re.search(r'\bthat are\b|\bonce\b|\bdestroyed\b|\bHeavy Stunn?(?:ed|ing|s)\b|\bPrimed\b', made['said'])) and event != FIRED:
            rank, why = max(rank, 1), [*why, 'then']           # çıkış, parçanın başka bir cümlesindeki kendi şartına bağlı
        if not made.get('deed') and a.into not in ON_KILL and event not in ON_KILL and made.get('said') and re.search(r'\b[Ww]hen they die\b|\bon death\b|\bslain\b|\b[Ww]hen (?:it|the target|the enemy) dies\b', made['said']):
            rank, why = max(rank, 1), [*why, 'after']         # çıkış bir ölümün sonucu: önce bir düşman ölmeli
        if event in ON_KILL and book.EXTRA.search(used.get('said') or ''):
            rank, why = max(rank, 1), [*why, 'extra']
        if clash(made.get('when') or [], used.get('when') or []) and event not in rules.LASTING:
            return self.no('conflict', a, b)
        when = [*(made.get('when') or []), *(used.get('when') or [])]
        if when:
            rank, why = max(rank, 1), [*why, 'when']
        if a.chance and made.get('line') == a.line or b.chance or CHANCE.search(made.get('said') or '') or made.get('odds'):
            rank, why = max(rank, 1), [*why, 'chance']
        if auto and event in DEEDS and b.rel == 'triggers_on' and (self.fired(b.line) or y['kind'] == 'skill'):
            rank, why = 2, [*why, 'again']                     # tetiklenen skill'in başka bir tetiği başlattığını metin açıkça söylemiyor
        how = b.rel
        if event == 'detonate' and used['line'] == ', '.join(y.get('tags') or ()):
            how, rank, why = 'detonates', max(rank, 1), [*why, 'detonate']      # nesneyi sen patlatırsın
        elif self.manual(y) and b.rel in ('triggers_on', 'requires'):
            how = 'adds' if b.rel == 'triggers_on' else 'opens'
        many = re.search(r'\b(?:[Cc]onsumes?|[Rr]equires?) (\d+)\b', b.said or '') if b.rel in ('consumes', 'requires') else None
        if b.rel == 'fills' or event == 'glory' or many and int(many.group(1)) > 1:
            why.append('fills')
        if self.energy(y):
            why.append('energy')
        if b.own:
            rank, why = max(rank, 1), [*why, 'own']
        if used['rel'] in ('consumes', 'requires') and used.get('role') in ('optional', 'bypass'):
            why.append(used['role'])
        elif used.get('role') == 'open':
            rank, why = max(rank, 1), [*why, 'open']
        return {'rank': rank, 'why': list(dict.fromkeys(why)), 'rel': how, 'by_host': by_host, 'when': when, 'made': made, 'used': used, 'event': event}

    def _empowers(self, a, b, x, y, made, used, auto):
        """a, b'yi güçlendirebilir mi: cümlenin saydığı türler + "Cannot Empower ..." satırları."""
        if auto and a.into != FIRED or not made.get('act') or y['kind'] != 'skill' or not self.pair(x, y):
            return None
        got, tags = rule.fulfils(self.ix, y, made['act']), y.get('tags') or ()
        if got == 'missing' or any(o in tags or o == 'Cooldown' and y.get('cooldown') for o in made.get('off') or ()) or made.get('narrow') in ('Repeatable', 'Cascadable') and made['narrow'] not in tags:
            return self.no('act', a, b)
        why = ['empowered', *(['narrow'] if got == 'maybe' or made.get('narrow') == 'Mana-costing' else []), *(['then'] if CAUSE.search(made['said']) else [])]
        return {'rank': 1 if len(why) > 1 or made.get('when') else 0, 'why': why, 'rel': 'empowers', 'by_host': False, 'when': made.get('when') or [], 'made': made, 'used': used, 'event': 'empowered'}

    @staticmethod
    def luck(event, made):
        """Düşmandaki durum şansa ya da birikime mi bağlı: metin "always" demiyorsa kesin sayılmaz."""
        return event in rule.BUILDS or event in ('shock', 'ignite', 'poison', 'bleed', 'electrocute') and not re.search(r'\b(?:[Aa]lways|100%|everything|[Aa]ll)\b', made.get('said') or made['line'])

    def energy(self, s):
        return s['kind'] == 'skill' and any(book.GAIN.search(x) for x in s.get('text') or ())

    def _holds(self, meta, gem, step):
        """Meta gem'in yuvası bu skill'i alır mı (oyun verisindeki tür kuralı) ve skill orada çalışabilir mi."""
        if step.into != FIRED or gem['kind'] != 'skill' or not gem.get('tier') or gem['id'] in self.holds:
            return self.no('meta', meta, gem) if gem['id'] in self.holds else None
        for require, exclude, _, fires in self.holds[meta['id']]:
            for types, minion in self.types.get(gem['id'], ()):
                if (not require or fitrules.matches(require, types, minion)) and not (exclude and fitrules.matches(exclude, types)):
                    if fires and 'Channel' in types:
                        return self.no('channel', meta, gem)
                    if gem.get('use') != 'used':
                        return self.no('holds', meta, gem)
                    return {'rank': 0, 'why': ['socket' if fires else 'proxy'], 'rel': 'triggers_on', 'when': [], 'made': {'line': meta['text'][0], 'said': meta['text'][0], 'conf': 'text'}, 'used': {'line': gem['text'][0] if gem['text'] else '', 'conf': 'data'}, 'event': FIRED}
        return self.no('holds', meta, gem)

    def pair(self, x, y):
        """İki parça aynı karakterde olabilir mi: yuva, silah, Ascendancy."""
        if x['id'] == y['id']:
            return True
        if x['kind'] == 'support' or y['kind'] == 'support':
            return True                                       # support yalnız kendi skill'ine bakar (host)
        key = ('p', *sorted((x['id'], y['id'])))
        if key not in self.memo:
            self.memo[key] = self.ix.fits(x['id'], y['id']) and not self.crowded(x, y) and not self.crowded(y, x)
        return self.memo[key] or bool(self.no('gear', x, y))

    def crowded(self, x, y):
        """İki eşya aynı yuvada mı, ya da yan el, iki elli silahla mı isteniyor (Quiver yalnız Bow ile)."""
        items = ('unique', 'base')
        if x['kind'] in items and y['kind'] in items and x['slot'] == y['slot'] and x['slot'] not in ('ring', 'jewel', 'flask'):
            return True
        need = self.ix.weapon_needs(y)
        if x['kind'] not in items or x['slot'] != 'offhand' or not need:
            return False
        return 'Bow' not in need if x.get('type') == 'Quiver' else all(HANDS.get(w) == 2 for w in need)

    # ---------- arama ----------
    def allowed(self, step, q):
        s = self.sources[step.sid]
        if s.get('asc') and q.get('asc') and s['asc'] != q['asc'] or q['ban'] and step.sid in q['ban'] or q['kinds'] and s['kind'] not in q['kinds'] and step.sid not in q['must']:
            return False
        if q.get('level') and (s.get('level') or 0) > q['level']:
            return False
        if self.late(step.sid, q):
            return False
        if q['weapon'] and not s.get('armed_ok'):
            need = self.ix.weapon_needs(s)
            if need and not need & q['weapon']:
                return False
        return not (s['kind'] == 'support' and s.get('tier') == 0)

    def at(self, sid):
        """Parçanın açıldığı karakter seviyesi; oyun verisinde yazmıyorsa None. Pasif puanı ve Ascendancy sınavı seviye şartı değildir: 0."""
        s = self.sources[sid]
        if s['kind'] == 'support':
            return LevelSkill.support_at(self.d.gems[s['gem']])
        if s['kind'] == 'skill':
            return max(LevelSkill.opens(s) if s.get('tier') else 0, s.get('level') or 0)
        if s['kind'] in ('unique', 'base'):
            return max(s.get('level') or 0, self.base_at.get(s['name'] if s['kind'] == 'base' else s.get('base'), 0)) or None
        return s.get('level') or 0

    def late(self, sid, q):
        """Seviye sınırı açıkken bu parça henüz alınamıyor mu (noasc: karakterin Ascendancy'si yok)."""
        return bool(q.get('cap')) and ((self.at(sid) or 0) > q['cap'] or q.get('noasc', False) and self.sources[sid]['kind'] == 'ascendancy')

    def order(self, step, q):
        """Adımın sırası. q['_kept']: bir arama boyunca (grow) puan bir kez hesaplanır; aynı adım on binlerce kez sorulur."""
        kept = q.get('_kept')
        if kept is None:
            return self._order(step, q)
        if step.n not in kept:
            kept[step.n] = self._order(step, q)
        return kept[step.n]

    @staticmethod
    def sorted_once(q, key, make):
        kept = q.get('_kept')
        if kept is None:
            return make()
        if key not in kept:
            kept[key] = make()
        return kept[key]

    def _order(self, step, q):
        own = step.sid in q['own']
        shake = int(hashlib.md5(f'{q["seed"]}{q["style"]}{q["goal"]}{step.sid}{step.into}'.encode()).hexdigest()[:4], 16) / 65536
        return (-(step.worth + 4 * own + 5 * self.asked(step, q) + (q['spread'] * shake) + 3 * (step.sid in q['must'])), step.n)

    def asked(self, step, q):
        """Seçilen parçadan istenen davranışa giden adım mı: böyle bir yol dallar arasında kaybolmasın."""
        return bool(q['from'] and (q['style'] and self.touches(step, book.STYLES[q['style']][2]) or q['goal'] and q['goal'] in step.pays))

    @staticmethod
    def mix(a, b, q):
        """Eş değer seçenekler (hangi skill, hangi yuva) her zincirde aynı isim olmasın diye 0-1 arası sabit karışım."""
        return int(hashlib.md5(f'{a.sid}>{b.sid}{q["seed"]}'.encode()).hexdigest()[:4], 16) / 65536

    def autos(self, path):
        """Zincirin hangi adımları kendiliğinden çalışır: basmadığın her şey."""
        out = []
        for i, (step, _) in enumerate(path):
            s = self.sources[step.sid]
            out.append(step.into == FIRED or not self.manual(s))
        return out

    def ahead(self, step, q, path=()):
        """Adımın açtığı sonraki halkalar: [(çıkan olay, sonraki adım, halka)], olay başına sınırlı ve parça türleri karışık."""
        s, out = self.sources[step.sid], []
        auto = step.into == FIRED or not self.manual(s)
        for event in sorted(step.outs):
            rows, kinds = [], Counter()
            for to in self.sorted_once(q, ('in', event, step.sid if event == FIRED else ''), lambda: sorted(self.by_in.get(event, ()), key=lambda st: (self.order(st, q)[0] - (3 * self.mix(st, step, q) if event == FIRED else 0), st.n))):
                if len(rows) >= book.LIMITS['per_event']:
                    break
                kind = self.sources[to.sid]['kind']
                if kinds[kind] >= 7 or not self.allowed(to, q) or any(to.sid == p.sid for p, _ in path):
                    continue
                link = self.edge(step, to, event, auto)
                if link:
                    kinds[kind] += 1
                    rows.append((event, to, link))
            out += rows
        return out

    def behind(self, step, q, path=()):
        """Adımı besleyebilen önceki halkalar."""
        if step.into in book.ACTS or step.into == '':
            return []
        rows, kinds = [], Counter()
        pool = self.by_out.get(step.into, ())
        for a in self.sorted_once(q, ('out', step.into, step.sid), lambda: sorted(pool, key=lambda st: (self.order(st, q)[0] + 2 * (st.into != '' and step.into in DEEDS) - (2.5 * self.mix(st, step, q) if st.into == '' else 0), st.n))):
            if len(rows) >= book.LIMITS['per_event']:
                break
            s = self.sources[a.sid]
            if kinds[s['kind'], a.into] >= (12 if a.into == 'empowered' else 4) or not self.allowed(a, q) or any(a.sid == p.sid for p, _ in path):
                continue
            auto = a.into == FIRED or not self.manual(s)
            link = self.edge(a, step, step.into, auto)
            if link:
                kinds[s['kind'], a.into] += 1
                rows.append((step.into, a, link))
        return rows

    def fits(self, path):
        """Yolun parçaları birlikte takılabiliyor mu (support, zincirdeki bir skill'e takılmalı)."""
        pieces = [self.sources[st.sid] for st, _ in path]
        last = pieces[-1]
        return all(self.pair(p, last) for p in pieces[:-1])

    def rooted(self, path):
        return path[0][0].into in book.ACTS or path[0][0].into == ''

    def grow(self, seeds, q):
        """Tohum adımlardan geriye (başlangıca) ve ileriye (sonuca) sınırlı ışın araması. Yol: [(adım, bu adımdan çıkan olay)], son adımın olayı ''."""
        q = {**q, '_kept': {}}
        top, width, found = q['stages'][1], book.LIMITS['width'], {}
        for seed in seeds:
            starts, beam = [], [((seed, ''),)]
            for _ in range(top):                              # geriye
                nxt = []
                for path in beam:
                    if self.rooted(path):
                        starts.append(path)
                        continue
                    if len(path) >= top:
                        continue
                    for event, a, link in self.behind(path[0][0], q, path):
                        if self.sources[path[0][0].sid]['kind'] == 'support' and self.sources[a.sid]['kind'] != 'skill':
                            continue
                        new = ((a, event), *path)
                        if all(self.pair(self.sources[a.sid], self.sources[p.sid]) for p, _ in path):
                            nxt.append((self.quick(new, q) - link['rank'], new))
                beam = self.widest(nxt, width, 0)
            starts += [p for p in beam if self.rooted(p)]
            starts = self.widest([(self.quick(p, q), p) for p in starts], width, 0)
            for path in starts:
                found[self.key(path)] = path
            beam = starts
            while beam:                                       # ileriye
                nxt = []
                for path in beam:
                    if len(path) >= top:
                        continue
                    for event, to, link in self.ahead(path[-1][0], q, path):
                        new = (*path[:-1], (path[-1][0], event), (to, ''))
                        if self.fits(new):
                            nxt.append((self.quick(new, q) - link['rank'], new))
                beam = self.widest(nxt, width)
                for path in beam:
                    found[self.key(path)] = path
        return list(found.values())

    @staticmethod
    def key(path):
        return tuple((st.n, e) for st, e in path)

    def widest(self, rows, width, side=1):
        """Işın: en iyi yollar, ama aynı uçtan (side 0: geriye ararken baştaki parça, son parça hep aynıdır; 1: son parça) ve aynı olay dizisinden sınırlı sayıda."""
        out, ends, ways = [], Counter(), Counter()
        for _, path in sorted(rows, key=lambda r: (-r[0], self.key(r[1]))):
            end, way = (path[0][0].sid, path[-1][0].sid), (path[0][0].into if not side else '', *(e for _, e in path))
            if ends[end[side]] < 4 and ways[way] < 5:
                ends[end[side]] += 1
                ways[way] += 1
                out.append(path)
                if len(out) >= width:
                    break
        return out

    def quick(self, path, q):
        """Ucuz ön sıra: iş yapan son, tetik zinciri, farklı parça türleri, istenen parçalar."""
        steps = [st for st, _ in path]
        end = steps[-1]
        kinds = {self.sources[s.sid]['kind'] for s in steps}
        events = [e for _, e in path if e]
        return (3 * bool(set(end.pays) & STRONG) + 1.5 * sum(s.rel == 'triggers_on' or s.into == FIRED for s in steps) + len(kinds) + 1.2 * len(set(events)) + 5 * sum(s.sid in q['must'] for s in steps)
                + 2 * sum(s.sid in q['own'] for s in steps) + (4 if q['goal'] and q['goal'] in end.pays else 0) + 5 * any(self.asked(s, q) for s in steps[-2:]) - 0.5 * sum(s.chance for s in steps) + q['spread'] * self.order(end, q)[0] * -0.1)

    # ---------- istek ----------
    def query(self, raw):
        """İsteği temizler. Tanınmayan alan düşer; tanınmayan parça adı `unknown` olarak geri söylenir."""
        def many(key, count=60):
            v = raw.get(key)
            return [str(x)[:120] for x in v[:count]] if isinstance(v, list) else []
        ids = lambda key: [x for x in dict.fromkeys(many(key)) if x in self.sources]
        style, goal, asc = str(raw.get('style') or ''), str(raw.get('goal') or ''), str(raw.get('asc') or '')
        stages = raw.get('stages') if isinstance(raw.get('stages'), list) and len(raw['stages']) == 2 and all(isinstance(x, int) for x in raw['stages']) else [2, 5]
        num = lambda key, top: raw[key] if isinstance(raw.get(key), int) and not isinstance(raw.get(key), bool) and 0 <= raw[key] <= top else None
        q = {'style': style if style in book.STYLES else '', 'goal': goal if goal in book.EFFECTS else '', 'from': ids('from'), 'to': ids('to'), 'own': set(ids('own')), 'must': set(), 'ban': set(ids('ban')), 'asc': asc if asc in self.ix.asc_names else '',
             'weapon': {w for w in many('weapon', 6) if w in WEAPON.values()}, 'kinds': {k for k in many('kinds', 8) if k in REAL}, 'stages': [max(2, min(stages[0], 5)), max(2, min(max(stages), book.LIMITS['stages']))], 'seed': num('seed', 10 ** 6) or 0,
             'level': num('level', 100), 'cap': num('cap', 100) or None, 'noasc': raw.get('noasc') is True, 'spirit': num('spirit', 1000), 'trust': raw.get('trust') if raw.get('trust') in book.ORDER[:3] else 'conditional' if num('seed', 10 ** 6) else 'experimental', 'buttons': num('buttons', 9), 'boss': raw.get('boss') is True, 'page': num('page', 200) or 0,
             'mode': str(raw.get('mode') or ''), 'semi': raw.get('semi') is True, 'lang': 'en' if raw.get('lang') == 'en' else 'tr', 'unknown': [x for x in dict.fromkeys([*many('from'), *many('to')]) if x not in self.sources]}
        q['must'] = {*q['from'], *q['to']}
        q['spread'] = 2.5 if q['seed'] else 1.6 if q['style'] or q['goal'] else 0.6
        return q

    def seeds(self, q):
        """Aramanın başladığı adımlar: seçilen parça, istenen sonuç, davranış; hiçbiri yoksa olay ailelerinden dengeli örnek."""
        if q['unknown'] and not (q['from'] or q['to']):        # istenen parça veride yok: genel arama onun cevabı gibi gösterilmez
            return []
        if q['from'] or q['to']:
            rows = [st for sid in (q['to'] or q['from']) for st in self.by_sid.get(sid, ()) if st.into != FIRED or self.manual(self.sources[sid])]
            for sid in q['to'] or q['from']:                       # başka skill'in verdiği skill: veren eşya seçildiyse onun skill'i de tohumdur
                for name in self.sources[sid].get('grants') or ():
                    rows += self.by_sid.get(self.ix.gem_names.get(name, ''), ())
            return rows
        pool = [st for st in self.steps if self.allowed(st, q)]
        if q['mode'] == 'asc' and q['asc']:
            pool = [st for st in pool if self.sources[st.sid].get('asc') == q['asc']] or pool      # kendi olay bağı olmayan Ascendancy: onunla kurulabilen genel zincirler (search 'plain' ile söyler)
        if q['mode'] == 'weapon' and q['weapon']:
            pool = [st for st in pool if self.ix.weapon_needs(self.sources[st.sid]) & q['weapon']]
        if q['mode'] == 'build':
            pool = [st for st in pool if st.sid in q['own'] or st.into in self.supply(q)]
        if q['goal']:
            pool = [st for st in pool if q['goal'] in st.pays]
        if q['style']:
            pool = [st for st in pool if self.touches(st, book.STYLES[q['style']][2])]
        groups = {}
        for st in sorted(pool, key=lambda st: self.order(st, q)):
            if st.into == '' and not (q['goal'] or q['mode'] in ('weapon', 'build')):
                continue
            groups.setdefault(st.into, []).append(st)
        out, n = [], 0
        while len(out) < 46 and any(len(g) > n for g in groups.values()):
            out += [g[n] for _, g in sorted(groups.items()) if len(g) > n]
            n += 1
        return out[:60]

    def supply(self, q):
        """Seçili build'in ürettiği olaylar."""
        key = ('supply', tuple(sorted(q['own'])))
        if key not in self.memo:
            self.memo[key] = {e for sid in q['own'] for st in self.by_sid.get(sid, ()) for e in st.outs}
        return self.memo[key]

    def touches(self, st, wish):
        if 'start' in wish:
            return st.into in wish['start']
        if 'has' in wish:
            return st.into in wish['has'] or bool(set(st.outs) & set(wish['has']) and st.into)
        if 'does' in wish:
            return bool(set(wish['does']) & set(st.pays)) and st.into != ''
        tag, s = wish['tag'], self.sources[st.sid]
        if tag in ('spells', 'hybrid'):
            return st.sid in self.holds or bool(st.gem and st.gem != st.sid)
        if tag == 'counter':
            return st.into in ('hit_taken', 'enemy_hit', 'damage_taken', 'block', 'evade', 'deflect', 'dodge')
        if tag == 'boss':
            return st.into not in ON_KILL and st.into not in ('', 'corpse')
        if tag == 'clear':
            return st.into in ON_KILL or bool(set(st.outs) & rules.BLASTS) and st.into != ''
        return st.rel == 'triggers_on' and st.into != ''

    @staticmethod
    def ends(steps):
        """Zincirin sonunda alınan işler. Son adım güçlendirilmiş skill'inse güçlendirenin işi de sayılır: ikisi birlikte bir kullanımdır."""
        return set(steps[-1].pays) | (set(steps[-2].pays) if len(steps) > 1 and steps[-1].into == 'empowered' else set())

    def behaves(self, x, wish, q):
        """Bitmiş zincir istenen davranışı gerçekten gösteriyor mu."""
        steps, events = x['steps'], x['events']
        if 'start' in wish:
            return (events[0] in wish['start'] or steps[0].into in wish['start']) and (x['level'] in wish.get('level', (x['level'],)) or q.get('semi') and x['level'] == 'semi')
        if 'has' in wish:
            return bool(set(wish['has']) & {*events, *steps[-1].outs} if set(wish['has']) & rules.BLASTS else set(wish['has']) & set(events))
        if 'does' in wish:
            return bool(set(wish['does']) & self.ends(steps))
        tag, gems = wish['tag'], [self.sources[s.gem] for s in steps if s.gem and s.gem in self.sources]
        if tag == 'auto':
            return any(a and s.gem for a, s in zip(x['autos'][1:], steps[1:]))
        if tag == 'one':
            return x['keys'] <= 1 and len(steps) > 1 and x['level'] != 'manual'
        if tag == 'spells':
            return any(s.into == FIRED and self.sources[s.sid]['type'] == 'Spell' for s in steps) or any(s.gem and s.gem != s.sid and self.sources[s.gem]['type'] == 'Spell' for s in steps)
        if tag == 'hybrid':
            return {'Attack', 'Spell'} <= {g['type'] for g in gems}
        if tag == 'loop':
            return bool(x['loop']) and x['loop']['cls'] != 'blocked'
        if tag == 'boss':
            return x['boss'] != 'no'
        if tag == 'clear':
            return bool(set(events) & ON_KILL)
        if tag == 'counter':
            return bool({'hit_taken', 'enemy_hit', 'damage_taken', 'block', 'evade', 'deflect', 'dodge'} & set(events)) and steps[-1].hurts
        return True

    # ---------- doğrulama ----------
    def build(self, path, q):
        """Yolu zincire çevirir ve doğrular. Dönen: x sözlüğü; geçersizse x['bad'] nedeni taşır."""
        steps = [st for st, _ in path]
        events = [steps[0].into] * (steps[0].into in book.ACTS) + [e for _, e in path if e]
        links = []
        autos = self.autos(path)
        for (a, event), (b, _) in zip(path, path[1:]):
            link = self.edge(a, b, event, autos[path.index((a, event))])
            if not link:
                return {'bad': 'link'}
            links.append(link)
        ids, givers = [], {}
        for st in steps:
            s = self.sources[st.sid]
            if s['kind'] == 'skill' and not s.get('tier'):
                have = [g for g in self.givers(st.sid) if g in self.sources]
                pick = ''
                for g in sorted(have, key=lambda g: (self.late(g, q), g not in q['own'], g not in q['must'], self.sources[g].get('level') or 0, g)):
                    y = self.sources[g]
                    if (not y.get('asc') or not q['asc'] or y['asc'] == q['asc']) and all(self.pair(y, self.sources[i]) for i in ids):
                        pick = g
                        break
                if not pick:
                    return {'bad': 'giver'}
                givers[st.sid] = pick
                ids.append(pick)
            ids.append(st.sid)
        ids = list(dict.fromkeys(ids))
        for i, a in enumerate(ids):
            for b in ids[i + 1:]:
                if not self.pair(self.sources[a], self.sources[b]):
                    return {'bad': 'gear'}
        for sid in ids:
            s = self.sources[sid]
            if s['kind'] == 'support' and not any(self.sources[i]['kind'] == 'skill' and s['gem'] in self.sources[i]['supports'] for i in ids):
                return {'bad': 'support'}
        fired = Counter()
        for i, st in enumerate(steps):
            if autos[i] and self.sources[st.sid]['kind'] == 'skill':
                fired[st.sid] += 1
        warns = [w for w in self.ix.check([i for i in ids if self.sources[i]['kind'] not in ('mod', 'rune', 'base')], {'spirit': q['spirit'], 'level': q['level'], 'asc': q['asc']})]
        hard = next((w for w in warns if w['level'] == 'block' and w['code'] not in ('spirit', 'level')), None)
        if hard:
            return {'bad': hard['code']}
        x = {'path': path, 'steps': steps, 'events': events, 'links': links, 'autos': autos, 'ids': ids, 'givers': givers, 'warns': warns}
        x['at'], x['unsaid'] = max([self.at(i) or 0 for i in ids] + [1]), [i for i in ids if self.at(i) is None]      # bütün parçaların açıldığı seviye
        x['hand'] = {i for i, st in enumerate(steps) if autos[i] and st.sid in self.holds and any(INVOKE.search(t) for t in self.sources[st.sid].get('text') or ())}      # Invocation: Energy kendiliğinden dolar ama tuşuna sen basarsın
        x['press'] = [st.sid for i, (st, a) in enumerate(zip(steps, autos)) if not a or i in x['hand']]
        x['keys'] = len(x['press']) + (steps[0].into in book.ACTS and book.ACTS[steps[0].into][2])
        x['ready'] = list(dict.fromkeys(st.sid for i, st in enumerate(steps) if self.sources[st.sid]['kind'] == 'skill' and self.sources[st.sid].get('use') == 'persistent' and st.into != FIRED))      # savaştan önce bir kez açılır
        x['level'], x['only'] = proof.level(x), proof.audience(self, x)
        stop, notes = proof.whole(self, x)
        if stop:
            return {'bad': stop}
        for i, code, least in notes:                          # bütün zincire bakınca ortaya çıkan şart ilgili halkaya yazılır (önbellekteki halka değişmez)
            links[i] = {**links[i], 'rank': max(links[i]['rank'], least), 'why': [*links[i]['why'], code]}
        x['needs'], x['met'] = self.needs(x), []
        if q.get('ctx') and x['needs']:                       # eksik halka önce açık build'de aranır
            x['met'] = self.ready.met(x, q['ctx'])
            x['needs'] = [n for n in x['needs'] if not any(m[0] is n for m in x['met'])]
        x['loop'] = self.loop(x)
        x['have'] = self.have(x, set(self.ready.everything(q['ctx'])) if q.get('ctx') else (q.get('me') or q)['own'])
        rank = max([l['rank'] for l in links] + [st.conf for st in steps])
        x['hands'] = steps[0].into == 'block' and self.twohand(ids)
        x['soft'] = [e for st in steps for options in (st.fact or {}).get('need') or () if not set(options) & ({e for o in steps if o is not st for e, m in o.outs.items() if not self.luck(e, m)} | set(events)) for e in options[:1]]      # düşmandaki durumu bir skill ancak hasar türüyle yapabilir: kesin değil
        if x['hands'] or x['soft'] or any(st.chance or st.dead or st.own for st in steps) or any(w['level'] == 'conditional' and w['code'] not in ('slot',) for w in warns):
            rank = max(rank, 1)
        if any(not sure for *_, sure in x['met']):
            rank = max(rank, 1)
        if any(w['level'] == 'uncertain' for w in warns):
            rank = max(rank, 2)
        x['rank'] = rank
        x['boss'] = self.boss(x)
        x['trust'] = 'missing' if x['needs'] or any(w['level'] == 'block' for w in warns) else book.ORDER[rank]
        return x

    def twohand(self, ids):
        """Zincirin istediği silahların hepsi iki elli mi (Shield takılamaz)."""
        arms = [n for n in (self.ix.weapon_needs(self.sources[i]) for i in ids if self.sources[i]['kind'] in ('skill', 'unique', 'base')) if n]
        return bool(arms) and all(HANDS.get(w) == 2 for w in set.intersection(*arms))

    def needs(self, x):
        """Zincirdeki parçaların istediği ama zincirin sağlamadığı zorunlu kaynaklar: [(parça, [olaylar], cümle)]."""
        made = {e for st in x['steps'] for e in st.outs} | set(x['events'])
        out = []
        for st in x['steps']:
            s = self.sources[st.sid]
            for event, said in st.also:
                if event not in made:
                    out.append((st.sid, [event], said))
            if st.lent and not any(self.manual(self.sources[o.sid]) and self.empowers(st, o.sid) for o in x['steps'] if o is not st):
                out.append((st.sid, ['empowered_use'], (self.empower(st) or {}).get('said') or st.said))      # güçlendirme tek başına vuruş değildir
            for options in (st.fact or {}).get('need') or ():      # "killing a Bleeding enemy": durumu da biri yapmalı
                if not set(options) & made and not self.maybe(x, options, st.sid):
                    out.append((st.sid, list(options), st.said))
            if s['kind'] == 'skill':
                # "Frozen, Shocked or Ignited": aynı cümledeki durumlardan biri zincirde varsa ötekiler eksik değildir
                enough = {f.get('said') or f['line'] for f in s['facts'] if f['rel'] in ('consumes', 'requires') and f['event'] in made}
                for f in s['facts']:
                    if (f.get('said') or f['line']) not in enough and f['rel'] in ('consumes', 'requires') and not f.get('via') and rule.needed(f) and f['event'] != 'corpse' and f['event'] not in made and f['event'] not in rules.BROAD and not any(n[1] == [f['event']] and n[0] == st.sid for n in out):
                        out.append((st.sid, [f['event']], f.get('said') or f['line']))
        group = {}
        for sid, events, said in out:                          # aynı cümledeki seçenekler tek ihtiyaçtır: biri yeter
            group.setdefault((sid, said), []).extend(events)
        return [(sid, ev, said) for (sid, said), ev in group.items() if not set(ev) & made]

    def empower(self, st):
        return next((o.outs['empowered'] for o in self.by_sid[st.sid] if o.outs.get('empowered', {}).get('act')), None)

    def empowers(self, st, sid):
        """Güçlendiren adım bu skill'i güçlendirebiliyor mu (tür, silah ve "Cannot Empower" kuralları)."""
        a = next((o for o in self.by_sid[st.sid] if o.outs.get('empowered', {}).get('act')), None)
        return bool(a) and any(self.edge(a, o, 'empowered', False) for o in self.by_sid.get(sid, ()) if o.into == 'empowered')

    def have(self, x, own):
        """Zincirin istediği kaynağı build'in başka bir parçası zaten sağlıyor mu: [{'at', 'event', 'by': [(parça, cümle)], 'fresh': gereksizleşen yeni parçalar}]."""
        out = []
        for i, link in enumerate(x['links']) if own else ():
            e, to, by = link['event'], x['steps'][i + 1], {}
            if e not in rule.STORES:
                continue
            for sid in sorted(own - set(x['ids'])):
                for st in self.by_sid.get(sid, ()):
                    if e in st.outs and not st.outs[e].get('deed') and sid not in by and self.edge(st, to, e, not self.manual(self.sources[sid])):
                        by[sid] = st.outs[e].get('said') or st.outs[e]['line']
            before = [st.sid for st in x['steps'][:i + 1]]
            if by:
                out.append({'at': i, 'event': e, 'by': sorted(by.items()), 'to': to.sid, 'fresh': [s for s in dict.fromkeys([*before, *(x['givers'].get(s) for s in before)]) if s and s not in own]})
        return out

    def maybe(self, x, options, but=''):
        """Durumu zincirdeki bir skill kendi hasar türüyle yapabilir mi (kesin değil, ama mümkün)."""
        return any(f['event'] in options and f['rel'] == 'produces' for i in x['ids'] if i != but for f in self.sources[i]['facts'])

    def loop(self, x):
        """Son adım baştaki bir adımı yeniden besliyor mu: {'to', 'event', 'cls', 'why'} ya da None."""
        end = x['steps'][-1]
        for i, st in enumerate(x['steps'][:-1]):
            if st.into in end.outs and st.into not in ('', FIRED):
                link = self.edge(end, st, st.into, x['autos'][-1])
                if not link:
                    if self.energy(self.sources[st.sid]) and x['autos'][-1]:
                        return {'to': i, 'event': st.into, 'cls': 'blocked', 'why': 'energy'}
                    continue
                span = x['steps'][i:]
                if st.into in ON_KILL:
                    return {'to': i, 'event': st.into, 'cls': 'conditional', 'why': 'enemies'}
                if link['rank'] > 1:
                    return {'to': i, 'event': st.into, 'cls': 'unknown', 'why': 'text'}
                if link['rank'] or any(s.chance for s in span):
                    return {'to': i, 'event': st.into, 'cls': 'conditional', 'why': 'chance'}
                if any(s.rel == 'consumes' for s in span):
                    return {'to': i, 'event': st.into, 'cls': 'starter', 'why': 'amount'}
                return {'to': i, 'event': st.into, 'cls': 'unknown', 'why': 'amount'}
        return None

    @staticmethod
    def boss(x):
        ev = set(x['events'])
        if x['only'] == 'weak' or any(st.dead for st in x['steps']) or any({'kill', 'after'} & set(l['why']) for l in x['links']) or ev & ON_KILL or 'corpse' in ev or ev & {'kill_explosion', 'corpse_explosion', 'chain_explosion', 'corpse_used'}:
            return 'no'
        return 'some' if x['rank'] or ev & rule.BUILDS else 'yes'

    # ---------- puan ----------
    def scores(self, x, q):
        """Ayrı boyutlar: {anahtar: (0 | 1 | 2, neden kodu)}. Toplam puan ekranda gösterilmez; yalnız sıralama içindir."""
        steps, ev, n = x['steps'], x['events'], len(x['steps'])
        pieces = [self.sources[i] for i in x['ids']]
        kinds = Counter(p['kind'] for p in pieces)
        rare = min((self.common[a.into, e] for a, e in x['path'][1:] if e), default=99) if n > 2 else self.common[steps[-1].into, '']
        usual = sum(1 for p in pieces if p['kind'] == 'support' and any(p['gem'] in (self.gems_rec.get(i) or ()) for i in x['ids'])) if hasattr(self, 'gems_rec') else 0
        deal = [s for s in steps if s.hurts]
        auto = sum(x['autos'])
        out = {
            'synergy': 2 if x['rank'] == 0 or n > 2 and x['rank'] < 2 else 1 if x['rank'] < 2 else 0,
            'novel': 2 if (rare <= 4 or len(kinds) >= 3 and n >= 3) and not usual else 1 if n >= 3 or rare <= 12 else 0,
            'auto': 2 if auto >= 2 or auto and not x['press'] else 1 if auto else 0,
            'damage': 2 if len(deal) >= 2 and steps[-1].hurts else 1 if deal else 0,
            'clear': 2 if set(ev) & ON_KILL and steps[-1].hurts or {'blast', 'volley', 'storm', 'area'} & set(steps[-1].pays) else 1 if steps[-1].hurts else 0,
            'boss': {'yes': 2, 'some': 1, 'no': 0}[x['boss']],
            'sustain': 0 if x['needs'] else 1 if any(s.rel in ('consumes', 'fills') for s in steps) else 2,
            'ease': 2 if kinds['unique'] + kinds['ascendancy'] == 0 and len(pieces) <= 3 else 1 if kinds['unique'] <= 1 else 0,
            'buttons': 2 if x['keys'] <= 1 else 1 if x['keys'] == 2 else 0,
            'freedom': 2 if not kinds['unique'] else 1 if kinds['unique'] == 1 else 0,
            'trust': 2 if x['trust'] == 'verified' else 1 if x['trust'] == 'conditional' else 0,
        }
        return out

    def total(self, x, q):
        s = x['scores']
        mine = sum(i in q['own'] for i in x['ids'])
        return (s['synergy'] + 1.5 * s['novel'] + 1.3 * s['auto'] + 1.2 * s['damage'] + 0.4 * (s['clear'] + s['boss'] + s['ease'] + s['buttons'] + s['sustain']) + 1.6 * s['trust'] + 0.5 * min(len(x['steps']), 4) + 1.5 * mine - 3 * (x['trust'] == 'missing') - 3 * (len(x['steps']) == 1) - 2 * (not set(x['steps'][-1].pays) & STRONG)
                - 1.0 * sum(self.sources[i]['kind'] in ('mod', 'rune') for i in x['ids']) - 4 * any(h['fresh'] for h in x['have']))

    # ---------- keşif ----------
    def discover(self, q):
        """Bütün kapıların ortak yolu: tohum -> ara -> doğrula -> süz -> aile -> çeşitlendir."""
        key = repr(sorted((k, sorted(v) if isinstance(v, set) else v) for k, v in q.items() if k not in ('page', 'lang')))
        if key in self.cache:
            return self.cache[key]
        before = Counter(self.cut)
        seeds = self.seeds(q)
        paths = self.connect(q) if q['from'] and q['to'] else self.grow(seeds, q)
        ready, bad = [], Counter()
        paths = [p for p in paths if q['stages'][0] <= len(p) + (p[0][0].into in book.ACTS) and len(p) <= q['stages'][1] and (len(p) > 1 or p[0][0].into in book.ACTS)]
        if q['must']:
            for want in (q['from'], q['to']):
                if want:
                    paths = [p for p in paths if self.uses(p, want)]
        ranked = sorted(paths, key=lambda p: (-self.quick(p, q), self.key(p)))
        limit, ends = book.LIMITS['proofs'], Counter()
        for path in ranked:
            if len(ready) >= limit:
                break
            end = path[-1][0]
            if not (end.pays or end.outs) or not end.pays and not set(end.outs) & rules.BLASTS or ends[end.sid, len(path)] >= 6 or end.sid in self.holds:
                bad['nothing'] += 1
                continue
            x = self.build(path, q)
            if x.get('bad'):
                self.no(x['bad'], path[0][0], end)
                continue
            if any(self.late(i, q) for i in x['ids']):              # seçilen parça ya da skill'i veren eşya henüz açılmamış
                bad['level'] += 1
                continue
            if x['trust'] == 'missing':
                self.no('needs' if x['needs'] else 'budget', path[0][0], end)
            if book.ORDER.index(x['trust']) > book.ORDER.index(q['trust']) and x['trust'] != 'missing' or q['style'] and not self.behaves(x, book.STYLES[q['style']][2], q) or q['goal'] and q['goal'] not in end.pays:
                if q['style'] == 'walk' and x['level'] in ('semi', 'manual'):
                    self.no('automation', path[0][0], end)
                else:
                    bad['filter'] += 1
                continue
            if len(x['steps']) == 1 and not x['steps'][0].gem and not q['must']:      # tek pasif ya da eşya satırı kombo değildir
                bad['nothing'] += 1
                continue
            if q['buttons'] is not None and x['keys'] > q['buttons'] or q['boss'] and x['boss'] == 'no':
                bad['filter'] += 1
                continue
            if x['rank'] > book.ORDER.index(q['trust']) or q['seed'] and x['trust'] == 'missing':      # sürpriz yalnız doğrulanabilenlerden gelir
                bad['filter'] += 1
                continue
            ends[end.sid, len(path)] += 1
            x['scores'] = self.scores(x, q)
            x['total'] = self.total(x, q)
            ready.append(x)
        rows = self.families(ready)
        rows = self.varied(rows, q)
        for code, n in (self.cut - before).items():
            bad[code] += n
        got = {'rows': rows, 'stats': {'seeds': len(seeds), 'paths': len(paths), 'valid': len(ready), 'families': len(rows), 'cut': dict(bad)}}
        if len(self.cache) > 200:
            self.cache.clear()
        self.cache[key] = got
        return got

    def uses(self, path, want):
        for st, _ in path:
            if st.sid in want or any(g in want for g in (self.givers(st.sid) if self.sources[st.sid]['kind'] == 'skill' and not self.sources[st.sid].get('tier') else ())):
                return True
        return False

    def connect(self, q):
        """İki parça arasında yol: ilk parçanın adımlarından ileri doğru, ikinciye varan bütün kısa yollar (eleme yok, uzunluk sınırlı)."""
        goal, found, beam = set(q['to']), {}, [((st, ''),) for sid in q['from'] for st in self.by_sid.get(sid, ())]
        far = {}                                              # hedeften geriye uzaklık: boş dalları keser
        layer = {st.n for sid in goal for st in self.by_sid.get(sid, ())}
        for depth in range(q['stages'][1]):
            for n in layer:
                far.setdefault(n, depth)
            layer = {a.n for n in layer for a in self.by_out.get(self.steps[n].into, ()) if a.n not in far and self.allowed(a, q)}
        roots = []
        for path in beam:
            if self.rooted(path):
                roots.append(path)
            else:
                roots += [((a, e), *path) for e, a, _ in self.behind(path[0][0], q, path)[:6] if self.rooted(((a, e),))]
        beam = roots
        for _ in range(q['stages'][1]):
            nxt = []
            for path in beam:
                end, s = path[-1][0], self.sources[path[-1][0].sid]
                if end.sid in goal:
                    found[self.key(path)] = path
                    continue
                left = q['stages'][1] - len(path)
                auto = end.into == FIRED or not self.manual(s)
                for event in sorted(end.outs):
                    for to in self.by_in.get(event, ()):
                        if far.get(to.n, 99) < left and self.allowed(to, q) and not any(to.sid == p.sid for p, _ in path) and self.edge(end, to, event, auto):
                            new = (*path[:-1], (end, event), (to, ''))
                            if self.fits(new):
                                nxt.append((self.quick(new, q) - 3 * far[to.n], new))
            beam = self.widest(nxt, 120)
        return list(found.values())

    def families(self, rows):
        """Aynı olay dizisi + aynı son iş tek ailedir: en iyisi gösterilir, ötekiler seçenek olur. Aynı parçalar farklı sırayla iki kez çıkmaz."""
        out, sets = {}, set()
        for x in sorted(rows, key=lambda x: (-x['total'], self.key(x['path']))):
            group = frozenset(self.sources[i]['name'] for i in x['ids'])
            key = (tuple(x['events']), self.sources[x['steps'][-1].sid]['name'])
            if key in out:
                out[key]['kin'].append(self.code(x['path']))
            elif group not in sets:
                sets.add(group)
                out[key] = {**x, 'kin': []}
        return list(out.values())

    def varied(self, rows, q):
        """Açgözlü sıralama: daha önce gösterilen parça, olay dizisi ve sonuç tekrarlandıkça geriye düşer."""
        out, seen, left = [], Counter(), list(rows)
        while left and len(out) < 90:
            best = max(left, key=lambda x: (x['total'] - sum(2.2 * seen[i] for i in x['ids'] if i not in q['must'] and i not in q['own']) - 1.4 * seen[tuple(x['events'])] - 0.8 * seen['>' + (x['steps'][-1].pays or [''])[0]] - 0.7 * seen['<' + x['events'][0]], [-n for n, _ in self.key(x['path'])]))
            left.remove(best)
            out.append(best)
            for k in (*best['ids'], tuple(best['events']), '>' + (best['steps'][-1].pays or [''])[0], '<' + best['events'][0]):
                seen[k] += 1
        return out

    # ---------- kimlik ----------
    def code(self, path):
        """Kalıcı kimlik (combolink.py): parça adları ve olaylar; sıra numarası taşımaz."""
        return self.names.write(path, self.ix.version, book.RULES, self.ranks(path))

    def ranks(self, path):
        """Halkaların tek tek güveni; bağlantı sonradan açılınca neyin değiştiğini söylemeye yarar. Kurulamayan halka 9."""
        autos = self.autos(path)
        links = [self.edge(a, b, e, autos[i]) for i, ((a, e), (b, _)) in enumerate(zip(path, path[1:]))]
        return [link['rank'] if link else 9 for link in links]

    def decode(self, code):
        """Paylaşılan zincir kimliği -> yol. Parçaları bugünkü veride yoksa 'old'; bozuksa None."""
        got = self.resolve(code)
        return got and (got['path'] or 'old')

    def resolve(self, code, lang='tr'):
        """Bağlantıyı bugünkü parçalara çevirir: {'path', 'updated', 'notes', 'sids', 'lost'}. Doğru saymaz; zinciri `build` yeniden doğrular."""
        if combolink.OLD.match(str(code or '')):
            code = self.legacy.modern(code)
            if code == 'lost':
                return {'path': None, 'updated': True, 'notes': [], 'sids': [], 'lost': True}
        read = self.names.read(code, book.LIMITS['stages'])
        if not read:
            return None
        say = lambda key, *a: self.t(book.LINKS[key], lang).format(*a)
        out = {'path': None, 'updated': (read['game'], read['rules']) != (self.ix.version, book.RULES), 'notes': [], 'sids': [r['sid'] for r in read['steps'] if r['sid']], 'lost': False, 'game': read['game']}
        for r in read['steps']:
            if not r['sid']:
                out['notes'].append(say('gone', r['name']))
            elif not r['step']:
                name = self.sources[r['sid']]['name']
                out['notes'].append(say('job', name, self.label(r['event'] or r['into'], lang) if (r['event'] or r['into']) in self.events else r['event'] or r['into']))
        if out['notes']:
            return out
        out['path'] = tuple((r['step'], r['event']) for r in read['steps'])
        now = self.ranks(out['path'])
        if len(read['ranks']) == len(now):
            name = lambda n: self.t(book.TRUST[book.ORDER[n]], lang)
            for i, (a, b) in enumerate(zip(read['ranks'], now)):
                if a != b and a < 3 and b < 3:
                    out['notes'].append(say('trust', *(self.sources[out['path'][k][0].sid]['name'] for k in (i, i + 1)), name(a), name(b)))
        return out

    def broken(self, got, q, lang, why=''):
        """Artık kurulamayan bağlantı: neden, hangi parçaları duruyor ve aynı uçlardan bugün çıkan zincirler. Eski zincir geçerli sayılmaz."""
        notes, path = list(got['notes']), got['path']
        for i, ((a, e), (b, _)) in enumerate(zip(path or (), (path or ())[1:])):
            auto = self.autos(path)[i]
            if not self.edge(a, b, e, auto):
                before = Counter(self.cut)
                self._edge(a, b, e, auto)
                code = next(iter((Counter(self.cut) - before).keys()), '')
                notes.append(self.t(book.LINKS['link'], lang).format(self.sources[a.sid]['name'], self.sources[b.sid]['name'], self.label(e, lang)) + (' ' + self.t(book.CUT[code], lang) if code in book.CUT else ''))
        ends, rows = list(dict.fromkeys(got['sids'])), []
        for raw in ([{'from': ends[:1], 'to': ends[-1:]}] if len(ends) > 1 else []) + ([{'from': ends[:1]}, {'from': ends[-1:]}] if ends else []):
            clean = self.query({**raw, 'lang': lang})
            rows = [self.listed(x, {**clean, **{k: q[k] for k in ('me', 'ctx') if q.get(k)}}, lang) for x in self.discover(clean)['rows'][:3]]
            if rows:
                break
        return {'bad': 'changed' if got['updated'] or got['notes'] else 'link', 'why': why or self.t(book.LINKS['bad'], lang), 'notes': notes, 'pieces': [self.card(i, lang) for i in ends], 'list': rows}

    # ---------- anlatım ----------
    @staticmethod
    def t(pair, lang):
        return pair[1 if lang == 'en' else 0]

    def label(self, event, lang):
        if event == FIRED:
            return 'socketed skill' if lang == 'en' else 'yuvadaki skill'
        return self.field.name(event, lang)

    def card(self, sid, lang):
        s = self.sources[sid]
        if s['kind'] in ('mod', 'base', 'rune'):
            card = {'id': sid, 'kind': s['kind'], 'name': s['name'] if s['kind'] != 'mod' else s['name'].replace('\n', ' / '), 'img': s.get('img') or '', 'level': s.get('level') or 0, 'slots': list(s.get('slots') or ([s['slot']] if s.get('slot') else []))}
        else:
            card = self.ix.card(sid, lang)
        card['kindName'] = self.t(book.KINDS.get(s['kind'], (s['kind'],) * 2), lang)
        return card

    def row(self, line, lang, sid=''):
        """[İngilizce, Türkçe]. Çeviriler paragraf hâlindedir: tek cümlenin çevirisi yoksa parçanın metnindeki paragraftan aynı sıradaki cümle alınır."""
        if not line:
            return None
        got = self.ix.row(line, lang)
        if lang == 'tr' and not got[1]:
            for text in self.sources.get(sid, {}).get('text') or ():
                if line in text and line != text:
                    whole, part, turkish = CUTS.split(text), CUTS.split(line), CUTS.split(self.ix.turkish(text) or '')
                    at = next((i for i in range(len(whole)) if whole[i:i + len(part)] == part), None)
                    if at is not None and len(whole) == len(turkish):
                        got[1] = ' '.join(turkish[at:at + len(part)])
                        break
        return got

    def doing(self, st, auto, link, x, i, lang):
        """Adımın tek cümlelik açıklaması."""
        en, s, name = lang == 'en', self.sources[st.sid], self.sources[st.sid]['name']
        if s['kind'] == 'mod':
            name = 'Rare modifier' if en else 'Rare eşyandaki mod'
        if i in x['hand']:
            head = f'{name} fills with Energy by itself; you press it when it is full.' if en else f'{name} kendiliğinden Energy biriktirir; dolunca tuşuna sen basarsın.'
        elif st.sid in self.holds:
            head = f'{name} is active and waits.' if en and not self.manual(s) else f'You use {name}.' if en else f'{name} açık durur ve bekler.' if not self.manual(s) else f'{name} kullanırsın.'
        elif st.into == FIRED:
            host = self.sources[x['steps'][i - 1].sid]['name']
            head = f'{name} fires from inside {host}. You do not press it.' if en else f'{name}, {host} yuvasında olduğu için kendiliğinden çalışır. Tuşuna basmazsın.'
        elif s['kind'] == 'support':
            head = f'{name} adds its own effect.' if en else f'{name} kendi etkisini ekler.'
        elif st.into == 'detonate':
            head = f'You use {name} on the object to make it explode.' if en else f'{name} skill\'ini nesnenin üstüne sen kullanırsın; nesne patlar.'
        elif st.into == 'empowered':
            head = f'You use {name}; this use counts as Empowered.' if en else f'{name} kullanırsın; bu kullanım Empowered sayılır.'
        elif not auto and st.rel == 'consumes' and st.into in rule.STORES:
            what, skip = self.label(st.into, lang), (st.fact or {}).get('role') == 'bypass'
            head = (f'You use {name}. If it is on cooldown you can spend a {what} to use it again.' if skip else f'You use {name}; {what} is spent at that moment.') if en else (f'{name} kullanırsın. Cooldown\'daysa {what} harcayıp yeniden kullanabilirsin.' if skip else f'{name} kullanırsın; {what} o anda harcanır.')
        elif auto and s['kind'] != 'skill' and x['path'][i][1] in rule.STORES and not (st.gem and st.gem != st.sid):
            what = self.label(x['path'][i][1], lang)
            head = f'{name} gives you {what} while its condition holds. It starts no skill.' if en else f'{name} koşulu sürerken sana {what} kazandırır. Hiçbir skill\'i başlatmaz.'
        elif auto and s['kind'] == 'skill' and s.get('use') == 'persistent' and x['path'][i][1] in rule.STORES:
            what = self.label(x['path'][i][1], lang)
            head = f'{name} is switched on; when its condition is met it gives you {what}. It starts no skill.' if en else f'{name} açık durur; şartı gerçekleşince sana {what} kazandırır. Hiçbir skill\'i başlatmaz.'
        elif not auto:
            head = f'You use {name}.' if en else f'{name} kullanırsın.'
        else:
            head = f'{name} goes off by itself.' if en and st.rel == 'triggers_on' else f'{name} does its part.' if en else f'{name} kendiliğinden devreye girer.' if st.rel == 'triggers_on' else f'{name} işini yapar.'
        return head

    def role(self, st, i, x, lang):
        last, en = i == len(x['steps']) - 1, lang == 'en'
        if not last and x['path'][i][1] in rule.STORES:       # kaynak veren parça bir şey tetiklemez
            return 'Resource' if en else 'Kaynak'
        if st.sid in self.holds or st.into in book.ACTS and not last and proof.nature(x['links'][i], x['steps'][i + 1], not x['autos'][i + 1]) == 'trigger':
            return 'Trigger' if en else 'Tetikleyen'
        if last:
            return 'Result' if en else 'Sonuç'
        out = x['path'][i][1]
        if out in rule.STORES or out in ('glory', 'combo', 'charge_used', 'infusion_used'):
            return 'Resource' if en else 'Kaynak'
        if out in rules.LASTING:
            return 'State maker' if en else 'Durumu yapan'
        return 'Start' if en and not i else 'Bridge' if en else 'Başlangıç' if not i else 'Ara halka'

    def title(self, x, lang):
        end = x['steps'][-1]
        first = self.t(book.ACTS[x['steps'][0].into], lang) if x['steps'][0].into in book.ACTS else self.sources[x['steps'][0].sid]['name']
        pay = next((k for k in end.pays if k in STRONG), (end.pays or [''])[0])
        name = self.sources[end.sid]['name'] if self.sources[end.sid]['kind'] != 'mod' else ('Rare modifier' if lang == 'en' else 'Rare modu')
        return {'first': first, 'end': name, 'pay': self.t(book.EFFECTS[pay], lang) if pay else ''}

    def brief(self, x, lang, q):
        """Liste kartı: zincir, neye basılır, ne kendiliğinden olur, güven, eksik."""
        steps = x['steps']
        rows, keys = [], int(steps[0].into in book.ACTS and book.ACTS[steps[0].into][2])
        for i, st in enumerate(steps):
            rows.append({'card': self.card(st.sid, lang), 'role': self.role(st, i, x, lang), 'auto': x['autos'][i] and i not in x['hand'], 'out': self.label(x['path'][i][1], lang) if x['path'][i][1] else '', 'trust': book.ORDER[x['links'][i]['rank']] if i < len(x['links']) else ''})
            if st.sid in x['press']:
                keys += 1
                rows[-1]['press'] = keys
            if st.sid in x['givers']:
                rows[-1]['giver'] = self.card(x['givers'][st.sid], lang)
        return {'have': [{'event': self.label(h['event'], lang), 'at': h['at'], 'to': h['to'], 'toName': self.sources[h['to']]['name'], 'by': [{'card': self.card(sid, lang), 'line': self.row(said, lang, sid)} for sid, said in h['by'][:4]], 'fresh': [self.card(s, lang)['name'] for s in h['fresh']]} for h in x['have']], 'startPress': bool(steps[0].into in book.ACTS and book.ACTS[steps[0].into][2]), 'id': self.code(x['path']), 'title': self.title(x, lang), 'start': self.t(book.ACTS[steps[0].into], lang) if steps[0].into in book.ACTS else '', 'steps': rows, 'press': [self.sources[i]['name'] for i in x['press']], 'keys': x['keys'], 'at': x['at'], 'unsaid': [self.sources[i]['name'] for i in x['unsaid']], 'asc': any(self.sources[i]['kind'] == 'ascendancy' for i in x['ids']), 'pas': any(self.sources[i]['kind'] == 'passive' for i in x['ids']), 'level': x['level'], 'levelName': self.t(book.LEVEL[x['level']], lang),
                'ready': [self.sources[i]['name'] for i in x['ready']], 'worn': [self.card(i, lang)['name'] for i in x['ids'] if self.sources[i]['kind'] not in ('skill', 'support')],
                'auto': [self.sources[st.sid]['name'] for i, st in enumerate(steps) if x['autos'][i] and i not in x['hand'] and proof.job(self, x, i) == 'auto'], 'trust': x['trust'], 'trustName': self.t(book.TRUST[x['trust']], lang), 'boss': x['boss'], 'clear': x['scores']['clear'][0] if isinstance(x['scores']['clear'], tuple) else x['scores']['clear'],
                'loop': self.t(book.LOOPS[x['loop']['cls']], lang) if x['loop'] else '', 'needs': [self.need(n, lang) for n in x['needs']], 'more': len(x.get('kin') or ()), 'novel': x['scores']['novel'], 'mine': sum(self.ready.owns(q['ctx'], i)[0] for i in x['ids']) if q.get('ctx') else sum(i in q['own'] for i in x['ids']), 'total': len(x['ids'])}

    def listed(self, x, q, lang):
        """Liste kartı. Açık build varsa ayrıntı sayfasıyla aynı çözüm ve aynı hazırlık özeti kullanılır; kimlik değişmez, böylece bağlantı herkeste aynı zinciri açar."""
        if not q.get('ctx'):
            return self.brief(x, lang, q)
        path, sid = self.ready.settle(x['path'], q)
        y = self.build(path, q)
        if y.get('bad'):
            return self.brief(x, lang, q)
        y['scores'], y['kin'] = self.scores(y, q), x.get('kin') or []
        fit = self.ready.report(y, q['me'], q['ctx'], self.me(y, q['me'], lang, q['ctx']), lang, [m[1] for m in y['met']])
        return {**self.brief(y, lang, q), 'id': self.code(x['path']), 'state': {'key': fit['state'], 'name': fit['name']}, 'filled': [self.sources[i]['name'] for i in dict.fromkeys([*([sid] if sid else []), *(m[1] for m in y['met'])])]}

    def mine(self, raw, q, lang):
        """İstekteki açık build'i sorguya ekler (süzgeç değildir): liste, ayrıntı ve aktarma aynı yerden okur."""
        if isinstance(raw.get('me'), dict):
            q['me'] = self.person(raw['me'], q['own'])
            q['ctx'] = self.ready.read({**q['me'], 'build': raw['me'].get('build')}, lang)
        return q

    def need(self, n, lang):
        sid, events, said = n
        if events == ['empowered_use']:
            made = self.empower(next(st for st in self.by_sid[sid] if st.lent))
            what = made['act']['said'].removeprefix('with ')
            what = what if what.startswith(made['narrow']) else f"{made['narrow']} {what}"
            return {'by': self.sources[sid]['name'], 'what': self.t(book.NEXT, lang).format(what), 'events': events, 'say': self.t(book.NEXT_SAY, lang).format(self.sources[sid]['name']), 'line': self.row(said, lang, sid)}
        names = (' or ' if lang == 'en' else ' ya da ').join(dict.fromkeys(self.label(e, lang) for e in events))
        return {'by': self.sources[sid]['name'], 'what': names, 'events': events, 'line': self.row(said, lang, sid)}

    def full(self, path, q, lang, filled=None):
        """Tek komboun bütün cevabı. filled: eksik halkayı dolduran, build'de zaten olan skill."""
        x = self.build(path, q)
        if x.get('bad'):
            return {'bad': x['bad'], 'why': self.t(book.CUT.get(x['bad'], book.CUT['link']), lang)}
        en = lang == 'en'
        x['scores'], x['kin'] = self.scores(x, q), []
        out = self.brief(x, lang, q)
        for i, (st, row) in enumerate(zip(x['steps'], out['steps'])):
            s = self.sources[st.sid]
            row['say'] = self.doing(st, x['autos'][i], x['links'][i - 1] if i else None, x, i, lang)
            row['line'] = self.row(st.said if s['kind'] != 'skill' or st.fact else (s.get('text') or [''])[0], lang, st.sid)
            row['effects'] = [self.t(book.EFFECTS[k], lang) for k in st.pays[:5]]
            row['rate'], row['calc'] = st.rate, proof.odds(self, x, i, lang)
            row['job'], row['flows'], row['facets'] = self.t(book.JOBS[proof.job(self, x, i)], lang), proof.flows(self, x, i, lang), proof.facets(self, st, lang)
            row['cooldown'] = s.get('cooldown') or 0
            row['swap'] = len(self.swaps(x, i, q, count=30))
            row['must'] = row['swap'] == 0
        out['links'] = []
        for i, link in enumerate(x['links']):
            a, b, how = x['steps'][i], x['steps'][i + 1], 'bypass' if 'bypass' in link['why'] else 'fired' if 'socket' in link['why'] else 'proxy' if 'proxy' in link['why'] else link['rel']
            out['links'].append({'from': i, 'to': i + 1, 'event': self.label(link['event'], lang), 'proof': proof.explain(self, x, i, lang), 'contract': proof.contract(self, x, i), 'rel': self.t(book.RELATION.get(how, book.RELATION['triggers_on']), lang), 'trust': book.ORDER[link['rank']], 'trustName': self.t(book.TRUST[book.ORDER[link['rank']]], lang), 'notes': [self.t(book.WHY[k], lang) for k in link['why'] if k in book.WHY],
                                 'when': self.ix.when(link['when'], lang), 'made': self.row(link['made'].get('said') or link['made']['line'] or (self.sources[a.gem or a.sid].get('text') or [''])[0], lang, a.sid), 'used': self.row(link['used'].get('said') or link['used']['line'], lang, b.sid), 'by': self.sources[a.sid]['name'], 'on': self.sources[b.sid]['name']})
        out['also'] = self.beside(x, lang)
        out['loopInfo'] = {'to': x['loop']['to'], 'event': self.label(x['loop']['event'], lang), 'cls': x['loop']['cls'], 'name': self.t(book.LOOPS[x['loop']['cls']], lang), 'why': self.t(book.LOOP_WHY[x['loop']['why']], lang)} if x['loop'] else None
        out['trustSay'] = self.t(book.TRUST_SAY[x['trust']], lang)
        out['scores'] = [{'key': k, 'name': self.t(v, lang), 'level': x['scores'][k], 'say': self.t(book.LEVELS[x['scores'][k]], lang)} for k, v in book.SCORES.items()]
        out['scenes'] = self.scenes(x, lang)
        me = q.get('me') or {**q, 'known': False}
        out['me'], out['spirit'] = self.me(x, me, lang, q.get('ctx')), self.spirit(x, me, lang)
        out['ready'] = self.ready.report(x, me, q.get('ctx'), out['me'], lang, [m[1] for m in x['met']])
        # Eşya satırları hazırlık özetinden gelir: "gereksinim yok" cümlesi takılı olmayan bir eşya varken yazılamaz.
        out['me'] = [{'ok': 'yes' if p['group'] == 'have' else 'no' if q.get('ctx') else 'unknown', 'key': 'item', 'say': self.t(book.READY_ITEM['have' if p['group'] == 'have' else 'clash' if p['out'] else 'none' if q.get('ctx') else 'open'], lang).format(p['card']['name'], ', '.join(p['out']))} for p in out['ready']['pieces'] if p['card']['kind'] in ('unique', 'base')] + out['me']
        out['filled'] = ([{'card': self.card(filled, lang), 'by': self.sources[path[-2][0].sid]['name'], 'say': self.t(book.FILLED['sure'], lang).format(self.sources[filled]['name']), 'line': None}] if filled else []) + [
            {'card': self.card(sid, lang), 'by': self.need(n, lang)['what'], 'say': self.t(book.FILLED['sure' if sure else 'maybe'], lang).format(self.sources[sid]['name']), 'line': self.row(said, lang, sid)} for n, sid, said, sure in x['met']]
        out['energy'], out['bossRows'], out['levelSay'] = proof.energy(self, x, lang), proof.boss(self, x, lang), self.t(book.LEVEL_SAY[x['level']], lang)
        out['stops'] = self.stops(x, lang)
        out['soft'] = [f'{self.label(e, lang)}: not certain that the chain makes it itself.' if en else f'{self.label(e, lang)}: zincirin bunu kendisinin yaptığı kesin değil.' for e in dict.fromkeys(x['soft'])]
        out['pieces'] = [self.card(i, lang) for i in x['ids']]
        out['ids'] = x['ids']
        return out

    def beside(self, x, lang):
        """Zincirin dışında kalan ama aynı parçalar arasında gerçekten kurulan öteki bağlar (dallar)."""
        out, near = [], {(a.sid, b.sid) for a, b in zip(x['steps'], x['steps'][1:])}
        real = [i for i in x['ids'] if self.sources[i]['kind'] not in ('mod', 'rune', 'base')]
        for a in real:
            for b in real:
                if a == b or (a, b) in near or not self.pair(self.sources[a], self.sources[b]):
                    continue
                y = self.sources[b]
                if 'support' in (y['kind'], self.sources[a]['kind']) and not self.ix.fits(a, b):
                    continue
                link = self.ix.link(a, b)
                if link and not link['conflict'] and not link['gaps'] and link['event'] not in x['events']:
                    out.append({'from': self.sources[a]['name'], 'to': y['name'], 'event': self.label(link['event'], lang), 'line': self.row(link['used'].get('said') or link['used']['line'], lang)})
        return out[:5]

    def scenes(self, x, lang):
        """Altı düşman durumu: olaylara bakarak ne olur. Sayı vermez."""
        en, ev, out = lang == 'en', set(x['events']), []
        dead = x['boss'] == 'no'
        states = [self.label(e, lang) for e in x['events'] if e in rule.BUILDS or e in ('stun', 'shock', 'ignite', 'poison', 'bleed', 'chill')]
        kinds = sorted({f['event'][4:].title() for st in x['steps'] if st.hurts and st.gem for f in self.sources[st.gem]['facts'] if f['rel'] == 'produces' and f['event'].startswith('dmg_') and f['event'] != 'dmg_elemental'})
        def add(key, level, tr, eng):
            out.append({'key': key, 'name': self.t(book.SCENES[key], lang), 'level': level, 'say': eng if en else tr})
        if x['only'] == 'strong':
            add('normal', 'no', 'Bir halka yalnız Rare ve Unique düşmanda çalışıyor; metin böyle yazıyor.', 'One link only works on Rare and Unique enemies; the text says so.')
        else:
            add('normal', 'yes' if not x['needs'] else 'some', 'Zincir kurulur.' if not dead else 'Düşman öldükçe zincir ilerler.', 'The chain runs.' if not dead else 'The chain moves on as enemies die.')
        add('rare', 'some' if dead else 'yes', 'Öldürme isteyen halka, Rare düşman ölene kadar ancak yanındaki küçüklerle çalışır.' if dead else 'Zincir öldürme istemediği için aynı düşman üstünde kurulur.', 'The link that needs a kill only works through nearby weaker enemies until the Rare dies.' if dead else 'The chain needs no kill, so it runs on the same enemy.')
        add('alone', 'no' if dead else 'some' if x['rank'] else 'yes', self.t(book.BOSS['weak'], 'tr') if x['only'] == 'weak' else 'Ölecek başka düşman yoksa zincir kurulmaz.' if dead else 'Zincir tek hedefte kurulabilir.', self.t(book.BOSS['weak'], 'en') if x['only'] == 'weak' else 'With nothing else to kill, the chain does not start.' if dead else 'The chain can run on a single target.')
        add('adds', 'some' if dead else 'yes', 'Boss\'un çağırdığı düşmanları öldürdükçe çalışır.' if dead else 'Zincir hem boss\'ta hem yanındakilerde kurulabilir.', 'Works while you kill the enemies the boss brings.' if dead else 'The chain can run on the boss and its adds.')
        add('resist', 'unknown', f'Zincir yine kurulur; hasarı ({", ".join(kinds)}) dirence takılır. Ne kadar düşeceği hesaplanmaz.' if kinds else 'Hasar türü metinden belli olmuyor.', f'The chain still runs; its damage ({", ".join(kinds)}) meets the resistance. How much is lost is not calculated.' if kinds else 'The damage type is not clear from the text.')
        add('status', 'some' if states else 'yes', f'Şu durumlar geç ya da hiç oluşmayabilir: {", ".join(states)}. O zaman zincir orada durur.' if states else 'Zincir, düşmanda bir durum etkisi istemiyor.', f'These may come late or never: {", ".join(states)}. The chain stops there.' if states else 'The chain needs no ailment on the enemy.')
        return out

    def stops(self, x, lang):
        """Zincir ne zaman durur: yalnız metinde yazan ya da olaydan kesin çıkan nedenler."""
        en, out = lang == 'en', []
        for st, link in zip(x['steps'][1:], x['links']):
            if 'kill' in link['why']:
                out.append('No enemy dies.' if en else 'Düşman ölmezse.')
            if 'after' in link['why']:
                out.append('No enemy dies first.' if en else 'Önce bir düşman ölmezse.')
            if 'empowered' in link['why']:
                out.append('The Empowerment runs out.' if en else 'Güçlendirme biterse.')
            if 'crit' in link['why']:
                out.append('You do not Critically Hit.' if en else 'Kritik vuruş olmazsa.')
            if link['event'] in rule.STORES + ('glory',) and st.rel in ('consumes', 'requires') and not {'optional', 'bypass'} & set(link['why']):
                out.append(f'{self.label(link["event"], lang)} runs out.' if en else f'{self.label(link["event"], lang)} biterse.')
            if {'buildup', 'ailment'} & set(link['why']):
                out.append(f'The enemy resists {self.label(link["event"], lang)}.' if en else f'{self.label(link["event"], lang)} düşmanda oluşmazsa.')
            if 'energy' in link['why']:
                out.append('Energy is not full yet.' if en else 'Energy henüz dolmadıysa.')
        out += [f'The enemy is not affected by {self.label(e, lang)}.' if en else f'Düşmanda {self.label(e, lang)} yoksa.' for e in x['soft']]
        if x['hands']:
            out.append(self.t(book.HANDS, lang))
        for st in x['steps']:
            if st.own:
                out.append(f'You have no {st.own}: read in the piece how it is gained.' if en else f'{st.own} yoksa. Nasıl kazanıldığını parçanın metninde oku.')
            if self.sources[st.sid].get('cooldown'):
                name = self.sources[st.sid]['name']
                out.append(f'{name} is on cooldown (it has one).' if en else f'{name} cooldown\'dayken.')
            if st.rate:
                out.append(f'{self.sources[st.sid]["name"]}: "{st.rate}"')
        return list(dict.fromkeys(out))[:8]

    def me(self, x, q, lang, ctx=None):
        """Teorik uyumdan ayrı: karakterin bunu ŞU AN kullanabilir mi. Bilinmeyen alan 'unknown' kalır, sağlanmış sayılmaz."""
        en, rows = lang == 'en', []
        def add(ok, tr, eng, key=''):
            rows.append({'ok': ok, 'say': eng if en else tr, 'key': key})
        works = lambda i: bool(ctx) and self.ready.owns(ctx, i)[0]
        ascs = {self.sources[i]['asc'] for i in x['ids'] if self.sources[i].get('asc')}
        for a in sorted(ascs):
            name = self.ix.asc_names.get(a, (a, ''))
            add('yes' if q['asc'] == a else 'unknown' if not q['asc'] else 'no', f'Ascendancy: {name[0]} ({name[1]}) gerekli.', f'Ascendancy: needs {name[0]} ({name[1]}).', 'asc')
        cost = proof.spirit(self, x['ids'], q)
        if cost['need'] or cost['have']:
            say = lambda key, *args: tuple(p.format(*args) for p in book.SPIRIT[key])
            if not cost['need'] and cost['free'] is not None and cost['free'] < 0:      # hepsi sende ama aynı anda açık kalamıyor
                add('no', *say('over', cost['total'], cost['held'], -cost['free']), 'spirit')
            elif not cost['need']:
                add('yes', *say('have', ', '.join(cost['have'])), 'spirit')
            elif cost['short']:
                add('no', *say('short', cost['total'], cost['held'], cost['free'], cost['need'], cost['short']), 'spirit')
            elif cost['short'] == 0:
                add('yes', *say('ok', cost['total'], cost['held'], cost['free'], cost['need']), 'spirit')
            elif cost['total'] is not None and cost['total'] < cost['need']:
                add('no', *say('never', cost['need'], cost['total']), 'spirit')
            else:
                add('unknown', *say('open', cost['need']), 'spirit')
        level = max([self.sources[i].get('level') or 0 for i in x['ids'] if self.sources[i]['kind'] in ('unique', 'base') and not works(i)] or [0])
        if level > 1 and (not ctx or q['level'] is not None and level <= q['level']):      # build açıkken eksik seviyeyi eşyanın kendi takma şartı söyler
            add('unknown' if q['level'] is None else 'yes' if level <= q['level'] else 'no', f'Seviye: eşyalar için en az {level}.', f'Level: at least {level} for the items.', 'level')
        arms = set.intersection(*[n for n in (self.ix.weapon_needs(self.sources[i]) for i in x['ids'] if self.sources[i]['kind'] in ('skill', 'unique', 'base')) if n] or [set()])
        if ctx and (arms or any(self.sources[i]['kind'] == 'skill' and self.sources[i].get('weapon') for i in x['ids'])):
            ok, say = self.ready.arms(x, ctx, arms, lang)
            rows.append({'ok': ok, 'say': say, 'key': 'weapon'})
        elif arms:
            q = {**q, 'weapon': q['weapon'] | {self.sources[i].get('type') for i in x['ids'] if self.sources[i].get('slot') == 'weapon'} & arms}      # silahı zincirin kendisi getiriyorsa eksik değildir
            add('yes' if q['weapon'] & arms else 'unknown' if not q['weapon'] else 'no', f'Silah: {", ".join(sorted(arms))}.', f'Weapon: {", ".join(sorted(arms))}.', 'weapon')
        for row in proof.passives(self, x['ids'], q):
            names = ', '.join(row['missing'] or row['names'])
            if row['state'] == 'clash' and row['asc']:        # başka Ascendancy: yukarıda zaten söylendi
                continue
            args = (names, row['cost'], *(() if row['asc'] else (row['free'], row['short'])))
            add(book.PASSIVE_OK[row['state']], *(('Pasif: ' if n == 0 and not row['asc'] else 'Passive: ' if not row['asc'] else 'Ascendancy: ') + p.format(*args) for n, p in enumerate(book.PASSIVE[row['state']])), 'ascpoints' if row['asc'] else 'passive')
        for name in sorted({self.sources[i]['name'] for i in x['press'] if self.mana(self.sources[i]) and not works(i)}):
            row = ctx and self.able(next(i for i in x['press'] if self.sources[i]['name'] == name), ctx)
            pool = ctx and ctx['c']['char'].get('mana')
            if row and pool is not None and row[1] is not None:
                ok = 'yes' if row[1] <= pool else 'no'
                add(ok, *(p.format(name, row[1], pool) for p in book.GEM_CAN['mana' if ok == 'yes' else 'dry']), 'mana')
                continue
            add('unknown', f'Mana: {name} her kullanımda Mana harcar; yetip yetmediği bu ekranda hesaplanmaz.', f'Mana: {name} costs Mana on every use; whether yours is enough is not worked out here.', 'mana')
        settled = set()                                       # karakterin sayıları yazılıysa gem'in hangi seviyesine yettiği söylenir
        for i in x['ids'] if ctx else ():
            s = self.sources[i]
            row = self.able(i, ctx) if s['kind'] == 'skill' and s.get('tier') and not works(i) else None
            if row and row[0] is not None:
                settled.add(i)
                add('yes' if row[0] else 'no', *(p.format(s['name'], row[0]) for p in book.GEM_CAN['yes' if row[0] else 'no']), 'attr')
        gems = [self.sources[i]['name'] for i in x['ids'] if i not in settled and self.sources[i]['kind'] in ('skill', 'support') and (self.sources[i].get('tier') or self.sources[i]['kind'] == 'support') and not works(i)]
        if gems:
            add('unknown', f'Attribute: {", ".join(gems)} için gereken Strength, Dexterity ve Intelligence Atölye\'de görünür.', f'Attributes: the Workshop shows the Strength, Dexterity and Intelligence needed for {", ".join(gems)}.', 'attr')
        lock = [w for w in x['warns'] if w['code'] in ('hidden', 'locked')]
        for w in lock:
            add('unknown', f'{w["names"][0]}: önce başka bir düğüm ya da görev gerekir.', f'{w["names"][0]}: needs another node or quest first.', 'lock')
        return rows

    def able(self, sid, ctx):
        """Karakterin bu gem'i kullanabildiği en yüksek seviye ve o seviyedeki Mana bedeli: (seviye | 0 | None, bedel | None). İstenen nitelik ya da seviye yazılmadıysa None."""
        gem, char, b = self.d.gems[self.sources[sid]['gem']], ctx['c']['char'], self.bench
        needed = [key for word, key in b.ATTRS if (gem.get('req') or {}).get(word)]
        if not char.get('level') or char.get('about') or any(char.get(k) is None for k in needed) or not gem['effects']:
            return None, None
        level = b.highest(gem, gem.get('maxLevel') or 20, char)
        info = (gem['effects'][0].get('info') or {}).get(str(level)) or {}
        fits = level and (info.get('levelRequirement') or 0) <= char['level'] and not any((b.gem_need(gem, level, (gem.get('req') or {}).get(word)) or 0) > char[key] for word, key in b.ATTRS if key in needed)
        return (level if fits else 0), info.get('costMana')

    def mana(self, s):
        gem = self.d.gems.get(s.get('gem')) or {}
        return any((row or {}).get('costMana') for e in gem.get('effects') or () for row in (e.get('info') or {}).values())

    def spirit(self, x, q, lang):
        """Spirit tablosu: [{name, value}] (bilinmeyen değer None) ve yer açma notu."""
        cost = proof.spirit(self, x['ids'], q)
        if not cost['need'] and not cost['have']:
            return None
        return {'rows': [{'key': k, 'name': self.t(v, lang), 'value': cost[k]} for k, v in book.SPIRIT_ROWS.items()], 'notes': [self.t(book.SPIRIT['close'], lang).format(', '.join(cost['close']))] * bool(cost['close']) + [self.t(book.SPIRIT['sets'], lang)]}

    def person(self, mine, own):
        """Atölyedeki karakter: süzgeç değildir, yalnız bütçe ve "şu an kullanabilir miyim" sorusuna bakar."""
        ids = lambda key: [str(n) for n in mine[key] if isinstance(n, (str, int)) and str(n) in self.nodes][:200] if isinstance(mine.get(key), list) else []
        points, sets, held = mine.get('points'), mine.get('sets'), mine.get('held')
        return {**self.query(mine), 'known': True, 'own': set(own), 'held': {h for h in held[:60] if isinstance(h, str) and h in self.sources} if isinstance(held, list) else None, 'cls': str(mine.get('cls') or '')[:40], 'nodes': ids('nodes'),
                'points': points if isinstance(points, int) and not isinstance(points, bool) and 0 <= points <= 300 else None, 'sets': {str(k): v for k, v in list(sets.items())[:200] if v in (1, 2)} if isinstance(sets, dict) else {}}

    def swaps(self, x, i, q, count=12, lost=None):
        """Aynı işi yapan başka parçalar: aynı olay girer, aynı olay çıkar ve iki komşusuna da oturur."""
        st, event = x['path'][i]
        before, after = x['path'][i - 1] if i else None, x['steps'][i + 1] if i + 1 < len(x['steps']) else None
        out, seen = [], {self.sources[s.sid]['name'] for s in x['steps']}
        for to in sorted(self.by_in.get(st.into, ()), key=lambda s: self.order(s, q)):
            s = self.sources[to.sid]
            if s['name'] in seen or not self.allowed(to, q) or after and event not in to.outs or not after and not set(to.pays) & set(st.pays):
                continue
            autos = to.into == FIRED or not self.manual(s)
            drop = lambda code: lost.setdefault(code, []).append(s['name']) if lost is not None and s['name'] not in lost.get(code, ()) else None
            if before and not self.edge(before[0], to, before[1], x['autos'][i - 1]) or after and not self.edge(to, after, event, autos):
                drop('link')
                continue
            path = (*x['path'][:i], (to, event), *x['path'][i + 1:])
            y = self.build(path, q)
            late = not y.get('bad') and any(self.late(i, q) for i in y['ids'] if i not in x['ids'])
            if y.get('bad') or late or y['trust'] == 'missing' and x['trust'] != 'missing':
                drop(y.get('bad') or ('level' if late else 'worse'))
                continue
            if tuple(book.LEVEL).index(y['level']) > tuple(book.LEVEL).index(x['level']) or y['keys'] > x['keys']:      # daha çok tuş isteyen parça aynı oynanış değildir
                drop('style')
                continue
            seen.add(s['name'])
            out.append((to, y))
            if len(out) >= count:
                break
        return out

    # ---------- uçlar ----------
    def start(self, lang):
        """İlk ekran: davranışlar, hedefler ve veri kapsamı. Okunmayan kategori okunmuş gibi yazılmaz."""
        return {'styles': [{'key': k, 'name': self.t(n, lang), 'about': self.t(a, lang), 'front': k in book.FRONT} for k, (n, a, _) in book.STYLES.items()], 'goals': [{'key': k, 'name': self.t(book.EFFECTS[k], lang)} for k in book.GOALS],
                'ascs': [{'id': a, 'name': n, 'cls': c} for a, (n, c) in sorted(self.ix.asc_names.items(), key=lambda r: (r[1][1], r[1][0]))], 'weapons': [w for w in sorted(set(WEAPON.values())) if any(w in (self.ix.weapon_needs(self.sources[st.sid]) or ()) for st in self.steps)], 'version': self.ix.version, 'stamp': self.stamp,
                'read': {k: self.field.seen[k] for k in book.KINDS}}

    def find(self, raw, lang):
        """Bir zincire girebilen parçalar adla aranır (skill, eşya, support, pasif)."""
        words = [w for w in self.bench_fold(str(raw.get('text') or '')[:60]).split() if w]
        kinds, out, seen = set(raw.get('kinds') or REAL) & set(REAL) if isinstance(raw.get('kinds'), list) else set(REAL), [], set()
        for sid, s in self.sources.items():
            named = self.bench_fold(s['name'])
            if s['kind'] in kinds and all(w in named for w in words) and s['name'] not in seen and (sid in self.by_sid or any(self.ix.gem_names.get(g) in self.by_sid for g in s.get('grants') or ())) and (s['kind'] != 'skill' or s.get('tier') or self.givers(sid)):
                out.append(((not words or not named.startswith(words[0]), REAL.index(s['kind']), len(s['name']), s['name']), sid))
        out.sort()
        for _, sid in out:
            seen.add(self.sources[sid]['name'])
        rows = list({self.sources[sid]['name'] + self.sources[sid]['kind']: sid for _, sid in reversed(out)}.values())[::-1]
        return {'list': [self.card(sid, lang) for sid in rows[:30]], 'total': len(rows)}

    def search(self, raw, lang):
        q = self.query(raw)
        q['cls'], q['nodes'] = str(raw.get('cls') or '')[:40], [str(n) for n in raw.get('nodes') or () if isinstance(n, (str, int)) and str(n) in self.bench.d.tree['nodes']][:200] if isinstance(raw.get('nodes'), list) else []
        got = self.discover({k: v for k, v in q.items() if k not in ('cls', 'nodes')})
        size, page = book.LIMITS['page'], q['page']
        rows = got['rows'][page * size:(page + 1) * size]
        self.mine(raw, q, lang)
        out = {'list': [self.listed(x, q, lang) for x in rows], 'total': len(got['rows']), 'page': page, 'size': size, 'unknown': q['unknown'], 'stats': {k: v for k, v in got['stats'].items() if k != 'cut'}, 'cut': self.reasons(got['stats']['cut'], lang)}
        if q['mode'] == 'asc' and q['asc'] and not any(self.sources[st.sid].get('asc') == q['asc'] for st in self.steps):
            out['plain'] = True
        if not got['rows']:
            out['other'] = self.instead(q, lang)
        return out

    def art(self, raw, lang):
        """Oynanış kartının resmi: o davranışın gerçekten bulunan ilk zincirinden bir parça."""
        style = raw.get('style')
        if style not in book.STYLES:
            return None
        rows = self.discover({k: v for k, v in self.query({'style': style}).items() })['rows']
        taken = {v for k, v in self.arts.items() if k != style}
        cards = [self.sources[st.sid] for x in rows[:12] for st in reversed(x['steps'])]
        self.arts[style] = next((s['img'] for s in cards if s.get('img') and s['img'] not in taken), '')
        return {'img': self.arts[style], 'n': len(rows)}

    def reasons(self, cut, lang):
        return [{'code': k, 'n': n, 'why': self.t(book.CUT[k], lang), 'example': dict(zip(('from', 'to', 'line'), self.sample[k])) if k in self.sample else None} for k, n in sorted(cut.items(), key=lambda r: -r[1]) if n and k in book.CUT]

    def instead(self, q, lang):
        """Hiç zincir çıkmadıysa: tek tek süzgeci kaldırınca sonuç veren istekler. Uydurma öneri yok."""
        out = []
        base = {k: v for k, v in q.items() if k not in ('cls', 'nodes')}
        for key, empty, tr, en in (('cap', None, 'Seviye sınırını kaldır', 'Drop the level limit'), ('noasc', False, 'Ascendancy isteyenleri de göster', 'Include the ones that need an Ascendancy'), ('style', '', 'Oynanış seçimini kaldır', 'Drop the playstyle'), ('goal', '', 'Sonuç seçimini kaldır', 'Drop the result'), ('asc', '', 'Ascendancy seçimini kaldır', 'Drop the Ascendancy'), ('weapon', set(), 'Silah seçimini kaldır', 'Drop the weapon'), ('buttons', None, 'Tuş sınırını kaldır', 'Drop the button limit'),
                                   ('boss', False, 'Yalnız boss süzgecini kaldır', 'Drop the boss filter'), ('trust', 'experimental', 'Deneysel zincirleri de göster', 'Include experimental chains'), ('to', [], 'İkinci parçayı kaldır', 'Drop the second piece')):
            if q[key] and q[key] != empty:
                n = len(self.discover({**base, key: empty, 'must': {*base['from'], *(base['to'] if key != 'to' else [])}})['rows'])
                if n:
                    out.append({'drop': key, 'say': en if lang == 'en' else tr, 'n': n})
        return out

    def combo(self, raw, lang):
        q = self.query(raw)
        q['cls'], q['nodes'] = str(raw.get('cls') or '')[:40], [str(n) for n in raw.get('nodes') or () if isinstance(n, (str, int)) and str(n) in self.bench.d.tree['nodes']][:200] if isinstance(raw.get('nodes'), list) else []
        self.mine(raw, q, lang)
        got = self.resolve(raw.get('id'), lang)
        if not got:
            return None
        if got['lost']:
            return {'old': True, 'why': self.t(book.OLD, lang)}
        if not got['path']:
            return self.broken(got, q, lang)
        path, sid = self.ready.settle(got['path'], q)
        out = self.full(path, q, lang, sid)
        if out.get('bad'):
            return self.broken(got, q, lang, out['why'])
        out['link'] = {'id': self.code(got['path']), 'updated': got['updated'], 'notes': got['notes'], 'say': self.t(book.LINKS['changed' if got['notes'] else 'same'], lang).format(got.get('game') or '?') if got['updated'] or got['notes'] else ''}
        return out

    def impact(self, raw, lang):
        """Zincirin istediği eşyalar takılınca ne kaybedilir, ne kazanılır (comboready.Ready.impact). Yalnız açık build varsa."""
        q, path = self.query(raw), self.decode(raw.get('id'))
        me = raw.get('me') if isinstance(raw.get('me'), dict) else None
        if not path or path == 'old' or not me:
            return None
        q['me'] = self.person(me, q['own'])
        ctx = self.ready.read({**q['me'], 'build': me.get('build')}, lang)
        x = ctx and self.build(path, q)
        return self.ready.impact(x, ctx, lang) if x and not x.get('bad') else None

    def swap(self, raw, lang):
        q, path, i = self.query(raw), self.decode(raw.get('id')), raw.get('at')
        if not path or path == 'old' or not isinstance(i, int) or not 0 <= i < len(path):
            return None
        x = self.build(path, q)
        if x.get('bad'):
            return None
        lost = {}
        found = self.swaps(x, i, q, lost=lost)
        return {'at': i, 'now': self.card(path[i][0].sid, lang), 'lost': [{'why': self.t(book.CUT.get(k, book.CUT['link']), lang), 'n': len(v), 'names': v[:4]} for k, v in sorted(lost.items(), key=lambda r: -len(r[1])) if k != 'link'], 'list': [{'id': self.code(y['path']), 'card': self.card(to.sid, lang), 'line': self.row(to.said, lang, to.sid), 'trust': y['trust'], 'trustName': self.t(book.TRUST[y['trust']], lang), 'boss': y['boss'], 'keys': y['keys']} for to, y in found]}

    def fill(self, raw, lang):
        """Eksik kaynağı ya da durumu yapabilen parçalar (zincirle birlikte takılabilenler)."""
        q, path = self.query(raw), self.decode(raw.get('id'))
        events = [e for e in raw.get('events') or () if isinstance(e, str)][:6] if isinstance(raw.get('events'), list) else []
        if not path or path == 'old':
            return None
        out, seen = [], set()
        pieces = [self.sources[st.sid] for st, _ in path]
        for st in [st for st, _ in path if st.lent] if 'empowered_use' in events else ():
            a = next(o for o in self.by_sid[st.sid] if o.outs.get('empowered', {}).get('act'))
            for to in sorted(self.by_in.get('empowered', ()), key=lambda o: (o.sid not in q['own'], self.order(o, q))):
                s = self.sources[to.sid]
                if s['name'] in seen or not self.allowed(to, q) or not self.edge(a, to, 'empowered', False) or not all(self.pair(s, p) for p in pieces if p['id'] != s['id']):
                    continue
                longer = (*path[:-1], (path[-1][0], 'empowered'), (to, '')) if path[-1][0] is st else None
                x = longer and self.build(longer, q)
                if x and x.get('bad'):
                    continue
                seen.add(s['name'])
                out.append({'card': self.card(to.sid, lang), 'line': self.row((s.get('text') or [''])[0], lang, to.sid), 'event': '', 'mine': to.sid in q['own'], **({'id': self.code(longer)} if longer else {})})
                if len(out) >= 24:
                    break
        for e in events:
            for st in sorted(self.by_out.get(e, ()), key=lambda s: (s.sid not in q['own'], self.order(s, q))):
                s = self.sources[st.sid]
                if s['name'] in seen or st.outs[e].get('deed') or not self.allowed(st, q) or s['kind'] == 'support' and not any(p['kind'] == 'skill' and s['gem'] in p['supports'] for p in pieces) or not all(self.pair(s, p) for p in pieces):
                    continue
                seen.add(s['name'])
                said = st.outs[e].get('said') or st.outs[e]['line']
                if s['kind'] == 'skill' and self.label(e, 'en').split()[0][:5].lower() not in said.lower():      # sayı satırı bir şey anlatmaz: skill'in kendi açıklaması yazılır
                    said = (s.get('text') or [said])[0]
                out.append({'card': self.card(st.sid, lang), 'line': self.row(said, lang, st.sid), 'event': self.label(e, lang), 'mine': st.sid in q['own']})
                if len(out) >= 10:
                    break
        return {'list': out}

    def transfer(self, raw, lang, explorer):
        """Atölyeye aktarma özeti. Hiçbir şey yazmaz; yuvası olmayanlar ve eksikler `out` ve `goal.gaps` ile söylenir."""
        got = self.combo(raw, lang)
        if not got or got.get('bad') or got.get('old'):
            return {'blocked': got.get('why') or self.t(book.OLD, lang)} if got else None
        if got['trust'] == 'invalid':                         # çalışmayan zincir taşınmaz
            return None
        path, en = self.decode(got['id']), lang == 'en'       # build'deki skill'le tamamlanan zincir de aynı kimlikle okunur
        known = [i for i in got['ids'] if i in explorer.ix.sources]
        out = explorer.transfer({'ids': known, 'lang': lang, 'filters': raw.get('filters') or {}})
        inside = {}
        for (a, event), (b, _) in zip(path, path[1:]):
            if event == FIRED:
                inside[self.sources[b.sid]['gem']] = self.sources[a.sid]['gem']
        skills, loose, by = [], [], {k['gem']: k for k in out['skills']}
        for gem, host in inside.items():                      # yuva, eşyanın ya da düğümün verdiği skill'de: oraya sen takarsın
            if gem in by and host not in by:
                name, into = self.sources['gem:' + gem]['name'], self.sources['gem:' + host]['name']
                loose.append(f'Socket {name} into {into}' if en else f'{name}, {into} yuvasına takılmalı')
        for k in out['skills']:
            host = by.get(inside.get(k['gem']))
            if host is not None:                               # meta gem'in içindeki skill ayrı bir gem yuvası değildir
                host.setdefault('inside', []).append({'gem': k['gem']})
                host['supports'] = list(dict.fromkeys([*host['supports'], *k['supports']]))[:5]
            else:
                skills.append(k)
        out['skills'] = skills
        for (st, _), a in zip(path, self.autos(path)):          # ana hasar adayı: basılan ve hasar veren son skill
            if not a and st.hurts:
                for k in skills:
                    k['role'] = 'main' if k['gem'] == self.sources[st.sid].get('gem') else ''
        for i in got['ids']:
            s = self.sources[i]
            if s['kind'] in ('mod', 'rune', 'base'):
                where = ', '.join(s.get('slots') or [s.get('slot') or '']) if s['kind'] != 'mod' else ', '.join(sorted({w.split('_')[0] for w in s['slots']})[:4])
                out['out'].append({'card': self.card(i, lang), 'why': (f'Put it on the item yourself ({where}); Exilepedia does not invent a Rare item.' if s['kind'] != 'base' else 'Choose this base yourself; its other modifiers are unknown.') if en else (f'Bunu eşyaya sen koyarsın ({where}); Exilepedia Rare eşya uydurmaz.' if s['kind'] != 'base' else 'Bu tabanı sen seçersin; öteki modları bilinmiyor.')})
                loose.append((s['name'] if s['kind'] != 'mod' else 'Rare: ' + s['name'])[:120])
        out['goal']['gaps'] = [*[f'{n["by"]}: {n["what"]}' for n in got['needs']], *got['soft'], *loose][:12]
        arms = self.arms(got['ids'])
        if arms and not out['goal'].get('weapon'):
            out['goal']['weapon'] = sorted(arms)[0]           # zincirin zorunlu silah türü kaybolmaz
        out['risk'], out['trust'], out['trustName'], out['spirit'] = self.t(book.RISK[got['trust']], lang) if got['trust'] in book.RISK else '', got['trust'], got['trustName'], got['spirit']
        out['ready'], out['filled'], out['merge'] = got['ready'], got['filled'], {**{p['slot']: p['card']['name'] for p in got['ready']['pieces'] if p['group'] == 'have' and p['slot'] and p['card']['kind'] == 'unique'}, **got['ready']['merge']}
        out['me'], out['skeleton'], out['ascName'] = got['me'], True, self.ix.asc_names.get(out['char'].get('asc') or '', ('',))[0]
        return out

    def arms(self, ids):
        """Zincirdeki bütün parçaların ortak silah türleri; silah istemiyorsa boş."""
        rows = [set(n) for n in (self.ix.weapon_needs(self.sources[i]) for i in ids if self.sources[i]['kind'] in ('skill', 'unique', 'base')) if n]
        return set.intersection(*rows) if rows else set()

    def diag(self, lang):
        """Geliştirici tanısı: ne okundu, ne okunamadı, kaç adım ve halka var."""
        kinds, edges, trust = Counter(self.sources[st.sid]['kind'] for st in self.steps), 0, Counter()
        for (_, _, event, _), link in [(k, v) for k, v in list(self.memo.items()) if len(k) == 4 and isinstance(k[0], int)]:
            if link:
                edges += 1
                trust[book.ORDER[link['rank']]] += 1
        silent, shown = Counter(), {}
        for sid, s in self.sources.items():
            if sid not in self.by_sid:
                silent[s['kind']] += 1
                for line in s.get('text') or ():
                    if len(shown.setdefault(s['kind'], [])) < 12 and TRIGGERISH.search(line) and not any(f['rel'] in DRIVES for f in s['facts']):
                        shown[s['kind']].append({'name': s['name'], 'line': line[:220]})
        used = Counter(e for st in self.steps for e in (st.into, *st.outs) if e)
        lines = {}
        for s in self.sources.values():
            row = lines.setdefault(s['kind'], [0, 0])
            row[0] += len(s.get('text') or ())
            row[1] += len({f['line'] for f in s['facts'] if f['line']} & set(s.get('text') or ()))
        return {'version': self.ix.version, 'lines': {k: {'all': a, 'read': b} for k, (a, b) in lines.items()}, 'stamp': self.stamp, 'read': [{'kind': k, 'name': self.t(book.KINDS[k], lang), 'read': self.field.seen[k], 'steps': kinds[k], 'pieces': len({st.sid for st in self.steps if self.sources[st.sid]['kind'] == k}), 'silent': self.field.seen[k] - len({st.sid for st in self.steps if self.sources[st.sid]['kind'] == k})} for k in book.KINDS],
                'steps': len(self.steps), 'events': [{'name': self.label(e, lang), 'n': n} for e, n in used.most_common(40)], 'edges': edges, 'trust': dict(trust), 'cut': self.reasons(self.cut, lang), 'unread': [{'kind': k, 'name': self.t(book.KINDS[k], lang), 'rows': v} for k, v in shown.items() if v], 'limits': book.LIMITS}

    def handle(self, raw, explorer=None, fold=None):
        """POST /api/combo. Tanınmayan iş ValueError (400), bulunamayan kimlik None (404)."""
        lang, op = 'en' if raw.get('lang') == 'en' else 'tr', raw.get('op')
        if fold:
            self.bench_fold = fold
        if op == 'start':
            return self.start(lang)
        if op == 'diag':
            return self.diag(lang)
        if op == 'transfer':
            return self.transfer(raw, lang, explorer)
        ops = {'art': self.art, 'search': self.search, 'find': self.find, 'combo': self.combo, 'swap': self.swap, 'fill': self.fill, 'impact': self.impact}
        if op not in ops:
            raise ValueError
        return ops[op](raw, lang)
