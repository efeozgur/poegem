"""Build keşfi (mechanics.py, discovery.py, gearrules.py, playloop.py): istekteki senaryolar. data/ gerekmez; satırlar oyun metninden alındı.
RealDataTest yalnız data/ varsa çalışır."""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import discovery  # noqa: E402
import mechanics  # noqa: E402
import mechrules  # noqa: E402
import synergy  # noqa: E402


def gem(name, kind='Attack', tags=(), text='', lines=(), support=False, tier=1, weapon=None, supports=(), **info):
    return {'id': name, 'name': name, 'type': kind, 'support': support, 'tags': list(tags), 'tier': tier, 'weapon': weapon, 'supports': list(supports),
            'req': {}, 'effects': [{'description': text, 'info': {'1': info}, 'sets': [{'label': name, 'lines': {'1': list(lines)}}]}]}


MACE = 'One Hand Mace, Two Hand Mace'
GEMS = [
    gem('Permafrost Bolts', tags=['Attack', 'Projectile', 'Cold'], text='Fire bolts with high Freeze Buildup.', weapon='Crossbow'),
    gem('Fragmentation Rounds', tags=['Attack', 'Projectile'], text='Fragments Consume Freeze on enemies, causing an explosion.', weapon='Crossbow'),
    gem('Shadow Illusion', kind='Buff', tags=['Buff', 'Persistent'], tier=0,
        text='While active, creates a Shade whenever you dodge roll. A similar explosion is also Triggered if you are Hit while Sprinting.'),
    gem('Cast on Critical', kind='Buff', tags=['Meta', 'Persistent', 'Trigger'], spiritReservationFlat=100,
        text='While active, gains Energy when you Critically Hit enemies and triggers socketed Spells.'),
    gem('No Crits', kind='Support', support=True, lines=['Supported Skills cannot deal Critical Hits']),
    gem('Fire Boost', kind='Support', support=True, lines=['Supported Skills deal 30% more Fire Damage']),
    gem('Cold Boost', kind='Support', support=True, lines=['Supported Skills deal 30% more Cold Damage']),
    gem('Big Aura', kind='Buff', tags=['Persistent'], spiritReservationFlat=60, text='Gain Rage when you Hit.'),
    gem('Retort', kind='Buff', lines=['When you are Hit, you take 10 Physical Hit'], cooldown=2, text='This skill is Triggered when you are Hit.'),
    gem('Riposte', kind='Buff', lines=['When you are Hit, you take 5 Physical Hit'], text='Triggered when you are Hit.'),
    gem('Vengeance', kind='Buff', text='Triggered when you are Hit by an Enemy.'),
    gem('Molten Blast', tags=['Attack', 'Projectile', 'Fire'], weapon=MACE, lines=['Converts 60% of Physical damage to Fire damage'], supports=['No Crits', 'Fire Boost', 'Cold Boost']),
    gem('Boneshatter', tags=['Melee', 'Payoff'], weapon=MACE, text='Consumes Heavy Stun buildup.'),
    gem('Starborn Onslaught', tags=['Attack', 'Cold'], tier=0, weapon=MACE, text='Build up Glory by Freezing or Chilling enemies.', lines=['Requires 20 Glory to use', 'Converts 70% of Physical damage to Cold damage']),
    gem('Ice Nova', kind='Spell', tags=['Spell', 'Cold', 'AoE'], text='A wave of ice with high Freeze Buildup.', lines=['Deals 10 to 20 Cold Damage']),
    gem('Ice Trap', tags=['Attack', 'Trap', 'Cold'], text='Throw a Trap with very high potential to Freeze targets.', cooldown=6),
    gem('Loose Strike', tags=['Attack'], text='A strike with high Freeze Buildup.', lines=['Converts 100% of Physical damage to Cold damage']),
    gem('Quake', tags=['Attack', 'AoE', 'Slam'], weapon=MACE, text='Slam the ground, causing an explosion with a radius of 5 metres.', supports=['Rage Eater', 'More Shots']),
    gem('Two Parts', tags=['Attack', 'Projectile'], weapon=MACE, supports=['More Shots', 'Rage Eater', 'Cold Boost']),
    gem('Rage Eater', kind='Support', support=True, lines=['Supported Skills Consume Rage to deal 40% more Damage']),
    gem('More Shots', kind='Support', support=True, lines=['Supported Skills fire 2 additional Projectiles', 'Supported Skills deal 30% less Damage']),
    gem('Corpse Burst', kind='Support', support=True, lines=['Enemies you kill have a 20% chance to explode, dealing a tenth of their maximum Life as Physical Damage']),
    gem('Elemental Weakness', kind='Spell', tags=['Curse'], text='Curse all targets in an area, lowering their Elemental Resistances.'),
    gem('War Banner', kind='Buff', tags=['Buff'], text='Grants more Attack Damage.'),
    gem('Shield Charge', tags=['Travel'], weapon='Any Shield'),
]
TREE = {
    'classes': [{'name': 'Huntress', 'start': '90', 'asc': [{'id': 'Huntress3', 'name': 'Ritualist'}]},
                {'name': 'Witch', 'start': '91', 'asc': [{'id': 'Witch1', 'name': 'Infernalist'}]}],
    'nodes': {
        '1': {'n': 'Devotion to the King', 't': 'notable', 'a': 'Huntress3', 's': ["Grants Skill: Queen's Procession"],
              'skill': {'n': "Queen's Procession", 's': [
                  'While active, Sprinting turns you into a locust swarm which deals Impaling Attack damage. You take damage and gain Heavy Stun buildup if this Hits any targets.',
                  "If Swarm Hits any targets, you take 12 to 19 Physical Damage and gain 1 Swarm's Advance"]}},
        '2': {'n': "Giant's Blood", 't': 'keystone', 's': ['You can wield Two-Handed Axes, Maces and Swords in one hand', 'Triple Attribute requirements of Martial Weapons']},
        '3': {'n': 'Hidden Notable', 't': 'notable', 'a': 'Witch1', 's': ['Gain Rage on Hit'], 'req': {'nodes': ['9'], 'a': 'Witch1'}},
        '4': {'n': 'Cold Heart', 't': 'notable', 's': ['20% increased Cold Damage', '30% increased Critical Hit Chance']},
        '9': {'n': 'Gate Notable', 't': 'small', 's': []},
        '90': {'n': '', 't': 'classStart', 's': []}, '91': {'n': '', 't': 'classStart', 's': []},
    },
    'edges': [['90', '9'], ['9', '4']],
}
GLOOM = ['Grants Skill: Level (1-20) Shadow Illusion', 'Evasion Rating is doubled while Sprinting', 'Enemies in your Presence are Blinded',
         'You have a Smoke Cloud around you while stationary']
