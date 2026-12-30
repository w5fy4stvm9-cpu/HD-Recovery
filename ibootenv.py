"""The iBoot environment: the whole set of variables the bootloader holds, read as it prints them.

Three rules this module keeps, because a panel that breaks any of them wastes the technician's
bench time:

  * it never asks for a fixed list of names. The variable set differs between iBoot generations
    and chipsets, and a name guessed here comes back empty on a phone that spells it another
    way. The read asks the phone for the whole set - `getenv`, and `printenv` on the builds
    that only carry that spelling (iBoot-204's own command list says "printenv print one or all
    environment variables"; iBoot-636.66.33 lists getenv/setenv/saveenv) - and shows what came
    back;
  * the per-name form is used only after the whole set failed, and only for the names that
    answer itself printed. Nothing else is asked;
  * a variable the phone did not print is absent. It is never a blank row, never a zero, and
    never a value copied from a neighbouring field or from what that model usually has.

The format is the shell's own, as captured from iBoot-204:

    ] printenv
     config_board = 'n45ap'
    P auto-boot = 'false'
     boot-args = 'debug=0x8 kextlog=0xfff cpus=1 rd=disk0s1'

A leading single letter marks a persistent variable (P), then the name, then " = " and a value
that is usually quoted with single quotes. The prompt and the echoed command arrive over USB
with the rest of the answer and are dropped here; a line that is not a pair is counted, not
hidden, so the panel can say how much of the answer it could read.

What is read here is the environment only. The identity the bootloader prints (CPID, BDID,
ECID, ...) comes from `irecovery -q` and is handed in, so one panel shows both without this
module spawning a second tool. Nothing is written to the phone: no setenv, no saveenv, no
reboot.
"""
import json
import re
from datetime import datetime, timezone
from pathlib import Path

import core as c
import ibootconsole
from i18n import catalog, direction, get_language

# The whole-set spellings, in the order they are tried. Both are the shell's own words; neither
# is a variable name, so nothing here depends on what a given iBoot generation calls its data.
WHOLE = ('getenv', 'printenv')
# The whole set is many more bytes than one line's answer, so the window is wider than the
# console's default. A phone that has not finished printing in this window is still read: what
# arrived is parsed, and the count of unread lines says the rest did not come.
DRAIN_MS = 1500
# How many names the fallback may ask for. Each one is its own USB round trip, and a phone that
# printed a hundred names would otherwise hold the button for a minute and a half.
NAME_LIMIT = 24
# The words a RELEASE iBoot answers with when it does not hold a name (the HomePod mini's
# iBoot-13822 answers "false" for boot-args, debug-enabled and firmware-version, none of which
# it carries). They are never treated as variable names in the fallback.
NOT_FOUND = ('false', 'not found', 'notfound', 'n/a')
# The shell's own command words. They are never variable names, and the echoed command in an
# answer is not always the line that was just sent (a prompt carries the previous one).
SHELL_WORDS = ('getenv', 'printenv', 'setenv', 'saveenv', 'clearenv')

# The variables the panel surfaces first, by the meaning they carry rather than by a list of
# names to ask for: a rule matches a name the phone printed, and a rule nothing matches adds
# no row. The label is a catalogue key, so the group reads in the chosen language.
GROUPS = (
    ('auto-boot', 'Автозагрузка'),
    ('boot-args', 'Аргументы загрузки'),
    ('stage', 'Последний этап загрузки'),
    ('radio', 'Радиомодуль'),
)
GROUP_KEYS = {'auto-boot': ('auto-boot',), 'boot-args': ('boot-args',),
              'stage': ('stage', 'breadcrumb'), 'radio': ('radio', 'baseband')}
LABELS = dict(GROUPS)

# What the bootloader answers in `irecovery -q`, in the order the panel shows it. CPRT and SDOM
# are on the list because the identity is shown whole; the pinned libirecovery does not print
# them, so on those builds they are simply absent from the rows.
IDENTITY = ('CPID', 'BDID', 'ECID', 'CPRT', 'CPRV', 'CPFM', 'SCEP', 'IBFL', 'SRTG',
            'NONC', 'SNON', 'SDOM', 'SRNM')

# A pair: an optional one-letter marker, the name, " = ", the value. The name class carries the
# hyphen and the dot because iBoot's own names do (auto-boot, com.apple.System.boot-nonce), and
# the question mark because iBoot-204 printed a variable named "?".
PAIR = re.compile(r'^(?:([A-Za-z?])\s+)?([A-Za-z0-9_.:@+\-?]{1,64})\s*=\s*(.*)$')
TOKEN = re.compile(r'^[A-Za-z0-9_.:@+\-?]{1,64}$')
PROMPT = re.compile(r'^[\]>]\s?')


