"""Hasar Danışmanı'nın mekanik doğruluğu: seviye mirası, üretici / koşul ayrımı, kullanılamayan skill, pasif verimi, simülasyonun yalıtımı, sayı güvenilirliği.  python -m unittest tests.test_scaling_fixes
Kurallar genel; buradaki build'ler yalnız örnektir. Beklenen sayılar oyun verisinden (data/damage.json, taban silah) elle kurulur."""
import copy
import json
import re

import conditions
import linerules
import server
from tests.test_scaling import D, Scale, arm, part

B = server.BENCH
SOURCES = B.ix.sources


class Fix(Scale):
    def bolt(self, level=16, sup=('Splintering Ice',), skills=('Glacial Bolt', 'Shred', 'Herald of Ice'), **more):
        return self.make(*skills, level=level, sup=sup, **{'main': {'name': 'Rampart Raptor'}, 'char': {'level': 70, 'cls': 'Huntress'}, **more})

    def facts(self, name, event):
        return {f['rel'] for f in SOURCES['gem:' + self.gem[name]]['facts'] if f['event'] == event}

    def links(self, r):
        return [[s['name'] for s in x['steps']] for x in r['chains']['list']]

    def data(self, name, effect=0, part_=0):
        return D.gems[self.gem[name]][effect]['sets'][part_]

    def setup(self, b):
        return B.setup(b, 'tr')

    def avail(self, b, name):
        load, _, _, picks, _, given = self.setup(b)
        p = next(p for p in [*picks, *given, *(x['pick'] for x in load['shut'])] if p['s']['name'] == name)
        return load['avail'][p['at']]


class Landing(Fix):
    """"Nasıl vurulur?" (1.68): büyük parçanın nasıl çıktığı yalnız oyun metninden."""

    def test_snipe(self):
        got = {c['part']: c['when'] for c in self.report(self.make('Snipe', main={'type': 'Bow', 'name': 'Crude Bow'}))['comps'] if c['skill'] == 'Snipe'}
        self.assertIn('tutmasa da', got['Arrow']['text'])
        self.assertIn('Perfect Timing anında bırak', got['Explosion']['text'])
        self.assertNotIn('Freeze', got['Explosion']['text'])
        self.assertIn('Freeze uygula', got['Icy Blast']['text'])
        self.assertTrue(all(w['how'] for w in got.values()))

    def test_only_what_the_text_says(self):
        text = lambda name: SOURCES['gem:' + self.gem[name]]['text'][0]
        see = lambda name, part_: linerules.opened(text(name), part_)
        self.assertEqual(see('Detonating Arrow', 'Explosion')[0], 'stages')
        self.assertIsNone(see('Detonating Arrow', 'Arrow'))
        self.assertIsNone(see('Concussive Trap', 'Icy Blast'))              # üç durumdan hangisi, bu kuralla okunmaz
        self.assertEqual(see('Fangs of Frost', 'Explosion'), ('state', 'Parried', False))
        self.assertEqual(see('Bloodied Blade', 'Explosion'), ('state', 'Parried', True))
        self.assertEqual(see('Explosive Spear', 'Frenzy-Charged')[:2], ('spend', 'Frenzy Charge'))
        self.assertIsNone(see('Ice Shot', 'Shards'))


