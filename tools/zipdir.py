"""List the entries of a remote zip by reading only its central directory."""
import struct, subprocess, sys, json

def ranged(url, start, end):
    out = subprocess.run(['curl', '-sL', '--max-time', '90', '-r', f'{start}-{end}', url],
                         capture_output=True)
    if out.returncode != 0:
        raise SystemExit(f'curl failed {out.returncode}: {out.stderr[:200]}')
    return out.stdout

def head_size(url):
    out = subprocess.run(['curl', '-sIL', '--max-time', '60', url], capture_output=True, text=True)
    size = None
    for line in out.stdout.splitlines():
        if line.lower().startswith('content-length:'):
            size = int(line.split(':')[1].strip())
    return size

def central(url, size):
    tail = ranged(url, max(0, size - 200000), size - 1)
    i = tail.rfind(b'PK\x05\x06')
    if i < 0:
        raise SystemExit('no end of central directory')
    count, cd_size, cd_off = struct.unpack('<HII', tail[i + 10:i + 20])
    locator = tail.rfind(b'PK\x06\x07')
    if locator >= 0 and (count == 0xFFFF or cd_size == 0xFFFFFFFF or cd_off == 0xFFFFFFFF):
        z64, = struct.unpack('<Q', tail[locator + 8:locator + 16])
        rec = ranged(url, z64, z64 + 55)
        cd_size, cd_off = struct.unpack('<QQ', rec[40:56])
    return cd_off, cd_size

def entries(blob):
    out, i = [], 0
    while i + 46 <= len(blob) and blob[i:i + 4] == b'PK\x01\x02':
        method, = struct.unpack('<H', blob[i + 10:i + 12])
        csize, usize = struct.unpack('<II', blob[i + 20:i + 28])
        nlen, elen, clen = struct.unpack('<HHH', blob[i + 28:i + 34])
        off, = struct.unpack('<I', blob[i + 42:i + 46])
        name = blob[i + 46:i + 46 + nlen].decode('utf-8', 'replace')
        extra = blob[i + 46 + nlen:i + 46 + nlen + elen]
        q = 0
        while q + 4 <= len(extra):
            tag, ln = struct.unpack('<HH', extra[q:q + 4])
            body = extra[q + 4:q + 4 + ln]
            if tag == 1:
                k = 0
                if usize == 0xFFFFFFFF:
                    usize, = struct.unpack('<Q', body[k:k + 8]); k += 8
                if csize == 0xFFFFFFFF:
                    csize, = struct.unpack('<Q', body[k:k + 8]); k += 8
                if off == 0xFFFFFFFF:
                    off, = struct.unpack('<Q', body[k:k + 8]); k += 8
            q += 4 + ln
        out.append({'name': name, 'method': method, 'csize': csize, 'usize': usize, 'offset': off})
        i += 46 + nlen + elen + clen
    return out

if __name__ == '__main__':
    url = sys.argv[1]
    size = head_size(url) or int(sys.argv[2])
    cd_off, cd_size = central(url, size)
    blob = ranged(url, cd_off, cd_off + cd_size - 1)
    rows = entries(blob)
    hits = [r for r in rows if 'ramdisk' in r['name'].lower()]
    json.dump({'url': url, 'ipsw_size': size, 'entries': len(rows), 'cd_offset': cd_off,
               'cd_size': cd_size, 'ramdisks': hits}, open(sys.argv[3], 'w'), indent=1)
    print('entries', len(rows), 'ramdisks', len(hits))
    for r in hits:
        print(r['name'], 'method', r['method'], 'size', r['usize'], 'offset', r['offset'])