def _lines(reply):
    """The answer as lines, without the CR Windows tools add and without the shell's prompt."""
    for raw in str(reply or '').replace('\r', '').split('\n'):
        line = PROMPT.sub('', raw.strip()).strip()
        if line:
            yield line


def parse(reply, sent=''):
    """Every variable one answer carried, in the order the phone printed it.

    `sent` is the line that was sent, so its echo - which arrives with the answer over USB - is
    not counted as a line the parser failed to read.
    """
    found, seen, unread = [], set(), 0
    for index, line in enumerate(_lines(reply), start=1):
        if sent and line == str(sent).strip():
            continue
        pair = PAIR.match(line)
        if not pair:
            unread += 1
            continue
        mark, name, value = pair.group(1) or '', pair.group(2), pair.group(3).strip()
        if len(value) >= 2 and value.startswith("'") and value.endswith("'"):
            value = value[1:-1]
        if name in seen:
            continue
        seen.add(name)
        # `raw` is the line exactly as the bootloader printed it, and `line` is its place in
        # the answer: the raw table shows the first, and a copy or a diff refers to the second.
        found.append({'name': name, 'value': value, 'persistent': mark.upper() == 'P',
                      'line': index, 'raw': line})
    return {'variables': found, 'unread': unread}


def names_in(reply, sent=''):
    """The names an answer carried, for the fallback: pairs, or a list of bare tokens.

    A single bare line is not a list: it is one value (a RELEASE iBoot answers `getenv <name>`
    with just the value), and reading it as a name would make the fallback ask the phone for a
    variable called "true".
    """
    lines = [line for line in _lines(reply) if not (sent and line == str(sent).strip())]
    listed = len(lines) > 1
    found = []
    for line in lines:
        pair = PAIR.match(line)
        if pair:
            name = pair.group(2)
        elif listed and TOKEN.match(line):
            name = line
        else:
            continue
        if not name or name.lower() in NOT_FOUND or name.lower() in SHELL_WORDS or name in found:
            continue
        found.append(name)
    return found


def value_of(reply, name):
    """The value one per-name answer gives for `name`, or None when it gave none.

    Two shapes are accepted because both are the shell's own: a pair (name = 'value'), which is
    what iBoot-204 printed, and the bare value a RELEASE iBoot prints for a single name. The
    bare shape is why the fallback only asks about names the phone itself listed: a bare "false"
    from a name the phone never carried would otherwise read as a value.

    A bare line is rejected when it names one of the shell's own commands: a refusal comes back
    as "getenv: not allowed", and taking that as the value would put a sentence where a value
    belongs. A multi-word value is kept, because boot-args is one.
    """
    lines = [line for line in _lines(reply)]
    for line in lines:
        pair = PAIR.match(line)
        if pair and pair.group(2) == name:
            value = pair.group(3).strip()
            if len(value) >= 2 and value.startswith("'") and value.endswith("'"):
                value = value[1:-1]
            return value
    if len(lines) == 1 and lines[0] != name and lines[0].lower() not in NOT_FOUND:
        head = re.split(r'[^A-Za-z]+', lines[0].strip(), 1)[0].lower()
        if head not in SHELL_WORDS:
            return lines[0]
    return None


def reason_for(mode):
    """The name of the state that stops a read, from the mode the phone is in."""
    return {'booted': 'normal_mode', 'dfu': 'dfu_mode', 'portdfu': 'dfu_mode',
            'noengine': 'no_engine', 'absent': 'not_connected', 'wtf': 'other_mode',
            'restore': 'other_mode'}.get(mode or '', 'other_mode')


def identity_rows(fields):
    """The identity rows for what `irecovery -q` printed, in the panel's own order.

    A key the tool did not print, or printed as N/A, has no row: the bootloader did not answer
    it on this phone, and a row with a dash in it would read as a field that came back empty.
    """
    rows = []
    for key in IDENTITY:
        value = str((fields or {}).get(key) or '').strip()
        if not value or value.upper() == 'N/A':
            continue
        rows.append({'key': key, 'value': value})
    return rows


def group_of(name):
    """The group a variable belongs to, by what its name says, or '' for the rest of the list."""
    low = str(name or '').strip().lower()
    for group, parts in GROUP_KEYS.items():
        if low in parts or any(part in low for part in parts):
            return group
    return ''


