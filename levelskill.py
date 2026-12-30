"""Seviyeye göre skill (Atölye ve Build Çözümleyici, op: levelskill): yüksek seviyeli bir build'in skill'lerinden hangisini şimdi kullanabilirsin, açılmayanın yerine ne kullanırsın, ne zaman geçersin.

Silah şartını Discovery.wield, nitelik şartını Bench.gem_need, ön koşulu Loop.wants/makes, support uyumunu gem'in kendi listesi söyler; burada yeni mekanik kuralı YOKTUR.
Bilinmeyen (yazılmamış) sayı karşılanmış sayılmaz: 'unknown' döner. Öneri "en güçlüsü" değil "en çok benzeyeni"dir; DPS söylenmez.
"""
import discovery
import mechrules as rules

# Uncut Skill / Support Gem kademelerinin düşmeye başladığı seviye: web/buildsummary.js ile aynı tablo (tests/test_levelskill.py karşılaştırır).
SKILL_AT = (1, 1, 4, 7, 11, 15, 19, 23, 27, 32, 37, 42, 47, 53, 59, 62)
SUPPORT_AT = (0, 1, 16, 33, 45, 55)
OFFS = ('Shield', 'Buckler', 'Focus', 'Quiver')
ALTS, KIT = 3, 4
APART = {'Warcry', 'Totem', 'Minion', 'Mark', 'Banner'}          # bu etiketlerde biri varsa öteki de öyle olmalı: nara, saldırının yerini tutmaz


