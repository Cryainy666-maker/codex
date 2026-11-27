import contextlib
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
import wave

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import narration as n
from readback import review_key, review_table


class Narration(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.work=self.root/'work'
        self.handoff=self.root/'handoff.json'
        self.voices=self.root/'voices.json'
        self.note=self.root/'核听记录.txt'
        self.note.write_text('SYNTHETIC local test only',encoding='utf-8')
        self.settings={'project_id':'fixture','voices':{'alice':'voc_test'}}
        self.report={'status':'NARRATION_HANDOFF_READY','project_id':'fixture',
                     'source_voice_directions':[{'unit_id':'u1','speaker':'alice','type':'vo','tone_zh':'自然，压低尾音。'}],
                     'post_narration':{'script_sha256':'a'*64,'input_sha256':'b'*64,'sentences':[]}}
        self.sentences(['Never.', 'No.', 'No.'])
        self.write(self.voices,self.settings)

    def write(self,path,value):
        path.write_text(n.encode(value),encoding='utf-8')

    def sentences(self, texts):
        offset=0
        rows=[]
        for text in texts:
            rows.append({'episode':'01','unit_id':'u1','source_pointer':'/1/scenes/1/beats/1','type':'vo',
                         'source_range':[offset,offset+len(text)],'speaker_ids':['alice'],'text':text,
                         'language':'en-US','estimated_seconds':1})
            offset+=len(text)+1
        self.report['post_narration']['sentences']=rows
        self.write(self.handoff,self.report)

    def wav(self,name='old.wav',frames=1000):
        path=self.root/name
        with wave.open(str(path),'wb') as f:
            f.setparams((1,2,1000,frames,'NONE','not compressed'))
            f.writeframes(b'\1\0'*frames)
        return path

    def cmd(self,*args,success=True):
        stdout=io.StringIO()
        with contextlib.redirect_stdout(stdout):
            result=n.main([args[0],'--work',str(self.work),*map(str,args[1:])])
        output=json.loads(stdout.getvalue())
        self.assertEqual(result,0 if success else 1,output)
        return output

    def prepare(self):
        return self.cmd('prepare','--handoff',self.handoff,'--voices',self.voices)

    def adopt(self,key,wav,*args):
        return self.cmd('record','--id',key,'--wav',wav,'--reviewed-by','local fixture','--evidence',self.note,*args)

    def test_real_cli_local_prepare_and_empty_scope(self):
        missing=self.cmd('prepare','--handoff',self.handoff)
        self.assertEqual(missing['episodes'],{'01':{'missing_voice':3}})
        self.prepare()
        self.assertEqual(self.cmd('prepare','--handoff',self.handoff)['episodes'],{'01':{'to_record':3}})
        self.sentences([])
        self.report['status']='NO_NARRATION'
        self.write(self.handoff,self.report)
        result=subprocess.run([sys.executable,'-B','-X','utf8',n.__file__,'prepare','--handoff',str(self.handoff),
            '--voices',str(self.voices),'--work',str(self.work)],capture_output=True,text=True,encoding='utf8')
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertEqual(json.loads(result.stdout)['rows'],[])
        self.report['status']='NARRATION_NOT_EXTERNAL'
        self.write(self.handoff,self.report)
        self.assertIn('EXTERNAL_NARRATION_HANDOFF_REQUIRED',self.cmd('prepare','--handoff',self.handoff,
            '--voices',self.voices,success=False)['error'])

    def test_same_words_two_positions_missing_speaker_and_partial_changes(self):
        rows=self.report['post_narration']['sentences']
        rows.append(dict(rows[-1],unit_id='u2',source_pointer='/1/scenes/1/beats/2',
                         source_range=[0,3],speaker_ids=['bob'],type='os'))
        self.write(self.handoff,self.report)
        result=self.prepare()
        self.assertEqual(result['pending_characters'],15)
        a,b,c,d=result['rows']
        self.assertEqual(len({r['id'] for r in result['rows']}),4)
        self.assertEqual(d['status'],'missing_voice')
        self.assertEqual(b['direction'],'自然，压低尾音。')
        self.adopt(b['id'],self.wav())
        self.assertEqual([x['status'] for x in self.cmd('status')['rows']],['to_record','reuse','to_record','missing_voice'])
        self.sentences(['I never did.', 'No.', 'No.'])
        self.report['post_narration']['script_sha256']='c'*64
        self.write(self.handoff,self.report)
        new=self.prepare()['rows']
        self.assertEqual(new[1]['id'],b['id'])
        self.assertNotEqual(new[1]['source_range'],b['source_range'])
        self.assertEqual(new[1]['status'],'reuse')
        self.settings['directions']={c['id']:'只修改末句读法。'}
        self.write(self.voices,self.settings)
        self.assertEqual(self.prepare()['rows'][1]['status'],'reuse')
        self.settings['voices']['alice']='voc_changed'
        self.write(self.voices,self.settings)
        self.assertEqual(self.prepare()['rows'][1]['status'],'to_record')

    def test_receipts_bind_to_line_and_audio_and_prevent_overwrite(self):
        a,b,_=self.prepare()['rows']
        wav=self.wav()
        proof=self.root/'provider.json'
        receipt={'voice_id':'voc_test','output_file':str(wav),'size_bytes':wav.stat().st_size}
        self.write(proof,receipt)
        self.assertIn('POSITION_REVIEW',self.cmd('record','--id',b['id'],'--wav',wav,'--receipt',proof,success=False)['error'])
        receipt.update(id=a['id'],signature=a['signature'])
        self.write(proof,receipt)
        adopted=self.cmd('record','--id',a['id'],'--wav',wav,'--receipt',proof)
        self.assertEqual(adopted['duration'],1)
        self.assertIn('DIFFERENT_POSITION',self.cmd('record','--id',b['id'],'--wav',wav,'--receipt',proof,success=False)['error'])
        for protected in (proof,self.handoff,self.voices,Path(adopted['receipt'])):
            digest=n.sha(protected)
            self.cmd('export','--out',protected,success=False)
            self.assertEqual(n.sha(protected),digest)
        out=self.root/'edit.csv'
        self.cmd('export','--out',out)
        self.assertIn('source_range',out.read_text(encoding='utf-8-sig'))
        out.write_bytes(b'editor changed file')
        self.cmd('export','--out',out,success=False)
        self.assertEqual(out.read_bytes(),b'editor changed file')

    def test_true_retake_inherits_old_audio_until_new_wav_is_complete(self):
        row=self.prepare()['rows'][0]
        original=self.adopt(row['id'],self.wav())
        broken=self.wav('broken.wav',2000)
        broken.write_bytes(broken.read_bytes()[:-3])
        self.cmd('record','--id',row['id'],'--wav',broken,'--reviewed-by','test','--evidence',self.note,'--retake',success=False)
        self.assertEqual(self.cmd('status')['rows'][0]['wav'],original['wav'])
        replaced=self.adopt(row['id'],self.wav('second.wav',1700),'--retake')
        self.assertEqual((replaced['duration'],replaced['revision']),(1.7,2))
        self.assertEqual(n.audio(original['wav'])['duration'],1)
        Path(replaced['receipt']).write_text('edited')
        self.assertEqual(self.cmd('status')['rows'][0]['status'],'invalid_recording')

    def set_segment(self):
        for row in self.report['post_narration']['sentences']:
            row.update(segment='A',break_before=False)
        self.write(self.handoff,self.report)

    def test_unknown_submission_checks_history_before_retry_and_uses_primary_language(self):
        self.set_segment()
        row=self.prepare()['rows'][0]
        calls=[]
        def unknown(argv,**kwargs):
            calls.append(argv)
            state=n.read(self.work/'narration.json')
            self.assertEqual(state['entries'][row['id']][-1]['state'],'pending')
            return subprocess.CompletedProcess(argv,1,'','connection lost')
        with mock.patch.object(n.shutil,'which',return_value='test-breeze'),mock.patch.object(n.subprocess,'run',side_effect=unknown):
            self.cmd('generate','--id',row['id'],success=False)
            self.assertEqual(self.cmd('status')['rows'][0]['status'],'check_history')
            self.assertIn('CHECK_HISTORY',self.cmd('generate','--id',row['id'],'--retake',success=False)['error'])
            self.assertEqual(len(calls),1)
            self.assertEqual(calls[0][calls[0].index('--language')+1],'en')
        self.cmd('resolve','--id',row['id'],'--not-generated','--evidence',self.note)
        self.assertEqual(self.cmd('status')['rows'][0]['status'],'to_record')

    def test_targeted_retake_changes_only_the_instruction_and_can_keep_the_first_version(self):
        self.set_segment()
        self.settings['speed']=1.1
        self.write(self.voices,self.settings)
        first=self.prepare()['rows'][0]
        past=self.adopt(first['id'],self.wav('prior.wav',1400))
        directive='开头直接起句，两句紧接，最后一句自然收住'
        calls=[]
        def generate(argv,**kwargs):
            calls.append(argv)
            dest=Path(argv[argv.index('--file')+1])
            n.shutil.copyfile(self.wav('retake.wav',1800),dest)
            return subprocess.CompletedProcess(argv,0,n.encode({'voice_id':'voc_test',
                'output_file':str(dest),'request_id':'retake-request'}),'')
        opts=('--id',first['id'],'--retake-instruction',directive)
        with mock.patch.object(n.shutil,'which',return_value='fixture'),mock.patch.object(n.subprocess,'run',side_effect=generate):
            self.assertIn('RETAKE_INSTRUCTION_REQUIRES',self.cmd('generate',*opts,success=False)['error'])
            self.assertIn('DIRECTIONS_TOO_LONG',self.cmd('generate','--id',first['id'],'--retake',
                          '--retake-instruction','x'*1001,success=False)['error'])
            result=self.cmd('generate',*opts,'--retake')
            self.assertEqual((result['id'],result['duration'],result['revision']),(first['id'],1.8,2))
        self.assertEqual(len(calls),1)
        argv=calls[0]
        for key,value in {'--text':first['text'],'--voice':'voc_test','--language':'en',
                          '--speed':'1.1','--model':'breeze-tts-2-multilingual','--instructions':directive}.items():
            self.assertEqual(argv[argv.index(key)+1],value)
        newest=self.adopt(first['id'],past['wav'],'--retake')
        self.assertEqual((newest['duration'],newest['revision']),(1.4,3))
        self.assertEqual(n.sha(newest['wav']),n.sha(past['wav']))
        state=n.read(self.work/'narration.json')
        self.assertEqual(state['entries'][first['id']][1]['request']['arguments'],argv[1:])
        self.assertEqual(state['entries'][first['id']][2]['cost']['millicredits'],0)

    def test_official_command_local_simulation_and_new_source_during_pending(self):
        self.set_segment()
        row=self.prepare()['rows'][0]
        calls=[]
        def generated(argv,**kwargs):
            target=argv[argv.index('--file')+1]
            n.shutil.copyfile(self.wav(),target)
            calls.append(target)
            self.assertEqual(argv[argv.index('--text')+1],row['text'])
            return subprocess.CompletedProcess(argv,0,json.dumps({'data':{'output_file':target,
                'size_bytes':Path(target).stat().st_size,'voice_id':'voc_test',
                'request_id':'request_'+str(len(calls)), 'history_item_id':'generation_'+str(len(calls))}}),'')
        with mock.patch.object(n.shutil,'which',return_value='fixture'),mock.patch.object(n.subprocess,'run',side_effect=generated):
            item=self.cmd('generate','--id',row['id'])
            self.assertEqual((item['status'],item['revision']),('reuse',1))
            self.cmd('generate','--id',row['id'])
            self.assertEqual(len(calls),1)
            self.cmd('generate','--id',row['id'],'--retake')
            self.assertEqual(len(calls),2)
        cost=self.cmd('cost')
        self.assertEqual((cost['pending_count'],cost['actual_credits']),(2,None))
        receipt=self.root/'usage.json'
        self.write(receipt,{'items':[{'request_id':'request_1','id':'meter_1','cost_millicredits':2300},
                                    {'request_id':'request_2','id':'meter_2','cost_millicredits':0}]})
        out=self.root/'fees.json'
        for _ in range(2):
            cost=self.cmd('cost','--usage',receipt,'--out',out)
            self.assertEqual((cost['pending_count'],cost['actual_credits']),(0,2.3))
        with mock.patch.object(n.shutil,'which',return_value='fixture'),mock.patch.object(n.subprocess,'run',
                return_value=subprocess.CompletedProcess([],1,'','lost')):
            self.cmd('generate','--id',row['id'],'--retake',success=False)
        self.settings['directions']={row['sources'][0]['id']:'急促提醒。'}
        self.write(self.voices,self.settings)
        self.prepare()
        result=self.adopt(row['id'],self.wav('recovered.wav'))
        self.assertEqual(result['status'],'to_record')
        state=n.read(self.work/'narration.json')
        self.assertEqual(state['entries'][row['id']][-1]['state'],'complete')

    def test_continuous_speech_boundaries_and_legacy_inputs(self):
        self.set_segment()
        source=self.report['post_narration']['sentences']
        source[2].update(break_before=True)
        source += [dict(source[0],unit_id='u2',source_range=[0,6],text='Never.',speaker_ids=['bob']),
                   dict(source[0],unit_id='u3',segment='B'),
                   dict(source[0],unit_id='u4',episode='02',segment=None)]
        self.write(self.handoff,self.report)
        result=self.prepare()['rows']
        self.assertEqual([(r.get('segment'),r.get('number'),r['text']) for r in result],[
            ('A',1,'Never. No.'),('A',2,'No.'),('A',3,'Never.'),('B',1,'Never.'),(None,None,'Never.')])
        self.assertEqual(len(result[0]['sources']),2)
        self.assertFalse(result[-1]['generation_ready'])
        self.assertIn('DIALOGUE_BOUNDARIES',self.cmd('generate','--id',result[-1]['id'],success=False)['error'])
        first=result[0]
        self.adopt(first['id'],self.wav())
        cost=self.cmd('cost')
        self.assertEqual((cost['actual_credits'],cost['attempts'][0]['credits']),(0,0))
        self.settings['max_text_characters']=4
        self.write(self.voices,self.settings)
        self.assertEqual(self.prepare()['rows'][0]['generation_block'],'WHOLE_NARRATION_TOO_LONG')

    def test_whole_direction_and_unchanged_legacy_take(self):
        self.report['source_voice_directions'] = []
        self.set_segment()
        self.settings['directions'] = {'u1':n.NATURAL_DIRECTION}
        self.write(self.voices,self.settings)
        old = self.prepare()['rows'][0]
        self.adopt(old['id'],self.wav())
        self.settings.pop('directions')
        self.write(self.voices,self.settings)
        ready = self.prepare()['rows'][0]
        self.assertEqual((ready['status'],ready['signature'],ready['direction']),
                         ('reuse',old['signature'],old['direction']))
        self.settings['directions'] = {'u1':''}
        self.write(self.voices,self.settings)
        self.assertEqual(self.prepare()['rows'][0]['direction'],'')

        lines = self.report['post_narration']['sentences']
        lines[1].update(unit_id='u2',source_range=[0,3])
        self.report['source_voice_directions'] = [
            {'unit_id':'u1','tone_en-US':'Quiet.'},{'unit_id':'u2','tone_en-US':'Firm.'}]
        self.write(self.handoff,self.report)
        self.settings.pop('directions')
        self.write(self.voices,self.settings)
        self.assertEqual(self.prepare()['rows'][0]['direction'],'')
        self.settings['directions'] = {'u1':'  Read with disappointment.  '}
        self.write(self.voices,self.settings)
        self.assertEqual(self.prepare()['rows'][0]['direction'],'Read with disappointment.')

    def test_tags_and_empty_direction_through_generate_billing_and_readback(self):
        original = 'I waited for you all night, and when you finally called, you acted like nothing had happened.'
        self.sentences([original])
        self.set_segment()
        self.settings.update(model='breeze-tts-2',directions={'u1':{
            'instruction':'','tags':[{'before':'I waited','tag':'(sighs)'},{'after':'all night,','tag':'(pause)'}]}})
        self.write(self.voices,self.settings)
        first = self.prepare()
        row = first['rows'][0]
        tagged = '(sighs) I waited for you all night, (pause) and when you finally called, you acted like nothing had happened.'
        self.assertEqual((row['text'],row['tts_text'],row['direction']),(original,tagged,''))
        self.assertEqual(first['pending_characters'],len(tagged))
        self.settings['max_text_characters'] = len(tagged)-1
        self.write(self.voices,self.settings)
        self.assertEqual(self.prepare()['rows'][0]['generation_block'],'WHOLE_NARRATION_TOO_LONG')
        self.settings.pop('max_text_characters')
        self.write(self.voices,self.settings)
        self.prepare()

        def fake_breeze(argv,**kwargs):
            self.assertNotIn('--instructions',argv)
            self.assertEqual(argv[argv.index('--text')+1],tagged)
            self.assertEqual(argv[argv.index('--model')+1],'breeze-tts-2')
            output = argv[argv.index('--file')+1]
            n.shutil.copyfile(self.wav(),output)
            return subprocess.CompletedProcess(argv,0,n.encode(dict(output_file=output,voice_id='voc_test',
                text=tagged,request_id='request_1')),'')

        with mock.patch.object(n.shutil,'which',return_value='fixture'), \
                mock.patch.object(n.subprocess,'run',side_effect=fake_breeze):
            self.assertEqual(self.cmd('generate','--id',row['id'])['status'],'reuse')
        ledger = self.root/'usage.json'
        self.write(ledger,{'items':[{'request_id':'request_1','id':'meter_1','cost_millicredits':10900,
                                   'text_characters':len(tagged)}]})
        self.assertEqual(self.cmd('cost','--usage',ledger)['actual_credits'],10.9)
        out = self.root/'edit.json'
        edit = self.cmd('export','--out',out)['rows'][0]
        self.assertEqual(edit['text'],original)
        self.assertNotIn('tts_text',edit)
        self.assertEqual(review_table(out,transcribe=lambda path,lang:(original,[]))['rows'][0]['status'],
                         'transcript_match')
        del self.settings['directions']['u1']['tags']
        self.write(self.voices,self.settings)
        changed = self.prepare()['rows'][0]
        self.assertNotEqual(changed['signature'],row['signature'])
        self.assertEqual(changed['status'],'to_record')
        self.settings['directions']['u1']['tags'] = [{'after':'night,','tag':'(pause)'}]
        self.write(self.voices,self.settings)
        self.sentences(['I waited until midnight, and left.'])
        self.set_segment()
        error = self.cmd('prepare','--handoff',self.handoff,'--voices',self.voices,success=False)['error']
        self.assertIn('AUDIO_TAG_POSITION_NOT_UNIQUE',error)

    def test_tag_language_and_boundary(self):
        self.sentences(['Hola.', 'Buenos días.'])
        self.set_segment()
        rows = self.report['post_narration']['sentences']
        for row in rows:
            row['language'] = 'es-MX'
        rows[1]['text'] = ' Buenos días.'
        rows[1]['source_range'] = [5,18]
        self.write(self.handoff,self.report)
        mark = {'after':'Hola.','tag':'[pausa]'}
        self.settings['directions'] = {'u1':{'tags':[mark]}}
        self.write(self.voices,self.settings)
        row = self.prepare()['rows'][0]
        self.assertEqual(row['text'],'Hola. Buenos días.')
        self.assertEqual(row['tts_text'],'Hola. [pausa] Buenos días.')
        mark['tag'] = '(pause)'
        self.write(self.voices,self.settings)
        error = self.cmd('prepare','--handoff',self.handoff,'--voices',self.voices,success=False)['error']
        self.assertIn('AUDIO_TAG_LANGUAGE',error)
        mark.update(tag='[pausa]',after='Hol')
        self.write(self.voices,self.settings)
        error = self.cmd('prepare','--handoff',self.handoff,'--voices',self.voices,success=False)['error']
        self.assertIn('AUDIO_TAG_POSITION_NOT_UNIQUE',error)
        mark['after'] = 'Hola.'
        rows[0].update(text='Otra.',source_range=[0,5])
        self.write(self.handoff,self.report)
        self.write(self.voices,self.settings)
        error = self.cmd('prepare','--handoff',self.handoff,'--voices',self.voices,success=False)['error']
        self.assertIn('AUDIO_TAG_POSITION_NOT_UNIQUE',error)

    def test_real_mp3_if_ffmpeg_configured(self):
        import os
        ffmpeg=n.shutil.which(os.getenv('NOVEL_VIDEO_FFMPEG') or 'ffmpeg')
        if not ffmpeg:
            self.skipTest('FFmpeg unavailable')
        self.settings['tools']={'ffmpeg':ffmpeg}
        self.write(self.voices,self.settings)
        self.set_segment()
        self.report['post_narration']['sentences'][2]['break_before']=True
        self.write(self.handoff,self.report)
        rows=self.prepare()['rows']
        self.adopt(rows[0]['id'],self.wav(frames=3000))
        self.adopt(rows[1]['id'],self.wav('another.wav',frames=5000))
        root=self.root/'editing'
        out=self.root/'table.json'
        expected=[root/'第01集'/'A段'/f'旁白{i:02d}.mp3' for i in (1,2)]
        run=subprocess.run
        calls=0
        def fail_second(argv,**kwargs):
            nonlocal calls
            calls+=1
            return subprocess.CompletedProcess(argv,1) if calls==2 else run(argv,**kwargs)
        with mock.patch.object(n.subprocess,'run',side_effect=fail_second):
            self.assertIn('MP3_EXPORT_FAILED',self.cmd('export','--out',out,'--mp3-root',root,success=False)['error'])
        self.assertTrue(expected[0].is_file())
        self.assertFalse(expected[1].exists())
        before=n.sha(expected[0])
        result=self.cmd('export','--out',out,'--mp3-root',root)
        self.assertEqual(n.sha(expected[0]),before)
        self.assertEqual([Path(r['mp3']) for r in result['rows']],expected)
        for path in expected:
            self.assertTrue(path.is_file())
            subprocess.run([ffmpeg,'-nostdin','-v','error','-i',str(path),'-f','null','-'],check=True)
        self.cmd('export','--out',out,'--mp3-root',root)
        self.assertEqual(self.cmd('cost')['actual_credits'],0)
        expected[1].write_bytes(b'editor changed file')
        self.cmd('export','--out',out,'--mp3-root',root,success=False)
        self.assertEqual(expected[1].read_bytes(),b'editor changed file')

    def test_compact_and_readback_round_trip(self):
        row=self.prepare()['rows'][0]
        original=self.adopt(row['id'],self.wav())
        compact=n.audio(self.wav('compact.wav',650))
        receipt=self.root/'compact-result.json'
        self.write(receipt,{'protocol':'narration-compact/1','source_wav':original['wav'],
            'source_sha256':original['wav_sha256'],'output_wav':compact['wav'],'output_sha256':compact['wav_sha256']})
        review=self.root/'readback.json'
        self.write(review,{'protocol':'narration-readback/1','project_id':'fixture','rows':[{'id':row['id'],
            'wav_sha256':compact['wav_sha256'],'text_sha256':hashlib.sha256(row['text'].encode()).hexdigest(),
            'review_key':review_key('fixture',row,compact['wav_sha256']),
            'status':'needs_listening','issues':[{'kind':'possible_omission'}]}]})
        out=self.root/'table.json'
        item=self.cmd('export','--out',out,'--compact',receipt,'--readback',review)['rows'][0]
        self.assertEqual((item['original_seconds'],item['compact_seconds'],item['duration'],item['adopted']),(1,.65,.65,'compact'))
        self.assertEqual(item['issues'],[{'kind':'possible_omission'}])
        self.assertEqual(self.cmd('status')['rows'][0]['wav'],compact['wav'])
        self.cmd('export','--out',out,'--original',row['id'])
        self.assertIn('READBACK_STALE',self.cmd('export','--out',out,'--readback',review,success=False)['error'])
        self.assertEqual(self.cmd('status')['rows'][0]['issues'],[])

    def test_review_does_not_follow_an_audio_file_to_shifted_source_words(self):
        _,row,_=self.prepare()['rows']
        take=self.adopt(row['id'],self.wav())
        review=self.root/'readback.json'
        self.write(review,{'protocol':'narration-readback/1','project_id':'fixture','rows':[{
            'id':row['id'],'wav_sha256':take['wav_sha256'],'text_sha256':hashlib.sha256(row['text'].encode()).hexdigest(),
            'review_key':review_key('fixture',row,take['wav_sha256']), 'status':'transcript_match','issues':[]}]})
        out=self.root/'table.json'
        self.cmd('export','--out',out,'--readback',review)
        incorrect=n.read(review)
        incorrect['rows'][0]['status']='human_match'
        self.write(review,incorrect)
        self.assertIn('LISTENER_EVIDENCE_REQUIRED',self.cmd('export','--out',out,'--readback',review,success=False)['error'])
        self.sentences(['The first sentence changed.', 'No.', 'No.'])
        current=self.prepare()['rows'][1]
        self.assertEqual((current['status'],current['review_status']),('reuse','needs_listening'))
        self.assertIn('READBACK_STALE',self.cmd('export','--out',out,'--readback',review,success=False)['error'])


if __name__=='__main__':
    unittest.main()
