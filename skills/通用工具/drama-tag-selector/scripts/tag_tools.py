"""Extract script text and check evidence/IDs, without inferring story semantics."""
from pathlib import Path
import argparse
import hashlib
import json
import re
import xml.etree.ElementTree as ET
import zipfile


def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def read_json(path): return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def review_digest(drama):
    keys=('key','title','spanish_title','sources','coverage','thesis','business','algorithm','fourth','category','alternatives','excluded','pending','unselected_definition_gaps')
    payload={k:drama.get(k) for k in keys}
    return hashlib.sha256(json.dumps(payload,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode('utf-8')).hexdigest()


def extract(path):
    p = Path(path)
    if p.suffix.lower() == '.docx':
        with zipfile.ZipFile(p) as z:
            root = ET.fromstring(z.read('word/document.xml'))
        ns = {'w': 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'}
        texts = [''.join(t.text or '' for t in n.findall('.//w:t', ns)) for n in root.findall('.//w:p', ns)]
    elif p.suffix.lower() in ('.txt', '.md'):
        texts = p.read_text(encoding='utf-8-sig').splitlines()
    else:
        raise ValueError('Unsupported script format: ' + p.suffix)
    texts = [s for s in texts if s.strip()]
    pattern = re.compile(r'^(?:第\s*(\d+)\s*集|Episodio\s+(\d+)\b)', re.I)
    episodes = sorted({int(m.group(1) or m.group(2)) for s in texts if (m := pattern.match(s))})
    return {'path': str(p.resolve()), 'sha256': sha(p), 'episode_numbers': episodes,
            'paragraphs': [{'paragraph': i, 'text': s} for i, s in enumerate(texts, 1)]}


def validate(plan, catalog, catalog_hash):
    results, seen, batch_errors = [], set(), []
    if plan.get('catalog_sha256') != catalog_hash: batch_errors.append('CATALOG_HASH_MISMATCH')
    dramas = plan.get('dramas', [])
    if not isinstance(dramas, list) or not dramas:
        return {'structural_status':'FAIL','errors':batch_errors+['EMPTY_OR_INVALID_BATCH'],'dramas':[]}
    for drama in dramas:
        errors, sources = [], {}
        key = drama.get('key')
        if not isinstance(key, str) or not key.strip() or key in seen: errors.append('MISSING_OR_DUPLICATE_DRAMA_KEY')
        seen.add(key if isinstance(key, str) else None)
        for source in drama.get('sources', []):
            skey = source.get('key')
            if not isinstance(skey, str) or not skey or skey in sources:
                errors.append('MISSING_OR_DUPLICATE_SOURCE_KEY'); continue
            try:
                data = extract(source['path'])
                if data['sha256'] != source.get('sha256'): errors.append('SOURCE_HASH_MISMATCH:'+skey)
                sources[skey] = data
            except (OSError, ValueError, KeyError, zipfile.BadZipFile, ET.ParseError) as exc:
                errors.append('SOURCE_UNREADABLE:'+skey+':'+str(exc))
        if not sources: errors.append('NO_SOURCES')

        def evidence(item, scope):
            if not item.get('reason') or item.get('basis') not in ('explicit','semantic') or not item.get('scope'):
                errors.append('MISSING_JUSTIFICATION:'+scope)
            refs = item.get('evidence', [])
            if not refs: errors.append('MISSING_EVIDENCE:'+scope)
            for ref in refs:
                data = sources.get(ref.get('source'))
                number, quote = ref.get('paragraph'), ref.get('quote')
                if not data or type(number) is not int or not 1 <= number <= len(data['paragraphs']):
                    errors.append('INVALID_EVIDENCE_LOCATION:'+scope)
                elif not isinstance(quote,str) or not quote.strip() or quote not in data['paragraphs'][number-1]['text']:
                    errors.append('QUOTE_NOT_IN_SOURCE:'+scope)

        def check(item, options, scope):
            if not isinstance(item,dict): errors.append('INVALID_SELECTION_OBJECT:'+scope); return
            if sum(str(o['id']) == str(item.get('id')) and o['name'] == item.get('name') for o in options) != 1:
                errors.append('UNKNOWN_OR_WRONG_ID_NAME:'+scope+':'+str(item.get('id')))
            evidence(item, scope)

        def groups(values, definitions, scope):
            if not isinstance(values,dict): errors.append('INVALID_GROUPS:'+scope); return
            valid = {g['name']:g['options'] for g in definitions}
            if set(values) != set(valid): errors.append('MISSING_OR_UNKNOWN_GROUP:'+scope)
            for name,picks in values.items():
                if not isinstance(picks,list): errors.append('MULTISELECT_REQUIRES_LIST:'+scope+'/'+name); continue
                ids = [str(p.get('id')) for p in picks if isinstance(p,dict)]
                if len(ids) != len(set(ids)): errors.append('DUPLICATE_SELECTION:'+scope+'/'+name)
                for item in picks: check(item,valid.get(name,[]),scope+'/'+name)

        groups(drama.get('business'),catalog['business'],'business')
        alg = drama.get('algorithm',{})
        if not isinstance(alg,dict): alg={}; errors.append('INVALID_ALGORITHM')
        for level in ('level1','level2'): check(alg.get(level),catalog['algorithm'][level],level)
        second = alg.get('level2') if isinstance(alg.get('level2'),dict) else {}
        branches = [b for b in catalog['algorithm']['level2_to_level3'] if str(b['level2']['id']) == str(second.get('id'))]
        if not catalog['algorithm'].get('gender_level3_identical_this_check'): errors.append('CATALOG_GENDER_BRANCH_ADAPTER_REQUIRED')
        check(alg.get('level3'),branches[0]['options'] if len(branches)==1 else [],'level3')
        groups(drama.get('fourth'),catalog['algorithm']['fourth'],'fourth')
        categories = {(g['parent'],c['name']) for g in catalog['category'] for c in g['children']}
        category_seen = set()
        for item in drama.get('category',[]):
            identity=(item.get('parent'),item.get('name'))
            if identity not in categories or identity in category_seen: errors.append('INVALID_OR_DUPLICATE_CATEGORY:'+str(identity))
            category_seen.add(identity)
            if 'id' in item: errors.append('CATEGORY_ID_NOT_STABLE:'+str(identity))
            evidence(item,'category/'+str(identity))
        coverage=drama.get('coverage',{})
        source=sources.get(coverage.get('source'))
        expected,reviewed=coverage.get('expected_episodes'),coverage.get('reviewed_episodes')
        if not isinstance(expected,list) or not isinstance(reviewed,list) or expected!=reviewed or any(type(n) is not int for n in expected) or len(expected)!=len(set(expected)):
            errors.append('INCOMPLETE_OR_INVALID_COVERAGE_DECLARATION')
        elif not source or expected!=source['episode_numbers']: errors.append('COVERAGE_DOES_NOT_MATCH_SOURCE_HEADINGS')
        elif not expected and not coverage.get('scope_note'): errors.append('NON_EPISODIC_SCOPE_NOTE_REQUIRED')
        review=drama.get('semantic_review',{})
        pending=drama.get('pending',[])
        semantic='DECLARED_REVIEWED' if review.get('reviewed') is True and review.get('notes') and review.get('reviewer') and review.get('conflicts')==[] else 'NEEDS_REVIEW'
        if semantic=='DECLARED_REVIEWED' and (review.get('candidate_sha256')!=review_digest(drama) or review.get('catalog_sha256')!=catalog_hash): semantic='STALE_REVIEW'
        results.append({'key':key,'title':drama.get('title'),'structural_status':'FAIL' if errors else 'PASS','errors':errors,'pending':pending,'semantic_status':semantic,
                        'handoff_status':'CHECKED_PLAN' if not errors and not pending and semantic=='DECLARED_REVIEWED' else 'NEEDS_ATTENTION'})
    return {'structural_status':'PASS' if not batch_errors and all(r['structural_status']=='PASS' for r in results) else 'FAIL','errors':batch_errors,'dramas':results,
            'limitation':'Checks IDs, hashes, quotes and coverage declarations, not story semantics or actual full reading.'}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    subs=parser.add_subparsers(dest='command',required=True)
    ext=subs.add_parser('extract'); ext.add_argument('source'); ext.add_argument('--out',required=True)
    val=subs.add_parser('validate'); val.add_argument('plan'); val.add_argument('--catalog',required=True); val.add_argument('--report',required=True)
    args=parser.parse_args()
    if args.command=='extract': result,output=extract(args.source),Path(args.out)
    else: result,output=validate(read_json(args.plan),read_json(args.catalog),sha(args.catalog)),Path(args.report)
    output.parent.mkdir(parents=True,exist_ok=True)
    output.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(str(output))
    if args.command=='validate' and (result['structural_status']!='PASS' or any(r['handoff_status']!='CHECKED_PLAN' for r in result['dramas'])): raise SystemExit(1)


if __name__=='__main__': main()
