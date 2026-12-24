"""Component pairing: what SysCfg holds, a backup before anything is written, and a read-back after.

Three things this module is careful about, because a wrong write here costs a board:

  * Where the values come from. On a trusted, unlocked phone in normal mode, lockdown reports
    six of the twenty SysCfg keys: the serial, the mainboard serial, the model number, the
    region and the two MAC addresses. The other fourteen - the battery, display, touch, camera
    and Touch ID identities, and the coverglass and housing codes - are not exposed by that
    mode at all. They live in the SysCfg partition, which is read and written through the Diags
    console that the purple page uploads, or with a programmer against the NAND. So a row is
    read, out of reach in this mode, or waiting for the console, and it says which. No row
    invents a value and no row pretends the cable can do what it cannot.

  * The backup comes first, and it is verified, not assumed. A backup is the console's whole
    `syscfg print` answer, saved as it arrived, beside the device record and keyed by the
    serial the phone reported. It is verified by reading the console a second time and
    comparing the two answers byte for byte. A write is refused unless a verified backup for
    that exact serial exists and is newer than the write. The Hydra documentation of the same
    route puts the backup step before the write for the same reason.

  * Nothing is called a success without a read-back. A write sends the command, reads the key
    again, and reports what came back. If the value did not change, the answer is that it did
    not change and the device is where it was - not a success message. A model is marked
    tested only when a write on that model was read back and matched; every other model shows
    as untested however many times it was read.

The command forms are the ones the public purple-mode work uses: `syscfg print` to read and
`syscfg add <key> <value>` to write, at 9600 baud on the console the Diags image brings up. The
read-back is what makes a wrong command form harmless: it reports no change, and the page says so.

Nothing here touches activation, iCloud, or any lock. The subject is a component identity on a
phone that is already on the bench.
"""
import hashlib
import json
import os
import re
import time
from datetime import datetime, timezone
from pathlib import Path

import serialport
from i18n import t

BASE = Path(__file__).resolve().parent
MAP_DATA = BASE / 'data' / 'syscfg_map.json'

READ_COMMAND = 'syscfg print'
WRITE_COMMAND = 'syscfg add {key} {value}'

# The keys normal mode reports, with the lockdown property behind each one. This is the same
# mapping the card's own read uses, kept here so one module owns the whole picture.
NORMAL_MODE = (('SrNm', 'serial'), ('MLB#', 'mlb'), ('Mod#', 'model_number'),
               ('Regn', 'region'), ('WMac', 'wifi'), ('BMac', 'bluetooth'))

# The keys the route is documented to write, and what each one belongs to. A key outside this
# set is shown and never offered: the reference documents no write for it.
WRITABLE = {'SrNm': 'serial', 'MLB#': 'mainboard', 'Mod#': 'model', 'Regn': 'region',
            'WMac': 'wifi', 'BMac': 'bluetooth', 'EMac': 'ethernet', 'Batt': 'battery',
            'BCMS': 'rear_camera', 'FCMS': 'front_camera', 'LCM#': 'display',
            'MtSN': 'multitouch', 'NSrN': 'touch_id', 'CLCG': 'coverglass', 'CLHS': 'housing'}

# The reason codes the page turns into sentences. The module never composes a sentence, so a
# refusal raised here is repainted in whatever language the page is showing.
REFUSED = {
    'no-channel': 'no-console',
    'no-backup': 'no-backup',
    'backup-other-serial': 'backup-other-serial',
    'backup-unverified': 'backup-unverified',
    'not-writable': 'not-writable',
    'no-code': 'no-code',
    'not-confirmed': 'not-confirmed',
    'bad-value': 'bad-value',
}

KEY_RE = re.compile(r'^\s*([A-Za-z][A-Za-z0-9#]{2,4})\s*[:=]?\s+(\S.*?)\s*$')


def _now(clock=None):
    return ((clock or datetime.now(timezone.utc)).astimezone().isoformat(timespec='seconds'))


