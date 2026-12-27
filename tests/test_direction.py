"""Mekanik motorunun son düzeltmeleri: bağımsız dallar, satırın yönü, kaynak birikimi, savunma türleri ve ortak satır değerlendirmesi (assess).
Çalıştır: python -m unittest tests/test_direction.py"""
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import conditions as rule  # noqa: E402
import linerules  # noqa: E402
import mechrules as rules  # noqa: E402
from tests.test_conditions import READY, Real  # noqa: E402

THREE = 'Cold Damage from Hits Contributes to Flammability and Ignite Magnitudes instead of Chill Magnitude or Freeze Buildup'


class Reading(unittest.TestCase):
    def test_independent_effects_are_split(self):
        self.assertEqual(linerules.sentences('Consumes Freeze on Hit to cause an icy blast Consumes Ignite on Hit to create a burst of embers'),
                         ['Consumes Freeze on Hit to cause an icy blast', 'Consumes Ignite on Hit to create a burst of embers'])
        whole = 'While active, Bleeding enemies you kill have a chance to spawn a Hateful Remnant.'
        self.assertEqual(linerules.sentences(whole), [whole])

    def test_direction_of_a_line(self):
        for line, event, way in (
                ('40% increased Freeze Buildup', 'freeze', 'up'), ('10% reduced Critical Hit Chance', 'crit', 'down'), ('You have no Critical Damage Bonus', 'crit', 'down'),
                ('Hits against you have 20% reduced Critical Damage Bonus', 'crit', 'away'), ('Cannot be Frozen', 'freeze', 'away'), ('Supported Skills cannot Ignite', 'ignite', 'stop'),
                ('Hits no longer cause Bleeding', 'bleed', 'stop'), ('30% reduced Armour, Evasion and Energy Shield', 'energy_shield', 'down'), ('Lose 5% of maximum Mana per Second', 'max_mana', 'away'),
                ('20% reduced Attack Speed and 30% increased Critical Hit Chance', 'crit', 'up'), ('30% increased Cold Damage', 'freeze', '')):
            self.assertEqual(linerules.sway(line, event), way, line)

    def test_replacement_closes_the_old_and_opens_the_new(self):
        turn = linerules.turns(THREE)
        self.assertEqual((turn['by'], turn['got'], set(turn['lost'])), (('Cold',), ['ignite'], {'freeze', 'chill'}))
        self.assertEqual(linerules.turns('Chaos Damage from Hits also Contributes to Freeze Buildup')['lost'], [])
        self.assertIsNone(linerules.turns('Supported Warcries spend 20 Rage to bypass their Cooldown, instead of an Endurance Charge'))
        self.assertEqual(linerules.feeders('freeze', [THREE, 'Lightning Damage from Hits Contributes to Freeze Buildup instead of Shock Chance']), ({'Lightning'}, {'Cold'}))

    def test_life_lines_have_one_kind(self):
        for line, kind in (
                ('When used on yourself, removes 20% of maximum Life to grant a random Monster Modifier', 'sacrifice'), ('+50 to maximum Life', 'maxlife'), ('Regenerate 1% of maximum Life per second', 'regen'),
                ('Leech 5% of Physical Attack Damage as Life', 'leech'), ('Skills Cost Life instead of Mana', 'cost'), ('Life Leech is Converted to Energy Shield Leech', 'convert'), ('Shades have 30% increased maximum Life', ''),
                ('20% of Damage taken Recouped as Life', 'recovery'), ('Enemies lose 5% of their maximum Life', '')):
            self.assertEqual(linerules.shield(line), kind, line)


