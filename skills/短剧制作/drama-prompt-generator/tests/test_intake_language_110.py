"""Synthetic 1.1 intake and French authoring/export integration; no real adoption."""
import json
import unittest
from pathlib import Path
import test_r11_english_project as legacy
from synthetic_intake import make
import column_patch
import segment_patch
import first_draft as draft
import fixed_export as fx
import prompt_workflow as pw

class IntakeLanguageTests(unittest.TestCase):
    def setUp(self):
        self.f = legacy.EnglishProjectTests('test_real_init_compose_renderer_single_html_english_and_copy')
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)

    def french_project(self):
        f = self.f
        f.prepare('en')
        source_path = pw.resolve(f.p['sources']['script'], f.pp.parent)
        names_path = pw.resolve(f.p['sources']['names'], f.pp.parent)
        e = f.raw[0]; e['production_language'] = 'fr'; e['title_fr'] = 'La porte ouverte'; e.pop('title_en')
        scene = e['scenes'][0]; scene['heading_fr'] = 'INT. APPARTEMENT - JOUR'; scene.pop('title_en')
        first, second, third = scene['beats']
        first.update(fr='Oui. Je suis ici.', delivery_fr='Calme et directe.'); first.pop('en'); first.pop('delivery_en')
        second['fr'] = 'L’écran affiche : Bonjour, Maya.'; second.pop('en')
        third['fr'] = 'Maya écoute près de la porte.'; third.pop('en')
        f.names['a']['name_fr'] = 'Maëlle Hart'
        f.names['a']['voice'] = 'Voix claire et calme.'
        pw.write(source_path, f.raw); pw.write(names_path, f.names)
        intake = make(source_path, f.p['project_id'], 'fr')
        f.p['production_language'] = 'fr'
        f.p['sources']['script'] = pw.ref(source_path, f.pp.parent)
        f.p['sources']['names'] = pw.ref(names_path, f.pp.parent)
        f.p['workflow_intake'] = pw.ref(intake, f.pp.parent)
        f.p['config']['language'] = 'Français'
        f.b['story_units'] = pw.normalize_script(f.raw, f.names, language='fr')
        f.r['voice_routes'][0]['description'] = f.names['a']['voice']
        f.r['voice_routes'][0]['design']['description'] = f.names['a']['voice']
        f.r['voice_routes'][0]['design']['sample_lines'] = ['Bonjour.', 'Je suis ici.', 'Écoute.']
        shot1, shot2 = [event['shots'][0] for event in f.plan['scenes'][0]['events'][:2]]
        shot1['speech'][0]['end'] = len(first['fr'])
        shot2['source_literal_spans'][0]['start'] = second['fr'].index('Bonjour')
        shot2['source_literal_spans'][0]['end'] = len(second['fr'])
        from test_first_draft_cli import synthetic_codes, synthetic_inventory
        synthetic_inventory(f.p, f.b, f.b['coarse_segments'])
        synthetic_codes(f.p, f.r, f.pp.parent)
        f.save()
        f.plan['input_sha256'] = draft.input_subject(f.p, f.r, f.b, f.names)
        pw.write(f.plan_path, f.plan)
        return f, intake

    def test_french_real_compose_compiler_and_html(self):
        f, _ = self.french_project()
        code, context = f.command('compose-context', '--project', str(f.pp))
        self.assertEqual(code, 0, context)
        f.compose()
        text = pw.render_segment(f.p, f.r, f.b, f.b['segments'][0])
        page = fx.compile_export(pw, f.pp)['00_提示词.html']['text']
        for item in ('Oui. Je suis ici.', 'Bonjour, Maya.', 'La porte ouverte', 'INT. APPARTEMENT - JOUR', 'Calme et directe.', 'Maëlle Hart', 'lang="fr"'):
            self.assertIn(item, page)
        self.assertIn('Oui. Je suis ici.', text)
        for item in ('Episodio', 'diálogo', 'lang="es"', 'tone_es', '美国英语'):
            self.assertNotIn(item, page)
        out = f.pp.parent / 'actual_export'; out.mkdir()
        (out / '00_提示词.html').write_bytes(page.encode('utf-8'))
        self.assertEqual(fx.verify_content(pw, f.pp, out), [])
        for unit in f.b['story_units']:
            self.assertNotIn('episode_title_es', unit)
            self.assertNotIn('tone_es', unit)

    def test_mode_order_and_french_code_names(self):
        f, _ = self.french_project()
        e = f.raw[0]; beats = e['scenes'][0]['beats']
        beats.extend([{'type':'vo','speaker':'a','fr':'Je me souviens.','zh':'我记得。'},
                      {'type':'os','speaker':'a','text':'Pourquoi ?', 'zh':'为什么？'}])
        units = pw.normalize_script(f.raw, f.names, language='fr')
        self.assertEqual([u['type'] for u in units], ['dialogue','action','action','vo','os'])
        self.assertEqual([u['text'] for u in units[-2:]], ['Je me souviens.', 'Pourquoi ?'])
        reading = fx.script_reading({'story_units':units, 'segments':[]}, f.names, language='fr')
        html = fx._reading_html(reading, [], f.names, ['01'], language='fr')
        self.assertLess(html.index('Je me souviens.'), html.index('Pourquoi ?'))
        self.assertIn('旁白 / VO', html); self.assertIn('内心声 / OS', html)
        self.assertEqual(pw.reference_text.production_name(f.names['a'], 'fr'), 'Maëlle Hart')
        import image_naming
        self.assertEqual(image_naming.planned_filename({'formal_prompt_code':'C1','short_name':'Maëlle Hart','adopted_character_name':'Maëlle Hart','kind':'character','planned_version':'v01','planned_extension':'.png'}), 'C1_Maëlle Hart_v01.png')

    def test_all_real_creation_gates_and_read_only_old_output(self):
        f, intake = self.french_project()
        original = json.loads(intake.read_text(encoding='utf-8'))
        original['paywall']['status'] = 'pending'
        intake.write_text(json.dumps(original, ensure_ascii=False), encoding='utf-8')
        f.p['workflow_intake'] = pw.ref(intake, f.pp.parent); f.save()
        code, result = f.command('compose-context', '--project', str(f.pp))
        self.assertEqual(code, 1); self.assertIn('PAYWALL_', str(result))
        for command in ('segment-plan', 'production-template', 'code-template', 'appearance-template', 'voice-template'):
            destination = f.pp.parent / (command + '-refused.json')
            option = '--report' if command == 'segment-plan' else '--out'
            code, result = f.command(command, '--project', str(f.pp), option, str(destination))
            self.assertEqual(code, 1, result); self.assertIn('PAYWALL_', str(result)); self.assertFalse(destination.exists())
        with self.assertRaisesRegex(ValueError, 'PAYWALL_'):
            column_patch.plan(pw, f.pp)
        with self.assertRaisesRegex(ValueError, 'PAYWALL_'):
            column_patch.apply(pw, f.pp, 'missing.json')
        with self.assertRaisesRegex(ValueError, 'PAYWALL_'):
            segment_patch.apply(pw, f.pp, 'EP01_A', 'missing.json')
        f.p['_path'] = str(f.pp)
        with self.assertRaisesRegex(ValueError, 'PAYWALL_'):
            draft.compose(f.p, f.r, f.b, f.names, f.plan)
        with self.assertRaisesRegex(ValueError, 'PAYWALL_'):
            draft.prepare_window([], {}, f.names, {}, project=f.p, root=f.pp.parent, resources=f.r, batch=f.b, event={}, previous_camera=None, previous_graphic_frame=None)
        self.assertEqual(pw.read_task(f.pp)[1]['project_id'], f.p['project_id'])
        result = pw.check(f.pp, 'draft')
        self.assertNotIn('PAYWALL_', str(result))

    def test_init_without_intake_only_registers_pending_and_cannot_create(self):
        f = self.f
        incoming = f.root / 'unbound-input'; incoming.mkdir()
        source = incoming / 'source.json'; names = incoming / 'names.json'; assets = incoming / 'assets.json'
        decision = incoming / 'decision.txt'
        pw.write(source, legacy.source('en')); pw.write(names, f.names)
        pw.write(assets, {'protocol':'prompt-assets/1', 'items':[]})
        decision.write_text('SYNTHETIC registration only', encoding='utf-8')
        task = f.root / 'unbound-task'
        code, result = f.command('init', '--speech-output', 'generated/1', '--out', str(task), '--project-id', 'synthetic-new-play',
            '--script', str(source), '--names', str(names), '--assets', str(assets),
            '--decision', str(decision), '--production-language', 'en')
        self.assertEqual(code, 0, result)
        project = task / 'project.json'
        _, p, _, resources, _, batch = pw.read_task(project)
        self.assertNotIn('workflow_intake', p); self.assertEqual(batch['segments'], [])
        self.assertEqual(resources['code_design']['status'], 'pending')
        for command in ('compose-context', 'code-template', 'production-template'):
            out = task / (command + '.json')
            args = [command, '--project', str(project)]
            if command != 'compose-context': args += ['--out', str(out)]
            code, result = f.command(*args)
            self.assertEqual(code, 1, result); self.assertIn('INTAKE_RECORD_REQUIRED', str(result))
            self.assertFalse(out.exists())

    def test_existing_project_can_bind_without_rewriting_batch(self):
        f, intake = self.french_project()
        before = pw.digest(f.bp)
        f.p.pop('workflow_intake'); f.save()
        code, result = f.command('compose-context', '--project', str(f.pp))
        self.assertEqual(code, 1); self.assertIn('INTAKE_RECORD_REQUIRED', str(result))
        code, result = f.command('intake-bind', '--project', str(f.pp), '--workflow-intake', str(intake))
        self.assertEqual(code, 0, result); self.assertEqual(before, pw.digest(f.bp))
        code, result = f.command('compose-context', '--project', str(f.pp))
        self.assertEqual(code, 0, result)

    def test_existing_completed_output_still_compiles_without_intake(self):
        f, _ = self.french_project()
        f.compose()
        f.p.pop('_path', None); f.p.pop('workflow_intake', None); f.save()
        page = fx.compile_export(pw, f.pp)['00_提示词.html']['text']
        out = f.pp.parent / 'old_export'; out.mkdir()
        (out / '00_提示词.html').write_bytes(page.encode('utf-8'))
        self.assertEqual(fx.verify_content(pw, f.pp, out), [])
        self.assertIn('Oui. Je suis ici.', page)

    def test_explicit_handoff_is_not_ignored_for_primary_script(self):
        f, intake = self.french_project()
        f.p['sources']['extraction_handoff'] = pw.ref(intake, f.pp.parent)
        f.save()
        code, result = f.command('compose-context', '--project', str(f.pp))
        self.assertEqual(code, 1, result)
        self.assertIn('INTAKE_RECORD_REQUIRED', str(result))

    def test_primary_script_adapt_still_requires_professional_handoff(self):
        f, intake = self.french_project()
        data = pw.load(intake); data['localization']['mode'] = 'adapt'
        pw.write(intake, data)
        f.p['workflow_intake'] = pw.ref(intake, f.pp.parent); f.save()
        code, result = f.command('compose-context', '--project', str(f.pp))
        self.assertEqual(code, 1); self.assertIn('INTAKE_TEXT_HANDOFF_REQUIRED_OR_CONFLICT', str(result))

    def test_changed_source_and_goal_or_permission_cannot_create(self):
        f, intake = self.french_project()
        for field, value, expected in [('goals',['post'],'GOAL_'), ('authorization', {'actions':[], 'evidence':json.loads(intake.read_text(encoding='utf-8'))['authorization']['evidence']}, 'AUTHORIZATION_')]:
            data = json.loads(intake.read_text(encoding='utf-8')); before = dict(data); data[field] = value
            intake.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
            f.p['workflow_intake'] = pw.ref(intake, f.pp.parent); f.save()
            code, result = f.command('compose-context', '--project', str(f.pp))
            self.assertEqual(code, 1); self.assertIn(expected, str(result))
            intake.write_text(json.dumps(before, ensure_ascii=False), encoding='utf-8')
            f.p['workflow_intake'] = pw.ref(intake, f.pp.parent); f.save()
        source = pw.resolve(f.p['sources']['script'], f.pp.parent)
        source.write_text(source.read_text(encoding='utf-8') + ' ', encoding='utf-8')
        code, result = f.command('compose-context', '--project', str(f.pp))
        self.assertEqual(code, 1); self.assertIn('INTAKE_FILE_CHANGED', str(result))

if __name__ == '__main__': unittest.main()
