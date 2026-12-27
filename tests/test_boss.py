"""Tek hedef (Rare / Boss) analizi (boss.py, bossrules.py): kullanıcının zorunlu regresyonları.  python -m unittest tests.test_boss
Ekran, paylaşma ve mobil tarafı tests/bench.test.js ile tarayıcı denemesindedir."""
import copy
import json
import re
import time
import unittest

import bossrules
import server
from tests.test_scaling import Scale, arm, part

B, D = server.BOSS, server.DAMAGE
BOW = {'base': 'Gemini Bow'}


class Boss(Scale):
    def make(self, *skills, level=16, **kw):
        kw.setdefault('char', {'level': 80, 'cls': 'Ranger', 'points': 60})
        return super().make(*skills, level=level, **kw)

    def look(self, b, scene='boss', **foe):
        return B.handle({**b, 'op': 'boss', 'scene': scene, 'foe': foe})

    def lead(self, r):
        return next(p for p in r['parts'] if p['lead'])

    def mech(self, r, who, key=None):
        return [m for m in r['mechs'] if m['from'] == who and key in (None, m['key'])]


class Mandatory(Boss):
    """Şartnamenin 15. bölümü."""

    def test_ice_shot_drillneck(self):
        with_, without = self.make('Ice Shot', main=BOW, off={'name': 'Drillneck'}), self.make('Ice Shot', main=BOW, off={'base': 'Penetrating Quiver'})
        r, plain = self.look(with_), self.look(without)
        self.assertEqual(self.lead(r)['mean'], self.lead(plain)['mean'])                    # delme bonusu koşulsuz çarpan değildir
        rows = self.mech(r, 'Drillneck')
        self.assertTrue(any(m['clear'] == 'good' and m['lone'] == 'none' for m in rows))      # Pierce: harita
        self.assertTrue(any(m['key'] == 'pierced' and m['lone'] == 'part' for m in rows))
        self.assertTrue(any('Pierced' in x['line'][0] for x in self.lead(r)['cond']))

    def test_ice_shot_lioneyes_glare(self):
        r = self.look(self.make('Ice Shot', main={'name': "Lioneye's Glare"}))
        p = self.lead(r)
        self.assertEqual((p['hits']['n'], p['hits']['shots']), (1, 0))                       # Repeat, ek mermi değildir
        self.assertTrue(any('Repeat' in n and 'ek mermi değildir' in n for n in p['hits']['notes']))
        self.assertEqual(self.mech(r, "Lioneye's Glare", 'alone')[0]['lone'], 'part')
        self.assertAlmostEqual(p['dps'], p['after'] * p['rate'], delta=p['dps'] * 0.01)       # tekrar sayıya girmedi

    def test_ice_shot_finds_snipe(self):
        r = self.look(self.make('Ice Shot', main=BOW))
        x = next(c for c in r['combos']['list'] if c['name'] == 'Snipe')
        link = x['links'][0]
        self.assertEqual((link['from'], link['to'], link['eats']), ('Ice Shot', 'Snipe', True))
        text = ' '.join(x['needs'])
        for word in ('Perfect Timing', 'Channelling', 'birikmesi'):
            self.assertIn(word, text)
        self.assertEqual([s['do'] for s in x['steps']], ['hit', 'pay', 'back'])
        self.assertTrue(all(p['missing'] for p in x['parts']))                                # basılı tutma süresi bilinmez: DPS yok

    def test_combinations_are_general(self):
        """Aynı motor, başka silah ve hasar türünde de kendi bağını bulur; hiçbir ad kodda yazmaz."""
        r = self.look(self.make('Lightning Arrow', main=BOW))
        self.assertTrue(any(l['event'] == 'Shock' and l['eats'] for c in r['combos']['list'] for l in c['links']))
        self.assertNotIn('Snipe', [c['name'] for c in r['combos']['list']])
        for name in ('boss.py', 'bossrules.py'):
            code = (server.ROOT / name).read_text(encoding='utf-8')
            names = {g['name'] for g in server.gems.values() if len(g['name']) > 5 and ' ' in g['name']} | {k[7:] for k in server.BENCH.ix.sources if k.startswith('unique:')} | {'Snipe', 'Salvo', 'Barrage'}
            self.assertEqual([n for n in names if re.search(rf'\b{re.escape(n)}\b', code)], [], name)

    def test_multishot(self):
        base, b = self.make('Ice Shot', main=arm('Heavy Bow')), self.make('Ice Shot', main=arm('Heavy Bow'), sup=('Multishot I',))
        was, r = self.lead(self.look(base)), self.look(b)
        p, m = self.lead(r), next(m for m in r['supports']['mine'] if m['name'] == 'Multishot I')
        self.assertEqual((p['hits']['shots'], p['hits']['n']), (3, 1))
        self.assertEqual((m['hit'], m['speed'], m['all']), (-35.0, -20.0, -48.0))             # iki ceza da duruyor
        self.assertAlmostEqual(p['mean'] / was['mean'], 0.65, delta=0.01)
        self.assertAlmostEqual(p['rate'] / was['rate'], 0.8, delta=0.02)
        self.assertLess(p['dps'], was['dps'])
        self.assertEqual(r['limits'][0]['key'], 'support')

    def test_ice_tipped_arrows_and_combat_frenzy(self):
        b = self.make('Ice Shot', 'Ice-Tipped Arrows', main=BOW)
        r = self.look(b)
        self.assertFalse(r['off'])                                                            # Frenzy Charge yokken de çalışır
        both = self.look(self.make('Ice Shot', 'Ice-Tipped Arrows', 'Combat Frenzy', main=BOW))
        step = next(s for s in both['rotation'] if s['name'] == 'Ice-Tipped Arrows')
        self.assertEqual(step['do'], 'boost')
        self.assertNotIn('Frenzy', step['text'])                                              # şart gibi yazılmaz
        cool = lambda x: [p['cap'] for p in x['parts'] if p['name'].startswith('Ice-Tipped')]
        self.assertEqual(cool(r), cool(both))                                                 # cooldown kısalmaz

    def test_glacial_bolt_parts(self):
        r = self.look(self.make('Glacial Bolt', 'Herald of Ice', level=12, sup=('Splintering Ice',), main={'name': 'Rampart Raptor'}, char={'level': 70, 'cls': 'Huntress'}))
        by = {p['name']: p for p in r['parts']}
        self.assertTrue({'Glacial Bolt · Projectile', 'Glacial Bolt · Wall', 'Splintering Ice'} <= set(by))
        self.assertTrue(by['Glacial Bolt · Wall']['hits']['second'] and by['Splintering Ice']['hits']['second'])
        self.assertTrue(by['Splintering Ice']['hit'])                                         # gem seviyesi aktarılıyor
        self.assertIsNone(by['Glacial Bolt · Wall']['dps'])

    def test_redemption_blocks_ammunition(self):
        before = self.make('Glacial Bolt', level=12, main={'name': 'Rampart Raptor'}, char={'level': 80, 'cls': 'Mercenary'})
        after = copy.deepcopy(before)
        after['loadout']['main'] = {'name': 'Redemption'}
        r = self.look(after)
        self.assertIn('stop', r)
        x = B.handle({'op': 'bosstry', 'lang': 'tr', 'scene': 'boss', 'before': before, 'after': after})
        self.assertTrue(x['invalid'])
        self.assertIsNone(x['foe']['ratio'])

    def test_innervate_is_no_electrocute_source(self):
        r = self.look(self.make('Lightning Arrow', main=BOW, sup=('Innervate',)))
        self.assertNotIn('Electrocute', json.dumps([r['combos'], r['rotation'], r['roles']], ensure_ascii=False))


