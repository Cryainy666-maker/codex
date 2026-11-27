"""Real specialist and controller commands over an isolated synthetic segment. No media."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from test_controller import c


class NativeSegmentReview(unittest.TestCase):
    def test_first_segment_reaches_three_independent_review_roles_before_next_segment(self):
        skills = Path(os.environ.get('NOVEL_VIDEO_SKILLS_ROOT') or Path(__file__).resolve().parents[2]).resolve()
        producer = skills / 'drama-prompt-generator'
        sys.path.insert(0, str(producer / 'tests'))
        self.addCleanup(sys.path.remove, str(producer / 'tests'))
        from test_segment_review import SegmentReview, api as workflow
        fixture = SegmentReview()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        t, segment = fixture.t, fixture.seg
        t.p['config']['speech_output'] = workflow.DIALOGUE_ONLY
        t.p['config'].update(timing_profile='fast-narration/2', shot_max=2.0)
        fixture.sh.update(duration=1.8, purpose='看清门框与人物的站位关系')
        t.b['segments'] = []
        t.store()
        project = t.root / 'project.json'
        task = tempfile.TemporaryDirectory()
        self.addCleanup(task.cleanup)
        root = Path(task.name)
        (root / 'work').mkdir()
        (root / 'downloads').mkdir()
        env = dict(os.environ, PYTHONUTF8='1', NOVEL_VIDEO_SKILLS_ROOT=str(skills))
        env.pop('NOVEL_VIDEO_CONFIG', None)
        def file(path):
            return {'path':str(path.resolve()), 'sha256':c.digest(path)}
        def write(name, obj):
            path = root / 'downloads' / name
            path.write_text(json.dumps(obj,ensure_ascii=False),encoding='utf8')
            return file(path)
        def cli(cmd, data):
            path = write('input.json',data)['path']
            result = subprocess.run([sys.executable,'-B',str(Path(c.__file__).resolve()),cmd,'--root',str(root),'--data',path],
                env=env,capture_output=True,text=True,encoding='utf8',timeout=90)
            self.assertEqual(result.returncode,0,(cmd,result.stdout[-1500:],result.stderr[-1500:]))
            return json.loads(result.stdout)
        source = t.root / 'source.json'
        ip = t.root/'synthetic_intake.json'
        ir = c.read(ip)
        decision = t.root/'synthetic-route.txt'
        decision.write_text('SYNTHETIC: use the adopted production script.',encoding='utf8')
        ir['route_decision']=dict(choice='script',user_decision=decision.read_text(encoding='utf8'),evidence=file(decision))
        ip.write_text(json.dumps(ir),encoding='utf8')
        t.p['workflow_intake'] = workflow.ref(ip,t.root)
        t.store()
        cli('init', dict(project_id=t.p['project_id'], source=file(source), workflow_intake=file(ip)))
        mp = producer/'bundle-manifest.json'
        manifest = c.read(mp)
        cli('module', dict(name='prompt',producer_version=manifest['version'],contract_major=1,
            semantic_fingerprint='a'*64,producer_file=file(producer/'scripts/prompt_workflow.py'),
            contract_file=file(producer/'SKILL.md'),execution_manifest=file(mp)))
        sent = cli('prompt-segment-submit',dict(prompt_project=file(project),id=segment['id'],input=write('segment.json',segment)))
        self.assertEqual(sent['creative_review']['segments'][0]['id'],'EP01_A')
        first = cli('prompt-review-status',dict(scope='segment',id='EP01_A'))
        packet = first['packet']
        self.assertEqual(len(packet['shots']),1)
        row = packet['shots'][0]
        self.assertIn('1.8秒', packet['copy_text'])
        anchors = [dict(id=row['id'],field='画面',quote=row['fields']['画面'],
                        attention=[v['code'] for v in row['attention']])]
        anchors.append(dict(id=row['id'],field='镜头',quote=row['fields']['镜头']))
        for col in ('对白','旁白'):
            if row['fields'][col]!='无':
                anchors.append(dict(id=row['id'],field=col,quote=row['fields'][col]))
        if any(part.get('route')=='post_production' for part in row.get('source_speech',[])):
            anchors.append(dict(id=row['id'],field='source_voice',quote=row['source_voice']))
        for role in ('author','main','partner'):
            owner='SYNTHETIC-'+role
            where=dict(scope='segment',id='EP01_A',role=role,subject_sha256=packet['subject_sha256'])
            claim=cli('prompt-review-claim',dict(where,owner=owner))
            again=cli('prompt-review-claim',dict(where,owner=owner))
            self.assertEqual(claim['claim_id'],again['claim_id'])
            receipt=dict(where,protocol=c.PROMPT_REVIEW_PROTOCOL,project_id=t.p['project_id'],reviewer=owner,
                status='pass',observation='SYNTHETIC SOURCE ONLY: door remains visible behind the silent waiter.',
                findings=[dict(observation='SYNTHETIC SOURCE ONLY: subject raises eyes toward the open door.',anchors=anchors)])
            cli('prompt-review-submit',dict(owner=owner,claim_id=claim['claim_id'],receipt=write(role+'.json',receipt)))
        final=cli('prompt-review-status',{})
        self.assertEqual(final['creative_review']['segments'][0]['status'],'reviewed')
        self.assertEqual(final['claims'],[])
        self.assertEqual(final['creative_review']['episodes'][0]['coverage'],'task_segments_only')
