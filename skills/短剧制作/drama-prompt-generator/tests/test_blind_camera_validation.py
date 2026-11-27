"""Frozen blind-test declarations and synthetic controls; no media acceptance."""
import copy
import hashlib
import sys
import tempfile
import unittest
from pathlib import Path

sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import production_contract as pc
from workflow_contract import visibility_checks


def frozen_r8_frame(n):
    """Physical values transcribed from anonymous R8_25 EP25_F shots 10/11."""
    return {'duration':1.56,'size':'中全景','visible_ids':['ines'],
        'environment':{'kind':'scene','resource_id':'D_S44'},
        'visibility':{'partial_ids':[],'offscreen_ids':[],'mouth_visible_ids':[]},
        'state_facts':{'start':{},'end':{}},
        'continuity':{'mode':'continuous'},'transition':'切向当前动作或反应',
        'photography':{'unit_id':'EP25_F/shot%02d'%n,'relation':'cut',
            'viewpoint_key':'Scene2046轴内_%s_EP25_F/shot%02d'%(n-10,n),
            'subject_ids':['ines'],'body':'fixed','optics':'none','time_mode':'normal',
            'path_id':'locked','reason':'抱箱沿门外街道继续前行',
            'camera_pos':'门外街道侧，保留门洞与行进方向','camera_angle':'平视',
            'camera_height_m':1.35,'camera_distance_m':3.8,'lens_mm':35,'aperture':4,
            'dof':'中景深，必要接触对象可辨',
            'composition':'Image1038的当前必要身体局部与动作对象占据竖屏主体，保留接触面；其余空间不强塞正脸。'}}


class BlindCameraValidationTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix='blind-camera-')
        self.root=Path(self.tmp.name)
        source=self.root/'SYNTHETIC-source.txt'
        source.write_text('SYNTHETIC adopted timing/ellipsis control, not human authorization.',encoding='utf-8')
        self.source={'path':source.name,'sha256':hashlib.sha256(source.read_bytes()).hexdigest()}
        self.project={'project_id':'blind-camera-test','workflow_contract_version':'1.6.7-a',
            'config':{'camera_policy':{'project_id':'blind-camera-test','status':'reviewed',
                'reviewer':'SYNTHETIC','reason':'Current test three-second limit','max_seconds':3,
                'source':self.source}}}
        self.names={'ines':{'name':'Inés'},'other':{'name':'Sol'}}

    def tearDown(self):self.tmp.cleanup()

    def check(self,frames,segments=None):
        frames=copy.deepcopy(frames)
        frames[0]['photography']['relation']='opening'
        frames[0]['continuity']['mode']='opening'
        if segments is None:
            segments=[{'id':'EP25_F','episode':'25','shots':frames,'continuation':{'use':False}}]
        errors=[]
        def file_check(ref,root,where):
            if not isinstance(ref,dict) or not ref.get('path'):
                errors.append(('TEST_SOURCE_MISSING',where));return
            p=pc.path_of(ref,root)
            if not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest()!=ref.get('sha256','').lower():
                errors.append(('TEST_SOURCE_STALE',where))
        result=pc.validate_contract(self.project,{'segments':segments,'story_units':[],
            'change_control':{'mode':'initial'}},self.names,self.root,'draft',file_check,
            lambda *e:errors.append(e),lambda *e:None)
        return {e[0] for e in errors},result

    def reset(self,frame,kind='ellipsis'):
        frame['continuity']['mode']=kind
        frame['state_reset']={'project_id':self.project['project_id'],'kind':kind,
            'reason':'SYNTHETIC sourced time/scene transition','source':copy.deepcopy(self.source)}

    def test_actual_r8_label_only_cut_stays_3_12_second_chain(self):
        a,b=frozen_r8_frame(10),frozen_r8_frame(11)
        self.assertNotEqual(pc.photo_signature(a),pc.photo_signature(b))
        self.assertEqual(pc.physical_frame_signature(a),pc.physical_frame_signature(b))
        errors,result=self.check([a,b])
        self.assertIn('CUT_WITHOUT_PHOTOGRAPHIC_CHANGE',errors)
        self.assertIn('CONTINUOUS_CAMERA_UNIT_TOO_LONG',errors)
        self.assertEqual(result['camera_units'][0]['seconds'],3.12)
        self.assertEqual(len(result['camera_units'][0]['targets']),2)

    def test_viewpoint_path_size_labels_and_subject_order_cannot_create_cut(self):
        a,b=frozen_r8_frame(10),frozen_r8_frame(11)
        for sh in (a,b):sh['visible_ids']=['ines','other'];sh['photography']['subject_ids']=['ines','other']
        b['photography'].update(path_id='arbitrary-new-label',subject_ids=['other','ines'])
        b['size']='近景'
        errors,result=self.check([a,b])
        self.assertIn('CUT_WITHOUT_PHOTOGRAPHIC_CHANGE',errors)
        self.assertEqual(result['camera_units'][0]['seconds'],3.12)

    def test_real_explicit_frame_differences_keep_separate_units(self):
        changes={'camera_pos':'屋内门后','camera_angle':'俯视','camera_height_m':0.3,
            'camera_distance_m':1.2,'lens_mm':85,'aperture':2.8,'dof':'浅景深',
            'composition':'仅取当前人的右手与纸箱接触处'}
        for field,value in changes.items():
            with self.subTest(field=field):
                a,b=frozen_r8_frame(10),frozen_r8_frame(11)
                b['photography'][field]=value
                errors,result=self.check([a,b])
                self.assertNotIn('CUT_WITHOUT_PHOTOGRAPHIC_CHANGE',errors)
                self.assertNotIn('CONTINUOUS_CAMERA_UNIT_TOO_LONG',errors)
                self.assertEqual(len(result['camera_units']),2)
        b=frozen_r8_frame(11);b['environment']['resource_id']='another-current-scene'
        errors,result=self.check([frozen_r8_frame(10),b])
        self.assertNotIn('CUT_WITHOUT_PHOTOGRAPHIC_CHANGE',errors)
        self.assertEqual(len(result['camera_units']),2)

    def test_sourced_ellipsis_and_scene_change_can_revisit_same_view(self):
        for kind in ('ellipsis','scene_change'):
            with self.subTest(kind=kind):
                a,b=frozen_r8_frame(10),frozen_r8_frame(11);self.reset(b,kind)
                errors,result=self.check([a,b])
                self.assertNotIn('CUT_WITHOUT_PHOTOGRAPHIC_CHANGE',errors)
                self.assertNotIn('CONTINUOUS_CAMERA_UNIT_TOO_LONG',errors)
                self.assertEqual(len(result['camera_units']),2)
                b['photography']['viewpoint_key']=a['photography']['viewpoint_key']
                errors,result=self.check([a,b])
                self.assertNotIn('CUT_WITHOUT_PHOTOGRAPHIC_CHANGE',errors)
                self.assertEqual(len(result['camera_units']),2)

    def test_new_episode_needs_current_source_and_real_episode_change(self):
        a,b=frozen_r8_frame(10),frozen_r8_frame(11)
        a['photography']['relation']='opening';self.reset(b,'new_episode')
        segments=[{'id':'EP24_Z','episode':'24','shots':[a],'continuation':{'use':False}},
            {'id':'EP25_A','episode':'25','shots':[b],'continuation':{'use':False}}]
        errors,result=self.check([a,b],segments=segments)
        self.assertNotIn('CUT_WITHOUT_PHOTOGRAPHIC_CHANGE',errors)
        self.assertEqual(len(result['camera_units']),2)
        segments[0]['episode']='25'
        errors,result=self.check([a,b],segments=segments)
        self.assertIn('STATE_RESET_SCOPE_INVALID',errors)
        self.assertIn('CUT_WITHOUT_PHOTOGRAPHIC_CHANGE',errors)

    def test_missing_foreign_or_stale_reset_cannot_clear_camera_cap(self):
        for change in ('missing','foreign','stale','wrong-mode'):
            with self.subTest(change=change):
                a,b=frozen_r8_frame(10),frozen_r8_frame(11);self.reset(b)
                if change=='missing':b['state_reset'].pop('source')
                elif change=='foreign':b['state_reset']['project_id']='foreign'
                elif change=='stale':b['state_reset']['source']['sha256']='0'*64
                else:b['continuity']['mode']='continuous'
                errors,result=self.check([a,b])
                self.assertIn('CUT_WITHOUT_PHOTOGRAPHIC_CHANGE',errors)
                self.assertIn('CONTINUOUS_CAMERA_UNIT_TOO_LONG',errors)
                self.assertEqual(result['camera_units'][0]['seconds'],3.12)

    def test_incomplete_camera_path_is_unknown_not_a_same_frame_claim(self):
        for field,value in (('body','track'),('optics','rack_focus')):
            with self.subTest(field=field,value=value):
                a,b=frozen_r8_frame(10),frozen_r8_frame(11)
                for sh in (a,b):sh['photography'][field]=value
                self.assertIsNone(pc.physical_frame_signature(a))
                errors,result=self.check([a,b])
                self.assertNotIn('CUT_WITHOUT_PHOTOGRAPHIC_CHANGE',errors)
                self.assertEqual(len(result['camera_units']),2)

    def test_time_modes_do_not_turn_unchanged_physical_frames_into_cuts(self):
        for value in ('time_lapse','slow_motion','speed_ramp'):
            with self.subTest(value=value):
                a,b=frozen_r8_frame(10),frozen_r8_frame(11)
                b['photography']['time_mode']=value
                self.assertEqual(pc.physical_frame_signature(a),pc.physical_frame_signature(b))
                errors,result=self.check([a,b])
                self.assertIn('CUT_WITHOUT_PHOTOGRAPHIC_CHANGE',errors)
                self.assertEqual(len(result['camera_units']),1)

    def test_unknown_values_and_legacy_keep_existing_signature_gate(self):
        a,b=frozen_r8_frame(10),frozen_r8_frame(11)
        for field,bad in (('camera_height_m',True),('lens_mm',float('nan')),('camera_pos',''),('composition',[])):
            with self.subTest(field=field):
                unknown=copy.deepcopy(a);unknown['photography'][field]=bad
                self.assertIsNone(pc.physical_frame_signature(unknown))
        b['photography'].pop('camera_pos')
        self.assertIsNone(pc.physical_frame_signature(b))
        errors,_=self.check([a,b]);self.assertNotIn('CUT_WITHOUT_PHOTOGRAPHIC_CHANGE',errors)
        self.project['workflow_contract_version']='1.6.5-a'
        a,b=frozen_r8_frame(10),frozen_r8_frame(11)
        for sh in (a,b):sh['motion']='fixed';sh['camera']='固定机位'
        errors,result=self.check([a,b]);self.assertNotIn('CUT_WITHOUT_PHOTOGRAPHIC_CHANGE',errors)
        b['photography']['viewpoint_key']=a['photography']['viewpoint_key']
        errors,_=self.check([a,b]);self.assertIn('CUT_WITHOUT_PHOTOGRAPHIC_CHANGE',errors)

    def test_legal_2_6_second_continuation_and_invalid_cut_chain(self):
        a,b=frozen_r8_frame(10),frozen_r8_frame(11)
        for sh in (a,b):sh['duration']=1.3
        b['photography'].update(relation='continue',unit_id=a['photography']['unit_id'],
            viewpoint_key=a['photography']['viewpoint_key'])
        b['transition']='继续前镜取景'
        errors,result=self.check([a,b]);self.assertEqual(errors,set())
        self.assertEqual(result['camera_units'][0]['seconds'],2.6)
        c=frozen_r8_frame(12);errors,result=self.check([a,b,c])
        self.assertIn('CUT_WITHOUT_PHOTOGRAPHIC_CHANGE',errors)
        self.assertIn('CONTINUOUS_CAMERA_UNIT_TOO_LONG',errors)
        self.assertEqual(result['camera_units'][0]['seconds'],4.16)

    def test_full_photo_signature_still_binds_labels_and_physical_fields(self):
        a=frozen_r8_frame(10);signature=pc.photo_signature(a)
        self.assertEqual(signature['viewpoint_key'],a['photography']['viewpoint_key'])
        self.assertEqual(signature['path_id'],'locked');self.assertEqual(signature['size'],'中全景')
        for field in ('camera_pos','camera_height_m','lens_mm','composition'):
            self.assertEqual(signature[field],a['photography'][field])

    def test_existing_visibility_gate_and_offscreen_voice_controls(self):
        sh=frozen_r8_frame(10);sh['visibility']['partial_ids']=['ines']
        errors=[];visibility_checks(sh,self.names,'test',lambda *e:errors.append(e))
        self.assertEqual(errors,[])
        sh['visibility']['offscreen_ids']=['other']
        errors=[];visibility_checks(sh,self.names,'test',lambda *e:errors.append(e))
        self.assertEqual(errors,[])
        sh['photography']['subject_ids']=['ines','other']
        codes,_=self.check([sh]);self.assertIn('PHOTOGRAPHIC_SUBJECT_NOT_VISIBLE',codes)
        sh['visibility']['offscreen_ids']=['ines']
        errors=[];visibility_checks(sh,self.names,'test',lambda *e:errors.append(e))
        self.assertIn('VISIBLE_PARTIAL_OFFSCREEN_CONFLICT',{e[0] for e in errors})
        sh['visibility']['mouth_visible_ids']=['other']
        errors=[];visibility_checks(sh,self.names,'test',lambda *e:errors.append(e))
        self.assertIn('MOUTH_VISIBILITY_CONFLICT',{e[0] for e in errors})


if __name__=='__main__':unittest.main()