def map_keys():
    """The twenty keys from the map this program ships, or an empty list if it did not ship."""
    try:
        data = json.loads(MAP_DATA.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return []
    return [row for row in (data.get('keys') or []) if isinstance(row, dict) and row.get('key')]


def parse_print(text):
    """Read a console `syscfg print` answer into key/value pairs.

    The console prints one key per line. The separator differs between builds, so a line is
    accepted with `=`, with `:` or with a space, and a line that names no known key is kept in
    `other` rather than dropped: the count is what the page shows as the backup's size.
    """
    known = {row['key'] for row in map_keys()}
    values, other = {}, []
    for line in (text or '').splitlines():
        if not line.strip() or line.strip().endswith('>'):
            continue
        match = KEY_RE.match(line)
        if not match:
            other.append(line.strip())
            continue
        key, value = match.group(1), match.group(2).strip()
        if key in known:
            values[key] = value
        else:
            other.append(line.strip())
    return {'values': values, 'other': other, 'lines': len((text or '').splitlines())}


# A console answer ends at the prompt it prints before each command. A reply that stops
# mid-line was cut off, whatever the reason, and that is reported as a cut-off answer rather
# than as a short list of keys that looks like the whole truth.
PROMPT_TAIL = re.compile(r'>\s*$')

# What a read can come back as. Each state says something different about the same silence.
READ_STATES = ('ok', 'short', 'garbled', 'timeout')


def read_result(text, sent=READ_COMMAND):
    """What a console answer to `syscfg print` amounts to, with the evidence beside it.

      ok       keys parsed, and the answer ended cleanly - at the prompt or at a line end
      short    keys parsed, but the answer stopped mid-line: it was cut off, not complete
      garbled  bytes came back and none of them parsed as a key
      timeout  nothing came back at all

    The command that was sent, the byte and line counts, whether the console returned to its
    prompt, and the reply itself travel with the state, so the page shows what was sent and
    what came back instead of a bare count. An empty answer is a timeout, never an empty list
    of keys.
    """
    text = text or ''
    parsed = parse_print(text)
    values = parsed['values']
    lines = [line for line in text.splitlines() if line.strip()]
    prompt = bool(lines and PROMPT_TAIL.search(lines[-1]))
    ended = text.endswith('\n') or prompt
    if not text:
        status, reason = 'timeout', 'no-answer'
    elif not values:
        status, reason = 'garbled', 'no-keys'
    elif not ended:
        status, reason = 'short', 'cut-off'
    else:
        status, reason = 'ok', ''
    known = [row['key'] for row in map_keys()]
    return {'status': status, 'reason': reason, 'sent': sent, 'mode': 'console',
            'bytes': len(text.encode('utf-8')), 'lines': parsed['lines'],
            'prompt': prompt, 'keys': len(values), 'values': values,
            'missing': [key for key in known if key not in values],
            'other': parsed['other'][:5], 'raw': text[:4000]}


def read(port):
    """Run `syscfg print` through the console and return the result above.

    `port` is the console object the pairing card holds open; its `send` writes one line and
    returns whatever the console printed until it went quiet. Nothing is retried here: a
    console that said nothing is reported as having said nothing.
    """
    if port is None:
        return {'status': 'no-channel', 'reason': 'no-console', 'sent': READ_COMMAND,
                'mode': 'console', 'bytes': 0, 'lines': 0, 'prompt': False, 'keys': 0,
                'values': {}, 'missing': [row['key'] for row in map_keys()],
                'other': [], 'raw': ''}
    return read_result(port.send(READ_COMMAND) or '')


# The map's field names are the file's own English words for each part. The page shows the part
# in the language on screen, using the names the rest of the program already uses for it.
FIELD_KEYS = {
    'Serial Number / Device': 'Серийный номер устройства', 'Logicboard': 'Основная плата',
    'Battery': 'Аккумулятор', 'Back Camera': 'Тыловая камера',
    'Front Camera': 'Фронтальная камера', 'Display': 'Дисплей', 'Multitouch': 'Мультитач',
    'Bluetooth': 'Bluetooth', 'Wi-Fi': 'Wi-Fi', 'Ethernet / board': 'Ethernet / плата',
    'Coverglass': 'Стекло', 'Housing': 'Корпус телефона', 'Region': 'Регион', 'Model': 'Модель', 'Regulatory Model': 'Нормативная модель',
    'Touch ID on supported devices': 'Touch ID (на поддерживаемых)', 'SandDollar': 'SandDollar',
}


def component_name(field):
    """The part's name in the language on screen, from the map's own field name."""
    field = str(field or '')
    return t(FIELD_KEYS[field]) if field in FIELD_KEYS else field


def _writable(key):
    return key in WRITABLE


def rows(values, mode='normal', out_of_reach=()):
    """One row per SysCfg key: its code, whether it is paired, and what it is paired to.

    A key that was read with a value is paired. A key that was read and came back empty is not
    paired. A key this mode cannot reach is unknown, and the row says the mode cannot reach it
    instead of showing a blank that would read as "not paired".
    """
    values = values or {}
    unreachable = set(out_of_reach or ())
    out = []
    for row in map_keys():
        key = row['key']
        code = str(values.get(key) or '').strip()
        if code:
            state, paired = 'read', 'yes'
        elif key in unreachable:
            state, paired = 'out-of-reach', 'unknown'
        elif mode == 'console':
            state, paired = 'not-in-backup', 'unknown'
        else:
            state, paired = 'not-exposed', 'unknown'
        out.append({'key': key, 'component': component_name(row.get('field') or row.get('meaning') or key),
                    'meaning': row.get('meaning') or '', 'code': code, 'state': state,
                    'paired': paired, 'writable': _writable(key),
                    'part': WRITABLE.get(key, '')})
    return out


def candidates(bench, model, key, current=''):
    """Codes this bench has already seen for this model and key, newest first.

    The set is his own: it holds what other phones of the same model reported for that
    component. A model with nothing recorded has no candidate, and the page says so instead of
    offering a write with a guessed value.
    """
    out = []
    for entry in (bench or {}).get('devices', {}).values():
        if str(entry.get('model') or '') != str(model or ''):
            continue
        code = str((entry.get('codes') or {}).get(key) or '').strip()
        if code and code != str(current or '').strip() and code not in out:
            out.append(code)
    return out


def backup(port, serial, folder, clock=None, read=None):
    """Take the whole SysCfg region as it arrives, then prove it by reading it again.

    `port` is anything with `send(line)` and `read_all()`; the page passes the serial console.
    The file is written as it came, so it can be restored or compared later without this
    program, and the two reads are compared before the backup is called verified.
    """
    if port is None:
        return {'state': 'refused', 'reason': 'no-channel'}
    serial = str(serial or '').strip()
    if not serial:
        return {'state': 'refused', 'reason': 'no-serial'}
    read = read or (lambda: port.send(READ_COMMAND))
    first = read() or ''
    second = read() or ''
    stamp = _now(clock)
    folder = Path(folder) / str(serial).replace('/', '_').replace('\\', '_')
    folder.mkdir(parents=True, exist_ok=True)
    name = stamp.replace(':', '').replace('-', '') + '-syscfg.txt'
    path = folder / name
    path.write_text(first, encoding='utf-8')
    digest = hashlib.sha256(first.encode('utf-8')).hexdigest()
    parsed = parse_print(first)
    record = {'state': 'verified' if first and first == second else 'unverified',
              'serial': serial, 'path': str(path), 'sha256': digest,
              'bytes': len(first.encode('utf-8')), 'at': stamp,
              'keys': len(parsed['values']), 'lines': parsed['lines'],
              'values': parsed['values']}
    if not first:
        record['reason'] = 'no-answer'
    elif first != second:
        record['reason'] = 'changed-between-reads'
    (folder / (name + '.json')).write_text(
        json.dumps({k: v for k, v in record.items() if k != 'values'},
                   ensure_ascii=False, indent=2, sort_keys=True), encoding='utf-8')
    return record


def write_allowed(backup_record, serial, key, value):
    """Whether a write may be attempted at all, and why not when it may not.

    Every check is a fact about this device right now, not a preference: a verified backup for
    this serial, a key the route writes, and a value that is not empty and not already there.
    """
    if not _writable(key):
        return False, 'not-writable'
    value = str(value or '').strip()
    if not value or len(value) > 64 or any(ch in value for ch in '\r\n'):
        return False, 'bad-value'
    if not backup_record:
        return False, 'no-backup'
    if backup_record.get('state') != 'verified':
        return False, 'backup-unverified'
    if str(backup_record.get('serial') or '') != str(serial or ''):
        return False, 'backup-other-serial'
    current = str((backup_record.get('values') or {}).get(key) or '').strip()
    if current == value:
        return False, 'no-code'
    return True, ''


def write(port, serial, key, value, backup_record, confirm, clock=None, read=None):
    """Write one key, then read it back and report what the console actually holds.

    `confirm` is the page's confirmation of the exact component on the exact serial. It is
    compared here rather than trusted, because the sentence the technician agreed to names a
    serial and a key, and a mismatch means the dialog and the write disagree.
    """
    serial = str(serial or '').strip()
    value = str(value or '').strip()
    ok, reason = write_allowed(backup_record, serial, key, value)
    if not ok:
        return {'state': 'refused', 'reason': reason, 'key': key, 'serial': serial}
    confirm = confirm or {}
    if (str(confirm.get('serial') or '') != serial or str(confirm.get('key') or '') != key
            or str(confirm.get('value') or '').strip() != value):
        return {'state': 'refused', 'reason': 'not-confirmed', 'key': key, 'serial': serial}
    if port is None:
        return {'state': 'refused', 'reason': 'no-channel', 'key': key, 'serial': serial}
    read = read or (lambda: port.send(READ_COMMAND))
    sent = port.send(WRITE_COMMAND.format(key=key, value=value)) or ''
    after = parse_print(read() or '')
    got = str(after['values'].get(key) or '').strip()
    state = 'written' if got == value else 'unchanged'
    return {'state': state, 'key': key, 'serial': serial, 'value': value,
            'readback': got, 'console': sent.strip()[:200], 'at': _now(clock),
            'before': str((backup_record.get('values') or {}).get(key) or ''),
            'reason': '' if state == 'written' else 'value-did-not-change'}


class Bench:
    """His own set of codes, grown from what he reads on the bench. One local file, no network.

    Every read stores the model and the codes that phone reported, keyed by its serial, so after
    a few months the set is one nobody sold him. Writes are stored with their read-back, and a
    model counts as tested only where a read-back matched.
    """

    def __init__(self, path):
        self.path = Path(path)

    def _load(self):
        try:
            data = json.loads(self.path.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            return {'version': 1, 'devices': {}, 'writes': []}
        if not isinstance(data, dict):
            return {'version': 1, 'devices': {}, 'writes': []}
        data.setdefault('devices', {})
        data.setdefault('writes', [])
        return data

    def _save(self, data):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix('.tmp')
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True),
                       encoding='utf-8')
        os.replace(tmp, self.path)

    def remember(self, serial, model, values, clock=None):
        """Store what this phone reported. A read never overwrites a code with an empty cell."""
        serial = str(serial or '').strip().lower()
        if not serial:
            return {'stored': False, 'reason': 'no-serial'}
        data = self._load()
        stamp = _now(clock)
        entry = data['devices'].get(serial) or {}
        codes = dict(entry.get('codes') or {})
        for key, value in (values or {}).items():
            value = str(value or '').strip()
            if value:
                codes[key] = value
        merged = {'model': str(model or entry.get('model') or ''),
                  'first': entry.get('first') or stamp, 'last': stamp, 'codes': codes}
        data['devices'][serial] = merged
        self._save(data)
        return {'stored': True, 'first': not entry, 'device': merged}

    def record_write(self, result, model, clock=None):
        """Store a write with its read-back. Only a matched read-back marks the model tested."""
        if not result or result.get('state') not in ('written', 'unchanged'):
            return {'stored': False}
        data = self._load()
        data['writes'].append({'serial': result.get('serial'), 'model': str(model or ''),
                               'key': result.get('key'), 'before': result.get('before', ''),
                               'value': result.get('value'), 'readback': result.get('readback'),
                               'matched': result.get('state') == 'written',
                               'at': result.get('at') or _now(clock)})
        self._save(data)
        return {'stored': True}

    def data(self):
        return self._load()

    def stats(self):
        """The counts the card shows: devices, models, and models a read-back has proved."""
        data = self._load()
        models = {str(entry.get('model') or '') for entry in data['devices'].values()}
        models.discard('')
        tested = {str(w.get('model') or '') for w in data['writes'] if w.get('matched')}
        tested.discard('')
        keys = {}
        for entry in data['devices'].values():
            for key in (entry.get('codes') or {}):
                keys[key] = keys.get(key, 0) + 1
        return {'devices': len(data['devices']), 'models': len(models),
                'tested': sorted(tested), 'keys': keys,
                'writes': len(data['writes']),
                'matched': sum(1 for w in data['writes'] if w.get('matched'))}


