"""Synthetic identity/presence controls, not auditory or actual image approval."""
import copy
import tempfile
import unittest
from pathlib import Path
from test_workflow import Fixture, w
import reference_text as rt
import workflow_contract as contract
import fixed_export


class LiteralReferences(unittest.TestCase):
    def resolve(self, text, aliases=None, compounds=()):
        aliases=aliases or {'Lucía': {'Image1013'}}
        def fail(code, value):raise ValueError(code+': '+value)
        return rt.resolve_parts(text, aliases, list(aliases), fail, compounds)

    def test_source_message_verbatim_and_real_actor_resolved(self):
        value='Lucía在手机上输入“Confirmo. Lucía Romero Ruiz”。'
        self.assertEqual(self.resolve(value),'Image1013在手机上输入“Confirmo. Lucía Romero Ruiz”。')
        self.assertEqual(self.resolve('Lucía看向手机。'),'Image1013看向手机。')

    def test_span_context_not_field_keyword_exemption(self):
        value='手机显示“Lucía”。随后拍“Lucía”的面部。'
        self.assertEqual(self.resolve(value),'手机显示“Lucía”。随后拍“Image1013”的面部。')

    def test_nested_literal_and_decomposed_accent_stay_exact(self):
        value='Lucía回复消息：“Dijo: «Lucía». Luci\u0301a”。'
        result=self.resolve(value)
        self.assertEqual(result,'Image1013回复消息：“Dijo: «Lucía». Luci\u0301a”。')
        self.assertEqual(self.resolve('Luci\u0301a看手机。'),'Image1013看手机。')

    def test_unclosed_or_unbounded_message_does_not_silently_rewrite(self):
        for value in ['Lucía输入“Lucía', 'Lucía回复消息：Confirmo. Lucía Romero Ruiz']:
            with self.subTest(value=value), self.assertRaisesRegex(ValueError,'VISUAL_LITERAL_BOUNDARY_REQUIRED'):
                self.resolve(value)

    def test_case_variant_and_longer_name_do_not_leak_or_overlap(self):
        self.assertEqual(self.resolve('Perro pequeño伏着。',{'Perro Pequeño':{'Image1111'}}),'Image1111伏着。')
        self.assertEqual(self.resolve('Ana María看向Ana。',{'Ana':{'Image1'},'Ana María':{'Image2'}}),'Image2看向Image1。')

    def test_ambiguous_state_requires_explicit_code(self):
        with self.assertRaisesRegex(ValueError,'VISUAL_NAME_AMBIGUOUS'):
            self.resolve('Lucía看手机。',{'Lucía':{'Image1','Image2'}})

    def test_chinese_prop_compound_is_not_partial_alias(self):
        self.assertEqual(self.resolve('结算台在旁；结算 = Prop3004。',{'结算':{'Prop3004'}},['结算']),
                         '结算台在旁；Prop3004。')

    def test_abbreviated_numeric_identity_suffix_is_not_a_second_identity(self):
        aliases={'港口孩子1':{'Image1032'},'港口孩子2':{'Image1033'},'访客':{'imageA'}}
        for value in ('港口孩子1/2各持一袋。','港口孩子1 / 12各持一袋。',
                      'Image1032/2各持一袋。','Image1032 ／ 12各持一袋。','imageA/2各持一袋。'):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError,'VISUAL_REFERENCE_SHORTHAND_REQUIRES_COMPLETE_IDENTITY'):
                self.resolve(value,aliases)

    def test_full_identity_pairs_and_registered_slash_alias_are_not_abbreviations(self):
        aliases={'港口孩子1':{'Image1032'},'港口孩子2':{'Image1033'}}
        for value in ('港口孩子1/港口孩子2各持一袋。','Image1032/Image1033各持一袋。'):
            self.assertEqual(self.resolve(value,aliases),'Image1032/Image1033各持一袋。')
        aliases.update({'港口孩子1/2':{'Image9000'},'完整Image1032/2':{'Image9001'}})
        self.assertEqual(self.resolve('港口孩子1/2站在门边。',aliases),'Image9000站在门边。')
        self.assertEqual(self.resolve('完整Image1032/2站在门边。',aliases),'Image9001站在门边。')

    def test_numeric_source_literals_addresses_and_unrelated_fractions_stay_exact(self):
        aliases={'港口孩子1':{'Image1032'}}
        value='港口孩子1看见纸上写着“港口孩子1/2，Image1032/2”；杯中剩1/2水。'
        self.assertEqual(self.resolve(value,aliases),value.replace('港口孩子1','Image1032',1))
        self.assertEqual(self.resolve('联系地址 Image1032/2@example.com。',aliases),
                         '联系地址 Image1032/2@example.com。')
        self.assertEqual(self.resolve('Image9999/2留在右边。',aliases),'Image9999/2留在右边。')


