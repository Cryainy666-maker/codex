"""Header provenance follows actual shots; display text is never guessed apart."""
import copy
import unittest

import test_segment_reflow84 as original
from test_first_draft import inputs, d


class HeaderContext87(unittest.TestCase):
    def make(self, values=None):
        self.case = original.SegmentReflow84()
        self.case.make([3] * 20, [4, 14, 20])
        self.p, self.r, self.b, self.n = self.case.p, self.case.r, self.case.b, self.case.n
        self.values = values or [
            dict(global_scene='厨房', sound='风扇底声', constraints='仅厨房物件')] * 4 + [
            dict(global_scene='走廊', sound='走廊底声', constraints='不带入庭院道具')] * 5 + [
            dict(global_scene='庭院', sound='庭院雨声', constraints='雨伞保持收拢')] * 5 + [
            dict(global_scene='卧室', sound='静默', constraints='只留床头灯')] * 6
        shots = self.case.flat(self.b)
        events = [dict(row, episode='01', shots=[copy.deepcopy(shot)])
                  for row, shot in zip(self.values, shots)]
        self.b['segments'] = d._segments_from_events([events[:4], events[4:14], events[14:]],
            self.n, {r['id']: r for r in self.r['items']}, {})
        return shots

    def propose(self):
        return original.reflow.propose(self.p, self.r, self.b, self.n)

    def assert_values(self, result):
        # Independent expected projection from the frozen per-shot source values.
        offset = 0
        for segment in result['candidate']['segments']:
            count = len(segment['shots'])
            expected = self.values[offset:offset + count]
            for field in ('global_scene', 'sound', 'constraints'):
                ranges = []
                for number, row in enumerate(expected, 1):
                    if ranges and ranges[-1][2] == row[field]:
                        ranges[-1] = (ranges[-1][0], number, row[field])
                    else:
                        ranges.append((number, number, row[field]))
                if len(ranges) == 1:
                    text = ranges[0][2]
                else:
                    text = '；'.join(('镜%02d' % a if a == b else '镜%02d—%02d' % (a, b)) + '：' +
                        (value or ('自然声音按本镜画面与音效执行' if field == 'sound' else '按本镜音效执行'))
                        for a, b, value in ranges)
                self.assertEqual(segment[field], text, (segment['id'], field))
            offset += count
        self.assertEqual(offset, len(self.values))

    def test_changed_boundary_keeps_scene_sound_and_constraints_on_original_shots(self):
        self.make(); before = copy.deepcopy((self.p, self.r, self.b, self.n))
        result = self.propose()
        self.assertEqual(result['durations'], [30, 30]); self.assert_values(result)
        last = result['candidate']['segments'][1]
        self.assertEqual(last['global_scene'], '镜01—04：庭院；镜05—10：卧室')
        self.assertEqual(last['sound'], '镜01—04：庭院雨声；镜05—10：静默')
        self.assertEqual(last['constraints'], '镜01—04：雨伞保持收拢；镜05—10：只留床头灯')
        self.assertEqual((self.p, self.r, self.b, self.n), before)
        self.assertEqual(result['status'], 'SEGMENT_PLAN_NOT_REVIEWED')
        self.assertFalse(result['quality_verified_by_tool'])
        self.assertEqual(result['candidate']['reviews'], {})
        self.assertTrue(all(s['continuation']['use'] is None for s in result['candidate']['segments']))

    def test_legacy_aggregated_text_requires_source_instead_of_guessed_decode(self):
        for field in ('global_scene', 'sound', 'constraints'):
            with self.subTest(field=field):
                self.make()
                for s in self.b['segments']:
                    s.pop('header_context', None)
                    for other in ('global_scene', 'sound', 'constraints'):
                        if other != field: s[other] = '普通单值'
                before = copy.deepcopy(self.b)
                with self.assertRaisesRegex(ValueError, 'HEADER_CONTEXT_REQUIRED:EP01_B'):
                    self.propose()
                self.assertEqual(self.b, before)

    def test_legacy_uniform_headers_remain_supported(self):
        self.make()
        for s in self.b['segments']:
            s.pop('header_context', None)
            for f in ('global_scene', 'sound', 'constraints'): s[f] = '普通原文'
        result = self.propose()
        for s in result['candidate']['segments']:
            self.assertEqual((s['global_scene'], s['sound'], s['constraints']), ('普通原文',) * 3)

    def test_unchanged_partition_keeps_legacy_ranges_reviews_and_pending_verbatim(self):
        self.make(); self.p['config']['segment_max'] = 12
        # Force the existing partition to remain optimal using its actual source units.
        self.b['segments'] = self.b['segments'][:1]
        self.b['segments'][0].pop('header_context', None)
        self.b['segments'][0]['global_scene'] = '镜01—02：原场景；镜03—04：后场景'
        self.b['reviews'] = {'root': {'status': 'fail', 'reason': '原有未决'}}
        self.b['pending'] = ['原图片待补', '真实效果待核']
        before = copy.deepcopy(self.b); result = self.propose()
        self.assertFalse(result['changed']); self.assertEqual(result['candidate'], before)

    def test_source_text_that_looks_like_ranges_is_kept_as_one_real_value(self):
        self.make([dict(global_scene='镜01—05：原文标牌；镜06—10：仍是标牌原文',
            sound='镜01：原源声场文字；镜02：仍为同一段文字', constraints='原字保留')] * 20)
        self.assertTrue(all('header_context' in s for s in self.b['segments']))
        result = self.propose(); self.assert_values(result)
        for s in result['candidate']['segments']:
            self.assertEqual(s['global_scene'], self.values[0]['global_scene'])
            self.assertEqual(s['sound'], self.values[0]['sound'])

    def test_ordinary_literal_mention_in_legacy_text_is_not_a_range_parser(self):
        self.make()
        text = '标牌写着“镜01—05：走廊；镜06—10：庭院”，只是实际原字。'
        for s in self.b['segments']:
            s.pop('header_context', None)
            for f in ('global_scene', 'sound', 'constraints'): s[f] = text
        result = self.propose()
        self.assertTrue(all(s['global_scene'] == text for s in result['candidate']['segments']))

    def test_a_to_b_to_a_and_empty_source_values_survive_repartition(self):
        self.make([dict(global_scene=g, sound=s, constraints=c) for g, s, c in
            [('房内', '', '')] * 4 + [('走廊', '走廊底声', '不可挪门')] * 5 +
            [('房内', '', '')] * 5 + [('卧室', '自然声音按本镜画面与音效执行', '保留原字')] * 6])
        result = self.propose(); self.assert_values(result)
        # Empty source sound is not replaced with the formatter's fallback in provenance.
        values = [row for s in result['candidate']['segments'] for row in s['header_context']['values']]
        self.assertEqual(values, self.values)

    def test_corrupt_missing_or_forged_context_is_rejected_without_input_change(self):
        edits = [lambda c: None, lambda c: {}, lambda c: dict(c, protocol='other'),
            lambda c: dict(c, shots_sha256='forged'), lambda c: dict(c, values=c['values'][:-1]),
            lambda c: dict(c, values=[None] * 10),
            lambda c: dict(c, values=[dict(row, sound=False) for row in c['values']]),
            lambda c: dict(c, values=[dict(row, extra='unexpected') for row in c['values']])]
        for edit in edits:
            with self.subTest(edit=edit):
                self.make(); s = self.b['segments'][1]
                s['header_context'] = edit(copy.deepcopy(s['header_context']))
                before = copy.deepcopy(self.b)
                with self.assertRaisesRegex(ValueError, 'HEADER_CONTEXT_STALE'):
                    self.propose()
                self.assertEqual(self.b, before)

    def test_changed_header_cannot_reuse_old_context(self):
        for field in ('global_scene', 'sound', 'constraints'):
            with self.subTest(field=field):
                self.make(); self.b['segments'][1][field] += '当前已修改'
                with self.assertRaisesRegex(ValueError, 'HEADER_CONTEXT_STALE'):
                    self.propose()

    def test_changed_shot_or_order_cannot_reuse_old_context(self):
        for field in ('duration', 'picture', 'sfx', 'environment', 'action_ids', 'order'):
            with self.subTest(field=field):
                self.make(); s = self.b['segments'][1]; sh = s['shots'][0]
                if field == 'order': s['shots'][0], s['shots'][1] = s['shots'][1], s['shots'][0]
                elif field == 'duration': sh[field] = 2.9
                elif field == 'environment': sh[field] = dict(sh[field], basis='Changed source environment')
                elif field == 'action_ids': sh[field] = s['shots'][1][field][:]
                else: sh[field] += '已修改'
                with self.assertRaisesRegex(ValueError, 'HEADER_CONTEXT_STALE'):
                    self.propose()

    def test_design_review_updates_do_not_force_reconstruction_of_source_context(self):
        self.make()
        for s in self.b['segments']:
            for sh in s['shots']:
                sh['photography']['design_review'] = {'status': 'pending', 'reviewer': '', 'reason': ''}
        self.assert_values(self.propose())

    def test_candidate_rebuilds_context_for_repeat_and_second_repartition(self):
        self.make(); first = self.propose(); self.b = first['candidate']
        self.case.b = self.b
        second = self.propose()
        self.assertFalse(second['changed']); self.assertEqual(second['candidate'], self.b)
        self.p['config']['segment_max'] = 24
        third = self.propose(); self.assertTrue(third['changed']); self.assert_values(third)

    def test_source_shots_duration_and_resources_are_not_rewritten(self):
        self.make(); before = copy.deepcopy(self.b); resources = copy.deepcopy(self.r)
        self.b['pending'] = ['待补图片', '真实效果待核']
        result = self.propose()
        self.assertEqual(result['candidate']['pending'], self.b['pending'])
        old = self.case.flat(before); new = self.case.flat(result['candidate'])
        for a, b in zip(old, new):
            a['continuity'].pop('from', None); b = copy.deepcopy(b); b['continuity'].pop('from', None)
            self.assertEqual(a, b)
        self.assertEqual(self.r, resources)

    def test_actual_compose_records_source_fields_without_changing_rendered_headers(self):
        p, r, b, names, plan = inputs(); first = plan['scenes'][0]
        second = copy.deepcopy(first)
        first.update(source_ids=['u1'], events=first['events'][:1])
        second.update(id='s2', source_ids=['u2'], events=second['events'][1:],
            description='原场另一端的屏幕背景。', soundscape='室内底声，不新增起音')
        second['initial_state']['a'].update(first['events'][0]['shots'][0]['changes']['a'])
        plan['scenes'].append(second)
        result = d.compose(p, r, b, names, plan)
        segment = result['segments'][0]
        self.assertIn('header_context', segment)
        self.assertEqual(segment['header_context']['values'][0]['sound'], first['soundscape'])
        self.assertEqual(segment['header_context']['values'][1]['sound'], second['soundscape'])
        self.assertEqual(original.reflow._header_values(segment), segment['header_context']['values'])


if __name__ == '__main__':
    unittest.main()