EMPYREAN = ['Grants Skill: Level (1-20) Starborn Onslaught', '(80-100)% increased Physical Damage', 'Adds (150-200) to (350-400) Cold Damage', '+(300-400) to maximum Mana',
            '+(4-6)% to Critical Hit Chance', '(10-20)% of Damage is taken from Mana before Life',
            'Attacks with this Weapon have Added Cold Damage equal to (6-8)% to (10-12)% of maximum Mana', 'Convert 100% of Fire Damage with Mace Skills to Cold Damage']
UNIQUES = [
    {'name': 'Gloomform', 'base': 'Waxed Jacket', 'slot': 'body', 'lines': GLOOM},
    {'name': 'Treefingers', 'base': 'Riveted Mitts', 'slot': 'gloves', 'lines': ['Ignore Strength Requirements of main hand Weapon', "Giant's Blood"]},
    {'name': 'Twisted Empyrean', 'base': 'Aberrant Sledge', 'slot': 'weapon', 'lines': EMPYREAN},
    {'name': 'Sacred Flame', 'base': 'Shrine Sceptre', 'slot': 'weapon', 'lines': ['50% reduced Spirit', 'Gain (40-60)% of Damage as Extra Fire Damage']},
    {'name': 'Other Jacket', 'base': 'Waxed Jacket', 'slot': 'body', 'lines': ['+(10-20) to Spirit']},
    {'name': 'Wildwood', 'base': 'Amulet', 'slot': 'amulet', 'lines': ['Elemental Damage also Contributes to Bleeding']},
]
ART = {'classes': {'Aberrant Sledge': 'Two Hand Mace', 'Shrine Sceptre': 'Sceptre', 'Slam Mace': 'Two Hand Mace', 'Bolt Bow': 'Crossbow'}}
BASES = [{'name': 'Slam Mace', 'type': 'Two Hand Mace', 'slot': 'weapon', 'values': {'PhysicalMin': 80, 'PhysicalMax': 120}, 'req': {'level': 60, 'str': 100}, 'lines': []},
         {'name': 'Bolt Bow', 'type': 'Crossbow', 'slot': 'weapon', 'values': {'PhysicalMin': 10, 'PhysicalMax': 30}, 'req': {}, 'lines': []}]
