"""UDIF, the disk image format a ramdisk travels in: reading one, and writing one back.

A restore ramdisk inside an IPSW is a UDIF image: a data fork of chunks, a resource fork that
says how the chunks make up the disk, and a 512 byte trailer at the very end whose first four
bytes are `koly`. iBoot sends the file as it is, so a ramdisk this app builds has to be wrapped
in the same shape - a raw HFS+ image with an IMG4 header round it is not something the phone
will mount.

`read` gives back the plain disk image, decompressing the chunk types this module knows: raw,
zero fill, zlib and bzip2. `write` produces a zlib-chunked image with the resource fork and the
trailer a reader expects. LZFSE chunks are refused by name rather than mis-read, because there
is no decompressor for them here and half a disk image is worse than a clear refusal.

Checked against an independent reader: `7z l` opens an image this module writes and lists the
files inside it. See `test_udif.py`.
"""
import bz2
import struct
import zlib

TRAILER = b'koly'
MISH = 0x6D697368
SECTOR = 512

ZERO = 0x00000000
RAW = 0x00000001
IGNORE = 0x00000002
ADC = 0x80000004
ZLIB = 0x80000005
BZIP2 = 0x80000006
LZFSE = 0x80000007
COMMENT = 0x7FFFFFFE
LAST = 0xFFFFFFFF

REFUSALS = {
    'not-dmg': 'это не образ UDIF: в конце нет подписи koly',
    'lzfse': 'образ сжат LZFSE, а распаковщика для него в этой сборке нет',
    'adc': 'образ сжат ADC, а распаковщика для него в этой сборке нет',
    'unknown-chunk': 'в образе неизвестный тип блока {kind}',
    'no-blkx': 'в ресурсной вилке образа нет таблицы блоков',
    'truncated': 'образ обрывается на блоке данных',
}


class ImageError(ValueError):
    def __init__(self, reason, **fields):
        super().__init__(REFUSALS.get(reason, reason).format(**fields))
        self.reason = reason
        self.fields = fields


def _koly(sector_count, data_length, rsrc_offset, rsrc_length):
    out = bytearray(512)
    out[0:4] = TRAILER
    struct.pack_into('>I', out, 4, 4)            # version
    struct.pack_into('>I', out, 8, 512)          # header size
    struct.pack_into('>I', out, 12, 1)           # flags: flattened
    struct.pack_into('>Q', out, 16, 0)           # running data fork offset
    struct.pack_into('>Q', out, 24, 0)           # data fork offset
    struct.pack_into('>Q', out, 32, data_length)  # data fork length
    struct.pack_into('>Q', out, 40, rsrc_offset)
    struct.pack_into('>Q', out, 48, rsrc_length)
    struct.pack_into('>I', out, 56, 1)           # segment number
    struct.pack_into('>I', out, 60, 1)           # segment count
    out[64:80] = b'HDRecovery\x00\x00\x00\x00\x00\x00'
    struct.pack_into('>I', out, 80, 0)           # data checksum type: none
    struct.pack_into('>I', out, 84, 0)           # data checksum size
    struct.pack_into('>Q', out, 216, 0)          # xml offset
    struct.pack_into('>Q', out, 224, 0)          # xml length
    struct.pack_into('>I', out, 352, 0)          # master checksum type: none
    struct.pack_into('>I', out, 356, 0)
    struct.pack_into('>I', out, 492, 1)          # image variant: read-only
    struct.pack_into('>Q', out, 496, sector_count)
    return bytes(out)


def _mish(sector_number, sector_count, data_offset, runs):
    out = bytearray(204)
    struct.pack_into('>I', out, 0, MISH)
    struct.pack_into('>I', out, 4, 1)
    struct.pack_into('>Q', out, 8, sector_number)
    struct.pack_into('>Q', out, 16, sector_count)
    struct.pack_into('>Q', out, 24, data_offset)
    struct.pack_into('>I', out, 32, 1)          # buffers needed
    struct.pack_into('>I', out, 36, 1)          # block descriptors
    struct.pack_into('>I', out, 200, len(runs))  # numBlocks, after the 136 byte checksum block
    for kind, comment, sector, count, offset, length in runs:
        out += struct.pack('>IIQQQQ', kind, comment, sector, count, offset, length)
    return bytes(out)


