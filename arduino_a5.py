"""The checkm8 A5 route through an Arduino running the sketch, over a serial port.

The protocol is the sketch's, not ours. Everything below is read off
`checkm8-a5.ino` (the file he sent, 494 lines), and where the sketch says nothing, this module
says nothing either: it has no invented commands, no invented replies and no retry the sketch
does not do.

What the sketch does, in its own order:

  * `setup()` opens `Serial.begin(9600)` and initialises the USB host shield; a shield that does
    not initialise prints `usb init error`.
  * `loop()` reads one line with `Serial.readString()` and compares it, whole, against five
    strings: `ipad mini1`, `ipad3`, `ipad2`, `iphone4s`, `ipod 5th gen`. Nothing else matches,
    and a non-matching string produces no reply at all.
  * A match prints `Please wait flashing checkm8..`, then the model, then the CPID it picked
    (`A5_8940`, `A5_8942` or `A5_8945`), and starts the exploit.
  * The exploit prints `3`, `2`, `1` while it pulses pin 6, then `1. heap feng-shui`,
    `2. set global state`, `3. heap occupation`, `overwrite sending ...`, `payload sending ...`,
    then `thanks: Synackuk for Arduino checkm8-a5` and `Done! Flashing Checkm8 A5`.
  * A transfer that fails prints `sending error` and then stops: the sketch clears its own
    upload flag, so it prints nothing else, and `Done!` never comes. Silence after that line is
    a failure, not a hang.
  * A USB device that is not Apple DFU prints `Non Apple DFU found (vendorId: N, productId: N)`
    and retries every five seconds; the sketch keeps waiting rather than giving up.

One detail that decides whether this works at all: `Serial.readString()` in the Arduino AVR core
returns every byte it read, so a terminator sent after the model name would be part of the string
and would match none of the five. The model name goes out bare, with no newline and no carriage
return. (cores/arduino/Stream.cpp, `Stream::readString()`, arduino/ArduinoCore-avr.)

The sketch never touches DTR or RTS: it resets the phone itself with `digitalWrite(6, ...)`. So
opening the port must not pulse them, which is the rule this program already follows.
"""
import time

import serialport

BAUD = 9600

# The five strings the sketch compares against, and the CPID each one selects. Copied exactly,
# spaces included: `ipad mini1` and `ipod 5th gen` have one, the others have none.
MODELS = (
    {'key': 'iphone4s', 'send': 'iphone4s', 'cpid': 'A5_8940', 'label': 'iPhone 4S'},
    {'key': 'ipad2', 'send': 'ipad2', 'cpid': 'A5_8940', 'label': 'iPad 2'},
    {'key': 'ipad3', 'send': 'ipad3', 'cpid': 'A5_8945', 'label': 'iPad 3'},
    {'key': 'ipadmini1', 'send': 'ipad mini1', 'cpid': 'A5_8942', 'label': 'iPad mini 1'},
    {'key': 'ipod5', 'send': 'ipod 5th gen', 'cpid': 'A5_8942', 'label': 'iPod 5th gen'},
)

BY_KEY = {model['key']: model for model in MODELS}

# The sketch's own lines, character for character.
WAIT_LINE = 'Please wait flashing checkm8..'
DONE_LINE = 'Done! Flashing Checkm8 A5'
THANKS_LINE = 'thanks: Synackuk for Arduino checkm8-a5'
ERROR_LINE = 'sending error'
USB_INIT_LINE = 'usb init error'
NON_APPLE_PREFIX = 'Non Apple DFU found ('
COUNTDOWN = ('3', '2', '1')

STAGES = (
    ('1. heap feng-shui', 'stage1'),
    ('2. set global state', 'stage2'),
    ('3. heap occupation', 'stage3'),
    ('overwrite sending ...', 'overwrite'),
    ('payload sending ...', 'payload'),
)

# Our own limits, not the sketch's: it states none. The handshake window covers readString()'s
# one-second timeout plus the shield's initialisation; the idle window covers the longest gap
# between two lines the sketch can print while it works.
HANDSHAKE_SECONDS = 8.0
IDLE_SECONDS = 45.0
TOTAL_SECONDS = 300.0


class Link(serialport.Port):
    """A port that can also be written to, for a board running the sketch.

    The console port in serialport stays read-only on purpose: it is wired to a phone's UART and
    nothing on that wire may be sent. This link is a different rig, so it carries the write it
    needs, and it keeps the same rule about the modem lines: the DCB it finds is left as it was,
    because the sketch resets the phone through pin 6 and never asks for DTR or RTS.
    """

    def write(self, data):
        """Send bytes to the board. Returns how many the driver accepted."""
        if self._handle is None:
            raise serialport.PortClosed(self.name)
        import ctypes
        from ctypes import wintypes
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        payload = bytes(data)
        sent = wintypes.DWORD(0)
        if not kernel.WriteFile(self._handle, payload, len(payload), ctypes.byref(sent), None):
            code = ctypes.get_last_error()
            if code in (2, 22, 995):
                raise serialport.PortClosed(self.name)
            raise serialport.PortError(serialport.describe_error(code), self.name, code)
        return sent.value


def command(model_key):
    """The exact bytes the sketch expects for one model, with no terminator."""
    model = BY_KEY.get(str(model_key or ''))
    if not model:
        return b''
    return model['send'].encode('ascii')


