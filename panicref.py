"""Look a panic code up in the reference dataset, model first, and never guess.

The dataset is the extracted one, shipped as data so the app reads it offline. Two rules come
straight from the sources and shape everything here:

- A model-dependent code resolves to different parts on different generations, and the source
  does not give a machine-readable model range, only a context label. So for a device we
  cannot place in that context the answer is "not covered for this model", with the candidates
  named verbatim, rather than the nearest row.
- Where the sources disagree, both sides come back. Nothing here picks one.

Names are returned exactly as the source prints them, because the interface has to say what
the document says, not our paraphrase of it.
"""
import json
from pathlib import Path

DATA = Path(__file__).with_name('data') / 'panic_reference.json'


def _load(path=None):
    return json.loads(Path(path or DATA).read_text(encoding='utf-8'))


class Reference:
    """The dataset, indexed by normalised code."""

    def __init__(self, path=None):
        self.raw = _load(path)
        self.records = self.raw.get('records') or []
        self.by_code = {}
        for record in self.records:
            for code in (record.get('code_normalized') or '').split('|'):
                code = code.strip().lower()
                if code:
                    self.by_code.setdefault(code, []).append(record)
        self.conflicts = {c.get('subject', '').lower(): c for c in (self.raw.get('conflicts') or [])}
        notes = [r for r in self.records if r.get('record_type') == 'coverage_note']
        self.coverage_note = (notes[0].get('meaning') or notes[0].get('notes')) if notes else None

    def _rows(self, code):
        key = (code or '').strip().lower()
        if not key.startswith('0x'):
            key = '0x' + key.lstrip('0x')
        return self.by_code.get(key, [])

    def lookup(self, code, product=None):
        """Resolve one code for one device.

        status is one of: resolved, conflict, unmapped_for_model, not_found.
        """
        rows = self._rows(code)
        if not rows:
            return {'status': 'not_found', 'code': code, 'product': product}

        conflict = self.conflicts.get((code or '').strip().lower())
        dependent = [r for r in rows if r.get('record_type') == 'model_dependent_code']
        components = []
        for record in rows:
            name = record.get('component')
            if name and name not in components:
                components.append(name)

        if conflict:
            return {'status': 'conflict', 'code': code, 'product': product,
                    'subject': conflict.get('subject'), 'field': conflict.get('field'),
                    'sides': conflict.get('positions') or [], 'components': components}

        if dependent:
            # The source gives context labels, not a model range we can test a product type
            # against, so this stays unresolved for every device rather than being mapped by
            # proximity. Both candidates are named verbatim.
            return {'status': 'unmapped_for_model', 'code': code, 'product': product,
                    'components': components, 'contexts': [r.get('model_range') for r in dependent],
                    'coverage': self.coverage_note}

        if len(components) > 1:
            return {'status': 'conflict', 'code': code, 'product': product, 'components': components,
                    'sides': [{'value': r.get('component'), 'record': r.get('id'),
                               'source': r.get('source')} for r in rows]}

        record = rows[0]
        return {'status': 'resolved', 'code': code, 'product': product,
                'component': record.get('component'), 'meaning': record.get('meaning'),
                'action': record.get('action'), 'confidence': record.get('confidence'),
                'source': record.get('source'), 'record': record.get('id')}
