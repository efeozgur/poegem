"""Keystone Danışmanı: kullanıcının 26 zorunlu senaryosu ve onu besleyen motor kuralları.  python -m unittest tests.test_keystone
(22, 25 ve 26. senaryoların tarayıcı tarafı tests/bench.test.js ve elle yapılan ekran denemesindedir.)"""
import copy
import json
import re
import unittest

import linerules
import server
from tests.test_gear import Real

K = server.STONES
ring = lambda *lines, name='Yüzük', slot='ring': {'name': name, 'base': 'Iron Ring', 'slot': slot, 'part': 'ring1', 'lines': list(lines)}
robe = lambda *lines: {'name': 'Cübbe', 'base': 'Tattered Robe', 'slot': 'body', 'part': 'body', 'lines': list(lines)}
unique = lambda name, slot: {'name': name, 'slot': slot, 'part': slot}


class Stone(Real):
    def id(self, name):
        return K.by_name[name]['id']

    def all(self, build, **more):
        out = K.handle({**build, 'op': 'stones', **more})
        return {r['name']: r for r in out['rows']}, out

    def fit(self, build, name):
        return self.all(build)[0][name]['fit']

    def one(self, build, name, **more):
        return K.handle({**build, 'op': 'stone', 'stone': self.id(name), **more})

    def text(self, rows):
        return ' '.join(x['line'][0] for x in rows)


class Model(Stone):
    def test_every_keystone_is_read(self):
        self.assertEqual(len(K.all), 38)
        for s in K.all.values():
            self.assertTrue(s['known'], s['name'])
            self.assertTrue(s['rules'] and s['lines'] and s['x'] is not None)
        self.assertFalse({n['t'] for i, n in K.nodes.items() if i in K.all} - {'keystone'})

    def test_no_names_in_rules(self):
        source = ''.join((server.ROOT / f).read_text(encoding='utf-8') for f in ('keyrules.py', 'keystones.py'))
        for name in K.by_name:
            if name not in ('Bulwark', 'Oasis', 'Resonance', 'Conduit'):
                self.assertNotIn(name, source)

    def test_conversions_are_told_apart(self):
        kind = lambda line: linerules.converts(line)['kind']
        self.assertEqual(kind('Life Leech is Converted to Energy Shield Leech'), 'leech')
        self.assertEqual(kind('Skill Mana Costs Converted to Life Costs'), 'cost')
        self.assertEqual(kind('100% of Cold Damage Converted to Fire Damage'), 'damage')

    def test_bans(self):
        self.assertTrue(linerules.stops('Cannot Recover Life other than from Leech', '12 Life Regeneration per second'))
        self.assertFalse(linerules.stops('Cannot Recover Life other than from Leech', 'Leech 6% of Physical Attack Damage as Life'))
        self.assertTrue(server.DISCOVERY.outlawed('+50 to maximum Life', 'life', [('Kural', 'Maximum Life is 1')]))


