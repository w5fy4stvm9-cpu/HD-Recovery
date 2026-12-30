"""The evidence set: what was collected, what was not, and who was holding the phone.

One container, filled by the collectors and read by the report. Everything a reader needs to
judge the document is a field on it: the case reference, the operator and their ownership
confirmation, the device, one section per read, one artefact per file that carries the raw
answer, and the manifest that hashes those files.

Two rules are built into the shape rather than left to the report.

The first: a value that was not collected is never an empty string and never a zero. A field
carries a state and a reason code, and a section that was not read says which of the two it is
- "not collected" (the operator asked and it could not be read) or "not available" (this device
in this mode cannot answer) - because those are different sentences for a technician holding
the phone, and a blank cell reads as a zero either way.

The second: the set knows whether it is complete. A collection that stops half way - the cable
pulled, the phone locked, the engine refusing - is `partial` with the reason kept, and every
section it did not reach is marked with that reason. A partial snapshot is written and
reported as partial; it is never written as if it had finished.
"""
from dataclasses import dataclass, field
from datetime import datetime, timezone

# The snapshot's own format version. It is written into the manifest and into the report so a
# reader can tell which build produced a document, separately from the app version.
FORMAT = '1.0'

# What a read can be. These four words are the whole vocabulary the report prints.
COLLECTED = 'collected'
NOT_COLLECTED = 'not-collected'
NOT_AVAILABLE = 'not-available'
OUT_OF_SCOPE = 'out-of-scope'

# The reason codes. Each one is a sentence in the report's language table, and no code exists
# here that the table does not carry: test_forensics checks that both directions hold.
REASONS = (
    'device-absent', 'multiple-devices', 'device-locked', 'untrusted', 'wrong-mode',
    'tool-missing', 'tool-failed', 'key-not-returned', 'disconnected', 'timeout',
    'refused', 'not-in-this-stage', 'out-of-scope',
    # Stage two: the five things that can be wrong with a backup, and the two things that can
    # be wrong with one file inside it.
    'backup-not-found', 'backup-unreadable', 'backup-incomplete', 'backup-newer-version',
    'backup-encrypted-no-password', 'backup-wrong-password', 'backup-manifest-mismatch',
    'file-absent', 'file-unreadable', 'file-too-large',
    'not-in-this-run',
)

# The sections a stage-one snapshot always reports on, in the order the report prints them.
# A section that was not read still appears: it is a result, not a gap in the document.
SECTIONS = ('device', 'pairing', 'applications', 'storage', 'battery')
# Stage two's section is ordered after the device's, and a snapshot that never asked for a
# backup does not create it: a section that exists says something, and "not asked for" would
# otherwise have to be invented for every device-only run.
ALL_SECTIONS = SECTIONS + ('backup',)

# What this tool never collects, whatever the device would answer. Stated in the report so a
# reader cannot read an absence as a negative finding.
OUT_OF_SCOPE_ITEMS = (
    'messages, call history and voicemail',
    'photos, videos and other media',
    'contacts, calendars and notes',
    'keychain items, passwords and account credentials',
    'iCloud or App Store account state',
    'activation state, SIM lock state and carrier records',
    'network traffic and location history',
)


def now():
    """The current time as an ISO 8601 string with the local offset, to the second.

    Written with the offset because a forensic document without one is a time a reader has to
    guess the zone of. `datetime.now().astimezone()` is the local zone the operator's clock is
    set to, which is the clock the case notes use.
    """
    return datetime.now(timezone.utc).astimezone().replace(microsecond=0).isoformat()


@dataclass
class Operator:
    """Who is holding the phone, and the statement they confirmed before anything was read.

    The ownership confirmation is not a formality: stage one only runs on a device its operator
    owns and is holding, and the report has to be able to say that this is what was confirmed
    and by whom. `policy.require_ownership` refuses a collection without it.
    """
    name: str
    case: str = ''
    organisation: str = ''
    statement: str = ''
    confirmed_at: str = ''

    def confirmed(self):
        return bool(self.name.strip() and self.statement.strip() and self.confirmed_at.strip())


@dataclass
class Field:
    """One reading: its value, where it came from, and what happened when it did not come.

    `label` is a key into the report's language table, never a finished sentence, so the same
    snapshot can be printed in either language without re-collecting anything.
    """
    name: str
    label: str
    value: str = ''
    state: str = NOT_COLLECTED
    reason: str = ''
    detail: str = ''
    source: str = ''

    def collected(self):
        return self.state == COLLECTED and str(self.value).strip() != ''


