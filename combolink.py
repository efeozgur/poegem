"""Kombo bağlantıları: zincirin kalıcı adı.

Kimlik sıra numarası taşımaz; her adım parçanın kendi adıyla ve başladığı olayla yazılır, bu yüzden motor ya da veri değişince de okunur:

    2.<oyun>.<kural sürümü>.<halkaların güveni>.<adım>.<adım>...        adım = tür*ad*başlatan olay*çıkan olay[*kaçıncı]

Arama başlangıcı, hedefi ve istenen koşullar adresin öteki alanlarında (f, t, s, g ...) durur. Eski biçim (1.61.1: damga + sıra numaraları)
combolinks.json'daki tabloyla bu ada çevrilir. Burada hiçbir bağ doğru sayılmaz: combo.Finder zinciri her açılışta yeniden kurar ve doğrular.
"""
import json
import re
import unicodedata
from collections import Counter
from pathlib import Path

KINDS = {'skill': 'sk', 'support': 'su', 'unique': 'un', 'passive': 'pa', 'ascendancy': 'as', 'mod': 'mo', 'base': 'ba', 'rune': 'ru'}
OF = {v: k for k, v in KINDS.items()}
OLD = re.compile(r'[0-9a-f]{5}\.')
MAX = 900


def slug(text):
    flat = unicodedata.normalize('NFKD', text).encode('ascii', 'ignore').decode()
    return re.sub(r'[^a-z0-9]+', '-', flat.lower()).strip('-')


def titled(key):
    """Kalkmış parçanın okunur adı: elimizde yalnız bağlantıdaki yazılışı kaldı."""
    return ' '.join(w if w in ('of', 'the', 'on', 'and', 'to', 'in') and i else w.capitalize() for i, w in enumerate(key.split('-')))


class Names:
    """Parça <-> kısa ad. Aynı adı taşıyan iki parça varsa ikisi de kendi kimliğiyle yazılır."""

    def __init__(self, sources, by_sid):
        self.by_sid = by_sid
        plain = {sid: (KINDS[s['kind']], self.key(sid, s)) for sid, s in sources.items() if s['kind'] in KINDS}
        seen = Counter(plain.values())
        self.of = {sid: k if seen[k] == 1 else (k[0], slug(sid.split(':', 1)[1])) for sid, k in plain.items()}
        self.sid = {k: sid for sid, k in self.of.items()}

    @staticmethod
    def key(sid, s):
        tail = sid.split(':', 1)[1]
        return slug(tail) if s['kind'] in ('passive', 'ascendancy', 'mod', 'rune') else slug(s['name']) or slug(tail)

    def step(self, st, event=''):
        same = [o for o in self.by_sid[st.sid] if o.into == st.into]
        n = next(i for i, o in enumerate(same) if o is st)
        return '*'.join([*self.of[st.sid], st.into, event, *([str(n)] if n else [])]).rstrip('*')

    def write(self, path, game, rules, ranks):
        return '.'.join(['2', game.replace('.', '-'), rules, ''.join(map(str, ranks)) or '0', *(self.step(st, e) for st, e in path)])

    def read(self, code, stages):
        """Bağlantı -> {'game', 'rules', 'ranks', 'steps': [{'sid', 'name', 'kind', 'into', 'event', 'step'}]}; bozuksa None. Bulunamayan parçada sid, işini yapmayan parçada step boş kalır."""
        head, *rest = str(code or '')[:MAX].split('.')
        if head != '2' or not 4 <= len(rest) <= 3 + stages or not re.fullmatch(r'\d*', rest[2]):
            return None
        out = []
        for i, part in enumerate(rest[3:]):
            bits = part.split('*')
            if not 2 <= len(bits) <= 5 or bits[0] not in OF or not all(re.fullmatch(r'[\w-]*', b, re.A) for b in bits):
                return None
            kind, key, into, event, n = (*bits, '', '', '')[:5]
            sid, last = self.sid.get((kind, key), ''), i == len(rest) - 4
            if not key or bool(event) == last:
                return None
            same = [st for st in self.by_sid.get(sid, ()) if st.into == into]
            same = same[int(n):int(n) + 1] + same if n.isdigit() and len(n) < 3 else same
            out.append({'sid': sid, 'name': titled(key), 'kind': OF[kind], 'into': into, 'event': event, 'step': next((st for st in same if last or event in st.outs), None)})
        return {'game': rest[0].replace('-', '.'), 'rules': rest[1], 'ranks': [int(c) for c in rest[2]], 'steps': out}


class Legacy:
    def __init__(self, path=Path(__file__).with_name('combolinks.json')):
        try:
            self.all = json.loads(path.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            self.all = {}

    def modern(self, code):
        """Eski kimlik -> yeni kimlik; tablosu yoksa 'lost', bozuksa None."""
        code = str(code or '')[:200]
        if not OLD.match(code):
            return None
        stamp, body = code.split('.', 1)
        table = self.all.get(stamp)
        if not table:
            return 'lost'
        parts = []
        try:
            for bit in body.split('-'):
                n, _, e = bit.partition('_')
                kind, key, into, _none, at = (*table['steps'][int(n, 36)].split('*'), '', '', '')[:5]
                parts.append('*'.join([kind, key, into, table['events'][int(e, 36)] if e else '', at]).rstrip('*'))
        except (ValueError, IndexError):
            return None
        return '.'.join(['2', table['game'].replace('.', '-'), table['rules'], '', *parts])
