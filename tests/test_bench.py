"""Build Atölyesi motoru: gerçek veriyle. Çalıştırma: python -m unittest tests/test_bench.py"""
import json
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import server  # noqa: E402

BENCH = server.BENCH


def gem(name):
    return next(g['id'] for g in server.gems.values() if g['name'] == name)


def run(lang='tr', **request):
    return BENCH.analyse({'lang': lang, **request})


RITUALIST = {'loadout': {'main': {'name': 'Twisted Empyrean'}, 'off': {'name': 'Sacred Flame'}, 'items': [{'name': 'Treefingers', 'slot': 'gloves'}]}, 'char': {'level': 70, 'cls': 'Huntress', 'asc': 'Huntress3'}}


class Scenario(unittest.TestCase):
    """Seviye 70 Ritualist + Twisted Empyrean + Sacred Flame + Treefingers."""
    @classmethod
    def setUpClass(cls):
        cls.out = run(**RITUALIST)
        cls.states = {c['key']: c['state'] for c in cls.out['checks']}

    def edge(self, a, b, out=None):
        return next((e for e in (out or self.out)['graph']['edges'] if e['from'] == a and e['to'] == b), None)

    def test_wearable_through_giants_blood(self):
        self.assertTrue(self.out['sets'][0]['ok'])
        self.assertIn("Giant's Blood", ' '.join(n['text'] for n in self.out['notes']))
        self.assertEqual(self.edge('Treefingers', 'Twisted Empyrean')['cls'], 'direct')
        bare = run(loadout={**RITUALIST['loadout'], 'items': []}, char=RITUALIST['char'])
        self.assertFalse(bare['sets'][0]['ok'])
        self.assertEqual(bare['verdict'], 'incompatible')

    def test_no_strength_left_on_the_weapon(self):
        self.assertNotIn('Twisted Empyrean', [n['item'] for n in self.out['sets'][0]['needs'] if n['attr'] == 'Strength'])

    def test_maximum_mana_is_the_scaling(self):
        self.assertTrue(any('Mana' in s['text'] and 'Cold' in s['text'] for s in self.out['overview']['scale'] if s['text']))
        self.assertEqual(self.edge('Twisted Empyrean', 'Maksimum Mana')['cls'], 'resource')

    def test_glory_feeds_starborn_onslaught_and_is_never_certain(self):
        self.assertEqual(self.edge('Glory', 'Starborn Onslaught')['cls'], 'resource')
        self.assertEqual(self.edge('Freeze', 'Glory')['cls'], 'conditional')
        self.assertNotIn('ok', [c['state'] for c in self.out['checks'] if 'Glory' in c['name'] + c['text']])

    def test_mana_and_defence_gaps_are_told(self):
        self.assertEqual(self.out['verdict'], 'missing')
        self.assertIn('missing', self.states.values())
        self.assertTrue(any(c['state'] == 'missing' and 'Mana' in c['name'] for c in self.out['checks']))

    def test_fire_becomes_cold(self):
        out = run(**RITUALIST, skills=[{'gem': gem('Molten Blast'), 'role': 'main', 'supports': []}])
        self.assertIsNotNone(self.edge('Twisted Empyrean', 'Fire → Cold', out))
        self.assertTrue(out['ideas']['supports'])
        allowed = set(server.gems[gem('Molten Blast')]['supports'])
        self.assertTrue({s['card']['gem'] for s in out['ideas']['supports']} <= allowed)

    def test_english_answer_has_no_turkish(self):
        text = json.dumps(run('en', **RITUALIST), ensure_ascii=False)
        for word in ('ğ', 'ş', 'ı'):
            self.assertNotIn(word, text)


