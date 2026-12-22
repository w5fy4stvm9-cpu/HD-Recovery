"""The NAND's own identity, as the phone on the cable reports it.

The NAND page used to answer a different question: given a part number the technician typed, what
does the workbook say that chip is. That is a lookup, and it is still there. This module answers
the other question - what does *this* phone say about the storage it carries - and it answers it
only from the phone.

The storage controller publishes its own entry in the IORegistry, and the entry is reachable over
the diagnostics relay the rest of the program already uses (`idevicediagnostics ioregentry <node>`).
Which keys that entry carries is a fact about the phone and its iOS version, not something this
program can assume: the candidate names below are tried in order, the first that answers is the
node reported, and a field the node does not carry stays empty with the keys the node does carry
printed beside it. That list is what a technician can send back so the next build asks for the
right names instead of guessing them.

Nothing here is derived from the workbook, from the model, or from the part number. A phone that
publishes nothing gets a card that says so.
"""
import plistlib

import core as c
import iornodes

# Newest first. ASPStorage is what the current iOS publishes for the storage stack; the older
# controller names are kept because a phone on an older system still answers with them.
NODES = ('ASPStorage', 'AppleANS3NVMeController', 'AppleANS2NVMeController',
         'IONVMeController', 'AppleNVMeController')

# (field, catalogue label, candidate keys). The keys are the names storage stacks use for these
# four facts; a phone that names them differently is reported through `seen` rather than guessed.
FIELDS = (
    ('vendor', 'Производитель NAND',
     ('NANDVendor', 'NAND Vendor', 'NVMe Vendor ID', 'VendorID', 'vendor-id', 'Vendor Name')),
    ('model', 'Модель NAND',
     ('NANDModel', 'NAND Model', 'NVMe Model Number', 'ModelNumber', 'model-number', 'Model')),
    ('firmware', 'Прошивка накопителя',
     ('NANDFirmware', 'NAND Firmware', 'NVMe Firmware Revision', 'FirmwareRevision',
      'firmware-version', 'Firmware Version')),
    ('serial', 'Серийный номер накопителя',
     ('NVMe Serial Number', 'SerialNumber', 'serial-number', 'NAND Serial')),
)


def values_of(raw):
    """The entry's properties, whichever shape the relay answered in."""
    if isinstance(raw, dict):
        return raw
    try:
        parsed = plistlib.loads(raw if isinstance(raw, bytes) else str(raw).encode('utf-8', 'replace'))
    except Exception:  # noqa: BLE001 - an unreadable answer is an empty one, never a guess
        return {}
    return parsed if isinstance(parsed, dict) else {}


def pick(values):
    """(rows, missing) for the four fields, from the keys this node actually carries."""
    rows, missing = [], []
    for field, label, keys in FIELDS:
        value, source = '', ''
        for key in keys:
            got = values.get(key)
            if isinstance(got, (str, int)) and str(got).strip():
                value, source = str(got).strip(), key
                break
        if value:
            rows.append({'field': field, 'label': label, 'value': value, 'source': source})
        else:
            missing.append(field)
            rows.append({'field': field, 'label': label, 'value': '', 'source': ''})
    return rows, missing


def read(root, entry=None):
    """What the phone says about its own storage, or why it said nothing."""
    entry = entry or iornodes.entry
    tried = []
    for node in NODES:
        answer = entry(root, node)
        tried.append(node)
        if answer.get('state') != 'reported':
            continue
        values = values_of(answer.get('raw') or answer.get('values') or {})
        if not values:
            continue
        rows, missing = pick(values)
        return {'state': 'reported', 'node': node, 'rows': rows, 'missing': missing,
                'seen': sorted(str(key) for key in values)[:60], 'tried': tried,
                'note': ('Значения взяты из записи самого телефона. Пустая строка значит, что '
                         'телефон этого поля не сообщает, а не что его нет.')}
    return {'state': 'absent', 'node': '', 'rows': [{'field': field, 'label': label, 'value': '',
                                                     'source': ''} for field, label, _keys in FIELDS],
            'missing': [field for field, _label, _keys in FIELDS], 'seen': [], 'tried': tried,
            'note': ('Телефон не отдал запись накопителя. Это ответ, а не сбой программы: '
                     'на этой модели и этой версии iOS он этих полей не публикует.')}
