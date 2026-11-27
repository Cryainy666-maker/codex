import contextlib
import io
import json
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import test_pipeline as inherited

p = inherited.p


class ReleaseTests(unittest.TestCase):
    setUpBase = inherited.PipelineTests.setUp
    put = inherited.PipelineTests.put
    manifest = inherited.PipelineTests.manifest
    submit = inherited.PipelineTests.submit
    accept = inherited.PipelineTests.accept

    def setUp(self):
        self.setUpBase()
        self.compat = self.base / 'drama-remake-prompt-compat'
        for name in ('SKILL.md', 'scripts/prompt_workflow.py', 'scripts/remake_contract.py', 'scripts/doctor.py'):
            file = self.compat / name
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text('1.6.7-a fixture only', encoding='utf-8')
        self.prompt_patch = patch.object(p, 'PROMPT_ROOT', self.compat)
        self.prompt_patch.start()
        self.addCleanup(self.prompt_patch.stop)

    def to_prompts(self):
        for stage in ('analysis', 'script', 'assets'):
            self.accept(stage, self.submit(stage))

    def test_contract_167_and_prompts_without_txt(self):
        self.assertEqual(self.state['workflow_contract_version'], '1.6.7-a')
        self.assertNotIn('prompt_txt', p.REQUIRED['prompts'])
        self.to_prompts()
        path, manifest = self.manifest('prompts')
        self.assertNotIn('prompt_txt', manifest['deliverables'])
        p.submit(self.state, self.root, 'prompts', path)
        self.assertEqual(p.status(self.state)['status'], 'awaiting_user_review')

    def test_release_local_dependencies_frozen_and_changes_block_accept(self):
        self.to_prompts()
        delivery = self.submit('prompts')
        files = self.state['stages']['prompts']['files']
        for dependency in p.prompt_dependencies():
            self.assertIn(str(dependency.resolve()), files)
        target = self.compat / 'scripts/remake_contract.py'
        target.write_text('changed execution semantics', encoding='utf-8')
        self.assertEqual(p.stale(self.state), [])
        self.assertIn(str(target.resolve()), p.tool_changes(self.state))
        with self.assertRaisesRegex(ValueError, 'VERSION_CHANGED'):
            self.accept('prompts', delivery)

    def test_missing_local_engine_refuses_prompt_submit(self):
        self.to_prompts()
        manifest, _ = self.manifest('prompts')
        (self.compat / 'scripts/prompt_workflow.py').unlink()
        with self.assertRaisesRegex(ValueError, 'PROMPT_DELIVERY_VERIFY_FAILED'):
            p.submit(self.state, self.root, 'prompts', manifest)
        self.assertEqual(self.state['stages']['prompts']['status'], 'working')

    def test_prompt_project_requires_routing_and_current_map(self):
        self.to_prompts()
        path, manifest = self.manifest('prompts')
        project_path = Path(manifest['deliverables']['prompt_project'][0])
        original = p.read(project_path)
        for update, error in (({'workflow_contract_version': '1.6.6-a'}, 'PROMPT_PROJECT_CONTRACT'),
                              ({'remake': {}}, 'PROMPT_REMAKE_ROUTING'),
                              ({'remake': {'protocol': 'remake-routing/1'}}, 'PROMPT_SOURCE_MAP_REFERENCE')):
            p.save(project_path, {**original, **update})
            with self.assertRaisesRegex(ValueError, error):
                p.submit(self.state, self.root, 'prompts', path)
        p.save(project_path, original)
        mapping = project_path.parent / original['remake']['source_map']['path']
        mapping.write_text('changed', encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'PROMPT_SOURCE_MAP_CHANGED'):
            p.submit(self.state, self.root, 'prompts', path)

    def test_prompt_project_map_stays_in_project_and_is_frozen(self):
        self.to_prompts()
        path, manifest = self.manifest('prompts')
        project_path = Path(manifest['deliverables']['prompt_project'][0])
        project = p.read(project_path)
        original_bytes = project_path.read_bytes()
        original = project['remake']['source_map'].copy()
        outside = self.put('outside-map.json', '{}')
        project['remake']['source_map'] = {'path': str(outside), 'sha256': p.sha(outside)}
        p.save(project_path, project)
        with self.assertRaisesRegex(ValueError, 'PATH_OUTSIDE_PROJECT'):
            p.submit(self.state, self.root, 'prompts', path)
        project_path.write_bytes(original_bytes)
        p.submit(self.state, self.root, 'prompts', path)
        mapping = project_path.parent / original['path']
        self.assertIn(str(mapping.resolve()), self.state['stages']['prompts']['files'])
        mapping.write_text('changed after submit', encoding='utf-8')
        self.assertIn(str(mapping.resolve()), p.stale(self.state))

    def test_prompt_project_and_source_map_match_pipeline_identity(self):
        self.to_prompts()
        path, manifest = self.manifest('prompts')
        project_path = Path(manifest['deliverables']['prompt_project'][0])
        project = p.read(project_path)
        mapping_path = project_path.parent / project['remake']['source_map']['path']
        mapping = p.read(mapping_path)
        project_bytes, mapping_bytes = project_path.read_bytes(), mapping_path.read_bytes()
        calls = self.gate_mock.call_count
        for wrong_id in (None, 'another-drama-project'):
            with self.subTest(container='project', project_id=wrong_id):
                project['project_id'] = wrong_id
                p.save(project_path, project)
                with self.assertRaisesRegex(ValueError, 'PROMPT_PROJECT_ID_MISMATCH'):
                    p.submit(self.state, self.root, 'prompts', path)
            project['project_id'] = self.state['project_id']
            with self.subTest(container='source_map', project_id=wrong_id):
                mapping['project_id'] = wrong_id
                p.save(mapping_path, mapping)
                project['remake']['source_map']['sha256'] = p.sha(mapping_path)
                p.save(project_path, project)
                with self.assertRaisesRegex(ValueError, 'PROMPT_SOURCE_MAP_PROJECT_ID_MISMATCH'):
                    p.submit(self.state, self.root, 'prompts', path)
        self.assertEqual(self.gate_mock.call_count, calls)
        mapping_path.write_bytes(mapping_bytes)
        project_path.write_bytes(project_bytes)
        p.submit(self.state, self.root, 'prompts', path)
        self.assertEqual(p.status(self.state)['status'], 'awaiting_user_review')

    def prompt_map(self):
        path, manifest = self.manifest('prompts')
        project_path = Path(manifest['deliverables']['prompt_project'][0])
        project = p.read(project_path)
        mapping_path = project_path.parent / project['remake']['source_map']['path']
        return path, project_path, project, mapping_path, p.read(mapping_path)

    def save_prompt_map(self, project_path, project, mapping_path, mapping):
        p.save(mapping_path, mapping)
        project['remake']['source_map']['sha256'] = p.sha(mapping_path)
        p.save(project_path, project)

    def test_missing_or_wrong_role_accepted_parent_refused(self):
        self.to_prompts()
        path, project_path, project, mapping_path, mapping = self.prompt_map()
        original = mapping['parent_maps']
        for parents in (None, [], [{**original[0], 'role': 'other'}]):
            with self.subTest(parents=parents):
                mapping['parent_maps'] = parents
                self.save_prompt_map(project_path, project, mapping_path, mapping)
                with self.assertRaisesRegex(ValueError, 'PROMPT_ACCEPTED_PARENT_MAP_REQUIRED'):
                    p.submit(self.state, self.root, 'prompts', path)

    def test_random_same_project_parent_and_wrong_accepted_hash_refused(self):
        self.to_prompts()
        path, project_path, project, mapping_path, mapping = self.prompt_map()
        parent = mapping['parent_maps'][0].copy()
        fake = mapping_path.parent / 'random-parent.json'
        p.save(fake, {'protocol': 'remake-source-map/1', 'project_id': self.state['project_id'],
                      'entries': [{'id': 'source-event-1'}]})
        mapping['parent_maps'] = [{'role': 'source_map', 'path': fake.name, 'sha256': p.sha(fake)}]
        self.save_prompt_map(project_path, project, mapping_path, mapping)
        with self.assertRaisesRegex(ValueError, 'PROMPT_ACCEPTED_PARENT_MAP_REQUIRED'):
            p.submit(self.state, self.root, 'prompts', path)
        mapping['parent_maps'] = [{**parent, 'sha256': '0' * 64}]
        self.save_prompt_map(project_path, project, mapping_path, mapping)
        with self.assertRaisesRegex(ValueError, 'PROMPT_ACCEPTED_PARENT_MAP_VERSION_MISMATCH'):
            p.submit(self.state, self.root, 'prompts', path)

    def test_script_source_map_must_also_be_accepted_parent(self):
        self.accept('analysis', self.submit('analysis'))
        script_manifest, manifest = self.manifest('script')
        script_map = script_manifest.parent / 'script-source-map.json'
        original_script_map = Path(manifest['deliverables']['source_map'][0])
        p.save(script_map, inherited.w.rebase_refs(p.read(original_script_map), original_script_map.parent, script_map.parent))
        manifest['deliverables']['source_map'] = [str(script_map)]
        contract = p.read(manifest['gate']['contract'])
        contract['workflows'][0]['outputs'].append(str(script_map))
        p.save(manifest['gate']['contract'], contract)
        p.save(script_manifest, manifest)
        self.accept('script', p.submit(self.state, self.root, 'script', script_manifest))
        self.accept('assets', self.submit('assets'))
        path, project_path, project, mapping_path, mapping = self.prompt_map()
        project_bytes, mapping_bytes = project_path.read_bytes(), mapping_path.read_bytes()
        original = mapping['parent_maps']
        self.assertEqual(len(original), 2)
        mapping['parent_maps'] = original[:1]
        self.save_prompt_map(project_path, project, mapping_path, mapping)
        with self.assertRaisesRegex(ValueError, 'PROMPT_ACCEPTED_PARENT_MAP_REQUIRED'):
            p.submit(self.state, self.root, 'prompts', path)
        mapping_path.write_bytes(mapping_bytes)
        project_path.write_bytes(project_bytes)
        p.submit(self.state, self.root, 'prompts', path)
        self.assertEqual(p.status(self.state)['status'], 'awaiting_user_review')

    def test_script_source_map_required_at_submission_and_final_binding(self):
        self.accept('analysis', self.submit('analysis'))
        path, manifest = self.manifest('script')
        del manifest['deliverables']['source_map']
        p.save(path, manifest)
        with self.assertRaisesRegex(ValueError, 'DELIVERABLE_REQUIRED:source_map'):
            p.submit(self.state, self.root, 'script', path)
        self.accept('script', self.submit('script'))
        self.accept('assets', self.submit('assets'))
        path, _, _, _, _ = self.prompt_map()
        del self.state['stages']['script']['deliverables']['source_map']
        with self.assertRaisesRegex(ValueError, 'PROMPT_ACCEPTED_PARENT_MAP_REQUIRED:script'):
            p.submit(self.state, self.root, 'prompts', path)

    def test_stage_source_maps_validate_protocol_identity_and_stage_on_submit(self):
        for stage in ('analysis', 'script'):
            path, manifest = self.manifest(stage)
            mapping_path = Path(manifest['deliverables']['source_map'][0])
            original = p.read(mapping_path)
            for field, value, error in (('stage', None, 'STAGE_SOURCE_MAP_STAGE_MISMATCH'),
                                        ('stage', 'analysis' if stage == 'script' else 'script', 'STAGE_SOURCE_MAP_STAGE_MISMATCH'),
                                        ('stage', 'unknown', 'STAGE_SOURCE_MAP_STAGE_MISMATCH'),
                                        ('protocol', 'other/1', 'STAGE_SOURCE_MAP_PROTOCOL_REQUIRED'),
                                        ('project_id', 'other-project', 'STAGE_SOURCE_MAP_PROJECT_ID_MISMATCH')):
                with self.subTest(stage=stage, field=field, value=value):
                    invalid = {**original, field: value}
                    if value is None:
                        invalid.pop(field)
                    p.save(mapping_path, invalid)
                    with self.assertRaisesRegex(ValueError, error):
                        p.submit(self.state, self.root, stage, path)
            p.save(mapping_path, original)
            self.accept(stage, p.submit(self.state, self.root, stage, path))

    def test_accepted_parent_maps_recheck_stage_protocol_and_identity(self):
        self.to_prompts()
        _, _, _, mapping_path, mapping = self.prompt_map()
        for stage in ('analysis', 'script'):
            accepted = self.state['stages'][stage]
            parent_path = Path(accepted['deliverables']['source_map'][0])
            original = p.read(parent_path)
            ref = next(ref for ref in mapping['parent_maps']
                       if p.resolve(mapping_path.parent, ref['path']) == parent_path)
            for field, value, error in (('stage', None, 'STAGE_SOURCE_MAP_STAGE_MISMATCH'),
                                        ('stage', 'analysis' if stage == 'script' else 'script', 'STAGE_SOURCE_MAP_STAGE_MISMATCH'),
                                        ('protocol', 'other/1', 'STAGE_SOURCE_MAP_PROTOCOL_REQUIRED'),
                                        ('project_id', 'other-project', 'STAGE_SOURCE_MAP_PROJECT_ID_MISMATCH')):
                with self.subTest(stage=stage, field=field, value=value):
                    invalid = {**original, field: value}
                    if value is None:
                        invalid.pop(field)
                    p.save(parent_path, invalid)
                    # Synthetic accepted hashes isolate the semantic-header recheck from stale detection.
                    ref['sha256'] = accepted['files'][str(parent_path)] = p.sha(parent_path)
                    with self.assertRaisesRegex(ValueError, error):
                        p.validate_prompt_parent_maps(self.state, mapping, mapping_path)
            p.save(parent_path, original)
            ref['sha256'] = accepted['files'][str(parent_path)] = p.sha(parent_path)
        self.assertIsNone(p.validate_prompt_parent_maps(self.state, mapping, mapping_path))

    def doctor(self, version='1.6.7-a', status='READY'):
        (self.compat / 'SKILL.md').write_text(
            '---\nmetadata:\n  version: "' + version + '"\n  revision: 10\n---\n', encoding='utf-8')
        installed = self.base / 'codex/skills'
        for name in ('drama-asset-workflow/SKILL.md', 'ffmpeg-skill/SKILL.md', 'jy-sound-workflow/SKILL.md',
                     'hit-drama-novel-adapter/references/analysis-and-adaptation.md',
                     'hit-drama-novel-adapter/references/paywall-and-payoff.md'):
            file = installed / name
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text('fixture', encoding='utf-8')
        (installed / 'drama-asset-workflow/SKILL.md').write_text(
            '---\nmetadata:\n  version: "2.5.2"\n---\n', encoding='utf-8')
        localization = installed / 'drama-asset-workflow/references/localization/SKILL.md'
        localization.parent.mkdir(parents=True, exist_ok=True)
        localization.write_text('fixture current localization', encoding='utf-8')
        source = self.base / 'source-skills'
        for name in ('neutral-spanish-localization', 'bgm-emotion-library'):
            file = source / name / 'SKILL.md'
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text('fixture', encoding='utf-8')
        gate = self.put('gate.py', 'fixture')
        output = io.StringIO()
        with patch.object(p, 'SOURCE_ROOT', source), patch.object(p, 'GATE_TOOL', gate), \
             patch.object(p, 'RUNTIME_CONFIG', {'skill_roots': {'drama-asset-workflow': str(installed / 'drama-asset-workflow'), 'localization': str(localization.parent)}}), \
             patch.dict(p.os.environ, {'CODEX_HOME': str(installed.parent)}), \
             patch.object(p.sys, 'argv', ['pipeline.py', 'doctor']), \
             patch.object(p.subprocess, 'run', return_value=SimpleNamespace(
                 returncode=0, stdout=json.dumps({'status': status}), stderr='')) as run, \
             contextlib.redirect_stdout(output):
            code = p.main()
        return code, json.loads(output.getvalue()), run

    def test_doctor_calls_local_entry_without_shared_prompt_install(self):
        code, result, run = self.doctor()
        self.assertEqual(code, 0, result)
        self.assertEqual(result['workflow_contract_version'], '1.6.7-a')
        self.assertEqual(result['prompt_engine'], str(self.compat))
        self.assertEqual(result['prompt_skill'], {'version': '1.6.7-a', 'revision': 10})
        self.assertEqual(result['asset_skill'], {'version': '2.5.2', 'revision': None})
        self.assertFalse(result['quality_verified_by_tool'])
        self.assertEqual(run.call_args.args[0][-1], str(self.compat / 'scripts/doctor.py'))
        self.assertNotIn('drama-prompt-generator', str(result['dependencies']))

    def test_skill_metadata_does_not_infer_missing_values_from_body(self):
        path = self.put('no-metadata.md', '---\nname: fixture\n---\nmetadata:\n  version: "2.5.2"\n')
        self.assertEqual(p.skill_metadata(path), {'version': None, 'revision': None})

    def test_doctor_rejects_old_contract_and_nonready_engine(self):
        code, result, run = self.doctor(version='1.6.6-a')
        self.assertEqual(code, 1)
        self.assertIn('NINE_COLUMN_CONTRACT_UNAVAILABLE', result['error'])
        run.assert_not_called()
        code, result, _ = self.doctor(status='UNSUPPORTED')
        self.assertEqual(code, 1)
        self.assertIn('PROMPT_COMPAT_DOCTOR_NOT_READY', result['error'])


if __name__ == '__main__':
    unittest.main()
