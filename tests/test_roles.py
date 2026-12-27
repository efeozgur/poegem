"""Kaynak neden isteniyor (linerules.demand -> fact['role']): zorunlu, isteğe bağlı, cooldown'ı atlatan, hasar koşulu, tetik, harcama.  python -m unittest tests.test_roles
Kurallarda skill adı yoktur; buradaki adlar yalnız örnek build'lerdir."""
import json
import re
import unittest
from pathlib import Path

import conditions
import linerules
from tests.test_gate import GEM, build, s, see

BOW = {'main': {'base': 'Crude Bow'}, 'char': {'cls': 'Ranger'}}
IX = s.BENCH.ix
facts = lambda name, event: [f for f in IX.sources['gem:' + GEM[name]]['facts'] if f['event'] == event and f['rel'] in ('consumes', 'requires')]
roles = lambda name, event: {f['role'] for f in facts(name, event)}


def damage(*skills, **kw):
    return s.DAMAGE.handle({**build(*skills, **{**BOW, **kw}), 'op': 'damage'})


def look(*skills, **kw):
    return s.BENCH.analyse(build(*skills, **{**BOW, **kw}))


class Phrases(unittest.TestCase):
    """Bütün cümle okunur: aynı kaynak adı altı ayrı anlama gelebilir."""
    ROWS = (
        ('bypass', 'frenzy', 'consumes', "This Skill's cooldown can be bypassed by expending a Frenzy Charge."),
        ('bypass', 'rage', 'consumes', 'Supported Warcries spend 20 Rage to bypass their Cooldown, instead of an Endurance Charge'),
        ('optional', 'cold_infusion', 'consumes', 'Consumes a Cold Infusion if possible to leave a patch of Chilled Ground.'),
        ('optional', 'frenzy', 'consumes', 'Consumes a Frenzy Charge if you have one to explode immediately, dealing more damage.'),
        ('optional', 'frenzy', 'consumes', 'May consume a Frenzy Charge to repeat.'),
        ('optional', 'power', 'consumes', 'When consuming a Power Charge, gain additional Projectiles if you have any.'),
        ('optional', 'power', 'consumes', 'Consuming a Power Charge creates additional images.'),
        ('optional', 'power', 'consumes', 'Consumes Power Charges to perform additional teleporting Strikes on nearby enemies.'),
        ('optional', 'rage', 'consumes', 'Channelling ends after a short amount of time but can be prolonged by spending Rage.'),
        ('required', 'frenzy', 'consumes', 'Requires 1 Frenzy Charge to use this Skill'),
        ('required', 'frenzy', 'consumes', 'Consume all Frenzy Charges to perform a gigantic spear thrust that Knocks Back enemies.'),
        ('required', 'power', 'consumes', 'Can only be used while you have maximum Power Charges.'),
        ('required', 'glory', 'requires', 'When you have maximum Glory, you may use this Skill.'),
        ('required', 'glory', 'requires', 'Requires 100 Glory to use'),
        ('spend', 'freeze', 'consumes', 'Consumes Freeze on Hit to cause an icy blast'),
        ('damage', 'freeze', 'consumes', 'Consumes Freeze on enemies to deal 40% more Damage'),
        ('damage', 'pin', 'requires', '100% more damage against Immobilised enemies'),
        ('trigger', 'freeze', 'requires', 'While active, grants you a Frenzy Charge when you Freeze, Electrocute or Pin an enemy.'),
        ('generate', 'frenzy', 'produces', 'Gain a Frenzy Charge when you Freeze an enemy'),
        ('open', 'frenzy', 'consumes', 'Consumes a Frenzy Charge.'),
        ('spend', 'endurance', 'consumes', 'Recover 3% of maximum Life for each Endurance Charge consumed'),
        ('trigger', 'stun', 'triggers_on', 'Triggers when you Heavy Stun an enemy'),
    )

    def test_each_sentence(self):
        for role, event, rel, line in self.ROWS:
            self.assertEqual(linerules.demand(line, event, rel), role, line)

    def test_a_modifier_of_the_cost_is_not_a_requirement(self):
        self.assertNotEqual(linerules.demand('Supported Skills require 50% less Glory to use', 'glory', 'requires'), 'required')

    def test_requirement_of_another_resource_does_not_spread(self):
        lines = ['Requires 100 Glory to use', 'Consumes all Endurance Charges to increase Warcry duration by 50% per charge']
        self.assertEqual(linerules.demand(lines[1], 'endurance', 'consumes', lines), 'optional')

    def test_requirement_written_in_another_line_counts(self):
        lines = ['Consumes your Frenzy Charges to teleport to enemies around you.', 'Requires 1 Frenzy Charge to use this Skill']
        self.assertEqual(linerules.demand(lines[0], 'frenzy', 'consumes', lines), 'required')


