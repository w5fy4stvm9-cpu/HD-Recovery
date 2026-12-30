"""Walk a pasted restore log: the stages it ran, where it stopped, and why.

Read only. Nothing here touches a plan, a signing check or a restore: this module
takes text and returns what the text says.

What it reads
  A full idevicerestore, iTunes or 3uTools restore log. Checkpoint lines look like
  "Checkpoint started id: 0x68B (seal_system_volume)",
  "Checkpoint completed id: 0x132A (...) result=0",
  "Checkpoint FAILURE id: 0x6A6 result=100: ...",
  "CHECKPOINT FAILURE:(FAILURE:6) RESTORED:[0x068B] seal_system_volume", or
  "Checkpoint 0x1503 (update_rose_postseal) failed with result: -1".
  It also names the baseband failure lines a log carries (device didn't accept
  BasebandData and the three that come with it), because a log holding only that line
  used to produce no answer at all.

Four things it refuses to get wrong
  1. A FAILURE line that carries result=0 did not fail: the checkpoint returned
     success. Cleanup checkpoints (cleanup_check_result, cleanup_run_leaks, ...)
     print the previous failure's message again, so the naive reader blames the
     cleanup step instead of the checkpoint that really failed.
  2. "Congratulations! Flashing completed successfully" is printed by 3uTools even
     when the restore failed. A success line after a real failure is reported as a
     trap, not as success.
  3. 0x1001 and 0x2001 mean two different things each (CPU kernel vs baseband X80,
     diagnostic panic vs C2 BootROM). They are reported with both meanings and
     never counted as a checkpoint unless the log names the function.
  4. A baseband line is named, not explained. The line says what the phone or the host
     did; the record's own row for the rejection (0X132A-S) is quoted beside it in the
     record's words, and the plain 0x132A row stays the other reading. Nothing here turns
     either into a cause for this phone.

The checkpoint names come from checkpoints.json, which tools/gen_checkpoints.py
builds from the workbook's log-grounded rows only.
"""
import json
import re
from pathlib import Path

import i18n

BASE = Path(__file__).resolve().parent
DATA = BASE / 'checkpoints.json'

CHECKPOINT = re.compile(
    r'(?i)checkpoint\s+(started|completed|failure|warning)\s+id:\s*0x([0-9a-f]+)'
    r'(?:\s*\(([^)]*)\))?(?:\s*result\s*=\s*(-?\d+))?')
CHECKPOINT_RESTORED = re.compile(
    r'(?i)checkpoint\s+failure:\s*\(failure:\s*(-?\d+)\)\s*restored:\s*\[\s*0x([0-9a-f]+)\s*\]\s*([a-z0-9_]*)')
CHECKPOINT_NAMED = re.compile(
    r'(?i)checkpoint\s+0x([0-9a-f]+)\s*\(([a-z0-9_]+)\)\s*(failed|completed)'
    r'(?:\s*with\s*result:\s*(-?\d+))?')
CHECKPOINT_SIMPLE = re.compile(r'(?i)(started|completed)\s+checkpoint\s+id:\s*0x([0-9a-f]+)')

ERROR_PATTERNS = [
    ('amrestore', re.compile(r'(?i)amrestoreperformrestoremoderestorewitherror\s+failed\s+with\s+error:\s*(-?\d+)')),
    ('flash', re.compile(r'(?i)flash(?:ing)?\s+error\s+code:\s*(-?\d+)')),
    ('idevice', re.compile(r'(?i)unable\s+to\s+restore\s+idevice\(\s*(-?\d+)\s*\)')),
    # 3uTools' own closing line, from the published log of an iPhone 12 Pro stuck at 80%
    # (r/ifixit, 2023): "Failed to restore device(-1)". A log carrying only this line used
    # to produce no error entry at all.
    ('restore', re.compile(r'(?i)failed\s+to\s+restore\s+device\(\s*(-?\d+)\s*\)')),
]
SUCCESS_LINE = re.compile(r'(?i)congratulations[!.,]*\s*flashing\s+completed')

