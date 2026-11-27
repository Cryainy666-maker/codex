"""SYNTHETIC contract tests. No human, physical scene, media or platform approval."""
import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
from test_workflow import Fixture, png, w


class ContinuityTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='continuity-test-')
        self.root = Path(self.tmp.name)
        self.f = Fixture(self.root / 'fixture')

    def tearDown(self): self.tmp.cleanup()
    def codes(self, stage='draft'):
        self.f.save()
        return self.f.errors(stage)

    def report(self):
        self.f.save(); self.f.reviews()
        q = w.resolve(self.f.b['reviews']['continuity']['evidence'], self.f.pp.parent)
        return q, w.load(q)

    def install_report(self, path, report):
        w.write(path, report)
        self.f.b['reviews']['continuity']['evidence'] = w.ref(path, self.f.pp.parent)
        self.f.save()

    def test_new_route_mandatory_at_all_stages(self):
        self.f.b['readings'].pop('continuity')
        for stage in w.REQUIRED:
            with self.subTest(stage=stage):
                self.assertIn('READING_MISSING_STALE_OR_WRONG', self.codes(stage))

    def test_missing_bad_chain_fields_are_blocked(self):
        sh = self.f.b['segments'][0]['shots'][0]
        original = copy.deepcopy(sh['continuity'])
        for mutation in (None, {}, dict(original, end_state=''), dict(original, end_state=5), dict(original, mode='pass')):
            with self.subTest(value=mutation):
                sh['continuity'] = mutation
                self.assertIn('SHOT_CONTINUITY_REQUIRED', self.codes())
        sh['continuity'] = original

    def test_end_state_is_physical_description_not_a_pass_label(self):
        sh=self.f.b['segments'][0]['shots'][0]
        for state in ('pass','通过。','无问题。','全部通过','OK.'):
            sh['continuity']['end_state']=state
            self.assertIn('SHOT_END_STATE_UNINFORMATIVE',self.codes())
        sh['continuity']['end_state']='通过门槛后，右手仍握纸，人物面向西侧。'
        self.assertEqual(self.codes(),set())

    def test_predecessors_within_and_across_segments_are_exact(self):
        for seg in self.f.b['segments']:
            for sh in seg['shots']:
                old = sh['continuity']['from']
                for wrong in ('EP01_A/shot99', 'EP02_A/shot01', 'pass', 8):
                    with self.subTest(wrong=wrong, segment=seg['id']):
                        sh['continuity']['from'] = wrong
                        self.assertIn('SHOT_CONTINUITY_PREDECESSOR_WRONG', self.codes())
                sh['continuity']['from'] = old

    def test_no_tailframe_does_not_waive_actual_chain(self):
        seg = self.f.b['segments'][1]
        seg['continuation'].update(use=False, **{'from': None})
        self.assertEqual(self.codes(), set())
        seg['shots'][0]['continuity']['from'] = None
        self.assertIn('SHOT_CONTINUITY_PREDECESSOR_WRONG', self.codes())

    def test_opening_and_legal_changed_modes(self):
        first, later = self.f.b['segments'][0]['shots']
        first['continuity']['mode'] = 'continuous'
        self.assertIn('SHOT_CONTINUITY_MODE_INVALID', self.codes())
        first['continuity']['mode'] = 'opening'
        for mode in ('continuous', 'ellipsis', 'scene_change'):
            later['continuity']['mode'] = mode
            later['transition'] = '切至稍后已有空间，变化有来源；此处只测结构，不冒语义审稿'
            self.assertEqual(self.codes(), set())
        later['continuity']['mode'] = 'opening'
        self.assertIn('SHOT_CONTINUITY_MODE_INVALID', self.codes())

    def test_end_state_emitted_and_scanned(self):
        sh = self.f.b['segments'][0]['shots'][0]
        original = sh['continuity']['end_state']
        self.f.save()
        out = self.root / 'export'
        self.assertEqual(w.build(self.f.pp, out)['status'], 'DRAFT_EXPORT_WRITTEN')
        self.assertIn('镜末状态：' + original.replace('Inés','Image1001'), (out/'第01集/A段/提示词.txt').read_text(encoding='utf-8'))
        for text, code in [('D:/private/state.txt', 'INTERNAL_WORK_TEXT_IN_PROMPT'),
                           ('背景音乐渐强', 'GENERATED_BGM_NOT_ALLOWED'),
                           ('伊内斯站门边', 'UNAPPROVED_NAME_ALIAS'),
                           ('音频已原生绑定', 'UNSUPPORTED_NATIVE_BINDING_CLAIM'),
                           ('Audio1005站门边', 'UNDECLARED_OR_WRONG_ROLE_CODE')]:
            with self.subTest(text=text):
                sh['continuity']['end_state'] = text
                self.assertIn(code, self.codes())
        sh['continuity']['end_state'] = '保持右手持纸；不生成背景音乐'
        self.assertEqual(self.codes(), set())

    def test_template_is_pending_complete_and_nonapproving(self):
        self.f.direct_tail()
        template = w.continuity_template(self.f.pp)
        self.assertEqual(template['status'], 'pending')
        self.assertEqual(template['reviewer'], '')
        self.assertEqual(len(template['items']), 6)  # 4 shots, 1 actual boundary, 1 selected tail source
        self.assertTrue(all(f['status'] == 'pending' for row in template['items'] for f in row['checks'].values()))
        self.assertEqual(self.f.b['reviews'], {})
        self.assertIn('CONTINUITY_REVIEW_MISSING_OR_STALE', self.codes('delivery'))

    def test_real_cli_template_fresh_and_still_pending(self):
        q = self.root / 'checklist.json'
        cmd = [sys.executable, '-B', '-X', 'utf8', str(w.PACKAGE/'scripts/prompt_workflow.py'), 'continuity-template', '--project', str(self.f.pp), '--out', str(q)]
        one = subprocess.run(cmd, capture_output=True, encoding='utf-8')
        self.assertEqual(one.returncode, 0, one.stdout + one.stderr)
        self.assertEqual(w.load(q)['status'], 'pending')
        original = q.read_bytes()
        two = subprocess.run(cmd, capture_output=True, encoding='utf-8')
        self.assertNotEqual(two.returncode, 0)
        self.assertEqual(q.read_bytes(), original)

    def test_delivery_needs_special_review_not_just_other_passes(self):
        self.f.reviews(); self.f.b['reviews'].pop('continuity')
        self.assertIn('CONTINUITY_REVIEW_MISSING_OR_STALE', self.codes('delivery'))

    def test_all_scope_rows_required_unique_and_current(self):
        q, report = self.report()
        for i, row in enumerate(report['items']):
            with self.subTest(target=row['target']):
                missing = copy.deepcopy(report); missing['items'].pop(i)
                self.install_report(q, missing)
                self.assertIn('CONTINUITY_REVIEW_COVERAGE_MISMATCH', self.f.errors('delivery'))
        for altered in (dict(report, items=report['items']+[report['items'][0]]),
                        dict(report, items=[])):
            self.install_report(q, altered)
            self.assertIn('CONTINUITY_REVIEW_COVERAGE_MISMATCH', self.f.errors('delivery'))
        self.install_report(q, report)
        self.assertEqual(self.f.errors('delivery'), set())

    def test_report_header_is_current_text_scope_only(self):
        q, report = self.report()
        for field, wrong in [('subject_sha256', 'a'*64), ('scope', 'real_media_approved'), ('reviewer', 'other'), ('protocol', 'other'), ('status', 'pending')]:
            with self.subTest(field=field):
                altered = copy.deepcopy(report); altered[field] = wrong
                self.install_report(q, altered)
                self.assertIn('CONTINUITY_REVIEW_INVALID', self.f.errors('delivery'))
        report['subject_sha256'] = report['subject_sha256'].upper()
        for row in report['items']: row['subject_sha256'] = row['subject_sha256'].upper()
        self.install_report(q, report)
        self.assertEqual(self.f.errors('delivery'), set())

    def test_each_domain_missing_is_blocked(self):
        q, report = self.report()
        for domain in w.CONTINUITY_DOMAINS:
            altered = copy.deepcopy(report); altered['items'][0]['checks'].pop(domain)
            self.install_report(q, altered)
            self.assertIn('CONTINUITY_DOMAIN_COVERAGE_MISMATCH', self.f.errors('delivery'))

    def test_bare_pass_pending_and_fail_do_not_pass(self):
        q, report = self.report()
        for domain in w.CONTINUITY_DOMAINS:
            for field, wrong in [('status', 'pending'), ('status', 'fail'), ('reason', ''), ('reason', 'pass'), ('reason', '不适用')]:
                with self.subTest(domain=domain, field=field, wrong=wrong):
                    altered = copy.deepcopy(report); altered['items'][0]['checks'][domain][field] = wrong
                    self.install_report(q, altered)
                    self.assertIn('CONTINUITY_FINDING_UNRESOLVED', self.f.errors('delivery'))

    def test_legal_na_preserves_evidence_without_fabricating_props(self):
        q, report = self.report()
        for domain in w.CONTINUITY_DOMAINS:
            if domain == 'codes': continue
            report['items'][0]['checks'][domain].update(status='not_applicable', reason='SYNTHETIC record-shape case with explicit applicability explanation; no semantic approval')
        self.install_report(q, report)
        self.assertEqual(self.f.errors('delivery'), set())
        report['items'][0]['checks']['codes']['status'] = 'not_applicable'
        self.install_report(q, report)
        self.assertIn('CONTINUITY_FINDING_UNRESOLVED', self.f.errors('delivery'))

    def test_wrong_short_or_unrelated_anchor_blocked(self):
        q, report = self.report()
        for anchors, expected in [({}, 'CONTINUITY_TEXT_EVIDENCE_REQUIRED'),
                                  ({'current.space':'wrong previous version'}, 'CONTINUITY_TEXT_EVIDENCE_WRONG'),
                                  ({'current.space':'I'}, 'CONTINUITY_TEXT_EVIDENCE_REQUIRED'),
                                  ({'segment.continuation.state':self.f.b['segments'][0]['continuation']['state']}, 'CONTINUITY_TEXT_EVIDENCE_REQUIRED')]:
            altered = copy.deepcopy(report); altered['items'][0]['checks']['position']['checked_text'] = anchors
            self.install_report(q, altered)
            self.assertIn(expected, self.f.errors('delivery'))

    def test_boundaries_and_tail_sources_require_both_sides(self):
        q, report = self.report()
        for i, row in enumerate(report['items']):
            if not row['target'].startswith(('boundary:', 'tailframe:')): continue
            for domain in w.CONTINUITY_DOMAINS:
                for remove in ('current.', 'previous.'):
                    with self.subTest(target=row['target'], domain=domain, side=remove):
                        altered = copy.deepcopy(report)
                        finding = altered['items'][i]['checks'][domain]
                        finding['checked_text'] = {k:v for k,v in finding['checked_text'].items() if not k.startswith(remove)}
                        self.install_report(q, altered)
                        self.assertIn('CONTINUITY_TEXT_EVIDENCE_REQUIRED', self.f.errors('delivery'))

    def test_actual_rendered_text_is_required(self):
        q, report = self.report()
        for altered_value in (None, {}, {'current':'stale', 'previous':None}):
            altered = copy.deepcopy(report); altered['items'][0]['rendered_text'] = altered_value
            self.install_report(q, altered)
            self.assertIn('CONTINUITY_RENDERED_TEXT_MISMATCH', self.f.errors('delivery'))

    def test_exact_entity_state_version_and_voice_bindings(self):
        q, report = self.report()
        for field, wrong in [('entity_id','other'),('state_id','wounded'),('version','old'),('code','Image9999'),('resource_id','other'),('selection','pending')]:
            altered = copy.deepcopy(report)
            altered['items'][0]['bindings']['current'][0][field] = wrong
            self.install_report(q, altered)
            self.assertIn('CONTINUITY_CODE_BINDINGS_MISMATCH', self.f.errors('delivery'))

    def test_evidence_byte_change_and_content_change_invalidate(self):
        q, report = self.report()
        q.write_bytes(q.read_bytes()+b'\n')
        self.assertIn('FILE_CHANGED', self.f.errors('delivery'))
        self.install_report(q, report)
        self.f.b['segments'][1]['shots'][0]['continuity']['end_state'] += ' 同一镜末状态补充'
        self.assertIn('CONTINUITY_REVIEW_MISSING_OR_STALE', self.codes('delivery'))
        self.assertIn('HUMAN_REVIEW_MISSING_OR_STALE', self.f.errors('delivery'))

    def test_six_independent_functions_required(self):
        self.f.reviews()
        self.f.b['reviews']['independent']['functions'].pop()
        self.assertIn('INDEPENDENT_CONTINUITY_COVERAGE_MISSING', self.codes('delivery'))
        self.f.reviews()
        functions = self.f.b['reviews']['independent']['functions']
        functions.append(copy.deepcopy(functions[0]))
        self.assertIn('INDEPENDENT_FUNCTION_ID_INVALID_OR_DUPLICATE', self.codes('delivery'))

    def test_mapping_preserves_filename_and_adds_entity_state_version(self):
        self.f.save(); out=self.root/'mapped'; w.build(self.f.pp,out)
        p=out/'第01集/A段'
        text=(p/'素材对应.txt').read_text(encoding='utf-8')
        row=next(line.split(' | ') for line in text.splitlines() if line.startswith('Image1001 | '))
        self.assertTrue((p/row[4]).is_file())
        self.assertEqual(row[6:], ['ines','normal','fixture'])
        html=(p/'素材对应.html').read_text(encoding='utf-8')
        for label in ('实体ID','状态ID','版本'): self.assertIn('<th>'+label+'</th>',html)

    def test_same_person_distinct_state_selection_allowed_and_mix_blocked(self):
        file=self.f.sources/'SYNTHETIC_second_state.png';file.write_bytes(png((5,7,9)))
        item=self.f.item('new_state','character','ines','Image1090',file)
        item.update(state_id='wounded',version='fixture-v2')
        self.f.r['items'].append(w.rebase_refs(item,self.f.sources,self.f.pp.parent))
        sh=self.f.b['segments'][1]['shots'][0]
        sh['resource_ids']=['new_state' if r=='r1' else r for r in sh['resource_ids']]
        self.assertEqual(self.codes(),set())
        sh['resource_ids'].append('r1')
        self.assertIn('MULTI_STATE_USAGE_REQUIRED',self.codes())
        sh['state_usage']={'r1':'采用动作之前的正常形象参考','new_state':'采用状态变化之后的形象参考；是否有剧本依据由人工核稿'}
        for field in ('framing','space','picture','camera','transition'):
            sh[field]=sh[field].replace('Inés','Image1090')
        sh['continuity']['end_state']=sh['continuity']['end_state'].replace('Inés','Image1090')
        self.f.b['segments'][1]['global_scene']=self.f.b['segments'][1]['global_scene'].replace('Inés','Image1090')
        self.assertEqual(self.codes(),set())
        self.f.reviews()
        self.assertEqual(self.f.errors('delivery'),set())

    def test_generic_conclusions_cannot_hide_with_punctuation(self):
        q,report=self.report()
        for reason in ('通过。','无问题。','全部通过','OK.','已检查，没问题。','not applicable','N / A','全都通过！'):
            with self.subTest(reason=reason):
                altered=copy.deepcopy(report);altered['items'][0]['checks']['axis']['reason']=reason
                self.install_report(q,altered)
                self.assertIn('CONTINUITY_FINDING_UNRESOLVED',self.f.errors('delivery'))
        self.assertFalse(w.generic_review_reason('通过门槛后，右手仍持纸，Mara仍在西侧。'))

    def test_temporary_alias_never_borrows_real_numeric_code(self):
        self.f.names['mara']={'name':'Mara','direct_description':'imageA 灰衣短发女人'}
        self.f.b['segments'][0]['shots'][0]['visible_ids'].append('mara')
        for alias in ('Image1001','image1001','IMAGE1001','Scene2001','scene2001','Prop3001','Audio1001'):
            self.f.names['mara']['direct_description']=alias+' 灰衣短发女人'
            w.write(self.f.name_file,self.f.names);self.f.p['sources']['names']=w.ref(self.f.name_file,self.f.pp.parent)
            self.assertIn('TEMP_ALIAS_BORROWS_RESOURCE_CODE',self.codes())
        self.f.names['mara']['direct_description']='imageA 灰衣短发女人'
        w.write(self.f.name_file,self.f.names);self.f.p['sources']['names']=w.ref(self.f.name_file,self.f.pp.parent)
        self.assertEqual(self.codes(),set())

    def test_state_usage_is_actual_scanned_output_and_not_free_metadata(self):
        sh=self.f.b['segments'][0]['shots'][0]
        for notes,expected in [({'not-selected':'正常态'},'STATE_USAGE_INVALID'),({'r1':''},'STATE_USAGE_INVALID'),
                               ({'r1':'pass'},'STATE_USAGE_INVALID'),({'r1':'通过。'},'STATE_USAGE_INVALID'),({'r1':'OK.'},'STATE_USAGE_INVALID'),
                               ({'r1':'D:/private/state.json'},'INTERNAL_WORK_TEXT_IN_PROMPT'),
                               ({'r1':'背景音乐渐强'},'GENERATED_BGM_NOT_ALLOWED')]:
            sh['state_usage']=notes
            self.assertIn(expected,self.codes())
        sh['state_usage']={'r1':'正常形象，右手持纸'}
        self.assertEqual(self.codes(),set())
        out=self.root/'state-usage-export';w.build(self.f.pp,out)
        self.assertIn('素材状态用途：Image1001（正常形象，右手持纸）',(out/'第01集/A段/提示词.txt').read_text(encoding='utf-8'))

    def test_state_usage_key_order_cannot_change_text_without_changing_subject(self):
        sh=self.f.b['segments'][0]['shots'][0]
        sh['state_usage']={'r1':'人物正常形象','r2':'门内场景参考'}
        self.f.save();before=w.snapshot(self.f.pp);text_before=w.compile_export(self.f.pp)
        sh['state_usage']={'r2':'门内场景参考','r1':'人物正常形象'}
        self.f.save()
        self.assertEqual(before,w.snapshot(self.f.pp))
        self.assertEqual(text_before,w.compile_export(self.f.pp))

    def test_explicit_name_and_code_ownership_cannot_hide_in_allowed_set(self):
        self.f.names['other']={'name':'Mara','direct_description':'imageB 短发灰衣女人'}
        w.write(self.f.name_file,self.f.names);self.f.p['sources']['names']=w.ref(self.f.name_file,self.f.pp.parent)
        sh=self.f.b['segments'][0]['shots'][0]
        for text in ('Mara Image1001站在门前','Mara=Image1001','Mara：Audio1005'):
            sh['space']=text
            self.assertIn('EXPLICIT_NAME_CODE_OWNER_MISMATCH',self.codes())
        sh['space']='Inés Image1001站在门内，Mara在她身后'
        # New contract: a person in visual directions needs a current definition.
        sh['visible_ids'].append('other')
        self.assertEqual(self.codes(),set())

    def test_owner_heading_image_relation_is_not_an_identity_equation(self):
        self.f.names['other']={'name':'Mara','direct_description':'imageB 短发灰衣女人'}
        w.write(self.f.name_file,self.f.names);self.f.p['sources']['names']=w.ref(self.f.name_file,self.f.pp.parent)
        sh=self.f.b['segments'][0]['shots'][0]
        sh['visible_ids'].append('other')
        for suffix in ('旁边站立', ' 旁边站立', '（左侧）旁边站立', '、Image1001之间', ', next to the door'):
            with self.subTest(suffix=suffix):
                sh['space']='Mara：Image1001'+suffix
                self.assertNotIn('EXPLICIT_NAME_CODE_OWNER_MISMATCH',self.codes())
        for value in ('Mara：Image1001', 'Mara:Image1001。', 'Mara:Image1001.', 'Mara：Image1001；站立',
                      'Mara=Image1001旁边站立', 'Mara Image1001站立', 'Mara：Audio1005（低语）'):
            with self.subTest(value=value):
                sh['space']=value
                self.assertIn('EXPLICIT_NAME_CODE_OWNER_MISMATCH',self.codes())

    def test_rehashed_export_cannot_hide_end_state_or_mapping_change(self):
        out=self.root/'tampered';self.f.save();w.build(self.f.pp,out)
        p=out/'第01集/A段/提示词.txt'
        p.write_text(p.read_text(encoding='utf-8').replace('镜末状态：','虚构结果：'),encoding='utf-8')
        manifest=w.load(out/'manifest.json')
        manifest['files']=[w.ref(q,out) for q in sorted(out.rglob('*')) if q.is_file() and q.name!='manifest.json']
        w.write(out/'manifest.json',manifest)
        self.assertIn('EXPORT_CANONICAL_TEXT_MISMATCH',{e['code'] for e in w.verify_export(self.f.pp,out)['errors']})

    def test_perfect_fake_records_never_claim_semantic_or_media_pass(self):
        # Deliberately contradictory natural text: deterministic checker cannot infer it.
        self.f.b['segments'][0]['shots'][0]['picture']='右手始终空着；同一时刻右手紧握纸张。'
        self.f.save();self.f.reviews()
        result=w.check(self.f.pp,'delivery')
        self.assertEqual(result['errors'],[])
        self.assertFalse(result['quality_verified_by_tool'])
        self.assertFalse(result['semantic_verified_by_tool'])
        self.f.b['issues'].append({'id':'SYNTHETIC-contradiction','status':'open'})
        self.assertIn('OPEN_BLOCKING_ISSUE',self.codes('delivery'))


