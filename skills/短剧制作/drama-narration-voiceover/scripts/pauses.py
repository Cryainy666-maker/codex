"""Find long pauses in a local original WAV. Only explicitly selected silent frames can be removed."""
import argparse
from decimal import Decimal, InvalidOperation, ROUND_FLOOR, ROUND_HALF_UP
import errno
import hashlib
import json
import math
import os
from pathlib import Path
import struct
import sys
import tempfile


WINDOW_MS = 10
MIN_PAUSE_MS = 900
KEEP_EDGE_MS = 220
MIN_REMOVABLE_MS = 100
TARGET_KEEP_EDGE_MS = 150
TARGET_MIN_PAUSE_MS = 2 * TARGET_KEEP_EDGE_MS + MIN_REMOVABLE_MS
QUIET_DBFS = -60
ROOM_RMS_DBFS = -66
# Allow the small window-to-window variation of a steady noise floor.
ROOM_DRIFT = 10 ** (2.5 / 20)
MARKER = b'nvCP'


def _read(path):
    raw = path.read_bytes()
    if raw[:4] != b'RIFF' or raw[8:12] != b'WAVE' or len(raw) < 12:
        raise ValueError('需要标准 RIFF/WAVE 文件')
    end = 8 + int.from_bytes(raw[4:8], 'little')
    if end != len(raw):
        raise ValueError('WAV 长度与文件内容不符')
    fmt = samples = None
    pos = 12
    while pos < end:
        if pos + 8 > end:
            raise ValueError('WAV 区块头残缺')
        tag, size = struct.unpack_from('<4sI', raw, pos)
        pos += 8
        if pos + size > end:
            raise ValueError('WAV 区块残缺')
        if tag == MARKER:
            raise ValueError('这是紧凑派生版，请选择对应的原始 WAV')
        if tag == b'fmt ':
            if fmt is not None:
                raise ValueError('音频格式区块重复')
            fmt = raw[pos:pos + size]
        if tag == b'data':
            if samples is not None:
                raise ValueError('需要单个连续音频区块')
            samples = memoryview(raw)[pos:pos + size]
        pos += size + (size % 2)
        # Some PCM writers omit padding after the final odd-length data chunk.
        if pos == end + 1 and tag == b'data':
            break
        if pos > end:
            raise ValueError('WAV 区块对齐错误')
    if fmt is None or len(fmt) < 16 or not samples:
        raise ValueError('缺少 WAV 格式或有效音频')
    codec, channels, rate, byte_rate, alignment, bits = struct.unpack_from('<HHIIHH', fmt)
    if codec == 0xfffe and len(fmt) >= 40 and fmt[26:40] == bytes.fromhex('000000001000800000aa00389b71'):
        codec = int.from_bytes(fmt[24:26], 'little')
    if not ((codec == 1 and bits in (8, 16, 24, 32)) or (codec == 3 and bits in (32, 64))):
        raise ValueError('支持整数 PCM 或 IEEE 浮点 WAV')
    if not (channels > 0 and rate > 0 and alignment == channels * (bits // 8)
            and byte_rate == rate * alignment and len(samples) % alignment == 0):
        raise ValueError('WAV 声道或采样帧长度无效')
    return fmt, samples, codec, bits, channels, rate, alignment, hashlib.sha256(raw).hexdigest()


def _levels(data, codec, bits, channels):
    if codec == 1 and bits == 8:
        numbers = (sample - 128 for sample in data)
    elif codec == 1 and bits == 24:
        numbers = (int.from_bytes(data[i:i+3], 'little', signed=True) for i in range(0, len(data), 3))
    else:
        form = {16: 'h', 32: 'i'}[bits] if codec == 1 else {32: 'f', 64: 'd'}[bits]
        numbers = (x[0] for x in struct.iter_unpack('<' + form, data))
    peak = 0
    energy = [0] * channels
    for i, value in enumerate(numbers):
        if codec == 3 and not math.isfinite(value):
            raise ValueError('浮点 WAV 含无效采样')
        peak = max(peak, abs(value))
        energy[i % channels] += value * value
    count = len(data) // ((bits // 8) * channels)
    scale = 1 if codec == 3 else 1 << (bits - 1)
    return peak / scale, [math.sqrt(total / count) / scale for total in energy]


def _runs(windows):
    start = None
    for left, right, include in windows:
        if include and start is None:
            start = left
        if start is not None and not include:
            yield start, left
            start = None
    if start is not None:
        yield start, right


def _span(a, b, rate):
    return dict(start_seconds=round(a / rate, 9), end_seconds=round(b / rate, 9),
                start_frame=a, end_frame=b)


def _reviewable_noise(windows, rate, pad):
    # Include silent windows when measuring the floor: a breath in otherwise
    # digital silence must not establish its own baseline.
    floors = [sorted(values)[len(values)//4] for values in zip(*(row[3] for row in windows))]
    limit = 10 ** (ROOM_RMS_DBFS / 20)
    stable = ((a, b, peak > 0 and all(floor / ROOM_DRIFT <= rms <= min(limit, floor * ROOM_DRIFT)
                                      for rms, floor in zip(levels, floors)))
              for a, b, peak, levels in windows)
    return [_span(a + pad, b - pad, rate) for a, b in _runs(stable)
            if (b-a) * 1000 >= MIN_PAUSE_MS * rate and b-a > 2*pad]


def _analyze(path, audio, *, timed=False):
    _, samples, codec, bits, channels, rate, align, digest = audio
    frames = len(samples) // align
    step = max(1, round(rate * WINDOW_MS / 1000))
    quiet = 10 ** (QUIET_DBFS / 20)
    windows = [(a, min(a + step, frames), *_levels(samples[a*align:min(a + step, frames)*align], codec, bits, channels))
               for a in range(0, frames, step)]
    edge_ms = TARGET_KEEP_EDGE_MS if timed else KEEP_EDGE_MS
    min_pause_ms = TARGET_MIN_PAUSE_MS if timed else MIN_PAUSE_MS
    pad = math.ceil(rate * edge_ms / 1000)
    room_pad = math.ceil(rate * KEEP_EDGE_MS / 1000)
    min_remove = math.ceil(rate * MIN_REMOVABLE_MS / 1000)
    silent = iter(_runs((a, b, peak == 0) for a, b, peak, _ in windows))
    zeros = next(silent, None)
    pauses = []
    saved = reviewed_savings = 0
    audible = any(peak > quiet for _, _, peak, _ in windows)
    for a, b in _runs((a, b, peak <= quiet) for a, b, peak, _ in windows):
        if (b - a) * 1000 < rate * min_pause_ms:
            continue
        cuts = []
        while zeros and zeros[0] < b:
            # Leave room for the start/end of each sound, including quiet breaths inside a pause.
            lo, hi = max(a, zeros[0]) + pad, min(b, zeros[1]) - pad
            if audible and hi - lo >= min_remove:
                cuts.append(_span(lo, hi, rate))
                saved += hi - lo
            zeros = next(silent, None)
        room = _reviewable_noise(windows[a//step:(b+step-1)//step], rate, room_pad) if audible else []
        room_frames = sum(c['end_frame']-c['start_frame'] for c in room)
        reviewed_savings += room_frames
        position = 'entire_file' if a == 0 and b == frames else 'leading' if a == 0 else 'trailing' if b == frames else 'internal'
        pauses.append(dict(**_span(a, b, rate), duration_seconds=round((b-a)/rate, 9),
                           position=position, removable_ranges=cuts, reviewable_room_tone_ranges=room,
                           reviewed_room_tone_saving_seconds=round(room_frames/rate, 9),
                           potential_saving_seconds=round(sum(c['end_frame']-c['start_frame'] for c in cuts)/rate, 9)))
    return dict(protocol='narration-pauses/1', source_wav=str(path), source_sha256=digest,
                channels=channels, sample_rate=rate, source_frames=frames, source_seconds=round(frames/rate, 9),
                quiet_peak_dbfs=QUIET_DBFS, min_pause_seconds=min_pause_ms/1000,
                reviewed_room_tone_max_rms_dbfs=ROOM_RMS_DBFS,
                reviewed_room_tone_saving_seconds=round(reviewed_savings/rate, 9),
                kept_seconds_each_side=edge_ms/1000, pauses=pauses,
                status='analyzed' if audible else 'quiet_entire_file',
                potential_saving_seconds=round(saved / rate, 9))


def _selected(values, report, reviewed_room_tone):
    if not values:
        raise ValueError('请选择原版中要收短的具体时间范围')
    options = [span for p in report['pauses'] for span in p['removable_ranges']]
    room = [span for p in report['pauses'] for span in p['reviewable_room_tone_ranges']]
    cuts = []
    for value in values:
        try:
            lo, hi = (Decimal(part) for part in value.split(':'))
            if not (lo.is_finite() and hi.is_finite() and 0 <= lo < hi <= Decimal(report['source_frames']) / report['sample_rate']):
                raise ValueError
            a, b = (int((x * report['sample_rate']).to_integral_value(rounding=ROUND_HALF_UP)) for x in (lo, hi))
        except (InvalidOperation, ValueError, ArithmeticError):
            raise ValueError('时间范围请写为起秒:止秒，并使用原始 WAV 的时间') from None
        mode = 'digital_silence'
        if a >= b:
            raise ValueError('所选范围不足一个采样帧')
        if not any(c['start_frame'] <= a and b <= c['end_frame'] for c in options):
            if not reviewed_room_tone or not any(c['start_frame'] <= a and b <= c['end_frame'] for c in room):
                raise ValueError('范围须落在数字静音内，或明确复听并选定可收短的稳定底噪，保留弱音和两端留白')
            mode = 'reviewed_room_tone'
        cuts.append((a, b, mode))
    cuts.sort()
    if any(left[1] > right[0] for left, right in zip(cuts, cuts[1:])):
        raise ValueError('选段有重叠或重复')
    return cuts


def _chunk(tag, payload):
    return tag + struct.pack('<I', len(payload)) + payload + (b'\0' if len(payload) % 2 else b'')


def _compact(source, output, intervals):
    fmt, samples, codec, _, _, rate, align, digest = source
    cursor = 0
    parts = []
    for a, b, mode in intervals:
        parts.append(samples[cursor:a*align])
        cursor = b*align
    parts.append(samples[cursor:])
    data = b''.join(parts)
    frames = len(data) // align
    chunks = _chunk(b'fmt ', fmt)
    if codec == 3:
        chunks += _chunk(b'fact', struct.pack('<I', frames))
    chunks += _chunk(MARKER, b'narration-compact/1 ' + digest.encode('ascii')) + _chunk(b'data', data)
    wav = b'RIFF' + struct.pack('<I', len(chunks) + 4) + b'WAVE' + chunks
    return wav, dict(protocol='narration-compact/1', output_wav=str(output),
                     output_sha256=hashlib.sha256(wav).hexdigest(), actual_seconds=round(frames/rate, 9),
                     output_frames=frames, saved_seconds=round(sum(b-a for a,b,_ in intervals)/rate, 9),
                     cuts=[dict(_span(a,b,rate), mode=mode) for a,b,mode in intervals])


def _publish(path, data):
    fd, name = tempfile.mkstemp(dir=path.parent)
    temp = Path(name)
    try:
        with os.fdopen(fd, 'wb') as stage:
            stage.write(data)
        try:
            os.link(temp, path)
        except OSError as exc:
            if exc.errno not in (errno.EPERM, errno.ENOSYS, errno.EOPNOTSUPP) and getattr(exc, 'winerror', None) not in (1, 50):
                raise
            # FAT/exFAT can create a new exclusive file but cannot hard-link it.
            with path.open('xb') as out:
                try:
                    out.write(data)
                except OSError:
                    out.close()
                    path.unlink()
                    raise
    finally:
        temp.unlink(missing_ok=True)


def _target_check(result, target_seconds):
    rate = result['sample_rate']
    try:
        seconds = Decimal(str(target_seconds))
        if not seconds.is_finite() or seconds <= 0 or not math.isfinite(float(seconds)):
            raise ValueError
        limit = int((seconds * rate).to_integral_value(rounding=ROUND_FLOOR))
    except (InvalidOperation, ValueError, ArithmeticError):
        raise ValueError('目标秒数须为有限的正数') from None

    source = result['source_frames']
    digital = sum(cut['end_frame'] - cut['start_frame'] for pause in result['pauses']
                  for cut in pause['removable_ranges'])
    room = sum(cut['end_frame'] - cut['start_frame'] for pause in result['pauses']
               for cut in pause['reviewable_room_tone_ranges'])
    if result['status'] == 'quiet_entire_file':
        status = 'no_audible_recording'
    elif source <= limit:
        status = 'within_target'
    elif source - digital <= limit:
        status = 'digital_silence_candidates_may_fit'
    elif source - digital - room <= limit:
        status = 'reviewed_room_tone_needed'
    else:
        status = 'pause_candidates_insufficient'
    timing = dict(target_seconds=float(seconds), needed_saving_seconds=round(max(0, source/rate - float(seconds)), 9),
                  remaining_if_all_digital_cuts_seconds=round((source-digital)/rate, 9), status=status)
    return limit, timing


def run(command, wav, *, ranges=(), output=None, report=None, expected_sha256=None,
        reviewed_room_tone=False, target_seconds=None):
    original = Path(wav).resolve(strict=True)
    report_path = Path(report).resolve() if report else None
    destination = Path(output).resolve() if output else None
    if command not in ('analyze','compact') or (command == 'compact') != bool(destination):
        raise ValueError('请选择分析，或明确提供紧凑版的新 WAV 路径')
    paths = [p for p in (report_path, destination) if p is not None]
    if len(paths) != len(set(paths)) or any(p == original or p.exists() for p in paths):
        raise ValueError('输出必须为独立的新文件，原版和已有文件都会保留')
    if destination and destination.suffix.lower() != '.wav':
        raise ValueError('紧凑版使用新的 .wav 文件名')
    audio = _read(original)
    result = _analyze(original, audio, timed=target_seconds is not None)
    timing = _target_check(result, target_seconds) if target_seconds is not None else None
    if expected_sha256 is not None and result['source_sha256'] != expected_sha256.lower():
        raise ValueError('原 WAV 指纹已变，请重新分析当前原版')
    if destination:
        cuts = _selected(ranges, result, reviewed_room_tone)
        content, receipt = _compact(audio, destination, cuts)
        if timing and receipt['output_frames'] > timing[0]:
            raise ValueError(f"收停顿后仍有 {receipt['actual_seconds']:g} 秒，超过目标 {timing[1]['target_seconds']:g} 秒")
        result = {key: result[key] for key in ('source_wav','source_sha256','source_seconds','source_frames','sample_rate','channels')} | receipt
    if timing:
        result['target_window'] = timing[1]
        if destination:
            result['target_window'].update(status='within_target', compact_seconds=result['actual_seconds'])
    if hashlib.sha256(original.read_bytes()).hexdigest() != result['source_sha256']:
        raise ValueError('读取期间原 WAV 已变，请重新分析')
    if destination:
        _publish(destination, content)
    if report_path:
        try:
            _publish(report_path, (json.dumps(result, ensure_ascii=False, indent=2) + '\n').encode('utf8'))
        except OSError:
            if destination and hashlib.sha256(destination.read_bytes()).hexdigest() == result['output_sha256']:
                destination.unlink()
            raise
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    for verb in ('analyze', 'compact'):
        options = commands.add_parser(verb)
        options.add_argument('--wav', required=True)
        options.add_argument('--report')
        options.add_argument('--target-seconds', help='可用秒数，仅启用有明确目标的分析或裁剪')
        options.add_argument('--expect-sha256')
        if verb == 'compact':
            options.add_argument('--output', required=True)
            options.add_argument('--range', action='append', required=True, metavar='START:END', dest='ranges')
            options.add_argument('--reviewed-room-tone', action='store_true',
                                 help='Use explicitly selected, already listened-to stable low noise ranges')
    args = parser.parse_args(argv)
    try:
        result = run(args.command, args.wav, ranges=getattr(args, 'ranges', ()), output=getattr(args, 'output', None),
                     report=args.report, expected_sha256=args.expect_sha256,
                     reviewed_room_tone=getattr(args, 'reviewed_room_tone', False), target_seconds=args.target_seconds)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except (ValueError, OSError, struct.error) as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())

