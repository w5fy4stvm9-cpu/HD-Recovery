"""Check img4.py against an independent implementation, in both directions.

Not part of the test suite: pyimg4 is not a dependency of the application, and the point here is
that our reader and writer are not the only ones looking at the bytes. Run it by hand:

    pip install pyimg4
    python tools/verify_img4.py /path/to/a.shsh

The ticket is any saved SHSH2 blob: its `ApImg4Ticket` is a real Apple IM4M, which is exactly
what a build carries in its envelopes. Without a ticket the script still checks the payload
round trip and says that the manifest half was skipped.
"""
import plistlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import img4  # noqa: E402


def ticket_from(path):
    blob = plistlib.loads(Path(path).read_bytes())
    value = blob.get('ApImg4Ticket') if isinstance(blob, dict) else None
    return bytes(value) if value else b''


def main(argv):
    try:
        from pyimg4 import IMG4, IM4P
    except ImportError:
        print('pyimg4 is not installed: pip install pyimg4')
        return 2
    ticket = ticket_from(argv[1]) if len(argv) > 1 else b''
    manifest = img4.read(ticket)['manifest'] if ticket else b''
    if ticket:
        print('ticket: %d bytes, read as %s, manifest carried byte for byte: %s'
              % (len(ticket), img4.read(ticket)['format'], manifest == ticket))
    else:
        print('no ticket given: the manifest half of the check is skipped')

    body = b'DECRYPTED-IBSS-BYTES' * 16
    ours = img4.wrap('ibss', body, manifest=manifest, description='verify')
    back = IMG4(ours)
    print('pyimg4 reads ours: fourcc=%s description=%r im4m=%s'
          % (back.im4p.fourcc, back.im4p.description, back.im4m is not None))
    assert back.im4p.fourcc == 'ibss', back.im4p.fourcc
    assert img4.read(ours)['payload'] == body
    if manifest:
        assert img4.read(ours)['manifest'] == manifest

    if manifest:
        theirs = IMG4(im4p=IM4P(fourcc='rdsk', description='theirs', payload=b'RD' * 200),
                      im4m=ticket).output()
        info = img4.read(theirs)
        print('we read pyimg4 output: format=%s type=%s payload=%d manifest=%s'
              % (info['format'], info['type'], len(info['payload']), info['manifest'] == ticket))
        assert info['format'] == 'IMG4' and info['type'] == 'rdsk'
        assert info['manifest'] == ticket
    print('OK')
    return 0


if __name__ == '__main__':
    raise SystemExit(main(sys.argv))
