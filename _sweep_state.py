"""Everything the app sends the window, in a non-Russian language, read back for Cyrillic.

The page sweep only sees the states a fixture can build. This one walks the payload itself, so
a sentence composed in Python for a state nobody photographed is caught too.
"""
import json, re, tempfile
from pathlib import Path
import app as A, core as c, i18n

CYR = re.compile(r'[\u0400-\u04FF]')

def walk(value, path=''):
    if isinstance(value, dict):
        for k, v in value.items():
            yield from walk(v, path + '.' + str(k))
    elif isinstance(value, list):
        for i, v in enumerate(value):
            yield from walk(v, '%s[%d]' % (path, i))
    elif isinstance(value, str) and CYR.search(value):
        yield path, value

for lang in ('ar', 'en'):
    tmp = tempfile.TemporaryDirectory(); c.DATA = Path(tmp.name)
    studio = A.Studio()
    studio.set_language(lang)
    payloads = {'state': studio.state(0)}
    for name in ('purple_state', 'arduino_ports', 'arduino_state', 'radios', 'bench_card',
                 'update_pending', 'panic_saved', 'boot_payload'):
        fn = getattr(studio, name, None)
        if fn is None:
            continue
        try:
            payloads[name] = fn()
        except Exception as error:
            payloads[name] = {'error': str(error)[:200]}
    print('==', lang)
    seen = set()
    for name, payload in payloads.items():
        for path, text in walk(payload, name):
            key = (path, text[:80])
            if key in seen:
                continue
            seen.add(key)
            print('  %-46s %s' % (path[:46], text[:150]))
