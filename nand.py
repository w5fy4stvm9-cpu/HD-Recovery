"""Read the part number printed on an iPhone's NAND and say what capacity it is.

The rules live here, one table per vendor family, because a device code means a different
thing in each family: `5A4` is 256 GB in Kioxia's S5E family and nothing at all in S6E.
Where a family cannot be read from the code, the answer comes from a table row that carries
its own source. Where neither covers the code, the answer is that the capacity cannot be
established, with the reason: a capacity is never interpolated to fill a gap.
"""
import bisect
import json
import re
from pathlib import Path

DATA = Path(__file__).resolve().parent / 'data' / 'nand_lookup.json'

# Kioxia S5E + BiCS5 MCP: device code, 512 Gbit dies, from the datasheet's marking table.
S5E = {'5A2': 64, '5A3': 128, '5A4': 256, '5A5': 512, '5A8': 1024}
# Kioxia S6E + BiCS8 MCP: its own device codes. The same three characters mean nothing here.
S6E = {'8A6': 128, '8A7': 256, '8A8': 512, '8A9': 1024, '8B2': 2048}
KIC5 = {'KIC5223': 128, 'KIC5224': 256, 'KIC5226': 512, 'KIC5228': 1024}
KICM = {'KICM224': 64, 'KICM225': 128, 'KICM227': 256, 'KICM229': 512,
        'KICM223': 1024, 'KICM232': 160, 'KICM233': 320}
TSB = {'TSB3223': 256, 'TSB3234': 64, 'TSB3243': 64, 'TSB3245': 256, 'TSB4236': 512,
       'TSB4226': 64, 'TSB4227': 128, 'TSB4228': 192, 'TSB4229': 256, 'TSBL227': 64}
HN3 = {'G9': 64, 'T0': 128, 'GP': 192, 'T1': 256, 'GQ': 256, 'GS': 384,
       'T2': 512, 'GV': 576, 'GT': 640, 'T3': 1024}
# Legacy SK hynix H2J*/H23Q*: the 5th character. Sources disagree at 128 GB; a real code
# (H23Q1T8QK1MYS, marked 1T) settles it on 1, so 'G' is not in this table on purpose.
H2_5TH = {'C': 8, 'D': 16, 'E': 32, 'F': 64, '1': 128, '2': 256}
# Samsung: the 4th character carries the capacity. The community "7th letter" rule is not
# used: its own examples are explained by the 4th character, which the vendor datasheets use.
KL_CAP = {'C': 64, 'D': 128, 'E': 256, 'F': 512, 'G': 1024, 'I': 2048}
# Kioxia/Toshiba vendor part numbers: the 8th character continues 5=4 GB to 3=1024 GB.
THGB_EMC = {'5': 4, '6': 8, '7': 16, '8': 32, '9': 64, '0': 128, '1': 256, '2': 512, '3': 1024}
THGBY8 = dict(THGB_EMC)
THGJY9 = dict(THGB_EMC)
SUFFIX = {'016G': 16, '16G': 16, '032G': 32, '32G': 32, '064G': 64, '64G': 64, '128G': 128,
          '192G': 192, '256G': 256, '320G': 320, '384G': 384, '512G': 512, '576G': 576,
          '640G': 640, '1T00': 1024, '2T00': 2048}

FAMILY = {
    'kioxia_s5e_bics5_mcp': 'Kioxia S5E + BiCS5 MCP',
    'kioxia_s6e_bics8_mcp': 'Kioxia S6E + BiCS8 MCP',
    'kioxia_kic5xx': 'Kioxia KIC5xx',
    'kioxia_kicm2xx': 'Kioxia KICM2xx',
    'kioxia_tsb': 'Kioxia/Toshiba TSB',
    'kioxia_thgb_emmc': 'Kioxia THGB (eMMC, not an iPhone part)',
    'wd_s5e_mcp': 'SanDisk / WD S5E MCP',
    'wd_legacy_sdm': 'SanDisk / WD legacy SDM',
    'hynix_e3nand': 'SK hynix E3NAND',
    'hynix_legacy_h2j': 'SK hynix legacy H2J/H23Q',
    'samsung_klm_klu': 'Samsung KLM/KLU',
    'samsung_s5e_s6e_bdie': 'Samsung S5E/S6E B-die',
}

