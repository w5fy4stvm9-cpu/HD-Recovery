"""Which SysCfg fields Apple's own device tree carries, per board, read out of the IPSW.

Apple ships the device tree as `Firmware/all_flash/DeviceTree.<board>.im4p` in every IPSW,
and it is the same object iBoot loads. It is not FDT and not DTS: there is no 0xd00dfeed
anywhere in it, so `dtc` cannot decompile it and Apple publishes no .dts source. The zip
member is a DER SEQUENCE holding the strings IM4P and dtre, an EmbeddedDeviceTrees-<version>
name, an OCTET STRING with the payload, and a small trailing manifest. From iOS 13 the
payload is LZFSE (bvx2); an iOS 12 payload is stored as it is.

Inside, Apple writes every property as a 32-bit little-endian length word with the top bit
set, followed by exactly that many bytes: the property's path, NUL-terminated. That is what
makes the SysCfg fields listable exactly, and it is why this tool reads keys and not values:

    syscfg/AICl            syscfg/MLB#/0x20,zeroes/0x20      syscfg/CFG#/0x40,zeroes/0x40

A path that appears inside a value, such as macaddr/wifiaddr,syscfg/WMac/6, is a compound
expression and not a key, so it is not in the list.

Only the zip tail and the one member are fetched, by HTTP range requests, the same way the
BuildManifest in device_ids.json is read. Nothing is downloaded whole.

Usage:
    python tools/syscfg_fields.py syscfg/plan.json --out syscfg

The plan is a list of reads; each one becomes one JSON file per board, carrying the model,
the iOS version, the build and the IPSW it was read from. LZFSE payloads need Apple's
open-source decoder on PATH (`lzfse -decode`, github.com/lzfse/lzfse); it is a build tool
for this script and is not part of the program.
"""
import argparse
import datetime
import io
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import urllib.request
import zipfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import devicetable  # noqa: E402  (Apple's own table, for the model each board belongs to)

MEMBER = 'Firmware/all_flash/'


class HttpFile(io.RawIOBase):
    """A seekable read-only file over HTTP range requests, buffered so zipfile is cheap."""

    def __init__(self, url, chunk=1 << 18):
        self.url = url
        self.chunk = chunk
        self.pos = 0
        self.buf = b''
        self.buf_start = 0
        request = urllib.request.Request(url, method='HEAD')
        with urllib.request.urlopen(request, timeout=30) as answer:
            self.size = int(answer.headers['Content-Length'])
        self.requests = 0

    def seekable(self):
        return True

    def readable(self):
        return True

    def tell(self):
        return self.pos

    def seek(self, offset, whence=0):
        if whence == 0:
            self.pos = offset
        elif whence == 1:
            self.pos += offset
        elif whence == 2:
            self.pos = self.size + offset
        return self.pos

    def _fetch(self, start, count):
        end = min(start + count, self.size) - 1
        request = urllib.request.Request(self.url, headers={'Range': f'bytes={start}-{end}'})
        with urllib.request.urlopen(request, timeout=90) as answer:
            self.requests += 1
            return answer.read()

    def read(self, count=-1):
        if count is None or count < 0:
            count = self.size - self.pos
        if count <= 0:
            return b''
        start, length = self.pos, min(count, self.size - self.pos)
        if not (self.buf_start <= start and start + length <= self.buf_start + len(self.buf)):
            self.buf = self._fetch(start, max(length, self.chunk))
            self.buf_start = start
        offset = start - self.buf_start
        out = self.buf[offset:offset + length]
        self.pos += len(out)
        return out


def der_items(blob):
    """The items of the outer DER SEQUENCE Apple wraps the im4p in, as (tag, value) pairs."""
    if blob[:1] != b'\x30':
        raise ValueError('not a DER SEQUENCE')
    pos = 1
    length = blob[pos]
    pos += 1
    if length & 0x80:
        count = length & 0x7f
        length = int.from_bytes(blob[pos:pos + count], 'big')
        pos += count
    end = pos + length
    items = []
    while pos < end:
        tag = blob[pos]
        pos += 1
        size = blob[pos]
        pos += 1
        if size & 0x80:
            count = size & 0x7f
            size = int.from_bytes(blob[pos:pos + count], 'big')
            pos += count
        items.append((tag, blob[pos:pos + size]))
        pos += size
    return items


def unwrap(blob):
    """(payload bytes, the im4p strings, how the payload was stored)."""
    strings = [value.decode('latin1') for tag, value in der_items(blob) if tag == 0x16]
    payload = next((value for tag, value in der_items(blob) if tag == 0x04), b'')
    if not payload:
        raise ValueError('no OCTET STRING payload')
    if payload[:4] == b'bvx2':
        return _lzfse(payload), strings, 'lzfse'
    return payload, strings, 'stored'


