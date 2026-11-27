"""Standalone producer tests with synthetic objects and an in-memory filesystem."""
from contextlib import redirect_stdout
from copy import deepcopy
import hashlib
import io
import json
from pathlib import Path
import runpy
import sys
from types import ModuleType
import unittest
from unittest.mock import patch

BASE = Path(__file__).resolve().parents[1]
API = runpy.run_path(str(BASE/'scripts/picture_contract.py'), run_name='roughcut_contract_tests')
BUILDER = runpy.run_path(str(BASE/'scripts/sound_handoff.py'), run_name='roughcut_producer_tests')


def fixtures():
    segment = {'id': 's', 'source_id': 'A', 'source_in_us': 4000000, 'source_out_us': 8000000,
               'target_start_us': 0, 'target_end_us': 4000000, 'speed': 1}
    identity = {'project_id': 'p', 'episode': 1, 'timeline_id': 't', 'timeline_name': 'One',
                'picture_version': 'cut-v1', 'duration_us': 4000000, 'fps': '30000/1001', 'draft_root': str(BASE/'_memory/draft')}
    saved = dict(identity, kind='saved_picture_snapshot', status='SAVED_READBACK', review_method='memory adapter fixture',
                 native_files=[{'path': str(BASE/'_memory/draft/Timelines/t/content.json'), 'sha256': hashlib.sha256(b'native').hexdigest()}],
                 segments=[segment])
    mapping = {'schema_version': 1, 'status': 'STRUCTURE_PASS', 'for_write': True, 'target_timeline_name': 'One',
               'duration_us': 4000000, 'segments': [segment], 'pending_questions': []}
    inventory = {'sources': {'A': {'duration_us': 8000000}}}
    plan = {'target_timeline_name': 'One', 'segments': [segment], 'pending_questions': []}
    refs = {key: {'path': str(BASE/'_memory/work'/ (key+'.json')), 'sha256': ('a' if key=='inventory' else 'b')*64}
            for key in ('mapping', 'saved_picture', 'inventory', 'roughcut_plan')}
    mapping.update(inventory_sha256=refs['inventory']['sha256'], plan_sha256=refs['roughcut_plan']['sha256'])
    return mapping, saved, inventory, plan, refs


