"""Read the phone's own boot console: what iBoot and the restore ramdisk print.

A capture of the device console is three kinds of evidence in one file. The iBoot
banner names the stage, the board and the build. The stage lines say what the
boot did: delayed autoboot, entered recovery, loaded a kernel, jumped into an
image. The restore ramdisk prints a CHECKPOINT stream, which is the same
vocabulary the restore log uses, so a technician reads one set of step ids in
both places.

Every rule below is derived from a real capture in `tests/boot_corpus/`, and each
one names the line that proves it. What is inferred rather than proved is listed
in `GUESSES`, so a later reader can tell the two apart.

The console is mostly noise, and the noise is never shown
  The corpus holds 40 captures. 7 153 of their lines are iBoot's own
  `d64e4ac4ef51039:2227` trace, 552 are the restore ramdisk echoing its step
  table back after every checkpoint, 231 are progress ticks, 144 are the same
  three connection-retry lines, and 216 are blank. A view that prints those
  buries the dozen lines that matter, so they are counted and dropped, and
  `summary()['hidden']` reports each count: a technician has to be able to see
  that something was held back.

Nothing here writes, sends or decides anything. It takes text and returns what
the text says.
"""
import re

# --- the line envelope -------------------------------------------------------
# Proven: "[02:28:42.0125-GMT]{3>6} CHECKPOINT BEGIN: MAIN:[0x0400] umask"
# The bracketed run is the ramdisk's clock and the {3>6} marker is its own; the
# marker is carried through untouched because its meaning is not established.
STAMP = re.compile(r'^\[(\d{2}:\d{2}:\d{2}(?:\.\d+)?)-GMT\]\{(\d+>\d+)\}\s?(.*)$')

# --- the iBoot banner --------------------------------------------------------
# Proven: ":: iBootStage2 for n71m, Copyright 2007-2018, Apple Inc." (iOS 12.1.3 capture)
#         ":: iBoot for n82ap, Copyright 2010, Apple Inc."           (iOS 4.2.1 capture)
BANNER_HEAD = re.compile(
    r'^::\s*(iBoot(?:Stage2)?)\s+for\s+([A-Za-z0-9]+),\s*Copyright\s+(\d{4})(?:-(\d{4}))?,\s*Apple Inc\.')
# Proven: "::\tLocal boot, Board 0x4 (n71map)/Rev 0x6" and the Remote boot form.
BANNER_BOOT = re.compile(
    r'^::\s*(Local|Remote)\s+boot,\s*Board\s+(0x[0-9a-fA-F]+)\s*\(([A-Za-z0-9]+)\)\s*/\s*Rev\s+(0x[0-9a-fA-F]+)')
# Proven: "::\tBUILD_TAG: iBoot-3406.1.77", "::\tBUILD_STYLE: DEVELOPMENT"
BANNER_TAG = re.compile(r'^::\s*BUILD_TAG:\s*(\S+)')
BANNER_STYLE = re.compile(r'^::\s*BUILD_STYLE:\s*(\S+)')
# Proven: "::\tUSB_SERIAL_NUMBER: CPID:8003 CPRV:01 CPFM:03 SCEP:01 BDID:04
#          ECID:000E7056282B60A6 IBFL:1D SRNM:[FFMW341JGRYG]"
BANNER_SERIAL = re.compile(r'^::\s*USB_SERIAL_NUMBER:\s*(.+)$')
SERIAL_FIELD = re.compile(r'([A-Z]{2,6}):(\[[^\]]*\]|\S*)')
FRAME = re.compile(r'^={10,}\s*$')
BANNER_RULE = re.compile(r'^::\s*$')