class Database(unittest.TestCase):
    """Bütün skill ve support'lar."""

    def test_every_fact_has_one_known_role(self):
        for x in IX.sources.values():
            for f in x['facts']:
                if f['rel'] in ('consumes', 'requires', 'triggers_on', 'fills'):
                    self.assertIn(f.get('role'), linerules.DEMANDS, (x['name'], f['line']))

    def test_soft_words_are_never_a_requirement(self):
        soft = re.compile(r'can be bypassed|if possible|if able|\bmay (?:also )?consume|if you have (?:one|any)|\bcan (?:also )?(?:consume|spend|expend)\b', re.I)
        hard = re.compile(r'\b[Rr]equires? (?:at least )?[\d(]|only be used|cannot be used')
        seen = 0
        for x in IX.sources.values():
            whole = '\n'.join(x.get('text') or [])
            for f in x['facts']:
                said = f.get('said') or f['line']
                if f['rel'] in ('consumes', 'requires') and soft.search(said) and not hard.search(whole):
                    seen += 1
                    self.assertFalse(conditions.needed(f), (x['name'], f['event'], said))
        self.assertGreater(seen, 40)

    def test_every_cooldown_bypass_in_the_game_data(self):
        found = 0
        for g in s.gems.values():
            lines = '\n'.join(server_text(g))
            x = IX.sources.get('gem:' + g['id'])
            if x and re.search(r'cooldown can be bypassed', lines):
                mine = [f for f in x['facts'] if f['rel'] == 'consumes' and 'bypass' in (f.get('said') or '')]
                self.assertTrue(mine, g['name'])
                self.assertEqual({f['role'] for f in mine}, {'bypass'}, g['name'])
                self.assertFalse([f for f in mine if conditions.lost(x, f)], g['name'])
                found += 1
        self.assertGreaterEqual(found, 7)

    def test_hard_requirements_stay(self):
        for name, event in (('Eviscerate', 'frenzy'), ("Wind Serpent's Fury", 'frenzy'), ('Echoing Strikes', 'frenzy'), ('Slicing Winds', 'frenzy'), ('Charged Staff', 'power'), ('Ancestral Warrior Totem', 'endurance'), ('Volatile Dead', 'corpse'), ('Skyfall', 'glory'), ('War Banner', 'glory')):
            self.assertEqual(roles(name, event), {'required'}, name)
        for name, event in (('Barrage', 'frenzy'), ('Falling Thunder', 'power'), ('Flicker Strike', 'power'), ('Bonestorm', 'power'), ('Rain of Arrows', 'frenzy'), ('Lightning Spear', 'frenzy'), ('Molten Crash', 'rage'), ('Arc', 'lightning_infusion')):
            self.assertEqual(roles(name, event), {'optional'}, name)

    def test_either_resource_is_enough(self):
        self.assertIn({'power', 'endurance'}, [set(e) for e in conditions.must(IX.sources['gem:' + GEM['Spell Totem']])])

    def test_one_reader_and_no_names(self):
        root = Path(conditions.__file__).parent
        names = [g['name'] for g in s.gems.values() if ' ' in g['name']]
        code = (root / 'linerules.py').read_text(encoding='utf-8')
        block = re.sub(r'#.*', '', code[code.index('# ---------- kaynak neden isteniyor'):code.index('def forbids(')])
        self.assertFalse([n for n in names if n in block])
        for path in root.glob('*.py'):                      # "if possible", "bypass" kararını başka modül vermez
            if path.name not in ('linerules.py', 'scalerules.py'):          # scalerules: satır koşullu mu (katman sorusu), kaynağın rolü değil
                text = re.sub(r'#.*', '', path.read_text(encoding='utf-8'))
                self.assertNotRegex(text, r're\.(?:compile|search)\([^\n]*(?:if possible|be bypassed)', path.name)


