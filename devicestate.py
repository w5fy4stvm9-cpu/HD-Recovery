"""What the device itself says about its state: the mode, whether it announces pwned, and the
identifiers it prints. It reports, and where the device printed nothing it says unknown.

The input is the text `irecovery -q` prints, the same text extensions.recovery_fields reads for
the console page. Nothing here is inferred from a USB PID or from the model: the mode is the
word the bootloader printed, and a marker that is not in the output is reported as not announced
rather than as absent, because the two are different answers.
"""
import re

import core

# The word libirecovery prints for a device whose bootrom was opened. It appears in the tool's
# output as a PWND token; the exact surroundings differ between builds, so the token is what is
# looked for and the whole token is reported as it came.
PWND = re.compile(r'PWND:\[([^\]]*)\]')

# A bare hex ECID as the bootloader prints it: no 0x, digits and letters only.
BARE_HEX = re.compile(r'[0-9A-Fa-f]{9,16}')


def ecid_text(value):
    """The ECID in the one form the app shows everywhere: sixteen hex digits, 0x in front.

    The readers do not agree on a form - lockdown answers UniqueChipID in decimal, the bootloader
    prints hex - and the technician compares this number across screens, so the display is
    normalised here and only here. What each reader answered stays in the record beside it: the
    two forms of this number do not always agree bit for bit, and the record keeps both.
    """
    text = str(value or '').strip()
    if not text:
        return ''
    try:
        return '0x%016X' % int(text, 0)
    except ValueError:
        pass
    if BARE_HEX.fullmatch(text):
        return '0x%016X' % int(text, 16)
    return text
FIELDS = ('CPID', 'CPRV', 'BDID', 'ECID', 'CPFM', 'SCEP', 'IBFL', 'SRTG', 'SRNM', 'IMEI',
          'MODE', 'PRODUCT', 'MODEL', 'NAME')

# The mode as a word the technician reads, one catalogue key per mode the reader can name. The
# English names in core.MODE_NAMES are the app's own vocabulary, not a sentence for the window:
# printing them put "Unknown" in an Arabic card.
MODE_KEYS = {
    'booted': 'Обычный',
    'recovery': 'Recovery',
    'dfu': 'DFU',
    'portdfu': 'Port DFU',
    'wtf': 'WTF',
    'restore': 'Restore',
}

LABELS = {
    'mode': 'Режим',
    'mode-raw': 'Слово режима от загрузчика',
    'pwned': 'Объявлен pwned',
    'pwned-yes': 'Да, устройство объявило: {marker}',
    # A value cell carries a state, not a sentence: the sentence belongs under the table, where
    # it can be read once instead of sizing the column it sits in.
    'pwned-no': 'Молчит',
    'pwned-note': 'Устройство об этом не сообщило. Это не значит, что оно не открыто: это значит, что оно молчит.',
    'serial': 'Серийный номер',
    'pid': 'USB PID',
    'cpid': 'CPID',
    'bdid': 'BDID',
    'ecid': 'ECID',
    'product': 'Модель по идентификатору',
    'ecid-check': 'Сверка ECID',
    'unknown': 'неизвестно',
    'mode-unknown': 'Неизвестно: {marker}',
    'absent': 'Телефон не найден',
    'read-failed': 'Не удалось прочитать состояние: {why}',
}


def parse(output):
    """The key: value lines irecovery prints, uppercase keys only."""
    # Not anchored to the line end: Windows prints \r\n, and a `$` before the \n matches
    # nothing in front of the \r, which read a phone in Recovery as a phone that said
    # nothing. See extensions.recovery_fields for the same fault.
    return {key: value.strip() for key, value in
            re.findall(r'(?m)^([A-Z]+):[ \t]*([^\r\n]*)', output or '')}


def read(output, pid=None, error=''):
    """One state from the text irecovery printed."""
    if error:
        return {'ok': False, 'state': 'read-failed',
                'message': LABELS['read-failed'].replace('{why}', error), 'fields': {}}
    fields = parse(output)
    marker = PWND.search(output or '')
    return from_reading(fields.get('MODE', ''), marker.group(1) if marker else '', fields, pid)