def read(root, mode=None, runner=None, identity=None, identity_argv=None):
    """Ask the phone for its whole environment, and report exactly what it answered.

    `runner` takes (tool_path, args, timeout) and returns (rc, stdout, stderr); it exists for the
    tests and the renders. `identity` is the `irecovery -q` fields the caller already read.
    """
    mode = c.attached_state(root, 20)[0] if mode is None else mode
    fields = dict(identity or {})
    reading = {'state': '', 'reason': '', 'mode': mode, 'command': '', 'method': 'none',
               'names_source': '', 'variables': [], 'identity': identity_rows(fields),
               'device': {'product': str(fields.get('PRODUCT') or ''),
                          'model': str(fields.get('MODEL') or ''),
                          'name': str(fields.get('NAME') or '')},
               'fields': fields, 'asked': 0, 'drain_ms': DRAIN_MS, 'unread': 0, 'said': '',
               # Every command that actually ran, in the order it ran, as the engine built
               # it. The panel prints this list; it never writes a sentence that looks like it.
               'commands': ([list(identity_argv)] if identity_argv else [])}
    if mode != 'recovery':
        # In DFU the phone runs the DFU image and answers DFU class requests, not iBoot's
        # command interpreter; in Normal there is no bootloader to ask at all.
        return {**reading, 'state': 'blocked', 'reason': reason_for(mode)}
    answers = []
    for command in WHOLE:
        answer = ibootconsole.run(root, command, drain_ms=DRAIN_MS, mode=mode, runner=runner)
        if answer['outcome'] in ('blocked', 'failed'):
            # The tool names why before or during the send: that name is the answer, and no
            # second spelling is tried against a phone that never got the first line.
            return {**reading, 'state': answer['outcome'], 'command': command,
                    'reason': answer.get('reason') or ('open_failed' if answer['outcome'] == 'blocked' else 'send_failed')}
        answers.append((command, answer.get('reply') or ''))
        if answer.get('argv'):
            reading['commands'].append(list(answer['argv']))
        parsed = parse(answer.get('reply'), command)
        if parsed['variables']:
            return {**reading, 'state': 'ok', 'command': command, 'method': 'whole',
                    'variables': parsed['variables'], 'unread': parsed['unread']}
    if not any(reply.strip() for _command, reply in answers):
        # The phone said nothing at all in the window: that is not an empty environment, and
        # saying so keeps "the phone printed no variables" apart from "the read did not happen".
        return {**reading, 'state': 'failed', 'reason': 'no_reply',
                'command': answers[0][0] if answers else ''}
    # The whole set did not arrive as pairs. Ask by name - first for the names the answer itself
    # printed, and when it printed none, for the names of the published RELEASE whitelist. The
    # phone's own line is kept, because "the phone refused" is its sentence to make, not ours.
    names, source = [], ''
    for command, reply in answers:
        for name in names_in(reply, command):
            if name not in names:
                names.append(name)
    if not names:
        names, source = list(WHITELIST), WHITELIST_SOURCE
    names = names[:NAME_LIMIT]
    # The phone's own refusal lines. A per-name answer that repeats one of them is the phone
    # still refusing, not a value: without this a refusal would become auto-boot = "getenv: not
    # allowed" and the panel would show a sentence where a value belongs.
    refused = {line for command, reply in answers for line in _lines(reply) if line != command}
    variables = []
    for name in names:
        answer = ibootconsole.run(root, 'getenv ' + name, mode=mode, runner=runner)
        if answer.get('argv'):
            reading['commands'].append(list(answer['argv']))
        if answer.get('outcome') != 'reply':
            continue
        if {line for line in _lines(answer.get('reply') or '')} & refused:
            continue
        value = value_of(answer.get('reply'), name)
        if value is None:
            continue
        variables.append({'name': name, 'value': value, 'persistent': False, 'line': 0,
                          'raw': '%s = %s' % (name, value)})
    said = ''
    for command, reply in answers:
        for line in _lines(reply):
            if line != command:
                said = line[:160]
                break
        if said:
            break
    if variables:
        return {**reading, 'state': 'ok', 'command': 'getenv', 'method': 'names',
                'names_source': source, 'variables': variables, 'asked': len(names), 'said': said}
    if not source:
        # The phone listed its own names and then answered for none of them: that is a read
        # that came back with nothing in it, not a refusal.
        return {**reading, 'state': 'empty', 'reason': 'no_values', 'said': said,
                'asked': len(names), 'command': answers[0][0] if answers else ''}
    # The phone refused the whole set and answered for none of the whitelist names: that is the
    # state a commercial recovery on a release build reports, and it is shown as such - never
    # as an empty screen and never as a raw error.
    return {**reading, 'state': 'restricted', 'reason': 'restricted', 'said': said,
            'asked': len(names), 'names_source': source,
            'command': answers[0][0] if answers else ''}


