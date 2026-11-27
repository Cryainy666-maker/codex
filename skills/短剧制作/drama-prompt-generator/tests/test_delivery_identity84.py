"""Delivery identity/primary-task controls; synthetic text, never audio or listening proof."""
import copy
import json
import re
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import unquote

import test_fixed_export167 as support
from test_voice_video import current_design, sample
from test_legacy_voice_readback import legacy_design
import fixed_export as fx
import workflow_contract as contract


class DeliveryIdentity84(unittest.TestCase):
    setUp = support.FixedExport167.setUp
    tearDown = support.FixedExport167.tearDown
    digest = staticmethod(support.FixedExport167.digest)
    render = staticmethod(support.FixedExport167.render)

    def prepare(self):
        project, names, route, resources, _ = sample()
        self.project.update(project)
        self.project['project_id'] = 'current-drama-only'
        self.person_names = names
        self.names.write_text(json.dumps(names), encoding='utf-8')
        self.route = route
        route['design'] = current_design(route['design'])
        route['design']['video'].pop('visual_description')
        route['design']['video']['visual_resource_id'] = 'actor'
        resources['items'] = [dict(id='actor', entity_id='a', kind='character', code='Image707',
                                   selection='adopted', file={'path': self.image.name})]
        self.resources.clear(); self.resources.update(resources)
        for seg in self.batch['segments']:
            seg['shots'][0]['speech'] = [{'voice_id': 'v'}]
            seg['rows'] = [dict(code='Image707', kind='character', resource_id='actor', entity_id='a',
                               file={'path': self.image.name}, reference_role='visible'),
                           dict(code='Audio1001', kind='audio', resource_id=None, entity_id='a', file=None)]
        self.api.voice_prompt = contract.voice_prompt
        self.batch['appearances'] = {'coverage': 'full_adopted_script', 'entities': [
            {'entity_id': 'a', 'segments': [s['id'] for s in self.batch['segments']]}]}
        return route

    def body(self):
        return fx.compile_export(self.api, self.pp)['00_提示词.html']['text']

    def parsed(self):
        parsed = fx._HTML(); parsed.feed(self.body()); return parsed

    def assert_current_vo(self, text):
        prefix = '旁白：（VO 画外旁白；画内人物与动物不说台词、不按本镜旁白或内心声对口型）'
        self.assertEqual([line for line in text.splitlines() if line.startswith('旁白：')], [
            prefix + 'voiceA（自然清楚）：“Hello, Tom & Ana.”',
            prefix + 'voiceA（自然清楚）：“Come here.”'])
        self.assertIn('出场角色：Maya Hart=Image707', text)
        self.assertEqual(text.count('对白：无'), 2)

    def add_second(self):
        other = copy.deepcopy(self.route)
        other.update(id='v2', entity_id='b', code='Audio1002')
        other['design']['video'].pop('visual_resource_id')
        other['design']['video']['visual_description'] = '成年男性，深色衬衫'
        for shot in other['design']['video']['variants'][0]['shots']:
            shot['photography']['subject_ids'] = ['b']
        self.person_names['b'] = {'name': 'Leo', 'name_en': 'Leo Stone'}
        self.names.write_text(json.dumps(self.person_names), encoding='utf-8')
        self.resources['voice_routes'].append(other)
        for seg in self.batch['segments']:
            seg['shots'][0]['speech'].append({'voice_id': 'v2'})
            seg['rows'].append(dict(code='Audio1002', kind='audio', resource_id=None, entity_id='b', file=None))
        self.batch['appearances']['entities'].append({'entity_id': 'b', 'segments': [s['id'] for s in self.batch['segments']]})
        return other

    def test_two_people_without_files_have_explicit_audio_identity_and_local_alias(self):
        self.prepare(); self.add_second()
        body = self.body(); parsed = fx._HTML(); parsed.feed(body)
        self.assertIn('Audio1001 = Maya Hart', body)
        self.assertIn('Audio1002 = Leo Stone', body)
        copies = [parsed.pre[i] for i in parsed.copy_ids if i.startswith('voice-')]
        self.assertEqual(len(copies), 2)
        for text, code, name in zip(copies, ('Audio1001', 'Audio1002'), ('Maya Hart', 'Leo Stone')):
            self.assertTrue(text.startswith('本次生成目标：'+code+' = '+name))
            self.assertIn(name+' voiceA', text)
            self.assertNotIn(('Audio1002' if code == 'Audio1001' else 'Audio1001'), text)
        self.assertNotIn('Audio1001', body.split('<section id="missing-images"', 1)[1])

    def test_registered_audio_is_named_without_resolving_or_reading_audio(self):
        self.prepare()
        ref = {'path': 'DO_NOT_TOUCH/audio.wav', 'sha256': '0'*64}
        self.route.update(resource_id='audio', state='available')
        self.resources['items'].append(dict(id='audio', entity_id='a', kind='audio', code='Audio1001', file=ref))
        for seg in self.batch['segments']:
            seg['rows'][1].update(resource_id='audio', file=ref)
        resolve = self.api.resolve
        def no_audio(ref, root):
            if 'DO_NOT_TOUCH' in ref.get('path', ''): raise AssertionError('Audio reference was inspected')
            return resolve(ref, root)
        self.api.resolve = no_audio
        with patch.object(Path, 'glob', side_effect=AssertionError('Directory scan')), \
             patch.object(Path, 'rglob', side_effect=AssertionError('Directory scan')):
            files = fx.compile_export(self.api, self.pp)
        self.assertIn('Audio1001 = Maya Hart', files['00_提示词.html']['text'])
        self.assertFalse(any('/音频/' in path for path in files))

    def test_explicitly_packaged_file_keeps_person_and_relative_filename(self):
        # Mapping formatting only: no Audio source or audio filesystem operation.
        row = dict(code='Audio1001', kind='audio', name='Maya Hart', state='present', file='第03集/音频/Audio1001_sample.wav')
        text = fx._mapping([row])
        self.assertIn('Audio1001 = Maya Hart；<a href="', text)
        self.assertIn('Audio1001_sample.wav</a>', text)
        self.assertNotIn('file://', text)

    def test_two_episodes_reference_same_resource_once_in_voice_section_with_relative_link(self):
        self.prepare()
        body = self.body(); section = body.split('<section id="voice-design">', 1)[1].split('</section>', 1)[0]
        self.assertEqual(section.count('Image707 = '), 1)
        link = re.search(r'href="([^"]+)"', section).group(1)
        self.assertTrue(link.startswith('%E7%AC%AC03%E9%9B%86/'))
        self.assertNotIn(':', link)
        files = fx.compile_export(self.api, self.pp)
        self.assertTrue(any(path.startswith('第12集/图片/') for path in files))
        media = {path for path, item in files.items() if item['kind'] == 'media'}
        self.assertEqual(len(media), 2, 'Both drama episodes actually require their own image copy')
        parsed = fx._HTML(); parsed.feed(body)
        self.assertTrue(media <= {unquote(link) for link in parsed.links})

    def test_second_episode_voice_only_does_not_receive_an_unlinked_character_copy(self):
        self.prepare()
        self.batch['segments'][-1]['rows'] = self.batch['segments'][-1]['rows'][1:]
        self.batch['story_units'] = [dict(id='second-vo', episode='12', production_language='en',
            type='vo', speaker='a', text='Listen.', text_zh='听我说。')]
        self.batch['segments'][-1]['shots'][0]['speech'] = [dict(unit_id='second-vo', voice_id='v',
            start=0, end=7, window_start=0, window_end=1, performance='Quiet narration')]
        files = fx.compile_export(self.api, self.pp); body = files['00_提示词.html']['text']
        media = {path for path, item in files.items() if item['kind'] == 'media'}
        self.assertEqual(len(media), 1)
        self.assertFalse(any(path.startswith('第12集/图片/') for path in media))
        self.assertIn('Audio1001 = Maya Hart', body)
        parsed = fx._HTML(); parsed.feed(body)
        self.assertTrue(media <= {unquote(link) for link in parsed.links})

    def test_voice_reference_reuses_later_real_drama_image_without_early_extra_copy(self):
        self.prepare()
        for seg in self.batch['segments'][:-1]: seg['rows'] = seg['rows'][1:]
        files = fx.compile_export(self.api, self.pp); body = files['00_提示词.html']['text']
        media = {path for path, item in files.items() if item['kind'] == 'media'}
        self.assertEqual(len(media), 1)
        self.assertTrue(all(path.startswith('第12集/图片/') for path in media))
        voice = body.split('<section id="voice-design">', 1)[1].split('</section>', 1)[0]
        self.assertIn('%E7%AC%AC12%E9%9B%86/', voice)

    def test_sample_only_same_bytes_across_routes_keep_both_identity_links_and_one_file(self):
        self.prepare(); other = self.add_second()
        other['design']['video'].pop('visual_description')
        other['design']['video']['visual_resource_id'] = 'actor-b'
        self.resources['items'].append(dict(id='actor-b', entity_id='b', kind='character', code='Image708',
                                           file={'path': self.image.name}, selection='adopted'))
        for seg in self.batch['segments']: seg['rows'] = seg['rows'][1:]
        files = fx.compile_export(self.api, self.pp); body = files['00_提示词.html']['text']
        media = {path for path, item in files.items() if item['kind'] == 'media'}
        self.assertEqual(len(media), 1)
        voice = body.split('<section id="voice-design">', 1)[1].split('</section>', 1)[0]
        self.assertIn('Maya Hart · 音色视频参考图', voice); self.assertIn('Leo Stone · 音色视频参考图', voice)
        self.assertIn('Image707 = <a href=', voice); self.assertIn('Image708 = <a href=', voice)
        links = re.findall(r'href="([^"]+)"', voice)
        self.assertEqual(len(links), 2)
        self.assertEqual({unquote(link) for link in links}, media)

    def test_distinct_same_person_resource_identities_remain_distinct(self):
        self.prepare()
        self.resources['items'].append(dict(id='other-look', entity_id='a', kind='character', code='Image708', name='本人另一服态', file=None))
        alternate = copy.deepcopy(self.route)
        alternate.update(id='a-vo', code='Audio1008', modes=['vo'])
        alternate['design']['video']['visual_resource_id'] = 'other-look'
        alternate['design']['video']['variants'][0]['mode'] = 'vo'
        self.resources['voice_routes'].append(alternate)
        self.batch['segments'][0]['shots'][0]['speech'].append({'voice_id': 'a-vo'})
        body = self.body(); section = body.split('<section id="voice-design">', 1)[1].split('</section>', 1)[0]
        self.assertEqual(section.count('Image707 = '), 1)
        self.assertEqual(section.count('Image708 = '), 1)
        self.assertIn('Image708 = Image708_本人另一服态.png（待补）', body.split('<section id="missing-images"', 1)[1])

    def test_variants_preserved_as_optional_material_with_one_primary_button(self):
        self.prepare()
        variants = self.route['design']['video']['variants']
        variants.append(copy.deepcopy(variants[0])); variants[1]['mode'] = 'vo'
        before = copy.deepcopy(self.resources)
        parsed = self.parsed()
        self.assertEqual([i for i in parsed.copy_ids if i.startswith('voice-')], ['voice-0'])
        self.assertIn('现场对白', parsed.pre['voice-0'])
        self.assert_current_vo(parsed.pre['voice-option-0-0'])
        self.assertNotIn('voice-option-0-0', parsed.copy_ids)
        self.assertIn('<details><summary>可选声型（', self.body())
        self.assertEqual(self.resources, before)

    def test_primary_keeps_first_registered_vo_instead_of_inventing_dialogue(self):
        self.prepare(); self.route['design']['video']['variants'][0]['mode'] = 'vo'
        text = self.parsed().pre['voice-0']
        self.assertIn('Audio1001 = Maya Hart', text)
        self.assert_current_vo(text)
        self.assertIn('对白：无', text)
        self.assertNotIn('现场对白', text)

    def test_two_used_routes_for_same_person_are_one_task_and_keep_optional_source(self):
        self.prepare()
        other = copy.deepcopy(self.route); other.update(id='same-person-vo', code='Audio1008')
        other['design']['video']['variants'][0]['mode'] = 'vo'
        self.resources['voice_routes'].append(other)
        for seg in self.batch['segments']:
            seg['shots'][0]['speech'].append({'voice_id': other['id']})
            seg['rows'].append(dict(code='Audio1008', kind='audio', entity_id='a', resource_id=None, file=None))
        before = copy.deepcopy(self.resources); parsed = self.parsed()
        self.assertEqual([i for i in parsed.copy_ids if i.startswith('voice-')], ['voice-0'])
        self.assertTrue(parsed.pre['voice-0'].startswith('本次生成目标：Audio1001、Audio1008 = Maya Hart'))
        self.assert_current_vo(parsed.pre['voice-option-0-0'])
        self.assertEqual(self.resources, before)

    def test_archived_sample_does_not_offer_primary_or_optional_copy(self):
        self.prepare()
        self.route['design'] = legacy_design(self.route['description'])
        body = self.body()
        self.assertIn('样片制作方案已封存', body)
        self.assertNotIn('No fue fácil.', body)
        self.assertFalse(any(i.startswith('voice-') for i in self.parsed().copy_ids))

    def test_single_segment_description_has_no_sample_task_or_file_mapping(self):
        self.prepare(); other = self.add_second()
        other.update(state='described', code=None, resource_id=None, design={'mode': 'description_only'})
        other['description'] = '短促、清楚的成年男声'
        self.batch['appearances']['entities'][1]['segments'] = ['EP03_A']
        for seg in self.batch['segments'][1:]:
            seg['shots'][0]['speech'] = seg['shots'][0]['speech'][:1]
            seg['rows'] = seg['rows'][:2]
        self.batch['segments'][0]['rows'][2]['code'] = 'voiceA'
        self.batch['segments'][0]['rows'].append(dict(code='imageA', kind='character', resource_id=None, entity_id='b', file=None))
        self.resources['pending_images'] = [dict(id='single', entity_id='b', kind='character', code='Image799', file=None)]
        rendered = self.api.render_segment
        self.api.render_segment = lambda p, r, b, s: rendered(p, r, b, s) + ('出场角色：Leo=imageA\n声音：Leo voiceA；短促清楚。\n' if s['id'] == 'EP03_A' else '')
        self.api.single_segment = lambda entity, batch, names: contract.single_segment(entity, batch, names)
        body = self.body(); parsed = fx._HTML(); parsed.feed(body)
        self.assertIn('Leo Stone · 声音描述', body); self.assertIn(other['description'], body)
        self.assertIn('imageA = 文字描述（无独立文件）', body); self.assertIn('voiceA = 文字描述（无独立文件）', body)
        file_list = body.split('<h3>本集资产对应</h3>', 1)[1].split('<nav>', 1)[0]
        self.assertNotIn('imageA = ', file_list); self.assertNotIn('voiceA = ', file_list)
        self.assertNotIn('Image799', body.split('<section id="missing-images"', 1)[1])
        self.assertIn('出场角色：Leo=imageA\n声音：Leo voiceA', parsed.pre['prompt-EP03_A'])
        self.assertEqual([i for i in parsed.copy_ids if i.startswith('voice-')], ['voice-0'])

    def test_repeated_small_role_keeps_audio_sample_and_pending_image(self):
        self.prepare(); other = self.add_second()
        self.person_names['b']['role'] = 'minor'
        self.names.write_text(json.dumps(self.person_names), encoding='utf-8')
        self.resources['pending_images'] = [dict(id='minor-image', entity_id='b', code='Image799', kind='character', name='小角色本人形象', file=None, basis='确实反复出场')]
        other['design']['video'].pop('visual_description'); other['design']['video']['visual_resource_id'] = 'minor-image'
        body = self.body(); parsed = fx._HTML(); parsed.feed(body)
        self.assertIn('Audio1002 = Leo Stone', parsed.pre['voice-1'])
        self.assertIn('Image799 = Image799_小角色本人形象.png（待补）', body.split('<section id="missing-images"', 1)[1])

    def test_earlier_description_route_cannot_hide_same_persons_used_video(self):
        self.prepare()
        description = copy.deepcopy(self.route)
        description.update(id='described-first', state='described', code=None,
                           design={'mode': 'description_only'}, description='同一个人的旧文字音色')
        self.resources['voice_routes'].insert(0, description)
        self.batch['segments'][0]['shots'][0]['speech'].insert(0, {'voice_id': description['id']})
        parsed = self.parsed()
        self.assertEqual([i for i in parsed.copy_ids if i.startswith('voice-')], ['voice-0'])
        self.assertTrue(parsed.pre['voice-0'].startswith('本次生成目标：Audio1001 = Maya Hart'))
        self.assertIn('分镜01', parsed.pre['voice-0'])

    def test_real_used_one_segment_image_keeps_actual_use_restriction(self):
        self.prepare()
        self.batch['appearances']['entities'][0]['segments'] = ['EP03_A']
        for seg in self.batch['segments'][1:]:
            seg['rows'] = []
            seg['shots'][0]['speech'] = []
        self.resources['items'][0]['current_use_limit'] = '只能呈现历史照片，当前衣态需核'
        footer = self.body().split('<section id="missing-images"', 1)[1]
        self.assertIn('Image707 = 已有图片，须核适用范围', footer)
        self.assertIn('只能呈现历史照片，当前衣态需核', footer)

    def test_current_missing_image_full_source_pending_and_historical_limit_stay_distinct(self):
        self.prepare()
        self.resources['pending_images'] = [dict(id='future', entity_id='future', kind='prop', code='Prop900', name='后场物件', file=None, basis='全源已登记、尚未排镜需求')]
        self.resources['items'][0]['current_use_limit'] = '只可用作历史照片'
        self.resources['items'].append(dict(id='unused-placeholder', kind='scene', code='Scene902', file=None,
                                            basis='构造器占位，不是图片需求'))
        self.resources['items'].append(dict(id='missing-scene', kind='scene', code='Scene901', name='本集场景', file=None))
        for seg in self.batch['segments']:
            seg['rows'].append(dict(code='Scene901', kind='scene', resource_id='missing-scene', file=None))
            seg['rows'].append(dict(code='Image999', kind='character', resource_id='history', file=None, reference_role='handoff'))
        self.batch['segments'][1]['continuation'].update(use=True, status='planned', **{'from': 'EP03_A'})
        body = self.body(); head, footer = body.split('<section id="missing-images"', 1)
        self.assertIn('Scene901 = Scene901_本集场景.png（待补）', footer)
        self.assertIn('Prop900 = Prop900_后场物件.png（待补）', footer)
        self.assertIn('全源已登记需求；本批尚未引用', footer)
        self.assertIn('Image707 = 已有图片，须核适用范围', footer)
        self.assertIn('只可用作历史照片', footer)
        for excluded in ('Image999', '尾帧依赖', 'Audio1001', 'Scene902'):
            self.assertNotIn(excluded, footer)
        self.assertNotIn('待补（无文件）', head)

    def test_no_cross_drama_name_or_audio_cache_and_no_guessed_language_repair(self):
        self.prepare()
        first = self.parsed().pre['voice-0']
        self.assertIn('English spoken text; Chinese comparison', first)
        self.person_names['a'] = {'name': 'New Actor', 'name_en': 'New Actor'}
        self.names.write_text(json.dumps(self.person_names), encoding='utf-8')
        self.route['code'] = 'Audio9007'
        for seg in self.batch['segments']: seg['rows'][1]['code'] = 'Audio9007'
        self.project['project_id'] = 'different-drama'
        text = self.parsed().pre['voice-0']
        self.assertIn('Audio9007 = New Actor', text)
        self.assertNotIn('Maya', text); self.assertNotIn('Audio1001', text)
        self.assertIn('English spoken text; Chinese comparison', text)

    def test_pending_resolution_groups_do_not_turn_undecided_options_into_generation_gaps(self):
        self.prepare()
        self.resources['pending_images'] = [
            dict(id='gap', entity_id='gap', kind='prop', code='Prop9001', name='已确认物件差异',
                 file=None, resolution_status='confirmed_gap', basis='已核源物态'),
            dict(id='text', entity_id='text', kind='prop', code='Prop9002', name='文字呈现方案',
                 file=None, resolution_status='text_option_pending', basis='旧依据曾写待补；现文字方案待决'),
            dict(id='candidate', entity_id='candidate', kind='prop', code='Prop9003', name='已有候选适配',
                 file=None, resolution_status='candidate_fit_pending', basis='现有候选职责须确认'),
            dict(id='old', entity_id='old', kind='prop', code='Prop9004', name='旧登记需求', file=None)]
        for seg in self.batch['segments']:
            for item in self.resources['pending_images']:
                seg['rows'].append(dict(code=item['code'], kind=item['kind'], resource_id=item['id'], file=None))
        before = copy.deepcopy(self.resources)
        body = self.body(); head, footer = body.split('<section id="missing-images"', 1)
        self.assertIn('<h3>已确认图片缺口（1项）</h3>', footer)
        self.assertIn('<h3>文字方案待决（1项）</h3>', footer)
        self.assertIn('<h3>现有候选适配待核（1项）</h3>', footer)
        self.assertIn('Prop9001 = Prop9001_已确认物件差异.png（待补）；待补（无文件）', footer)
        self.assertIn('文字方案待决（本码无已绑定文件）', footer)
        self.assertIn('Prop9002 = Prop9002_文字呈现方案.png（方案待决）', footer)
        self.assertIn('Prop9003 = Prop9003_已有候选适配.png（候选适配待核）；现有候选适配待核（本码无已绑定文件）', footer)
        self.assertIn('Prop9004 = Prop9004_旧登记需求.png（待补）；待补（无文件）', footer)
        self.assertNotIn('Prop9002_文字呈现方案.png（待补）', footer)
        self.assertIn('Prop9002 = Prop9002_文字呈现方案.png（方案待决）', head)
        self.assertNotIn('Prop9002 = 待补', footer); self.assertNotIn('Prop9003 = 待补', footer)
        self.assertIn('旧依据曾写待补；现文字方案待决', footer)
        self.assertNotIn('待补（无文件）', head)
        parsed = fx._HTML(); parsed.feed(body)
        for seg in self.batch['segments']:
            self.assertEqual(parsed.pre['prompt-'+seg['id']], self.api.render_segment(
                self.project, self.resources, self.batch, seg))
        self.assertEqual(self.resources, before)

    def test_absent_unknown_or_malformed_optional_resolution_keeps_previous_footer_bytes(self):
        self.prepare()
        pending = dict(id='old', entity_id='old', kind='prop', code='Prop9004', name='原登记需求', file=None)
        self.resources['pending_images'] = [pending]
        previous = self.body()
        for unknown in ('future-status', '', None, [], {}):
            with self.subTest(resolution_status=unknown):
                pending['resolution_status'] = unknown
                self.assertEqual(self.body(), previous)


if __name__ == '__main__': unittest.main()