class Levels(Fix):
    def test_inner_skill_follows_the_gem_it_is_socketed_in(self):
        base = arm('Tense Crossbow')
        weapon = B.d.bases['Tense Crossbow']['values']
        mean = (weapon['PhysicalMin'] + weapon['PhysicalMax']) / 2
        for level in (4, 13, 16, 20):
            ice = self.comps(self.bolt(level, main=base, char={'level': 95}))['Splintering Ice']
            mult = self.data('Splintering Ice', 2)['mult'][level - 1] or 1
            self.assertEqual((ice['level'], ice['kind']), (level, 'attack'))
            self.assertAlmostEqual(ice['calc']['hit'][1], mean * mult, delta=0.1)
            self.assertEqual(ice['types'], ['Cold'])

    def test_condition_cooldown_and_count_are_separate(self):
        ice = {n: self.comps(self.bolt(n, char={'level': 95}))['Splintering Ice'] for n in (16, 17)}
        self.assertIn('every 1331 Life', ice[16]['when']['line'][0])
        self.assertIn('every 1682 Life', ice[17]['when']['line'][0])
        self.assertIn('Ice Crystal', ice[16]['when']['text'])
        facts = dict(map(tuple, ice[16]['facts']))
        self.assertEqual((ice[16]['cooldown'], ice[16]['stored']), (0.2, 5))
        self.assertIn('yalnız biri', facts['Projectile'])                       # bütün mermilerin aynı hedefe isabet ettiği varsayılmaz
        self.assertEqual((facts['Detonation Time'], facts['Explosion radius']), ('2.5 seconds', '1.8 metres'))

    def test_attack_and_spell_variants(self):
        names = [g['name'] for g in server.gems.values() if self.gem.get('Splintering Ice') in g.get('supports', ()) and g['type'] == 'Spell' and g['tier'] and SOURCES['gem:' + g['id']]['type'] == 'Spell']
        self.assertTrue(names)
        ice = next(c for c in self.report(self.make(names[0], level=16, sup=('Splintering Ice',), main=arm('Attuned Wand'), char={'level': 90}))['comps'] if c['by'] == 'Splintering Ice')
        low, high = (self.data('Splintering Ice', 1)['base']['Cold'][n][15] for n in (1, 2))
        self.assertEqual((ice['kind'], low, high), ('spell', 77, 115))
        self.assertAlmostEqual(ice['calc']['hit'][1], 96, delta=0.1)
        self.assertEqual(self.comps(self.bolt())['Splintering Ice']['kind'], 'attack')

    def test_missing_gem_level_stays_missing(self):
        ice = self.comps(self.bolt(None))['Splintering Ice']
        self.assertIsNone(ice['calc']['hit'])
        self.assertIn('Glacial Bolt', ice['calc']['missing'][0])
        self.assertIsNone(ice['when']['line'])                                  # "10 Life" 1. seviyenin sayısı: söylenmez

    def test_every_source_of_level(self):
        pick = lambda name, **more: {'s': SOURCES['gem:' + self.gem[name]], 'supports': [], **more}
        load = lambda *lines: {'main': None, 'off': None, 'main2': None, 'off2': None, 'items': [{'name': 'X', 'slot': 'amulet', 'lines': list(lines), 'type': '', 'req': {}}]}
        src = lambda p, l, char: {k: v for k, v in B.source_level(p, l, char).items() if k in ('level', 'src')}
        self.assertEqual(src(pick('Fireball', level=9), load(), {}), {'level': 9, 'src': 'gem'})
        self.assertEqual(src(pick('Fireball'), load('Grants Skill: Level 12 Fireball'), {'level': 90}), {'level': 12, 'src': 'item'})
        self.assertLess(B.source_level(pick('Fireball'), load('Grants Skill: Level 18 Fireball'), {'level': 40})['level'], 18)      # karakter seviyesi yetmiyor
        self.assertEqual(src(pick('Fireball'), load('Grants Skill: Level (1-20) Fireball'), {'level': 90}), {'level': None, 'src': 'range'})
        tree = load('Grants Skill: Fireball')
        tree['items'][0]['slot'] = 'tree'
        now, later = (B.source_level(pick('Fireball'), tree, {'level': n}) for n in (30, 60))
        self.assertEqual((now['src'], now['level'] < later['level']), ('char', True))
        self.assertIsNone(B.source_level(pick('Fireball'), tree, {})['level'])
        self.assertEqual(src(pick('Fireball'), load(), {'level': 90}), {'level': None, 'src': 'unknown'})
        self.assertEqual(B.inner_level({**pick('Fireball', level=9), 'lv': {'level': 9, 'src': 'gem'}}, 1)['src'], 'fixed')