def _resource_fork(resources):
    """A classic resource fork holding `resources`: a list of (type, id, data).

    A UDIF reader finds the block table through this fork, so it is not optional: an image with
    the data and the trailer but no `blkx` resource opens as an empty disk.
    """
    data = bytearray()
    entries = []
    for kind, number, body in resources:
        entries.append((kind, number, len(data), body))
        data += struct.pack('>I', len(body)) + body
    types = []
    for kind, number, offset, body in entries:
        for existing in types:
            if existing[0] == kind:
                existing[1].append((number, offset))
                break
        else:
            types.append((kind, [(number, offset)]))

    ref_lists = bytearray()
    type_list_size = 2 + 8 * len(types)
    type_list = bytearray()
    type_list += struct.pack('>H', len(types) - 1)
    position = 0
    for kind, members in types:
        # both counts are stored minus one, and a reference list offset is measured from the
        # start of the type list, not from the start of the fork
        type_list += kind + struct.pack('>HH', len(members) - 1, type_list_size + position)
        for number, offset in members:
            ref_lists += struct.pack('>hH', number, 0xFFFF) + bytes([0]) + offset.to_bytes(3, 'big') + b'\x00\x00\x00\x00'
            position += 12
    name_list = b'\x00\x00'

    # the map starts with a copy of the fork header, then the type list, the reference lists
    # and the names; every offset in it is measured from the start of the map. The copy is not
    # decoration: a reader compares it with the header and refuses the image when it differs.
    body_length = 28 + len(type_list) + len(ref_lists) + len(name_list)
    # the data area starts at 256, not at 16: a reader that checks the fork header against the
    # documented 0x100 head size refuses the image otherwise
    header = struct.pack('>IIII', 256, 256 + len(data), len(data), body_length)
    map_body = bytearray(28)
    map_body[0:16] = header
    struct.pack_into('>H', map_body, 24, 28)                     # type list
    struct.pack_into('>H', map_body, 26, 28 + len(type_list) + len(ref_lists))  # name list
    body = bytes(map_body) + bytes(type_list) + bytes(ref_lists) + name_list
    return header + b'\x00' * (256 - 16) + bytes(data) + body


def write(image, chunk_size=1 << 20, name='ramdisk'):
    """A UDIF image holding `image`, with zlib-compressed chunks and a block table.

    `image` is the plain disk image: a bare HFS+ volume, which is what the reference ramdisk is
    and what the reader hands back.
    """
    data = bytearray()
    runs = []
    sectors = (len(image) + SECTOR - 1) // SECTOR
    for start in range(0, len(image), chunk_size):
        block = image[start:start + chunk_size]
        packed = zlib.compress(block, 9)
        kind = ZLIB if len(packed) < len(block) else RAW
        body = packed if kind == ZLIB else block
        runs.append((kind, 0, start // SECTOR, (len(block) + SECTOR - 1) // SECTOR,
                     len(data), len(body)))
        data += body
    runs.append((LAST, 0, sectors, 0, len(data), 0))
    table = _mish(0, sectors, 0, runs)
    fork = _resource_fork([(b'blkx', 0, table), (b'plst', 0, struct.pack('>HH', 1, 0))])
    rsrc_offset = len(data)
    trailer = _koly(sectors, len(data), rsrc_offset, len(fork))
    return bytes(data) + fork + trailer


