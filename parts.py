"""What the phone reports about its own parts, and what this program refuses to claim.

JCID and Shalou show a part as original or replaced. That verdict is not computed on
the phone: the factory value lives in the vendor's own archive, uploaded the first time
that phone connects to their service, and the verdict is their server comparing the
live serial with the archived one. This program has no such archive and cannot build
one from the phone, so it never uses the words original, genuine or non-original.

What it can do is two honest things:

  * read the serials the phone reports for its parts, over
    com.apple.mobile.diagnostics_relay, with no jailbreak, on iOS 16 and 17.0 to 17.3,
    and show them as exactly that: the serial the phone reports for this part;
  * remember what it saw the first time a phone came to the bench, and later say that a
    serial is not the one seen on this phone before, with the date. That claim is true
    and checkable.

A key that does not come back is reported as "the phone did not report it", which is a
fact about the reading, never "the part is missing".

iOS 17.4 switched MobileGestalt off and returns MobileGestaltDeprecated; that is a
state of the phone, and the page says so instead of showing an empty table.
"""

import json
import os
import plistlib

import core as c
from datetime import datetime, timezone
from pathlib import Path

# The keys the research established. A name that is wrong for a model simply does not
# come back, which is the honest outcome; nothing here is inferred from another key.
PARTS = (
    ('battery', 'BatterySerialNumber'),
    ('screen', 'PanelSerialNumber'),
    ('screen_raw', 'RawPanelSerialNumber'),
    ('screen_serial', 'ScreenSerialNumber'),
    ('coverglass', 'CoverglassSerialNumber'),
    ('front_camera', 'FrontFacingCameraModuleSerialNumber'),
    ('rear_camera', 'RearFacingCameraModuleSerialNumber'),
    ('rear_superwide', 'RearFacingSuperWideCameraModuleSerialNumber'),
    ('rear_telephoto', 'RearFacingTelephotoCameraModuleSerialNumber'),
    ('front_ir', 'FrontFacingIRCameraModuleSerialNumber'),
    ('front_ir_projector', 'FrontFacingIRStructuredLightProjectorModuleSerialNumber'),
    ('mesa', 'MesaSerialNumber'),
    ('jasper', 'JasperSerialNumber'),
    ('mlb', 'MLBSerialNumber'),
    # The identifiers the other tools show beside the part serials. Same read, same rule: a key
    # the phone does not answer is not filled in from anywhere else.
    ('wifi', 'WiFiAddress'),
    ('bluetooth', 'BluetoothAddress'),
    ('serial', 'SerialNumber'),
)

# What the tools on his bench show in a second column, and why this program cannot read it.
# These are the NAND's SysCfg values: they live on the flash chip, and the tools that display
# them read the chip with a programmer or from a dump, not from the phone over the cable.
FACTORY = (
    ('lcm', 'LCM#'),
    ('msfn', 'MSFN'),
    ('lattice', 'Lattice code'),
    ('distance', 'Distance'),
    ('radar', 'Radar'),
    ('ambient_light', 'Ambient light'),
    ('cellular', 'Cellular address'),
)
FACTORY_WHY = ('Заводское значение хранится на NAND (SysCfg): его читают программатором или из '
               'дампа, по кабелю оно недоступно.')


def factory_rows():
    """The factory column, stated rather than left blank.

    An empty cell beside a read value looks like a reading that failed. The value is not on
    the phone's own report at all, so the page says where it lives instead.
    """
    return [{'part': part, 'label': label, 'value': None, 'why': FACTORY_WHY} for part, label in FACTORY]

KEYS = tuple(key for _part, key in PARTS)
PART_OF = dict(PARTS)

# What the relay says when the phone will not answer this question at all.
DEPRECATED = 'MobileGestaltDeprecated'


def _answer(text):
    """The dictionary the relay answered with, or {} when the output is not one.

    idevicediagnostics prints an XML property list, not one key per line: the values sit
    under a "MobileGestalt" dictionary. Reading it as lines of "Key: value" found nothing
    on a phone that had answered perfectly, and the page called that phone silent.
    """
    try:
        data = plistlib.loads((text or '').encode('utf-8'))
    except Exception:  # noqa: BLE001 - anything unreadable is "no answer", not a crash
        return {}
    if not isinstance(data, dict):
        return {}
    inner = data.get('MobileGestalt')
    return inner if isinstance(inner, dict) else data