class Tracker:
    """Turns the sketch's printed lines into steps, and decides how the run ended.

    Nothing here guesses: an unknown line is kept as a detail line and changes no verdict, and a
    verdict is only reached on a line the sketch actually prints.
    """

    def __init__(self, model_key):
        self.model = BY_KEY.get(str(model_key or '')) or {}
        self.steps = []
        self.details = []
        self.verdict = ''
        self.last_line_at = None
        self.saw_handshake = False
        self.cpid = ''

    def step(self, key, level='ok', **params):
        entry = {'key': key, 'level': level}
        if params:
            entry['params'] = {name: str(value) for name, value in params.items()}
        self.steps.append(entry)
        return entry

    def feed(self, line, now=None):
        """One line from the board. Returns the step it produced, or None for a detail line."""
        text = str(line or '').strip('\r\n')
        self.last_line_at = now
        if not text:
            return None
        if text == ERROR_LINE:
            self.verdict = self.verdict or 'sending-error'
            return self.step('failed', 'fail', reason='sending-error')
        if text.startswith(NON_APPLE_PREFIX):
            self.verdict = self.verdict or 'non-apple-dfu'
            numbers = text[len(NON_APPLE_PREFIX):].rstrip(')')
            return self.step('non-apple-dfu', 'fail', ids=numbers)
        if text == USB_INIT_LINE:
            self.verdict = self.verdict or 'usb-init-error'
            return self.step('failed', 'fail', reason='usb-init-error')
        if text == DONE_LINE:
            # The sketch prints this last and only on the path that did not fail: a run that
            # printed `sending error` never reaches it, because it clears its own upload flag.
            if not self.verdict:
                self.verdict = 'done'
            return self.step('done', 'ok')
        if text == THANKS_LINE:
            return self.step('thanks', 'ok')
        if text == WAIT_LINE:
            self.saw_handshake = True
            return self.step('handshake', 'ok')
        if text in COUNTDOWN:
            return self.step('reset', 'ok', pulse=text)
        for line_text, key in STAGES:
            if text == line_text:
                return self.step(key, 'ok')
        model = self.model
        if model and text == model.get('send'):
            return self.step('model', 'ok', model=model.get('label', ''))
        if text.startswith('A5_'):
            self.cpid = text
            level = 'ok' if text == model.get('cpid') else 'warn'
            return self.step('cpid', level, cpid=text, expected=model.get('cpid', ''))
        self.details.append(text)
        return None

    def ended(self, reason, now=None):
        """Close the run with a verdict the page can print, keeping the first real failure."""
        if not self.verdict:
            self.verdict = reason
        return self.verdict


def run(port_name, model_key, on_event=None, should_stop=None, link=None,
        clock=time.monotonic, sleep=time.sleep):
    """Open the port, send the model name once, and follow the sketch until it ends.

    `link` is injected for tests: anything with write/read/close and a `name`. The real one is a
    Link, which is a serialport.Port with a write method.
    """
    tracker = Tracker(model_key)
    emit = on_event or (lambda kind, payload: None)
    payload = command(model_key)
    if not payload:
        tracker.ended('bad-model')
        return {'ok': False, 'verdict': 'bad-model', 'steps': tracker.steps, 'details': tracker.details}
    opened = link or Link(port_name, BAUD)
    try:
        if link is None:
            opened.open()
    except serialport.PortError as error:
        tracker.ended(error.key)
        return {'ok': False, 'verdict': error.key, 'steps': tracker.steps, 'details': tracker.details,
                'error': str(error)}
    started = clock()
    try:
        opened.write(payload)
        emit('sent', {'bytes': payload.decode('ascii')})
        buffer = ''
        while True:
            if should_stop and should_stop():
                tracker.ended('cancelled')
                break
            now = clock()
            if now - started > TOTAL_SECONDS:
                tracker.ended('timeout')
                break
            idle_limit = IDLE_SECONDS if tracker.saw_handshake else HANDSHAKE_SECONDS
            if tracker.last_line_at is not None and now - tracker.last_line_at > idle_limit:
                tracker.ended('silent-after-handshake' if tracker.saw_handshake else 'no-reply')
                break
            if tracker.last_line_at is None and now - started > HANDSHAKE_SECONDS:
                tracker.ended('no-reply')
                break
            if tracker.verdict in ('done', 'sending-error', 'usb-init-error'):
                break
            try:
                chunk = opened.read(4096)
            except serialport.PortClosed:
                tracker.ended('port-lost')
                break
            except serialport.PortError as error:
                tracker.ended(error.key)
                break
            if not chunk:
                sleep(0.05)
                continue
            buffer += chunk.decode('utf-8', 'replace')
            while '\n' in buffer:
                line, buffer = buffer.split('\n', 1)
                step = tracker.feed(line, now=clock())
                emit('line', {'text': line})
                if step:
                    emit('step', step)
    finally:
        try:
            opened.close()
        except Exception:  # noqa: BLE001 - a close that fails changes nothing that was read
            pass
    return {'ok': tracker.verdict == 'done', 'verdict': tracker.verdict,
            'steps': tracker.steps, 'details': tracker.details, 'cpid': tracker.cpid}


def ports():
    """The COM ports on this machine, with what is behind each one when Windows knows."""
    found = []
    behind = serialport.adapters()
    for name in serialport.ports():
        info = behind.get(name) or {}
        found.append({'name': name, 'label': info.get('label', ''),
                      'bridge': bool(info.get('bridge')), 'vendor': info.get('vendor', '')})
    return found


def models():
    """The five models the sketch knows, for the page's list."""
    return [{'key': model['key'], 'label': model['label'], 'cpid': model['cpid'],
             'send': model['send']} for model in MODELS]
