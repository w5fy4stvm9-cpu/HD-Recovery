"""Which panic format a log is in, and what its own identifiers say.

Two formats reach the tool and they are not the same document:

  * an iBoot panic, printed by the bootloader before iOS exists: a head line
    "iBoot Panic :: d6d8d53d72d7850a:245", then Board / Chip / Build / UUID, then
    the stack frames. It carries no kernel, no panic string and no kext list.
  * an iOS panic, printed by the kernel once iOS is running: "panic(cpu 6 caller
    0x...)" with a panic string, a debugger message and the loaded kexts. That one
    is read by `panicread`.

A log that is neither says so. Nothing here is guessed into a shape it does not
have, and no address is turned into a function name: an address names a function
only with the symbol table for that exact build, which this tool does not carry.

Identifiers are shown as they arrived. Board, chip and build are compared with
each other and with the device table, and a disagreement is reported by naming
the fields that disagree. A field the table does not know is reported as unknown,
never as agreement.
"""
import re

from i18n import t

import devicenames
import devicetable
import ibootref
import panicread

# Proven: "iBoot Panic :: d6d8d53d72d7850a:245" and "iBoot Panic :224".
IBOOT_HEAD = re.compile(r'^iBoot Panic\s*::?\s*([0-9a-fA-F]*):?(\d+)?', re.M)
# Proven: "Board: d42lap:0xf", "Board 0x4 (n104ap)/Rev 0xf".
IBOOT_BOARD = re.compile(r'Board:?\s*(?:0x[0-9a-fA-F]+\s*\()?([A-Za-z][A-Za-z0-9]*ap)\)?(?::(0x[0-9a-fA-F]+))?')
IBOOT_BOARD_REV = re.compile(r'/Rev\s+(0x[0-9a-fA-F]+)')
# Proven: "Chip: 8030:0x11".
IBOOT_CHIP = re.compile(r'Chip:?\s*([0-9a-fA-F]{4})(?::(0x[0-9a-fA-F]+))?')
# Proven: "Build: RELEASE:mBoot-18000.162.10".
IBOOT_BUILD = re.compile(r'Build:\s*([A-Z]+):(\S+)')
IBOOT_UUID = re.compile(r'UUID:\s*([0-9A-Fa-f-]{8,})')
# Proven: "BUILD_TAG: iBoot-6723.0.40", "BUILD_STYLE: RELEASE".
BANNER_TAG = re.compile(r'BUILD_TAG:\s*(\S+)')
BANNER_STYLE = re.compile(r'BUILD_STYLE:\s*(\S+)')
# Proven: "USB_SERIAL_NUMBER: CPID:8030 CPRV:11 ... BDID:04 ECID:... SRNM:[...]".
BANNER_SERIAL = re.compile(r'USB_SERIAL_NUMBER:\s*(.+)$', re.M)
SERIAL_FIELD = re.compile(r'([A-Z]{2,6}):(\[[^\]]*\]|\S+)')
# A stack address as it printed: "34b4db11417aa37:411" head form and the plain
# "0xffffff8012345678" frames. Kept verbatim; never looked up.
ADDRESS_LINE = re.compile(r'^\s*(?:0x)?[0-9a-fA-F]{8,}(?::\d+)?\s*$')
# Proven: a frame that carries its own source position: "<drivers/als_eprom/als_gen_eeprom/als_gen_eeprom.c:168>".
FRAME_SOURCE = re.compile(r'<((?:drivers|lib|sys|bsd|osfmk)/[^>]+:\d+)>')


def classify(text):
    """'iboot', 'ios' or 'neither', from the literals the log prints."""
    text = text or ''
    if ibootref.code_from_text(text) is not None or IBOOT_HEAD.search(text):
        return 'iboot'
    if (panicread.PANIC_LINE.search(text) or 'panicString' in text
            or re.search(r'^\*\*\* Panic Report \*\*\*', text, re.M)):
        return 'ios'
    return 'neither'


def _rows(board):
    try:
        return devicetable.by_board(board) or []
    except Exception:
        return []


def _chip_name(chip):
    try:
        row = devicetable.chip_name(chip)
    except Exception:
        row = None
    if isinstance(row, dict) and row.get('name'):
        return row['name'], row.get('confirmed', False), row.get('source', '')
    return None, False, ''


def _product(rows):
    """The product names the table gives a board, and whether they are one."""
    names = []
    for row in rows:
        product = row.get('product_type', '')
        try:
            marketing = devicenames.marketing_name(product) or ''
        except Exception:
            marketing = ''
        names.append({'product_type': product, 'marketing': marketing,
                      'chip': row.get('chip', '')})
    return names


