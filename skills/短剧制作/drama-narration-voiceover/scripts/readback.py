"""Compare the selected WAV with its adopted sentence. Only a listener judges delivery."""
import argparse
from collections import Counter
from difflib import SequenceMatcher
import hashlib
import json
from pathlib import Path
import re
import sys
import unicodedata
import wave

from narration import audio as inspect_audio, read as load_json, sha as file_sha


WORDS = re.compile(r"[+−-]?\d+(?:[.,:/-]\d+)*|[^\W_]+(?:'[^\W_]+)*|[%€£$]", re.UNICODE)
NEGATIONS = set("no not never neither nor nothing without ningún ninguna ninguno nunca jamás ni nada nadie sin tampoco".split())
NUMBERS = set(("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
               "seventeen eighteen nineteen twenty thirty forty fifty sixty seventy eighty ninety hundred thousand million "
               "cero un uno una dos tres cuatro cinco seis siete ocho nueve diez once doce trece catorce quince dieciséis "
               "diecisiete dieciocho diecinueve veinte treinta cuarenta cincuenta sesenta setenta ochenta noventa cien "
               "ciento cientos mil millón millones").split())


def word_forms(text):
    clean = unicodedata.normalize('NFC', text).translate(str.maketrans({"’": "'", "‘": "'", "ʼ": "'", "−": "-"}))
    return WORDS.findall(clean)


def differences(expected, transcript):
    original = word_forms(expected)
    heard = word_forms(transcript)
    left, right = [w.casefold() for w in original], [w.casefold() for w in heard]
    changes = []
    for edit, a, b, c, d in SequenceMatcher(None, left, right, autojunk=False).get_opcodes():
        if edit == 'equal':
            continue
        tokens = left[a:b] + right[c:d]
        flags = []
        if any(w in NEGATIONS or w.endswith("n't") or w in ("cannot", "won't", "can't") for w in tokens):
            flags.append('negation')
        if any(w[:1].isdigit() or w.lstrip('+-')[:1].isdigit() or w in NUMBERS or w.startswith('veinti') for w in tokens):
            flags.append('number')
        if any("'" in w for w in tokens):
            flags.append('apostrophe_or_contraction')
        if edit == 'replace' and any(w[:1].isupper() and (a + i > 0 or w.casefold() not in
                ('the','a','an','i','he','she','it','we','they','no','el','la','los','las','yo','un','una'))
                for i, w in enumerate(original[a:b])):
            flags.append('possible_name')
        if edit == 'replace' and any(unicodedata.combining(ch) for w in tokens
                                      for ch in unicodedata.normalize('NFD', w)):
            flags.append('check_accent_or_spelling')
        if b == len(left) and d == len(right):
            flags.append('sentence_end')
        if edit == 'insert' and right[c:d] and (right[max(0, c-(d-c)):c] == right[c:d] or right[d:d+(d-c)] == right[c:d]):
            flags.append('repetition')
        changes.append({'kind': edit, 'expected': ' '.join(original[a:b]), 'heard': ' '.join(heard[c:d]),
                        'expected_word_range': [a,b], 'heard_word_range': [c,d], 'flags': flags})
    return changes


def sha(data):
    return hashlib.sha256(data).hexdigest()


def review_key(project, row, wav_sha256):
    binding = [project, row['id'], row.get('unit_id'), row.get('source_range'), row.get('speaker_ids'),
               row['language'], sha(row['text'].encode('utf-8')), wav_sha256]
    if row.get('sources'):
        binding.append([row.get('episode'),row.get('segment'),row['sources']])
    return sha(json.dumps(binding, ensure_ascii=False, separators=(',',':')).encode('utf-8'))


