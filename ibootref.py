"""The iBoot panic reference: a dataset loaded at start, never code and never a guess.

The file `iboot_panic_reference.json` is generated from the technician's own
workbooks (see `tools/build_reference.py`). It is data beside the tool. When it is
missing the lookup is inert and says so; it never falls back to a built-in table.

The contract below is the dataset's own `lookup_contract`, quoted in its words:

  * the key is the DECIMAL code plus the layer it appeared in. "every numeric
    table in these files is decimal; the HEX column in the cross-reference sheets
    is not arithmetically the same value, so a stream code must never be
    converted before lookup." Four HEX values in the source are arithmetically
    wrong (206, 109, 224, 190 printed as 0x209, 0x204, 0x20A, 0x208), which is
    why HEX is derived from the decimal for display only.
  * "the same DEC sits in iBoot, SMC, SOCD and registry layers with different
    meanings; a match in the wrong layer is a wrong answer."
  * Board, Chip, Build and UUID rank and annotate; they never assign a cause, and
    no stack address is ever mapped to anything.
  * a code with more than one meaning prints every candidate, one per line, each
    with its layer, the scope its source states and its source file. Nothing is
    chosen, ranked down to one or averaged.
  * the model-bound records are cases, not causes: they are returned apart and
    are never the meaning of a code.
  * a code with no record says "not in reference" and stops. The dataset also
    says which kind of nothing it is: a code the registry has nothing for, or a
    code no file carries.

Nothing here writes or decides anything. It reads text and returns what the
dataset says, or says that it does not know.
"""
import json
import re
from pathlib import Path

SCHEMA = 'iboot-panic-reference/1'
DATA_NAME = 'iboot_panic_reference.json'
# Proven by the dataset's own `panic_code_regex`: "iBoot Panic\\s*:\\s*(\\d+)".
# The digits after the colon are decimal in every table, so they are read as they
# are and never through int(x, 16).
# Proven: "iBoot Panic :224" (numeric form) and "iBoot Panic :: d6d8d53d72d7850a:245"
# (signature form, where the code follows the signature's colon). A token that
# starts with 0x is not a code: the digits are followed by an 'x', and the
# lookahead refuses it rather than reading the leading zero.
CODE_IN_TEXT = re.compile(r'iBoot Panic\s*:\s*(\d+)(?![0-9a-fA-Fx])')
CODE_AFTER_SIGNATURE = re.compile(r'iBoot Panic\s*::\s*[0-9a-fA-F]+:(\d+)(?![0-9a-fA-Fx])')
# A layer marker is a literal the block prints. The dataset lists them per layer.
LAYER_MARKERS = {
    'iBoot': ('iBoot Panic :', 'iBoot1', 'LLB', 'BootROM'),
    'SMC': ('SMC PANIC', 'SMC BSC'),
    'SOCD': ('SOCD report', 'SOCD panic'),
    'SEP': ('SEP ROM boot panic', 'SEP panic'),
    'kernel': ('panic(cpu', 'Debugger message:'),
    'thermal': ('thermalmonitord',),
}

_CACHE = {}


class NoReference(Exception):
    """The dataset is not installed beside the tool."""


def data_path(path=None):
    return Path(path) if path else Path(__file__).with_name(DATA_NAME)


def available(path=None):
    """Whether a dataset is installed. The page shows "no reference installed"
    when this is false, and the lookup stays inert."""
    return data_path(path).is_file()


def load(path=None):
    """The dataset, parsed once per path."""
    target = str(data_path(path))
    if target in _CACHE:
        return _CACHE[target]
    with open(target, encoding='utf-8') as handle:
        data = json.load(handle)
    schema = data.get('schema', '')
    if not schema.startswith('iboot-panic-reference/'):
        raise NoReference('unknown reference schema: %r' % (schema,))
    _CACHE[target] = data
    return data


def classify_layer(text):
    """Which layer the block came from, from the literals the block prints.

    The layer is part of the key, so this is asked before any lookup. When no
    marker is present the answer is None and the caller must not guess one.
    """
    found = []
    for layer, markers in LAYER_MARKERS.items():
        for marker in markers:
            if marker in text:
                found.append((len(marker), layer))
                break
    if not found:
        return None
    # The longest marker present wins: "SEP ROM boot panic" is more specific than
    # the generic "BootROM" that iBoot's list also carries.
    found.sort(reverse=True)
    return found[0][1]


def code_from_text(text):
    """The decimal code the text carries, or None. Never converts a HEX token."""
    text = text or ''
    match = CODE_AFTER_SIGNATURE.search(text) or CODE_IN_TEXT.search(text)
    return int(match.group(1)) if match else None


def hex_for_display(code_dec):
    """HEX derived from the decimal, for display only. Never a lookup key."""
    return '0x%X' % code_dec if isinstance(code_dec, int) else None


