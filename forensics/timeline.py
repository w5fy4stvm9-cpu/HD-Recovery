"""Stage three: one timeline of the files this snapshot collected, and nothing else.

What this orders is the artefacts themselves: when each one was written, what it hashes to, how
big it is, which domain and path it came from when it came out of a backup, and the two moments
the run itself has - the start and the end. Nothing here opens a database, parses a message, or
reads a photo. It is a timeline of files, and the report says exactly that in words, because a
reader who mistakes it for a timeline of events on the phone would draw conclusions the evidence
does not carry.

Three clocks appear, and every row says which one its time is:

  collection    this tool's clock: when it wrote or pulled the file. The only time this module
                knows exactly, because it made it.
  file-time     the time the backup folder records for a file inside it. That is when the backup
                wrote the file, which is close to but not the same as when anything happened on
                the phone.
  backup-record the time the backup says it was written, from its own Info.plist.

Rows are ordered by the time each carries. Two clocks are not one clock, so the order across
them is the best this evidence can do and the report says so instead of implying precision it
does not have.

Content parsing is not part of this build. `CONTENT_PARSING_ENABLED` is False, `build_content`
refuses while it is False, and the contract for what it would take is written there for whoever
decides to turn it on: reading messages, call history, contacts or photos is a different
decision from reading a file list, it carries a privacy cost, and it would contradict what the
report currently promises this tool never collects.
"""
import json
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import forensics.model as model

STAGE = 3

# The switch for reading content, and it is off. Flipping it is a decision with a privacy cost,
# not a configuration detail: see `build_content`.
CONTENT_PARSING_ENABLED = False

ABOUT = 'a timeline of files, not of messages or events'

CLOCKS = {
    'collection': "this tool's clock: when the file was written or pulled",
    'file-time': 'the time the backup folder records for the file itself',
    'backup-record': 'the time the backup says it was written',
}

# The kinds of row this stage produces. The report prints a sentence for each one, so the row
# carries data and not prose.
KINDS = ('collection-start', 'collection-finish', 'artifact', 'backup-file', 'backup-written')

# Rows that share a timestamp are ordered by what they are, not by their name: within one second
# a run starts, writes its files, and ends, and a list that prints the end first is a list that
# reads as if the run finished before it began.
RANK = {'collection-start': 0, 'backup-written': 1, 'backup-file': 2, 'artifact': 3,
        'collection-finish': 9}

CONTENT_OFF = ('content parsing is not part of this build: this timeline holds file names, '
               'sizes, hashes and times, and no message, call, contact or photo')


class ContentParsingDisabled(RuntimeError):
    """Raised by the content path while the switch is off, which it is in this build."""


@dataclass
class TimelineEvent:
    """One row: when, on which clock, what, and the artefact that says so."""
    at: str
    clock: str
    kind: str
    summary: str = ''
    artifact: str = ''
    section: str = ''
    note: str = ''


@dataclass
class Timeline:
    events: list = field(default_factory=list)
    state: str = 'built'
    reason: str = ''
    notes: list = field(default_factory=list)
    content_parsing: dict = field(default_factory=lambda: {'enabled': CONTENT_PARSING_ENABLED,
                                                           'reason': CONTENT_OFF})

    def counts(self):
        out = {}
        for event in self.events:
            out[event.kind] = out.get(event.kind, 0) + 1
        return out

    def to_dict(self):
        return {'kind': 'evidence-timeline', 'format': model.FORMAT, 'about': ABOUT,
                'clocks': dict(CLOCKS), 'state': self.state, 'reason': self.reason,
                'counts': self.counts(), 'content_parsing': dict(self.content_parsing),
                'events': [{'at': e.at, 'clock': e.clock, 'kind': e.kind, 'summary': e.summary,
                            'artifact': e.artifact, 'section': e.section, 'note': e.note}
                           for e in self.events],
                'notes': list(self.notes)}


def _when(text):
    """A time this module can sort by, or None when the string is not a time it can read."""
    try:
        return datetime.fromisoformat(str(text))
    except (TypeError, ValueError):
        return None


def _size(value):
    try:
        return '{:,} bytes'.format(int(value))
    except (TypeError, ValueError):
        return ''


