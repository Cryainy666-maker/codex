"""Only a source-bound approved adjacent pair may use the otherwise forbidden wide size."""
import copy
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

import test_scoped_camera_adjacency as fixture
from test_workflow import Fixture, w
import production_contract as pc
import column_contract as columns
import first_draft as d


def attach_scope(root, row, units, source_root=None):
    source = copy.deepcopy(row['source'])
    source['path'] = str(pc.path_of(source, source_root or root).absolute())
    scope = {'kind': 'scoped-wide-pair-v1', 'project_id': row['project_id'],
             'episode': row['episode'], 'script_sha256': row['script_sha256'],
             'names_sha256': row['names_sha256'], 'approval_source': source,
             'approval_quote': row['wide_approval_quote'], 'source_units': row['wide_source_units'],
             'pair_sha256': row['pair_sha256'],
             'unit_fingerprints': {u['id']: pc.hashed(u) for u in units if u['id'] in row['wide_source_units']}}
    path = root / 'scope.json'
    path.write_text(json.dumps(scope, ensure_ascii=False), encoding='utf-8')
    row['wide_scope'] = {'path': str(path), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}


class ScopedWideAuthorization(unittest.TestCase):
    setUp = fixture.ScopedCameraAdjacency.setUp
    camera = fixture.ScopedCameraAdjacency.camera
    authorize = fixture.ScopedCameraAdjacency.authorize
    prepare = fixture.ScopedCameraAdjacency.prepare

    @staticmethod
    def projection(row):
        scope=pc.adjacency_scope(row,camera_context=True)
        photo=pc.photo_signature(row)
        photo.pop('subject_ids',None)
        for field in columns.NUMERIC_FIELDS:
            photo[field]=float(photo[field])
        return {'scope':scope,'photo':photo,'motion':row['motion'],
                'angle_key':row['angle_key'],'relation':row['photography']['relation']}

    def authorized_pair(self):
        for shot in self.raw:
            shot['size']='全景'
        quote='SYNTHETIC: this exact pair may use wide shots.'
        authorization_path=self.root/self.auth['path']
        authorization_path.write_text(quote,encoding='utf8')
        self.auth['sha256']=hashlib.sha256(authorization_path.read_bytes()).hexdigest()
        a,b,row=self.authorize()
        row.update(wide_pair=[self.projection(a),self.projection(b)], wide_source_units=['u1'],
                   wide_approval_quote=quote)
        attach_scope(self.root, row, self.b['story_units'])
        self.plan['input_sha256']=d.input_subject(self.p,self.r,self.b,self.n)
        return a,b,row

    def test_scoped_full_wide_preparation_and_full_composition(self):
        a,b,row=self.authorized_pair()
        first=self.prepare(self.raw[0],self.scene['initial_state'],None,self.scene['events'][0])
        second=self.prepare(self.raw[1],first['state_facts']['end'],a,self.scene['events'][1])
        self.assertEqual(first['camera_context'],a)
        self.assertEqual(second['camera_context'],b)
        result=d.compose(self.p,self.r,self.b,self.n,self.plan)
        shots=result['segments'][0]['shots']
        self.assertEqual([s['size'] for s in shots],['全景','全景'])
        self.assertEqual(pc.adjacent_camera_errors(*shots,project=self.p,episode='01',root=self.root),[])
        self.assertEqual(pc.adjacency_exception_errors(self.p,result,self.root),[])
        self.assertNotIn('全景',columns.SIZES)

    def test_no_wide_without_current_exact_authorization(self):
        a,b,row=self.authorized_pair()
        for key,value in [('project_id','wrong'),('episode','02'),('pair_sha256','0'*64),
                          ('wide_source_units',['other'])]:
            with self.subTest(key=key):
                before=row[key]
                row[key]=value
                with self.assertRaisesRegex(ValueError,'DRAFT_CAMERA_DECLARATION'):
                    self.prepare(self.raw[0],self.scene['initial_state'],None,self.scene['events'][0])
                row[key]=before
        bad=copy.deepcopy(self.raw[0])
        bad['photography']['camera_pos']='另一未授权位置'
        with self.assertRaisesRegex(ValueError,'DRAFT_CAMERA_DECLARATION'):
            self.prepare(bad,self.scene['initial_state'],None,self.scene['events'][0])

    def test_changed_or_missing_authorization_and_source_are_rejected(self):
        _,_,row=self.authorized_pair()
        for ref in (row['source'],self.p['sources']['script'],self.p['sources']['names']):
            path=self.root/ref['path']
            original=path.read_bytes()
            try:
                for mode in ('changed','missing'):
                    with self.subTest(path=path.name,mode=mode):
                        if mode=='changed': path.write_bytes(b'changed')
                        else: path.unlink()
                        with self.assertRaisesRegex(ValueError,'DRAFT_CAMERA_DECLARATION|INTAKE_FILE_(CHANGED|MISSING)'):
                            self.prepare(self.raw[0],self.scene['initial_state'],None,self.scene['events'][0])
                        path.write_bytes(original)
            finally:
                path.write_bytes(original)

    def test_missing_wide_fields_or_changed_source_span_do_not_authorize(self):
        _,_,row=self.authorized_pair()
        for field in ('wide_pair','wide_source_units','wide_approval_quote'):
            with self.subTest(field=field):
                old=row.pop(field)
                with self.assertRaisesRegex(ValueError,'DRAFT_CAMERA_DECLARATION'):
                    self.prepare(self.raw[0],self.scene['initial_state'],None,self.scene['events'][0])
                row[field]=old
        bad=copy.deepcopy(self.raw[0]);bad['speech'][0]['end']-=1
        with self.assertRaisesRegex(ValueError,'DRAFT_CAMERA_DECLARATION'):
            self.prepare(bad,self.scene['initial_state'],None,self.scene['events'][0])

    def test_same_size_permission_alone_or_denial_is_not_full_wide_permission(self):
        _,_,row=self.authorized_pair()
        path=self.root/row['source']['path']
        for statement in ('SYNTHETIC: this pair may use the same shot size.',
                          'SYNTHETIC: no wide shots are allowed.',
                          'SYNTHETIC: 不允许全景。'):
            with self.subTest(statement=statement):
                path.write_text(statement,encoding='utf8')
                row['source']['sha256']=hashlib.sha256(path.read_bytes()).hexdigest()
                row['wide_approval_quote']=statement
                with self.assertRaisesRegex(ValueError,'DRAFT_CAMERA_DECLARATION'):
                    self.prepare(self.raw[0],self.scene['initial_state'],None,self.scene['events'][0])

    def test_actual_wording_of_user_single_scene_approval_is_accepted(self):
        _,_,row=self.authorized_pair()
        statement='仅此处允许两个不同机位的餐桌全景切换，每镜≤3秒（推荐）'
        path=self.root/row['source']['path']
        path.write_text(statement,encoding='utf8')
        row['source']['sha256']=hashlib.sha256(path.read_bytes()).hexdigest()
        row['wide_approval_quote']=statement
        attach_scope(self.root, row, self.b['story_units'])
        prepared=self.prepare(self.raw[0],self.scene['initial_state'],None,self.scene['events'][0])
        self.assertEqual(prepared['camera_context']['size'],'全景')

    def test_duplicate_member_outside_the_authorized_pair_fails(self):
        self.authorized_pair()
        result=d.compose(self.p,self.r,self.b,self.n,self.plan)
        duplicated=copy.deepcopy(result)
        duplicated['segments'][0]['shots'].append(copy.deepcopy(duplicated['segments'][0]['shots'][0]))
        self.assertTrue(pc.adjacency_exception_errors(self.p,duplicated,self.root))

    def test_wide_authorization_does_not_waive_motion_or_duration(self):
        a,b,row=self.authorized_pair()
        bad=copy.deepcopy(self.raw[1])
        bad['photography']['body']=self.raw[0]['photography']['body']
        with self.assertRaises(ValueError):
            self.prepare(bad,self.scene['initial_state'],a,self.scene['events'][1])
        bad=copy.deepcopy(self.raw[0]);bad['duration']=3.1
        with self.assertRaises(ValueError):
            self.prepare(bad,self.scene['initial_state'],None,self.scene['events'][0])

    def test_actual_check_and_render_use_only_the_approved_two_members(self):
        with tempfile.TemporaryDirectory() as folder:
            f=Fixture(Path(folder)/'fixture')
            f.p['workflow_contract_version']='1.6.7-a'
            f.p['config'].pop('wide_shot_contract', None)  # scoped legacy contract
            a,b=f.b['segments'][0]['shots']
            for i,shot in enumerate((a,b)):
                shot['size']='全景'
                shot['photography'].update(camera_pos='合成桌位%d'%i, camera_angle='平视',
                    camera_height_m=1.5,camera_distance_m=4+i,lens_mm=35,aperture=4,dof='中景深',
                    composition=['合成构图%d'%i])
            pair=pc.adjacency_pair_projection(a,b)
            self.assertIsNotNone(pair)
            auth=f.root/'authorization.txt'
            quote='SYNTHETIC: this exact pair may use wide shots.'
            auth.write_text(quote,encoding='utf8')
            row={'project_id':f.p['project_id'],'episode':'01',
                 'script_sha256':f.p['sources']['script']['sha256'],
                 'names_sha256':f.p['sources']['names']['sha256'],
                 'source':w.ref(auth,f.pp.parent),'reason':'Synthetic exact pair only',
                 'pair_sha256':pc.adjacency_pair_subject(a,b),
                 'wide_pair':pair,'wide_source_units':sorted({sp['unit_id'] for s in (a,b) for sp in s['speech']}),
                 'wide_approval_quote':quote}
            attach_scope(f.root, row, f.b['story_units'], source_root=f.pp.parent)
            f.p['config']['camera_policy']['adjacency_exceptions']=[row]
            w.save_task(f.pp,f.p,f.rp,f.r,f.bp,f.b)
            report=w.check(f.pp,'draft')
            self.assertNotIn('INPUT_UNREADABLE_OR_SCHEMA_INVALID',{e['code'] for e in report['errors']})
            target_errors=[e for e in report['errors'] if e['code']=='SHOT_CAMERA_DECLARATION_INVALID'
                           and e['where'] in ('EP01_A/shot01','EP01_A/shot02')]
            self.assertEqual(target_errors,[])
            self.assertFalse(pc.adjacency_exception_errors(f.p,f.b,f.pp.parent))
            f.p['_path']=str(f.pp)
            self.assertIn('镜头：全景',w.render_segment(f.p,f.r,f.b,f.b['segments'][0]))
            f.b['segments'][1]['shots'][0]['size']='全景'
            f.p.pop('_path')
            w.save_task(f.pp,f.p,f.rp,f.r,f.bp,f.b)
            report=w.check(f.pp,'draft')
            self.assertTrue(any(e['code']=='SHOT_CAMERA_DECLARATION_INVALID' and e['where']=='EP01_B/shot01'
                                for e in report['errors']))


if __name__=='__main__':
    unittest.main()
