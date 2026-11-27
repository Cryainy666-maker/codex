"""Adopted episodes cannot silently disappear; JSON/text only, no media fixtures."""
import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import prompt_workflow as w


class AdoptedEpisodeCoverage(unittest.TestCase):
    names = {'n': {'name': 'Narrator', 'voice': '自然清楚的叙述声'}}

    def source(self, language='es'):
        return [{'episode': episode, 'production_language': language, 'scenes': [
            {'id': 's', 'beats': [{'type': 'vo', 'speaker': 'n', language: text}]}]}
            for episode, text in ((9, 'Cliff?'), (10, 'Payoff.'))]

    def test_empty_episode_rejected_for_both_languages_and_reading_modes(self):
        for language in ('es', 'en'):
            for include_reading in (True, False):
                for scenes in ([], [{'id': 's', 'beats': []}]):
                    with self.subTest(language=language, reading=include_reading, scenes=scenes):
                        raw = self.source(language)
                        raw[0]['scenes'] = scenes
                        with self.assertRaisesRegex(ValueError, '^SOURCE_EPISODE_EMPTY:09$'):
                            w.normalize_script(raw, self.names, include_reading, language=language)

    def test_empty_scene_beside_real_action_or_voice_keeps_source_position(self):
        for language in ('es', 'en'):
            for kind in ('action', 'vo'):
                with self.subTest(language=language, kind=kind):
                    raw = self.source(language)
                    beat = raw[0]['scenes'][0]['beats'][0]
                    beat.update(type=kind, speaker='' if kind == 'action' else 'n')
                    raw[0]['scenes'].insert(0, {'id': 'empty', 'beats': []})
                    before = copy.deepcopy(raw)
                    units = w.normalize_script(raw, self.names, language=language)
                    self.assertEqual([unit['episode'] for unit in units], ['09', '10'])
                    self.assertEqual(units[0]['source_pointer'], '/09/scenes/2/beats/1')
                    self.assertEqual(units[0]['type'], kind)
                    self.assertEqual(raw, before)

    def test_normal_numbers_order_text_and_source_input_stay_unchanged(self):
        for language in ('es', 'en'):
            raw = self.source(language)
            before = copy.deepcopy(raw)
            units = w.normalize_script({'episodes': raw}, self.names, False, language=language)
            self.assertEqual([(u['episode'], u['text']) for u in units], [('09', 'Cliff?'), ('10', 'Payoff.')])
            self.assertEqual(raw, before)

    def files(self, root, raw):
        values = {'source.json': raw, 'names.json': self.names,
                  'assets.json': {'protocol': 'prompt-assets/1', 'project_id': 'coverage-control', 'items': []}}
        for name, value in values.items():
            (root / name).write_text(json.dumps(value), encoding='utf-8')
        (root / 'decision.txt').write_text('SYNTHETIC JSON input control; no media or human approval.', encoding='utf-8')

    def initialize(self, root, out, language, episodes):
        return w.init_task(out, 'coverage-control', root / 'source.json', root / 'names.json',
                           root / 'assets.json', root / 'decision.txt', episodes, language=language, speech_output=w.GENERATED_SPEECH)

    def test_init_rejects_empty_source_episode_before_creating_any_task_directory(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for index, (language, episodes) in enumerate((lang, eps) for lang in ('es', 'en') for eps in (None, [10])):
                raw = self.source(language)
                raw[0]['scenes'][0]['beats'] = []
                self.files(root, raw)
                out = root / ('rejected-' + str(index))
                with self.subTest(language=language, episodes=episodes):
                    with self.assertRaisesRegex(ValueError, '^SOURCE_EPISODE_EMPTY:09$'):
                        self.initialize(root, out, language, episodes)
                    self.assertFalse(out.exists())

    def test_normal_default_and_explicit_episode_selection_remain_supported(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for index, (language, episodes) in enumerate((lang, eps) for lang in ('es', 'en') for eps in (None, [9], [10])):
                self.files(root, self.source(language))
                out = root / ('normal-' + str(index))
                self.initialize(root, out, language, episodes)
                project = w.load(out / 'project.json')
                self.assertEqual(project['target_episodes'], ['09', '10'] if episodes is None else ['%02d' % episodes[0]])


if __name__ == '__main__':
    unittest.main()
