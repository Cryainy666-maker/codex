"""Synthetic video/repartition episode boundaries at real prompt creation entries."""
import contextlib
import copy
import io
import json
import tempfile
import unittest
from pathlib import Path
from test_workflow import Fixture, w
from synthetic_intake import make
import column_patch
import segment_patch
import segment_reflow
import first_draft

class PromptProductionScopeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='prompt-production-scope-')
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.f = Fixture(self.root/'fixture')
        self.video = self.root/'SYNTHETIC-source.mp4'
        self.video.write_bytes(b'SYNTHETIC placeholder; no real footage or viewing')
        path = make(self.video, self.f.pid, 'es', kind='video')
        record = w.load(path)
        scope = {'description':'SYNTHETIC source 01 -> production 03 and 04',
                 'source_episodes':['01'], 'production_episodes':['03','04']}
        record['scope'] = scope; record['paywall']['scan']['scope'] = scope
        record['sources'].append(dict(w.ref(self.f.script, path.parent), role='derived'))
        record['paywall'].update(last_free_episode='03', first_paid_episode='04',
            source_boundary={'last_free_episode':'01', 'first_paid_episode':'02'},
            mapping=[{'source_position':'SYNTHETIC source 01 marker','production_episode':'03',
                      'event':'SYNTHETIC mapped event','evidence':record['paywall']['scan']['evidence']}])
        w.write(path, record)
        self.intake = path
        self.f.p['workflow_intake'] = w.ref(path, self.f.pp.parent)
        self.f.p['target_episodes'] = ['03']
        self.f.p['workflow_contract_version'] = '1.6.7-a'
        for segment, episode in zip(self.f.b['segments'], ('03','04')):
            segment['episode'] = episode; segment['id'] = 'EP' + episode + '_A'
        self.f.save()

    def guard(self):
        return w.require_prompt_intake(self.f.p, self.f.pp.parent)

    def test_source_numbers_do_not_substitute_for_production_and_target_subset(self):
        self.assertEqual(self.guard()['scope']['production_episodes'], ['03','04'])
        self.f.p['target_episodes'] = ['3']; self.assertTrue(self.guard())
        self.f.p['target_episodes'] = ['03','04']; self.assertTrue(self.guard())
        for target in ('01','05'):
            self.f.p['target_episodes'] = [target]
            with self.assertRaisesRegex(ValueError, 'INTAKE_TARGET_EPISODES_OUTSIDE_PRODUCTION'):
                self.guard()
        self.f.p['target_episodes'] = ['03','3']
        with self.assertRaisesRegex(ValueError, 'INTAKE_TARGET_EPISODES_DUPLICATE'):
            self.guard()
        data = w.load(self.intake); data['scope'].pop('production_episodes'); data['paywall']['scan']['scope'] = data['scope']
        w.write(self.intake, data); self.f.p['workflow_intake'] = w.ref(self.intake, self.f.pp.parent)
        self.f.p['target_episodes'] = ['01']
        with self.assertRaisesRegex(ValueError, 'INTAKE_PRODUCTION_EPISODES_REQUIRED'):
            self.guard()

    def test_direct_preparation_patch_and_annotation_reject_target_outside_scope(self):
        p, project, _, _, _, _ = w.read_task(self.f.pp)
        with self.assertRaisesRegex(ValueError, 'INTAKE_EPISODE_OUTSIDE_TARGET:04'):
            first_draft.prepare_shot({}, {}, {}, {}, {'episode':'04'}, project=project, root=p.parent)
        with self.assertRaisesRegex(ValueError, 'INTAKE_EPISODE_OUTSIDE_TARGET:04'):
            segment_patch.apply(w, p, 'EP04_A', self.root/'missing.json')
        patch = self.root/'column.json'
        w.write(patch, {'protocol':'prompt-column-patch/1','project_id':self.f.pid,
            'before':column_patch.generation(w,p), 'segments':[{'id':'EP04_A',
            'before_sha256':w.object_hash(self.f.b['segments'][1]), 'set':{'sound':'SYNTHETIC new sound'}}]})
        with self.assertRaisesRegex(ValueError, 'INTAKE_EPISODE_OUTSIDE_TARGET:04'):
            column_patch.apply(w,p,patch)
        annotation = self.root/'annotation.json'
        w.write(annotation, {'project_id':self.f.pid,'segments':{'EP04_A':{'shots':{}}}})
        with self.assertRaisesRegex(ValueError, 'INTAKE_EPISODE_OUTSIDE_TARGET:04'):
            w.apply_annotations(p,annotation)
        # Reading/checking old completed work remains available.
        self.assertEqual(w.read_task(p)[1]['project_id'], self.f.pid)
        self.assertNotIn('INTAKE_', str(w.check(p,'draft')['errors']))

    def test_column_plan_is_scoped_and_reflow_refuses_to_rewrite_old_segments(self):
        result = column_patch.plan(w,self.f.pp)
        self.assertTrue(result['entries'])
        self.assertTrue(all(row['target'].startswith('EP03_A/') for row in result['entries']))
        with self.assertRaisesRegex(ValueError, 'INTAKE_EPISODE_OUTSIDE_TARGET:04'):
            segment_reflow.run(w,self.f.pp)

    def test_shared_resource_used_outside_target_is_not_rewritten(self):
        p, project, rp, resources, bp, batch = w.read_task(self.f.pp)
        item = next(row for row in resources['items'] if row['id'] == 'r2')
        patch = self.root/'shared-resource.json'
        w.write(patch, {'protocol':'prompt-column-patch/1','project_id':self.f.pid,
            'before':column_patch.generation(w,p), 'resources':[{'id':'r2',
            'before_sha256':w.object_hash(item),'set':{'anchors':['SYNTHETIC changed shared anchor']}}]})
        with self.assertRaisesRegex(ValueError, 'INTAKE_SHARED_RESOURCE_OUTSIDE_TARGET:r2'):
            column_patch.apply(w,p,patch)

    def test_segment_repair_does_not_rewrite_outside_target_boundary(self):
        from test_segment_replacement import SegmentReplacement
        fixture = SegmentReplacement(methodName='runTest'); fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        fixture.f.b['segments'][1]['episode'] = '02'
        fixture.f.p['target_episodes'] = ['01']
        w.save_task(fixture.f.pp, fixture.f.p, fixture.f.rp, fixture.f.r, fixture.f.bp, fixture.f.b)
        patch = fixture.insert_silent(fixture.template()); fixture.write_patch(patch)
        before = fixture.files()
        with self.assertRaisesRegex(ValueError, 'INTAKE_MECHANICAL_REPAIR_OUTSIDE_TARGET'):
            segment_patch.apply(w,fixture.f.pp,'EP01_A',fixture.patch_file,fixture.backup,True)
        self.assertEqual(before, fixture.files())
        self.assertFalse(fixture.backup.exists())

    def test_production_template_lists_only_current_target_shots(self):
        output = self.root/'production-template.json'
        stream = io.StringIO()
        with contextlib.redirect_stdout(stream):
            code = w.main(['production-template','--project',str(self.f.pp),'--out',str(output)])
        self.assertEqual(code,0,stream.getvalue())
        value = w.load(output)
        self.assertTrue(value['observations']['items'])
        self.assertTrue(all(row['target'].startswith('EP03_A/') for row in value['observations']['items']))
        self.assertTrue(all(row['segment_id'] == 'EP03_A' for row in value['editing']))
        self.assertTrue(all(target.startswith('EP03_A/') for target in value['camera_revision_context']['targets']))

    def test_column_write_refuses_intake_change_before_transaction(self):
        from unittest.mock import patch as mock_patch
        p, project, rp, resources, bp, batch = w.read_task(self.f.pp)
        target = batch['segments'][0]
        patch = self.root/'column-target.json'; backup = self.root/'column-backup.json'
        w.write(patch, {'protocol':'prompt-column-patch/1','project_id':self.f.pid,
            'before':column_patch.generation(w,p), 'segments':[{'id':target['id'],
            'before_sha256':w.object_hash(target),'set':{'sound':'SYNTHETIC revised sound'}}]})
        before = {name:(p.parent/name).read_bytes() for name in column_patch.NAMES}
        write = w.write
        def change_during_write(path, value, fresh=False):
            if Path(path).resolve() == backup.resolve():
                record = w.load(self.intake); record['scope']['production_episodes'] = ['04']
                write(self.intake,record)
            return write(path,value,fresh=fresh)
        with mock_patch.object(w,'write',side_effect=change_during_write):
            with self.assertRaisesRegex(ValueError,'TASK_EXTERNAL_INPUT_CHANGED'):
                column_patch.apply(w,p,patch,backup,True)
        self.assertEqual(before,{name:(p.parent/name).read_bytes() for name in column_patch.NAMES})

    def test_annotation_refuses_intake_change_before_transaction(self):
        from unittest.mock import patch as mock_patch
        from test_emotion_expression import ExpressionTests
        fixture = ExpressionTests(methodName='runTest'); fixture.setUp()
        self.addCleanup(fixture.tearDown)
        patch = fixture.selected_patch()
        intake = w.resolve(fixture.f.p['workflow_intake'],fixture.f.pp.parent)
        before = fixture.containers(); save = w.batch_runtime.save_containers
        def change_then_save(*args,**kwargs):
            data = w.load(intake); data['scope']['production_episodes'] = ['02']
            w.write(intake,data)
            return save(*args,**kwargs)
        with mock_patch.object(w.batch_runtime,'save_containers',side_effect=change_then_save):
            with self.assertRaisesRegex(ValueError,'TASK_EXTERNAL_INPUT_CHANGED'):
                fixture.apply(patch)
        self.assertEqual(before,fixture.containers())

    def test_compose_refuses_intake_change_during_render(self):
        from unittest.mock import patch as mock_patch
        from test_first_draft_cli import FirstDraftCliTests
        fixture = FirstDraftCliTests(methodName='runTest'); fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        intake = w.resolve(fixture.p['workflow_intake'],fixture.root)
        render = w.render_segment
        changed = []
        def render_then_change(*args,**kwargs):
            result = render(*args,**kwargs)
            if not changed:
                data = w.load(intake); data['scope']['production_episodes'] = ['02']
                w.write(intake,data); changed.append(True)
            return result
        with mock_patch.object(w,'render_segment',side_effect=render_then_change):
            code,result = fixture.command()
        self.assertEqual(code,1,result)
        self.assertIn('DRAFT_INPUT_CHANGED_DURING_COMPOSE',str(result))
        self.assertFalse((fixture.root/'candidate.json').exists())

    def test_worker_subset_is_limited_to_project_target(self):
        import novel_parallel
        p, project, rp, resources, bp, batch = w.read_task(self.f.pp)
        batch['segments'] = []
        w.save_task(p,project,rp,resources,bp,batch)
        with self.assertRaisesRegex(ValueError, 'WORKER_SCOPE_INVALID'):
            novel_parallel.worker_init(w,p,self.root/'outside-worker',['04'])
        result = novel_parallel.worker_init(w,p,self.root/'inside-worker',['3'])
        self.assertEqual(result['target_episodes'],['03'])
        self.assertEqual(w.read_task(result['project'])[1]['target_episodes'],['03'])

if __name__ == '__main__': unittest.main()
