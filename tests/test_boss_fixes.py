"""Boss danışmanı 1.59 düzeltmeleri: kullanıcının zorunlu regresyonları (Ice Shot / Ritualist).  python -m unittest tests.test_boss_fixes
Kurallar metinden okunur; testlerdeki adlar yalnız örnek build'dir."""
import copy
import unittest

import linerules
from tests.test_boss import B, BOW, D, Boss
from tests.test_scaling import part

GLARE, RITUAL = "Lioneye's Glare", '30233'      # Ritual Sacrifice veren Ascendancy düğümü


class Fixes(Boss):
    def ritual(self, *extra):
        b = self.make('Ice Shot', 'Ice-Tipped Arrows', 'Combat Frenzy', *extra, main={'name': GLARE}, off={'name': 'Drillneck'}, items=[{'name': 'Dream Fragments', 'slot': 'ring1'}], level=18,
                      char={'level': 85, 'cls': 'Huntress', 'asc': 'Huntress3', 'points': 80, 'spirit': 100})
        return {**b, 'nodes': [RITUAL]}

    def role(self, r, name):
        return next(x for x in r['roles'] if x['name'] == name)

    def kinds(self, r, name):
        return {k['key'] for k in self.role(r, name)['kinds']}

    def trial(self, before, after, **kw):
        return B.handle({'op': 'bosstry', 'lang': 'tr', 'scene': 'boss', 'before': before, 'after': after, **kw})

    def flags(self, r):
        return {x['key']: x for g in r['foe']['fight'] for x in g['rows']}


class Kinds(Fixes):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.r = cls().look(cls().ritual())

    def test_ice_tipped_arrows_is_activated_by_hand(self):
        kinds = self.kinds(self.r, 'Ice-Tipped Arrows')
        self.assertTrue({'manual', 'cooldown', 'bypass', 'secondary'} <= kinds)
        self.assertFalse({'triggered', 'persistent'} & kinds)
        p = next(p for p in self.r['parts'] if p['name'].startswith('Ice-Tipped Arrows'))
        self.assertIsNone(p['dps'])
        text = ' '.join(p['missing'])
        self.assertIn('sen açarsın', text)
        self.assertNotIn('onu sen kullanmıyorsun', text)

    def test_bypass_is_not_a_requirement(self):
        why = ' '.join(x['why'] for x in self.role(self.r, 'Ice-Tipped Arrows')['roles'])
        self.assertIn('şart değildir', why)

    def test_combat_frenzy_is_persistent(self):
        self.assertIn('persistent', self.kinds(self.r, 'Combat Frenzy'))
        self.assertNotIn('manual', self.kinds(self.r, 'Combat Frenzy'))
        self.assertTrue(any('Frenzy Charge' in x['why'] for x in self.role(self.r, 'Combat Frenzy')['roles']))

    def test_manual_attack_spell_and_triggered(self):
        self.assertIn('attack', self.kinds(self.r, 'Ice Shot'))
        r = self.look(self.make('Fireball', 'Cast on Critical', main={'base': 'Bone Wand'}))
        self.assertIn('spell', self.kinds(r, 'Fireball'))
        self.assertNotIn('attack', self.kinds(r, 'Fireball'))

    def test_channelling(self):
        r = self.look(self.make('Snipe', main=BOW))
        self.assertIn('channel', self.kinds(r, 'Snipe'))
        p = self.lead(r)
        self.assertIsNone(p['dps'])                      # ne sıklıkla kullanıldığı bilinmez
        self.assertGreater(p['shot'], 0)

    def test_ritual_sacrifice_has_two_ways(self):
        m = self.mech(self.r, 'Ritual Sacrifice')
        self.assertEqual([x['key'] for x in m], ['ways'])
        self.assertEqual((m[0]['clear'], m[0]['lone']), ('good', 'part'))
        own = [w for w in m[0]['ways'] if w['lone']]
        self.assertEqual(len(own), 1)
        self.assertTrue(own[0]['random'])
        self.assertIn('hiçbir hasar sayısına katılmadı', m[0]['why'])
        self.assertEqual(self.lead(self.r)['mean'], self.lead(self.look({**self.ritual(), 'nodes': []}))['mean'])