class Console(serialport.Port):
    """The Diags console: the one object in this program that writes to a phone.

    `serialport.Port` is read only and stays that way, which its own test checks. This subclass
    is a different thing with a different name, opened only by the pairing card: it sends one
    line and returns what the console printed back. A technician who never opens the pairing
    card never has a writer on any port.

    The console is a text prompt, so a line ends with a carriage return and the answer is
    whatever arrives before it goes quiet. Nothing here retries a write on its own: a write that
    did not take is reported by the read-back, not papered over by a second attempt.
    """

    BAUD = 9600

    def __init__(self, name, baud=BAUD, settle=0.2, wait=1.5, sleep=time.sleep,
                 clock=time.monotonic):
        super().__init__(name, baud)
        self.settle = settle
        self.wait = wait
        self._sleep = sleep
        self._clock = clock

    def send(self, line):
        """Send one line and return everything the console said until it went quiet."""
        if self._handle is None:
            raise serialport.PortClosed(self.name)
        import ctypes
        from ctypes import wintypes
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        data = (str(line).rstrip('\r\n') + '\r').encode('ascii', 'ignore')
        written = wintypes.DWORD(0)
        if not kernel.WriteFile(self._handle, data, len(data), ctypes.byref(written), None):
            code = ctypes.get_last_error()
            raise serialport.PortError(serialport.describe_error(code), self.name, code)
        self._sleep(self.settle)
        end = self._clock() + self.wait
        chunks = []
        while self._clock() < end:
            try:
                chunk = self.read(4096)
            except serialport.PortClosed:
                break
            if chunk:
                chunks.append(chunk)
                end = self._clock() + self.settle
            else:
                self._sleep(0.05)
        return b''.join(chunks).decode('utf-8', 'replace')
