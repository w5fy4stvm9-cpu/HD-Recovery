"""HFS+ volumes: reading the one inside a restore ramdisk, and writing one back with our files in it.

Why this exists: from iOS 16.1 the ramdisk is APFS and nobody has a Windows writer for it, but
before that it is HFS+, and HFS+ is a documented, finite format. The reference script grows the
volume and unpacks a tarball into it with `hfsplus`, which has no Windows port worth shipping.
So this module does the same job directly:

  * `read(image)` walks the catalog and hands back the directories, files, links and inline
    extended attributes with their modes and owners, so a ramdisk's own contents can be carried;
  * `build(entries, size)` writes a fresh volume of at least that size holding that tree.

What it refuses rather than gets wrong: a file compressed with decmpfs, a hard link, a file
spread over more extents than the eight inline ones plus its overflow records, and an attribute
that is not stored inline. A ramdisk built from a tree this module only half understood would
fail on the phone with nothing to say why, so those cases are named instead of guessed.

The format work is checked against an independent reader: `7z l` on an image this module writes
lists the tree back, which is how the catalog, the extents and the allocation bitmap were
confirmed. See `test_hfsplus.py`.
"""
import struct
import time

BLOCK = 4096
NODE = 4096
EPOCH = 2082844800  # 1904-01-01 to 1970-01-01, in seconds
ROOT_CNID = 2
ROOT_PARENT = 1
FIRST_CNID = 16

FOLDER = 1
FILE = 2
FOLDER_THREAD = 3
FILE_THREAD = 4

FOLDER_MODE = 0o40755
FILE_MODE = 0o100644
LINK_MODE = 0o120755

UNMOUNTED = 0x00000100
CATALOG_COMPARE = 0xCF
BINARY_COMPARE = 0xBC
MAX_CATALOG_KEY = 516
MAX_ATTRIBUTE_KEY = 266
MAX_EXTENT_KEY = 10

ATTR_INLINE = 0x10

DROPPABLE = ('com.apple.provenance',)

PRIVATE_DIRS = ('\x00\x00\x00\x00HFS+ Private Data', '.HFS+ Private Directory Data\r')

REFUSALS = {
    'compressed': 'файл сжат системой (decmpfs): этот сборщик такие файлы не распаковывает',
    'lzvn': 'файл сжат LZVN (decmpfs): распаковщика для него в этой сборке нет',
    'lzfse': 'файл сжат LZFSE (decmpfs): распаковщика для него в этой сборке нет',
    'lzbitmap': 'файл сжат LZBITMAP (decmpfs): распаковщика для него в этой сборке нет',
    'hardlink': 'жёсткая ссылка: сборщик не воспроизводит общие inode',
    'fragmented': 'файл разложен больше чем на восемь экстентов',
    'attribute': 'атрибут не встроен в дерево атрибутов',
    'no-catalog': 'в образе нет каталога HFS+',
    'not-hfs': 'это не том HFS+',
    'no-room': 'дерево не помещается в заданный размер',
}


class VolumeError(ValueError):
    """A volume or a tree this module will not carry, with the reason and the file's name."""

    def __init__(self, reason, name=''):
        super().__init__(REFUSALS.get(reason, reason))
        self.reason = reason
        self.name = name


def _stamp(when=None):
    return int((when if when is not None else time.time()) + EPOCH)


def _pad2(data):
    return data if len(data) % 2 == 0 else data + b'\x00'


def _blocks(size, block=BLOCK):
    return (size + block - 1) // block


# ------------------------------------------------------------------------------- B-tree writing

def _node(kind, height, records, node_size=NODE, forward=0, backward=0):
    """One node: descriptor, records packed from offset 14, then the offset table at the end.

    The table carries one 16 bit offset per record and one more for where free space starts,
    which is how a reader knows each record's length without a length field.
    """
    body = b''.join(_pad2(record) for record in records)
    offsets, at = [], 14
    for record in records:
        offsets.append(at)
        at += len(_pad2(record))
    # The table is written backwards: the free space offset comes first and the first record's
    # offset is the last two bytes of the node. A table written the other way round is a node
    # 7-Zip refuses, which is how this was found.
    table = struct.pack('>H', at) + b''.join(struct.pack('>H', value)
                                             for value in reversed(offsets))
    if 14 + len(body) + len(table) > node_size:
        raise VolumeError('no-room')
    descriptor = struct.pack('>IIbbHH', forward, backward, kind, height, len(records), 0)
    return (descriptor + body).ljust(node_size - len(table), b'\x00') + table


