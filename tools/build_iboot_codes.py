"""Build iboot_codes.json from the two workbooks in his Drive folder.

Read only: this script opens the workbooks, never writes to them. It keeps each source's
reading separate, because the whole point of the layer is that a repeated DEC is a
collision and not a diagnosis. Run it with the two files in the working directory.
"""
import json
import re
import sys
from pathlib import Path

import openpyxl

MASTER = 'iBoot_Panic_Master_Database_UPDATED.xlsx'
NUMERIC = 'iboot panic 15:16:17.xlsx'
OUT = Path(__file__).resolve().parent.parent / 'iboot_codes.json'


def rows(sheet):
    out = []
    for row in sheet.iter_rows(values_only=True):
        cells = [('' if cell is None else str(cell).strip()) for cell in row]
        if any(cells):
            out.append(cells)
    return out



def build_models(master, numeric):
    """Who names a chip, and what each sheet says about it.

    The sheets carry families, not ProductTypes, and they disagree on CPID from A14 up. Both
    readings are kept, with the sheet each came from, so the page can show the disagreement
    instead of picking a winner.
    """
    out = []

    def add(source, family, chip, cpid, t_number=''):
        family = (family or '').strip()
        chip = (chip or '').strip()
        cpid = (cpid or '').strip()
        if not chip or not re.fullmatch(r'\d{4}', cpid):
            return
        row = {'source': source, 'family': family, 'chip': chip, 'cpid': cpid, 't_number': t_number}
        # the filemap sheet lists the same rows twice, once with the T-number and once without
        for old in out:
            if (old['source'], old['family'], old['chip'], old['cpid']) == (source, family, chip, cpid):
                if t_number and not old['t_number']:
                    old['t_number'] = t_number
                return
        out.append(row)

    for cells in rows(master['Boot Stage • SoC • CPID']):
        if len(cells) < 3 or not re.fullmatch(r'\d{4}', cells[2] or ''):
            continue
        add('bootstage', cells[0], cells[1], cells[2])
    for cells in rows(numeric['iBoot_Source_File_Line_Map']):
        if len(cells) < 2:
            continue
        chip = re.search(r'\(([A-Z]\d+(?:\s*Pro)?)\)', cells[0] or '')
        cpid = re.match(r'(\d{4})', cells[1] or '')
        if not chip or not cpid:
            continue
        family = re.sub(r'\s*\([^)]*\)', '', cells[0]).strip()
        t_number = re.search(r'(T\d{4})', cells[1] or '')
        add('filemap', family, chip.group(1), cpid.group(1), t_number.group(1) if t_number else '')
    return out


def build(master_path, numeric_path):
    master = openpyxl.load_workbook(master_path, data_only=True)
    numeric = openpyxl.load_workbook(numeric_path, data_only=True)
    codes = {}

    def add(code, reading):
        code = str(code).strip()
        if not code.isdigit():
            return
        entry = codes.setdefault(code, {'code': code, 'readings': [], 'conflict': False})
        key = (reading['source'], reading['meaning'])
        if all((item['source'], item['meaning']) != key for item in entry['readings']):
            entry['readings'].append(reading)

    for cells in rows(numeric['iBoot_Numeric_Codes_And_Rules']):
        if not cells[0].isdigit() or len(cells) < 7:
            continue
        add(cells[1], {'source': 'numeric', 'meaning': cells[4], 'circuit': cells[5],
                       'action': cells[6], 'soc': cells[3], 'hex': cells[2], 'evidence': 'none'})

    for cells in rows(master['Master Database']):
        if len(cells) < 7 or not cells[0].isdigit():
            continue
        code, _context, model, board, soc, panic, subsystem = cells[0], cells[1], cells[2], cells[3], cells[4], cells[5], cells[6]
        note = cells[7] if len(cells) > 7 else ''
        if model and model != '—':
            add(code, {'source': 'case', 'meaning': panic, 'layer': subsystem, 'device': model,
                       'board': board, 'soc': soc, 'note': note, 'evidence': 'real log'})
        else:
            add(code, {'source': 'master', 'meaning': panic, 'layer': subsystem, 'note': note,
                       'evidence': 'unverified'})

    for cells in rows(master['Numeric Cross-Reference']):
        if len(cells) < 6 or not cells[0].isdigit():
            continue
        title = cells[3]
        # A continuation row repeats the DEC and says "Same DEC as existing ..." instead of
        # a registry title. The caution is already carried by the row above it.
        if title.lower().startswith('same dec'):
            continue
        add(cells[0], {'source': 'registry', 'meaning': title, 'layer': cells[2], 'hex': cells[1],
                       'relationship': cells[5], 'note': cells[6] if len(cells) > 6 else '',
                       'evidence': 'registry'})

    for cells in rows(master['Code Conflict Matrix']):
        if not cells or not cells[0].isdigit():
            continue
        entry = codes.setdefault(cells[0], {'code': cells[0], 'readings': [], 'conflict': False})
        entry['conflict'] = True
        entry['conflict_rule'] = cells[8] if len(cells) > 8 else ''

    # The codes Main named as conflicting between the two workbooks and inside the master.
    for code in ('79', '190', '224', '258', '536', '2321', '206', '109', '226'):
        codes.setdefault(code, {'code': code, 'readings': [], 'conflict': False})['conflict'] = True

    strings = []
    for cells in rows(numeric['iBoot_UART_Panic_Strings']):
        if not cells[0].isdigit() or len(cells) < 7:
            continue
        strings.append({'stage': cells[1], 'text': cells[2], 'models': cells[3],
                        'circuit': cells[4], 'cause': cells[5], 'action': cells[6],
                        'note': cells[7] if len(cells) > 7 else ''})

    filemap = []
    for cells in rows(numeric['iBoot_Source_File_Line_Map']):
        # Continuation rows in that sheet carry a note but no file; they are not rows.
        if len(cells) < 4 or not cells[2]:
            continue
        filemap.append({'soc': cells[0], 'stage': cells[1], 'file': cells[2], 'note': cells[3]})

    return {'codes': codes, 'models': build_models(master, numeric), 'strings': strings, 'filemap': filemap,
            'sources': {'master': MASTER, 'numeric': NUMERIC},
            'rule': 'A repeated DEC is a collision point, not a diagnosis. Show every reading with its source.'}


if __name__ == '__main__':
    data = build(sys.argv[1] if len(sys.argv) > 1 else MASTER,
                 sys.argv[2] if len(sys.argv) > 2 else NUMERIC)
    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding='utf-8')
    print('codes:', len(data['codes']), '| conflicts:', sum(1 for c in data['codes'].values() if c['conflict']),
          '| strings:', len(data['strings']), '| filemap:', len(data['filemap']), '| models:', len(data.get('models') or []))
    for code in ('190', '224', '79', '258', '512'):
        print(' ', code, [(r['source'], r['meaning'][:40]) for r in data['codes'][code]['readings']])
