"""Stage three, not built: one timeline out of what the snapshot and the backup collected.

The interface is here so stage one and two know what they must hand over: an evidence set whose
every fact points back at an artefact, because a timeline entry nobody can trace to a file is an
assertion, and this module does not make assertions.

What stage three will build from, and how each one is labelled:

  * the moment of collection itself - when each artefact was written, and the window the
    snapshot covers. This is the only time this module knows exactly.
  * file times recorded inside a backup. They are the time the backup wrote the file, which is
    close to but not the same as the time the event happened, and every entry says which.
  * a device-reported timestamp, if a later read carries one (a panic log's own header, a
    restore log's own line). It is the device's word and is labelled as the device's word.

What it will not do: infer an event that was not recorded, order two events by a time that is
only accurate to a day, or merge two sources' clocks without saying that it did. A timeline that
invents precision is worse than a list of facts with their times.

`build` raises `StageNotBuilt` today; `TimelineEvent` is the row shape it will produce, and it is
already what the report will print when stage three lands.
"""
from dataclasses import dataclass, field

STAGE = 3


class StageNotBuilt(RuntimeError):
    """A stage of this module that has an interface and no implementation yet."""


@dataclass
class TimelineEvent:
    """One row of the timeline: when, what, and the artefact that says so."""
    at: str
    # 'collection' (this tool's own clock), 'file-time' (a backup's recorded time) or
    # 'device-time' (a time the device printed itself). The report prints it, because a reader
    # has to know how much the time is worth.
    clock: str
    kind: str
    summary: str
    artifact: str = ''
    section: str = ''
    note: str = ''


@dataclass
class Timeline:
    events: list = field(default_factory=list)
    state: str = 'not-built'
    reason: str = ''
    notes: list = field(default_factory=list)


def build(evidence, backup=None):
    """Order what was collected into one timeline. Not built: see the module docstring."""
    raise StageNotBuilt(
        'stage 3 is an interface only: building a timeline from the collected evidence is not '
        'built in this stage. The contract it will implement is EvidenceSet -> Timeline of '
        'TimelineEvent rows, each one pointing back at an artefact.')
