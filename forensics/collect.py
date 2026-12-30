"""Stage one: the snapshot of a device that is plugged in and in the operator's hands.

Five reads, each one written to a file before it is parsed, so the raw answer survives even when
the parser is wrong:

  device        the identifiers the phone prints about itself (lockdown, or the bootloader when
                the phone is not booted), plus the marketing name from the local table
  pairing       whether this computer holds a valid pairing record for it - `validate` only,
                never `pair`: pairing is a write, and a write is not stage one
  applications  the installed applications, bundle id and version, as the app lister prints them
  storage       the capacity and free-space keys from com.apple.disk_usage, in bytes
  battery       the charge keys from com.apple.mobile.battery, and the battery's own numbers from
                the AppleSmartBattery entry when the relay answers it

What this module will not do, by construction rather than by care: nothing is written to the
device (the runner refuses anything outside policy.ALLOWED), nothing leaves the machine (no
socket, no HTTP, no telemetry - test_forensics asserts the package imports none of them), and
no read touches activation, locks, accounts or another person's data. The fields it asks for
are named one by one; it does not pull a domain wholesale to see what is in it.

Failure is a state, not an exception. A phone that is not there, that is locked, that has not
trusted the computer, that is in recovery mode, that is missing a tool, or that drops off USB
half way through leaves a snapshot marked partial with the reason, and every section it did not
reach says which of those it was.
"""
import hashlib
import json
import platform
import re
import sys
from pathlib import Path

import forensics.model as model
import forensics.policy as policy
from forensics.runner import Runner, answer_lines, ids

# The keys read from the global lockdown answer, in report order, with the label the report
# prints. A key the phone does not carry is reported as not returned, never as empty.
IDENTITY_KEYS = (
    ('model', 'device.model', 'ProductType'),
    ('model_number', 'device.model_number', 'ModelNumber'),
    ('serial', 'device.serial', 'SerialNumber'),
    ('udid', 'device.udid', 'UniqueDeviceID'),
    ('ecid', 'device.ecid', 'UniqueChipID'),
    ('ios_version', 'device.ios_version', 'ProductVersion'),
    ('build', 'device.build', 'BuildVersion'),
    ('board', 'device.board', 'HardwareModel'),
    ('device_name', 'device.name', 'DeviceName'),
    ('device_class', 'device.class', 'DeviceClass'),
    ('cpu_arch', 'device.cpu_arch', 'CPUArchitecture'),
)

# The bootloader's own names for the same facts, for a phone that is not booted.
BOOTLOADER_KEYS = (
    ('serial', 'device.serial', 'SRNM'),
    ('ecid', 'device.ecid', 'ECID'),
    ('model', 'device.model', 'PRODUCT'),
    ('board', 'device.board', 'MODEL'),
    ('mode_word', 'device.mode', 'MODE'),
)

STORAGE_KEYS = ('TotalDataCapacity', 'TotalDataAvailable', 'TotalDiskCapacity', 'AmountDataAvailable')
BATTERY_KEYS = ('BatteryCurrentCapacity', 'BatteryIsCharging', 'ExternalConnected',
                'ExternalChargeCapable', 'FullyCharged')
BATTERY_ENTRY = 'AppleSmartBattery'

# The two sentences a lockdown refusal is recognised by. They are the phone's own words, and
# they are the difference between "locked" (unlock it and run again) and "not trusted" (tap
# Trust) - two different things for the operator to do, so they are two different states.
LOCKED_WORDS = ('passcode', 'locked', 'PasswordProtected')
TRUST_WORDS = ('not trusted', 'trust', 'PairingDialogResponsePending', 'InvalidHostID')
LOCKDOWN_CODE = re.compile(r'lockdownd\s+error\s+(\d+)|Error\s+Code[: ]+(\d+)', re.I)


