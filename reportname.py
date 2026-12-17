"""The file name of one combined report: iPhone-13_A1B2C3D4E5F6_2026-12-17_0815.pdf.

Four decisions, each one for a reason the technician gave:

- the marketing model first, so every report for one phone sorts together in a folder;
- the full serial next, because the file has to be traceable to the phone without opening it;
- the local date and time last, so two reports for the same phone on the same day never
  overwrite each other;
- the marketing name the technician reads ("iPhone 13", "iPhone 14 Pro Max"), never the
  ProductType ("iPhone14,2"). The name comes from devicenames, which has no row for a
  ProductType it does not know: an unknown model is printed as unknown, never as a guess.

The full serial is also part of what the report prints inside, not only of the file name: the
same values are returned by `identity` so the header and the file name cannot disagree.

Nothing here invents a value. A field that is missing is written `unknown` in its own place, so
the pattern stays exact and the report still says which part it did not have.
"""
import re
from datetime import datetime

import devicenames

# Windows refuses these characters, and a control character is never part of a name.
UNSAFE = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
# Windows also refuses a trailing dot or space, and it strips them silently if we leave them.
EDGES = ' -.'
# Names Windows keeps for devices: a file called CON.pdf cannot be opened.
RESERVED = {'con', 'prn', 'aux', 'nul'} | {f'com{i}' for i in range(1, 10)} | {f'lpt{i}' for i in range(1, 10)}
# Long enough for any model name and a 12-character serial; short enough for a folder path.
MAX_NAME = 120
UNKNOWN = 'unknown'


def safe_part(text):
    """One field of the name, with nothing in it that a file system will not take."""
    value = UNSAFE.sub('-', str(text or ''))
    value = re.sub(r'\s+', '-', value.strip())
    value = re.sub(r'-{2,}', '-', value).strip(EDGES)
    if value.lower() in RESERVED:
        value = '_' + value
    return value


def stamp(when=None):
    """The local date and time as YYYY-MM-DD_HHMM."""
    moment = when or datetime.now()
    return moment.strftime('%Y-%m-%d_%H%M')


def build(model, serial, when=None, ext='pdf'):
    """The file name for one report. The model part alone is shortened if the whole is too long:
    the serial and the time are what make the file traceable and unique, so they stay whole."""
    model_part = safe_part(model) or UNKNOWN
    serial_part = safe_part(serial) or UNKNOWN
    tail = '_%s_%s.%s' % (serial_part, stamp(when), ext.lstrip('.'))
    room = MAX_NAME - len(tail)
    if room < 1:
        raise ValueError('the serial is too long for a file name')
    return model_part[:room].strip(EDGES) + tail


def from_device(device, when=None, ext='pdf'):
    """The file name for a phone as lockdown reports it: ProductType and SerialNumber.

    Both spellings lockdown uses are accepted, because the identity dictionary is passed through
    as it arrived elsewhere in the program and is not normalised.
    """
    device = device or {}
    product = device.get('ProductType') or device.get('product') or ''
    serial = device.get('SerialNumber') or device.get('serial') or ''
    return build(devicenames.marketing_name(product), serial, when, ext)


def identity(device, when=None):
    """What the report prints inside, from the same values as the file name.

    `serial` is the full serial: the report carries it in its header, so a printed page and a
    file name can be matched to each other without opening the other one.
    """
    device = device or {}
    product = device.get('ProductType') or device.get('product') or ''
    serial = device.get('SerialNumber') or device.get('serial') or ''
    moment = when or datetime.now()
    return {'model': devicenames.marketing_name(product) or UNKNOWN,
            'product_type': product or UNKNOWN,
            'serial': serial or UNKNOWN,
            'when': moment.strftime('%Y-%m-%d %H:%M'),
            'file': from_device(device, moment)}
