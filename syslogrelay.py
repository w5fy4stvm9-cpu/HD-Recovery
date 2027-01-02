"""The phone's own system log over USB, through idevicesyslog.

What this is: idevicesyslog from libimobiledevice starts com.apple.os_trace_relay
over a lockdown session on a booted, paired phone and prints the log as lines. It
needs no exploit and no extra hardware, which is why it is the one console route
that works on an A12 or newer phone today.

What it is not: a recovery-mode console. A phone in recovery or DFU has no
lockdown session, so there is no log to ask for. That is a state to show, not an
error to apologise for.

THE PARSER CAVEAT, for whoever maintains this next. The stream os_trace_relay
sends is a binary packet format, and the decoder is idevicesyslog's own
(ostrace_syslog_callback in tools/idevicesyslog.c at libimobiledevice a7c6a13).
It reads a packet header, requires at least 0x81 bytes, checks the marker and
type, then slices the payload into process path, image path and message with
strstr and strcmp. We ship that binary as-is rather than re-implementing the
format in Python, because an unpublished binary format decoded by a fresh
implementation is a pane that silently shows nothing. The consequence to know:
this pane is the one place where bytes controlled by the phone reach string
functions inside a shipped binary. See THIRD_PARTY_NOTICES.txt.

The failure modes below are matched on the tool's own English text, which is
stable because it is compiled in, not on translated words.
"""

import re
import buslog
import subprocess
import threading
import time
from pathlib import Path

import core as c
from i18n import t

TOOL = 'idevicesyslog.exe'
MAX_LINES = 2000
MAX_DETAIL = 40

# The tool's own words, in the order they matter. First match wins.
# The third element of each row is a catalogue key, not the sentence itself: the sentence is
# read in the technician's language when the state is set. The patterns still match the tool's
# compiled-in English output, which no translation touches.
DIAGNOSTICS = (
    (re.compile(r'passcode protected', re.I), 'locked',
     'Телефон заблокирован. Разблокируйте его, и журнал продолжится сам.'),
    (re.compile(r'Please accept the trust', re.I), 'untrusted',
     'Телефон спрашивает, доверять ли этому компьютеру. Подтвердите на телефоне.'),
    (re.compile(r'Could not connect to lockdownd', re.I), 'no_session',
     'Ни один телефон не ответил по USB. Подключите включённый разблокированный телефон или подтвердите запрос доверия.'),
    (re.compile(r'not found[!?]*\s*$', re.I), 'no_session',
     'Этого телефона больше нет на USB.'),
    (re.compile(r'requires iOS 9', re.I), 'unsupported',
     'Телефон старше iOS 9, поэтому журнала os_trace у него нет.'),
    (re.compile(r'Could not start .*service', re.I), 'refused',
     'Телефон отказал в службе журнала. Так бывает, когда телефон заблокирован или не доверяет этому компьютеру.'),
    (re.compile(r'Unable to start capturing', re.I), 'refused',
     'Служба журнала запустилась, но телефон ничего не прислал.'),
    (re.compile(r'not enough data|unexpected packet data', re.I), 'garbled',
     'Телефон прислал данные журнала, которые эта сборка не смогла прочитать. Ниже то, что дошло.'),
)


def classify(line):
    """(state, catalogue key) for one diagnostic line, or None when it says nothing."""
    for pattern, state, sentence in DIAGNOSTICS:
        if pattern.search(line):
            return state, sentence
    return None


