"""The USB line, timed: when a device enumerated, what mode it was in, when it went away.

The device card answers one question - which mode is the phone in now - and the probe behind
it runs every few seconds. A phone that sits in DFU for two seconds and drops leaves no trace
in that answer: by the next probe it is gone, and the card says what it said before the phone
was ever plugged in. This module keeps the order of the events and the moment each one was
observed, which is the one thing a technician cannot do by eye.

Where the times come from, in the order the panel trusts them:

  * the operating system's own device notification, which the bus sends when a device is
    enumerated or lost. The time written down is the moment this program was told, taken at
    the top of the window procedure before the message is even unpacked, and it is the time
    the event carries for ever - never the moment a page got round to drawing it.
  * the app's existing probe (core.attached_reading, the reader the device card shows through
    devicestate). When the bus notification is not available this is also the source of the
    connect and disconnect times, and the panel says so: those times are the moments a
    several-second probe looked, not the moments the bus moved.

What an event is: a reading, and when it was taken. What it is not: a reason. Nothing here
says why a device dropped, because nothing here can know that. A mode that could not be read
is written as not read, and an identifier that was not in that reading stays empty on that
event - it is never filled from the event before it.
"""
import os
import queue
import re
import threading
import time
from datetime import datetime

import devicestate

KINDS = ('connect', 'mode', 'disconnect')
MAX_EVENTS = 400      # what is kept, and what the export writes
PANEL_EVENTS = 80     # what the page is sent on every poll

# The state of one field on one event. A value, or the honest reason there is none: the two
# are different answers, and an empty string alone would read as "read and blank".
READ = 'read'
NOT_READ = 'not-read'
NOT_DETERMINED = 'not-determined'

# The USB device interface class. A notification registered for this class arrives once per
# device, not once per interface, which is what makes it a device count rather than a pile of
# endpoints.
GUID_DEVINTERFACE_USB_DEVICE = '{A5DCBF10-6530-11D2-901F-00C04FB951ED}'
WM_DEVICECHANGE = 0x0219
WM_QUIT = 0x0012
DBT_DEVICEARRIVAL = 0x8000
DBT_DEVICEREMOVECOMPLETE = 0x8004
DBT_DEVTYP_DEVICEINTERFACE = 0x00000005

# "USB\VID_05AC&PID_1281\..." as the descriptor carries it. The product id is written down as
# the fact it is; it is never turned into a mode, because the mode is the word the bootloader
# prints and a pid is not that word.
VID_PID = re.compile(r'VID_([0-9A-Fa-f]{4})&PID_([0-9A-Fa-f]{4})', re.I)

# A chip id that lockdown printed as a decimal number, and nothing else: an error sentence or
# a value already in another form is not a number this module may rewrite.
CHIP_ID = re.compile(r'\d{1,10}')
# A chip id or an ECID printed as bare hex, with no 0x in front: letters in it settle that it
# is not a decimal number, which is the only case where guessing the base is safe.
BARE_HEX = re.compile(r'[0-9A-Fa-f]{9,16}')

FIELD_KEYS = ('seq', 'at', 'kind', 'source', 'mode', 'mode_word', 'mode_state', 'cpid',
              'ecid', 'cpid_hex', 'ecid_hex', 'ids_state', 'serial', 'pid', 'pwnd',
              'held_ms', 'after_ms', 'read_ms')

KIND_KEYS = {'connect': 'Устройство подключилось', 'mode': 'Режим сменился',
             'disconnect': 'Устройство отключилось'}


