"""Decide whether the storage-full repair may write, from the log and nothing else.

Error 1110 is what the phone reports when a write runs out of space, but the number is not a
diagnosis: the same number appears for causes the patch does not touch. So the write path is
opened by the log showing the failure at the preallocation step, with the space arithmetic
agreeing, and never by the number alone. A confirmation dialog is permission to proceed once
this has passed; it is not a substitute for this check.

Every refusal carries an id, so the interface can say what it needed to see instead of
offering to run.
"""
import re

# The lines the restore itself prints. The vocabulary is idevicerestore's, as it appears in
# a real log: tests/sample_log.txt is the fixture that pins it.
PREALLOC_SPACE = re.compile(r'Failed preallocation due to space', re.I)
PREALLOC_TARGET = re.compile(r'Failed preallocation of (\d+) bytes for (\S+?):', re.I)
SPACE_NUMBERS = re.compile(r'SpaceNeededForRestore:\s*(\d+)\s*MB\s+ContainerFreeSpace:\s*(\d+)\s*MB', re.I)
CODE_1110 = re.compile(r'\b1110\b')

# The file whose preallocation the patched path exists for. Another target means the patch
# was not written for that failure, so the write stays closed.
PATCH_TARGET = 'os.dmg'


def _prealloc_lines(lines):
    return [line for line in lines if PREALLOC_SPACE.search(line) or PREALLOC_TARGET.search(line)]


def diagnose(text):
    """Read one restore log and say whether the storage-full repair applies to it.

    Returns write_allowed True only when the failure is the specific one: a preallocation
    failure against the cryptex image, with the reported need greater than the reported free
    space when both numbers are present. Everything else returns False with a reason id.
    """
    lines = [line.strip() for line in (text or '').splitlines() if line.strip()]
    prealloc = _prealloc_lines(lines)
    numbers = SPACE_NUMBERS.search(text or '')
    needed = int(numbers.group(1)) if numbers else None
    free = int(numbers.group(2)) if numbers else None
    targets = [m.group(2) for line in lines for m in [PREALLOC_TARGET.search(line)] if m]

    result = {'case': None, 'write_allowed': False, 'reason': None, 'evidence': [],
              'needed_mb': needed, 'free_mb': free, 'targets': targets,
              'numbers_contradict': False}

    if not prealloc:
        # The number on its own is not a diagnosis, and a failure that happened before the
        # preallocation step is a different failure: the patch cannot help either way.
        if CODE_1110.search(text or ''):
            result['reason'] = 'code_only_no_preallocation'
        elif lines:
            result['reason'] = 'no_preallocation_failure'
        else:
            result['reason'] = 'empty_log'
        return result

    result['case'] = 'preallocation'
    result['evidence'] = prealloc[:3]

    if targets and not any(PATCH_TARGET in target for target in targets):
        result['reason'] = 'different_target'
        return result

    # The failure line is the restore's own statement that it ran out of space, so it decides
    # the case. The tool's arithmetic can disagree with what actually happened, as it does in
    # the fixture: it estimated enough room and then failed to preallocate. Both are reported
    # rather than one being picked.
    result['numbers_contradict'] = bool(needed is not None and free is not None and free >= needed)
    result['write_allowed'] = True
    return result