def from_reading(mode_word, pwned_marker='', fields=None, pid=None):
    """One state from values the app already read: the mode, the marker, and the fields.

    `mode_word` may be the bootloader's own word or one of core's names, because the app reads
    both: irecovery prints "Recovery", and core.attached_state has already mapped it. The words
    that mean there was no device to read are kept apart from a mode the device printed.
    """
    fields = fields or {}
    word = str(mode_word or '')
    absent = word.strip().lower() in ('', 'absent', 'noengine', 'none')
    mode = 'absent' if absent else core.mode_name(word)
    out = {
        'ok': True,
        'state': 'absent' if mode == 'absent' else 'present',
        'mode': mode,
        'mode_word': '' if absent else word,
        'mode_label': core.MODE_NAMES.get(mode, core.MODE_NAMES['unknown']),
        # True when the device said so, False when it said nothing, None when there was no
        # device to say anything.
        'pwned': (True if pwned_marker else False) if mode != 'absent' else None,
        'pwned_marker': str(pwned_marker or ''),
        'serial': fields.get('SRNM') or fields.get('serial') or '',
        'cpid': fields.get('CPID') or fields.get('cpid') or '',
        'bdid': fields.get('BDID') or fields.get('bdid') or '',
        'ecid': fields.get('ECID') or fields.get('ecid') or '',
        'product': fields.get('PRODUCT') or fields.get('product') or '',
        'board': fields.get('MODEL') or '',
        'pid': str(pid) if pid not in (None, '') else '',
        'fields': {key: fields.get(key, '') for key in FIELDS},
    }
    if not out['pwned_marker']:
        out['pwned_note'] = LABELS['pwned-note']
    return out


def rows(state):
    """The card's rows. A row is either a literal the device printed or a catalogue key with the
    marker to put in it; the page translates, so no Russian sentence is built here."""
    state = state or {}
    unknown = LABELS['unknown']
    if state.get('state') == 'absent':
        return [{'label': LABELS['mode'], 'key': LABELS['absent']}]
    if state.get('state') == 'read-failed':
        return [{'label': LABELS['mode'], 'key': LABELS['read-failed'],
                 'marker': state.get('message', '')}]
    pwned_row = ({'label': LABELS['pwned'], 'key': LABELS['pwned-yes'],
                  'marker': state.get('pwned_marker') or ''}
                 if state.get('pwned') else {'label': LABELS['pwned'], 'key': LABELS['pwned-no']})
    mode = str(state.get('mode') or '')
    raw = str(state.get('mode_word') or '')
    # A mode this reader can name is a catalogue key, so the card says it in the technician's
    # language. One it cannot name keeps the word unknown and carries the bootloader's own word
    # in the same row: an unknown that prints nothing beside it is a dead end.
    mode_row = ({'label': LABELS['mode'], 'key': MODE_KEYS[mode]} if mode in MODE_KEYS else
                {'label': LABELS['mode'], 'key': LABELS['mode-unknown'], 'marker': raw}
                if raw else {'label': LABELS['mode'], 'key': LABELS['unknown']})
    # The same chip read in two modes, side by side. Both values with the read that printed
    # each, because the two have been seen one bit apart on one phone, and a technician holding
    # both numbers can tell a bit the Normal-mode answer clears from a board that was swapped.
    ecid_check = []
    here = str(state.get('ecid') or '').strip()
    booted = str(state.get('booted_ecid') or '').strip()
    if here and booted:
        ecid_check.append({'label': LABELS['ecid-check'],
                           'value': '%s (%s) · %s (%s)' % (ecid_text(booted), state.get('booted_ecid_source') or '',
                                                           ecid_text(here), state.get('ecid_source') or ''),
                           # Both readings in decimal for the tooltip: the card shows the hex
                           # form and the decimal is never lost, because the two readers that
                           # answered them are what a technician compares.
                           'ecid_raw': [booted, here]})
    return [
        mode_row,
        {'label': LABELS['mode-raw'], 'value': state.get('mode_word') or unknown},
        pwned_row,
        {'label': LABELS['serial'], 'value': state.get('serial') or unknown},
        {'label': LABELS['pid'], 'value': state.get('pid') or unknown},
        {'label': LABELS['cpid'], 'value': state.get('cpid') or unknown},
        {'label': LABELS['bdid'], 'value': state.get('bdid') or unknown},
        {'label': LABELS['ecid'], 'value': ecid_text(state.get('ecid')) or unknown,
         'ecid_raw': [state.get('ecid') or '']}] + ecid_check + [
        {'label': LABELS['product'], 'value': state.get('product') or unknown},
    ]
