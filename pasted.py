"""Whatever the technician copied, read as the thing it is.

A technician copies text out of the program he already has open and pastes it here, and that
text can be a full .ips report copied as text, a plain-text panic log, or a restore log from
idevicerestore, iTunes or 3uTools. Other programs wrap their own lines around what they print,
so detection looks for the markers each kind writes rather than at the first line, and the
answer always says which kind was read: a panic report read as a flash log gives a confident
verdict about the wrong thing.

Nothing is guessed when the text is neither: it is called unknown, with what was looked for.
"""
import json
import re

import fuseread
import logcheck
import panicread

KINDS = ('panic-ips', 'panic-text', 'flash-log', 'fuse-dump', 'unknown', 'empty', 'unreadable')

# The sentence for each kind, as a catalogue key.
LABELS = {
    'panic-ips': 'Отчёт паники (.ips), вставленный текстом',
    'panic-text': 'Текстовая запись паники',
    'flash-log': 'Журнал восстановления',
    'fuse-dump': 'Дамп предохранителей (soc --properties)',
    'unknown': 'Текст не распознан',
    'empty': 'Пустой текст',
    # The clipboard itself could not be read: a different fact from an empty one.
    'unreadable': 'Буфер обмена не прочитан',
}

# What each kind writes, in the form it writes it. A wrapper line from another program around
# the report does not hide these.
PANIC_MARKERS = (r'^panic\(cpu ', r'^Debugger message: ', r'^Paniclog version: ',
                 r'Kernel Extensions in backtrace:', r'^OS version: ', r'^Kernel version: ')
FLASH_MARKERS = (r'idevicerestore', r'3uTools', r'iTunes', r'Recovery Mode', r'DFU Mode',
                 r'Restoring', r'Restore completed', r'AppleMobileDevice', r'Checking filesystem',
                 r'CHECKPOINT FAILURE', r'SpaceNeededForRestore', r'restore behavior',
                 r'Software payload version', r'Cryptex1', r'Transfer: Failed')


def _documents(text):
    """The JSON documents anywhere in the text, so a wrapper line from another program around
    a pasted .ips does not hide the report from the parser that reads it."""
    found, index, decoder = [], 0, json.JSONDecoder()
    while True:
        start = text.find('{', index)
        if start < 0:
            return found
        try:
            value, end = decoder.raw_decode(text, start)
        except ValueError:
            index = start + 1
            continue
        found.append(value)
        index = end


def detect(text):
    """Which kind of report this text is, from what the text itself carries."""
    raw = str(text or '')
    if not raw.strip():
        return 'empty'
    # An .ips copied as text keeps both of its JSON documents, so both markers are required.
    if re.search(r'"bug_type"\s*:', raw) and re.search(r'"panicString"\s*:', raw):
        return 'panic-ips'
    if any(re.search(pattern, raw, re.M) for pattern in PANIC_MARKERS):
        return 'panic-text'
    if any(re.search(pattern, raw, re.I) for pattern in FLASH_MARKERS):
        return 'flash-log'
    # A fuse dump is checked before the log parser has the last word: its property lines look
    # like nothing else, and the command line at the top of a real one names it outright.
    if fuseread.looks_like(raw):
        return 'fuse-dump'
    # The parser that owns the kind decides last, so a real log with words we did not list is
    # still recognised as one.
    try:
        log = logcheck.walk(raw)
    except Exception:  # noqa: BLE001 - a text no parser accepts is unknown, not a crash
        log = {}
    if any(log.get(key) for key in ('stages', 'checkpoints', 'errors', 'stopped', 'traps')):
        return 'flash-log'
    return 'unknown'


def read(text, language=None):
    """The kind, its label, and the verdict from the parser that kind belongs to."""
    kind = detect(text)
    raw_text = str(text or '')
    out = {'kind': kind, 'label': LABELS[kind], 'panic': None, 'log': None, 'fuse': None,
           'bytes': len(raw_text)}
    if kind in ('panic-ips', 'panic-text'):
        documents = _documents(raw_text) if kind == 'panic-ips' else []
        body = '\n'.join(json.dumps(d) for d in documents) if documents else raw_text
        out['panic'] = panicread.with_summary(panicread.read_text(body))
    elif kind == 'flash-log':
        out['log'] = logcheck.walk(raw_text, language)
    elif kind == 'fuse-dump':
        out['fuse'] = fuseread.read(raw_text)
        # A dump of another chip, or one with no model line, is not a fuse card: the label says
        # what was read and the payload carries why it is not answered.
        if out['fuse']['kind'] in ('other-model', 'no-model'):
            out['label'] = out['fuse']['label']
    return out


def summary(report):
    """The few facts the card prints for a panic, and nothing the report did not say."""
    report = report or {}
    return {'product': report.get('product') or '',
            'build': report.get('build') or '',
            'reason': report.get('reason') or '',
            'crash_type': report.get('crash_type') or '',
            'kexts': len(report.get('kexts') or []),
            'watchdog': (report.get('verdict') or {}).get('kind') == 'watchdog'}