# The baseband lines. Each pattern is a line a real restore log carries, named by where
# it was read rather than guessed at from what an engine might print:
#   'device didn't accept BasebandData'
#       idevicerestore src/restore.c, restore_handle_bb_update_status_msg: the phone
#       answered the BasebandData message with Accepted=false. 3uTools prints the same
#       line, and the workbook's own bridge row for 0x132A records it there.
#   'Unable to send BasebandData data'
#       idevicerestore src/restore.c, restore_send_baseband_data: the restore service
#       refused the data the host sent.
#   'Unable to fetch Baseband TSS'
#       idevicerestore src/restore.c, the baseband ticket request that comes before the
#       data is sent.
#   'error sending data request message (BasebandData): -1'
#       the phone's own log line, quoted beside the same failure in idevicerestore
#       issue #370.
# A recognised line is not a cause and not a verdict. The walk reports the line, the
# word it carries, and - for the rejection - what the record says about it.
BASEBAND_PATTERNS = [
    ('rejected', re.compile(r"(?i)device\s+did(?:\s+not|n[o’']?t)\s+accept\s+BasebandData")),
    ('send', re.compile(r'(?i)unable\s+to\s+send\s+BasebandData\s+data')),
    ('ticket', re.compile(r'(?i)unable\s+to\s+fetch\s+Baseband\s+TSS')),
    ('device', re.compile(r'(?i)error\s+sending\s+data\s+request\s+message\s*\(\s*BasebandData\s*\)')),
]
BASEBAND_LABELS = {
    'rejected': 'Телефон не принял данные модема (BasebandData)',
    'send': 'Данные модема не удалось отправить',
    'ticket': 'Билет TSS модема не получен',
    'device': 'Телефон сообщил об ошибке отправки данных модема',
}

# The device's own record of its last restore, printed by the engine into the log
# file at the start of a restore (idevicerestore asks the phone for SavedDebugInfo;
# src/restore.c in the pinned tree). It is the only panic source that comes from a
# phone that will not boot.
#   "Previous restore exit status: 0"
#   "Panic log is available:"      then the value on the following lines
#   "USB log is available:"        (not read here)
# Every engine line carries a "HH:MM:SS.mmm <Level> " prefix. The value of a
# multi-line field does not, so the next prefixed line is where it ends.
LOGGER_PREFIX = re.compile(r'^\d{2}:\d{2}:\d{2}\.\d{3}\s+<[A-Za-z]+>')
EXIT_LINE = re.compile(r'(?i)previous restore exit status:[ \t]*(.*)$')
PANIC_LINE = re.compile(r'(?i)panic log is available:[ \t]*(.*)$')

# Three states, and the interface draws all three differently. "absent" says the
# log carries no record. It is not a statement that the phone had no panic, and
# the two must never be shown as the same thing.
ABSENT, EMPTY, REPORTED = 'absent', 'empty', 'reported'


def saved_debug(text):
    """The previous restore exit status and the panic log the phone reported."""
    lines = (text or '').splitlines()
    exit_status = {'state': ABSENT, 'value': ''}
    panic_log = {'state': ABSENT, 'value': ''}
    for index, line in enumerate(lines):
        match = EXIT_LINE.search(line)
        if match and exit_status['state'] == ABSENT:
            value = match.group(1).strip()
            exit_status = {'state': REPORTED if value else EMPTY, 'value': value}
            continue
        match = PANIC_LINE.search(line)
        if match and panic_log['state'] == ABSENT:
            body = []
            first = match.group(1).strip()
            if first:
                body.append(first)
            for following in lines[index + 1:]:
                if LOGGER_PREFIX.match(following):
                    break
                body.append(following)
            while body and not body[-1].strip():
                body.pop()
            value = '\n'.join(body)
            panic_log = {'state': REPORTED if value.strip() else EMPTY, 'value': value}
    return {'exit_status': exit_status, 'panic_log': panic_log}
# A workbook gloss can be the failure reading of a step ("FAILURE - failed to
# restore APFS image"). It only belongs to a step that actually failed: next to a
# completed step it would say the opposite of what the log says.
FAILURE_READING = ('failure', 'сбой', '失败', 'فشل')

DEVICE = [
    ('build', re.compile(r'(?im)(?:product buildversion|buildnumber\s*=>|product build version)\s*[:=]\s*([0-9]+[A-Z][0-9]+[a-z]?)')),
    ('product', re.compile(r'(?im)producttype\s*[:=]\s*([A-Za-z0-9,]+)')),
    ('model', re.compile(r'(?im)hardwaremodel\s*[:=]\s*([A-Za-z0-9,]+)')),
    ('ios', re.compile(r'(?im)product\s*version\s*[:=]\s*([0-9][0-9.]*)')),
    ('ecid', re.compile(r'(?im)\becid\s*[:=]\s*(0x[0-9a-f]+|[0-9]+)')),
]