class Honest(Boss):
    def test_missing_level_gives_no_number(self):
        r = self.look(self.make('Ice Shot', level=0, main=BOW))
        p = self.lead(r)
        self.assertTrue(p['missing'])
        self.assertEqual((p['mean'], p['after'], p['dps'], p['conf']), (None, None, None, 'open'))

    def test_missing_weapon_numbers(self):
        r = self.look(self.make('Ice Shot', main={'name': 'Silah', 'base': '', 'type': 'Bow', 'lines': []}))
        self.assertTrue(r.get('stop') or self.lead(r)['dps'] is None and self.lead(r)['missing'])

    def test_empty_build(self):
        r = self.look({'lang': 'tr', 'loadout': {}, 'char': {}, 'skills': [], 'nodes': []})
        self.assertTrue(r['stop'])

    def test_no_class_no_routes(self):
        r = self.look(self.make('Ice Shot', main=BOW, char={'level': 80}))
        self.assertEqual(r['ways']['list'], [])
        self.assertIn('Sınıfını seç', r['ways']['none'])

    def test_minion_has_no_number(self):
        b = self.make('Skeletal Sniper', level=12, main={'base': 'Rattling Sceptre'}, char={'level': 80, 'cls': 'Witch'})
        r = self.look(b)
        self.assertTrue(r.get('stop') or self.lead(r)['dps'] is None and self.lead(r)['missing'])

    def test_channelling_has_no_rate(self):
        p = self.lead(self.look(self.make('Snipe', main=BOW)))
        self.assertIsNone(p['rate'])
        self.assertIsNone(p['dps'])
        self.assertTrue(p['after'])

    def test_usage_condition_and_cooldown_supports(self):
        plain = self.lead(self.look(self.make('Ice Shot', main=BOW)))
        slow = self.lead(self.look(self.make('Ice Shot', main=BOW, sup=('Hourglass',))))
        self.assertEqual((slow['rate'], slow['cap']), (0.1, 'cooldown'))
        self.assertLess(slow['dps'], plain['dps'])
        held = self.lead(self.look(self.make('Ice Shot', main=BOW, sup=('Hit and Run',))))
        self.assertIsNone(held['rate'])
        self.assertTrue(any('10' in m for m in held['missing']))

    def test_on_kill_does_nothing_on_a_boss(self):
        r = self.look(self.make('Ice Shot', 'Herald of Ice', main=BOW, items=[part('gloves', 'Recover 3% of maximum Life on Kill', '20% increased Damage if you\'ve Killed Recently')]))
        self.assertTrue([m for m in r['mechs'] if m['key'] == 'kill' and m['lone'] == 'none' and m['clear'] == 'good'])
        self.assertTrue([m for m in r['mechs'] if m['from'] == 'Herald of Ice' and m['lone'] == 'none'])

    def test_spirit_and_attributes_are_said(self):
        r = self.look(self.make('Ice Shot', 'Combat Frenzy', 'Herald of Ice', main=BOW, char={'level': 80, 'cls': 'Ranger', 'spirit': 30, 'str': 20, 'dex': 20, 'int': 20}))
        self.assertTrue(r.get('stop') or r['off'])                                             # 20 Dexterity ile skill kullanılamaz: analiz bunu söyler
        for x in r.get('combos', {}).get('list', []):
            self.assertTrue(x['name'])