def server_text(gem):
    import synergy
    return synergy.texts(gem)


class IceTippedArrows(unittest.TestCase):
    """Kullanıcının zorunlu senaryoları."""
    SAYS = ('Ice-Tipped Arrows normal cooldown süresiyle kullanılabilir. Frenzy Charge üreterek cooldown süresini atlayabilir ve skill\'i daha sık kullanabilirsin.', 'Ice-Tipped Arrows works on its normal cooldown. Generate Frenzy Charge to skip the cooldown and use the skill more often.')

    def test_works_without_frenzy(self):
        for lang, says in zip(('tr', 'en'), self.SAYS):
            r, a = damage('Lightning Arrow', 'Ice-Tipped Arrows', lang=lang), look('Lightning Arrow', 'Ice-Tipped Arrows', lang=lang)
            self.assertEqual(r['chains']['broken'], [])
            self.assertFalse([x for x in r['limits'] if 'Ice-Tipped' in x['title'] or 'Frenzy' in x['title'] + x['text']])
            self.assertEqual([p['text'] for p in r['chains']['perks']], [says])
            row = next(x for x in a['skills'] if x['name'] == 'Ice-Tipped Arrows')
            self.assertEqual((row['status'], row['avail']['state'], row['when'], [p['text'] for p in row['perks']]), ('yes', 'ready', [], [says]))
            self.assertFalse([w for w in a['warnings'] if w['level'] != 'info'])
            self.assertFalse((a['loop'] or {}).get('missing'))

    def test_damage_is_still_calculated_and_the_same(self):
        hit = lambda r: {c['name']: (c['types'], c['calc']['hit']) for c in r['comps']}
        without, with_ = hit(damage('Lightning Arrow', 'Ice-Tipped Arrows')), hit(damage('Lightning Arrow', 'Ice-Tipped Arrows', 'Combat Frenzy'))
        self.assertGreater(without['Ice-Tipped Arrows'][1][1], 0)
        self.assertEqual(without['Ice-Tipped Arrows'], with_['Ice-Tipped Arrows'])          # daha sık kullanmak vuruşu büyütmez; uydurma artış yok

    def test_supports_keep_working(self):
        fit = lambda *more: [(x['name'], x['fit'], x['bad']) for row in look('Ice-Tipped Arrows', *more, supports=('Cold Exposure',))['skills'] if row['name'] == 'Ice-Tipped Arrows' for x in row['supports']]
        self.assertEqual(fit(), fit('Combat Frenzy'))
        self.assertTrue(fit() and fit()[0][1] not in ('no', 'wasted', 'off') and not fit()[0][2])
        chains = damage('Ice-Tipped Arrows', supports=('Cold Exposure',))['chains']
        self.assertEqual(chains['broken'], [])
        self.assertIn(['Ice-Tipped Arrows', 'Freeze', 'Cold Exposure'], [[x['name'] for x in c['steps']] for c in chains['list']])

    def test_combat_frenzy_gives_the_bypass(self):
        r, a = damage('Lightning Arrow', 'Ice-Tipped Arrows', 'Combat Frenzy'), look('Lightning Arrow', 'Ice-Tipped Arrows', 'Combat Frenzy')
        perk = r['chains']['perks'][0]
        self.assertEqual((perk['role'], perk['on'], perk['makers']), ('bypass', True, ['Combat Frenzy']))
        self.assertIn('daha sık', perk['text'])
        self.assertNotRegex(perk['text'], r'\d|DPS')                                        # doğrulanamayan sıklık ya da hasar sayısı yok
        self.assertTrue(any(x.get('skips') for c in r['chains']['list'] for x in c['steps']))
        self.assertTrue([e for e in a['graph']['edges'] if e['to'] == 'Ice-Tipped Arrows' and 'cooldown' in e['why']])
        self.assertTrue(next(x for x in a['skills'] if x['name'] == 'Ice-Tipped Arrows')['perks'][0]['on'])

    def test_removing_combat_frenzy_does_not_disable_it(self):
        before, after = build('Lightning Arrow', 'Ice-Tipped Arrows', 'Combat Frenzy', **BOW), build('Lightning Arrow', 'Ice-Tipped Arrows', **BOW)
        got = s.DAMAGE.handle({'op': 'damagetry', 'lang': 'tr', 'before': before, 'after': after})
        row = next(p for p in got['parts'] if p['name'] == 'Ice-Tipped Arrows')
        self.assertEqual((row['change'], got['invalid'], got['chains']['broken']), ('same', '', []))

    def test_explore_and_index_agree(self):
        me = 'gem:' + GEM['Ice-Tipped Arrows']
        self.assertTrue(s.EXPLORER.spare(me, 'frenzy'))
        self.assertEqual(conditions.asks(IX.sources[me]), [])
        edge = [x for x in s.EXPLORER.links(me, 'tr') if x['to'] == me and x['from'] == 'e:frenzy']
        self.assertEqual({x['role'] for x in edge}, {'bypass'})
        self.assertEqual(next(g for g in json.loads(s.INDEX_BODY) if g['id'] == GEM['Ice-Tipped Arrows'])['spare'], {'frenzy': 'bypass'})


