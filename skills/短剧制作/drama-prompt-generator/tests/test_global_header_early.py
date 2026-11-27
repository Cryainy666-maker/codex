"""Global-header contract at actual generation/final boundaries, not geometry QA."""
import copy
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from test_first_draft import inputs, d
from test_workflow import Fixture, w


class GlobalHeaderEarlyTests(unittest.TestCase):
    def setUp(self):
        self.p, self.r, self.b, self.n, self.plan = inputs()
        self.scene = self.plan['scenes'][0]
        self.raw = self.scene['events'][0]['shots'][0]

    def prepare(self, *, project=True, window=False):
        items, problems = d.planning_items(self.r)
        self.assertFalse(problems)
        units = {u['id']: u for u in self.b['story_units']}
        event = dict(self.scene['events'][0], shots=[])
        if window:
            return d.prepare_window([self.raw], self.scene['initial_state'], self.n, self.scene,
                project=self.p, root=Path.cwd(), resources=self.r, batch=self.b,
                event=event, previous_camera=None, previous_graphic_frame=None)
        return d.prepare_shot(self.raw, self.scene['initial_state'], self.n, items,
            self.scene, units=units, project=self.p if project else None,
            resources=self.r, event=event)

    def compose(self):
        self.plan['input_sha256'] = d.input_subject(self.p, self.r, self.b, self.n)
        return d.compose(self.p, self.r, self.b, self.n, self.plan)

    def test_owner_name_rejects_before_prepare_or_direct_compose_can_return_candidate(self):
        self.scene['description'] = 'Ana的住处；木门与侧窗。'
        before = copy.deepcopy((self.p, self.r, self.b, self.n, self.plan))
        for call in (self.prepare, lambda: self.prepare(window=True), self.compose):
            with self.subTest(call=call):
                with self.assertRaisesRegex(ValueError, 'A_GLOBAL_SCENE_CHARACTER_REFERENCE.*Image1004'):
                    call()
                self.assertEqual((self.p, self.r, self.b, self.n, self.plan), before)

    def test_registered_alias_and_other_project_name_do_not_bypass_projection(self):
        self.p['project_id'] = 'another-english-project'
        from synthetic_intake import rebind_changed
        rebind_changed(self.p, Path(self.p['_path']).parent)
        self.plan['project_id'] = self.p['project_id']
        self.n['a'].update(name='Claire', name_en='Claire', aliases=['Ms Vale'])
        for label in ('Claire', 'Ms Vale'):
            with self.subTest(label=label):
                self.scene['description'] = label + '的住处，木门与侧窗。'
                with self.assertRaisesRegex(ValueError, 'A_GLOBAL_SCENE_CHARACTER_REFERENCE.*Image1004'):
                    self.prepare()
                with self.assertRaisesRegex(ValueError, 'A_GLOBAL_SCENE_CHARACTER_REFERENCE.*Image1004'):
                    self.compose()

    def test_animal_reference_uses_the_same_rule(self):
        self.r['items'][1]['kind'] = 'animal'
        self.scene['description'] = 'Ana所在的房间，木门与侧窗。'
        for call in (self.prepare, self.compose):
            with self.assertRaisesRegex(ValueError, 'A_GLOBAL_SCENE_CHARACTER_REFERENCE.*Image1004'):
                call()

    def test_temporary_person_is_not_exempt(self):
        self.raw['visible_ids'].append('b')
        self.raw['visibility']['offscreen_ids'].remove('b')
        self.scene['description'] = 'Beto的住处；木门与侧窗。'
        for call in (self.prepare, self.compose):
            with self.assertRaisesRegex(ValueError, 'A_GLOBAL_SCENE_CHARACTER_REFERENCE.*imageA'):
                call()

    def test_environment_and_scene_code_are_legal_without_audio_io(self):
        self.scene['description'] = '住处室内，站立式落地灯、固定门牌、床、桌和侧向窗光。'
        self.r['voice_routes'][0]['code'] = 'Audio1001'
        from synthetic_intake import forbid_audio_io
        with forbid_audio_io():
            view = self.prepare()
            result = self.compose()
        self.assertIn('Scene2007', view['visual_preview']['global_scene'])
        self.assertIn('站立式落地灯', result['segments'][0]['global_scene'])

    def test_other_shot_character_in_scene_constraints_is_not_global_staging(self):
        self.scene['constraints'] = 'Ana参考素材承担当前身份。'
        self.prepare()
        self.assertEqual(self.compose()['segments'][0]['constraints'], self.scene['constraints'])

    def test_unknown_visual_identity_still_rejects_as_unknown_not_new_rule(self):
        self.n['ghost'] = {'name': 'Dora'}
        self.scene['description'] = 'Dora的住处。'
        for call in (self.prepare, self.compose):
            with self.assertRaisesRegex(ValueError, 'VISUAL_NAME_WITHOUT_CURRENT_DEFINITION'):
                call()

    def test_old_low_level_or_old_contract_preview_keeps_its_existing_scope(self):
        self.scene['description'] = 'Ana的住处，侧窗。'
        self.assertIn('Image1004', self.prepare(project=False)['visual_preview']['global_scene'])
        self.p['workflow_contract_version'] = '1.6.5-a'
        self.assertIn('Image1004', self.prepare()['visual_preview']['global_scene'])

    def test_both_explicit_new_contracts_reject_the_same_known_reference(self):
        self.scene['description'] = 'Ana的住处。'
        for contract in ('1.6.6-a', '1.6.7-a'):
            self.p['workflow_contract_version'] = contract
            with self.assertRaisesRegex(ValueError, 'A_GLOBAL_SCENE_CHARACTER_REFERENCE'):
                self.prepare()
            with self.assertRaisesRegex(ValueError, 'A_GLOBAL_SCENE_CHARACTER_REFERENCE'):
                self.compose()

    def test_shared_predicate_preserves_whole_token_behavior(self):
        codes = {'Image1004', 'imageA', 'Image1005'}
        self.assertEqual(d.global_character_references(
            'Image10040 Image1004_extra XImage1004 imageAB imageA2 imageA_foo', codes), [])
        self.assertEqual(d.global_character_references('Image1004的住处；imageA。', codes),
                         ['Image1004', 'imageA'])

    def test_fixed_source_sign_and_email_are_literal_text_not_actor_references(self):
        for description in ('墙上固定铭牌原文：“Image1004”；木门与日光。',
                            '墙上固定门牌写着：“Image1004@example.test”；木门与日光。'):
            with self.subTest(description=description):
                self.scene['description'] = description
                self.assertIn(description, self.prepare()['visual_preview']['global_scene'])
                self.assertIn(description, self.compose()['segments'][0]['global_scene'])
                self.prepare(window=True)

    def test_literal_does_not_exempt_actual_character_code_or_alias_beside_it(self):
        self.n['a']['aliases'] = ['Ms Vale']
        for outside in ('Ana', 'Ms Vale'):
            self.scene['description'] = '铭牌原文：“Image1004”；' + outside + '的住处。'
            for call in (self.prepare, lambda: self.prepare(window=True), self.compose):
                with self.assertRaisesRegex(ValueError, 'A_GLOBAL_SCENE_CHARACTER_REFERENCE'):
                    call()

    def test_plain_quoted_owner_is_not_a_source_literal(self):
        self.scene['description'] = '“Ana”的住处。'
        for call in (self.prepare, self.compose):
            with self.assertRaisesRegex(ValueError, 'A_GLOBAL_SCENE_CHARACTER_REFERENCE'):
                call()

    def test_malformed_source_literal_keeps_original_boundary_rejection(self):
        self.scene['description'] = '固定铭牌原文：“Image1004'
        for call in (self.prepare, self.compose):
            with self.assertRaisesRegex(ValueError, 'VISUAL_LITERAL_BOUNDARY_REQUIRED'):
                call()

