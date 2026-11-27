"""Synthetic image geometry tests; no generation, platform call or visual approval."""
import copy
from pathlib import Path
import struct
import tempfile
import unittest
import zlib

from tests.test_asset_intake import Fixture
import asset_plan
import asset_flow
from asset_release import validate_delivered_images
from media_check import check_reference_aspect, target_spec, validate_image


def png(path, width, height):
    def chunk(kind, data):
        return (struct.pack('!I', len(data)) + kind + data
                + struct.pack('!I', zlib.crc32(kind + data) & 0xffffffff))
    pixels = (b'\0' + b'\x20\x40\x60' * width) * height
    path.write_bytes(b'\x89PNG\r\n\x1a\n'
                     + chunk(b'IHDR', struct.pack('!2I5B', width, height, 8, 2, 0, 0, 0))
                     + chunk(b'IDAT', zlib.compress(pixels)) + chunk(b'IEND', b''))
    return path


class ReferenceGeometryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='reference-geometry-')
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_inclusive_limits_on_declared_and_actual_geometry(self):
        for width, height, allowed in ((40, 100, True), (250, 100, True), (16, 9, True),
                                       (39, 100, False), (251, 100, False)):
            with self.subTest(size=(width, height)):
                path = png(self.root / 'sample.png', width, height)
                plan = {'target_spec': {'width': width, 'height': height}}
                if allowed:
                    check_reference_aspect(width, height)
                    spec = target_spec(plan, require_geometry=True)
                    self.assertEqual(validate_image(path, spec, reference_asset=True)['width'], width)
                else:
                    with self.assertRaisesRegex(ValueError, 'ASSET_REFERENCE_ASPECT_RATIO'):
                        target_spec(plan, require_geometry=True)
                    with self.assertRaisesRegex(ValueError, 'ASSET_REFERENCE_ASPECT_RATIO'):
                        validate_image(path, {}, reference_asset=True)

    def test_wide_research_image_is_readable_but_not_a_platform_reference(self):
        path = png(self.root / 'wide.png', 2172, 724)
        self.assertEqual(validate_image(path, {})['width'], 2172)
        with self.assertRaisesRegex(ValueError, 'ASSET_REFERENCE_ASPECT_RATIO'):
            validate_image(path, {}, reference_asset=True)

    def test_explicit_sixteen_by_nine_is_separate_from_platform_range(self):
        path = png(self.root / 'two-to-one.png', 200, 100)
        validate_image(path, {}, reference_asset=True)
        with self.assertRaisesRegex(ValueError, 'Actual aspect ratio differs'):
            validate_image(path, target_spec({'target_specification': '16:9'}), reference_asset=True)
        for text in ('3:1', '2172x724'):
            with self.subTest(text=text), self.assertRaisesRegex(ValueError, 'ASSET_REFERENCE_ASPECT_RATIO'):
                target_spec({'target_specification': text})

    def test_near_scene_ratio_uses_raw_media_only_when_the_plan_opts_in(self):
        path = png(self.root / 'original.png', 1672, 941)
        req = {'id': 'SCENE', 'kind': 'scene', 'resource_ids': ['PHOTO'],
               'plan': {'target_specification': '接近16:9; PNG', 'target_spec': {'aspect_ratio': [16, 9]}}}
        item = {'id': 'PHOTO', 'kind': 'scene', 'file': {'path': str(path)}}
        resources = {'requirements': [req], 'items': [item]}
        def delivered():
            return validate_delivered_images(resources, self.root / 'resources.json', {'SCENE'})
        errors, report = delivered()
        self.assertEqual(errors, [])
        self.assertEqual((report[0]['width'], report[0]['height']), (1672, 941))
        for width, height, accepted in ((1584, 900, True), (1583, 900, False), (1536, 1024, False)):
            with self.subTest(w=width, h=height):
                png(path, width, height)
                self.assertEqual(not delivered()[0], accepted)
        png(path, 1672, 941)
        item['target_spec'] = {'width': 1672, 'height': 941}
        self.assertEqual(delivered()[0], [])
        errors, report = validate_delivered_images(resources, self.root / 'resources.json', set(), {'PHOTO'})
        self.assertEqual(errors, [])
        self.assertTrue(report[0]['input_only'])
        item.pop('target_spec')
        req['kind'] = 'prop'
        self.assertTrue(delivered()[0])
        req['kind'] = 'scene'
        req['plan']['target_spec'].update(width=1536, height=864)
        self.assertTrue(delivered()[0])
        req['plan']['target_spec'] = {'aspect_ratio': [16, 9]}
        req['plan']['target_specification'] = '16:9'
        item['target_spec'] = {'_near_scene_16_9': True}
        self.assertTrue(delivered()[0])
        png(path, 2172, 724)
        req['plan']['target_specification'] = '接近16:9'
        self.assertIn('ASSET_REFERENCE_ASPECT_RATIO', delivered()[0][0]['message'])

    def test_pregenerate_rejects_missing_or_out_of_range_target(self):
        fixture = Fixture(self.root / 'plan', kind='animal')
        for text in ('PNG; horizontal four-view row', '3:1 PNG'):
            fixture.r['requirements'][0]['plan']['target_specification'] = text
            fixture.seal()
            report = asset_plan.check(fixture.pp, 'pre_generate', ['REQ1'])
            self.assertIn('ASSET_PLAN_CONTRACT', {row['code'] for row in report['errors']})
        fixture.r['requirements'][0]['plan']['target_specification'] = '16:9 PNG'
        fixture.seal()
        self.assertEqual(asset_plan.check(fixture.pp, 'pre_generate', ['REQ1'])['errors'], [])

    def test_trial_production_and_delivery_reject_legacy_output_without_ratio(self):
        fixture = Fixture(self.root / 'delivery', kind='animal')
        fixture.media()
        fixture.r['requirements'][0]['plan']['target_specification'] = 'PNG; horizontal four-view row'
        png(fixture.root / 'fixture1.png', 2172, 724)
        item = fixture.r['items'][0]
        item['file'] = fixture.ref('fixture1.png')
        for review in item['reviews'].values():
            review['subject_sha256'] = item['file']['sha256']
        fixture.save()
        for mode in ('trial', 'production'):
            with self.subTest(mode=mode):
                report = asset_flow.check_assets(fixture.pp, mode=mode)
                self.assertIn('ASSET_MEDIA_TECHNICAL', {row['code'] for row in report['errors']})
        report = asset_plan.check(fixture.pp, 'deliver')
        self.assertIn('ASSET_MEDIA_TECHNICAL', {row['code'] for row in report['errors']})

    def test_edit_only_base_is_not_mistaken_for_a_downstream_reference(self):
        fixture = Fixture(self.root / 'edit', kind='animal')
        fixture.media()
        png(fixture.root / 'base.png', 2172, 724)
        base = copy.deepcopy(fixture.r['items'][0])
        base.update(id='BASE', file=fixture.ref('base.png'),
                    target_spec={'width': 2172, 'height': 724})
        fixture.r['items'].append(base)
        used = {'MEDIA1', 'BASE'}
        errors, _ = validate_delivered_images(fixture.r, fixture.rp, {'REQ1'}, used,
                                               reference_ids={'MEDIA1'})
        self.assertEqual(errors, [])
        errors, _ = validate_delivered_images(fixture.r, fixture.rp, {'REQ1'}, used,
                                               reference_ids=used)
        self.assertEqual([row['location'] for row in errors], ['BASE'])
        fixture.r['requirements'][0]['plan']['inputs'] = [
            {'resource_id': 'BASE', 'purpose': 'SYNTHETIC edit base, not a delivery output'}]
        fixture.b['tasks'][0]['resource_ids'].append('BASE')
        fixture.save()
        report = asset_flow.check_assets(fixture.pp, mode='production', task_id='TASK1')
        self.assertFalse([row for row in report['errors']
                          if row['code'] == 'ASSET_MEDIA_TECHNICAL'], report['errors'])
        fixture.r['requirements'][0]['resource_ids'].append('BASE')
        fixture.save()
        report = asset_flow.check_assets(fixture.pp, mode='production', task_id='TASK1')
        self.assertIn('BASE', [row['location'] for row in report['errors']
                               if row['code'] == 'ASSET_MEDIA_TECHNICAL'])


if __name__ == '__main__':
    unittest.main()
