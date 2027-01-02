"""Before a restore: the file's own identity against the phone's, and Apple's answer for the pair.

Five rules, and the panel is laid out so that breaking any of them is visible on the screen:

  * the comparison is the two values side by side, and a row says only whether they differ. No
    verdict, no sentence about what flashing the file would do: the technician reads the values;
  * the signing answer is Apple's own reply to a live request for this ECID and this nonce, or
    the panel says the check did not run and names why. It is never inferred from a version
    list, a cached table or a date, because a build stops being signed without anything on this
    machine changing;
  * a phone whose identity could not be read still gets the file's side, and the sentence says
    which half is missing - the file's identity is worth reading even when there is no phone;
  * a field the BuildManifest does not carry is shown as absent. It is never filled from the
    model, from another identity in the same file, or from what that board usually reports;
  * nothing here writes to the phone, opens a USB session of its own or starts a restore. It
    reads a file from the disk and asks Apple one question over HTTPS.

The identity this module compares is the one the rest of the app already builds a ticket from
and restores with: `tss.identity` - DeviceClass matching the phone's board, RestoreBehavior
Update, Variant Customer Upgrade Install (IPSW). A panel that compared one identity while the
restore used another would be worse than no panel, so the choice is not repeated here.
"""
import os
import re
import zipfile
import plistlib
from datetime import datetime, timezone

import core as c
import i18n
import ibootenv
import tss

# The paired rows, in the order the panel shows them: the row's name, the field the file prints
# and the field the phone prints. Only these three are a comparison; the model, the build and
# the ECID follow as rows of their own because one side of each carries nothing.
PAIRS = (('chip', 'ApChipID', 'CPID'),
         ('board', 'ApBoardID', 'BDID'),
         ('board_name', 'DeviceClass', 'MODEL'))
# The rows compared as numbers rather than as text, so 0x4 and 0x04 are the same board. The
# width is the field's own, and it is the width both sides print: a board id is one byte, a chip
# id two. A BuildManifest stores these two as integers while irecovery prints them as hex text,
# so an integer id is printed in that same hex form here - on both sides, never on one - and
# nothing else about a value is touched. Two spellings of one number side by side would read as
# a difference that is not there.
NUMERIC = ('chip', 'board')
ID_WIDTH = {'chip': 4, 'board': 2}
# The field names the identity query would print a build under, if a build of irecovery ever
# prints one. Nothing is assumed about which of them a phone answers.
PHONE_BUILD = ('BUILD', 'VERS')

# The reasons a read stops before the comparison, as catalogue keys. A named reason is what
# keeps "the phone is in Normal mode" apart from "the phone did not answer".
REASONS = {
    'normal_mode': 'Телефон в обычном режиме: опознание читают в Recovery.',
    'dfu_mode': 'В DFU телефон отвечает на запросы DFU, а не на команды iBoot: опознание читают в Recovery.',
    'not_connected': 'Телефон не подключён: опознание читают в Recovery.',
    'no_engine': 'Движок не подготовлен: инструмента irecovery нет.',
    'other_mode': 'Другой режим: опознание читают в Recovery.',
    'no_fields': 'Телефон не назвал ни одного поля опознания.',
    'no_board': 'Телефон не назвал имя платы: сравнивать его не с чем.',
}

# The signing block's sentences. One per state, because "the check did not run" has five
# different causes and a technician acts differently on each of them.
SIGNING = {
    'signed': 'Apple подписывает эту сборку для этого телефона: статус {status}, билет {bytes} байт.',
    'unsigned': 'Apple не подписывает эту сборку для этого телефона: статус {status}.',
    'no_phone': 'Проверка подписи не выполнена: опознание телефона не прочитано.',
    'no_identity': 'Проверка подписи не выполнена: в файле нет идентичности Update для этой платы.',
    'no_ecid': 'Проверка подписи не выполнена: телефон не назвал ECID.',
    'error': 'Проверка подписи не выполнена: запрос к Apple не ушёл или Apple отказала до выдачи билета.',
    'fuse': 'Проверка подписи не выполнена: телефон сообщает CPFM {cpfm}, бит production не установлен, '
            'запрос к Apple не отправлен.',
}

# The nonce line. The value travels as the phone printed it; the source is a word, not a
# sentence, so nothing here has to be translated twice.
NONCE_PHONE = 'Нонс запроса — значение, которое напечатал телефон: {value}'
NONCE_RANDOM = 'Нонс запроса — случайные 32 байта: телефон не назвал пригодного значения ({state}).'


