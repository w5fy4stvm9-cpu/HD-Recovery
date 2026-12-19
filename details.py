"""One page with every field the reference tool shows, in its order.

The screen this replaces made a technician walk around the program: the model on the card,
the serials on the parts page, the cycle count on the diagnostics page. This module is the
description of the one page that carries them all, in the order the reference dialog lists
them, grouped, each row either a value or the reason it has none.

Two rules decide every row.

  * A row is never hidden. A field the phone does not publish keeps its row and says why,
    because a row that disappears reads as a program that did not look.
  * A row never carries a value nothing read. `build()` takes the answers and fills only the
    rows those answers carry; every other row states its own reason, and no reason is a
    guess about the phone.

The reasons are a small closed set, because they are about where a value lives, not about
this phone:

  not_published   the phone does not publish this over the cable at all;
  apple_database  Apple's own record for this serial, which a lookup service holds and the
                  phone does not carry;
  needs_node      it lives in an IORegistry node this build does not read;
  mg_closed       MobileGestalt, which iOS 17.4 closed;
  no_answer       the source answered, without this key.
"""

# The groups, in the reference's order, each with the colour the page gives it. The key is the
# group's id and the sentence is its title in the catalogue's source language.
GROUPS = (
    ('identity', 'Опознание'),
    ('dates', 'Даты'),
    ('battery', 'Аккумулятор'),
    ('sim', 'Сим-карта'),
    ('baseband', 'Модем'),
    ('radio', 'Радио'),
    ('compute', 'Процессор и накопитель'),
    ('parts', 'Детали'),
)

# The reasons, as catalogue keys.
REASONS = {
    'not_published': 'Телефон не публикует это по кабелю.',
    'apple_database': 'Запись Apple по серийному номеру, не чтение с телефона.',
    'needs_node': 'Живёт в узле IORegistry, который эта сборка не читает.',
    'mg_closed': 'MobileGestalt закрыт с iOS 17.4.',
    'no_answer': 'Источник ответил без этого ключа.',
}

# The activation states the phone answers with, as catalogue keys. A phone that answers
# something else keeps the row with that answer rather than a word this program made up.
ACTIVATION = {'Activated': 'Активирован', 'Unactivated': 'Не активирован',
              'Unactivated (device is locked)': 'Не активирован (телефон заблокирован)',
              'FactoryActivated': 'Активирован на заводе'}

# Labels that are names rather than words: they read the same in every language.
LITERAL_LABELS = {'ecid': 'ECID', 'udid': 'UDID', 'imsi': 'IMSI', 'imei1': 'IMEI 1',
                  'imei2': 'IMEI 2', 'dot_matrix': 'Dot Matrix'}


def _row(key, label, value='', state='read', reason='', note='', copy=True, translate=False):
    return {'key': key, 'label': label, 'value': str(value or '').strip(),
            'state': state, 'reason': reason, 'note': note, 'copy': copy,
            'translate': bool(translate)}


def _empty(key, label, reason, note=''):
    return _row(key, label, '', 'refused', reason, note)


def _gb(value):
    """The page's own size format: decimal gigabytes, the number Windows and 3uTools show."""
    try:
        number = int(value)
    except (TypeError, ValueError):
        return ''
    if number <= 0:
        return ''
    if number >= 1_000_000_000:
        return '%.1f GB' % (number / 1e9)
    return '%d MB' % round(number / 1e6)


