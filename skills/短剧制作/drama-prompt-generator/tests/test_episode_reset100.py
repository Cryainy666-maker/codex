"""A new episode label cannot waive current /2 continuous state or camera checks."""
import copy,hashlib,unittest
import test_blind_camera_validation as controls
import production_contract as pc
import first_draft as draft

class EpisodeReset100(unittest.TestCase):
    setUp=controls.BlindCameraValidationTests.setUp
    tearDown=controls.BlindCameraValidationTests.tearDown

    def pair(self):
        a,b=controls.frozen_r8_frame(10),controls.frozen_r8_frame(11)
        a['photography']['relation']='opening';a['continuity']['mode']='opening'
        a['state_facts']={'start':{'ines':{'hands':'同一本书在左手'},'prop':{'state':'封面合上'}},
                         'end':{'ines':{'hands':'同一本书在左手'},'prop':{'state':'封面合上'}}}
        b['state_facts']={'start':{'ines':{'hands':'双手空着'}},'end':{'ines':{'hands':'双手空着'}}}
        b['continuity']['mode']='continuous'
        b['state_reset']={'project_id':self.project['project_id'],'kind':'new_episode',
                         'reason':'Synthetic current source chapter starts here','source':copy.deepcopy(self.source)}
        b['photography']['camera_pos']='门外另一真实取景';b['transition']='切换至本镜设计取景'
        return [{'id':'EP24_Z','episode':'24','shots':[a],'continuation':{'use':False}},
                {'id':'EP25_A','episode':'25','shots':[b],'continuation':{'use':False}}]

    def check(self,segs,contract='source-sound-packing/2'):
        errors=[]
        def file_check(ref,root,where):
            if not isinstance(ref,dict) or not ref.get('path'):errors.append(('TEST_SOURCE_MISSING',where));return
            path=pc.path_of(ref,root)
            if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest()!=ref.get('sha256','').lower():
                errors.append(('TEST_SOURCE_STALE',where))
        batch={'segments':copy.deepcopy(segs),'story_units':[],'change_control':{'mode':'initial'}}
        if contract is not None:batch['construction_contract']=contract
        result=pc.validate_contract(self.project,batch,self.names,self.root,'draft',file_check,
            lambda *e:errors.append(e),lambda *e:None)
        return {e[0] for e in errors},result

    def test_new_episode_default_cut_cannot_hide_jump_or_missing_prop(self):
        errors,_=self.check(self.pair())
        self.assertIn('SOURCE_RESET_TRANSITION_REQUIRED',errors)
        self.assertIn('CONTINUOUS_ACTION_OR_PROP_STATE_JUMP',errors)
        self.assertIn('CONTINUITY_REQUIRED_START_STATE_MISSING',errors)

    def test_continuous_mode_cannot_be_waived_even_by_descriptive_transition(self):
        segs=self.pair();segs[1]['shots'][0]['transition']='同院连续时刻，切到门外另一真实取景。'
        errors,_=self.check(segs)
        self.assertIn('CONTINUOUS_ACTION_OR_PROP_STATE_JUMP',errors)

    def test_legacy_and_unmarked_readers_keep_historical_behavior(self):
        for contract in ('source-sound-packing/1',None):
            with self.subTest(contract=contract):
                errors,_=self.check(self.pair(),contract)
                self.assertNotIn('SOURCE_RESET_TRANSITION_REQUIRED',errors)
                self.assertNotIn('CONTINUOUS_ACTION_OR_PROP_STATE_JUMP',errors)

    def test_sourced_ellipsis_and_real_independent_opening_can_change_state(self):
        for kind in ('ellipsis','scene_change','new_episode'):
            with self.subTest(kind=kind):
                segs=self.pair();b=segs[1]['shots'][0];b['state_reset']['kind']=kind
                b['continuity']['mode']='opening' if kind=='new_episode' else kind
                b['photography']['relation']='opening' if kind=='new_episode' else 'cut'
                b['transition']='隔日回到已收拾完的同一房间，书已留在书架。'
                errors,_=self.check(segs)
                self.assertNotIn('SOURCE_RESET_TRANSITION_REQUIRED',errors)
                self.assertNotIn('CONTINUOUS_ACTION_OR_PROP_STATE_JUMP',errors)
                self.assertNotIn('CONTINUITY_REQUIRED_START_STATE_MISSING',errors)

    def test_stale_source_cannot_waive_state_after_specific_transition(self):
        segs=self.pair();b=segs[1]['shots'][0]
        b['state_reset'].update(kind='ellipsis',source=dict(self.source,sha256='0'*64))
        b['continuity']['mode']='ellipsis';b['transition']='隔日回到房间，书已归架。'
        errors,_=self.check(segs)
        self.assertIn('TEST_SOURCE_STALE',errors)
        self.assertIn('CONTINUOUS_ACTION_OR_PROP_STATE_JUMP',errors)

    def test_false_cut_and_camera_time_not_reset_by_episode_label(self):
        segs=self.pair();a=segs[0]['shots'][0];b=segs[1]['shots'][0]
        b['state_facts']=copy.deepcopy(a['state_facts'])
        b['photography']['camera_pos']=a['photography']['camera_pos']
        errors,result=self.check(segs)
        self.assertIn('CUT_WITHOUT_PHOTOGRAPHIC_CHANGE',errors)
        self.assertIn('CONTINUOUS_CAMERA_UNIT_TOO_LONG',errors)
        self.assertEqual(result['camera_units'][0]['seconds'],3.12)

    def test_source_opening_without_predecessor_needs_no_invented_transition(self):
        seg=self.pair()[0];seg['shots'][0]['transition']='切换至本镜设计取景'
        errors,_=self.check([seg])
        self.assertNotIn('SOURCE_RESET_TRANSITION_REQUIRED',errors)
        self.assertNotIn('CONTINUOUS_ACTION_OR_PROP_STATE_JUMP',errors)

    def test_generation_and_check_share_one_transition_predicate(self):
        self.assertIs(draft._source_reset_transition_present,pc._source_reset_transition_present)

    def test_newly_described_component_preserves_all_known_facts(self):
        segs=self.pair();a=segs[0]['shots'][0];b=segs[1]['shots'][0]
        b.pop('state_reset');b['state_facts']=copy.deepcopy(a['state_facts'])
        b['state_facts']['start']['ines']['state']='此前已穿着同一外套，本次补充记录'
        b['state_facts']['end']=copy.deepcopy(b['state_facts']['start'])
        for contract in ('source-sound-packing/2','source-sound-packing/1'):
            with self.subTest(contract=contract):
                errors,_=self.check(segs,contract)
                self.assertNotIn('CONTINUOUS_ACTION_OR_PROP_STATE_JUMP',errors)
                self.assertNotIn('CONTINUITY_REQUIRED_START_STATE_MISSING',errors)

    def test_new_component_cannot_hide_changed_or_deleted_known_hand(self):
        for remove in (False,True):
            with self.subTest(remove=remove):
                segs=self.pair();a=segs[0]['shots'][0];b=segs[1]['shots'][0]
                b.pop('state_reset');b['state_facts']=copy.deepcopy(a['state_facts'])
                b['state_facts']['start']['ines']['state']='补充原有外套'
                if remove:b['state_facts']['start']['ines'].pop('hands')
                else:b['state_facts']['start']['ines']['hands']='双手空着'
                errors,_=self.check(segs)
                self.assertIn('CONTINUOUS_ACTION_OR_PROP_STATE_JUMP',errors)
                if remove:self.assertIn('CONTINUITY_REQUIRED_START_STATE_MISSING',errors)

    def test_direct_tail_additional_detail_does_not_erase_known_constraint(self):
        previous={'state_facts':{'end':{'child':{'hands':'持续按左伤臂','space':'车侧'}}}}
        following={'state_facts':{'start':{'child':{'hands':'持续按左伤臂','space':'车侧','state':'灰蓝衣服'}}}}
        self.assertEqual(pc.direct_tail_state_errors(previous,following),[])
        following['state_facts']['start']['child']['hands']='两手空垂'
        self.assertIn('DIRECT_TAIL_START_STATE_JUMP',pc.direct_tail_state_errors(previous,following))

    def test_direct_tail_missing_nested_fact_still_blocks(self):
        previous={'state_facts':{'end':{'child':{'hands':'按伤臂','space':'车侧'}}}}
        following={'state_facts':{'start':{'child':{'space':'车侧','state':'灰衣'}}}}
        self.assertIn('DIRECT_TAIL_REQUIRED_START_STATE_MISSING',pc.direct_tail_state_errors(previous,following))

if __name__=='__main__':unittest.main()