class Targets(Fixes):
    def test_who_the_line_is_about(self):
        for line, want in {'You cannot be Chilled or Frozen': ('player', 'immune'), '50% increased Freeze Buildup': ('enemy', 'buildup'), '30% increased Freeze Threshold': ('player', 'guard'),
                           'You are Immune to Freeze while on Full Life': ('player', 'immune')}.items():
            self.assertEqual(linerules.target(line), want, line)
        self.assertEqual(linerules.target('50% increased Damage with Hits against Frozen Enemies')[1], 'against')
        self.assertEqual(linerules.target('Minions deal 10% increased Damage')[0], 'minion')

    def test_dream_fragments_is_defence(self):
        r = self.look(self.ritual())
        self.assertEqual(self.mech(r, 'Dream Fragments'), [])
        g = next(g for g in r['guards'] if g['from'] == 'Dream Fragments')
        self.assertTrue(g['always'])

    def test_conditional_immunity_keeps_its_condition(self):
        b = self.make('Ice Shot', main=BOW, items=[part('gloves', 'You are Immune to Freeze while on Full Life')])
        g = next(g for g in self.look(b)['guards'] if 'Immune' in g['line'][0])
        self.assertFalse(g['always'])
        self.assertIn('Full Life', g['text'])


class Fight(Fixes):
    def test_default_is_cautious_and_only_asked_states_are_shown(self):
        r = self.look(self.ritual())
        flags = self.flags(r)
        self.assertTrue({'alone', 'pierced'} <= set(flags))
        self.assertFalse({'poison', 'low', 'endurance'} & set(flags))
        self.assertTrue(all(not x['value'] for x in flags.values()))
        self.assertEqual(self.lead(r)['held'], [])

    def test_state_without_a_source_warns(self):
        b = self.make('Ice Shot', main=BOW, items=[part('gloves', '40% increased Damage with Hits against Poisoned Enemies')])
        off, on = self.look(b), self.look(b, on=['poison'])
        self.assertTrue(self.flags(on)['poison']['warn'])
        self.assertGreater(self.lead(on)['mean'], self.lead(off)['mean'])
        self.assertEqual(self.lead(on)['conf'], 'cond')
        self.assertTrue(self.lead(on)['held'])

    def test_pierces_scale_and_opposites_exclude(self):
        b = self.ritual()
        zero, one, two = (self.lead(self.look(b, **({'count': {'pierced': n}} if n else {})))['mean'] for n in (0, 1, 2))
        self.assertTrue(zero < one < two)
        r = self.look(b, on=['inside', 'alone'])
        self.assertEqual(r['foe']['on'], ['alone'])

    def test_bad_input_is_ignored(self):
        r = self.look(self.ritual(), on=['yok', 3], count={'pierced': True, 'x': 2, 'frenzy': float('nan')})
        self.assertEqual((r['foe']['on'], r['foe']['count']), ([], {}))


class Scenes(Fixes):
    def test_repeat_is_not_a_projectile_nor_a_multiplier(self):
        r = self.look(self.make('Ice Shot', main={'name': GLARE}))
        near, far = r['scenes'][:2]
        self.assertEqual((near['times'], far['times']), (0, 2))
        self.assertLess(far['dps'], near['dps'])                     # yalnız ilk atış isabet ederse kullanım uzadığı için düşer
        self.assertLess(far['high'], near['dps'] * 3)                # üç katı bile değildir
        self.assertEqual((far['conf'], self.lead(r)['hits']['shots']), ('cond', 0))

    def test_drillneck_alone_and_with_one_in_front(self):
        r = self.look(self.ritual())
        lone, front = r['scenes'][-2:]
        self.assertEqual(lone['mean'], self.lead(r)['mean'])
        self.assertGreater(front['mean'], lone['mean'])
        back = self.mech(r, 'Drillneck', 'return')[0]
        self.assertEqual((back['clear'], back['lone']), ('good', 'none'))
        self.assertIsNone(front['high'])                             # Return ek vuruş sayılmaz

    def test_item_is_not_written_off_by_one_line(self):
        works = next(w for w in self.look(self.ritual())['works'] if w['from'] == 'Drillneck')
        text = ' '.join(r['line'][0] for r in works['rows'])
        for word in ('Attack Speed', 'maximum Life', 'Deflection'):
            self.assertIn(word, text)