# --- the restore ramdisk's checkpoints ---------------------------------------
# Proven: "CHECKPOINT BEGIN: MAIN:[0x0400] umask"
#         "CHECKPOINT END: RESTORED:[0x0648] cleanup_send_final_status"
#         "CHECKPOINT NOTICE: Image4 device: AP nonce clearable"
#         "CHECKPOINT WARNING: MAIN:[0x0407] gasgauge_start_update_thread failed: -1"
#         "CHECKPOINT PROGRESS: START (unknown) -> (initial_engine_no_return)"
#         "CHECKPOINT FAILURE:(FAILURE:53) (null):[0x0634] fdr_recover (AMFDR...)"
CHECKPOINT = re.compile(r'^CHECKPOINT\s+(BEGIN|END|NOTICE|WARNING|FAILURE|PROGRESS):\s*(.*)$')
CHECKPOINT_ID = re.compile(r'\[(0x[0-9a-fA-F]+)\]\s*([A-Za-z0-9_]*)\s*(.*)$')

# --- the boot stages ---------------------------------------------------------
# Each pattern below is proven by the capture named beside it.
STAGES = (
    # "Delaying boot for 10 seconds. Hit enter to break into the command prompt..."
    ('autoboot', re.compile(r'^Delaying boot for (\d+) seconds')),
    # "aborting autoboot due to user intervention."
    ('autoboot_abort', re.compile(r'^aborting autoboot due to user intervention')),
    # "Entering recovery mode, starting command prompt"
    ('recovery', re.compile(r'^Entering recovery mode, starting command prompt')),
    # "Loading kernel cache at 0x0b000000" / "Uncompressed kernel cache at 0x0b000000"
    ('kernel', re.compile(r'^(Loading|Uncompressed) kernel cache at (0x[0-9a-fA-F]+)')),
    # "gBootArgs.commandLine = [-v ]"
    ('bootargs', re.compile(r'^gBootArgs\.commandLine = \[(.*)\]')),
    # "jumping into image at 0x87ec00000"
    ('handoff', re.compile(r'^jumping into image at (0x[0-9a-fA-F]+)')),
    # "MACH Reboot" and the shell's own "reboot"
    ('reboot', re.compile(r'^(MACH Reboot|reboot)$')),
    # "Starting power-off simulation: waiting for power button or unplug (screen off)"
    ('powerdown', re.compile(r'^Starting power-off simulation')),
    # "power button press detected: button wait cancelled"
    ('powerbutton', re.compile(r'^power button press detected')),
    # The kernel's first words once iBoot has handed over: "Kext loading now disabled.",
    # "constructing idle task", "DCS Init Lib Built for: iBoot SOC".
    ('kernel_start', re.compile(
        r'^(Kext loading now disabled|Kext unloading now disabled|Kext autounloading now disabled'
        r'|constructing idle task|DCS Init Lib Built for)')),
)

# --- the counters iBoot prints before autoboot -------------------------------
# Proven: "Boot Failure Count: 0\tPanic Fail Count: 0" and "... 1 ..." in the 4S capture.
COUNTERS = re.compile(r'^Boot Failure Count:\s*(\d+)\s+Panic Fail Count:\s*(\d+)')

# --- panic lines -------------------------------------------------------------
# Proven: "panic(cpu 6 caller 0xffffff800f5d875f): assertion failed: ..."
#         "*** Panic Report ***"
#         "iBoot not saving panic log."
#         "LLB found invalid memory signature, Rebooting"
#         "wdog restart"
PANIC_LINES = (
    re.compile(r'^panic\(cpu'),
    re.compile(r'^\*\*\* Panic Report \*\*\*'),
    re.compile(r'^Debugger message:'),
    re.compile(r'^iBoot not saving panic log'),
    re.compile(r'^LLB found invalid memory signature'),
    re.compile(r'^wdog restart'),
    re.compile(r'panicString'),
)