class Relay:
    """One idevicesyslog process, its lines, and an honest account of its state."""

    def __init__(self, root, popen=subprocess.Popen, clock=time.monotonic):
        self._root = Path(root)
        self._popen = popen
        self._clock = clock
        self._lock = threading.Lock()
        self._process = None
        self._thread = None
        self._lines = []
        self._detail = []
        self._state = 'idle'
        self._sentence = ''
        self._count = 0
        self._last_line = None
        self._started = None
        # The kernel's own hardware lines, kept beside the whole log: the panel can show either,
        # and the filtered view carries the count of what it held back.
        self._bus = buslog.Filter(keep=MAX_LINES)

    @property
    def tool(self):
        return self._root / 'deps' / 'bin' / TOOL

    def available(self):
        return self.tool.is_file()

    def running(self):
        with self._lock:
            return self._process is not None

    def snapshot(self):
        with self._lock:
            now = self._clock()
            age = None if self._last_line is None else round(now - self._last_line, 1)
            uptime = None if self._started is None else round(now - self._started, 1)
            return {
                'state': self._state,
                'sentence': self._sentence,
                'count': self._count,
                'seconds_since_last_line': age,
                'seconds_running': uptime,
                'lines': list(self._lines[-400:]),
                'bus': self._bus.snapshot(),
                'detail': list(self._detail),
                'running': self._process is not None,
            }

    def _set(self, state, sentence='', **fields):
        with self._lock:
            self._state = state
            if sentence:
                # The caller hands a catalogue key; the sentence is read here, once, in the
                # language the window is in.
                self._sentence = t(sentence, **fields)

    def start(self):
        if self.running():
            return {'ok': True, 'already': True}
        if not self.available():
            self._set('no_tool', c.LOG_TOOL_MISSING)
            return {'ok': False, 'error': self._sentence}
        with self._lock:
            self._lines = []
            self._detail = []
            self._count = 0
            self._bus.clear()
            self._last_line = None
            self._started = self._clock()
            self._state = 'starting'
            self._sentence = t('Журнал у телефона запрошен. Пока ничего не пришло.')
        try:
            self._process = self._popen(
                [str(self.tool)], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                stdin=subprocess.DEVNULL, text=True, encoding='utf-8', errors='replace',
                bufsize=1)
        except OSError as exc:
            self._process = None
            self._set('failed', 'Не удалось запустить средство чтения журнала: {error}', error=str(exc)[:200])
            return {'ok': False, 'error': self._sentence}
        self._thread = threading.Thread(target=self._read, daemon=True)
        self._thread.start()
        return {'ok': True}

    def _read(self):
        process = self._process
        pumps = [threading.Thread(target=self._pump, args=(process.stdout, False), daemon=True),
                 threading.Thread(target=self._pump, args=(process.stderr, True), daemon=True)]
        for pump in pumps:
            pump.start()
        for pump in pumps:
            pump.join()
        code = process.wait()
        with self._lock:
            self._process = None
            if self._state in ('starting', 'streaming'):
                self._state = 'ended'
                self._sentence = t('Журнал остановился сам (код {code}). Так бывает, когда телефон перезагрузился или его отключили.', code=code)
            elif self._state in ('locked', 'untrusted', 'no_session', 'unsupported',
                                 'refused', 'garbled'):
                self._sentence = '%s %s' % (self._sentence, t('Журнал остановлен (код {code}).', code=code))

    def _pump(self, stream, is_error):
        """One stream. Two of these run at once: a diagnostic on stderr has to reach
        the state line while stdout is still open, which a single reader cannot do."""
        if stream is None:
            return
        for raw in stream:
            line = raw.rstrip('\r\n')
            if not line:
                continue
            if is_error:
                with self._lock:
                    self._detail.append(line[:400])
                    del self._detail[:-MAX_DETAIL]
                found = classify(line)
                if found:
                    self._set(found[0], found[1])
                continue
            with self._lock:
                self._lines.append(line[:2000])
                del self._lines[:-MAX_LINES]
                # Fed here, on the reader thread, so the filtered list is the same stream in the
                # same order - never a second pass over a buffer that has already moved on.
                self._bus.feed(line)
                self._count += 1
                self._last_line = self._clock()
                if self._state in ('starting', 'locked', 'garbled'):
                    self._state = 'streaming'
                    self._sentence = t('Телефон присылает свой журнал.')

    def stop(self):
        with self._lock:
            process = self._process
        if process is None:
            self._set('idle', '')
            return {'ok': True, 'already': True}
        try:
            process.terminate()
        except OSError:
            pass
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            try:
                process.kill()
            except OSError:
                pass
        self._set('idle', 'Остановлено.')
        return {'ok': True}
