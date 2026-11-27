"""Synthetic native check regressions; no real media or human review claims."""
import copy
import tempfile
import unittest
from pathlib import Path
from test_workflow import Fixture, w


class UnusedVoiceScope(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='unused-voice-scope-')
        self.addCleanup(self.tmp.cleanup)
        self.f = Fixture(Path(self.tmp.name) / 'fixture')
        self.f.synthetic_auto_contracts = False
        f = self.f
        beats = []
        for i in range(17):
            identity = 'outside_%02d' % i
            f.names[identity] = {'name': 'Outside %02d' % i, 'voice': 'Synthetic clear voice'}
            f.r['voice_routes'].append(dict(id='voice_' + identity, entity_id=identity,
                state='unclassified', code=None, resource_id=None,
                modes=['dialogue'], description='Synthetic clear voice'))
            beats.append(dict(type='dialogue', speaker=identity, es='Alto.'))
        f.raw.append(dict(episode=2, scenes=[dict(id='OTHER', heading_es='INT. OTHER', beats=beats)]))
        self.reindex()

    def reindex(self):
        f = self.f
        w.write(f.script, f.raw)
        w.write(f.name_file, f.names)
        f.p['sources']['script'] = w.ref(f.script, f.pp.parent)
        f.p['sources']['names'] = w.ref(f.name_file, f.pp.parent)
        f.b['story_units'] = w.normalize_script(f.raw, f.names)

    def report(self):
        self.f.save()
        return w.check(self.f.pp, 'draft')

    def classifications(self):
        return {x['where'] for x in self.report()['errors']
                if x['code'] == 'VOICE_CLASSIFICATION_REQUIRED'}

    def test_17_non_target_source_speakers_do_not_block(self):
        self.assertEqual(self.classifications(), set())

    def test_target_source_speaker_blocks_without_shot(self):
        self.f.raw[0]['scenes'][0]['beats'].append(
            dict(type='dialogue', speaker='outside_00', es='Alto.'))
        self.reindex()
        self.assertEqual(self.classifications(), {'voice_outside_00'})

    def test_actual_route_blocks_even_with_wrong_source_owner(self):
        self.f.b['segments'][0]['shots'][0]['speech'][0]['voice_id'] = 'voice_outside_00'
        self.assertEqual(self.classifications(), {'voice_outside_00'})

    def test_expanded_target_requires_all_new_source_voices(self):
        self.f.p['target_episodes'].append('02')
        self.assertEqual(self.classifications(), {'voice_outside_%02d' % i for i in range(17)})

    def test_target_scope_is_not_cached_between_projects(self):
        self.assertEqual(self.classifications(), set())
        self.f.p['project_id'] = self.f.r['project_id'] = self.f.b['project_id'] = 'other-project'
        handoff = w.load(self.f.handoff)
        handoff['project_id'] = handoff['project']['project_id'] = handoff['resources']['project_id'] = 'other-project'
        w.write(self.f.handoff, handoff)
        self.f.p['sources']['assets'] = w.ref(self.f.handoff, self.f.pp.parent)
        self.f.p['target_episodes'] = ['02']
        self.assertEqual(len(self.classifications()), 17)

    def test_unknown_scope_does_not_relax_classification(self):
        for target in ([], None, ['99'], ['01', '01']):
            with self.subTest(target=target):
                self.f.p['target_episodes'] = target
                report = self.report()
                self.assertIn('TARGET_SCOPE_INVALID', {x['code'] for x in report['errors']})
                self.assertEqual(len([x for x in report['errors']
                    if x['code'] == 'VOICE_CLASSIFICATION_REQUIRED']), 17)

    def test_unused_route_identity_and_borrowed_code_still_fail(self):
        r = self.f.r['voice_routes'][-1]
        r.update(entity_id='unknown', code='Audio1005')
        codes = {x['code'] for x in self.report()['errors']}
        self.assertIn('VOICE_IDENTITY_UNKNOWN', codes)
        self.assertIn('DESCRIBED_VOICE_MUST_NOT_BORROW_CODE', codes)

    def test_unused_route_duplicate_id_still_fails(self):
        self.f.r['voice_routes'].append(copy.deepcopy(self.f.r['voice_routes'][-1]))
        self.assertIn('DUPLICATE_VOICE_ROUTE', {x['code'] for x in self.report()['errors']})

    def test_incomplete_source_sentence_still_blocks(self):
        self.f.b['segments'][1]['shots'][0]['speech'][0]['end'] -= 1
        self.assertIn('SPEECH_INCOMPLETE', {x['code'] for x in self.report()['errors']})

    def test_reordered_source_voice_still_blocks(self):
        a = self.f.b['segments'][0]['shots'][0]
        b = self.f.b['segments'][1]['shots'][0]
        a['speech'], b['speech'] = b['speech'], a['speech']
        self.assertIn('SPEECH_ORDER_OR_COVERAGE_WRONG', {x['code'] for x in self.report()['errors']})


if __name__ == '__main__':
    unittest.main()
