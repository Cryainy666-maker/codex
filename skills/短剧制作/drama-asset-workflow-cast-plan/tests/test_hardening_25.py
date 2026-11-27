"""2.5 regression. Every document/media/review is SYNTHETIC; retained task fixtures only."""
import copy
import json
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib
import wave

from tests.test_asset_intake import Fixture
import asset_plan as ap
import asset_flow as af
import flow_core as core
import media_check as media
import run_tests as runner

ROOT=Path(__file__).resolve().parents[1]

def chunk(kind,payload):
    return struct.pack('!I',len(payload))+kind+payload+struct.pack('!I',zlib.crc32(kind+payload)&0xffffffff)

def png(color=2,depth=8,before=(),after=()):
    channels={0:1,2:3,3:1,4:2,6:4}[color]
    raw=(b'\0'+bytes((16*depth*channels+7)//8))*9
    return (b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('!2I5B',16,9,depth,color,0,0,0))+
            b''.join(chunk(k,v) for k,v in before)+chunk(b'IDAT',zlib.compress(raw))+
            b''.join(chunk(k,v) for k,v in after)+chunk(b'IEND',b''))

def pcm_wave(payload,width=2,channels=1,block_align=None,byte_rate=None,data_size=None):
    align=width*channels
    fmt=struct.pack('<HHIIHH',1,channels,8000,8000*align if byte_rate is None else byte_rate,
                    align if block_align is None else block_align,width*8)
    body=b'WAVE'+b'fmt '+struct.pack('<I',len(fmt))+fmt+b'data'+struct.pack('<I',len(payload) if data_size is None else data_size)+payload
    return b'RIFF'+struct.pack('<I',len(body))+body

WAV_FRAME_CASES=[
 ('mono16_complete',True,pcm_wave(b'\0\0')),
 ('mono16_partial_sample',False,pcm_wave(b'\0\0\0')),
 ('stereo16_complete',True,pcm_wave(b'\0'*4,channels=2)),
 ('stereo16_partial_frame',False,pcm_wave(b'\0'*6,channels=2)),
 ('mono24_complete',True,pcm_wave(b'\0'*3,width=3)),
 ('mono24_partial_sample',False,pcm_wave(b'\0'*4,width=3)),
 ('mono8_odd_complete',True,pcm_wave(b'\0'*3,width=1)),
 ('mono16_bad_alignment',False,pcm_wave(b'\0'*4,block_align=1)),
 ('mono16_bad_byte_rate',False,pcm_wave(b'\0'*4,byte_rate=8000)),
 ('mono16_data_extends_riff',False,pcm_wave(b'\0'*2,data_size=4)),
]

PNG_CASES=[
 ('rgb_valid',True,2,8,[(b'tRNS',b'\0'*6)],[]),
 ('gray_valid',True,0,4,[(b'tRNS',b'\0\x0f')],[]),
 ('gray16_valid',True,0,16,[(b'tRNS',b'\xff\xff')],[]),
 ('indexed_valid',True,3,1,[(b'PLTE',b'\0'*6),(b'tRNS',b'\0\xff')],[]),
 ('alpha_valid',True,6,8,[],[]),
 ('rgb_one_byte',False,2,8,[(b'tRNS',b'\0')],[]),
 ('rgb_empty',False,2,8,[(b'tRNS',b'')],[]),
 ('rgb_overlong',False,2,8,[(b'tRNS',b'\0'*7)],[]),
 ('rgb_sample_overflow',False,2,8,[(b'tRNS',b'\x01\0'+b'\0'*4)],[]),
 ('gray_one_byte',False,0,8,[(b'tRNS',b'\0')],[]),
 ('gray_sample_overflow',False,0,1,[(b'tRNS',b'\0\x02')],[]),
 ('duplicate',False,2,8,[(b'tRNS',b'\0'*6),(b'tRNS',b'\0'*6)],[]),
 ('after_data',False,2,8,[],[(b'tRNS',b'\0'*6)]),
 ('alpha_forbidden',False,6,8,[(b'tRNS',b'\0'*6)],[]),
 ('gray_alpha_forbidden',False,4,8,[(b'tRNS',b'\0'*2)],[]),
 ('indexed_before_palette',False,3,1,[(b'tRNS',b'\0'),(b'PLTE',b'\0'*6)],[]),
 ('indexed_empty',False,3,1,[(b'PLTE',b'\0'*6),(b'tRNS',b'')],[]),
 ('indexed_alpha_overflow',False,3,1,[(b'PLTE',b'\0'*6),(b'tRNS',b'\0'*3)],[]),
 ('indexed_palette_overflow',False,3,1,[(b'PLTE',b'\0'*9)],[]),
 ('rgb_palette_after_transparency',False,2,8,[(b'tRNS',b'\0'*6),(b'PLTE',b'\0'*3)],[]),
 ('unknown_ancillary_valid',True,2,8,[(b'vpAg',b'calibration')],[]),
]

class Hardening25(unittest.TestCase):
    def setUp(self):
        self.root=Path(tempfile.mkdtemp(prefix='SYNTHETIC-25-'))
        self.f=Fixture(self.root/'task');self.f.media()
    def ledger(self):
        return dict(protocol=core.PROTOCOL,project_id=self.f.p['project_id'],records={},known_bindings={},state_kind='drama-flow-state',schema_version=1)
    def save_state(self,value):
        p=self.root/'state.json';p.write_text(json.dumps(value),encoding='utf-8');return p
    def status_invalid(self,value):
        p=self.save_state(value);before=p.read_bytes();r=core.status(self.f.pp,p)
        self.assertEqual(r['status'],'BLOCKED',r)
        self.assertEqual(r['errors'][0]['code'],'STATE_SCHEMA_INVALID')
        self.assertEqual(p.read_bytes(),before)
    def test_state_missing_todo(self):
        self.assertEqual(core.status(self.f.pp,self.root/'missing.json')['tasks']['TASK1']['status'],'todo')
    def test_state_current_empty_and_legacy(self):
        v=self.ledger();self.assertEqual(core.status(self.f.pp,self.save_state(v))['tasks']['TASK1']['status'],'todo')
        v.pop('state_kind');v.pop('schema_version');self.assertEqual(core.status(self.f.pp,self.save_state(v))['tasks']['TASK1']['status'],'todo')
    def test_state_read_utf8_bom_legacy_current(self):
        report=af.check_assets(self.f.pp,'production',task_id='TASK1')
        self.assertEqual(report['status'],'STRUCTURE_PASS',report)
        rp=self.root/'professional.json';rp.write_text(json.dumps(report),encoding='utf-8')
        state=self.root/'current-state.json'
        result=core.record_result(self.f.pp,state,'TASK1',{'path':str(rp),'sha256':core.sha256_file(rp)})
        self.assertEqual(result['tasks']['TASK1']['status'],'current')
        original=state.read_bytes();legacy=json.loads(original);legacy.pop('state_kind');legacy.pop('schema_version')
        for name,data in [('utf8',original),('bom',b'\xef\xbb\xbf'+original),('legacy',json.dumps(legacy).encode('utf-8'))]:
            with self.subTest(name=name):
                state.write_bytes(data);before=state.read_bytes()
                self.assertEqual(core.status(self.f.pp,state)['tasks']['TASK1']['status'],'current')
                r=subprocess.run([sys.executable,'-B',str(ROOT/'scripts/flow_core.py'),'status','--project',str(self.f.pp),'--state',str(state)],capture_output=True,text=True,encoding='utf-8')
                self.assertEqual(r.returncode,0,r.stderr);self.assertEqual(json.loads(r.stdout)['tasks']['TASK1']['status'],'current')
                self.assertEqual(state.read_bytes(),before)
    def test_state_api_cli_records_array(self):
        v=self.ledger();v['records']=[];p=self.save_state(v)
        r=subprocess.run([sys.executable,'-B',str(ROOT/'scripts/flow_core.py'),'status','--project',str(self.f.pp),'--state',str(p)],capture_output=True,text=True,encoding='utf-8')
        self.assertEqual(r.returncode,2);self.assertEqual(json.loads(r.stdout)['errors'][0]['code'],'STATE_SCHEMA_INVALID');self.assertNotIn('Traceback',r.stderr)
        self.status_invalid(v)
    def test_invalid_final_png_all_exports(self):
        item=self.f.r['items'][0];path=self.f.root/item['file']['path'];path.write_bytes(png(before=[(b'tRNS',b'\0')]))
        item['file']=self.f.ref(path.name)
        for review in item['reviews'].values():review['subject_sha256']=item['file']['sha256']
        self.f.save()
        self.assertTrue(af.check_assets(self.f.pp,'production')['errors'])
        self.assertTrue(ap.check(self.f.pp,'deliver')['errors'])
        out=self.root/'forbidden.json';self.assertTrue(core.export_handoff(self.f.pp,out,'production')['errors']);self.assertFalse(out.exists())
    def test_runner_descriptions_cannot_supply_identity(self):
        text=' '.join(runner.REQUIRED_SUITES)
        self.assertFalse(runner.discovery_complete(474,text))
        rows=[dict(id=f'tests.test_surrogate.X.test_{i}',module='tests.test_surrogate',source=str(self.root/'fake.py'),description=text) for i in range(474)]
        self.assertFalse(runner.discovery_complete(474,rows))
    def test_wav_container_pairs(self):
        path=self.root/'calibration.wav'
        with wave.open(str(path),'wb') as out:
            out.setparams((1,2,8000,0,'NONE','not compressed'));out.writeframes(b'\0\0'*80)
        self.assertEqual(media.inspect_wav(path)['frames'],80)
        valid=path.read_bytes()
        for data in [b'SYNTHETIC not a RIFF/WAVE stream',valid[:-2],valid[:20]]:
            with self.subTest(data_sha=core._hash(list(data))):
                path.write_bytes(data)
                with self.assertRaises(ValueError):media.inspect_wav(path)
    def test_wav_complete_frame_pairs(self):
        path=self.root/'frame-boundary.wav'
        for name,allowed,data in WAV_FRAME_CASES:
            with self.subTest(name=name):
                path.write_bytes(data)
                if allowed:self.assertTrue(media.inspect_wav(path)['container_verified'])
                else:
                    with self.assertRaises(ValueError):media.inspect_wav(path)
    def test_wav_complete_frames_actual_production(self):
        path=self.f.root/'frames.wav'
        item=dict(id='FRAMEVOICE',entity_id='FRAMEVOICE',state_id='normal',kind='audio',code='Audio1002',version='SYNTHETIC',selection='adopted',usage=['episode:01'])
        self.f.r['items'].append(item);self.f.b['tasks'][0]['resource_ids'].append(item['id'])
        for name,allowed,data in WAV_FRAME_CASES:
            with self.subTest(name=name):
                path.write_bytes(data);item['file']=self.f.ref(path.name)
                item['reviews']={role:dict(status='pass',subject_sha256=item['file']['sha256'],reviewer='SYNTHETIC',scope='PCM frame calibration only; no listening proof',evidence=self.f.ref('checks.txt')) for role in ['technical','auditory']}
                self.f.save();result=core.check_flow(self.f.pp,'production')
                if allowed:self.assertEqual(result['status'],'STRUCTURE_PASS',result.get('errors'))
                else:self.assertIn('AUDIO_CONTAINER_INVALID',{e['code'] for e in result['errors']})
    def test_wav_task_resource_cannot_fake_container(self):
        path=self.f.root/'voice.wav';path.write_bytes(b'SYNTHETIC not a RIFF/WAVE stream')
        h=self.f.ref(path.name)['sha256']
        self.f.r['items'].append(dict(id='VOICE',entity_id='VOICE',state_id='normal',kind='audio',code='Audio1001',version='SYNTHETIC',file=self.f.ref(path.name),selection='adopted',usage=['episode:01'],reviews={role:dict(status='pass',subject_sha256=h,reviewer='SYNTHETIC',scope='Container fixture only',evidence=self.f.ref('checks.txt')) for role in ['technical','auditory']}))
        self.f.b['tasks'][0]['resource_ids'].append('VOICE');self.f.save()
        result=core.check_flow(self.f.pp,'production')
        self.assertIn('AUDIO_CONTAINER_INVALID',{e['code'] for e in result['errors']})
        with wave.open(str(path),'wb') as out:
            out.setparams((1,2,8000,0,'NONE','not compressed'));out.writeframes(b'\0\0'*80)
        item=self.f.r['items'][-1];item['file']=self.f.ref(path.name)
        for review in item['reviews'].values():review['subject_sha256']=item['file']['sha256']
        self.f.save()
        self.assertNotIn('AUDIO_CONTAINER_INVALID',{e['code'] for e in core.check_flow(self.f.pp,'production')['errors']})
    def test_runner_real_surrogate_cli(self):
        pkg=self.root/'surrogate';(pkg/'scripts').mkdir(parents=True);(pkg/'tests').mkdir()
        shutil.copy2(ROOT/'scripts/run_tests.py',pkg/'scripts/run_tests.py')
        (pkg/'tests/__init__.py').write_text('',encoding='utf-8')
        labels=' '.join(runner.REQUIRED_SUITES)
        body='import unittest\nclass Surrogate(unittest.TestCase):\n'
        body+=''.join(f' def test_{i}(self):\n  """{labels}"""\n  self.assertTrue(True)\n' for i in range(474))
        (pkg/'tests/test_surrogate.py').write_text(body,encoding='utf-8')
        report=self.root/'surrogate-report.json'
        r=subprocess.run([sys.executable,'-B',str(pkg/'scripts/run_tests.py'),'--work-dir',str(self.root/'runner-temp'),'--report',str(report)],capture_output=True,text=True,encoding='utf-8')
        result=json.loads(report.read_text(encoding='utf-8'))
        self.assertEqual(r.returncode,1);self.assertEqual(result['discovered_tests'],474);self.assertEqual(result['status'],'FAIL');self.assertEqual(set(result['missing_suites']),set(runner.REQUIRED_SUITES))

def install_png_case(row):
    name,allowed,color,depth,before,after=row
    def test(self):
        data=png(color,depth,before,after);path=self.root/'calibration.png';path.write_bytes(data)
        if allowed:self.assertTrue(media.inspect_image(path)['decoded'])
        else:
            with self.assertRaises(ValueError):media.inspect_image(path)
    setattr(Hardening25,'test_png_'+name,test)

for row in PNG_CASES:install_png_case(row)
STATE_CASES=[('root_array',[]),('root_null',None),('records_null',{'records':None}),
 ('records_string',{'records':'bad'}),('bindings_array',{'known_bindings':[]}),('bindings_null',{'known_bindings':None}),
 ('record_null',{'records':{'TASK1':None}}),('record_array',{'records':{'TASK1':[]}}),
 ('record_no_ref',{'records':{'TASK1':{'report':None}}}),('wrong_kind',{'state_kind':'other'}),
 ('bool_schema',{'schema_version':True}),('wrong_schema',{'schema_version':2})]
def install_state_case(row):
    name,value=row
    def test(self):
        v=copy.deepcopy(value)
        if isinstance(v,dict):base=self.ledger();base.update(v);v=base
        self.status_invalid(v)
    setattr(Hardening25,'test_state_'+name,test)
for row in STATE_CASES:install_state_case(row)

STATE_READ_CASES=[('empty',b''),('open_object',b'{'),('truncated_record',b'{"records":'),
 ('trailing_junk',b'{}garbage'),('nul_byte',b'\x00'),('invalid_utf8',b'\xff\xfe\xfa'),
 ('utf16',b'\xff\xfe'+ '{"records":{}}'.encode('utf-16-le')),('directory',None)]
def install_state_read_case(row):
    name,data=row
    def test(self):
        p=self.root/'malformed-ledger.json'
        if data is None:
            p.mkdir();sentinel=p/'sentinel.txt';sentinel.write_text('SYNTHETIC retained directory',encoding='utf-8')
            before=sentinel.read_bytes()
        else:p.write_bytes(data);before=p.read_bytes()
        result=core.status(self.f.pp,p)
        self.assertEqual(result['status'],'BLOCKED',result)
        self.assertEqual(result['errors'][0]['code'],'STATE_SCHEMA_INVALID')
        self.assertFalse(result['quality_verified_by_tool']);self.assertNotIn('tasks',result)
        r=subprocess.run([sys.executable,'-B',str(ROOT/'scripts/flow_core.py'),'status','--project',str(self.f.pp),'--state',str(p)],capture_output=True,text=True,encoding='utf-8')
        self.assertEqual(r.returncode,2);self.assertEqual(json.loads(r.stdout)['errors'][0]['code'],'STATE_SCHEMA_INVALID')
        self.assertNotIn('Traceback',r.stderr)
        self.assertEqual(sentinel.read_bytes() if data is None else p.read_bytes(),before)
    setattr(Hardening25,'test_state_read_invalid_'+name,test)
for row in STATE_READ_CASES:install_state_read_case(row)

if __name__=='__main__':unittest.main()
