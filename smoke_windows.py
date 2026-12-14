"""The Windows calls the Linux test suite cannot reach, run on the Windows runner.

serialport.py talks to Win32 through ctypes: it reads the COM port list from the
registry, walks the USB enumeration for the adapter behind each port, and opens a
port without touching its DTR or RTS lines. None of that can run on Linux, so the
tests there cover the pure functions only and these three calls were never
executed anywhere. They are now, on every build, against the real Win32 API.

No phone and no adapter is needed: a port that cannot exist must fail with the
honest reason, and the registry walk must return a table of the right shape even
when it is empty.
"""

import os
import sys

IMPOSSIBLE_PORT = 'COM250'


def main():
    if os.name != 'nt':
        print('skipped: this smoke path needs Windows')
        return 0
    import serialport

    problems = []

    ports = serialport.ports()
    if not isinstance(ports, list):
        problems.append('ports() returned ' + type(ports).__name__ + ', not a list')
    print('ports: ' + (', '.join(ports) if ports else '(none on this runner)'))

    table = serialport.adapters()
    if not isinstance(table, dict):
        problems.append('adapters() returned ' + type(table).__name__ + ', not a dict')
    for name, info in table.items():
        if not isinstance(info, dict):
            problems.append(name + ': the entry is not a dict')
            continue
        for key in ('vid', 'pid', 'vendor', 'bridge', 'label'):
            if key not in info:
                problems.append(name + ': the entry has no ' + key)
        if info.get('bridge') and not info.get('label'):
            problems.append(name + ': a bridge with no label')
    print('adapters: ' + (', '.join(sorted(table)) if table else '(none on this runner)'))

    try:
        serialport.Port(IMPOSSIBLE_PORT, 115200).open()
        problems.append(IMPOSSIBLE_PORT + ' opened, which cannot be right')
    except serialport.PortError as exc:
        if exc.key != 'port_missing':
            problems.append(IMPOSSIBLE_PORT + ' failed with ' + repr(exc.key) + ', expected port_missing')
        print(IMPOSSIBLE_PORT + ': ' + exc.key + ' (code ' + str(exc.code) + ')')
    except OSError as exc:
        problems.append(IMPOSSIBLE_PORT + ' raised OSError instead of PortError: ' + str(exc)[:120])

    for name in ('write', 'writelines', 'send'):
        if hasattr(serialport.Port, name):
            problems.append('Port has a ' + name + ' method, and the wire is read-only')

    for problem in problems:
        print('FAIL: ' + problem)
    print('windows smoke: ' + ('ok' if not problems else str(len(problems)) + ' problems'))
    return 0 if not problems else 1


if __name__ == '__main__':
    sys.exit(main())