def local_engine(model_dir):
    if model_dir is None:
        raise ValueError('未指定本地转写模型')
    path = Path(model_dir).resolve()
    if not all((path / name).is_file() for name in ('model.bin', 'config.json', 'tokenizer.json')):
        raise ValueError('本地模型文件不全')
    from faster_whisper import WhisperModel
    model = WhisperModel(str(path), local_files_only=True, device='cpu', compute_type='int8')

    def transcribe(audio, language):
        if language != 'en' and not model.model.is_multilingual:
            raise ValueError('该本地模型只支持英语')
        options = dict(language=language, beam_size=5, condition_on_previous_text=False,
                       vad_filter=False, word_timestamps=True)
        try:
            segments, _ = model.transcribe(str(audio), **options)
        except TypeError as exc:
            if 'metadata_errors' not in str(exc) or 'unexpected keyword' not in str(exc):
                raise
            # PyAV 19 removed the argument used by faster-whisper 1.2 during decoding.
            import av
            import numpy as np
            resampler = av.AudioResampler(format='flt', layout='mono', rate=16000)
            samples = []
            with av.open(str(audio), mode='r') as media:
                for frame in media.decode(audio=0):
                    samples.extend(f.to_ndarray().ravel() for f in resampler.resample(frame))
                samples.extend(f.to_ndarray().ravel() for f in resampler.resample(None))
            if not samples:
                raise ValueError('音频解码后为空')
            segments, _ = model.transcribe(np.concatenate(samples), **options)
        parts, uncertain = [], []
        for seg in segments:
            parts.append(seg.text.strip())
            if seg.avg_logprob < -1 or seg.no_speech_prob > .6:
                uncertain.append({'start': seg.start, 'end': seg.end, 'heard': seg.text.strip()})
            else:
                uncertain.extend({'start': w.start, 'end': w.end, 'heard': w.word.strip()}
                                 for w in (seg.words or []) if w.probability < .5)
        return ' '.join(parts), uncertain
    return transcribe


def index_rows(doc, protocol):
    if not isinstance(doc, dict) or doc.get('protocol') != protocol or not isinstance(doc.get('rows'), list):
        raise ValueError('不支持的表或回执格式：' + protocol)
    rows = {}
    for row in doc['rows']:
        key = row.get('id') if isinstance(row, dict) else None
        if not isinstance(key, str) or not key.strip() or key in rows:
            raise ValueError('句子编号缺失或重复')
        rows[key] = row
    return rows