class Partial(unittest.TestCase):
    def test_empty(self):
        self.assertEqual(run()['verdict'], 'empty')

    def test_misfit_support_is_explained(self):
        out = run(skills=[{'gem': gem('Fireball'), 'supports': [gem('Clarity I')]}])
        self.assertEqual(out['verdict'], 'incompatible')
        self.assertIn('Supports', next(s for s in out['skills'] if s['gemId'] == gem('Fireball'))['supports'][0]['bad'])

    def test_passives_are_sure_only_with_a_class(self):
        part = {'loadout': {'main': {'name': 'Twisted Empyrean'}}, 'skills': [{'gem': gem('Molten Blast'), 'role': 'main', 'supports': []}]}
        self.assertFalse(any(p['cost'] for rows in run(**part)['ideas']['passives'].values() for p in rows))
        self.assertTrue(any(p['cost'] for p in run(**part, char={'cls': 'Huntress'})['ideas']['passives']['now']))

    def test_every_strength_and_edge_has_a_reason(self):
        out = run(**RITUALIST)
        self.assertTrue(all(e['why'] for e in out['graph']['edges']) and all(s['text'] for s in out['strong']))

    def test_junk_request_does_not_crash(self):
        self.assertEqual(run(loadout={'main': {'name': 'Yok'}, 'items': 'x'}, char={'level': 'a'}, skills=[{'gem': 'yok'}, 3], nodes=['x', 5])['verdict'], 'empty')

    def test_builds_that_once_crashed(self):
        # Hasar türü hiç çıkmayan ana skill ve azami kaynak satırı olmayan 'resource' yönü.
        run(loadout={'main': {'name': 'Splinterheart'}}, char={'cls': 'Ranger', 'asc': 'Ranger1'}, skills=[{'gem': gem('Barrage'), 'role': 'main', 'supports': []}, {'gem': gem('Cull The Weak')}])
        for lang in ('tr', 'en'):
            run(lang, loadout={'main': {'name': 'The Burden of Shadows'}})

    def test_item_card_names_the_core_line(self):
        out = BENCH.item({'op': 'item', 'lang': 'tr', 'item': {'name': 'Twisted Empyrean'}, 'loadout': {}})
        core = [m for m in out['mods'] if not m['rank']]
        self.assertTrue(any('maximum Mana' in m['line'][0] and 'Cold' in m['line'][0] for m in core))
        armour = BENCH.item({'op': 'item', 'lang': 'tr', 'item': {'name': 'Treefingers'}, 'loadout': {}})
        self.assertFalse(any('Mana' in m['text']['fails'] for m in armour['mods'] if m['text'] and 'Armour' in m['line'][0]))

    def test_term_sources_really_give_it(self):
        for group in BENCH.term('Onslaught', 'en')['groups']:
            self.assertFalse([r['name'] for r in group['list'] if r['line'][0].startswith('Grants Skill')])


def scene(supports=(), nodes=(), lang='tr', **more):
    """Kullanıcının hata senaryosu: Huntress / Ritualist, Sv 70, Twisted Empyrean + Sacred Flame + Treefingers + Perfect Strike."""
    return run(lang, **RITUALIST, skills=[{'gem': gem('Perfect Strike'), 'role': 'main', 'supports': [gem(s) for s in supports]}], nodes=list(nodes), **more)


def node(name):
    return next(i for i, n in server.DISCOVERY.tree['nodes'].items() if n.get('n') == name)


def check(out, key):
    return next(c for c in out['checks'] if c['key'] == key)