def identifiers(text):
    """Every identifier the log printed, exactly as printed, plus the table's reading."""
    text = text or ''
    values = {}

    board = IBOOT_BOARD.search(text)
    if board:
        values['Board'] = board.group(1)
        if board.group(2):
            values['Board rev'] = board.group(2)
    rev = IBOOT_BOARD_REV.search(text)
    if rev:
        values.setdefault('Board rev', rev.group(1))
    chip = IBOOT_CHIP.search(text)
    if chip:
        values['Chip'] = chip.group(1)
        if chip.group(2):
            values['Chip rev'] = chip.group(2)
    build = IBOOT_BUILD.search(text)
    if build:
        values['Build style'] = build.group(1)
        values['Build'] = build.group(2)
    tag = BANNER_TAG.search(text)
    if tag:
        values['Build tag'] = tag.group(1)
    style = BANNER_STYLE.search(text)
    if style:
        values.setdefault('Build style', style.group(1))
    uuid = IBOOT_UUID.search(text)
    if uuid:
        values['UUID'] = uuid.group(1)
    serial = BANNER_SERIAL.search(text)
    if serial:
        for key, value in SERIAL_FIELD.findall(serial.group(1)):
            values.setdefault(key, value.strip('[]'))
            if key == 'CPID' and 'Chip' not in values:
                values['Chip'] = value
    return values


def _conflicts(values):
    """Sentences naming the fields that do not agree. Empty when they do."""
    out = []
    board = values.get('Board')
    chip = values.get('Chip')
    rows = _rows(board) if board else []
    table_chips = {row.get('chip', '').lower() for row in rows if row.get('chip')}
    if board and not rows:
        out.append({'fields': ['Board'], 'line':
                    'Board %s is not in the device table, so no model can be named from it.' % board})
    if chip and table_chips:
        stated = '0x%04x' % int(chip, 16) if re.match(r'^[0-9a-fA-F]{4}$', chip) else chip.lower()
        if stated not in table_chips:
            out.append({'fields': ['Board', 'Chip'], 'line':
                        'Board %s belongs to chip %s in the device table, and the log says Chip %s. '
                        'Both are shown as printed; neither is treated as the right one.'
                        % (board, ', '.join(sorted(table_chips)), chip)})
    if chip and not table_chips and board:
        name, confirmed, _ = _chip_name(chip)
        if name:
            out.append({'fields': ['Board', 'Chip'], 'line':
                        'The device table has no chip for board %s, and the log says Chip %s (%s). '
                        'The two are not compared.' % (board, chip, name)})
    build = values.get('Build') or values.get('Build tag')
    if build and not re.match(r'^(mBoot|iBoot|iBEC|iBSS|LLB|BootROM)', build):
        out.append({'fields': ['Build'], 'line':
                    'Build %s is not an iBoot, mBoot, iBEC, iBSS or LLB tag, so it names no stage.' % build})
    return out


def _stacktrace(text):
    """Address lines and source frames inside the block, verbatim, in order."""
    out = []
    for line in (text or '').splitlines():
        stripped = line.strip()
        source = FRAME_SOURCE.search(stripped)
        if source:
            out.append({'kind': 'source', 'text': source.group(1)})
        elif ADDRESS_LINE.match(stripped):
            out.append({'kind': 'address', 'text': stripped})
    return out


def read(text):
    """One call: the format, what the log says about itself, and the reading.

    The `note` is the sentence the page prints. It never names a fault: an iBoot
    banner says what the phone is, and only the reference dataset may say why it
    died.
    """
    fmt = classify(text)
    if fmt == 'ios':
        parsed = panicread.with_summary(panicread.read_text(text))
        return {'format': 'ios', 'iboot': None, 'ios': parsed,
                'note': t('Паника iOS: на момент этой строки ядро работало.')}
    if fmt == 'neither':
        return {'format': 'neither', 'iboot': None, 'ios': None,
                'note': t('Этот журнал не паника iBoot и не паника iOS: в нём нет ни заголовка '
                          '«iBoot Panic», ни строки «panic(cpu ...)». Из него ничего не читается.')}
    values = identifiers(text)
    code = ibootref.code_from_text(text)
    board = values.get('Board')
    rows = _rows(board) if board else []
    products = _product(rows)
    chip = values.get('Chip')
    chip_name, chip_confirmed, chip_source = _chip_name(chip) if chip else (None, False, '')
    head = IBOOT_HEAD.search(text)
    return {
        'format': 'iboot',
        'note': t('Паника iBoot: загрузчик напечатал это до запуска iOS, поэтому здесь нет ни '
                  'ядра, ни строки паники, ни списка kext.'),
        'iboot': {
            'signature': head.group(1) if head and head.group(1) else None,
            'code_dec': code,
            'code_hex': ibootref.hex_for_display(code),
            'identifiers': values,
            'products': products,
            'chip_name': chip_name,
            'chip_name_confirmed': chip_confirmed,
            'chip_name_source': chip_source,
            'conflicts': _conflicts(values),
            'stacktrace': _stacktrace(text),
            'before_ios': True,
        },
        'ios': None,
    }