_cache = None


def data():
    global _cache
    if _cache is None:
        raw = json.loads(DATA.read_text(encoding='utf-8'))
        _cache = (raw['checkpoints'], raw['meta'], raw.get('collisions', []), raw.get('bridge', []))
    return _cache


def normalise(text):
    value = str(text).strip().upper().replace('0X', '')
    value = re.sub(r'[^0-9A-F]', '', value)
    return value.zfill(4) if value else ''


def bridge_for(code):
    for row in data()[3]:
        if row['code'] == '0x' + code:
            return row
    return None


def collision_for(code):
    for row in data()[2]:
        if row['code'] == '0x' + code:
            return row
    return None


def events(text):
    """Every checkpoint line in order, with what the line says about it."""
    found = []
    for number, line in enumerate((text or '').splitlines(), 1):
        match = CHECKPOINT.search(line)
        if match:
            state = match.group(1).lower()
            code = normalise(match.group(2))
            function = (match.group(3) or '').strip()
            result = match.group(4)
            found.append({'line': number, 'code': code, 'function': function,
                          'state': state, 'result': int(result) if result is not None else None,
                          'text': line.strip()[:400]})
            continue
        match = CHECKPOINT_RESTORED.search(line)
        if match:
            found.append({'line': number, 'code': normalise(match.group(2)),
                          'function': match.group(3) or '', 'state': 'failure',
                          'result': int(match.group(1)), 'text': line.strip()[:400]})
            continue
        match = CHECKPOINT_NAMED.search(line)
        if match:
            found.append({'line': number, 'code': normalise(match.group(1)),
                          'function': match.group(2), 'state': match.group(3).lower(),
                          'result': int(match.group(4)) if match.group(4) is not None else None,
                          'text': line.strip()[:400]})
            continue
        match = CHECKPOINT_SIMPLE.search(line)
        if match:
            found.append({'line': number, 'code': normalise(match.group(2)), 'function': '',
                          'state': match.group(1).lower(), 'result': None,
                          'text': line.strip()[:400]})
    return found


def baseband(text, language=None):
    """The baseband lines the log carries, each with what the record says about it.

    Read only, like the rest of this module. A line is named by the word it carries and,
    for the rejection, the workbook's own row for it (0X132A-S) is quoted beside it: what
    the record says, with the confidence the record gives it. Neither is turned into a
    cause for this phone, and nothing here decides anything.
    """
    catalog = i18n.catalog()

    def tr(key, **fields):
        return catalog.t(key, language, **fields) if key else None

    # The workbook files the rejection line as its own row, 0X132A-S, beside the plain
    # 0x132A row. They are two readings and must never collapse into one: this row is the
    # phone rejecting the data, 0x132A alone is the restore reaching the baseband step with
    # no programmer in the firmware.
    record = (data()[0] or {}).get('132A-S')
    rows = []
    for number, line in enumerate((text or '').splitlines(), 1):
        for kind, pattern in BASEBAND_PATTERNS:
            if not pattern.search(line):
                continue
            row = {'line': number, 'kind': kind, 'label': tr(BASEBAND_LABELS[kind]),
                   'text': line.strip()[:400]}
            if kind == 'rejected' and record:
                row['record'] = {'code': record['code'],
                                 'reading': tr(record.get('gloss')),
                                 'confidence': tr(record.get('confidence')),
                                 'models': record.get('models', '')}
            rows.append(row)
            break
    return rows


