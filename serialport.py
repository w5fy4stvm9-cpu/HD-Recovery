"""A UART console port for the boot terminal: read only on the wire, and the modem lines
left exactly as they were found.

Why this is not a serial library: pyserial writes a DCB on open that sets fDtrControl and
fRtsControl from its own state, and both default to asserted. On a rig where DTR or RTS is
wired to a reset or DFU line, opening the port that way resets the phone. This module opens
the port, keeps the DCB it finds, and changes only the line format and the speed, so DTR and
RTS stay where they were.

Nothing here ever calls WriteFile. The handle carries write access because Windows requires
it for SetCommState, not because a byte is sent.
"""
import os
import re
import sys
import threading

BAUD_DEFAULT = 115200
# The rates a UART rig actually gets set to. A wrong rate gives mojibake, not a fault, so
# the page offers these and still accepts any number in range.
BAUD_RATES = (9600, 19200, 38400, 57600, 115200, 230400, 460800, 921600)
BYTESIZE, PARITY, STOPBITS = 8, 'N', 1

ERROR_ACCESS_DENIED = 5
ERROR_FILE_NOT_FOUND = 2


def port_number(name):
    """COMn sorted by n, so COM10 comes after COM9 and not before it."""
    match = re.search(r'(\d+)\s*$', str(name or ''))
    return int(match.group(1)) if match else 0


def parse_baud(value):
    """A baud rate the port can be opened at, or 0 when the text is not one."""
    text = str(value or '').strip()
    if not re.fullmatch(r'\d{2,7}', text):
        return 0
    rate = int(text)
    return rate if 50 <= rate <= 4000000 else 0


def describe_error(code):
    """What a failed open means, as a key the page turns into the technician's language."""
    if code == ERROR_ACCESS_DENIED:
        return 'port_busy'
    if code == ERROR_FILE_NOT_FOUND:
        return 'port_missing'
    return 'port_failed'


def ports():
    """The serial ports this machine has. Windows keeps the list in the registry."""
    if os.name != 'nt':
        return []
    try:
        import winreg
    except ImportError:
        return []
    found = []
    try:
        key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r'HARDWARE\DEVICEMAP\SERIALCOMM')
    except OSError:
        return []
    try:
        index = 0
        while True:
            try:
                _name, value, _kind = winreg.EnumValue(key, index)
            except OSError:
                break
            if value:
                found.append(str(value))
            index += 1
    finally:
        winreg.CloseKey(key)
    return sorted(set(found), key=port_number)


class PortClosed(Exception):
    """The port is gone: unplugged, or the phone reset the cable."""


