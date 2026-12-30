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

A row that was read also names where it was read: the lockdown key, the IORegistry entry and
key, or the model table. The page used to say "lives in an IORegistry node this build does not
read" in nine rows, which was the program admitting it had not looked; those rows now carry
the value and the entry it came from, or the entry that did not answer.

The reasons are a small closed set, because they are about where a value lives, not about
this phone:

  not_published   the phone does not publish this over the cable at all;
  apple_database  Apple's own record for this serial, which a lookup service holds and the
                  phone does not carry;
  nand_syscfg     factory data on the NAND (SysCfg), read with a programmer or from a dump;
  not_in_nodes    none of the entries this build asks named it;
  not_checked     this build does not run that check at all, and prints no default for it;
  mg_closed       MobileGestalt, which iOS 17.4 closed;
  no_answer       the source answered, without this key.
"""

import devicetable
import parts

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
    ('mdm', 'MDM и управление'),
)

# The reasons, as catalogue keys.
REASONS = {
    'not_published': 'Телефон не публикует это по кабелю.',
    'apple_database': 'Запись Apple по серийному номеру, не чтение с телефона.',
    'nand_syscfg': parts.FACTORY_WHY,
    'not_in_nodes': 'Ни один узел, который спросила эта сборка, не назвал это значение.',
    'not_in_table': 'В таблице моделей нет строки для этого идентификатора.',
    'not_checked': 'Не проверено.',
    'mg_closed': 'MobileGestalt закрыт с iOS 17.4.',
    'no_answer': 'Источник ответил без этого ключа.',
    # The phone is not booted. Nothing on this page is answered in Recovery or DFU, so no row
    # is a missing value and none is a failed read: each keeps its place and says the mode it
    # needs, which is the sentence the baseband card already uses for a row it cannot measure.
    'not_in_mode': 'Недоступно в текущем режиме: этот запрос к телефону возможен только когда '
                   'он загружен и разблокирован.',
    'cable_error': 'Телефон не ответил на этот запрос по кабелю.',
    # Two sentences, because four identical paragraphs under one another is a card that looks
    # broken: the row a technician reads first says where the answer lives, and the rows under
    # it say the short reason.
    'device_profiles_where': 'Профиль управления и организация живут в списке профилей на самом '
                             'телефоне: Настройки → Основные → VPN и управление устройством. По '
                             'кабелю эта сборка список профилей не читает.',
    'device_profiles': 'Список профилей на самом телефоне; по кабелю эта сборка его не читает.',
}

# The activation states the phone answers with, as catalogue keys. A phone that answers
# something else keeps the row with that answer rather than a word this program made up.
ACTIVATION = {'Activated': 'Активирован', 'Unactivated': 'Не активирован',
              'Unactivated (device is locked)': 'Не активирован (телефон заблокирован)',
              'FactoryActivated': 'Активирован на заводе'}

# The SIM tray's own constants, as the phone prints them. A constant this table does not know
# is printed as the phone printed it, never turned into a yes or a no.
TRAY = {'kCTSIMSupportSIMTrayInsertedWithSIM': 'Вставлен, с сим-картой',
        'kCTSIMSupportSIMTrayInsertedNoSIM': 'Вставлен, без сим-карты',
        'kCTSIMSupportSIMTrayNotInserted': 'Не вставлен'}

# The SIM states the read layer answers with, as catalogue keys. A constant outside this set
# is printed exactly as the phone printed it.
SIM_STATES = ('Готова', 'Не готова', 'Нет сим-карты', 'Заблокирована PIN-кодом',
              'Заблокирована PUK-кодом', 'В чёрном списке', 'Сбой памяти сим-карты',
              'Заблокирована оператором')

# Labels that are names rather than words: they read the same in every language.
LITERAL_LABELS = {'ecid': 'ECID', 'udid': 'UDID', 'imsi': 'IMSI', 'imei1': 'IMEI 1',
                  'imei2': 'IMEI 2', 'dot_matrix': 'Dot Matrix'}

# The sentences the page writes itself, as catalogue keys: a note that is a sentence has to be
# translatable, while a note that is an identifier (the entry and key a value came from, the
# carrier's own name) is printed exactly as the phone gave it.
MODEL_NOTE = 'Свойство модели {model}, а не чтение с этого телефона.'
MODEL_AND_ANNOUNCED = 'Свойство модели {model}. Анонс: {announced}.'
TRIED_NOTE = 'Спрошены: {nodes}'
NOTES = {
    'model': MODEL_NOTE,
    'model_announced': MODEL_AND_ANNOUNCED,
    'tried': TRIED_NOTE,
    'ratio': 'Отношение ёмкости полного заряда к проектной, а не то число, которое Apple называет Maximum Capacity.',
    'cycles_entry': 'Узел AppleSmartBattery называет {entry}: в строке счётчик самой батареи.',
    'battery_max': 'Число, которое называет сам телефон: то же, что «Максимальная ёмкость» в настройках.',
    'call_function': 'TelephonyCapability: телефон поддерживает сотовую связь. Это не значит, что сим-карта активна.',
    'jailbreak': 'Чтобы увидеть джейлбрейк, программе нужно прочитать систему на самом телефоне, а по кабелю она этого не делает.',
    # The MDM card's one sentence for the customer. It names the only route there is - the
    # organization releases the device in Apple Business Manager - and nothing else, because
    # this page detects management and never removes it.
    'mdm_summary_org': 'Устройство под наблюдением организации {org}. Снять управление может только она — через Apple Business Manager. Другого пути нет.',
    'mdm_summary_supervised': 'Устройство под наблюдением (supervised). Организация указана в профиле управления на самом телефоне. Снять управление может только организация — через Apple Business Manager.',
    'mdm_summary_clear': 'По ответу телефона наблюдения нет. Профиль управления по кабелю не читается — посмотрите Настройки → Основные → VPN и управление устройством. Если профиль там есть, снять его может только организация — через Apple Business Manager.',
    'mdm_summary_unknown': 'Наблюдение прочитать не удалось, поэтому строка ничего не утверждает. Профиль управления видно на самом телефоне: Настройки → Основные → VPN и управление устройством.',
}

# The strip above the groups: the two questions a technician asks before he takes a device in.
# It reuses the sentences the cards below already write, so the strip and the card never say
# the same thing in two different ways.
PRE_INTAKE = 'Проверка перед приёмкой'
STRIP_MDM = 'MDM'
STRIP_IMEI = 'خدمة تليفوني'
STRIP_OPEN = 'Открыть карточку'
STRIP_SUPERVISED = 'Под наблюдением'
STRIP_NOT_SUPERVISED = 'Не под наблюдением'
STRIP_MOVED = 'Номер изменился'
STRIP_UNRECORDED = 'Ещё не записан'
STRIP_UNSAVED = 'Запись не сохранилась: {error}'


def _row(key, label, value='', state='read', reason='', note='', copy=True, translate=False,
         fields=None, written=False):
    # `written` marks a line this page composes from what it read - the sentence for the
    # customer - so the group's count stays a count of facts read from the phone.
    return {'key': key, 'label': label, 'value': str(value or '').strip(),
            'state': state, 'reason': reason, 'note': note, 'copy': copy,
            'translate': bool(translate), 'fields': dict(fields or {}), 'written': bool(written)}


def _empty(key, label, reason, note='', fields=None):
    return _row(key, label, '', 'refused', reason, note, fields=fields)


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


def _quiet(key, label, reason):
    """A row whose only answer is a sentence about why it is empty.

    The cell shows a dash and the sentence goes to the log: he shows this card to a customer, and
    the same paragraph on five rows of one group is the thing he has asked to have removed three
    times. The reason is not lost - it is one log line per row, named for the row.
    """
    row = _empty(key, label, reason)
    row['log_detail'] = {'nodes': '', 'reason': reason}
    return row


def _node_row(key, label, nodes, reason):
    """One row from an entry probe: the value and the entry it came from, or why none named it.

    A row that read a value keeps the entry and key in its note, so the technician can open the
    same entry himself. A row that read nothing names the entries that were asked, which is a
    different sentence from a row nobody asked about.
    """
    answer = (nodes or {}).get(key) or {}
    value = str(answer.get('value') or '').strip()
    if value:
        return _row(key, label, value, 'read', '', note=answer.get('source', ''))
    # The reason a probe reports is the page's own closed set; a probe that answers with
    # something else (a failed call, a kind of absence this page has no sentence for) falls
    # back to the row's own reason rather than printing an untranslated code.
    reported = answer.get('reason') or ''
    if reported not in REASONS:
        reported = reason
    tried = [str(name) for name in (answer.get('tried') or []) if str(name).strip()]
    if tried:
        # The nodes this build asked for are a log line, not a cell: four of these rows under one
        # another put four identical paragraphs of English node names in an Arabic card that a
        # customer reads. The row keeps a dash and the detail stays findable in the log.
        row = _empty(key, label, reported, fields={'nodes': ', '.join(tried)})
        row['log_detail'] = {'nodes': ', '.join(tried), 'reason': reported}
        return row
    return _empty(key, label, reported)


def _fact_row(key, label, value, product, announced=''):
    """A model's published fact, with the model it belongs to on the row.

    The screen reader's tool shows the same three numbers beside the readings from the phone,
    and a technician has no way to tell which of them came off the cable. The note says so.
    """
    if not value:
        return _empty(key, label, 'not_in_table', fields={'model': product or '—'})
    if announced:
        return _row(key, label, value, 'read', '', note=MODEL_AND_ANNOUNCED,
                    fields={'model': product or '—', 'announced': announced})
    return _row(key, label, value, 'read', '', note=MODEL_NOTE,
                fields={'model': product or '—'})


def _strip_cell(cid, title, word, tone, line, fields=None, target=''):
    return {'id': cid, 'title': title, 'word': word, 'tone': tone, 'line': line,
            'fields': dict(fields or {}), 'target': target}


def pre_intake(mdm=None, egypt=None):
    """The two verdicts a technician needs before he takes a device in.

    Both cells are built from what the cards below already computed, never re-derived: the
    MDM cell reads the same answers the management group reads, and the IMEI cell reads the
    record the تليفوني card keeps. Neither cell claims a check this program cannot run: the
    IMEI word is the status a technician typed, and when there is none the cell says so.
    """
    m = dict(mdm or {})
    e = dict(egypt or {})
    sup = dict(m.get('supervised') or {})
    org = dict(m.get('organization') or {})
    if sup.get('state') == 'read' and sup.get('value') == 'true':
        if org.get('state') == 'read':
            cell = _strip_cell('mdm', STRIP_MDM, STRIP_SUPERVISED, 'warn', NOTES['mdm_summary_org'],
                               {'org': org.get('value', '')}, 'mdm')
        else:
            cell = _strip_cell('mdm', STRIP_MDM, STRIP_SUPERVISED, 'warn',
                               NOTES['mdm_summary_supervised'], {}, 'mdm')
    elif sup.get('state') == 'read':
        cell = _strip_cell('mdm', STRIP_MDM, STRIP_NOT_SUPERVISED, 'idle',
                           NOTES['mdm_summary_clear'], {}, 'mdm')
    else:
        cell = _strip_cell('mdm', STRIP_MDM, 'Неизвестно', 'warn', NOTES['mdm_summary_unknown'],
                           {}, 'mdm')

    # The IMEI cell. The status is the technician's answer and the card says so; nothing here
    # can be read from a service, so a cell with no answer says it has none.
    status = str(e.get('status') or '')
    changed = bool(e.get('change'))
    if e.get('saved') is False:
        imei = _strip_cell('imei', STRIP_IMEI, 'Неизвестно', 'bad', STRIP_UNSAVED,
                           {'error': str(e.get('error') or '')[:120]}, 'egypt')
    elif changed:
        # What the rule says, and only that: the line is cut after 90 days unless the new
        # number is registered. What the handset's status bar shows when it is cut is not
        # something this program has read anywhere, so it is not predicted here.
        imei = _strip_cell('imei', STRIP_IMEI, STRIP_MOVED, 'bad',
                           'У клиента 90 дней с момента активации египетской SIM на сети, чтобы '
                           'зарегистрировать новый номер. Если новый номер не зарегистрируют, '
                           'линию отключают.', {}, 'egypt')
    elif status == 'registered':
        imei = _strip_cell('imei', STRIP_IMEI, 'Зарегистрирован', 'good',
                           'Ты поставил этот статус сам. Он не прочитан с телефона.', {}, 'egypt')
    elif status == 'unregistered':
        imei = _strip_cell('imei', STRIP_IMEI, 'Не зарегистрирован', 'bad',
                           'Ты поставил этот статус сам. Он не прочитан с телефона.', {}, 'egypt')
    elif status == 'unchecked':
        imei = _strip_cell('imei', STRIP_IMEI, 'Не проверялся', 'idle',
                           'Ты поставил этот статус сам. Он не прочитан с телефона.', {}, 'egypt')
    else:
        imei = _strip_cell('imei', STRIP_IMEI, STRIP_UNRECORDED, 'idle',
                           'Статус не записан: ты его ещё не ставил, а программа его не '
                           'запрашивает.', {}, 'egypt')
    return {'title': PRE_INTAKE, 'cells': [cell, imei], 'open': STRIP_OPEN}


def build(fields=None, model_name='', chip='', battery=None, parts=None, udid='', nodes=None,
          mdm=None, egypt=None, mode=''):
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

    product = f.get('product', '')

    # ---- identity, in the reference's order
    rows = []
    rows.append(_row('device_name', 'Имя устройства', f.get('name', ''), 'read' if f.get('name') else 'refused',
                     '' if f.get('name') else 'not_published'))
    rows.append(_row('model_name', 'Название модели', model_name or '', 'read' if model_name else 'refused',
                     '' if model_name else 'not_published'))
    rows.append(_row('serial', 'Серийный номер', f.get('serial', ''), 'read' if f.get('serial') else 'refused',
                     '' if f.get('serial') else 'not_published'))
    # The board's serial comes from MobileGestalt first, because that is the answer the parts
    # read already takes. iOS 17.4 closed that path, and the sentence the row carried after it
    # was that the value is not on the phone - which was wrong: the phone prints
    # MLBSerialNumber in its own global answer on the builds that answer it, and the cache of
    # values it has already given out can carry it too. Both are the phone's word, so the row
    # takes them in that order and names the one that answered.
    board = p.get('board', '')
    board_note = ''
    if not board and f.get('mlb_serial'):
        board = f['mlb_serial']
        board_note = 'lockdown/MLBSerialNumber'
    rows.append(_row('board_serial', 'Серийный номер платы', board, 'read' if board else 'refused',
                     '' if board else 'mg_closed', note=board_note))
    rows.append(_row('ecid', 'ECID', f.get('ecid', ''), 'read' if f.get('ecid') else 'refused',
                     '' if f.get('ecid') else 'not_published'))
    # The die's own identifier, printed beside the chip id in the same answer. On some
    # generations it is the same number as UniqueChipID and on others it is a different one,
    # so it is its own row rather than a second name for ECID.
    rows.append(_row('die_id', 'DieID', f.get('die_id', ''), 'read' if f.get('die_id') else 'refused',
                     '' if f.get('die_id') else 'no_answer', note='lockdown/DieID'))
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
    # The row says "not checked", which is what it is. It used to carry the same sentence as a
    # field the phone withholds ("the phone does not publish this over the cable"), which read as
    # a phone that had refused to answer, and a reference tool's bare "No" is a claim nothing
    # here made. The note names the check that would settle it.
    rows.append(_empty('jailbreak', 'Джейлбрейк', 'not_checked', note=NOTES['jailbreak']))

    rows.append(_row('product', 'Идентификатор модели', product, 'read' if product else 'refused',
                     '' if product else 'not_published'))
    # The build beside the version, and the domain the version came from when the global answer
    # carried no separator: the row never rebuilds the number, it names where it was read.
    note = ('(%s)' % f.get('build')) if f.get('build') else ''
    if f.get('version_source'):
        note = (note + ' · ' + f['version_source']).strip()
    rows.append(_row('firmware', 'Версия iOS', f.get('version', ''), 'read' if f.get('version') else 'refused',
                     '' if f.get('version') else 'not_published', note=note))
    # The bootloader's own version, which the phone prints as FirmwareVersion (iBoot-7459.140.15)
    # and which is a different fact from the iOS version above it: a phone restored to the same
    # iOS can carry a different iBoot, and a chain-of-trust question is answered by this one.
    rows.append(_row('iboot', 'Версия iBoot', f.get('iboot', ''), 'read' if f.get('iboot') else 'refused',
                     '' if f.get('iboot') else 'no_answer', note='lockdown/FirmwareVersion'))
    rows.append(_row('model_number', 'Номер модели', f.get('model_number', ''), 'read' if f.get('model_number') else 'refused',
                     '' if f.get('model_number') else 'not_published'))
    # RegionInfo is the region the phone was sold in, and the card has always shown it under
    # that name. The locale region is a different fact and has its own row in the dates group.
    rows.append(_row('sales_region', 'Регион продажи', f.get('region', ''), 'read' if f.get('region') else 'refused',
                     '' if f.get('region') else 'not_published'))
    group('identity', rows)

    # ---- dates
    facts = devicetable.facts(product) or {}
    rows = []
    rows.append(_fact_row('release_date', 'Дата выпуска', facts.get('released', ''), product,
                          facts.get('announced', '')))
    rows.append(_empty('manufacture_date', 'Дата производства', 'apple_database'))
    rows.append(_empty('retail_unit', 'Розничная единица', 'apple_database'))
    rows.append(_row('timezone', 'Часовой пояс', f.get('timezone', ''), 'read' if f.get('timezone') else 'refused',
                     '' if f.get('timezone') else 'not_published'))
    # The phone's own locale, which is what its settings screen calls the region: en_EG on a
    # phone set to Egypt, while the model number still says the Canadian VC/A it was sold as.
    rows.append(_row('region', 'Регион', f.get('locale', ''), 'read' if f.get('locale') else 'refused',
                     '' if f.get('locale') else 'no_answer', note='lockdown/Locale'))
    rows.append(_empty('hour_format', '24-часовой формат', 'not_published'))
    group('dates', rows)

    # ---- battery
    rows = []
    cycles = b.get('cycle_count')
    entry = b.get('cycle_count_entry')
    note = b.get('cycle_source', '')
    fields = {}
    # Two counters on one phone: the pack's own BatteryData, which is the cell's gauge and what
    # the phone's battery screen shows, and the entry's top level. The row leads with the
    # battery's own count and names the other one, because a technician comparing this page
    # with another tool needs to see that the two numbers exist, not just the one this program
    # happened to read first.
    if cycles is not None and entry is not None:
        try:
            differs = int(entry) != int(cycles)
        except (TypeError, ValueError):
            differs = str(entry) != str(cycles)
        if differs:
            note = NOTES['cycles_entry']
            fields = {'entry': entry}
    rows.append(_row('cycles', 'Циклы заряда', '' if cycles is None else str(cycles),
                     'read' if cycles is not None else 'refused',
                     '' if cycles is not None else 'no_answer', note=note, fields=fields))
    rows.append(_row('charge', 'Остаток заряда', (str(f.get('battery', '')) + '%') if f.get('battery') else '',
                     'read' if f.get('battery') else 'refused', '' if f.get('battery') else 'no_answer'))
    ratio = b.get('capacity_ratio')
    rows.append(_row('battery_life', 'Ресурс аккумулятора', (str(ratio) + '%') if ratio is not None else '',
                     'read' if ratio is not None else 'refused', '' if ratio is not None else 'no_answer',
                     note=NOTES['ratio'] if ratio is not None else ''))
    # The number the phone itself calls the battery's health, which is the number Settings shows
    # and the number a reference tool quotes as Battery Life. It is beside the ratio above and
    # not instead of it: one is the phone's own percentage, the other is the arithmetic on the
    # two capacities, and they can disagree on the same battery.
    maxpct = b.get('max_capacity_percent')
    rows.append(_row('battery_max', 'Максимальная ёмкость', (str(maxpct) + '%') if maxpct is not None else '',
                     'read' if maxpct is not None else 'refused', '' if maxpct is not None else 'no_answer',
                     note=NOTES['battery_max'] if maxpct is not None else ''))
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
    # The status comes back from the read as a catalogue key, so the page translates it here
    # like every other word: a constant the table does not know is printed as the phone said it.
    rows.append(_row('sim_status', 'Статус сим-карты', f.get('sim_status', ''), 'read' if f.get('sim_status') else 'refused',
                     '' if f.get('sim_status') else 'not_published', note=f.get('sim_status_code', ''),
                     translate=str(f.get('sim_status', '')) in SIM_STATES))
    # The tray's own constant, in the phone's words. The reference tool prints a bare Yes for it;
    # a word this program did not read is a word it does not print, so the row shows the constant
    # translated when the table knows it and exactly as the phone printed it when it does not.
    tray = str(f.get('sim_tray', '') or '').strip()
    if tray:
        rows.append(_row('sim_tray', 'Статус лотка SIM', TRAY.get(tray, tray), 'read', '',
                         note='lockdown/SIMTrayStatus', translate=tray in TRAY))
    else:
        rows.append(_empty('sim_tray', 'Статус лотка SIM', 'no_answer'))
    # TelephonyCapability says the hardware supports a cellular radio. It does not say the SIM
    # is provisioned or that the phone can place a call, so the row is named for what it is.
    telephony = str(f.get('telephony', '') or '').strip().lower()
    if telephony in ('true', 'false'):
        rows.append(_row('call_function', 'Функция звонка', 'Да' if telephony == 'true' else 'Нет',
                         'read', '', translate=True,
                         note=NOTES['call_function']))
    else:
        rows.append(_empty('call_function', 'Функция звонка', 'no_answer'))
    rows.append(_row('imsi', 'IMSI', f.get('imsi', ''), 'read' if f.get('imsi') else 'refused',
                     '' if f.get('imsi') else 'no_answer', note='lockdown/InternationalMobileSubscriberIdentity'))
    group('sim', rows)

    # ---- baseband
    rows = []
    rows.append(_row('baseband_version', 'Версия модема', f.get('baseband', ''), 'read' if f.get('baseband') else 'refused',
                     '' if f.get('baseband') else 'not_published'))
    rows.append(_row('baseband_activation', 'Версия активации модема', f.get('baseband_activation', ''),
                     'read' if f.get('baseband_activation') else 'refused',
                     '' if f.get('baseband_activation') else 'no_answer'))
    rows.append(_row('baseband_status', 'Статус модема', f.get('baseband_status', ''),
                     'read' if f.get('baseband_status') else 'refused',
                     '' if f.get('baseband_status') else 'not_published'))
    rows.append(_row('baseband_serial', 'Серийный номер модема', f.get('baseband_serial', ''),
                     'read' if f.get('baseband_serial') else 'refused',
                     '' if f.get('baseband_serial') else 'not_published'))
    rows.append(_row('protocol', 'Версия протокола', f.get('protocol', ''), 'read' if f.get('protocol') else 'refused',
                     '' if f.get('protocol') else 'no_answer'))
    group('baseband', rows)

    # ---- radio
    rows = []
    rows.append(_row('wifi', 'Адрес Wi-Fi', f.get('wifi', ''), 'read' if f.get('wifi') else 'refused',
                     '' if f.get('wifi') else 'not_published'))
    rows.append(_row('bluetooth', 'Адрес Bluetooth', f.get('bluetooth', ''), 'read' if f.get('bluetooth') else 'refused',
                     '' if f.get('bluetooth') else 'not_published'))
    rows.append(_empty('cellular_address', 'Сотовый адрес', 'not_published'))
    rows.append(_node_row('wifi_module', 'Модуль Wi-Fi', nodes, 'not_in_nodes'))
    # The radio the phone is registered on, as the phone names it: a CoreTelephony constant such
    # as kCTWirelessTechnologyLTE, printed as it came rather than turned into "4G".
    rows.append(_row('wireless_technology', 'Беспроводная технология', f.get('wireless_technology', ''),
                     'read' if f.get('wireless_technology') else 'refused',
                     '' if f.get('wireless_technology') else 'no_answer',
                     note='lockdown/ActiveWirelessTechnology'))
    # The wireless module's board serial, which the phone prints in its global answer as
    # WirelessBoardSerialNumber. The row said this value lives only on the NAND, which was
    # wrong on every build that prints the key; the NAND sentence is now the answer only when
    # the phone did not print it and no node named it either.
    if f.get('wifi_serial'):
        rows.append(_row('wifi_serial', 'Серийный номер Wi-Fi', f['wifi_serial'], 'read', '',
                         note='lockdown/WirelessBoardSerialNumber'))
    else:
        rows.append(_node_row('wifi_serial', 'Серийный номер Wi-Fi', nodes, 'nand_syscfg'))
    group('radio', rows)

    # ---- processor and storage
    rows = []
    rows.append(_row('cpu', 'Тип процессора', chip, 'read' if chip else 'refused',
                     '' if chip else 'not_published', note=f.get('cpu', '')))
    rows.append(_empty('cpu_cores', 'Ядра процессора', 'not_published'))
    rows.append(_empty('cpu_frequency', 'Частота процессора', 'not_published'))
    rows.append(_node_row('storage_type', 'Тип накопителя', nodes, 'nand_syscfg'))
    # Two identifiers the reference dialog keeps apart and this page had merged: HardwareModel
    # is the board's own name (D53gAP), and the version beside it is the SoC's chip id, which
    # every other tool prints as the hex CPID (0x8101 on this model). One row carried both, so
    # the row said "hardware version" over a board name.
    rows.append(_row('hardware_model', 'Модель платы', f.get('hardware', ''), 'read' if f.get('hardware') else 'refused',
                     '' if f.get('hardware') else 'not_published'))
    rows.append(_row('hardware_version', 'Версия платы', f.get('hardware_version', ''),
                     'read' if f.get('hardware_version') else 'refused',
                     '' if f.get('hardware_version') else 'no_answer', note='lockdown/ChipID'))
    # HardwarePlatform is the chip family the board was built on (t8030, s8003), which the
    # reference dialog shows beside the board name and this page read and then did not print.
    rows.append(_row('platform', 'Платформа процессора', f.get('hardware_platform', ''),
                     'read' if f.get('hardware_platform') else 'refused',
                     '' if f.get('hardware_platform') else 'no_answer',
                     note='lockdown/HardwarePlatform'))
    rows.append(_row('partition', 'Тип раздела', f.get('partition', ''), 'read' if f.get('partition') else 'refused',
                     '' if f.get('partition') else 'no_answer', note='lockdown/PartitionType'))
    rows.append(_fact_row('screen_size', 'Размер экрана',
                          (facts.get('screen_inches', '') + '"') if facts.get('screen_inches') else '',
                          product))
    rows.append(_fact_row('screen_resolution', 'Разрешение экрана', facts.get('resolution', ''), product))
    group('compute', rows)

    # ---- parts
    rows = []
    rows.append(_node_row('proximity', 'Датчик приближения', nodes, 'not_in_nodes'))
    rows.append(_node_row('ambient', 'Датчик света', nodes, 'not_in_nodes'))
    rows.append(_node_row('dot_matrix', 'Dot Matrix', nodes, 'not_in_nodes'))
    rows.append(_node_row('front_ir', 'Инфракрасная камера', nodes, 'not_in_nodes'))
    rows.append(_row('battery_serial', 'Серийный номер аккумулятора', p.get('battery', ''),
                     'read' if p.get('battery') else 'refused', '' if p.get('battery') else 'no_answer'))
    rows.append(_node_row('vibrator', 'Код вибромотора', nodes, 'not_in_nodes'))
    rows.append(_node_row('cover', 'Код крышки', nodes, 'not_in_nodes'))
    rows.append(_row('screen_serial', 'Серийный номер экрана', p.get('display', ''),
                     'read' if p.get('display') else 'refused', '' if p.get('display') else 'no_answer'))
    group('parts', rows)

    # ---- MDM and management. Detection and evidence only: every row here is something the
    # phone answered, and the card never removes, defeats or works around an enrollment. The
    # one sentence for the customer names the only route there is - the organization releases
    # the device in Apple Business Manager - and stops there.
    m = dict(mdm or {})
    sup = dict(m.get('supervised') or {})
    org = dict(m.get('organization') or {})
    orgid = dict(m.get('organization_id') or {})
    enrol = dict(m.get('enrollment_id') or {})
    rows = []
    if sup.get('state') == 'read':
        rows.append(_row('mdm_supervised', 'Наблюдение (supervised)',
                         'Да' if sup.get('value') == 'true' else 'Нет', 'read', '',
                         note=sup.get('source', ''), translate=True))
    else:
        rows.append(_empty('mdm_supervised', 'Наблюдение (supervised)',
                           'cable_error' if sup.get('state') == 'failed' else 'no_answer',
                           note=sup.get('source', '')))
    if enrol.get('state') == 'read':
        rows.append(_row('mdm_enrolled', 'Регистрация в MDM', 'Да', 'read', '',
                         note=enrol.get('source', ''), translate=True))
        rows.append(_row('mdm_enrollment_id', 'Идентификатор регистрации', enrol.get('value', ''),
                         'read', '', note=enrol.get('source', '')))
    else:
        # No enrollment id on the phone is not "not enrolled": a management profile can be
        # installed without one, and the profile list is the answer this build cannot read.
        rows.append(_quiet('mdm_enrolled', 'Регистрация в MDM', 'device_profiles_where'))
        rows.append(_quiet('mdm_enrollment_id', 'Идентификатор регистрации', 'device_profiles'))
    if org.get('state') == 'read':
        rows.append(_row('mdm_organization', 'Организация', org.get('value', ''), 'read', '',
                         note=org.get('source', '')))
    else:
        rows.append(_quiet('mdm_organization', 'Организация', 'device_profiles'))
    if orgid.get('state') == 'read':
        rows.append(_row('mdm_organization_id', 'Идентификатор организации', orgid.get('value', ''),
                         'read', '', note=orgid.get('source', '')))
    else:
        rows.append(_quiet('mdm_organization_id', 'Идентификатор организации', 'device_profiles'))
    if sup.get('state') == 'read' and sup.get('value') == 'true':
        if org.get('state') == 'read':
            summary, summary_fields = NOTES['mdm_summary_org'], {'org': org.get('value', '')}
        else:
            summary, summary_fields = NOTES['mdm_summary_supervised'], {}
    elif sup.get('state') == 'read':
        summary, summary_fields = NOTES['mdm_summary_clear'], {}
    else:
        summary, summary_fields = NOTES['mdm_summary_unknown'], {}
    rows.append(_row('mdm_summary', 'Строка для клиента', summary, 'read', '',
                     translate=True, fields=summary_fields, written=True))
    group('mdm', rows)

    if mode and mode != 'booted':
        # A phone in Recovery or DFU has no lockdown to answer any of this. The page keeps every
        # row and its label, so the technician sees the shape of what he will get back when the
        # phone boots, and each row says the mode it needs instead of reading as a value the
        # phone refused to give.
        for block in out:
            for row in block['rows']:
                row.update({'state': 'refused', 'value': '', 'note': '', 'reason': 'not_in_mode',
                            'fields': {'mode': mode}, 'written': False})

    counts = {'read': 0, 'refused': 0}
    for block in out:
        for row in block['rows']:
            if row.get('written'):
                continue
            counts['read' if row['state'] == 'read' else 'refused'] += 1
    return {'groups': out, 'reasons': dict(REASONS), 'counts': counts,
            'pre_intake': pre_intake(mdm=mdm, egypt=egypt)}
