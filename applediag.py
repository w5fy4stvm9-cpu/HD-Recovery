"""Apple's own diagnostics session on the phone on the cable: the route, the steps, and what the technician saw.

Apple ships two diagnostics, and which one a phone has is a fact about the phone, not a choice
this program makes.

  * iPhone 12 and iPhone 13 reach diagnostics mode from the button sequence and are then driven
    from Apple's own web console on a second machine: the serial number typed into
    getsupport.apple.com/self-service-diagnostics, and the suites run from the browser. The
    phone needs Wi-Fi, the console needs internet, and no passcode and no Apple ID are involved.
  * iPhone 14 and later run the same suites on their own screen from Recovery Assistant
    (support.apple.com/101944): power off, hold the side button while it starts, tap Diagnostics
    Mode, connect to Wi-Fi.

Both routes belong to Apple. The tests run on the phone and, on the console route, the session
itself is Apple's: this program cannot start a test, cannot read Apple's result, and does not
write anything to the phone. What it does is choose the route, show the steps, put the serial
number where it can be pasted, open Apple's page, and keep what the technician saw there.

The rule every row keeps is the rule the rest of this program keeps. A test nobody recorded says
it was not run. A result is the technician's word about what Apple showed, stamped with the time
he gave it, and no row here can claim this program checked anything. The answers stay in one file
on this computer, keyed by serial number: this is the technician's screen, and nothing here is a
document for a customer.
"""

import json
import os
import shutil
from datetime import datetime, timezone
from pathlib import Path

# Apple's own page for the console route. Read on 22 December 2026: HTTP 200, the Get Support
# application, build 26.5.20, whose session length is 2400 seconds. It is a page on Apple's site
# and nothing here can make it run a test by itself.
CONSOLE_URL = 'https://getsupport.apple.com/self-service-diagnostics'

# Apple's page for the on-device route, printed on the card so the steps can be checked at source.
ONDEVICE_PAGE = 'https://support.apple.com/101944'

FILENAME = 'apple-diagnostics.json'

# The suites Apple's page lists, in the order Apple's page lists them: the resource inspector
# first because Apple's guide says to run it first, then the component tests.
# `judged` is who answers: the phone reports the inspector and the Face ID sensor, and the other
# four are the technician's eyes and ears. That difference is printed on every row, and the
# Arabic name is what the customer's report prints.
TESTS = (
    ('mri', 'Mobile Resource Inspector', 'فحص المكونات', 'device'),
    ('display', 'Пиксели экрана', 'بكسلات الشاشة', 'human'),
    ('touch', 'Мультитач', 'اللمس المتعدد', 'human'),
    ('camera', 'Качество камеры', 'جودة الكاميرا', 'human'),
    ('faceid', 'Face ID', 'Face ID', 'device'),
    ('audio', 'Звук в динамиках', 'صوت السماعات', 'human'),
)

# Two answers a technician can give, and a third state for a row he did not answer. An empty
# status is «не запускался» and is counted apart: it is a state, never a pass.
STATUSES = ('pass', 'issue')
STATUS_LABELS = {
    'pass': 'Прошёл',
    'issue': 'Найдена проблема',
    '': 'Не запускался',
}
STATUS_WORDS = {'pass': 'نجح', 'issue': 'فيه مشكلة', '': 'مش متشغلش'}

JUDGED = {
    'device': 'Запускает мастер, проверяет телефон.',
    'human': 'Оценивает мастер: программа не видит, что он видел.',
}
JUDGED_AR = {'device': 'التليفون بيرد', 'human': 'الفني بيحكم'}

# The one thing that stops a session before it starts, on both routes.
INTERNET = 'Без интернета сеанс не начнётся: телефон подключается к Wi-Fi, а тесты ведёт Apple.'
# What the card lists under «Что нужно», beside the internet line: the model and system Apple
# supports, the phone that has to start, and, on the console route only, the browser.
SUPPORTED = 'Диагностика Apple есть на iPhone 12 и новее с iOS 17 и новее.'
STARTS = 'Телефон должен включаться: диагностика загружается на самом телефоне.'
BROWSER = 'Нужен браузер на этом компьютере: страницу Apple программа открывает в браузере по умолчанию.'

# What the console route has to say about itself, on the card and before anything else. Apple's
# Self Service Diagnostics is region-limited: on 22 December 2026 the page answered from Egypt
# with "This feature is currently not available in your region", and a technician who promised a
# customer a session would have promised something Apple then refused. No workaround is offered
# here, because none is verified, and a page that guesses is worse than one that warns.
REGION = ('Страница Apple работает не во всех странах: 22 декабря 2026 из Египта она ответила '
          '«This feature is currently not available in your region». Проверьте это до того, как '
          'обещать клиенту сеанс.')
