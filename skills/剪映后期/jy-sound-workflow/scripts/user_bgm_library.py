"""Build/bind/query an external user BGM library without touching editor drafts."""
from pathlib import Path
import argparse
import json
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'runtime/jy-batch-sound/v1'))
from jybatch import user_library as library


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest='command', required=True)
    scan=sub.add_parser('scan');scan.add_argument('--root',required=True);scan.add_argument('--index',required=True)
    scan.add_argument('--library-id',required=True);scan.add_argument('--name',required=True);scan.add_argument('--ffprobe')
    bind=sub.add_parser('bind');bind.add_argument('--index',required=True);bind.add_argument('--authorization',required=True)
    bind.add_argument('--config',default=str(library.DEFAULT_BINDING))
    query=sub.add_parser('query');query.add_argument('--config',default=str(library.DEFAULT_BINDING))
    query.add_argument('--emotion',required=True);query.add_argument('--limit',type=int,default=10)
    query.add_argument('--exclude',action='append',default=[]);query.add_argument('--output')
    args=parser.parse_args()
    if args.command=='scan':
        result=library.scan(args.root,args.index,library_id=args.library_id,name=args.name,ffprobe=args.ffprobe)['summary']
    elif args.command=='bind':
        result=library.bind(args.index,args.authorization,args.config)
    else:
        result=library.query(args.config,emotion=args.emotion,limit=args.limit,exclude=args.exclude)
        if args.output:
            library.save(args.output,result)
            result={'output':str(Path(args.output).resolve()),'count':len(result['tracks']),
                    'shortfall':result['shortfall'],'actual_listening_status':'NOT_LISTENED'}
    print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=='__main__':
    main()
