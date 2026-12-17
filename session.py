"""One phone's session: a folder holding session.json beside the artifacts it names.

Four artifacts are what a session can hold, and each one carries its own state. A state of
`not-read` is a real answer and is written down as such: the report prints it, rather than
leaving a section empty or dropping it. `unavailable` is the other answer, for the cases where
the thing cannot be read at all on this phone, and it is kept apart from not-read on purpose.
"""
import json
import re
from datetime import datetime
from pathlib import Path

import reportname

ARTIFACTS = ('device', 'panic', 'fuse', 'flash')
STATES = ('read', 'not-read', 'unavailable')
FILENAME = 'session.json'


def new_id(when=None):
    return 'sess-%s' % (when or datetime.now()).strftime('%Y%m%d-%H%M%S')


def artifact(state, source='', summary='', rows=None, lines=None, note=''):
    """One artifact's record. `rows` and `lines` are what the report prints when it was read."""
    if state not in STATES:
        raise ValueError('unknown state: %s' % state)
    return {'state': state, 'source': str(source or ''), 'summary': str(summary or ''),
            'rows': [list(row) for row in (rows or [])], 'lines': list(lines or []),
            'note': str(note or '')}


def create(folder, device, artifacts, when=None, session_id=''):
    """Write session.json and return it. The folder is the session; the name comes from the phone."""
    moment = when or datetime.now()
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    device = dict(device or {})
    records = {}
    for name in ARTIFACTS:
        record = (artifacts or {}).get(name) or artifact('not-read')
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
