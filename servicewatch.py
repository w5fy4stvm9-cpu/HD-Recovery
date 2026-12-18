"""Watch what the phone itself says while another program runs its own test.

The question this answers: when 3uTools runs its Face ID test, which service does the phone
start, and what does the phone say about it? The PC cannot see another program's private
traffic, and it must not take the device away from that program to look. What it can do is
read the phone's own system log at the same time, because com.apple.os_trace_relay is a
separate service and both programs can hold it at once.

So this records the device side: the phone's own lines about services starting, stopping and
refusing, into one file the technician can send. It is evidence, not a proof of the channel:
if the log says nothing, the answer is that the phone did not narrate it, not that the other
program did nothing.
"""
import re
import subprocess
import threading
import time
from pathlib import Path

import core as c
from i18n import t

TOOL = 'idevicesyslog.exe'
MAX_LINES = 400

# The sentence this card says when the engine has no log reader is core.LOG_TOOL_MISSING, so the
# service watch and the live log say the same thing, in the language the technician chose.

# What is worth keeping out of a system log that prints hundreds of lines a second. Each is the
# phone's own word for a service being opened, refused or answered, not a guess about the
# protocol. The list is deliberately wide: the Face ID test is the one thing this file exists to
# catch, and a filter that drops the line where the service is opened or where the side button
# answers would leave the technician with a file that proves nothing. Over-keeping costs lines;
# under-keeping costs the evidence.
INTEREST = re.compile(
    r'(lockdown|diagnostic|mobile\.diagnostics|os_trace|hardware'
    r'|fac[e]?\s*id|faceid|pearl|biometric|biometrickit|mesa|jasper|sepmanager'
    r'|passcode|authenticat|enroll|matcher|matching'
    r'|service (started|stopped|refused|failed|open|closed)|startservice|openservice|closeservice'
    r'|button|power button|side button|volume'
    r'|refused|denied|not allowed|unsupported)',
    re.I)


def keep(line):
    """True for a line worth writing down."""
    return bool(INTEREST.search(line or ''))


class Watch:
    def __init__(self, root=None):
        self._root = Path(root or c.DATA)
        self._proc = None
        self._thread = None
        self._lock = threading.Lock()
        self._path = None
        self._lines = []
        self._state = 'off'
        self._reason = ''

    def status(self):
        with self._lock:
            return {'state': self._state, 'path': str(self._path) if self._path else '',
                    'lines': list(self._lines)[-40:], 'reason': self._reason}

    def start(self, engine_dir):
        with self._lock:
            if self._state == 'watching':
                return {'ok': True, 'path': str(self._path)}
            tool = Path(engine_dir or '') / 'deps' / 'bin' / TOOL
            if not tool.is_file():
                self._state = 'unavailable'
                self._reason = t(c.LOG_TOOL_MISSING)
                return {'ok': False, 'error': self._reason}
            logs = self._root / 'logs'
            logs.mkdir(parents=True, exist_ok=True)
            self._path = logs / ('services-%s.log' % time.strftime('%Y%m%d-%H%M%S'))
            try:
                self._proc = subprocess.Popen(
                    [str(tool)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                    text=True, encoding='utf-8', errors='replace', bufsize=1)
            except OSError as error:
                self._state = 'unavailable'
                self._reason = str(error)[:200]
                return {'ok': False, 'error': self._reason}
            self._state = 'watching'
            self._reason = ''
            self._thread = threading.Thread(target=self._pump, daemon=True)
            self._thread.start()
            return {'ok': True, 'path': str(self._path)}

    def _pump(self):
        header = ('# services watched %s\n# the phone\'s own system log, filtered for service '
                  'lines; another program can run at the same time\n' % time.strftime('%Y-%m-%d %H:%M:%S'))
        try:
            with open(self._path, 'w', encoding='utf-8') as out:
                out.write(header)
                out.flush()
                for line in self._proc.stdout:
                    if not keep(line):
                        continue
                    out.write(line if line.endswith('\n') else line + '\n')
                    out.flush()
                    with self._lock:
                        self._lines.append(line.rstrip('\n')[:300])
                        del self._lines[:-MAX_LINES]
        except Exception as error:  # noqa: BLE001 - the reason is shown, the file stays
            with self._lock:
                self._reason = str(error)[:200]

    def stop(self):
        with self._lock:
            proc, self._proc = self._proc, None
            self._state = 'stopped'
            path = self._path
        if proc:
            try:
                proc.terminate()
                proc.wait(timeout=5)
            except Exception:  # noqa: BLE001 - a log process that will not die is not fatal
                pass
        return {'ok': True, 'path': str(path) if path else ''}
