import copy
import unittest
import test_fixed_export167 as support
import test_asset_reconnect_r90 as reconnect
import fixed_export as export


class PendingNames(unittest.TestCase):
    setUp = support.FixedExport167.setUp
    tearDown = support.FixedExport167.tearDown
    digest = staticmethod(support.FixedExport167.digest)
    render = staticmethod(support.FixedExport167.render)

    def pending(self, code='Scene808', rid='s', name='客厅夜景', **extra):
        item = dict(id=rid, kind='scene', code=code, name=name, basis='夜间火后', usage=['第03集'], **extra)
        self.resources.setdefault('pending_images', []).append(item)
        self.batch['segments'][0]['rows'].append(dict(code=code, kind='scene', resource_id=rid, file=None))
        return item

    def body(self):
        return export.compile_export(self.api, self.pp)['00_提示词.html']['text']

    def test_design_name_shared_and_no_fake_files(self):
        self.pending()
        files = export.compile_export(self.api, self.pp)
        body = files['00_提示词.html']['text']
        head, footer = body.split('<section id="missing-images"', 1)
        self.assertEqual(head.count('Scene808 = Scene808_客厅夜景.png（待补）'), 2)
        self.assertIn('Scene808 = Scene808_客厅夜景.png（待补）', footer)
        self.assertIn('夜间火后', footer)
        self.assertFalse(any('Scene808_' in path for path in files))
        self.assertNotIn('href="第03集/图片/Scene808_', head)
        parsed = export._HTML(); parsed.feed(body)
        self.assertEqual(parsed.pre['prompt-EP03_A'], self.render(None, None, None, self.batch['segments'][0]))

    def test_two_states_and_candidate(self):
        self.pending(name='客厅夜景')
        self.pending('Scene809', 's2', '客厅日景', resolution_status='candidate_fit_pending')
        body = self.body()
        self.assertIn('Scene808_客厅夜景.png（待补）', body)
        self.assertIn('Scene809_客厅日景.png（候选适配待核）', body)
        self.assertNotIn('Scene809_客厅日景.png（待补）', body)

    def test_candidate_file_and_temporary_and_tail(self):
        self.resources['items'] = [dict(id='r', code='Image707', kind='character', entity_id='person', name='人物', selection='candidate')]
        seg = self.batch['segments'][0]
        seg['rows'].append(dict(code='imageA', kind='character', resource_id=None, file=None))
        self.batch['segments'][1]['continuation'].update(use=True, status='planned', **{'from': 'EP03_A'})
        body = self.body()
        head, footer = body.split('<section id="missing-images"', 1)
        self.assertIn('Image707_SYNTHETIC &amp; %.png</a>', head)
        self.assertIn('Image707 = 已有图片，采用或状态需确认', footer)
        self.assertNotIn('Image707 = 待补', footer)
        self.assertIn('imageA = 文字描述（无独立文件）', head)
        self.assertNotIn('尾帧依赖', footer)

    def test_registered_file_missing_then_restored_keeps_actual_filename(self):
        self.resources['items'] = [dict(id='r', code='Image707', kind='character', entity_id='person', name='人物描述', selection='candidate')]
        content = self.image.read_bytes()
        present = self.body()
        self.assertIn('Image707_SYNTHETIC &amp; %.png</a>', present)
        self.image.unlink()
        files = export.compile_export(self.api, self.pp)
        missing = files['00_提示词.html']['text']
        self.assertIn('Image707 = Image707_SYNTHETIC &amp; %.png（待补）', missing)
        self.assertNotIn('Image707_人物描述.png', missing)
        self.assertFalse(any('Image707_' in path for path in files))
        self.assertNotIn('href="第03集/图片/Image707_', missing)
        self.image.write_bytes(content)
        restored = self.body()
        self.assertIn('Image707_SYNTHETIC &amp; %.png</a>', restored)

    def test_reconnect_same_file_preserves_code_and_prompt(self):
        item = self.pending(proposed_filename='Scene808_客厅夜景.png')
        before = export.segment_record(self.api, self.pp, self.batch['segments'][0])
        actual = self.root / '用户提供的其他文件名.png'
        actual.write_bytes(b'real synthetic candidate bytes')
        self.resources['pending_images'].remove(item)
        item.update(file={'path': actual.name}, selection='candidate')
        self.resources.setdefault('items', []).append(item)
        self.batch['segments'][0]['rows'][-1]['file'] = item['file']
        after = export.segment_record(self.api, self.pp, self.batch['segments'][0])
        self.assertEqual(before['prompt'], after['prompt'])
        self.assertEqual(before['mapping'][-1]['code'], after['mapping'][-1]['code'])
        self.assertEqual(before['mapping'][-1]['design_name'], after['mapping'][-1]['file'].split('/')[-1])
        self.assertEqual(after['mapping'][-1]['file'].split('/')[-1], 'Scene808_客厅夜景.png')

    def test_one_person_two_states_distinct_names(self):
        for code, rid, label in [('Image810', 'normal', '人物日常服'), ('Image811', 'formal', '人物礼服')]:
            self.resources.setdefault('pending_images', []).append(dict(id=rid, code=code, kind='character',
                entity_id='person', state_id=rid, name=label, basis=label+'的情节需求'))
            self.batch['segments'][0]['rows'].append(dict(code=code, kind='character', resource_id=rid, file=None))
        body = self.body()
        head, footer = body.split('<section id="missing-images"', 1)
        for code, label in [('Image810', '人物日常服'), ('Image811', '人物礼服')]:
            expected = code+' = '+code+'_'+label+'.png（待补）'
            self.assertEqual(head.count(expected), 2)
            self.assertEqual(footer.count(expected), 1)

    def test_design_extension_must_match_actual_bytes_type(self):
        item = self.pending(proposed_filename='客厅.png')
        actual = self.root / '用户图.jpg'
        actual.write_bytes(b'SYNTHETIC')
        self.resources['pending_images'].remove(item)
        item.update(file={'path': actual.name}, selection='candidate')
        self.resources.setdefault('items', []).append(item)
        self.batch['segments'][0]['rows'][-1]['file'] = item['file']
        with self.assertRaisesRegex(ValueError, 'IMAGE_DESIGN_EXTENSION_MISMATCH'):
            self.body()

    def test_explicit_name_required_safe_and_project_local(self):
        item = self.pending(name='')
        with self.assertRaisesRegex(ValueError, 'IMAGE_DESIGN_NAME_REQUIRED'):
            self.body()
        item['proposed_filename'] = '../bad.png'
        with self.assertRaisesRegex(ValueError, 'Unsafe delivery name'):
            self.body()
        item['proposed_filename'] = '本剧门口.jpg'
        self.assertIn('Scene808_本剧门口.jpg（待补）', self.body())
        item['proposed_filename'] = '另一剧门口.jpg'
        body = self.body()
        self.assertIn('Scene808_另一剧门口.jpg（待补）', body)
        self.assertNotIn('Scene808_本剧门口.jpg', body)


