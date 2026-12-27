"""Eşya danışmanı (gearadvisor.py): kullanıcının zorunlu tuttuğu senaryolar gerçek oyun verisiyle.  python -m unittest tests.test_gear"""
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
READY = all((ROOT / 'data' / n).exists() for n in ('gems.json', 'uniques.json', 'catalog.json', 'items.json', 'tree.json'))
if READY:
    import server

RES = {'fire': 75, 'cold': 75, 'lightning': 75, 'chaos': 0}


@unittest.skipUnless(READY, 'data/ yok')
class Real(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.gem = {g['name']: i for i, g in server.gems.items()}

    def build(self, *skills, char=None, **load):
        items = load.pop('items', [])
        return {'lang': 'tr', 'char': char or {'level': 80}, 'nodes': [], 'style': '', 'loadout': {**load, 'items': items},
                'skills': [{'gem': self.gem[n], 'role': '' if i else 'main', 'supports': []} for i, n in enumerate(skills)]}

    def ask(self, build, op, slot=None, **more):
        return server.GEAR.handle({**build, 'op': op, 'slot': slot, **more})

    def cls(self, guide, pattern):
        """Desene uyan satırların sınıfları."""
        return {m['cls'] for m in guide['mods'] if re.search(pattern, m['lines'][0][0])}

    def forge(self, **char):
        return self.build('Forge Hammer', main={'name': 'Twisted Empyrean'}, char={'cls': 'Warrior', 'level': 80, 'mana': 900, **char})


class Scenarios(Real):
    def test_1_two_hand_mace_attack(self):
        ring = self.ask(self.forge(), 'rare', 'ring1')
        mana = next(m for m in ring['mods'] if m['lines'][0][0].endswith('to maximum Mana'))
        self.assertEqual((mana['cls'], mana['trust']), ('high', 'text'))
        self.assertIn('Twisted Empyrean', mana['affects'])
        self.assertIn(mana['id'], ring['template'])
        self.assertEqual(self.cls(ring, 'Cast Speed'), {'none'})
        fire = next(m for m in ring['mods'] if re.search('Adds .* Fire damage to Attacks', m['lines'][0][0]))
        self.assertIn('Cold olur', fire['why'])                     # Fire -> Cold dönüşümü
        main = self.ask(self.forge(), 'rare', 'main')
        self.assertTrue(self.cls(main, r'^\(.*increased Physical Damage$') <= {'high'})
        self.assertFalse(self.cls(main, r'Spell Damage|to Level of all .*Spell') & {'must', 'high', 'useful'})
        self.assertTrue(any('Mana' in x['line'][0] for x in main['loses']))      # silah çıkarsa Mana ölçeği gider

    def test_1_missing_strength_is_required(self):
        b = self.build('Forge Hammer', main={'base': 'Totemic Greatclub'}, char={'level': 80, 'str': 40})
        self.assertEqual(self.ask(b, 'rare', 'ring1')['mods'][0]['cls'], 'must')
        self.assertEqual(self.cls(self.ask(b, 'rare', 'ring1'), 'to Strength$'), {'must'})
        self.assertNotIn('must', self.cls(self.ask({**b, 'char': {'level': 80}}, 'rare', 'ring1'), 'to Strength$'))      # bilinmeyen, eksik sayılmaz

    def test_2_ice_nova(self):
        b = self.build('Ice Nova', main={'base': 'Attuned Wand'})
        g = self.ask(b, 'rare', 'main')
        self.assertIn('high', self.cls(g, 'more Spell Damage'))
        self.assertTrue(self.cls(g, 'Freeze Buildup') <= {'high', 'useful'} and self.cls(g, 'Freeze Buildup'))
        self.assertFalse(self.cls(self.ask(b, 'rare', 'ring1'), 'to Attacks|Accuracy|Attack Speed') & {'must', 'high', 'useful'})
        v = self.ask(b, 'versus', 'helmet', item={'name': 'The Three Dragons', 'slot': 'helmet'})
        self.assertEqual(v['verdict'], 'clash')
        self.assertNotIn('The Three Dragons', [u['name'] for u in self.ask(b, 'uniques', 'helmet')['rows'] if not u['clash']])

    def test_3_crossbow(self):
        for name in ('Permafrost Bolts', 'Fragmentation Rounds'):
            g = self.ask(self.build(name), 'rare', 'main')
            self.assertEqual(g['key'], 'w_crossbow', name)
            self.assertIn('high', self.cls(g, 'increased Physical Damage|Attack Speed'), name)
            self.assertFalse(self.cls(g, 'Spell') & {'must', 'high', 'useful'}, name)

    def test_4_poison(self):
        b = self.build('Poisonburst Arrow')
        self.assertIn('poison', json.dumps(self.ask(b, 'gear')['main'], ensure_ascii=False).lower())
        g = self.ask(b, 'rare', 'off', kind='o_quiver')
        chance = [m for m in g['mods'] if re.search('chance to Poison|Magnitude of Poison', m['lines'][0][0])]
        for m in chance:
            self.assertIn(m['cls'], ('high', 'useful', 'maybe'))
        ice = self.ask(self.build('Ice Nova'), 'uniques', 'gloves')['rows']
        self.assertFalse([u['name'] for u in ice for p in u['pros'] if re.search(r'Poison', p['line'][0])])      # poison'suz build'e poison artısı yazılmaz

    def test_5_defence_gap_moves(self):
        full = {'level': 80, 'fire': 75, 'cold': 75, 'lightning': 75, 'chaos': 30}
        open_ = self.build('Ice Nova', char={**full, 'fire': 40})
        self.assertIn('high', self.cls(self.ask(open_, 'rare', 'ring1'), 'to Fire Resistance'))
        shut = self.build('Ice Nova', char=full)
        self.assertFalse(self.cls(self.ask(shut, 'rare', 'ring1'), 'to Fire Resistance') & {'must', 'high'})
        self.assertEqual({r['element'] for r in self.ask(shut, 'gear')['spread']['rows']}, {'chaos'})          # üç element hedefte; 30/75 Chaos eksiği plana girer
        ring = {'name': 'R', 'type': 'Rings', 'slot': 'ring', 'part': 'ring1', 'lines': ['+45% to Fire Resistance']}
        a, b = (self.ask(self.build('Ice Nova', items=i), 'gear')['res']['fire']['short'] for i in ([], [ring]))
        self.assertEqual(a - b, 45)

    def test_6_compare(self):
        old = {'name': 'Old', 'type': 'Rings', 'slot': 'ring', 'part': 'ring1', 'lines': ['+40 to maximum Life', '+30% to Fire Resistance']}
        b = self.forge()
        b['loadout']['items'] = [old]
        before = json.dumps(b, sort_keys=True)
        v = self.ask(b, 'versus', 'ring1', item={'name': 'New', 'type': 'Rings', 'lines': ['+120 to maximum Mana', '+20% to Fire Resistance', 'Blah 5 zork']})
        self.assertEqual([x['line'][0] for x in v['gained']], ['+120 to maximum Mana'])
        self.assertEqual([x['line'][0] for x in v['lost']], ['+40 to maximum Life'])
        self.assertEqual(v['moved'][0]['dir'], 'down')
        self.assertEqual([x[0] for x in v['unread']], ['Blah 5 zork'])
        self.assertEqual(json.dumps(b, sort_keys=True), before)      # istek değişmez
        poor = self.ask(self.build('Forge Hammer', main={'base': 'Totemic Greatclub'}, char={'level': 10, 'str': 10}), 'versus', 'main', item={'base': 'Totemic Greatclub'})
        self.assertEqual(poor['verdict'], 'cannot')

    def test_7_availability(self):
        for slot in ('main', 'helmet', 'body', 'ring1', 'amulet', 'belt', 'boots', 'gloves'):
            for level in (None, 20, 82):
                g = self.ask(self.forge(), 'rare', slot, ilvl=level)
                mods = {m['id']: m for m in g['mods']}
                picked = [mods[i] for i in g['template']]
                for affix in 'ps':
                    self.assertLessEqual(sum(m['affix'] == affix for m in picked), g['cap'], slot)
                self.assertEqual(len({m['group'] for m in picked}), len(picked), slot)
                self.assertFalse([m for m in picked if m['locked'] or m['cls'] in ('none', 'clash')], (slot, level))
                for m in picked:
                    self.assertTrue(level is None or m['tiers'][m['pick']['target']]['lvl'] <= level, (slot, level))
        boots, ring = self.ask(self.forge(), 'rare', 'boots'), self.ask(self.forge(), 'rare', 'ring1')
        self.assertTrue(self.cls(boots, 'Movement Speed'))
        self.assertFalse(self.cls(ring, 'Movement Speed'))
        for bad in ('Banana', None, 5, {'a': 1}):
            try:
                self.ask(self.forge(), 'rare', bad)
            except (ValueError, KeyError, TypeError) as error:
                self.assertIsInstance(error, ValueError, bad)

    def test_8_attack_to_spell(self):
        a, b = self.ask(self.build('Forge Hammer'), 'rare', 'gloves'), self.ask(self.build('Ice Nova'), 'rare', 'gloves')
        self.assertTrue(self.cls(a, 'increased Attack Speed') <= {'high', 'useful'} and self.cls(a, 'increased Attack Speed'))
        self.assertEqual(self.cls(b, 'increased Attack Speed'), {'none'})
        self.assertNotEqual(self.ask(self.build('Forge Hammer'), 'rare', 'main')['key'], self.ask(self.build('Ice Nova'), 'rare', 'main')['key'])

    def test_9_trade_ids_are_real_ids(self):
        shape = re.compile(r'^(?:explicit|implicit|fractured|enchant|rune|desecrated|sanctum|skill|pseudo)\.(?:stat_\d+(?:\|\d+)?|pseudo_[a-z_]+)$')
        for slot in ('main', 'ring1', 'body'):
            for m in self.ask(self.forge(), 'rare', slot)['mods']:
                for t in m['tiers']:
                    for i in t['trade']:
                        self.assertRegex(i, shape)


class Accuracy(Real):
    """Mekanik doğruluk turu: kapsam, hareket hızı, olumsuz satırlar, yükseltme sırası, yuvanın işi."""
    RAIN = 'Rain Skills fire an additional Projectile'

    def skill(self, name):
        return next(s for s in server.BENCH.ix.sources.values() if s['kind'] == 'skill' and s['name'] == name)

    def judge(self, build, line, slot='main', **more):
        c = server.GEAR.look({**build, **more})
        return server.GEAR.judge(line, c, 'w_crossbow' if slot == 'main' else slot, False)

    def test_scope_comes_from_the_game_types(self):
        within = server.gearadvisor.linerules.within
        for name, ok in (('Hailstorm Rounds', True), ('Rain of Arrows', True), ('Fragmentation Rounds', False), ('Forge Hammer', False), ('Ice Nova', False)):
            self.assertEqual(not within(self.RAIN, self.skill(name))['miss'], ok, name)
        self.assertEqual(within('(8-12)% increased Melee Damage', self.skill('Rain of Arrows'))['miss'], ['Melee'])
        self.assertEqual(within('(15-25)% increased Area of Effect', self.skill('Ice Nova'))['miss'], [])
        self.assertEqual(within('Triggered Spells deal (12-16)% increased Spell Damage', self.skill('Ice Nova'))['miss'], ['Triggered'])
        self.assertTrue(within('20% increased Damage with Ambushing Skills', self.skill('Ice Nova'))['open'])      # verimizin bilmediği söz: doğrulanamadı

    def test_shared_projectile_tag_is_not_rain(self):
        rain, other = self.judge(self.build('Hailstorm Rounds'), self.RAIN), self.judge(self.build('Fragmentation Rounds'), self.RAIN)
        self.assertEqual((rain['cls'], rain['trust']), ('useful', 'rule'))
        self.assertIn('Rain', rain['why'])
        self.assertEqual(other['cls'], 'none')
        dv = next((u for u in self.ask(self.build('Fragmentation Rounds'), 'uniques', 'main')['rows'] if u['name'] == 'Double Vision'), {'pros': []})
        self.assertNotIn(self.RAIN, [p['line'][0] for p in dv['pros']])
        both = self.judge(self.build('Fragmentation Rounds', 'Hailstorm Rounds'), self.RAIN)
        self.assertEqual((both['cls'], both['affects']), ('maybe', ['Hailstorm Rounds']))

    def test_scope_holds_in_the_shared_engine(self):
        """Aynı cevap Keşfet'in okuyucusunda da verilir."""
        x = server.EXPLORER
        self.assertEqual(x.assess(self.RAIN, self.skill('Fragmentation Rounds'))['helps'], 'no')
        self.assertNotEqual(x.assess('(8-12)% increased Melee Damage', self.skill('Forge Hammer'))['helps'], 'no')
        self.assertEqual(x.assess('(8-12)% increased Melee Damage', self.skill('Rain of Arrows'))['helps'], 'no')

    def test_condition_is_never_certain(self):
        for line in ("(30-40)% increased Damage if you've dealt a Critical Hit Recently", '(30-40)% increased Attack Speed while stationary'):
            row = self.judge(self.build('Forge Hammer'), line, 'gloves')
            self.assertIn(row['cls'], ('useful', 'maybe'), line)
            self.assertIn(row['trust'], ('cond', 'open'), line)

    def test_movement_speed_on_boots(self):
        for goal in ('balanced', 'fast', 'tough', 'boss', 'damage', 'budget'):
            g = self.ask(self.forge(), 'rare', 'boots', gear={'goal': goal})
            self.assertEqual(self.cls(g, 'increased Movement Speed$'), {'high'}, goal)
            mods = {m['id']: m['lines'][0][0] for m in g['mods']}
            self.assertTrue(any('Movement Speed' in mods[i] for i in g['template']), goal)
        first = self.ask(self.forge(), 'rare', 'boots', gear={'goal': 'fast'})['mods'][0]
        self.assertIn('Movement Speed', first['lines'][0][0])
        c = server.GEAR.look(self.forge())
        c['lines'] = [*c['lines'], ('Kural', 'Your Movement Speed is 100% of its base value')]
        self.assertEqual(server.GEAR.judge('30% increased Movement Speed', c, 'boots')['cls'], 'none')

    def test_compare_reads_all_four_directions(self):
        b = self.build('Hailstorm Rounds', main={'name': 'Rampart Raptor'}, char={'level': 80, 'str': 150, 'dex': 150})
        rare = {'name': 'X', 'base': 'Siege Crossbow', 'type': 'Crossbow', 'lines': ['120% increased Physical Damage']}
        v = self.ask(b, 'versus', 'main', item=rare)
        self.assertEqual([r['line'][0] for r in v['relief']], ['30% reduced Reload speed'])      # bedel kalkıyor = kazanç
        self.assertTrue(any('Reload' in r for r in v['reasons']))
        self.assertTrue(any('Bolts fired' in r['line'][0] for r in v['lost']))
        self.assertIn('Strength', [r['name'] for r in v['reqs']])
        back = self.ask(self.build('Hailstorm Rounds', main=rare, char={'level': 80, 'str': 150, 'dex': 150}), 'versus', 'main', item={'name': 'Rampart Raptor'})
        self.assertEqual([r['line'][0] for r in back['worse']], ['30% reduced Reload speed'])
        self.assertNotRegex(json.dumps([v, back]), r'\bDPS\b|\bEHP\b')
        same = self.ask(b, 'versus', 'main', item={'name': 'Rampart Raptor'})
        self.assertFalse(same['relief'] or same['worse'] or same['gained'] or same['lost'])

    def test_compare_says_what_breaks(self):
        b = self.build('Starborn Onslaught', main={'name': 'Twisted Empyrean'}, char={'level': 80, 'mana': 900, 'str': 200})
        v = self.ask(b, 'versus', 'main', item={'base': 'Totemic Greatclub'})
        self.assertTrue(any('Starborn Onslaught' in s for s in v['stops']), v['stops'])
        self.assertTrue(any('Mana' in r['line'][0] for r in v['drops']))
        two = self.build('Ice Nova', 'Rain of Arrows', main={'base': 'Crude Bow'}, char={'level': 80})
        v = self.ask(two, 'versus', 'main', item={'base': 'Attuned Wand'})
        self.assertEqual([r['name'] for r in v['stuck']], ['Rain of Arrows'])

    def test_empty_slots_come_before_worn_uniques(self):
        items = [{'name': 'Whisper of the Brotherhood', 'part': 'ring1', 'slot': 'ring'}]
        g = self.ask(self.build('Hailstorm Rounds', main={'name': 'Double Vision'}, char={'level': 80, 'fire': 40, 'cold': 60, 'lightning': 60, 'chaos': 0}, items=items), 'gear')
        filled = next(i for i, s in enumerate(g['slots']) if s['item'])
        self.assertTrue(all(not s['item'] for s in g['slots'][:filled]) and all(s['item'] for s in g['slots'][filled:]))
        self.assertTrue(all(next(s for s in g['slots'] if s['slot'] == r['slot'])['open'] for r in g['spread']['rows']))
        self.assertTrue(all(s['why'] for s in g['slots']))
        core = next(s for s in g['slots'] if s['slot'] == 'main')
        self.assertEqual(core['level'], 'core')

    def test_full_gear_still_gets_advice(self):
        dull = lambda slot, part: {'name': 'D ' + part, 'type': slot, 'slot': slot, 'part': part, 'lines': ['+20 to maximum Life']}
        items = [dull(s.rstrip('12'), s) for s in ('helmet', 'body', 'gloves', 'boots', 'belt', 'amulet', 'ring1', 'ring2')]
        b = self.build('Ice Nova', items=items, char={'level': 80, 'fire': 0, 'cold': 75, 'lightning': 75, 'chaos': 0})
        g = self.ask(b, 'gear')
        self.assertTrue(g['spread']['rows'])
        locked = self.ask(b, 'gear', gear={'locks': ['helmet', 'body', 'gloves', 'boots', 'belt', 'amulet', 'ring1', 'ring2']})
        self.assertFalse(locked['spread']['rows'])

    def test_no_rare_reason_the_slot_cannot_roll(self):
        for name, slot in (('Hailstorm Rounds', 'main'), ('Forge Hammer', 'main'), ('Ice Nova', 'main'), ('Rain of Arrows', 'main')):
            for u in self.ask(self.build(name), 'uniques', slot)['rows']:
                self.assertNotIn('Direnc', u['rare'], (name, u['name']))

    def test_slot_order_follows_the_job(self):
        for slot, want in (('helmet', 'defence'), ('body', 'defence'), ('boots', 'move'), ('main', 'offence')):
            g = self.ask(self.build('Rain of Arrows'), 'rare', slot)
            first = next(m for m in g['mods'] if m['cls'] == 'high' and not (m['kind'] == 'offence' and m['trust'] == 'text'))
            self.assertEqual(first['kind'], want, slot)
            self.assertTrue(g['job'])

    def test_ten_builds(self):
        """Her senaryoda bütün ekranlar açılır, hedef şablon kurallara uyar ve ana skill'e uymayan satır yüksek öncelik almaz."""
        ghost = next(n for n in ('Skeletal Warrior', 'Skeletal Sniper', 'Skeletal Arsonist') if n in self.gem)
        cases = {'crossbow': (self.build('Fragmentation Rounds', main={'name': 'Rampart Raptor'}), r'Spell Damage|Cast Speed|Melee Damage'), 'cold attack': (self.forge(), r'Spell Damage|Cast Speed|with Bows?'),
                 'spell': (self.build('Ice Nova', main={'base': 'Attuned Wand'}), r'to Attacks|Attack Speed|Accuracy'), 'poison': (self.build('Poisonburst Arrow'), r'Spell Damage|Melee Damage'), 'minion': (self.build(ghost), r'damage to Attacks|^\S+ increased Attack Speed'),
                 'mana': (self.forge(mana=2000), r'Cast Speed'), 'es': (self.build('Ice Nova', items=[{'base': 'Hexer\'s Robe', 'part': 'body', 'slot': 'body'}]), r'Attack Speed'),
                 'unique': (self.build('Hailstorm Rounds', main={'name': 'Double Vision'}, items=[{'name': 'Whisper of the Brotherhood', 'part': 'ring1', 'slot': 'ring'}]), r'Spell Damage'),
                 'empty': (self.build('Rain of Arrows'), r'Spell Damage|Melee Damage'), 'short': (self.build('Forge Hammer', main={'base': 'Totemic Greatclub'}, char={'level': 80, 'str': 20}), r'Cast Speed')}
        for name, (b, never) in cases.items():
            g = self.ask(b, 'gear')
            self.assertTrue(g['slots'] and all(s['why'] for s in g['slots']), name)
            for slot in ('main', 'gloves', 'boots', 'ring1'):
                r = self.ask(b, 'rare', slot)
                self.assertFalse(self.cls(r, never) & {'must', 'high', 'useful'}, (name, slot))
                mods = {m['id']: m for m in r['mods']}
                for affix in 'ps':
                    self.assertLessEqual(sum(mods[i]['affix'] == affix for i in r['template']), r['cap'], (name, slot))
            self.assertIsNotNone(self.ask(b, 'uniques', 'ring1'), name)
        self.assertEqual(self.ask(cases['short'][0], 'gear')['slots'][0]['level'], 'block')
        self.assertTrue(any(x['what'] == 'need' for x in self.ask(cases['short'][0], 'gear')['spread']['rows']))
        self.assertIn('es', self.ask(cases['es'][0], 'gear')['guards'])
        self.assertIn('high', self.cls(self.ask(cases['mana'][0], 'rare', 'ring1'), 'to maximum Mana$'))


class Rules(Real):
    def test_type_conversion_is_not_an_increase(self):
        rows = self.ask(self.forge(), 'uniques', 'ring1')['rows']
        for u in rows:
            self.assertFalse([p for p in u['pros'] if 'Converted to' in p['line'][0]], u['name'])

    def test_locked_and_banned(self):
        g = self.ask(self.forge(), 'gear', gear={'locks': ['main']})
        self.assertTrue(next(s for s in g['slots'] if s['slot'] == 'main')['locked'])
        first = self.ask(self.forge(), 'uniques', 'ring1')['rows'][0]['name']
        self.assertNotIn(first, [u['name'] for u in self.ask(self.forge(), 'uniques', 'ring1', gear={'ban': [first]})['rows']])

    def test_unknown_is_not_zero(self):
        g = self.ask(self.build('Ice Nova', char={}), 'gear')
        self.assertTrue(g['unknown'])
        self.assertFalse(g['spread']['sure'])

    def test_no_dps_no_score_and_both_languages(self):
        for lang in ('tr', 'en'):
            b = {**self.forge(), 'lang': lang}
            text = json.dumps([self.ask(b, 'gear'), self.ask(b, 'rare', 'ring1'), self.ask(b, 'uniques', 'ring1')], ensure_ascii=False)
            self.assertNotRegex(text, r'\bDPS\b|\bEHP\b|"score"')
            if lang == 'en':
                self.assertNotRegex(text, r'[ığşİĞŞ]')

    def test_every_loose_guide_opens(self):
        for x in self.ask(self.forge(), 'gear')['loose']:
            self.assertTrue(self.ask(self.forge(), 'rare', x['key'])['mods'], x['key'])

    def test_minion_build_ignores_your_attack_lines(self):
        name = next(n for n in ('Skeletal Warrior', 'Skeletal Sniper', 'Skeletal Arsonist') if n in self.gem)
        g = self.ask(self.build(name), 'rare', 'ring1')
        self.assertFalse(self.cls(g, r'damage to Attacks') & {'must', 'high', 'useful'})

    def test_independent_branches_are_one_condition(self):
        """Ice Nova + Concussive Trap: Ignite hiçbir ekranda zorunlu değildir (Atölye'nin koşul satırı dahil)."""
        for lang, word in (('tr', 'ya da'), ('en', ' or ')):
            r = server.BENCH.analyse({**self.build('Ice Nova', 'Concussive Trap'), 'lang': lang})
            when = r['skills'][1]['when']
            self.assertNotIn('Ignite', when)
            self.assertTrue(any('Ignite' in w and 'Freeze' in w and word in w for w in when), when)
            self.assertFalse([c for c in r['checks'] if c['state'] == 'missing' and 'Ignite' in json.dumps(c, ensure_ascii=False)])
            ids = [f'gem:{self.gem[n]}' for n in ('Ice Nova', 'Concussive Trap')]
            idea = server.EXPLORER.handle({'op': 'idea', 'lang': lang, 'id': '~'.join(ids), 'filters': {'skill': [self.gem['Ice Nova']]}})
            row = next(m for m in idea['missing'] if m.get('name') == 'Ignite')
            self.assertTrue(row['optional'], row)


if __name__ == '__main__':
    unittest.main()
