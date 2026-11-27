#!/usr/bin/env python3
"""Diagnose one draft FILE using separate copies. Never installs or opens it in Jianying."""
from __future__ import annotations

import argparse
import copy
import ctypes
import hashlib
import importlib.util
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile


class CheckFailure(Exception):
    def __init__(self, code, returncode=None):
        self.code, self.returncode = code, returncode


MISSING_VOLUME = object()


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def inside(child, parent):
    try:
        child.relative_to(parent)
        return True
    except ValueError:
        return False


def draft_root(source):
    root = source.parent
    for parent in source.parents:
        if (parent / 'draft_info.json').is_file() or (parent / 'draft_content.json').is_file():
            root = parent
    return root


def version_of_exe(exe):
    if sys.platform != 'win32':
        return None
    try:
        version = ctypes.WinDLL('version', use_last_error=True)
        version.GetFileVersionInfoSizeW.argtypes = [ctypes.c_wchar_p, ctypes.POINTER(ctypes.c_uint32)]
        version.GetFileVersionInfoSizeW.restype = ctypes.c_uint32
        version.GetFileVersionInfoW.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p]
        version.GetFileVersionInfoW.restype = ctypes.c_int
        version.VerQueryValueW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(ctypes.c_uint32)]
        version.VerQueryValueW.restype = ctypes.c_int
        size = version.GetFileVersionInfoSizeW(str(exe), None)
        if not size:
            return None
        data = ctypes.create_string_buffer(size)
        ptr, length = ctypes.c_void_p(), ctypes.c_uint32()
        if not version.GetFileVersionInfoW(str(exe), 0, size, data):
            return None
        if not version.VerQueryValueW(data, '\\', ctypes.byref(ptr), ctypes.byref(length)) or length.value < 16:
            return None
        fields = ctypes.cast(ptr, ctypes.POINTER(ctypes.c_uint32))
        if fields[0] != 0xFEEF04BD:
            return None
        ms, ls = fields[2], fields[3]
        return f'{ms >> 16}.{ms & 65535}.{ls >> 16}.{ls & 65535}'
    except (OSError, AttributeError, ValueError):
        return None


def _pairs(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError('duplicate key')
        result[key] = value
    return result


def read_json(path):
    def no_constant(_):
        raise ValueError('invalid numeric constant')
    obj = json.loads(path.read_bytes().decode('utf-8-sig'), object_pairs_hook=_pairs, parse_constant=no_constant)
    if not isinstance(obj, dict):
        raise ValueError('draft root must be object')
    return obj


def canonical(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)


def run_codec(helper, install, mode, source, output, timeout):
    if output.exists() or source.resolve() == output.resolve():
        raise CheckFailure('CODEC_OUTPUT_NOT_FRESH')
    try:
        result = subprocess.run(
            [sys.executable, '-X', 'utf8', '-B', str(helper), mode, str(source), str(output), '--jy-install-dir', str(install)],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=timeout, check=False,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
        )
    except subprocess.TimeoutExpired:
        raise CheckFailure('CODEC_TIMEOUT')
    except OSError:
        raise CheckFailure('CODEC_START_FAILED')
    if result.returncode != 0:
        raise CheckFailure('CODEC_EXIT_NONZERO', result.returncode)
    if not output.is_file() or output.stat().st_size == 0:
        raise CheckFailure('CODEC_OUTPUT_MISSING')


def select_audio(document):
    tracks = document.get('tracks')
    if not isinstance(tracks, list):
        raise CheckFailure('NO_AUDIO_VOLUME_SEGMENT')
    for ti, track in enumerate(tracks):
        if not isinstance(track, dict) or track.get('type') != 'audio' or not isinstance(track.get('segments'), list):
            continue
        for si, segment in enumerate(track['segments']):
            if not isinstance(segment, dict):
                continue
            # Native default is 1; retain absence so the scope check restores the original object.
            if 'volume' not in segment:
                return ti, si, MISSING_VOLUME
            value = segment['volume']
            if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value):
                return ti, si, value
    raise CheckFailure('NO_AUDIO_VOLUME_SEGMENT')


