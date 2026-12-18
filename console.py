"""The serial console's text engine: what the port printed, in the order it printed it.

The port hands over bytes in whatever pieces it feels like. A panic block is nine
lines and it can arrive as nine reads, as one read, or split through the middle of
a line, so nothing here may assume a read ends where a line ends. Lines are
assembled across reads, a block is only closed when a line arrives that cannot
belong to it or when the stream is flushed, and the first half of a block is never
dropped because the second half is late.

Grouping is presentation, and only presentation. A signature line repeated before
a block is counted and shown once with its count, then the block that follows. A
signature with no block after it is still shown, marked as a line without a block.
The saved file is the raw stream and nothing else: grouping never rewrites it.

The summary lifts what the log says in its own words: board, SoC, iBoot build tag,
ECID, serial, battery voltage, power source, and the two counters the bootloader
prints. A field the log did not print is absent, never zero and never guessed. And
nothing here names a fault: the banner says what the phone is, and only the
reference dataset may say why it died.

Nothing here opens a port or claims a phone is attached. Opening a port and
reading bytes is all that is known, and the page says exactly that.
"""
import re

from i18n import t

# Proven: "iBoot Panic :: 34b4db11417aa37:411", "iBoot Panic :224".
PANIC_HEAD = re.compile(r'^iBoot Panic\s*::?\s*([0-9a-fA-F]*):?(\d+)?\s*$')
# Proven: "Board: d17ap:0xf", "Board 0x4 (n104ap)/Rev 0xf".
BOARD = re.compile(r'Board:?\s*(?:0x[0-9a-fA-F]+\s*\()?([A-Za-z][A-Za-z0-9]*ap)\)?(?::(0x[0-9a-fA-F]+))?')
BOARD_REV = re.compile(r'/Rev\s+(0x[0-9a-fA-F]+)')
# Proven: "Chip: 8110:0x11", "CPID:8030".
CHIP = re.compile(r'Chip:?\s*([0-9a-fA-F]{4})(?::(0x[0-9a-fA-F]+))?')
CPID = re.compile(r'CPID:([0-9a-fA-F]{4})')
BUILD_TAG = re.compile(r'BUILD_TAG:\s*(\S+)')
BUILD_FIELD = re.compile(r'Build:\s*([A-Z]+):(\S+)')
BUILD_STYLE = re.compile(r'BUILD_STYLE:\s*(\S+)')
ECID = re.compile(r'ECID:([0-9a-fA-F]+)')
SRNM = re.compile(r'SRNM:\[([^\]]+)\]')
# Proven: "battery voltage 4290 mV", "voltage 3570 mV", "delta_target=130",
# "no_battery_power=0", "power supply type usb host", "Starting low-battery precharge".
BATTERY_MV = re.compile(r'(?:battery\s+)?voltage[=: ]+(\d+)\s*mV', re.I)
BATTERY_MV_ALT = re.compile(r'battery voltage\s+(\d+)\s*mV', re.I)
POWER_SOURCE = re.compile(r'power supply type\s+([A-Za-z ]+?)\s*$', re.M)
PRECHARGE = re.compile(r'Starting low-battery precharge', re.I)
COUNTERS = re.compile(r'Boot Failure Count:\s*(\d+)\s+Panic Fail Count:\s*(\d+)')
# A block's own fields, in the order iBoot prints them.
BLOCK_FIELD = re.compile(r'^(Board|Chip|Build|UUID):\s*(\S+)')
# A signature line on its own, with no head: "34b4db11417aa37:411".
SIGNATURE_LINE = re.compile(r'^\s*([0-9a-fA-F]{8,}:\d+)\s*$')
# An address frame inside a block: kept verbatim, never looked up.
ADDRESS_LINE = re.compile(r'^\s*(?:0x)?[0-9a-fA-F]{8,}(?::\d+)?\s*$')
FRAME_SOURCE = re.compile(r'<((?:drivers|lib|sys|bsd|osfmk)/[^>]+:\d+)>')


