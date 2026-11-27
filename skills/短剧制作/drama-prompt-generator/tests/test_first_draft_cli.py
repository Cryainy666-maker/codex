"""Actual command entry controls with real temporary sources, not media acceptance."""
import contextlib
import copy
import io
import json
import tempfile
import unittest
from unittest import mock
from pathlib import Path

from test_first_draft import inputs, d, pw
from workflow_contract import appearance_template, code_template


def synthetic_codes(project, resources, root):
    """SYNTHETIC current map, never actual image inspection or adoption."""
    resources['code_design'] = code_template(project, resources, root)
    resources['code_design'].update(status='reviewed', reviewer='SYNTHETIC code fixture',
        basis='SYNTHETIC explicit current image/entity/state/file rows')


def synthetic_inventory(project, batch, coarse_segments):
    """SYNTHETIC planned inventory for CLI fixtures, never real review evidence."""
    batch['coarse_segments'] = coarse_segments
    batch['appearances'] = appearance_template(project, batch)
    batch['appearances'].update(status='reviewed', coverage='full_adopted_script', reviewer='SYNTHETIC fixture',
        basis='SYNTHETIC source actors and intended generation segments')
    for row in batch['appearances']['entities']:
        row['basis'] = 'SYNTHETIC current-source actor inventory'


class FirstDraftCliTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.p, self.r, self.b, self.n, self.plan = inputs()
        self.p['config']['fixed_opening'] = '现代写实；9:16。'
        for route in self.r['voice_routes']:
            route.update(state='described', code=None, description='本剧年轻女性中声区', resource_id=None,
                         design={'mode':'description_only','description':'本剧年轻女性中声区'})
        for item in self.r['items']:
            item.update(file=None, selection='candidate', state_id='source', version='synthetic', usage=[])
        raw = [{'episode': 1, 'scenes': [{'id': 'room', 'beats': [
            {k: u[k] for k in ('type', 'speaker', 'text')} for u in self.b['story_units']]}]}]
        normalized = pw.normalize_script(raw, self.n)
        mapping = dict(zip([u['id'] for u in self.b['story_units']], [u['id'] for u in normalized]))

        def remap(value):
            if isinstance(value, str): return mapping.get(value, value)
            if isinstance(value, dict): return {k: remap(v) for k, v in value.items()}
            if isinstance(value, list): return [remap(v) for v in value]
            return value

        self.plan = remap(self.plan)
        self.b['story_units'] = normalized
        for name, obj in [('names.json', self.n), ('source.json', raw), ('resources.json', self.r), ('batch.json', self.b)]:
            pw.write(self.root / name, obj)
        self.p['sources'] = {role: pw.ref(self.root / name, self.root) for role, name in [('script', 'source.json'), ('names', 'names.json')]}
        from synthetic_intake import make as synthetic_intake
        self.p['workflow_intake'] = pw.ref(synthetic_intake(self.root / 'source.json', self.p['project_id'], 'es'), self.root)
        self.p['_path'] = str(self.root / 'project.json')
        synthetic_inventory(self.p, self.b, [{'id': 'EP01_A', 'episode': '01', 'people': ['a', 'b']}])
        synthetic_codes(self.p, self.r, self.root)
        pw.write(self.root / 'resources.json', self.r)
        pw.write(self.root / 'batch.json', self.b)
        self.p.update(resources=pw.ref(self.root / 'resources.json', self.root), batch=pw.ref(self.root / 'batch.json', self.root))
        pw.write(self.root / 'project.json', self.p)
        self.plan['input_sha256'] = d.input_subject(self.p, self.r, self.b, self.n)
        self.save_plan()

    def save_plan(self):
        pw.write(self.root / 'plan.json', self.plan)

    def command(self, *extra, context=False):
        args = ['compose-context' if context else 'compose', '--project', str(self.root / 'project.json')]
        if not context: args += ['--plan', str(self.root / 'plan.json'), '--out', str(self.root / 'candidate.json')]
        output = io.StringIO()
        with contextlib.redirect_stdout(output): code = pw.main(args + list(extra))
        return code, json.loads(output.getvalue())

    def containers(self):
        return {name: (self.root / name).read_bytes() for name in ('project.json', 'resources.json', 'batch.json', 'source.json', 'names.json')}

    def test_actual_cli_initializes_renderer_path_and_preserves_sources(self):
        before = self.containers()
        self.assertEqual(self.command(context=True)[0], 0)
        code, result = self.command('--report', str(self.root / 'report.json'))
        self.assertEqual(code, 0, result)
        self.assertFalse(result['quality_verified_by_tool'])
        self.assertEqual(before, self.containers())
        self.assertTrue((self.root / 'candidate.json').is_file())
        self.assertEqual(self.command()[0], 1)

    def test_image_changed_after_render_does_not_publish_candidate(self):
        folder = self.root / 'provided-images'
        folder.mkdir()
        picture = folder / 'test.png'
        picture.write_bytes(b'synthetic-image-before-render')
        self.r['upstream'] = {'image_inputs': [{'kind': 'directory', 'path': 'provided-images'}],
                              'image_inputs_project_identity': 'unknown'}
        pw.write(self.root / 'resources.json', self.r)
        self.p['resources'] = pw.ref(self.root / 'resources.json', self.root)
        pw.write(self.root / 'project.json', self.p)
        current = dict(self.p, _path=str(self.root / 'project.json'))
        self.plan['input_sha256'] = d.input_subject(current, self.r, self.b, self.n)
        self.save_plan()
        original = pw.render_segment
        def change_after_render(*args, **kwargs):
            rendered = original(*args, **kwargs)
            picture.write_bytes(b'synthetic-image-after-render')
            return rendered
        with mock.patch.object(pw, 'render_segment', side_effect=change_after_render):
            code, result = self.command()
        self.assertEqual(code, 1)
        self.assertIn('DRAFT_INPUT_CHANGED_DURING_COMPOSE', str(result))
        self.assertFalse((self.root / 'candidate.json').exists())

    def test_header_only_abbreviated_identity_refuses_without_half_write(self):
        self.plan['scenes'][0]['constraints']='只用Image1004/2，不增加人物。'
        self.save_plan();before=self.containers()
        code,result=self.command('--report',str(self.root/'refusal.json'))
        self.assertEqual(code,1,result)
        self.assertIn('VISUAL_REFERENCE_SHORTHAND_REQUIRES_COMPLETE_IDENTITY',str(result))
        self.assertIn('constraints',str(result))
        self.assertFalse((self.root/'candidate.json').exists())
        self.assertFalse((self.root/'refusal.json').exists())
        self.assertEqual(self.containers(),before)

    def test_empty_voice_text_is_visible_in_context_and_rejects_without_half_write(self):
        self.r['voice_routes'][0]['description']='   '
        pw.write(self.root/'resources.json',self.r)
        self.p['resources']=pw.ref(self.root/'resources.json',self.root)
        pw.write(self.root/'project.json',self.p)
        self.plan['input_sha256']=d.input_subject(self.p,self.r,self.b,self.n)
        self.save_plan()
        before=self.containers()
        code,context=self.command(context=True)
        self.assertEqual(code,0,context)
        self.assertEqual(context['intake']['voice_routes'][0]['description'],'   ')
        code,result=self.command('--report',str(self.root/'report.json'))
        self.assertEqual(code,1,result)
        self.assertIn('DRAFT_VOICE_DESCRIPTION_REQUIRED:v',str(result))
        self.assertFalse((self.root/'candidate.json').exists())
        self.assertFalse((self.root/'report.json').exists())
        self.assertEqual(before,self.containers())

    def test_actual_pending_image_context_compose_and_renderer_remain_pending(self):
        # SYNTHETIC recurring actor: two real 2.4s events form two <=3s segments.
        self.p['config']['segment_max'] = 3
        synthetic_inventory(self.p, self.b, [{'id': sid, 'episode': '01', 'people': ['a', 'b']}
                                           for sid in ('EP01_A', 'EP01_B')])
        pw.write(self.root / 'batch.json', self.b)
        self.p['batch'] = pw.ref(self.root / 'batch.json', self.root)
        actor = self.r['items'].pop(1)
        self.r['pending_images'] = [dict(actor, selection='pending', file=None)]
        synthetic_codes(self.p, self.r, self.root)
        pw.write(self.root / 'resources.json', self.r)
        self.p['resources'] = pw.ref(self.root / 'resources.json', self.root)
        pw.write(self.root / 'project.json', self.p)
        self.plan['input_sha256'] = d.input_subject(self.p, self.r, self.b, self.n)
        self.save_plan()
        before = self.containers()
        code, context = self.command(context=True)
        self.assertEqual(code, 0, context)
        rows = {row['id']: row for row in context['resources']}
        self.assertEqual(rows['actor']['selection'], 'pending')
        code, receipt = self.command()
        self.assertEqual(code, 0, receipt)
        self.assertFalse(receipt['quality_verified_by_tool'])
        self.assertFalse(receipt['media_verified'])
        candidate = pw.load(self.root / 'candidate.json')
        self.p['_path'] = str(self.root / 'project.json')
        rendered = pw.render_segment(self.p, self.r, candidate, candidate['segments'][0])
        self.assertIn('Image1004', rendered)
        rows = pw.segment_rows(self.p, self.r, candidate, candidate['segments'][0])
        pending = [row for row in rows if row.get('code') == 'Image1004']
        self.assertTrue(pending, rows)
        self.assertTrue(all(row.get('file') is None for row in pending))
        self.assertEqual(before, self.containers())

    def test_actual_renderer_does_not_define_unused_scene_guard(self):
        self.n['guard'] = {'name': 'Guardias', 'direct_description': 'imageB 远端守卫'}
        self.plan['scenes'][0]['initial_state']['guard'] = {'space': 'imageB站在另一栋楼外。'}
        pw.write(self.root / 'names.json', self.n)
        self.p['sources']['names'] = pw.ref(self.root / 'names.json', self.root)
        synthetic_inventory(self.p, self.b, self.b['coarse_segments'])
        synthetic_codes(self.p, self.r, self.root)
        pw.write(self.root / 'resources.json', self.r)
        self.p['resources'] = pw.ref(self.root / 'resources.json', self.root)
        pw.write(self.root / 'batch.json', self.b)
        self.p['batch'] = pw.ref(self.root / 'batch.json', self.root)
        pw.write(self.root / 'project.json', self.p)
        self.plan['input_sha256'] = d.input_subject(self.p, self.r, self.b, self.n)
        self.save_plan()
        code, result = self.command()
        self.assertEqual(code, 0, result)
        candidate = pw.load(self.root / 'candidate.json')
        self.assertIn('guard', candidate['segments'][0]['shots'][0]['state_facts']['start'])
        self.p['_path'] = str(self.root / 'project.json')
        rendered = pw.render_segment(self.p, self.r, candidate, candidate['segments'][0])
        self.assertNotIn('imageB', rendered)
        self.assertNotIn('Guardias', rendered)
        self.assertFalse(result['quality_verified_by_tool'])

    def test_source_bytes_changed_or_reindexed_do_not_use_old_plan(self):
        pw.write(self.root / 'source.json', [{'changed': 'different source'}])
        self.assertEqual(self.command()[0], 1)
        self.assertFalse((self.root / 'candidate.json').exists())
        self.p['sources']['script'] = pw.ref(self.root / 'source.json', self.root)
        pw.write(self.root / 'project.json', self.p)
        self.assertEqual(self.command(context=True)[0], 1)

    def test_changed_input_during_actual_emission_rejects_before_output(self):
        emit = pw.render_segment
        def changed(*args):
            rendered = emit(*args)
            (self.root / 'names.json').write_text('{}', encoding='utf-8')
            return rendered
        from unittest.mock import patch
        with patch.object(pw, 'render_segment', changed):
            code, result = self.command()
        self.assertEqual(code, 1)
        self.assertIn('INPUT_CHANGED_DURING_COMPOSE', str(result))
        self.assertFalse((self.root / 'candidate.json').exists())

    def test_early_input_drift_cannot_become_the_new_baseline(self):
        from unittest.mock import patch
        normalize = pw.normalize_script
        before = self.containers()
        for context in (False, True):
            for target in before:
                with self.subTest(context=context, target=target):
                    for name, data in before.items():
                        (self.root / name).write_bytes(data)
                    def changed(*args, **kwargs):
                        result = normalize(*args, **kwargs)
                        path = self.root / target
                        obj = pw.load(path)
                        if target == 'project.json': obj['config']['frame'] = '1:1'
                        elif target == 'resources.json': obj['items'][1]['code'] = 'Image1777'
                        elif target == 'batch.json': obj['story_units'][0]['text'] = 'changed'
                        elif target == 'names.json': obj.clear()
                        else: obj = [{'changed': 'after normalization'}]
                        pw.write(path, obj)
                        return result
                    with patch.object(pw, 'normalize_script', changed):
                        code, result = self.command(context=context)
                    self.assertEqual(code, 1, result)
                    self.assertFalse(result['quality_verified_by_tool'])
                    self.assertFalse((self.root / 'candidate.json').exists())

    def test_container_drift_between_read_and_capture_rejects(self):
        from unittest.mock import patch
        read_task = pw.read_task
        def changed(*args):
            result = read_task(*args)
            obj = pw.load(self.root / 'resources.json')
            obj['items'][1]['code'] = 'Image1777'
            pw.write(self.root / 'resources.json', obj)
            return result
        with patch.object(pw, 'read_task', changed):
            code, result = self.command()
        self.assertEqual(code, 1, result)
        self.assertIn('INPUT_CHANGED_DURING_COMPOSE', str(result))
        self.assertFalse((self.root / 'candidate.json').exists())

    def test_plan_drift_during_render_rejects_before_output(self):
        from unittest.mock import patch
        emit = pw.render_segment
        def changed(*args):
            result = emit(*args)
            pw.write(self.root / 'plan.json', {'changed': 'during emission'})
            return result
        with patch.object(pw, 'render_segment', changed):
            code, result = self.command()
        self.assertEqual(code, 1, result)
        self.assertIn('INPUT_CHANGED_DURING_COMPOSE', str(result))
        self.assertFalse((self.root / 'candidate.json').exists())

    def test_report_collision_rejects_before_candidate_write(self):
        report = self.root / 'report.json'
        report.write_text('preserve', encoding='utf-8')
        self.assertEqual(self.command('--report', str(report))[0], 1)
        self.assertEqual(report.read_text('utf-8'), 'preserve')
        self.assertFalse((self.root / 'candidate.json').exists())
        self.assertEqual(self.command('--report', str(self.root / 'candidate.json'))[0], 1)
        self.assertFalse((self.root / 'candidate.json').exists())

    def test_unknown_short_code_rejected_and_defined_singleton_allowed(self):
        sh = self.plan['scenes'][0]['events'][1]['shots'][0]
        sh['picture'] = 'imageZ举起Prop3008。'
        self.save_plan()
        self.assertEqual(self.command()[0], 1)
        self.assertFalse((self.root / 'candidate.json').exists())
        sh['picture'] = 'Image1004查看屏幕，imageA在画外等候。'
        self.save_plan()
        self.assertEqual(self.command()[0], 0)

    def test_late_invalid_delta_has_no_partial_candidate_or_report(self):
        self.plan['scenes'][0]['events'][1]['shots'][0]['changes'] = {'a': {'space': ''}}
        self.save_plan()
        before = self.containers()
        self.assertEqual(self.command('--report', str(self.root / 'report.json'))[0], 1)
        self.assertEqual(before, self.containers())
        self.assertFalse((self.root / 'candidate.json').exists())
        self.assertFalse((self.root / 'report.json').exists())
