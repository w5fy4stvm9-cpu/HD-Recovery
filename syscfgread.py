"""Read SysCfg from a phone sitting in Diags, over the serial console it presents.

This is the one place in the program that writes to a serial port. `serialport.Port` has no
write method on purpose - the log console must never talk back to a phone - so the console
client lives here, separate and explicit, and in this build it sends read commands only:
`syscfg list` and `syscfg print <KEY>`. A write command is not implemented here at all, which
is the strongest form of "no write control in this build".

What it is built from, all of it checked rather than guessed:
  * the phone in Diags enumerates as 05AC:1222 and appears as a COM port;
  * the console is plain text at 9600 8N1 with a `>` prompt;
  * the commands are `syscfg list` and `syscfg print <KEY>`, the same ones the Apple Wiki
    documents for Diags and the same ones windows_purplemode_a12-cfg (MIT) sends;
  * the answer is text, one key per line, and a key the device does not hold answers
    "not found" - which is not the same as a key that is empty, and is reported as such.

A key the device does not answer stays absent from `values`: the page shows nothing there
rather than a zero or a dash that would read as a value.
"""
import os
import re
import time

from pathlib import Path

import serialport

BAUD = 9600
# The commands this module can send. A write command is not in this tuple and cannot be
# reached from here: adding one is a deliberate change, not a flag.
READ_COMMANDS = ('syscfg list',)

PROMPT = '>'
# How long to wait for the console to answer one command, and how long to wait for the whole
# read. A phone that went away mid-read raises rather than returning half an answer as if it
# were whole.
ANSWER_SECONDS = 2.5
TOTAL_SECONDS = 40.0

MISSING_CONSOLE = ('Консоль Diags не отвечает на {port}. Телефон должен быть в режиме Diags, '
                   'а порт — тем, который он создал.')
NOT_WINDOWS = 'Чтение SysCfg с консоли возможно только в Windows.'


class ConsoleError(Exception):
    """Something the technician can act on: no port, a port that will not open, no answer."""

    def __init__(self, message, port=''):
        super().__init__(message)
        self.message = message
        self.port = port


def console_ports(table=None):
    """The COM ports on this machine, with whatever Windows says each one is."""
    found = []
    for name in (table if table is not None else serialport.ports()):
        info = serialport.port_info(name, table=None) if table is None else None
        found.append({'port': name, 'label': (info or {}).get('friendly') or name})
    return found


def looks_like_diags(info):
    """Whether a port's own description says it is the Diags serial interface.

    Windows names it "Diags CDC Serial" for 05AC:1222. The check is on the text because that
    is what the port reports; it is a hint for choosing the default, never a decision on its
    own - the technician can pick any port.
    """
    text = ' '.join(str((info or {}).get(key) or '') for key in ('friendly', 'name', 'vid', 'pid'))
    return bool(re.search(r'diag|cdc', text, re.I))