@unittest.skipUnless(READY, 'data/ yok')
class Branches(Real):
    def test_freeze_branch_works_without_ignite(self):
        ids = self.ids('Ice Nova', 'Concussive Trap')
        self.assertFalse(rule.lacking(self.ix, ids))
        self.assertEqual([r['need'] or r['name'] for r in rule.open_branches(self.ix, ids)], [('ignite',), 'Gas Cloud'])
        self.assertNotIn(self.state('Ice Nova', 'Concussive Trap'), ('missing', 'incompatible'))
        idea = self.ask('idea', id='~'.join(ids), filters={'skill': [ids[0][4:]]})
        must = [m for m in idea['missing'] if not m.get('optional') and m['code'] != 'weapon']
        self.assertFalse(must)
        self.assertEqual({m['name'] for m in idea['missing'] if m['code'] == 'branch'}, {'Ignite', 'Gas Cloud'})
        self.assertNotIn('Ignite', idea['resource']['eats'])
        self.assertIn('Freeze', idea['resource']['eats'])
        self.assertNotIn('Fire', idea['damage']['types'])            # Fire yalnız Ignite dalından gelir
        self.assertIn('Cold', idea['damage']['types'])
        self.assertNotIn('Vestige of Darkness', [r['card']['name'] for r in idea['scaling']])       # Physical'ı Freeze'e katar; Ice Nova Cold vurur

    def test_ignite_branch_works_without_freeze(self):
        ids = self.ids('Fire Trap', 'Concussive Trap')
        self.assertFalse(rule.lacking(self.ix, ids))
        self.assertEqual([r['need'] or r['name'] for r in rule.open_branches(self.ix, ids)], [('freeze',), 'Gas Cloud'])
        self.assertEqual([k for k in ('Fire', 'Cold') if k in self.ask('idea', id='~'.join(ids), filters={'skill': [ids[0][4:]]})['damage']['types']], ['Fire'])

    def test_no_branch_at_all_is_a_gap(self):
        gaps = rule.lacking(self.ix, self.ids('Concussive Trap'))
        self.assertEqual([set(g['events']) for g in gaps], [{'freeze', 'ignite'}])       # tek satır: biri yeter

    def test_alternatives_in_one_sentence_are_not_branches(self):
        for name in ('Raise Zombie', 'Snap'):
            self.assertFalse(rule.branches(self.ix.sources[self.gem(name)]), name)

    def test_list_treats_branches_alike(self):
        got = self.ask('list', ids=list(self.ids('Ice Nova', 'Concussive Trap')))
        self.assertNotIn('Ignite', str([m for m in got['missing']]))


@unittest.skipUnless(READY, 'data/ yok')
class Direction(Real):
    DRAGONS = 'unique:The Three Dragons'

    def test_replacing_item_conflicts_with_cold_freeze(self):
        rows = [w for w in self.ix.check([self.gem('Ice Nova'), self.DRAGONS]) if w['code'] == 'diverted' and w['event'] == 'freeze']
        self.assertEqual([(w['level'], w['kinds'], w['to']) for w in rows], [('block', ['Cold'], ['Ignite'])])

    def test_other_damage_types_are_not_hurt(self):
        self.assertFalse([w for w in self.ix.check([self.gem('Fireball'), self.DRAGONS]) if w['code'] == 'diverted' and w['event'] == 'freeze'])

    def test_never_offered_as_a_freeze_boost(self):
        facts = {(f['rel'], f['event']) for f in self.ix.sources[self.DRAGONS]['facts']}
        self.assertFalse(facts & {('scales', 'freeze'), ('produces', 'freeze'), ('scales', 'chill'), ('scales', 'ignite')})
        idea = self.ask('ideas', filters={'skill': [self.gem('Ice Nova')[4:]]})
        for x in idea['list']:
            self.assertNotIn('The Three Dragons', x['title'])
        ids = self.ids('Ice Nova', 'Concussive Trap')
        grown = self.ask('idea', id='~'.join(ids), filters={'skill': [ids[0][4:]]})['scaling']
        self.assertNotIn('The Three Dragons', [r['card']['name'] for r in grown])

    def test_no_fact_grows_what_its_line_lowers(self):
        bad = re.compile(r'^\(?[\d.()-]+%? (?:reduced|less) (?:Magnitude of )?(?:Critical|Freeze|Shock|Ignite|Poison|Bleed)|\bhave no Critical|instead of [^.]*(?:Freeze|Shock|Ignite)')
        for s in self.ix.sources.values():
            for f in s['facts']:
                if f['rel'] in ('scales', 'produces') and f['conf'] == 'text' and f['event'] in ('crit', 'freeze', 'shock', 'ignite', 'poison', 'bleed'):
                    self.assertNotRegex(f.get('said') or f['line'], bad, s['name'])

    def test_the_replaced_damage_no_longer_freezes(self):
        d = self.e.d
        s = self.ix.sources[self.gem('Ice Nova')]
        worn = d.item({'name': 'The Three Dragons'})
        load = {'main': None, 'off': None, 'main2': None, 'off2': None, 'items': []}
        natural = lambda l: {e['event'] for e in d.damage(s, l, {})['effects'] if e['from'] == 'natural'}
        self.assertIn('freeze', natural(load) | {e['event'] for e in d.damage(s, load, {})['effects']})
        self.assertNotIn('freeze', natural({**load, 'items': [worn]}))


