"""Actual shared sound-policy routing and emitter controls, no media validation."""
import unittest
from test_first_draft import inputs, d
from workflow_contract import sound_rules


class SoundRules102Tests(unittest.TestCase):
    def test_only_present_source_types_contribute_column_routes(self):
        for modes, expected, absent in [([], [], ['对白栏', '旁白栏']),
            (['dialogue'], ['现场对白按对白栏'], ['画外对白', '旁白栏']),
            (['offscreen'], ['画外对白按对白栏'], ['现场对白', '旁白栏']),
            (['vo'], ['旁白按旁白栏'], ['对白', '内心声']),
            (['os'], ['内心声按旁白栏'], ['对白', '旁白及']),
            (['vo', 'offscreen'], ['画外对白按对白栏', '旁白按旁白栏'], ['全部原声源']),
            (['dialogue', 'vo'], ['现场对白按对白栏', '旁白按旁白栏'], ['全部原声源']),
            (['dialogue','offscreen','vo','os'], ['现场及画外对白按对白栏','旁白及内心声按旁白栏'], ['全部原声源'])]:
            with self.subTest(modes=modes):
                result = sound_rules(iter(modes))
                for value in expected: self.assertIn(value, result)
                for value in absent: self.assertNotIn(value, result)
                self.assertIn('有依据的自然非语言动作与发声', result)

    def test_shared_template_never_routes_narration_to_dialogue_column(self):
        result = sound_rules(['vo','offscreen'])
        self.assertIn('旁白按旁白栏连续发声', result)
        self.assertIn('画外对白按对白栏连续发声', result)
        self.assertNotIn('全部原声源按对白栏', result)


if __name__ == '__main__': unittest.main()
