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

import forensics.collect as collect
import forensics.manifest as manifest
import forensics.model as model
import forensics.policy as policy
import forensics.report as report

__version__ = model.FORMAT
STAGE = 1

Operator = model.Operator
EvidenceSet = model.EvidenceSet
Section = model.Section
Field = model.Field
Artifact = model.Artifact
OWNERSHIP_STATEMENT = policy.OWNERSHIP_STATEMENT
confirm_ownership = policy.confirm_ownership
require_ownership = policy.require_ownership
PolicyError = policy.PolicyError
ConsentError = policy.ConsentError


def snapshot(root, folder, operator, language='en', runner=None, timeout=45):
    """Collect, hash and report in one call, and return where each file went.

    The order is the order of trust: the reads, then the manifest of what they wrote, then the
    document that carries that manifest and its hash. The document is written last because it
    embeds the manifest, and the manifest is written before it because it lists the artefacts
    and not the document.
    """
    folder = Path(folder)
    evidence = collect.collect_snapshot(root, folder, operator, runner=runner, timeout=timeout)
    manifest_path, manifest_sha, manifest_size = manifest.write(evidence, folder)
    manifest_text = Path(manifest_path).read_text(encoding='utf-8')
    report_path, report_sha, report_size = report.write(
        evidence, folder, language=language, manifest=manifest.build(evidence),
        manifest_sha=manifest_sha, manifest_text=manifest_text)
    return {'status': evidence.status, 'status_reason': evidence.status_reason,
            'report': report_path, 'report_sha256': report_sha, 'report_bytes': report_size,
            'manifest': manifest_path, 'manifest_sha256': manifest_sha,
            'manifest_bytes': manifest_size,
            'artifacts': len(evidence.artifacts), 'evidence': evidence,
            'device': dict(evidence.device),
            'summary': report.summary(evidence, language)}