def stamp(at):
    """A moment as the page and the export print it: local time, to the millisecond."""
    return at.strftime('%Y-%m-%dT%H:%M:%S.') + '%03d' % (at.microsecond // 1000)


def usb_ids(path):
    """(vendor, product) as the descriptor spelled them, or ('', '') when it did not."""
    found = VID_PID.search(str(path or ''))
    if not found:
        return '', ''
    return '0x' + found.group(1).upper(), '0x' + found.group(2).upper()


def ecid_text(value):
    """The ECID in the one form the app shows everywhere: sixteen hex digits, 0x in front.

    The readers do not agree on a form - lockdown answers UniqueChipID in decimal, the bootloader
    prints hex - and the technician compares this number across screens, so the display is
    normalised here and only here. What each reader answered stays on the event beside it: the
    two forms of this number do not always agree bit for bit, and the record keeps both.
    """
    text = str(value or '').strip()
    if not text:
        return ''
    try:
        return '0x%016X' % int(text, 0)
    except ValueError:
        pass
    if BARE_HEX.fullmatch(text):
        return '0x%016X' % int(text, 16)
    return text


def chip_id_text(value):
    """The SoC's chip id as the CPID the rest of the app prints.

    Lockdown answers ChipID in decimal (33025 on an A14) and every other tool prints the same
    number in hex (0x8015); the app's own field table already turns one into the other the same
    way (extensions.py, '%04X'). A value that is not a run of digits is left exactly as it came,
    because then it is not a number this can convert.
    """
    text = str(value or '').strip()
    if CHIP_ID.fullmatch(text):
        return '0x%04X' % int(text)
    return text


def reading_fields(reading):
    """The mode and the identifiers from one look at the bus.

    The parse is devicestate's, the same one the device card shows, so the timeline and the
    card beside it cannot name the same phone two different ways. A phone in Normal mode prints
    nothing through irecovery - it answers on usbmux instead - so its identifiers come from the
    normal-mode reader, handed over as `identity` by the caller that took this reading. A phone
    that was locked or had not trusted the computer answers nothing there, and the event says
    the values were not read rather than showing a zero.

    The ECID is printed exactly as its own reader printed it: lockdown answers in decimal and
    the bootloader prints hex, and the two do not always agree bit for bit on the same chip.
    Turning one into the other would hide that, so each row keeps the form it was given.
    """
    reading = reading or {}
    mode = str(reading.get('mode') or '')
    output = str(reading.get('output') or '')
    out = {'mode': '', 'mode_word': '', 'mode_state': NOT_DETERMINED, 'cpid': '', 'ecid': '',
           'serial': '', 'pwnd': ''}
    if mode in ('', 'noengine', 'absent'):
        return out
    if output.strip():
        state = devicestate.read(output)
        named = str(state.get('mode') or '')
        if named not in ('', 'absent', 'unknown'):
            out['mode'] = named
            out['mode_word'] = str(state.get('mode_word') or '')
            out['cpid'] = str(state.get('cpid') or '')
            out['ecid'] = str(state.get('ecid') or '')
            out['serial'] = str(state.get('serial') or '')
            out['pwnd'] = str(state.get('pwned_marker') or '')
    else:
        out['mode'] = mode
        identity = reading.get('identity') or {}
        if mode == 'booted' and isinstance(identity, dict):
            out['cpid'] = str(identity.get('cpid') or '')
            out['ecid'] = str(identity.get('ecid') or '')
    if out['mode']:
        out['mode_state'] = READ
    return out


class Timeline:
    """The events, in the order they were observed, under one lock.

    The lock is what makes the timeline survive a busy window: an event is written down here,
    on the thread that observed it, and the page only ever reads a copy. A page that is
    drawing, or slow, or closed cannot delay an event or lose one.
    """

    def __init__(self, now=datetime.now, limit=MAX_EVENTS):
        self._now = now
        self._limit = limit
        self._lock = threading.RLock()
        self._events = []
        self._seq = 0
        self._revision = 0
        self._running = False
        self._bus = False           # the bus notification is the source of presence
        self._attached = False
        self._gen = 0               # bumps on every connect and disconnect
        self._mode_key = None       # what the last mode event said, so a repeat is not a row
        self._last_at = None
        self._connect_at = None

    # -- state ---------------------------------------------------------------------------

    def running(self):
        with self._lock:
            return self._running

    def generation(self):
        """The number a read carries so a late answer cannot be filed under a new device."""
        with self._lock:
            return self._gen

    def attached(self):
        with self._lock:
            return self._attached

    def set_bus(self, on):
        with self._lock:
            self._bus = bool(on)

    def start(self):
        with self._lock:
            if not self._running:
                self._running = True
                self._revision += 1

    def stop(self):
        """Stop writing. Presence is forgotten: nothing is being observed any more, so a
        recording started again must not assume the phone it saw last time is still there."""
        with self._lock:
            if self._running:
                self._running = False
                self._attached = False
                self._mode_key = None
                self._revision += 1

    def clear(self):
        """Forget everything, including which phone was on the bus.

        A clear is not a disconnect: it says nothing happened, which is why the next connect
        is written down even if the phone never moved.
        """
        with self._lock:
            self._events = []
            self._seq = 0
            self._mode_key = None
            self._attached = False
            self._last_at = None
            self._connect_at = None
            self._revision += 1

    def snapshot(self, limit=None):
        with self._lock:
            events = self._events if limit is None else self._events[-limit:]
            return [dict(event) for event in events]

    def panel(self, source='none', reason=''):
        with self._lock:
            events = [dict(event) for event in self._events[-PANEL_EVENTS:]]
            return {'running': self._running, 'source': source, 'reason': reason,
                    'events': events, 'count': len(self._events),
                    'attached': self._attached, 'revision': self._revision}

    # -- writing -------------------------------------------------------------------------

    def _add(self, kind, at=None, source='usb', **fields):
        at = at or self._now()
        if isinstance(at, (int, float)):
            at = datetime.fromtimestamp(at)
        event = dict.fromkeys(FIELD_KEYS, '')
        event.update({'kind': kind, 'source': source, 'mode_state': NOT_READ,
                      'ids_state': NOT_READ, 'held_ms': None, 'after_ms': None, 'read_ms': None})
        event.update({key: value for key, value in fields.items() if key in event})
        with self._lock:
            self._seq += 1
            event['seq'] = self._seq
            event['at'] = stamp(at)
            if self._last_at is not None:
                event['after_ms'] = max(0, int(round((at - self._last_at).total_seconds() * 1000)))
            self._last_at = at
            if kind == 'disconnect' and self._connect_at is not None:
                event['held_ms'] = max(0, int(round((at - self._connect_at).total_seconds() * 1000)))
            self._events.append(event)
            del self._events[:-self._limit]
            self._revision += 1
        return dict(event)

    def connect(self, at=None, pid='', source='usb'):
        """A device appeared. The mode is not read yet, and the event says exactly that."""
        with self._lock:
            if not self._running:
                return None
            self._gen += 1
            self._attached = True
            self._mode_key = None
            event = self._add('connect', at=at, source=source, pid=pid)
            self._connect_at = at or self._now()
            return event

    def disconnect(self, at=None, source='usb'):
        """A device went away, and how long it had been there when it did."""
        with self._lock:
            if not self._running:
                return None
            self._gen += 1
            self._attached = False
            self._mode_key = None
            event = self._add('disconnect', at=at, source=source)
            self._connect_at = None
            return event

    def note_mode(self, mode='', word='', cpid='', ecid='', serial='', pwnd='', pid='',
                  state=READ, at=None, source='usb', gen=None, read_ms=None):
        """One reading of the mode, written down when it says something the last one did not.

        A repeat is not a row: a probe that answers DFU every two seconds would otherwise fill
        the list with one state, and the change the technician is looking for would scroll out
        of it.
        """
        with self._lock:
            if not self._running:
                return None
            if gen is not None and gen != self._gen:
                # The answer came back for a device that has since left. Filing it under the
                # phone on the bus now would put a mode on the wrong device.
                return None
            named = state == READ
            mode = str(mode or '') if named else ''
            key = (mode, str(pwnd or '')) if named else ('', state)
            if key == self._mode_key:
                return None
            self._mode_key = key
            return self._add('mode', at=at, source=source, mode=mode,
                             mode_word=str(word or '') if named else '',
                             mode_state=state, cpid=str(cpid or '') if named else '',
                             ecid=str(ecid or '') if named else '',
                             # The two forms the page prints, beside the values as they were
                             # read: one form on every row, both readers' own values kept.
                             cpid_hex=chip_id_text(cpid) if named else '',
                             ecid_hex=ecid_text(ecid) if named else '',
                             serial=str(serial or '') if named else '',
                             pwnd=str(pwnd or '') if named else '',
                             ids_state=READ if (named and (cpid or ecid)) else NOT_READ,
                             pid=str(pid or ''), read_ms=read_ms)

    def note_reading(self, reading, gen=None, read_ms=None, at=None):
        """A full reading from the shared reader: the mode, and the identifiers it printed."""
        reading = reading or {}
        fields = reading_fields(reading)
        mode = str(reading.get('mode') or '')
        if fields['mode_state'] != READ and not self._attached:
            # Nothing is on the bus, so there is no mode to write down: a row here would read
            # as a phone that was there and could not be named. While a device is attached the
            # same answer is worth a row - it says the reading at that moment named nothing.
            return None
        return self.note_mode(mode=fields['mode'], word=fields['mode_word'],
                              cpid=fields['cpid'], ecid=fields['ecid'],
                              serial=fields['serial'], pwnd=fields['pwnd'],
                              state=fields['mode_state'], at=at, source='usb',
                              gen=gen, read_ms=read_ms)

    def note_probe(self, mode, pwnd='', at=None):
        """What the app's own probe saw, which is also the only source when the bus is silent.

        While the bus notification runs it owns presence: a probe that finds nothing is a
        probe that could not read, not a device that left, and it must not write a disconnect
        over the one the bus will send.
        """
        mode = str(mode or '')
        if not mode:
            return None
        with self._lock:
            if not self._running:
                return None
            if self._bus:
                if mode in ('absent', 'noengine'):
                    return None
                return self.note_mode(mode=mode, pwnd=pwnd, at=at, source='probe')
            if mode == 'noengine':
                # Nothing was read at all: no engine is not a phone that left.
                return None
            if mode == 'absent':
                return self.disconnect(at=at, source='probe') if self._attached else None
            if not self._attached:
                self.connect(at=at, source='probe')
            return self.note_mode(mode=mode, pwnd=pwnd, at=at, source='probe')


class DeviceChanges:
    """Windows' own word that a device was plugged in or taken out, on a thread of its own.

    A window that is created and never shown receives WM_DEVICECHANGE for the USB device
    interface class, and the moment is taken at the top of the window procedure: it is the
    moment this program was told, and it does not move afterwards.
    """

    def __init__(self, on_event):
        self._on = on_event
        self._thread = None
        self._stop = threading.Event()
        self._ready = threading.Event()
        self._ok = False
        self._reason = ''
        self._keep = []          # ctypes objects that must outlive the thread
        self._user32 = None
        self._hwnd = None
        self._notify = None
        self._tid = 0
        self._class = ''

    def start(self):
        if os.name != 'nt':
            self._reason = 'not-windows'
            return False, self._reason
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        self._ready.wait(4.0)
        return self._ok, self._reason

    def stop(self):
        self._stop.set()
        try:
            if self._user32 and self._tid:
                self._user32.PostThreadMessageW(self._tid, WM_QUIT, 0, 0)
        except Exception:  # noqa: BLE001 - a thread that will not wake is not fatal
            pass
        if self._thread:
            self._thread.join(2.0)

    def _run(self):
        try:
            self._open()
        except Exception as error:  # noqa: BLE001 - the reason is what the panel reports
            self._ok = False
            self._reason = '%s: %s' % (type(error).__name__, str(error)[:180])
            self._ready.set()
            return
        self._ok = True
        self._ready.set()
        try:
            self._loop()
        except Exception as error:  # noqa: BLE001 - the loop ends, the timeline keeps its rows
            self._reason = '%s: %s' % (type(error).__name__, str(error)[:180])
        finally:
            self._close()

    def _open(self):
        import ctypes
        import uuid
        from ctypes import wintypes
        user32 = ctypes.WinDLL('user32', use_last_error=True)
        kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
        self._user32 = user32

        class GUID(ctypes.Structure):
            _fields_ = [('Data1', wintypes.DWORD), ('Data2', wintypes.WORD),
                        ('Data3', wintypes.WORD), ('Data4', ctypes.c_ubyte * 8)]

        class DeviceInterface(ctypes.Structure):
            _fields_ = [('size', wintypes.DWORD), ('devicetype', wintypes.DWORD),
                        ('reserved', wintypes.DWORD), ('guid', GUID),
                        ('name', wintypes.WCHAR * 1)]

        class WindowClass(ctypes.Structure):
            _fields_ = [('style', wintypes.UINT), ('proc', ctypes.c_void_p),
                        ('clsExtra', ctypes.c_int), ('wndExtra', ctypes.c_int),
                        ('instance', wintypes.HINSTANCE), ('icon', wintypes.HANDLE),
                        ('cursor', wintypes.HANDLE), ('background', wintypes.HANDLE),
                        ('menu', wintypes.LPCWSTR), ('name', wintypes.LPCWSTR)]

        # Where the name starts in the message Windows sends, taken from the structure rather
        # than from a number written here: the three DWORDs and the GUID are 28 bytes, and a
        # hard-coded 28 is the kind of constant that is right until it is not.
        name_offset = DeviceInterface.name.offset

        procedure = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT,
                                       wintypes.WPARAM, wintypes.LPARAM)

        def window_proc(hwnd, message, wparam, lparam):
            when = time.time()          # before anything is unpacked: the moment we were told
            try:
                if message == WM_DEVICECHANGE and wparam in (DBT_DEVICEARRIVAL,
                                                             DBT_DEVICEREMOVECOMPLETE):
                    kind = ctypes.cast(lparam, ctypes.POINTER(wintypes.DWORD))[1]
                    if kind == DBT_DEVTYP_DEVICEINTERFACE:
                        path = ctypes.wstring_at(int(lparam) + name_offset)
                        self._on('arrival' if wparam == DBT_DEVICEARRIVAL else 'removal',
                                 path, when)
            except Exception:  # noqa: BLE001 - a message this cannot read is not a crash
                pass
            return user32.DefWindowProcW(hwnd, message, wparam, lparam)

        callback = procedure(window_proc)
        self._keep.append(callback)
        kernel32.GetModuleHandleW.restype = wintypes.HMODULE
        kernel32.GetCurrentThreadId.restype = wintypes.DWORD
        user32.CreateWindowExW.restype = wintypes.HWND
        user32.DefWindowProcW.restype = ctypes.c_ssize_t
        instance = kernel32.GetModuleHandleW(None)
        self._class = 'HDRecoveryUsbWatch%d' % id(self)
        window_class = WindowClass()
        window_class.proc = ctypes.cast(callback, ctypes.c_void_p)
        window_class.instance = instance
        window_class.name = self._class
        self._keep.append(window_class)
        if not user32.RegisterClassW(ctypes.byref(window_class)):
            raise OSError(ctypes.get_last_error(), 'RegisterClassW')
        # Created and never shown. Not a message-only window: Windows documents that shape as
        # not receiving broadcasts, and a window that is simply never shown receives them.
        hwnd = user32.CreateWindowExW(0, self._class, self._class, 0, 0, 0, 0, 0,
                                      None, None, instance, None)
        if not hwnd:
            raise OSError(ctypes.get_last_error(), 'CreateWindowExW')
        self._hwnd = hwnd
        device_filter = DeviceInterface()
        device_filter.size = ctypes.sizeof(DeviceInterface)
        device_filter.devicetype = DBT_DEVTYP_DEVICEINTERFACE
        device_filter.guid = GUID.from_buffer_copy(
            uuid.UUID(GUID_DEVINTERFACE_USB_DEVICE).bytes_le)
        self._keep.append(device_filter)
        user32.RegisterDeviceNotificationW.restype = ctypes.c_void_p
        notify = user32.RegisterDeviceNotificationW(hwnd, ctypes.byref(device_filter), 0)
        if not notify:
            raise OSError(ctypes.get_last_error(), 'RegisterDeviceNotificationW')
        self._notify = notify
        self._tid = kernel32.GetCurrentThreadId()

    def _loop(self):
        import ctypes
        from ctypes import wintypes
        user32 = self._user32
        message = wintypes.MSG()
        while not self._stop.is_set():
            got = user32.GetMessageW(ctypes.byref(message), None, 0, 0)
            if got in (0, -1):
                return
            user32.TranslateMessage(ctypes.byref(message))
            user32.DispatchMessageW(ctypes.byref(message))

    def _close(self):
        try:
            if self._user32 and self._notify:
                self._user32.UnregisterDeviceNotification(self._notify)
            if self._user32 and self._hwnd:
                self._user32.DestroyWindow(self._hwnd)
            if self._user32 and self._class:
                self._user32.UnregisterClassW(self._class, None)
        except Exception:  # noqa: BLE001 - shutting down, nothing left to report to
            pass