class Quality(unittest.TestCase):
    """Atölye QA turu: her test bildirilen bir yanlış yönlendirmeyi kilitler."""
    @classmethod
    def setUpClass(cls):
        cls.out = scene(['Freeze'])

    def strike(self, out):
        return next(s for s in out['skills'] if s['name'] == 'Perfect Strike')

    def test_freeze_is_not_wasted_when_the_final_hit_is_cold(self):
        row = self.strike(self.out)
        self.assertIn('Cold', row['types'])
        self.assertEqual((row['supports'][0]['bad'], row['supports'][0]['weak'], row['supports'][0]['fit']), ('', '', 'works'))
        self.assertIn('Cold', row['supports'][0]['fitWhy'])
        self.assertNotIn(gem('Freeze'), row['wasted'])

    def test_chaos_inoculation_voids_life_lines(self):
        gear = {'items': [{'name': 'Sert', 'base': 'Test', 'slot': 'body', 'lines': ['+80 to maximum Life', '+50 to maximum Energy Shield']}]}
        seen = lambda rows: [r['line'][0] for r in rows]
        plain, fixed = run(loadout=gear)['overview'], run(loadout=gear, nodes=[node('Chaos Inoculation')])['overview']
        self.assertIn('+80 to maximum Life', seen(plain['defence']))
        self.assertFalse(plain['void'])
        self.assertNotIn('+80 to maximum Life', seen(fixed['defence']))
        self.assertIn('+50 to maximum Energy Shield', seen(fixed['defence']))
        self.assertEqual([(v['by'], [x[0] for x in v['lines']]) for v in fixed['void']], [('Chaos Inoculation', ['+80 to maximum Life'])])

    def test_every_graph_link_names_its_kind(self):
        ties = {e.get('tie') for e in self.out['graph']['edges']}
        self.assertTrue(ties and ties <= {'boost', 'make', 'spend', 'convert', 'trigger', 'need', 'give', 'support'}, ties)
        self.assertTrue({'make', 'boost', 'convert'} <= ties)

    def test_fit_and_use_are_two_answers(self):
        self.assertIn(gem('Lasting Shock'), self.strike(self.out)['wasted'])                          # takılır, Lightning yok
        plain = run(loadout={}, skills=[{'gem': gem('Perfect Strike'), 'role': 'main', 'supports': [gem('Freeze')]}])
        self.assertEqual(self.strike(plain)['supports'][0]['fit'], 'wasted')                         # dönüşüm yoksa uyarı doğrudur

    def test_enemy_resistance_line_is_offence(self):
        seen = json.dumps(self.out['overview']['defence'])
        self.assertNotIn('Lowest Resistance', seen)
        self.assertIn('Lowest Resistance', json.dumps(self.out['overview']['scale']))

    def test_mana_on_kill_does_not_solve_a_boss(self):
        self.assertEqual(check(self.out, 'mana')['state'], 'missing')
        row = check(scene(nodes=[node('Siphon')]), 'mana')
        self.assertEqual(row['state'], 'missing')
        self.assertEqual({f['key']: f['state'] for f in row['fights']}, {'map': 'conditional', 'boss': 'missing'})
        self.assertIn('kill', [s['kind'] for s in row['sources']])

    def test_no_mana_source_is_ever_enough(self):
        row = check(scene(['Mana Leech']), 'mana')
        self.assertEqual([s['kind'] for s in row['sources']], ['leech'])
        self.assertEqual(row['state'], 'conditional')

    def test_passives_check_what_they_need(self):
        groups = self.out['ideas']['passives']
        now = {p['name'] for p in groups['now']}
        self.assertTrue(now and not now & {'Coming Calamity', 'Infused Edge', 'Siphon'})
        self.assertTrue(all(p['needs'] and p['why'] for p in groups['needs']))
        self.assertTrue(all(p['line'][0] and p['why'] for rows in groups.values() for p in rows))

    def test_coming_calamity_opens_with_its_herald(self):
        import linerules
        line = '40% increased Cold Damage while affected by Herald of Ice'
        base = {'names': set(), 'gems': server.DISCOVERY.ix.gem_names, 'events': set(), 'tags': set(), 'text': '', 'dual': False, 'shield': False, 'es': False, 'you': ''}
        self.assertEqual(linerules.unmet(line, base), ['Herald of Ice'])
        self.assertEqual(linerules.unmet(line, {**base, 'names': {'Herald of Ice'}}), [])
        self.assertIn('Necrotic Poison', linerules.unmet('Recover 2% of maximum Mana on kill against enemies affected by Necrotic Poison', base))

    def test_points_left_are_respected(self):
        out = run(loadout=RITUALIST['loadout'], char={**RITUALIST['char'], 'points': 5}, skills=[{'gem': gem('Perfect Strike'), 'role': 'main', 'supports': []}])
        self.assertTrue(all(p['over'] == (p['cost'] > 5) for p in out['ideas']['passives']['now']))

    def test_graph_tells_owned_from_suggested(self):
        bare = {n['name']: n['state'] for n in run(**RITUALIST)['graph']['nodes']}
        self.assertIn('suggested', bare.values())
        mine = {n['name']: n['state'] for n in self.out['graph']['nodes']}
        self.assertNotIn('suggested', mine.values())
        self.assertEqual((mine['Perfect Strike'], mine['Glory']), ('have', 'conditional'))

    def test_needs_are_numbers(self):
        self.assertEqual(self.out['needs']['str']['need'], 17)
        self.assertEqual(run()['needs'], {})

    def test_solutions_are_real_and_have_proof(self):
        for key in ('mana', 'life', 'defence', 'stun', 'spirit', 'attribute', 'move', 'clear'):
            got = BENCH.solve({**RITUALIST, 'lang': 'tr', 'key': key, 'skills': [{'gem': gem('Perfect Strike'), 'role': 'main', 'supports': []}]})
            rows = [r for g in got['groups'] for r in g['rows']]
            self.assertTrue(rows, key)
            self.assertTrue(all(r['line'][0] for r in rows), key)
        self.assertIsNone(BENCH.solve({'key': 'yok'}))

    def test_nothing_is_assumed_about_the_character(self):
        self.assertEqual((run()['verdict'], run()['needs'], [c['key'] for c in run()['checks'] if c['state'] == 'ok' and c['key'] in ('main', 'mana', 'life', 'defence')]), ('empty', {}, []))
        self.assertEqual(set(run(loadout={'main': {'name': 'Twisted Empyrean'}})['needs']) - {'level', 'str', 'dex', 'int'}, set())
        text = json.dumps([scene(['Freeze', 'Mana Leech'], [node('Siphon')], 'en'), BENCH.solve({**RITUALIST, 'lang': 'en', 'key': 'mana'})], ensure_ascii=False)
        for letter in 'ğşı':
            self.assertNotIn(letter, text)


