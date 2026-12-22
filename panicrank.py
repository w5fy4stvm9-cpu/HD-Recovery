"""Rank what the evidence points at, and show what each ranking rests on.

The reference card already answers "what does this code mean". The technician's next question is
"what is more likely on this phone", and that is the only question this module answers. It uses
three things and nothing else: the report's own words, the reference dataset's row for the code,
and the phone in front of him - model, iOS version, free space and battery.

Two rules keep it from turning into a verdict:

  * a row exists only when the evidence it names was actually read; where the evidence is thin
    the row says so and ranks lower instead of borrowing confidence from a neighbouring fact;
  * nothing here names a part or calls a fault hardware. The analyzer's own rule holds: the same
    sentence has to be true of a healthy phone that hung, so a row says what the evidence is
    consistent with, never what is broken.

A report from another phone is the case that matters most: when the report's product does not
match the phone on the bench, the phone's free space and battery are not evidence about that
report at all, and the card says so instead of ranking them.
"""
import re

from i18n import t

GIB = 1024.0 ** 3

# The words a report uses when storage is the subject. Matched against the reason the report
# states, and the matched text travels with the row as its evidence.
STORAGE_WORDS = re.compile(
    r'(no space|out of space|ENOSPC|disk full|insufficient space|cryptex|APFS|'
    r'storage|container|snapshot|SystemOSSize)', re.I)
POWER_WORDS = re.compile(
    r'(battery|gas ?gauge|charg|brownout|undervoltage|SMC|power ?management|PMU)', re.I)


def _int(value):
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return None


def storage_from_domain(text):
    """(free, total) in bytes from `ideviceinfo -q com.apple.disk_usage`, or (None, None)."""
    lines = {}
    for line in (text or '').splitlines():
        if ':' in line:
            key, value = line.split(':', 1)
            lines[key.strip()] = value.strip()
    return _int(lines.get('TotalDataAvailable')), _int(lines.get('TotalDataCapacity'))


def battery_from_gauge(answer):
    """(level percent, health percent) the gauge reported, each None when it did not."""
    values = (answer or {}).get('values') or {}
    leaves = {}
    for key, value in values.items():
        leaves[str(key).rsplit('.', 1)[-1]] = value
    level = _int(leaves.get('BatteryCurrentCapacity'))
    if level is None:
        level = _int(leaves.get('CurrentCapacity'))
    full = _int(leaves.get('AppleRawMaxCapacity')) or _int(leaves.get('FullChargeCapacity'))
    design = _int(leaves.get('DesignCapacity'))
    health = int(round(full * 100.0 / design)) if full and design else None
    return level, health


def _gb(value):
    return '%.1f GB' % (value / GIB) if value is not None else ''


def _row(ident, weight, title, evidence, action='', source=''):
    return {'id': ident, 'weight': weight, 'title': title,
            'evidence': [line for line in evidence if line], 'action': action, 'source': source}


def _check(ident, state, text):
    return {'id': ident, 'state': state, 'text': text}


