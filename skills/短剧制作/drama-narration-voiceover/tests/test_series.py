"""Offline coverage of the controller-facing narration CLI. No service or account."""
import contextlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import wave
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import narration as n
import readback


class Series(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.work = self.root/'voice-work'
        self.ctrl = self.root/'controller.json'
        self.scope = self.root/'scope.json'
        self.source = self.root/'adopted.txt'
        self.source.write_text('offline source', encoding='utf-8')
        self.prompt = self.root/'prompt.json'
        self.save(self.prompt, dict(project_id='demo', sources={}, config={'speech_output':'post'}))
        self.handoff = self.root/'handoff.json'
        self.voices = self.root/'voices.json'
        self.save(self.voices,dict(project_id='demo',voices={'Luz':{'es':'voice-es','en':'voice-en'}}))
        self.rows = [dict(episode=ep, unit_id='unit'+str(i),source_pointer='/beats/'+str(i),
                          source_range=[0,len(words)],type=kind,text=words,speaker_ids=['Luz'],
                          segment=seg,language=lang,break_before=br)
                     for i,(ep,seg,lang,br,words,kind) in enumerate([
                         ('01','A','es',False,'Uno.','vo'), ('01','A','es',False,'Dos.','os'),
                         ('01','A','es',True,'Tres.','vo'), ('01','B','en',False,'Four.','vo'),
                         ('02','A','es',False,'Otro.','vo')])]
        self.snap('v1')

    def save(self, path, doc):
        n.write(path,n.encode(doc))

    def snap(self, version, paid=True):
        self.save(self.handoff,dict(project_id='demo',post_narration=dict(
            script_sha256=n.sha(self.source), input_sha256='b'*64,sentences=self.rows)))
        paths = {ep:str(self.root/('claim'+ep+'.json')) for ep in ['01','02','03']}
        scope = dict(protocol='series-narration-scope/1',project_id='demo',snapshot_id=version,
                     controller_state_path=str(self.ctrl),work=str(self.work),intake_sha256='f'*64,
                     prompt_project_path=str(self.prompt),prompt_fields={'project_id':'demo'},prompt_sources={},
                     speech_output='post',sources=[dict(path=str(self.source),sha256=n.sha(self.source))],
                     script_layout={'path':str(self.root/'adopted-layout.json'),'sha256':None},
                     voices_sha256=n.sha(self.voices),handoff_sha256=n.sha(self.handoff),
                     episodes=list(paths),claims=paths,budget_millicredits=100)
        self.save(self.scope,scope)
        claims = {}
        for ep,path in paths.items():
            claims[ep] = dict(protocol='series-narration-claim/1',project_id='demo',episode=ep,owner='worker'+ep,
                         snapshot_id=version,claim_id=version+'-'+ep,scope_sha256=n.sha(self.scope),
                         authorized=True,allow_paid=paid)
            self.save(path,claims[ep])
        self.save(self.ctrl,dict(project_id='demo',paused=False,workflow_intake={'sha256':'f'*64},
                  series_narration=dict(authorization={'scope_sha256':n.sha(self.scope)},claims=claims)))

    def args(self,action,*args,ep=None):
        argv = [action,'--work',str(self.work),*map(str,args)]
        if ep:
            claim = self.root/('claim'+ep+'.json')
            argv += ['--claim',str(claim),'--claim-id',n.read(claim)['claim_id']]
        return argv

    def cli(self,action,*args,ep=None,ok=True):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = n.main(self.args(action,*args,ep=ep))
        result = json.loads(out.getvalue())
        self.assertEqual(code,0 if ok else 1,result)
        return result

    def prepare(self):
        return self.cli('prepare','--scope',self.scope,'--handoff',self.handoff,'--voices',self.voices)

    def wav(self,path):
        with wave.open(str(path),'wb') as wav:
            wav.setparams((1,2,16000,0,'NONE','not compressed'))
            wav.writeframes(b'\1\0'*16000)
        return path

    def test_scope_and_boundaries(self):
        doc = self.prepare()
        self.assertEqual([(r['text'],r['voice_id'],r['number']) for r in doc['rows']],[
            ('Uno. Dos.','voice-es',1),('Tres.','voice-es',2),('Four.','voice-en',1),('Otro.','voice-es',1)])
        self.assertFalse(self.cli('status',ep='03')['rows'])
        self.assertIn('SERIES_SCOPE_REQUIRED',self.cli('prepare','--handoff',self.handoff,ok=False)['error'])
        first = doc['rows'][0]['id']
        self.assertIn('CLAIM_REQUIRED',self.cli('generate','--id',first,ok=False)['error'])
        self.assertIn('EPISODE_MISMATCH',self.cli('record','--id',first,'--wav','absent',ep='02',ok=False)['error'])
        self.assertIn('STALE',self.cli('status','--claim',self.root/'claim01.json','--claim-id','old',ok=False)['error'])
        state = n.read(self.ctrl)
        state['paused'] = True
        self.save(self.ctrl,state)
        self.assertIn('PAUSED',self.cli('status',ep='01',ok=False)['error'])
        state['paused'] = False
        self.save(self.ctrl,state)
        prompt = n.read(self.prompt)
        prompt['shots'] = ['parallel edits']
        self.save(self.prompt,prompt)
        self.cli('status',ep='01')
        layout = self.root/'adopted-layout.json'
        self.save(layout,{'changed':'new layout'})
        self.assertIn('LAYOUT_CHANGED',self.cli('status',ep='01',ok=False)['error'])
        layout.unlink()
        prompt['config']['speech_output']='on-screen'
        self.save(self.prompt,prompt)
        self.assertIn('MODE_CHANGED',self.cli('status',ep='01',ok=False)['error'])
        prompt['config']['speech_output']='post'
        self.save(self.prompt,prompt)
        self.rows[0]['type']='dialogue'
        self.snap('v3')
        self.assertIn('NON_NARRATION',self.cli('prepare','--scope',self.scope,'--handoff',self.handoff,
                                             '--voices',self.voices,ok=False)['error'])

    def test_language_binding_change_resumes_only_affected_episode(self):
        old = self.prepare()['rows']
        row = old[-1]
        wav = self.wav(self.root/'fixture.wav')
        self.cli('record','--id',row['id'],'--wav',wav,'--reviewed-by','fixture','--evidence',self.source,ep='02')
        self.rows[0]['text']='Cinco.'
        self.rows[0]['source_range']=[0,6]
        self.scope = self.root/'second-scope.json'
        self.snap('v2',paid=False)
        new = self.prepare()['rows']
        self.assertEqual(new[-1]['status'],'reuse')
        self.assertNotEqual(new[0]['signature'],old[0]['signature'])
        self.assertIn('NOT_AUTHORIZED',self.cli('generate','--id',new[0]['id'],ep='01',ok=False)['error'])
        self.save(self.voices,dict(project_id='demo',voices={'Luz':{'en':'voice-en'}}))
        self.assertIn('INPUT_CHANGED',self.cli('status',ep='01',ok=False)['error'])
        self.snap('v3')
        self.assertEqual([r['status'] for r in self.prepare()['rows']],['missing_voice','missing_voice','to_record','missing_voice'])

    def test_export_readback_quality_and_independent_episode(self):
        if not shutil.which(os.getenv('NOVEL_VIDEO_FFMPEG') or 'ffmpeg'):
            self.skipTest('configured local ffmpeg required')
        row = self.prepare()['rows'][-1]
        out = self.root/'ep02.json'
        opts = ('--out',out,'--mp3-root',self.root/'mp3')
        def export(*extra):
            return self.cli('export',*opts,*extra,ep='02')
        self.assertEqual(export()['series_episode']['status'],'pending')
        self.cli('record','--id',row['id'],'--wav',self.wav(self.root/'fixture.wav'),
                 '--reviewed-by','fixture','--evidence',self.source,ep='02')
        pending = export()
        self.assertEqual(len(pending['rows']),1)
        self.assertTrue(Path(pending['rows'][0]['mp3']).is_file())
        self.assertEqual(pending['series_episode']['status'],'pending')
        review = readback.review_table(out,transcribe=lambda path,lang: ('Otro.',[]))
        rb = self.root/'review.json'
        self.save(rb,review)
        self.assertEqual(export('--readback',rb)['series_episode']['status'],'pending')
        sample = review['rows'][0]
        listening = dict(protocol='narration-listening/1',project_id='demo',rows=[
            dict(id=row['id'],review_key=sample['review_key'],verdict='match',reviewer='fixture',note='fixture text')])
        def listen():
            self.save(rb,readback.review_table(out,human=listening,transcribe=lambda path,lang: ('Otro.',[])))
            return export('--readback',rb)
        self.assertEqual(listen()['series_episode']['status'],'pending')
        listening['rows'][0].update(quality_verdict='pass',quality_note='offline quality fixture')
        result = listen()
        self.assertEqual((result['series_episode']['status'],result['series_episode']['actual_millicredits'],
                          result['rows'][0]['duration']),('complete',0,1))
        self.assertEqual(n.read(self.work/'narration.json')['series_receipts']['02']['sha256'],n.sha(out))
        self.assertEqual(self.cli('export','--out',self.root/'ep03.json',ep='03')['series_episode']['status'],'no_narration')
        self.assertIn('OTHER_EPISODE',self.cli('export','--out',out,ep='01',ok=False)['error'])
        Path(result['rows'][0]['wav']).unlink()
        self.assertEqual(export()['series_episode']['status'],'pending')

    def test_targeted_retake_uses_existing_claim_budget_and_frozen_voice_map(self):
        item=self.prepare()['rows'][0]
        old=self.wav(self.root/'prior-take.wav')
        opts=('--id',item['id'])
        self.cli('record',*opts,'--wav',old,'--reviewed-by','fixture','--evidence',self.source,ep='01')
        chosen='开头直接说，两句紧接'
        voice_before=self.voices.read_bytes()
        calls=[]
        def recorded(argv,**kwargs):
            calls.append(argv)
            dest=argv[argv.index('--file')+1]
            self.wav(dest)
            return subprocess.CompletedProcess(argv,0,n.encode(dict(voice_id='voice-es',output_file=dest,
                request_id='timing-test')), '')
        with mock.patch.object(n.subprocess,'run',side_effect=recorded):
            self.assertIn('BUDGET',self.cli('generate',*opts,'--retake','--retake-instruction',chosen,
                '--breeze',sys.executable,'--reserve-millicredits',101,ep='01',ok=False)['error'])
            result=self.cli('generate',*opts,'--retake','--retake-instruction',chosen,
                '--breeze',sys.executable,'--reserve-millicredits',60,ep='01')
        self.assertEqual(result['revision'],2)
        self.assertEqual(self.voices.read_bytes(),voice_before)
        self.assertEqual(len(calls),1)
        self.assertEqual(calls[0][calls[0].index('--instructions')+1],chosen)
        state=n.read(self.work/'narration.json')
        take=state['entries'][item['id']][-1]
        self.assertEqual(take['source']['voice_id'],item['voice_id'])
        self.assertTrue(take['claim_id'])

    def test_reservations_across_processes_unknown_bill_and_idempotence(self):
        rows = self.prepare()['rows']
        id1,id2 = rows[0]['id'],rows[-1]['id']
        real_run = subprocess.run
        calls = []
        def fake(args,**kwargs):
            calls.append(args)
            # Another actual process races the live reservation. sys.executable can never charge a service.
            child = real_run([sys.executable,'-B','-X','utf8',n.__file__,*self.args('generate','--id',id2,'--breeze',
                sys.executable,'--reserve-millicredits','60',ep='02')],capture_output=True)
            self.assertIn('BUDGET_EXCEEDED',json.loads(child.stdout)['error'])
            wav = args[args.index('--file')+1]
            self.wav(wav)
            return subprocess.CompletedProcess(args,0,n.encode(dict(voice_id='voice-es',output_file=wav,request_id='r1')),'')
        with mock.patch.object(n.subprocess,'run',side_effect=fake):
            self.cli('generate','--id',id1,'--breeze',sys.executable,'--reserve-millicredits',60,ep='01')
            self.cli('generate','--id',id1,ep='01')
            self.assertIn('RECONCILE_FIRST',self.cli('generate','--id',id2,'--breeze',sys.executable,
                                '--reserve-millicredits',20,ep='02',ok=False)['error'])
        self.assertEqual(len(calls),1)
        usage = self.root/'usage.json'
        self.save(usage,dict(items=[dict(id='bill1',request_id='r1',cost_millicredits=35)]))
        self.assertEqual(self.cli('cost','--usage',usage,ep='01')['actual_credits'],0.035)
        self.assertIn('BUDGET_EXCEEDED',self.cli('generate','--id',id2,'--breeze',sys.executable,
                                                '--reserve-millicredits',66,ep='02',ok=False)['error'])
        with mock.patch.object(n.subprocess,'run',side_effect=OSError('lost response')):
            self.assertIn('lost response',self.cli('generate','--id',id2,'--breeze',sys.executable,
                                                  '--reserve-millicredits',65,ep='02',ok=False)['error'])
        self.assertIn('CHECK_HISTORY',self.cli('generate','--id',id2,ep='02',ok=False)['error'])
        self.cli('resolve','--id',id2,'--not-generated','--evidence',self.source,'--confirmed-no-charge',ep='02')
        self.assertEqual(self.cli('cost')['actual_credits'],0.035)

    def test_shared_budget_counts_reused_provider_history_only_once(self):
        rows = self.prepare()['rows']
        row = rows[0]
        wav = self.wav(self.root/'provider.wav')
        receipt = self.root/'provider.json'
        self.save(receipt,dict(voice_id=row['voice_id'],wav_sha256=n.sha(wav),id=row['id'],
                  signature=row['signature'],history_item_id='one-paid-recording',cost_millicredits=40))
        opts = ('--id',row['id'],'--receipt',receipt,'--wav',wav)
        self.cli('record',*opts,ep='01')
        self.cli('record',*opts,'--retake',ep='01')
        self.assertEqual(self.cli('cost')['confirmed_millicredits'],40)
        def fake(argv,**kwargs):
            dest = argv[argv.index('--file')+1]
            shutil.copyfile(wav,dest)
            return subprocess.CompletedProcess(argv,0,n.encode(dict(output_file=dest,voice_id='voice-es',
                    history_item_id='second-paid-recording',cost_millicredits=60)),'')
        with mock.patch.object(n.subprocess,'run',side_effect=fake) as submit:
            self.cli('generate','--id',rows[-1]['id'],'--breeze',sys.executable,'--reserve-millicredits',60,ep='02')
            self.assertEqual(submit.call_count,1)
        bill = self.cli('cost')
        self.assertEqual((bill['confirmed_millicredits'],len(bill['attempts'])),(100,3))
        self.assertIn('BUDGET_EXCEEDED',self.cli('generate','--id',rows[1]['id'],'--breeze',sys.executable,
                                                '--reserve-millicredits',1,ep='01',ok=False)['error'])

    def test_two_live_episodes_within_budget_and_same_take_cannot_duplicate(self):
        rows = self.prepare()['rows']
        ids = [rows[0]['id'],rows[-1]['id']]
        real_run = subprocess.run
        template = self.wav(self.root/'offline.wav')
        child_program = """
import json, shutil, subprocess, sys
from unittest import mock
sys.path.insert(0,sys.argv[1])
import narration
def fake(argv, **kwargs):
    dest = argv[argv.index('--file')+1]
    shutil.copyfile(sys.argv[2], dest)
    return subprocess.CompletedProcess(argv,0,json.dumps(dict(output_file=dest,voice_id='voice-es',
                                       request_id='second',cost_millicredits=37)),'')
with mock.patch.object(narration.subprocess,'run',side_effect=fake):
    sys.exit(narration.main(sys.argv[3:]))
"""
        def fake(argv,**kwargs):
            duplicate = real_run([sys.executable,'-B','-X','utf8',n.__file__,*self.args('generate','--id',ids[0],
                    '--breeze',sys.executable,'--reserve-millicredits','40',ep='01')],capture_output=True)
            self.assertIn('CHECK_HISTORY',json.loads(duplicate.stdout)['error'])
            second = real_run([sys.executable,'-B','-X','utf8','-c',child_program,str(Path(n.__file__).parent),str(template),
                *self.args('generate','--id',ids[1],'--breeze',sys.executable,'--reserve-millicredits','40',
                           ep='02')],capture_output=True)
            self.assertEqual(second.returncode,0,second.stdout+second.stderr)
            self.assertEqual(json.loads(second.stdout)['status'],'reuse')
            dest = argv[argv.index('--file')+1]
            shutil.copyfile(template,dest)
            return subprocess.CompletedProcess(argv,0,n.encode(dict(output_file=dest,voice_id='voice-es',
                        request_id='first',cost_millicredits=53)),'')
        with mock.patch.object(n.subprocess,'run',side_effect=fake):
            self.cli('generate','--id',ids[0],'--breeze',sys.executable,'--reserve-millicredits',60,ep='01')
        bill = self.cli('cost')
        self.assertEqual((bill['actual_credits'],len(bill['attempts'])),(.090,2))


if __name__ == '__main__':
    unittest.main()