def parse(output):
    """{key: value} for the keys we asked for, with empty and non-text values dropped.

    Only a key in PARTS counts, and only a text value is a value: the relay also answers
    with Status, and a dictionary or a number under one of our keys is not a serial.
    """
    answer = _answer(output)
    values = {}
    for _part, key in PARTS:
        value = answer.get(key)
        if isinstance(value, str) and value.strip():
            # The addresses are the phone's own, in the casing its About screen shows.
            values[key] = c.mac(value) if key in ('WiFiAddress', 'BluetoothAddress') else value.strip()
    return values


def classify(output, returncode=0):
    """What one read of the phone amounts to: reported, refused, or nothing."""
    text = output or ''
    if DEPRECATED in text:
        return {'state': 'refused', 'reason': DEPRECATED, 'values': {}}
    if returncode != 0 and not parse(text):
        return {'state': 'failed', 'reason': (text.strip()[:300] or 'exit %d' % returncode), 'values': {}}
    values = parse(text)
    if not values:
        return {'state': 'empty', 'reason': '', 'values': {}}
    return {'state': 'reported', 'reason': '', 'values': values}


def rows(values):
    """One row per part the page shows, including the ones the phone did not answer."""
    out = []
    for part, key in PARTS:
        value = (values or {}).get(key, '')
        out.append({'part': part, 'key': key, 'serial': value or None,
                    'reported': bool(value)})
    return out


def compare(current, previous):
    """Per part: first sighting, unchanged, changed since a date, or not reported now.

    `previous` is {'seen': first iso date, 'last': last iso date, 'serials': {part: serial}}.
    A part with no earlier record is 'first'. A part the phone did not report now is
    'not_reported' and its earlier serial is kept, so a later visit can still compare
    against it. 'when' is the date of the visit whose serials were compared, and
    'before' is that serial, so the page can print what it changed from.
    """
    seen = (previous or {}).get('seen') or ''
    # The serials below are the ones the last visit wrote, so the date that goes with
    # them is that visit's, not the first one. Showing the first date next to a serial
    # read later would date a value that was never seen then.
    when = (previous or {}).get('last') or seen
    before = (previous or {}).get('serials') or {}
    out = {}
    for part, key in PARTS:
        now = (current or {}).get(key, '')
        then = before.get(part, '')
        if not now:
            out[part] = {'state': 'not_reported', 'seen': seen, 'when': when, 'before': then or None}
        elif not then:
            out[part] = {'state': 'first', 'seen': seen, 'when': when, 'before': None}
        elif now == then:
            out[part] = {'state': 'same', 'seen': seen, 'when': when, 'before': then}
        else:
            out[part] = {'state': 'changed', 'seen': seen, 'when': when, 'before': then}
    return out


class History:
    """First-seen serials per UDID, in one local file. Nothing leaves this machine."""

    def __init__(self, path):
        self.path = Path(path)

    def _load(self):
        try:
            data = json.loads(self.path.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            return {}
        return data if isinstance(data, dict) else {}

    def get(self, udid):
        entry = self._load().get(str(udid or '').lower())
        return entry if isinstance(entry, dict) else {}

    def record(self, udid, values, now=None):
        """Store what this phone reports now, keeping the first date it was ever seen.

        Returns the comparison the page shows. The first sighting sets the date; later
        visits update the serials so a part that changes twice is compared against the
        last visit, while the date stays the first time this phone was on the bench.
        """
        udid = str(udid or '').lower()
        stamp = (now or datetime.now(timezone.utc)).astimezone().isoformat(timespec='seconds')
        data = self._load()
        previous = data.get(udid) or {}
        result = compare(values, previous)
        serials = {part: (values or {}).get(key) for part, key in PARTS}
        merged = dict(previous.get('serials') or {})
        for part, serial in serials.items():
            if serial:
                merged[part] = serial
        entry = {'seen': previous.get('seen') or stamp, 'last': stamp, 'serials': merged}
        data[udid] = entry
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix('.tmp')
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True), encoding='utf-8')
        os.replace(tmp, self.path)
        return {'entry': entry, 'compare': result, 'first_visit': not previous}
