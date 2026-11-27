"""Pure v1/v2 contract checks; fixtures never open a production draft."""
from copy import deepcopy
import json
from pathlib import Path
import runpy
import unittest

BASE = Path(__file__).resolve().parents[1]
API = runpy.run_path(str(BASE / 'scripts/picture_contract.py'))
MODE = API['ROUNDING_MODE']


def fixture(delta=1):
    row = dict(id='s', source_id='A', source_in_us=100, source_out_us=110,
               target_start_us=0, target_end_us=10+delta, speed=1,
               native_segment_id='native-s', native_rounding_delta_us=delta)
    native_file = dict(path='/synthetic/native.json', sha256='a'*64)
    identity = dict(project_id='p', episode=1, timeline_id='t', timeline_name='One',
                    picture_version='v2', draft_root='/synthetic', duration_us=10+delta, fps='60/1')
    saved = dict(identity, kind='saved_picture_snapshot', status='SAVED_READBACK',
                 review_method='synthetic adapter; no media approval', mapping_mode=MODE,
                 native_files=[native_file], native_readback_source=deepcopy(native_file), segments=[deepcopy(row)])
    mapping = dict(mapping_mode=MODE, status='STRUCTURE_PASS', for_write=True,
                   target_timeline_name='One', duration_us=10+delta, segments=[deepcopy(row)])
    plan = dict(mapping_mode=MODE, target_timeline_name='One', segments=[deepcopy(row)])
    inv = dict(sources={'A': dict(duration_us=200, native_material_id='material-A')})
    handoff = dict(identity, schema_version=2, kind='roughcut_sound_handoff', timebase='locked_edit',
                   mapping_mode=MODE, native_readback=dict(path='/synthetic/readback.json', sha256='b'*64))
    native = dict(id='t', fps=60.0, duration=10+delta, materials={'speeds': [{'id':'rate', 'type':'speed'}]},
                  tracks=[dict(type='video', segments=[dict(id='native-s', material_id='material-A',
                      source_timerange=dict(start=100, duration=10),
                      target_timerange=dict(duration=10+delta), extra_material_refs=['rate'])])])
    return handoff, mapping, saved, inv, plan, native