# --- lines that report a failure --------------------------------------------
# Proven: "restore failed with CFError:", "0: AMRestoreErrorDomain/35: failed to
# recover FDR data", "AMFDRCreateError: ...: code=403", "unable to read message
# size: -1" (that one is noise and is caught above), "image validation failed but
# untrusted images are permitted".
FAILURE = re.compile(
    r'(?i)(?:^restore failed\b|\bAMRestoreErrorDomain/|\bAMFDRError/|^AMFDRCreateError:|^AMSupport\w*:'
    r'|\bfailed\b|\bfailure\b|\berror\b|\bunable to\b|\bcould not\b|\binvalid\b|\bnot found\b'
    r'|\btimed out\b|\brefused\b|\bmismatch\b|\bcorrupt\b)')
# A failure line that is the phone working as designed, so it is not a finding.
BENIGN = re.compile(
    r'(?i)(?:untrusted images are permitted|not mounted \(unmount ignored\)|ignoring error for an erase install'
    r'|Ignoring the error|tunable table bundle file property|We should have an xART partition'
    r'|Skipping unmount of the update partition|turn on the parity error flag)')

# --- the image table ---------------------------------------------------------
# Proven: "image 0x800044340: bdev 0x800038e80 type illb offset 0x0 len 0x39960"
# and the redacted form "image <ptr>: bdev <ptr> type illb offset 0x0 len 0x3b255".
IMAGE = re.compile(r'^image (?:0x[0-9a-fA-F]+|<ptr>): bdev .* type (\w+) offset (0x[0-9a-fA-F]+)(?: len (0x[0-9a-fA-F]+))?')

# --- USB and power -----------------------------------------------------------
# Proven: "power supply type usb host", "battery voltage 4290 mV",
# "AppleUSBDeviceMux::reportStats: USB mux statistics:", "USB mux: 369 reads / 0 errors",
# "AppleARMPMUCharger: usb stack power 0mA",
# "virtual IOReturn AppleUSBDeviceMux::message(...) - kMessageInterfaceWasDeActivated".
USB = re.compile(
    r'^(?:power supply type (?:usb host|batt)|battery voltage|AppleUSBDeviceMux|USB mux:'
    r'|AppleARMPMUCharger|virtual IOReturn AppleUSBDeviceMux|gg charger:)')

# --- the display -------------------------------------------------------------
# Proven: "Display PMU found, 0x0000f375, TI-a0", "pinot_init()", "mipi_dsim_init()",
# "paint_install_gamma_table: No Gamma table found for display_id: 0xa6c20dc8",
# "int_install_gamma_table: Found syscfg gamma table with version 1.0",
# "fps set to: 59.977", "otf clock divisor 5", "merlot_init() -- Universal code version 11-29-07".
DISPLAY = re.compile(
    r'^(?:Display PMU found|pinot_init|mipi_dsim_init|paint_install_gamma_table|int_install_gamma_table'
    r'|pll_config|fps set to|otf clock divisor|merlot_init|Merlot Panel ID|SFN:)')

# --- the device's own shell --------------------------------------------------
# Proven: "iPhone:~ root# nvram -p" and the bare prompt that follows it.
SHELL = re.compile(r'^(\S+):([~/\w.-]*) (root|mobile)#\s?(.*)$')
# Proven: a bare "]" line is the recovery prompt, and "iRecovery>" is the tool's.
PROMPT = re.compile(r'^(\]|iBoot>|iRecovery>)\s*$')
# Proven: "] help" - a command typed at the recovery prompt, answered with the list below it.
PROMPT_COMMAND = re.compile(r'^\]\s+(\S.*)$')

# --- the capture tool's own preamble, which is not the phone -----------------
# Proven: "Communicating at 115200,N,8,1, No flow control", "echo off, newline mapping off,
# backspace mapping on", "Listening on port 41139", "Use '~' for menu",
# "Waiting 20000 microseconds after sending each character", "Device selected: A5023QQX
# (using libftd2xx)", and iRecovery's "iRecovery - Version: 2.0.5", "[Device] Connected.",
# "[Program] Attached to Recovery Console."
HOST = re.compile(
    r"^(?:Communicating at \d+|echo off,|Listening on port|Use '~' for menu"
    r'|Waiting \d+ microseconds|Device selected:|iRecovery - Version:'
    r'|\[(?:Device|Program)\] |by westbaer|Rewrite by |Improved by )')