class Scenarios(Stone):
    mace = {'main': {'base': 'Oak Greathammer'}}
    leech = ring('Leech 6% of Physical Attack Damage as Life', '+60 to maximum Mana', '12 Life Regeneration per second')

    def test_01_physical_attack(self):
        rows, _ = self.all(self.build('Boneshatter', **self.mace))
        self.assertEqual((rows['Resolute Technique']['fit'], rows['Avatar of Fire']['fit']), ('direct', 'turn'))
        self.assertIn('Boneshatter', rows['Resolute Technique']['why'][0])

    def test_02_elemental_attack(self):
        rows, _ = self.all(self.build('Ice Strike', main={'base': 'Razor Quarterstaff'}))
        self.assertEqual(rows['Avatar of Fire']['fit'], 'turn')
        self.assertIn('Cold', rows['Avatar of Fire']['why'][0])
        self.assertEqual(self.one(self.build('Ice Strike', main={'base': 'Razor Quarterstaff'}), 'Avatar of Fire')['sim']['types']['after'], ['Fire'])

    def test_03_spell(self):
        rows, _ = self.all(self.build('Fireball'))
        self.assertEqual((rows['Resolute Technique']['fit'], rows['Blackflame Covenant']['fit']), ('turn', 'turn'))
        self.assertIn('Chaos', rows['Blackflame Covenant']['why'][0])

    def test_04_minion(self):
        rows, _ = self.all(self.build('Skeletal Arsonist'))
        self.assertEqual((rows['Embrace the Night']['fit'], rows['Necromantic Talisman']['fit']), ('clash', 'cond'))
        amulet = {'name': 'Kolye', 'base': 'Crimson Amulet', 'slot': 'amulet', 'part': 'amulet', 'lines': ['30% increased Damage', '+20 to Strength']}
        sim = self.one(self.build('Skeletal Arsonist', items=[amulet]), 'Necromantic Talisman')['sim']
        self.assertIn('increased Damage', self.text(sim['awake']))

    def test_05_poison(self):
        rows, _ = self.all(self.build('Poisonburst Arrow', main={'base': 'Crude Bow'}))
        self.assertEqual(rows['Withering Disintegration']['fit'], 'clash')

    def test_06_bleed(self):
        rows, _ = self.all(self.build('Rake', main={'base': 'Hardwood Spear'}))
        self.assertEqual((rows['Crimson Assault']['fit'], rows['Withering Disintegration']['fit']), ('direct', 'clash'))

    def test_07_ignite(self):
        b = self.build('Fireball', items=[ring('30% increased Magnitude of Ignite you inflict')])
        self.assertEqual(self.fit(b, 'Withering Disintegration'), 'clash')
        self.assertEqual(self.fit(b, 'Avatar of Fire'), 'cond')           # hasar zaten Fire
        self.assertIn('zaten Fire', self.all(b)[0]['Avatar of Fire']['why'][0])

    def test_08_crit(self):
        wand = {'name': 'Asa', 'base': 'Attuned Wand', 'lines': ['50% increased Critical Hit Chance for Spells']}
        b = self.build('Ice Nova', main=wand, items=[ring('20% increased Critical Hit Chance')])
        self.assertEqual(self.fit(b, 'Resolute Technique'), 'clash')
        self.assertIn('Kritik', self.all(b)[0]['Resolute Technique']['why'][0])

    def test_09_mana_stacking(self):
        rows, _ = self.all(self.build('Forge Hammer', main={'name': 'Twisted Empyrean'}))
        self.assertEqual((rows['Blood Magic']['fit'], rows['Mind Over Matter']['fit']), ('clash', 'cond'))      # Mana miktarı yazılmadı: yettiği söylenmez

    def test_10_energy_shield(self):
        b = self.build('Ice Nova', items=[robe('+80 to maximum Energy Shield', '+17% to Chaos Resistance', '+50 to maximum Life')])
        d = self.one(b, 'Chaos Inoculation')
        self.assertEqual(d['fit'], 'cond')                            # Energy Shield takılı ama miktarı bilinmiyor
        self.assertEqual(d['sim']['free'], ['Chaos Resistance'])
        self.assertIn('maximum Life', self.text(d['sim']['dead']))
        self.assertNotIn('Energy Shield', self.text(d['sim']['dead']))

    def test_11_low_life(self):
        d = self.one(self.build('Ice Nova'), 'Pain Attunement')
        self.assertEqual((d['fit'], d['needs'][0]['state']), ('open', 'unknown'))              # bilinmeyen, yok sayılmaz

    def test_12_trigger(self):
        rows, _ = self.all(self.build('Ice Nova', 'Elemental Invocation'))
        self.assertEqual(rows['Ritual Cadence']['fit'], 'direct')
        self.assertEqual(self.fit(self.build('Ice Nova'), 'Ritual Cadence'), 'turn')

    def test_13_weapon_sets(self):
        d = self.one(self.build('Boneshatter', main={'base': 'Oak Greathammer'}, main2={'base': 'Crude Bow'}), 'Resolute Technique')
        self.assertIn('iki silah setinde', d['sets'])
        bow = self.build('Lightning Arrow', main={'base': 'Crude Bow'}, off={'base': 'Attuned Wand'})
        blocks = lambda nodes: [n for s in server.DISCOVERY.gear.check(server.BENCH.setup({**bow, 'nodes': nodes}, 'tr')[0], {}, 'tr') for n in s['notes'] if n['level'] == 'block']
        self.assertTrue(blocks([]))
        self.assertFalse(blocks([self.id('Arcane Archery')]))

    def test_14_two_conflicting(self):
        out = K.handle({**self.build('Ice Nova'), 'op': 'stones', 'stones': [self.id('Chaos Inoculation'), self.id('Blood Magic')]})
        self.assertEqual(out['together'][0]['kind'], 'clash')
        self.assertTrue(out['together'][0]['fix'] and out['together'][0]['lines'])

    def test_15_several_together(self):
        ids = [self.id(n) for n in ('Eldritch Battery', 'Mind Over Matter', 'Indomitable Will')]
        out = K.handle({**self.build('Ice Nova', items=[robe('+80 to maximum Energy Shield')]), 'op': 'stones', 'stones': ids})
        self.assertIn('help', {x['kind'] for x in out['together']})
        self.assertFalse(set(ids) - {i for x in out['together'] for i in x['ids']})

    def test_16_unique_meets_condition(self):
        empty = self.one(self.build('Boneshatter', **self.mace), 'Vaal Pact')
        self.assertEqual((empty['fit'], empty['needs'][0]['state']), ('cond', 'no'))
        self.assertTrue(empty['uniques'])
        worn = self.build('Boneshatter', **self.mace, items=[unique('Carnage Heart', 'amulet')])
        self.assertEqual(self.fit(worn, 'Vaal Pact'), 'cond')               # Leech var ama tek kaynak olarak yettiği bilinmiyor

    def test_17_unique_breaks_it(self):
        b = self.build('Boneshatter', **self.mace, items=[self.leech, unique('Essentia Sanguis', 'gloves')])
        row = self.all(b)[0]['Vaal Pact']
        self.assertEqual(row['fit'], 'clash')
        self.assertIn('Essentia Sanguis', row['why'][0])

    def test_18_missing_data(self):
        rows, out = self.all({'lang': 'tr', 'char': {}, 'nodes': [], 'style': '', 'loadout': {'items': []}, 'skills': []})
        self.assertEqual({r['fit'] for r in rows.values()}, {'open'})
        self.assertEqual({r['cost'] for r in rows.values()}, {None})                          # sınıf yoksa uzaklık uydurulmaz
        self.assertIsNone(out['left'])
        self.assertEqual(self.one(self.build('Ice Nova'), 'Blood Magic')['paths'], [])

    def test_19_not_enough_points(self):
        b = self.build('Boneshatter', **self.mace, char={'cls': 'Warrior', 'level': 10, 'points': 3})
        rows, out = self.all(b, stones=[self.id('Resolute Technique')])
        self.assertTrue(rows['Resolute Technique']['over'])
        self.assertTrue(any('puan' in a['text'] for a in out['alerts']))

    def test_20_build_from_scratch(self):
        for name in K.by_name:
            d = K.handle({'op': 'stoneplan', 'stone': self.id(name), 'start': 'zero', 'lang': 'tr', 'char': {'cls': 'Witch'}})
            self.assertEqual(len(d['questions']), 10)
            for q in d['questions']:
                self.assertTrue(q['text'] or any(v for k, v in q.items() if k not in ('key', 'q', 'text')), (name, q['key']))
        totem = K.handle({'op': 'stoneplan', 'stone': self.id('Ancestral Bond'), 'start': 'zero', 'lang': 'en', 'char': {}})
        self.assertTrue(totem['questions'][1]['skills'])

    def test_21_gear_advisor_follows(self):
        b = self.build('Boneshatter', **self.mace, items=[self.leech])
        mana = r'to maximum Mana$|Mana Regeneration'
        before, after = self.ask(b, 'rare', 'ring1'), self.ask({**b, 'nodes': [self.id('Blood Magic')]}, 'rare', 'ring1')
        self.assertNotEqual(self.cls(before, mana), {'none'})
        self.assertEqual(self.cls(after, mana), {'none'})
        self.assertEqual(json.dumps(self.ask(b, 'rare', 'ring1'), sort_keys=True), json.dumps(before, sort_keys=True))      # çıkarınca eski hali döner
        d = self.one(b, 'Blood Magic')
        self.assertIn('Mana', self.text(d['mods']['down']))

    def test_22_trial_changes_nothing(self):
        b = self.build('Boneshatter', **self.mace, items=[self.leech], char={'cls': 'Warrior', 'level': 80})
        for op in ('stones', 'stone', 'stoneplan'):
            body = {**b, 'op': op, 'stone': self.id('Blood Magic'), 'stones': [self.id('Vaal Pact')]}
            kept = copy.deepcopy(body)
            K.handle(body)
            self.assertEqual(body, kept)

    def test_23_planned_is_not_active(self):
        b, sid = self.build('Boneshatter', **self.mace, items=[self.leech]), self.id('Blood Magic')
        rows, _ = self.all(b, stones=[sid])
        self.assertEqual(rows['Blood Magic']['status'], 'planned')
        plain, planned, taken = (json.dumps(server.BENCH.analyse({**b, **x})['checks']) for x in ({}, {'stones': [sid]}, {'nodes': [sid]}))
        self.assertEqual(plain, planned)
        self.assertNotEqual(plain, taken)
        self.assertEqual(self.all({**b, 'nodes': [sid]})[0]['Blood Magic']['status'], 'active')

    def test_24_unknown_ids_are_reported(self):
        out = K.handle({**self.build('Ice Nova'), 'op': 'stones', 'nodes': ['9999999', self.id('Blood Magic')]})
        self.assertEqual(out['unknown'], ['9999999'])
        self.assertEqual(K.handle({**self.build('Ice Nova'), 'op': 'stone', 'stone': '9999999'}), {'missing': '9999999'})

    def test_granted_by_item(self):
        rows, _ = self.all(self.build('Boneshatter', **self.mace, items=[unique('Blood Price', 'helmet')]))
        self.assertEqual((rows['Blood Magic']['status'], rows['Blood Magic']['by']), ('granted', 'Blood Price'))

    def test_26_english_has_no_turkish(self):
        b = {**self.build('Boneshatter', **self.mace, items=[{**self.leech, 'name': 'Ring'}], char={'cls': 'Warrior', 'level': 80}), 'lang': 'en'}
        for name in ('Blood Magic', 'Chaos Inoculation', 'Avatar of Fire'):
            for op in ('stone', 'stoneplan'):
                found = K.handle({**b, 'op': op, 'stone': self.id(name)})
                texts = []
                def walk(x):
                    if isinstance(x, dict):
                        [walk(v) for k, v in x.items() if k not in ('line', 'text', 'slots') or isinstance(v, str)]
                    elif isinstance(x, list):
                        [walk(v) for v in x]
                    elif isinstance(x, str):
                        texts.append(x)
                walk(found)
                self.assertFalse([x for x in texts if set(x) & set('ışğİŞĞ')])


