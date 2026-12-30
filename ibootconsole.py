"""Send one line to iBoot over USB, and keep exactly what the phone said.

The panel this backs has one rule: every character it shows came from the phone. That is why
it spawns iboot_console.exe instead of `irecovery -c`, which sends the line and exits without
reading the answer (tools/irecovery.c, the kSendCommand branch: irecv_send_command_breq and
nothing else), and instead of parsing `irecovery -s`, whose prompt, echo and slash commands
would put text on the screen that the phone never wrote.

What the tool reports, and what this module refuses to blur:

  * the reply bytes are the tool's stdout, untouched;
  * "the phone said nothing in the window" is its own outcome, with the window length;
  * a refusal before sending is a named state (not connected, Normal, DFU, Debug USB), not a
    failed command;
  * a stalled control transfer is reported as a stall, because on Windows libirecovery maps
    every USB failure to one code (IRECV_E_USB_STATUS, "the Windows backend exposes only an
    undifferentiated negative result", src/libirecovery.c) and a rejection by iBoot arrives as
    a pipe stall (IRECV_E_PIPE) that irecv_send_command then treats as accepted. The panel is
    told both facts rather than a guess about which one happened.
"""

from pathlib import Path

import core as c

TOOL = 'iboot_console.exe'
# libirecovery refuses a command of 0x100 bytes or longer (src/libirecovery.c:5115), so the
# panel refuses it first and says why, instead of sending something that cannot be sent.
LIMIT = 0x100
DRAIN_MS = 700
# The commands libirecovery sends with the other bRequest, from irecv_command_is_breq
# (src/libirecovery.c:4989). The panel names them so the technician knows which four behave
# differently from the rest.
BREQ = ('go', 'bootx', 'reboot', 'memboot')

# Modes that can answer at all: iBoot's command interpreter runs in Recovery. In DFU the phone
# runs the DFU image and answers DFU class requests, not commands (extensions.py:149-153).
ANSWERS = ('recovery',)

KIS_PID = 0x1881


def preflight(mode, pid=None):
    """'' when a line can be sent, otherwise the name of the state that stops it.

    Each state gets its own name because "the command failed" tells a technician nothing.
    """
    if pid is not None and pid == KIS_PID:
        return 'kis_mode'
    if mode == 'noengine':
        return 'no_engine'
    if mode == 'recovery':
        return ''
    if mode in ('dfu', 'portdfu'):
        return 'dfu_mode'
    if mode == 'booted':
        return 'normal_mode'
    if mode in ('absent', ''):
        return 'not_connected'
    return 'other_mode'


def too_long(line):
    return len(line.encode('utf-8')) >= LIMIT


def status_lines(text):
    """The tool's own STATUS lines, as {name: value}.

    They go to stderr, one per line, so a caller never has to parse what the phone wrote to
    learn whether the call worked.
    """
    found = {}
    for line in (text or '').splitlines():
        if not line.startswith('STATUS:'):
            continue
        body = line[len('STATUS:'):].strip()
        for part in body.split():
            if ':' in part:
                key, value = part.split(':', 1)
                found[key] = value
    return found


def run(root, line, drain_ms=DRAIN_MS, mode=None, pid=None, runner=None):
    """Send one line and return what happened, without interpreting the reply.

    `runner` exists for the tests and for the renders: it takes (tool_path, args, timeout) and
    returns (rc, stdout, stderr). Everything else here is the real path.
    """
    text = str(line or '').strip()
    mode = c.attached_state(root, 20)[0] if mode is None else mode
    tool = Path(root or '') / 'deps' / 'bin' / TOOL
    base = {'sent': text, 'mode': mode, 'drain_ms': drain_ms, 'tool': TOOL,
            'breq': (text.split(' ')[0] if text else '') in BREQ, 'limit': LIMIT}
    if not text:
        return {**base, 'outcome': 'blocked', 'reason': 'empty', 'reply': '', 'exit': None}
    if too_long(text):
        return {**base, 'outcome': 'blocked', 'reason': 'too_long', 'reply': '', 'exit': None}
    blocked = preflight(mode, pid)
    if blocked:
        return {**base, 'outcome': 'blocked', 'reason': blocked, 'reply': '', 'exit': None}
    if runner is None and not tool.is_file():
        return {**base, 'outcome': 'blocked', 'reason': 'tool_missing', 'reply': '', 'exit': None}
    args = ['-c', text, '-t', str(int(drain_ms))]
    # The argv is recorded here, where it is built, and travels with the result: a panel that
    # shows what it ran must show this list, not a sentence written to look like it.
    argv = [str(tool)] + args
    try:
        if runner is not None:
            rc, out, err = runner(str(tool), args, 60)
        else:
            rc, out, err = _spawn(str(tool), args, 60)
    except Exception as error:  # noqa: BLE001 - a tool that will not start is a state
        return {**base, 'outcome': 'failed', 'reason': 'tool_failed', 'reply': '',
                'exit': None, 'detail': str(error)[:200]}
    status = status_lines(err)
    reply = out or ''
    if rc == 2:
        outcome, reason = 'blocked', 'open_failed'
    elif rc == 3:
        outcome, reason = 'failed', 'send_failed'
    elif rc == 4:
        outcome, reason = 'blocked', 'too_long'
    elif rc == 5:
        outcome, reason = 'failed', 'tool_usage'
    elif reply.strip():
        outcome, reason = 'reply', ''
    else:
        outcome, reason = 'no_reply', ''
    return {**base, 'outcome': outcome, 'reason': reason, 'reply': reply, 'exit': rc,
            'status': status, 'argv': argv}


def _spawn(tool, args, timeout):
    import subprocess

    proc = subprocess.run([tool, *args], capture_output=True, text=True, errors='replace',
                          timeout=timeout)
    return proc.returncode, proc.stdout, proc.stderr


def probe_pid(root, runner=None):
    """The USB product id the phone presents, or None when no session could be opened.

    Used only to name Debug USB (KIS, pid 0x1881), which the libirecovery tool itself refuses
    to send commands in: "Shell is not available in Debug USB (KIS) mode."
    """
    tool = Path(root or '') / 'deps' / 'bin' / TOOL
    args = ['--info']
    try:
        if runner is not None:
            rc, out, err = runner(str(tool), args, 30)
        elif tool.is_file():
            rc, out, err = _spawn(str(tool), args, 30)
        else:
            return None
    except Exception:  # noqa: BLE001
        return None
    status = status_lines(err)
    raw = status.get('pid', '')
    try:
        return int(raw, 16)
    except (TypeError, ValueError):
        return None