def _trailer(image):
    if len(image) < 512 or image[-512:-508] != TRAILER:
        raise ImageError('not-dmg')
    tail = image[-512:]
    fields = {
        'data_offset': struct.unpack('>Q', tail[24:32])[0],
        'data_length': struct.unpack('>Q', tail[32:40])[0],
        'rsrc_offset': struct.unpack('>Q', tail[40:48])[0],
        'rsrc_length': struct.unpack('>Q', tail[48:56])[0],
        'sectors': struct.unpack('>Q', tail[496:504])[0],
    }
    return fields


def _blkx(resource_fork):
    """The block tables inside a resource fork, in the order the plst names them."""
    if len(resource_fork) < 16:
        raise ImageError('no-blkx')
    data_offset, map_offset = struct.unpack('>II', resource_fork[0:8])
    map_start = map_offset
    type_list = map_start + struct.unpack('>H', resource_fork[map_start + 24:map_start + 26])[0]
    count = struct.unpack('>H', resource_fork[type_list:type_list + 2])[0] + 1
    tables = []
    for index in range(count):
        base = type_list + 2 + index * 8
        kind = resource_fork[base:base + 4]
        members, refs = struct.unpack('>HH', resource_fork[base + 4:base + 8])
        for member in range(members + 1):  # the count is stored minus one
            at = type_list + refs + member * 12
            _number, _name, _attrs = struct.unpack('>hHB', resource_fork[at:at + 5])
            offset = int.from_bytes(resource_fork[at + 5:at + 8], 'big')
            length = struct.unpack('>I', resource_fork[data_offset + offset:data_offset + offset + 4])[0]
            body = resource_fork[data_offset + offset + 4:data_offset + offset + 4 + length]
            if kind == b'blkx':
                tables.append(body)
    if not tables:
        raise ImageError('no-blkx')
    return tables


def read(image):
    """The plain disk image inside a UDIF, decompressing the chunks it is made of."""
    fields = _trailer(image)
    fork = image[fields['rsrc_offset']:fields['rsrc_offset'] + fields['rsrc_length']]
    tables = _blkx(fork)
    out = bytearray(fields['sectors'] * SECTOR)
    for table in tables:
        if struct.unpack('>I', table[0:4])[0] != MISH:
            continue
        runs = struct.unpack('>I', table[200:204])[0]
        at = 204
        for _run in range(runs):
            kind, _comment, sector, count, offset, length = struct.unpack(">IIQQQQ", table[at:at + 40])
            at += 40
            if kind == LAST:
                continue
            start = sector * SECTOR
            size = count * SECTOR
            if kind == ZERO:
                continue
            if kind in (IGNORE, COMMENT):
                continue
            block = image[offset:offset + length]
            if len(block) < length:
                raise ImageError('truncated')
            if kind == ZLIB:
                block = zlib.decompress(block)
            elif kind == BZIP2:
                block = bz2.decompress(block)
            elif kind == LZFSE:
                raise ImageError('lzfse')
            elif kind == ADC:
                raise ImageError('adc')
            elif kind != RAW:
                raise ImageError('unknown-chunk', kind=hex(kind))
            out[start:start + len(block)] = block[:size]
    return bytes(out)


def volume(image):
    """The HFS+ volume inside a disk image, whether it is bare or behind a partition map.

    A bare volume starts at byte 0 with the header at 1024. A partitioned one starts with a
    driver descriptor and a partition map, and the volume is wherever the Apple_HFS entry says.
    Both shapes appear in the wild, so both are followed rather than assumed.
    """
    if len(image) > 1536 and image[1024:1026] in (b'H+', b'HX'):
        return image
    if len(image) > 1024:
        count = struct.unpack('>I', image[4:8])[0]
        for index in range(min(count, 64)):
            base = 512 * (1 + index)
            entry = image[base:base + 512]
            if len(entry) < 512:
                break
            if entry[0:2] != b'PM':
                continue
            kind = entry[48:80].rstrip(b'\x00')
            start, size = struct.unpack('>II', entry[8:16])
            if kind == b'Apple_HFS':
                return image[start * SECTOR:start * SECTOR + size * SECTOR]
    raise ImageError('not-dmg')