def review_table(table_path, model_dir=None, human=None, *, transcribe=None, ids=None):
    table = load_json(table_path)
    rows = index_rows(table, 'narration-edit/1')
    project = table.get('project_id')
    if not isinstance(project, str) or not project.strip():
        raise ValueError('剪辑表缺少项目编号')
    listeners = index_rows(human, 'narration-listening/1') if human is not None else {}
    if human is not None and (human.get('project_id') != project or set(listeners) - rows.keys()):
        raise ValueError('人工复听回执与项目或句子编号不符')
    if ids:
        missing = set(ids) - rows.keys()
        if missing:
            raise ValueError('剪辑表找不到指定句子：' + ', '.join(sorted(missing)))
        rows = {key: row for key, row in rows.items() if key in ids}
    engine_error = None
    result = []
    for key, row in rows.items():
        expected, language = row.get('text'), row.get('language')
        if not isinstance(expected, str) or not expected.strip() or not isinstance(language, str) or not language.strip():
            raise ValueError(f'{key} 缺少原文或朗读语种')
        ref = {k: row.get(k) for k in ('id','episode','unit_id','source_range','source_pointer','speaker_ids','language','text')}
        ref.update(text_sha256=sha(expected.encode()), wav_sha256=row.get('wav_sha256'),
                   status='audio_unavailable', issues=[])
        result.append(ref)
        wav = row.get('wav')
        if not isinstance(wav, str) or not wav.strip():
            ref['issues'].append({'code':'missing_wav'})
            continue
        path = (Path(table_path).resolve().parent / wav).resolve()
        try:
            actual = inspect_audio(path)['wav_sha256']
            if actual != ref['wav_sha256']:
                ref['issues'].append({'code':'wav_hash_mismatch'})
                continue
        except (OSError, ValueError, wave.Error, EOFError) as exc:
            ref['issues'].append({'code':'unreadable_wav','detail':str(exc)})
            continue
        ref['review_key'] = review_key(project, row, actual)
        ref['status'] = 'needs_listening'
        base_language = language.lower().split('-')[0]
        if base_language not in ('en','es'):
            ref['issues'].append({'code':'language_requires_listener'})
        else:
            if transcribe is None and engine_error is None:
                try:
                    transcribe = local_engine(model_dir)
                except (ImportError, OSError, ValueError, RuntimeError) as exc:
                    engine_error = str(exc)
            if engine_error is not None:
                ref['issues'].append({'code':'local_asr_unavailable','detail':engine_error})
            else:
                try:
                    transcript, uncertain = transcribe(path, base_language)
                    ref['transcript'] = transcript
                    if not word_forms(transcript):
                        ref['issues'].append({'code':'no_recognized_words'})
                    for change in differences(expected, transcript):
                        ref['issues'].append({'code':'words_differ', **change})
                    if uncertain:
                        ref['issues'].append({'code':'uncertain_transcription','parts':uncertain})
                    if not ref['issues']:
                        ref['status'] = 'transcript_match'
                except (OSError, TypeError, ValueError, RuntimeError) as exc:
                    ref['issues'].append({'code':'transcription_failed','detail':str(exc)})
        listener = listeners.get(key)
        if listener:
            if listener.get('review_key') != ref['review_key']:
                ref['issues'].append({'code':'stale_listening_record'})
            elif (listener.get('verdict') not in ('match','mismatch') or
                  not all(isinstance(listener.get(k),str) and listener[k].strip() for k in ('reviewer','note'))):
                raise ValueError(f'{key} 的复听结论、复听人或说明缺失')
            else:
                ref['human'] = {k:listener[k] for k in ('verdict','reviewer','note')}
                if 'quality_verdict' in listener:
                    if listener['quality_verdict'] not in ('pass','fail') or not str(listener.get('quality_note') or '').strip():
                        raise ValueError(f'{key} 的音质复核需要 pass/fail 及说明')
                    ref['human'].update(quality_verdict=listener['quality_verdict'], quality_note=listener['quality_note'])
                ref['status'] = 'human_' + listener['verdict']
        try:
            stable = file_sha(path) == actual
        except OSError:
            stable = False
        if not stable:
            ref['status'] = 'audio_unavailable'
            ref.pop('review_key', None)
            ref.pop('human', None)
            ref['issues'].append({'code':'audio_changed_during_review'})
    return {'protocol':'narration-readback/1','project_id':project,'input_sha256':table.get('input_sha256'),
            'script_sha256':table.get('script_sha256'),'model':str(model_dir) if model_dir else None,
            'counts':dict(Counter(row['status'] for row in result)),'rows':result}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--table', required=True, type=Path)
    parser.add_argument('--model', type=Path, help='installed multilingual faster-whisper model directory')
    parser.add_argument('--human', type=Path, help='narration-listening/1 JSON with verdict, reviewer and note')
    parser.add_argument('--id', action='append', help='check just this sentence; may be repeated')
    parser.add_argument('--output', type=Path, help='new report file (default: stdout)')
    args = parser.parse_args(argv)
    try:
        if args.output is not None and args.output.exists():
            raise ValueError('回读报告文件已存在，请给本次报告新文件名')
        report = review_table(args.table, args.model, load_json(args.human) if args.human else None, ids=args.id)
        content = json.dumps(report, ensure_ascii=False, indent=2)
        if args.output:
            with args.output.open('x', encoding='utf-8') as stream:
                stream.write(content+'\n')
        else:
            print(content)
        return 0
    except (OSError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