def tool_info():
    """What produced this document, as far as the build can say.

    The app version comes from core, which is the one place it is written down; the engine
    commit is the revision the payload was built from, also from core. Nothing here is read
    from the network or from the clock.
    """
    info = {'name': 'HD Recovery', 'format': model.FORMAT, 'python': platform.python_version(),
            'platform': sys.platform}
    try:
        import core as c
        info['version'] = getattr(c, 'VERSION', '')
        info['engine_commit'] = getattr(c, 'COMMIT', '')
    except Exception:  # noqa: BLE001 - a snapshot without core still has its own version
        info['version'] = ''
        info['engine_commit'] = ''
    return info


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _human_bytes(value):
    """`1234 bytes (1.2 kB)`: the exact number first, because a report is not a screen."""
    try:
        number = int(value)
    except (TypeError, ValueError):
        return str(value)
    for unit, size in (('TiB', 1 << 40), ('GiB', 1 << 30), ('MiB', 1 << 20), ('KiB', 1 << 10)):
        if number >= size:
            return '{:,} bytes ({:.1f} {})'.format(number, number / float(size), unit)
    return '{:,} bytes'.format(number)


def _field(name, label, value='', state=model.NOT_COLLECTED, reason='', detail='', source=''):
    return model.Field(name=name, label=label, value='' if value is None else str(value),
                       state=state, reason=reason, detail=detail, source=source)


