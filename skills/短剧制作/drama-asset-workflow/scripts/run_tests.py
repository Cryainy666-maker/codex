"""Discover real test identities, execute that suite, and preserve structured receipts."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
import uuid

MIN_TESTS = 474
SUITE_FILES = {
    'tests.test_reference_geometry': 'tests/test_reference_geometry.py',
    'tests.test_novel_direct': 'tests/test_novel_direct.py',
    'tests.test_asset_intake': 'tests/test_asset_intake.py',
    'bundled_localization_tests': 'references/localization/scripts/test_localization.py',
    'tests.test_release': 'tests/test_release.py',
    'tests.test_closure': 'tests/test_closure.py',
    'tests.test_hardening_24': 'tests/test_hardening_24.py',
    'tests.test_language_24': 'tests/test_language_24.py',
    'tests.test_hardening_25': 'tests/test_hardening_25.py',
    'tests.test_language_25': 'tests/test_language_25.py',
    'tests.test_group_resource_interface': 'tests/test_group_resource_interface.py',
    'tests.test_group_scene_requirement': 'tests/test_group_scene_requirement.py',
}
REQUIRED_SUITES = tuple(SUITE_FILES)


def case_identity(test):
    cls = type(test)
    name = getattr(test, '_testMethodName', '')
    code = getattr(getattr(cls, name, None), '__code__', None)
    return {'id': cls.__module__ + '.' + cls.__qualname__ + '.' + name,
            'module': cls.__module__, 'source': str(Path(code.co_filename).resolve()) if code else None}


def flatten(suite):
    for test in suite:
        if isinstance(test, unittest.TestSuite):yield from flatten(test)
        else:yield test


def missing_suites(rows, root):
    return [module for module, filename in SUITE_FILES.items()
            if not any(isinstance(row, dict) and row.get('module') == module and
                       row.get('source') == str((root / filename).resolve()) for row in rows)]


def discovery_complete(count, identities, root=None):
    # Descriptions, docstrings and stdout/stderr never provide suite identity.
    if not isinstance(identities, list) or any(not isinstance(r, dict) for r in identities):return False
    root = Path(root or Path(__file__).resolve().parents[1])
    ids = [r.get('id') for r in identities]
    if not (count >= MIN_TESTS and count == len(ids) and all(isinstance(x, str) for x in ids)
            and len(set(ids)) == count and not missing_suites(identities, root)):return False
    try:
        roster=json.loads((root/'references/regression-roster.json').read_text(encoding='utf-8'))
        if type(roster.get('schema_version')) is not int or roster['schema_version']!=1:return False
        expected=set()
        if set(roster['modules']) != set(SUITE_FILES):return False
        for module,filename in SUITE_FILES.items():
            item=roster['modules'][module]
            if item['source_path']!=filename or item['source_sha256']!=hashlib.sha256((root/filename).read_bytes()).hexdigest():return False
            hashes=item['identity_sha256']
            if not isinstance(hashes,list) or not hashes or any(not isinstance(h,str) or len(h)!=64 for h in hashes):return False
            if len(set(hashes))!=len(hashes) or expected.intersection(hashes):return False
            expected.update(hashes)
        actual={hashlib.sha256((row['id']+'\0'+Path(row['source']).resolve().relative_to(root.resolve()).as_posix()).encode('utf-8')).hexdigest() for row in identities}
        return len(expected)==roster['expected_tests'] and actual==expected
    except (OSError,ValueError,KeyError,TypeError):return False


def worker(receipt):
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))
    loader = unittest.TestLoader()
    suite = loader.discover(str(root), top_level_dir=str(root))
    planned = [case_identity(test) for test in flatten(suite)]
    executed = []
    class RecordedResult(unittest.TextTestResult):
        def startTest(self, test):
            executed.append(case_identity(test))
            super().startTest(test)
    result = unittest.TextTestRunner(verbosity=2, resultclass=RecordedResult).run(suite)
    value = {'planned': planned, 'executed': executed, 'tests_run': result.testsRun,
             'successful': result.wasSuccessful(), 'discovery_errors': list(loader.errors),
             'failures': len(result.failures), 'errors': len(result.errors), 'skipped': len(result.skipped)}
    with Path(receipt).open('x', encoding='utf-8') as stream:json.dump(value, stream, ensure_ascii=False, indent=2)
    return int(not result.wasSuccessful() or bool(loader.errors))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--work-dir')
    parser.add_argument('--report')
    parser.add_argument('--_worker',help=argparse.SUPPRESS)
    a=parser.parse_args()
    if a._worker:return worker(a._worker)
    if not a.work_dir or not a.report:parser.error('--work-dir and --report required')
    root=Path(__file__).resolve().parents[1]
    work=Path(a.work_dir).resolve();report=Path(a.report).resolve()
    if any(p==root or root in p.parents for p in (work,report)) or report.exists():
        raise ValueError('Use an external work directory and a new report file')
    work.mkdir(parents=True,exist_ok=True);report.parent.mkdir(parents=True,exist_ok=True)
    env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1',PYTHONUTF8='1',TEMP=str(work),TMP=str(work),TMPDIR=str(work))
    receipt=work/('discovery-'+uuid.uuid4().hex+'.json')
    command=[sys.executable,'-B',str(Path(__file__).resolve()),'--_worker',str(receipt)]
    result=subprocess.run(command,cwd=root,env=env,capture_output=True,text=True,encoding='utf-8')
    try:
        data=json.loads(receipt.read_text(encoding='utf-8'));rows=data['planned'];count=len(rows)
        complete=(discovery_complete(count,rows,root) and data['executed']==rows and
                  data['tests_run']==count and not data['discovery_errors'] and data['successful']
                  and data['skipped']==0 and data['failures']==data['errors']==0)
        missing=missing_suites(rows,root)
    except (OSError,ValueError,KeyError,TypeError):
        data={};rows=[];count=0;complete=False;missing=list(REQUIRED_SUITES)
    value=dict(status='PASS' if result.returncode==0 and complete else 'FAIL',
               discovered_tests=count,minimum_tests=MIN_TESTS,missing_suites=missing,command=command,
               identity_set_current=discovery_complete(count,rows,root),
               discovery_receipt=str(receipt),test_ids=[r.get('id') for r in rows],tests_run=data.get('tests_run',0),
               discovery_receipt_sha256=hashlib.sha256(receipt.read_bytes()).hexdigest() if receipt.is_file() else None,
               returncode=result.returncode,stdout=result.stdout,stderr=result.stderr,
               limits='Synthetic record regression; real test identities are not cryptographic proof of untrusted code, generated assets, human review, adoption or platform certification.')
    with report.open('x',encoding='utf-8') as f:json.dump(value,f,ensure_ascii=False,indent=2)
    print(json.dumps({k:v for k,v in value.items() if k not in ('stdout','stderr','test_ids')},ensure_ascii=True))
    return int(value['status']!='PASS')


if __name__=='__main__':raise SystemExit(main())