def sentence(reading):
    """The one sentence that says what this reading is, as a catalogue key and its values."""
    reading = reading or {}
    state = reading.get('state') or ''
    if state == 'ok':
        return {'key': 'Прочитано с телефона: переменных {n}.',
                'fields': {'n': len(reading.get('variables') or [])}}
    if state == 'empty':
        # Two different reads come back empty: a phone that named no variable, and a phone that
        # named them and then answered for none. They are not the same answer to a technician.
        key = ('Телефон назвал переменные, но значений не дал: ни одна не прочитана.'
               if reading.get('reason') == 'no_values'
               else 'Телефон ответил и не назвал ни одной переменной среды.')
        return {'key': key, 'fields': {}}
    reason = reading.get('reason') or ''
    blocked = {
        'normal_mode': 'Телефон в обычном режиме: среду iBoot читают в Recovery.',
        'dfu_mode': 'В DFU телефон отвечает на запросы DFU, а не на команды iBoot. Нужен Recovery.',
        'not_connected': 'Телефон не подключён: среду iBoot читают в Recovery.',
        'no_engine': 'Движок не подготовлен: инструмента консоли нет.',
        'tool_missing': 'В движке нет iboot_console.exe: подготовьте движок заново.',
        'kis_mode': 'Телефон в режиме Debug USB (KIS): консоль iBoot в нём недоступна.',
        'other_mode': 'Другой режим: среду iBoot читают в Recovery.',
        'send_failed': 'Среда не прочитана: команда не ушла в телефон.',
        'open_failed': 'Среда не прочитана: сессия USB не открылась.',
        'tool_failed': 'Среда не прочитана: инструмент консоли не запустился.',
        'tool_usage': 'Среда не прочитана: инструмент консоли ответил ошибкой использования.',
        'too_long': 'Среда не прочитана: команда не ушла в телефон.',
        'no_variables': 'Телефон ответил и не назвал ни одной переменной среды.',
        'no_reply': 'Телефон ничего не прислал за {ms} мс.',
        'restricted': 'Телефон отказал в чтении среды: на релизной сборке iBoot среда ограничена списком, '
                      'и в коммерческом Recovery остаётся только опрос опознания.',
    }
    if reason == 'no_reply':
        return {'key': blocked['no_reply'], 'fields': {'ms': int(reading.get('drain_ms') or 0)}}
    return {'key': blocked.get(reason, 'Среда не прочитана: команда не ушла в телефон.'), 'fields': {}}


def nonce_change(earlier, current_document, file=''):
    """What the stored snapshots prove about the AP nonce, and nothing more.

    The line states one fact - the value differs from the previous reading, taken at a stated
    time - or that there is nothing to compare with yet. It is never a verdict about the RNG or
    about NVRAM, because a stored snapshot cannot support one.
    """
    current = (((current_document or {}).get('device') or {}).get('nonces') or {}).get('ap') or {}
    earlier = earlier or {}
    if not earlier:
        return {'state': 'none', 'current': current.get('value') or '',
                'previous': '', 'previous_at': '', 'file': ''}
    previous = (((earlier.get('device') or {}).get('nonces')) or {}).get('ap') or {}
    at = str((earlier.get('generated') or {}).get('local') or '')
    if not previous.get('value') or not current.get('value'):
        return {'state': 'none', 'current': current.get('value') or '',
                'previous': previous.get('value') or '', 'previous_at': at, 'file': file}
    same = str(previous['value']).strip().lower() == str(current['value']).strip().lower()
    return {'state': 'same' if same else 'differs',
            'current': current['value'], 'previous': previous['value'],
            'previous_at': at, 'file': file}


def method_key(reading):
    """The line that says how the values were obtained, as a catalogue key."""
    reading = reading or {}
    method = reading.get('method') or ''
    if method == 'whole':
        return 'Телефон назвал переменные сам: список имён программа не задаёт.'
    if method == 'names' and reading.get('names_source'):
        return 'Среду целиком телефон не отдал: значения запрошены по именам из опубликованного списка ({source}).'
    if method == 'names':
        return 'Среду целиком телефон не прислал: значения запрошены по именам, которые он назвал ({n}).'
    return ''


def panel(reading, change=None, nonce_change=None):
    """The panel's own model: identity, checks, the pinned summary, then every row as printed.

    Rows come from the reading and nowhere else, so a variable the phone did not report has no
    row at all. `change` is the diff against the previous snapshot; it adds to a row what the
    earlier read said, and never invents a row for a name this read did not carry.
    """
    reading = reading or {}
    variables = list(reading.get('variables') or [])
    change = change or {}
    before = {row.get('name'): row.get('before') for row in change.get('changed') or []}
    added = set(change.get('added') or [])
    rows = []
    for item in variables:
        name = item.get('name') or ''
        mark = 'changed' if name in before else ('added' if name in added else '')
        rows.append({'name': name, 'value': item.get('value') or '',
                     'raw': item.get('raw') or '', 'persistent': bool(item.get('persistent')),
                     'line': int(item.get('line') or 0),
                     'label': LABELS.get(group_of(name), ''),
                     'change': mark, 'before': before.get(name) or ''})
    return {'state': reading.get('state') or '',
            'sentence': sentence(reading),
            'identity': list(reading.get('identity') or []),
            # A check is a statement about a value that was read. With no identity read there is
            # no nonce to check, and two "not reported" rows would read as a phone that answered
            # and withheld them.
            'checks': (list(reading.get('checks') or nonces(reading.get('fields') or {})[1])
                       if reading.get('identity') else []),
            'summary': summary(variables),
            'rows': rows,
            'diff': dict(change or {}),
            'removed': list(change.get('removed') or []),
            'count': len(variables),
            'mode': reading.get('mode') or '', 'command': reading.get('command') or '',
            'asked': int(reading.get('asked') or 0), 'unread': int(reading.get('unread') or 0),
            # The phone's own line is shown where it is an answer: a refusal. In the empty
            # state it is a name from a list, and printing it as a sentence would mislead.
            'said': (reading.get('said') or '') if reading.get('state') == 'restricted' else '',
            'commands': [list(argv) for argv in (reading.get('commands') or [])],
            'nonce_change': dict(nonce_change or {}),
            'method_key': method_key(reading),
            'method_fields': {'n': int(reading.get('asked') or 0),
                              'source': reading.get('names_source') or ''}}