def _candidate(record):
    claim = record.get('claim') or {}
    status = record.get('status') or {}
    lookup = record.get('lookup') or {}
    source = (record.get('sources') or [{}])[0]
    return {
        'id': record.get('id', ''),
        'label': claim.get('label', ''),
        'subsystem': claim.get('subsystem', ''),
        'detail': claim.get('detail'),
        'layer': lookup.get('layer', ''),
        'scope': claim.get('scope'),
        'model': claim.get('model'),
        'models': claim.get('applicable_models') or claim.get('model'),
        'soc': claim.get('soc'),
        'board': claim.get('board'),
        'relation': claim.get('relation'),
        'notes': claim.get('notes'),
        'source_file': source.get('file', ''),
        'source_sheet': source.get('sheet', ''),
        'source_row': source.get('row'),
        'source_status': status.get('source_status', ''),
        'evidence_status': status.get('evidence_status', ''),
        'conflict_group': record.get('conflict_group'),
        # A repair step belongs to the RECORD, never to the code. Code 79 has two
        # records: the master's 79 NAND ERROR with no steps, and the 15:16 baseband
        # reading with baseband steps. Printing steps beside "code 79" would put a
        # baseband repair under a NAND reading, so a candidate shows only what its
        # own record carries, with that record's source.
        'repair': record.get('repair') or None,
        'steps': (record.get('repair') or {}).get('steps'),
    }


def _case(record):
    item = _candidate(record)
    item['kind'] = 'case'
    return item


def lookup(code_dec, layer=None, path=None):
    """Everything the dataset says about one decimal code in one layer.

    `layer` is the layer classified from the block. Passing None searches every
    layer, and then each candidate carries its own layer so the page can show
    where it came from: a bare code is not a key.
    """
    if not isinstance(code_dec, int):
        raise TypeError('the code must be a decimal int, not %r' % (code_dec,))
    if not available(path):
        return {'status': 'no_reference_installed', 'code_dec': code_dec,
                'code_hex': hex_for_display(code_dec), 'layer': layer,
                'candidates': [], 'cases': [], 'conflict': False,
                'registry_note': None, 'rules': []}
    data = load(path)
    ids = data.get('index_by_code', {}).get(str(code_dec), [])
    records = [r for r in data.get('records', []) if r.get('id') in ids]
    candidates, cases = [], []
    for record in records:
        record_layer = (record.get('lookup') or {}).get('layer', '')
        if layer and record_layer != layer:
            continue
        if record.get('kind') == 'case':
            cases.append(_case(record))
        else:
            candidates.append(_candidate(record))
    status = 'found' if (candidates or cases) else 'not_in_reference'
    # The dataset separates two kinds of nothing, and they are not the same
    # sentence on the page: a code the registry sheet has no entry for, and a code
    # no file carries at all. The first is also worth saying beside a meaning,
    # because it tells the technician the registry side is empty for this code.
    note = None
    if code_dec in set(data.get('codes_without_registry_entry', [])):
        note = 'registry_has_no_entry'
    elif code_dec in set(data.get('codes_only_in_registry', [])):
        note = 'only_in_registry'
    elif status == 'not_in_reference':
        note = 'no_file_carries_it'
    return {
        'status': status,
        'code_dec': code_dec,
        'code_hex': hex_for_display(code_dec),
        'layer': layer,
        'candidates': candidates,
        'cases': cases,
        # More than one meaning in this layer: every one is printed, none chosen.
        'conflict': len(candidates) > 1 or bool(candidates and cases),
        'registry_note': note,
        'rules': [],
    }


def rules_for(text, path=None):
    """The cross-cutting rules whose trigger the block matches.

    These are the dataset's four `rules`, keyed by a trigger phrase, not by code.
    A rule is shown only when its trigger is literally in the block.
    """
    if not available(path):
        return []
    out = []
    for rule in load(path).get('rules', []):
        trigger = (rule.get('trigger') or '').strip()
        if trigger and trigger.lower() in (text or '').lower():
            out.append({'id': rule.get('id', ''), 'rule': rule.get('rule', ''),
                        'differentiation': rule.get('differentiation', ''),
                        'repair_path': rule.get('repair_path', ''),
                        'warning': rule.get('warning', ''),
                        'family': rule.get('family', ''),
                        'source': rule.get('source', {})})
    return out


def banner_conflict(board, cpid, path=None):
    """Which generation the dataset's own stage map puts a CPID in, for comparison.

    Returns None when the dataset is absent or does not carry the CPID: an
    absent row is not evidence that the fields agree.
    """
    if not available(path):
        return None
    for row in load(path).get('boot_stage_map', []):
        stated = str(row.get('cpid', ''))
        if cpid and re.match(r'^%s\b' % re.escape(str(cpid)), stated):
            return {'generation': row.get('generation', ''), 'cpid': stated,
                    'source': row.get('source', {})}
    return None
