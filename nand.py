"""Read the part number printed on an iPhone's NAND and say what capacity it is.

The rules live here, one table per vendor family, because a device code means a different
thing in each family: `5A4` is 256 GB in Kioxia's S5E family and nothing at all in S6E.
Where a family cannot be read from the code, the answer comes from a table row that carries
its own source. Where neither covers the code, the answer is that the capacity cannot be
established, with the reason: a capacity is never interpolated to fill a gap.
"""
import json
import re
from pathlib import Path

DATA = Path(__file__).resolve().parent / 'data' / 'nand_lookup.json'

# Kioxia S5E + BiCS5 MCP: device code, 512 Gbit dies, from the datasheet's marking table.
S5E = {'5A2': 64, '5A3': 128, '5A4': 256, '5A5': 512, '5A8': 1024}
# Kioxia S6E + BiCS8 MCP: its own device codes. The same three characters mean nothing here.
S6E = {'8A6': 128, '8A7': 256, '8A8': 512, '8A9': 1024, '8B2': 2024}
KICM = {'KICM224': 64, 'KICM225': 128, 'KICM227': 256, 'KICM229': 512, 'KICM223': 1024,
        'KICM232': 160, 'KICM233': 320}
TSB = {'TSB3234': 64, 'TSB3243': 64, 'TSB4226': 64, 'TSB4227': 128, 'TSB4229': 256}
HN3 = {'G9': 64, 'T0': 128, 'GP': 192, 'T1': 256, 'GQ': 320, 'GS': 384,
       'T2': 512, 'GV': 576, 'GT': 640, 'T3': 1024}
KLB = {'C': 64, 'D': 128, 'E': 256, 'F': 512, 'G': 1024, 'I': 2048}
THGB_EMC = {'G5': 4, 'G6': 8, 'G7': 16, 'G8': 32, 'G9': 64, 'T0': 128, 'T1': 256}
THGBY8 = {'G9': 64, 'T0': 128, 'T1': 256, 'T2': 512, 'T3': 1024}
THGJY9 = {'T0': 128, 'T1': 256, 'T2': 512, 'T3': 1024, 'T4': 2048}
SUFFIX = {'064G': 64, '64G': 64, '128G': 128, '192G': 192, '256G': 256, '320G': 320,
          '384G': 384, '512G': 512, '576G': 576, '640G': 640, '1T00': 1024, '2T00': 2048}

FAMILY = {
    'kioxia_s5e_bics5_mcp': 'Kioxia S5E + BiCS5 MCP',
    'kioxia_s6e_bics8_mcp': 'Kioxia S6E + BiCS8 MCP',
    'kioxia_kicm2xx': 'Kioxia KICM2xx',
    'kioxia_tsb': 'Kioxia/Toshiba TSB',
    'kioxia_thgb_emmc': 'Kioxia THGB (eMMC, not an iPhone part)',
    'wd_s5e_mcp': 'SanDisk / WD S5E MCP',
    'hynix_e3nand': 'SK hynix E3NAND',
    'samsung_s5e_s6e_bdie': 'Samsung S5E/S6E B-die',
}

NO_RULE = 'Этот образец не описан ни одним правилом: ёмкость по нему установить нельзя.'
NOT_IN_TABLE = 'Код этого семейства есть в записи, но такой строки в таблице нет: ёмкость не установлена.'
NOT_CONFIRMED = 'Код найден в записи, но его ёмкость не подтверждена публичным источником, поэтому ответа нет.'


def _load():
    return json.loads(DATA.read_text(encoding='utf-8'))


def _row(data, code):
    for row in data.get('codes', []):
        if (row.get('code') or '').replace(' ', '').upper() == code.replace(' ', '').upper():
            return row
    return None


def _unresolved(data, code):
    for row in data.get('unresolved', []):
        if (row.get('code') or '').replace(' ', '').upper() == code.replace(' ', '').upper():
            return row
    return None


def _fits(data, package):
    """What a package generation fits, stated as generation plus capacity, not as a promise."""
    for gen in (data.get('package_generations') or {}).get('generations', []):
        # The record names a generation 'BGA315 (315-LGA)'; the chip rows carry 'BGA315'.
        if (gen.get('package') or '').split(' ')[0] == (package or '').split(' ')[0]:
            return {'package': package, 'models': list(gen.get('models') or []),
                    'confidence': gen.get('confidence') or '', 'source': gen.get('source') or ''}
    return {'package': package, 'models': [], 'confidence': '', 'source': ''}


def _as_row(data, row):
    """A record row shaped like an answer, so the page can print it beside another answer."""
    out = {'input': row['code'], 'status': 'resolved', 'capacity_gb': row['capacity_gb'],
           'capacity_source': 'record', 'vendor': row['vendor'], 'family': row['family'],
           'family_label': FAMILY.get(row['family'], row['family']),
           'device_code': row.get('device_code') or '', 'package': row.get('package') or '',
           'confidence': row.get('confidence') or '', 'row': row,
           'sources': list(row.get('sources') or []), 'reason': '', 'detail': '',
           'fits': _fits(data, row.get('package') or '') if row.get('package') else None}
    return out


