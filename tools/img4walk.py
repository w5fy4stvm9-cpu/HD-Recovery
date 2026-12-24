"""Walk the ASN.1 of an IMG4 file and pull out its IM4P payload."""
import sys

def length(b, i):
    first = b[i]; i += 1
    if first < 0x80:
        return first, i
    n = first & 0x7F
    return int.from_bytes(b[i:i + n], 'big'), i + n

def walk(b, start, end, depth=0, out=None):
    i = start
    while i < end:
        tag = b[i]
        ln, j = length(b, i + 1)
        body_end = min(j + ln, end)
        text = ''
        if tag in (0x16, 0x0C, 0x13):
            text = b[j:body_end].decode('ascii', 'replace')
        print('  ' * depth + f'tag 0x{tag:02x} len {ln}' + (f' {text!r}' if text else ''))
        if tag in (0x30, 0x31):
            walk(b, j, body_end, depth + 1, out)
        elif tag == 0x04 and out is not None and ln > 1024:
            out.append((j, body_end, ln))
        i = body_end

if __name__ == '__main__':
    b = open(sys.argv[1], 'rb').read()
    big = []
    walk(b, 0, len(b), 0, big)
    print('octet strings over 1 KB:', [(o, l) for o, e, l in big])
    for o, e, l in big:
        payload = b[o:e]
        print(f'  payload at {o} length {l}: first 16 {payload[:16].hex()}')
        print('   koly at end:', payload[-512:-508] == b'koly', ' NXSB at 32:', payload[32:36] == b'NXSB',
              ' H+ at 1024:', payload[1024:1026] == b'H+')
        open(sys.argv[1] + '.payload', 'wb').write(payload)
