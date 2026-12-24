"""IMG4: the container every file in the boot chain travels in.

iBoot takes a file, not a raw blob. Each of the six things the chain sends - iBSS, iBEC, the
ramdisk, the device tree, the trust cache and the kernelcache - is an IMG4: a small ASN.1
envelope whose first string is the magic `IMG4`, wrapping an `IM4P` (the payload, with a four
character type such as `ibss`), optionally with an `IM4M` manifest and an `IM4R` restore info.

What this module does, and what it deliberately does not:

  * it reads the envelope and hands back the payload, the type and the manifest bytes, so the
    rest of the route can look at a file the technician supplied and say what it actually is
    instead of trusting its name;
  * it writes the same envelope, so a patched iBSS is sent as an `ibss` and not as a blob
    iBoot would refuse;
  * it does not sign anything. On a pwned device the signature is not checked - that is what
    the pwn is for - so the IM4M is carried through unchanged from whatever the build used,
    and nothing here claims it validates.

Reading is tolerant on purpose: an IPSW entry that is not an IMG4 (the restore ramdisk is a
disk image, a trust cache is a bare file) comes back as format `raw` with the bytes untouched,
because refusing to read a file is not the same as the file being wrong.
"""

MAGIC = (b'IMG4', b'IM4P', b'IM4M', b'IM4R')

SEQUENCE = 0x30
IA5 = 0x16
OCTET = 0x04
# The manifest and the restore info ride in context-specific tags 0 and 1, explicitly: the
# tag wraps the whole SEQUENCE, it does not replace its header. A reader that took them for
# plain SEQUENCEs would fail on every real Apple file, which is how this was found.
CONTEXT_MANIFEST = 0xA0
CONTEXT_RESTORE = 0xA1


class FormatError(ValueError):
    """The bytes are not an envelope this module can read."""


def _length(size):
    if size < 0x80:
        return bytes([size])
    body = size.to_bytes((size.bit_length() + 7) // 8, 'big')
    return bytes([0x80 | len(body)]) + body


def _tlv(tag, body):
    return bytes([tag]) + _length(len(body)) + body


def _sequence(*parts):
    return _tlv(SEQUENCE, b''.join(parts))


def _ia5(text):
    return _tlv(IA5, str(text).encode('ascii', 'replace'))


def _octets(data):
    return _tlv(OCTET, bytes(data))


def elements(data, start=0, end=None):
    """Every TLV in `data[start:end]`, as dicts of tag, body and the raw bytes that encode it.

    `raw` is what a caller re-emits when it carries an element it did not build, such as the
    IM4M: the envelope must contain the same bytes, not a re-encoding of them.
    """
    out = []
    index = start
    stop = len(data) if end is None else end
    while index < stop:
        begin = index
        tag = data[index]
        index += 1
        if index >= stop:
            raise FormatError('truncated element')
        first = data[index]
        index += 1
        if first < 0x80:
            size = first
        else:
            count = first & 0x7f
            if count == 0 or count > 4 or index + count > stop:
                raise FormatError('unreadable length')
            size = int.from_bytes(data[index:index + count], 'big')
            index += count
        if index + size > stop:
            raise FormatError('element runs past the data')
        out.append({'tag': tag, 'body': data[index:index + size],
                    'raw': data[begin:index + size]})
        index += size
    return out


def _text(element):
    if element['tag'] not in (IA5, 0x0c, 0x13):  # IA5String, UTF8String, PrintableString
        return ''
    return element['body'].decode('ascii', 'replace')


def _blank():
    return {'format': 'raw', 'type': '', 'description': '', 'payload': b'',
            'manifest': b'', 'restore': b'', 'keybag': b''}


def _read_im4p(kids, out):
    """Fill `out` from the children of an IM4P: magic, four character type, description,
    payload and, on older builds, a keybag."""
    out['payload'] = b''
    if len(kids) > 1:
        out['type'] = _text(kids[1])
    if len(kids) > 2:
        out['description'] = _text(kids[2])
    octets = [kid for kid in kids if kid['tag'] == OCTET]
    if octets:
        out['payload'] = octets[0]['body']
    if len(octets) > 1:
        out['keybag'] = octets[1]['body']


def read(data):
    """The envelope, or the bytes as they are when they are not one.

    The answer always carries `format` and `payload`, so a caller never has to guess: `raw`
    means the file is not an IMG4 and its bytes are the payload, and `type` is empty then.
    """
    out = _blank()
    out['payload'] = bytes(data or b'')
    try:
        top = elements(data or b'')
    except FormatError:
        return out
    if len(top) != 1 or top[0]['tag'] != SEQUENCE:
        return out
    try:
        inner = elements(top[0]['body'])
    except FormatError:
        return out
    if not inner:
        return out
    magic = _text(inner[0])
    if magic == 'IM4P':
        out['format'] = 'IM4P'
        _read_im4p(inner, out)
        return out
    if magic == 'IM4M':
        # A saved SHSH ticket is a bare IM4M, not an envelope: the build takes its manifest
        # from a file like that, so it is read as what it is rather than as an unreadable blob.
        out['format'] = 'IM4M'
        out['manifest'] = top[0]['raw']
        out['payload'] = b''
        return out
    if magic != 'IMG4':
        return out
    out['format'] = 'IMG4'
    for element in inner[1:]:
        # A context tag holds the inner SEQUENCE as its body; a plain SEQUENCE is accepted too,
        # because a file written by an older tool is not a file worth refusing.
        holder = element
        if element['tag'] in (CONTEXT_MANIFEST, CONTEXT_RESTORE):
            try:
                inner_elements = elements(element['body'])
            except FormatError:
                continue
            if not inner_elements:
                continue
            holder = inner_elements[0]
        if holder['tag'] != SEQUENCE:
            continue
        try:
            kids = elements(holder['body'])
        except FormatError:
            continue
        if not kids:
            continue
        name = _text(kids[0])
        if name == 'IM4P':
            _read_im4p(kids, out)
        elif name == 'IM4M':
            out['manifest'] = holder['raw']
        elif name == 'IM4R':
            out['restore'] = holder['raw']
    return out


def payload(data):
    """The bytes iBoot would actually receive: the IM4P payload, or the file itself."""
    return read(data)['payload']


def type_of(data):
    """The four character type an envelope declares, or '' when it declares none."""
    return read(data)['type']


def wrap(fourcc, body, manifest=b'', description=''):
    """An IMG4 carrying `body` as an IM4P of type `fourcc`.

    `manifest` is an IM4M element as it was read (`read(...)['manifest']`), and is carried
    through byte for byte. Nothing is signed here and the docstring says so rather than
    leaving a caller to assume the envelope is trusted.
    """
    if len(str(fourcc)) != 4:
        raise FormatError('a type is four characters, not %r' % (fourcc,))
    im4p = _sequence(_ia5('IM4P'), _ia5(fourcc), _ia5(description), _octets(body))
    parts = [_ia5('IMG4'), im4p]
    if manifest:
        # `manifest` is the IM4M SEQUENCE as it was read; the context tag is added here so a
        # caller never has to know that detail, and the bytes inside are not re-encoded.
        parts.append(_tlv(CONTEXT_MANIFEST, bytes(manifest)))
    return _sequence(*parts)


def describe(data):
    """One line about a file, for a log or a refusal: what it is, not what it is called."""
    info = read(data)
    if info['format'] == 'raw':
        return 'raw %d bytes' % len(info['payload'])
    return '%s %s, %d bytes%s' % (info['format'], info['type'] or '(no type)',
                                  len(info['payload']),
                                  ', with IM4M' if info['manifest'] else ', no IM4M')