def reason_for(mode):
    """The reason name for a mode the phone is in, as `ibootenv` names them."""
    return {'booted': 'normal_mode', 'dfu': 'dfu_mode', 'portdfu': 'dfu_mode',
            'noengine': 'no_engine', 'absent': 'not_connected',
            'wtf': 'other_mode', 'restore': 'other_mode'}.get(mode or '', 'other_mode')


def _value(source, key):
    """The text a side carries for one field, or None when it does not carry it at all.

    Presence is the key, not the value: ApBoardID 0 is a board id like any other, and a field
    that is there with an empty value is not the same thing as a field that is not there.
    """
    if not isinstance(source, dict) or key not in source:
        return None
    value = source[key]
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (list, tuple)):
        text = ', '.join(str(item) for item in value if str(item).strip())
        return text or None
    if isinstance(value, int):
        return value
    text = str(value).strip()
    return text or None


def _number(value):
    """A field as an integer, or None when it is not a number in either of the two spellings."""
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    text = str(value or '').strip().lower()
    if not text:
        return None
    try:
        return int(text[2:], 16) if text.startswith('0x') else int(text, 16)
    except ValueError:
        return None


def _shown(key, value):
    """The value as the panel prints it: unchanged, except that an id is printed in hex."""
    if value is None:
        return None
    if key in NUMERIC:
        number = _number(value)
        if number is not None:
            return '0x%0*X' % (ID_WIDTH[key], number)
    return str(value)


def _same(file_value, phone_value, numeric):
    """Whether two values agree. Numbers are compared as numbers, everything else as text."""
    if numeric:
        left, right = _number(file_value), _number(phone_value)
        if left is not None and right is not None:
            return left == right
    return str(file_value).strip().lower() == str(phone_value).strip().lower()


def _row(key, file_value, phone_value, numeric=False, note=''):
    """One comparison. A side without a value is absent, and an absent side is never a match."""
    differs = None
    if file_value is not None and phone_value is not None:
        differs = not _same(file_value, phone_value, numeric)
    return {'key': key, 'file': _shown(key, file_value) or '', 'file_absent': file_value is None,
            'phone': _shown(key, phone_value) or '', 'phone_absent': phone_value is None,
            'differs': differs, 'note': note}


def rows(manifest, identity, fields):
    """Every row the panel compares, from the file's identity and the phone's own fields."""
    info = (identity or {}).get('Info') or {}
    fields = fields or {}
    out = []
    for key, file_key, phone_key in PAIRS:
        file_value = _value(identity, file_key)
        if file_value is None:
            # DeviceClass lives inside the identity's Info, the two ids beside it.
            file_value = _value(info, file_key)
        out.append(_row(key, file_value, _value(fields, phone_key), key in NUMERIC))
    products = [str(item) for item in (manifest.get('SupportedProductTypes') or [])]
    out.append(_row('model', ', '.join(products) or None, _value(fields, 'PRODUCT')))
    build = ' · '.join(part for part in (str(manifest.get('ProductVersion') or ''),
                                        str(manifest.get('ProductBuildVersion') or '')) if part)
    phone_build = next((_value(fields, name) for name in PHONE_BUILD if _value(fields, name)), None)
    out.append(_row('build', build or None, phone_build,
                    note='' if phone_build else 'irecovery -q не напечатал номер сборки этого телефона.'))
    out.append(_row('ecid', None, _value(fields, 'ECID'),
                    note='В BuildManifest нет ECID: манифест описывает сборку, а не телефон.'))
    return out


def identities(manifest):
    """Every identity the file carries, as the file prints it.

    This is the file's side when there is no phone to choose with, and the answer to "which
    boards does this file describe" when the phone's board is not among them. Nothing is
    filtered or preferred here: the list is what BuildIdentities holds.
    """
    out = []
    for item in (manifest or {}).get('BuildIdentities') or []:
        info = (item or {}).get('Info') or {}
        out.append({'device_class': str(info.get('DeviceClass') or ''),
                    'chip': _shown('chip', _value(item, 'ApChipID')) or '',
                    'board': _shown('board', _value(item, 'ApBoardID')) or '',
                    'variant': str(info.get('Variant') or ''),
                    'behavior': str(info.get('RestoreBehavior') or '')})
    return out


def manifest_facts(manifest):
    """What the file says about itself, before any identity is chosen from it."""
    return {'version': str(manifest.get('ProductVersion') or ''),
            'build': str(manifest.get('ProductBuildVersion') or ''),
            'products': [str(item) for item in (manifest.get('SupportedProductTypes') or [])]}


