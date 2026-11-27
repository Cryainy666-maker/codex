"""Offline integration probes; no platform calls, generated media or human approvals."""
import copy
import io
import json
import contextlib
import unittest
from pathlib import Path
from unittest.mock import patch

import test_pipeline as inherited
p = inherited.p


class CurrentSpecialistsTests(unittest.TestCase):
    setUp = inherited.PipelineTests.setUp
    put = inherited.PipelineTests.put
    manifest = inherited.PipelineTests.manifest
    submit = inherited.PipelineTests.submit
    accept = inherited.PipelineTests.accept

    def through_script(self):
        for stage in ('analysis', 'script'):
            self.accept(stage, self.submit(stage))

    def test_top_level_version_is_read_without_body_guessing(self):
        path = self.put('version.md', '---\nname: dreama\nversion: 1.0.4\n---\n')
        self.assertEqual(p.skill_metadata(path), {'version': '1.0.4', 'revision': None})

    def test_script_uses_current_adapter_and_localization_routes(self):
        producer = p.stage_producer('script')
        self.assertIn('specialists', producer['entry'])
        self.assertIn('hit-drama-novel-adapter', producer['entry'])
        paths = p.stage_skills('script')
        self.assertTrue(any(root.name == 'localization' for root in paths))
        self.assertFalse(any('02_自建执行技能' in str(root) for root in paths))

    def cast_manifest(self):
        self.through_script()
        path, manifest = self.manifest('assets')
        manifest['asset_mode'] = 'cast_plan'
        manifest['deferred_images'] = ['Image1001 = heroine evening costume, user will supply']
        manifest['deliverables']['actual_assets'] = []
        plan = path.parent / 'character-plan.html'
        plan.write_text('<html><body>Original positioning and wardrobe plan; images deferred.</body></html>', encoding='utf-8')
        manifest['deliverables']['character_plan'] = [str(plan)]
        contract_path = Path(manifest['gate']['contract'])
        contract = p.read(contract_path)
        contract['workflows'][0]['outputs'].append(str(plan))
        p.save(contract_path, contract)
        p.save(path, manifest)
        return path

    def test_cast_plan_can_submit_truthful_missing_main_images(self):
        path = self.cast_manifest()
        p.submit(self.state, self.root, 'assets', path)
        record = self.state['stages']['assets']
        self.assertEqual(record['asset_mode'], 'cast_plan')
        self.assertEqual(record['deliverables']['actual_assets'], [])
        self.assertIn('drama-asset-workflow-cast-plan', record['producer']['entry'])
        self.assertTrue(record['deferred_images'])

    def test_production_still_rejects_empty_actual_images(self):
        path = self.cast_manifest()
        manifest = p.read(path)
        manifest['asset_mode'] = 'production'
        p.save(path, manifest)
        with self.assertRaisesRegex(ValueError, 'DELIVERABLE_REQUIRED:actual_assets'):
            p.submit(self.state, self.root, 'assets', path)

    def test_cast_plan_cannot_hide_missing_character_plan(self):
        path = self.cast_manifest()
        manifest = p.read(path)
        manifest['deliverables'].pop('character_plan')
        p.save(path, manifest)
        with self.assertRaisesRegex(ValueError, 'CHARACTER_PLAN_REQUIRED'):
            p.submit(self.state, self.root, 'assets', path)

    def test_helper_only_update_preserves_content_approval_but_requires_recheck(self):
        helper = p.skill_root('drama-asset-workflow') / 'scripts/identity.py'
        helper.parent.mkdir()
        helper.write_text('# SYNTHETIC original check\n', encoding='utf-8')
        self.through_script()
        delivery = self.submit('assets')
        self.accept('assets', delivery)
        helper.write_text('# SYNTHETIC changed check\n', encoding='utf-8')
        self.assertIn(str(helper.resolve()), p.tool_changes(self.state))
        self.assertEqual(self.state['stages']['assets']['status'], 'accepted')
        self.assertEqual(p.stale(self.state), [])

    def test_unresolved_key_judgment_is_not_accepted_by_ninety_percent_vote(self):
        path, manifest = self.manifest('analysis')
        independent = {'subject_sha256': 'a' * 64, 'functions': [{
            'reviewers': ['author', 'buddy'], 'blocking_issues': [],
            'points': [{'root': 'agree', 'buddy': 'agree'} for _ in range(9)]
                      + [{'root': 'agree', 'buddy': 'disagree'}]}]}
        p.save(manifest['reviews']['independent'], independent)
        with self.assertRaisesRegex(ValueError, 'INDEPENDENT_CONSENSUS_REQUIRED'):
            p.submit(self.state, self.root, 'analysis', path)

    def test_prompt_version_text_is_a_real_tracked_dependency(self):
        version_file = self.compat / 'scripts/version.txt'
        version_file.write_text('SYNTHETIC current build', encoding='utf-8')
        baseline = p.snapshot(p.prompt_dependencies())
        self.assertIn(str(version_file.resolve()), baseline)
        version_file.write_text('SYNTHETIC changed build', encoding='utf-8')
        self.assertIn(str(version_file.resolve()), p.changed(baseline))

    def test_missing_current_localization_never_falls_back_to_retired_copy(self):
        with patch.object(p, 'RUNTIME_CONFIG', {}), patch.dict(p.os.environ, {'CODEX_HOME': str(self.base / 'empty-codex')}):
            expected = p.PACKAGE_ROOT.parent / 'drama-asset-workflow/references/localization'
            self.assertEqual(p.skill_root('localization'), expected)
            self.assertTrue((expected / 'SKILL.md').is_file())
            with patch.object(p, 'selected_skills_root', return_value=self.base / 'empty-release/skills'):
                missing = p.skill_root('localization') / 'SKILL.md'
                self.assertEqual(missing, self.base / 'empty-release/skills/drama-asset-workflow/references/localization/SKILL.md')
                with self.assertRaisesRegex(ValueError, 'MISSING_OR_EMPTY_FILE'):
                    p.snapshot([missing])

    def test_retired_package_root_is_not_an_allowed_project_root(self):
        self.assertEqual(p.LEGACY_PACKAGES, ())
        with self.assertRaisesRegex(ValueError, 'USE_ISOLATED_PROJECTS_ROOT'):
            p.validate_root(self.base.parent / 'retired-release/projects/project', new=False)


if __name__ == '__main__':
    unittest.main()
