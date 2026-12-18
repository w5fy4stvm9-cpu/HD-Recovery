"""Rebuild device_names.json from ipsw.me and print what changed.

Run it when Apple ships a phone: it fetches the device list, compares it with the table in
the repo, prints the rows that appeared, disappeared or changed, and writes nothing unless
you pass --write. Nothing is derived from a ProductType pattern here; a row exists only
because the source lists it.
"""
import argparse, json, sys, urllib.request
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
TABLE = BASE / 'device_names.json'
API = 'https://api.ipsw.me/v4/devices'


def fetch(url=API):
    request = urllib.request.Request(url, headers={'User-Agent': 'HDRecovery-table-builder'})
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.loads(response.read().decode('utf-8'))


def rows(devices):
    out = {}
    for device in devices:
        identifier = str(device.get('identifier') or '').strip()
        name = str(device.get('name') or '').strip()
        if identifier and name:
            out[identifier] = name
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write', action='store_true', help='write the table after printing the diff')
    parser.add_argument('--url', default=API)
    args = parser.parse_args(argv)
    fresh = rows(fetch(args.url))
    if not fresh:
        print('the source returned no rows; nothing was changed', file=sys.stderr)
        return 1
    current = json.loads(TABLE.read_text(encoding='utf-8'))
    old = dict(current.get('names') or {})
    added = sorted(set(fresh) - set(old))
    removed = sorted(set(old) - set(fresh))
    changed = sorted(k for k in set(old) & set(fresh) if old[k] != fresh[k])
    print(f'{len(fresh)} rows from the source, {len(old)} in the table')
    for key in added:
        print(f'  + {key} {fresh[key]}')
    for key in removed:
        print(f'  - {key} {old[key]}')
    for key in changed:
        print(f'  ~ {key} {old[key]} -> {fresh[key]}')
    if not (added or removed or changed):
        print('no change')
        return 0
    if not args.write:
        print('nothing written; pass --write to update the table')
        return 0
    current['names'] = dict(sorted(fresh.items()))
    TABLE.write_text(json.dumps(current, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print(f'wrote {TABLE.name}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
