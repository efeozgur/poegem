"""Build Çözümleyici motoru: gerçek oyun verisiyle. Çalıştırma: python -m unittest tests/test_decoder.py"""
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import fitrules  # noqa: E402
import linerules  # noqa: E402
import playloop  # noqa: E402
import server  # noqa: E402

DECODER = server.DECODER


def gem(name):
    return next(g['id'] for g in server.gems.values() if g['name'] == name)


def skill(name, *supports, role=''):
    return {'gem': gem(name), 'role': role, 'supports': [gem(s) for s in supports]}


def run(lang='tr', **request):
    return DECODER.analyse({'lang': lang, **request})


def names(rows):
    return {r['name'] for r in rows}


EMPYREAN = {'loadout': {'main': {'name': 'Twisted Empyrean'}, 'off': {'name': 'Sacred Flame'}, 'items': [{'name': 'Treefingers', 'slot': 'gloves'}]},
            'char': {'level': 70, 'cls': 'Huntress', 'asc': 'Ritualist', 'str': 60, 'dex': 200, 'int': 150}, 'skills': [skill('Molten Blast', role='main')]}
SCEPTRE = {'base': 'Rattling Sceptre', 'lines': ['+5 to Level of all Minion Skills', 'Allies in your Presence deal 107% increased Damage']}


class ManaCold(unittest.TestCase):
    """Mana biriktiren Cold saldırı + Treefingers zinciri."""
    @classmethod
    def setUpClass(cls):
        cls.out = run(**EMPYREAN)
        bare = json.loads(json.dumps(EMPYREAN))
        bare['loadout']['items'] = []
        cls.diff = DECODER.whatif({'before': EMPYREAN, 'after': bare, 'lang': 'tr'})
        cls.other = DECODER.alternatives({'build': EMPYREAN, 'slot': 'gloves', 'lang': 'tr'})

    def item(self, name):
        return next(i for i in self.out['items'] if i['name'] == name)

    def test_mana_is_the_scaling(self):
        self.assertTrue(any('Mana' in v['text'] for d in self.out['dna'] for v in d['values']))
        self.assertIn('scaling', self.item('Twisted Empyrean')['classes'])

    def test_treefingers_is_a_build_enabler_by_measurement(self):
        row = self.item('Treefingers')
        self.assertEqual(row['classes'][0], 'enabler')
        self.assertEqual(row['fell'], 'Sacred Flame')

    def test_removal_cascades(self):
        self.assertEqual(self.diff['fell'], 'Sacred Flame')
        lost = json.dumps(self.diff['lost'] + self.diff['broken'], ensure_ascii=False)
        self.assertIn("Giant's Blood", lost)
        self.assertGreaterEqual(len(self.diff['steps']), 2)

    def test_same_build_has_no_difference(self):
        same = DECODER.whatif({'before': EMPYREAN, 'after': EMPYREAN, 'lang': 'tr'})
        self.assertFalse(same['lost'] or same['broken'] or same['gained'] or same['conflicts'])

    def test_no_full_alternative_is_said(self):
        self.assertFalse(self.other['full'])
        self.assertIn("Giant's Blood", json.dumps(self.other['tree'], ensure_ascii=False))

    def test_no_dps_or_score(self):
        text = json.dumps([self.out, self.diff, self.other], ensure_ascii=False)
        self.assertNotRegex(text, r'"(?:score|dps|ehp|price)"')