class Accuracy(Stone):
    """Kullanıcının zorunlu tuttuğu 1.55 düzeltme senaryoları. Eklendikçe / kaldırıldıkça, arayüz ve paylaşım tarafı tests/bench.test.js'tedir."""
    mace = {'main': {'base': 'Oak Greathammer'}}
    es = robe('+80 to maximum Energy Shield')

    def roles(self, d, role):
        return {n['name']: n['state'] for n in d['needs'] if n['role'] == role}

    def test_a01_unknown_energy_shield(self):
        d = self.one(self.build('Ice Nova', items=[self.es]), 'Chaos Inoculation')
        self.assertEqual((d['fit'], self.roles(d, 'invest')['Energy Shield']), ('cond', 'unknown'))
        self.assertIn('miktarını yazmadın', d['why'][0])
        big = self.build('Ice Nova', items=[self.es], char={'level': 80, 'life': 1200, 'es': 4000})
        self.assertEqual(self.fit(big, 'Chaos Inoculation'), 'direct')
        small = self.build('Ice Nova', items=[self.es], char={'level': 80, 'life': 1800, 'es': 300})
        self.assertEqual(self.fit(small, 'Chaos Inoculation'), 'turn')

    def test_a02_life_build(self):
        b = self.build('Boneshatter', **self.mace, items=[ring('+90 to maximum Life'), robe('+100 to maximum Life', '12 Life Regeneration per second')])
        d = self.one(b, 'Chaos Inoculation')
        self.assertEqual(d['fit'], 'turn')
        self.assertIn('maximum Life', self.text(d['sim']['dead']))
        self.assertTrue(any('Energy Shield' in x for x in d['sim']['todo']))

    def test_a03_mana_trouble(self):
        d = self.one(self.build('Lightning Arrow', main={'base': 'Crude Bow'}, items=[self.es]), 'Eldritch Battery')
        self.assertEqual((d['fit'], self.roles(d, 'invest')['Mana yenilenmesi']), ('turn', 'no'))
        self.assertTrue(any('kullanım sayısı hesaplanamıyor' in x for x in d['risks']))          # gem seviyesi yazılmadı: sayı yok
        self.assertTrue(any('artık seni korumaz' in x for x in d['risks']))
        self.assertTrue(d['sim']['costs'])

    def test_a04_small_mana_pool(self):
        d = self.one(self.build('Ice Nova', char={'level': 80, 'life': 1800, 'mana': 200}), 'Mind Over Matter')
        self.assertNotEqual(d['fit'], 'direct')
        self.assertIn('küçük', ' '.join(d['why']))
        self.assertTrue(any('aynı Mana' in x for x in d['risks']))
        self.assertFalse(self.roles(d, 'must'))                                      # metni büyük Mana istemiyor: öneridir

    def test_a05_herald_chain(self):
        b = self.build('Hailstorm Rounds', 'Herald of Ice', 'Combat Frenzy', main={'base': 'Makeshift Crossbow'})
        d = self.one(b, 'Embrace the Night')
        s = d['sim']
        self.assertEqual(d['fit'], 'clash')
        self.assertEqual({x['name'] for x in s['disabled']}, {'Herald of Ice', 'Combat Frenzy'})
        self.assertTrue(any('Herald of Ice' in x['name'] for x in s['chain'] + s['lost']))
        self.assertTrue(any('Nightguard' in x['text'] for x in s['gains']))
        self.assertTrue(s['rules'] and s['gains'] and s['todo'])
        after = {r['name'] for r in s['gained']}
        self.assertFalse(after & {'Herald of Ice', 'Combat Frenzy'})

    def test_a06_other_recovery_is_enough(self):
        b = self.build('Lightning Arrow', main={'base': 'Crude Bow'}, items=[unique('Essentia Sanguis', 'gloves'), Scenarios.leech, ring('12 Life Regeneration per second')])
        d = self.one(b, 'Blood Magic')
        self.assertEqual(d['fit'], 'cond')
        self.assertNotIn('Life Leech', {**self.roles(d, 'must'), **self.roles(d, 'invest')})
        self.assertEqual(self.roles(d, 'support')['Life Leech'], 'blocked')
        self.assertEqual(self.roles(d, 'other')['Life Regeneration'], 'yes')
        bare = self.one(self.build('Lightning Arrow', main={'base': 'Crude Bow'}, items=[unique('Essentia Sanguis', 'gloves')]), 'Blood Magic')
        self.assertEqual((bare['fit'], self.roles(bare, 'support')['Life Leech']), ('cond', 'blocked'))
        self.assertIn('hesaplanamıyor', next(n['note'] for n in d['needs'] if n['role'] == 'invest'))

    def test_a07_crit(self):
        b = self.build('Boneshatter', main={'name': 'Topuz', 'base': 'Oak Greathammer', 'lines': ['+3% to Critical Hit Chance']}, items=[ring('25% increased Critical Hit Chance')])
        d = self.one(b, 'Resolute Technique')
        self.assertEqual(d['fit'], 'clash')
        self.assertIn('Critical', self.text(d['sim']['dead']))

    def test_a08_conflicts(self):
        for pair in (('Chaos Inoculation', 'Blood Magic'), ('Mind Over Matter', 'Blood Magic')):
            out = K.handle({**self.build('Ice Nova'), 'op': 'stones', 'stones': [self.id(n) for n in pair]})
            self.assertIn('clash', {x['kind'] for x in out['together']}, pair)
        b = {**self.build('Ice Nova'), 'nodes': [self.id('Chaos Inoculation')]}
        self.assertEqual(self.fit(b, 'Blood Magic'), 'clash')

    def test_a09_add_and_remove(self):
        b = self.build('Ice Nova', items=[self.es])
        first = self.all(b)[0]
        self.all({**b, 'nodes': [self.id('Chaos Inoculation')]})
        self.assertEqual(self.all(b)[0], first)

    def test_a10_planned_changes_nothing(self):
        b, sid = self.build('Ice Nova', items=[self.es]), self.id('Chaos Inoculation')
        rare = lambda more: self.ask({**b, **more}, 'rare', 'ring1')
        self.assertEqual(json.dumps(rare({'stones': [sid]})), json.dumps(rare({})))
        self.assertNotEqual(json.dumps(rare({'nodes': [sid]})), json.dumps(rare({})))

    def test_a11_preview_keeps_the_request(self):
        b = self.build('Hailstorm Rounds', 'Herald of Ice', main={'base': 'Makeshift Crossbow'})
        before = json.dumps(b, sort_keys=True)
        self.one(b, 'Embrace the Night')
        self.assertEqual(json.dumps(b, sort_keys=True), before)

    def test_a12_same_answer_everywhere(self):
        for b in (self.build('Ice Nova', items=[self.es]), self.build('Lightning Arrow', main={'name': 'Splinterheart'}, items=[unique('Essentia Sanguis', 'gloves')]), self.build('Hailstorm Rounds', 'Herald of Ice', main={'base': 'Makeshift Crossbow'})):
            rows, _ = self.all(b)
            for name in ('Chaos Inoculation', 'Blood Magic', 'Embrace the Night', 'Vaal Pact'):
                d = self.one(b, name)
                self.assertEqual((d['fit'], d['why'], d['risks']), (rows[name]['fit'], rows[name]['why'], rows[name]['risks']), name)

    def test_a13_gear_follows_active_keystone(self):
        def cls(node, line, slot='ring1', skill='Ice Nova', **load):
            b = self.build(skill, **load)
            return self.cls(self.ask({**b, 'nodes': [self.id(node)] if node else []}, 'rare', slot), line)
        self.assertNotEqual(cls('', 'to maximum Life$'), cls('Chaos Inoculation', 'to maximum Life$'))
        self.assertTrue(cls('Chaos Inoculation', 'to maximum Life$') <= {'none', 'clash'})
        self.assertTrue(cls('Chaos Inoculation', 'Chaos Resistance') <= {'none', 'clash'})
        self.assertTrue(cls('Blood Magic', 'to maximum Mana$') <= {'none', 'clash'})
        self.assertTrue(cls('Resolute Technique', 'Critical Hit Chance', 'amulet') <= {'none', 'clash'})
        self.assertNotEqual(cls('', 'maximum Energy Shield', 'amulet'), cls('Chaos Inoculation', 'maximum Energy Shield', 'amulet'))

    def test_a14_goal(self):
        b = self.build('Boneshatter', **self.mace, items=[self.es], char={'level': 80, 'life': 500, 'es': 900})
        self.assertEqual(self.fit(b, 'Resolute Technique'), self.fit({**b, 'gear': {'goal': 'tough'}}, 'Resolute Technique'))

    def test_a15_english(self):
        b = {**self.build('Hailstorm Rounds', 'Herald of Ice', main={'base': 'Makeshift Crossbow'}, items=[self.es]), 'lang': 'en'}
        for name in ('Embrace the Night', 'Chaos Inoculation', 'Eldritch Battery', 'Blood Magic', 'Mind Over Matter'):
            d = self.one(b, name)
            own = [d['fitName'], *d['why'], *d['risks'], *(x[k] for x in d['needs'] for k in ('name', 'how', 'note', 'roleName')), *d['sim']['todo'], *(x['why'] for x in d['sim']['disabled']), *(x['text'] for x in d['sim']['chain'])]
            self.assertFalse([x for x in own if re.search('[çğışÇĞİŞ]', x)])