class Enemy(Boss):
    def test_profiles_and_edit(self):
        b = self.make('Ice Shot', main=BOW)
        rare, boss, pinn = self.look(b, 'rare'), self.look(b), self.look(b, kind='pinnacle')
        after = [self.lead(r)['after'] for r in (rare, boss, pinn)]
        self.assertTrue(after[0] > after[1] > after[2])
        self.assertEqual(len({self.lead(r)['mean'] for r in (rare, boss, pinn)}), 1)            # düşman senin vuruşunu değiştirmez
        free = self.look(b, res=0, armour=0)
        self.assertEqual(self.lead(free)['keep'], 100)
        self.assertTrue(free['foe']['edited'])
        self.assertEqual(self.look(b, res='x', armour=float('nan'))['foe']['res'], 30)          # bozuk sayı varsayılana döner

    def test_armour_formula(self):
        """Path of Building 2: azaltma = zırh / (zırh + 10 x vuruş), en çok %75."""
        p = self.lead(self.look(self.make('Boneshatter', main=arm('Heavy Greathammer')), armour=2000))
        x = next(t for t in p['types'] if t['type'] == 'Physical')
        self.assertAlmostEqual(x['keep'], 100 - min(75, 100 * 2000 / (2000 + 10 * x['raw'])), delta=1)

    def test_penetration_stops_at_zero(self):
        b = self.make('Ice Shot', main=BOW, items=[part('gloves', 'Damage Penetrates 40% Cold Resistance')])
        cold = next(t for t in self.lead(self.look(b))['types'] if t['type'] == 'Cold')
        self.assertEqual((cold['res'], cold['keep']), (30, 100))

    def test_states_need_a_source(self):
        b = self.make('Ice Shot', main=BOW)
        self.assertEqual(self.lead(self.look(b))['after'], self.lead(self.look(b, on=['exposure', 'curse', 'broken']))['after'])
        c = self.make('Ice Shot', 'Frost Bomb', main=BOW)
        off, on = self.look(c), self.look(c, on=['exposure'])
        self.assertIn('exposure', [s['key'] for g in off['foe']['fight'] for s in g['rows']])
        gain = next(t for t in self.lead(on)['types'] if t['type'] == 'Cold')
        self.assertEqual(gain['res'], 15)                                                       # Unique'te %50 zayıf: 30 - 15

    def test_curse_level_limit(self):
        """Curse, gem seviyesinin izin verdiğinden yüksek seviyeli düşmana işlemez."""
        b = self.make('Ice Shot', 'Elemental Weakness', main=BOW)
        b['skills'][1]['level'] = 1
        self.assertEqual(self.lead(self.look(b, on=['curse']))['after'], self.lead(self.look(b))['after'])
        self.assertGreater(self.lead(self.look(b, on=['curse'], level=10, armour=0))['after'], self.lead(self.look(b, level=10, armour=0))['after'])

    def test_numbers_quoted_from_the_game(self):
        words = json.dumps(json.loads((server.ROOT / 'data' / 'keywords.json').read_text(encoding='utf-8')), ensure_ascii=False)
        flat = re.sub(r'\[[^\]|]*\|([^\]]*)\]', r'\1', words)
        for text in ('30%', '50%'):
            self.assertIn(text, flat)
        foes = json.loads((server.ROOT / 'data' / 'damage.json').read_text(encoding='utf-8'))['foes']
        self.assertEqual((len(foes['armour']), foes['cap']), (100, 75))