class Collector:
    """One collection run. Holds the folder, the runner, and whether the phone is still there."""

    def __init__(self, folder, runner, evidence):
        self.folder = Path(folder)
        self.evidence = evidence
        self.runner = runner
        self.lost = ''
        self.udid = ''

    # -- files -----------------------------------------------------------------------
    def write(self, ident, kind, text, source, extension='txt'):
        """Write one artefact and hash the bytes that landed on disk."""
        target = self.folder / 'evidence' / ('%s.%s' % (ident, extension))
        target.parent.mkdir(parents=True, exist_ok=True)
        data = text.encode('utf-8') if isinstance(text, str) else bytes(text)
        target.write_bytes(data)
        artifact = model.Artifact(id=ident, path=str(target.relative_to(self.folder)).replace('\\', '/'),
                                  kind=kind, sha256=_sha(data), byte_size=len(data),
                                  collected_at=model.now(), source=source)
        return self.evidence.add_artifact(artifact)

    def raw(self, ident, answer, kind='raw'):
        """The tool's own output, exactly as it came, as an artefact."""
        return self.write(ident, kind, answer.text, answer.argv())

    def structured(self, ident, payload, source):
        return self.write(ident, 'structured', json.dumps(payload, indent=2, sort_keys=True) + '\n',
                          source, extension='json')

    # -- the reads -------------------------------------------------------------------
    def read(self, tool, args, ident, kind='raw'):
        """One approved read, its raw answer written, and the Answer handed back."""
        answer = self.runner.read(tool, args)
        if not answer.error:
            self.raw(ident, answer, kind)
        if answer.reason == 'disconnected':
            self.lost = self.lost or 'disconnected'
        return answer

    def unreached(self, section, reason=None):
        """Mark a section with the reason it was not read, without asking the phone."""
        section.state = model.NOT_COLLECTED
        section.reason = reason or self.lost or 'tool-failed'
        return section

    # -- device ----------------------------------------------------------------------
    def device(self):
        section = self.evidence.section('device')
        section.title = 'device'
        listing = self.runner.read('idevice_id', ('-l',))
        if listing.reason == 'tool-missing':
            # A payload without the device lister cannot even say whether a phone is there, and
            # that is a different sentence from "no phone answered".
            self.raw('idevice-id-list', listing)
            section.state, section.reason = model.NOT_COLLECTED, 'tool-missing'
            self.evidence.mark_partial('tool-missing', listing.error)
            return section
        if listing.error:
            # No listing at all: the phone may still be there, in a bootloader mode.
            self.raw('idevice-id-list', listing)
            return self.bootloader_identity(section, listing)
        self.raw('idevice-id-list', listing)
        found = ids(listing.text)
        if len(found) > 1:
            section.state, section.reason = model.NOT_COLLECTED, 'multiple-devices'
            self.evidence.mark_partial('multiple-devices',
                                       'more than one device answered: %d' % len(found))
            return section
        if not found:
            return self.bootloader_identity(section, listing)
        self.udid = found[0]
        self.evidence.device['udid'] = self.udid
        return self.lockdown_identity(section)

    def lockdown_identity(self, section):
        answer = self.read('ideviceinfo', ('-u', self.udid), 'ideviceinfo-global')
        section.source = answer.argv()
        if answer.error:
            section.state = model.NOT_COLLECTED
            section.reason = _refusal(answer)
            self.evidence.mark_partial(section.reason, answer.error)
            return section
        lines = answer_lines(answer.text)
        # The model number and the marketing name are not always in the global answer; the
        # cache domain keeps the phone's own copy, and it is asked once, only when needed.
        if not lines.get('ModelNumber'):
            extra = self.reader('ideviceinfo', ('-u', self.udid, '-q', 'com.apple.mobile.lockdown_cache'),
                                'ideviceinfo-lockdown-cache')
            if not extra.error:
                cached = answer_lines(extra.text)
                for key in ('ModelNumber', 'SerialNumber', 'ProductVersion', 'BuildVersion'):
                    if not lines.get(key) and cached.get(key):
                        lines[key] = cached[key]
        for name, label, key in IDENTITY_KEYS:
            value = lines.get(key, '')
            if name == 'ecid' and value:
                value = _ecid(value)
            if value:
                section.add(_field(name, label, value, model.COLLECTED, source='ideviceinfo · %s' % key))
            else:
                section.add(_field(name, label, '', model.NOT_COLLECTED, 'key-not-returned',
                                   source='ideviceinfo · %s' % key))
        name = _marketing_name(lines.get('ProductType', ''))
        if name:
            section.add(_field('marketing_name', 'device.marketing_name', name, model.COLLECTED,
                               source='local table (device_names.json)'))
        mode = _field('mode', 'device.mode', 'normal', model.COLLECTED, source='idevice_id -l')
        section.add(mode)
        section.state = model.COLLECTED
        self.evidence.device.update({'model': lines.get('ProductType', ''),
                                     'serial': lines.get('SerialNumber', ''),
                                     'mode': 'normal'})
        self.structured('identity', {'device': dict(self.evidence.device),
                                     'fields': {f.name: f.value for f in section.fields}},
                        'parsed from ideviceinfo')
        return section

    def bootloader_identity(self, section, listing):
        """The identifiers a phone in recovery or DFU prints, when lockdown is not reachable."""
        answer = self.runner.read('irecovery', ('-q',))
        self.raw('irecovery-query', answer)
        if answer.error or not answer.text.strip():
            section.state, section.reason = model.NOT_COLLECTED, 'device-absent'
            section.source = answer.argv()
            self.evidence.mark_partial('device-absent',
                                       'no device answered on USB (%s)' % (listing.error or 'no UDID'))
            return section
        lines = answer_lines(answer.text)
        for name, label, key in BOOTLOADER_KEYS:
            value = lines.get(key, '')
            if name == 'ecid' and value:
                value = _ecid(value)
            if value:
                section.add(_field(name, label, value, model.COLLECTED,
                                   source='irecovery · %s' % key))
            else:
                section.add(_field(name, label, '', model.NOT_COLLECTED, 'key-not-returned',
                                   source='irecovery · %s' % key))
        mode = (lines.get('MODE') or 'recovery').strip().lower()
        section.add(_field('mode', 'device.mode', mode, model.COLLECTED, source='irecovery -q MODE'))
        section.state = model.COLLECTED
        self.evidence.device.update({'model': lines.get('PRODUCT', ''),
                                     'serial': lines.get('SRNM', ''), 'mode': mode})
        return section

    def reader(self, tool, args, ident):
        """A read that is only taken when it is needed, with its answer kept when it is."""
        answer = self.runner.read(tool, args)
        if not answer.error:
            self.raw(ident, answer)
        if answer.reason == 'disconnected':
            self.lost = self.lost or 'disconnected'
        return answer

    # -- pairing ---------------------------------------------------------------------
    def pairing(self):
        section = self.evidence.section('pairing')
        section.title = 'pairing'
        if not self.udid:
            return self.unreached(section, 'wrong-mode' if self.lost == '' else None)
        if not self.runner.available('idevicepair'):
            # The payload carries no idevicepair, and the pairing record can still be answered:
            # lockdownd only answers a host whose pairing record it holds, so the identity read
            # that already succeeded is the proof. It is reported as what it is - derived from
            # the lockdown answer - and not as a validation this run did not make.
            section.add(_field('paired', 'pairing.paired', 'yes', model.COLLECTED,
                               source='derived: lockdown answered for this device'))
            section.notes.append('the engine payload carries no idevicepair, so the pairing '
                                 'record was not validated directly; the device answering '
                                 'lockdown is what shows this host holds one')
            section.state = model.COLLECTED
            return section
        answer = self.read('idevicepair', ('-u', self.udid, 'validate'), 'idevicepair-validate')
        section.source = answer.argv()
        if answer.error:
            section.state = model.NOT_COLLECTED
            section.reason = _refusal(answer)
            return section
        section.add(_field('paired', 'pairing.paired', 'yes', model.COLLECTED,
                           source='idevicepair · validate', detail=(answer.text or '').strip()[:300]))
        section.state = model.COLLECTED
        return section

    # -- applications ----------------------------------------------------------------
    def applications(self):
        section = self.evidence.section('applications')
        section.title = 'applications'
        if not self.udid:
            return self.unreached(section, 'wrong-mode' if self.lost == '' else None)
        if not self.runner.available('ideviceinstaller'):
            section.state, section.reason = model.NOT_COLLECTED, 'tool-missing'
            section.notes.append('the engine payload carries no ideviceinstaller, so the '
                                 'application list was not read')
            return section
        answer = self.read('ideviceinstaller', ('-u', self.udid, '-l'), 'ideviceinstaller-list')
        section.source = answer.argv()
        if answer.error:
            section.state = model.NOT_COLLECTED
            section.reason = _refusal(answer)
            return section
        total, rows = parse_apps(answer.text)
        section.table = model.Table(columns=['applications.bundle', 'applications.version',
                                             'applications.name'], rows=rows, reported_total=total)
        if total is not None and total != len(rows):
            section.notes.append('the tool reported %d applications and %d lines were readable'
                                 % (total, len(rows)))
        section.add(_field('count', 'applications.count', str(len(rows)), model.COLLECTED,
                           source='ideviceinstaller · -l'))
        section.state = model.COLLECTED
        self.structured('applications', {'reported_total': total,
                                         'rows': [dict(zip(('bundle_id', 'version', 'name'), row))
                                                  for row in rows]}, answer.argv())
        return section

    # -- storage ---------------------------------------------------------------------
    def storage(self):
        section = self.evidence.section('storage')
        section.title = 'storage'
        if not self.udid:
            return self.unreached(section, 'wrong-mode' if self.lost == '' else None)
        answer = self.read('ideviceinfo', ('-u', self.udid, '-q', 'com.apple.disk_usage'),
                           'ideviceinfo-disk-usage')
        section.source = answer.argv()
        if answer.error:
            section.state = model.NOT_COLLECTED
            section.reason = _refusal(answer)
            return section
        lines = answer_lines(answer.text)
        for key in STORAGE_KEYS:
            value = lines.get(key, '')
            label = 'storage.%s' % _snake(key)
            if value and re.fullmatch(r'\d+', value.strip()):
                section.add(_field(_snake(key), label, _human_bytes(value), model.COLLECTED,
                                   source='com.apple.disk_usage · %s' % key))
            else:
                section.add(_field(_snake(key), label, '', model.NOT_COLLECTED, 'key-not-returned',
                                   source='com.apple.disk_usage · %s' % key))
        section.state = model.COLLECTED if section.collected_fields() else model.NOT_COLLECTED
        if section.state != model.COLLECTED:
            section.reason = 'key-not-returned'
        self.structured('storage', {key: lines.get(key, '') for key in STORAGE_KEYS}, answer.argv())
        return section

    # -- battery ---------------------------------------------------------------------
    def battery(self):
        section = self.evidence.section('battery')
        section.title = 'battery'
        if not self.udid:
            return self.unreached(section, 'wrong-mode' if self.lost == '' else None)
        answer = self.read('ideviceinfo', ('-u', self.udid, '-q', 'com.apple.mobile.battery'),
                           'ideviceinfo-battery')
        section.source = answer.argv()
        lines = answer_lines(answer.text) if not answer.error else {}
        for key in BATTERY_KEYS:
            value = lines.get(key, '')
            label = 'battery.%s' % _snake(key)
            if value:
                section.add(_field(_snake(key), label, value, model.COLLECTED,
                                   source='com.apple.mobile.battery · %s' % key))
            else:
                section.add(_field(_snake(key), label, '', model.NOT_COLLECTED,
                                   'key-not-returned' if not answer.error else _refusal(answer),
                                   source='com.apple.mobile.battery · %s' % key))
        self._battery_gauge(section)
        section.state = model.COLLECTED if section.collected_fields() else model.NOT_COLLECTED
        if section.state != model.COLLECTED:
            section.reason = _refusal(answer) if answer.error else 'key-not-returned'
        self.structured('battery', {key: lines.get(key, '') for key in BATTERY_KEYS}, answer.argv())
        return section

    def _battery_gauge(self, section):
        """The battery's own numbers from the IORegistry entry, when the relay answers it.

        The parse is `gauge.parse`, which already refuses a percentage as a capacity and keeps
        the path each number was found at; the read itself goes through the same allowlist as
        everything else. A relay that does not answer is one note on the section, not a
        failure of the snapshot: the charge keys above are the primary answer.
        """
        if not self.runner.available('idevicediagnostics'):
            section.notes.append('the engine payload carries no idevicediagnostics, so the '
                                 'battery entry was not read')
            return
        answer = self.read('idevicediagnostics', ('-u', self.udid, 'ioregentry', BATTERY_ENTRY),
                           'idevicediagnostics-battery-entry')
        if answer.error:
            section.notes.append('the battery entry was not read: %s' % answer.error[:200])
            return
        try:
            import gauge
            values = gauge.parse(answer.text)
        except Exception as error:  # noqa: BLE001 - an unreadable entry is a note, not a crash
            section.notes.append('the battery entry could not be parsed: %s' % str(error)[:200])
            return
        if not values:
            section.notes.append('the relay answered without the battery counters')
            return
        wanted = (('cycle_count', 'battery.cycle_count', ''),
                  ('design_capacity', 'battery.design_capacity', ' mAh'),
                  ('full_charge_capacity', 'battery.full_charge_capacity', ' mAh'),
                  ('capacity_ratio', 'battery.capacity_ratio', '%'),
                  ('temperature', 'battery.temperature', ''),
                  ('battery_serial', 'battery.serial', ''))
        for name, label, unit in wanted:
            value = values.get(name)
            if value in (None, ''):
                continue
            section.add(_field(name, label, '%s%s' % (value, unit), model.COLLECTED,
                               source='idevicediagnostics · %s' % (values.get('keys') or {}).get(name, BATTERY_ENTRY)))
        section.notes.append('the temperature is the raw number the entry carries; the unit is '
                             'not stated by the source')