class Context(Stone):
    """Tek build durumu: alınmış Keystone bütün modüllerde aynı sonucu verir, kaldırılınca her şey geri gelir."""
    NIGHT = 'Embrace the Night'

    def night(self, *on, **more):
        b = self.build('Hailstorm Rounds', 'Herald of Ice', 'Combat Frenzy', main={'base': 'Makeshift Crossbow'}, char={'level': 70, 'cls': 'Huntress', 'spirit': 40, 'mana': 381}, **more)
        b['skills'][1]['supports'] = [next(i for i, g in server.gems.items() if g['name'] == 'Elemental Armament II')]
        return {**b, 'nodes': [self.id(n) for n in on]}

    def live(self, b):
        return server.BENCH.analyse(copy.deepcopy(b))

    def rows(self, r):
        return {x['name']: x for x in r['skills']}

    def test_c01_active_equals_preview(self):
        preview, live = self.one(self.night(), self.NIGHT)['sim'], self.live(self.night(self.NIGHT))
        off = {n for n, r in self.rows(live).items() if r['status'] == 'shut'}
        self.assertEqual(off, {x['name'] for x in preview['disabled']})
        self.assertEqual(off, {'Herald of Ice', 'Combat Frenzy'})
        self.assertEqual(json.dumps(self.one(self.night(self.NIGHT), self.NIGHT)['sim']), json.dumps(preview))

    def test_c02_disabled_skill_is_marked_not_deleted(self):
        r = self.live(self.night(self.NIGHT))
        row = self.rows(r)['Herald of Ice']
        self.assertEqual((row['off']['by'], row['off']['kind']), (self.NIGHT, 'spirit'))
        self.assertEqual([(s['name'], s['fit']) for s in row['supports']], [('Elemental Armament II', 'off')])
        self.assertIn('aktif bir fayda sağlamıyor', row['supports'][0]['fitWhy'])
        self.assertEqual([x['name'] for x in r['skills']], ['Hailstorm Rounds', 'Herald of Ice', 'Combat Frenzy'])          # sıra ve seçim aynı
        self.assertEqual(sum('şu an kullanılamaz' in n['text'] for n in r['notes']), 2)
        self.assertFalse({'Herald of Ice', 'Combat Frenzy'} & {n['name'] for n in r['graph']['nodes']})
        self.assertNotIn('spirit', r['needs'])

    def test_c03_removing_restores_everything(self):
        first = self.live(self.night())
        self.live(self.night(self.NIGHT))
        self.assertEqual(json.dumps(self.live(self.night())), json.dumps(first))
        self.assertEqual({r['status'] for r in first['skills']}, {'yes'})
        self.assertEqual(json.dumps(self.live(self.night(self.NIGHT))), json.dumps(self.live(self.night(self.NIGHT))))

    def test_c04_planned_changes_nothing(self):
        self.assertEqual(json.dumps(self.live({**self.night(), 'stones': [self.id(self.NIGHT)]})), json.dumps(self.live(self.night())))
        out = self.all({**self.night(), 'stones': [self.id(self.NIGHT)]})[0]
        self.assertEqual((out[self.NIGHT]['status'], out[self.NIGHT]['off']), ('planned', []))
        self.assertEqual(self.all(self.night(self.NIGHT))[0][self.NIGHT]['off'], ['Herald of Ice', 'Combat Frenzy'])

    def test_c05_spirit_suggestions(self):
        find = lambda b: next(m for m in self.ask(b, 'rare', 'amulet')['mods'] if m['lines'][0][0].endswith('to Spirit'))
        plain, dark = find(self.night()), find(self.night(self.NIGHT))
        self.assertIn(plain['cls'], ('must', 'high'))
        self.assertIsNone(plain['shift'])
        self.assertEqual((dark['cls'], dark['shift']['by'], dark['shift']['was']), ('none', [self.NIGHT], plain['cls']))
        out = self.ask(self.night(self.NIGHT), 'uniques', 'body')
        self.assertTrue(all('kullanılamaz' in x['why'] for u in out['rows'] for x in u['cons'] if 'Grants Skill: ' in x['line'][0] and 'Herald' in x['line'][0]))

    def test_c06_one_dead_line_does_not_void_the_item(self):
        b = {**self.build('Ice Nova', items=[Accuracy.es]), 'nodes': [self.id('Chaos Inoculation')]}
        got = self.ask(b, 'uniques', 'body')
        rows = got['rows'] + got['later'] + got['unsure']          # niteliği yazılmamış karakter: çoğu 'belli değil' grubunda
        mixed = [u for u in rows if u['pros'] and any('boşa gider' in x['why'] for x in u['cons'])]
        self.assertTrue(mixed)
        self.assertTrue(any(s['by'] == ['Chaos Inoculation'] for u in rows for s in u['shifts']))

    def test_c07_keystones_together(self):
        r = self.live(self.night(self.NIGHT, 'Blood Magic'))
        self.assertEqual({x['name'] for x in r['skills'] if x['status'] == 'shut'}, {'Herald of Ice', 'Combat Frenzy'})
        self.assertEqual(self.rows(r)['Hailstorm Rounds']['cost']['unit'], 'Life')
        alone = self.live(self.night('Blood Magic'))
        self.assertEqual({x['status'] for x in alone['skills']}, {'yes'})
        mods = {m['lines'][0][0]: m['shift'] for m in self.ask(self.night(self.NIGHT, 'Blood Magic'), 'rare', 'amulet')['mods'] if m['shift']}
        self.assertEqual(next(v['by'] for k, v in mods.items() if k.endswith('to maximum Mana')), ['Blood Magic'])
        self.assertEqual(next(v['by'] for k, v in mods.items() if k.endswith('to Spirit')), [self.NIGHT])

    def test_c08_cost_needs_the_level(self):
        blind = self.live(self.night())
        cost = self.rows(blind)['Hailstorm Rounds']['cost']
        self.assertEqual((cost['state'], cost['value']), ('unknown', None))
        for name in ('Mind Over Matter', 'Blood Magic', 'Eldritch Battery'):
            said = ' '.join(self.one(self.night(), name)['risks'])
            self.assertIn('kullanım sayısı hesaplanamıyor', said, name)
            self.assertNotRegex(said, r'\d+ kullanıma|\d+-\d+')

    def test_c09_cost_is_worked_out(self):
        def cost(*on, level=12, supports=(), items=()):
            b = self.night(*on, items=list(items))
            b['skills'][0].update(level=level, supports=[next(i for i, g in server.gems.items() if g['name'] == n) for n in supports])
            return self.rows(self.live(b))['Hailstorm Rounds']['cost']
        base = cost()
        self.assertEqual((base['state'], base['value'], base['unit']), ('calc', 84, 'Mana'))
        self.assertEqual(cost('Eldritch Battery')['value'], 168)
        self.assertEqual(cost('Blood Magic')['unit'], 'Life')
        more = cost(supports=['Amplification'])
        self.assertEqual(more['value'], round(84 * 1.2))
        self.assertEqual(cost(items=[ring('20% increased Mana Cost Efficiency')])['state'], 'about')
        odd = cost(items=[ring('20% increased Mana Cost Efficiency while on Low Mana')])
        self.assertEqual((odd['state'], odd['value'], len(odd['open'])), ('about', 84, 1))
        self.assertNotEqual(cost(level=1)['value'], cost(level=20)['value'])

    def test_c10_two_verdicts(self):
        one = self.build('Ice Nova', 'Elemental Weakness')
        d = self.one(one, 'Whispers of Doom')
        self.assertEqual((d['match'], d['worth']), ('cond', 'none'))
        self.assertEqual(self.one(self.build('Ice Nova', 'Elemental Weakness', 'Despair'), 'Whispers of Doom')['worth'], 'help')
        es = lambda **char: self.one(self.build('Ice Nova', items=[Accuracy.es], char={'level': 80, **char}), 'Chaos Inoculation')
        self.assertEqual(es()['worth'], 'unknown')
        self.assertEqual(es(life=1800, es=300)['worth'], 'low')
        self.assertIn(es(life=1200, es=4000)['worth'], ('high', 'help'))
        iron = self.one(self.build('Boneshatter', main={'base': 'Oak Greathammer'}, items=[{'name': 'Ceket', 'base': 'Waxed Jacket', 'slot': 'body', 'part': 'body', 'lines': ['+80 to Evasion Rating']}]), 'Iron Reflexes')
        self.assertIn('Evasion', iron['gain'])
        self.assertIn('Armour', iron['gain'])
        for r in self.all(one)[0].values():
            self.assertTrue(r['matchName'] and r['worthName'] and r['worthWhy'], r['name'])

    def test_c11_other_bans(self):
        """Aynı kural her kaynakta: skill'i kapatan satır eşyada da olabilir."""
        b = self.build('Lightning Arrow', 'Herald of Ice', main={'base': 'Crude Bow'}, items=[ring('You have no Spirit')])
        r = self.rows(self.live(b))
        self.assertEqual((r['Herald of Ice']['off']['by'], r['Lightning Arrow']['status']), ('Yüzük', 'yes'))
        r = self.live(self.build('Lightning Arrow', main={'base': 'Crude Bow'}, items=[ring('Cannot use Projectile Attacks')]))
        self.assertEqual((self.rows(r)['Lightning Arrow']['status'], r['main'], r['verdict']), ('shut', None, 'incompatible'))

    def test_c12_decoder_and_import(self):
        b = {**self.night(self.NIGHT), 'full': True}
        b['skills'][0]['level'] = 12
        d = server.DECODER.analyse(copy.deepcopy(b))
        self.assertEqual({x['name'] for x in d['skills'] if x['status'] == 'shut'}, {'Herald of Ice', 'Combat Frenzy'})
        self.assertEqual({s['state'] for s in d['supports'] if s['skill'] == 'Herald of Ice'}, {'off'})
        self.assertFalse(any('Herald of Ice' in m['name'] for m in d['mechanics'] if m['kind'] != 'keystone'))
        self.assertEqual(self.rows(server.DECODER.workshop(copy.deepcopy(b)))['Hailstorm Rounds']['cost']['value'], 84)
        w = server.DECODER.whatif({'before': {**b, 'nodes': []}, 'after': b, 'lang': 'tr'})
        self.assertIn('artık kullanılamaz', json.dumps(w, ensure_ascii=False))
        self.assertNotIn('Skill build\'den çıkarıldı', json.dumps(w, ensure_ascii=False))

    def test_c13_missing_character_data(self):
        b = {**self.night(self.NIGHT), 'char': {}}
        self.assertEqual({x['name'] for x in self.live(b)['skills'] if x['status'] == 'shut'}, {'Herald of Ice', 'Combat Frenzy'})
        self.assertTrue(self.all(b)[0])

    def test_c14_english(self):
        b = {**self.night(self.NIGHT, 'Blood Magic'), 'lang': 'en'}
        b['skills'][0]['level'] = 12
        r = self.live(b)
        own = [n['text'] for n in r['notes']] + [x['off']['why'] for x in r['skills'] if x.get('off')] + [s['fitWhy'] for x in r['skills'] for s in x['supports']] + [x['cost']['say'] for x in r['skills'] if x['cost']] + [c['text'] for c in r['checks']]
        own += [v for x in self.all(b)[0].values() for v in (x['matchName'], x['worthName'], x['worthWhy'])] + [m['shift']['text'] for m in self.ask(b, 'rare', 'amulet')['mods'] if m['shift']]
        self.assertFalse([x for x in own if re.search('[çğışÇĞİŞ]', x)])


