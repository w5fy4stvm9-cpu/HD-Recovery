"""The order the phone's modes came in, as far as the polling can tell.

The watcher asks the engine what is attached every couple of seconds, and one probe is a
spawned process that can itself take a second. Nothing here can know the moment a phone changed
mode: what it knows is that one probe answered one thing and the probe before it answered
something else, so the change happened somewhere in between. Every row therefore carries the
interval it was seen within, and the page prints that interval, never a moment on its own.

Two rules the rows keep, because a technician reads them before he decides anything:

  - a phone that stops answering keeps the last mode we saw, with its age; once the silence
    passes a few polls the reading says the phone is not answering instead of repeating the old
    mode as if it were live;
  - "nobody looked" is not "nothing is there": an engine that was never prepared is its own
    mode, never an empty USB bus.
"""
import threading
import time

KEEP = 40          # rows kept; older transitions are counted, never dropped silently
SILENT_POLLS = 3   # missed polls before the reading is called old rather than current
DEFAULT_GAP = 2.5  # what one poll costs when no interval has been measured yet
SLOWEST_POLL = 10.0  # the watcher backs off to at most this between probes (app.WATCH_MAX_SECONDS)
GAPS_KEPT = 5      # intervals averaged over, so one slow probe cannot widen the silence window

# The modes the engine can report, plus the two the watcher adds: no engine prepared, and a
# word the engine did not use. Any other string is recorded as 'unknown' rather than invented.
MODES = ('booted', 'recovery', 'dfu', 'portdfu', 'wtf', 'restore', 'absent', 'noengine', 'unknown')


def mode_key(mode):
    """The mode as one of the words the page has a label for."""
    return mode if mode in MODES else 'unknown'


class Timeline:
    """One row per change, oldest first, plus the silence of the probe that feeds it."""

    def __init__(self, keep=KEEP, silent_polls=SILENT_POLLS):
        self._keep = max(1, int(keep))
        self._silent = max(1, int(silent_polls))
        self._rows = []
        self._trimmed = 0
        self._last = None   # the time of the last answer, so a gap is a measurement, not a guess
        self._gaps = []     # the last few intervals between two answers
        self._lock = threading.Lock()

    def observe(self, mode, pwnd='', at=None):
        """Record one probe's answer and return the row it landed on.

        A probe that saw the same mode and the same payload tag only lengthens the row it is
        in: a new row for an unchanged reading would turn a quiet phone into a busy list.
        """
        at = time.time() if at is None else float(at)
        mode = mode_key(mode)
        pwned = bool(str(pwnd or '').strip())
        with self._lock:
            # A clock that steps backwards must not produce a negative interval or a row that
            # ends before it starts; the interval is clamped and the last answer never moves back.
            gap = None if self._last is None else max(0.0, at - self._last)
            row = self._rows[-1] if self._rows else None
            if row is not None and (row['mode'], row['pwned']) == (mode, pwned):
                row['last_seen'] = max(row['last_seen'], at)
                row['count'] += 1
            else:
                row = {'mode': mode, 'pwned': pwned, 'first_seen': at, 'last_seen': at,
                       'count': 1, 'gap': gap, 'from': row['mode'] if row else '',
                       'tag': str(pwnd or '')}
                self._rows.append(row)
                if len(self._rows) > self._keep:
                    drop = len(self._rows) - self._keep
                    del self._rows[:drop]
                    self._trimmed += drop
            self._last = at if self._last is None else max(self._last, at)
            if gap is not None:
                self._gaps = (self._gaps + [gap])[-GAPS_KEPT:]
            return dict(row)

    def state(self, now=None):
        """The rows newest first, and whether the last reading is still current.

        Newest first because the top row is the state the page describes at the top, and the
        bottom row is the state we found the phone in when the program opened.

        `answering` is about our own reading, not about the phone's health: a reading can be old
        because the window is hidden, because a job owns the device, or because the probe is
        slow, and this does not say which. That is why the page says the reading is old and
        that the mode is the last one seen, instead of blaming the phone.
        """
        now = time.time() if now is None else float(now)
        with self._lock:
            rows = list(self._rows)
            trimmed = self._trimmed
            last_probe = self._last
            gaps = sorted(self._gaps)
        out = []
        for row in reversed(rows):
            out.append({'mode': row['mode'], 'pwned': row['pwned'], 'tag': row['tag'],
                        'seen_at': row['first_seen'], 'last_at': row['last_seen'],
                        'held': max(0.0, row['last_seen'] - row['first_seen']),
                        'gap': row['gap'], 'count': row['count'], 'from': row['from'],
                        'time': time.strftime('%H:%M:%S', time.localtime(row['first_seen']))})
        silent_for = None if last_probe is None else max(0.0, now - last_probe)
        # The middle of the recent intervals, not the last one: one slow probe must not widen the
        # window in which an old reading still counts as current.
        interval = gaps[len(gaps) // 2] if gaps else DEFAULT_GAP
        expected = min(interval, SLOWEST_POLL)
        answering = silent_for is not None and silent_for <= self._silent * max(expected, 1.0)
        return {'rows': out, 'last': out[0] if out else None, 'now': now,
                'silent_for': silent_for, 'interval': interval, 'answering': answering,
                'trimmed': trimmed}
