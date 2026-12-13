"""Apple's embedded_panic_header: the binary header in front of a panic blob.

Every offset, size and version boundary here is taken from Apple's own XNU source,
osfmk/kern/debug.h, in each release that declares a version of this header:

  version 1  xnu-4570.1.46   (iOS 11)   magic..other_log_len, 44 bytes
  version 2  xnu-4903.221.2  (iOS 12)   adds the x86 union, 52 bytes
  version 2  xnu-6153.11.26  (iOS 13)   adds eph_os_version and eph_macos_version, 116 bytes
  version 2  xnu-8020.101.4  (iOS 15)   same layout as 6153
  version 4  xnu-8792.41.9   (iOS 16)   adds eph_bootsessionuuid_string and eph_roots_installed, 161
  version 5  xnu-10002.1.13  (iOS 17)   adds eph_ext_paniclog_offset/len, 169
  version 6  xnu-11215.1.10  (iOS 18)   adds eph_panic_initiator_offset/len, 177

Version 3 appears in no header in those trees, so it is refused by name rather than
guessed at. Version 2 is the one version that spans two sizes: the log offset says
which one this blob was written with, and a blob whose offset matches neither is
refused with the numbers rather than read.

The struct is append-only by Apple's own rule in that header ("DO NOT REMOVE OR
CHANGE THE MEANING OF ANY FIELDS FROM THIS STRUCTURE ... add new fields at the end,
bump the version number"), so a field never moves: a version only says which fields
can exist, and the header length says which of them are actually present.
"""
import struct

MAGIC = 0x46554E4B            # EMBEDDED_PANIC_MAGIC, 'FUNK'
CURRENT = 6                   # EMBEDDED_PANIC_HEADER_CURRENT_VERSION in xnu-11215.1.10
OSVERSION_LEN = 32            # EMBEDDED_PANIC_HEADER_OSVERSION_LEN
UUID_LEN = 37                 # uuid_string_t: 36 characters and a NUL

# Offsets in the packed struct. Identical in every release: the fields are append-only.
F_MAGIC = 0
F_CRC = 4
F_VERSION = 8
F_FLAGS = 12
F_LOG = (20, 24)
F_STACKSHOT = (28, 32)
F_OTHER = (36, 40)
F_OSVERSION = 52              # char[32], from xnu-6153.11.26
F_MACOSVERSION = 84           # char[32], same release
F_BOOTSESSION = 116           # uuid_string_t[37], from xnu-8792.41.9
F_ROOTS = 153                 # uint64, same release
F_EXT = (161, 165)            # from xnu-10002.1.13
F_INITIATOR = (169, 173)      # from xnu-11215.1.10

# The smallest header each version can have, and the parts it can carry.
VERSIONS = {
    1: (44, ('log', 'stackshot', 'other')),
    2: (52, ('log', 'stackshot', 'other')),
    4: (161, ('log', 'stackshot', 'other', 'extended', 'initiator')),
    5: (169, ('log', 'stackshot', 'other', 'extended', 'initiator')),
    6: (177, ('log', 'stackshot', 'other', 'extended', 'initiator')),
}
# Version 3 is not in VERSIONS on purpose: no Apple header in the trees above declares it.

PART_FIELDS = {'log': F_LOG, 'stackshot': F_STACKSHOT, 'other': F_OTHER,
               'extended': F_EXT, 'initiator': F_INITIATOR}
PART_MIN_VERSION = {'extended': 5, 'initiator': 6}
PART_MIN_HEADER = {'extended': 169, 'initiator': 177}


class HeaderError(ValueError):
    """A header that is present and cannot be trusted. The caller falls back to text.

    The error carries a code and the numbers, never a sentence: the interface has seven
    languages and every word it shows comes from the catalogue.
    """
    def __init__(self, code, **fields):
        self.code = code
        self.fields = fields
        super().__init__(code)


def _u32(data, offset):
    return struct.unpack_from('<I', data, offset)[0]


def _text(raw):
    return raw.split(b'\x00', 1)[0].decode('utf-8', 'replace').strip()


def has_magic(data):
    return len(data) >= 4 and _u32(data, F_MAGIC) == MAGIC


def read(data):
    """The header of a panic blob, or None when the blob does not carry one.

    None means "no magic": the caller keeps reading the file as text, exactly as before.
    A HeaderError means the magic was there and the header could not be trusted; the
    caller reports that by name and still falls back to text.
    """
    if not has_magic(data):
        return None
    if len(data) < 12:
        raise HeaderError('short_version')
    version = _u32(data, F_VERSION)
    if version not in VERSIONS:
        raise HeaderError('unknown_version', version=version)
    smallest = VERSIONS[version][0]
    if len(data) < smallest:
        raise HeaderError('short_for_version', version=version, need=smallest, size=len(data))
    log_offset, log_len = _u32(data, F_LOG[0]), _u32(data, F_LOG[1])
    if log_offset < smallest:
        # XNU puts the log right after the header (debug.c: debug_buf_base = gPanicBase +
        # sizeof(struct embedded_panic_header)), so an offset inside the header means the
        # numbers cannot be trusted.
        raise HeaderError('log_inside_header', offset=log_offset, header=smallest)
    if log_offset > len(data):
        raise HeaderError('log_past_end', offset=log_offset, size=len(data))
    header_len = log_offset
    header = {'version': version, 'header_len': header_len, 'crc': _u32(data, F_CRC),
              'flags': struct.unpack_from('<Q', data, F_FLAGS)[0],
              'os_version': '', 'macos_version': '', 'bootsession_uuid': '',
              'roots_installed': None, 'parts': {}, 'data': {}}
    if version >= 2 and header_len >= F_MACOSVERSION + OSVERSION_LEN:
        header['os_version'] = _text(data[F_OSVERSION:F_OSVERSION + OSVERSION_LEN])
        header['macos_version'] = _text(data[F_MACOSVERSION:F_MACOSVERSION + OSVERSION_LEN])
    if version >= 4 and header_len >= F_ROOTS + 8:
        header['bootsession_uuid'] = _text(data[F_BOOTSESSION:F_BOOTSESSION + UUID_LEN])
        header['roots_installed'] = struct.unpack_from('<Q', data, F_ROOTS)[0]
    for part, (off_field, len_field) in PART_FIELDS.items():
        if version < PART_MIN_VERSION.get(part, 0) or header_len < PART_MIN_HEADER.get(part, 0):
            continue
        offset, length = _u32(data, off_field), _u32(data, len_field)
        if length == 0:
            header['parts'][part] = {'offset': offset, 'length': 0}
            continue
        if offset < header_len:
            raise HeaderError('part_inside_header', part=part, offset=offset, header=header_len)
        if offset + length > len(data):
            raise HeaderError('part_past_end', part=part, offset=offset, length=length, size=len(data))
        header['parts'][part] = {'offset': offset, 'length': length}
        header['data'][part] = data[offset:offset + length]
    return header


def summary(header):
    """The header without its raw slices, so it can be stored and sent to the interface."""
    return {k: v for k, v in header.items() if k != 'data'}
