"""The Pico boards on the same COM list as the Arduino models, and what their firmware prints.

Two different rigs sit behind the same kind of serial port, and they must not be confused:

  * an Arduino running the checkm8 A5 sketch, which waits for a model name and then prints its own
    steps (arduino_a5.py);
  * a Raspberry Pi Pico or Pico 2 running a usbliter8 build, which runs the exploit by itself and
    prints what it is doing. Nothing is sent to that board: the firmware needs no command, and a
    byte written to its console is a byte it did not ask for.

So this module writes nothing. It lists the boards that actually exist in his collection, names the
firmware image each one needs, and reads the port for the lines the firmware prints. The marker and
the result lines below were read out of the images themselves, not assumed: `PWND:[usbliter8]`,
`exploit SUCCESS!`, `exploit FAILED!`, `already PWNED!`, `is not an Apple DFU device`,
`couldn't decode CPID!` and `cannot re-discover the device after the exploit!` all appear as
printable strings inside usbliter8.pico2.uf2 and usbliter8.waveshare_rp2350_usb_a.uf2.

The RP2040 boards are not the same route as the RP2350 ones. Their own firmware says so in plain
text: "WARNING: RP2040 reli..." and "WARNING: T8030 is not currently supported with RP2040, trying
anyway though". T8030 is the A13, so the A13 route is RP2350 only, and the list says which chip each
board carries rather than implying the two are interchangeable.
"""
import time

import serialport

# The boards in his collection, with the image each one is flashed with. The image names are the
# file names in the exploit folder, so what the page says and what he drags onto the board match.
BOARDS = (
    {'key': 'pico', 'label': 'Raspberry Pi Pico', 'chip': 'RP2040', 'image': 'usbliter8.pico.uf2'},
    {'key': 'pico_w', 'label': 'Raspberry Pi Pico W', 'chip': 'RP2040', 'image': 'usbliter8.pico_w.uf2'},
    {'key': 'pico_ram', 'label': 'Raspberry Pi Pico (RAM build)', 'chip': 'RP2040',
     'image': 'usbliter8.pico.ram.uf2'},
    {'key': 'pico2', 'label': 'Raspberry Pi Pico 2', 'chip': 'RP2350', 'image': 'usbliter8.pico2.uf2'},
    {'key': 'pico2_w', 'label': 'Raspberry Pi Pico 2 W', 'chip': 'RP2350',
     'image': 'usbliter8.pico2_w.uf2', 'note': 'same-image-as-pico2'},
    {'key': 'ws_rp2040_tiny', 'label': 'Waveshare RP2040-Tiny', 'chip': 'RP2040',
     'image': 'usbliter8.waveshare_rp2040_tiny.uf2'},
    {'key': 'ws_rp2040_zero', 'label': 'Waveshare RP2040-Zero', 'chip': 'RP2040',
     'image': 'usbliter8.waveshare_rp2040_zero.uf2'},
    {'key': 'ws_rp2040_pizero', 'label': 'Waveshare RP2040-PiZero', 'chip': 'RP2040',
     'image': 'usbliter8.waveshare_rp2040_pizero.uf2'},
    {'key': 'ws_rp2350_zero', 'label': 'Waveshare RP2350-Zero', 'chip': 'RP2350',
     'image': 'usbliter8.waveshare_rp2350_zero.uf2'},
    {'key': 'ws_rp2350_usb_a', 'label': 'Waveshare RP2350-USB-A', 'chip': 'RP2350',
     'image': 'usbliter8.waveshare_rp2350_usb_a.uf2'},
    {'key': 'tiny2040', 'label': 'Pimoroni Tiny 2040', 'chip': 'RP2040',
     'image': 'usbliter8.pimoroni_tiny2040.uf2'},
    {'key': 'tiny2350', 'label': 'Pimoroni Tiny 2350', 'chip': 'RP2350',
     'image': 'usbliter8.pimoroni_tiny2350.uf2'},
    {'key': 'feather_rp2040', 'label': 'Adafruit Feather RP2040', 'chip': 'RP2040',
     'image': 'usbliter8.adafruit_feather_rp2040.uf2'},
    {'key': 'qtpy_rp2040', 'label': 'Adafruit QT Py RP2040', 'chip': 'RP2040',
     'image': 'usbliter8.adafruit_qtpy_rp2040.uf2'},
    {'key': 'xiao_rp2040', 'label': 'Seeed XIAO RP2040', 'chip': 'RP2040',
     'image': 'usbliter8.seeed_xiao_rp2040.uf2'},
)
BY_KEY = {board['key']: board for board in BOARDS}