def _nonce(fields, name, size):
    """(the bytes to send, the record the panel prints) for one nonce.

    The phone's own value is used when it is whole and not all zeros - the same test the
    environment panel makes, because a nonce of zeros is not a nonce. Otherwise random bytes are
    sent, and the panel says so: an answer from Apple about a random nonce is still an answer
    about this build and this ECID, and pretending the nonce came from the phone would not be.
    """
    record = ibootenv.nonce(fields, name)
    if record['state'] == 'ok' and record['bytes'] == size:
        return bytes.fromhex(record['value']), {'value': record['value'], 'source': 'phone',
                                                'state': record['state'],
                                                'line': {'key': NONCE_PHONE,
                                                         'fields': {'value': record['value']}}}
    return os.urandom(size), {'value': '', 'source': 'random', 'state': record['state'],
                              'line': {'key': NONCE_RANDOM,
                                       'fields': {'state': record['state']}}}


def check_signing(manifest, fields, ask, timeout):
    """Ask Apple about this build for this phone, or say why the question was not asked.

    Four outcomes, and each one has its own sentence: Apple signed it, Apple refused it, the
    chip's production bit is not set so nothing was sent, or the request came back without an
    answer. Apple's own words travel in `message`. A raw exception fragment travels in `detail`,
    on its own line - never inside a translated sentence, where an English fragment would sit
    in the middle of an Arabic one.
    """
    apnonce, ap_record = _nonce(fields, 'NONC', 32)
    sepnonce, _sep = _nonce(fields, 'SNON', 20)
    board = str(fields.get('MODEL') or '')
    device = c.Device(int(str(fields['ECID']), 16), str(fields.get('PRODUCT') or ''), board,
                      str(fields.get('NAME') or 'iPhone'),
                      c.cpfm_value(fields.get('CPFM', '')), c.srtg_value(fields.get('SRTG', '')))
    blank = {'state': 'not_run', 'why': '', 'status': None, 'message': '', 'detail': '',
             'ticket_bytes': 0, 'checked_at': '', 'nonce': ap_record, 'signed': False}
    if tss.fuse_kind(device.cpfm) == 'development':
        # The same rule `tss.check` applies before it builds a request, asked here so the panel
        # can say it in its own sentence, with the byte that produced it.
        return {**blank, 'why': 'fuse',
                'sentence': {'key': SIGNING['fuse'], 'fields': {'cpfm': '0x%02x' % device.cpfm}}}
    try:
        result = ask(manifest, device, timeout=timeout, apnonce=apnonce, sepnonce=sepnonce)
    except (ValueError, OSError, KeyError) as error:
        text = str(error)[:400]
        # A message the catalogue knows carries its detail in a field: that fragment is what
        # goes on the detail line. Anything else is shown whole, on that same line.
        key, carried = i18n.key_for(text)
        fragment = str((carried or {}).get('error') or '') if key else ''
        return {**blank, 'why': 'error', 'detail': fragment or text,
                'sentence': {'key': SIGNING['error'], 'fields': {}}}
    state = 'signed' if result.signed else 'unsigned'
    return {'state': state, 'why': '', 'status': result.status, 'message': result.message or '',
            'detail': '', 'ticket_bytes': int(result.ticket_bytes or 0),
            'checked_at': result.checked_at or '', 'nonce': ap_record,
            'signed': bool(result.signed), 'fuse': result.fuse,
            'version': result.version, 'build': result.build,
            'sentence': {'key': SIGNING[state],
                         'fields': {'status': result.status,
                                    'bytes': int(result.ticket_bytes or 0)}}}


