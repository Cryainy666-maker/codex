"""Native roughcut copy entry; arbitrary file mappings are not a write permit."""
import argparse
import json
from pathlib import Path
import sys
import native_roughcut as native


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('stage', 'prepare', 'commit', 'verify', 'recover', 'handoff', 'status'))
    parser.add_argument('--work', required=True)
    for key in ('plan', 'runtime', 'inventory', 'request', 'root'):
        parser.add_argument('--'+key)
    parser.add_argument('--file', action='append')
    parser.add_argument('--native-saved', action='store_true')
    parser.add_argument('--episode', type=int)
    parser.add_argument('--output')
    args = parser.parse_args(argv)
    if args.action == 'stage':
        raise ValueError('REVIEWED_ROUGHCUT_PLAN_REQUIRED_USE_PREPARE')
    if args.action == 'prepare':
        if not all(getattr(args, key) for key in ('plan', 'runtime', 'inventory', 'request')):
            raise ValueError('ROUGHCUT_PLAN_RUNTIME_INVENTORY_REQUEST_REQUIRED')
        result = native.prepare(args.plan, args.runtime, args.inventory, args.request, args.work)
    elif args.action == 'commit':
        result = native.commit(args.work)
    elif args.action == 'verify':
        result = native.verify(args.work, native_saved=args.native_saved)
    elif args.action == 'handoff':
        native.need(args.output is not None, 'ROUGHCUT_HANDOFF_OUTPUT_REQUIRED')
        result = native.export_handoff(args.work, args.episode, args.output)
    elif args.action == 'recover':
        result = native.recover(args.work)
    else:
        result = native.environment()['storage'].load(Path(args.work)/'transaction/transaction.json')
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (ValueError, RuntimeError, KeyError, TypeError, OSError) as error:
        print(json.dumps({'status': 'BLOCKED', 'error': str(error)}, ensure_ascii=False), file=sys.stderr)
        raise SystemExit(1)
