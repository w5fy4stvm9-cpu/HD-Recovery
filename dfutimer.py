"""How long the phone has sat continuously in DFU, and how often it left.

The question this answers is a bench question. A phone that sits in DFU and stays there is one
thing; a phone that drops off the bus every few seconds is another, and a technician wants to
know which one is on the cable before he spends an hour on a restore that will not finish. So
this module counts and times what the probe saw: the span the phone has been continuously in
DFU, how many times it stopped answering, and the shortest and longest span observed between
two of those stops.

That is the whole answer, and it is a reading, not a diagnosis. A phone that resets in DFU has
many possible causes and this program cannot tell one of them from another, so no part is named
and no cause is proposed - not in the numbers, not in the sentences the card builds from them.

What the numbers are worth: the watcher probes about once a second while the phone is in DFU,
so a span is known to about a second, and a drop shorter than the interval between two probes
can be missed entirely. The card says both, instead of printing a span as if it were measured
to the millisecond.

And a probe that read nothing is not a phone that left. `noengine` (nothing was looked for) and
`unknown` (the phone answered without naming a mode) are samples with no evidence in them: they
neither open a session nor close one. Only a mode the bootloader named, or a phone the reader
found absent after its own second look, counts as evidence either way.
"""
import time
from datetime import datetime

# The modes libirecovery prints for a phone sitting in DFU. Port DFU is the same state reached
# over the debug USB port, so it belongs to the same measurement.
DFU_MODES = ('dfu', 'portdfu')

# The readings that say the phone is somewhere else, or not there. 'absent' is the reader's own
# answer after it looked twice (core.attached_state), so it is evidence, not a missed probe.
ELSEWHERE = ('booted', 'recovery', 'wtf', 'restore', 'absent')

# A gap longer than this between two samples is time nobody watched: the window was hidden, the
# program was busy, or the machine slept. The session that was open across it is not counted as
# a span, because its end was not observed, and the card says when the recording broke.
GAP_SECONDS = 6.0

# Enough history for a session of a few minutes at one probe a second, and a bound on what one
# card can hold. The counters are what matter; the spans are the evidence beside them.
MAX_SPANS = 60


def new():
    """A timer that has seen nothing yet.

    A moment is a number or None: a clock reading of zero is a real moment (a test can start
    there), so "nothing seen yet" cannot be spelled with it.
    """
    return {'mode': '', 'open_since': None, 'last_dfu': None, 'last_at': None, 'started_at': None,
            'interruptions': 0, 'spans': [], 'spacings': [], 'gaps': 0, 'gap_at': None,
            'samples': 0}


def _at(value):
    """A moment as a float, or None when there is none."""
    if value is None or value == '':
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _span(first, last):
    """Seconds between two moments that both exist, never below zero."""
    if first is None or last is None:
        return None
    return max(0.0, float(last) - float(first))


def note(state, at, mode):
    """One sample, folded in. Returns a new state; the caller keeps the newest.

    `at` is the moment the probe answered, in seconds on the program's own clock, and `mode` is
    the word the reader produced for it (core.attached_state's value).
    """
    current = dict(state or new())
    spans = list(current.get('spans') or [])
    spacings = list(current.get('spacings') or [])
    when = _at(at)
    if when is None:
        return current
    previous = _at(current.get('last_at'))
    current['samples'] = int(current.get('samples') or 0) + 1
    if previous is not None and when > previous:
        spacings = (spacings + [round(when - previous, 3)])[-20:]
        if when - previous > GAP_SECONDS:
            # Nobody watched across this gap, so the session that was open has no observed end.
            # It is dropped rather than timed to the last sample: a span whose end is a guess is
            # the one number this card must not print.
            current['gaps'] = int(current.get('gaps') or 0) + 1
            current['gap_at'] = when
            current['open_since'] = None
            current['last_dfu'] = None
    current['spacings'] = spacings
    current['last_at'] = when
    if current.get('started_at') is None:
        current['started_at'] = when
    word = str(mode or '')
    if word in DFU_MODES:
        if current.get('open_since') is None:
            current['open_since'] = when
        current['last_dfu'] = when
    elif word in ELSEWHERE and current.get('open_since') is not None:
        # The phone left DFU between the previous sample and this one. The span that is recorded
        # is the part that was seen: from the first sample inside it to the last one.
        span = _span(current.get('open_since'), current.get('last_dfu'))
        if span is not None:
            spans = (spans + [round(span, 3)])[-MAX_SPANS:]
        current['interruptions'] = int(current.get('interruptions') or 0) + 1
        current['open_since'] = None
        current['last_dfu'] = None
    current['spans'] = spans
    current['mode'] = word
    return current


def _iso(value):
    when = _at(value)
    if when is None:
        return ''
    return datetime.fromtimestamp(when).isoformat(timespec='seconds')


def _median(values):
    ordered = sorted(values)
    if not ordered:
        return 0.0
    middle = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[middle]
    return (ordered[middle - 1] + ordered[middle]) / 2.0


def view(state, now=None):
    """What the card shows: the current span, the counters, and how good the numbers are.

    `elapsed` is the span seen so far. While the recording is live it runs to `now`; when the
    last sample is older than a gap it stops at the last sample and `stale` says so, because a
    clock that keeps counting over time nobody watched is the same lie as an invented number.
    """
    current = dict(state or new())
    moment = _at(now if now is not None else time.time())
    word = str(current.get('mode') or '')
    opened = _at(current.get('open_since'))
    last_at = _at(current.get('last_at'))
    last_dfu = _at(current.get('last_dfu'))
    spans = [float(span) for span in (current.get('spans') or [])]
    spacings = [float(space) for space in (current.get('spacings') or [])]
    in_dfu = opened is not None and word in DFU_MODES
    stale = last_at is not None and moment is not None and (moment - last_at) > GAP_SECONDS
    elapsed = 0.0
    if in_dfu:
        seen = _span(opened, last_dfu if stale else moment)
        elapsed = 0.0 if seen is None else seen
    return {
        'mode': word,
        'in_dfu': in_dfu,
        'elapsed': round(elapsed, 1),
        'stale': stale,
        'interruptions': int(current.get('interruptions') or 0),
        'spans_seen': len(spans),
        'shortest': round(min(spans), 1) if spans else None,
        'longest': round(max(spans), 1) if spans else None,
        'last_span': round(spans[-1], 1) if spans else None,
        'gaps': int(current.get('gaps') or 0),
        'gap_at': _iso(current.get('gap_at')),
        'started_at': _iso(current.get('started_at')),
        'since': _iso(opened) if in_dfu else '',
        'last_at': _iso(last_at),
        'sample_seconds': round(_median(spacings), 1) if spacings else 0.0,
        'samples': int(current.get('samples') or 0),
    }