# --- what is counted and never shown ----------------------------------------
# The count beside each rule is what the corpus holds today; `test_bootlog.py`
# re-counts it, so a capture that starts flooding shows up as a failing test.
NOISE = (
    # 7 153 lines: iBoot's internal trace, "d64e4ac4ef51039:2227". Its meaning is
    # not established (see GUESSES); it carries no state a technician can act on.
    ('trace', re.compile(r'^[0-9a-f]{8,20}:\d+$')),
    # 552 lines: the ramdisk echoing its own step table after every checkpoint,
    # "restore-step-ids = {0x11030400:1}". The checkpoint line above it already
    # carries the id and the name.
    ('step_echo', re.compile(r'^restore-step-(?:ids|names|uptime|user-progress)\s*=')),
    # 131 lines: "ramrod_display_set_granular_progress_forced: 12.345678".
    ('progress', re.compile(r'^ramrod_display_set_granular_progress_forced:')),
    # 100 lines: "ASR VERIFY PROGRESS: 33%" and "ASR RESTORE PROGRESS: 33%".
    ('asr_progress', re.compile(r'^ASR (?:VERIFY|RESTORE) PROGRESS:')),
    # 144 lines: one lost connection, printed as three lines, 48 times over.
    ('retry', re.compile(
        r'^(?:recv\(\d+, \d+\) failed: connection closed|unable to read message size: -?\d+'
        r'|could not receive message)$')),
    # 216 lines: the capture's own blank lines.
    ('blank', re.compile(r'^\s*$')),
)
NOISE_KEYS = {
    'trace': 'Отладочные строки iBoot',
    'step_echo': 'Повтор таблицы шагов',
    'progress': 'Отметки прогресса',
    'asr_progress': 'Прогресс копирования ASR',
    'retry': 'Повторы оборванной связи',
    'blank': 'Пустые строки',
}

# Lines that carry no state of their own but are worth seeing once. Consecutive
# copies of one of these collapse into a count, so a phone stuck repeating a line
# cannot push everything else out of the view.
REPEATABLE = frozenset(('image', 'usb', 'display', 'info'))

# Every word the view shows is a catalogue key. The window translates them, so a
# language switch re-reads the terminal without the module knowing about languages.
KINDS = ('banner', 'stage', 'counter', 'checkpoint', 'panic', 'error', 'usb', 'display',
         'image', 'host', 'shell', 'prompt', 'info')
KIND_KEYS = {
    'banner': 'Заголовок iBoot',
    'stage': 'Этап загрузки',
    'counter': 'Счётчики сбоев',
    'checkpoint': 'Шаг восстановления',
    'panic': 'Паника',
    'error': 'Сбой',
    'usb': 'USB и питание',
    'display': 'Дисплей',
    'image': 'Образ прошивки',
    'host': 'Инструмент захвата',
    'shell': 'Команда в консоли',
    'prompt': 'Приглашение',
    'info': 'Строка',
}
MODES = {
    # The restore ramdisk is not the recovery prompt: two consoles, two words, so a
    # technician can tell from the header which one they are reading.
    'restore': 'Ramdisk восстановления',
    'recovery': 'Recovery',
    'boot': 'Загрузка',
    'shell': 'Оболочка телефона',
    'panic': 'Паника',
    'unknown': 'Неизвестно',
}
STAGE_KEYS = {
    'autoboot': 'Ожидание автозагрузки',
    'autoboot_abort': 'Автозагрузка прервана',
    'recovery': 'Вход в Recovery',
    'kernel': 'Загрузка ядра',
    'bootargs': 'Аргументы загрузки',
    'handoff': 'Передача ядру',
    'reboot': 'Перезагрузка',
    'powerdown': 'Выключение',
    'powerbutton': 'Кнопка питания',
    'kernel_start': 'Старт ядра',
}