def parse_apps(text):
    """(reported total, rows) from `ideviceinstaller -l`.

    The tool prints a `Total: N apps` header and then one `bundleid, version, name` line per
    application. A line whose first field is not a bundle id is not an application and is
    dropped, and the reported total is kept so a short list can be seen as short.
    """
    total = None
    rows = []
    for line in str(text or '').splitlines():
        line = line.strip()
        if not line:
            continue
        header = re.match(r'(?i)^total:\s*(\d+)\s*apps?$', line)
        if header:
            total = int(header.group(1))
            continue
        parts = [part.strip() for part in line.split(',')]
        if len(parts) < 2:
            continue
        bundle = parts[0]
        if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{2,}', bundle) or '.' not in bundle:
            continue
        rows.append([bundle, parts[1], parts[2] if len(parts) > 2 else ''])
    return total, rows


def _ecid(value):
    """The ECID as the phone printed it, with its hexadecimal form beside it.

    The same number appears as a decimal in lockdown and as 0x-hex in the bootloader, and a
    report that shows one form is a report a second tool cannot be matched against.
    """
    text = str(value).strip()
    try:
        number = int(text, 16) if text.lower().startswith('0x') else int(text, 10)
    except ValueError:
        return text
    return '%d (0x%X)' % (number, number)


