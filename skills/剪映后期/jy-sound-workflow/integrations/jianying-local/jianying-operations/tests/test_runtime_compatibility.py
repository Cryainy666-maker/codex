import argparse
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest
import uuid

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'server'))
import engine
spec=importlib.util.spec_from_file_location('compat_draft',ROOT/'skills/jianying-draft-editor/scripts/draft_ops.py')
draft=importlib.util.module_from_spec(spec)
spec.loader.exec_module(draft)


class Compatibility(unittest.TestCase):
    def test_asr_numpy_scalars_do_not_break_evidence_json(self):
        import numpy as np
        words=engine._clean_words([
            {'raw':'Stay,','start':np.float32(.1),'end':np.float32(.5),'probability':np.float32(.9)},
            {'raw':'right','start':np.float32(.8),'end':np.float32(1),'probability':np.float32(.8)},
            {'raw':'here.','start':np.float32(1),'end':np.float32(1.4),'probability':np.float32(.9)}])
        engine._align_script(words,[{'speaker':'Noah','text':'Stay, right here.'}],engine.DEFAULTS)
        json.dumps({'words':words})
        self.assertIs(type(words[0]['start']),float)
        self.assertIs(type(words[0]['boundary']),bool)

    def test_missing_fps_allows_inspection_and_never_adds_field(self):
        with tempfile.TemporaryDirectory() as directory:
            base=Path(directory);project=base/'project';project.mkdir()
            doc={'id':str(uuid.uuid4()).upper(),'duration':5_000_000,'tracks':[],'materials':{},'canvas_config':{'width':480,'height':854},'manual_unknown':{'keep':True}}
            original=draft.encoded(doc);(project/'draft_content.json').write_bytes(original)
            args=argparse.Namespace(project=str(project),timeline_id=None,fps=None,out=None)
            inspected=draft.inspect_project(args,{})
            self.assertIsNone(inspected['fps'])
            self.assertEqual(inspected['fps_source'],'unresolved')
            self.assertEqual(inspected['fps_candidates'],[])
            args.fps=30
            self.assertEqual(draft.inspect_project(args,{})['fps'],30)
            style=base/'style.json';draft.save(style,{'material_template':{'content':json.dumps({'text':'','styles':[{'range':[0,0],'size':9}]})},'segment_template':{'clip':{'transform':{'y':-.4}},'extra_material_refs':[]},'referenced_materials':{}})
            srt=base/'captions.srt';srt.write_text('1\n00:00:01,000 --> 00:00:02,000\nStay right here\n',encoding='utf8')
            staged=base/'prepared';args.out=str(staged);args.srt=str(srt);args.style=str(style);args.font=None;args.track_name='test captions';args.offset=0
            manifest=draft.prepare_subtitles(args,{})
            self.assertEqual(manifest['fps'],30)
            self.assertEqual(manifest['fps_source'],'override')
            self.assertNotIn('fps',draft.read_json(staged/'candidate.json'))
            draft.apply(argparse.Namespace(prepared=str(staged)),{})
            actual=draft.read_json(project/'draft_content.json')
            self.assertNotIn('fps',actual)
            self.assertEqual(actual['manual_unknown'],doc['manual_unknown'])
            draft.restore(argparse.Namespace(prepared=str(staged)),{})
            self.assertEqual((project/'draft_content.json').read_bytes(),original)

    def test_explicit_fps_cannot_override_a_declared_rate(self):
        with self.assertRaises(draft.DraftError):draft.resolve_fps({'fps':24},30)

    def test_video_time_grid_reports_ambiguous_rates_and_rejects_mismatch(self):
        segments=[]
        for index in range(5):
            start=round(index*1_000_000/30)
            end=round((index+1)*1_000_000/30)
            segments.append({'target_timerange':{'start':start,'duration':end-start}})
        doc={'tracks':[{'type':'video','segments':segments}]}
        self.assertEqual(draft.fps_candidates(doc),[30,60])
        self.assertEqual(draft.resolve_fps(doc,'30'),(30.0,'override'))
        with self.assertRaises(draft.DraftError):draft.resolve_fps(doc,'24')


if __name__=='__main__':unittest.main()