def build(fields=None, model_name='', chip='', battery=None, parts=None, udid=''):
    """The page: eight groups, every row present, each with a value or its reason.

    Every argument is an answer that was actually read. Nothing here invents a value: a row
    whose answer is missing takes the reason that belongs to where that value lives.
    """
    f = dict(fields or {})
    b = dict(battery or {})
    p = dict(parts or {})
    out = []

    def group(gid, rows):
        out.append({'id': gid, 'title': dict(GROUPS)[gid], 'rows': rows})

    # ---- identity, in the reference's order
    rows = []
    rows.append(_row('device_name', 'Имя устройства', f.get('name', ''), 'read' if f.get('name') else 'refused',
                     '' if f.get('name') else 'not_published'))
    rows.append(_row('model_name', 'Название модели', model_name or '', 'read' if model_name else 'refused',
                     '' if model_name else 'not_published'))
    rows.append(_row('serial', 'Серийный номер', f.get('serial', ''), 'read' if f.get('serial') else 'refused',
                     '' if f.get('serial') else 'not_published'))
    board = p.get('board', '')
    rows.append(_row('board_serial', 'Серийный номер платы', board, 'read' if board else 'refused',
                     '' if board else 'mg_closed'))
    rows.append(_row('ecid', 'ECID', f.get('ecid', ''), 'read' if f.get('ecid') else 'refused',
                     '' if f.get('ecid') else 'not_published'))
    rows.append(_row('udid', 'UDID', udid or f.get('udid', ''), 'read' if (udid or f.get('udid')) else 'refused',
                     '' if (udid or f.get('udid')) else 'not_published'))
    # Capacity and colour are one row in the reference and two different facts here: the
    # capacity is read from the volume, the colour is not on the phone at all.
    # The reference's row is "Capacity & Color" and the colour is not on the phone at all, so
    # the label says what the row carries. A row that promises a colour and shows none is the
    # same fault as a row that disappears.
    rows.append(_row('capacity', 'Ёмкость', _gb(f.get('storage_total', '')), 'read' if _gb(f.get('storage_total', '')) else 'refused',
                     '' if _gb(f.get('storage_total', '')) else 'not_published'))
    activation = ACTIVATION.get(str(f.get('activation', '')).strip(), '')
    rows.append(_row('activation', 'Состояние активации', activation, 'read' if activation else 'refused',
                     '' if activation else 'not_published', translate=True))
    rows.append(_empty('jailbreak', 'Джейлбрейк', 'not_published',
                       note='Эта сборка не проверяет джейлбрейк: строку она оставляет, значения не выдумывает.'))

    rows.append(_row('product', 'Идентификатор модели', f.get('product', ''), 'read' if f.get('product') else 'refused',
                     '' if f.get('product') else 'not_published'))
    # The build beside the version, and the domain the version came from when the global answer
    # carried no separator: the row never rebuilds the number, it names where it was read.
    note = ('(%s)' % f.get('build')) if f.get('build') else ''
    if f.get('version_source'):
        note = (note + ' · ' + f['version_source']).strip()
    rows.append(_row('firmware', 'Версия iOS', f.get('version', ''), 'read' if f.get('version') else 'refused',
                     '' if f.get('version') else 'not_published', note=note))
    rows.append(_row('model_number', 'Номер модели', f.get('model_number', ''), 'read' if f.get('model_number') else 'refused',
                     '' if f.get('model_number') else 'not_published'))
    rows.append(_row('sales_region', 'Регион продажи', f.get('region', ''), 'read' if f.get('region') else 'refused',
                     '' if f.get('region') else 'not_published'))
    group('identity', rows)

    # ---- dates
    rows = []
    rows.append(_empty('release_date', 'Дата выпуска', 'apple_database'))
    rows.append(_empty('manufacture_date', 'Дата производства', 'apple_database'))
    rows.append(_empty('retail_unit', 'Розничная единица', 'apple_database'))
    rows.append(_row('timezone', 'Часовой пояс', f.get('timezone', ''), 'read' if f.get('timezone') else 'refused',
                     '' if f.get('timezone') else 'not_published'))
    rows.append(_row('region', 'Регион', f.get('region', ''), 'read' if f.get('region') else 'refused',
                     '' if f.get('region') else 'not_published'))
    rows.append(_empty('hour_format', '24-часовой формат', 'not_published'))
    group('dates', rows)

    # ---- battery
    rows = []
    cycles = b.get('cycle_count')
    rows.append(_row('cycles', 'Циклы заряда', '' if cycles is None else str(cycles),
                     'read' if cycles is not None else 'refused',
                     '' if cycles is not None else 'no_answer',
                     note=b.get('cycle_source', '')))
    rows.append(_row('charge', 'Остаток заряда', (str(f.get('battery', '')) + '%') if f.get('battery') else '',
                     'read' if f.get('battery') else 'refused', '' if f.get('battery') else 'no_answer'))
    ratio = b.get('capacity_ratio')
    rows.append(_row('battery_life', 'Ресурс аккумулятора', (str(ratio) + '%') if ratio is not None else '',
                     'read' if ratio is not None else 'refused', '' if ratio is not None else 'no_answer',
                     note='Отношение ёмкости полного заряда к проектной, а не то число, которое Apple называет Maximum Capacity.' if ratio is not None else ''))
    group('battery', rows)

    # ---- SIM
    rows = []
    kinds = {'physical': 'nano-SIM', 'esim': 'eSIM'}
    slots = [kinds.get(kind, kind) for kind in (f.get('sim1'), f.get('sim2')) if kind]
    rows.append(_row('sim_slot', 'Тип слота SIM', ' + '.join(slots), 'read' if slots else 'refused',
                     '' if slots else 'not_published'))
    rows.append(_row('imei1', 'IMEI 1', f.get('imei', ''), 'read' if f.get('imei') else 'refused',
                     '' if f.get('imei') else 'not_published'))
    rows.append(_row('imei2', 'IMEI 2', f.get('imei2', ''), 'read' if f.get('imei2') else 'refused',
                     '' if f.get('imei2') else 'not_published'))
    carrier_id = f.get('carrier_id', '')
    rows.append(_row('sim_card_info', 'Информация о сим-карте', carrier_id, 'read' if carrier_id else 'refused',
                     '' if carrier_id else 'not_published', note=f.get('carrier', '')))
    rows.append(_row('sim_status', 'Статус сим-карты', f.get('sim_status', ''), 'read' if f.get('sim_status') else 'refused',
                     '' if f.get('sim_status') else 'not_published', note=f.get('sim_status_code', '')))
    rows.append(_row('sim_tray', 'Статус лотка SIM', f.get('sim_tray', ''), 'read' if f.get('sim_tray') else 'refused',
                     '' if f.get('sim_tray') else 'not_published'))
    rows.append(_empty('call_function', 'Функция звонка', 'not_published'))
    rows.append(_row('imsi', 'IMSI', f.get('imsi', ''), 'read' if f.get('imsi') else 'refused',
                     '' if f.get('imsi') else 'not_published'))
    group('sim', rows)

    # ---- baseband
    rows = []
    rows.append(_row('baseband_version', 'Версия модема', f.get('baseband', ''), 'read' if f.get('baseband') else 'refused',
                     '' if f.get('baseband') else 'not_published'))
    rows.append(_row('baseband_activation', 'Версия активации модема', f.get('baseband_activation', ''),
                     'read' if f.get('baseband_activation') else 'refused',
                     '' if f.get('baseband_activation') else 'not_published'))
    rows.append(_row('baseband_status', 'Статус модема', f.get('baseband_status', ''),
                     'read' if f.get('baseband_status') else 'refused',
                     '' if f.get('baseband_status') else 'not_published'))
    rows.append(_row('baseband_serial', 'Серийный номер модема', f.get('baseband_serial', ''),
                     'read' if f.get('baseband_serial') else 'refused',
                     '' if f.get('baseband_serial') else 'not_published'))
    rows.append(_row('protocol', 'Версия протокола', f.get('protocol', ''), 'read' if f.get('protocol') else 'refused',
                     '' if f.get('protocol') else 'not_published'))
    group('baseband', rows)

    # ---- radio
    rows = []
    rows.append(_row('wifi', 'Адрес Wi-Fi', f.get('wifi', ''), 'read' if f.get('wifi') else 'refused',
                     '' if f.get('wifi') else 'not_published'))
    rows.append(_row('bluetooth', 'Адрес Bluetooth', f.get('bluetooth', ''), 'read' if f.get('bluetooth') else 'refused',
                     '' if f.get('bluetooth') else 'not_published'))
    rows.append(_empty('cellular_address', 'Сотовый адрес', 'not_published'))
    rows.append(_empty('wifi_module', 'Модуль Wi-Fi', 'needs_node'))
    rows.append(_empty('wireless_technology', 'Беспроводная технология', 'needs_node'))
    rows.append(_empty('wifi_serial', 'Серийный номер Wi-Fi', 'needs_node'))
    group('radio', rows)

    # ---- processor and storage
    rows = []
    rows.append(_row('cpu', 'Тип процессора', chip, 'read' if chip else 'refused',
                     '' if chip else 'not_published', note=f.get('cpu', '')))
    rows.append(_empty('cpu_cores', 'Ядра процессора', 'not_published'))
    rows.append(_empty('cpu_frequency', 'Частота процессора', 'not_published'))
    rows.append(_empty('storage_type', 'Тип накопителя', 'not_published'))
    rows.append(_row('hardware', 'Версия платы', f.get('hardware', ''), 'read' if f.get('hardware') else 'refused',
                     '' if f.get('hardware') else 'not_published'))
    rows.append(_empty('partition', 'Тип раздела', 'not_published'))
    rows.append(_empty('screen_size', 'Размер экрана', 'apple_database'))
    rows.append(_empty('screen_resolution', 'Разрешение экрана', 'apple_database'))
    group('compute', rows)

    # ---- parts
    rows = []
    rows.append(_row('proximity', 'Датчик приближения', p.get('proximity', ''),
                     'read' if p.get('proximity') else 'refused',
                     '' if p.get('proximity') else 'needs_node'))
    rows.append(_row('ambient', 'Датчик света', p.get('ambient', ''), 'read' if p.get('ambient') else 'refused',
                     '' if p.get('ambient') else 'needs_node'))
    rows.append(_row('dot_matrix', 'Dot Matrix', p.get('dot_matrix', ''), 'read' if p.get('dot_matrix') else 'refused',
                     '' if p.get('dot_matrix') else 'needs_node'))
    rows.append(_row('infrared', 'Инфракрасная камера', p.get('front_ir', ''), 'read' if p.get('front_ir') else 'refused',
                     '' if p.get('front_ir') else 'no_answer'))
    rows.append(_row('battery_serial', 'Серийный номер аккумулятора', p.get('battery', ''),
                     'read' if p.get('battery') else 'refused', '' if p.get('battery') else 'no_answer'))
    rows.append(_row('vibrator', 'Код вибромотора', p.get('vibrator', ''), 'read' if p.get('vibrator') else 'refused',
                     '' if p.get('vibrator') else 'needs_node'))
    rows.append(_row('cover', 'Код крышки', p.get('cover', ''), 'read' if p.get('cover') else 'refused',
                     '' if p.get('cover') else 'needs_node'))
    rows.append(_row('screen_serial', 'Серийный номер экрана', p.get('display', ''),
                     'read' if p.get('display') else 'refused', '' if p.get('display') else 'no_answer'))
    group('parts', rows)

    counts = {'read': 0, 'refused': 0}
    for block in out:
        for row in block['rows']:
            counts['read' if row['state'] == 'read' else 'refused'] += 1
    return {'groups': out, 'reasons': dict(REASONS), 'counts': counts}