class NativeRoundingTests(unittest.TestCase):
    def validate(self, values):
        return API['validate'](*values)

    def test_v2_exact_plus_minus_one_preserves_original_objects(self):
        for delta in (-1, 0, 1):
            with self.subTest(delta=delta):
                values=fixture(delta); before=deepcopy(values)
                result=self.validate(values)
                self.assertEqual(result[0]['source_out_us'],110)
                self.assertEqual(result[0]['target_end_us'],10+delta)
                self.assertEqual(values,before)

    def test_v1_is_still_strict_and_compatible(self):
        for delta in (0, 1, -1):
            values=list(fixture(delta)); values[0]['schema_version']=1
            for value in (values[0],values[1],values[2],values[4]): value.pop('mapping_mode')
            for value in (values[1],values[2],values[4]):
                for row in value['segments']:
                    row.pop('native_rounding_delta_us'); row.pop('native_segment_id')
            if delta:
                with self.assertRaisesRegex(ValueError,'PICTURE_SEGMENT_MAPPING_INVALID'): self.validate(values)
            else: self.assertEqual(len(self.validate(values)),1)

    def test_missing_mode_native_readback_or_binding_is_rejected(self):
        mutations = [lambda v:v[0].pop('mapping_mode'), lambda v:v[1].pop('mapping_mode'),
                     lambda v:v[2].pop('mapping_mode'), lambda v:v[4].pop('mapping_mode'),
                     lambda v:v[0].pop('native_readback'), lambda v:v.__setitem__(5,None),
                     lambda v:v[2].pop('native_readback_source'),
                     lambda v:v[2]['native_readback_source'].update(sha256='c'*64),
                     lambda v:v[3]['sources']['A'].pop('native_material_id')]
        for mutate in mutations:
            with self.subTest(mutation=mutate):
                values=list(fixture()); mutate(values)
                with self.assertRaises(ValueError): self.validate(values)

    def test_delta_wrong_type_missing_or_over_limit_is_rejected(self):
        for value in (None, True, False, 1.0, '1', 2, -2):
            values=list(fixture()); values[1]['segments'][0]['native_rounding_delta_us']=value
            with self.subTest(value=value), self.assertRaisesRegex(ValueError,'PICTURE_NATIVE_ROUNDING_INVALID'):
                self.validate(values)
        values=list(fixture()); values[1]['segments'][0].pop('native_rounding_delta_us')
        with self.assertRaisesRegex(ValueError,'PICTURE_NATIVE_ROUNDING_INVALID'): self.validate(values)

    def test_non_integer_bool_speed_or_discontinuous_ranges_rejected(self):
        for key,value in (('source_in_us',True),('source_out_us',110.0),('target_start_us',1),
                          ('target_end_us',11.0),('speed',True),('speed',1.01)):
            values=list(fixture()); values[1]['segments'][0][key]=value
            with self.subTest(key=key,value=value), self.assertRaises(ValueError): self.validate(values)

    def test_native_projection_identity_range_and_speed_must_match(self):
        mutations = [lambda n:n.update(id='other'), lambda n:n.update(duration=12), lambda n:n.update(fps=59),
                     lambda n:n['tracks'][0]['segments'][0].update(id='other'),
                     lambda n:n['tracks'][0]['segments'][0].update(material_id='other'),
                     lambda n:n['tracks'][0]['segments'][0]['target_timerange'].update(duration=10),
                     lambda n:n['tracks'][0]['segments'][0]['source_timerange'].update(duration=11),
                     lambda n:n['tracks'][0]['segments'][0].update(speed=2),
                     lambda n:n['tracks'][0]['segments'][0].update(speed=True),
                     lambda n:n['materials']['speeds'][0].update(speed=2),
                     lambda n:n['materials']['speeds'][0].update(curve_speed=[1,2]),
                     lambda n:n['tracks'].append(deepcopy(n['tracks'][0]))]
        for mutate in mutations:
            values=list(fixture()); mutate(values[5])
            with self.subTest(mutation=mutate), self.assertRaises(ValueError): self.validate(values)

    def test_no_cumulative_rounding_or_plan_target_rewrite(self):
        values=list(fixture())
        values[4]['segments'][0].pop('target_end_us')
        with self.assertRaisesRegex(ValueError,'PICTURE_PLAN_NATIVE_TARGET_REQUIRED'): self.validate(values)
        values=list(fixture()); values[0]['duration_us']=10
        with self.assertRaisesRegex(ValueError,'PICTURE_DURATION_MISMATCH'): self.validate(values)

    def check_point(self, delta, source, target, edge):
        values=fixture(delta); segments=self.validate(values); handoff=values[0]
        path=['episodes',0,'sounds',0,'time_s']
        plan={'episodes':[{'sounds':[{'time_s':target/1000000}]}]}
        row=dict(picture_version='v2', timebase='locked_edit', sound_plan_object_sha256=API['object_sha'](plan),
                 plan_timing_paths=[path], sound_points=[dict(id='point',basis='source',source_id='A',
                    segment_id='s',source_us=source,target_us=target,edge=edge,plan_path=path)])
        API['validate_points'](plan,0,row,handoff,segments)

    def test_source_entry_interior_and_real_native_exit(self):
        for delta in (-1,0,1):
            self.check_point(delta,100,0,'start')
            self.check_point(delta,105,5,'start')
            self.check_point(delta,110,10+delta,'end')

    def test_rounded_exit_cannot_use_unadjusted_end_or_lost_start(self):
        for delta in (-1,1):
            with self.assertRaisesRegex(ValueError,'SOUND_SOURCE_TARGET_MAPPING_MISMATCH|SOUND_TARGET_SECONDS_MISMATCH'):
                self.check_point(delta,110,10,'end')
        with self.assertRaisesRegex(ValueError,'SOUND_SOURCE_POINT_UNREPRESENTABLE'):
            self.check_point(-1,109,9,'start')
        with self.assertRaisesRegex(ValueError,'SOUND_SOURCE_POINT_REMOVED_OR_OUTSIDE'):
            self.check_point(1,110,10,'start')

    def test_frozen_real_ep2_projection_fixture(self):
        fixture_data=json.loads((BASE/'tests/fixtures/native_rounding_ep2.json').read_text(encoding='utf-8'))
        values=fixture_data['contract_inputs']
        self.assertEqual(len([r for r in values[1]['segments'] if r['native_rounding_delta_us']]),9)
        before=deepcopy(values); rows=self.validate(values)
        self.assertEqual(rows[-1]['target_end_us'],131366666)
        self.assertEqual(values,before)


if __name__ == '__main__': unittest.main(verbosity=2)
