"""workshop.items: unique'in verdiği skill gem kimliğine bağlanır."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import workshop  # noqa: E402

ART = {'classes': {}, 'levels': {}, 'uniques': {}, 'bases': {}}
GEMS = {'a1': {'name': 'Fire Trap', 'support': False}, 'b2': {'name': 'Fire Trap', 'support': True}}


def unique(*lines):
    return {'name': 'Test Ring', 'base': 'Ring', 'slot': 'ring', 'level': 1, 'lines': list(lines)}


class ItemsTest(unittest.TestCase):
    def test_grants_binds_gem_id(self):
        out = workshop.items([unique('Grants Skill: Level 10 Fire Trap')], ART, GEMS)
        self.assertEqual(out[0]['grants'], ['a1'])

    def test_unknown_skill_name_is_skipped(self):
        out = workshop.items([unique('Grants Skill: Level 10 Nope')], ART, GEMS)
        self.assertEqual(out[0]['grants'], [])

    def test_without_gems_grants_is_empty(self):
        out = workshop.items([unique('Grants Skill: Fire Trap')], ART)
        self.assertEqual(out[0]['grants'], [])

    def test_base_requirements_give_attrs_and_level(self):
        item = {'name': 'Test Shield', 'base': 'Tower', 'slot': 'offhand', 'level': 0, 'lines': ['Grants Skill: Raise Shield']}
        out = workshop.items([item], ART, bases=[{'name': 'Tower', 'req': {'level': 12, 'str': 19}}])
        self.assertEqual((out[0]['attrs'], out[0]['level']), (['Str'], 12))


if __name__ == '__main__':
    unittest.main()