def _marketing_name(product_type):
    try:
        import devicenames
        return devicenames.marketing_name(product_type)
    except Exception:  # noqa: BLE001 - a missing table is no name, not a wrong one
        return ''


def _snake(key):
    return re.sub(r'(?<!^)(?=[A-Z])', '_', key).lower()


def _refusal(answer):
    """Which refusal this was: locked, untrusted, missing tool, lost phone, or a plain failure.

    The phone's own words come first, because a locked phone answers "could not connect to
    lockdownd" and that sentence contains the words a lost cable uses. The state the phone is
    in is the more specific answer, so it is decided before the runner's generic classification.
    """
    text = ((answer.error or '') + ' ' + (answer.text or '')).lower()
    if any(word.lower() in text for word in TRUST_WORDS):
        return 'untrusted'
    if any(word.lower() in text for word in LOCKED_WORDS):
        return 'device-locked'
    if answer.reason:
        return answer.reason
    return 'tool-failed'


def collect_snapshot(root, folder, operator, runner=None, timeout=45):
    """One complete stage-one snapshot of the device on USB, written into `folder`.

    The order is the report's order, and it is also the order of what depends on what: the
    identity read is what finds the UDID every other read needs, so a refusal there ends the
    collection honestly instead of leaving four sections that pretend they were not asked.
    """
    policy.require_ownership(operator)
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    evidence = model.EvidenceSet(operator=operator, started_at=model.now(),
                                 tool=tool_info(), folder=str(folder))
    collector = Collector(folder, runner or Runner(root, timeout=timeout), evidence)
    evidence.sections = [model.Section(key=key, title=key) for key in model.SECTIONS]
    try:
        device = collector.device()
        for name in ('pairing', 'applications', 'storage', 'battery'):
            if device.state != model.COLLECTED:
                section = evidence.section(name)
                section.state = model.NOT_COLLECTED
                section.reason = device.reason or 'device-absent'
                continue
            if collector.lost:
                collector.unreached(evidence.section(name))
                continue
            getattr(collector, name)()
    except Exception as error:  # noqa: BLE001 - a broken collector still leaves a partial set
        evidence.mark_partial('tool-failed', 'collection stopped: %s' % str(error)[:300])
        for section in evidence.order():
            if section.state != model.COLLECTED:
                section.reason = section.reason or 'tool-failed'
    finally:
        evidence.finished_at = model.now()
        evidence.device.setdefault('mode', 'normal' if collector.udid else 'unknown')
        if collector.lost and evidence.status != 'partial':
            evidence.mark_partial(collector.lost)
    return evidence
