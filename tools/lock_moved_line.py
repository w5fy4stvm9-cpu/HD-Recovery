"""One line in the release notes naming the packages the mirror moved, and nothing when none did.

He reads release notes when he downloads; he does not read workflow logs. So when a release build
accepts a newer build of a package the engine payload pins, the notes say which package moved from
which version to which, on the release itself. A build where nothing moved gets no line at all,
because a line saying "nothing moved" is noise in every release he ever reads.

Nothing here decides anything: the engine build already decided, accepted the version and recorded
it in engine/packages.lock. This only writes down what it decided, in the place he looks.

Usage: python tools/lock_moved_line.py <lock-moved.txt> <notes.md>
The file is written by tools/reconcile_lock.sh as "name old new" per line. A missing file, an
empty one or a line that is not three fields produces no line and is not an error: the notes are
composed from the changelog, and this is an addition to them, never a reason to stop a release.
"""
import re
import sys
from pathlib import Path

MAX_NAMED = 12


def line_for(text):
    """The sentence for the notes, or an empty string when the mirror moved nothing."""
    moved = []
    for raw in (text or '').splitlines():
        parts = raw.split()
        if len(parts) != 3:
            continue
        name, old, new = parts
        # A version starts with a digit in every package this payload pins; a line that does not
        # carry two of them is not a report line and is not turned into a sentence.
        if not (re.match(r'^\d', old) and re.match(r'^\d', new)):
            continue
        if name not in [entry[0] for entry in moved]:
            moved.append((name, old, new))
    if not moved:
        return ''
    named = '; '.join(name + ' ' + old + ' to ' + new for name, old, new in moved[:MAX_NAMED])
    if len(moved) > MAX_NAMED:
        named += '; and ' + str(len(moved) - MAX_NAMED) + ' more'
    return ('- The engine payload was built against newer builds of packages it pins: '
            + named + '.')


def append(moved_path, notes_path):
    """Append the sentence to the notes file. Returns the sentence, empty when nothing moved."""
    try:
        text = Path(moved_path).read_text(encoding='utf-8')
    except OSError:
        return ''
    line = line_for(text)
    if not line:
        return ''
    notes = Path(notes_path)
    body = notes.read_text(encoding='utf-8') if notes.is_file() else ''
    if line in body:
        return line
    # The composed notes are: title, preamble, the English bullets, the Arabic block, the
    # signature. This line is an English bullet, so it goes at the end of the first run of
    # bullets, before the Arabic block, and not after the signature where it would read as an
    # afterthought.
    lines = body.rstrip('\n').split('\n') if body.strip() else []
    insert_at = None
    for index, text in enumerate(lines):
        if text.startswith('- ') and (index + 1 >= len(lines) or not lines[index + 1].startswith('- ')):
            insert_at = index + 1
            break
    if insert_at is None:
        lines.append(line)
    else:
        lines.insert(insert_at, line)
    notes.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    return line


def main(argv):
    if len(argv) != 3:
        print('usage: lock_moved_line.py <lock-moved.txt> <notes.md>')
        return 2
    line = append(argv[1], argv[2])
    print(line if line else 'the mirror moved nothing this build: no line added')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
