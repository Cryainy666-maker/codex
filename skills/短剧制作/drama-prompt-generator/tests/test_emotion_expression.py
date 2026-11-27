"""Synthetic expression patch/display regressions; no semantic or media acceptance."""
import copy
import html
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from test_workflow import Fixture, w
import test_script_view as script_support


class ExpressionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='SYNTHETIC-expression-')
        self.f = Fixture(Path(self.tmp.name) / 'fixture')
        self.patch_file = Path(self.tmp.name) / 'expression-patch.json'

    def tearDown(self):
        self.tmp.cleanup()

    def save(self):
        # Save exactly the test mutation; the compatibility fixture must not repair it.
        w.save_task(self.f.pp, self.f.p, self.f.rp, self.f.r, self.f.bp, self.f.b)

    def renew_after_synthetic_source_edit(self):
        # The old evidence must reject changed bytes before a distinct synthetic decision.
        with self.assertRaisesRegex(ValueError, 'INTAKE_FILE_CHANGED'):
            w.require_prompt_intake(w.load(self.f.pp), self.f.pp.parent)
        from synthetic_intake import make as synthetic_intake
        import uuid
        record = synthetic_intake(self.f.script, self.f.pid, self.f.p.get('production_language', 'es'), tag='-' + uuid.uuid4().hex)
        self.f.p['workflow_intake'] = w.ref(record, self.f.pp.parent)
        self.save()

    def selected_patch(self, sid='EP01_B', shot='1', performance='话到这里放慢，留半口气再接完'):
        template = w.annotation_targets(self.f.pp)
        update = template['segments'][sid]['shots'][shot]['speech_updates'][0]
        update['performance'] = performance
        return {'project_id': template['project_id'],
                'segments': {sid: {'shots': {shot: {'speech_updates': [update]}}}}}

    def apply(self, value, write=True):
        w.write(self.patch_file, value)
        return w.apply_annotations(self.f.pp, self.patch_file, write)

    def containers(self):
        return {str(p): p.read_bytes() for p in (self.f.pp, self.f.rp, self.f.bp)}

    def assert_blocked_without_write(self, value):
        before = self.containers()
        result = self.apply(value)
        self.assertEqual(result['status'], 'BLOCKED', result)
        self.assertEqual(before, self.containers())
        self.assertFalse(result['quality_verified_by_tool'])
        return result

    def test_two_fragments_change_only_selected_performance_and_preserve_reviews(self):
        shot = self.f.b['segments'][1]['shots'][0]
        first = shot['speech'][0]
        second = copy.deepcopy(first)
        first['end'] = 5
        second.update(start=5, window_start=1, performance='后半句沿用原写法')
        shot['speech'].append(second)
        self.f.b['reviews']['pending_expression'] = {'status': 'pending', 'finding': '仍须人审'}
        self.save()
        before = copy.deepcopy(self.f.b)
        project, resources = w.load(self.f.pp), self.f.rp.read_bytes()
        value = self.selected_patch()
        expected = copy.deepcopy(before)
        expected['segments'][1]['shots'][0]['speech'][0]['performance'] = value['segments']['EP01_B']['shots']['1']['speech_updates'][0]['performance']
        result = self.apply(value)
        self.assertEqual(result['status'], 'ANNOTATION_APPLIED', result)
        self.assertEqual(result['speech_updates'], 1)
        self.assertEqual(w.read_task(self.f.pp)[-1], expected)
        project['batch']['sha256'] = w.digest(self.f.bp)
        self.assertEqual(w.load(self.f.pp), project)
        self.assertEqual(self.f.rp.read_bytes(), resources)

    def test_preview_does_not_write_and_reapply_is_idempotent(self):
        value = self.selected_patch()
        before = self.containers()
        self.assertEqual(self.apply(value, False)['status'], 'ANNOTATION_PREVIEW_NOT_WRITTEN')
        self.assertEqual(before, self.containers())
        self.assertEqual(self.apply(value)['speech_updates'], 1)
        written = self.containers()
        self.assertEqual(self.apply(value)['speech_updates'], 0)
        self.assertEqual(written, self.containers())

    def test_all_four_speech_types_accept_direct_and_legacy_natural_expression(self):
        segment = self.f.b['segments'][1]
        shot = segment['shots'][0]
        unit = next(u for u in self.f.b['story_units'] if u['id'] == shot['speech'][0]['unit_id'])
        route = next(v for v in self.f.r['voice_routes'] if v['id'] == shot['speech'][0]['voice_id'])
        for mode, expression in [('vo', '像把旧事慢慢说给自己听'), ('os', '话音压在心里，最后一个字悬住'),
                                 ('dialogue', '先把话递过去，再等对方接住'), ('offscreen', '从门外接话，距离保持不变'),
                                 ('vo', '悲伤回述，语气沉重'), ('os', '愤怒质问，语气强硬'),
                                 ('dialogue', '悲痛恳求，话语急切'), ('offscreen', '焦急提醒，语气急切')]:
            with self.subTest(mode=mode):
                unit['type'] = mode
                route['modes'] = [mode]
                shot['visible_ids'] = []
                self.f.raw[0]['scenes'][0]['beats'][3]['type'] = mode
                w.write(self.f.script, self.f.raw)
                self.renew_after_synthetic_source_edit()
                result = self.apply(self.selected_patch(performance=expression))
                self.assertEqual(result['status'], 'ANNOTATION_APPLIED', result)
                self.assertEqual(w.read_task(self.f.pp)[-1]['segments'][1]['shots'][0]['speech'][0]['performance'], expression)

    def test_project_identity_is_required_even_when_same_unit_ids_exist(self):
        value = self.selected_patch()
        for project_id in (None, 'another-drama-with-same-unit-ids'):
            with self.subTest(project_id=project_id):
                changed = copy.deepcopy(value)
                if project_id is None:
                    changed.pop('project_id')
                else:
                    changed['project_id'] = project_id
                self.assert_blocked_without_write(changed)

    def test_source_voice_window_speaker_and_audio_metadata_changes_stale_target(self):
        original = (copy.deepcopy(self.f.p), copy.deepcopy(self.f.r), copy.deepcopy(self.f.b), copy.deepcopy(self.f.names))
        value = self.selected_patch()
        for mutation in ('source', 'voice', 'window', 'speaker', 'audio_metadata'):
            with self.subTest(mutation=mutation):
                self.f.p, self.f.r, self.f.b, names = copy.deepcopy(original)
                sp = self.f.b['segments'][1]['shots'][0]['speech'][0]
                unit = next(u for u in self.f.b['story_units'] if u['id'] == sp['unit_id'])
                route = next(v for v in self.f.r['voice_routes'] if v['id'] == sp['voice_id'])
                if mutation == 'source':
                    unit['text'] = unit['text'].replace('firma', 'marca')
                elif mutation == 'voice':
                    route['description'] += '，结尾轻落'
                elif mutation == 'window':
                    sp['window_end'] -= 0.1
                elif mutation == 'speaker':
                    names[unit['speaker']]['name'] = 'Otra Inés'
                else:
                    next(i for i in self.f.r['items'] if i['id'] == route['resource_id'])['version'] = 'changed'
                w.write(self.f.name_file, names)
                self.save()
                self.assert_blocked_without_write(value)

    def test_actual_audio_bytes_do_not_stale_text_target_without_metadata_change(self):
        value = self.selected_patch()
        sp = self.f.b['segments'][1]['shots'][0]['speech'][0]
        route = next(v for v in self.f.r['voice_routes'] if v['id'] == sp['voice_id'])
        audio = next(i for i in self.f.r['items'] if i['id'] == route['resource_id'])
        path = w.resolve(audio['file'], self.f.pp.parent)
        path.write_bytes(path.read_bytes() + b'SYNTHETIC changed sample bytes')
        self.assertEqual(self.apply(value)['speech_updates'], 1)
        committed = self.containers()
        self.assertEqual(self.apply(value)['speech_updates'], 0)
        self.assertEqual(committed, self.containers())

    def test_actual_adopted_source_change_rejects_stale_batch_and_false_idempotence(self):
        value = self.selected_patch()
        self.assertEqual(self.apply(value)['speech_updates'], 1)
        self.f.raw[0]['scenes'][0]['beats'][3]['es'] = 'Esa no es mi marca.'
        w.write(self.f.script, self.f.raw)
        self.renew_after_synthetic_source_edit()
        self.assert_blocked_without_write(value)
        with self.assertRaisesRegex(ValueError, 'ADOPTED_SOURCE_STALE'):
            w.annotation_targets(self.f.pp)

    def test_unrelated_source_unit_change_keeps_local_patch_valid(self):
        value = self.selected_patch()
        self.f.raw[0]['scenes'][0]['beats'][0]['es'] = 'Inés sostiene el recibo.'
        w.write(self.f.script, self.f.raw)
        self.renew_after_synthetic_source_edit()
        self.assertEqual(self.apply(value)['speech_updates'], 1)

    def test_legacy_prefix_rejects_actual_source_mode_change(self):
        value = {'segments': {'EP01_B': {'shots': {'1': {'performance_prefix': '压低声音追问；'}}}}}
        self.f.raw[0]['scenes'][0]['beats'][3]['type'] = 'offscreen'
        w.write(self.f.script, self.f.raw)
        self.renew_after_synthetic_source_edit()
        self.assert_blocked_without_write(value)

    def test_concurrent_container_edit_is_preserved_instead_of_overwritten(self):
        value = self.selected_patch()
        old = w.read_task(self.f.pp)[-1]['segments'][1]['shots'][0]['speech'][0]['performance']
        commit = w.batch_runtime.save_containers

        def competing_writer(*args, **kwargs):
            pp, project, rp, resources, bp, batch = w.read_task(self.f.pp)
            batch['reviews']['competing_edit'] = {'status': 'pending', 'reason': 'SYNTHETIC edit before commit'}
            commit(w, pp, project, rp, resources, bp, batch)
            return commit(*args, **kwargs)

        with mock.patch.object(w.batch_runtime, 'save_containers', side_effect=competing_writer):
            with self.assertRaisesRegex(ValueError, 'TASK_EDIT_CONFLICT'):
                self.apply(value)
        written = w.read_task(self.f.pp)[-1]
        self.assertEqual(written['segments'][1]['shots'][0]['speech'][0]['performance'], old)
        self.assertEqual(written['reviews']['competing_edit']['status'], 'pending')

    def test_stale_before_blocks_but_stale_source_also_blocks_false_idempotence(self):
        value = self.selected_patch()
        sp = self.f.b['segments'][1]['shots'][0]['speech'][0]
        sp['performance'] = '另一次审稿改成的表达'
        self.save()
        self.assert_blocked_without_write(value)
        sp['performance'] = value['segments']['EP01_B']['shots']['1']['speech_updates'][0]['performance']
        next(u for u in self.f.b['story_units'] if u['id'] == sp['unit_id'])['text'] += ' Otra frase.'
        self.save()
        self.assert_blocked_without_write(value)

    def test_invalid_or_unknown_member_never_half_applies_valid_member(self):
        original = self.selected_patch()
        for defect in ('duplicate', 'unknown_unit', 'unknown_segment', 'unknown_shot', 'unknown_field', 'empty', 'shot_alias'):
            with self.subTest(defect=defect):
                value = copy.deepcopy(original)
                shots = value['segments']['EP01_B']['shots']
                updates = shots['1']['speech_updates']
                if defect == 'duplicate':
                    updates.append(copy.deepcopy(updates[0]))
                elif defect == 'unknown_unit':
                    other = copy.deepcopy(updates[0]); other['unit_id'] = 'unknown'
                    updates.append(other)
                elif defect == 'unknown_segment':
                    value['segments']['ghost'] = {'shots': {'1': copy.deepcopy(shots['1'])}}
                elif defect == 'unknown_shot':
                    shots['999'] = copy.deepcopy(shots['1'])
                elif defect == 'unknown_field':
                    updates[0]['emotion'] = 'not-an-authorized-field'
                elif defect == 'empty':
                    updates[0]['performance'] = '  '
                else:
                    shots['01'] = copy.deepcopy(shots['1'])
                self.assert_blocked_without_write(value)

    def test_ambiguous_source_speech_and_voice_are_rejected(self):
        original = (copy.deepcopy(self.f.r), copy.deepcopy(self.f.b))
        value = self.selected_patch()
        for defect in ('source', 'speech', 'voice', 'segment'):
            with self.subTest(defect=defect):
                self.f.r, self.f.b = copy.deepcopy(original)
                sp = self.f.b['segments'][1]['shots'][0]['speech'][0]
                if defect == 'source':
                    self.f.b['story_units'].append(copy.deepcopy(next(u for u in self.f.b['story_units'] if u['id'] == sp['unit_id'])))
                elif defect == 'speech':
                    self.f.b['segments'][1]['shots'][0]['speech'].append(copy.deepcopy(sp))
                elif defect == 'voice':
                    self.f.r['voice_routes'].append(copy.deepcopy(next(v for v in self.f.r['voice_routes'] if v['id'] == sp['voice_id'])))
                else:
                    self.f.b['segments'].append(copy.deepcopy(self.f.b['segments'][1]))
                self.save()
                self.assert_blocked_without_write(value)
                with self.assertRaises(ValueError):
                    w.annotation_targets(self.f.pp)

    def test_legacy_prefix_accepts_natural_text_once_for_single_visible_dialogue(self):
        value = {'segments': {'EP01_B': {'shots': {'1': {'performance_prefix': '把话咽回去一半再吐出来；'}}}}}
        self.assertEqual(self.apply(value)['performance_prefix'], 1)
        before = self.containers()
        self.assertEqual(self.apply(value)['performance_prefix'], 0)
        self.assertEqual(before, self.containers())

    def test_legacy_prefix_cannot_broadcast_or_invent_visible_face_for_other_modes(self):
        original = copy.deepcopy(self.f.b)
        value = {'segments': {'EP01_B': {'shots': {'1': {'performance_prefix': '自然接住上句话；'}}}}}
        for defect in ('two_speeches', 'vo', 'os', 'offscreen', 'absent', 'partial', 'offscreen_ids', 'mouth_excluded'):
            with self.subTest(defect=defect):
                self.f.b = copy.deepcopy(original)
                sh = self.f.b['segments'][1]['shots'][0]
                sp = sh['speech'][0]
                unit = next(u for u in self.f.b['story_units'] if u['id'] == sp['unit_id'])
                if defect == 'two_speeches':
                    sh['speech'].append(copy.deepcopy(sp))
                elif defect in ('vo', 'os', 'offscreen'):
                    unit['type'] = defect
                elif defect == 'absent':
                    sh['visible_ids'] = []
                else:
                    key = {'partial': 'partial_ids', 'offscreen_ids': 'offscreen_ids', 'mouth_excluded': 'mouth_visible_ids'}[defect]
                    sh['visibility'][key] = [] if defect == 'mouth_excluded' else [unit['speaker']]
                self.save()
                self.assert_blocked_without_write(value)

    def test_new_speech_order_and_legacy_order_preserve_exact_source(self):
        seg = self.f.b['segments'][1]
        sp = seg['shots'][0]['speech'][0]
        sp['performance'] = '先停住，再把尾音放下'
        unit = next(u for u in self.f.b['story_units'] if u['id'] == sp['unit_id'])
        route = next(v for v in self.f.r['voice_routes'] if v['id'] == sp['voice_id'])
        fragment = unit['text'][sp['start']:sp['end']]
        before = copy.deepcopy((unit, sp, route))
        for version, expected in [('1.6.7-a', f"Inés {route['code']}（现场对白；{sp['performance']}）：“{fragment}”"),
                                  ('1.6.5-a', f"Inés {route['code']}：“{fragment}”（现场对白；{sp['performance']}）")]:
            self.f.p.update(workflow_contract_version=version, _path=str(self.f.pp))
            body = w.render_segment(self.f.p, self.f.r, self.f.b, seg)
            self.assertIn(expected, body)
        self.assertEqual(before, (unit, sp, route))

    def test_blank_performance_is_hard_error_and_keywords_never_auto_verify(self):
        sp = self.f.b['segments'][1]['shots'][0]['speech'][0]
        for expression in ('把最后一个字留给对方', '紧张；嘴唇微启，眼神避开'):
            sp['performance'] = expression
            self.save()
            result = w.check(self.f.pp, 'draft')
            codes = {x['code'] for x in result['warnings']}
            self.assertFalse({'DIALOGUE_EMOTION_MISSING', 'MICRO_EXPRESSION_MISSING'} & codes)
            self.assertFalse(result['quality_verified_by_tool'])
        sp['performance'] = ' '
        self.save()
        self.assertIn('SPEECH_PERFORMANCE_REQUIRED', {x['code'] for x in w.check(self.f.pp, 'draft')['errors']})

    def test_expression_change_invalidates_actual_dependencies_and_keeps_unrelated_targets(self):
        for label in ('C', 'D'):
            segment = copy.deepcopy(self.f.b['segments'][1])
            segment.update(id='EP01_' + label, label=label)
            for i, sh in enumerate(segment['shots'], 1):
                sh['photography']['unit_id'] = 'independent-' + label + str(i)
            self.f.b['segments'].append(segment)
        self.save()
        segment_ids = [s['id'] for s in self.f.b['segments']]
        before = {sid: w.snapshot(self.f.pp, sid) for sid in segment_ids}
        targets = {t['target']: t['subject_sha256'] for t in w.continuity_targets(self.f.pp)}
        self.apply(self.selected_patch())
        after = {sid: w.snapshot(self.f.pp, sid) for sid in segment_ids}
        # Existing local signatures include immediate neighbours; D depends on C/D.
        self.assertEqual(before['EP01_D'], after['EP01_D'])
        self.assertNotEqual(before['EP01_B'], after['EP01_B'])
        changed = {t['target'] for t in w.continuity_targets(self.f.pp) if targets[t['target']] != t['subject_sha256']}
        self.assertIn('shot:EP01_B/shot01', changed)
        self.assertNotIn('shot:EP01_A/shot01', changed)

    def test_script_mapping_keeps_each_expression_escapes_html_and_preserves_pending(self):
        view = script_support.ScriptView()
        view.setUp()
        try:
            expressions = [' 先等 <对方> & 再开口 "别急" ', '尾音落在这里；' + '不截断' * 90, '最后轻轻接住。']
            shots = view.batch['segments'][0]['shots']
            for sh, expression in zip(shots, expressions):
                sh['speech'][0]['performance'] = expression
            rows = view.rows()
            mappings = [m for r in rows if r.get('unit_id') == 'u1' for m in r['mappings']]
            self.assertEqual([m['performance'] for m in mappings], [expressions[0], expressions[1], expressions[2], expressions[2]])
            pending = next(r['pending'] for r in rows if r.get('unit_id') == 'u3')
            self.assertIn('尚无对应镜头', pending)
            body = script_support.export.compile_export(view.f.api, view.f.pp)['00_提示词.html']['text']
            for expression in expressions:
                self.assertIn('本句表达：' + html.escape(expression), body)
            self.assertNotIn('<对方>', body)
            silent = next(r for r in rows if r['kind'] == 'silent')
            self.assertEqual(silent['text'], '')
            self.assertNotIn('mappings', silent)
            missing = next(r for r in rows if r.get('unit_id') == 'u2')['mappings'][0]
            self.assertEqual(missing['performance'], '')
            self.assertIn('待核（本句表达缺失）', body)
        finally:
            view.tearDown()


if __name__ == '__main__':
    unittest.main()
