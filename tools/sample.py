import json, sys, plistlib, hashlib, struct
sys.path.insert(0, '/tmp/rd')
from entry import directory, read_entry
from zipdir import head_size, central

def img4_payload(b):
    """The IM4P payload: the one large OCTET STRING inside the DER, found by walking it."""
    if b[:1] != b'\x30':
        return b
    best = [b'']

    def walk(start, end):
        i = start
        while i < end - 2:
            tag = b[i]; first = b[i + 1]
            if first < 0x80:
                ln, j = first, i + 2
            else:
                n = first & 0x7F
                ln = int.from_bytes(b[i + 2:i + 2 + n], 'big'); j = i + 2 + n
            body_end = min(j + ln, end)
            if tag in (0x30, 0x31):
                walk(j, body_end)
            elif tag == 0x04 and ln > 1024 and ln > len(best[0]):
                best[0] = b[j:body_end]
            i = body_end

    walk(0, len(b))
    return best[0]


def get(url, tag):
    size = head_size(url)
    cd_off, cd_size = central(url, size)
    rows = directory(url, size, cd_off, cd_size)
    man = plistlib.loads(read_entry(url, rows['BuildManifest.plist']))
    ident = man['BuildIdentities'][0]
    e = ident['Manifest']['RestoreRamDisk']
    path = e['Info']['Path']
    raw = read_entry(url, rows[path])
    payload = img4_payload(raw)
    info = {'tag': tag, 'ipsw': url, 'version': man['ProductVersion'], 'build': man['ProductBuildVersion'],
            'ramdisk_entry': path, 'entry_bytes': len(raw), 'entry_sha256': hashlib.sha256(raw).hexdigest(),
            'sha384_matches_manifest': hashlib.sha384(raw).digest() == e['Digest'],
            'payload_bytes': len(payload) if payload else 0,
            'payload_sha256': hashlib.sha256(payload).hexdigest() if payload else None,
            'magic_at_32': payload[32:36].decode('latin-1') if payload else None,
            'at_1024': payload[1024:1026].decode('latin-1') if payload else None}
    if payload and payload[32:36] == b'NXSB':
        bs, = struct.unpack('<I', payload[36:40]); bc, = struct.unpack('<Q', payload[40:48])
        info.update(apfs_block_size=bs, apfs_block_count=bc, apfs_bytes=bs * bc)
    if payload and payload[1024:1026] == b'H+':
        bs, = struct.unpack('>I', payload[1040:1044]); bc, = struct.unpack('>I', payload[1044:1048])
        info.update(hfs_block_size=bs, hfs_block_count=bc, hfs_bytes=bs * bc)
    return info

if __name__ == '__main__':
    print(json.dumps(get(sys.argv[1], sys.argv[2]), indent=1))