class PresenceRoutes(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix='SYNTHETIC-presence-')
        self.f=Fixture(Path(self.tmp.name)/'fixture')
    def tearDown(self):self.tmp.cleanup()

    def test_existing_pending_audio_has_filename_without_adoption(self):
        route=next(r for r in self.f.r['voice_routes'] if r['entity_id']=='ines')
        route.update(state='pending',resource_id=None)
        item=next(i for i in self.f.r['items'] if i['kind']=='audio')
        item.update(selection='candidate',duration_seconds=4.104)
        self.f.save();self.f.p['_path']=str(self.f.pp)
        segment=self.f.b['segments'][1]
        rows=w.segment_rows(self.f.p,self.f.r,self.f.b,segment)
        audio=next(r for r in rows if r['code']=='Audio1005')
        self.assertIsNone(audio['file'])
        self.assertIsNone(audio['resource_id'])
        actual=fixed_export._rows(w,self.f.pp,self.f.rp,self.f.p,self.f.r,self.f.b,segment)
        public=next(r for r in actual if r['code']=='Audio1005')
        self.assertEqual(public['state'],'reference')
        self.assertFalse(public['generation_ready'])
        self.assertEqual(route['state'],'pending')
        self.assertIsNone(route['resource_id'])

    def test_rejected_existing_audio_not_reported_nonexistent_or_selected(self):
        route=next(r for r in self.f.r['voice_routes'] if r['entity_id']=='ines')
        route.update(state='pending',resource_id=None)
        next(i for i in self.f.r['items'] if i['kind']=='audio')['selection']='rejected'
        self.f.save();self.f.p['_path']=str(self.f.pp)
        rows=fixed_export._rows(w,self.f.pp,self.f.rp,self.f.p,self.f.r,self.f.b,self.f.b['segments'][1])
        row=next(r for r in rows if r['code']=='Audio1005')
        self.assertEqual(row['state'],'reference')
        self.assertFalse(row['generation_ready'])
        self.assertIn('Audio1005 = Inés',fixed_export._mapping([row]))
        self.assertNotIn('待补',fixed_export._mapping([row]))


class RecurringDescription(unittest.TestCase):
    def check(self, count, formal=False):
        names={'guard':{'name':'Guardia','direct_description':'imageA 深色安保'}}
        resources={'items':[],'pending_images':[]}
        if formal:resources['pending_images']=[{'id':'p','kind':'character','entity_id':'guard','code':'Image9001','file':None}]
        batch={'story_units':[{'id':'source1','episode':'01'}],'segments':[
            {'id':'EP01_'+letter,'episode':'01','shots':[{'visible_ids':['guard'],'resource_ids':['p'] if formal else [],'speech':[]}]} for letter in 'AB'[:count]]}
        project={'project_id':'SYNTHETIC','workflow_contract_version':'1.6.7-a','target_episodes':['01']}
        batch['appearances']=contract.appearance_template(project,batch)
        batch['appearances'].update(status='reviewed',reviewer='SYNTHETIC',basis='test identity only',coverage='full_adopted_script')
        for row in batch['appearances']['entities']:row['basis']='SYNTHETIC continuous same escort identity'
        errors=[]
        contract.validate_appearances(project,resources,batch,names,'draft',lambda *a:errors.append(a[0]),lambda *a:None)
        return errors

    def test_same_escort_crosses_segments_cannot_hide_missing_image(self):
        self.assertIn('RECURRING_VISIBLE_PERSON_REQUIRES_IMAGE_OR_PENDING_BINDING',self.check(2))

    def test_single_segment_description_needs_no_file(self):
        self.assertEqual(self.check(1),[])

    def test_explicit_pending_binding_is_truthful_not_actual_file_pass(self):
        self.assertEqual(self.check(2,formal=True),[])


if __name__=='__main__':unittest.main()