def lookup(raw):
    """Answer for one part number. Never a capacity the rules or a table row do not give."""
    text = (raw or '').strip()
    code = text.upper().replace(' ', '')
    out = {'input': text, 'status': 'unknown', 'capacity_gb': None, 'capacity_source': '',
           'vendor': '', 'family': '', 'family_label': '', 'device_code': '',
           'package': '', 'confidence': '', 'reason': NO_RULE, 'detail': '',
           'row': None, 'sources': [], 'fits': None}
    if not code:
        out['reason'] = NO_RULE
        return out
    data = _load()

    def answer(capacity, source, vendor, family, device='', reason=''):
        out.update(status='resolved' if capacity else 'unknown', capacity_gb=capacity,
                   capacity_source=source, vendor=vendor, family=family,
                   family_label=FAMILY.get(family, family), device_code=device)
        if not capacity:
            out['reason'] = reason or NOT_IN_TABLE
        return out

    # A row in the record is the strongest answer: it carries a source and a confidence.
    row = _row(data, code)
    if row:
        out.update(status='resolved', capacity_gb=row['capacity_gb'], capacity_source='record',
                   vendor=row['vendor'], family=row['family'],
                   family_label=FAMILY.get(row['family'], row['family']),
                   device_code=row.get('device_code') or '', package=row.get('package') or '',
                   confidence=row.get('confidence') or '', row=row,
                   sources=list(row.get('sources') or []), reason='')
        out['fits'] = _fits(data, out['package']) if out['package'] else None
        return out

    bad = _unresolved(data, code)
    if bad:
        out.update(status='unresolved', capacity_gb=None, capacity_source='',
                   confidence='unverified', reason=NOT_CONFIRMED,
                   detail=bad.get('why') or '', sources=list(bad.get('sources') or []))
        # What it would be is stated as unverified, never as the answer.
        out['would_be_gb'] = bad.get('would_be_gb')
        return out

    # SanDisk / WD: the capacity is printed on the part, not derived.
    m = re.match(r'^SD[A-Z]{2,}G[A-Z]{0,2}LK[0-9A-Z]*?[-\s]?([0-9]{2,3}G|1T00|2T00)\b', code)
    if m and m.group(1) in SUFFIX:
        return answer(SUFFIX[m.group(1)], 'printed', 'SanDisk/WD', 'wd_s5e_mcp')

    # Kioxia: K + 3-character device code + 6-character key number.
    m = re.match(r'^K([0-9][A-Z0-9]{2})([A-Z0-9]{6})', code)
    if m:
        dev = m.group(1)
        if dev in S5E or dev in S6E:
            fam = 'kioxia_s5e_bics5_mcp' if dev in S5E else 'kioxia_s6e_bics8_mcp'
            answer(S5E[dev] if dev in S5E else S6E[dev], 'device_code', 'Kioxia', fam, dev)
            # A marking that carries this device code sits in the package the record gives that
            # code. When the record holds no such row, the page says the package is not
            # confirmed instead of leaving the line empty beside a code that does show it.
            rows = [_as_row(data, row) for row in data.get('codes', [])
                    if (row.get('device_code') or '') == dev]
            for row in rows:
                if row.get('package'):
                    out['package'] = row['package']
                    out['fits'] = row.get('fits')
                    break
            out['package_confirmed'] = bool(out['package'])
            return out
        out.update(vendor='Kioxia', device_code=dev, reason=NOT_IN_TABLE)
        return out

    # Kioxia partial: the bare device code, the way a bench technician reads the first four.
    m = re.match(r'^K([0-9][A-Z0-9]{2})$', code)
    if m:
        dev = m.group(1)
        fam = 'kioxia_s5e_bics5_mcp' if dev in S5E else ('kioxia_s6e_bics8_mcp' if dev in S6E else '')
        if fam:
            answer(S5E[dev] if dev in S5E else S6E[dev], 'device_code_partial', 'Kioxia', fam, dev)
            # The record may hold full markings that carry this same device code. They are
            # offered under the answer, each with its own capacity and its own source, because
            # the package and the model range belong to the generation, not to the chip.
            out['same'] = [_as_row(data, row) for row in data.get('codes', [])
                           if (row.get('device_code') or '') == dev]
            # The package and the model range come with the device code, so the answer row
            # carries them too instead of leaving the bench to read them off the list below.
            for row in out['same']:
                if row.get('package'):
                    out['package'] = row['package']
                    out['fits'] = row.get('fits')
                    break
            return out
        out.update(vendor='Kioxia', device_code=dev, reason=NOT_IN_TABLE)
        return out

    m = re.match(r'^(KICM2[0-9]{2})', code)
    if m:
        return answer(KICM.get(m.group(1)), 'table', 'Kioxia', 'kioxia_kicm2xx', m.group(1))

    m = re.match(r'^(TSB[0-9]{4})', code)
    if m:
        return answer(TSB.get(m.group(1)), 'table', 'Kioxia/Toshiba', 'kioxia_tsb', m.group(1))

    m = re.match(r'^HN3([A-Z0-9]{2})', code)
    if m:
        return answer(HN3.get(m.group(1)), 'device_code', 'SK hynix', 'hynix_e3nand', m.group(1))

    m = re.match(r'^KLB([A-Z])([0-9A-Z])', code)
    if m:
        return answer(KLB.get(m.group(1)), 'device_code', 'Samsung', 'samsung_s5e_s6e_bdie',
                      m.group(1))

    m = re.match(r'^(THGB|THGJ)[A-Z0-9]{2}([A-Z0-9]{2})', code)
    if m:
        key = code[6:8]
        if code.startswith('THGBY8'):
            fam, table = 'kioxia_s5e_bics5_mcp', THGBY8
        elif code.startswith('THGJY9'):
            fam, table = 'kioxia_s6e_bics8_mcp', THGJY9
        else:
            fam, table = 'kioxia_thgb_emmc', THGB_EMC
        return answer(table.get(key), 'device_code', 'Kioxia', fam, key)

    return out