class Watcher:
    """The two threads the timeline runs on: the bus notification, and the mode reads.

    The bus thread only stamps and writes down; it never waits for a read. The reader thread
    spawns the mode reader, which can take a second or more, and a removal that arrives while
    it runs is still written down at the moment it arrived. That is the whole reason for two
    threads: one blocked on a read is one that stamps the next event late.
    """

    def __init__(self, timeline, read, changes=None):
        self._timeline = timeline
        self._read = read
        # A factory, not an instance: the source needs the callback this watcher owns, and a
        # test needs to hand in a source it can fire by hand.
        self._changes_factory = changes or DeviceChanges
        self._changes = None
        # Reentrant: start() and stop() answer with status() while they hold this lock, and a
        # plain lock would make the panel wait for the call that was answering it.
        self._lock = threading.RLock()
        self._stop = threading.Event()
        self._queue = queue.Queue()
        self._thread = None
        self._running = False
        self._source = 'none'
        self._reason = ''

    def status(self):
        with self._lock:
            return {'running': self._running, 'source': self._source, 'reason': self._reason}

    def running(self):
        return self.status()['running']

    def source(self):
        return self.status()['source']

    def reason(self):
        return self.status()['reason']

    def start(self):
        with self._lock:
            if self._running:
                return self.status()
            changes = self._changes_factory(self._bus_event)
            self._changes = changes
            ok, reason = changes.start()
            self._source = 'usb' if ok else 'probe'
            self._reason = '' if ok else str(reason or '')
            self._stop.clear()
            self._timeline.set_bus(ok)
            self._timeline.start()
            self._running = True
            self._thread = threading.Thread(target=self._reader_loop, daemon=True)
            self._thread.start()
            # The state the phone is in when recording starts, so the panel opens with a
            # reading rather than an empty list over a phone that is already on the cable.
            self._queue.put(self._timeline.generation())
            return self.status()

    def stop(self):
        with self._lock:
            if not self._running:
                return self.status()
            self._running = False
            self._stop.set()
            changes, self._changes = self._changes, None
        if changes:
            changes.stop()
        self._queue.put(None)
        if self._thread:
            self._thread.join(2.0)
            self._thread = None
        self._timeline.stop()
        return self.status()

    def _bus_event(self, kind, path, when):
        at = datetime.fromtimestamp(when)
        with self._lock:
            if not self._running:
                return
            if kind == 'arrival':
                self._timeline.connect(at=at, pid=usb_ids(path)[1], source='usb')
                self._queue.put(self._timeline.generation())
            else:
                self._timeline.disconnect(at=at, source='usb')

    def _reader_loop(self):
        while not self._stop.is_set():
            try:
                generation = self._queue.get(timeout=0.2)
            except queue.Empty:
                continue
            if generation is None:
                return
            started = time.monotonic()
            try:
                reading = self._read()
            except Exception as error:  # noqa: BLE001 - a reader that failed read nothing
                reading = {'mode': '', 'output': '', 'error': str(error)[:200]}
            spent = int(round((time.monotonic() - started) * 1000))
            self._timeline.note_reading(reading, gen=generation, read_ms=spent)