def read(ipsw='', fields=None, mode='recovery', ask=None, timeout=20, when=None):
    """Read the chosen file, read the phone's identity, compare, and ask Apple about the pair."""
    ask = tss.check if ask is None else ask
    fields = dict(fields or {})
    moment = when or datetime.now(timezone.utc)
    reading = {'state': '', 'reason': '', 'mode': mode or '', 'ipsw': str(ipsw or ''),
               'manifest': {}, 'identity_state': '', 'rows': [], 'said': '',
               'signing': {'state': 'not_run', 'why': '', 'sentence': {'key': SIGNING['no_phone'],
                                                                      'fields': {}}},
               'checked_at': moment.isoformat(timespec='seconds')}
    if not str(ipsw or '').strip():
        return {**reading, 'state': 'no_manifest', 'reason': 'no_ipsw'}
    try:
        manifest = c.read_manifest(ipsw)
    except (ValueError, OSError, KeyError, zipfile.BadZipFile, plistlib.InvalidFileException) as error:
        return {**reading, 'state': 'no_manifest', 'reason': 'unreadable',
                'said': str(error)[:400]}
    reading = {**reading, 'manifest': manifest_facts(manifest)}

    # The phone's side. A mode other than Recovery means nothing was read, and the reason says
    # which mode it was rather than calling it a failure.
    phone_reason = ''
    if (mode or '') != 'recovery':
        phone_reason = reason_for(mode)
    elif not fields:
        phone_reason = 'no_fields'

    # The file's identity: the one the app would restore with, or the reason there is none. The
    # board is what chooses it, so a phone that named no board leaves the file's side alone.
    identity = {}
    board = str(fields.get('MODEL') or '').strip()
    if phone_reason:
        identity_state = 'no_phone'
    elif not board:
        identity_state = 'no_board'
    else:
        try:
            identity = tss.identity(manifest, board)
            identity_state = 'chosen'
        except ValueError:
            identity_state = 'absent'
    reading = {**reading, 'identity_state': identity_state,
               'identities': identities(manifest)}

    if identity_state in ('no_phone', 'no_board'):
        # No phone identity, so no comparison: the panel shows the file's own facts and the
        # identities it carries, and the reason line names the half that is missing.
        reason = phone_reason or 'no_board'
        return {**reading, 'state': 'no_phone', 'reason': reason, 'rows': [],
                'signing': {'state': 'not_run', 'why': 'no_phone',
                            'sentence': {'key': SIGNING['no_phone'], 'fields': {}}}}
    reading = {**reading, 'rows': rows(manifest, identity, fields)}
    # The signing question needs a phone id and the file's identity; without either it is not
    # asked, and the block names the missing half instead of leaving an empty answer.
    if identity_state != 'chosen':
        why = 'no_identity'
        return {**reading, 'state': 'ok',
                'signing': {'state': 'not_run', 'why': why,
                            'sentence': {'key': SIGNING[why], 'fields': {}}}}
    if not re.fullmatch(r'0x[0-9a-fA-F]+', str(fields.get('ECID') or '').strip()):
        why = 'no_ecid'
        return {**reading, 'state': 'ok',
                'signing': {'state': 'not_run', 'why': why,
                            'sentence': {'key': SIGNING[why], 'fields': {}}}}
    signing = check_signing(manifest, fields, ask, timeout)
    return {**reading, 'state': 'ok', 'signing': signing}


def sentence(reading):
    """The panel's top line: what this reading is, as a catalogue key and its values."""
    reading = reading or {}
    if reading.get('state') == 'ok':
        compared = [row for row in reading.get('rows') or [] if row.get('differs') is not None]
        differ = sum(1 for row in compared if row.get('differs'))
        # A count of zero in a slot reads like a form, and this is the state he sees whenever
        # nothing is wrong: it gets the sentence a person would say instead.
        if not differ:
            return {'key': 'Файл и телефон прочитаны: строк для сравнения {n}, различий нет.',
                    'fields': {'n': len(compared)}}
        return {'key': 'Файл и телефон прочитаны: строк для сравнения {n}, из них различных {d}.',
                'fields': {'n': len(compared), 'd': differ}}
    if reading.get('state') == 'no_phone':
        return {'key': 'Телефон не опознан: сравнение показывает только сторону файла.',
                'fields': {}}
    if reading.get('reason') == 'unreadable':
        return {'key': 'Файл IPSW не прочитан: сравнивать нечего.', 'fields': {}}
    return {'key': 'Файл IPSW не выбран: сравнивать нечего.', 'fields': {}}


def reason_sentence(reading):
    """The second line, when a named reason stopped the read. Never a second copy of the first."""
    reading = reading or {}
    key = REASONS.get(reading.get('reason') or '')
    return {'key': key, 'fields': {}} if key else {}


def panel(reading):
    """The panel's model: the file's facts, the rows, and Apple's answer or the reason for none."""
    reading = reading or {}
    signing = dict(reading.get('signing') or {})
    rows = [dict(row) for row in reading.get('rows') or []]
    compared = [row for row in rows if row.get('differs') is not None]
    return {'state': reading.get('state') or '',
            'reason': reading.get('reason') or '',
            'sentence': sentence(reading),
            'reason_sentence': reason_sentence(reading),
            'said': reading.get('said') or '',
            'ipsw': reading.get('ipsw') or '',
            'manifest': dict(reading.get('manifest') or {}),
            'identity_state': reading.get('identity_state') or '',
            'identities': [dict(item) for item in reading.get('identities') or []],
            'rows': rows,
            'counts': {'rows': len(compared),
                       'differ': sum(1 for row in compared if row.get('differs'))},
            'signing': signing,
            'checked_at': reading.get('checked_at') or ''}
