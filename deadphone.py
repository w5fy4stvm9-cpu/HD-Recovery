"""A phone that will not boot: what it is now, and what each route can and cannot read.

This is the panel that sits in front of a customer's dead phone, so it is built around two
rules that matter more than the layout:

- The mode is what the device says, read with irecovery -q, never inferred from what the app
  tried last. When the read fails, that is its own state, not a guess at the mode.
- It says what it cannot know. A phone with a code on it keeps its data encrypted, and this
  route does not give the code, so the panic store is out of reach there. The panel says that
  before anyone presses anything, instead of offering a button that fails later.

What it reads today is the mode and the phone's own identity. The routes below say, per chip,
whether checkm8 applies; they do not pretend the rest of that work is done. The fuse readings
from a dead phone are not built, and the row that names them says so in those words.
"""
import core as c
import devicetable
import extensions

# Chips our own table names and checkm8 covers: A9 (both dies), A10, A11. checkm8 also covers
# A5 through A8, but chip_names.json has no name for those CPIDs, and a number we cannot name
# gets no route verdict rather than a guessed one.
CHECKM8 = ('0x8000', '0x8003', '0x8010', '0x8015')

# The modes irecovery's tool can report, in the app's own vocabulary (core.MODE_NAMES).
BOOTLOADER = ('dfu', 'portdfu', 'wtf', 'recovery')

LABELS = {
    'head': 'Телефон, который не включается',
    'mode': 'Режим',
    'chip': 'Чип',
    'cpid': 'CPID',
    'ecid': 'ECID',
    'model': 'Модель',
    'pwnd': 'PWND',
    'read': 'Что прочитано с телефона',
    'routes': 'Какие пути есть у этого чипа',
    'limits': 'Что этим путём не прочитать',
    'checkm8': 'checkm8 (уязвимость bootrom)',
    'passcode': 'Код-пароль и отчёты паники',
    'fuses': 'Предохранители с мёртвого телефона',
}

SENTENCES = {
    'yes': 'Применим: у этого чипа есть уязвимость checkm8, и телефон можно перевести в pwned DFU.',
    'no': 'Не применим: начиная с A12 Apple закрыла эту уязвимость в bootrom, и другого такого пути у нас нет.',
    'unknown': 'Не знаем: этого CPID нет в нашей таблице имён, поэтому мы не говорим ни да, ни нет.',
    'passcode': 'Если на телефоне стоит код-пароль, его данные зашифрованы, а этот путь кода-пароля не даёт. Отсюда не видно, стоит ли он, поэтому говорим заранее: отчёты паники с телефона под код-паролем этим путём не читаются.',
    'fuses': 'Чтение предохранителей с мёртвого телефона мы ещё не сделали. Это следующий шаг, и в этой сборке его нет.',
    'booted': 'Телефон не в загрузчике: он загрузился. Читать его надо как обычный телефон, а не как мёртвый.',
    'absent': 'На USB нет телефона в режиме загрузчика: ни DFU, ни Recovery не ответили.',
    'failed': 'Прочитать телефон не удалось: {message}',
}


def _chip(cpid):
    """(name or '', cpid as printed) for the CPID line, with the name only from our table."""
    entry = devicetable.chip_name(cpid)
    return (entry['name'] if entry else ''), (cpid or '')


def routes(cpid):
    """What applies to this chip, as rows with a state: yes, no, or unknown."""
    name, printed = _chip(cpid)
    key = devicetable._key(printed)
    if key in CHECKM8:
        return [{'label': LABELS['checkm8'], 'state': 'yes', 'value': SENTENCES['yes']}]
    if name:
        return [{'label': LABELS['checkm8'], 'state': 'no', 'value': SENTENCES['no']}]
    return [{'label': LABELS['checkm8'], 'state': 'unknown', 'value': SENTENCES['unknown']}]


def limits():
    """The readings this route cannot give, said before anything is pressed."""
    return [{'label': LABELS['passcode'], 'state': 'no', 'value': SENTENCES['passcode']},
            {'label': LABELS['fuses'], 'state': 'no', 'value': SENTENCES['fuses']}]


def read(root):
    """The phone as it is now. One read of the device, then what it means per chip."""
    details = extensions.recovery_details(root)
    fields = details.get('fields') or {}
    if not fields:
        mode, _pwnd = c.attached_state(root)
        state = {'booted': 'booted', 'absent': 'absent', 'noengine': 'failed'}.get(mode, 'failed')
        message = details.get('message') or ''
        return {'state': state, 'mode': mode, 'mode_name': c.MODE_NAMES.get(mode, ''),
                'rows': [], 'routes': [], 'limits': limits(),
                'sentence': (SENTENCES['booted'] if state == 'booted' else
                             SENTENCES['absent'] if state == 'absent' else
                             SENTENCES['failed'].replace('{message}', message))}
    mode = c.mode_name(fields.get('MODE', ''))
    cpid = fields.get('CPID', '')
    name, printed = _chip(cpid)
    rows = [{'label': LABELS['mode'], 'value': c.MODE_NAMES.get(mode, '') or fields.get('MODE', '')}]
    # The chip is the name our table gives this CPID, and the number when it gives none.
    rows.append({'label': LABELS['chip'], 'value': name or printed})
    rows.append({'label': LABELS['cpid'], 'value': printed})
    if fields.get('ECID'):
        rows.append({'label': LABELS['ecid'], 'value': fields['ECID']})
    model = ' · '.join(x for x in (fields.get('PRODUCT', ''), fields.get('MODEL', '')) if x)
    if model:
        rows.append({'label': LABELS['model'], 'value': model})
    # irecovery prints the tag without brackets ("PWND: checkm8"); a phone whose serial string
    # is read another way can carry them, so they are stripped rather than shown as data.
    pwnd = (fields.get('PWND', '') or '').strip().strip('[]')
    rows.append({'label': LABELS['pwnd'], 'value': pwnd or '—'})
    return {'state': 'read' if mode in BOOTLOADER else 'booted',
            'mode': mode, 'mode_name': c.MODE_NAMES.get(mode, ''),
            'rows': rows, 'routes': routes(cpid), 'limits': limits(),
            'sentence': '' if mode in BOOTLOADER else SENTENCES['booted']}
