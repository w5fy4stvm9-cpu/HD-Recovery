"""What the evidence points at, in the order a technician should look.

The order is one sentence, and it is on the card:

    the phone's own record of why it restarted, then the measurements that can themselves cause
    a restart, then the readings that are context only, then what we cannot judge.

Nothing here is added up. A resolved panic code and a nearly full disk are different kinds of
fact, and a score across them would produce a confident number that means nothing. So every row
carries the kind of evidence it is, the numbers or the verbatim sentence it rests on, and what
that kind of evidence cannot tell him. Rows carry catalogue keys and fields, never sentences:
the page prints them in the language on screen.

This is a diagnosis, never a repair order.
"""
KINDS = ('record', 'measurement', 'context', 'unknown')
RULE = ('Порядок: сначала то, что само может объяснить перезапуск — код из записи или измерение, — '
        'потом запись, которая ничего не называет, и чтения, которые только контекст.')

STORAGE_CRITICAL_BYTES = 200_000_000   # ours, not the phone's
REASON_LIMIT = 200   # characters of the phone's own sentence that fit on one row


def _short(text, limit=REASON_LIMIT):
    """The sentence as one line, cut on a word boundary with an ellipsis and nothing invented."""
    text = ' '.join(str(text or '').split())
    if len(text) <= limit:
        return text
    cut = text[:limit].rsplit(' ', 1)[0] or text[:limit]
    return cut.rstrip(' ,;:') + '…'


def _row(kind, key, fields=None, caveat=None, strength='possible', explains=False):
    # `explains` is the only thing the order uses: can this row, on its own, explain a restart?
    # A record that names a code can; a watchdog record cannot, however certain it is that the
    # restart happened.
    return {'kind': kind, 'key': key, 'fields': dict(fields or {}), 'caveat': caveat,
            'strength': strength, 'explains': bool(explains)}


def _panic_rows(panic):
    rows = []
    if not panic or panic.get('state') != 'ok':
        return rows
    fmt = panic.get('format')
    if fmt == 'neither':
        return [_row('unknown', 'Этот файл не паника: в нём нет ни записи iBoot, ни записи iOS.',
                     caveat='Мы не стали приводить его к панике, чтобы он ею выглядел.')]
    if fmt == 'iboot':
        return [_row('record', 'Остановка в загрузчике iBoot, до того как iOS начал работать.',
                     caveat='Загрузчик останавливается раньше ядра, поэтому это не говорит о системе внутри iOS.',
                     strength='confirmed')]
    # The type is the kernel's own word ('panic'), the reason is the sentence it wrote. The row
    # carries the sentence; the type alone tells a technician nothing.
    crash = panic.get('reason') or panic.get('crash_type') or ''
    verdict = panic.get('verdict') or {}
    watchdog = (verdict.get('kind') == 'watchdog' or 'wdt' in str(crash).lower()
                or 'watchdog' in str(crash).lower())
    if watchdog:
        # A watchdog is a kind of evidence, never a part: the row says so and carries no component.
        seconds = verdict.get('seconds')
        rows.append(_row('record', 'Перезапуск по сторожевому таймеру: телефон перестал отвечать '
                                   'таймеру, а не сказал, какая часть отказала.',
                         fields={'crash': crash, 'seconds': seconds} if seconds else {'crash': crash},
                         caveat='Часть по такой записи не называется: её здесь нет.',
                         strength='confirmed'))
    else:
        # The phone already wrote the sentence that says what broke, so the row carries it cut
        # at a word boundary; the full text stays on the panic page.
        rows.append(_row('record', 'Паника системы.', fields={'crash': _short(crash)} if crash else {},
                         caveat='Строка паники называет место остановки, а не заменяемую часть.',
                         strength='confirmed'))
    codes = panic.get('codes') or []
    if not codes:
        rows.append(_row('record', 'В записи паники нет кода, который знает справочник.',
                         caveat='Это не чистая история: кодов, которые мы читаем, в ней просто нет.'))
    for entry in codes:
        status = entry.get('status')
        code = entry.get('text') or entry.get('code') or ''
        if status == 'resolved':
            rows.append(_row('record', 'Код {code}: {component}',
                             fields={'code': code, 'component': entry.get('component') or ''},
                             caveat=None if entry.get('verbatim', True)
                                    else (entry.get('not_verbatim_note') or 'Формулировка не из источника.'),
                             strength='confirmed', explains=True))
        elif status == 'conflict':
            sides = [str((s or {}).get('value') or '') for s in (entry.get('sides') or [])]
            rows.append(_row('record', 'Справочник расходится по коду {code}, и мы не выбираем сторону.',
                             fields={'code': code, 'sides': ' · '.join(s for s in sides if s)},
                             caveat='Расходятся документы, а не телефон: он назвал только код.'))
        elif status == 'unmapped_for_model':
            contexts = [str(c) for c in (entry.get('contexts') or []) if c]
            rows.append(_row('record', 'Код {code} справочник не покрывает для этой модели.',
                             fields={'code': code, 'contexts': ' · '.join(contexts)},
                             caveat='Кандидаты названы как в источнике и к этой модели не привязаны.'))
    return rows