class FinalGlobalHeaderParityTests(unittest.TestCase):
    def test_existing_final_check_keeps_owner_code_rejection_and_environment_control(self):
        with tempfile.TemporaryDirectory(prefix='global-header-') as folder:
            f = Fixture(Path(folder) / 'fixture')
            seg = f.b['segments'][1]
            seg['global_scene'] = 'Inés的住处；木门与窗光。'
            f.save()
            self.assertIn('A_GLOBAL_SCENE_CHARACTER_REFERENCE', f.errors())
            seg['global_scene'] = '住处室内；站立式落地灯，木门与窗光。'
            f.save()
            self.assertNotIn('A_GLOBAL_SCENE_CHARACTER_REFERENCE', f.errors())

    def test_final_check_protects_literal_codes_but_rejects_real_outside_reference(self):
        with tempfile.TemporaryDirectory(prefix='global-literal-') as folder:
            f = Fixture(Path(folder) / 'fixture')
            seg = f.b['segments'][1]
            for literal in ('Image1001', 'Image1001@example.test'):
                seg['global_scene'] = '固定铭牌原文：“' + literal + '”；木门与日光。'
                f.save()
                self.assertEqual(f.errors(), set())
                seg['global_scene'] += 'Inés的住处。'
                f.save()
                self.assertIn('A_GLOBAL_SCENE_CHARACTER_REFERENCE', f.errors())


if __name__ == '__main__':
    unittest.main()