class Console:
    """A write-capable handle on one COM port, used only to send the read commands above."""

    def __init__(self, name, baud=BAUD):
        self.name = str(name or '')
        self.baud = int(baud)
        self._handle = None

    def open(self):
        if os.name != 'nt':
            raise ConsoleError(NOT_WINDOWS, self.name)
        import ctypes
        from ctypes import wintypes
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        path = '\\\\.\\' + self.name if re.fullmatch(r'COM\d+', self.name) else self.name
        handle = kernel.CreateFileW(path, 0x80000000 | 0x40000000, 0, None, 3, 0, None)
        if handle == wintypes.HANDLE(-1).value or handle is None:
            raise ConsoleError(serialport.describe_error(ctypes.get_last_error()), self.name)
        self._handle = handle
        try:
            self._configure(kernel, ctypes)
        except Exception:
            kernel.CloseHandle(handle)
            self._handle = None
            raise
        return self

    def _configure(self, kernel, ctypes):
        class DCB(ctypes.Structure):
            _fields_ = [('DCBlength', ctypes.c_ulong), ('BaudRate', ctypes.c_ulong),
                        ('flags', ctypes.c_ulong), ('wReserved', ctypes.c_ushort),
                        ('XonLim', ctypes.c_ushort), ('XoffLim', ctypes.c_ushort),
                        ('ByteSize', ctypes.c_ubyte), ('Parity', ctypes.c_ubyte),
                        ('StopBits', ctypes.c_ubyte), ('XonChar', ctypes.c_char),
                        ('XoffChar', ctypes.c_char), ('ErrorChar', ctypes.c_char),
                        ('EofChar', ctypes.c_char), ('EvtChar', ctypes.c_char),
                        ('wReserved1', ctypes.c_ushort)]
        dcb = DCB()
        dcb.DCBlength = ctypes.sizeof(DCB)
        if not kernel.GetCommState(self._handle, ctypes.byref(dcb)):
            raise ConsoleError(serialport.describe_error(ctypes.get_last_error()), self.name)
        dcb.BaudRate = self.baud
        dcb.ByteSize = 8
        dcb.Parity = 0
        dcb.StopBits = 0
        # 8N1, no flow control: the console on the other side expects exactly this.
        dcb.flags = (dcb.flags & ~0x1) | 0x1          # fBinary stays on
        dcb.flags &= ~(0x2 | 0x4)                     # no parity check, no parity output
        dcb.flags &= ~(0x4 | 0x8 | 0x10 | 0x20 | 0x100 | 0x200 | 0x1000 | 0x2000)
        if not kernel.SetCommState(self._handle, ctypes.byref(dcb)):
            raise ConsoleError(serialport.describe_error(ctypes.get_last_error()), self.name)

        class TIMEOUTS(ctypes.Structure):
            _fields_ = [('ReadIntervalTimeout', ctypes.c_ulong),
                        ('ReadTotalTimeoutMultiplier', ctypes.c_ulong),
                        ('ReadTotalTimeoutConstant', ctypes.c_ulong),
                        ('WriteTotalTimeoutMultiplier', ctypes.c_ulong),
                        ('WriteTotalTimeoutConstant', ctypes.c_ulong)]
        # Read returns as soon as a byte is there; a write gets a second to land.
        timeouts = TIMEOUTS(0xFFFFFFFF, 0, 200, 0, 1000)
        if not kernel.SetCommTimeouts(self._handle, ctypes.byref(timeouts)):
            raise ConsoleError(serialport.describe_error(ctypes.get_last_error()), self.name)

    def write(self, text):
        """Send one line. The only caller is `Console.ask`, and it only sends read commands."""
        if self._handle is None:
            raise ConsoleError(MISSING_CONSOLE.format(port=self.name), self.name)
        import ctypes
        from ctypes import wintypes
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        body = text.encode('ascii', 'replace') + b'\r'
        done = wintypes.DWORD(0)
        if not kernel.WriteFile(self._handle, body, len(body), ctypes.byref(done), None):
            raise ConsoleError(serialport.describe_error(ctypes.get_last_error()), self.name)
        return done.value

    def read(self, seconds=ANSWER_SECONDS, size=4096):
        """Whatever arrives until it stops arriving or `seconds` passes."""
        if self._handle is None:
            raise ConsoleError(MISSING_CONSOLE.format(port=self.name), self.name)
        import ctypes
        from ctypes import wintypes
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        chunks, deadline = [], time.monotonic() + seconds
        while time.monotonic() < deadline:
            buffer = ctypes.create_string_buffer(size)
            got = wintypes.DWORD(0)
            if not kernel.ReadFile(self._handle, buffer, size, ctypes.byref(got), None):
                code = ctypes.get_last_error()
                if code in (2, 22, 995):
                    raise ConsoleError(MISSING_CONSOLE.format(port=self.name), self.name)
                raise ConsoleError(serialport.describe_error(code), self.name)
            if got.value:
                chunks.append(buffer.raw[:got.value])
                deadline = time.monotonic() + 0.4    # a little more, in case it is still coming
        return b''.join(chunks).decode('utf-8', 'replace')

    def ask(self, command):
        """Send one read command and return its answer with the echoed line removed."""
        if command not in READ_COMMANDS and not re.fullmatch(r'syscfg print [A-Za-z#0-9]{4}', command):
            raise ConsoleError('not a read command: ' + command, self.name)
        self.write(command)
        text = self.read()
        return clean(text, command)

    def close(self):
        if self._handle is None:
            return
        import ctypes
        ctypes.WinDLL('kernel32', use_last_error=True).CloseHandle(self._handle)
        self._handle = None

    def __enter__(self):
        return self.open()

    def __exit__(self, *_):
        self.close()


