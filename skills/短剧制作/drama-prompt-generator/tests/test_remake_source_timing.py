"""SYNTHETIC software control inspired by EP01-S043; not a footage review."""
import copy
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from test_remake_routing import routed_fixture, refresh, attach_script_map, w, rc
from test_remake_compose import transfer_plan
from test_first_draft import inputs, d, pw
import test_first_draft_cli as cli_fixture

class SourceTiming(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='source-timing-')
        self.addCleanup(self.tmp.cleanup)
        self.f = routed_fixture(Path(self.tmp.name) / 'fixture')
        f = self.f
        first, second = f.b['segments'][0]['shots']
        for shot, seconds in ((first, 2.5), (second, 2.966666667)):
            shot['duration'] = seconds
            for sp in shot['speech']:
                sp['window_end'] = min(sp['window_end'], seconds)
        first['speech'][0]['window_end'] = 2.5
        second['angle_key'] = first['angle_key']
        second['photography'].update({key: copy.deepcopy(first['photography'][key])
            for key in ('unit_id', 'viewpoint_key', 'path_id')})
        second['photography']['relation'] = 'continue'
        second['transition'] = '保持当前取景，延续同一动作阶段'
        f.p['config']['camera_policy']['max_seconds'] = 6.0
        obs_path = w.resolve(f.p['sources']['observations'], f.pp.parent)
        obs = w.load(obs_path)
        fact = next(x for x in obs['items'] if x['id'] == second['source_fact_id'])
        fact['source_camera'] = {k: second[k] for k in ('size', 'motion', 'angle_key', 'camera', 'framing')}
        fact['source_camera'].update(relation='continue', photography={k: copy.deepcopy(second['photography'][k])
            for k in rc.OBSERVED_PHOTO if k in second['photography']})
        w.write(obs_path, obs)
        f.p['sources']['observations'] = w.ref(obs_path, f.pp.parent)
        data = w.load(f.source_map)
        data['entries'][0]['shots'].extend(data['entries'][1]['shots'])
        data['entries'][0]['shots'][1]['source_shot_id'] = data['entries'][0]['shots'][0]['source_shot_id']
        data['entries'][0]['shots'][0]['source_position'].update(start=0, end=2.5)
        data['entries'][0]['shots'][1]['source_position'].update(start=2.5, end=5.466666667)
        obs = w.load(obs_path)
        for target in data['entries'][0]['shots']:
            observed = next(x for x in obs['items'] if x['id'] == target['source_fact_id'])
            observed['source_span'] = copy.deepcopy(target['source_position'])
        w.write(obs_path, obs)
        f.p['sources']['observations'] = w.ref(obs_path, f.pp.parent)
        data['entries'].pop(1)
        parent = w.resolve(data['parent_maps'][0], f.source_map.parent)
        up = w.load(parent)
        up['entries'][0]['source_shots'][0]['end'] = 5.466666667
        up['entries'].pop(1)
        w.write(parent, up)
        data['parent_maps'][0] = {**w.ref(parent, f.source_map.parent), 'role':'source_map'}
        w.write(f.source_map, data)
        f.p, f.b = rc.bind(f.p, f.b, f.pp.parent, f.source_map)
        refresh(f)
        attach_script_map(f)

    def test_double_parent_contiguous_true_source_unit_beyond_three(self):
        codes = self.f.errors()
        self.assertNotIn('REMAKE_SOURCE_MAP_INVALID', codes)
        self.assertNotIn('REMAKE_SOURCE_CUT_CHANGED', codes)
        self.assertNotIn('REMAKE_SOURCE_SHOT_SHORTENED', codes)
        self.assertNotIn('CONTINUOUS_CAMERA_UNIT_TOO_LONG', codes)

    def test_missing_or_wrong_observed_span_never_gets_cap(self):
        f = self.f
        obs_path = w.resolve(f.p['sources']['observations'], f.pp.parent)
        baseline = w.load(obs_path)
        fact_id = f.b['segments'][0]['shots'][0]['source_fact_id']
        for change in ('missing', 'wrong_range', 'wrong_video', 'wrong_target', 'no_reviewer', 'no_evidence'):
            obs = copy.deepcopy(baseline)
            fact = next(x for x in obs['items'] if x['id'] == fact_id)
            if change == 'missing':
                fact.pop('source_span')
            elif change == 'wrong_range':
                fact['source_span']['end'] -= 0.1
            elif change == 'wrong_video':
                fact['source_span']['video'] = copy.deepcopy(f.p['sources']['script'])
            elif change == 'wrong_target': fact['target'] = 'wrong/shot01'
            elif change == 'no_reviewer': fact['reviewer'] = ''
            else: fact['evidence'] = None
            w.write(obs_path, obs)
            f.p['sources']['observations'] = w.ref(obs_path, f.pp.parent)
            with self.subTest(change=change):
                self.assertEqual(rc.verified_source_unit_caps(f.p, f.b, f.pp.parent), {})

    def test_stale_parent_and_observations_never_get_cap(self):
        f = self.f
        parent = w.resolve(f.p['remake']['source_map'], f.pp.parent)
        original = parent.read_bytes()
        parent.write_bytes(original + b' ')
        self.assertEqual(rc.verified_source_unit_caps(f.p, f.b, f.pp.parent), {})
        parent.write_bytes(original)
        obs = w.resolve(f.p['sources']['observations'], f.pp.parent)
        original = obs.read_bytes()
        obs.write_bytes(original + b' ')
        self.assertEqual(rc.verified_source_unit_caps(f.p, f.b, f.pp.parent), {})
        obs.write_bytes(original)

    def test_one_parent_and_unreviewed_policy_never_get_cap(self):
        f = self.f
        path = w.resolve(f.p['remake']['source_map'], f.pp.parent)
        original = path.read_bytes()
        for change in ('one_parent', 'unreviewed', 'no_reason', 'no_source'):
            p = copy.deepcopy(f.p)
            if change == 'one_parent':
                data = w.load(path)
                data['parent_maps'] = data['parent_maps'][:1]
                w.write(path, data)
                p['remake']['source_map'] = w.ref(path, f.pp.parent)
            elif change == 'unreviewed': p['config']['camera_policy']['status'] = 'pending'
            elif change == 'no_reason': p['config']['camera_policy']['reason'] = ''
            else: p['config']['camera_policy']['source'] = None
            with self.subTest(change=change):
                self.assertEqual(rc.verified_source_unit_caps(p, f.b, f.pp.parent), {})
            if change == 'one_parent':
                path.write_bytes(original)

    def test_policy_cap_remains_binding(self):
        f = self.f
        f.p['config']['camera_policy']['max_seconds'] = 4
        refresh(f)
        self.assertIn('CONTINUOUS_CAMERA_UNIT_TOO_LONG', f.errors())

    def test_specific_narrow_exception_is_not_widened(self):
        f = self.f
        unit = f.b['segments'][0]['shots'][0]['photography']['unit_id']
        f.p['config']['camera_policy']['exceptions'] = [{'project_id': f.p['project_id'], 'unit_id': unit,
            'targets': ['EP01_A/shot01', 'EP01_A/shot02'], 'max_seconds': 2.9,
            'reason': 'SYNTHETIC narrow limit', 'source': f.p['config']['camera_policy']['source']}]
        refresh(f)
        self.assertIn('CONTINUOUS_CAMERA_UNIT_TOO_LONG', f.errors())

    def test_redesign_forged_cut_and_unjustified_extension_never_get_cap(self):
        for change in ('redesign', 'cut', 'extension'):
            f = self.f
            batch = copy.deepcopy(f.b)
            shot = batch['segments'][0]['shots'][1]
            if change == 'redesign': shot['remake_binding']['execution_mode'] = 'redesign'
            elif change == 'cut': shot['photography']['relation'] = 'cut'
            else: shot['duration'] += 0.1
            with self.subTest(change=change):
                self.assertEqual(rc.verified_source_unit_caps(f.p, batch, f.pp.parent), {})

    def test_source_speaker_or_voice_mode_change_never_gets_cap(self):
        f = self.f
        for field, value in (('speaker', 'wrong-person'), ('type', 'dialogue')):
            batch = copy.deepcopy(f.b)
            uid = batch['segments'][0]['shots'][0]['speech'][0]['unit_id']
            next(x for x in batch['story_units'] if x['id'] == uid)[field] = value
            with self.subTest(field=field):
                problems = []
                rc.validate(f.p, batch, f.pp.parent, lambda *args: None,
                            lambda *args: problems.append(args[0]))
                self.assertIn('REMAKE_SOURCE_SPEAKER_OR_TYPE_CHANGED', problems)
                self.assertEqual(rc.verified_source_unit_caps(f.p, batch, f.pp.parent), {})

    def test_valid_speech_extension_has_exact_current_range(self):
        f = self.f
        shot = f.b['segments'][0]['shots'][1]
        shot['duration'] += 0.1
        data = w.load(f.source_map)
        target = data['entries'][0]['shots'][1]
        target['timing_adjustment'] = {'reason': 'SYNTHETIC speech extension',
            'speech_ranges': [{key: sp[key] for key in ('unit_id', 'start', 'end')}
                              for sp in shot['speech']]}
        w.write(f.source_map, data)
        f.p, f.b = rc.bind(f.p, f.b, f.pp.parent, f.source_map)
        caps = rc.verified_source_unit_caps(f.p, f.b, f.pp.parent)
        self.assertAlmostEqual(caps[shot['photography']['unit_id']], 5.566666667)
        target['timing_adjustment']['speech_ranges'][0]['end'] -= 1
        w.write(f.source_map, data)
        f.p, f.b = rc.bind(f.p, f.b, f.pp.parent, f.source_map)
        self.assertEqual(rc.verified_source_unit_caps(f.p, f.b, f.pp.parent), {})

    def test_gap_overlap_and_reverse_source_pieces_rejected(self):
        f = self.f
        baseline = w.load(f.source_map)
        for change in ('gap', 'overlap', 'reverse'):
            data = copy.deepcopy(baseline)
            first, second = data['entries'][0]['shots']
            if change == 'gap': second['source_position']['start'] += 0.1
            elif change == 'overlap': second['source_position']['start'] -= 0.1
            else: first['source_position'], second['source_position'] = second['source_position'], first['source_position']
            w.write(f.source_map, data)
            p = copy.deepcopy(f.p)
            p['remake']['source_map'] = w.ref(f.source_map, f.pp.parent)
            with self.subTest(change=change):
                with self.assertRaisesRegex(ValueError, 'REMAKE_'):
                    rc.expected_bindings(p, f.b, f.pp.parent)
                self.assertEqual(rc.verified_source_unit_caps(p, f.b, f.pp.parent), {})

    def test_continuous_source_unit_across_generation_segments(self):
        f = self.f
        first = f.b['segments'][0]
        moved = first['shots'].pop()
        split = copy.deepcopy(first)
        split['id'] = 'EP01_X'
        split['shots'] = [moved]
        f.b['segments'].insert(1, split)
        f.b['segments'][2]['shots'][0]['continuity']['from'] = 'EP01_X/shot01'
        obs_path = w.resolve(f.p['sources']['observations'], f.pp.parent)
        obs = w.load(obs_path)
        next(x for x in obs['items'] if x['id'] == moved['source_fact_id'])['target'] = 'EP01_X/shot01'
        w.write(obs_path, obs)
        f.p['sources']['observations'] = w.ref(obs_path, f.pp.parent)
        data = w.load(f.source_map)
        data['entries'][0]['shots'][1]['target'] = 'EP01_X/shot01'
        w.write(f.source_map, data)
        f.p, f.b = rc.bind(f.p, f.b, f.pp.parent, f.source_map)
        caps = rc.verified_source_unit_caps(f.p, f.b, f.pp.parent)
        self.assertAlmostEqual(caps[moved['photography']['unit_id']], 5.466666667)
        f.save()
        self.assertNotIn('CONTINUOUS_CAMERA_UNIT_TOO_LONG', f.errors())


