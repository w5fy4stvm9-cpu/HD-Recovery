"""What Windows itself sees of the USB link, before any tool opens the phone.

The tools this program ships (irecovery, ideviceinfo) see a device that already enumerated: by
the time they run, a socket that is dirty or an IC that cannot answer has either dropped the
device or turned it into a device Windows does not know. This module reads the host's own view -
the device tree Windows built, the problem code it attached to each node, and any property the
host reports about the link - so a failing cable, socket or IC shows as a node with a problem
code instead of as "no device found" from a tool that never got that far.

What is measured, and what is not:

  * the device nodes are Windows' own, from Get-PnpDevice: instance id, friendly name, status and
    problem code. A descriptor that could not be read appears here as Windows' own node, with
    Windows' own name for it, and the problem code it assigned;
  * the link speed is whatever property Windows answers for that node. The keys are not written
    here: every property the host returns for the node is read, and the one whose name says
    'speed' is reported with its own key name beside it. If the host answers no such property,
    the panel says the speed was not readable on this machine - it does not print a number, and
    it does not guess one from the device's family;
  * port reset counts are not read here. Windows does not expose a per-port reset counter through
    the device properties this route uses, so the panel says so rather than showing a zero.

Nothing here writes, resets or re-enumerates anything: it runs one query and reads the answer.
"""
import json
import subprocess

# One fixed script, no interpolation: the arguments are the tool's own, and no value from the
# phone or from a log ever reaches this string.
SCRIPT = (
    "$ErrorActionPreference='Stop';"
    "$out=@();"
    "foreach($d in Get-PnpDevice -PresentOnly | Where-Object { $_.InstanceId -like 'USB\\*' -or $_.Class -in @('USB','Ports','libusbK','WinUSB') }){"
    "  $p=@();"
    "  try { $p = Get-PnpDeviceProperty -InstanceId $d.InstanceId -ErrorAction Stop |"
    "        Where-Object { $_.KeyName -match 'Speed' -or $_.KeyName -match 'LocationInfo' } |"
    "        ForEach-Object { @{ key = $_.KeyName; value = [string]$_.Data } } } catch { }"
    "  $out += @{ instance = $d.InstanceId; name = $d.FriendlyName; status = [string]$d.Status;"
    "            problem = [string]$d.Problem; class = $d.Class; properties = @($p) } };"
    "ConvertTo-Json -InputObject @($out) -Depth 5 -Compress"
)

# The friendly name Windows gives a node whose descriptors it could not read. It is the host's
# own words, and the panel prints them rather than a sentence of this program's.
DESCRIPTOR = 'descriptor request failed'


def _run(command, runner=None):
    runner = runner or subprocess.run
    return runner(command, capture_output=True, text=True, timeout=25,
                  encoding='utf-8', errors='replace')


def read(runner=None):
    """One reading of the host's USB tree, or a state that says why there is none."""
    try:
        done = _run(['powershell', '-NoProfile', '-NonInteractive', '-Command', SCRIPT], runner)
    except (OSError, subprocess.SubprocessError) as error:
        return {'state': 'unavailable', 'reason': str(error)[:200], 'devices': [],
                'descriptor_failures': [], 'speeds': [], 'measured': [], 'not_measured': []}
    if getattr(done, 'returncode', 0) not in (0, None):
        return {'state': 'failed', 'reason': str(getattr(done, 'stderr', '') or '')[:300],
                'devices': [], 'descriptor_failures': [], 'speeds': [],
                'measured': [], 'not_measured': []}
    try:
        rows = json.loads(done.stdout or '[]')
    except ValueError:
        return {'state': 'unreadable', 'reason': 'the host answered in a shape this build does not read',
                'devices': [], 'descriptor_failures': [], 'speeds': [],
                'measured': [], 'not_measured': []}
    if isinstance(rows, dict):
        rows = [rows]
    devices, failures, speeds = [], [], []
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        instance = str(row.get('instance') or '')
        name = str(row.get('name') or '')
        problem = str(row.get('problem') or '')
        devices.append({'instance': instance, 'name': name, 'status': str(row.get('status') or ''),
                        'problem': problem, 'class': str(row.get('class') or '')})
        # A descriptor that could not be read is the host saying so in its own name for the node,
        # or the problem code Windows assigns to a device that failed to start.
        if DESCRIPTOR in name.casefold() or problem not in ('', 'CM_PROB_NONE'):
            failures.append({'instance': instance, 'name': name, 'problem': problem})
        for prop in row.get('properties') or []:
            key = str((prop or {}).get('key') or '')
            value = str((prop or {}).get('value') or '')
            if 'speed' in key.casefold() and value:
                speeds.append({'instance': instance, 'key': key, 'value': value})
    return {'state': 'ok', 'reason': '', 'devices': devices, 'descriptor_failures': failures,
            'speeds': speeds,
            # The two lists the panel prints: what this read established, and what it could not.
            'measured': ['devices', 'problem codes', 'descriptor failures'] +
                        (['link speed'] if speeds else []),
            'not_measured': [] if speeds else ['link speed']}
