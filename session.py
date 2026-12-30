"""One phone's session: a folder holding session.json beside the artifacts it names.

Five artifacts are what a session can hold, and each one carries its own state. A state of
`not-read` is a real answer and is written down as such: the report prints it, rather than
leaving a section empty or dropping it. `unavailable` is the other answer, for the cases where
the thing cannot be read at all on this phone, and it is kept apart from not-read on purpose.
"""
import json
import re
from datetime import datetime
from pathlib import Path

import reportname

ARTIFACTS = ('device', 'env', 'panic', 'fuse', 'flash')
STATES = ('read', 'not-read', 'unavailable')
FILENAME = 'session.json'
DEVICE_IDS = Path(__file__).resolve().parent / 'device_ids.json'


def expected_chip(product_type):
    """The CPID the app's own table says this ProductType reports, or '' when it has no row.

    An empty answer means the table cannot say, and a check that cannot say is not a pass.
    """
    try:
        rows = json.loads(DEVICE_IDS.read_text(encoding='utf-8')).get('rows') or []
    except (OSError, ValueError):
        return ''
    for row in rows:
        if str(row.get('product_type') or '') == str(product_type or ''):
            return str(row.get('chip') or '')
    return ''


def expected_board(product_type):
    """The board id the app's own table says this ProductType reports, or '' when it has none."""
    try:
        rows = json.loads(DEVICE_IDS.read_text(encoding='utf-8')).get('rows') or []
    except (OSError, ValueError):
        return ''
    for row in rows:
        if str(row.get('product_type') or '') == str(product_type or ''):
            return str(row.get('board') or '')
    return ''


def _chip(value):
    raw = str(value or '').strip().lower().replace('0x', '')
    try:
        return '0x%04x' % int(raw, 16)
    except ValueError:
        return ''


def conflicts(record, device):
    """Every disagreement between what an artifact says about its phone and the phone in the session.

    Two of them mean the artifact is from another phone and the session refuses to be built: a
    serial that differs, and a model that differs. The rest are comparisons where a difference is
    evidence of a problem but not proof of two phones (a panic log can be older than the installed
    build; the fuse dump's `model` is read as a CPID by us), so they mark the artifact and the
    report prints both values.
    """
    identity = (record or {}).get('device') or {}
    device = device or {}
    found = []
    ours = str(device.get('SerialNumber') or device.get('serial') or '')
    theirs = str(identity.get('serial') or '')
    if ours and theirs and ours.strip().lower() != theirs.strip().lower():
        found.append({'kind': 'serial', 'ours': ours, 'theirs': theirs, 'refuse': True})
    product = str(device.get('ProductType') or device.get('product') or '')
    their_product = str(identity.get('product') or '')
    if product and their_product and product != their_product:
        found.append({'kind': 'product', 'ours': product, 'theirs': their_product, 'refuse': True})
    expected = expected_chip(product)
    their_chip = _chip(identity.get('cpid') or identity.get('model'))
    if expected and their_chip and _chip(expected) != their_chip:
        found.append({'kind': 'chip', 'ours': _chip(expected), 'theirs': their_chip,
                      'product': product, 'refuse': False})
    board = _chip(expected_board(product))
    their_board = _chip(identity.get('board'))
    if board and their_board and board != their_board:
        found.append({'kind': 'board', 'ours': board, 'theirs': their_board,
                      'product': product, 'refuse': False})
    our_build = str(device.get('BuildVersion') or device.get('build') or '')
    their_build = str(identity.get('build') or '')
    if our_build and their_build and our_build.strip().lower() != their_build.strip().lower():
        found.append({'kind': 'build', 'ours': our_build, 'theirs': their_build, 'refuse': False})
    return found


def conflict(record, device):
    """The first disagreement, or {} when there is none."""
    found = conflicts(record, device)
    return found[0] if found else {}


def new_id(when=None):
    return 'sess-%s' % (when or datetime.now()).strftime('%Y%m%d-%H%M%S')


def artifact(state, source='', summary='', rows=None, lines=None, note='', device=None):
    """One artifact's record. `rows` and `lines` are what the report prints when it was read.

    `device` is what the artifact itself says about the phone it came from, when it says
    anything: a serial, a ProductType, a CPID. It is what the session checks the artifact against.
    """
    if state not in STATES:
        raise ValueError('unknown state: %s' % state)
    return {'state': state, 'source': str(source or ''), 'summary': str(summary or ''),
            'rows': [list(row) for row in (rows or [])], 'lines': list(lines or []),
            'note': str(note or ''), 'device': dict(device or {})}


def create(folder, device, artifacts, when=None, session_id=''):
    """Write session.json and return it. The folder is the session; the name comes from the phone."""
    moment = when or datetime.now()
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    device = dict(device or {})
    records = {}
    for name in ARTIFACTS:
        record = (artifacts or {}).get(name) or artifact('not-read')
        found = conflicts(record, device)
        for item in found:
            if item['refuse']:
                raise ValueError('artifact %r is from another phone: the session says %s %s, the artifact says %s'
                                 % (name, item['kind'], item['ours'], item['theirs']))
        record = dict(record)
        # A device with no row in the reference table is not a pass: the comparison was not made.
        identity = record.get('device') or {}
        record['unchecked'] = bool(
            (identity.get('cpid') or identity.get('model') or identity.get('board'))
            and not expected_chip(str(device.get('ProductType') or device.get('product') or '')))
        record['mismatches'] = found
        record['mismatch'] = found[0] if found else {}
        records[name] = record
    unknown = set(artifacts or {}) - set(ARTIFACTS)
    if unknown:
        raise ValueError('unknown artifact: %s' % ', '.join(sorted(unknown)))
    data = {
        'id': session_id or new_id(moment),
        'created': moment.strftime('%Y-%m-%d %H:%M'),
        'file': reportname.from_device(device, moment),
        'device': device,
        'artifacts': records,
    }
    (folder / FILENAME).write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return data


def load(folder):
    """The session a folder holds, or ValueError naming why it is not one."""
    path = Path(folder) / FILENAME
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except OSError as exc:
        raise ValueError('no %s in %s: %s' % (FILENAME, folder, exc))
    except ValueError as exc:
        raise ValueError('%s is not readable JSON: %s' % (path, exc))
    for key in ('id', 'created', 'device', 'artifacts'):
        if key not in data:
            raise ValueError('%s has no %r' % (path, key))
    for name in ARTIFACTS:
        record = data['artifacts'].get(name) or {}
        if record.get('state') not in STATES:
            raise ValueError('%s: artifact %r has state %r' % (path, name, record.get('state')))
    return data