class Consistent(Fixes):
    def test_map_boss_and_trial_agree(self):
        b = self.ritual()
        mine = next(c for c in D.handle({**b, 'op': 'damage'})['comps'] if c['main'])['calc']
        rows = [self.lead(self.look(b, s)) for s in ('clear', 'rare', 'boss')]
        for p in rows:
            self.assertEqual((p['hit'], p['mean']), (round(mine['hit'][1], 1), mine['crit']['mean']))
        t = self.trial(b, b)['foe']
        self.assertEqual((t['before']['hit'], t['before']['mean'], t['before']['after'], t['before']['dps']), (rows[2]['hit'], rows[2]['mean'], rows[2]['after'], rows[2]['dps']))
        self.assertEqual(t['ratio']['all'], 0)

    def test_same_conditions_in_the_trial(self):
        b, foe = self.ritual(), {'count': {'pierced': 1}}
        self.assertEqual(self.trial(b, b, foe=foe)['foe']['before']['mean'], self.lead(self.look(b, **foe))['mean'])

    def test_penetration_counts_once(self):
        b = self.make('Ice Shot', main=BOW)
        more = copy.deepcopy(b)
        more['skills'][0]['supports'] = [self.gem['Elemental Penetration']]
        t = self.trial(b, more)['foe']
        self.assertEqual(t['before']['mean'], t['after']['mean'])      # vuruşun kendisi büyümez, yalnız düşmandan geçen kısım
        self.assertGreater(t['after']['after'], t['before']['after'])


class Added(Fixes):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        x = cls()
        cls.a, cls.b = x.ritual(), x.ritual('Snipe')
        cls.keep = copy.deepcopy((cls.a, cls.b))
        cls.t = x.trial(cls.a, cls.b)['foe']

    def test_snipe_is_explained_on_its_own(self):
        self.assertEqual(self.t['ratio']['all'], 0)
        x, = self.t['added']
        self.assertEqual((x['name'], [p['name'] for p in x['parts']]), ('Snipe', ['Arrow', 'Explosion', 'Icy Blast']))
        arrow, boom, ice = x['parts']
        self.assertEqual((arrow['when'], boom['when'], ice['when'], ice['instead']), ('', 'Perfect Timing', 'Perfect Timing + Freeze', 'Explosion'))
        self.assertEqual(x['burst']['name'], 'Icy Blast')
        self.assertTrue(all(p['dps'] is None and p['shot'] and p['missing'] for p in x['parts']))
        self.assertTrue(x['together'] and x['cost'] and x['needs'] and x['steps'])
        self.assertEqual(x['conf'], 'cond')

    def test_nothing_unrelated_is_lost(self):
        self.assertEqual(self.t['lost'], [])

    def test_trial_changes_nothing(self):
        self.assertEqual((self.a, self.b), self.keep)

    def test_removing_the_skill_is_no_addition(self):
        self.assertEqual(self.trial(self.b, self.a)['foe']['added'], [])

    def test_passive_route_adds_no_skill(self):
        t = self.trial({**self.a, 'nodes': []}, self.a)['foe']
        self.assertTrue(all(x['name'] == 'Ritual Sacrifice' for x in t['added']))


class Ranking(Fixes):
    def test_weak_links_are_not_boss_answers(self):
        r = self.look(self.ritual())
        strong = r['combos']['list']
        self.assertIn('Snipe', [x['name'] for x in strong])
        self.assertTrue(all(not x['weak'] for x in strong) and all(x['weak'] for x in r['combos']['weak']))
        for x in r['combos']['weak']:
            self.assertFalse(any(x['name'] in f['title'] for f in r['first']), x['name'])

    def test_card_and_simulation_agree(self):
        card = next(x for x in self.look(self.ritual())['combos']['list'] if x['name'] == 'Snipe')
        made = self.trial(self.ritual(), self.ritual('Snipe'))['foe']['added'][0]
        self.assertEqual([p['after'] for p in card['parts']], [p['after'] for p in made['parts']])


if __name__ == '__main__':
    unittest.main()