def recovery_module():
    path = Path(__file__).with_name('recover_codec.py')
    spec = importlib.util.spec_from_file_location('diagnostic_official_codec_recovery', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def diagnose(install_arg, draft_arg, output_arg, helper_arg, expected_version='11.7', timeout=60, codec_dir=None):
    report = {
        'schema_version': 1, 'status': 'FAILED', 'error': None,
        'evidence': {}, 'checks': {},
        'scope': 'single_draft_file_copy',
        'jianying_reopen': 'NOT_TESTED', 'compatibility_11_7': 'NOT_VERIFIED',
        'disclosure': 'Result and stdout contain no draft text or original paths; local copies can contain project data.',
    }
    output = source = None
    source_before = None
    runtime_paths = {}
    recovered = None
    codec_manifest = codec_files = None
    try:
        if sys.platform != 'win32' or ctypes.sizeof(ctypes.c_void_p) != 8:
            raise CheckFailure('REQUIRES_WINDOWS_64BIT_PYTHON')
        try:
            source = Path(draft_arg).resolve(strict=True)
            helper = Path(helper_arg).resolve(strict=True)
            install = Path(install_arg).resolve(strict=True)
            output_input = Path(output_arg)
            output = output_input.parent.resolve(strict=True) / output_input.name
        except (OSError, RuntimeError, ValueError):
            raise CheckFailure('INPUT_OR_OUTPUT_PARENT_MISSING')
        dll, exe = install / 'videoeditor.dll', install / 'JianyingPro.exe'
        if not source.is_file() or not helper.is_file() or not install.is_dir() or not dll.is_file() or not exe.is_file():
            raise CheckFailure('REQUIRED_FILE_MISSING')
        codec_install = install
        if codec_dir is not None:
            try:
                recovered = recovery_module()
                codec_manifest = recovered.load_manifest()
                codec_install = recovered.checked_path(codec_dir, exists=True)
                codec_files = recovered.verify_runtime(codec_install, codec_manifest)
                dll = codec_install / 'videoeditor.dll'
            except (OSError, RuntimeError, ValueError, TypeError, KeyError, ImportError):
                raise CheckFailure('CODEC_RUNTIME_INVALID')
        if not output_input.name or output.exists() or output_input.is_symlink():
            raise CheckFailure('OUTPUT_ALREADY_EXISTS_OR_INVALID')
        if inside(output, draft_root(source)) or inside(source, output) or inside(output, install) or inside(install, output) or inside(helper, output):
            raise CheckFailure('INPUT_OUTPUT_OVERLAP')
        if inside(output, codec_install) or inside(codec_install, output):
            raise CheckFailure('INPUT_OUTPUT_OVERLAP')
        if timeout <= 0 or not math.isfinite(timeout):
            raise CheckFailure('INVALID_TIMEOUT')
        if not isinstance(expected_version, str) or not re.fullmatch(r'[0-9]+(?:\.[0-9]+)*', expected_version):
            raise CheckFailure('INVALID_VERSION')
        before = digest(source)
        source_before = before
        runtime_paths = {'codec_helper_sha256': helper, 'videoeditor_dll_sha256': dll, 'jianying_exe_sha256': exe}
        report['evidence'].update({
            'source_sha256_before': before, 'codec_helper_sha256': digest(helper),
            'videoeditor_dll_sha256': digest(dll), 'jianying_exe_sha256': digest(exe),
            'jianying_file_version': version_of_exe(exe), 'expected_version_prefix': expected_version,
        })
        report['evidence']['editor'] = {'version': report['evidence']['jianying_file_version'],
                                         'exe_sha256': report['evidence']['jianying_exe_sha256']}
        report['evidence']['codec'] = {'version': codec_manifest['version'] if codec_manifest else report['evidence']['jianying_file_version'],
                                      'dll_sha256': report['evidence']['videoeditor_dll_sha256'],
                                      'source': 'isolated_official_runtime' if codec_manifest else 'installed_editor'}
        if codec_files is not None:
            report['evidence']['codec']['files_sha256'] = {name: item['sha256'] for name, item in codec_files.items()}
        found = report['evidence']['jianying_file_version']
        report['checks']['requested_version_matches'] = bool(found and (found == expected_version or found.startswith(expected_version + '.')))
        if not found:
            raise CheckFailure('JY_VERSION_UNKNOWN')
        if not report['checks']['requested_version_matches']:
            raise CheckFailure('JY_VERSION_MISMATCH')
        output.mkdir()
        source_copy = output / 'draft.copy'
        with source.open('rb') as src, source_copy.open('xb') as dst:
            shutil.copyfileobj(src, dst, 1024 * 1024)
        if digest(source_copy) != before or digest(source) != before:
            raise CheckFailure('SOURCE_CHANGED_DURING_COPY')
        report['checks']['copy_matches_source'] = True
        with tempfile.TemporaryDirectory(prefix='.diagnostic-', dir=output) as temp:
            temp = Path(temp)
            try:
                original = read_json(source_copy)
                encoding = 'plain_json'
            except (UnicodeDecodeError, json.JSONDecodeError, ValueError):
                # A JSON-looking malformed file is not silently reclassified as encrypted.
                prefix = source_copy.read_bytes()
                if prefix.startswith(b'\xef\xbb\xbf'):
                    prefix = prefix[3:]
                if prefix.lstrip().startswith((b'{', b'[')):
                    raise CheckFailure('INVALID_PLAINTEXT_JSON')
                encoding = 'encrypted'
                decoded = temp / 'original.json'
                run_codec(helper, codec_install, '--dec', source_copy, decoded, timeout)
                try:
                    original = read_json(decoded)
                except (UnicodeDecodeError, json.JSONDecodeError, ValueError):
                    raise CheckFailure('CODEC_DECODED_INVALID_JSON')
            report['evidence']['input_encoding'] = encoding
            report['checks']['encrypted_source_decrypted'] = True if encoding == 'encrypted' else 'NOT_APPLICABLE'
            ti, si, old = select_audio(original)
            target = copy.deepcopy(original)
            new = 0.8 if old != 0.8 else 0.6
            target['tracks'][ti]['segments'][si]['volume'] = new
            reference = copy.deepcopy(original)
            reference['tracks'][ti]['segments'][si]['volume'] = new
            modified_plain = temp / 'modified.json'
            modified_plain.write_text(canonical(target), encoding='utf-8')
            encrypted = temp / 'modified.encrypted'
            run_codec(helper, codec_install, '--enc', modified_plain, encrypted, timeout)
            roundtrip = temp / 'roundtrip.json'
            run_codec(helper, codec_install, '--dec', encrypted, roundtrip, timeout)
            try:
                decoded_document = read_json(roundtrip)
            except (UnicodeDecodeError, json.JSONDecodeError, ValueError):
                raise CheckFailure('CODEC_ROUNDTRIP_INVALID_JSON')
            if canonical(decoded_document) != canonical(reference):
                raise CheckFailure('CODEC_ROUNDTRIP_DIFFERENT')
            try:
                restored = copy.deepcopy(decoded_document)
                actual = restored['tracks'][ti]['segments'][si]['volume']
                if old is MISSING_VOLUME:
                    del restored['tracks'][ti]['segments'][si]['volume']
                else:
                    restored['tracks'][ti]['segments'][si]['volume'] = old
            except (KeyError, IndexError, TypeError):
                raise CheckFailure('AUDIO_EDIT_MISSING')
            if actual != new or actual == old or canonical(restored) != canonical(original):
                raise CheckFailure('AUDIO_EDIT_SCOPE_DIFFERENT')
            report['checks']['one_existing_audio_volume_changed'] = True
            report['checks']['other_content_unchanged'] = True
            report['checks']['codec_semantic_roundtrip_matches'] = True
            destination = output / 'draft.modified'
            final_content = encrypted if encoding == 'encrypted' else modified_plain
            with final_content.open('rb') as src, destination.open('xb') as dst:
                shutil.copyfileobj(src, dst, 1024 * 1024)
            report['evidence']['modified_copy_sha256'] = digest(destination)
        report['status'] = 'PASS_DIAGNOSTIC_ONLY'
    except CheckFailure as err:
        report['error'] = err.code
        if err.returncode is not None:
            report['codec_returncode'] = err.returncode
    except (OSError, ValueError, TypeError, OverflowError, RecursionError):
        report['error'] = 'IO_OR_INVALID_CONTENT'
    finally:
        if recovered is not None and codec_files is not None:
            try:
                closure_unchanged = recovered.verify_runtime(codec_install, codec_manifest) == codec_files
            except (OSError, RuntimeError, ValueError, TypeError, KeyError):
                closure_unchanged = False
            report['checks']['codec_closure_unchanged'] = closure_unchanged
            if not closure_unchanged:
                report['status'] = 'FAILED'
                if not report['error']:
                    report['error'] = 'CODEC_RUNTIME_CHANGED_DURING_TEST'
        if runtime_paths:
            try:
                runtime_unchanged = all(digest(path) == report['evidence'][key] for key, path in runtime_paths.items())
            except (OSError, KeyError):
                runtime_unchanged = False
            report['checks']['runtime_files_unchanged'] = runtime_unchanged
            if not runtime_unchanged:
                report['status'] = 'FAILED'
                if not report['error']:
                    report['error'] = 'RUNTIME_CHANGED_DURING_TEST'
        if source is not None and source_before is not None:
            try:
                after = digest(source)
                report['evidence']['source_sha256_after'] = after
                report['checks']['original_source_unchanged'] = after == source_before
            except OSError:
                report['checks']['original_source_unchanged'] = False
            if not report['checks']['original_source_unchanged']:
                report['status'] = 'FAILED'
                report['error'] = 'SOURCE_CHANGED_DURING_TEST'
        if output is not None and report['status'] == 'FAILED' and report['checks'].get('copy_matches_source'):
            candidate = output / 'draft.modified'
            try:
                candidate.unlink(missing_ok=True)
            except OSError:
                report['checks']['failed_candidate_removed'] = False
    if output is not None and output.is_dir() and report['checks'].get('copy_matches_source'):
        try:
            with (output / 'result.json').open('x', encoding='utf-8') as result:
                json.dump(report, result, ensure_ascii=False, indent=2)
        except OSError:
            report['status'] = 'FAILED'
            report['error'] = 'RESULT_WRITE_FAILED'
    return report


class SafeParser(argparse.ArgumentParser):
    def error(self, message):
        raise CheckFailure('INVALID_ARGUMENTS')


def main():
    parser = SafeParser(description='Copy and test one Jianying draft file; does not open Jianying. Output directory must be new and outside the source draft.')
    parser.add_argument('--install-dir', required=True)
    parser.add_argument('--draft-file', required=True)
    parser.add_argument('--output-dir', required=True)
    parser.add_argument('--helper', required=True)
    parser.add_argument('--expected-version', default='11.7')
    parser.add_argument('--codec-dir', help='Optional exact recovered 39-DLL runtime; install-dir remains the real editor directory')
    try:
        args = parser.parse_args()
    except CheckFailure:
        print(json.dumps({'status': 'FAILED', 'error': 'INVALID_ARGUMENTS'}))
        return 1
    report = diagnose(args.install_dir, args.draft_file, args.output_dir, args.helper, args.expected_version,
                      codec_dir=args.codec_dir)
    print(json.dumps(report, ensure_ascii=False))
    return 0 if report['status'] == 'PASS_DIAGNOSTIC_ONLY' else 1


if __name__ == '__main__':
    raise SystemExit(main())
