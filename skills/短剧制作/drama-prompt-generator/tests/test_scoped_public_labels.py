"""Explicit public role projection, not source rewriting or identity inference."""
import copy
import unittest

from test_first_draft import d, pw
import test_first_draft_cli as cli
from test_voice_video import sample
import fixed_export as fx
import batch_runtime as runtime
import reference_text as ref
import voice_video


def scoped(name='Cuidador EP02_S01'):
    return {'name': name, 'name_es': name, 'name_zh': '照护员 EP02_S01',
        'identity_status': 'source_role_scoped_to_scene_not_named_individual',
        'source_role_es': 'Cuidador', 'source_role_zh': '照护员'}


class PublicRoleNames(unittest.TestCase):
    def test_only_explicit_scoped_role_in_current_language_overrides_fallback(self):
        entry = scoped()
        self.assertEqual(ref.public_label(entry, entry['name']), 'Cuidador')
        self.assertEqual(ref.public_label(entry, entry['name_zh'], language='zh'), '照护员')
        self.assertEqual(ref.public_label(entry, entry['name'], language='en'), entry['name'])
        for change in ({'identity_status': 'named_individual'}, {'source_role_es': '  '}):
            value = dict(entry, **change)
            self.assertEqual(ref.public_label(value, value['name']), value['name'])
        self.assertEqual(ref.public_label({'name': 'Maria', 'source_role_es': 'Abogada'}, 'Maria'), 'Maria')

    def test_direction_projection_protects_literals_mail_and_longer_registered_names(self):
        names = {'a': scoped(), 'b': {'name': 'Cuidador EP02_S01 Senior'}}
        value = 'Cuidador EP02_S01站在门边；Cuidador EP02_S01 Senior在窗边；原文：“Cuidador EP02_S01”；Cuidador_EP02_S01@example.com'
        projected = ref.public_direction_text(value, names)
        self.assertTrue(projected.startswith('Cuidador站在门边；Cuidador EP02_S01 Senior在窗边'))
        self.assertIn('原文：“Cuidador EP02_S01”', projected)
        self.assertIn('Cuidador_EP02_S01@example.com', projected)
        self.assertEqual(names['a']['name'], 'Cuidador EP02_S01')

    def test_two_scoped_roles_remain_distinct_and_ambiguous_form_is_not_replaced(self):
        names = {'a': scoped(), 'b': scoped('Cuidador EP03_S01')}
        self.assertEqual(ref.public_direction_text('Cuidador EP02_S01与Cuidador EP03_S01分处门两边。', names),
                         'Cuidador与Cuidador分处门两边。')
        self.assertEqual(set(names), {'a', 'b'})
        names['c'] = {'name': 'Unrelated', 'aliases': ['Cuidador EP02_S01']}
        self.assertEqual(ref.public_direction_text('Cuidador EP02_S01站在门边。', names), 'Cuidador EP02_S01站在门边。')

    def test_real_name_without_scoped_status_is_not_stripped(self):
        names = {'a': {'name': 'Cuidador EP02_S01', 'source_role_es': 'Cuidador'}}
        self.assertEqual(ref.public_direction_text('Cuidador EP02_S01站着。', names), 'Cuidador EP02_S01站着。')