# ---------------------------------------------------------------------------------------
# The names a RELEASE iBoot will answer for, when the whole set is refused.
#
# This is not a guess and it is not this program's list: it is the getenv whitelist printed in
# *OS Internals (Jonathan Levin), iBoot chapter, read out of iBoot-5540 - "The RELEASE builds of
# iBoot allow a very limited subset of environment variables to be set or read from the NVRAM,
# using two whitelist tables - one for setenv and the other for getenv." The names are asked
# only after the whole-set command was refused, every value shown is still the phone's own
# answer, and a name from this table that the phone does not carry stays absent.
WHITELIST_SOURCE = ('*OS Internals, iBoot (iBoot-5540), getenv whitelist')
WHITELIST = (
    'auto-boot', 'backlight-level', 'boot-command', 'com.apple.System.boot-nonce',
    'debug-uarts', 'device-material', 'display-rotation', 'display-vsh-comp', 'idle-off',
    'is-tethered', 'darkboot', 'ota-breadcrumbs', 'boot-breadcrumbs', 'recovery-breadcrumbs',
    'com.apple.System.tz0-size', 'com.apple.System.rtc-offset', 'pwr-path', 'upgrade-retry',
    'preserve-debuggability',
    # boot-args is in the setenv table of the same capture, not in the getenv one. It is asked
    # because it is the one variable a technician reads first, and on a build that does not
    # carry it the phone answers nothing and the row is simply absent.
    'boot-args',
)

# The meanings the same source states for a name, word for word where it gives one. A name it
# does not gloss gets no label: a label without a source is the guess this panel must not make.
SOURCED_LABELS = (
    ('auto-boot', 'Boolean: boot boot-command, or stop'),
    ('backlight-level', 'Integer specifying display brightness'),
    ('boot-command', "'fsboot', 'upgrade', etc."),
    ('com.apple.System.boot-nonce', 'Seed for APTicket nonce'),
    ('debug-uarts', 'Debug flags (3 = Serial UART)'),
    ('display-rotation', 'Rotate display (on watches)'),
    ('idle-off', 'Turn off after # of seconds idle'),
    ('is-tethered', 'Connected to USB?'),
    ('ota-breadcrumbs', 'OTA update progress'),
    ('boot-breadcrumbs', 'Boot breadcrumbs'),
    ('recovery-breadcrumbs', 'Recovery update progress'),
    ('com.apple.System.tz0-size', 'SEP memory'),
    ('com.apple.System.rtc-offset', 'RTC Offset'),
)

# What a pinned row's flag may be. There is no fault and no error: a flag points at something
# to look at, and the diagnosis is the technician's.
FLAGS = ('note', 'warning')
# The words that pin a variable by its own text. Matched, never interpreted.
TEXT_FLAG = ('err', 'fail', 'panic')

# The two nonces the bootloader prints, and the two checks that go with them. A nonce is
# reported as the hex the tool printed: no expected length is asserted, because the tool
# prints the size it got and this program has no source for a per-chip expected size.
NONCES = (('ap', 'NONC'), ('sep', 'SNON'))

SNAPSHOT_KEEP = 50


