"""Independently reproduced route false-pass and cut-word false positives."""
import copy
import sys
import tempfile
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import fixed_export
import test_blind_content_contract as content_support
from test_workflow import Fixture, w


class MixedRouteReadiness(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='SYNTHETIC-independent-route-')
        self.f = Fixture(Path(self.tmp.name) / 'fixture')
        self.f.p['_path'] = str(self.f.pp)
        self.segment = self.f.b['segments'][1]
        self.available = next(r for r in self.f.r['voice_routes'] if r['entity_id'] == 'ines')

    def tearDown(self):
        self.tmp.cleanup()

    def rows(self):
        # These controls explicitly package a registered synthetic file; default text references are separate tests.
        return fixed_export._rows(w, self.f.pp, self.f.rp, self.f.p, self.f.r, self.f.b, self.segment,
                                  package_registered_audio=True)

    def pending_record(self, rows):
        return fixed_export._record(w, self.f.p, self.f.r, self.f.b, self.segment, rows)['generation_pending']

    def add_pending_used_route(self):
        pending = copy.deepcopy(self.available)
        pending.update(id='pending_same_actor', state='pending', resource_id=None)
        self.f.r['voice_routes'].append(pending)
        first = self.segment['shots'][0]['speech'][0]
        end, split = first['end'], first['end'] // 2
        first['end'] = split
        self.segment['shots'][1]['speech'] = [dict(first, start=split, end=end, voice_id=pending['id'])]
        return pending

    def test_one_available_route_has_truthful_present_and_ready_audio(self):
        rows = self.rows()
        audio = [r for r in rows if r['kind'] == 'audio']
        self.assertEqual(len(audio), 1)
        self.assertEqual(audio[0]['state'], 'present')
        self.assertFalse(audio[0]['generation_ready'])
        self.assertTrue(self.pending_record(rows), 'Text export never certifies audio media readiness')

    def test_mixed_used_available_pending_routes_do_not_wash_pending(self):
        pending = self.add_pending_used_route()
        rows = self.rows()
        audio = [r for r in rows if r['kind'] == 'audio']
        self.assertEqual(len(audio), 1, 'One actual resource must not duplicate merely through two route lookups')
        self.assertEqual(audio[0]['state'], 'present', 'Pending route does not make the actual file nonexistent')
        self.assertFalse(audio[0]['generation_ready'])
        self.assertTrue(self.pending_record(rows))
        self.assertEqual(pending['state'], 'pending')
        self.assertIsNone(pending['resource_id'])

    def test_only_pending_route_does_not_implicitly_select_existing_file(self):
        pending = self.add_pending_used_route()
        self.segment['shots'][0]['speech'][0]['voice_id'] = pending['id']
        audio = [r for r in self.rows() if r['kind'] == 'audio']
        self.assertEqual(len(audio), 1)
        self.assertEqual(audio[0]['state'], 'reference')
        self.assertFalse(audio[0]['generation_ready'])
        self.assertIsNone(audio[0]['resource_id'])
        self.assertIsNone(audio[0]['file'])
        self.assertTrue(self.pending_record(self.rows()))

    def test_unused_pending_route_does_not_invalidate_available_used_route(self):
        pending = copy.deepcopy(self.available)
        pending.update(id='unused_pending_actor_route', state='pending', resource_id=None)
        self.f.r['voice_routes'].append(pending)
        rows = self.rows()
        self.assertFalse(next(r for r in rows if r['kind'] == 'audio')['generation_ready'])
        self.assertTrue(self.pending_record(rows))


class CutWordControls(unittest.TestCase):
    def setUp(self):
        self.content = content_support.BlindContentContract()
        self.content.setUp()

    def errors(self, picture):
        self.content.shot['picture'] = picture
        return {r['code'] for r in self.content.findings() if r['level'] == 'error'}

    def test_physical_cutting_is_not_a_hidden_camera_edit(self):
        picture = 'Image1001用刀把面包切到一半，刀刃停在面包中。'
        self.assertNotIn('PICTURE_CONTAINS_UNDECLARED_CUT', self.errors(picture))

    def test_complete_negative_camera_constraints_are_legal(self):
        for phrase in ('不切到', '不要再切到', '无需再切到', '没有切到', '禁止再切到'):
            with self.subTest(phrase=phrase):
                self.assertNotIn('PICTURE_CONTAINS_UNDECLARED_CUT',
                    self.errors('Image1001保持静坐，' + phrase + 'Image1002，目光仍停在门上。'))

    def test_actual_second_view_cut_remains_detected(self):
        for picture in ('Image1001把信平放桌上；切到Image1002面部。',
                        'Image1001抬眼，随后镜头切向Image1002的手。'):
            with self.subTest(picture=picture):
                self.assertIn('PICTURE_CONTAINS_UNDECLARED_CUT', self.errors(picture))

    def test_current_shot_opening_cut_is_legal(self):
        self.assertNotIn('PICTURE_CONTAINS_UNDECLARED_CUT',
            self.errors('切到Image1001的面部，目光停在门把手上。'))


if __name__ == '__main__':
    unittest.main()