class ActualAssetReconnect(unittest.TestCase):
    setUp = reconnect.AssetReconnect.setUp
    tearDown = reconnect.AssetReconnect.tearDown
    call = reconnect.AssetReconnect.call

    def test_add_asset_preserves_planned_filename(self):
        self.f.r['pending_images'][0]['proposed_filename'] = 'Image1700_原规划.png'
        self.f.save()
        self.call()
        self.f.read()
        item = next(x for x in self.f.r['items'] if x['id'] == 'planned-custom-id')
        self.assertEqual(item['proposed_filename'], 'Image1700_原规划.png')
        self.assertEqual(export._designed_image_name(item, item['code']), 'Image1700_原规划.png')
        self.assertEqual(item['file']['path'].split('\\')[-1].split('/')[-1], 'actual.png')

    def test_add_asset_freezes_name_only_and_repeat_is_idempotent(self):
        fixed = support.FixedExport167('runTest'); fixed.setUp()
        self.addCleanup(fixed.tearDown)
        fixed.resources['pending_images'] = copy.deepcopy(self.f.r['pending_images'])
        row = dict(code='Image1700', kind='character', resource_id='planned-custom-id', file=None)
        fixed.batch['segments'][0]['rows'].append(row)
        before_export = export.segment_record(fixed.api, fixed.pp, fixed.batch['segments'][0])
        self.call()
        self.f.read()
        item = next(x for x in self.f.r['items'] if x['id'] == 'planned-custom-id')
        self.assertEqual(item['proposed_filename'], 'Image1700_Original label.png')
        self.assertEqual((item['name'], item['code']), ('Original label', 'Image1700'))
        before = self.f.rp.read_bytes()
        self.call()
        self.assertEqual(before, self.f.rp.read_bytes())
        fixed.resources['pending_images'] = []
        fixed.resources['items'] = [dict(item, file={'path': str(self.file)})]
        row['file'] = {'path': str(self.file)}
        after_export = export.segment_record(fixed.api, fixed.pp, fixed.batch['segments'][0])
        self.assertEqual(before_export['prompt'], after_export['prompt'])
        self.assertEqual(before_export['mapping'][-1]['design_name'], after_export['mapping'][-1]['file'].split('/')[-1])