class LevelSkill:
    def __init__(self, advisor):
        self.a, self.b, self.d, self.ix = advisor, advisor.b, advisor.d, advisor.ix
        self.ranks = {}                                        # "Fortress" -> [Fortress I, II, III]
        for g in self.d.gems.values():
            if g.get('support'):
                self.ranks.setdefault(self.root(g), []).append(g)

    @staticmethod
    def root(gem):
        name, _, tail = gem['name'].rpartition(' ')
        return name if tail in ('I', 'II', 'III', 'IV', 'V') else gem['name']

    @staticmethod
    def opens(s):
        return SKILL_AT[s['tier']] if 0 < s['tier'] < len(SKILL_AT) else 1

    @staticmethod
    def support_at(gem):
        return (gem.get('drop') or {}).get('level') or (SUPPORT_AT[gem['tier']] if 0 < (gem.get('tier') or 0) < len(SUPPORT_AT) else 1)

    # ---------- istek ----------
    def handle(self, request):
        """{op: 'levelskill', level, hold: {main, off}, stats: {str, dex, int, spirit}}. hold boşsa build'in silah türü sayılır; 'none' = boş el."""
        level = request.get('level')
        if not isinstance(level, int) or isinstance(level, bool) or not 1 <= level <= 100:
            raise ValueError('seviye')
        body = {k: v for k, v in request.items() if k not in ('level', 'hold', 'stats')}
        c = self.a.look(body)
        t, lang = c['t'], c['lang']
        stats = request.get('stats') if isinstance(request.get('stats'), dict) else {}
        char = {'cls': c['char'].get('cls', ''), 'asc': '', 'unlocked': [], 'level': level, **{k: int(v) for k in ('str', 'dex', 'int', 'spirit') for v in [stats.get(k)] if isinstance(v, (int, float)) and not isinstance(v, bool) and 0 <= v < 10000}}
        hold = request.get('hold') if isinstance(request.get('hold'), dict) else {}
        me, target = self.arms(hold, c['load']), self.arms({}, c['load'])
        x = {'c': c, 't': t, 'lang': lang, 'n': 1 if lang == 'en' else 0, 'char': char, 'level': level, 'load': me['load'], 'told': bool(hold.get('main')), 'sure': me['sure'], 'target': target['load'], 'kit': []}
        picks = [p for p in self.b.picks(self.a.ready({k: v for k, v in body.items() if k not in ('op', 'gear')})) if not p['off']]
        known = {p['s']['id'] for p in picks}
        picks += [{**p, 'given': True} for p in c['given'] if p['s']['id'] not in known]
        checks = [self.checks(p['s'], x, p) for p in picks]
        x['kit'] = [p['s'] for p, got in zip(picks, checks) if not p.get('host') and self.verdict(got) in ('now', 'unknown')]
        checks = [got + self.before(p['s'], x) if not p.get('host') else got for p, got in zip(picks, checks)]
        x['have'] = {p['s']['name'] for p in picks} | {p['s'].get('plain') for p in picks}
        rows, taken = [], set()
        order = sorted(range(len(picks)), key=lambda i: not (c['main'] and picks[i]['s']['id'] == c['main']['id']))
        for i in order:                                         # ana skill önce seçer: aynı yedek iki skill'e birden önerilmez
            row = self.row(picks[i], checks[i], x, taken)
            taken |= {a['name'] for a in row['alts'][:1]}
            rows.append((i, row))
        rows = [row for _, row in sorted(rows, key=lambda r: (not r[1]['main'], r[0]))]
        shut = {r['name']: r for r in rows if not r['host'] and r['state'] not in ('now', 'unknown')}
        for r in rows:                                          # meta gem açılmadan içindeki skill de çalışmaz
            if r['host'] in shut and r['state'] in ('now', 'unknown'):
                r.update(state=shut[r['host']]['state'], at=max(r['at'], shut[r['host']]['at']), checks=r['checks'] + [{'key': 'host', 'ok': False, 'text': t(f'Onu taşıyan {r["host"]} henüz yok.', f'You do not have {r["host"]}, which holds it, yet.')}])
        self.idle(rows, picks, x)
        return {'level': level, 'main': c['main'] and c['main']['name'], 'rows': rows, 'steps': self.steps(rows, level),
                'hold': {'main': (me['load']['main'] or {}).get('type', ''), 'off': (me['load']['off'] or {}).get('type', ''), 'asked': bool(hold.get('main')), 'build': (target['load']['main'] or {}).get('type', ''), 'offSure': me['sure']}}

    def arms(self, hold, load):
        """Elindekiler yalnız türüyle bilinir: o seviyedeki silahın satırları yazılmadı, varmış gibi sayılmaz. sure: yan elin ne olduğu biliniyor mu."""
        plain = lambda kind: self.d.item({'name': kind, 'type': kind}) if kind else None
        kind = lambda part: (load[part] or {}).get('type', '')
        main, off = str(hold.get('main') or ''), str(hold.get('off') or '')
        picked = main if main in discovery.WEAPONS or main == 'none' else ''
        right = picked if picked and picked != 'none' else '' if picked else kind('main')
        left = off if off in OFFS else '' if off == 'none' or picked and right != kind('main') else kind('off')
        two = {} if picked else {part: plain(kind(part)) for part in ('main2', 'off2')}
        return {'load': {'main': plain(right), 'off': plain(left), 'main2': None, 'off2': None, **two, 'items': []}, 'sure': bool(off) or not picked or right == kind('main')}

    # ---------- kullanabilir miyim ----------
    def checks(self, s, x, pick=None, load=None):
        """[{key, ok: True | False | None (bilinmiyor), text}]: seviye, silah, nitelik, Spirit. Ön koşul ayrı (before)."""
        t, char, out = x['t'], x['char'], []
        add = lambda key, ok, tr, en: out.append({'key': key, 'ok': ok, 'text': t(tr, en)})
        load = load or x['load']
        if pick and (pick.get('given') or not s['tier']):
            by = pick.get('by') or ''
            add('giver', False, f'Gem olarak takılmaz; {by or "bir eşya ya da pasif"} veriyor. O parçayı alınca gelir.', f'Not a gem you socket; {by or "an item or a passive"} grants it. It comes with that piece.')
            return out
        at, level = self.opens(s), x['level']
        add('level', at <= level, f'{at}. seviyede açılır.' if at > level else f'Seviyen yetiyor ({at}+).', f'Unlocks at level {at}.' if at > level else f'Your level is enough ({at}+).')
        if s['weapon'] and s.get('who') not in ('minion', 'triggered'):
            got, held = self.d.wield(s, load), (load['main'] or {}).get('type', '')
            if got == 'yes':
                add('weapon', True, f'Elindeki silahla çalışır ({held or "boş el"}).', f'Works with your weapon ({held or "unarmed"}).')
            elif got == 'set2':
                add('weapon', True, f'2. silah setiyle çalışır ({(load["main2"] or {}).get("type", "")}).', f'Works with weapon set 2 ({(load["main2"] or {}).get("type", "")}).')
            elif not held and not x['told']:
                add('weapon', None, f'{s["weapon"]} ister; silahını seçmedin.', f'Needs {s["weapon"]}; you did not choose your weapon.')
            elif got in ('no', 'unarmed') or x['sure'] or load is not x['load']:
                add('weapon', False, f'{s["weapon"]} ister; elinde {held or "silah yok"}{" + " + load["off"]["type"] if load["off"] else ""}.', f'Needs {s["weapon"]}; you hold {held or "no weapon"}{" + " + load["off"]["type"] if load["off"] else ""}.')
            else:
                add('weapon', None, f'{s["weapon"]} ister; yan elinde ne olduğunu yazmadın.', f'Needs {s["weapon"]}; you did not say what is in your off hand.')
        gem = self.d.gems[s['gem']]
        usable = self.gem_level(s, max(level, at))
        for word, key in self.b.ATTRS:
            ask = self.b.gem_need(gem, usable, (gem.get('req') or {}).get(word))
            low = self.b.gem_need(gem, s['tier'], (gem.get('req') or {}).get(word))       # gem'in açıldığı ilk seviye yeter
            ask = min(a for a in (ask, low) if a is not None) if ask is not None or low is not None else 0
            if ask:
                have = char.get(key)
                add(key, None if have is None else have >= ask, f'Yaklaşık {ask} {word} ister' + ('.' if have is None else f'; sende {have}' + (f', {ask - have} eksik.' if have < ask else '.')), f'Needs about {ask} {word}' + ('.' if have is None else f'; you have {have}' + (f', {ask - have} short.' if have < ask else '.')))
        if s['spirit'] and not (pick or {}).get('host'):
            have = char.get('spirit')
            add('spirit', None if have is None else have >= s['spirit'], f'{s["spirit"]} Spirit ayırır' + ('.' if have is None else f'; sende {have}.'), f'Reserves {s["spirit"]} Spirit' + ('.' if have is None else f'; you have {have}.'))
        return out

    def before(self, s, x, crew=None):
        """Onsuz kullanılamayan kaynaklar (Charge, durum ...): kendisi ya da şimdi kullanabildiğin bir skill yaratıyor mu."""
        out, t, lang = [], x['t'], x['lang']
        for want in self.b.loop.wants(s):
            if not want['strict']:
                continue
            events = list(dict.fromkeys([want['event'], *want['either']]))
            maker = next((m['name'] for m in [s, *(crew or x['kit'])] for e in events if m['use'] == 'used' and self.b.loop.makes(m, e, x['load'], x['char'], lang)), '')
            name = (' ya da ' if lang == 'tr' else ' or ').join(dict.fromkeys(self.ix.name(e, lang) for e in events))
            if maker:
                out.append({'key': 'before', 'ok': True, 'text': t(f'{name} ister; {maker} yaratabilir.', f'Needs {name}; {maker} can create it.')})
            elif want['feeders']:
                out.append({'key': 'before', 'ok': None, 'text': t(f'{name} ister; dövüşürken dolar.', f'Needs {name}; it fills as you fight.')})
            else:
                out.append({'key': 'before', 'ok': None, 'miss': True, 'text': t(f'{name} ister; şimdi kullanabildiğin skill\'lerden hiçbiri bunu yaratmıyor.', f'Needs {name}; none of the skills you can use now creates it.')})
        return out

    @staticmethod
    def verdict(checks):
        """now | later (yalnız seviye) | weapon | lack (nitelik / Spirit) | given | unknown."""
        bad = [r['key'] for r in checks if r['ok'] is False]
        for key, state in (('giver', 'given'), ('level', 'later'), ('weapon', 'weapon')):
            if key in bad:
                return state
        return 'lack' if bad else 'unknown' if any(r['ok'] is None for r in checks) else 'now'

    def gem_level(self, s, level):
        """Karakterin bu seviyede kullanabileceği en yüksek gem seviyesi (oyun verisindeki seviye şartı)."""
        info = (self.d.gems[s['gem']]['effects'] or [{}])[0].get('info') or {}
        return max((int(k) for k, v in info.items() if int(k) <= 20 and (v.get('levelRequirement') or 0) <= level), default=None)

    # ---------- satır ----------
    def row(self, pick, checks, x, taken):
        s, main = pick['s'], x['c']['main']
        state = self.verdict(checks)
        is_main = bool(main) and s['id'] == main['id'] and not pick.get('host')
        row = {**self.face(s), 'name': s['name'], 'main': is_main, 'host': pick.get('host') or '', 'at': 0 if state == 'given' else self.opens(s), 'state': state, 'checks': checks, 'gemLevel': self.b.highest(self.d.gems[s['gem']], 20, x['char']) if state in ('now', 'unknown') else None,
               'supports': self.supports(s, pick['supports'], x), 'alts': [], 'swap': [], 'arm': '', 'idle': ''}
        if state in ('later', 'weapon', 'lack') and not pick.get('host') or state == 'given' and is_main:
            row['alts'] = self.similar(s, pick, x, x['load'], is_main, taken)
            if (x['target']['main'] or {}).get('type') != (x['load']['main'] or {}).get('type') and x['target']['main']:
                if state == 'weapon' and self.verdict(self.checks(s, x, pick, x['target'])) in ('now', 'unknown'):
                    row['arm'] = x['target']['main']['type']       # skill'in kendisi açık; eksik olan yalnız build'in silahı
                    return row
                seen = {a['name'] for a in row['alts']}
                row['swap'] = [a for a in self.similar(s, pick, x, x['target'], is_main, taken) if a['name'] not in seen and a['weapon']][:2]
        return row

    def face(self, s):
        return {'gem': s['gem'], 'slug': self.d.gems[s['gem']].get('slug') or '', 'img': s.get('img') or '', 'weapon': s['weapon'], 'type': s['type']}

    def supports(self, s, ids, x):
        """Build'in bu skill'e taktığı support'lar: açık mı, kapalıysa aynı support'un açık bir alt kademesi var mı."""
        out = []
        for i in ids:
            g = self.d.gems[i]
            at, lower = self.support_at(g), None
            if at > x['level']:
                lower = max((r for r in self.ranks.get(self.root(g), ()) if r['id'] not in ids and self.support_at(r) <= x['level'] and r['id'] in s['supports']), key=lambda r: r['tier'], default=None)
            out.append({'gem': i, 'name': g['name'], 'img': g.get('icon') or '', 'at': at, 'ok': at <= x['level'], 'lower': lower and {'gem': lower['id'], 'name': lower['name']}})
        return out

    # ---------- yedek ----------
    @staticmethod
    def jobs(s):
        return {(f['rel'], f['event']) for f in s['facts'] if f['conf'] == 'text' and f['rel'] in ('produces', 'consumes') and f['event'] not in rules.BROAD and not f['event'].startswith('dmg_') and f['event'] not in rules.CONDITIONS}

    def types(self, s, load, char):
        return set(self.d.damage(s, load, char)['types']) if s['type'] in ('Attack', 'Spell') else {k for k in discovery.DAMAGE if k in s['tags']}

    @staticmethod
    def element(s, types):
        """Skill'in kendi elementi (etiketi). Etiketi yoksa Attack'ın temeli Physical'dır; ötekilerde hesaplanan türler."""
        return {k for k in discovery.DAMAGE if k in s['tags']} or ({'Physical'} if s['type'] == 'Attack' and 'Physical' in types else types)

    def works(self, o, i, got, x, load):
        """Support bu skill'e takılır ve boşa gitmez (Bench.support_fit)."""
        return i in o['supports'] and (not got['types'] or self.b.support_fit(o, self.d.gems[i], got, [], load, x['lang'])['state'] != 'wasted')

    def similar(self, s, pick, x, load, main, taken):
        """Bu seviyede, bu silahla gerçekten kullanılabilen ve aynı işi gören skill'ler. Şartı tutmayan hiç girmez; bilinmeyen şart satırda yazar."""
        cat = lambda y: discovery.category(y, 'yes')
        role = lambda y: self.b.role(y, cat(y))
        t, n, char = x['t'], x['n'], x['char']
        hits = s['type'] in ('Attack', 'Spell')
        natural, final = self.element(s, self.types(s, x['target'], char)), self.types(s, x['c']['load'], x['c']['char'])
        jobs, tags = self.jobs(s), set(s['tags'])
        kit = [i for i in pick['supports'] if self.support_at(self.d.gems[i]) <= x['level']]
        out = []
        for o in self.d.rows:
            if o['weapon'] and self.d.wield(o, load) == 'set2' or not o['tier'] or o['name'] in x['have'] or o['name'] in taken or self.opens(o) > x['level'] or o['type'] != s['type'] or (set(o['tags']) ^ tags) & APART or (o['use'] == 'used') != (s['use'] == 'used'):
                continue
            hurt = hits and cat(s) not in ('curse', 'movement')
            if hurt and (cat(o) in ('curse', 'movement') or main and role(o) != 'main' and role(s) != role(o)) or not hurt and cat(o) != cat(s) and 'curse' in (cat(s), cat(o)) or ('movement' in (cat(s), cat(o))) and cat(s) != cat(o):
                continue
            checks = self.checks(o, x, None, load)
            if any(r['ok'] is False or r['key'] == 'weapon' and r['ok'] is None for r in checks):      # silahına uyduğu bilinmeyen skill önerilmez
                continue
            checks += self.before(o, x)
            if any(r.get('miss') for r in checks):
                continue
            mine, both = self.types(o, load, char), jobs & self.jobs(o)
            same, turned = self.element(o, mine) & natural, mine & (final | natural)
            if hurt and not (same or turned):
                continue
            if not hurt and not both and cat(s) not in ('curse', 'movement') and s['type'] not in ('Minion', 'Totem'):
                continue
            area = ('AoE' in tags) == ('AoE' in o['tags'])
            fits = [i for i in kit if i in o['supports']]
            likes = len(tags & set(o['tags'])) / max(1, len(tags | set(o['tags'])))
            weapon = bool(s['weapon']) and s['weapon'] == o['weapon']
            score = hurt * (5 * bool(same) + bool(turned)) + 1.5 * min(2, len(both)) + 2 * area * hurt + 3 * likes + 2 * weapon + (2 * len(fits) / len(kit) if kit else 0) - sum(r['ok'] is None and r['key'] == 'before' for r in checks)
            out.append((-score, -o['tier'], o['name'], o, checks, (same or turned) if hurt else set(), both, area, fits, weapon))
        rows = []
        for _, _, _, o, checks, same, both, area, fits, weapon in sorted(out, key=lambda r: r[:3])[:ALTS]:
            why, lacks = [], []
            got = self.d.damage(o, load, char) if hits else {'types': []}
            fits = [i for i in fits if self.works(o, i, got, x, load)]
            if same:
                why.append(t(f'{", ".join(sorted(same))} hasarı verir.', f'Deals {", ".join(sorted(same))} damage.'))
            for rel, tr, en in (('produces', 'Asıl skill gibi {0} yaratır.', 'Creates {0}, like the original.'), ('consumes', 'Asıl skill gibi {0} kullanır.', 'Uses {0}, like the original.')):
                names = sorted({self.ix.name(e, x['lang']) for r, e in both if r == rel})
                if names:
                    why.append(t(tr, en).replace('{0}', ', '.join(names[:3])))
            if weapon:
                why.append(t(f'Aynı silahla kullanılır ({o["weapon"]}).', f'Uses the same weapon ({o["weapon"]}).'))
            if fits:
                why.append(t(f'Build\'in şimdi takabileceğin {len(fits)} support\'u buna da uyar.', f'{len(fits)} of the build\'s supports you can use now also fit it.'))
            if not why:
                why.append(t('Aynı türden bir skill.', 'A skill of the same kind.'))
            gone = natural - set(got['types'])
            if cat(s) in ('curse', 'movement') and not both:
                lacks.append(t('Aynı türden ama etkisi farklı; gem kartını oku.', 'Same kind, but a different effect; read its gem card.'))
            if hits and same and gone:
                lacks.append(t(f'{", ".join(sorted(gone))} hasarı vermez.', f'Deals no {", ".join(sorted(gone))} damage.'))
            lost = sorted({self.ix.name(e, x['lang']) for r, e in jobs - both if r == 'produces'})
            if lost:
                lacks.append(t(f'{", ".join(lost[:3])} yarattığı metninde yazmıyor.', f'Its text does not say it creates {", ".join(lost[:3])}.'))
            if hits and not area:
                lacks.append(t('Alan etkisi yok; asıl skill alana vurur.', 'No area effect; the original hits an area.') if 'AoE' in tags else t('Alana vurur; asıl skill tek noktaya vurur.', 'Hits an area; the original does not.'))
            if o['cooldown'] and not s['cooldown']:
                lacks.append(t('Cooldown\'u var; sürekli basamazsın.', 'It has a cooldown; you cannot use it all the time.'))
            rows.append({**self.face(o), 'name': o['name'], 'at': self.opens(o), 'state': self.verdict(checks), 'checks': checks, 'gemLevel': self.b.highest(self.d.gems[o['gem']], 20, x['char']), 'why': why, 'lacks': lacks, 'supports': self.kit(o, fits, x, got, load)})
        return rows

    def kit(self, o, fits, x, got, load):
        """Yedeğe takılacaklar: önce build'in kendi support'ları, sonra oyunun önerdiklerinden şimdi açık olanlar. Her kategoriden bir, karakterde bir kez takılanlar tekrar edilmez."""
        out, families = [], set()
        for i in [*fits, *(self.d.gems[o['gem']].get('recommended') or ())]:
            g = self.d.gems.get(i)
            family = set(g.get('family') or [self.root(g)]) if g else set()
            if g and i in o['supports'] and not family & families and self.support_at(g) <= x['level'] and (i in fits or not g.get('once') and self.works(o, i, got, x, load)) and len(out) < KIT:
                families |= family
                out.append({'gem': i, 'name': g['name'], 'img': g.get('icon') or '', 'own': i in fits})
        return out

    # ---------- şimdilik gerekmeyen ----------
    def idle(self, rows, picks, x):
        """Yalnız henüz kullanamadığın skill'lerin harcadığı bir durumu hazırlayan yardımcı skill: şimdi yer kaplar. Hasar veren skill'e bu denmez."""
        state = {r['name']: r['state'] for r in rows}
        for r in rows:
            s = next(p['s'] for p in picks if p['s']['name'] == r['name'])
            if r['state'] not in ('now', 'unknown') or r['main'] or r['host'] or s['type'] in ('Attack', 'Spell') or s['use'] != 'used':
                continue
            made = {e for rel, e in self.jobs(s) if rel == 'produces'}
            users = [p['s']['name'] for p in picks if p['s']['name'] != s['name'] and made & {e for rel, e in self.jobs(p['s']) if rel == 'consumes'}]
            if made and users and all(state[u] not in ('now', 'unknown') for u in users):
                what = ', '.join(sorted({self.ix.name(e, x['lang']) for e in made})[:2])
                r['idle'] = x['t'](f'Hazırladığı {what} durumunu build\'de yalnız {", ".join(users[:2])} kullanıyor; o açılana kadar sana az şey katar.', f'In this build only {", ".join(users[:2])} uses the {what} it sets up; until that unlocks it adds little.')

    # ---------- geçiş sırası ----------
    @staticmethod
    def steps(rows, level):
        """[{at, do: [{kind: play | stand | switch | add | support, name, from, to}]}]: şimdi ne, hangi seviyede ne değişir. Support satırı yalnız gem'in açılma seviyesidir."""
        out = {}
        put = lambda at, **row: out.setdefault(at, []).append(row)
        for r in rows:
            if r['host'] or r['state'] == 'given':
                continue
            stand = r['alts'][0]['name'] if r['alts'] else ''
            if r['state'] in ('now', 'unknown'):
                if not r['idle']:
                    put(level, kind='play', name=r['name'], main=r['main'])
            elif stand:
                put(level, kind='stand', name=stand, to=r['name'], main=r['main'])
            if r['state'] == 'later':
                put(r['at'], **({'kind': 'switch', 'from': stand} if stand else {'kind': 'add'}), name=r['name'], main=r['main'], needs=[c['text'] for c in r['checks'] if c['ok'] is False and c['key'] != 'level'])
            for g in r['supports'] if r['state'] != 'weapon' else ():
                if g['at'] > level:
                    put(max(g['at'], r['at']), kind='support', name=g['name'], to=r['name'], main=r['main'])
        rank = {'play': 0, 'stand': 0, 'switch': 1, 'add': 2, 'support': 3}
        return [{'at': at, 'do': sorted(out[at], key=lambda d: (rank[d['kind']], not d['main']))} for at in sorted(out)]