TWO = next(g for g in GEMS if g['name'] == 'Two Parts')
TWO['recommended'] = ['More Shots', 'Rage Eater', 'Cold Boost']
TWO['effects'][0]['sets'] = [{'label': 'Shot', 'lines': {'1': ['Fires 3 Projectiles']}}, {'label': 'Shards', 'lines': {'1': ['Number of Projectiles cannot be modified', 'Converts 50% of Physical damage to Fire damage']}}]
GEM_IDS = {g['id']: g for g in GEMS}


def build():
    gems = {g['id']: dict(g) for g in GEMS}
    synergy.attach(gems)
    return mechanics.Index(gems, UNIQUES, TREE, '1.0.1', str.lower, kinds=discovery.kinds(ART['classes'], BASES)), gems


def facts(index, sid):
    return {(f['rel'], f['event']) for f in index.sources[sid]['facts']}


def ideas(index, sid):
    return [(i['ids'], i['link']['event']) for i in index.explore_source(sid)['ideas']]


class MechanicsTest(unittest.TestCase):
    def setUp(self):
        self.ix, _ = build()

    def codes(self, ids, **me):
        return {(row['level'], row['code']) for row in self.ix.check(ids, me)}

    def test_conditions_stay_with_their_own_effect(self):
        idea = next(i for i in self.ix.explore_source('node:1')['ideas'] if i['ids'] == ['node:1', 'unique:Gloomform'])
        self.assertEqual([['sprinting']], [c['any'] for c in idea['link']['when']])      # 'stationary' ve 'presence' başka satırların şartı
        self.assertEqual(['sprinting'], next(e['any'] for e in self.ix.conditions('Evasion Rating is doubled while Sprinting')))
        self.assertEqual([['moving', 'sprinting']], [c['any'] for c in self.ix.conditions('Gain Rage while moving or sprinting')])
        self.assertTrue(self.ix.conditions('Gain Rage while not moving')[0]['not'])

    def test_sprint_and_stationary_contradict(self):
        sprint, still, moving = ([{'any': [e], 'not': False}] for e in ('sprinting', 'stationary', 'moving'))
        self.assertTrue(mechanics.clash(sprint, still))
        self.assertIsNone(mechanics.clash(sprint, moving))
        self.assertTrue(mechanics.clash(sprint, [{'any': ['moving'], 'not': True}]))
        self.assertIsNone(mechanics.clash([{'any': ['sprinting', 'stationary'], 'not': False}], still))   # VEYA

    def test_self_damage_is_not_enemy_hit(self):
        self.assertIn(('produces', 'self_damage'), facts(self.ix, 'node:1'))
        self.assertNotIn(('produces', 'self_hit'), facts(self.ix, 'node:1'))
        self.assertNotIn(('produces', 'stun'), facts(self.ix, 'node:1'))                 # Stun kendi üstüne biner
        self.assertIsNone(self.ix.link('node:1', 'gem:Vengeance'))
        self.assertIn(('block', 'self_not_enemy'), self.codes(['node:1', 'gem:Vengeance']))
        self.assertEqual('verify', self.ix.link('node:1', 'unique:Gloomform')['conf'])   # hasar almak Hit almak demek değil: doğrulanmalı
        self.assertIn(('uncertain', 'damage_not_hit'), self.codes(['node:1', 'unique:Gloomform']))

    def test_granted_skill_is_not_a_second_idea(self):
        self.assertIn(('triggers_on', 'hit_taken'), facts(self.ix, 'unique:Gloomform'))
        self.assertFalse([ids for ids, _ in ideas(self.ix, 'node:1') if 'gem:Shadow Illusion' in ids])
        for row in self.ix.explore_event('dodge')['ideas']:
            self.assertNotIn('gem:Shadow Illusion', row['ids'])

    def test_freeze_producer_and_consumer(self):
        self.assertIn((['gem:Permafrost Bolts', 'gem:Fragmentation Rounds'], 'freeze'), ideas(self.ix, 'gem:Permafrost Bolts'))
        flow = self.ix.idea(self.ix.explore_source('gem:Permafrost Bolts')['ideas'][0], 'en')['flow']
        self.assertEqual(['Permafrost Bolts', 'Freeze', 'Fragmentation Rounds'], [s['text'] for s in flow[:3]])
        self.assertEqual(['produces', 'consumes'], [s['edge'] for s in flow[1:3]])

    def test_treefingers_giants_blood(self):
        self.assertTrue({('mitigates', 'str_req'), ('enables', 'two_hand_one'), ('restricts', 'str_req')} <= facts(self.ix, 'unique:Treefingers'))
        self.assertIn('unique:Treefingers', self.ix.explore_source('node:2')['helps']['str_req'])

    def test_no_crit_support_blocks_crit_trigger(self):
        self.assertIn(('block', 'prevented'), self.codes(['gem:No Crits', 'gem:Cast on Critical']))

    def test_two_items_in_one_slot(self):
        self.assertIn(('block', 'slot'), self.codes(['unique:Gloomform', 'unique:Other Jacket']))
        self.assertFalse(self.ix.fits('unique:Gloomform', 'unique:Other Jacket'))

    def test_spirit_over_capacity(self):
        ids = ['gem:Cast on Critical', 'gem:Big Aura']
        self.assertIn(('block', 'spirit'), self.codes(ids, spirit=100))
        self.assertNotIn(('block', 'spirit'), self.codes(ids, spirit=200))

    def test_hidden_and_locked_ascendancy(self):
        self.assertEqual(['Gate Notable'], next(r for r in self.ix.check(['node:3']) if r['code'] == 'locked')['needs'])
        self.assertIn(('block', 'ascendancy'), self.codes(['node:1', 'node:3']))
        self.assertIn(('conditional', 'hidden'), self.codes(['node:1']))
        self.assertNotIn(('conditional', 'hidden'), self.codes(['node:1'], unlocked=['Devotion to the King']))
        self.assertIn(('block', 'unreachable'), self.codes(['node:1'], asc='Witch1'))

    def test_loop_is_a_risk_not_infinite_damage(self):
        row = next(r for r in self.ix.check(['gem:Retort', 'gem:Riposte']) if r['code'] == 'loop')
        self.assertEqual(('risk', 2), (row['level'], row['cooldown']))

    def test_old_version_is_not_offered(self):
        self.ix.sources['unique:Gloomform']['version'] = '0.9'
        self.assertFalse([ids for ids, _ in ideas(self.ix, 'node:1') if 'unique:Gloomform' in ids])

    def test_search_reports_unknown_words(self):
        result = self.ix.search('freeze zzzqx')
        self.assertEqual((['freeze'], ['zzzqx']), (result['events'], result['unknown']))


