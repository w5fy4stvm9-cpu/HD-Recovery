"""The manifest: one hash per artefact, and the state of the collection that produced them.

A hash list is worth nothing if it can be quietly regenerated after the files changed, so the
order here is the order of trust: the artefacts are written and hashed as they are collected,
the manifest is written from those hashes, and the manifest's own hash is written beside it and
into the report. Anyone holding the folder can then recompute every line and see whether what
they have is what was collected.

`status` is `complete` or `partial`, and `partial` is not a warning label bolted on at the end:
`model.mark_partial` is called by the collector at the moment a read fails, so a snapshot that
lost the phone half way through cannot be written as complete even if every later step somehow
succeeds.
"""
import hashlib
import json
from pathlib import Path

import forensics.model as model


def build(evidence):
    """The manifest for one evidence set, as a plain dictionary."""
    return {'kind': 'evidence-manifest',
            'format': model.FORMAT,
            'tool': dict(evidence.tool),
            'case': evidence.operator.case,
            'operator': {'name': evidence.operator.name,
                         'organisation': evidence.operator.organisation,
                         'statement': evidence.operator.statement,
                         'confirmed_at': evidence.operator.confirmed_at},
            'device': dict(evidence.device),
            'started_at': evidence.started_at,
            'finished_at': evidence.finished_at,
            'status': evidence.status,
            'status_reason': evidence.status_reason,
            'totals': evidence.totals(),
            'artifacts': [{'id': a.id, 'path': a.path, 'kind': a.kind, 'sha256': a.sha256,
                           'byte_size': a.byte_size, 'collected_at': a.collected_at,
                           'source': a.source, 'state': a.state, 'note': a.note}
                          for a in evidence.artifacts],
            'notes': list(evidence.notes)}


def write(evidence, folder):
    """Write `manifest.json` into the evidence folder; return (path, sha256, bytes).

    The hash is taken from the file that was just written, not from the dictionary: a
    serialisation difference (key order, a trailing newline) is exactly the kind of thing a
    second tool recomputes differently, and the file is what a verifier hashes.
    """
    folder = Path(folder)
    target = folder / 'manifest.json'
    data = (json.dumps(build(evidence), indent=2, sort_keys=True) + '\n').encode('utf-8')
    target.write_bytes(data)
    digest = hashlib.sha256(data).hexdigest()
    (folder / 'manifest.json.sha256').write_text('%s  manifest.json\n' % digest, encoding='utf-8')
    return str(target), digest, len(data)


def verify(folder):
    """Recompute every hash in the folder's manifest. Returns (ok, rows).

    Each row is (path, expected, actual, ok). A file that is missing is reported as its own row
    rather than skipped: a manifest that does not mention a missing artefact is how a deleted
    file passes for an intact one.
    """
    folder = Path(folder)
    path = folder / 'manifest.json'
    if not path.is_file():
        return False, []
    manifest = json.loads(path.read_text(encoding='utf-8'))
    rows = []
    ok = True
    for artifact in manifest.get('artifacts') or []:
        target = folder / artifact.get('path', '')
        if not target.is_file():
            rows.append((artifact.get('path', ''), artifact.get('sha256', ''), '', False))
            ok = False
            continue
        actual = hashlib.sha256(target.read_bytes()).hexdigest()
        good = actual == artifact.get('sha256')
        rows.append((artifact.get('path', ''), artifact.get('sha256', ''), actual, good))
        ok = ok and good
    return ok, rows