class ProducerTests(unittest.TestCase):
    def setUp(self):
        self.values = fixtures()
        self.patch = patch.dict(BUILDER['build'].__globals__, {'contract_api': lambda: API})
        self.patch.start(); self.addCleanup(self.patch.stop)

    def test_builder_outputs_version_guid_fps_and_locked_timebase(self):
        result = BUILDER['build'](*self.values)
        self.assertEqual(result['picture_version'], 'cut-v1')
        self.assertEqual(result['timeline_id'], 't')
        self.assertEqual(result['fps'], '30000/1001')
        self.assertEqual(result['timebase'], 'locked_edit')

    def test_builder_does_not_mutate_inputs(self):
        before = deepcopy(self.values); BUILDER['build'](*self.values)
        self.assertEqual(self.values, before)

    def test_v2_builder_requires_bound_real_projection_and_preserves_native_times(self):
        values = runpy.run_path(str(BASE/'tests/test_native_rounding.py'))['fixture'](-1)
        handoff, mapping, saved, inventory, plan, native = values
        refs = dict(self.values[4], native_readback=handoff['native_readback'])
        mapping.update(inventory_sha256=refs['inventory']['sha256'], plan_sha256=refs['roughcut_plan']['sha256'])
        result = BUILDER['build'](mapping, saved, inventory, plan, refs, native)
        self.assertEqual(result['schema_version'],2)
        self.assertEqual(result['duration_us'],9)
        self.assertEqual(result['native_readback'],handoff['native_readback'])
        with self.assertRaisesRegex(ValueError,'PICTURE_NATIVE_READBACK_REQUIRED'):
            BUILDER['build'](mapping, saved, inventory, plan, refs)

    def test_candidate_is_not_saved_readback(self):
        self.values[1]['status'] = 'CANDIDATE'
        with self.assertRaisesRegex(ValueError, 'PICTURE_SAVED_READBACK_REQUIRED'):
            BUILDER['build'](*self.values)

    def test_mapping_from_different_plan_version_rejected(self):
        self.values[0]['plan_sha256'] = 'c'*64
        with self.assertRaisesRegex(ValueError, 'PICTURE_MAPPING_INPUT_VERSION_MISMATCH'):
            BUILDER['build'](*self.values)

    def test_reordered_or_wrong_saved_projection_rejected(self):
        self.values[1]['segments'] = [dict(self.values[1]['segments'][0], source_in_us=0, source_out_us=4000000)]
        with self.assertRaisesRegex(ValueError, 'PICTURE_SAVED_MAPPING_MISMATCH'):
            BUILDER['build'](*self.values)

    def test_missing_readback_method_rejected(self):
        self.values[1]['review_method'] = ''
        with self.assertRaisesRegex(ValueError, 'PICTURE_READBACK_METHOD_REQUIRED'):
            BUILDER['build'](*self.values)

    def memory_cli(self, mutate_native=False, inside_native=False, existing=False):
        mapping, saved, inventory, plan, _ = fixtures()
        source_paths = {key: BASE/'_memory/work'/(key+'.json') for key in ('mapping','saved_picture','inventory','roughcut_plan')}
        encode = lambda value: json.dumps(value, sort_keys=True).encode('utf-8')
        native = Path(saved['native_files'][0]['path'])
        content = {source_paths['inventory']: encode(inventory), source_paths['roughcut_plan']: encode(plan),
                   source_paths['saved_picture']: encode(saved), native: b'native'}
        mapping['inventory_sha256'] = hashlib.sha256(content[source_paths['inventory']]).hexdigest()
        mapping['plan_sha256'] = hashlib.sha256(content[source_paths['roughcut_plan']]).hexdigest()
        content[source_paths['mapping']] = encode(mapping)
        out = native.parent/'handoff.json' if inside_native else BASE/'_memory/work/handoff.json'
        if existing: content[out] = b'prior handoff'
        writes, reads = [], []
        class Output(io.StringIO):
            def close(stream):
                if not stream.closed:
                    content[out] = stream.getvalue().encode('utf-8'); writes.append(out)
                super().close()
        def read(path):
            reads.append(path)
            if path not in content: raise AssertionError('Unexpected read: '+str(path))
            if mutate_native and path==native: return b'changed external native'
            return content[path]
        def open_output(path, mode, **kwargs):
            if path!=out or mode!='x': raise AssertionError('Only new output permitted')
            return Output()
        args=[]
        for key,path in source_paths.items():args += ['--'+key.replace('_','-'),str(path)]
        args += ['--output',str(out)]
        baseline = dict(content)
        with patch.object(Path,'resolve',lambda p,strict=False:p), patch.object(Path,'exists',lambda p:p in content), \
             patch.object(Path,'read_bytes',read), patch.object(Path,'mkdir',lambda *a,**kw:None), \
             patch.object(Path,'open',open_output), redirect_stdout(io.StringIO()):
            if mutate_native or inside_native or existing:
                with self.assertRaisesRegex(ValueError, 'PICTURE_INPUT_CHANGED|OUTSIDE_NATIVE_DIRECTORY|ALREADY_EXISTS'):
                    BUILDER['main'](args)
                self.assertEqual(writes, [])
            else:
                self.assertEqual(BUILDER['main'](args),0)
                self.assertEqual(json.loads(content[out])['timeline_id'],'t')
                self.assertEqual(writes,[out])
        self.assertTrue(all(content[p]==data for p,data in baseline.items()))

    def test_cli_creates_only_new_handoff_not_native_files(self):
        self.memory_cli()

    def test_cli_native_version_change_blocks_output(self):
        self.memory_cli(mutate_native=True)

    def test_cli_output_cannot_be_in_native_directory(self):
        self.memory_cli(inside_native=True)

    def test_cli_never_overwrites_existing_handoff(self):
        self.memory_cli(existing=True)

    def edl_api(self):
        preflight = ModuleType('preflight')
        preflight.__file__ = str(BASE/'scripts/preflight.py')
        exec(compile((BASE/'scripts/preflight.py').read_text(encoding='utf-8-sig'), preflight.__file__, 'exec'), preflight.__dict__)
        namespace = {'__file__': str(BASE/'scripts/edl.py'), '__name__': 'memory_edl'}
        with patch.dict(sys.modules, {'preflight': preflight}):
            exec(compile((BASE/'scripts/edl.py').read_text(encoding='utf-8-sig'), namespace['__file__'], 'exec'), namespace)
        return namespace

    def test_real_edl_maps_source_five_seconds_to_edited_one(self):
        namespace = self.edl_api()
        mapping, saved, inventory, plan, refs = self.values
        plan['segments'][0]['reason'] = 'synthetic keep action'
        plan['speech_words'] = [{'id': 'w', 'source_id': 'A', 'start_us': 5000000, 'end_us': 5500000, 'text': 'Name', 'decision': 'keep'}]
        inventory.update(schema_version=1)
        inventory['sources']['A'].update(path=str(BASE/'_memory/video.mp4'), sha256='a'*64)
        plan['schema_version'] = 1
        with patch.object(Path, 'is_file', lambda p: True), patch.dict(namespace, {'digest': lambda p: 'a'*64}):
            actual = namespace['validate'](inventory, plan, for_write=True)
        self.assertEqual(actual['speech_words'][0]['target_start_us'], 1000000)
        actual.update(inventory_sha256=refs['inventory']['sha256'], plan_sha256=refs['roughcut_plan']['sha256'])
        BUILDER['build'](actual, saved, inventory, plan, refs)

    def test_real_edl_does_not_export_unverified_two_x_mapping(self):
        namespace = self.edl_api()
        _, _, inventory, plan, _ = self.values
        inventory.update(schema_version=1)
        inventory['sources']['A'].update(path=str(BASE/'_memory/video.mp4'), sha256='a'*64)
        plan.update(schema_version=1)
        plan['segments'][0].update(speed=2, reason='not adapted')
        with patch.object(Path, 'is_file', lambda p: True), patch.dict(namespace, {'digest': lambda p: 'a'*64}):
            with self.assertRaisesRegex(ValueError, 'UNSUPPORTED_SPEED'):
                namespace['validate'](inventory, plan, for_write=True)


if __name__ == '__main__':
    unittest.main(verbosity=2)
