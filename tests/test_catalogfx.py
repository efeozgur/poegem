"""python -m unittest tests/test_catalogfx.py"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import catalogfx  # noqa: E402

TAGS = {'Mist Raven': ['Companion', 'Persistent'], 'Heart of Ice': ['Aura', 'Cold'], 'Raise Shield': ['Attack']}


class ClassifyTest(unittest.TestCase):
    def test_classes(self):
        self.assertEqual(catalogfx.classify(['The Bodach haunts your Presence', 'Enemies in your Presence are Blinded'], TAGS), ['aura', 'auto', 'creature'])
        self.assertEqual(catalogfx.classify(['Grants Skill: Level (1-20) Mist Raven'], TAGS), ['auto', 'creature', 'skill'])
        self.assertEqual(catalogfx.classify(['Grants Skill: Level (1-20) Heart of Ice'], TAGS), ['aura', 'skill'])
        self.assertEqual(catalogfx.classify(['Grants Skill: Raise Shield', '(20-30)% chance to Poison on Hit'], TAGS), ['event'])
        self.assertEqual(catalogfx.classify(['Trigger Spark Skill on killing a Shocked Enemy'], TAGS), ['auto'])
        self.assertEqual(catalogfx.classify(['+10 to maximum Life'], TAGS), [])


if __name__ == '__main__':
    unittest.main()