class Lines(unittest.TestCase):
    def test_role(self):
        import linerules
        for line in ('Enemies in your Presence Resist Elemental Damage based on their Lowest Resistance', 'Damage Penetrates 10% Cold Resistance', 'Enemies Frozen by you have -8% to Cold Resistance'):
            self.assertEqual(linerules.role(line), 'pierce', line)
        for line in ('30% increased Armour', '+25% to Cold Resistance', "20% increased Armour if you've Hit an Enemy Recently", 'Defend with 200% of Armour against Projectile Attacks'):
            self.assertEqual(linerules.role(line), 'guard', line)
        for line in ('Minions have +20% to all Elemental Resistances', '-10% to Fire Resistance', 'Curse Enemies with Enfeeble on Block'):
            self.assertEqual(linerules.role(line), '', line)

    def test_sustain_kinds(self):
        import linerules
        for line, kind in (('20% increased Mana Regeneration Rate', 'regen'), ('Leeches 5% of Physical Damage as Mana', 'leech'), ('Recover 2% of maximum Mana on Kill', 'kill'), ('Gain 3 Mana per Enemy Hit with Attacks', 'hit'),
                           ('10% of Damage taken Recouped as Mana', 'recoup'), ('20% increased Mana Recovery from Flasks', 'flask'), ('Recover 5% of maximum Mana when a Charm is used', 'event'), ('10% increased Mana Cost Efficiency', 'cost'),
                           ('20% increased amount of Mana Leeched', ''), ('+30 to maximum Mana', ''), ('No inherent Mana Regeneration', ''), ('Lose 3% of maximum Mana per Second', '')):
            self.assertEqual(linerules.sustain(line, 'Mana'), kind, line)

    def test_who_gets_the_ailment(self):
        import linerules
        rows = {'+25% chance to be Poisoned': ('poison', 'you', ''), '25% chance to be inflicted with Bleeding when Hit': ('bleed', 'you', ''), 'Ignites you cause are reflected back to you': ('ignite', 'you', ''),
                '100% chance to Poison on Hit with Spell Damage': ('poison', 'enemy', 'Spell'), '(20-30)% chance to Poison on Hit with Attacks': ('poison', 'enemy', 'Attack'), 'Hits inflict Poison': ('poison', 'enemy', ''),
                'Does not Hit, but Poisons targets as though Hitting them': ('poison', 'enemy', ''), 'Inflicts Bleeding on Hit': ('bleed', 'enemy', '')}
        for line, (event, to, only) in rows.items():
            got = linerules.inflicts(line, event)
            self.assertEqual((got['to'], got['only']), (to, only), line)
        for line, event in (('30% increased Magnitude of Poison you inflict', 'poison'), ('Supported Skills cannot inflict Bleeding', 'bleed'), ('Poison inflicted by this Skill is affected by Modifiers to Skill Effect Duration', 'poison'),
                            ('Supported Skills Trigger Flesh Chunks when they inflict Bleeding', 'bleed'), ('Cannot inflict Freeze, Shock or Ignite', 'ignite'), ('Supports any Skill that Hits, causing it to deal less damage but inflict more potent Poison.', 'poison')):
            self.assertIsNone(linerules.inflicts(line, event), line)

    def test_drawbacks(self):
        import linerules
        for line in ('40% less Attack Damage', '5% reduced Attack Speed', '(15-25)% reduced Cast Speed', 'No Physical Damage'):
            self.assertEqual(linerules.drawback(line), 'offence', line)
        for line in ('Cannot use Life Flasks', '25% reduced maximum Mana', '-10% to Fire Resistance', '+25% chance to be Poisoned'):
            self.assertEqual(linerules.drawback(line), 'other', line)
        for line in ('Take 30% less Damage from Hits', '40% reduced effect of Shock on you', '20% less Damage taken if you have not been Hit Recently', 'Skills reserve 50% less Spirit', '100% increased Attack Speed', '20% reduced Attribute Requirements', 'Enemies Immobilised by you take 25% less Damage'):
            self.assertEqual(linerules.drawback(line), '', line)


