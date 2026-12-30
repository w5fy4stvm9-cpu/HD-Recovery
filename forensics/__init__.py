"""Forensic evidence module, stage one: a read-only snapshot of a connected device.

What it produces, in one folder:

    evidence/            one file per read, exactly as the tool printed it, plus the parsed JSON
    manifest.json        every artefact with its SHA-256, the tool version, and whether the
                         collection finished
    manifest.json.sha256 the manifest's own hash
    report.html          one self-contained document: what was collected, what was not, the
                         tables, and the manifest embedded in it
    report.html.sha256   the document's own hash

The module's own rules, which the code enforces rather than documents:

  * read-only: every engine call goes through `policy.check`, an allowlist of read-only argument
    shapes. Nothing writes to the device, and `idevicepair` is only ever asked to `validate`.
  * operator present: `policy.require_ownership` refuses a collection until the operator has
    confirmed, in the recorded words, that the device is theirs and in their hands.
  * no network: the package imports no socket, HTTP or telemetry module, and a test asserts it.
  * no GPL: nothing here links, bundles or copies pymobiledevice3 (GPL-3.0), mtkclient or edl
    (GPL-3.0). The tools it spawns are the ones the app already ships as separate programs and
    already discloses in THIRD_PARTY_NOTICES.txt.
  * honest: a field that was not read carries a reason, a section that was not read says which
    of "not collected" and "not available" it is, and a collection that stopped half way is
    written as partial with the reason.

Stage two (an existing backup) and stage three (a timeline) have their interfaces in
`backup.py` and `timeline.py` and are not built yet.
"""
import json
from pathlib import Path

import forensics.backup as backup
import forensics.collect as collect
import forensics.manifest as manifest
import forensics.model as model
import forensics.policy as policy
import forensics.report as report
import forensics.timeline as timeline

__version__ = model.FORMAT
STAGE = 1

Operator = model.Operator
EvidenceSet = model.EvidenceSet
Section = model.Section
Field = model.Field
Artifact = model.Artifact
BackupRequest = backup.BackupRequest
BackupEvidence = backup.BackupEvidence
read_backup = backup.read_backup
OWNERSHIP_STATEMENT = policy.OWNERSHIP_STATEMENT
confirm_ownership = policy.confirm_ownership
require_ownership = policy.require_ownership
PolicyError = policy.PolicyError
ConsentError = policy.ConsentError


def snapshot(root, folder, operator, language='en', runner=None, timeout=45, backup_request=None):
    """Collect, hash and report in one call, and return where each file went.

    The order is the order of trust: the reads, then the manifest of what they wrote, then the
    document that carries that manifest and its hash. The document is written last because it
    embeds the manifest, and the manifest is written before it because it lists the artefacts
    and not the document.

    `backup_request` adds stage two to the same document: the backup's files are pulled into the
    same evidence folder and hashed into the same manifest, so one report carries the device and
    the backup together. A backup that cannot be read is a section with its reason, never a
    reason the snapshot fails.
    """
    folder = Path(folder)
    evidence = collect.collect_snapshot(root, folder, operator, runner=runner, timeout=timeout)
    if backup_request is not None:
        try:
            backup.read_backup(backup_request, operator, folder, evidence)
        except Exception as error:  # noqa: BLE001 - a refused backup is a section, not a crash
            section = evidence.section('backup')
            section.state, section.reason = model.NOT_COLLECTED, 'backup-unreadable'
            section.notes.append(str(error)[:300])
            evidence.mark_partial('backup-unreadable', str(error)[:300])
    return _finish(evidence, folder, language)


def snapshot_backup(request, folder, operator, language='en'):
    """Stage two on its own: one backup, its files, and the same manifest and report.

    A run that reads a backup has no device section to fill, and the sections stage one would
    have filled say so by name rather than sitting there as unread blanks.
    """
    policy.require_ownership(operator)
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    evidence = model.EvidenceSet(operator=operator, started_at=model.now(),
                                 tool=collect.tool_info(), folder=str(folder))
    evidence.sections = [model.Section(key=key, title=key) for key in model.ALL_SECTIONS]
    for key in model.SECTIONS:
        if key != 'backup':
            section = evidence.section(key)
            section.state, section.reason = model.NOT_COLLECTED, 'not-in-this-run'
    backup.read_backup(request, operator, folder, evidence)
    evidence.finished_at = model.now()
    return _finish(evidence, folder, language)


def _finish(evidence, folder, language):
    """The timeline, the manifest, then the document that carries it.

    The order the hashes depend on: stage three reads the evidence set, its file is written and
    hashed, and only then is the manifest written, so the timeline is one of the files the
    manifest covers. It is built from the artefacts and is not one of its own events.
    """
    timeline_path, timeline_sha, timeline_size = timeline.write(timeline.build(evidence, folder),
                                                               folder)
    evidence.add_artifact(model.Artifact(id='timeline', path='timeline.json', kind='timeline',
                                         sha256=timeline_sha, byte_size=timeline_size,
                                         collected_at=model.now(),
                                         source='built from the evidence set by stage three'))
    manifest_path, manifest_sha, manifest_size = manifest.write(evidence, folder)
    manifest_text = Path(manifest_path).read_text(encoding='utf-8')
    report_path, report_sha, report_size = report.write(
        evidence, folder, language=language, manifest=manifest.build(evidence),
        manifest_sha=manifest_sha, manifest_text=manifest_text,
        timeline=timeline.build(evidence, folder))
    return {'status': evidence.status, 'status_reason': evidence.status_reason,
            'report': report_path, 'report_sha256': report_sha, 'report_bytes': report_size,
            'manifest': manifest_path, 'manifest_sha256': manifest_sha,
            'manifest_bytes': manifest_size,
            'timeline': timeline_path, 'timeline_sha256': timeline_sha,
            'artifacts': len(evidence.artifacts), 'evidence': evidence,
            'device': dict(evidence.device),
            'summary': report.summary(evidence, language)}