def rank(reader, context=None):
    """The ranked reading of one open report, with the checks that bound it."""
    reader = reader or {}
    context = context or {}
    if (reader.get('state') or '') != 'ok':
        return {'state': 'no-report', 'rows': [], 'checks': [], 'context': context,
                'note': t('Отчёт не открыт: ранжировать нечего.')}

    blob = reader.get('blob') or ''
    reason = reader.get('reason') or ''
    product = (reader.get('product') or '').strip()
    report_os = ((reader.get('fields') or {}).get('os_version') or '').strip()
    phone_product = (context.get('product') or '').strip()
    phone_os = (context.get('os_version') or '').strip()

    rows, checks = [], []
    same_phone = None
    if product and phone_product:
        same_phone = product.lower() == phone_product.lower()
        if same_phone:
            checks.append(_check('same-phone', 'ok',
                                 t('Отчёт снят с этого телефона ({product}).').replace('{product}', product)))
        else:
            checks.append(_check('other-phone', 'warn',
                                 t('Отчёт снят с другого телефона ({report}), а на столе {phone}: '
                                   'свободное место и батарея этого телефона к отчёту не относятся.')
                                 .replace('{report}', product).replace('{phone}', phone_product)))
    elif not product:
        checks.append(_check('no-product', 'warn',
                             t('В отчёте не указана модель, поэтому сверить его с телефоном на столе нельзя.')))

    if report_os and phone_os and same_phone:
        if report_os.split(' ')[0] != phone_os.split(' ')[0]:
            checks.append(_check('os-moved', 'warn',
                                 t('Отчёт снят на iOS {report}, а сейчас на телефоне {phone}: '
                                   'система между отчётом и этим чтением менялась.')
                                 .replace('{report}', report_os).replace('{phone}', phone_os)))

    usable_phone = same_phone is not False

    # ---- storage -------------------------------------------------------------
    free, total = storage_from_domain(context.get('disk_text') or '')
    storage_hit = STORAGE_WORDS.search(reason) or STORAGE_WORDS.search(blob or '')
    if usable_phone and free is not None:
        if storage_hit and free < 2 * GIB:
            rows.append(_row('storage', 5,
                             t('Место на телефоне кончилось, и отчёт говорит о хранилище'),
                             [t('Свободно {free} из {total}.').replace('{free}', _gb(free)).replace('{total}', _gb(total)),
                              t('Слова отчёта: «{text}»').replace('{text}', storage_hit.group(0))],
                             t('Освободите место на телефоне и повторите то, что привело к зависанию.'),
                             'com.apple.disk_usage'))
        elif storage_hit:
            rows.append(_row('storage', 3,
                             t('Отчёт говорит о хранилище, а места на телефоне достаточно'),
                             [t('Свободно {free} из {total}.').replace('{free}', _gb(free)).replace('{total}', _gb(total)),
                              t('Слова отчёта: «{text}»').replace('{text}', storage_hit.group(0))],
                             '', 'com.apple.disk_usage'))
        elif free < 1 * GIB:
            rows.append(_row('storage', 2,
                             t('Места на телефоне почти нет, но отчёт об этом не говорит'),
                             [t('Свободно {free} из {total}.').replace('{free}', _gb(free)).replace('{total}', _gb(total)),
                              t('Это повод освободить место, а не причина, названная отчётом.')],
                             '', 'com.apple.disk_usage'))
    elif not usable_phone and storage_hit:
        rows.append(_row('storage', 2,
                         t('Отчёт говорит о хранилище; место этого телефона к нему не относится'),
                         [t('Слова отчёта: «{text}»').replace('{text}', storage_hit.group(0))], '', 'отчёт'))

    # ---- battery -------------------------------------------------------------
    level, health = battery_from_gauge(context.get('gauge') or {})
    power_hit = POWER_WORDS.search(reason) or POWER_WORDS.search(blob or '')
    if usable_phone and level is not None:
        if power_hit and level <= 20:
            rows.append(_row('battery', 4,
                             t('Отчёт говорит о питании, и заряд на телефоне низкий'),
                             [t('Заряд {level}%.').replace('{level}', str(level)),
                              t('Слова отчёта: «{text}»').replace('{text}', power_hit.group(0))],
                             t('Подключите телефон к питанию и повторите чтение.'),
                             'AppleSmartBattery'))
        elif power_hit:
            rows.append(_row('battery', 2,
                             t('Отчёт говорит о питании, а заряд на телефоне не низкий'),
                             [t('Заряд {level}%.').replace('{level}', str(level)),
                              t('Слова отчёта: «{text}»').replace('{text}', power_hit.group(0))],
                             '', 'AppleSmartBattery'))
    if health is not None:
        checks.append(_check('battery-health', 'info',
                             t('Ёмкость аккумулятора сейчас {health}% от расчётной.').replace('{health}', str(health))))

    # ---- the code, in the reference dataset ---------------------------------
    code = (reader.get('code') or '').strip()
    if code:
        try:
            import panicref
            answer = panicref.Reference().lookup(code, product or None)
        except Exception:  # noqa: BLE001 - without the dataset there is no row to claim
            answer = {'status': 'not_found', 'code': code}
        status = answer.get('status')
        if status == 'resolved':
            evidence = [t('Код {code} в справочнике: {component}').replace('{code}', code)
                        .replace('{component}', str(answer.get('component') or ''))]
            if answer.get('meaning'):
                evidence.append(t('Значение: {meaning}').replace('{meaning}', str(answer['meaning'])))
            rows.append(_row('code', 3, t('Код отчёта разобран по справочнику'), evidence,
                             answer.get('action') or '', answer.get('source') or ''))
        elif status == 'conflict':
            rows.append(_row('code', 2, t('Код отчёта есть в справочнике, но источники расходятся'),
                             [t('Код {code}: источники дают разные значения, оба показаны на карточке справки.')
                              .replace('{code}', code)], '', 'справочник'))
        elif status == 'unmapped_for_model':
            rows.append(_row('code', 1, t('Код отчёта зависит от модели, и справочник её не называет'),
                             [t('Код {code}: справочник даёт контекст модели, а не её номер, поэтому '
                                'к этому телефону он не привязан.').replace('{code}', code)], '', 'справочник'))
        else:
            checks.append(_check('code-unknown', 'info',
                                 t('Кода {code} в справочнике нет: он остаётся прочитанным, но не объяснённым.')
                                 .replace('{code}', code)))

    # ---- the signature the log itself states --------------------------------
    verdict = reader.get('verdict') or {}
    if verdict.get('kind') == 'watchdog_timeout':
        action = (reader.get('action') or {})
        rows.append(_row('watchdog', 3, t('Отчёт говорит, что служба не отметилась вовремя'),
                         [t('Слова отчёта: «{text}»').replace('{text}', verdict.get('evidence') or ''),
                          t('Задержка: {seconds} с.').replace('{seconds}', str(verdict.get('seconds') or ''))],
                         (action.get('text') or '') if not action.get('needs_service') else
                         t('Источники не дают действия, пока в отчёте не названа служба.'),
                         action.get('source') or ''))

    rows.sort(key=lambda row: -row['weight'])
    state = 'ranked' if rows else 'nothing'
    note = (t('Это не вердикт: строки говорят, с чем согласуется отчёт, и не называют неисправную деталь.')
            if rows else
            t('Ни одно правило не сработало: отчёт прочитан, но его слов и данных этого телефона '
              'не хватает, чтобы сказать, с чем он согласуется.'))
    return {'state': state, 'rows': rows, 'checks': checks,
            'context': {'product': phone_product, 'os_version': phone_os,
                        'free': free, 'total': total, 'level': level, 'health': health,
                        'same_phone': same_phone},
            'note': note}
