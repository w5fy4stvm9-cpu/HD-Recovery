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
import threading

BAUD_DEFAULT = 115200
# The rates a UART rig actually gets set to. A wrong rate gives mojibake, not a fault, so
# the page offers these and still accepts any number in range.
BAUD_RATES = (9600, 19200, 38400, 57600, 115200, 230400, 460800, 921600)
BYTESIZE, PARITY, STOPBITS = 8, 'N', 1

ERROR_ACCESS_DENIED = 5
ERROR_FILE_NOT_FOUND = 2
# Windows answers CreateFile on a COM name that does not exist with ERROR_INVALID_HANDLE
# (6), not with ERROR_FILE_NOT_FOUND (2). Found by running the smoke path on a real
# Windows runner: COM250 returned 6, and the pane would have told a technician the port
# failed instead of telling him it is not there. Both codes mean the same thing here.
ERROR_INVALID_HANDLE = 6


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
    if code in (ERROR_FILE_NOT_FOUND, ERROR_INVALID_HANDLE):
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
            # A COM name that no driver answers can get this far: CreateFile succeeds and
            # the handle is refused here with ERROR_INVALID_HANDLE. Found by the Windows
            # smoke path, which is the only place this call has ever run.
            code = ctypes.get_last_error()
            raise PortError(describe_error(code), self.name, code)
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
            code = ctypes.get_last_error()
            raise PortError(describe_error(code), self.name, code)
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


# A phone never presents itself as a COM port. When a COM port exists and carries a
# phone's console, the thing on the wire is a USB-to-UART bridge inside a cable, and the
# bridge has a vendor ID. Naming it is the difference between "wrong port" and "there is
# no cable here at all", which is the only question a technician actually has.
VENDORS = {
    '0403': 'FTDI',
    '10c4': 'Silicon Labs',
    '1a86': 'WCH',
    '067b': 'Prolific',
    '2341': 'Arduino',
}

# Apple's own vendor ID is here on purpose: if a COM port claims it, that port is still not
# a UART bridge, and the page must not let it look like one.
APPLE_VID = '05ac'


def describe(vid, pid, friendly=''):
    """What one USB device behind a COM port is, in the terms the page needs."""
    vid = str(vid or '').lower()
    pid = str(pid or '').lower()
    vendor = VENDORS.get(vid, '')
    bridge = bool(vendor) and vid != APPLE_VID
    if friendly:
        label = friendly
    elif bridge:
        label = vendor + ' ' + pid.upper() if pid else vendor
    elif vid == APPLE_VID:
        label = 'Apple'
    elif vid:
        label = vid.upper() + ':' + pid.upper()
    else:
        label = ''
    return {'vid': vid, 'pid': pid, 'vendor': vendor, 'bridge': bridge, 'label': label}


_ADAPTERS = {'at': -100.0, 'table': {}}


def adapters(max_age=2.0):
    """{port: what is behind it} for every COM port Windows enumerates over USB.

    Read from the registry rather than by opening anything: the Enum key holds the vendor
    and product IDs, and the driver's own PortName value is under Device Parameters. A port
    that is not on USB at all (a legacy port, a virtual port) simply is not in this map, and
    the page says so rather than pretending it is a cable.
    """
    if os.name != 'nt':
        return {}
    import time
    if max_age and time.monotonic() - _ADAPTERS['at'] < max_age:
        return dict(_ADAPTERS['table'])
    try:
        import winreg
    except ImportError:
        return {}
    found = {}
    try:
        usb = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r'SYSTEM\CurrentControlSet\Enum\USB')
    except OSError:
        return {}
    try:
        index = 0
        while True:
            try:
                keyname = winreg.EnumKey(usb, index)
            except OSError:
                break
            index += 1
            if not keyname.upper().startswith('VID_') or '&PID_' not in keyname.upper():
                continue
            head = keyname.split('&')
            vid = head[0][4:]
            pid = head[1][4:]
            try:
                instance_key = winreg.OpenKey(usb, keyname)
            except OSError:
                continue
            try:
                instance = 0
                while True:
                    try:
                        name = winreg.EnumKey(instance_key, instance)
                    except OSError:
                        break
                    instance += 1
                    port = _port_name(winreg, instance_key, name)
                    if not port:
                        continue
                    friendly = _value(winreg, instance_key, name, 'FriendlyName')
                    found[port] = describe(vid, pid, friendly)
            finally:
                winreg.CloseKey(instance_key)
    finally:
        winreg.CloseKey(usb)
    _ADAPTERS['at'] = time.monotonic()
    _ADAPTERS['table'] = dict(found)
    return found


def _value(winreg, parent, instance, name):
    try:
        key = winreg.OpenKey(parent, instance)
    except OSError:
        return ''
    try:
        value, _kind = winreg.QueryValueEx(key, name)
        return str(value or '')
    except OSError:
        return ''
    finally:
        winreg.CloseKey(key)


def _port_name(winreg, parent, instance):
    """The COMn a driver assigned to this device, or '' when it assigned none."""
    try:
        params = winreg.OpenKey(parent, instance + r'\Device Parameters')
    except OSError:
        return ''
    try:
        value, _kind = winreg.QueryValueEx(params, 'PortName')
        return str(value or '')
    except OSError:
        return ''
    finally:
        winreg.CloseKey(params)


def port_info(port, table=None):
    """What is behind one port. Unknown ports answer honestly: not a known bridge."""
    known = adapters() if table is None else table
    return known.get(str(port or ''), describe('', '', ''))
