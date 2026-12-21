"""The bench tests: what a technician checks on the phone, and the answer he gave.

Six things fail a phone that no cable can measure: the panel, the digitizer, the cameras, the
speaker, the taptic engine and Face ID. This module keeps his answers and the score, and it
says on the card which of the two routes this phone takes, because the route is a fact about
the phone and not about the program.

Two rules decide every row, the same two the details and registration cards keep.

  * A row is never hidden. Every one of the six keeps its row whether it was tested or not.
  * A row never carries a status nobody typed. «Прошёл» is the technician's answer, the row
    says he gave it and when, and no row here can claim the program checked anything. What
    the program can do is boot the phone into Diags, and that is a route, not a result.

The two routes, and neither of them is universal:

  * A5 to A13 - Diags boots on the phone itself and runs the display, touch, camera, audio
    and vibration tests there, and the phone reports pass or fail. It does not test Face ID.
  * A14 and newer - Apple ships Diagnostics for Repair in iOS. The phone runs it with no
    cable and nothing installed: power off, hold both volume buttons, plug into power. It
    covers display, multi-touch, camera, the Face ID sensor, audio and buttons, and it has no
    vibration test. Its Face ID test is the sensor, not the unlock.

Nothing here leaves the machine and nothing here is a customer report: the answers live in one
file on this computer, keyed by serial number, and the card prints the path.
"""

import json
import os
from datetime import datetime, timezone
from pathlib import Path

# Where the answers a technician typed are kept. One file, on this machine, by serial number.
FILENAME = 'bench-tests.json'

# The six tests, in the order he walks them on the bench. A closed set: the page draws these
# six rows and nothing else, so a record written by an older build cannot add a seventh.
ITEMS = (
    ('display', 'Экран'),
    ('touch', 'Касание'),
    ('camera', 'Камера'),
    ('speaker', 'Динамик'),
    ('vibration', 'Вибрация'),
    ('faceid', 'Face ID'),
)

# The three answers a technician can give. A row with none of them is «не проверялся», which
# is a state and not an answer: the score counts it apart and never as a pass.
STATUSES = ('pass', 'fail', 'skip')

STATUS_LABELS = {
    'pass': 'Прошёл',
    'fail': 'Не прошёл',
    'skip': 'Пропущено мастером',
}

# The two routes, named by the exploit or the suite they need, and the chip each one reaches.
PATHS = {
    'diags': {
        'label': 'Diags на телефоне (A5-A13)',
        # Every step is an instruction. What the suite leaves out is not an instruction: it
        # sits under the list, or on the row it belongs to, and never inside the numbered
        # steps where it reads as one more thing to do.
        # The folder is the one the technician picks on the Purple page, and purple.scan walks
        # it with rglob, so a subfolder counts too. The name carries the board token, which is
        # what lets one folder hold images for several boards.
        'steps': (
            'Откройте страницу Purple и укажите папку с образом: приложение ищет в ней и в её подпапках файл diag.<плата>.img4 (например, diag.D20.img4).',
            'Переведите телефон в DFU.',
            'Запустите тесты на экране телефона: он сам проверяет экран, касание, камеру, звук и вибрацию и показывает итог.',
        ),
        'note': '',
    },
    'apple': {
        'label': 'Диагностика Apple на телефоне (A14 и новее)',
        'steps': (
            'Выключите телефон.',
            'Зажмите обе кнопки громкости и подключите телефон к питанию.',
            'Пройдите тесты на экране телефона: диагностика проверит экран, касание, камеру, датчик Face ID, звук и кнопки.',
        ),
        'note': 'Диагностика Apple не проверяет вибрацию. Мастер проверяет её сам.',
    },
    'unknown': {
        'label': 'Маршрут не выбран: поколение чипа не прочитано',
        'steps': (
            'Подключите телефон и прочитайте сведения: чип решает, какой из двух маршрутов доступен.',
        ),
        'note': 'A5-A13: Diags со страницы Purple. A14 и новее: диагностика Apple на самом телефоне.',
    },
}

# What a row's own suite leaves to the technician, said on the row itself. A row that no
# suite reaches is still a row: it is marked as the technician's own test rather than dropped.
NOT_COVERED = {
    ('diags', 'faceid'): 'Diags не проверяет Face ID вовсе. Мастер сам проверяет датчик и разблокировку.',
    ('apple', 'faceid'): 'Диагностика Apple проверяет только датчик Face ID. Мастер сам пробует разблокировать телефон лицом.',
}

REASONS = {
    'no_serial': 'Серийный номер не прочитан: запись вести не по чему.',
    'no_chip': 'Поколение чипа не прочитано: маршрут не выбран, оба пути описаны ниже.',
    'bad_item': 'Такого теста нет в списке.',
    'bad_status': 'Такого ответа нет: прошёл, не прошёл или пропущено.',
}