class Relations(Fix):
    def test_condition_is_not_production(self):
        for line, event in (('Supported Skills gain 20% of Damage as Extra Lightning Damage when you Freeze', 'freeze'), ('Gain Onslaught on Shocking an enemy', 'shock'), ('50% increased Damage against Frozen enemies', 'freeze'),
                            ('Consumes Freeze to deal 50% more damage', 'freeze'), ('Trigger this Skill when you Electrocute an enemy', 'electrocute')):
            self.assertIsNot(linerules.makes(line, event), True, line)
        for line, event in (('20% chance to inflict Bleeding on Hit', 'bleed'), ('Attacks have 30% chance to Poison on Hit', 'poison')):
            self.assertIsNot(linerules.makes(line, event), False, line)
        self.assertTrue(linerules.forbids('Cannot inflict Freeze, Shock or Ignite', 'freeze'))

    def test_innervate_is_not_an_electrocute_producer(self):
        self.assertNotIn('produces', self.facts('Innervate', 'electrocute'))
        self.assertNotIn('electrocute', server.gems[self.gem['Innervate']]['gives'])
        self.assertEqual((self.facts('Innervate', 'electrocute'), self.facts('Innervate', 'shock')), ({'requires'}, {'requires'}))
        r = self.report(self.make('Lightning Arrow', sup=('Innervate',), main=arm('Gemini Bow'), char={'level': 90}))
        self.assertIn(['Lightning Arrow', 'Shock', 'Innervate'], self.links(r))             # Shock yeter: Electrocute "eksik halka" değildir
        self.assertEqual(r['chains']['broken'], [])
        self.assertEqual(next(x['state'] for x in r['chains']['list'] if x['steps'][-1]['name'] == 'Innervate'), 'cond')
        for name, event in (('Lightning Exposure', 'shock'), ('Fire Exposure', 'ignite'), ('Cold Exposure', 'freeze')):
            self.assertEqual(self.facts(name, event), {'requires'})

    def test_eight_kinds(self):
        want = {'produces': 'Produces', 'requires': 'Requires', 'consumes': 'Consumes', 'triggers_on': 'Triggers', 'scales': 'Modifies', 'prevents': 'Prevents', 'grants': 'Grants'}
        for rel, kind in want.items():
            self.assertEqual(conditions.kind({'rel': rel, 'said': ''}), kind)
        self.assertEqual(conditions.kind({'rel': 'consumes', 'said': 'Removes Freeze from the enemy'}), 'Removes')
        self.assertTrue(all(conditions.kind(f) in {*want.values(), 'Removes'} and f['rel'] in conditions.KINDS for s in SOURCES.values() for f in s['facts']))

    def test_freeze_producer_and_consumer(self):
        r = self.report(self.make('Glacial Bolt', 'Snap', main=arm('Tense Crossbow'), char={'level': 95}))
        self.assertIn('consumes', self.facts('Snap', 'freeze'))
        chain = next(x for x in self.links(r) if 'Snap' in x)
        self.assertLess(chain.index('Glacial Bolt'), chain.index('Snap'))
        self.assertFalse(any(x[0] == 'Snap' and x[1] == 'Freeze' for x in self.links(r)))

    def test_lightning_consumer_needs_a_real_producer(self):
        has = lambda b: 'Shockchain Arrow' in json.dumps([[x['card']['name'] for x in self.report(b)['opps']], [u['card']['name'] for x in self.report(b)['chains']['spare'] for u in x['use']]])
        bow = {'main': arm('Gemini Bow'), 'char': {'level': 90}}
        self.assertFalse(has(self.make('Rain of Arrows', **bow)))               # Lightning yok: Shock yok
        r = self.report(self.make('Lightning Arrow', sup=('Innervate',), **bow))
        for x in r['opps']:
            if x['card']['name'] == 'Shockchain Arrow':
                self.assertEqual(x['state'], 'cond')
                self.assertTrue(x['needs'])
                self.assertNotIn('Innervate', ' '.join(x['how']))
        self.assertFalse(any(x['from'] == 'Innervate' and x['event'] in ('shock', 'electrocute') for x in r['chains']['spare']))