class GearFixes(Stone):
    def item(self, item, lang='tr'):
        return server.BENCH.item({'lang': lang, 'op': 'item', 'loadout': {'items': []}, 'skills': [], 'char': {}, 'item': item})

    def test_leech_is_not_damage(self):
        for lang, bad in (('tr', 'hasarın türünü değiştirir.'), ('en', 'Changes the type of the damage')):
            for line, mech in (('Life Leech is Converted to Energy Shield Leech', 'turn_leech'), ('100% of Cold Damage Converted to Fire Damage', '')):
                mods = json.dumps(self.item({'name': 'Eldiven', 'base': 'Stocky Mitts', 'slot': 'gloves', 'lines': [line]}, lang), ensure_ascii=False)
                self.assertEqual(bad in mods, not mech, (line, lang))

    def test_three_wear_states(self):
        def wear(**char):
            b = self.build('Lightning Arrow', main={'name': 'Splinterheart'}, char=char)
            return server.DISCOVERY.gear.check(server.BENCH.setup(b, 'tr')[0], char, 'tr')[0]['wear']
        self.assertEqual(wear(level=80), 'unknown')
        self.assertEqual(wear(level=80, dex=200), 'yes')
        self.assertEqual(wear(level=80, dex=3), 'no')
        self.assertEqual(wear(level=2, dex=200), 'no')

    def test_armour_grants_are_not_the_weapons(self):
        body = next(u for u in K.uniques if u['slot'] == 'body' and u.get('grants') and any(x.startswith('Grants Skill') for x in u['text']))
        text = json.dumps(self.item({'name': body['name'], 'slot': 'body'}), ensure_ascii=False)
        self.assertNotIn('Silah bu skill', text)
        self.assertIn('Bu eşya skill', text)


