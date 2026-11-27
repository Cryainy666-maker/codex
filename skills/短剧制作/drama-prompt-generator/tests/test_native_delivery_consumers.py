"""Synthetic records and real offline consumers; never a media or user acceptance."""
import copy
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from test_workflow167 import fixed_fixture, w, rt

SKILLS = Path(os.environ.get('NOVEL_VIDEO_SKILLS_ROOT') or Path(__file__).resolve().parents[2]).resolve()
PYTHON = sys.executable


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


class NativeDelivery(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='synthetic-native-delivery-')
        self.root = Path(self.tmp.name)
        self.f = fixed_fixture(self.root/'project')
        self.f.raw[0].update(title_zh='合成测试集名', title_es='Título sintético')
        self.f.raw[0]['scenes'][0]['heading_zh'] = '合成大厅 夜 内'
        for i, beat in enumerate(self.f.raw[0]['scenes'][0]['beats']):
            beat['zh'] = '合成测试中文对照' + str(i)
        for person in self.f.names.values():
            person['zh'] = '合成中文称谓'
        w.write(self.f.script, self.f.raw); w.write(self.f.name_file, self.f.names)
        self.f.p['sources']['script'] = w.ref(self.f.script, self.f.pp.parent)
        self.f.p['sources']['names'] = w.ref(self.f.name_file, self.f.pp.parent)
        from synthetic_intake import rebind_changed
        rebind_changed(self.f.p, self.f.pp.parent)
        self.f.b['story_units'] = w.normalize_script(self.f.raw, self.f.names)
        self.f.save()
        self.f.synthetic_auto_contracts = False
        self.f.reviews()
        self.out = self.root/'out'
        self.state = self.root/'delivery.json'

    def tearDown(self):
        self.tmp.cleanup()

    def record(self, audio=False):
        self.assertEqual(w.build(self.f.pp, self.out, package_registered_audio=audio)['status'], 'DRAFT_EXPORT_WRITTEN')
        result = w.record_delivery(self.f.pp, self.state, self.out)
        self.assertEqual(result['status'], 'TEXT_DELIVERY_RECORDED_NOT_MEDIA', result)
        return self.out/'00_提示词.html'

    def verify(self, project=None, state=None, out=None):
        return w.verify_delivery(project or self.f.pp, state or self.state, out or self.out)

    def test_current_delivery_for_both_audio_modes_and_cli(self):
        for audio in (False, True):
            with self.subTest(audio=audio):
                if audio:
                    self.tearDown(); self.setUp()
                html = self.record(audio)
                report = self.verify()
                self.assertEqual(report['status'], 'NATIVE_DELIVERY_CURRENT', report)
                self.assertIs(report['package_registered_audio'], audio)
                command = [PYTHON, '-B', '-X', 'utf8', str(w.PACKAGE/'scripts/prompt_workflow.py'), 'verify-delivery',
                           '--project',str(self.f.pp),'--state',str(self.state),'--out',str(self.out)]
                completed = subprocess.run(command, capture_output=True, text=True, encoding='utf8')
                self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
                self.assertEqual(json.loads(completed.stdout)['html_sha256'], w.digest(html))

    def test_missing_wrong_project_and_unrecorded_kind(self):
        self.record()
        self.assertEqual(self.verify(state=self.root/'missing')['status'], 'BLOCKED')
        other = self.root/'other.json'; w.write(other, dict(w.load(self.state), project_id='another'))
        self.assertEqual(self.verify(state=other)['status'], 'BLOCKED')
        state = w.load(self.state); state.pop('product_kind'); w.write(self.state, state)
        self.assertEqual(w.batch_status(self.f.pp, self.state)['package_status'], 'current')
        self.assertEqual(self.verify()['status'], 'BLOCKED')

    def test_different_html_and_tamper_with_refreshed_manifest_and_state_hash(self):
        html = self.record()
        elsewhere = self.root/'other'; shutil.copytree(self.out, elsewhere)
        self.assertEqual(self.verify(out=elsewhere)['status'], 'BLOCKED')
        html.write_text(html.read_text(encoding='utf8').replace('La puerta','La mentira'), encoding='utf8')
        manifest = rt.export_work_root(self.f.pp, self.out)/'manifest.json'
        data = w.load(manifest); data['files'] = [w.ref(w.resolve(row, self.out), self.out) for row in data['files']]; w.write(manifest, data)
        state = w.load(self.state)
        state['shared_outputs']['00_提示词.html']['file'] = w.ref(html, self.state.parent)
        state['shared_outputs']['manifest.json']['file'] = w.ref(manifest, self.state.parent)
        w.write(self.state, state)
        self.assertEqual(self.verify()['status'], 'BLOCKED')

    def test_source_change_and_recorded_execution_change(self):
        self.record()
        original = self.f.bp.read_bytes()
        self.f.bp.write_bytes(original+b' ')
        self.assertEqual(self.verify()['status'], 'BLOCKED')
        self.f.bp.write_bytes(original)
        state = w.load(self.state); state['execution_identity']['render_version'] -= 1; w.write(self.state, state)
        self.assertEqual(self.verify()['status'], 'BLOCKED')

    def test_missing_native_report_and_wrong_template(self):
        self.record()
        state = w.load(self.state); original = copy.deepcopy(state)
        del state['native_reports']['verify']; w.write(self.state, state)
        self.assertEqual(self.verify()['status'], 'BLOCKED')
        w.write(self.state, original)
        self.f.p['workflow_contract_version'] = '1.6.6-a'; self.f.save()
        self.assertEqual(self.verify()['status'], 'BLOCKED')

    def test_real_execution_member_change_is_rejected(self):
        self.record()
        member = w.PACKAGE/'scripts/fixed_export.py'; original = member.read_bytes()
        try:
            member.write_bytes(original+b'\n# synthetic test mutation\n')
            self.assertEqual(self.verify()['status'], 'BLOCKED')
        finally:
            member.write_bytes(original)
        self.assertEqual(self.verify()['status'], 'NATIVE_DELIVERY_CURRENT')

    def test_consumers_recheck_same_html_and_state(self):
        html = self.record()
        checker = w.PACKAGE/'scripts/prompt_workflow.py'
        cmd = [PYTHON,'-B','-X','utf8',str(SKILLS/'jumeng-storyboard-operator/scripts/verify_native_prompt.py'),
               '--project',str(self.f.pp),'--state',str(self.state),'--html',str(html),'--prompt-workflow',str(checker)]
        env=dict(os.environ, NOVEL_VIDEO_SKILLS_ROOT=str(SKILLS))
        process = subprocess.run(cmd,capture_output=True,text=True,encoding='utf8',env=env)
        self.assertEqual(process.returncode, 0, process.stdout+process.stderr)
        wrong=cmd[:-1]+[str(SKILLS/'jumeng-storyboard-operator/scripts/verify_native_prompt.py')]
        self.assertNotEqual(subprocess.run(wrong,capture_output=True,text=True,encoding='utf8',env=env).returncode,0)
        pipeline = module('synthetic_pipeline', SKILLS/'drama-remake-adaptation-pipeline/scripts/pipeline.py')
        pipeline.PROMPT_ROOT = w.PACKAGE
        self.assertEqual(pipeline.verify_prompt_delivery(self.f.pp,html,self.state)['status'], 'NATIVE_DELIVERY_CURRENT')
        controller = module('synthetic_controller', SKILLS/'drama-novel-video-controller/scripts/controller.py')
        manifest = w.PACKAGE/'bundle-manifest.json'; data = w.load(manifest)
        contract = w.PACKAGE/'SKILL.md'
        def ref(path): return {'path':str(path.resolve()),'sha256':w.digest(path)}
        pin = {'execution_manifest':ref(manifest),'producer_file':ref(checker),'contract_file':ref(contract),
               'producer_version':data['version'],'execution_revision':data['candidate_revision'],'contract_major':1}
        state = {'project_id':self.f.pid,'project_root':str(self.root),'modules':{'prompt':pin},
                 'paused':False,'renders':{},'source':ref(self.f.script),'workflow_intake':self.f.p['workflow_intake']}
        request = {'prompt_project':ref(self.f.pp),'prompt_export':ref(html),'prompt_state':ref(self.state),
                   'renderer_file':ref(w.PACKAGE/'scripts/fixed_export.py')}
        old = os.environ.get('NOVEL_VIDEO_SKILLS_ROOT'); os.environ['NOVEL_VIDEO_SKILLS_ROOT'] = str(SKILLS)
        try:
            with self.assertRaisesRegex(ValueError, 'FILE_REFERENCE_REQUIRED'):
                controller.execute(state,'project-render',{k:v for k,v in request.items() if k != 'prompt_state'})
            produced = controller.execute(state,'project-render',request)
            render = state['renders'][produced['render_id']]
            self.assertEqual(controller.verify_native_render(state,render)['status'], 'NATIVE_DELIVERY_CURRENT')
            scope = self.f.p['target_episodes']; outputs = [ref(html)]
            subject = controller.semantic_hash({'goal':'prompts','project_id':self.f.pid,'source_sha256':state['source']['sha256'],
                                               'project_sha256':w.digest(self.f.pp),'scope':scope,'outputs':outputs})
            people = [dict(reviewer=name, observation='synthetic only', version=subject,
                           at='2026-01-01T00:00:00Z', evidence=ref(self.f.evidence)) for name in ('author','main','partner')]
            review = {'project_id':self.f.pid,'goal':'prompts','subject_sha256':subject,'scope':scope,
                      'observation':'synthetic only','open_issues':[],'evidence':ref(self.f.evidence),
                      'author':'author','author_review':people[0],'main_review':people[1],'partner_review':people[2],
                      'discussion':'synthetic only','discussion_at':'2026-01-01T00:01:00Z'}
            review_path=self.root/'synthetic-review.json'; w.write(review_path,review)
            goal={'project':ref(self.f.pp),'scope':scope,'outputs':outputs,'review':ref(review_path),'render_id':produced['render_id']}
            self.assertEqual(controller.verify_goal(state,'prompts',goal)['professional_status'],'PROMPT_RECORDS_CURRENT')
            data = w.load(self.state); data['history'].append({'changed':'after render'}); w.write(self.state,data)
            with self.assertRaisesRegex(ValueError,'FILE_MISSING_OR_CHANGED'):
                controller.verify_native_render(state,render)
            with self.assertRaisesRegex(ValueError,'FILE_MISSING_OR_CHANGED'):
                controller.verify_goal(state,'prompts',goal)
            self.assertEqual(subprocess.run(cmd,capture_output=True,text=True,encoding='utf8',env=env).returncode, 0)
        finally:
            if old is None: os.environ.pop('NOVEL_VIDEO_SKILLS_ROOT',None)
            else: os.environ['NOVEL_VIDEO_SKILLS_ROOT'] = old


if __name__ == '__main__':
    unittest.main()