class Port:
    """One open console port. Read only: there is no write method on purpose."""

    def __init__(self, name, baud=BAUD_DEFAULT):
        self.name = str(name or '')
        self.baud = parse_baud(baud) or BAUD_DEFAULT
        self._handle = None
        self._lock = threading.RLock()
        self.wrote_settings = None  # None until open: False means the DCB was left alone
        self.lines_left = None   # what the DCB said about DTR and RTS when we opened it

    def open(self):
        """Open the port, keeping the modem lines where they are. Returns self."""
        if os.name != 'nt':
            raise OSError('serial ports need Windows')
        import ctypes
        from ctypes import wintypes
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        path = '\\\\.\\' + self.name if re.fullmatch(r'COM\d+', self.name) else self.name
        handle = kernel.CreateFileW(path,
                                   0x80000000 | 0x40000000,  # GENERIC_READ | GENERIC_WRITE
                                   0,                        # share mode 0: Windows gives no share
                                   None, 3, 0, None)         # OPEN_EXISTING, no overlapped I/O
        if handle == wintypes.HANDLE(-1).value or handle is None:
            code = ctypes.get_last_error()
            raise PortError(describe_error(code), self.name, code)
        self._handle = handle
        try:
            self._configure(kernel, ctypes)
        except Exception:
            kernel.CloseHandle(handle)
            self._handle = None
            raise
        return self

    def _configure(self, kernel, ctypes):
        """Line format and speed only; fDtrControl and fRtsControl are copied unchanged."""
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
            raise PortError('port_failed', self.name, ctypes.get_last_error())
        # Remember what the lines were doing, so the page can say what it found.
        self.lines_left = {'dtr': bool(dcb.flags & (1 << 4)), 'rts': bool(dcb.flags & (1 << 12))}
        # If the port already carries the format and speed he asked for, do not write the
        # DCB at all. Most rigs are already at 115200 8-N-1, and then connecting is an open
        # and nothing else: no write reaches the driver's settings.
        already = (dcb.BaudRate == self.baud and dcb.ByteSize == BYTESIZE
                   and dcb.Parity == 0 and dcb.StopBits == 0)
        if already:
            self.wrote_settings = False
        else:
            self.wrote_settings = True
        if not self.wrote_settings:
            self._set_timeouts(kernel, ctypes)
            return
        dcb.BaudRate = self.baud
        dcb.ByteSize = BYTESIZE
        dcb.Parity = 0      # NOPARITY
        dcb.StopBits = 0    # ONESTOPBIT
        flags = dcb.flags
        flags &= ~(1 << 0)  # fBinary off is invalid on Win32; keep binary on
        flags |= (1 << 0)
        flags &= ~(1 << 1)  # fParity off
        flags &= ~(1 << 2)  # fOutxCtsFlow off
        flags &= ~(1 << 3)  # fOutxDsrFlow off
        flags &= ~(1 << 9)  # fInX off
        flags &= ~(1 << 8)  # fOutX off
        flags &= ~(1 << 14) # fAbortOnError off
        # fDtrControl (bits 4-5) and fRtsControl (bits 12-13) are deliberately untouched.
        dcb.flags = flags
        if not kernel.SetCommState(self._handle, ctypes.byref(dcb)):
            raise PortError('port_failed', self.name, ctypes.get_last_error())
        kernel.SetupComm(self._handle, 1 << 16, 1 << 12)
        self._set_timeouts(kernel, ctypes)

    def _set_timeouts(self, kernel, ctypes):
        """Read what is there and come back at once: the panel polls, it must never block."""
        class TIMEOUTS(ctypes.Structure):
            _fields_ = [('ReadIntervalTimeout', ctypes.c_ulong),
                        ('ReadTotalTimeoutMultiplier', ctypes.c_ulong),
                        ('ReadTotalTimeoutConstant', ctypes.c_ulong),
                        ('WriteTotalTimeoutMultiplier', ctypes.c_ulong),
                        ('WriteTotalTimeoutConstant', ctypes.c_ulong)]

        # The write timeouts are set for symmetry and never used: nothing is written.
        timeouts = TIMEOUTS(0xFFFFFFFF, 0, 0, 0, 0)
        kernel.SetCommTimeouts(self._handle, ctypes.byref(timeouts))

    def read(self, size=4096):
        """Whatever the phone has printed since the last call. Never writes."""
        if self._handle is None:
            raise PortClosed(self.name)
        import ctypes
        from ctypes import wintypes
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        buffer = ctypes.create_string_buffer(size)
        got = wintypes.DWORD(0)
        if not kernel.ReadFile(self._handle, buffer, size, ctypes.byref(got), None):
            code = ctypes.get_last_error()
            if code in (2, 22, 995):   # file not found, bad handle, operation aborted
                raise PortClosed(self.name)
            raise PortError(describe_error(code), self.name, code)
        return buffer.raw[:got.value]

    def close(self):
        with self._lock:
            if self._handle is None:
                return
            import ctypes
            from ctypes import wintypes
            ctypes.WinDLL('kernel32', use_last_error=True).CloseHandle(self._handle)
            self._handle = None


class PortError(Exception):
    """An open or read that failed, with the reason the page shows."""

    def __init__(self, key, port, code=0):
        super().__init__('%s: %s' % (port, key))
        self.key = key
        self.port = port
        self.code = code
