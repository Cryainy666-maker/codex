"""English source/preview boundaries; synthetic evidence, never media acceptance."""
import copy
import unittest

import test_r11_english_project as fixture

pw, fx, d = fixture.pw, fixture.fx, fixture.d


class EnglishGuardTests(unittest.TestCase):
    def setUp(self):
        self.f = fixture.EnglishProjectTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)

    def composed(self, language='en', *, recurring_sample=True):
        self.f.prepare(language, recurring_sample=recurring_sample)
        self.f.compose()
        return self.f

    def test_conflicting_aliases_refuse_real_init_without_task_files(self):
        for scope, field in [('scene', 'heading_en'), ('scene', 'heading'), ('scene', 'heading_zh'),
                             ('beat', 'tone_en'), ('beat', 'tone_zh'), ('beat', 'text_zh')]:
            with self.subTest(scope=scope, field=field):
                raw = fixture.source()
                scene = raw[0]['scenes'][0]
                target = scene if scope == 'scene' else scene['beats'][0]
                target[field] = 'Conflicting adopted value'
                root, (code, receipt) = self.f.init(raw, name=field)
                self.assertEqual(code, 1, receipt)
                self.assertFalse(root.exists())
                self.assertIn('SOURCE_ALIAS_CONFLICT', str(receipt))

    def test_provided_alias_types_refuse_even_without_reading(self):
        for field in ('heading_en', 'title_en', 'heading', 'heading_zh', 'title_zh',
                      'tone_en', 'delivery_en', 'tone_zh', 'delivery_zh'):
            for value in (None, 42, {}, [], True):
                with self.subTest(field=field, value=value):
                    raw = fixture.source()
                    scene = raw[0]['scenes'][0]
                    target = scene['beats'][0] if field.startswith(('tone', 'delivery')) else scene
                    target[field] = value
                    with self.assertRaisesRegex(ValueError, 'SOURCE_ALIAS_NOT_TEXT'):
                        pw.normalize_script(raw, self.f.names, False, language='en')

    def test_single_equal_and_blank_alias_controls_preserve_source(self):
        expected = pw.normalize_script(fixture.source(), self.f.names, language='en')
        for field in ('heading_en', 'heading', 'title_en'):
            raw = fixture.source()
            scene = raw[0]['scenes'][0]
            scene[field] = scene.pop('title_en')
            self.assertEqual(pw.normalize_script(raw, self.f.names, language='en'), expected)
        raw = fixture.source()
        scene = raw[0]['scenes'][0]; beat = scene['beats'][0]
        scene.update(heading_en=scene['title_en'], heading=scene['title_en'], heading_zh=scene['title_zh'])
        beat.update(tone_en=beat['delivery_en'], tone_zh=beat['delivery_zh'])
        self.assertEqual(pw.normalize_script(raw, self.f.names, language='en'), expected)
        scene['heading_en'] = ''; beat['tone_en'] = '  '
        self.assertEqual(pw.normalize_script(raw, self.f.names, language='en'), expected)
        for key in ('heading_en', 'heading', 'title_en', 'heading_zh', 'title_zh'): scene.pop(key, None)
        for key in ('tone_en', 'delivery_en', 'tone_zh', 'delivery_zh'): beat.pop(key, None)
        units = pw.normalize_script(raw, self.f.names, language='en')
        reading = fx.script_reading({'story_units': units}, self.f.names, language='en')
        self.assertIn('英文场景待核（采用源未提供）', reading[0]['pending'])

    def test_chinese_text_aliases_preserve_exact_translation(self):
        expected = pw.normalize_script(fixture.source(), self.f.names, language='en')
        for mode in ('single', 'equal', 'blank'):
            raw = fixture.source()
            for beat in raw[0]['scenes'][0]['beats']:
                beat['text_zh'] = beat['zh']
                if mode == 'single': beat.pop('zh')
                elif mode == 'blank': beat['zh'] = ''
            self.assertEqual(pw.normalize_script(raw, self.f.names, language='en'), expected)
        for value in (None, 42, {}, [], True):
            raw = fixture.source(); raw[0]['scenes'][0]['beats'][0]['text_zh'] = value
            with self.assertRaisesRegex(ValueError, 'SOURCE_ALIAS_NOT_TEXT'):
                pw.normalize_script(raw, self.f.names, False, language='en')

    def test_render_and_reading_reject_missing_opposite_or_mixed_used_units(self):
        f = self.composed()
        for index in (0, 1):
            for mutation in ('missing', 'opposite', 'tone_es', 'episode_title_es', 'scene_heading_es', 'delivery_es'):
                with self.subTest(index=index, mutation=mutation):
                    batch = copy.deepcopy(f.b); unit = batch['story_units'][index]
                    if mutation == 'missing': unit.pop('production_language')
                    elif mutation == 'opposite': unit['production_language'] = 'es'
                    else: unit[mutation] = ''
                    with self.assertRaisesRegex(ValueError, 'UNIT_PRODUCTION_LANGUAGE'):
                        pw.render_segment(f.p, f.r, batch, batch['segments'][0])
                    with self.assertRaisesRegex(ValueError, 'UNIT_PRODUCTION_LANGUAGE'):
                        fx.script_reading(batch, f.names, language='en')
        project = dict(f.p, production_language='es')
        with self.assertRaisesRegex(ValueError, 'UNIT_PRODUCTION_LANGUAGE'):
            pw.render_segment(project, f.r, f.b, f.b['segments'][0])

    def test_legacy_es_undeclared_and_explicit_controls(self):
        f = self.composed('es')
        before = pw.render_segment(f.p, f.r, f.b, f.b['segments'][0])
        reading = fx.script_reading(f.b, f.names)
        self.assertTrue(all(not r['pending'] for r in reading))
        for unit in f.b['story_units']: unit['production_language'] = 'es'
        self.assertEqual(before, pw.render_segment(f.p, f.r, f.b, f.b['segments'][0]))
        self.assertEqual(reading, fx.script_reading(f.b, f.names))
        f.b['story_units'][0]['tone_en'] = ''
        with self.assertRaisesRegex(ValueError, 'UNIT_PRODUCTION_LANGUAGE'):
            pw.render_segment(f.p, f.r, f.b, f.b['segments'][0])

    def test_unrelated_units_do_not_block_segment_or_scoped_reading(self):
        # This control intentionally has only one current segment; no sample requested.
        f = self.composed(recurring_sample=False)
        before = pw.render_segment(f.p, f.r, f.b, f.b['segments'][0])
        reading = fx.script_reading_subject(f.b, f.names, 'EP01_A', language='en')
        far = dict(f.b['story_units'][0], id='far', episode='02', production_language='es', tone_es='Old')
        f.b['story_units'].append(far)
        self.assertEqual(before, pw.render_segment(f.p, f.r, f.b, f.b['segments'][0]))
        self.assertEqual(reading, fx.script_reading_subject(f.b, f.names, 'EP01_A', language='en'))
        self.assertEqual(reading, fx.script_reading(f.b, f.names, ['01'], language='en'))
        far['episode'] = '01'
        self.assertEqual(reading, fx.script_reading_subject(f.b, f.names, 'EP01_A', language='en'))
        with self.assertRaisesRegex(ValueError, 'UNIT_PRODUCTION_LANGUAGE'):
            fx.script_reading(f.b, f.names, ['01'], language='en')

    def test_alias_conflict_reaches_check_compose_and_annotation_without_writes(self):
        f = self.composed()
        script = pw.resolve(f.p['sources']['script'], f.pp.parent)
        raw = fixture.source(); raw[0]['scenes'][0]['heading_en'] = 'EXT. PARK - NIGHT'
        pw.write(script, raw)
        f.p['sources']['script'] = pw.ref(script, f.pp.parent); f.save()
        before = {p.name: p.read_bytes() for p in (f.pp, f.rp, f.bp, f.candidate_path)}
        report = pw.check(f.pp, 'draft')
        self.assertIn('SOURCE_ALIAS_CONFLICT', str(report))
        new_candidate = f.pp.parent / 'refused-candidate.json'
        code, receipt = f.command('compose', '--project', str(f.pp), '--plan', str(f.plan_path), '--out', str(new_candidate))
        self.assertEqual(code, 1, receipt); self.assertFalse(new_candidate.exists())
        with self.assertRaisesRegex(ValueError, 'SOURCE_ALIAS_CONFLICT'):
            pw.annotation_targets(f.pp)
        self.assertEqual(before, {p.name: p.read_bytes() for p in (f.pp, f.rp, f.bp, f.candidate_path)})

    def test_changed_unit_reaches_check_compose_and_annotation_without_writes(self):
        f = self.composed()
        original = copy.deepcopy(f.b)
        for mutation in ('missing', 'opposite', 'tone_es'):
            with self.subTest(mutation=mutation):
                f.b = copy.deepcopy(original); unit = f.b['story_units'][0]
                if mutation == 'missing': unit.pop('production_language')
                elif mutation == 'opposite': unit['production_language'] = 'es'
                else: unit['tone_es'] = 'Residual'
                f.save()
                before = {p.name: p.read_bytes() for p in (f.pp, f.rp, f.bp, f.candidate_path)}
                self.assertIn('ADOPTED_SCRIPT_INDEX_CHANGED', str(pw.check(f.pp, 'draft')))
                new_candidate = f.pp.parent / ('refused-' + mutation + '.json')
                code, receipt = f.command('compose', '--project', str(f.pp), '--plan', str(f.plan_path), '--out', str(new_candidate))
                self.assertEqual(code, 1, receipt); self.assertFalse(new_candidate.exists())
                self.assertIn('DRAFT_ADOPTED_SOURCE_INDEX_CHANGED', str(receipt))
                with self.assertRaisesRegex(ValueError, 'ANNOTATION_ADOPTED_SOURCE_STALE'):
                    pw.annotation_targets(f.pp)
                self.assertEqual(before, {p.name: p.read_bytes() for p in (f.pp, f.rp, f.bp, f.candidate_path)})


if __name__ == '__main__': unittest.main()