def walk(text, language=None):
    """What the log did, where it stopped and what it ended on."""
    catalog = i18n.catalog()

    def tr(key, **fields):
        return catalog.t(key, language, **fields) if key else None

    checkpoints, meta, _collisions, _bridge = data()
    cleanup = set(meta.get('cleanup', []))
    lines = (text or '').splitlines()
    seen = events(text)

    device = {}
    for field, pattern in DEVICE:
        match = pattern.search(text or '')
        if match:
            device[field] = match.group(1)
    for field in ('build', 'product', 'model', 'ios', 'ecid'):
        device.setdefault(field, '')

    stages, traps, errors = [], [], []
    real_failures = []
    replays = []
    for event in seen:
        entry = checkpoints.get(event['code'])
        if entry and entry.get('kind') == 'sample':
            # A row the workbook records as a status sample is not a checkpoint. It stays in
            # the data labelled as what it is, and a log line carrying that code is answered
            # as a code this reference does not hold.
            entry = None
        is_cleanup = event['code'] in cleanup or (entry or {}).get('identifier', '').startswith('cleanup_')
        replay = event['state'] == 'failure' and event['result'] == 0
        stage = {
            'code': '0x' + event['code'],
            # The identifier is what the technician compares against the log line,
            # so it is handed over exactly as the log and the data file spell it.
            'identifier': (entry or {}).get('identifier', ''),
            'function': tr((entry or {}).get('function')) or event['function'],
            'gloss': tr((entry or {}).get('gloss')),
            'description': tr((entry or {}).get('description')),
            'category': tr((entry or {}).get('category')),
            'confidence': tr((entry or {}).get('confidence')),
            'kind': (entry or {}).get('kind', ''),
            'namespace': (entry or {}).get('namespace', ''),
            'models': (entry or {}).get('models', ''),
            'known': entry is not None,
            'state': 'replay' if replay else ('cleanup' if is_cleanup and event['state'] == 'failure' else event['state']),
            'result': event['result'],
            'line': event['line'],
            'text': event['text'],
        }
        if stage['gloss'] and stage['state'] in ('started', 'completed') \
                and stage['gloss'].strip().lower().startswith(FAILURE_READING):
            stage['gloss'] = ''
        collision = collision_for(event['code'])
        if collision:
            stage['collision'] = {'kernel': tr(collision['kernel']), 'baseband': tr(collision['baseband']),
                                  'rule': collision['rule']}
            traps.append({'kind': 'collision', 'code': stage['code'],
                          'kernel': tr(collision['kernel']), 'baseband': tr(collision['baseband'])})
        stages.append(stage)
        if event['state'] == 'failure' and not replay:
            if is_cleanup:
                replays.append(stage)
            else:
                real_failures.append(stage)
        elif replay:
            replays.append(stage)

    for kind, pattern in ERROR_PATTERNS:
        for number, line in enumerate(lines, 1):
            for match in pattern.finditer(line):
                code = match.group(1)
                if code not in [item['code'] for item in errors]:
                    errors.append({'code': code, 'source': kind, 'line': number,
                                   'text': line.strip()[:400]})

    baseband_lines = baseband(text, language)

    stopped = None
    if real_failures:
        last = real_failures[-1]
        stopped = dict(last)
        stopped['why'] = tr('остановился здесь')
        link = bridge_for(last['code'][2:])
        if link:
            stopped['bridge'] = {'errors': link['errors'], 'progress': tr(link['progress']),
                                 'domain': tr(link['domain']), 'how': tr(link['how']),
                                 'confidence': tr(link.get('confidence')), 'stage': link['stage']}
    elif stages:
        last = stages[-1]
        if last['state'] == 'started':
            stopped = dict(last)
            stopped['why'] = tr('журнал заканчивается внутри этого шага')
        elif last['state'] == 'completed':
            stopped = dict(last)
            stopped['why'] = tr('последний шаг завершён; ошибки в журнале нет')

    if SUCCESS_LINE.search(text or '') and (real_failures or replays):
        traps.append({'kind': 'success_after_failure',
                      'code': (real_failures[-1]['code'] if real_failures else '')})
    if replays:
        traps.append({'kind': 'cleanup_replay',
                      'codes': [item['code'] for item in replays],
                      'origin': real_failures[-1]['code'] if real_failures else ''})

    notes = [tr('Показаны только шаги, которые встречаются в журналах: строки справочника, отмеченные как вывод или прогноз, не используются.'),
             tr('Шаг очистки повторяет сообщение предыдущего сбоя и никогда не считается точкой остановки.')]
    if baseband_lines:
        notes.append(tr('Строка модема опознана по записи; причина из неё не выводится.'))
    return {
        'device': device,
        'saved_debug': saved_debug(text),
        'checkpoints': len([stage for stage in stages if stage['known']]),
        'stages': stages,
        'stopped': stopped,
        'errors': errors,
        'baseband': baseband_lines,
        'traps': traps,
        'lines': len(lines),
        'notes': notes,
    }