def text(events, t=None, when=None):
    """The timeline as a plain file a technician can send.

    The header carries the clock the times were taken on, because a file with no header reads
    as if the times were the phone's own.
    """
    say = t or (lambda value, **fields: value.format(**fields) if fields else value)
    lines = [say('Хронология USB и режимов'),
             say('Записано: {when}', when=stamp(when or datetime.now())), '']
    for event in events:
        kind = str(event.get('kind') or '')
        parts = [str(event.get('at') or ''), say(KIND_KEYS.get(kind, ''))]
        if event.get('pid'):
            parts.append('PID ' + str(event['pid']))
        if kind == 'mode':
            # A booted phone prints no mode word - it answers on usbmux instead - so its name
            # comes from the same catalogue the card reads, never from the internal key.
            word = str(event.get('mode_word') or '')
            if not word and event.get('mode'):
                word = say(devicestate.MODE_KEYS.get(str(event['mode']), ''))
            parts.append(word or str(event.get('mode') or '') or say('Режим не определён'))
            if event.get('read_ms') is not None:
                parts.append('%s ms' % event['read_ms'])
        elif event.get('mode_state') == NOT_READ:
            parts.append(say('Режим не прочитан'))
        parts.append('CPID ' + (str(event.get('cpid_hex') or event.get('cpid') or '')
                                or say('не прочитано')))
        parts.append('ECID ' + (str(event.get('ecid_hex') or event.get('ecid') or '')
                                or say('не прочитано')))
        if event.get('held_ms') is not None:
            parts.append(say('был на шине {s} с', s='%.1f' % (int(event['held_ms']) / 1000.0)))
        lines.append('  '.join(part for part in parts if part))
    return '\n'.join(lines) + '\n'
