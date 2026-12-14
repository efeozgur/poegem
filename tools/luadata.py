"""PoB'nin Lua veri dosyalarını KOD ÇALIŞTIRMADAN okuyan küçük ayrıştırıcı.

Yalnızca veri (metin, sayı, tablo) çözülür. Fonksiyon gövdeleri atlanır,
çağrılar ve ifadeler Opaque olarak kalır; hiçbir şey yürütülmez.
"""
import re

TOKEN = re.compile(r'''
    (?P<ws>\s+)
  | (?P<comment>--\[(?P<ceq>=*)\[.*?\](?P=ceq)\]|--[^\n]*)
  | (?P<long>\[(?P<leq>=*)\[.*?\](?P=leq)\])
  | (?P<str>"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*')
  | (?P<num>0[xX][0-9a-fA-F]+|(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)
  | (?P<name>[A-Za-z_]\w*)
  | (?P<op>\.\.\.|\.\.|==|~=|<=|>=|<<|>>|//|::|[-+*/%^#<>=(){}\[\];:,.&|~])
''', re.VERBOSE | re.DOTALL)

ESCAPES = {'n': '\n', 't': '\t', 'r': '\r', '\\': '\\', '"': '"', "'": "'"}
BINARY = {'+', '-', '*', '/', '%', '^', '..', '==', '~=', '<', '>', '<=', '>=', '//', '&', '|', '~', '<<', '>>', 'and', 'or'}


class Opaque:
    """Değeri yürütme gerektiren ifade."""


def unescape(body):
    def repl(m):
        e = m.group(1)
        return chr(int(e)) if e.isdigit() else ESCAPES.get(e, e)
    text = re.sub(r'\\(\d{1,3}|.)', repl, body, flags=re.DOTALL)
    # \ddd kaçışları UTF-8 baytlarıdır
    try:
        return text.encode('latin-1').decode('utf-8')
    except UnicodeError:
        return text


def tokenize(src):
    pos, out = 0, []
    while pos < len(src):
        m = TOKEN.match(src, pos)
        if not m:
            raise SyntaxError(f'tanınmayan karakter: {src[pos:pos + 40]!r}')
        pos = m.end()
        kind = m.lastgroup
        if kind in ('ws', 'comment'):
            continue
        text = m.group(kind)
        if kind == 'str':
            out.append(('str', unescape(text[1:-1])))
        elif kind == 'long':
            n = text.index('[', 1) + 1
            out.append(('str', text[n:-n]))
        elif kind == 'num':
            v = int(text, 16) if text[:2].lower() == '0x' else float(text)
            out.append(('num', int(v) if v == int(v) else v))
        else:
            out.append((kind, text))
    out.append(('eof', None))
    return out


class Parser:
    def __init__(self, src):
        self.t = tokenize(src)
        self.i = 0

    def peek(self, k=0):
        return self.t[self.i + k]

    def is_(self, text, k=0):
        kind, value = self.t[self.i + k]
        return kind in ('op', 'name') and value == text

    def take(self, text=None):
        tok = self.t[self.i]
        if text is not None and not self.is_(text):
            raise SyntaxError(f'{text!r} beklenirken {tok!r}')
        self.i += 1
        return tok

    def skip_balanced(self, open_, close):
        depth = 0
        while True:
            if self.is_(open_):
                depth += 1
            elif self.is_(close):
                depth -= 1
            self.i += 1
            if depth == 0:
                return

    def skip_function(self):
        depth = 0
        while True:
            kind, v = self.take()
            if kind == 'eof':
                raise SyntaxError('kapanmayan fonksiyon')
            if kind == 'name':
                if v in ('function', 'if', 'do', 'repeat'):
                    depth += 1
                elif v in ('end', 'until'):
                    depth -= 1
                    if depth == 0:
                        return

    def expr(self):
        value = self.unary()
        while self.peek()[0] in ('op', 'name') and self.peek()[1] in BINARY:
            self.take()
            self.unary()
            value = Opaque()
        return value

    def unary(self):
        kind, v = self.peek()
        if self.is_('-'):
            self.take()
            x = self.unary()
            return -x if isinstance(x, (int, float)) else Opaque()
        if self.is_('not') or self.is_('#'):
            self.take()
            self.unary()
            return Opaque()
        if kind in ('str', 'num'):
            self.take()
            return v
        if self.is_('{'):
            return self.table()
        if self.is_('function'):
            self.skip_function()
            return Opaque()
        if self.is_('('):
            self.skip_balanced('(', ')')
            return self.suffix(Opaque())
        if kind == 'name':
            self.take()
            if v in ('true', 'false', 'nil'):
                return {'true': True, 'false': False, 'nil': None}[v]
            # SkillType.X gibi adlar metin olarak saklanır
            return self.suffix(v)
        raise SyntaxError(f'beklenmeyen {self.peek()!r}')

    def suffix(self, value):
        while True:
            if self.is_('.') or self.is_(':'):
                self.take()
                name = self.take()[1]
                value = f'{value}.{name}' if isinstance(value, str) else Opaque()
            elif self.is_('('):
                self.skip_balanced('(', ')')
                value = Opaque()
            elif self.is_('['):
                self.skip_balanced('[', ']')
                value = Opaque()
            else:
                return value

    def table(self):
        self.take('{')
        out, n = {}, 0
        while not self.is_('}'):
            if self.is_('['):
                self.take()
                key = self.expr()
                self.take(']')
                self.take('=')
                out[key] = self.expr()
            elif self.peek()[0] == 'name' and self.is_('=', 1):
                key = self.take()[1]
                self.take('=')
                out[key] = self.expr()
            else:
                n += 1
                out[n] = self.expr()
            if self.is_(',') or self.is_(';'):
                self.take()
        self.take('}')
        return out


def seq(table):
    """Lua ipairs karşılığı."""
    out, i = [], 1
    while table and table.get(i) is not None:
        out.append(table[i])
        i += 1
    return out


def load_return(src):
    """`return { ... }` biçimindeki dosya."""
    p = Parser(src)
    while not p.is_('return'):
        p.take()
    p.take()
    return p.table()


def load_assignments(src, variable):
    """`variable["anahtar"] = { ... }` atamalarının tümü."""
    p = Parser(src)
    out = {}
    while p.peek()[0] != 'eof':
        if p.is_(variable) and p.is_('[', 1) and p.peek(2)[0] == 'str' and p.is_(']', 3) and p.is_('=', 4):
            key = p.peek(2)[1]
            p.i += 5
            out[key] = p.expr()
        else:
            p.i += 1
    return out