class Usable(Fix):
    def test_wrong_weapon_leaves_every_calculation(self):
        r, bare = self.report(self.bolt()), self.report(self.bolt(skills=('Glacial Bolt', 'Herald of Ice')))
        self.assertFalse([c for c in r['comps'] if c['skill'] == 'Shred'])
        self.assertNotIn('Shred', json.dumps([r['chains'], r['opps'], r['steps'], r['limits'], r['passives']]))
        self.assertEqual([(x['name'], x['kind']) for x in r['off']], [('Shred', 'weapon')])
        self.assertIn('Talisman', r['off'][0]['why'])
        self.assertEqual([o['card']['name'] for o in r['opps']], [o['card']['name'] for o in bare['opps']])
        row = next(s for s in B.analyse(self.bolt())['skills'] if s['name'] == 'Shred')
        self.assertEqual((row['status'], row['avail']['state']), ('no', 'blocked'))

    def test_states(self):
        self.assertEqual(self.avail(self.bolt(), 'Glacial Bolt')['state'], 'ready')
        self.assertEqual(self.avail(self.bolt(), 'Shred')['state'], 'blocked')
        self.assertEqual(self.avail(self.bolt(main=None), 'Glacial Bolt')['state'], 'unknown')           # silah verisi yok: ne kapalı ne aktif
        self.assertEqual(self.avail(self.bolt(20), 'Glacial Bolt')['state'], 'planned')
        self.assertEqual(self.avail(self.bolt(main=arm('Attuned Wand'), main2={'name': 'Rampart Raptor'}), 'Glacial Bolt')['code'], 'set2')
        self.assertEqual(self.avail(self.bolt(char={'level': 70, 'str': 5, 'dex': 5}), 'Glacial Bolt')['code'], 'attr')
        self.assertEqual(self.avail(self.bolt(char={'level': 70, 'spirit': 5}), 'Herald of Ice')['code'], 'spirit')
        b = self.bolt()
        b['skills'][2]['off'] = True
        self.assertEqual(self.avail(b, 'Herald of Ice')['state'], 'user')
        self.assertFalse([c for c in self.report(b)['comps'] if c['skill'] == 'Herald of Ice'])

    def test_wrong_main_is_explained_but_makes_nothing(self):
        b = self.make('Shred', 'Herald of Ice', main={'name': 'Rampart Raptor'}, char={'level': 70})
        b['skills'][0]['role'] = 'main'
        r = self.report(b)
        self.assertEqual(r['limits'][0]['level'], 'block')
        self.assertFalse(any('Shred' in x for x in self.links(r)))
        self.assertTrue(all(c['calc']['hit'] is None for c in r['comps'] if c['skill'] == 'Shred'))

    def test_missing_weapon_data(self):
        c = self.main(self.bolt(main=None))
        self.assertIsNone(c['calc']['hit'])
        self.assertTrue(c['calc']['missing'])


class Passives(Fix):
    def lead(self, b):
        c = D.look({**b, 'lang': 'tr'})
        return c, D.lead(c)

    def state(self, b, line, where='tree'):
        c, lead = self.lead(b)
        r = D.verdict(lead, 'X', line, where, False, c)
        return r and r['state']

    def test_trap_line_needs_a_trap(self):
        line = '•First Trap: 50% increased Damage'
        self.assertIn(line, D.heads)
        self.assertEqual(self.state(self.bolt(), line), 'no')
        self.assertEqual(self.state(self.bolt(), '40% increased Critical Damage Bonus with Traps'), 'no')

    def test_scope_is_read_from_the_line(self):
        bolt = self.bolt()
        for word in ('Trap', 'Grenade', 'Totem', 'Melee', 'Spell', 'Minion'):
            line = 'Minions deal 20% increased Damage' if word == 'Minion' else f'20% increased {word} Damage'
            self.assertEqual(self.state(bolt, line), 'no', line)
        for word in ('Projectile', 'Attack', 'Cold'):
            self.assertEqual(self.state(bolt, f'20% increased {word} Damage'), 'yes', word)
        self.assertEqual(self.state(bolt, '20% increased Damage over Time'), 'no')
        self.assertNotEqual(self.state(bolt, 'Triggered Spells deal 20% increased Spell Damage'), 'yes')
        self.assertNotEqual(self.state(bolt, '20% increased Magnitude of Ignite'), 'yes')

    def test_suggestions_are_split(self):
        r = self.report(self.bolt())['passives']['next']
        self.assertTrue(r)
        for x in r:
            self.assertNotIn('Trap', x['line'][0])
            self.assertTrue({'gain', 'road', 'whole', 'points', 'idle', 'guard', 'fuel'} <= set(x))
            if x.get('stop'):
                self.assertGreater(x['stop']['each'], x['each'])
                self.assertLess(x['stop']['points'], x['points'])
        self.assertTrue(any(x['road'] for x in r))