NO_RULE = 'Этот образец не описан ни одним правилом: ёмкость по нему установить нельзя.'
NOT_IN_TABLE = 'Код этого семейства есть в записи, но такой строки в таблице нет: ёмкость не установлена.'
FAMILY_DOC = 'Источник — семейный даташит {doc}: он покрывает семейство, а не только этот код.'
NOT_CONFIRMED = 'Код найден в записи, но его ёмкость не подтверждена публичным источником, поэтому ответа нет.'
# The record is data that ships beside the code. 1.21.0 was published without it, and every
# read answered with a traceback from a _MEI... path; the page now says this instead, with the
# path it looked in, because that is the one thing a technician can act on.
MISSING_DATA = ('Файл данных отсутствует в этой установке или не читается: {path}. '
                'Переустановите программу официальным установщиком.')


def _load():

    return json.loads(DATA.read_text(encoding='utf-8'))


def available():
    """Whether the record this page reads is installed beside the code."""
    try:
        return DATA.is_file() and DATA.stat().st_size > 0
    except OSError:
        return False


_INDEX = {}


def _index():
    """Every part number the record holds, in one sorted list, built once.

    The field asks on every keystroke. Reading 70 KB of JSON per keystroke would make the
    list lag on a bench laptop, so the parse happens once and the answer is a slice of a
    sorted list: a prefix search is a bisect and the run that follows it, never a full scan
    of the record per character typed.
    """
    key = str(DATA)
    cached = _INDEX.get(key)
    if cached is not None:
        return cached
    data = _load()
    rows = []
    for row in data.get('codes') or []:
        # A row answers under its own part number and under every spelling it accepts, so a
        # code copied from an older sheet still finds the part it names.
        for code in [row.get('code')] + list(row.get('aliases') or []):
            code = (code or '').replace(' ', '').upper()
            if code:
                rows.append({'code': code, 'capacity_gb': row.get('capacity_gb'),
                             'package': row.get('package') or '', 'vendor': row.get('vendor') or '',
                             'family_label': FAMILY.get(row.get('family'), row.get('family') or ''),
                             'vendor_pn': row.get('vendor_pn') or '', 'kind': 'code'})
    # A code the record carries but has not confirmed is listed too: the field should
    # recognise a part the record knows, and the list says the capacity is not established,
    # which is the same answer the read gives. The record also files notes in this list
    # ("'G' as the 5th character on legacy SK hynix"), so only a part number is taken.
    for row in data.get('unresolved') or []:
        code = (row.get('code') or '').replace(' ', '').upper()
        if re.fullmatch(r'[0-9A-Z]{4,24}', code):
            rows.append({'code': code, 'capacity_gb': None, 'package': '', 'vendor': '',
                         'family_label': '', 'vendor_pn': '', 'kind': 'unconfirmed'})
    for row in (data.get('apple_apn_map') or {}).get('rows') or []:
        code = (row.get('apn') or '').replace(' ', '').upper()
        if code:
            rows.append({'code': code, 'capacity_gb': row.get('gb'), 'package': '',
                         'vendor': row.get('vendor') or '', 'family_label': '',
                         'vendor_pn': row.get('vendor_pn') or '', 'kind': 'apn'})
    rows.sort(key=lambda row: (row['code'], row['kind']))
    built = (rows, [row['code'] for row in rows])
    _INDEX[key] = built
    return built


