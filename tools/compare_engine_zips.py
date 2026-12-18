"""Compare two builds of the engine archive, and name what differs.

Used by the nightly reproducibility job. Two builds of one commit must be the
same bytes; when they are not, "they differ" is useless and this says which
entries differ and how: the name list, the order, the CRC, the size, the zip
timestamp, and the PE TimeDateStamp inside any .exe or .dll.

    python tools/compare_engine_zips.py first.zip second.zip

Exit code 0 when the files are identical, 1 when they differ (with the report),
2 when it cannot read one of them.
"""

import hashlib
import struct
import sys
import zipfile


def digest(path):
    h = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def pe_timestamp(data):
    """The PE header's TimeDateStamp, or None when this is not a PE file."""
    try:
        if data[:2] != b"MZ":
            return None
        offset = struct.unpack_from("<I", data, 0x3C)[0]
        if data[offset:offset + 4] != b"PE\0\0":
            return None
        return struct.unpack_from("<I", data, offset + 8)[0]
    except (struct.error, IndexError):
        return None


def report(first, second):
    lines = []
    try:
        za, zb = zipfile.ZipFile(first), zipfile.ZipFile(second)
    except (OSError, zipfile.BadZipFile) as exc:
        print("cannot read both archives: %s" % exc)
        return 2

    names_a = [i.filename for i in za.infolist()]
    names_b = [i.filename for i in zb.infolist()]
    if names_a != names_b:
        only_a = [n for n in names_a if n not in set(names_b)]
        only_b = [n for n in names_b if n not in set(names_a)]
        if only_a or only_b:
            lines.append("entries only in the first build: %s" % (only_a or "none"))
            lines.append("entries only in the second build: %s" % (only_b or "none"))
        else:
            lines.append("the same entries are in a different order")
            for index, (x, y) in enumerate(zip(names_a, names_b)):
                if x != y:
                    lines.append("  first difference at position %d: %s vs %s" % (index, x, y))
                    break

    info_a = {i.filename: i for i in za.infolist()}
    info_b = {i.filename: i for i in zb.infolist()}
    for name in sorted(set(info_a) & set(info_b)):
        a, b = info_a[name], info_b[name]
        why = []
        if a.CRC != b.CRC:
            why.append("CRC")
        if a.file_size != b.file_size:
            why.append("size %d vs %d" % (a.file_size, b.file_size))
        if a.date_time != b.date_time:
            why.append("zip time %s vs %s" % (a.date_time, b.date_time))
        if a.compress_size != b.compress_size:
            why.append("compressed size %d vs %d" % (a.compress_size, b.compress_size))
        if not why:
            continue
        line = "%s: %s" % (name, ", ".join(why))
        ts_a = pe_timestamp(za.read(name))
        ts_b = pe_timestamp(zb.read(name))
        if ts_a is not None and ts_b is not None and ts_a != ts_b:
            line += " (PE TimeDateStamp %d vs %d)" % (ts_a, ts_b)
        lines.append(line)

    if not lines:
        lines.append("every entry matches but the files are not byte-identical, "
                     "so the difference is in the archive itself (order, comment or headers)")
    print("\n".join(lines))
    return 1


def main(argv):
    if len(argv) != 2:
        print(__doc__.strip())
        return 2
    first, second = argv
    print("first  %s %s" % (digest(first), first))
    print("second %s %s" % (digest(second), second))
    with open(first, "rb") as a, open(second, "rb") as b:
        if a.read() == b.read():
            print("IDENTICAL: the two builds produced the same bytes")
            return 0
    print("DIFFERENT: naming what differs")
    return report(first, second)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