# The record is the path that always works, so on this route it is named as the main one.
MANUAL = ('Главное на этом маршруте — запись: пройдите, что можете, и отметьте каждый тест сами. '
          'Отказ страницы Apple — не сбой программы и не повод бросать проверку.')
# Removed with the split: the page no longer claims two routes, so it has no difference to state.
DIFFERENCE = ''
SESSION_TITLE_CONSOLE = 'Сеанс Apple'
SESSION_TITLE_DEVICE = 'Сеанс и запись'

# The rail the technician works down, in the order the picture he sent shows it. Each step says
# where it stands from something that was actually recorded: the route the model gave, the moment
# the session was opened, the technician's own word that diagnostics mode came up, the marks he
# gave each suite, and the PDF he saved from Apple's page. Nothing here is inferred from the
# phone: a step nobody recorded is not done, and the rail says so.
STEPS = (
    ('prepare', 'Подготовка: маршрут и телефон'),
    ('session', 'Сеанс Apple открыт'),
    ('mode', 'Режим диагностики на телефоне'),
    ('tests', 'Тесты пройдены'),
    ('pdf', 'PDF результата сохранён'),
    ('record', 'Отметки записаны'),
)

SESSION_EMBEDDED = 'Сеанс открыт в окне программы.'
SESSION_BROWSER = ('Окно программы не может показать страницу Apple на этом компьютере ({why}), '
                   'поэтому она открыта в браузере по умолчанию. Сеанс от этого не меняется: он '
                   'принадлежит Apple.')
PDF_LINE = ('PDF сохраняет мастер на странице Apple, а программа кладёт его к записи этого '
            'телефона по серийному номеру. Программа не делает PDF сама.')


# The two routes, each with the steps Apple documents.
ROUTES = {
    'console': {
        'label': 'Сеанс Apple: iPhone 12 и новее',
        'label_ar': 'جلسة آبل في المتصفح',
        'steps': (
            'Выключите телефон и подождите 30 секунд.',
            'Зажмите обе кнопки громкости и подключите кабель к этому компьютеру или к зарядке 20 Вт и больше.',
            'Отпустите кнопки, когда появится логотип. Откроется «Диагностика и ремонт»: нажмите «Продолжить», выберите Wi-Fi и примите условия.',
            'На этом компьютере откройте страницу Apple и введите серийный номер ниже.',
            'Нажмите «Начать сеанс», затем «Продолжить» на телефоне: список тестов появится на странице Apple.',
        ),
        'note': INTERNET,
    },
    'none': {
        'label': 'На этом телефоне сеанса Apple нет',
        'label_ar': 'التليفون ده مفيش عليه جلسة آبل',
        'steps': (),
        'note': ('Сеанса Apple на этой модели нет. Запись ниже работает: пройдите, что можете, '
                 'и отметьте каждый тест сами.'),
    },
    'unknown': {
        'label': 'Маршрут не выбран: модель не прочитана',
        'label_ar': 'المسار مش متحدد: الموديل مش متقرأ',
        'steps': (),
        'note': '',
    },
}

# There is no second path and no model split: every supported phone takes the same session. The
# line below is kept empty so the card has nothing to say about a difference that does not exist.
ALTERNATIVE = ''

REASONS = {
    'no_model': 'Модель не прочитана: подключите телефон и прочитайте сведения.',
    'not_iphone': 'Страница рассчитана на iPhone: iPad здесь не поддержан.',
    'too_old': 'Диагностика Apple есть на iPhone 12 и новее с iOS 17 и новее.',
    'ios_old': 'Диагностика Apple есть на iPhone 12 и новее с iOS 17 и новее.',
    'ios_unread': 'Версия iOS не прочитана: диагностике Apple нужна iOS 17 или новее.',
    'no_serial': 'Серийный номер не прочитан: запись вести не по чему.',
    'bad_item': 'Такого теста нет в списке.',
    'bad_status': 'Такого ответа нет: прошёл или найдена проблема.',
}

# iPhone12,x is the iPhone 11 family and iPhone13,x the iPhone 12 family, so the session starts
# at series 13. The rule is Apple's model list, not the chip: an iPhone SE (3rd generation) is
# iPhone14,6 and takes the same session, although it carries the A15 of an iPhone 13.
CONSOLE_FROM_SERIES = 13
IOS_MINIMUM = 17


def series(product):
    """The series number in a ProductType, or None: iPhone13,2 is 13, iPad13,1 is None."""
    text = str(product or '').strip()
    if not text.lower().startswith('iphone'):
        return None
    head = text.split(',')[0][6:]
    return int(head) if head.isdigit() else None


