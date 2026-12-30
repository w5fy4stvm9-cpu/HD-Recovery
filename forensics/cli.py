"""The command line: one snapshot, or a check of one already taken.

    py -m forensics collect --engine-root "<engine folder>" --out "<folder>" \\
        --operator "<name>" --case "<reference>" --confirm-ownership

    py -m forensics backup --folder "<backup folder>" --out "<folder>" \
        --operator "<name>" --case "<reference>" --confirm-ownership \
        [--password-stdin] [--file HomeDomain:Library/SMS/sms.db ...]

    py -m forensics verify --folder "<folder>"

Exit codes: 0 the collection finished, 2 it is partial (the report says why), 3 it was refused
before it started - no ownership confirmation, or a read the read-only table does not allow.
A partial collection still writes its report: the whole point of the status is that the operator
gets a document that says what happened, not an error instead of one.
"""
import argparse
import sys
from pathlib import Path

import forensics
import forensics.manifest as manifest
import forensics.model as model


def _collect(args):
    operator = model.Operator(name=args.operator, case=args.case or '',
                              organisation=args.organisation or '')
    if not args.confirm_ownership:
        print('refused: the operator has not confirmed ownership of the device.\n'
              'Re-run with --confirm-ownership after they have read and agreed to:\n\n  %s\n'
              % forensics.OWNERSHIP_STATEMENT)
        return 3
    forensics.confirm_ownership(operator)
    try:
        result = forensics.snapshot(args.engine_root, args.out, operator,
                                    language=args.language, timeout=args.timeout)
    except (forensics.ConsentError, forensics.PolicyError) as error:
        print('refused: %s' % error)
        return 3
    facts = result['summary']
    print('status: %s%s' % (result['status'],
                            (' (%s)' % result['status_reason']) if result['status_reason'] else ''))
    print('collected: %s' % ('; '.join(facts['collected']) or 'nothing'))
    print('not collected: %s' % ('; '.join(facts['missing']) or 'nothing in scope'))
    print('artifacts: %d' % result['artifacts'])
    print('report: %s' % result['report'])
    print('report sha256: %s' % result['report_sha256'])
    print('manifest: %s' % result['manifest'])
    print('manifest sha256: %s' % result['manifest_sha256'])
    print('timeline: %s' % result.get('timeline', ''))
    return 0 if result['status'] == 'complete' else 2


def _backup(args):
    """One backup, read into the same evidence folder and the same manifest as a snapshot."""
    operator = model.Operator(name=args.operator, case=args.case or '',
                              organisation=args.organisation or '')
    if not args.confirm_ownership:
        print('refused: the operator has not confirmed ownership of the device.\n'
              'Re-run with --confirm-ownership after they have read and agreed to:\n\n  %s\n'
              % forensics.OWNERSHIP_STATEMENT)
        return 3
    forensics.confirm_ownership(operator)
    password = ''
    if args.password_stdin:
        # A password on the command line is a password in the shell's history and in the
        # process list. It is read from stdin, used, and never written anywhere.
        import sys as _sys
        password = _sys.stdin.readline().rstrip('\n')
    files = []
    for item in args.file or ():
        domain, _, relative = str(item).partition(':')
        if not relative:
            print('refused: --file takes DOMAIN:PATH, got %r' % item)
            return 3
        files.append((domain, relative))
    request = forensics.BackupRequest(path=args.folder, password=password,
                                      files=tuple(files), reason=args.reason or '')
    try:
        result = forensics.snapshot_backup(request, args.out, operator, language=args.language)
    except (forensics.ConsentError, forensics.PolicyError) as error:
        print('refused: %s' % error)
        return 3
    facts = result['summary']
    print('status: %s%s' % (result['status'],
                            (' (%s)' % result['status_reason']) if result['status_reason'] else ''))
    print('collected: %s' % ('; '.join(facts['collected']) or 'nothing'))
    print('not collected: %s' % ('; '.join(facts['missing']) or 'nothing in scope'))
    print('artifacts: %d' % result['artifacts'])
    print('report: %s' % result['report'])
    print('manifest sha256: %s' % result['manifest_sha256'])
    print('timeline: %s' % result.get('timeline', ''))
    return 0 if result['status'] == 'complete' else 2


def _verify(args):
    ok, rows = manifest.verify(args.folder)
    for path, expected, actual, good in rows:
        print('%-40s %s' % (path, 'ok' if good else 'MISMATCH'))
        if not good:
            print('  expected %s' % expected)
            print('  actual   %s' % (actual or '(file missing)'))
    print('manifest: %s' % ('intact' if ok else 'does not match the files on disk'))
    return 0 if ok else 2


def main(argv=None):
    parser = argparse.ArgumentParser(prog='forensics',
                                     description='HD Recovery forensic evidence snapshot '
                                                 '(stage 1: read-only device snapshot)')
    sub = parser.add_subparsers(dest='command')

    take = sub.add_parser('collect', help='take one snapshot of the device on USB')
    take.add_argument('--engine-root', default='.', help='the engine folder (deps/bin inside it)')
    take.add_argument('--out', required=True, help='folder to write the evidence and the report into')
    take.add_argument('--operator', required=True, help='the name of the person holding the device')
    take.add_argument('--case', default='', help='the case reference this snapshot belongs to')
    take.add_argument('--organisation', default='', help='the operator organisation, if any')
    take.add_argument('--language', default='en', choices=('en', 'ar'),
                      help='the language of the report')
    take.add_argument('--timeout', type=int, default=45, help='seconds for one read')
    take.add_argument('--confirm-ownership', action='store_true',
                      help='the operator has confirmed the ownership statement')
    take.set_defaults(handler=_collect)

    take_backup = sub.add_parser('backup', help='read an existing backup and pull files from it')
    take_backup.add_argument('--folder', required=True, help='the backup folder to read')
    take_backup.add_argument('--out', required=True, help='folder to write the evidence into')
    take_backup.add_argument('--operator', required=True, help='the name of the person holding it')
    take_backup.add_argument('--case', default='', help='the case reference')
    take_backup.add_argument('--organisation', default='', help='the operator organisation, if any')
    take_backup.add_argument('--reason', default='', help='why these files were asked for')
    take_backup.add_argument('--file', action='append', default=[], metavar='DOMAIN:PATH',
                             help='one file to pull out, repeatable')
    take_backup.add_argument('--password-stdin', action='store_true',
                             help='read the backup password from one line of stdin')
    take_backup.add_argument('--language', default='en', choices=('en', 'ar'),
                             help='the language of the report')
    take_backup.add_argument('--confirm-ownership', action='store_true',
                             help='the operator has confirmed the ownership statement')
    take_backup.set_defaults(handler=_backup)

    check = sub.add_parser('verify', help='recompute the hashes of a snapshot already taken')
    check.add_argument('--folder', required=True, help='the folder the snapshot was written into')
    check.set_defaults(handler=_verify)

    args = parser.parse_args(argv)
    if not getattr(args, 'handler', None):
        parser.print_help()
        return 3
    return args.handler(args)


if __name__ == '__main__':
    sys.exit(main())
