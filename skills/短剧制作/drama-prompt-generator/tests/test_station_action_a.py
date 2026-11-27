"""Explicitly synthetic behavior controls, never real source/media acceptance."""
import copy,html,re,tempfile,unittest
from pathlib import Path
from test_workflow import Fixture,w

class StationActionATests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix='station-action-a-')
        self.root=Path(self.tmp.name);self.f=Fixture(self.root/'fixture')
    def tearDown(self):self.tmp.cleanup()
    def text(self,seg):
        self.f.save();self.f.p['_path']=str(self.f.pp)
        return w.render_segment(self.f.p,self.f.r,self.f.b,seg)
    def missing(self,domain,fields):
        self.f.reviews();q=w.resolve(self.f.b['reviews']['continuity']['evidence'],self.f.pp.parent)
        report=w.load(q)
        for field in fields:
            with self.subTest(domain=domain,field=field):
                mutation=copy.deepcopy(report)
                row=next(x for x in mutation['items'] if x['target'].startswith('boundary:'))
                del row['checks'][domain]['checked_text'][field]
                w.write(q,mutation);self.f.b['reviews']['continuity']['evidence']=w.ref(q,self.f.pp.parent);self.f.save()
                self.assertIn('CONTINUITY_CROSS_FIELD_EVIDENCE_REQUIRED',self.f.errors('delivery'))
    def finding(self,domain,reason):
        self.f.save();self.f.reviews()
        # Complete current synthetic records may pass shape checks; semantic_verified stays false.
        report=w.check(self.f.pp,'delivery');self.assertEqual(report['errors'],[],report['errors'])
        self.assertFalse(report['semantic_verified_by_tool'])
        q=w.resolve(self.f.b['reviews']['continuity']['evidence'],self.f.pp.parent);r=w.load(q)
        row=next(x for x in r['items'] if x['target']=='shot:EP01_B/shot01')
        row['checks'][domain].update(status='fail',reason=reason)
        w.write(q,r);self.f.b['reviews']['continuity']['evidence']=w.ref(q,self.f.pp.parent);self.f.save()
        self.assertIn('CONTINUITY_FINDING_UNRESOLVED',self.f.errors('delivery'))
    def test_new_role_marker_and_version(self):
        self.assertRegex(w.VERSION, r'^\d+\.\d+\.\d+-a$')
        self.assertIn('本镜起始空间见站位，动作见画面',w.STATE_MARKER)
        self.assertEqual(self.f.errors(),set())
    def test_all_active_markdown_uses_current_role_marker(self):
        old='人物起态由首镜衔接派生；本段安排见逐镜站位。'
        for path in w.PACKAGE.rglob('*.md'):
            with self.subTest(path=path.relative_to(w.PACKAGE).as_posix()):
                self.assertNotIn(old,path.read_text(encoding='utf-8'))
    def test_old_nonopening_role_marker_requires_migration(self):
        self.f.b['segments'][1]['continuation']['state']='人物起态由首镜衔接派生；本段安排见逐镜站位。'
        self.f.save();self.assertIn('A_LEGACY_STATE_MUST_MIGRATE',self.f.errors())
    def test_old_marker_cannot_fake_an_opening_state(self):
        self.f.b['segments'][0]['continuation']['state']='人物起态由首镜衔接派生；本段安排见逐镜站位。'
        self.f.save();self.assertIn('A_OPENING_STATE_REQUIRED',self.f.errors())
    def test_motion_in_picture_updates_next_within_and_across_segments(self):
        a,b=self.f.b['segments'];one,two=a['shots'];three=b['shots'][0]
        one['space']='Inés在门内长凳旁，面向木门。'
        one['picture']='Inés从长凳旁沿通路走到木门前，右手始终持纸，在门前停稳。'
        one['continuity']['end_state']='Inés已在木门前停稳，右手持纸。'
        two['space']='Inés已在木门前，面向门内，通路无遮挡。'
        two['picture']='Inés转头看向纸面，脚下不移位。'
        two['continuity']['end_state']='Inés仍在木门前，目光停在纸面，右手持纸。'
        three['space']='Inés在木门前，面向门内。'
        ta,tb=self.text(a),self.text(b)
        self.assertIn('站位：',ta)
        self.assertIn('画面：Image1001从长凳旁沿通路走到木门前',ta)
        self.assertIn('衔接：上一镜末态：Image1001已在木门前停稳',ta)
        self.assertIn('衔接：上一镜末态：Image1001仍在木门前，目光停在纸面',tb)
        self.assertNotIn('走到',next(x for x in ta.splitlines() if x.startswith('站位：')))
        self.assertEqual(self.f.errors(),set())
    def test_unfinished_action_phase_is_carried_without_fake_completion(self):
        a,b=self.f.b['segments'];a['shots'][-1]['continuity']['end_state']='Inés右手已伸向门把，尚未接触，身体仍在门前。'
        b['shots'][0]['space']='Inés在门前，门把在右臂可达处。'
        b['shots'][0]['picture']='Inés右手继续前伸，指尖接触门把后握住。'
        self.assertIn('衔接：上一镜末态：Image1001右手已伸向门把，尚未接触',self.text(b))
        self.assertNotIn('已经握住',self.text(b).split('转场：')[0])
    def test_legal_static_postures_and_negation_are_not_keyword_rejected(self):
        for text in ('Inés起身后已站稳，位于门内。','Inés不移动，面向门内。','Inés坐在长凳上，面向门口。'):
            with self.subTest(text=text):
                self.f.b['segments'][1]['shots'][0]['space']=text;self.f.save()
                self.assertEqual(self.f.errors(),set())
    def test_position_requires_picture_and_end_for_boundary_triad(self):
        self.missing('position',[p+'.'+f for p in ('previous','current','next') for f in ('picture','end_state')])
    def test_axis_requires_motion_picture_and_end(self):
        self.missing('axis',['current.picture','current.end_state'])
    def test_gaze_requires_end_state(self):
        self.missing('gaze',['current.end_state'])
    def test_continuity_cannot_skip_initial_space(self):
        self.missing('continuity',['previous.space','current.space','next.space'])
    def test_changed_picture_invalidates_existing_reviews(self):
        self.f.reviews();self.f.b['segments'][1]['shots'][0]['picture']+='，随后向门前走一步。';self.f.save()
        self.assertIn('CONTINUITY_REVIEW_MISSING_OR_STALE',self.f.errors('delivery'))
    def test_changed_previous_end_invalidates_downstream_local_snapshot(self):
        before=w.snapshot(self.f.pp,'EP01_B')
        self.f.b['segments'][0]['shots'][-1]['continuity']['end_state']='Inés已在窗前站稳，右手持纸。';self.f.save()
        self.assertNotEqual(before,w.snapshot(self.f.pp,'EP01_B'))
    def test_known_full_shot_position_lock_requires_semantic_failure(self):
        sh=self.f.b['segments'][1]['shots'][0]
        sh['space']='Inés全程锁在长凳旁，始终不搬位。'
        sh['picture']='Inés从长凳旁走到木门前，在门前停稳。'
        sh['continuity']['end_state']='Inés已在门前停稳，右手持纸。'
        self.finding('position','Explicit synthetic contradiction: whole-shot lock at bench conflicts with walk and final door location')
    def test_replayed_completed_action_requires_semantic_failure(self):
        a,b=self.f.b['segments'];a['shots'][-1]['continuity']['end_state']='Inés已经站稳，右手持纸。'
        b['shots'][0]['picture']='Inés重新从坐姿起身到站稳，右手仍持纸。'
        self.finding('continuity','Explicit synthetic replay: previous end is already standing, no adopted return to sitting')
    def test_actual_txt_html_role_split_and_rehashed_tamper(self):
        a=self.f.b['segments'][0];sh=a['shots'][0]
        sh.update(space='Inés在长凳旁，面向木门。',picture='Inés走到木门前，在门前停稳。')
        sh['continuity']['end_state']='Inés已在木门前停稳，右手持纸。';self.f.save()
        out=self.root/'export';self.assertEqual(w.build(self.f.pp,out)['status'],'DRAFT_EXPORT_WRITTEN')
        p=out/'第01集/A段/提示词.txt';text=p.read_text(encoding='utf-8')
        station=next(x for x in text.splitlines() if x.startswith('站位：'))
        self.assertNotIn('走到',station);self.assertIn('画面：Image1001走到木门前',text)
        self.assertIn(html.escape(text),(p.parent/'提示词.html').read_text(encoding='utf-8'))
        self.assertEqual(w.verify_export(self.f.pp,out)['errors'],[])
        p.write_text(text.replace('走到木门前','走回长凳旁'),encoding='utf-8')
        m=w.load(out/'manifest.json');m['files']=[w.ref(w.resolve(x,out),out) for x in m['files']];w.write(out/'manifest.json',m)
        self.assertIn('EXPORT_CANONICAL_TEXT_MISMATCH',{e['code'] for e in w.verify_export(self.f.pp,out)['errors']})

if __name__=='__main__':unittest.main()