def suggest(raw, limit=8):
    """The part numbers that match what has been typed, best first, at most `limit`.

    A part number is read from its first characters on the chip, so a number that starts
    with what was typed comes before one that merely contains it. Each entry carries the
    capacity and the package, which is how two similar part numbers are told apart before
    either is read. Nothing is ranked by capacity and nothing is invented: an entry is here
    because the record holds it.
    """
    text = (raw or '').replace(' ', '').upper()
    if not text:
        return []
    try:
        rows, codes = _index()
    except (OSError, ValueError):
        return []
    try:
        limit = max(1, min(int(limit), 20))
    except (TypeError, ValueError):
        limit = 8
    out, seen = [], set()

    def take(row):
        key = (row['code'], row['capacity_gb'])
        if key in seen:
            return False
        seen.add(key)
        out.append(row)
        return len(out) >= limit

    start = bisect.bisect_left(codes, text)
    end = start
    while end < len(codes) and codes[end].startswith(text):
        end += 1
    # Inside the prefix: a part the record confirms comes before one it only lists, because
    # the first is an answer he can use and the second is a code to check by hand.
    for row in sorted(rows[start:end], key=lambda row: (row['kind'] == 'unconfirmed', row['code'])):
        if take(row):
            return out
    for row in rows:
        if text in row['code'] and take(row):
            return out
    return out


def _row(data, code):
    """The row this marking names: its own part number first, then a spelling it accepts."""
    wanted = code.replace(' ', '').upper()
    rows = data.get('codes', [])
    for row in rows:
        if (row.get('code') or '').replace(' ', '').upper() == wanted:
            return row
    # A part's own number always wins: an alias is a spelling of one row, never a claim on
    # another row's number.
    for row in rows:
        for alias in row.get('aliases') or []:
            if (alias or '').replace(' ', '').upper() == wanted:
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


def _capacity_models(data, capacity, *keys):
    """The models the record ties to this exact part and this exact capacity.

    Only the row for this part speaks for this part. The package generation says what fits
    physically, not what capacity a given model shipped with, so nothing is pooled across it.
    """
    wanted = {str(k).replace(' ', '').upper() for k in keys if k}
    out = []
    for row in data.get('codes', []):
        code = (row.get('code') or '').replace(' ', '').upper()
        pn = (row.get('vendor_pn') or '').replace(' ', '').upper()
        aliases = {(a or '').replace(' ', '').upper() for a in row.get('aliases') or []}
        if code not in wanted and pn not in wanted and not (aliases & wanted):
            continue
        if row.get('capacity_gb') != capacity:
            continue
        for item in (row.get('shipped_in') or []):
            if item.get('capacity_gb') == capacity and item.get('model') and item['model'] not in out:
                out.append(item['model'])
    return out


def _source_note(sources, code):
    """Say when a cited document is the family's, not this code's own."""
    for url in sources or []:
        name = url.rsplit('/', 1)[-1]
        doc = name.split('_')[0]
        if doc.startswith('335S0') and doc.replace('-A', '') != code:
            return {'key': FAMILY_DOC, 'doc': doc}
    return None


