"""One way to run an engine tool: through the read-only table, and never twice by accident.

The runner is the only code in this package that spawns anything. It asks `policy.check` for
permission first, refuses to run a tool the payload does not carry, and hands back the tool's
exit code and its exact output. Nothing here interprets an answer, and nothing here retries: a
read that failed is reported as failed, because a silent second attempt against a phone that
just dropped off USB is how a partial collection comes to look complete.

`run` is injectable so the tests can drive the collectors from recorded answers with no phone
and no Windows. The real one is the app's own `core.command`, the same call every other page
makes, so the payload's tools are found and started the way the rest of the program starts them.
"""
from dataclasses import dataclass, field
from pathlib import Path

import forensics.policy as policy


@dataclass
class Answer:
    """What one tool said, and everything a report needs to describe the read."""
    tool: str
    args: tuple = ()
    rc: int = None
    text: str = ''
    error: str = ''
    reason: str = ''
    seconds: float = 0.0

    @property
    def ok(self):
        return self.rc == 0 and not self.error

    def argv(self):
        return ' '.join((self.tool,) + tuple(str(a) for a in self.args))


class Runner:
    """Read-only access to one engine folder, with the phone's identifiers passed through."""

    def __init__(self, root, run=None, timeout=45):
        self.root = Path(root or '.')
        self._run = run
        self.timeout = int(timeout)
        self.calls = []

    # -- tool discovery ---------------------------------------------------------------
    def path(self, tool):
        """The tool's path when the payload carries it, else None.

        A zero-byte exe is not a tool: an interrupted unpack leaves the right name and nothing
        in it, and `is_file()` calls that present. The rest of the app learned this the hard
        way (`core.usable_file`), and the same rule is used here rather than a second copy of it.
        """
        candidate = self.root / 'deps' / 'bin' / ('%s.exe' % tool)
        try:
            return candidate if candidate.is_file() and candidate.stat().st_size > 0 else None
        except OSError:
            return None

    def available(self, tool):
        if self._run is not None:
            return True
        return self.path(tool) is not None

    # -- the read ---------------------------------------------------------------------
    def read(self, tool, args=(), timeout=None):
        """Run one approved read. Never raises for a tool's failure; the Answer carries it."""
        args = policy.check(tool, args)
        answer = Answer(tool=tool, args=tuple(args))
        if self._run is None:
            executable = self.path(tool)
            if executable is None:
                answer.error = 'the engine payload does not carry %s' % tool
                answer.reason = 'tool-missing'
                return answer
        started = _clock()
        try:
            if self._run is not None:
                rc, text = self._run(tool, tuple(args))
            else:
                import core as c
                rc, text = c.command([self.path(tool), *args], c.env_for(self.root),
                                     int(timeout or self.timeout))
        except Exception as error:  # noqa: BLE001 - a refused read is a state, not a crash
            answer.error = str(error)[:300] or error.__class__.__name__
            answer.reason = _reason_for(error, answer.error)
        else:
            answer.rc = int(rc)
            answer.text = text or ''
            if answer.rc != 0:
                answer.error = _first_error_line(answer.text) or ('exit %d' % answer.rc)
                answer.reason = _reason_for(None, answer.text)
        answer.seconds = round(_clock() - started, 3)
        self.calls.append(answer)
        return answer


def _clock():
    import time
    return time.time()


# The words a failed read uses when the phone stopped answering, as opposed to the phone
# answering with a refusal. Kept narrow on purpose: guessing "disconnected" from a generic
# error would turn a locked phone into a cable fault in the report.
DISCONNECT_WORDS = ('no device', 'device not found', 'unable to connect', 'could not connect',
                    'connection reset', 'broken pipe', 'device disconnected', 'usbmux',
                    'no such device', 'not connected', 'handle is invalid')


def _first_error_line(text):
    for line in str(text or '').splitlines():
        line = line.strip()
        if line.lower().startswith('error') or line.lower().startswith('failed'):
            return line[:300]
    return ''


def _reason_for(error, text):
    """The reason code for a failed read: a timeout, a lost phone, or a tool that said no."""
    if error is not None:
        name = error.__class__.__name__.lower()
        if 'timeout' in name:
            return 'timeout'
        if isinstance(error, OSError) or 'connection' in name:
            return 'disconnected'
        return 'tool-failed'
    lowered = str(text or '').lower()
    if any(word in lowered for word in DISCONNECT_WORDS):
        return 'disconnected'
    return 'tool-failed'


# -- parsing helpers the collectors share ---------------------------------------------

def answer_lines(text):
    """`Key: value` lines, which is what every tool here prints, as a dictionary.

    Only the first colon splits: a value can contain one (a build string, a path), and a key
    cannot.
    """
    out = {}
    for line in str(text or '').splitlines():
        if ':' not in line:
            continue
        key, _, value = line.partition(':')
        key = key.strip()
        if key and all(ch.isalnum() or ch in '_-' for ch in key):
            out[key] = value.strip()
    return out


def ids(text):
    """The UDIDs in `idevice_id -l` output: one per line, hex with dashes."""
    import re
    return [line.strip() for line in str(text or '').splitlines()
            if re.fullmatch(r'[0-9a-fA-F][0-9a-fA-F-]{19,49}', line.strip())]