class Isolation(Fix):
    def trial(self, before, after):
        return D.handle({'op': 'damagetry', 'lang': 'tr', 'before': before, 'after': after})

    def test_unrelated_skill_is_not_reported(self):
        for full in (False, True):
            a, b = self.bolt(), self.bolt(sup=('Splintering Ice', 'Elemental Armament II'))
            if full:
                a, b = ({**x, 'full': True} for x in (a, b))
            kept = copy.deepcopy(a)
            r = self.trial(a, b)
            self.assertEqual(a, kept)                                       # denemek (ve vazgeçmek) kaynağı değiştirmez
            self.assertNotIn('Shred', json.dumps(r, ensure_ascii=False))
            self.assertFalse(r['heads']['direct'] or r['heads']['chain'] or r['conflicts'])
            row = {x['name']: x for x in r['parts']}
            self.assertEqual(row['Herald of Ice']['change'], 'same')
            self.assertGreater(row['Glacial Bolt · Wall']['ratio'], 0)

    def test_nothing_changes_nothing(self):
        for b in (self.bolt(), {**self.bolt(), 'full': True}, self.bolt(main={'name': 'Nighthowl'})):
            r = self.trial(b, copy.deepcopy(b))
            self.assertTrue(r['quiet'])
            self.assertFalse(any(r['heads'].values()) or r['conflicts'] or r['needs'])

    def test_apply_equals_trial_and_undo_restores(self):
        a, b = self.bolt(), self.bolt(sup=('Splintering Ice', 'Elemental Armament II'))
        first, r, done = self.comps(a), self.trial(a, b), self.comps(b)
        for x in r['parts']:
            if x['after']:
                self.assertEqual(x['after'], done[x['name']]['calc']['hit'])
        self.assertEqual(self.comps(a), first)

    def test_real_loss_is_still_reported(self):
        r = self.trial(self.bolt(), self.bolt(main=arm('Attuned Wand')))
        self.assertIn('Glacial Bolt', json.dumps(r, ensure_ascii=False))
        self.assertFalse(r['quiet'])

    def test_planned_stone_changes_nothing(self):
        stone = next(iter(server.STONES.all))
        b = self.bolt()
        self.assertEqual(self.comps({**b, 'stones': [stone]}), self.comps(b))
        self.assertEqual(B.setup({**b, 'stones': [stone]}, 'tr')[2], B.setup(b, 'tr')[2])


class Numbers(Fix):
    BASE = 'Tense Crossbow'

    def mean_of(self, *lines, gear=(), level=16, skill='Glacial Bolt', which='Glacial Bolt · Wall'):
        return self.comps(self.make(skill, level=level, main=arm(self.BASE, *lines), items=[part('ring', *gear)] if gear else [], char={'level': 95}))[which]['calc']

    def test_local_mod_counts_once(self):
        plain, local = self.mean_of()['hit'][1], self.mean_of('100% increased Physical Damage')['hit'][1]
        self.assertAlmostEqual(local / plain, 2, delta=0.03)

    def test_increased_adds_more_multiplies(self):
        plain = self.mean_of()['hit'][1]
        self.assertAlmostEqual(self.mean_of(gear=('30% increased Cold Damage', '20% increased Projectile Damage'))['hit'][1] / plain, 1.3 if 'projectile' not in self.data('Glacial Bolt', 0, -1).get('flags', ()) else 1.5, delta=0.21)
        a, b = self.mean_of(gear=('50% increased Cold Damage',))['hit'][1], self.mean_of(gear=('50% increased Cold Damage', '50% increased Cold Damage'))['hit'][1]
        self.assertAlmostEqual(a / plain, 1.5, delta=0.02)
        self.assertIn(round(b / plain, 1), (1.5, 2.0))                      # toplanır; 2,25 olamaz
        more = self.comps(self.make('Glacial Bolt', level=16, sup=('Elemental Armament II',), main=arm(self.BASE), char={'level': 95}))['Glacial Bolt · Wall']['calc']['hit'][1]
        value = float(re.search(r'(\d+)% more', ' '.join(D.texts(self.gem['Elemental Armament II']))).group(1))
        self.assertAlmostEqual(more / plain, 1 + value / 100, delta=0.02)

    def test_conversion_keeps_the_total(self):
        c = self.mean_of()
        self.assertEqual(list(c['types']), ['Cold'])
        w = B.d.bases[self.BASE]['values']
        mult = self.comps(self.make('Glacial Bolt', level=16, main=arm(self.BASE), char={'level': 95}))['Glacial Bolt · Wall']
        size = next(float(v.rstrip('%')) for k, v in mult['facts'] if k == 'Skill çarpanı') / 100
        self.assertAlmostEqual(c['hit'][1], (w['PhysicalMin'] + w['PhysicalMax']) / 2 * size, delta=0.3)

    def test_condition_is_outside_the_number(self):
        plain, cond = self.mean_of(), self.mean_of(gear=("40% increased Cold Damage if you've Reloaded Recently",))
        self.assertEqual(plain['hit'], cond['hit'])

    def test_estimate_is_marked(self):
        self.assertTrue(self.comps(self.bolt())['Glacial Bolt · Wall']['calc']['assume'])       # Unique'in aralıklı sayıları
        self.assertFalse(self.mean_of()['assume'])

    def test_no_ailment_that_cannot_happen(self):
        for name in ('Glacial Bolt', 'Lightning Arrow'):
            r = self.report(self.make(name, main=arm(self.BASE if name == 'Glacial Bolt' else 'Gemini Bow'), char={'level': 95}))
            self.assertFalse([c['part'] for c in r['comps'] if c['ail'] in ('ignite', 'poison', 'bleed')])