class Paths(Stone):
    def test_paths_are_connected(self):
        b = self.build('Boneshatter', main={'base': 'Oak Greathammer'}, char={'cls': 'Warrior', 'level': 80})
        d = self.one(b, 'Resolute Technique')
        self.assertEqual(d['paths'][0]['points'], d['cost'])
        begin = next(c['start'] for c in K.d.tree['classes'] if c['name'] == 'Warrior')
        for p in d['paths']:
            at = begin
            for i in p['nodes']:
                self.assertIn(i, K.d.links[at])
                at = i
            self.assertEqual((at, len(set(p['nodes']))), (self.id('Resolute Technique'), p['points']))
        self.assertGreaterEqual(len(d['paths'][-1]['useful']), len(d['paths'][0]['useful']))

    def test_offhand_is_wearable(self):
        d = self.one(self.build('Boneshatter', main={'base': 'Oak Greathammer'}), 'Blood Magic')
        self.assertFalse([u for u in d['uniques'] if u['slot'] == 'offhand'])


class GearBugs(Stone):
    def test_leech_conversion_is_not_damage(self):
        b = self.build('Boneshatter', main={'base': 'Oak Greathammer'}, items=[unique('Essentia Sanguis', 'gloves')])
        got = server.GEAR.handle({**b, 'op': 'uniques', 'slot': 'gloves'})
        rows = got['rows'] + got['later'] + got['unsure']
        self.assertIn('Essentia Sanguis', [r['name'] for r in rows])
        said = json.dumps([r for r in rows if r['name'] == 'Essentia Sanguis'], ensure_ascii=False)
        self.assertNotIn('hasar türünü', said)

    def test_unknown_attributes_are_not_wearable_for_sure(self):
        got = server.GEAR.handle({**self.build('Boneshatter', main={'base': 'Oak Greathammer'}, char={'level': 80}), 'op': 'uniques', 'slot': 'gloves'})
        self.assertFalse([r['name'] for r in got['rows'] if any((r['req'] or {}).get(k) for k in ('str', 'dex', 'int'))])          # 'Kullanılabilir' grubuna giremez
        rows = got['unsure']
        self.assertTrue(rows)
        self.assertNotIn('yes', {r['fit'] for r in rows if any((r['req'] or {}).get(k) for k in ('str', 'dex', 'int'))})

    def test_chaos_is_in_the_plan(self):
        b = self.build('Boneshatter', main={'base': 'Oak Greathammer'}, char={'level': 80, 'fire': 75, 'cold': 75, 'lightning': 75, 'chaos': 20})
        self.assertIn('chaos', {r['element'] for r in server.GEAR.handle({**b, 'op': 'gear'})['spread']['rows']})


if __name__ == '__main__':
    unittest.main()
