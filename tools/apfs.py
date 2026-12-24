"""Read an APFS container superblock and its volumes, out of the image itself."""
import struct, sys, hashlib

def describe(path):
    image = open(path, 'rb').read()
    print('file', path, 'bytes', len(image), 'sha256', hashlib.sha256(image).hexdigest())
    print(' magic at 32:', image[32:36])
    oid, xid = struct.unpack('<QQ', image[8:24])
    block_size, = struct.unpack('<I', image[36:40])
    block_count, = struct.unpack('<Q', image[40:48])
    features, ro_compat, incompat = struct.unpack('<QQQ', image[48:72])
    next_oid, next_xid = struct.unpack('<QQ', image[88:104])
    xp_desc_blocks, = struct.unpack('<I', image[104:108])
    spaceman_oid, = struct.unpack('<Q', image[112:120])
    omap_oid, = struct.unpack('<Q', image[120:128])
    fs_count, = struct.unpack('<I', image[180:184])
    print(f' nx_oid {oid} xid {xid} block_size {block_size} block_count {block_count} bytes {block_size*block_count}')
    print(f' features {features} ro_compat {ro_compat} incompat {incompat}')
    print(f' spaceman_oid {spaceman_oid} omap_oid {omap_oid} fs_count {fs_count}')
    for i in range(min(fs_count, 8)):
        fs_oid, = struct.unpack('<Q', image[184 + i * 8:192 + i * 8])
        off = fs_oid * block_size
        block = image[off:off + block_size]
        magic = block[32:36]
        print(f'  volume {i}: oid {fs_oid} byte {off} magic {magic}')
        if magic == b'APSB':
            name = block[704:960].split(b'\0')[0].decode('utf-8', 'replace')
            role, = struct.unpack('<H', block[964:966])
            root, = struct.unpack('<Q', block[136:144])
            print(f'    name {name!r} role {role} root_tree_oid {root} uuid {block[240:256].hex()}')
    print(' gpt header at 512:', image[512:520])
    print(' first 48 bytes:', image[:48].hex())

for p in sys.argv[1:]:
    describe(p)
    print()