# What this module infers and cannot prove from a capture. Kept in one place so a
# later reader does not have to guess which rule is which.
GUESSES = (
    'DFU: no capture in the corpus comes from a phone in DFU mode. The claim that it '
    'prints nothing is about the protocol, not about a line read here.',
    'The {3>6} marker in a ramdisk line is carried through untouched: what its two '
    'numbers mean is not established by any line in the corpus.',
    'The hash:line trace is treated as noise because it carries no state a technician '
    'can act on; the format is proven, its meaning is not.',
    'Kernel lines after "jumping into image" (launchd, hfs unmount, nvme) are classified '
    'by their content, not by a marker iBoot prints to announce the handover.',
    'A "batt" power-supply line is grouped with the USB lines because both describe the '
    'same charger negotiation; the grouping is a choice, not something the line says.',
)


def _strip(value):
    value = (value or '').strip()
    return value[1:-1] if value.startswith('[') and value.endswith(']') else value


def serial_fields(text):
    """CPID, ECID and the rest, from the banner's serial line."""
    found = {}
    for name, value in SERIAL_FIELD.findall(text or ''):
        if name in ('CPID', 'CPRV', 'CPFM', 'SCEP', 'BDID', 'ECID', 'IBFL', 'SRNM'):
            found[name] = _strip(value)
    return found


def noise_kind(line):
    """The noise bucket a line belongs to, or '' when it is worth showing."""
    for name, pattern in NOISE:
        if pattern.search(line):
            return name
    return ''


def classify(line):
    """One console line, as the kind of thing it is.

    Returns a dict with `kind` always set, plus whatever that kind carries. A line
    that matches nothing is `info`: the console has no schema, and dropping an
    unknown line would be worse than showing it.
    """
    record = {'kind': 'info', 'text': line, 'ts': '', 'severity': 'info',
              'stage': '', 'code': '', 'name': '', 'state': '', 'detail': '', 'repeat': 1}
    text = line
    stamp = STAMP.match(text)
    if stamp:
        record['ts'] = stamp.group(1)
        record['marker'] = stamp.group(2)
        text = stamp.group(3)
        record['text'] = text

    if FRAME.match(text) or BANNER_RULE.match(text):
        record['kind'] = 'banner'
        return record
    for pattern, field in ((BANNER_HEAD, 'head'), (BANNER_BOOT, 'boot'), (BANNER_TAG, 'tag'),
                           (BANNER_STYLE, 'style'), (BANNER_SERIAL, 'serial')):
        match = pattern.match(text)
        if not match:
            continue
        record['kind'] = 'banner'
        record['field'] = field
        if field == 'head':
            record.update(stage_name=match.group(1), board=match.group(2),
                          copyright=match.group(3) + ('-' + match.group(4) if match.group(4) else ''))
        elif field == 'boot':
            record.update(boot_mode=match.group(1), board_id=match.group(2),
                          board_name=match.group(3), board_rev=match.group(4))
        elif field == 'tag':
            record['build'] = match.group(1)
        elif field == 'style':
            record['build_style'] = match.group(1)
        else:
            record['serial'] = serial_fields(match.group(1))
        return record

    checkpoint = CHECKPOINT.match(text)
    if checkpoint:
        state = checkpoint.group(1).lower()
        body = checkpoint.group(2)
        record.update(kind='checkpoint', state=state, text=text)
        match = CHECKPOINT_ID.search(body)
        if match:
            record['code'] = '0x' + match.group(1)[2:].lower()
            record['name'] = match.group(2)
            record['detail'] = match.group(3).strip()
            namespace = body[:match.start()].strip().rstrip(':').strip()
            record['namespace'] = namespace
        else:
            record['detail'] = body.strip()
        record['severity'] = 'bad' if state == 'failure' else ('warn' if state == 'warning' else 'info')
        if state == 'failure' and record['detail']:
            record['severity'] = 'bad'
        return record

    for name, pattern in STAGES:
        match = pattern.match(text)
        if match:
            record.update(kind='stage', stage=name)
            if name == 'autoboot':
                record['delay'] = int(match.group(1))
            elif name == 'bootargs':
                record['arguments'] = match.group(1).strip()
            elif name in ('kernel', 'handoff'):
                record['address'] = match.group(match.lastindex)
            return record

    counters = COUNTERS.match(text)
    if counters:
        record.update(kind='counter', stage='counters', boot_failures=int(counters.group(1)),
                      panic_failures=int(counters.group(2)))
        if record['boot_failures'] or record['panic_failures']:
            record['severity'] = 'bad'
        return record

    if any(pattern.search(text) for pattern in PANIC_LINES):
        record.update(kind='panic', severity='bad')
        return record

    if SHELL.match(text):
        record['kind'] = 'shell'
        record['text'] = SHELL.match(text).group(4) or text
        record['prompt'] = text
        return record
    prompt = PROMPT.match(text)
    if prompt:
        record.update(kind='prompt',
                      prompt_type={'iRecovery>': 'tool'}.get(prompt.group(1), 'recovery'))
        return record
    typed = PROMPT_COMMAND.match(text)
    if typed:
        record.update(kind='shell', text=typed.group(1), prompt=']')
        return record
    if HOST.match(text):
        record['kind'] = 'host'
        return record

    image = IMAGE.match(text)
    if image:
        record.update(kind='image', image_type=image.group(1), offset=image.group(2),
                      length=image.group(3) or '')
        return record
    if USB.match(text):
        record['kind'] = 'usb'
        return record
    if DISPLAY.match(text):
        record['kind'] = 'display'
        return record

    if FAILURE.search(text):
        record['kind'] = 'error'
        record['severity'] = 'info' if BENIGN.search(text) else 'warn'
        return record
    return record