def nonce(fields, key):
    """One nonce as printed, with the three things that can be said about it without a guess."""
    raw = str((fields or {}).get(key) or '').strip()
    if not raw or raw.upper() == 'N/A':
        return {'key': key, 'state': 'missing', 'value': '', 'bytes': 0, 'all_zero': None}
    value = raw.lower()
    if not re.fullmatch(r'[0-9a-f]+', value) or len(value) % 2:
        return {'key': key, 'state': 'malformed', 'value': raw, 'bytes': len(value) // 2,
                'all_zero': None}
    zero = set(value) == {'0'}
    return {'key': key, 'state': 'zero' if zero else 'ok', 'value': raw,
            'bytes': len(value) // 2, 'all_zero': zero}


def nonces(fields):
    """The two nonces, and the checks list that travels with them."""
    found = {name: nonce(fields, key) for name, key in NONCES}
    # The label travels with the check: the page prints what it is given rather than keeping
    # its own copy of the two names, so the two can never drift apart.
    labels = {'ap': 'AP NONC', 'sep': 'SEP SNON'}
    checks = [{'id': '%s-nonce' % name, 'label': labels[name], 'state': record['state'],
               'detail': {'bytes': record['bytes'], 'all_zero': record['all_zero']}}
              for name, record in found.items()]
    return found, checks


def summary(variables):
    """The rows the panel pins above the full table, and nothing else.

    Each row carries the rule that pinned it, so the panel can be read back as "why is this
    here". A rule that matches nothing pins nothing: the summary is never a template.
    """
    pinned = []
    for item in variables:
        name = str(item.get('name') or '')
        low = name.lower()
        value = str(item.get('value') or '')
        rule, label = '', ''
        # The rule says why the row is pinned; the flag says how loudly. They are separate
        # because a radio variable can also be the one carrying the word "err": the row stays
        # in the radio group and its flag still points at the text.
        text_flag = any(word in low for word in TEXT_FLAG) or any(word in value.lower() for word in TEXT_FLAG)
        if low == 'auto-boot':
            rule, label = 'auto-boot', LABELS['auto-boot']
        elif low == 'boot-args':
            rule, label = 'boot-args', LABELS['boot-args']
        elif 'breadcrumb' in low or 'stage' in low:
            rule, label = 'breadcrumb', LABELS['stage']
        elif 'radio' in low or 'baseband' in low:
            rule, label = 'radio', LABELS['radio']
        elif text_flag:
            rule = 'text-flag'
        if not rule:
            continue
        # false is a warning, not a fault: the phone will not boot on its own. Nothing else
        # here is ever louder than the two levels, and neither of them is a diagnosis.
        flag = 'warning' if text_flag or (low == 'auto-boot' and value.strip().lower() in ('false', '0', 'no')) else 'note'
        pinned.append({'rule': rule, 'name': name, 'value': value, 'flag': flag, 'label': label})
    counts = {name: sum(1 for row in pinned if row['flag'] == name) for name in FLAGS}
    return {'pinned': pinned, 'counts': counts}


def labels_for(variables):
    """The sourced meaning of each name the phone reported, where a source states one."""
    printed = {str(item.get('name') or '') for item in variables}
    return [{'name': name, 'meaning': meaning, 'source': WHITELIST_SOURCE}
            for name, meaning in SOURCED_LABELS if name in printed]


def document(reading, when=None, device=None):
    """The merged report for one read: identity, environment and the moment it was taken.

    One document, written as JSON and as text, so a technician can hand over either. Nothing
    here interprets a byte: IBFL and CPFM travel as the hex the tool printed, and the only
    labels are the ones a source states.
    """
    reading = reading or {}
    when = when or datetime.now()
    identity = list(reading.get('identity') or [])
    found = {row['key']: row['value'] for row in identity}
    device = dict(device or reading.get('device') or {})
    found, checks = nonces(reading.get('fields') or {})
    variables = list(reading.get('variables') or [])
    return {
        'schema': 'iboot-report/1',
        'generated': {'local': when.astimezone().strftime('%Y-%m-%dT%H:%M:%S%z'),
                      'utc': when.astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
                      'epoch': int(when.timestamp())},
        'tool': {'name': 'HD Recovery', 'version': c.VERSION},
        'device': {'mode': reading.get('mode') or '',
                   'product': device.get('product') or '',
                   'model': device.get('model') or '',
                   'name': device.get('name') or '',
                   'identity': identity,
                   'nonces': {'ap': found['ap'], 'sep': found['sep']}},
        'environment': {'state': reading.get('state') or '',
                        'reason': reading.get('reason') or '',
                        'command': reading.get('command') or '',
                        'method': reading.get('method') or 'none',
                        'names_source': reading.get('names_source') or '',
                        'drain_ms': int(reading.get('drain_ms') or 0),
                        'count': len(variables),
                        'unread': int(reading.get('unread') or 0),
                        'said': reading.get('said') or '',
                        'variables': variables},
        'summary': summary(variables),
        'labels': {'sourced': labels_for(variables)},
        'checks': checks,
        'source': {'identity': 'irecovery -q',
                   'environment': 'iboot_console -c %s' % (reading.get('command') or 'getenv'),
                   'names': reading.get('names_source') or ''},
    }


def snapshot_key(document):
    """The folder one phone's snapshots live in: its ECID, or 'unknown' when it printed none."""
    rows = {row.get('key'): row.get('value') for row in (document.get('device') or {}).get('identity') or []}
    raw = str(rows.get('ECID') or '').strip().lower()
    raw = raw[2:] if raw.startswith('0x') else raw
    ecid = re.sub(r'[^0-9A-Fa-f]', '', raw)
    return ecid.upper() or 'unknown'


def save_snapshot(folder, document, when=None):
    """Write one snapshot and keep the newest SNAPSHOT_KEEP for this phone."""
    target = Path(folder) / 'iboot' / snapshot_key(document)
    target.mkdir(parents=True, exist_ok=True)
    name = (when or datetime.now()).strftime('%Y%m%d-%H%M%S') + '.json'
    path = target / name
    path.write_text(json.dumps(document, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    kept = sorted(p for p in target.glob('*.json'))
    for old in kept[:-SNAPSHOT_KEEP]:
        try:
            old.unlink()
        except OSError:
            pass
    return str(path)


def previous_snapshot(folder, document, before=''):
    """The newest snapshot older than `before` for this phone: (name, document) or ('', {})."""
    target = Path(folder) / 'iboot' / snapshot_key(document)
    if not target.is_dir():
        return '', {}
    names = sorted(p.name for p in target.glob('*.json'))
    if before:
        names = [name for name in names if name < before]
    for name in reversed(names):
        try:
            return name, json.loads((target / name).read_text(encoding='utf-8'))
        except (OSError, ValueError):
            continue
    return '', {}


def diff(document, earlier, name=''):
    """What changed between two reads: the values, not an opinion about them."""
    before = {str(item.get('name')): str(item.get('value'))
              for item in (earlier.get('environment') or {}).get('variables') or []}
    after = {str(item.get('name')): str(item.get('value'))
             for item in (document.get('environment') or {}).get('variables') or []}
    changed = [{'name': key, 'before': before[key], 'after': after[key]}
               for key in after if key in before and before[key] != after[key]]
    return {'against': {'file': name,
                        'generated': ((earlier.get('generated') or {}).get('local') or '')},
            'changed': changed,
            'added': [key for key in after if key not in before],
            'removed': [key for key in before if key not in after],
            'same': sum(1 for key in after if key in before and before[key] == after[key])}


# ---------------------------------------------------------------------------------------
# The text report: the same document, in the app's language, ordered for a right-to-left page.
#
# The JSON is for a program; this is the page a technician attaches or prints. Every Latin run
# (a variable name, a hex value, a path) is wrapped in isolates, so an Arabic line keeps its own
# direction and its own full stops instead of moving them to the other end of the value.
LATIN = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.:@+=\-/\[\]\' ]*')


def _iso(text):
    """A Latin run kept left-to-right inside a right-to-left line."""
    return '\u2066' + str(text).replace('\u2069', '') + '\u2069'


def _field(label, value, rtl):
    return '%s: %s' % (label, _iso(value) if rtl and value else value)


def text_report(document, language=None):
    """The merged report as plain text, in the app's language and direction."""
    document = document or {}
    language = language or get_language()
    rtl = direction(language) == 'rtl'

    def say(key, **fields):
        return catalog().t(key, language, **fields)

    device = document.get('device') or {}
    environment = document.get('environment') or {}
    checks = document.get('checks') or []
    summary_rows = (document.get('summary') or {}).get('pinned') or []
    variables = environment.get('variables') or []
    generated = document.get('generated') or {}
    local = str(generated.get('local') or '')
    stamp = local[:19].replace('T', ' ')
    offset = local[19:] if len(local) > 19 else ''
    lines = ['HD Recovery · %s' % say('Отчёт о среде iBoot')]
    lines.append(_field(say('Дата и время'), '%s %s' % (stamp, offset), rtl))
    lines.append(_field(say('Режим'), device.get('mode') or '', rtl))
    named = ' · '.join(part for part in (device.get('name'), device.get('model'),
                                         device.get('product')) if part)
    if named:
        lines.append(_field(say('Устройство'), named, rtl))
    if device.get('identity'):
        lines.append('')
        lines.append('== %s ==' % say('Опознание устройства'))
        for row in device['identity']:
            lines.append('%s: %s' % (row.get('key'), _iso(row.get('value')) if rtl else row.get('value')))
    if checks:
        lines.append('')
        lines.append('== %s ==' % say('Проверки'))
        states = {'ok': 'Норма', 'zero': 'Нули', 'missing': 'Не названо телефоном',
                  'malformed': 'Повреждено'}
        for row in checks:
            name = row.get('label') or ''
            detail = row.get('detail') or {}
            words = say(states.get(row.get('state'), 'Не названо телефоном'))
            if detail.get('bytes'):
                words += ' · ' + say('Байт: {n}', n=detail['bytes'])
            lines.append('%s: %s' % (name, words))
    if summary_rows:
        lines.append('')
        lines.append('== %s ==' % say('Сводка'))
        flags = {'warning': 'Внимание', 'note': 'К сведению'}
        for row in summary_rows:
            lines.append('%s · %s' % (say(flags.get(row.get('flag'), 'К сведению')),
                                      _iso("%s = '%s'" % (row.get('name'), row.get('value'))) if rtl
                                      else "%s = '%s'" % (row.get('name'), row.get('value'))))
    lines.append('')
    lines.append('== %s (%s) ==' % (say('Переменные среды'), len(variables)))
    if variables:
        for item in variables:
            text = str(item.get('raw') or "%s = '%s'" % (item.get('name'), item.get('value')))
            lines.append(_iso(text) if rtl else text)
    else:
        said = sentence({'state': environment.get('state'), 'reason': environment.get('reason'),
                         'drain_ms': environment.get('drain_ms')})
        lines.append(catalog().t(said['key'], language, **said['fields']))
        if environment.get('said'):
            lines.append(_iso(environment['said']) if rtl else environment['said'])
    method = method_key(environment)
    if method:
        lines.append('')
        lines.append(catalog().t(method, language, n=environment.get('count') or 0,
                                 source=environment.get('names_source') or ''))
    change = document.get('diff') or {}
    if change:
        lines.append('')
        lines.append('== %s ==' % say('Изменения с прошлого чтения'))
        against = change.get('against') or {}
        lines.append(say('Сверено с: {name} · {when}', name=against.get('file') or '',
                         when=(against.get('generated') or '').replace('T', ' ')))
        for row in change.get('changed') or []:
            lines.append('%s: %s → %s' % (say('Изменилось'), row.get('name'),
                                          '%s → %s' % (row.get('before'), row.get('after'))))
        for name in change.get('added') or []:
            lines.append('%s: %s' % (say('Добавлено'), name))
        for name in change.get('removed') or []:
            lines.append('%s: %s' % (say('Убрано'), name))
        lines.append('%s: %s' % (say('Без изменений'), change.get('same') or 0))
    body = '\n'.join(lines).rstrip() + '\n'
    return ('\ufeff' if rtl else '') + body


def save_text(folder, document, language=None, name=''):
    """Write the text report beside the JSON snapshot and return where it went."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / (name or 'iboot-report.txt')
    path.write_text(text_report(document, language), encoding='utf-8')
    return str(path)


# ---------------------------------------------------------------------------------------
# The write lock. Designed here, switched off: nothing in this build can reach setenv.
#
# It is a lock and not a button: no read, diff, export or mode change calls it, it opens only
# for one variable, and it has to be told twice - once by the identity matching the snapshot it
# is acting on, once by the technician typing the change - before anything is sent. After the
# write it reads the variable back, because a command that returns without an error is not proof
# it took effect.
GATE_VARIABLE = 'auto-boot'
GATE_VALUES = ('true', 'false')
GATE_ENABLED = False


def ecid_of(document):
    """The ECID a document carries, normalised to upper-case hex, or '' when it carries none."""
    rows = {row.get('key'): row.get('value')
            for row in (document.get('device') or {}).get('identity') or []}
    raw = str(rows.get('ECID') or '').strip().lower()
    raw = raw[2:] if raw.startswith('0x') else raw
    return re.sub(r'[^0-9A-Fa-f]', '', raw).upper()


def gate(document, earlier=None, pwnd=''):
    """The lock's own state: whether the phone is the one the snapshot describes.

    `state` is one of match, mismatch, no_snapshot, no_identity, pwned. Only `match` would let
    the confirmation field open; `enabled` says whether this build can write at all, and it is
    False everywhere in this pass.
    """
    current = ecid_of(document or {})
    snapshot = ecid_of(earlier or {})
    if pwnd:
        state = 'pwned'
    elif not current:
        state = 'no_identity'
    elif not snapshot:
        state = 'no_snapshot'
    elif current != snapshot:
        state = 'mismatch'
    else:
        state = 'match'
    return {'variable': GATE_VARIABLE, 'values': list(GATE_VALUES), 'state': state,
            'current': current, 'snapshot': snapshot, 'enabled': GATE_ENABLED,
            'stages': ['ecid', 'confirm', 'write', 'readback']}


def gate_result(reply, proposed):
    """What the read-back says about one write: the phone's own value, not an exit code."""
    lines = [line for line in _lines(reply)]
    said = lines[0] if lines else ''
    value = ''
    for line in lines:
        pair = PAIR.match(line)
        if pair and pair.group(2) == GATE_VARIABLE:
            value = pair.group(3).strip().strip("'")
            break
    if not value and len(lines) == 1:
        value = said
    took = value.strip().lower() == str(proposed).strip().lower()
    return {'value': value, 'said': said, 'took': took}