class ChargeProfusion(unittest.TestCase):
    """Ice Shot -> Freeze -> Combat Frenzy -> Frenzy Charge -> Ice-Tipped Arrows ve Charge'ı çoğaltan support."""

    def load(self, *sup, at=1, lang='tr'):
        b = build('Ice Shot', 'Combat Frenzy', 'Ice-Tipped Arrows', lang=lang, **BOW)
        b['skills'][at]['supports'] = [GEM[n] for n in sup]
        return b

    def perk(self, b):
        return s.DAMAGE.handle({**b, 'op': 'damage'})['chains']['perks'][0]

    def test_whole_chain(self):
        r = s.DAMAGE.handle({**self.load(), 'op': 'damage'})
        self.assertIn(['Ice Shot', 'Freeze', 'Combat Frenzy', 'Frenzy Charge', 'Ice-Tipped Arrows'], [[x['name'] for x in c['steps']] for c in r['chains']['list']])
        self.assertEqual(self.perk(self.load())['notes'], ['Combat Frenzy: Freeze ya da Electrocute ya da Pin / Immobilise olunca verir, en sık 6,3 saniyede bir (gem seviyesi 18).'])
        b = self.load()
        b['skills'][1]['level'] = 0                                                         # seviye yazılmadıysa seviye 1'in sayısı verilmez
        self.assertIn('seviyeyi yazmadın', self.perk(b)['notes'][0])

    def test_extra_charges_are_told_with_the_text_numbers(self):
        notes = self.perk(self.load('Charge Profusion II'))['notes']
        self.assertEqual(len(notes), 3)
        self.assertIn('%30', notes[1])
        self.assertTrue('%15' in notes[2] and 'rastgele' in notes[2] and 'olmayabilir' in notes[2])
        self.assertIn('30% chance', self.perk(self.load('Charge Profusion II', lang='en'))['notes'][1])

    def test_only_on_the_skill_that_makes_the_charge(self):
        self.assertEqual(len(self.perk(self.load('Charge Profusion II', at=2))['notes']), 1)

    def test_no_damage_or_frequency_is_invented(self):
        hits = lambda b: [(c['name'], c['calc'].get('hit')) for c in s.DAMAGE.handle({**b, 'op': 'damage'})['comps']]
        self.assertEqual(hits(self.load()), hits(self.load('Charge Profusion II')))
        self.assertNotRegex(self.perk(self.load('Charge Profusion II'))['text'], r'\d|DPS')

    def test_the_support_is_useful_there(self):
        row = next(x for x in s.BENCH.analyse(self.load('Charge Profusion II'))['skills'] if x['name'] == 'Combat Frenzy')
        self.assertEqual([x['fit'] for x in row['supports']], ['works'])