class Minion(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.request = {'loadout': {'main': SCEPTRE, 'items': [{'base': '', 'name': 'Boots', 'slot': 'boots', 'lines': ['+37 to maximum Life']}]}, 'char': {'level': 90, 'cls': 'Witch', 'asc': ''},
                       'skills': [skill('Vulnerability', role='main'), skill('Raging Spirits', 'Rapid Attacks II'), skill('Demon Magus', 'Magnified Area II', 'Minion Mastery'), skill('Ice Nova')], 'shared': [[gem('Demon Magus'), gem('Ice Nova')]]}
        cls.out = run(**cls.request)

    def test_main_is_a_minion_and_marked_as_assumed(self):
        self.assertIn('Minion', server.gems[self.out['main'][4:]]['tags'] + [server.gems[self.out['main'][4:]]['name']])
        main = next(d for d in self.out['dna'] if d['key'] == 'main')
        self.assertEqual(main['values'][0]['conf'], 'conditional')
        self.assertNotIn('hasar vermiyor', json.dumps(self.out['checks'], ensure_ascii=False))

    def test_shared_group_supports_reach_the_skill_that_takes_them(self):
        nova = next(s for s in self.out['skills'] if s['gemId'] == gem('Ice Nova'))
        self.assertIn('Magnified Area II', names(nova['supports']))
        self.assertNotIn('Minion Mastery', names(nova['supports']))
        self.assertIn('Demon Magus → Ice Nova', names(self.out['mechanics']))

    def test_minion_level_line_scales(self):
        row = next(i for i in self.out['items'] if i['key'] == 'main')
        self.assertEqual(row['classes'][0], 'scaling')
        self.assertEqual({l['aim'] for l in row['lines']}, {'minion'})

    def test_same_line_is_idle_without_minions(self):
        out = run(loadout={'main': SCEPTRE}, skills=[skill('Arc', role='main')], char={'level': 90, 'cls': 'Witch'})
        line = next(l for i in out['items'] for l in i['lines'] if 'Minion' in l['line'][0])
        self.assertEqual(line['state'], 'idle')


class Others(unittest.TestCase):
    def test_poison_build(self):
        out = run(loadout={'main': {'base': 'Dualstring Bow', 'lines': ['25% chance to Poison on Hit', '40% increased Magnitude of Poison you inflict']}}, char={'level': 80, 'cls': 'Ranger'}, skills=[skill('Poisonburst Arrow', role='main')])
        self.assertIn('Poison', json.dumps(out['dna'], ensure_ascii=False))
        self.assertTrue(any(m['name'].startswith('Poison') for m in out['mechanics']))

    def test_trigger_build(self):
        out = run(loadout={'main': {'base': 'Withered Wand', 'lines': []}}, char={'level': 80, 'cls': 'Sorceress'}, skills=[skill('Cast on Freeze'), skill('Comet'), skill('Ice Nova', role='main')], shared=[[gem('Cast on Freeze'), gem('Comet')]]) if 'Cast on Freeze' in {g['name'] for g in server.gems.values()} else \
            run(loadout={'main': {'base': 'Withered Wand', 'lines': []}}, char={'level': 80, 'cls': 'Sorceress'}, skills=[skill('Cast on Elemental Ailment'), skill('Comet'), skill('Ice Nova', role='main')], shared=[[gem('Cast on Elemental Ailment'), gem('Comet')]])
        self.assertTrue(any(m['kind'] == 'trigger' and 'Comet' in m['name'] for m in out['mechanics']))
        self.assertTrue(any('Comet' in v['text'] for d in out['dna'] if d['key'] == 'trigger' for v in d['values']))

    def test_walking_simulator(self):
        """Hiç basmadan çalışan skill ana saldırı sayılmaz; oynanış yine de anlatılır."""
        out = run(loadout={'main': SCEPTRE}, char={'level': 80, 'cls': 'Monk'}, skills=[skill('Herald of Ash'), skill('Herald of Thunder')])
        self.assertTrue(out['dna'])
        self.assertNotIn('Herald', out['main'] or '')

    def test_config_is_judged_by_source(self):
        out = run(**EMPYREAN, config={'conditionEnemyShocked': True, 'conditionLowLife': True, 'conditionFullLife': True, 'conditionEnemyIgnited': True, 'abc<script>': True})
        state = {c['key']: c['state'] for c in out['config']}
        self.assertEqual(state['conditionEnemyShocked'], 'none')
        self.assertEqual(state['conditionLowLife'], 'conflict')
        self.assertIn(state['conditionEnemyIgnited'], ('supported', 'conditional'))
        self.assertEqual(state['abc<script>'], 'unverified')

    def test_unknown_line_is_reported_not_hidden(self):
        request = json.loads(json.dumps(EMPYREAN))
        request['loadout']['items'].append({'name': 'Odd', 'slot': 'ring', 'lines': ['Zorblax the quux by 12']})
        row = next(l for i in run(**request)['items'] for l in i['lines'] if 'quux' in l['line'][0])
        self.assertEqual(row['state'], 'unread')
        request['loadout']['items'].append({'name': 'Legacy Thing', 'slot': '', 'lines': []})
        self.assertEqual(run(**request)['dropped'], ['Legacy Thing'])

    def test_junk_request(self):
        for bad in ({}, {'loadout': 5}, {'skills': 'x'}, {'extras': [1, None], 'config': [], 'custom': 3}, {'shared': [1, [None]], 'skills': [None, {'gem': []}]}):
            with self.subTest(bad=bad):
                self.assertIsInstance(run(**bad), dict)

    def test_english_has_no_turkish(self):
        text = json.dumps(run('en', **EMPYREAN, config={'conditionEnemyShocked': True}), ensure_ascii=False)
        self.assertNotRegex(text, '[ğşıİ]')


def node(name):
    return next(i for i, n in server.DECODER.d.tree['nodes'].items() if n.get('n') == name)


INFERNAL = {'loadout': {'main': {**SCEPTRE, 'name': 'Test Sceptre'}, 'items': [{'name': 'Test Robe', 'slot': 'body', 'lines': ['+34 to maximum Life', '+21% to Cold Resistance', 'Minions have 25% increased maximum Life']}]},
            'char': {'level': 90, 'cls': 'Witch', 'asc': 'Infernalist'}, 'nodes': [node('Chaos Inoculation'), node("Vassal of K'Tash"), node('Infernal Covenant')],
            'skills': [skill('Raging Spirits', 'Rapid Attacks II', 'Elemental Armament II')],
            'granted': [{'gem': gem("Covenant of K'Tash"), 'supports': [], 'by': {'node': node('Infernal Covenant')}},
                        {'gem': gem('Demon Magus'), 'supports': [gem('Magnified Area II'), gem('Rapid Casting II')], 'inside': [{'gem': gem('Lightning Warp')}, {'gem': gem('Ice Nova')}], 'by': {'node': node("Vassal of K'Tash")}}],
            'named': {'gem': gem("Covenant of K'Tash")}}


class Roles(unittest.TestCase):
    """QA turu: ana hasar kaynağı, meta gem'in içindekiler, What If başlıkları, öğretici bölüm."""
    @classmethod
    def setUpClass(cls):
        cls.out = run(**INFERNAL)

    def test_named_skill_without_damage_is_not_the_main_source(self):
        source = self.out['source']
        self.assertNotIn("Covenant of K'Tash", [c['name'] for c in source['candidates']])
        self.assertIn("Covenant of K'Tash", source['reason'])
        self.assertTrue(source['main'])

    def test_every_panel_reads_the_same_source(self):
        close = [c['name'] for c in self.out['source']['candidates'] if c['close']]
        dna = next(d for d in self.out['dna'] if d['key'] == 'main')
        self.assertEqual([v['text'].split(':')[0] for v in dna['values']], close)
        jobs = {r['name']: {x['key'] for x in r['roles']} for r in self.out['roles']}
        for name in close:
            self.assertTrue(jobs[name] & {'main', 'candidate'}, name)

    def test_support_count_alone_does_not_decide(self):
        """Çok support'lu ama vurmayan skill ana hasar olamaz; hasarı veren tek skill seçilir."""
        out = run(loadout={'main': SCEPTRE}, char={'level': 80, 'cls': 'Witch'}, skills=[skill('Pain Offering', 'Danse Macabre', 'Prolonged Duration II', 'Meat Shield II'), skill('Raging Spirits')])
        self.assertEqual(out['source']['main'], 'Raging Spirits')
        self.assertEqual(out['source']['state'], 'sure')

    def test_full_dps_flag_is_evidence(self):
        rows = [skill('Raging Spirits'), {**skill('Ravenous Swarm'), 'full': True}]
        out = run(loadout={'main': SCEPTRE}, char={'level': 80, 'cls': 'Witch'}, skills=rows)
        self.assertEqual(out['source']['main'], 'Ravenous Swarm')

    def test_inner_skill_is_separate_from_the_same_gem_outside(self):
        request = {**INFERNAL, 'skills': [*INFERNAL['skills'], skill('Ice Nova')]}
        rows = {r['name']: r for r in run(**request)['roles']}
        self.assertEqual(rows['Ice Nova (Demon Magus)']['owner'], 'minion')
        self.assertEqual(rows['Ice Nova']['owner'], 'player')
        self.assertIn('triggered', {x['key'] for x in rows['Ice Nova (Demon Magus)']['roles']})

    def test_group_support_is_judged_on_the_inner_skill(self):
        mine = [s for s in self.out['supports'] if s['name'] == 'Rapid Casting II']
        self.assertEqual({s['skill'] for s in mine}, {'Lightning Warp (Demon Magus)', 'Ice Nova (Demon Magus)'})
        self.assertFalse([s for s in self.out['supports'] if s['host'] and s['state'] == 'no'])

    def test_minion_skills_are_never_pressed(self):
        steps = [s['name'] for r in self.out['rotations'] for s in r['steps']]
        self.assertFalse([s for s in steps if '(Demon Magus)' in s])

    def test_keystone_rule_makes_only_your_own_lines_idle(self):
        lines = {l['line'][0]: l['state'] for i in self.out['items'] if i['name'] == 'Test Robe' for l in i['lines']}
        self.assertEqual(lines['+34 to maximum Life'], 'idle')
        self.assertNotEqual(lines['Minions have 25% increased maximum Life'], 'idle')

    def test_each_mechanic_answers_the_six_questions(self):
        for m in self.out['mechanics']:
            for key in ('by', 'users', 'when', 'boosts', 'needs', 'lost'):
                self.assertIn(key, m)
        inner = next(m for m in self.out['mechanics'] if m['name'] == 'Ice Nova (Demon Magus)')
        self.assertIn('Demon Magus', inner['needs'])

    def without(self, **change):
        before = json.loads(json.dumps(INFERNAL))
        return server.DECODER.whatif({'before': before, 'after': {**before, **change}, 'lang': 'tr'})['heads']

    def test_removing_chaos_inoculation(self):
        heads = self.without(nodes=INFERNAL['nodes'][1:])
        self.assertTrue(heads['immune'])
        self.assertTrue(any('Life' in n['text'] and 'uydurmuyoruz' in n['text'] for n in heads['needs']))
        self.assertIn('+34 to maximum Life', [r['line'][0] for r in heads['awake']])

    def test_requirements_split_into_higher_and_eased(self):
        main = {**INFERNAL['loadout'], 'main': {'name': 'Quill Rain'}}
        before = json.loads(json.dumps(INFERNAL))
        swap = lambda a, b: server.DECODER.whatif({'before': {**before, 'loadout': a}, 'after': {**before, 'loadout': b}, 'lang': 'tr'})['heads']
        there, back = swap(before['loadout'], main), swap(main, before['loadout'])
        up, down = [[r for r in h['needs'] if 'now' in r] for h in (there, back)], (there['eased'], back['eased'])
        self.assertTrue(any(up) and any(down))
        for rows in up:
            self.assertTrue(all(r['now'] > r['was'] for r in rows))
        for rows in down:
            self.assertTrue(all(r['now'] < r['was'] for r in rows))
        # bir yönde artan, öbür yönde hafifler
        self.assertEqual({(r['name'], r['was'], r['now']) for r in up[0]}, {(r['name'], r['now'], r['was']) for r in down[1]})

    def test_granted_skill_leaves_with_its_giver(self):
        heads = self.without(nodes=[INFERNAL['nodes'][0], INFERNAL['nodes'][2]])
        self.assertIn('Demon Magus → Ice Nova', [m['name'] for m in heads['links']])

    def test_two_hander_checks_the_off_hand(self):
        before = {'loadout': {'main': SCEPTRE, 'off': {'name': 'Sacred Flame'}}, 'char': {'level': 90, 'cls': 'Witch'}, 'skills': [skill('Raging Spirits')]}
        heads = server.DECODER.whatif({'before': before, 'after': {**before, 'loadout': {**before['loadout'], 'main': {'name': 'Twisted Empyrean'}}}, 'lang': 'tr'})['heads']
        self.assertTrue(any('iki el' in n['text'] for n in heads['needs']))

    def test_pool_fixed_by_a_rule_is_not_a_resource(self):
        self.assertNotIn('life', [r['key'] for r in self.out['resources']])

    def test_minion_inner_skill_does_not_ask_you_for_infusions(self):
        self.assertFalse([r['key'] for r in self.out['resources'] if r['key'].endswith('_infusion')])

    def test_level_read_from_a_stage_name_never_blocks(self):
        out = run(loadout={'main': {'name': 'Twisted Empyrean'}}, char={'level': 10, 'about': 1, 'cls': 'Huntress'})
        rows = [m for m in out['notes'] if 'seviye ister' in m['text']]
        self.assertTrue(rows, 'uyarı yazılmalı')
        self.assertEqual({m['level'] for m in rows}, {'info'})

    def test_teaching_is_about_this_build(self):
        rows = {x['name']: x for x in self.out['teach']}
        self.assertIn('Chaos Inoculation', rows)
        self.assertIn('+34 to maximum Life', [w['line'][0] for w in rows['Chaos Inoculation']['waste']])

    def test_workshop_reads_the_same_inner_skills(self):
        body = {**INFERNAL, 'full': True, 'lang': 'tr'}
        out = json.loads(json.dumps(server.bench_body(json.dumps(body))))
        self.assertIn('Ice Nova (Demon Magus)', [r['name'] for r in out['skills']])

    def test_workshop_agrees_on_the_main_source(self):
        covenant = {**INFERNAL['granted'][0], 'role': 'main'}
        body = {**INFERNAL, 'granted': [covenant, INFERNAL['granted'][1]], 'lang': 'tr', 'full': True}
        out = server.bench_body(json.dumps(body))
        self.assertEqual(out['source']['main'], self.out['source']['main'])
        self.assertNotEqual(out['main'], 'gem:' + covenant['gem'])
        mine = {**body, 'granted': INFERNAL['granted'], 'skills': [*INFERNAL['skills'], skill('Flame Wall', role='main')]}
        self.assertEqual(server.bench_body(json.dumps(mine))['main'], 'gem:' + gem('Flame Wall'), 'kullanıcının işaretlediği hasar skill\'i kazanır')


class OneReport(unittest.TestCase):
    """What If tek bir kayıp listesinden yazılır: skill'i kapatmak ile onu veren node'u bırakmak ayrı sonuçlardır, başlıklar birbiriyle çelişmez."""
    INNER = ['Ice Nova (Demon Magus)', 'Lightning Warp (Demon Magus)']

    def ask(self, lang='tr', **change):
        before = {k: v for k, v in INFERNAL.items()}
        return DECODER.whatif({'before': before, 'after': {**before, **change}, 'lang': lang})

    def giver(self):
        return node("Vassal of K'Tash")

    def off(self, lang='tr'):
        return self.ask(lang, granted=[g for g in INFERNAL['granted'] if g['gem'] != gem('Demon Magus')])

    def left(self, lang='tr'):
        return self.ask(lang, nodes=[i for i in INFERNAL['nodes'] if str(i) != str(self.giver())])

    def consistent(self, out):
        h = out['heads']
        lost = {r['name'] for k in ('direct', 'chain') for r in h[k]}
        self.assertFalse(lost & set(h['steady']))
        self.assertFalse({r['name'] for r in h['direct']} & {r['name'] for r in h['chain']})
        self.assertFalse(lost & {r['name'] for r in out['gained']})

    def test_switching_the_skill_off(self):
        out = self.off()
        h = out['heads']
        self.consistent(out)
        self.assertEqual(self.INNER, sorted(r['name'] for r in h['chain']))
        mine = next(r for r in h['direct'] if r['name'] == 'Demon Magus')
        self.assertIn("Vassal of K'Tash duruyor", mine['text'])
        self.assertTrue(all('kapalı' in r['text'] for r in h['chain']))
        self.assertTrue(any('Lightning Warp' in s['text'] and 'Ice Nova' in s['text'] for s in out['steps']))
        self.assertFalse(any('artık yok' in s['text'] for s in out['steps']))

    def test_giving_up_the_node_that_grants_it(self):
        out = self.left()
        h = out['heads']
        self.consistent(out)
        self.assertEqual(self.INNER, sorted(r['name'] for r in h['chain']))
        mine = next(r for r in h['direct'] if r['name'] == 'Demon Magus')
        self.assertIn("Vassal of K'Tash artık yok", mine['text'])
        self.assertTrue(all('artık yok' in r['text'] and 'duruyor' not in r['text'] for r in h['chain']))
        self.assertTrue(any("Vassal of K'Tash" in s['text'] for s in out['steps']))

    def test_taking_out_one_inner_skill_is_not_a_chain(self):
        rows = [{**g, 'inside': [x for x in g['inside'] if x['gem'] != gem('Ice Nova')]} if g.get('inside') else g for g in INFERNAL['granted']]
        out = self.ask(granted=rows)
        self.consistent(out)
        self.assertEqual(['Ice Nova (Demon Magus)'], [r['name'] for r in out['heads']['direct']])
        self.assertFalse(out['heads']['chain'])

    def test_no_change_and_english(self):
        same = self.ask()['heads']
        self.assertFalse(same['direct'] + same['chain'] + same['links'])
        for out in (self.off('en'), self.left('en')):
            text = json.dumps([out['heads']['direct'], out['heads']['chain'], out['steps']], ensure_ascii=False)
            self.assertFalse([c for c in 'ğşıİ' if c in ''.join(r['text'] for r in out['heads']['direct'] + out['heads']['chain'] + out['steps'])], text)

    def test_losing_the_weapon_makes_the_skill_a_chain_loss(self):
        before = {'loadout': {'main': {'name': 'Twisted Empyrean'}}, 'char': {'cls': 'Warrior'}, 'skills': [skill('Perfect Strike', role='main')]}
        out = DECODER.whatif({'before': before, 'after': {**before, 'loadout': {'main': {'name': 'Quill Rain'}}}, 'lang': 'tr'})
        self.consistent(out)
        self.assertIn('Perfect Strike', [r['name'] for r in out['heads']['chain']])
        self.assertNotIn('Perfect Strike', [r['name'] for r in out['heads']['links']])


class SupportEffects(unittest.TestCase):
    """Takılamaz yalnız oyun verisindeki açık kuralla söylenir; hasar artışı öbür etkilerden ayrıdır."""
    def test_every_refusal_has_a_rule_and_agrees_with_the_lists(self):
        rules_, sups = DECODER.b.fits, [g for g in server.gems.values() if g['support']]
        for g in list(server.gems.values())[::9]:
            if not g['support']:
                able = set(g['supports'])
                for s in sups:
                    self.assertEqual(s['id'] in able, fitrules.refusal(rules_, g['id'], s['id']) is None, (g['name'], s['name']))

    def test_feeding_frenzy_on_ravenous_swarm_quotes_the_rule(self):
        out = run(skills=[skill('Ravenous Swarm', 'Feeding Frenzy II'), skill('Raging Spirits', 'Feeding Frenzy II')])
        swarm, spirits = (next(s for s in out['supports'] if s['skill'] == n) for n in ('Ravenous Swarm', 'Raging Spirits'))
        self.assertEqual('no', swarm['state'])
        self.assertIn('MinionsAreUndamagable', swarm['why'])
        self.assertNotEqual('no', spirits['state'])

    def test_no_rule_means_uncertain_not_incompatible(self):
        bench_ = DECODER.b
        kept, bench_.fits = bench_.fits, {}
        try:
            out = run(skills=[skill('Ravenous Swarm', 'Feeding Frenzy II')])
        finally:
            bench_.fits = kept
        self.assertEqual('unsure', out['supports'][0]['state'])
        self.assertFalse([n for n in out['notes'] if n['level'] == 'block' and 'Feeding Frenzy' in n['text']])

    def test_line_classes(self):
        for line, kind in (('Supported Skills deal 30% more Damage', 'damage'), ('Minions from Supported Skills deal 30% more Damage', 'damage'), ('Supported Attacks Gain 30% of Damage as extra Fire Damage against Ignited enemies', 'damage'),
                           ('Supported Skills deal 8% more Damage with Hits for each Poison on the Enemy, up to 40%', 'damage'), ('+1 to Level of Supported Cold Skills', 'damage'), ('Supported Skills Penetrate 30% of Enemy Elemental Resistances', 'damage'),
                           ('Supported Skills cause 50% more Freeze Buildup', 'ailment'), ('50% more Magnitude of Ignite inflicted with Supported Skills', 'ailment'), ('Hits with Supported Skills cause 50% more Stun buildup', 'ailment'),
                           ('Supported Skills grant 3 Rage on Melee Hit', 'resource'), ('Leech 16% of Physical Attack Damage from Supported Skills as Life', 'resource'), ('Supported Skills have 40% less Cost', 'resource'),
                           ('Minions from Supported Skills take 35% less Damage', 'defence'), ('You have 50% more Stun Threshold while Channelling Supported Skills', 'defence'),
                           ('Supported Skills have 15% increased Cast Speed', 'utility'), ('Supported Skills Chain +1 times', 'utility'), ('Supported Skills have 30% increased cooldown recovery rate', 'utility'), ('Supported Skills apply Exposure on Hit for 8 seconds', 'utility'),
                           ('Supported Skills deal 25% less Damage', ''), ('Supported Skills require 12 Combo to use', ''), ('Supported Skills cannot deal Critical Hits', ''), ('Explosion radius is 1.6 metres', '')):
            self.assertEqual(kind, linerules.effect(line), line)

    def test_only_direct_damage_counts_as_raising_damage(self):
        self.assertTrue(DECODER.raising(gem('Feeding Frenzy II')))
        for name in ('Rapid Casting II', 'Magnified Area II'):
            self.assertFalse(DECODER.raising(gem(name)), name)
            self.assertNotIn('Doğrudan hasar', DECODER.gives(gem(name), 'tr'))


class OneChain(unittest.TestCase):
    """Grafik, döngü ve rotasyon aynı bağlardan yazılır; birbirinin seçeneği olan durumlar sıraya dizilmez."""
    BUILD = {'loadout': {'main': {'name': 'Twisted Empyrean'}}, 'char': {'cls': 'Mercenary', 'level': 90}, 'skills': [skill('Perfect Strike', role='main')]}

    def test_freeze_and_chill_are_alternatives(self):
        out = run(**self.BUILD)
        stage = next(s for s in out['loop']['chain'] if s['role'] == 'state')
        self.assertEqual({'Freeze', 'Chill'}, set(stage['names']))
        self.assertTrue(stage['any'])
        self.assertIn('Biri yeter', stage['text'])
        self.assertEqual([s['name'] for s in out['loop']['chain']], [s['name'] for s in next(r for r in out['rotations'] if r['key'] == 'resource')['steps']])

    def test_every_arrow_is_an_edge_of_the_graph(self):
        out = run(**self.BUILD)
        reach = playloop.reach(out['graph']['edges'])
        chain = out['loop']['chain']
        self.assertTrue(all(s['joined'] for s in chain[1:]))
        for before, stage in zip(chain, chain[1:]):
            for a in before['nodes']:
                self.assertTrue(any(b in reach.get(a, ()) for b in stage['nodes']), (a, stage['nodes']))

    def test_unrelated_skills_are_not_a_sequence(self):
        out = run(skills=[skill('Fireball', role='main'), skill('Frost Bomb'), skill('Frostbolt'), skill('Blink')])
        for r in out['rotations']:
            for s in r['steps'][1:]:
                if s['link'] == 'then':
                    self.assertEqual('Fireball', s['name'], r['key'])


if __name__ == '__main__':
    unittest.main()