def ios_major(version):
    """The major number of an iOS version, or None when nothing readable was given."""
    text = str(version or '').strip()
    head = text.split('.')[0]
    return int(head) if head.isdigit() else None


def route(fields=None):
    """Which route this phone has, as a key of ROUTES, and the reason when it has none.

    A model that was not read is `unknown` and not `none`: not knowing which phone is on the
    cable is a different answer from knowing it is an iPhone 11.
    """
    fields = dict(fields or {})
    product = str(fields.get('product') or '').strip()
    number = series(product)
    if not product:
        return 'unknown', 'no_model'
    if number is None:
        return 'none', 'not_iphone'
    if number < CONSOLE_FROM_SERIES:
        return 'none', 'too_old'
    major = ios_major(fields.get('version'))
    # One session, from iPhone 12 onward. There is no model split: the 12, 13, 14 and later
    # all reach the same Apple session, and the threshold that belongs to another feature
    # (NeRD / Nearby Recovery, the probe-only BLE work) has no place on this page.
    chosen = 'console'
    if major is None:
        # The phone did not say which iOS it runs, and every route here needs 17 or later. The
        # route is still chosen by the model, and the card says what could not be checked.
        return chosen, 'ios_unread'
    if major < IOS_MINIMUM:
        return 'none', 'ios_old'
    return chosen, ''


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


def _entry(data, serial):
    entry = data.get(serial)
    return entry if isinstance(entry, dict) else {}


def record(path, serial, item, status, now=None):
    """Keep the answer the technician gave for one test. Returns a reason key, or '' when stored."""
    if item not in [key for key, _label, _ar, _judged in TESTS]:
        return 'bad_item'
    if status not in STATUSES:
        return 'bad_status'
    if not serial:
        return 'no_serial'
    data = _read(path)
    entry = _entry(data, serial)
    tests = dict(entry.get('tests') or {})
    tests[item] = {'status': status, 'at': _now(now).isoformat(timespec='seconds')}
    entry['tests'] = tests
    data[serial] = entry
    _write(path, data)
    return ''


def forget(path, serial):
    """Drop this phone's record. A record that is wrong is cleared, never edited in place."""
    if not serial:
        return 'no_serial'
    data = _read(path)
    if serial in data:
        data.pop(serial)
        _write(path, data)
    return ''


def mark_mode(path, serial, when=None):
    """The technician's own word that diagnostics mode came up on the phone.

    The program cannot see Apple's diagnostics environment: it is a separate system on the
    device and nothing about it is exposed over the channel this program uses. So the step is
    marked by the person looking at the screen, and the mark carries his time.
    """
    if not serial:
        return 'no_serial'
    data = _read(path)
    entry = _entry(data, serial)
    entry['mode_at'] = _now(when).isoformat(timespec='seconds')
    data[serial] = entry
    _write(path, data)
    return ''


def attach_pdf(path, serial, source, when=None, folder=None):
    """Copy the PDF the technician saved from Apple's page into this phone's record.

    The file is his: Apple's page produced it and he saved it. The copy is kept beside the
    record, keyed by serial, so the session and its result travel together. Returns the stored
    path, or '' when there was nothing to copy.
    """
    if not serial or not source:
        return ''
    source = Path(source)
    if not source.is_file():
        return ''
    target_dir = Path(folder) if folder else Path(path).parent / 'apple-diagnostics' / _safe(serial)
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / ('result-%s.pdf' % _now(when).strftime('%Y%m%d-%H%M%S'))
    shutil.copy2(source, target)
    data = _read(path)
    entry = _entry(data, serial)
    entry['pdf'] = {'path': str(target), 'at': _now(when).isoformat(timespec='seconds'),
                    'source': str(source)}
    data[serial] = entry
    _write(path, data)
    return str(target)


def _safe(text):
    """A folder name made from a serial number: nothing that can leave the folder."""
    return ''.join(ch for ch in str(text or '') if ch.isalnum() or ch in '-_') or 'unknown'


def opened(path, serial, route_key, when=None):
    """Remember that Apple's page was opened for this phone, and when.

    It records that the page was opened, not that a session ran: the session is Apple's, and
    what it did is what the technician records below.
    """
    if not serial:
        return 'no_serial'
    data = _read(path)
    entry = _entry(data, serial)
    entry['opened_at'] = _now(when).isoformat(timespec='seconds')
    entry['route'] = str(route_key or '')
    data[serial] = entry
    _write(path, data)
    return ''


def needs(route_key):
    """What the card lists under «Что нужно»: the same two lines on both routes, and the browser
    only where the session runs in one."""
    if route_key not in ('console',):
        return []
    lines = [SUPPORTED, STARTS]
    if route_key == 'console':
        lines.append(BROWSER)
    return lines