def build(evidence, folder=None):
    """Order what was collected. No device, no backup and no content are read here.

    `folder` is accepted so a caller can pass the evidence folder the run is writing into; the
    events are built from the evidence set alone, which is what makes this stage unable to say
    anything the collection did not record.
    """
    timeline = Timeline()
    events = []
    if evidence.started_at:
        events.append(TimelineEvent(at=evidence.started_at, clock='collection',
                                    kind='collection-start', summary=evidence.operator.case))
    for artifact in evidence.artifacts:
        events.append(TimelineEvent(at=artifact.collected_at, clock='collection', kind='artifact',
                                    summary='%s · %s' % (artifact.path, _size(artifact.byte_size)),
                                    artifact=artifact.id, section=artifact.kind,
                                    note=artifact.sha256))
    backup = next((s for s in evidence.sections if s.key == 'backup'), None)
    if backup is not None:
        if backup.table is not None:
            for row in backup.table.rows:
                recorded = row[4] if len(row) > 4 else ''
                if not recorded:
                    continue
                events.append(TimelineEvent(
                    at=recorded, clock='file-time', kind='backup-file',
                    summary='%s:%s · %s' % (row[0], row[1], _size(row[2])),
                    section='backup', note=row[3] if len(str(row[3])) == 64 else ''))
        written = next((f.value for f in backup.fields
                        if f.name == 'last_backup' and f.collected()), '')
        where = next((f.value for f in backup.fields
                      if f.name == 'folder' and f.collected()), '')
        if written:
            events.append(TimelineEvent(at=written, clock='backup-record',
                                        kind='backup-written', summary=where, section='backup'))
    if evidence.finished_at:
        events.append(TimelineEvent(at=evidence.finished_at, clock='collection',
                                    kind='collection-finish', summary=''))
    timed = [event for event in events if _when(event.at)]
    untimed = [event for event in events if not _when(event.at)]
    timed.sort(key=lambda event: (_when(event.at), RANK.get(event.kind, 5), event.clock))
    timeline.events = timed + untimed
    if untimed:
        timeline.notes.append('%d rows carry a time this build could not read and are listed last'
                              % len(untimed))
    if any(event.clock != 'collection' for event in timeline.events):
        timeline.notes.append('rows from two clocks are ordered by the time each one carries; '
                              'a file time is not the time of an event on the phone')
    return timeline


def write(timeline, folder):
    """Write `timeline.json` beside the evidence. Returns (path, sha256, bytes)."""
    import hashlib
    folder = Path(folder)
    target = folder / 'timeline.json'
    data = (json.dumps(timeline.to_dict(), indent=2, sort_keys=True) + '\n').encode('utf-8')
    target.write_bytes(data)
    return str(target), hashlib.sha256(data).hexdigest(), len(data)


# ---------------------------------------------------------------------------------------
# The content path: written down, switched off.
# ---------------------------------------------------------------------------------------
@dataclass
class ContentRequest:
    """What a content timeline would be asked for, if it existed.

    `sources` names the files a caller wants read, as a backup names them - for example
    ('HomeDomain', 'Library/SMS/sms.db'). `reason` is the examiner's note for why, which would
    have to appear in the report beside every row taken from them.
    """
    sources: tuple = ()
    reason: str = ''


def build_content(evidence, request=None, enabled=None):
    """The content timeline, which this build does not have.

    Turning this on is not a code change to schedule: it changes what the tool says about
    itself. The report currently promises that messages, call history, contacts, photos and
    the keychain are never collected, and a reader relies on that sentence. A build that reads
    them must say so in the same place, name the files it read, and carry the examiner's reason
    for each one - otherwise the document is honest about the device and dishonest about itself.

    The contract, for whoever builds it: return a `Timeline` whose rows carry clock='content'
    and an `artifact` that points at a file this run wrote and hashed, so every row can be
    checked against the manifest. Refuse to run without the operator's ownership confirmation
    and without a reason per source. Never invent an event time: a message's own timestamp is
    the device's word, and a file time is not the time of the message.
    """
    if not (CONTENT_PARSING_ENABLED if enabled is None else enabled):
        raise ContentParsingDisabled(CONTENT_OFF)
    raise ContentParsingDisabled('the content path has a contract and no implementation')