def _lzfse(payload):
    tool = shutil.which('lzfse')
    if not tool:
        raise SystemExit('This payload is LZFSE. Put Apple\'s lzfse decoder on PATH '
                         '(github.com/lzfse/lzfse: make, then build/bin/lzfse).')
    with tempfile.TemporaryDirectory() as folder:
        source = os.path.join(folder, 'in.bin')
        target = os.path.join(folder, 'out.bin')
        with open(source, 'wb') as handle:
            handle.write(payload)
        done = subprocess.run([tool, '-decode', '-i', source, '-o', target],
                              capture_output=True)
        if done.returncode != 0:
            raise ValueError('lzfse failed: ' + done.stderr.decode()[:200])
        with open(target, 'rb') as handle:
            return handle.read()


def keys(data):
    """Every property Apple writes as a key: a length word with the top bit set, then that
    many bytes ending in NUL. A word is accepted only when the length it states is exactly
    the printable NUL-terminated string that follows it, so a value cannot pass for a key."""
    found = []
    for pos in range(0, max(0, len(data) - 5)):
        word = struct.unpack_from('<I', data, pos)[0]
        if not word & 0x80000000:
            continue
        length = word & 0x7fffffff
        if not 1 <= length <= 300 or pos + 4 + length > len(data):
            continue
        raw = data[pos + 4:pos + 4 + length]
        if not raw.endswith(b'\x00'):
            continue
        if not all(32 <= byte < 127 or byte == 0 for byte in raw):
            continue
        found.append(raw[:-1].decode('ascii'))
    return found


def read_board(url, wanted=None):
    """Every DeviceTree member of one IPSW, as (board, payload, strings, storage, zip size)."""
    handle = HttpFile(url)
    archive = zipfile.ZipFile(handle)
    out = []
    for name in archive.namelist():
        if not (name.startswith(MEMBER) and 'DeviceTree.' in name and name.endswith('.im4p')):
            continue
        board = os.path.basename(name).split('.')[1]
        if wanted and board not in wanted:
            continue
        blob = archive.read(name)
        payload, strings, storage = unwrap(blob)
        out.append({'board': board, 'member': name, 'payload': payload, 'strings': strings,
                    'storage': storage, 'member_bytes': len(blob), 'requests': handle.requests})
    if not out:
        raise SystemExit(f'no DeviceTree member in {url}')
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('plan', help='JSON list of reads: model, ios, build, ipsw')
    parser.add_argument('--out', default='syscfg', help='folder for the JSON files')
    parser.add_argument('--boards', nargs='*', help='only these boards')
    args = parser.parse_args()

    plan = json.load(open(args.plan, encoding='utf-8'))
    os.makedirs(args.out, exist_ok=True)
    index = []
    for read in plan:
        for board in read_board(read['ipsw'], args.boards):
            all_keys = keys(board['payload'])
            syscfg = sorted({name for name in all_keys if name.lower().startswith('syscfg/')})
            row = {
                'board': board['board'],
                # the model whose IPSW this was read from. One IPSW can carry several boards,
                # so this is not the same thing as the models the board belongs to.
                'ipsw_model': read['model'],
                # the models Apple's own table puts with this board, from device_ids.json
                'models': [entry['product_type'] for entry in devicetable.by_board(board['board'])],
                'models_source': 'device_ids.json (Info.DeviceClass, read from Apple BuildManifest)',
                'ios': read['ios'],
                'build': read['build'],
                'ipsw': read['ipsw'],
                'member': board['member'],
                'member_bytes': board['member_bytes'],
                'device_tree_version': next((text for text in board['strings']
                                             if text.startswith('EmbeddedDeviceTrees-')), ''),
                'payload_storage': board['storage'],
                'expanded_bytes': len(board['payload']),
                'property_keys': len(all_keys),
                'syscfg_fields': len(syscfg),
                'syscfg': syscfg,
                'read_at': datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds'),
            }
            name = f"{board['board']}_{read['ios']}.json"
            with open(os.path.join(args.out, name), 'w', encoding='utf-8') as handle:
                json.dump(row, handle, indent=1, ensure_ascii=False)
                handle.write('\n')
            index.append({key: row[key] for key in ('board', 'ipsw_model', 'models', 'ios', 'build',
                                                    'property_keys', 'syscfg_fields', 'member')})
            print(f"{board['board']:8s} {read['model']:10s} {read['ios']:8s} {read['build']:8s} "
                  f"keys {len(all_keys):5d}  syscfg {len(syscfg):3d}  {board['storage']}")
    with open(os.path.join(args.out, 'index.json'), 'w', encoding='utf-8') as handle:
        json.dump({'note': 'Which SysCfg fields Apple\'s device tree carries, per board. '
                           'Regenerate with tools/syscfg_fields.py.',
                   'reads': index}, handle, indent=1, ensure_ascii=False)
        handle.write('\n')
    print(f'{len(index)} boards written to {args.out}')


if __name__ == '__main__':
    main()