class Console:
    """One port's bytes in, the blocks and the summary out.

    `feed` takes bytes or text in any pieces and returns whatever completed on this
    call. `flush` closes what is still open, so a block that arrived last is not
    lost because nothing came after it.
    """

    def __init__(self, limit=200000):
        self._buffer = ''
        self._block = None
        self._pending = []          # signature-only lines waiting for their block
        self._groups = []           # closed signature groups, in order
        self._summary = {}
        self._raw = []
        self.blocks = []            # every row already closed, in order
        self._limit = limit
        self.lines = 0

    # --- input ---------------------------------------------------------------
    def feed(self, chunk):
        if isinstance(chunk, bytes):
            chunk = chunk.decode('utf-8', 'replace')
        self._buffer += chunk.replace('\r\n', '\n').replace('\r', '\n')
        completed = []
        while '\n' in self._buffer:
            line, self._buffer = self._buffer.split('\n', 1)
            completed.extend(self._line(line))
        return completed

    def flush(self):
        completed = []
        if self._buffer:
            line, self._buffer = self._buffer, ''
            completed.extend(self._line(line))
        completed.extend(self._close_block())
        completed.extend(self._close_group())
        return completed

    # --- one line ------------------------------------------------------------
    def _line(self, line):
        self.lines += 1
        if len(self._raw) < self._limit:
            self._raw.append(line)
        out = []
        stripped = line.strip()
        head = PANIC_HEAD.match(stripped)
        if head:
            out.extend(self._close_block())
            self._block = {'head': stripped, 'signature': head.group(1) or None,
                           'code_dec': int(head.group(2)) if head.group(2) else None,
                           'lines': [line], 'fields': {}, 'stack': []}
            return out
        if self._block is not None:
            if not stripped:
                return out
            field = BLOCK_FIELD.match(stripped)
            if field:
                self._block['fields'][field.group(1)] = field.group(2)
                self._block['lines'].append(line)
                return out
            source = FRAME_SOURCE.search(stripped)
            if source:
                self._block['stack'].append({'kind': 'source', 'text': source.group(1)})
                self._block['lines'].append(line)
                return out
            if ADDRESS_LINE.match(stripped):
                self._block['stack'].append({'kind': 'address', 'text': stripped})
                self._block['lines'].append(line)
                return out
            # A line that belongs to no block ends the block and is then read as
            # itself, so nothing is swallowed.
            out.extend(self._close_block())
        signature = SIGNATURE_LINE.match(stripped)
        if signature:
            # The same signature printed again and again before a block is one fact
            # with a count, not the same line repeated.
            if self._pending and self._pending[-1]['signature'] == signature.group(1):
                self._pending[-1]['count'] += 1
                self._pending[-1]['lines'].append(line)
            else:
                self._pending.append({'signature': signature.group(1), 'count': 1,
                                      'lines': [line]})
            return out
        self._lift(stripped)
        return out

    def _close_block(self):
        if self._block is None:
            return []
        block = self._block
        self._block = None
        group = self._close_group()
        row = {'kind': 'block', 'head': block['head'], 'signature': block['signature'],
               'code_dec': block['code_dec'],
               'code_hex': '0x%X' % block['code_dec'] if block['code_dec'] is not None else None,
               'fields': block['fields'], 'stack': block['stack'],
               'lines': block['lines'],
               # The signatures that came before it, grouped and counted.
               'before': [{'signature': g['signature'], 'count': g['count']} for g in group]}
        self.blocks.extend(group + [row])
        return group + [row]

    def _close_group(self):
        if not self._block and self._pending:
            # A signature with no block after it is still shown, and it says so.
            rows = []
            for item in self._pending:
                rows.append({'kind': 'signature_only', 'signature': item['signature'],
                             'count': item['count'], 'block': None,
                             'lines': item['lines']})
            self._pending = []
            self.blocks.extend(rows)
            return rows
        return []

    def rows(self):
        """Everything the stream has produced so far, with what is still open shown as open.

        A live stream never closes a block on a timer: a block that is still arriving is
        reported as open so the page can show its head and fields without pretending it
        is finished, and the half that already arrived is never thrown away.
        """
        out = list(self.blocks)
        if self._block is not None:
            out.append({'kind': 'open', 'head': self._block['head'],
                        'signature': self._block['signature'],
                        'code_dec': self._block['code_dec'],
                        'code_hex': ('0x%X' % self._block['code_dec']
                                     if self._block['code_dec'] is not None else None),
                        'fields': dict(self._block['fields']),
                        'stack': list(self._block['stack']),
                        'lines': list(self._block['lines'])})
        for item in self._pending:
            out.append({'kind': 'signature_only', 'signature': item['signature'],
                        'count': item['count'], 'block': None, 'lines': item['lines']})
        return out

    # --- the summary ---------------------------------------------------------
    def _lift(self, line):
        """Take what the log says in its own words. Absent stays absent."""
        s = self._summary
        board = BOARD.search(line)
        if board:
            s.setdefault('board', board.group(1))
            if board.group(2):
                s.setdefault('board_rev', board.group(2))
        rev = BOARD_REV.search(line)
        if rev:
            s.setdefault('board_rev', rev.group(1))
        chip = CHIP.search(line) or CPID.search(line)
        if chip:
            s.setdefault('soc', chip.group(1))
            if chip.lastindex and chip.lastindex > 1 and chip.group(2):
                s.setdefault('soc_rev', chip.group(2))
        tag = BUILD_TAG.search(line)
        if tag:
            s.setdefault('build_tag', tag.group(1))
        build = BUILD_FIELD.search(line)
        if build:
            s.setdefault('build_style', build.group(1))
            s.setdefault('build', build.group(2))
        style = BUILD_STYLE.search(line)
        if style:
            s.setdefault('build_style', style.group(1))
        ecid = ECID.search(line)
        if ecid:
            s.setdefault('ecid', ecid.group(1))
        srnm = SRNM.search(line)
        if srnm:
            s.setdefault('serial', srnm.group(1))
        mv = BATTERY_MV.search(line) or BATTERY_MV_ALT.search(line)
        if mv:
            s.setdefault('battery_mv', int(mv.group(1)))
        source = POWER_SOURCE.search(line)
        if source:
            s.setdefault('power_source', source.group(1).strip())
        if PRECHARGE.search(line):
            s['precharge'] = True
        counters = COUNTERS.search(line)
        if counters:
            s.setdefault('boot_failures', int(counters.group(1)))
            s.setdefault('panic_failures', int(counters.group(2)))

    # --- output --------------------------------------------------------------
    def summary(self):
        """The lifted fields, plus what the console does not know.

        `attached` is never claimed: a port that opened is a port that opened.
        """
        out = dict(self._summary)
        out['known'] = {
            'port': t('Порт открылся, и из него прочитаны эти байты. Есть ли на другом конце '
                      'телефон, порт не сообщает.'),
            'fields_not_printed': [name for name in
                                   ('board', 'soc', 'build_tag', 'ecid', 'serial',
                                    'battery_mv', 'power_source', 'boot_failures')
                                   if name not in out],
        }
        return out

    def raw(self):
        """The stream exactly as it arrived, for the file the technician saves."""
        return '\n'.join(self._raw)
