"""What Apple itself says a model's silicon is: the chip and board IDs out of its BuildManifest.

`device_ids.json` is generated from Apple's own signed IPSWs with range requests: the ZIP tail
and the BuildManifest.plist inside it, never the whole file. Every row keeps the IPSW it came
from, its build and the moment it was read, so a reading can be re-checked against Apple
rather than trusted here.

This table answers one question and no other: which chip and board Apple ships for a model,
and which models carry a given chip. It does not carry sensor meanings, and a chip is not a
model: several ProductTypes share one chip, which is why nothing here is ever turned back into
a model by guessing.

A chip's *name* does not come from Apple: a BuildManifest carries the numbers and no name. The
names live in `chip_names.json`, hand-maintained, one entry per CPID with the source each name
was read from. One rule holds for every row: a name is shown only beside the source it came
from, a CPID no source names gets no name at all, and a name only the technician's own sheet
carries is marked unconfirmed instead of being shown as if it were sourced like the rest.

A third table, `model_facts.json`, answers the three questions Apple publishes about a model
rather than about a phone: the screen size, the resolution and the dates. They are model facts,
so they are labelled as model facts on the page, and a model the table does not carry is told
so rather than given the nearest model's numbers.
"""
import json
from pathlib import Path

DATA = Path(__file__).resolve().parent / 'device_ids.json'
NAMES = Path(__file__).resolve().parent / 'chip_names.json'
FACTS = Path(__file__).resolve().parent / 'model_facts.json'
_cache = {}


def data():
    if 'value' not in _cache:
        try:
            _cache['value'] = json.loads(DATA.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            _cache['value'] = {'rows': []}
    return _cache['value']


def names():
    """The CPID -> name table, as written. Empty when the file cannot be read."""
    if 'names' not in _cache:
        try:
            _cache['names'] = json.loads(NAMES.read_text(encoding='utf-8')).get('names') or {}
        except (OSError, ValueError, AttributeError):
            _cache['names'] = {}
    return _cache['names']


def _key(chip):
    """0x8120, 8120 and 0X8120 are one CPID. Anything else stays as written and finds nothing."""
    raw = str(chip or '').strip().lower()
    if not raw:
        return ''
    return raw if raw.startswith('0x') else '0x' + raw


def chip_name(chip):
    """The name a source gives this CPID, with that source, or None when no source names it.

    None is an answer: the interface then shows the number alone. It is never filled in from
    the nearest name or from the model the chip happens to sit in.
    """
    entry = names().get(_key(chip))
    if not isinstance(entry, dict) or not str(entry.get('name') or '').strip():
        return None
    return {'name': str(entry['name']).strip(),
            'source': str(entry.get('source') or '').strip(),
            'confirmed': bool(entry.get('confirmed'))}


def rows():
    """Apple's rows, each carrying the name chip_names.json gives its CPID and where that came from."""
    out = []
    for row in data().get('rows') or []:
        row = dict(row)
        entry = chip_name(row.get('chip'))
        row['chip_name'] = entry['name'] if entry else ''
        row['chip_name_source'] = entry['source'] if entry else ''
        row['chip_name_confirmed'] = entry['confirmed'] if entry else None
        out.append(row)
    return out


def generated_at():
    return str(data().get('generated_at') or '')


def model_facts():
    """What Apple publishes about each model, as written in model_facts.json."""
    if 'facts' not in _cache:
        try:
            _cache['facts'] = json.loads(FACTS.read_text(encoding='utf-8')).get('facts') or {}
        except (OSError, ValueError, AttributeError):
            _cache['facts'] = {}
    return _cache['facts']


def facts(product):
    """The model's own published facts, or None when the table has no row for it.

    None is an answer: the page then says the table carries no row for this identifier. It is
    never filled in from the nearest model, because a screen size taken from the wrong model
    is a wrong number on a page a technician reads as a measurement.
    """
    row = model_facts().get(str(product or '').strip())
    return dict(row) if isinstance(row, dict) else None


def by_product(product):
    """Apple's row for one ProductType, or None when Apple's table has not read that model."""
    wanted = str(product or '').strip()
    if not wanted:
        return None
    for row in rows():
        if row.get('product_type') == wanted:
            return row
    return None


def by_chip(chip):
    """Every model Apple gives this chip to, in ProductType order. Empty when it has none."""
    wanted = _key(chip)
    if not wanted:
        return []
    return [row for row in rows() if str(row.get('chip', '')).lower() == wanted]


def _board_base(name):
    """The board name without the suffix Apple appends: d73ap and d73map both answer to d73."""
    raw = str(name or '').strip().lower()
    for suffix in ('map', 'ap'):
        if raw.endswith(suffix) and len(raw) > len(suffix):
            return raw[:-len(suffix)]
    return raw


def by_board(name):
    """The models whose own Apple file carries this board, and the class that matched.

    A panic string prints target/d73/target.cpp, and Apple's file for iPhone15,2 carries
    d73ap. Several models can share a family file, so this answers with every model whose
    file names the board rather than picking one, and each row keeps its IPSW.
    """
    wanted = _board_base(name)
    if not wanted:
        return []
    hits = []
    for row in rows():
        for cls in row.get('device_class') or []:
            if _board_base(cls) == wanted:
                hits.append({'product_type': row['product_type'], 'device_class': cls,
                             'chip': row['chip'], 'build': row['build'], 'ipsw_url': row['ipsw_url']})
                break
    return hits