def clean(text, command=''):
    """The answer without the echo of the command, the prompts, and the blank lines."""
    lines = []
    for line in (text or '').replace('\r', '\n').split('\n'):
        line = line.strip().strip(PROMPT).strip()
        if not line:
            continue
        if command and line.lower() == command.lower():
            continue
        lines.append(line)
    return '\n'.join(lines)


def parse_list(text):
    """The keys `syscfg list` reports, in the order the console printed them."""
    keys = []
    for line in (text or '').split('\n'):
        # A key is four characters and may end in '#' (MLB#, LCM#, Mod#, RMd#), which is not a
        # word character: a trailing \b would drop exactly those four keys.
        for token in re.findall(r'(?<![A-Za-z0-9#])[A-Z][A-Za-z0-9#]{3}(?![A-Za-z0-9#])', line):
            if token not in keys:
                keys.append(token)
    return keys


def parse_print(text):
    """The value `syscfg print` answered with, or None when the device does not hold the key.

    "not found" is the device saying it has no such key. An empty answer is the console saying
    nothing at all, and both are None here: neither is a value, and neither becomes a zero.
    """
    text = (text or '').replace('\r', '\n').strip()
    if not text or re.search(r'not found|unknown|error', text, re.I):
        return None
    first = text.split('\n')[0].strip().lstrip('>').strip()
    if ':' in first:
        first = first.split(':', 1)[1].strip()
    return first or None


def read_keys(console, keys, ask=None):
    """Read each key in turn. Returns what answered, and what did not.

    `ask` is the console's own method by default; a test passes its own function, which is how
    this is checked without a phone on the bench.
    """
    ask = ask or console.ask
    values, missing = {}, []
    for key in keys:
        answer = parse_print(ask('syscfg print ' + key))
        if answer is None:
            missing.append(key)
        else:
            values[key] = answer
    return values, missing


def read_all(port, keys, ask=None, open_port=None):
    """Open the console, read the key list and every key, and return the raw answer with it."""
    if os.name != 'nt' and open_port is None:
        raise ConsoleError(NOT_WINDOWS, port)
    opener = open_port or (lambda name: Console(name))
    console = opener(port)
    try:
        if hasattr(console, 'open'):
            console.open()
        listing = console.ask('syscfg list') if ask is None else ask('syscfg list')
        present = parse_list(listing)
        wanted = [key for key in keys if key in present] if present else list(keys)
        values, missing = read_keys(console, wanted, ask=ask)
        return {'status': 'ok', 'port': port, 'listed': present, 'values': values,
                'missing': missing, 'raw': listing}
    finally:
        if hasattr(console, 'close'):
            console.close()


def backup_path(folder, when=None):
    """Where the save-all action puts the answer: one file per read, never overwritten."""
    stamp = time.strftime('%Y%m%d-%H%M%S', time.localtime(when)) if when else time.strftime('%Y%m%d-%H%M%S')
    folder = Path(folder)
    candidate = folder / ('syscfg-%s.txt' % stamp)
    index = 1
    while candidate.exists():
        candidate = folder / ('syscfg-%s-%d.txt' % (stamp, index))
        index += 1
    return candidate


def backup_text(result):
    """The backup as a file a person can read: the port, the time, the list, every answer."""
    lines = ['HD Recovery SysCfg backup',
             'port: ' + str(result.get('port') or ''),
             'read: ' + time.strftime('%Y-%m-%d %H:%M:%S'),
             'listed: ' + ' '.join(result.get('listed') or []),
             '']
    for key in sorted(result.get('values') or {}):
        lines.append('%-6s %s' % (key, result['values'][key]))
    for key in sorted(result.get('missing') or []):
        lines.append('%-6s %s' % (key, '(not answered)'))
    raw = (result.get('raw') or '').strip()
    if raw:
        lines += ['', '--- syscfg list, as the console printed it ---', raw]
    return '\n'.join(lines) + '\n'
