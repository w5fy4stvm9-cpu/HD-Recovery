"""Turn the generated NAND Query data into the table the NAND page ships.

The page he uses outside the program is generated from his live Google Sheet by
`build-data.py`, which writes a `window.NAND_DATA = {...}` file with schema
`nand-query/1`. That file is the source of truth: this script never invents a row, a
cell or a word of prose. It reads the assignment, keeps the fields the table and its
search actually use, and writes `data/nand_matrix.json`, which `nandmatrix.py` loads.

Run it when the sheet changes:

    python tools/build_nand_matrix.py NAND_Query_Data.js

Nothing here is hand-edited. A field this script drops is a field the table does not
show; adding one back is a line below, not a hand edit of the JSON.
"""
import json
import re
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
TARGET = BASE / 'data' / 'nand_matrix.json'

# The row fields the table shows, searches and explains a cell with. `sources` and
# `type_corroborated_by` are the generator's own audit trail for a value; the page
# does not print them, so they stay out of the shipped file.
FIELDS = (
    'model', 'brand', 'capacity', 'type', 'module', 'package', 'status',
    'alt', 'platforms', 'requirement', 'variants', 'notes', 'type_note',
    'non_phone', 'gen', 'row',
)

# The generation fields a column header prints.
GENERATION_FIELDS = ('id', 'label', 'devices', 'soc', 'platform', 'requirement')

META_FIELDS = ('title', 'brand', 'source_file', 'generated', 'row_count',
               'rows_with_matrix_data', 'notes')


def read_assignment(path):
    """The JSON on the right-hand side of `window.NAND_DATA = ...`, parsed as JSON."""
    text = Path(path).read_text(encoding='utf-8')
    match = re.search(r'window\.NAND_DATA\s*=\s*', text)
    if not match:
        raise SystemExit('build_nand_matrix: no window.NAND_DATA assignment in ' + str(path))
    payload = text[match.end():]
    # The file ends with the assignment and a semicolon; the JSON itself is the object.
    end = payload.rstrip().rfind(';')
    if end >= 0:
        payload = payload[:end]
    return json.loads(payload)


def trim(data):
    """The same rows, cut to the fields this page reads. An empty field is left out."""
    rows = []
    for row in data.get('rows') or []:
        kept = {}
        for name in FIELDS:
            value = row.get(name)
            if value in (None, '', False, []):
                continue
            if name == 'gen' and not value:
                continue
            kept[name] = value
        rows.append(kept)
    generations = []
    for generation in data.get('generations') or []:
        generations.append({name: generation[name] for name in GENERATION_FIELDS
                            if generation.get(name)})
    meta = {name: data['meta'][name] for name in META_FIELDS if data['meta'].get(name)}
    meta['schema'] = data.get('schema') or ''
    meta['codes'] = data.get('codes') or {}
    return {'meta': meta, 'generations': generations, 'rows': rows}


def main(argv):
    if len(argv) != 2:
        raise SystemExit('usage: python tools/build_nand_matrix.py <NAND_Query_Data.js>')
    data = trim(read_assignment(argv[1]))
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    TARGET.write_text(json.dumps(data, ensure_ascii=False, separators=(',', ':')),
                      encoding='utf-8')
    print('%s: %d rows, %d generations, %d bytes' % (
        TARGET.relative_to(BASE), len(data['rows']), len(data['generations']),
        TARGET.stat().st_size))


if __name__ == '__main__':
    main(sys.argv)