class Weapons(Fix):
    def test_requirements_decide(self):
        item = {'name': 'x', 'base': '', 'type': '', 'slot': 'gloves', 'pasted': True, 'level': 60, 'lines': [], 'req': {'level': 60, 'str': 100, 'dex': 50}}
        wear = lambda **char: B.gate.wear({'load': {'main': None, 'off': None, 'main2': None, 'off2': None, 'items': []}, 'char': char}, item, 'gloves')['ok']
        self.assertEqual([wear(level=70, str=100, dex=50), wear(level=70, str=99, dex=50), wear(level=59, str=100, dex=50), wear(level=70)], [True, False, False, None])

    def test_example_base_is_wearable(self):
        nums = lambda **char: next((x['nums'] for x in self.report(self.bolt(char={'level': 70, **char}))['limits'] if x.get('nums')), None)
        blind, sure, weak = nums(), nums(str=400, dex=400), nums(str=60, dex=400)
        self.assertEqual((blind['wear'], sure['wear']), ('unknown', 'yes'))
        text = next(x['text'] for x in self.report(self.bolt())['limits'] if x.get('nums'))
        self.assertIn('kesin değil', text)
        if weak:
            self.assertLessEqual(B.d.bases[weak['base']]['req'].get('str', 0), 60)
            self.assertEqual(B.d.bases[weak['base']]['type'], 'Crossbow')


class Families(Fix):
    """Her aile için: rapor çıkar, ana skill'in parçası vardır, kullanılamayan hiçbir şey zincirde değildir."""
    CASES = {'Crossbow': ('Glacial Bolt', 'Tense Crossbow'), 'Bow': ('Lightning Arrow', 'Gemini Bow'), 'Spell': ('Fireball', 'Attuned Wand'), 'Melee': ('Boneshatter', 'Heavy Greathammer'), 'Minion': ('Skeletal Sniper', 'Attuned Wand'),
             'Totem': ('Shockwave Totem', 'Heavy Greathammer'), 'Poison': ('Poisonburst Arrow', 'Gemini Bow'), 'Bleeding': ('Rake', 'Hardwood Spear'), 'Ignite': ('Fireball', 'Attuned Wand'), 'Trigger': ('Herald of Ice', 'Tense Crossbow'), 'Explosion': ('Explosive Grenade', 'Tense Crossbow')}

    def test_families(self):
        for family, (skill, base) in self.CASES.items():
            with self.subTest(family):
                r = self.report(self.make(skill, 'Shred', level=12, main=arm(base), char={'level': 90, 'cls': 'Ranger'}))
                self.assertTrue([c for c in r['comps'] if c['skill'] == skill])
                self.assertFalse([c for c in r['comps'] if c['skill'] == 'Shred'])
                self.assertFalse(any('Shred' in x for x in self.links(r)))
                if family == 'Minion':
                    self.assertTrue(all(c['calc']['hit'] is None for c in r['comps']))
                if family in ('Poison', 'Ignite'):
                    self.assertTrue([c for c in r['comps'] if c['ail'] == family.lower()])
