"""Exercise the read-only controller handoff through the actual prompt CLI, before shots exist."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SKILLS = Path(__file__).resolve().parents[2]
CONTROLLER = SKILLS / 'drama-novel-video-controller/scripts/controller.py'
PROMPT = SKILLS / 'drama-prompt-generator/scripts/prompt_workflow.py'
_intake_spec = importlib.util.spec_from_file_location(
    'narration_fixture_intake', SKILLS / 'drama-prompt-generator/tests/synthetic_intake.py')
intake_fixture = importlib.util.module_from_spec(_intake_spec)
_intake_spec.loader.exec_module(intake_fixture)


def write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False), encoding='utf-8')
    return path


def ref(path):
    return {'path': str(path), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}


class NarrationHandoffTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        sources = self.root / 'downloads'
        sources.mkdir()
        self.project_id = 'synthetic-narration-handoff'
        self.data = sources / 'command.json'
        self.script = write(sources / 'script.json', [
            {'episode': 1, 'scenes': [{'id': 'archive', 'segment': 'a段', 'beats': [
                {'type': 'vo', 'speaker': 'cronista', 'text': 'Faltaban ocho minutos.', 'tone_zh': '平静回忆'},
                {'type': 'action', 'text': 'Mira el reloj.'},
                {'type': 'os', 'speaker': 'nora', 'text': 'Lo entendí.'},
                {'type': 'dialogue', 'speaker': 'nora', 'text': '¿Sigues ahí?'},
                {'type': 'os', 'speaker': 'nora', 'text': 'Me detuve. Miré el reloj.'},
                {'type': 'offscreen', 'speaker': 'mateo', 'text': 'Aquí, no te gires.'},
                {'type': 'vo', 'speaker': 'cronista', 'segment': 'B', 'text': 'No dejé de buscar.'}]},
                {'id': 'outside', 'beats': [{'type': 'vo', 'speaker': 'cronista', 'text': 'Todavía no lo sabía.'}]}]},
            {'episode': 2, 'scenes': [{'id': 'hall', 'beats': [
                {'type': 'dialogue', 'speaker': 'nora', 'text': 'Ya voy.'}]}]}])
        names = write(sources / 'names.json', {s: {'name': s.title(), 'voice': '清楚自然'}
                                              for s in ('cronista', 'nora', 'mateo')})
        assets = write(sources / 'assets.json', {
            'protocol': 'prompt-assets/1', 'project_id': self.project_id, 'items': []})
        intake = intake_fixture.make(self.script, self.project_id, 'es')
        chosen = json.loads(intake.read_text(encoding='utf-8'))
        affirmative = 'SYNTHETIC TEST ONLY: continue from the adopted screenplay.'
        decision = write(sources/'route-message.json', {'messages':[{'role':'user','content':affirmative}]})
        chosen['route_decision']={'choice':'script','user_decision':affirmative,'evidence':ref(decision)}
        write(intake,chosen)
        self.run_cli(CONTROLLER, 'init', '--root', self.root, '--data', write(self.data, {
            'project_id': self.project_id, 'source': ref(self.script), 'workflow_intake': ref(intake)}))
        prompt_root = sources / 'prompt'
        self.run_cli(PROMPT, 'init', '--out', prompt_root, '--project-id', self.project_id,
                     '--script', self.script, '--names', names, '--assets', assets,
                     '--decision', sources / 'synthetic_intake_evidence.txt',
                     '--production-language', 'es', '--workflow-intake', intake,
                     '--speech-output', 'dialogue-only/1',
                     '--episode', '01', '--episode', '02')
        self.project = prompt_root / 'project.json'

    def run_cli(self, script, *args, ok=True):
        env = dict(os.environ, NOVEL_VIDEO_SKILLS_ROOT=str(SKILLS))
        env.pop('NOVEL_VIDEO_CONFIG', None)
        proc = subprocess.run([sys.executable, '-B', '-X', 'utf8', script, *args],
                              cwd=self.root, env=env, capture_output=True, encoding='utf-8', timeout=90)
        if ok:
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        else:
            self.assertNotEqual(proc.returncode, 0)
        return json.loads(proc.stdout or proc.stderr)

    def handoff(self, episodes=None, ok=True):
        work = self.root / 'work'
        before = {p: p.read_bytes() for p in work.rglob('*') if p.is_file()}
        data = {'prompt_project': ref(self.project)}
        if episodes is not None:
            data['episodes'] = episodes
        result = self.run_cli(CONTROLLER, 'narration-handoff', '--root', self.root,
                              '--data', write(self.data, data), ok=ok)
        self.assertEqual(before, {p: p.read_bytes() for p in work.rglob('*') if p.is_file()})
        return result

    def test_two_speakers_preserve_native_source_anchors_and_skip_dialogue(self):
        video = self.run_cli(PROMPT, 'compose-context', '--project', self.project, ok=False)
        self.assertIn('SPOKEN_LANGUAGE_REQUIRED', str(video))
        native = self.run_cli(PROMPT, 'narration-context', '--project', self.project)['post_narration']
        result = self.handoff(['01'])
        self.assertEqual(result['status'], 'NARRATION_HANDOFF_READY')
        self.assertEqual(result['skill'], 'drama-narration-voiceover')
        self.assertEqual(result['project_id'], self.project_id)
        self.assertEqual(result['post_narration'], native)
        self.assertEqual(result['source_voice_directions'][0]['tone_zh'], '平静回忆')
        self.assertEqual([(s['speaker_ids'], s['text']) for s in native['sentences']],
                         [(['cronista'], 'Faltaban ocho minutos.'), (['nora'], 'Lo entendí.'),
                          (['nora'], 'Me detuve.'), (['nora'], ' Miré el reloj.'),
                          (['cronista'], 'No dejé de buscar.'), (['cronista'], 'Todavía no lo sabía.')])
        self.assertEqual([(s.get('segment'), s['break_before']) for s in native['sentences']],
                         [('A', False), ('A', False), ('A', True), ('A', False), ('B', True), (None, False)])
        project = json.loads(self.project.read_bytes())
        project['config']['language'] = 'Español internacional'
        write(self.project, project)
        video = self.run_cli(PROMPT, 'compose-context', '--project', self.project)['post_narration']
        self.assertEqual(video['sentences'], native['sentences'])
        self.assertEqual(video['script_sha256'], native['script_sha256'])

    def test_dialogue_only_episode_and_legacy_mode_skip_external_generation(self):
        result = self.handoff(['02'])
        self.assertEqual(result['status'], 'NO_NARRATION')
        self.assertEqual(result['post_narration']['sentences'], [])
        project = json.loads(self.project.read_bytes())
        project['config'].pop('speech_output')
        write(self.project, project)
        self.assertEqual(self.handoff()['status'], 'NARRATION_NOT_EXTERNAL')
        project['config']['speech_output'] = 'generated/1'
        write(self.project, project)
        self.assertEqual(self.handoff()['status'], 'NARRATION_NOT_EXTERNAL')
        project['config']['speech_output'] = 'unknown/1'
        write(self.project, project)
        self.handoff(ok=False)

    def test_rejects_out_of_scope_changed_source_and_another_project(self):
        self.handoff(['03'], ok=False)
        project = json.loads(self.project.read_bytes())
        write(self.project, dict(project, project_id='other-project'))
        self.handoff(ok=False)
        write(self.project, project)
        self.script.write_text('[]', encoding='utf-8')
        self.handoff(ok=False)


if __name__ == '__main__':
    unittest.main()