# The generation at which Apple's own suite starts. A13 and older need an exploit to reach
# Diags; A14 and newer cannot run it at all and have Apple's suite instead.
APPLE_FROM = 14


def _now(now=None):
    return now or datetime.now(timezone.utc).astimezone()


def _read(path):
    try:
        data = json.loads(Path(path).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _write(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + '\n',
                   encoding='utf-8')
    os.replace(tmp, path)


def generation(chip):
    """The number in an SoC name, or None. «A14 Bionic» is 14, «A9» is 9, a CPID is None.

    None is an answer: the card then says the route was not chosen and describes both, rather
    than guessing from the model name.
    """
    text = str(chip or '').strip().upper()
    if not text.startswith('A'):
        return None
    digits = ''
    for char in text[1:]:
        if not char.isdigit():
            break
        digits += char
    return int(digits) if digits else None


def route(chip):
    """Which route this phone takes, as a key of PATHS."""
    number = generation(chip)
    if number is None:
        return 'unknown'
    return 'apple' if number >= APPLE_FROM else 'diags'


def record(path, serial, item, status, now=None):
    """Keep the answer the technician gave. Returns an error key, or '' when it was stored."""
    if item not in dict(ITEMS):
        return 'bad_item'
    if status not in STATUSES:
        return 'bad_status'
    if not serial:
        return 'no_serial'
    data = _read(path)
    entry = data.get(serial)
    if not isinstance(entry, dict):
        entry = {}
    entry[item] = {'status': status, 'at': _now(now).isoformat(timespec='seconds')}
    data[serial] = entry
    _write(path, data)
    return ''


def forget(path, serial):
    """Drop this phone's answers. A record that is wrong is cleared, never edited in place."""
    if not serial:
        return 'no_serial'
    data = _read(path)
    if serial in data:
        data.pop(serial)
        _write(path, data)
    return ''


def card(fields=None, path=None, action=None, now=None):
    """The card as it stands, after an action the technician pressed.

    `action` is 'set:<item>:<status>' or 'reset'. Anything else leaves the record alone: the
    card is a view of the file, and a typo in a button must not write an answer.
    """
    fields = dict(fields or {})
    serial = str(fields.get('serial') or '').strip()
    chip = str(fields.get('chip') or '').strip()
    path = Path(path) if path else Path(FILENAME)
    error = ''
    if action:
        parts = str(action).split(':')
        if parts[0] == 'set' and len(parts) == 3:
            error = record(path, serial, parts[1], parts[2], now=now)
        elif parts[0] == 'reset':
            error = forget(path, serial)
    stored = _read(path).get(serial) if serial else None
    if not isinstance(stored, dict):
        stored = {}

    rows = []
    counts = {'passed': 0, 'failed': 0, 'skipped': 0, 'unchecked': 0}
    route_key = route(chip)
    for key, label in ITEMS:
        answer = stored.get(key) if isinstance(stored.get(key), dict) else {}
        status = answer.get('status')
        if status not in STATUSES:
            status = ''
        if status == 'pass':
            counts['passed'] += 1
        elif status == 'fail':
            counts['failed'] += 1
        elif status == 'skip':
            counts['skipped'] += 1
        else:
            counts['unchecked'] += 1
        rows.append({
            'key': key,
            'label': label,
            'status': status,
            'at': str(answer.get('at') or ''),
            # A row the route does not reach says so on the row, and is still the
            # technician's to answer.
            'note': NOT_COVERED.get((route_key, key), ''),
            'enabled': bool(serial),
        })

    answered = counts['passed'] + counts['failed']
    score = dict(counts)
    score['answered'] = answered
    # The score travels as a template and the counts beside it, not as a finished sentence:
    # a sentence built here would be Russian in every language, which is how the first version
    # of this card shipped.
    score['line'] = 'Пройдено {passed} из {answered}'
    # Only the counts that exist on this phone, one template each. A zero is not a fact about
    # the phone, and «пропущено 0» beside «не проверено 5» reads as two states where there is
    # one.
    score['extras'] = []
    if counts['skipped']:
        score['extras'].append('Пропущено {skipped}')
    if counts['unchecked']:
        score['extras'].append('Осталось {unchecked}')

    state = ''
    if not serial:
        state = REASONS['no_serial']
    elif error:
        state = REASONS.get(error, '')
    elif route_key == 'unknown':
        state = REASONS['no_chip']

    return {
        'serial': serial,
        'chip': chip,
        'path': {'key': route_key,
                 'label': PATHS[route_key]['label'],
                 'steps': list(PATHS[route_key]['steps']),
                 'note': PATHS[route_key]['note']},
        'rows': rows,
        'score': score,
        'store': str(path),
        'state': state,
        'customer_report': False,
    }
