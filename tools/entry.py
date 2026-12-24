"""Read one entry out of a remote zip by range, and the central directory entry for it."""
import struct, subprocess, zlib, json

def curl_range(url, start, end):
    out = subprocess.run(['curl', '-sL', '--max-time', '120', '-r', f'{start}-{end}', url],
                         capture_output=True)
    if out.returncode != 0:
        raise RuntimeError(f'curl {out.returncode}: {out.stderr[:200]}')
    return out.stdout

def directory(url, size, cd_off, cd_size):
    blob = curl_range(url, cd_off, cd_off + cd_size - 1)
    rows, i = {}, 0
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
        rows[name] = {'name': name, 'method': method, 'csize': csize, 'usize': usize, 'offset': off}
        i += 46 + nlen + elen + clen
    return rows

def read_entry(url, row):
    head = curl_range(url, row['offset'], row['offset'] + 29)
    nlen, elen = struct.unpack('<HH', head[26:30])
    data_start = row['offset'] + 30 + nlen + elen
    body = curl_range(url, data_start, data_start + row['csize'] - 1)
    if row['method'] == 0:
        return body
    if row['method'] == 8:
        return zlib.decompress(body, -15)
    raise RuntimeError(f"method {row['method']} for {row['name']}")
