"""Every value the README quotes, computed fresh from the three IPSWs."""
import sys, json, hashlib, struct, plistlib
sys.path.insert(0, '/tmp/rd')
from entry import directory, read_entry
from zipdir import head_size, central

SAMPLES = [
    ('iPhone X', 'iPhone10,3', '16.0', '20A362',
     'https://updates.cdn-apple.com/2022FallFCS/fullrestores/012-65861/0A0400A0-2174-4D49-91B7-43FC9DE24272/iPhone10,3,iPhone10,6_16.0_20A362_Restore.ipsw'),
    ('iPhone X', 'iPhone10,3', '16.7.16', '20H392',
     'https://updates.cdn-apple.com/2025FallFCS/fullrestores/122-77006/1158E502-D76D-4226-AA06-ED5E30CD1111/iPhone10,3,iPhone10,6_16.7.16_20H392_Restore.ipsw'),
    ('iPhone XS', 'iPhone11,2', '17.7', '21H16',
     'https://updates.cdn-apple.com/2024FallFCS/fullrestores/062-79002/2CDE0E28-284D-4554-A20B-DAFB4703AF3F/iPhone11,2,iPhone11,4,iPhone11,6_17.7_21H16_Restore.ipsw'),
]

def payload_of(b):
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

for name, ident, version, build, url in SAMPLES:
    size = head_size(url)
    cd_off, cd_size = central(url, size)
    rows = directory(url, size, cd_off, cd_size)
    man = plistlib.loads(read_entry(url, rows['BuildManifest.plist']))
    entry = man['BuildIdentities'][0]['Manifest']['RestoreRamDisk']
    path = entry['Info']['Path']
    raw = read_entry(url, rows[path])
    pay = payload_of(raw)
    out = {'device': name, 'identifier': ident, 'version': version, 'build': build, 'url': url,
           'ipsw_bytes': size, 'entry': path, 'entry_bytes': len(raw),
           'entry_sha256': hashlib.sha256(raw).hexdigest(),
           'entry_sha384': hashlib.sha384(raw).hexdigest(),
           'manifest_digest_hex': entry['Digest'].hex(),
           'sha384_matches': hashlib.sha384(raw).digest() == entry['Digest'],
           'payload_bytes': len(pay), 'payload_sha256': hashlib.sha256(pay).hexdigest(),
           'at_32': pay[32:36].decode('latin-1'), 'at_1024': pay[1024:1026].decode('latin-1')}
    if pay[32:36] == b'NXSB':
        bs, = struct.unpack('<I', pay[36:40]); bc, = struct.unpack('<Q', pay[40:48])
        fsc, = struct.unpack('<I', pay[180:184])
        out.update(filesystem='APFS', block_size=bs, block_count=bc, block_size_x_count=bs * bc,
                   fs_count=fsc)
    if pay[1024:1026] == b'HX':
        bs, = struct.unpack('>I', pay[1064:1068]); bc, = struct.unpack('>I', pay[1068:1072])
        version_hdr, = struct.unpack('>H', pay[1026:1028])
        attrs, = struct.unpack('>I', pay[1028:1032])
        out.update(filesystem='HFSX', block_size=bs, block_count=bc, block_size_x_count=bs * bc,
                   hfs_version=version_hdr, hfs_attributes=attrs)
    print(json.dumps(out, indent=1))
