"""Source coverage is shared by current wrappers; legacy evidence stays explicit."""
import copy
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import types
import unittest
import test_pipeline as fixtures
import test_coordination as coordination

ROOT=Path(__file__).resolve().parents[1]

def load(name):
    spec=importlib.util.spec_from_file_location('integration_'+name, ROOT/'scripts'/(name+'.py'))
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module

class EvidenceIntegrationTests(unittest.TestCase):
    def test_new_init_enables_evidence_without_touching_legacy_state(self):
        case=fixtures.PipelineTests();case.setUp();self.addCleanup(case.doCleanups)
        current=fixtures.p.init(case.base/'new-project',case.videos,case.novel,case.script)
        self.assertEqual(current['source_evidence_contract'],'remake-source-evidence/1')
        self.assertEqual(current['reconstruction_review_contract'],'remake-generated-comparison/1')
        self.assertNotIn('source_evidence_contract',case.state)

    def test_current_analysis_submit_requires_evidence_before_acceptance(self):
        case=fixtures.PipelineTests();case.setUp();self.addCleanup(case.doCleanups)
        case.media_patch.stop()  # Strict integration, no simulated evidence checker.
        case.state['source_evidence_contract']='remake-source-evidence/1'
        path,_=case.manifest('analysis')
        with self.assertRaisesRegex(ValueError,'SOURCE_EVIDENCE_REQUIRED'):
            fixtures.p.submit(case.state,case.root,'analysis',path)
        self.assertEqual(case.state['stages']['analysis']['status'],'working')

    def test_legacy_missing_contract_cannot_submit_new_analysis_without_evidence(self):
        case=fixtures.PipelineTests();case.setUp();self.addCleanup(case.doCleanups)
        case.media_patch.stop()
        self.assertNotIn('source_evidence_contract',case.state)
        path,_=case.manifest('analysis')
        with self.assertRaisesRegex(ValueError,'SOURCE_EVIDENCE_REQUIRED'):
            fixtures.p.submit(case.state,case.root,'analysis',path)
        self.assertEqual(case.state['stages']['analysis']['status'],'working')

    def test_unknown_contract_values_are_rejected(self):
        case=fixtures.PipelineTests();case.setUp();self.addCleanup(case.doCleanups)
        for field,code in [('source_evidence_contract','UNKNOWN_SOURCE_EVIDENCE_CONTRACT'),
                           ('reconstruction_review_contract','UNKNOWN_RECONSTRUCTION_REVIEW_CONTRACT')]:
            state=copy.deepcopy(case.state);state[field]='future-or-invalid/9'
            with self.subTest(field=field), self.assertRaisesRegex(ValueError,code):
                fixtures.p.validate_state(state,case.root)

    def test_legacy_new_binding_and_generation_require_targets_and_comparison(self):
        case=coordination.CoordinationTests();case.setUp();self.addCleanup(case.doCleanups)
        case.finish()
        case.media_patch.stop()  # No mock for either required preflight in these negatives.
        path=case.receipt('binding');data=fixtures.p.read(path)
        del data['units'][0]['source_targets'];path=case.save_receipt(data)
        with self.assertRaisesRegex(ValueError,'BOUND_SOURCE_TARGETS_REQUIRED'):
            fixtures.p.handoff(case.state,case.root,path)
        fixtures.p.handoff(case.state,case.root,case.receipt('binding'))
        path=case.receipt('generation');data=fixtures.p.read(path)
        del data['units'][0]['source_comparison'];path=case.save_receipt(data)
        with self.assertRaisesRegex(ValueError,'GENERATED_COMPARISON_REQUIRED'):
            fixtures.p.handoff(case.state,case.root,path)

    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'),'FFmpeg tools required')
    def test_independent_and_unified_wrappers_share_real_coverage_and_are_readonly(self):
        with tempfile.TemporaryDirectory(prefix='remake-evidence-integration-') as temporary:
            root=Path(temporary);video=root/'source.mp4'
            subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','testsrc=size=128x96:rate=10:duration=1',
                            '-c:v','libx264','-pix_fmt','yuv420p','-n',str(video)],check=True)
            source=load('source_evidence');pipeline=load('pipeline');unified=load('unified_remake')
            mapping={'protocol':'remake-source-map/1','project_id':'synthetic','stage':'analysis',
                     'entries':[{'id':'event','execution_mode':'source_transfer','source_shots':[
                         {'id':'shot','video':source.ref(video),'start':0,'end':1}]}]}
            path=root/'map.json';path.write_text(json.dumps(mapping),encoding='utf-8')
            prepared=source.prepare(path,root/'evidence',ROOT.parent/'ffmpeg-skill'/'scripts')
            mapping['source_evidence']=prepared['source_evidence'];path.write_text(json.dumps(mapping),encoding='utf-8')
            before={str(p):source.digest(p) for p in root.rglob('*') if p.is_file()}
            received={'sources':[dict(source.ref(video),role='primary')]}
            intake=types.SimpleNamespace(file_ref=lambda ref,base:source.valid_ref(ref,base))
            a=pipeline.validate_stage_source_map(path,'synthetic','analysis',evidence_required=True,
                                               expected_videos=[source.ref(video)])
            b=unified.source_evidence_check(pipeline,received,intake,path,mapping,root,'synthetic',True)
            self.assertTrue(a['coverage_verified'] and b['coverage_verified'])
            self.assertEqual(a['files'],b['files'])
            self.assertEqual(before,{str(p):source.digest(p) for p in root.rglob('*') if p.is_file()})
            # Changing an unselected source end cannot be hidden by an intact selected clip.
            broken=copy.deepcopy(mapping);broken['entries'][0]['source_shots'][0]['end']=.9
            path.write_text(json.dumps(broken),encoding='utf-8')
            with self.assertRaises(ValueError):
                pipeline.validate_stage_source_map(path,'synthetic','analysis',evidence_required=True)

if __name__=='__main__':unittest.main()
