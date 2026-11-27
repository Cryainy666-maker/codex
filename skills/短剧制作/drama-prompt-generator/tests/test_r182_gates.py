import tempfile
import unittest
from pathlib import Path

from test_workflow167 import fixed_fixture, w


class Revision182Gates(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='prompt-r182-gates-')
        self.root = Path(self.tmp.name)
        self.fixture = fixed_fixture(self.root / 'fixture')

    def tearDown(self):
        self.tmp.cleanup()

    def codes(self):
        return {row['code'] for row in w.check(self.fixture.pp, 'delivery')['errors']}

    def test_short_shot_requires_review_and_evidence(self):
        shot = self.fixture.b['segments'][0]['shots'][0]
        shot['duration'] = 0.5
        self.fixture.save()
        self.assertIn('SHORT_SHOT_REVIEW_REQUIRED', self.codes())

        shot['short_shot_review'] = {
            'status': 'reviewed',
            'basis': 'adopted_design',
            'reason': 'SYNTHETIC single reaction beat; no action or speech window is carried.',
            'evidence': w.ref(self.fixture.evidence, self.fixture.pp.parent),
        }
        self.fixture.save()
        codes = self.codes()
        self.assertNotIn('SHORT_SHOT_REVIEW_REQUIRED', codes)
        self.assertNotIn('SHORT_SHOT_EVIDENCE_REQUIRED', codes)

    def test_masked_dialogue_speaker_keeps_onscreen_voice_without_forced_origin(self):
        shot = self.fixture.b['segments'][1]['shots'][0]
        shot['visibility'] = {'partial_ids': [], 'offscreen_ids': [], 'mouth_visible_ids': []}
        self.fixture.save()
        self.assertNotIn('DIALOGUE_MOUTH_DISPOSITION_REQUIRED', self.codes())
        self.assertNotIn('dialogue_origin', shot['speech'][0])

        speech = shot['speech'][0]
        speech['dialogue_origin'] = {'kind': 'offscreen', 'basis': 'SYNTHETIC speaker is heard while the face is outside frame.'}
        self.fixture.save()
        self.assertNotIn('DIALOGUE_MOUTH_DISPOSITION_REQUIRED', self.codes())
        speech['dialogue_origin']['basis'] = ''
        self.fixture.save()
        self.assertIn('DIALOGUE_ORIGIN_INVALID', self.codes())


if __name__ == '__main__':
    unittest.main()