class Advice(Boss):
    def test_trial_support_swap(self):
        a = self.make('Ice Shot', main=BOW, sup=('Multishot I',))
        b = self.make('Ice Shot', main=BOW, sup=('Elemental Armament II',))
        r = self.look(a)
        idea = next(x for x in r['supports']['sure'] if x['name'] == 'Elemental Armament II')
        self.assertEqual(idea['outName'], 'Multishot I')
        x = B.handle({'op': 'bosstry', 'lang': 'tr', 'scene': 'boss', 'before': a, 'after': b})['foe']
        self.assertAlmostEqual(x['ratio']['all'], idea['swap'], delta=0.3)                      # öneri = deneme
        self.assertTrue([m for m in x['lost'] if m['from'] == 'Multishot I'])

    def test_several_changes_and_new_debuff(self):
        a = self.make('Ice Shot', main=BOW)
        b = self.make('Ice Shot', 'Frost Bomb', main=arm('Gemini Bow', 'Adds 50 to 80 Cold Damage'), off={'name': 'Drillneck'})
        x = B.handle({'op': 'bosstry', 'lang': 'tr', 'scene': 'boss', 'before': a, 'after': b})
        self.assertTrue([s for s in x['foe']['states'] if s['by'] == 'Frost Bomb' and s['gain'] > 0])
        self.assertTrue(x['foe']['gained'])

    def test_request_is_never_changed(self):
        a = self.make('Ice Shot', main=BOW, sup=('Multishot I',))
        was = json.dumps(a, sort_keys=True)
        self.look(a), B.handle({**a, 'op': 'bossgear', 'slot': 'off', 'scene': 'boss'})
        self.assertEqual(json.dumps(a, sort_keys=True), was)

    def test_routes_fit_the_budget_and_count_once(self):
        b = self.make('Ice Shot', main=BOW, char={'level': 80, 'cls': 'Ranger', 'points': 9})
        w = self.look(b)['ways']
        self.assertEqual(w['left'], 9)
        self.assertTrue(w['list'] and all(x['points'] <= 9 for x in w['list']))
        self.assertEqual(w['plan']['points'], len(set(w['plan']['nodes'])))
        self.assertLessEqual(w['plan']['points'], 9)
        got = B.handle({'op': 'bosstry', 'lang': 'tr', 'scene': 'boss', 'before': b, 'after': {**b, 'nodes': w['plan']['nodes']}})['foe']['ratio']['all']
        self.assertAlmostEqual(got, w['plan']['gain']['all'], delta=0.5)                        # rota önizlemesi = deneme

    def test_uniques_only_what_works(self):
        r = B.handle({**self.make('Glacial Bolt', level=12, main={'base': 'Bombard Crossbow'}, char={'level': 80, 'cls': 'Mercenary', 'str': 200, 'dex': 200}), 'op': 'bossgear', 'slot': 'main', 'scene': 'boss'})
        self.assertNotIn('Redemption', [x['name'] for x in r['rows']])
        q = B.handle({**self.make('Ice Shot', main=BOW), 'op': 'bossgear', 'slot': 'off', 'scene': 'boss'})
        worn = B.handle({**self.make('Ice Shot', main=BOW, off={'name': 'Drillneck'}), 'op': 'bossgear', 'slot': 'off', 'scene': 'boss'})
        self.assertNotIn('Drillneck', [x['name'] for x in worn['rows']])
        x = next((x for x in q['rows'] if x['name'] == 'Drillneck'), None)
        self.assertTrue(x is None or x['cond'] and x['notes'])

    def test_payoff_skill_does_not_make_its_own_state(self):
        c = D.look(self.make('Snipe', main=BOW))
        self.assertNotIn('freeze', D.makes(c['main']['id'], D.pieces(c)[c['main']['id']], c))

    def test_other_weapon_is_said(self):
        r = self.look(self.make('Ice Shot', main=BOW))
        self.assertTrue(all(x['weapon'] and x['weapon'] != 'Bow' for x in r['combos']['other']))

    def test_combos_can_be_used(self):
        for skill, main in (('Ice Shot', BOW), ('Fireball', {'base': 'Withered Wand'}), ('Boneshatter', arm('Heavy Greathammer'))):
            b = self.make(skill, main=main)
            for x in self.look(b)['combos']['list']:
                c = D.look({**b, 'skills': [*b['skills'], {'gem': x['gem'], 'level': x['level'], 'supports': []}]})
                p = next(p for p in c['picks'] if p['s']['gem'] == x['gem'])
                self.assertNotIn(c['load']['avail'][p['at']]['state'], ('blocked', 'planned'), x['name'])
                self.assertTrue(x['steps'], x['name'])

    def test_rare_line_equals_its_trial(self):
        """Eşya bölümündeki yüzde, aynı satırı simülasyonda deneyince çıkanla aynıdır."""
        a = self.make('Ice Shot', main=BOW)
        g = next(x for x in self.look(a)['gear'] if x['slot'] == 'main')
        self.assertTrue(g['rows'][0]['gain'] > 0)
        b = copy.deepcopy(a)
        b['loadout']['main'] = {**BOW, 'name': 'Rare', 'type': 'Bow', 'lines': [*D.look(a)['load']['main']['lines'], g['rows'][0]['raw']]}
        got = B.handle({'op': 'bosstry', 'lang': 'tr', 'scene': 'boss', 'before': a, 'after': b})['foe']['ratio']['all']
        self.assertAlmostEqual(got, g['rows'][0]['gain'], delta=0.3)

    def test_missing_weapon_points_to_gear(self):
        """Silah yoksa ilk adım eşyaya götürür; gem seviyesi yoksa skill'lere. Silahın hızı ayrıca sorulmaz."""
        fill = [x for x in self.look(self.make('Ice Shot'))['first'] if x['kind'] == 'fill']
        self.assertEqual([x['go'] for x in fill], ['gear'])

    def test_weapon_quality(self):
        """Path of Building 2 (Item.lua): Physical x (1 + artış) x (1 + kalite); yapıştırılan sayıda kalite zaten vardır."""
        phys = lambda item: self.lead(self.look(self.make('Boneshatter', main=item)))['mean']
        plain = phys({'base': 'Heavy Greathammer'})
        self.assertAlmostEqual(phys({'base': 'Heavy Greathammer', 'quality': 20}) / plain, 1.2, delta=0.01)
        copy_ = arm('Heavy Greathammer')
        self.assertEqual(phys({**copy_, 'damage': {'Physical': 100}, 'quality': 20}), phys({**copy_, 'damage': {'Physical': 100}}))
        self.assertEqual(phys({'base': 'Heavy Greathammer', 'quality': 'x'}), plain)

    def test_english_has_no_turkish(self):
        r = json.dumps(self.look({**self.make('Ice Shot', 'Combat Frenzy', main={'name': "Lioneye's Glare"}, off={'name': 'Drillneck'}, sup=('Multishot I',)), 'lang': 'en'}), ensure_ascii=False)
        self.assertEqual(re.findall(r'[^"]*[ıİşŞğĞ][^"]*', r)[:3], [])

    def test_speed(self):
        b = self.make('Ice Shot', main=BOW, sup=('Multishot I',))
        self.look(b)
        t = time.time()
        self.look(b)
        self.assertLess(time.time() - t, 4)


if __name__ == '__main__':
    unittest.main()
