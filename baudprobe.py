"""Find the rate the phone is printing at, by reading what it actually printed.

A UART rig gives no handshake: the phone prints at whatever rate iBoot was told to use,
and at any other rate the bytes arrive as mojibake. So the only honest test is the content.
Printability alone is not enough: a wrong rate still produces plenty of printable bytes.
This scores three things:

  * markers the bootloader really prints: iBoot, Apple, Darwin, SecureROM, CHECKPOINT, and
    the board and CPID tags the boot-terminal parser already knows;
  * the printable-ASCII ratio;
  * the garbage a wrong rate produces: U+FFFD replacement characters and box-drawing runs.

A rate that scores below the threshold is not a guess we open at. If nothing scores, the
caller keeps 115200 and says that no rate produced readable text.

One pass, one port, one open per rate. A reopen can drop DTR: this module never asserts a
modem line itself, but Windows drops the line when the handle closes, so a cable wired DTR
to reset can restart the phone during a pass. That is why a pass happens only when a person
presses the button, and why the page says so before it starts.
"""
import re
import time

# What the bootloader and the ramdisk really print. Proven in the boot corpus and in the
# bench captures: "iBoot for n71m", "Apple Inc.", "Darwin Kernel Version", "SecureROM",
# "CHECKPOINT BEGIN", "Board 0xf (d17ap)", "CPID:8110".
MARKERS = ('iboot', 'apple', 'darwin', 'securerom', 'checkpoint', 'usb_serial_number',
           'battery voltage', 'power supply type')
BOARD_TAG = re.compile(r'\b[a-z]\d{2,3}[a-z]*ap\b')
CPID_TAG = re.compile(r'\b(?:cpid|chip)[:=]\s*0?x?[0-9a-f]{4}\b')
GARBAGE = re.compile(r'[\ufffd\u2500-\u257f\u2580-\u259f]')

# A rate has to beat this to be opened at. It is deliberately low: one marker plus clean
# text is enough, because the alternative is telling a technician nothing was readable.
THRESHOLD = 1.5
READ_SECONDS = 0.4
READ_SIZE = 4096


def printable_ratio(text):
    if not text:
        return 0.0
    good = sum(1 for ch in text if ch in '\r\n\t' or 32 <= ord(ch) <= 126)
    return good / len(text)


def garbage_ratio(text):
    if not text:
        return 0.0
    return len(GARBAGE.findall(text)) / len(text)


def markers_in(text):
    low = text.lower()
    found = [marker for marker in MARKERS if marker in low]
    if BOARD_TAG.search(low):
        found.append('board tag')
    if CPID_TAG.search(low):
        found.append('cpid')
    return found


def score(text):
    """How much the text looks like a phone's own console, and why.

    The markers are worth more than printability because a wrong rate can be printable and
    meaningless, and garbage is subtracted because a wrong rate is full of it.
    """
    text = text or ''
    found = markers_in(text)
    printable = printable_ratio(text)
    garbage = garbage_ratio(text)
    value = len(found) * 3.0 + printable * 2.0 - garbage * 6.0
    return {'score': round(value, 3), 'markers': found, 'printable': round(printable, 3),
            'garbage': round(garbage, 3), 'chars': len(text)}


def probe(opener, port, rates, read_seconds=READ_SECONDS, sleep=time.sleep, stop=None):
    """One pass over the rates on one port. Returns every score and the best rate.

    `opener(port, rate)` returns an object with `read(size)` and `close()`; it is injected
    so the whole decision can be tested without a port, and so the page and the test drive
    the same code.
    """
    scores = []
    cancelled = False
    for rate in rates:
        # A pass stops between rates, never inside one: the handle that is open is closed
        # before the loop notices, so a cancel can never leave a port open.
        if stop is not None and stop.is_set():
            cancelled = True
            break
        handle = None
        text = ''
        try:
            handle = opener(port, rate)
            deadline = time.monotonic() + read_seconds
            while time.monotonic() < deadline:
                data = handle.read(READ_SIZE)
                if data:
                    text += data.decode('utf-8', 'replace') if isinstance(data, bytes) else str(data)
                else:
                    sleep(0.02)
        except Exception as error:  # noqa: BLE001 - a rate that will not open is a score of zero
            scores.append({'rate': rate, 'error': str(error)[:120], **score('')})
            continue
        finally:
            if handle is not None:
                try:
                    handle.close()
                except Exception:  # noqa: BLE001 - closing must never mask the score
                    pass
        scores.append({'rate': rate, **score(text)})
    best = max(scores, key=lambda row: row['score']) if scores else None
    found = bool(best and best['score'] >= THRESHOLD)
    return {'port': str(port), 'scores': scores,
            'best': best['rate'] if found else None,
            'best_score': best['score'] if best else 0.0,
            'found': found, 'cancelled': cancelled}