@dataclass
class Table:
    """Rows of equal length, with the column labels the report prints above them."""
    columns: list = field(default_factory=list)
    rows: list = field(default_factory=list)
    reported_total: int = None
    note: str = ''


@dataclass
class Section:
    """One read: its fields or its table, and the state of the read itself."""
    key: str
    title: str
    state: str = NOT_COLLECTED
    reason: str = ''
    fields: list = field(default_factory=list)
    table: Table = None
    source: str = ''
    notes: list = field(default_factory=list)

    def add(self, field_):
        self.fields.append(field_)
        return field_

    def collected_fields(self):
        return [f for f in self.fields if f.collected()]

    def missing_fields(self):
        return [f for f in self.fields if not f.collected()]


@dataclass
class Artifact:
    """One file this run wrote, with the hash that proves it is the file that was written.

    `sha256` is computed from the bytes on disk after they are written, never from the string
    in memory: the point of the manifest is to catch the file changing afterwards.
    """
    id: str
    path: str
    kind: str
    sha256: str = ''
    byte_size: int = 0
    collected_at: str = ''
    source: str = ''
    state: str = COLLECTED
    note: str = ''


@dataclass
class EvidenceSet:
    """Everything one snapshot produced. The only thing the report reads."""
    operator: Operator
    device: dict = field(default_factory=dict)
    sections: list = field(default_factory=list)
    artifacts: list = field(default_factory=list)
    tool: dict = field(default_factory=dict)
    started_at: str = ''
    finished_at: str = ''
    status: str = 'complete'
    status_reason: str = ''
    notes: list = field(default_factory=list)
    folder: str = ''

    def section(self, key):
        """The section for this key, created unread so a caller never gets None.

        A section that exists and says it was not read is the answer the report needs; a
        missing section would print as a document that forgot to mention applications.
        """
        for existing in self.sections:
            if existing.key == key:
                return existing
        made = Section(key=key, title=key, state=NOT_COLLECTED)
        self.sections.append(made)
        return made

    def order(self):
        """Sections in the fixed order, with anything unexpected after them in arrival order."""
        known = {key: index for index, key in enumerate(ALL_SECTIONS)}
        return sorted(self.sections, key=lambda s: (known.get(s.key, len(known)),))

    def add_artifact(self, artifact):
        self.artifacts.append(artifact)
        return artifact

    def mark_partial(self, reason, detail=''):
        """Record that this snapshot did not finish, and why. First reason wins."""
        if self.status != 'partial':
            self.status = 'partial'
            self.status_reason = reason
        if detail:
            self.notes.append(detail)

    def collected_sections(self):
        return [s for s in self.order() if s.state == COLLECTED]

    def unread_sections(self):
        return [s for s in self.order() if s.state != COLLECTED]

    def totals(self):
        return {'artifacts': len(self.artifacts),
                'bytes': sum(int(a.byte_size or 0) for a in self.artifacts),
                'sections': len(self.sections),
                'sections_read': len(self.collected_sections())}

    def to_dict(self):
        return {'format': FORMAT, 'tool': dict(self.tool),
                'operator': {'name': self.operator.name, 'case': self.operator.case,
                             'organisation': self.operator.organisation,
                             'statement': self.operator.statement,
                             'confirmed_at': self.operator.confirmed_at},
                'device': dict(self.device), 'started_at': self.started_at,
                'finished_at': self.finished_at, 'status': self.status,
                'status_reason': self.status_reason, 'totals': self.totals(),
                'sections': [{'key': s.key, 'state': s.state, 'reason': s.reason,
                              'source': s.source,
                              'fields': [{'name': f.name, 'state': f.state, 'reason': f.reason,
                                          'value': f.value, 'source': f.source}
                                         for f in s.fields],
                              'rows': len((s.table.rows if s.table else []) or [])}
                             for s in self.order()],
                'artifacts': [{'id': a.id, 'path': a.path, 'kind': a.kind, 'sha256': a.sha256,
                               'byte_size': a.byte_size, 'collected_at': a.collected_at,
                               'source': a.source, 'state': a.state, 'note': a.note}
                              for a in self.artifacts],
                'notes': list(self.notes)}
