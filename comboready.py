"""Kombo Keşfi'nin hazırlık katmanı: "bu zinciri KENDİ karakterimde kurmak için neyim var, neyim eksik, ne değişmeli?"

Yeni bir uyumluluk kuralı YOKTUR. Build'i Eşya Danışmanı okur (gearadvisor.Advisor.look), skill'in kullanılabilirliğine bench.available, eşyanın takılıp
takılamadığına gate.Gate.see, değişikliğin bedeline Advisor.versus ve scaling.Scaling.trial karar verir. Burada yalnız cevaplar zincirin parçalarına dağıtılır.
Kombo sayfası, aktarma penceresi ve Atölye'ye yazan kısım aynı `report` cevabını okur; "takılabilir" hiçbir yerde "sende var" sayılmaz.
"""
import json

import comborules as book
from bench import nested
from discovery import WEAPONS
from gearadvisor import HANDS, SLOT_NAME, shape

ORDER = ('skill', 'support', 'unique', 'base', 'passive', 'ascendancy')     # eksik halka build'de bu sırayla aranır
USABLE = ('ready', 'cond')


class Ready:
    def __init__(self, finder, gear=None, damage=None):
        self.F, self.gear, self.damage, self.kept = finder, gear, damage, {}

    # ---------- build ----------
    def read(self, me, lang):
        """Atölye build'inin okunmuş hali; build gönderilmediyse None."""
        raw = me.get('build')
        if not self.gear or not isinstance(raw, dict):
            return None
        raw = nested({**{k: v for k, v in raw.items() if k != 'op'}, 'lang': lang})
        key = json.dumps([raw, sorted(map(str, me.get('nodes') or ()))], sort_keys=True)
        if key in self.kept:                                          # liste, ayrıntı ve aktarma aynı okumayı paylaşır
            return self.kept[key]
        c, F = self.gear.look(raw), self.F
        out = {'raw': raw, 'c': c, 'able': {}, 'host': {}, 'worn': {}, 'slots': {}}
        load = c['load']
        for p in [*c['picks'], *c['given'], *(x['pick'] for x in load['shut'])]:
            state, sid = load['avail'][p['at']], p['s']['id']
            row = {'state': state['state'], 'code': state['code'], 'why': state['why'], 'by': ''}
            off = next((x for x in load['shut'] if x['pick']['at'] == p['at']), None)
            if off and row['state'] in USABLE:
                row.update(state='blocked', code='law', why=None, by=off['by'])
            elif off and not row['why']:
                row['by'] = off['by']
            if sid not in out['able'] or row['state'] in USABLE:
                out['able'][sid] = row
            for gem in p['supports']:
                out['host'].setdefault('gem:' + gem, []).append(sid)
        rows = [r for r in (raw.get('loadout') or {}).get('items') or () if isinstance(r, dict)]
        out['slots'] = {**{h: (raw.get('loadout') or {}).get(h) for h in HANDS}, **{r.get('part'): r for r in rows if r.get('part')}}
        out['slots'] = {k: v for k, v in out['slots'].items() if k in SLOT_NAME and isinstance(v, dict)}
        for slot, item in out['slots'].items():
            for key in ('unique:' + str(item.get('name') or ''), 'base:' + str(item.get('base') or '')):
                out['worn'].setdefault(key, slot)
        for item in load['items']:                                   # jewel, flask: Atölyede yuvası yok ama içe aktarılan build'de vardır
            for key in ('unique:' + item['name'], 'base:' + (item.get('base') or '')):
                out['worn'].setdefault(key, item['slot'] if item['slot'] in SLOT_NAME else '')
        out['lines'] = {shape(line) for i in [*load['items'], *(load[h] for h in HANDS if load.get(h))] if i.get('slot') != 'tree' for line in i['lines']}
        taken = set(me.get('nodes') or ())
        out['nodes'] = {sid for sid, s in F.sources.items() if s.get('node') in taken and s['kind'] in ('passive', 'ascendancy')} if taken else set()
        if len(self.kept) >= 16:
            self.kept.clear()
        self.kept[key] = out
        return out

    def owns(self, ctx, sid):
        """Build'de var ve şu an işliyor mu: (evet, satır). Yalnız listede durması yetmez."""
        s = self.F.sources[sid]
        if s['kind'] == 'skill':
            row = ctx['able'].get(sid)
            return bool(row) and row['state'] in USABLE, row
        if s['kind'] == 'support':
            hosts = [h for h in ctx['host'].get(sid, ()) if ctx['able'].get(h, {}).get('state') in USABLE and s['gem'] in self.F.sources.get(h, {}).get('supports', ())]
            return bool(hosts), {'hosts': hosts}
        if s['kind'] in ('unique', 'base'):
            return sid in ctx['worn'], None
        if s['kind'] in ('passive', 'ascendancy'):
            return sid in ctx['nodes'], None
        if s['kind'] in ('mod', 'rune'):
            return all(shape(line) in ctx['lines'] for line in s['text']), None
        return False, None

    def everything(self, ctx):
        """İşleyen parçaların hepsi, arama sırasıyla: skill, support, eşya, pasif, Ascendancy."""
        F = self.F
        if 'all' in ctx:
            return ctx['all']
        ids = [*ctx['able'], *ctx['host'], *ctx['worn'], *ctx['nodes']]
        ctx['all'] = sorted({i for i in ids if i in F.sources and self.owns(ctx, i)[0]}, key=lambda i: (ORDER.index(F.sources[i]['kind']) if F.sources[i]['kind'] in ORDER else 9, i))
        return ctx['all']

    # ---------- eksik halka ----------
    def longer(self, path, q, ctx):
        """Güçlendiren skill zincirin sonunda tek başına kaldıysa build'deki uyumlu skill halkaya eklenir ve zincir baştan doğrulanır."""
        F, st = self.F, path[-1][0]
        x = F.build(path, q)
        if x.get('bad') or not st.lent or not any(n[1] == ['empowered_use'] for n in x['needs']):
            return path, None
        a = next(o for o in F.by_sid[st.sid] if o.outs.get('empowered', {}).get('act'))
        best = None
        for sid in self.everything(ctx):
            if F.sources[sid]['kind'] != 'skill' or not F.manual(F.sources[sid]):
                continue
            for to in F.by_sid.get(sid, ()):
                if to.into != 'empowered' or not F.edge(a, to, 'empowered', False):
                    continue
                got = (*path[:-1], (st, 'empowered'), (to, ''))
                y = F.build(got, q)
                if len(got) > book.LIMITS['stages'] or y.get('bad') or y['needs']:
                    continue
                main = ctx['c']['main'] and ctx['c']['main']['id'] == sid
                key = (not main, ctx['able'][sid]['state'] != 'ready', y['rank'], sid)
                if best is None or key < best[0]:
                    best = key, got, sid
        return (best[1], best[2]) if best else (path, None)

    def settle(self, path, q):
        """Liste kartı, ayrıntı sayfası ve aktarmanın ORTAK çözümü: (gösterilecek yol, build'den eklenen skill). Kimlik hep ilk yolundur."""
        return self.longer(path, q, q['ctx']) if q.get('ctx') else (path, None)

    def arms(self, x, ctx, arms, lang):
        """Silah şartı açık build'in gerçek kuşanımıyla: (yes | no | unknown, cümle). Tür uyması yetmez; silahın ya da başka bir parçanın yasağı da okunur (Discovery.wield, atölyeyle aynı karar)."""
        F, t, D = self.F, lambda key, *a: self.F.t(book.ARMS[key], lang).format(*a), self.gear.b.d
        load = ctx['c']['load']
        name = lambda i: f'{i["name"] or i.get("base") or i["type"]} ({", ".join(dict.fromkeys(k for k in (i.get("base"), i["type"]) if k and k != i["name"]))})'
        own = next((i for i in x['ids'] if F.sources[i].get('slot') == 'weapon' and F.sources[i]['kind'] in ('unique', 'base') and i not in ctx['worn']), None)
        skills = [F.sources[i] for i in x['ids'] if F.sources[i]['kind'] == 'skill' and F.sources[i].get('weapon')]
        need = ', '.join(sorted(arms) or dict.fromkeys(s['weapon'] for s in skills))
        if own:                                                       # zincir kendi silahını getiriyor: o silahla sorulur
            s = F.sources[own]
            load = {**load, 'main': D.item({'name': s['name']} if s['kind'] == 'unique' else {'base': s['name']}), 'main2': None, 'off2': None}
        main, sets = load['main'], set()
        if main and not main.get('type'):
            return 'unknown', t('open', need, main['name'] or '?')
        for s in skills:
            got = D.wield(s, load)
            sets.add(got)
            if got in ('yes', 'set2'):
                continue
            if not main:
                return 'no', t('none', s['weapon'], s['name'])
            ban = D.barred(s, load)
            if ban and (not arms or main['type'] in arms):
                return 'no', t('ban', s['name'], name(main), ban[1], ban[2])
            return 'no', t('off' if got in ('Shield', 'Buckler', 'dual') else 'type', s['weapon'], name(main), s['name'])
        if not skills and (not main or main['type'] not in arms):
            return 'no', t('none' if not main else 'type', need, name(main) if main else '', '')
        if not main:                                                  # silahsız kullanılan skill
            return 'yes', t('bare', need)
        return ('yes', t('set2', need, name(load['main2']))) if 'set2' in sets else ('yes', t('own' if own else 'yes', need, name(main)))

    def met(self, x, ctx):
        """Zincirin istediği ama build'in başka bir parçasının sağladığı ihtiyaçlar: [(ihtiyaç, parça, cümle, kesin mi)]."""
        F, out = self.F, []
        mine = self.everything(ctx)
        for need in x['needs']:
            by, events, _ = need
            for sid in mine if events != ['empowered_use'] else ():
                if sid == by or not all(F.pair(F.sources[sid], F.sources[i]) for i in x['ids'] if i != sid):
                    continue
                hit = next(((st, e) for e in events for st in F.by_sid.get(sid, ()) if e in st.outs and not st.outs[e].get('deed')), None)
                if hit:
                    st, e = hit
                    sure = not F.luck(e, st.outs[e]) and not st.conf and not st.chance and not st.dead
                    out.append((need, sid, st.outs[e].get('said') or st.outs[e]['line'], sure))
                    break
        return out

    # ---------- parça parça durum ----------
    def seat(self, ctx, s, busy):
        """Eşyanın gireceği yuva ve oradan kalkacaklar."""
        kind, slots, load = s.get('slot') or '', ctx['slots'], ctx['c']['load']
        options = [p for p in {'weapon': ('main', 'main2'), 'offhand': ('off',), 'ring': ('ring1', 'ring2')}.get(kind, (kind,)) if p in SLOT_NAME and p not in busy]
        if not options:
            return '', []
        slot = next((p for p in options if p not in slots), options[0]) if kind == 'ring' else options[0]
        out = [slot] if slot in slots else []
        grip = lambda item: WEAPONS.get((item or {}).get('type') or '', (0, 0, 1))[2]
        if kind == 'offhand' and load.get('main') and grip(load['main']) == 2 and not (s.get('type') == 'Quiver' and load['main']['type'] == 'Bow'):
            out.append('main')
        return slot, out

    def report(self, x, me, ctx, rows, lang, filled=()):
        """Hazırlık özeti. rows = Finder.me satırları (Spirit, pasif, silah, seviye). Üç soru ayrı cevaplanır: mekanik geçerli mi, karaktere uyuyor mu, şu an hazır mı."""
        F, t = self.F, lambda pair, *a: F.t(pair, lang).format(*a)
        known = ctx is not None or bool(me.get('known'))
        out, busy, swaps, merge = [], {}, [], {}
        extra = [sid for sid in filled if sid not in x['ids']]
        for sid in [*x['ids'], *extra]:
            s = F.sources[sid]
            row = {'id': sid, 'card': F.card(sid, lang), 'group': '', 'tags': [], 'say': [], 'slot': '', 'out': []}
            if s['kind'] == 'skill' and not s.get('tier'):
                giver = next((g for k, g in x['givers'].items() if k == sid), '')
                row.update(group='comes', say=[t(book.READY_SAY['comes'], F.sources[giver]['name'])] if giver else [])
                blocked = ctx and ctx['able'].get(sid)
                if blocked and blocked['state'] not in USABLE:
                    row.update(group='fix', say=[self.reason(blocked, s, lang)])
                out.append(row)
                continue
            got, info = self.owns(ctx, sid) if ctx else (sid in (me.get('own') or ()), None)
            if got:
                row.update(group='have', tags=['worn' if s['kind'] in ('unique', 'base', 'mod', 'rune') else 'have'], slot=(ctx['worn'].get(sid) or '') if ctx else '')
                if info and info.get('state') == 'cond' and info.get('why'):
                    row['say'].append(F.t(info['why'], lang))
                if s['kind'] == 'support' and info and not set(info['hosts']) & set(x['ids']):
                    row.update(group='get', tags=['move'], say=[t(book.READY_SAY['move'], ', '.join(F.sources[h]['name'] for h in info['hosts']))])
            elif info and info.get('state'):
                row.update(group='fix', tags=['off'], say=[self.reason(info, s, lang)], told=info.get('code') == 'weapon' and any(r['key'] == 'weapon' and r['ok'] == 'no' and s['name'] in r['say'] for r in rows))   # silah satırı zaten bunu söylüyor
            elif s['kind'] in ('unique', 'base'):
                self.item(row, s, sid, ctx, busy, swaps, merge, lang, t)
            elif s['kind'] in ('passive', 'ascendancy'):
                row.update(group='get' if known else 'open', tags=['take'])
            else:
                row.update(group='get' if known else 'open', tags=['get'] if known else ['unknown'])
                if s['kind'] == 'mod':
                    where = sorted({w.split('_')[0] for w in s['slots']})[:4]
                    row['say'].append(t(book.READY_SAY['mod'], ', '.join(where)))
            out.append(row)
        for row in out:
            row['tags'] = [{'key': k, 'name': t(book.PIECE[k])} for k in row['tags']]
            row['slotName'] = F.t(SLOT_NAME[row['slot']], lang) if row['slot'] in SLOT_NAME else ''
        short = [r for r in rows if r['ok'] == 'no' and r['key'] != 'item'] + [{'ok': 'no', 'key': 'wear', 'say': f'{r["card"]["name"]}: {say}'} for r in out for say in r.get('lack') or ()]
        short += self.unworn(ctx, out, any(r['key'] == 'weapon' for r in rows), lang) if ctx else []
        open_ = [r for r in rows if r['ok'] == 'unknown' and r['key'] != 'item'] + [{'ok': 'unknown', 'key': 'wear', 'say': f'{r["card"]["name"]}: {say}'} for r in out for say in r.get('blind') or ()]
        groups = {r['group'] for r in out}
        hand = [t(book.HAND['ready'], F.sources[i]['name']) for i in x['ready']] + [t(book.HAND['press'], F.sources[i]['name']) for i in dict.fromkeys(x['press']) if i not in x['ready']]
        if x['needs'] or short or 'fix' in groups or any(r['tags'] and r['tags'][-1]['key'] == 'unable' for r in out):
            state = 'missing'
        elif not known:
            state = 'theory'
        elif swaps:
            state = 'change'
        elif open_ or 'open' in groups:
            state = 'unknown'
        else:
            state = 'fits' if 'get' in groups else 'ready'
        if not known and state == 'missing' and not x['needs']:
            state = 'theory'
        return {'state': state, 'name': t(book.READY[state][:2]), 'say': t(book.READY[state][2:]), 'known': known, 'pieces': out, 'swaps': swaps, 'merge': merge, 'short': short, 'open': open_, 'hand': hand,
                'links': [{'by': n['by'], 'what': n['what']} for n in (F.need(n, lang) for n in x['needs'])]}

    def unworn(self, ctx, pieces, armed, lang):
        """Takılı görünen ama karakterin gereksinimini karşılamadığı eşyalar: zincirin kendi eşyaları ve skill silah istiyorsa eldeki silah. Yazılmamış sayı burada sorun sayılmaz, eşya zaten takılı."""
        load, out = ctx['c']['load'], []
        slots = {p['slot'] for p in pieces if p['group'] == 'have' and p['slot'] in SLOT_NAME} | ({'main', 'off'} if armed else set())
        for slot in SLOT_NAME:
            item = (load.get(slot) or next((i for i in load['items'] if i.get('slot') == slot), None)) if slot in slots else None
            wear = self.gear.b.gate.wear(ctx['c'], item, slot, lang) if item else None
            if wear and wear['missing']:
                out += [{'ok': 'no', 'key': 'worn', 'say': f'{item["name"] or item.get("base")}: {say}'} for say in wear['say'][:len(wear['missing'])]]
        return out

    def reason(self, info, s, lang):
        if info.get('why'):
            return self.F.t(info['why'], lang)
        return self.F.t(book.READY_SAY['law'], lang).format(s['name'], info.get('by') or '?')

    def item(self, row, s, sid, ctx, busy, swaps, merge, lang, t):
        """Takılı olmayan eşya: yuvası boş mu, karakter takabiliyor mu. "Takabilirsin" ile "sende var" ayrı şeylerdir."""
        row.update(group='get', tags=['wear'])
        if not ctx:
            row.update(group='open' if not ctx else 'get', tags=['wear', 'unknown'])
            row['say'].append(t(book.READY_SAY['nobuild']))
            return
        slot, gone = self.seat(ctx, s, busy)
        row['slot'] = slot
        if not slot:
            row.update(group='open', tags=['wear', 'unknown'])
            row['say'].append(t(book.READY_SAY['noslot']))
            return
        busy[slot] = sid
        spec = {'name': s['name']} if s['kind'] == 'unique' else {'base': s['name']}
        gate = self.gear.b.gate
        item = gate.item(spec, slot)
        got = item and gate.see(ctx['c'], item, slot, lang, brief=True)
        if gone:
            names = [ctx['slots'][p].get('name') or ctx['slots'][p].get('base') or ctx['slots'][p].get('type') or '?' for p in gone]
            row['tags'].append('clash')
            row['out'] = names
            swaps.append({'slot': slot, 'slotName': t(SLOT_NAME[slot]), 'out': names, 'in': s['name'], 'spec': spec, 'gone': [p for p in gone if p != slot]})
        elif s['kind'] == 'unique':
            merge[slot] = s['name']
        if not got:
            row['tags'].append('unknown')
            row['blind'] = [t(book.READY_SAY['unread'])]
            return
        wear = gate.wear(ctx['c'], item, slot, lang)
        row['tags'].append({True: 'buy', False: 'unable', None: 'unknown'}[wear['ok']])
        n = len(wear['missing']) + len(wear['block'])
        row['lack'], row['blind'] = wear['say'][:n], wear['say'][n:]
        if got['status'] == 'blocked':
            row['lack'] = [*row['lack'], got['head']]
            row['tags'][-1] = 'unable'
        elif got['skills']:
            row['say'].append(t(book.READY_SAY['breaks'], ', '.join(got['skills'])))

    # ---------- değişiklik takılınca ----------
    def impact(self, x, ctx, lang):
        """Gerekli eşyalar takılınca ne olur: yuva yuva kayıp/kazanç (Eşya Danışmanı) ve hasar türleri (Hasar Danışmanı). Kayıtlı build değişmez; hesaplanamayan sayı yazılmaz."""
        F, busy, out = self.F, {}, []
        raw = json.loads(json.dumps(ctx['raw']))
        for sid in x['ids']:
            s = F.sources[sid]
            if s['kind'] not in ('unique', 'base') or self.owns(ctx, sid)[0]:
                continue
            slot, gone = self.seat(ctx, s, busy)
            if not slot:
                continue
            busy[slot] = sid
            spec = {'name': s['name']} if s['kind'] == 'unique' else {'base': s['name']}
            got = self.gear.versus({**raw, 'op': 'versus', 'slot': slot, 'item': spec})
            if got:
                keep = lambda rows: [{'line': r['line'], 'why': r.get('why') or ''} for r in rows]
                out.append({'slot': slot, 'slotName': F.t(SLOT_NAME[slot], lang), 'out': [ctx['slots'][p].get('name') or ctx['slots'][p].get('base') or ctx['slots'][p].get('type') or '?' for p in gone], 'in': s['name'], 'numbers': got['numbers'], 'ranged': got['ranged'],
                            'lost': keep(got['lost']), 'gained': keep(got['gained']), 'weaker': [{'line': r['line'], 'old': r['old']} for r in got['moved'] if r['dir'] == 'down'], 'stops': got['stops'], 'skills': got['gate']['skills'], 'grants': got['grants'], 'broken': got['broken'],
                            'fresh': [g for g in s.get('grants') or ()], 'types': got['types'], 'main': got['gate']['main']})
            load = raw.setdefault('loadout', {})
            for p in gone:
                if p in HANDS:
                    load.pop(p, None)
            if slot in HANDS:
                load[slot] = spec
            else:
                load['items'] = [r for r in load.get('items') or () if not isinstance(r, dict) or r.get('part') != slot] + [{**spec, 'slot': slot.rstrip('12'), 'part': slot}]
        damage = None
        if out and self.damage and ctx['c']['main']:
            got = self.damage.trial({'op': 'damagetry', 'lang': lang, 'before': ctx['raw'], 'after': raw})
            if got and not got.get('error'):
                damage = {'invalid': got.get('invalid') or '', 'parts': [{'name': p['name'], 'was': p.get('was') or [], 'types': p.get('types') or [], 'change': p['change'], 'ratio': p.get('ratio') if p.get('main') else None, 'why': p.get('why') or ''} for p in got['parts'] if p['change'] != 'same'][:8],
                          'chains': {k: (got.get('chains') or {}).get(k) or [] for k in ('gained', 'lost', 'broken')}}
        return {'list': out, 'damage': damage}