class IndependentKeyJudgments(unittest.TestCase):
    def setUp(self):
        from test_workflow167 import fixed_fixture
        self.tmp = tempfile.TemporaryDirectory(prefix='independent-key-judgments-')
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.f = fixed_fixture(self.root / 'fixture')
        for identity, entry in self.f.names.items():
            entry.update(name_zh='合成人物' + identity, name_es=entry['name'])
        for episode in self.f.raw:
            episode.update(title_zh='合成测试集名', title_es='Título sintético')
            for scene in episode['scenes']:
                scene['heading_zh'] = '合成测试室内'
                for index, beat in enumerate(scene['beats']):
                    beat['zh'] = '合成测试中文对照%d' % index
        w.write(self.f.script, self.f.raw)
        w.write(self.f.name_file, self.f.names)
        self.f.p['sources']['script'] = w.ref(self.f.script, self.f.pp.parent)
        self.f.p['sources']['names'] = w.ref(self.f.name_file, self.f.pp.parent)
        self.f.b['story_units'] = w.normalize_script(self.f.raw, self.f.names, include_reading=True)
        self.f.save()
        self.f.reviews()

    def function(self):
        return self.f.b['reviews']['independent']['functions'][0]

    def ten_points(self):
        self.function()['points'] = [
            {'id': 'P%d' % i, 'root': 'agree', 'buddy': 'agree',
             'reason': 'SYNTHETIC current key judgment, not real creative acceptance'}
            for i in range(10)]
        return self.function()['points']

    def result(self):
        self.f.save()
        return w.check(self.f.pp, 'delivery')

    def codes(self):
        return {row['code'] for row in self.result()['errors']}

    def test_one_unresolved_key_disagreement_cannot_be_averaged_away(self):
        for side in ('root', 'buddy'):
            self.ten_points()[-1][side] = 'disagree'
            self.assertIn('INDEPENDENT_CONSENSUS_NOT_REACHED', self.codes())

    def test_one_pending_key_judgment_cannot_be_averaged_away(self):
        for side in ('root', 'buddy'):
            self.ten_points()[-1][side] = 'pending'
            self.assertIn('INDEPENDENT_CONSENSUS_NOT_REACHED', self.codes())

    def test_one_key_judgment_without_reason_cannot_be_averaged_away(self):
        self.ten_points()[-1]['reason'] = ''
        self.assertIn('INDEPENDENT_CONSENSUS_NOT_REACHED', self.codes())

    def test_nonblocking_preference_in_discussion_preserves_valid_key_agreement(self):
        self.ten_points()
        discussion = self.root / 'SYNTHETIC-preference-discussion.txt'
        discussion.write_text('SYNTHETIC: two acceptable wording preferences differ; '
                              'all frozen key judgments and stage criteria are satisfied.',
                              encoding='utf-8')
        self.function()['discussion'] = w.ref(discussion, self.f.pp.parent)
        self.assertEqual(self.result()['errors'], [])

    def test_all_agreement_does_not_override_a_blocking_issue(self):
        self.ten_points()
        self.function()['blocking_issues'] = ['SYNTHETIC unresolved boundary contact']
        self.assertIn('INDEPENDENT_CONSENSUS_NOT_REACHED', self.codes())

    def test_all_agreement_does_not_override_stage_quality_failure(self):
        self.ten_points()
        path = w.resolve(self.f.b['reviews']['continuity']['evidence'], self.f.pp.parent)
        ledger = w.load(path)
        ledger['quality']['segments'][0]['checks']['action'] = 'fail'
        w.write(path, ledger)
        self.f.b['reviews']['continuity']['evidence'] = w.ref(path, self.f.pp.parent)
        self.assertIn('QUALITY_SEGMENT_UNRESOLVED', self.codes())

    def test_missing_independent_evidence_still_blocks(self):
        self.ten_points()
        self.function()['root_initial'] = {'path': 'missing-initial.txt', 'sha256': '0' * 64}
        self.assertIn('FILE_MISSING', self.codes())

    def test_stale_independent_subject_still_blocks(self):
        self.ten_points()
        self.f.b['reviews']['independent']['subject_sha256'] = '0' * 64
        self.assertIn('INDEPENDENT_REVIEW_MISSING_OR_STALE', self.codes())

    def test_distinct_reviewers_and_nonempty_key_points_remain_required(self):
        self.function()['reviewers'] = ['SYNTHETIC author', 'SYNTHETIC author']
        self.assertIn('INDEPENDENT_POINTS_OR_REVIEWERS_INVALID', self.codes())
        self.function()['reviewers'] = ['SYNTHETIC author', 'SYNTHETIC reviewer']
        self.function()['points'] = []
        self.assertIn('INDEPENDENT_POINTS_OR_REVIEWERS_INVALID', self.codes())

if __name__=='__main__': unittest.main(verbosity=2)