def _fact_rows(facts):
    rows = []
    if not facts or facts.get('state') != 'ok':
        return rows
    storage = facts.get('storage') or {}
    free = storage.get('free_bytes')
    if storage.get('band') in ('critical', 'low') and free is not None:
        rows.append(_row('measurement', 'Мало свободного места: {free} MB свободно.',
                         fields={'free': int(free / 1_000_000)},
                         caveat='Полный диск сам вызывает цикл перезагрузок. Граница 200 MB наша, не из телефона.',
                         strength='confirmed' if storage.get('band') == 'critical' else 'possible',
                         # Only below our own 200 MB line does free space explain a restart by
                         # itself; a low disk is worth a row and is not a candidate.
                         explains=storage.get('band') == 'critical'))
    charge = (facts.get('battery') or {}).get('charge') or facts.get('charge') or {}
    if charge.get('band') == 'none' and charge.get('ma') is not None:
        rows.append(_row('measurement', 'Зарядки нет совсем: телефон не берёт ток.',
                         fields={'ma': charge.get('ma')},
                         caveat='Граница 100 mA наша. Сначала кабель и блок питания, потом цепь.',
                         explains=True))
    elif charge.get('ma') is not None:
        rows.append(_row('context', 'Ток заряда {ma} mA.', fields={'ma': charge.get('ma')},
                         caveat='Сам по себе ток заряда перезапуск не объясняет.'))
    battery = facts.get('battery') or {}
    if battery.get('health_percent') is not None:
        rows.append(_row('context', 'Здоровье аккумулятора {p} %.',
                         fields={'p': battery.get('health_percent')},
                         caveat='Процент считается из двух ёмкостей, это не приговор.'))
    activation = facts.get('activation') or {}
    if str(activation.get('state') or '').lower() == 'unactivated':
        rows.append(_row('context', 'Телефон не активирован.',
                         caveat='Find My и блокировку iCloud этот компьютер прочитать не может.'))
    return rows


def _missing_rows(panic, facts, timeline):
    rows = []
    if not panic or panic.get('state') != 'ok':
        rows.append(_row('unknown', 'Нужна запись паники с телефона.',
                         caveat='Своя запись телефона весит больше любой нашей догадки.'))
    if not facts or facts.get('state') != 'ok':
        rows.append(_row('unknown', 'Нужны факты: телефон в Normal, разблокирован и доверяет этому компьютеру.'))
    if not timeline or not (timeline.get('rows') or []):
        rows.append(_row('unknown', 'Нужно посмотреть на линию USB: смен режима ещё не было.'))
    return rows


def rank(panic=None, facts=None, timeline=None, product=''):
    """The rows in the order they are read, the leading candidate, and the rule behind both."""
    found = _panic_rows(panic) + _fact_rows(facts)
    missing = _missing_rows(panic, facts, timeline)
    # Ordered by what can explain the restart, not by who said it: a watchdog record is the
    # phone's own word and still cannot name a part, so it does not outrank a disk at 140 MB.
    rows = ([r for r in found if r['explains']] + [r for r in found if not r['explains']] + missing)
    lead = next((r for r in rows if r['explains']), None)
    # Exactly one row is the one the heading names. The others that could also explain the
    # restart stay on the card, tagged as another possibility, so the heading keeps one subject.
    for row in rows:
        row['is_lead'] = row is lead
    return {'rule': RULE, 'rows': rows, 'lead': lead, 'has_lead': bool(lead),
            'supported': sum(1 for r in found if r['explains'])}