class PublicRoleExecution(unittest.TestCase):
    def setUp(self):
        self.f = cli.FirstDraftCliTests('test_actual_cli_initializes_renderer_path_and_preserves_sources')
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        f = self.f
        f.n['a'].update(scoped())
        f.plan['scenes'][0]['events'][0]['shots'][0]['picture'] = 'Cuidador EP02_S01说话后关门。'
        pw.write(f.root/'names.json', f.n)
        f.p['sources']['names'] = pw.ref(f.root/'names.json', f.root)
        f.plan['input_sha256'] = d.input_subject(f.p, f.r, f.b, f.n)
        self.batch = d.compose(f.p, f.r, f.b, f.n, f.plan)
        f.p['_path'] = str(f.root/'project.json')

    def save_task(self):
        f = self.f
        pw.write(f.root/'names.json', f.n)
        f.p['sources']['names'] = pw.ref(f.root/'names.json', f.root)
        pw.write(f.root/'batch.json', self.batch)
        f.p['batch'] = pw.ref(f.root/'batch.json', f.root)
        pw.write(f.root/'project.json', f.p)
        return f.root/'project.json'

    def test_actual_local_subject_changes_when_unused_alias_changes_public_picture(self):
        f = self.f
        project = self.save_task()
        sid = self.batch['segments'][0]['id']
        before = runtime.local_snapshot(pw, project, sid, scope='semantic')
        first = fx.script_reading_subject(self.batch, f.n, sid, project=f.p)
        f.n['unused'] = {'name': 'Unrelated', 'aliases': ['Cuidador EP02_S01']}
        self.save_task()
        self.assertNotEqual(first, fx.script_reading_subject(self.batch, f.n, sid, project=f.p))
        self.assertNotEqual(before, runtime.local_snapshot(pw, project, sid, scope='semantic'))

    def test_actual_local_subject_reuses_unrelated_name_role_and_alias_changes(self):
        f = self.f
        project = self.save_task()
        sid = self.batch['segments'][0]['id']
        before = runtime.local_snapshot(pw, project, sid, scope='semantic')
        f.n['unused'] = dict(scoped('Cuidador EP99_S01'), aliases=['Otro cuidador'])
        self.save_task()
        self.assertEqual(before, runtime.local_snapshot(pw, project, sid, scope='semantic'))
        f.n['unused'].update(name='Another person', source_role_es='Unrelated new role', aliases=['Unrelated alias'])
        self.save_task()
        self.assertEqual(before, runtime.local_snapshot(pw, project, sid, scope='semantic'))

    def test_public_header_voice_and_mini_rows_share_label_without_mutating_source(self):
        f = self.f
        before = copy.deepcopy((self.batch, f.n))
        segment = self.batch['segments'][0]
        rows = pw.segment_rows(f.p, f.r, self.batch, segment)
        self.assertTrue(any(row['entity_id'] == 'a' and row['name'] == 'Cuidador' for row in rows))
        text = pw.render_segment(f.p, f.r, self.batch, segment)
        self.assertIn('Cuidador=Image1004', text)
        self.assertIn('Cuidador voiceA', text)
        self.assertNotIn('Cuidador EP02_S01', text)
        script = fx.script_rows(self.batch, names=f.n, project=f.p)
        reading = fx.script_reading(self.batch, f.n, rows=script, project=f.p)
        body = fx._script_html(script, f.n, ['01'], reading, project=f.p)
        self.assertIn('照护员 / Cuidador', body)
        self.assertIn('Cuidador说话后关门', body)
        self.assertNotIn('Cuidador EP02_S01', body)
        self.assertEqual((self.batch, f.n), before)
        legacy = dict(f.p, workflow_contract_version='1.6.5-a')
        self.assertTrue(any(row['entity_id'] == 'a' and row['name'] == 'Cuidador EP02_S01'
            for row in pw.segment_rows(legacy, f.r, self.batch, segment)))
        self.assertTrue(any('Cuidador EP02_S01' in row.get('picture', '')
            for row in fx.script_rows(self.batch, names=f.n, project=legacy) if row['kind'] != 'speech') or
            any('Cuidador EP02_S01' in m['picture'] for row in fx.script_rows(self.batch, names=f.n, project=legacy)
                for m in row.get('mappings', [])))

    def test_public_used_label_and_picture_enter_existing_local_reading_subject(self):
        f = self.f
        sid = self.batch['segments'][0]['id']
        first = fx.script_reading_subject(self.batch, f.n, sid, project=f.p)
        f.n['a']['source_role_es'] = 'Encargado'
        changed = fx.script_reading_subject(self.batch, f.n, sid, project=f.p)
        self.assertNotEqual(first, changed)
        f.n['unused'] = scoped('Cuidador EP99_S01')
        self.assertEqual(changed, fx.script_reading_subject(self.batch, f.n, sid, project=f.p))

    def test_actual_single_html_compiler_does_not_leak_internal_public_label(self):
        f = self.f
        pw.write(f.root/'batch.json', self.batch)
        f.p['batch'] = pw.ref(f.root/'batch.json', f.root)
        pw.write(f.root/'project.json', f.p)
        files = fx.compile_export(pw, f.root/'project.json')
        body = files['00_提示词.html']['text']
        self.assertIn('Cuidador=Image1004', body)
        self.assertIn('照护员 / Cuidador', body)
        self.assertNotIn('Cuidador EP02_S01', body)
        self.assertEqual(sum(name.endswith('.html') for name in files), 1)

    def test_source_turn_and_literal_text_keep_original_internal_like_words(self):
        f = self.f
        self.batch['story_units'][0]['text_zh'] = '原文有Cuidador EP02_S01，不可改写。'
        reading = fx.script_reading(self.batch, f.n, project=f.p)
        self.assertEqual(reading[0]['text_zh'], '原文有Cuidador EP02_S01，不可改写。')

    def test_voice_video_uses_public_name_without_changing_sample_lines(self):
        p, names, route, resources, _ = sample()
        p['workflow_contract_version'] = '1.6.7-a'
        names['a'].update(scoped(), name_en='Attendant EP02_S01', source_role_en='Attendant')
        lines = copy.deepcopy(route['design']['sample_lines'])
        text = voice_video.render(route, p, resources, names)
        self.assertIn('人物音色视频｜Attendant｜', text)
        self.assertIn('出场角色：Attendant=imageA', text)
        self.assertIn('Attendant voiceA', text)
        self.assertEqual(route['design']['sample_lines'], lines)


if __name__ == '__main__':
    unittest.main()