class SourceTimingAuthor(unittest.TestCase):
    def test_full_author_compose_continuous_unit(self):
        self._author_compose()

    def test_changed_source_during_emitter_rejects_candidate(self):
        for dependency in ('video', 'frame_evidence', 'policy_evidence', 'exception_evidence'):
            with self.subTest(dependency=dependency):
                self._author_compose(mutate_source=dependency)

    def test_recompose_continuous_unit(self):
        self._author_compose(existing_batch=True)

    def test_recompose_changed_source_during_emitter_rejects_candidate(self):
        for dependency in ('video', 'frame_evidence', 'policy_evidence', 'exception_evidence'):
            with self.subTest(dependency=dependency):
                self._author_compose(mutate_source=dependency, existing_batch=True)

    def _author_compose(self, *, mutate_source=None, existing_batch=False):
        with tempfile.TemporaryDirectory(prefix='source-author-') as tmp:
            cli = cli_fixture.FirstDraftCliTests()
            cli.setUp()
            self.addCleanup(cli.doCleanups)
            root = cli.root
            p, resources, batch, names, plan = cli.p, cli.r, cli.b, cli.n, cli.plan
            transfer_plan(root, p, batch, plan)
            evidence = root / 'synthetic-source.bin'
            frame_evidence = root / 'synthetic-frame.bin'
            frame_evidence.write_bytes(b'SYNTHETIC frame evidence')
            policy_evidence = root / 'synthetic-policy.bin'
            policy_evidence.write_bytes(b'SYNTHETIC policy evidence')
            p['config']['camera_policy'] = {'project_id': p['project_id'], 'status': 'reviewed',
                'reviewer': 'SYNTHETIC oracle', 'reason': 'Synthetic fixture only',
                'max_seconds': 6, 'source': pw.ref(policy_evidence, root)}
            event = plan['scenes'][0]['events'][0]
            first = event['shots'][0]
            second = copy.deepcopy(first)
            first['duration'], second['duration'] = 2.5, 2.966666667
            first['speech'][0].update(start=0, end=7, window_start=0, window_end=2.5)
            second['speech'][0].update(start=7, end=15, window_start=0, window_end=2.9)
            first.update(picture='Image1004扶门，自然说出前半句。', changes={}, action_phases=[])
            first.pop('action_seconds', None)
            second['photography']['relation'] = 'continue'
            second['source_fact_id'] = 'synthetic-continuation-fact'
            event['shots'].append(second)
            source_map = root / 'prompts-map.json'
            data = pw.load(source_map)
            analysis = root / 'analysis-map.json'
            upstream = pw.load(analysis)
            original = data['entries'][0]['shots'][0]
            continued = copy.deepcopy(original)
            continued.update(target='EP01_A/shot02', source_fact_id=second['source_fact_id'])
            original['source_position'].update(start=0, end=2.5)
            continued['source_position'].update(start=2.5, end=5.466666667)
            data['entries'][0]['shots'].append(continued)
            data['entries'][1]['shots'][0]['target'] = 'EP01_A/shot03'
            data['entries'][1]['shots'][0]['source_position'].update(start=5.466666667, end=7.866666667)
            upstream['entries'][0]['source_shots'][0]['end'] = 5.466666667
            upstream['entries'][1]['source_shots'][0].update(start=5.466666667, end=7.866666667)
            pw.write(analysis, upstream)
            data['parent_maps'][0] = {**pw.ref(analysis, root), 'role': 'source_map'}
            script_entries = []
            for index, entry in enumerate(data['entries']):
                old = upstream['entries'][index]
                script_id = 'script_' + entry['id']
                script_entries.append({'id':script_id, 'execution_mode':'source_transfer',
                    'source_event_ids':[old['id']], 'unit_ids':entry['unit_ids'],
                    'source_shots':copy.deepcopy(old['source_shots'])})
                entry['source_event_ids'] = [script_id]
            script = root / 'script-map.json'
            pw.write(script, {'protocol':rc.MAP_PROTOCOL, 'project_id':p['project_id'], 'stage':'script',
                              'entries':script_entries, 'parent_maps':[copy.deepcopy(data['parent_maps'][0])]})
            data['parent_maps'].append({**pw.ref(script, root), 'role':'source_map'})
            pw.write(source_map, data)
            p['remake']['source_map'] = pw.ref(source_map, root)
            observation = root / 'observations.json'
            obs = pw.load(observation)
            fact = copy.deepcopy(obs['items'][0])
            fact['id'] = second['source_fact_id']
            fact['source_camera']['relation'] = 'continue'
            obs['items'].insert(1, fact)
            for entry in data['entries']:
                for target in entry['shots']:
                    row = next(x for x in obs['items'] if x['id'] == target['source_fact_id'])
                    row.update(target=target['target'], reviewer='SYNTHETIC oracle',
                               basis='Synthetic source fixture only', evidence=pw.ref(frame_evidence, root),
                               source_span=copy.deepcopy(target['source_position']))
            pw.write(observation, obs)
            p['sources']['observations'] = pw.ref(observation, root)
            for ev, entry in zip(plan['scenes'][0]['events'], data['entries']):
                for shot, target in zip(ev['shots'], entry['shots']):
                    shot['remake_binding'] = {'event_id':entry['id'], 'execution_mode':'source_transfer',
                        'source_fact_id':target['source_fact_id'], 'source_shot_id':target['source_shot_id'],
                        'source_map_sha256':p['remake']['source_map']['sha256']}
            plan['input_sha256'] = d.input_subject(p, resources, batch, names)
            result = d.compose(p, resources, batch, names, plan)
            shots = result['segments'][0]['shots']
            self.assertEqual(shots[0]['photography']['unit_id'], shots[1]['photography']['unit_id'])
            self.assertEqual(shots[1]['photography']['relation'], 'continue')
            self.assertEqual([(sp['start'],sp['end']) for sh in shots[:2] for sp in sh['speech']], [(0,7),(7,15)])
            exception_evidence = root / 'synthetic-exception.bin'
            exception_evidence.write_bytes(b'SYNTHETIC narrow exception evidence')
            if mutate_source == 'exception_evidence':
                unit = shots[2]['photography']['unit_id']
                self.assertNotEqual(unit, shots[0]['photography']['unit_id'])
                p['config']['camera_policy']['exceptions'] = [{'project_id': p['project_id'],
                    'unit_id': unit, 'targets': ['EP01_A/shot03'], 'max_seconds': 2.9,
                    'reason': 'SYNTHETIC narrow exception', 'source': pw.ref(exception_evidence, root)}]
                plan['input_sha256'] = d.input_subject(p, resources, batch, names)
            pw.write(root/'project.json', p)
            cli.plan = plan
            cli.save_plan()
            if existing_batch:
                old = d.compose(p, resources, batch, names, plan)
                cli_fixture.synthetic_inventory(p, old, batch['coarse_segments'])
                pw.write(root/'batch.json', old)
                p['batch'] = pw.ref(root/'batch.json', root)
                pw.write(root/'project.json', p)
                plan['input_sha256'] = d.input_subject(p, resources, old, names,
                    construction_contract=plan.get('construction_contract'))
                cli.plan = plan
                cli.save_plan()
            if mutate_source:
                render = pw.render_segment
                changed = {'video': evidence, 'frame_evidence': frame_evidence,
                           'policy_evidence': policy_evidence,
                           'exception_evidence': exception_evidence}[mutate_source]
                def mutate_after_render(*args, **kwargs):
                    rendered = render(*args, **kwargs)
                    changed.write_bytes(changed.read_bytes() + b' SYNTHETIC MUTATION')
                    return rendered
                with mock.patch.object(pw, 'render_segment', side_effect=mutate_after_render):
                    code, report = cli.command('--report', str(root/'source-timing-report.json'))
                self.assertNotEqual(code, 0, report)
                expected = ('DRAFT_CAMERA_EXCEPTION_SOURCE_MISSING_OR_CHANGED'
                            if mutate_source == 'exception_evidence' else 'DRAFT_CONTINUOUS_CAMERA_UNIT_TOO_LONG')
                self.assertIn(expected, str(report))
                self.assertFalse((root/'candidate.json').exists())
                return
            code, report = cli.command('--report', str(root/'source-timing-report.json'))
            self.assertEqual(code, 0, report)
            if existing_batch:
                self.assertEqual(report['status'], 'RECOMPOSE_CANDIDATE_NOT_REVIEWED')
            candidate = pw.load(root/'candidate.json')
            self.assertEqual(candidate['segments'][0]['shots'][1]['photography']['relation'], 'continue')

if __name__ == '__main__':
    unittest.main()