# What the firmware prints, as it prints it. A line is matched on its text, never on a guess about
# ordering: the exploit is the firmware's to run and this module only reports what it saw.
MARKER = 'PWND:[usbliter8]'
SUCCESS = 'exploit SUCCESS!'
FAILED = 'exploit FAILED!'
ALREADY = 'already PWNED!'
WAITING = 'waiting for device...'
NOT_DFU = 'is not an Apple DFU device'
BAD_CPID = "couldn't decode CPID!"
LOST_AFTER = 'cannot re-discover the device after the exploit!'
FOUND_DFU = 'got Apple DFU device:'

# Lines that end the run, and what each one means for the page.
ENDINGS = ((SUCCESS, 'pwned'), (MARKER, 'pwned'), (ALREADY, 'pwned'),
           (FAILED, 'failed'), (BAD_CPID, 'failed'), (LOST_AFTER, 'failed'),
           (NOT_DFU, 'not-dfu'))

# Our own windows, not the firmware's: it states none. The marker arrives within seconds of the
# board seeing a DFU device, so a board that prints nothing for this long is not in the right state.
IDLE_SECONDS = 60.0
TOTAL_SECONDS = 300.0


def boards():
    """The boards, for the page's list: the chip and the image are part of what it shows."""
    return [dict(board, a13=board['chip'] == 'RP2350') for board in BOARDS]


class Tracker:
    """The firmware's lines turned into steps, and a verdict only on a line it printed."""

    def __init__(self, board_key):
        self.board = BY_KEY.get(str(board_key or '')) or {}
        self.steps = []
        self.details = []
        self.verdict = ''
        self.last_line_at = None

    def step(self, key, level='ok', **params):
        entry = {'key': key, 'level': level}
        if params:
            entry['params'] = {name: str(value) for name, value in params.items()}
        self.steps.append(entry)
        return entry

    def feed(self, line, now=None):
        text = str(line or '').strip('\r\n')
        self.last_line_at = now
        if not text:
            return None
        if WAITING in text:
            return self.step('waiting', 'warn')
        if FOUND_DFU in text:
            return self.step('dfu', 'ok', ids=text.split(FOUND_DFU, 1)[-1].strip())
        for needle, verdict in ENDINGS:
            if needle in text:
                if not self.verdict:
                    self.verdict = verdict
                level = 'ok' if verdict == 'pwned' else 'fail'
                key = {'pwned': 'pwned', 'failed': 'failed', 'not-dfu': 'not-dfu'}[verdict]
                return self.step(key, level, text=text.strip())
        self.details.append(text)
        return None

    def ended(self, reason):
        if not self.verdict:
            self.verdict = reason
        return self.verdict


def run(port_name, board_key, on_event=None, should_stop=None, link=None,
        clock=time.monotonic, sleep=time.sleep):
    """Open the port, write nothing, and follow the firmware until it prints a result.

    `link` is injected for tests: anything with read/close and a `name`. The real one is a
    serialport.Port, opened read-only, because this board needs no command from us.
    """
    tracker = Tracker(board_key)
    emit = on_event or (lambda kind, payload: None)
    if not tracker.board:
        tracker.ended('bad-board')
        return {'ok': False, 'verdict': 'bad-board', 'steps': [], 'details': []}
    opened = link or serialport.Port(port_name)
    try:
        if link is None:
            opened.open()
    except serialport.PortError as error:
        tracker.ended(error.key)
        return {'ok': False, 'verdict': error.key, 'steps': [], 'details': [], 'error': str(error)}
    started = clock()
    buffer = ''
    try:
        while True:
            if should_stop and should_stop():
                tracker.ended('cancelled')
                break
            now = clock()
            if now - started > TOTAL_SECONDS:
                tracker.ended('timeout')
                break
            if tracker.last_line_at is not None and now - tracker.last_line_at > IDLE_SECONDS:
                tracker.ended('silent')
                break
            if tracker.verdict:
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
    return {'ok': tracker.verdict == 'pwned', 'verdict': tracker.verdict,
            'steps': tracker.steps, 'details': tracker.details}