@unittest.skipUnless(READY, 'data/ yok')
class Glory(Real):
    def chain(self):
        ids = (self.gem('Frost Bomb'), 'unique:Twisted Empyrean')
        return self.ask('idea', id='~'.join(ids), filters={'unique': ['Twisted Empyrean']})

    def test_building_up_is_not_triggering(self):
        d = self.chain()
        names = {n['id']: n['name'] for n in d['flow']['nodes']}
        steps = [(names[e['from']], e['rel'], names[e['to']]) for e in d['flow']['edges']]
        for step in (('Frost Bomb', 'produces', 'Chill'), ('Chill', 'fills', 'Glory birikimi'), ('Glory birikimi', 'reaches', 'Maksimum Glory (20)'), ('Maksimum Glory (20)', 'unlocks', 'Starborn Onslaught')):
            self.assertIn(step, steps)
        self.assertIn(('Starborn Onslaught', 'awaits', "Skill'i sen kullanırsın"), steps)
        self.assertNotIn('triggers', [r for _, r, _ in steps])

    def test_resource_need_and_manual_use_are_told(self):
        d = self.chain()
        self.assertTrue(d['opens'])
        self.assertEqual(d['resource']['needs'], [{'name': '20 Glory', 'by': 'Starborn Onslaught'}])
        self.assertIn('kendiliğinden tetiklenmez', d['logic'])
        self.assertEqual(d['damage']['by'], 'Starborn Onslaught')

    def test_glory_lines_never_trigger(self):
        for s in self.ix.sources.values():
            for f in s['facts']:
                if f['rel'] == 'triggers_on':
                    self.assertFalse(rules.FILLS.search(f.get('said') or ''), (s['name'], f['line']))

    def test_spending_rule_is_the_games_own(self):
        self.assertIn('must be spent', self.e.terms['Glory'])
        self.assertIn('Different Skills gain and lose their own Glory separately', self.e.terms['Glory'])

    def test_one_skill_never_fills_another(self):
        a, b = self.ids('Shock and Awe', 'Rain of Steel')
        self.assertIsNone(self.ix.link(a, b, event='glory'))
        self.assertTrue([g for g in rule.lacking(self.ix, (a, b)) if 'glory' in g['events'] and g['by'] == 'Rain of Steel'])
        self.assertTrue(self.ix.link("unique:Daresso's Defiance", b, event='glory'))
        self.assertFalse(rule.lacking(self.ix, ("unique:Daresso's Defiance", b)))

    def test_a_real_trigger_stays_a_trigger(self):
        self.assertTrue([s for s in self.ix.sources.values() if s['kind'] == 'skill' and any(f['rel'] == 'triggers_on' for f in s['facts'])])


@unittest.skipUnless(READY, 'data/ yok')
class Defence(Real):
    def test_removed_life_is_a_price(self):
        sid = next(i for i, s in self.ix.sources.items() if s['name'] == 'As the Whispers Demand')
        self.assertNotIn('life', [k for k, _ in self.e.walls.get(sid, ())])
        rows = self.ask('inspect', id=sid)['guard']
        self.assertEqual([(r['kind'], r['cost']) for r in rows], [('sacrifice', True)])

    def test_one_ailment_only(self):
        said = self.e.useful('ailment', 'Cannot be Poisoned', 'en')
        self.assertIn('Poison', said)
        for word in ('Freeze', 'Shock', 'Ignite', 'Chill'):
            self.assertNotIn(word, said)
        self.assertIn('Freeze', self.e.useful('ailment', '+50 to Ailment Threshold', 'en'))

    def test_life_walls_really_help_life(self):
        for sid, rows in self.e.walls.items():
            for key, line in rows:
                if key == 'life':
                    self.assertIn(linerules.shield(line), ('maxlife', 'regen', 'leech', 'recovery'), (sid, line))