class ItemSkills(unittest.TestCase):
    """Eşyanın verdiği skill de aynı kuralla okunur."""

    def broken(self, name):
        return [(x['name'], x['level']) for x in s.DAMAGE.handle({**build('Arc', main={'name': name}), 'op': 'damage'})['chains']['broken']]

    def test_optional_resource_does_not_switch_the_item_off(self):
        for name in ('Dusk Vigil', 'Fury of the King', 'Candlemaker', 'Earthbound'):
            self.assertEqual(self.broken(name), [], name)
        self.assertFalse([w for w in s.BENCH.analyse(build('Lightning Spear', main={'name': 'Riptide'}))['warnings'] if w['code'] == 'no_source' and 'frenzy' in w['events']])

    def test_required_resource_is_told_once(self):
        self.assertEqual(self.broken('Twisted Empyrean'), [('Starborn Onslaught', 'stop')])

    def test_a_cheaper_cost_is_not_a_need(self):
        got = s.DAMAGE.handle({**build('War Banner', supports=("Daresso's Passion",)), 'op': 'damage'})['chains']['broken']
        self.assertEqual([(x['name'], x['level']) for x in got], [('War Banner', 'stop')])


class Component(unittest.TestCase):
    def test_a_condition_of_one_part_does_not_close_the_skill(self):
        r = damage('Glacial Bolt', main={'base': 'Siege Crossbow'}, char={'cls': 'Mercenary'})
        parts = {c['name']: c for c in r['comps']}
        self.assertTrue(parts['Glacial Bolt · Wall']['when'])
        self.assertFalse(parts['Glacial Bolt · Projectile']['when'])
        self.assertEqual((r['chains']['broken'], r['off']), ([], []))


class RealRequirement(unittest.TestCase):
    SPEAR = {'main': {'base': 'Hardwood Spear'}, 'char': {'cls': 'Huntress'}}

    def test_warned_when_nothing_makes_it(self):
        r, a = damage("Wind Serpent's Fury", **self.SPEAR), look("Wind Serpent's Fury", **self.SPEAR)
        self.assertEqual([(x['level'], x['event']) for x in r['chains']['broken']], [('stop', 'frenzy')])
        self.assertTrue([x for x in r['limits'] if 'boşta: Frenzy Charge yok' in x['title']])
        self.assertTrue(a['loop']['suggested'] or a['loop']['missing'])                       # kaynağı dolduracak parça henüz seçili değil
        self.assertEqual(a['verdict'], 'missing')
        self.assertTrue([w for w in a['warnings'] if w['code'] == 'no_source' and w['level'] == 'conditional'])

    def test_no_warning_when_it_is_made(self):
        r = damage("Wind Serpent's Fury", 'Combat Frenzy', **self.SPEAR)
        self.assertNotIn("Wind Serpent's Fury", [x['name'] for x in r['chains']['broken']])
        loop = look("Wind Serpent's Fury", 'Combat Frenzy', **self.SPEAR)['loop']
        self.assertEqual((loop['missing'], loop['suggested']), ([], False))
        self.assertIn(('Combat Frenzy', 'Frenzy Charge'), [(e['from'], e['to']) for e in loop['edges']])

    def test_optional_spender_is_not_warned(self):
        r = damage('Lightning Spear', **self.SPEAR)
        self.assertEqual(r['chains']['broken'], [])
        self.assertEqual({p['role'] for p in r['chains']['perks'] if p['by'] == 'Lightning Spear'}, {'optional'})

    def test_a_support_that_swaps_the_resource(self):
        rows = look('Seismic Cry', supports=('Enraged Warcry I',), main={'base': 'Oak Greathammer'}, char={'cls': 'Warrior'})['skills'][0]['perks']
        self.assertEqual([(p['event'], p['role'], p['by']) for p in rows], [('rage', 'bypass', 'Seismic Cry')])


class StillTrue(unittest.TestCase):
    """Önceki uyumluluk kapısı."""

    def test_redemption_and_ammunition(self):
        got = see('main', {'name': 'Redemption'}, 'Glacial Bolt')
        self.assertEqual((got['status'], got['invalid']), ('blocked', True))

    def test_lost_bypass_never_blocks_an_item(self):
        for lost in ('Cannot gain Frenzy Charges', 'You cannot gain Frenzy Charges'):
            got = see('body', {'name': 'Deneme', 'base': 'Rusted Cuirass', 'lines': [lost]}, 'Lightning Arrow', 'Ice-Tipped Arrows', **BOW)
            self.assertFalse(got['critical'] and [x for x in got.get('chains') or [] if x['name'] == 'Ice-Tipped Arrows'])


if __name__ == '__main__':
    unittest.main()