def _steps(route_key, stored, counts):
    """The rail, each step marked from what was recorded and nothing else."""
    done = {
        'prepare': route_key == 'console',
        'session': bool(stored.get('opened_at')),
        'mode': bool(stored.get('mode_at')),
        'tests': bool(counts.get('passed') or counts.get('issues')) and not counts.get('not_run'),
        'pdf': bool((stored.get('pdf') or {}).get('path')) if isinstance(stored.get('pdf'), dict) else False,
        'record': bool(counts.get('passed') or counts.get('issues')),
    }
    at = {'session': str(stored.get('opened_at') or ''), 'mode': str(stored.get('mode_at') or ''),
          'pdf': str((stored.get('pdf') or {}).get('at') or '') if isinstance(stored.get('pdf'), dict) else ''}
    rail, current = [], True
    for key, label in STEPS:
        state = 'done' if done.get(key) else ('now' if current else 'todo')
        if state != 'done':
            current = False
        rail.append({'key': key, 'label': label, 'state': state, 'at': at.get(key, '')})
    return rail


def card(fields=None, path=None, action=None, now=None):
    """The card as it stands, after an action the technician pressed.

    `action` is 'set:<item>:<status>', 'reset', 'opened', or empty. Anything else leaves the
    record alone: the card is a view of the file, and a typo in a button must not write an answer.
    """
    fields = dict(fields or {})
    serial = str(fields.get('serial') or '').strip()
    path = Path(path) if path else Path(FILENAME)
    route_key, reason = route(fields)
    error = ''
    if action:
        parts = str(action).split(':')
        if parts[0] == 'set' and len(parts) == 3:
            error = record(path, serial, parts[1], parts[2], now=now)
        elif parts[0] == 'reset':
            error = forget(path, serial)
        elif parts[0] == 'opened':
            error = opened(path, serial, route_key, when=now)
        elif parts[0] == 'mode':
            error = mark_mode(path, serial, when=now)

    stored = _entry(_read(path), serial) if serial else {}
    answers = stored.get('tests') if isinstance(stored.get('tests'), dict) else {}

    rows = []
    counts = {'passed': 0, 'issues': 0, 'not_run': 0}
    for key, label, label_ar, judged in TESTS:
        answer = answers.get(key) if isinstance(answers.get(key), dict) else {}
        status = answer.get('status')
        if status not in STATUSES:
            status = ''
        counts[{'pass': 'passed', 'issue': 'issues', '': 'not_run'}[status]] += 1
        rows.append({
            'key': key,
            'label': label,
            'label_ar': label_ar,
            'judged': JUDGED[judged],
            'judged_ar': JUDGED_AR[judged],
            'status': status,
            'status_label': STATUS_LABELS[status],
            'at': str(answer.get('at') or ''),
            'enabled': bool(serial) and route_key == 'console',
        })

    state = ''
    if not serial:
        state = REASONS['no_serial']
    elif error:
        state = REASONS.get(error, '')
    elif reason in REASONS:
        state = REASONS[reason]

    chosen = ROUTES[route_key]
    return {
        'serial': serial,
        'product': str(fields.get('product') or ''),
        'model': str(fields.get('model') or fields.get('name') or ''),
        'version': str(fields.get('version') or ''),
        'route': {'key': route_key, 'label': chosen['label'], 'label_ar': chosen['label_ar'],
                  'steps': list(chosen['steps']), 'note': chosen['note']},
        'alternative': ALTERNATIVE if route_key == 'ondevice' else '',
        # The console route's own honesty: the page may refuse by region, the record is the main
        # path, and the on-device route is not gated by that page.
        'region': REGION if route_key == 'console' else '',
        'manual': MANUAL if route_key == 'console' else '',
        'difference': '',
        'session_title': SESSION_TITLE_CONSOLE if route_key == 'console' else SESSION_TITLE_DEVICE,
        'needs': needs(route_key),
        'tests': rows,
        'counts': counts,
        'opened_at': str(stored.get('opened_at') or ''),
        'mode_at': str(stored.get('mode_at') or ''),
        'pdf': dict(stored.get('pdf') or {}) if isinstance(stored.get('pdf'), dict) else {},
        'steps': _steps(route_key, stored, counts),
        'pdf_line': PDF_LINE,
        'url': CONSOLE_URL,
        'page': ONDEVICE_PAGE,
        'store': str(path),
        'state': state,
        # The one thing this card cannot do, said on the card and not only in a footnote.
        'boundary': ('Программа не запускает тесты Apple и не читает её результат: тесты идут на '
                     'телефоне и на стороне Apple, а ниже — то, что показал Apple, как записал мастер.'),
    }