def pick(name, role='', supports=()):
    """Aynı adda birkaç skill varsa takılabilen (tier) olanı."""
    return {'gem': next(i for i, g in sorted(server.gems.items(), key=lambda row: not row[1]['tier']) if g['name'] == name and not g['support']), 'role': role, 'supports': [gem(s) for s in supports]}


def effects(out):
    return {e['name']: e for e in out['overview']['damage']['effects']}


def suggested(out):
    return {row['card']['name'] for row in out['ideas']['skills']}


class Mechanics(unittest.TestCase):
    """Genel mekanik kuralları: bildirilen örnekler + aynı kuralın bütün veride tarandığı testler."""
    @classmethod
    def setUpClass(cls):
        cls.poison = run(loadout={'main': {'name': 'Quill Rain'}}, char={'level': 70, 'cls': 'Ranger'}, skills=[pick('Poisonburst Arrow')])
        cls.rows = [g for g in server.gems.values() if not g['support'] and g['type'] in ('Attack', 'Spell')]

    # 1. skill'in kendi uyguladığı durum
    def test_own_poison_needs_no_other_source(self):
        poison = effects(self.poison)['Poison']
        self.assertTrue(poison['ok'])
        self.assertNotIn('kaynağı gerekir', poison['text'])
        self.assertEqual(self.poison['style'], 'poison')

    def test_every_skill_that_applies_an_ailment_is_recognised(self):
        import discovery
        import linerules
        seen = 0
        for g in self.rows:
            found = {e['event']: e for e in discovery.convert(g, None, [])['effects']}
            lines = [line for effect in g['effects'] for part in effect['sets'] for line in next(iter(part['lines'].values()), [])]
            for event in ('poison', 'bleed'):
                if any((got := linerules.inflicts(line, event)) and got['to'] == 'enemy' for line in lines) and event in found:
                    seen += 1
                    self.assertTrue(found[event]['ok'], g['name'])
                    self.assertIn(found[event]['from'], ('skill', 'phantom'), g['name'])
        self.assertGreater(seen, 15)

    # 2. gerçek Hit / "vurmuş gibi"
    def test_phantom_part_is_not_a_hit(self):
        damage = server.DISCOVERY.damage(server.DISCOVERY.ix.sources['gem:' + pick('Poisonburst Arrow')['gem']], server.DISCOVERY.read({'loadout': {}})[0], {})
        self.assertEqual({p['label']: p['hits'] for p in damage['every']}, {'Arrow': True, 'Poison Burst': False})
        self.assertEqual(next(e for e in damage['effects'] if e['event'] == 'poison')['from'], 'phantom')
        self.assertIn('Hit yapmaz', effects(self.poison)['Poison']['text'])

    def test_natural_ailments_come_only_from_real_hits(self):
        import discovery
        for g in self.rows:
            damage = discovery.convert(g, None, [])
            for e in damage['effects']:
                if e['from'] == 'natural':
                    self.assertTrue(set(discovery.rules.INNATE[e['event']][0]) & set(damage['struck']), g['name'])
        fire = discovery.convert(next(g for g in self.rows if g['name'] == 'Incinerate'), None, [])
        self.assertEqual((fire['struck'], [e['from'] for e in fire['effects'] if e['event'] == 'ignite']), ([], ['phantom']))

    def test_support_that_needs_a_hit(self):
        out = run(skills=[pick('Incinerate', 'main')])
        row = out['skills'][0]
        damage = server.DISCOVERY.damage(server.DISCOVERY.ix.sources[row['id']], server.DISCOVERY.read({'loadout': {}})[0], {})
        leech = {'effects': [{'description': '', 'sets': [{'lines': {'1': ['Leeches 5% of damage from Hits as Mana']}}]}], 'id': 'x', 'name': 'x', 'tags': [], 'support': True}
        self.assertTrue(server.DISCOVERY.dealt(leech, damage)['nohit'])

    # 3. olayın hedefi
    def test_chance_to_be_poisoned_is_not_a_source(self):
        arrow = run(loadout={'off': {'name': "Apep's Supremacy"}}, skills=[pick('Lightning Arrow', 'main')])
        self.assertFalse(effects(arrow)['Poison']['ok'])                    # Spell satırı da Attack'a işlemez
        bolt = run(loadout={'off': {'name': "Apep's Supremacy"}}, skills=[pick('Chaos Bolt', 'main')])
        self.assertIn("Apep's Supremacy", effects(bolt)['Poison']['text'])
        source = server.DISCOVERY.ix.sources["unique:Apep's Supremacy"]
        self.assertNotIn('+25% chance to be Poisoned', [f['line'] for f in source['facts'] if f['rel'] == 'produces'])

    def test_no_self_line_ever_produces_an_ailment(self):
        import linerules
        for s in server.DISCOVERY.ix.sources.values():
            for f in s['facts']:
                if f['event'] in ('poison', 'bleed') and f['rel'] == 'produces':
                    got = linerules.inflicts(f['line'], f['event'])
                    self.assertFalse(got and got['to'] == 'you', (s['name'], f['line']))

    # 4. bedel
    def test_drawback_is_shown_next_to_the_bonus(self):
        lines = [row['line'][0] for row in self.poison['overview']['scale']]
        self.assertEqual(lines.index('40% less Attack Damage'), lines.index('100% increased Attack Speed') + 1)
        self.assertTrue(any(n['level'] == 'risk' and n['line'] and n['line'][0] == '40% less Attack Damage' for n in self.poison['notes']))
        spell = run(loadout={'main': {'name': 'Quill Rain'}}, skills=[pick('Fireball', 'main')])
        self.assertNotIn('40% less Attack Damage', [row['line'][0] for row in spell['overview']['scale']])

    def test_no_drawback_is_ever_suggested_as_a_bonus(self):
        import linerules
        for name in ('Poisonburst Arrow', 'Lightning Arrow', 'Rake', 'Fireball', 'Perfect Strike'):
            out = run(skills=[pick(name, 'main')])
            for row in out['ideas']['items'] + out['ideas']['passives']['now']:
                self.assertFalse(linerules.drawback(row['line'][0]), row['line'][0])

    # 5. öneriler
    def test_poison_suggestions_can_really_be_used(self):
        names = suggested(self.poison)
        self.assertFalse(names & {"Bloodhound's Mark", 'Seismic Cry', 'Herald of Blood', 'Arcane Parry'}, names)
        self.assertTrue({'Herald of Plague', 'Despair'} <= names, names)

    def test_the_same_helpers_return_when_their_condition_is_met(self):
        d = server.DISCOVERY
        load = d.read({'loadout': {}})[0]
        source = lambda name: d.ix.sources['gem:' + pick(name)['gem']]
        lacks = lambda helper, main: d.lacks(source(helper), d.context(load, {}, [source(main)], 'tr'))[0]
        self.assertIn('Blood Loss', lacks("Bloodhound's Mark", 'Poisonburst Arrow'))
        self.assertIn('Blood Loss', lacks('Herald of Blood', 'Poisonburst Arrow'))
        self.assertIn('Slam', lacks('Seismic Cry', 'Poisonburst Arrow'))
        self.assertEqual(lacks("Bloodhound's Mark", 'Rake'), [])            # Bleeding, Blood Loss biriktirir
        self.assertEqual(lacks('Herald of Blood', 'Rake'), [])
        self.assertEqual(lacks('Seismic Cry', 'Earthshatter'), [])

    def test_damage_over_time_kinds_quote_the_game(self):
        import mechrules
        with open('data/keywords.json', encoding='utf-8') as f:
            terms = {row['term']: row['text'] for row in json.load(f)}
        for event, (_, phrase) in mechrules.OVER_TIME.items():
            name = {v: k for k, v in mechrules.AILMENT_EVENT.items()}[event]
            self.assertIn(phrase, terms[name])
        self.assertIn('(including Bleeding) is accumulated as Blood Loss', terms['Blood Loss'])

    # 6. eşyanın verdiği skill
    @mock.patch.object(server.BENCH, 'ideas', lambda *_: {})           # ana skill seçimi önerilerden önce biter; öneri hesabı burada yalnız süre alır
    def test_automatic_granted_skill_is_never_the_main_attack(self):
        import discovery
        checked = 0
        for name, u in server.DISCOVERY.uniques.items():
            if not any(line.startswith('Grants Skill') for line in u['lines']):
                continue
            kind = server.DISCOVERY.kinds.get(u['base'], '')
            item = {'name': name, 'slot': u['slot']}
            out = run(loadout={'main': item} if kind in discovery.WEAPONS else {'off': item} if u['slot'] == 'offhand' else {'items': [item]})
            main = server.DISCOVERY.ix.sources.get(out['main'] or '')
            if main and main['id'] in {r['id'] for r in out['skills']}:
                checked += 1
                self.assertEqual(main['use'], 'used', name)
                self.assertIn(check(out, 'main')['state'], ('conditional', 'missing'), name)        # "sen seçmedin" denir, 'ok' olmaz
        self.assertGreater(checked, 10)

    def test_triggered_and_persistent_roles(self):
        role = lambda item, slot: {r['name']: r['role'] for r in run(loadout={'items': [{'name': item, 'slot': slot}]})['skills']}
        self.assertEqual(role('Corpsewade', 'boots'), {'Decompose': 'utility'})             # "Trigger Decompose every 1.2 metres travelled"
        herald = run(loadout={'main': {'name': 'Quill Rain'}}, skills=[pick('Herald of Ash'), pick('Lightning Arrow')])
        self.assertEqual(server.DISCOVERY.ix.sources[herald['main']]['name'], 'Lightning Arrow')
        chosen = run(skills=[pick('Herald of Ash', 'main')])                                 # kullanıcının açık seçimi geçerlidir
        self.assertEqual(server.DISCOVERY.ix.sources[chosen['main']]['name'], 'Herald of Ash')


if __name__ == '__main__':
    unittest.main()