def _as_row(data, row):
    """A record row shaped like an answer, so the page can print it beside another answer."""
    out = {'input': row['code'], 'status': 'resolved' if row.get('capacity_gb') else 'unresolved',
           'capacity_gb': row['capacity_gb'],
           'capacity_source': 'record', 'vendor': row['vendor'], 'family': row['family'],
           'family_label': FAMILY.get(row['family'], row['family']),
           'device_code': row.get('device_code') or '', 'package': row.get('package') or '',
           'confidence': row.get('confidence') or '', 'row': row,
           'sources': list(row.get('sources') or []), 'reason': '', 'detail': '',
           'fits': _fits(data, row.get('package') or '') if row.get('package') else None}
    out['capacity_models'] = _capacity_models(data, row.get('capacity_gb'), row.get('code') or '')
    out['source_note'] = _source_note(out.get('sources'), (row.get('code') or '').replace(' ', '').upper())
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
    try:
        data = _load()
    except (OSError, ValueError):
        # Missing or unreadable is a fault in the installation, not an answer about the part:
        # say which file and where, and never dress it up as a capacity that was not found.
        out.update(status='unavailable', reason=MISSING_DATA, missing_path=str(DATA))
        return out

    def answer(capacity, source, vendor, family, device='', reason=''):
        out.update(status='resolved' if capacity else 'unknown', capacity_gb=capacity,
                   capacity_source=source, vendor=vendor, family=family,
                   family_label=FAMILY.get(family, family), device_code=device)
        if not capacity:
            out['reason'] = reason or NOT_IN_TABLE
        return out

    def finish():
        # What a source ties to this capacity, and whether the cited document is the family's.
        out['capacity_models'] = _capacity_models(data, out.get('capacity_gb'),
                                                out.get('vendor_pn') or '', code,
                                                (out.get('row') or {}).get('code') or '')
        out['source_note'] = _source_note(out.get('sources'), code)
        return out

    def attach_generation(dev):
        """The package and model range travel with the device code, not with the chip."""
        rows = [_as_row(data, row) for row in data.get('codes', [])
                if (row.get('device_code') or '') == dev]
        for row in rows:
            if row.get('package'):
                out['package'] = row['package']
                out['fits'] = row.get('fits')
                break
        out['package_confirmed'] = bool(out['package'])
        out['same'] = rows
        finish()
        return out

    # A row in the record is the strongest answer: it carries a source and a confidence.
    row = _row(data, code)
    if row and row.get('capacity_gb') is None:
        # A row that carries the part but no capacity is not an answer: the marking is known,
        # the capacity is not, and the note says why. It answers the way an unresolved code
        # does, so the page never prints a figure the record does not hold.
        out.update(status='unresolved', capacity_gb=None, capacity_source='',
                   vendor=row.get('vendor') or '', family=row.get('family') or '',
                   family_label=FAMILY.get(row.get('family'), row.get('family') or ''),
                   device_code=row.get('device_code') or '', package=row.get('package') or '',
                   confidence='unverified', reason=NOT_CONFIRMED, detail=row.get('notes') or '',
                   row=row, sources=list(row.get('sources') or []))
        return out
    if row:
        out.update(status='resolved', capacity_gb=row['capacity_gb'], capacity_source='record',
                   vendor=row['vendor'], family=row['family'],
                   family_label=FAMILY.get(row['family'], row['family']),
                   device_code=row.get('device_code') or '', package=row.get('package') or '',
                   confidence=row.get('confidence') or '', row=row,
                   sources=list(row.get('sources') or []), reason='')
        out['fits'] = _fits(data, out['package']) if out['package'] else None
        finish()
        return out

    bad = _unresolved(data, code)
    if bad:
        out.update(status='unresolved', capacity_gb=None, capacity_source='',
                   confidence='unverified', reason=NOT_CONFIRMED,
                   detail=bad.get('why') or '', sources=list(bad.get('sources') or []))
        out['would_be_gb'] = bad.get('would_be_gb')
        return out

    # Apple's own APN (335S0xxxxx) from a boardview: it names the vendor part number, and the
    # vendor part number is what the rules above already know how to read.
    if re.match(r'^335S0[0-9]{4}$', code):
        for apn in (data.get('apple_apn_map') or {}).get('rows', []):
            if apn.get('apn') == code:
                out.update(status='resolved', capacity_gb=apn.get('gb'),
                           capacity_source='apn', vendor=apn.get('vendor') or '',
                           confidence='apn', sources=list(apn.get('sources') or []),
                           reason='')
                out['vendor_pn'] = apn.get('vendor_pn') or ''
                out['apn_marking'] = apn.get('marking_device_code') or ''
                if out['apn_marking']:
                    attach_generation(out['apn_marking'])
                finish()
                return out
        out['reason'] = NOT_IN_TABLE
        return out

    # SanDisk / WD: the capacity is printed on the part, not derived.
    m = re.search(r'(?<![0-9A-Z])(016G|032G|064G|16G|32G|64G|128G|192G|256G|320G|384G|512G|576G|640G|1T00|2T00)(?![0-9A-Z])', code)
    if m and code.startswith('SD'):
        fam = 'wd_s5e_mcp' if re.match(r'SD[A-Z]{2}G', code) else 'wd_legacy_sdm'
        finish()
        return answer(SUFFIX[m.group(1)], 'printed', 'SanDisk/WD', fam)

    # Kioxia marking: K + 3-character device code + 6-character key number.
    m = re.match(r'^K([0-9][A-Z0-9]{2})([A-Z0-9]{6})', code)
    if m:
        dev = m.group(1)
        if dev in S5E or dev in S6E:
            fam = 'kioxia_s5e_bics5_mcp' if dev in S5E else 'kioxia_s6e_bics8_mcp'
            answer(S5E[dev] if dev in S5E else S6E[dev], 'device_code', 'Kioxia', fam, dev)
            return finish() if False else attach_generation(dev)
        out.update(vendor='Kioxia', device_code=dev, reason=NOT_IN_TABLE)
        return out

    # A bare device code, the way a bench technician reads the first four characters.
    m = re.match(r'^K([0-9][A-Z0-9]{2})$', code)
    if m:
        dev = m.group(1)
        if dev in S5E or dev in S6E:
            fam = 'kioxia_s5e_bics5_mcp' if dev in S5E else 'kioxia_s6e_bics8_mcp'
            answer(S5E[dev] if dev in S5E else S6E[dev], 'device_code_partial', 'Kioxia', fam, dev)
            return finish() if False else attach_generation(dev)
        out.update(vendor='Kioxia', device_code=dev, reason=NOT_IN_TABLE)
        return out

    m = re.match(r'^(KIC5[0-9]{3})', code)
    if m:
        finish()
        return answer(KIC5.get(m.group(1)), 'table', 'Kioxia', 'kioxia_kic5xx', m.group(1))

    m = re.match(r'^(KICM2[0-9]{2})', code)
    if m:
        finish()
        return answer(KICM.get(m.group(1)), 'table', 'Kioxia', 'kioxia_kicm2xx', m.group(1))

    m = re.match(r'^(TSB[A-Z0-9]{4})', code)
    if m:
        finish()
        return answer(TSB.get(m.group(1)), 'table', 'Kioxia/Toshiba', 'kioxia_tsb', m.group(1))

    m = re.match(r'^HN3([A-Z0-9]{2})', code)
    if m:
        finish()
        return answer(HN3.get(m.group(1)), 'device_code', 'SK hynix', 'hynix_e3nand', m.group(1))

    m = re.match(r'^H2[A-Z0-9]{2}([A-Z0-9])', code)
    if m:
        finish()
        return answer(H2_5TH.get(m.group(1)), 'device_code', 'SK hynix', 'hynix_legacy_h2j',
                      m.group(1))

    m = re.match(r'^KL[A-Z]([A-Z])', code)
    if m:
        fam = 'samsung_klm_klu' if code.startswith(('KLM', 'KLU')) else 'samsung_s5e_s6e_bdie'
        finish()
        return answer(KL_CAP.get(m.group(1)), 'device_code', 'Samsung', fam, m.group(1))

    if re.match(r'^(THGB|THGJ)', code) and len(code) > 7:
        key = code[7]
        if code.startswith('THGBY8'):
            fam, table = 'kioxia_s5e_bics5_mcp', THGBY8
        elif code.startswith('THGJY9'):
            fam, table = 'kioxia_s6e_bics8_mcp', THGJY9
        else:
            fam, table = 'kioxia_thgb_emmc', THGB_EMC
        finish()
        return answer(table.get(key), 'device_code', 'Kioxia', fam, key)

    return out