class Stream:
    """A console capture read as it grows.

    `feed()` takes text in whatever pieces it arrives (a serial tool writes whole
    lines, a file read can stop mid-line), and `report()` hands back the records a
    caller has not seen yet. The cursor is a record id, so a caller that misses a
    poll still gets everything.
    """

    def __init__(self, limit=3000):
        self._partial = ''
        self._number = 0
        self._records = []
        self._limit = int(limit)
        self._dropped = 0
        self._hidden = {name: 0 for name, _ in NOISE}
        self._total = 0
        self._shown = 0
        self._device = {}
        self._counters = {'boot_failures': 0, 'panic_failures': 0}
        self._checkpoints = {'begin': 0, 'end': 0, 'notice': 0, 'warning': 0, 'failure': 0, 'progress': 0}
        self._failures = []
        self._last_stage = ''
        self._mode = 'unknown'
        self._seen = set()
        self._panics = 0

    # -- reading ------------------------------------------------------------
    def feed(self, text):
        """Add text; complete lines are parsed, a trailing part is kept."""
        if not text:
            return []
        data = self._partial + str(text).replace('\r\n', '\n').replace('\r', '\n')
        parts = data.split('\n')
        self._partial = parts.pop()
        return [self._add(line) for line in parts if line is not None]

    def flush(self):
        """Parse whatever is left, for a file that ends without a newline."""
        if self._partial:
            line, self._partial = self._partial, ''
            return [self._add(line)]
        return []

    def _add(self, line):
        self._total += 1
        bucket = noise_kind(line)
        if bucket:
            self._hidden[bucket] += 1
            return None
        record = classify(line)
        self._absorb(record)
        return self._keep(record)

    def _absorb(self, record):
        """Fold one record into the summary the view reads."""
        kind = record['kind']
        self._seen.add(kind)
        if kind == 'banner':
            field = record.get('field')
            if field == 'head':
                self._device.update(stage_name=record.get('stage_name', ''),
                                    board=record.get('board', ''),
                                    copyright=record.get('copyright', ''))
            elif field == 'boot':
                self._device.update(boot_mode=record.get('boot_mode', ''),
                                    board_id=record.get('board_id', ''),
                                    board_name=record.get('board_name', ''),
                                    board_rev=record.get('board_rev', ''))
            elif field == 'tag':
                self._device['build'] = record.get('build', '')
            elif field == 'style':
                self._device['build_style'] = record.get('build_style', '')
            elif field == 'serial':
                self._device.update(record.get('serial') or {})
        elif kind == 'checkpoint':
            state = record.get('state') or ''
            if state in self._checkpoints:
                self._checkpoints[state] += 1
            if state == 'failure' and record.get('code'):
                self._failures.append({'code': record['code'], 'name': record.get('name', ''),
                                       'namespace': record.get('namespace', ''),
                                       'detail': record.get('detail', ''),
                                       'line': self._total})
        elif kind == 'counter':
            self._counters['boot_failures'] = record.get('boot_failures', 0)
            self._counters['panic_failures'] = record.get('panic_failures', 0)
        elif kind == 'panic' and record.get('severity') == 'bad':
            self._panics += 1
        if record.get('stage') in ('recovery', 'kernel', 'handoff', 'autoboot', 'powerdown'):
            self._last_stage = record['stage']
        # The mode is whichever phase spoke last: a capture can hold a shell session,
        # then a boot, then a restore, and the technician is looking at the last one.
        if kind == 'checkpoint':
            self._mode = 'restore'
        elif kind == 'stage' and record.get('stage') == 'recovery':
            self._mode = 'recovery'
        elif kind == 'banner' and record.get('field') == 'head':
            self._mode = 'boot'
        elif kind == 'shell' and record.get('prompt') == ']':
            self._mode = 'recovery'
        elif kind == 'shell':
            self._mode = 'shell'
        elif kind == 'prompt' and record.get('prompt_type') == 'recovery':
            self._mode = 'recovery'

    def _keep(self, record):
        """Store a record, folding a consecutive repeat into the line before it."""
        if record['kind'] in REPEATABLE and self._records:
            last = self._records[-1]
            if last['kind'] == record['kind'] and last['text'] == record['text']:
                last['repeat'] += 1
                return last
        self._number += 1
        record['id'] = self._number
        record['line'] = self._total
        self._records.append(record)
        self._shown += 1
        if len(self._records) > self._limit:
            cut = len(self._records) - self._limit
            self._records = self._records[cut:]
            self._dropped += cut
        return record

    # -- reading out --------------------------------------------------------
    def report(self, after=0):
        """The records past the caller's cursor, and what the console is doing."""
        return {'lines': [row for row in self._records if row['id'] > int(after)],
                'cursor': self._number, 'summary': self.summary()}

    def summary(self):
        first = self._failures[0] if self._failures else None
        # A panic report on its own is not a boot: it has no banner and no stages.
        mode = 'panic' if self._mode == 'unknown' and self._panics else self._mode
        return {
            'mode': mode,
            'stage': self._last_stage,
            'device': dict(self._device),
            'counters': dict(self._counters),
            'checkpoints': dict(self._checkpoints),
            'failure': dict(first) if first else None,
            'repeats': len(self._failures) - 1 if self._failures else 0,
            'hidden': {name: count for name, count in self._hidden.items() if count},
            'hidden_total': sum(self._hidden.values()),
            'shown': self._shown,
            'dropped': self._dropped,
            'total': self._total,
            'empty': self._total == 0,
            'note_keys': (['Консоль пуста: телефон мог быть в DFU, где он ничего не печатает.']
                          if self._total == 0 else []),
        }


def read(text, limit=3000):
    """A whole capture in one call: every line, and the summary beside it."""
    stream = Stream(limit=limit)
    stream.feed(text)
    stream.flush()
    return stream.report(0)