@unittest.skipUnless(READY, 'data/ yok')
class Assess(Real):
    """Gear Advisor'ın dayanacağı ortak cevap: ekranı yok, yalnız motor."""
    def one(self, name, line, slot='', **more):
        return self.e.assess(line, self.ix.sources[self.gem(name)], slot=slot, lang='en', **more)

    def test_direct_indirect_and_none(self):
        self.assertEqual(self.one('Ice Nova', '30% increased Cold Damage')['helps'], 'direct')
        self.assertEqual(self.one('Ice Nova', '30% increased Fire Damage')['helps'], 'no')
        self.assertEqual(self.one('Ice Nova', '40% increased Freeze Buildup')['helps'], 'indirect')
        self.assertEqual(self.one('Fireball', '40% increased Freeze Buildup')['helps'], 'no')
        self.assertEqual(self.one('Ice Nova', 'Adds 5 to 9 Fire Damage to Attacks')['helps'], 'no')
        self.assertEqual(self.one('Ice Nova', 'Blorbs the frab')['helps'], 'unknown')

    def test_condition_that_the_build_lacks(self):
        got = self.one('Ice Nova', '25% increased Damage with Hits against Ignited Enemies')
        self.assertEqual((got['helps'], got['needs']), ('waits', ['Ignited']))

    def test_conflict_and_conversion(self):
        got = self.one('Ice Nova', THREE)
        self.assertEqual(got['helps'], 'no')
        self.assertIn(('freeze', 'diverts', True), [(c['key'], c['how'], c['sure']) for c in got['conflicts']])
        got = self.one('Ice Nova', '100% of Cold Damage Converted to Fire Damage')
        self.assertEqual((got['damage']['before'], got['damage']['after']), (['Cold'], ['Fire']))
        self.assertIn('freeze', [c['key'] for c in got['conflicts']])

    def test_defence_and_price(self):
        self.assertEqual([d['kind'] for d in self.one('Ice Nova', '+50 to maximum Life')['defence']], ['maxlife'])
        lost = self.one('Ice Nova', 'Lose 3% of maximum Life per second')
        self.assertEqual((lost['defence'], lost['toll']), ([], True))
        self.assertEqual(self.one('Ice Nova', 'You have no Critical Damage Bonus')['helps'], 'no')

    def test_can_the_item_have_it(self):
        self.assertEqual(self.one('Ice Nova', '+50 to maximum Life', 'helmet')['appears']['state'], 'yes')
        self.assertEqual(self.one('Ice Nova', THREE, 'helmet')['appears'], {'state': 'no', 'level': None, 'on': [], 'uniques': ['The Three Dragons']})
        self.assertEqual(self.one('Ice Nova', '+50 to maximum Life', 'nowhere')['appears']['state'], 'unknown')


@unittest.skipUnless(READY, 'data/ yok')
class SameAnswer(Real):
    def test_idea_graph_inspector_and_compare_agree(self):
        a, b = self.ids('Ice Nova', 'Concussive Trap')
        idea = self.ask('idea', id=f'{a}~{b}', filters={'skill': [a[4:]]})
        self.assertEqual(idea['state'], self.ask('compare', ids=[a, b])['bond'][0]['state'])
        self.assertEqual([r['name'] for r in self.ask('inspect', id=b)['branches']], ['Freeze', 'Ignite', 'Gas Cloud'])
        dragons = 'unique:The Three Dragons'
        self.assertIn('diverted', [w['code'] for w in self.ask('compare', ids=[a, dragons])['warnings']])
        self.assertIn('Freeze', [r['name'] for r in self.ask('inspect', id=dragons)['stops']])
        self.assertNotIn('Freeze', [r['name'] for r in self.ask('inspect', id=dragons)['makes'] if r['rel'] != 'converts'])


if __name__ == '__main__':
    unittest.main()