class DiscoveryTest(unittest.TestCase):
    def setUp(self):
        self.ix, self.gems = build()
        self.d = discovery.Discovery(self.ix, self.gems, {'uniques': UNIQUES, 'bases': BASES}, TREE, art=ART)

    def ask(self, main, style='', skill='', **load):
        return self.d.discover({'lang': 'en', 'loadout': {'main': main, **load}, 'style': style, 'skill': skill and 'gem:' + skill})

    def test_fire_tag_but_cold_damage(self):
        weapon = self.d.item({'name': 'Twisted Empyrean'})
        got = discovery.convert(self.gems['Molten Blast'], weapon, [('Twisted Empyrean', line) for line in EMPYREAN])
        self.assertEqual((['Fire'], ['Fire'], ['Physical', 'Cold']), (got['tags'], got['lost'], got['types']))
        self.assertIn('Freeze', got['ailments'])
        self.assertNotIn('Ignite', got['ailments'])
        plain = discovery.convert(self.gems['Molten Blast'], self.d.item({'base': 'Slam Mace'}), [])
        self.assertEqual({'Physical': 40, 'Fire': 60}, plain['parts'][0]['final'])

    def test_extra_damage_is_not_converted_again(self):
        lines = [('a', 'Convert 100% of Fire Damage with Mace Skills to Cold Damage'), ('b', 'Gain (40-60)% of Damage as Extra Fire Damage')]
        got = discovery.convert(self.gems['Molten Blast'], self.d.item({'base': 'Slam Mace'}), lines)
        self.assertEqual({'Physical': 27, 'Fire': 33, 'Cold': 40}, got['parts'][0]['final'])
        self.assertIn('extra', got['notes'])

    def test_over_100_percent_is_scaled_down(self):
        self.assertEqual({'Fire': 50, 'Cold': 50}, discovery.shares(discovery.shift({'Physical': 10}, [('Physical', 'Fire', 100), ('Physical', 'Cold', 100)])))

    def test_weapon_compatibility(self):
        names = lambda result: {s['name']: (row['key'], s['need']) for row in result['skills'] for s in row['list']}
        mace = names(self.ask({'base': 'Slam Mace'}))
        self.assertNotIn('Permafrost Bolts', mace)                                       # arbalet skill'i topuzda düşer
        self.assertIn('Molten Blast', mace)
        self.assertEqual('curse', mace['Elemental Weakness'][0])                          # silahsız curse ve buff kalır
        self.assertEqual('buff', mace['War Banner'][0])
        self.assertNotIn('Molten Blast', names(self.ask({'base': 'Bolt Bow'})))
        self.assertEqual('Shield', discovery.usable('Any Shield', 'One Hand Mace'))
        self.assertEqual('yes', discovery.usable('Any Shield', 'One Hand Mace', 'Shield'))
        self.assertEqual('no', discovery.usable('Any Melee Martial Weapon', 'Bow'))
        swap = names(self.ask({'base': 'Slam Mace'}, main2={'base': 'Bolt Bow'}))
        self.assertEqual('set2', swap['Permafrost Bolts'][1])

    def test_granted_skill_comes_from_the_weapon(self):
        got = self.ask({'name': 'Twisted Empyrean'})
        self.assertEqual(['Starborn Onslaught'], [s['name'] for row in got['skills'] if row['key'] == 'granted' for s in row['list']])
        self.assertIn({'name': 'Starborn Onslaught', 'by': 'Twisted Empyrean', 'id': 'gem:Starborn Onslaught'}, got['grants'])

    def test_several_directions(self):
        got = {d['key']: d for d in self.ask({'name': 'Twisted Empyrean'})['directions']}
        self.assertLessEqual({'crit', 'freeze', 'resource', 'elebleed'} - set(got), {'elebleed'})
        self.assertEqual(('Cold Critical Hit', 'Mana Stacking'), (got['crit']['name'], got['resource']['name']))
        classes = {m['cls'] for m in self.ask({'name': 'Twisted Empyrean'})['mods']}
        self.assertTrue({'granted', 'damage', 'added', 'resource', 'crit', 'defence', 'convert'} <= classes)

    def test_loadout_interactions(self):
        load = {'off': {'name': 'Sacred Flame'}}
        self.assertTrue([n for n in self.ask({'name': 'Twisted Empyrean'}, **load)['notes'] if n['level'] == 'block'])     # iki elli + yan el
        got = self.ask({'name': 'Twisted Empyrean'}, items=['Treefingers'], **load)['notes']
        self.assertFalse([n for n in got if n['level'] == 'block'])
        text = ' '.join(n['text'] for n in got)
        for part in ("already gives Giant's Blood", 'no attribute requirement is left', 'lowers the Spirit', 'not converted again', 'not a martial weapon'):
            self.assertIn(part, text)
        self.assertNotIn('tripled', text)                                              # Strength kalktı: üç kat uyarısı çelişki olurdu
        two = self.ask({'base': 'Slam Mace'}, items=['Gloomform', 'Other Jacket'])['notes']
        self.assertTrue([n for n in two if n['level'] == 'block' and 'same slot' in n['text']])

    def test_supports_follow_the_real_damage_type(self):
        got = self.ask({'name': 'Twisted Empyrean'}, 'freeze', 'Molten Blast')['supports']
        self.assertIn('Cold Boost', [s['card']['name'] for s in got['good']])
        self.assertIn('Fire Boost', [s['name'] for s in got['bad']])
        self.assertIn('No Crits', [s['name'] for s in self.ask({'name': 'Twisted Empyrean'}, 'crit', 'Molten Blast')['supports']['bad']])

    def test_passive_cost_and_granted_keystone(self):
        char = {'cls': 'Huntress'}
        got = self.d.discover({'lang': 'en', 'loadout': {'main': {'name': 'Twisted Empyrean'}, 'items': ['Treefingers']}, 'char': char, 'style': 'crit', 'skill': 'gem:Molten Blast'})
        nodes = {n['name']: n['cost'] for g in got['passives'] for n in g['nodes']}
        self.assertEqual(2, nodes['Cold Heart'])
        self.assertNotIn("Giant's Blood", nodes)

    def test_wrong_skill_and_bad_input(self):
        self.assertEqual('Permafrost Bolts', self.ask({'base': 'Slam Mace'}, 'freeze', 'Permafrost Bolts')['blocked'])
        self.assertIsNone(self.d.discover({'loadout': {'main': {'name': 'yok'}}}))
        self.assertIsNone(self.d.discover({'loadout': [], 'char': 3}))

    def test_pasted_item_uses_its_own_numbers(self):
        got = self.ask({'name': 'Doom Crusher', 'base': 'Slam Mace', 'type': 'Two Hand Maces', 'lines': ['Qwerty zxcv'], 'damage': {'Physical': 100, 'Cold': 300}}, 'freeze', 'Boneshatter')
        self.assertEqual({'Physical': 25, 'Cold': 75}, got['damage']['parts'][0]['final'])
        self.assertIsNone(self.ask({'base': 'Slam Mace', 'lines': ['Qwerty zxcv']})['mods'][0]['text'])           # tanınmayan satır tahmin edilmez

    # --- Build Discovery Engine v2 ---
    def pick(self, rows, name):
        return next(row for row in rows if row['card']['name'] == name)

    def test_mana_stacking_needs_a_scaling_line(self):
        got = self.ask({'name': 'Twisted Empyrean'})
        mana = next(d for d in got['directions'] if d['key'] == 'resource')
        self.assertEqual(('Mana Stacking', 'direct', 'resource'), (mana['name'], mana['cls'], got['directions'][0]['key']))
        self.assertEqual([EMPYREAN[6]], [w[0] for w in mana['why']])                     # neden: Mana'nın hasara dönmesi, "+maximum Mana" değil
        mods = {m['line'][0]: (m['mech'], m['rank']) for m in got['mods']}
        self.assertEqual(('scale', 0), mods[EMPYREAN[6]])
        self.assertEqual(('resource', 1), mods['+(300-400) to maximum Mana'])
        self.assertEqual({'scale', 'convert', 'granted'}, {m['mech'] for m in got['mods'] if not m['rank']})
        plain = self.ask({'base': 'Slam Mace', 'lines': ['+(300-400) to maximum Mana']})
        self.assertNotIn('resource', [d['key'] for d in plain['directions']])

    def test_shared_tag_is_not_a_reason(self):
        got = self.ask({'base': 'Slam Mace', 'lines': ['20% increased Cold Damage']}, 'freeze')['choices']
        self.assertFalse([c for c in got if c['card']['name'] == 'Boneshatter'])         # Cold vurmuyor, Freeze'e dokunmuyor
        self.assertIsNone(self.ix.link('gem:Quake', 'gem:Molten Blast'))

    def test_conversion_role(self):
        got = self.ask({'name': 'Twisted Empyrean'}, 'resource')['choices']
        roles = lambda name: {x['key'] for x in self.pick(got, name)['roles']}
        self.assertTrue({'weapon', 'convert'} <= roles('Molten Blast'))
        self.assertNotIn('convert', roles('Boneshatter'))                               # Fire hasarı yok: dönüşümden yararlanmaz
        self.assertEqual({'Fire': ['Cold']}, self.pick(got, 'Molten Blast')['damage']['moved'])

    def test_spell_does_not_use_the_weapon(self):
        self.assertNotIn('Ice Nova', [c['card']['name'] for c in self.ask({'name': 'Twisted Empyrean'}, 'resource')['choices']])
        got = self.ask({'name': 'Twisted Empyrean'}, 'freeze')['choices']
        nova = self.pick(got, 'Ice Nova')
        self.assertTrue(nova['spell'])
        self.assertIn('free', [x['key'] for x in nova['roles']])
        self.assertNotIn('weapon', [x['key'] for x in nova['roles']])
        self.assertLess(got.index(self.pick(got, 'Molten Blast')), got.index(nova))

    def test_glory_needs_a_producer(self):
        got = self.ask({'name': 'Twisted Empyrean'}, 'resource', 'Molten Blast')
        loop = got['loop']
        self.assertEqual(['main', 'state', 'state', 'resource', 'burst'], [s['role'] for s in loop['steps']])
        self.assertEqual({'freeze', 'chill'}, {s['event'] for s in loop['steps'] if s['role'] == 'state'})
        self.assertFalse(loop['missing'])
        path = {(e['from'], e['to']): e for e in loop['edges']}
        self.assertEqual('text', path['Maximum Mana', 'Added Cold damage']['conf'])
        self.assertEqual('rule', path['Molten Blast', 'Freeze']['conf'])                 # Cold Hit donmayı biriktirir: çıkarım, açık metin değil
        self.assertIn('Glory', path['Freeze', 'Glory']['line'][0])
        self.assertIn(('Glory', 'Starborn Onslaught'), path)
        for edge in loop['edges']:
            self.assertTrue(edge['why'] and edge['conf'])

    def test_missing_producer_is_not_a_complete_build(self):
        gems = {k: v for k, v in self.gems.items() if k in ('Starborn Onslaught', 'Boneshatter')}
        ix = mechanics.Index(gems, [{**u, 'lines': [EMPYREAN[0]]} if u['name'] == 'Twisted Empyrean' else u for u in UNIQUES], TREE, '1.0.1', str.lower, kinds=discovery.kinds(ART['classes'], BASES))
        d = discovery.Discovery(ix, gems, {'uniques': [{**u, 'lines': [EMPYREAN[0]]} if u['name'] == 'Twisted Empyrean' else u for u in UNIQUES], 'bases': BASES}, TREE, art=ART)
        got = d.discover({'lang': 'en', 'loadout': {'main': {'name': 'Twisted Empyrean'}}, 'style': 'freeze', 'skill': 'gem:Starborn Onslaught'})
        self.assertTrue(got['loop']['missing'])
        self.assertEqual('missing', got['complete']['verdict'])
        self.assertEqual('missing', next(row for row in got['complete']['rows'] if row['key'] == 'main')['state'])

    def test_burst_skill_is_not_a_main_attack(self):
        got = self.ask({'name': 'Twisted Empyrean'}, 'freeze', 'Starborn Onslaught')['loop']
        self.assertTrue(got['suggested'])
        self.assertNotEqual('gem:Starborn Onslaught', got['main'])

    def test_weapon_sets_are_separate(self):
        got = self.ask({'name': 'Twisted Empyrean'}, items=['Treefingers'], off={'name': 'Sacred Flame'}, main2={'base': 'Bolt Bow'}, off2={'type': 'Shield'})
        self.assertEqual([(1, 'Twisted Empyrean', 'Sacred Flame', True), (2, 'Bolt Bow', 'Shield', False)], [(x['set'], x['main'], x['off'], x['ok']) for x in got['sets']])
        self.assertEqual(['Treefingers'], [x['name'] for x in got['worn']['items']])

    def test_requirements_follow_general_rules(self):
        ask = lambda items, char: self.d.discover({'lang': 'en', 'loadout': {'main': {'base': 'Slam Mace'}, 'off': {'type': 'Shield'}, 'items': items}, 'char': char})['sets'][0]
        self.assertFalse(ask([], {'str': 500})['ok'])                                   # iki elli + kalkan
        self.assertEqual((True, 0), (ask(['Treefingers'], {'str': 10})['ok'], ask(['Treefingers'], {'str': 10})['needs'][0]['need']))
        self.assertTrue(self.d.gear.martial(self.d.item({'base': 'Slam Mace'})))
        self.assertFalse(self.d.gear.martial(self.d.item({'name': 'Sacred Flame'})))
        giant = {'name': 'Giant Ring', 'base': 'Ring', 'slot': 'ring', 'lines': ["Giant's Blood"]}
        self.d.uniques['Giant Ring'] = giant                                            # Strength'i kaldırmayan başka bir eşya: üç katı ister
        self.assertEqual((300, False), (ask(['Giant Ring'], {'str': 200})['needs'][0]['need'], ask(['Giant Ring'], {'str': 200})['ok']))

    def test_unverified_chain_has_no_build_name(self):
        idea = next(i for i in self.ix.explore_source('node:1')['ideas'] if i['ids'] == ['node:1', 'unique:Gloomform'])
        got = self.ix.idea(idea, 'tr')
        self.assertEqual(('unverified', 'experimental', 'Deneysel: oyun içinde doğrulama gerekli'), (got['cls'], got['status'], got['title']))
        self.assertEqual('unverified', self.ix.satisfies('node:1', 'unique:Gloomform', 'hit_taken')['answer'])
        self.assertIn('verify', [n['proof']['conf'] for n in got['flow'] if n.get('proof')])   # en zayıf halka grafikte de görünür

    def test_explosion_kinds(self):
        self.assertEqual('explosion', mechrules.blast('Slam the ground, causing an explosion with a radius of 5 metres.'))
        self.assertEqual('kill_explosion', mechrules.blast('Enemies you kill have a 20% chance to explode, dealing a tenth of their maximum Life as Physical Damage'))
        kinds = lambda sid: {b['kind'] for b in self.ix.blasts(sid, 'en')}
        self.assertEqual({'explosion'}, kinds('gem:Quake'))
        burst = self.ix.blasts('gem:Corpse Burst', 'en')[0]
        self.assertEqual(('kill_explosion', 'verify', False), (burst['kind'], burst['repeat'], burst['boss']))
        self.assertNotIn('gem:Quake', [row['id'] for g in self.ix.blast_groups('en') for row in g['list']])

    def test_supports_need_their_condition_and_part(self):
        got = self.ask({'base': 'Slam Mace'}, 'heavy', 'Two Parts')['supports']
        self.assertIn('Rage Eater', [row['name'] for row in got['bad']])                 # Rage üreten yok
        shots = self.pick(got['good'], 'More Shots')
        self.assertEqual(['Shot'], shots['parts'])                                       # "cannot be modified" diyen parçaya işlemez
        self.assertTrue(shots['risks'])
        self.assertIn('Cold Boost', [row['name'] for row in got['bad']])

    def test_ailments_need_a_source(self):
        got = discovery.convert(self.gems['Boneshatter'], self.d.item({'base': 'Slam Mace'}), [])
        self.assertNotIn('Bleeding', got['ailments'])                                    # Physical vuruş tek başına kanatmaz
        bleed = discovery.convert(self.gems['Boneshatter'], self.d.item({'base': 'Slam Mace'}), [('x', '20% chance to inflict Bleeding on Hit')])
        self.assertIn('Bleeding', bleed['ailments'])

    def test_trap_skills_need_a_trap(self):
        self.assertNotIn('Ice Trap', [c['card']['name'] for c in self.ask({'name': 'Twisted Empyrean'}, 'freeze')['choices']])
        self.assertEqual('Trap', self.ix.sources['gem:Ice Trap']['weapon'])

    def test_carried_lines_are_named(self):
        got = self.ask({'name': 'Twisted Empyrean'}, 'freeze')['choices']
        states = lambda name: [(c['line'][0], c['state']) for c in self.pick(got, name)['carries']]
        self.assertEqual([(EMPYREAN[6], 'yes'), (EMPYREAN[7], 'yes')], states('Molten Blast'))
        self.assertEqual([(EMPYREAN[6], 'no'), (EMPYREAN[7], 'no')], states('Ice Nova'))
        loose = self.ask({'name': 'Twisted Empyrean'}, 'freeze', 'Loose Strike')               # silah şartı yazmayan Attack: "bu silahla" sayılır mı bilinmiyor
        self.assertEqual(['verify', 'no'], [c['state'] for c in loose['carries']])

    def test_cold_damage_is_not_reliable_freeze(self):
        steps = {s['event']: s for s in self.ask({'name': 'Twisted Empyrean'}, 'freeze', 'Molten Blast')['loop']['steps'] if s['role'] == 'state'}
        self.assertFalse(steps['freeze']['sure'])
        got = self.ask({'name': 'Twisted Empyrean'}, 'freeze', 'Molten Blast')
        self.assertNotIn('ok', [a['state'] for a in got['loop']['answers'] if 'Glory fill' in a['q'] or 'until' in a['q']])
        self.assertEqual('conditional', next(r for r in got['complete']['rows'] if r['key'] == 'feed')['state'])
        strong = self.d.loop.makes(self.ix.sources['gem:Ice Nova'], 'freeze', self.d.read({'loadout': {'main': {'name': 'Twisted Empyrean'}}})[0], {}, 'en')
        self.assertTrue(strong['sure'])

    def test_chain_tiers(self):
        tiers = {(g['kind'], g['tier']) for g in self.ix.blast_groups('en')}
        self.assertIn(('kill_explosion', 'maybe'), tiers)
        self.assertNotIn('direct', {t for _, t in tiers})                                   # test verisinde açıkça zincirleyen metin yok

    def test_two_attribute_mace_keeps_the_rest(self):
        self.d.bases['Odd Mace'] = {'name': 'Odd Mace', 'type': 'Two Hand Mace', 'slot': 'weapon', 'values': {}, 'req': {'str': 100, 'dex': 40}, 'lines': []}
        self.d.kinds['Odd Mace'] = 'Two Hand Mace'
        got = self.ask({'base': 'Odd Mace'}, items=['Treefingers'])
        self.assertEqual({'Strength': 0, 'Dexterity': 120}, {r['attr']: r['need'] for r in got['sets'][0]['needs']})
        self.assertIn('tripled', ' '.join(n['text'] for n in got['notes']))

    def test_live_search(self):
        groups = lambda text, lang='tr': {g['key']: [x['name'] for x in g['list']] for g in self.ix.live(text, lang)['groups']}
        self.assertIn('Freeze', groups('donma')['mechanic'])
        self.assertEqual(groups('freeze')['mechanic'], groups('donma')['mechanic'])
        self.assertIn('Treefingers', groups('treef')['unique'])
        self.assertIn('mechanic', groups('hit'))
        self.assertEqual(0, self.ix.live('zzqx', 'tr')['total'])


DATA = Path(__file__).resolve().parents[1] / 'data'


@unittest.skipUnless((DATA / 'keywords.json').exists(), 'data/ yok')
class RealDataTest(unittest.TestCase):
    def test_rule_texts_match_the_game_terms(self):
        """Kural tablosundaki terim iddiaları oyunun kendi açıklamasında duruyor mu (yamada değişirse burada yakalanır)."""
        words = json.loads((DATA / 'keywords.json').read_text(encoding='utf-8'))
        for key, (term, phrase, _, _) in mechrules.TERMS.items():
            texts = [w['text'] for w in words if term in (w['term'], *(w.get('names') or []))]
            self.assertTrue(any(phrase in text for text in texts), (key, term, phrase))


if __name__ == '__main__':
    unittest.main()