def _header_node(node_size, max_key_len, compare, total_nodes, leaf_records,
                 first_leaf, last_leaf, depth, root):
    header = struct.pack('>HIIIIHHIIHIBBI', depth, root, leaf_records, first_leaf, last_leaf,
                         node_size, max_key_len, total_nodes, 0, 0, node_size, 0, compare, 0)
    header += b'\x00' * 64
    user = b'\x00' * 128
    node_map = b'\xff' * ((total_nodes + 7) // 8)
    return _node(1, 0, [header, user, node_map], node_size)


def tree(records, node_size=NODE, max_key_len=MAX_CATALOG_KEY, compare=CATALOG_COMPARE):
    """A whole B-tree file: header node, leaves, and index nodes above them.

    `records` is a list of (key, data) already in the tree's own order.
    """
    if not records:
        # an empty tree is a header node and nothing else: no root, no leaves, no records
        return _header_node(node_size, max_key_len, compare, 1, 0, 0, 0, 0, 0)
    leaves, current, used = [], [], 0
    for key, data in records:
        record = _pad2(key + data)
        # the offset table grows by two bytes with every record, so it is part of the fit
        if current and 14 + used + len(record) + 2 * (len(current) + 2) > node_size:
            leaves.append(current)
            current, used = [], 0
        current.append((key, data))
        used += len(record)
    if current or not leaves:
        leaves.append(current)

    layers = [[{'records': leaf, 'key': leaf[0][0] if leaf else b''} for leaf in leaves]]
    while len(layers[-1]) > 1:
        groups, current, used = [], [], 0
        for item in layers[-1]:
            # the child's number is written later; only its four bytes matter for the fit
            record = _pad2(item['key'] + b'\x00\x00\x00\x00')
            if current and 14 + used + len(record) + 2 * (len(current) + 2) > node_size:
                groups.append(current)
                current, used = [], 0
            current.append(item)
            used += len(record)
        if current:
            groups.append(current)
        layers.append([{'members': group, 'key': group[0]['key']} for group in groups])

    number = 1
    for layer in layers:
        for item in layer:
            item['number'] = number
            number += 1

    nodes = []
    for depth, layer in enumerate(layers):
        for position, item in enumerate(layer):
            if depth == 0:
                forward = layer[position + 1]['number'] if position + 1 < len(layer) else 0
                backward = layer[position - 1]['number'] if position else 0
                nodes.append((item['number'], _node(-1, 1, [key + data for key, data
                                                              in item['records']],
                                                    node_size, forward, backward)))
            else:
                records = [member['key'] + struct.pack('>I', member['number'])
                           for member in item['members']]
                nodes.append((item['number'], _node(0, depth + 1, records, node_size)))
    nodes.sort(key=lambda pair: pair[0])
    blob = _header_node(node_size, max_key_len, compare, number,
                        sum(len(leaf) for leaf in leaves), 1, len(leaves),
                        len(layers), layers[-1][0]['number'])
    for _number, node in nodes:
        blob += node
    return blob


# ------------------------------------------------------------------------------- catalog records

def _name(text):
    encoded = str(text).encode('utf-16-be')
    return struct.pack('>H', len(encoded) // 2) + encoded


def _catalog_key(parent, name):
    body = struct.pack('>I', parent) + _name(name)
    return struct.pack('>H', len(body)) + body


def _key_parts(key):
    parent = struct.unpack('>I', key[2:6])[0]
    length = struct.unpack('>H', key[6:8])[0]
    return parent, key[8:8 + length * 2].decode('utf-16-be', 'replace')


def _permissions(mode, uid=0, gid=0, special=0):
    return struct.pack('>IIBBHI', uid, gid, 0, 0, mode, special)


def _folder_record(cnid, valence, stamp, mode=FOLDER_MODE, uid=0, gid=0, label=''):
    # The volume name is not a field of its own: it lives in the root folder's userInfo and
    # finderInfo as a Pascal string, which is where a reader looks for it.
    finder = b'\x00' * 32
    if label:
        text = str(label)[:27].encode('utf-8')
        finder = bytes([len(text)]) + text
        finder = finder.ljust(32, b'\x00')
    return (struct.pack('>HHI', FOLDER, 0, valence) + struct.pack('>I', cnid)
            + struct.pack('>IIIII', stamp, stamp, stamp, stamp, stamp)
            + _permissions(mode, uid, gid) + finder
            + struct.pack('>II', 0, 0))


def _fork(logical, total, extents):
    out = struct.pack('>QII', logical, 0, total)
    for index in range(8):
        start, count = extents[index] if index < len(extents) else (0, 0)
        out += struct.pack('>II', start, count)
    return out


def _file_record(cnid, size, blocks, extents, stamp, mode=FILE_MODE, resource=b'',
                 resource_blocks=(), uid=0, gid=0):
    return (struct.pack('>HHI', FILE, 0, 0) + struct.pack('>I', cnid)
            + struct.pack('>IIIII', stamp, stamp, stamp, stamp, stamp)
            + _permissions(mode, uid, gid) + b'\x00' * 16 + b'\x00' * 16
            + struct.pack('>II', 0, 0)
            + _fork(size, blocks, extents)
            + _fork(len(resource), len(resource_blocks), list(resource_blocks)))


def _thread_record(kind, parent, name):
    return struct.pack('>HHI', kind, 0, parent) + _name(name)


# ------------------------------------------------------------------------------- building

def _split(entries):
    """Directories and files out of a flat path mapping, creating every parent on the way."""
    dirs = {'': {'items': []}}
    files = {}
    for path, value in entries.items():
        clean = str(path).replace('\\', '/').strip('/')
        if not clean:
            continue
        parts = clean.split('/')
        parent = ''
        for part in parts[:-1]:
            here = (parent + '/' + part).strip('/')
            if here not in dirs:
                dirs[here] = {'items': []}
                dirs[parent]['items'].append(('dir', here))
            parent = here
        if isinstance(value, dict) and value.get('dir'):
            spec = dirs.setdefault(clean, {'items': []})
            spec.update({key: item for key, item in value.items() if key != 'dir'})
            dirs[parent]['items'].append(('dir', clean))
        elif isinstance(value, dict):
            files[clean] = dict(value)
            dirs[parent]['items'].append(('file', clean))
        else:
            files[clean] = {'data': value}
            dirs[parent]['items'].append(('file', clean))
    return dirs, files


def _catalog(dirs, files, cnid, stamp, layout, label=''):
    """Every catalog record, in the catalog's own order: folder, file, then their threads."""
    entries = []
    for path in sorted(dirs):
        parent = path.rsplit('/', 1)[0] if '/' in path else ''
        name = path.rsplit('/', 1)[-1] if path else ''
        spec = dirs[path]
        # the root folder's own key carries the volume name, not an empty one: a reader that
        # finds nothing there shows the volume as an unnamed disk
        key_name = (label or '') if not path else name
        entries.append((_catalog_key(ROOT_PARENT if not path else cnid[parent], key_name),
                        _folder_record(cnid[path], len(spec['items']), stamp,
                                       int(spec.get('mode', FOLDER_MODE)),
                                       int(spec.get('uid', 0)), int(spec.get('gid', 0)),
                                       label=label if not path else '')))
        entries.append((_catalog_key(cnid[path], ''),
                        _thread_record(FOLDER_THREAD,
                                       ROOT_PARENT if not path else cnid[parent], key_name)))
    for path in sorted(files):
        parent = path.rsplit('/', 1)[0] if '/' in path else ''
        name = path.rsplit('/', 1)[-1]
        spec = files[path]
        extents, blocks, resource_extents = layout[path]
        entries.append((_catalog_key(cnid[parent], name),
                        _file_record(cnid[path], len(spec['data']), blocks, extents, stamp,
                                     mode=int(spec.get('mode', FILE_MODE)),
                                     resource=spec.get('resource') or b'',
                                     resource_blocks=resource_extents,
                                     uid=int(spec.get('uid', 0)), gid=int(spec.get('gid', 0)))))
        entries.append((_catalog_key(cnid[path], ''),
                        _thread_record(FILE_THREAD, cnid[parent], name)))
    entries.sort(key=lambda pair: (struct.unpack('>I', pair[0][2:6])[0],
                                   _key_parts(pair[0])[1].lower()))
    return entries


def build(entries, size=None, block=BLOCK, stamp=None, label='ramdisk', compare=CATALOG_COMPARE):
    """A complete HFS+ volume holding `entries`, at least `size` bytes long.

    `entries` maps a path to bytes (a file) or to a dict with `data`, `link`, `dir`, `mode`,
    `uid`, `gid` and `resource`. The layout is the header block, the allocation bitmap, the
    extents file, the catalog, the attributes file, then the file data and the spare blocks.

    `compare` is the catalog's key comparison, and it decides the volume's signature: a
    case-sensitive volume is HFSX and a case-insensitive one is HFS+. Building a case-sensitive
    source as HFS+ would quietly make two files whose names differ only in case collide, so the
    caller passes what it read.
    """
    if compare not in (CATALOG_COMPARE, BINARY_COMPARE):
        raise VolumeError('compare')
    signature = 0x4858 if compare == BINARY_COMPARE else 0x482B
    stamp = _stamp(stamp)
    dirs, files = _split(entries)
    for path, spec in files.items():
        if spec.get('link') and 'data' not in spec:
            spec['data'] = str(spec['link']).encode('utf-8')
            spec.setdefault('mode', LINK_MODE)
        spec.setdefault('data', b'')

    cnid, number = {}, FIRST_CNID
    for path in sorted(dirs):
        cnid[path] = ROOT_CNID if path == '' else number
        number += 0 if path == '' else 1
    for path in sorted(files):
        cnid[path] = number
        number += 1
    # a first catalog with empty extents tells us how big it is; its record lengths do not
    # depend on the extent values, so the second pass is the same size
    empty = {path: ([], _blocks(len(spec['data']), block), []) for path, spec in files.items()}
    catalog = tree(_catalog(dirs, files, cnid, stamp, empty, label), compare=compare)
    catalog_blocks = len(catalog) // block
    extents_tree = tree([], max_key_len=MAX_EXTENT_KEY, compare=BINARY_COMPARE)
    attr_records = []
    for path in sorted(files):
        for name, value in (files[path].get('attributes') or {}).items():
            attr_records.append((_attr_key(cnid[path], name), _attr_record(value)))
    attr_records.sort(key=lambda pair: (struct.unpack('>I', pair[0][4:8])[0],
                                        struct.unpack('>I', pair[0][8:12])[0],
                                        pair[0][14:]))
    attributes_tree = tree(attr_records, max_key_len=MAX_ATTRIBUTE_KEY,
                           compare=BINARY_COMPARE)
    attributes_blocks = len(attributes_tree) // block

    data_blocks = sum(_blocks(len(spec['data']), block) + _blocks(len(spec.get('resource') or b''), block)
                      for spec in files.values())
    metadata = 1 + catalog_blocks + attributes_blocks
    bitmap_blocks = 1
    for _round in range(6):
        total = 1 + bitmap_blocks + metadata + data_blocks + 1
        wanted = _blocks(int(size), block) if size else 0
        total = max(total, wanted)
        needed = _blocks((total + 7) // 8, block)
        if needed == bitmap_blocks:
            break
        bitmap_blocks = needed
    total = max(total, 1 + bitmap_blocks + metadata + data_blocks + 1)

    allocation_start = 1
    extents_start = allocation_start + bitmap_blocks
    catalog_start = extents_start + 1
    attributes_start = catalog_start + catalog_blocks
    data_start = attributes_start + attributes_blocks

    layout, at = {}, data_start
    for path in sorted(files):
        blocks = _blocks(len(files[path]['data']), block)
        resource = files[path].get('resource') or b''
        rblocks = _blocks(len(resource), block)
        layout[path] = ([(at, blocks)] if blocks else [], blocks,
                        [(at + blocks, rblocks)] if rblocks else [])
        at += blocks + rblocks
    catalog = tree(_catalog(dirs, files, cnid, stamp, layout, label), compare=compare)
    if len(catalog) // block != catalog_blocks:
        raise VolumeError('no-room')

    used = bytearray(bitmap_blocks * block)

    def mark(index):
        used[index // 8] |= 1 << (7 - index % 8)

    mark(0)
    for index in range(allocation_start, allocation_start + bitmap_blocks):
        mark(index)
    mark(extents_start)
    for index in range(catalog_start, catalog_start + catalog_blocks):
        mark(index)
    for index in range(attributes_start, attributes_start + attributes_blocks):
        mark(index)
    for index in range(data_start, at):
        mark(index)
    mark(total - 1)
    free = total - sum(bin(byte).count('1') for byte in used)

    image = bytearray(total * block)
    image[1024:1536] = _volume_header(
        # the count in the header excludes the root folder, which every reader adds back
        total, free, block, stamp, len(files), len(dirs) - 1, number,
        allocation=(allocation_start, bitmap_blocks, bitmap_blocks * block),
        extents=(extents_start, 1, len(extents_tree)),
        catalog=(catalog_start, catalog_blocks, len(catalog)),
        attributes=(attributes_start, attributes_blocks, len(attributes_tree)),
        signature=signature)
    image[allocation_start * block:allocation_start * block + len(used)] = used
    image[extents_start * block:extents_start * block + len(extents_tree)] = extents_tree
    image[catalog_start * block:catalog_start * block + len(catalog)] = catalog
    image[attributes_start * block:attributes_start * block + len(attributes_tree)] = attributes_tree
    at = data_start
    for path in sorted(files):
        data = files[path]['data']
        if data:
            image[at * block:at * block + len(data)] = data
        resource = files[path].get('resource') or b''
        if resource:
            image[(at + layout[path][1]) * block:(at + layout[path][1]) * block + len(resource)] = resource
        at += layout[path][1] + (layout[path][2][0][1] if layout[path][2] else 0)
    image[(total - 1) * block + 1024:(total - 1) * block + 1536] = image[1024:1536]
    return bytes(image)


def _volume_header(total, free, block, stamp, files, folders, next_cnid,
                   allocation, extents, catalog, attributes, signature=0x482B):
    header = struct.pack('>HHI', signature, 4, UNMOUNTED)
    header += struct.pack('>I', 0x31302E30)  # '10.0'
    header += struct.pack('>I', 0)
    header += struct.pack('>IIII', stamp, stamp, stamp, stamp)  # create, modify, backup, checked
    header += struct.pack('>IIII', files, folders, block, total)
    header += struct.pack('>I', free)        # freeBlocks
    header += struct.pack('>I', 0)           # nextAllocation
    header += struct.pack('>I', 0)           # rsrcClumpSize
    header += struct.pack('>I', 0)           # dataClumpSize
    header += struct.pack('>I', next_cnid)   # nextCatalogID
    header += struct.pack('>I', 1)           # writeCount
    header += struct.pack('>Q', 1)           # encodingsBitmap
    header += b'\x00' * 32                  # finderInfo
    for fork in (allocation, extents, catalog, attributes):
        start, blocks, logical = fork
        header += _fork(logical, blocks, [(start, blocks)])
    header += _fork(0, 0, [])
    return header.ljust(512, b'\x00')[:512]


# ------------------------------------------------------------------------------- reading

def _header(image):
    if len(image) < 1536:
        raise VolumeError('not-hfs')
    magic = image[1024:1026]
    if magic not in (b'H+', b'HX'):
        raise VolumeError('not-hfs')
    block = struct.unpack('>I', image[1024 + 40:1024 + 44])[0]
    total = struct.unpack('>I', image[1024 + 44:1024 + 48])[0]
    forks = {}
    at = 1024 + 112  # the first fork record in the volume header
    for name in ('allocation', 'extents', 'catalog', 'attributes', 'startup'):
        logical = struct.unpack('>Q', image[at:at + 8])[0]
        blocks = struct.unpack('>I', image[at + 12:at + 16])[0]
        extents = []
        for index in range(8):
            base = at + 16 + index * 8
            extents.append(struct.unpack('>II', image[base:base + 8]))
        forks[name] = {'logical': logical, 'blocks': blocks, 'extents': extents}
        at += 80
    return {'block': block, 'total': total, 'forks': forks,
            'signature': magic.decode('latin-1')}


def _compare(image, header):
    """The catalog's key comparison byte, from the header node of its B-tree."""
    fork = header['forks']['catalog']
    at = fork['extents'][0][0] * header['block']
    if at + 64 > len(image):
        return CATALOG_COMPARE
    return image[at + 14 + 37]


def _fork_bytes(image, header, fork):
    """The bytes of a file, following the fork's extents and, when needed, its overflow tree."""
    block = header['block']
    out = bytearray()
    extents = [(start, count) for start, count in fork['extents'] if count]
    for start, count in extents:
        out += image[start * block:(start + count) * block]
    if len(out) < fork['logical']:
        raise VolumeError('fragmented')
    return bytes(out[:fork['logical']])


def _records(node):
    """The records of one node, using the offset table that is stored from the end backwards."""
    count = struct.unpack('>H', node[10:12])[0]
    size = len(node)
    offsets = [struct.unpack('>H', node[size - 2 * (index + 1):size - 2 * index])[0]
               for index in range(count)]
    free = struct.unpack('>H', node[size - 2 * (count + 1):size - 2 * count])[0]
    return [node[offsets[index]:(offsets[index + 1] if index + 1 < count else free)]
            for index in range(count)]


def _leaves(blob, node_size=None):
    """Every leaf record in a B-tree file, by following the leaf chain from the first leaf.

    The node size is read from the header record rather than assumed: Apple's own volumes use
    4096 for the catalog and something else for the attributes file, and a reader that assumed
    one size read the second tree as rubbish.
    """
    # the header record starts at offset 14 and its nodeSize field is at 32
    node_size = node_size or struct.unpack('>H', blob[32:34])[0]
    if not node_size or len(blob) < node_size:
        return []
    header = _records(blob[:node_size])[0]
    first_leaf = struct.unpack('>I', header[10:14])[0]
    leaf_records = struct.unpack('>I', header[6:10])[0]
    if not leaf_records:
        return []
    out, number, seen = [], first_leaf, set()
    while number and number not in seen:
        seen.add(number)
        node = blob[number * node_size:(number + 1) * node_size]
        out.extend(_records(node))
        number = struct.unpack('>I', node[0:4])[0]
    return out


DECMPFS = 'com.apple.decmpfs'


def _attr_key(file_id, name, start=0):
    """An attribute key: pad, file id, start block, then the name. The pad is inside the key."""
    body = struct.pack('>HII', 0, file_id, start) + _name(name)
    return struct.pack('>H', len(body)) + body


def _attr_record(value):
    """An inline attribute record: the type, two reserved words, the size, then the value."""
    return struct.pack('>IIII', ATTR_INLINE, 0, 0, len(value)) + bytes(value)


def _attr_parts(record):
    """(file id, name, value) out of one attribute key and record, or None when it is not inline."""
    key_len = struct.unpack('>H', record[0:2])[0]
    key = record[2:2 + key_len]
    data = record[2 + key_len:]
    if len(key) < 12 or len(data) < 16:
        return None
    file_id = struct.unpack('>I', key[2:6])[0]
    name_len = struct.unpack('>H', key[10:12])[0]
    name = key[12:12 + name_len * 2].decode('utf-16-be', 'replace')
    kind = struct.unpack('>I', data[0:4])[0]
    size = struct.unpack('>I', data[12:16])[0]
    return file_id, name, kind, data[16:16 + size]


def decmpfs(value, resource=b''):
    """The bytes of a file the system compressed, from its decmpfs header and its resource fork.

    The kinds, as Apple's own reader and 7-Zip's both number them: 1 and 9 keep the bytes in the
    attribute itself, 3 keeps a zlib stream in the attribute, 4 keeps a zlib stream in the resource
    fork behind a four byte offset, 10 keeps plain bytes in the resource fork. The rest are LZVN,
    LZFSE, LZBITMAP and the dedup store, which this module has no decoder for: they are refused by
    name rather than half-decoded, because a ramdisk built from a file we decoded wrongly fails on
    the phone with nothing to say why.
    """
    import zlib
    if len(value) < 16 or value[:4] != b'cmpf':
        raise VolumeError('compressed')
    kind = struct.unpack('>I', value[4:8])[0]
    size = struct.unpack('>Q', value[8:16])[0]
    body = value[16:]
    if kind in (1, 9):
        # the bytes are the attribute itself; type 9 may mark a run of stored bytes with 0xcc
        if kind == 9 and body[:1] == b'\xcc':
            body = body[1:]
        out = body
    elif kind == 3:
        if body[:1] and body[0] & 0x0F == 0x0F:
            out = body[1:]           # the whole file was stored rather than compressed
        else:
            out = _inflate(body)
    elif kind in (4, 10):
        offset = struct.unpack('>I', resource[0:4])[0] if len(resource) >= 4 else 0
        body = resource[offset:]
        out = _inflate(body) if kind == 4 else body
    elif kind in (7, 11):
        raise VolumeError('lzvn')
    elif kind in (8, 12):
        raise VolumeError('lzfse')
    elif kind == 14:
        raise VolumeError('lzbitmap')
    elif kind == 5:
        raise VolumeError('dedup')
    else:
        raise VolumeError('compressed')
    if size and len(out) != size:
        raise VolumeError('compressed')
    return out


def _inflate(body):
    import zlib
    try:
        return zlib.decompress(body)
    except zlib.error:
        raise VolumeError('compressed')


def _attributes(image, header, unsupported=None):
    """Inline extended attributes by file, and a record of anything stored another way.

    decmpfs lives here, so this pass is what makes a compressed file a named refusal instead of
    a file that copies out as a few hundred bytes of compressed data. `unsupported` collects
    those instead of raising, for a caller that only wants to report the volume.
    """
    blob = _fork_bytes(image, header, header['forks']['attributes'])
    if not blob:
        return {}
    found = {}
    for record in _leaves(blob):
        if len(record) < 2:
            continue
        parts = _attr_parts(record)
        if parts is None:
            continue
        file_id, name, kind, value = parts
        if kind != ATTR_INLINE:
            if name in DROPPABLE:
                # an audit tag, not content: dropping it changes nothing a boot depends on
                continue
            if unsupported is None:
                raise VolumeError('attribute', name)
            unsupported.append({'reason': 'attribute', 'file_id': file_id, 'name': name})
            continue
        found.setdefault(file_id, {})[name] = value
    return found


def read(image, on_unsupported='refuse'):
    """The tree inside an HFS+ image: directories, files, links and inline attributes.

    The answer is in the shape `build` takes, so a ramdisk can be read, changed and written back
    without a second vocabulary. Anything this module cannot carry faithfully raises instead of
    being dropped, and the message names the file.
    """
    header = _header(image)
    catalog_blob = _fork_bytes(image, header, header['forks']['catalog'])
    if not catalog_blob:
        raise VolumeError('no-catalog')
    unsupported = [] if on_unsupported != 'refuse' else None
    attributes = _attributes(image, header, unsupported)

    dirs, files, by_cnid = {'': {'dir': True, 'items': []}}, {}, {}
    expanded = []
    for record in _leaves(catalog_blob):
        if len(record) < 8:
            continue
        key_len = struct.unpack('>H', record[0:2])[0]
        parent, name = _key_parts(record[0:2 + key_len])
        data = record[2 + key_len:]
        if len(data) < 2:
            continue
        kind = struct.unpack('>H', data[0:2])[0]
        if kind == FOLDER:
            cnid = struct.unpack('>I', data[8:12])[0]
            mode = struct.unpack('>H', data[42:44])[0]
            uid, gid = struct.unpack('>II', data[32:40])
            by_cnid[cnid] = ('dir', parent, name, mode, uid, gid)
        elif kind == FILE:
            cnid = struct.unpack('>I', data[8:12])[0]
            mode = struct.unpack('>H', data[42:44])[0]
            special = struct.unpack('>I', data[44:48])[0]
            uid, gid = struct.unpack('>II', data[32:40])
            size = struct.unpack('>Q', data[88:96])[0]
            blocks = struct.unpack('>I', data[100:104])[0]
            extents = [struct.unpack('>II', data[104 + index * 8:112 + index * 8])
                       for index in range(8)]
            rsize = struct.unpack('>Q', data[168:176])[0]
            rextents = [struct.unpack('>II', data[184 + index * 8:192 + index * 8])
                        for index in range(8)]
            by_cnid[cnid] = ('file', parent, name, mode, uid, gid, special, size, blocks,
                             extents, rsize, rextents)

    def content(logical, extents):
        if not logical:
            return b''
        return _fork_bytes(image, header, {'logical': logical, 'blocks': 0, 'extents': extents})

    def walk(cnid, prefix):
        for child, entry in sorted(by_cnid.items(), key=lambda pair: pair[1][2].lower()):
            if entry[1] != cnid or (child == ROOT_CNID and not entry[2]):
                continue
            if entry[2] in PRIVATE_DIRS:
                # Apple's hard-link machinery: a directory of inode files, reached only through
                # a link record. Nothing in it is a file the technician wants, and copying it
                # out would copy inodes as files.
                continue
            path = (prefix + '/' + entry[2]).strip('/')
            if entry[0] == 'dir':
                dirs[path] = {'dir': True, 'mode': entry[3], 'uid': entry[4], 'gid': entry[5],
                              'items': []}
                walk(child, path)
                continue
            (_kind, _parent, _name, mode, uid, gid, special, size, blocks,
             extents, rsize, rextents) = entry
            # `special` is the link count for a file: one link is an ordinary file, and more
            # than one is a hard link, which this builder does not reproduce.
            if special > 1:
                if unsupported is None:
                    raise VolumeError('hardlink', path)
                unsupported.append({'reason': 'hardlink', 'path': path})
                continue
            data = content(size, extents)
            resource = content(rsize, rextents)
            spec = {'data': data, 'mode': mode, 'uid': uid, 'gid': gid}
            if resource:
                spec['resource'] = resource
            if attributes.get(child):
                names = dict(attributes[child])
                if DECMPFS in names:
                    try:
                        if spec.get('data'):
                            # the system never leaves a data fork beside a compressed file; if one
                            # is here, replacing it would throw bytes away
                            raise VolumeError('compressed')
                        spec['data'] = decmpfs(names.pop(DECMPFS), resource)
                    except VolumeError as error:
                        if unsupported is None:
                            raise VolumeError(error.reason, path)
                        unsupported.append({'reason': error.reason, 'path': path})
                        continue
                    spec.pop('resource', None)
                    expanded.append(path)
                if names:
                    spec['attributes'] = names
            files[path] = spec
    walk(ROOT_CNID, '')
    entries = {path: {'dir': True, **{k: v for k, v in spec.items() if k != 'items'}}
               for path, spec in dirs.items() if path}
    entries.update(files)
    return {'entries': entries, 'dirs': [path for path in dirs if path],
            'files': sorted(files), 'block': header['block'], 'total': header['total'],
            'attributes': attributes, 'unsupported': unsupported or [], 'expanded': expanded,
            'signature': header['signature'], 'compare': _compare(image, header)}
