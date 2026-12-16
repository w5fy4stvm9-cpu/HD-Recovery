"""What a panic report says, field by field, and nothing it does not say.

The shape is taken from real reports rather than from a fixture: a panic-full .ips file is
two JSON documents, a one-line header with bug_type, timestamp, os_version and incident_id,
then a body object carrying build, product, kernel, date, panicString, panicFlags and
otherString. Older reports are plain text with the same lines inside.

Every field below is read from the text with the label the kernel writes. A field the
report does not carry stays None and the page says the file does not have it: nothing is
inferred from the model, from the OS version or from a neighbouring line.
"""
import json
import re
from pathlib import Path

PANIC_LINE = re.compile(r'^panic\(cpu (\d+) caller (0x[0-9a-fA-F]+)\): (.*)$', re.M)
DEBUGGER_LINE = re.compile(r'^Debugger message: (.*)$', re.M)
LABELLED = {
    'os_version': r'^OS version: (.*)$',
    'kernel_version': r'^Kernel version: (.*)$',
    # A real log writes 'Fileset Kernelcache UUID:' where the sample wrote
    # 'KernelCache UUID:', so both spellings are read and neither is inferred.
    'kernelcache_uuid': (r'^KernelCache UUID: (.*)$', r'^Fileset Kernelcache UUID: (.*)$'),
    'iboot_version': r'^iBoot version: (.*)$',
    'paniclog_version': r'^Paniclog version: (.*)$',
    'kernel_slide': r'^Kernel slide: (.*)$',
    'kernel_text_base': r'^Kernel text base: (.*)$',
    'secure_boot': r'^secure boot\?: (.*)$',
}
PANICKED_TASK = re.compile(r'^Panicked task (0x[0-9a-fA-F]+): (\d+) pages, (\d+) threads: pid (\d+): (.+)$', re.M)
PANICKED_THREAD = re.compile(r'^Panicked thread: (0x[0-9a-fA-F]+), backtrace: (0x[0-9a-fA-F]+), tid: (\d+)$', re.M)
# The block header sits at column 0 in the sample logs and indented in a real one: every
# .ips from a phone carries it as '      Kernel Extensions in backtrace:', so an anchor
# that required column 0 matched the fixture and never a real report.
KEXT_BLOCK = re.compile(r'^[ \t]*Kernel Extensions in backtrace:[ \t]*\n((?:[ \t]+.*\n)+)', re.M)


def json_documents(text):
    """The JSON documents in a file, in order: the .ips header line, then the body."""
    docs, decoder, index = [], json.JSONDecoder(), 0
    while index < len(text):
        while index < len(text) and text[index] in ' \t\r\n':
            index += 1
        if index >= len(text):
            break
        try:
            value, index = decoder.raw_decode(text, index)
        except ValueError:
            break
        docs.append(value)
    return docs


def _labelled(patterns, blob):
    """The first label that matches, so a field the log spells two ways is still read."""
    for pattern in ((patterns,) if isinstance(patterns, str) else patterns):
        found = re.search(pattern, blob, re.M)
        if found:
            return found.group(1).strip()
    return None


def read_text(text):
    """The fields a panic report carries, or None for each one it does not."""
    docs = [doc for doc in json_documents(text) if isinstance(doc, dict)]
    header = next((doc for doc in docs if 'bug_type' in doc), {})
    body = next((doc for doc in docs if 'panicString' in doc), None)
    if body is not None:
        blob = str(body.get('panicString') or '')
    else:
        # A plain text report, or an .ips whose body is the whole file.
        blob = text
    panic = PANIC_LINE.search(blob)
    debugger = DEBUGGER_LINE.search(blob)
    fields = {name: _labelled(pattern, blob) for name, pattern in LABELLED.items()}
    task = PANICKED_TASK.search(blob)
    thread = PANICKED_THREAD.search(blob)
    kexts = KEXT_BLOCK.search(blob)
    return {
        'bug_type': header.get('bug_type'),
        'timestamp': header.get('timestamp'),
        'date': (body or {}).get('date') or header.get('timestamp'),
        'product': (body or {}).get('product'),
        'build': (body or {}).get('build'),
        'kernel': (body or {}).get('kernel'),
        'incident': (body or {}).get('incident') or header.get('incident_id'),
        'cpu': panic.group(1) if panic else None,
        'caller': panic.group(2) if panic else None,
        'panic_message': (panic.group(3).strip() if panic else (debugger.group(1).strip() if debugger else None)),
        'debugger_message': debugger.group(1).strip() if debugger else None,
        'panicked_task': ({'address': task.group(1), 'pages': task.group(2), 'threads': task.group(3),
                           'pid': task.group(4), 'name': task.group(5).strip()} if task else None),
        'panicked_thread': ({'address': thread.group(1), 'backtrace': thread.group(2), 'tid': thread.group(3)}
                            if thread else None),
        'kexts': [line.strip() for line in kexts.group(1).splitlines()] if kexts else [],
        'fields': fields,
        'blob': blob,
        'raw': text,
    }


def with_summary(report):
    """The same report with the type, reason and code its own text states."""
    report = dict(report)
    # A report that got this far was read. The page and the ranked cause both ask for this key
    # before showing anything, and the iBoot and 'neither' branches set it while this one did
    # not, so a real iOS report showed as unreadable.
    report.setdefault('state', 'ok')
    report['crash_type'] = crash_type(report)
    report['reason'] = reason(report)
    report['code'] = code(report)
    report['verdict'] = verdict(report)
    report['action'] = verdict_action(report)
    report['codes'] = codes(report, report.get('product'))
    return report


def verdict_action(report):
    """What the sources say to do, in their own words, or that they say nothing yet.

    The action is never ours: it comes from the reference dataset's own field. Where that
    field is conditional on a service the log does not name, needs_service is True and the
    interface says the sources give no action yet instead of printing the conditional line as
    if it were a fix.
    """
    kind = (report.get('verdict') or {}).get('kind')
    if kind != 'watchdog_timeout':
        return None
    try:
        import panicref
        data = panicref.Reference().watchdog()
    except Exception:  # noqa: BLE001 - without the dataset there is no action to claim
        return {'text': None, 'needs_service': True, 'source': None}
    return {'text': None if data.get('action_needs_a_service') else data.get('action'),
            'needs_service': bool(data.get('action_needs_a_service')),
            'source': data.get('action_source')}


# Signatures we can name from the log's own words. A pattern is matched against the reason
# the log states, and the matched text travels with the sentence as its evidence, so the two
# cannot drift apart. Nothing here names a part or suggests replacing one: the same sentence
# has to be true of a healthy phone that hung, which is the whole point of a software reading.
SIGNATURES = (
    ('watchdog_timeout', re.compile(r'watchdog timeout: no checkins from watchdogd in (\d+) seconds')),
)


def verdict(report):
    """A plain reading of the panic signature, or an explicit no-match.

    A report that fits none of the patterns returns kind None so the interface can say there
    is no known match, rather than stretching the nearest sentence over a report it does not
    describe.
    """
    text = report.get('reason') or ''
    for kind, pattern in SIGNATURES:
        found = pattern.search(text)
        if found:
            return {'kind': kind, 'seconds': int(found.group(1)), 'evidence': found.group(0)}
    return {'kind': None, 'seconds': None, 'evidence': None}


def read(path):
    """Read one panic report from disk. Read only; nothing is written anywhere."""
    text = Path(path).read_text(encoding='utf-8', errors='replace')
    result = with_summary(read_text(text))
    result['path'] = str(path)
    result['name'] = Path(path).name
    return result

# The crash type is the kernel's own first line, not a name of our choosing: a panic() line
# is a kernel panic, and a Debugger message is whatever the kernel wrote after that label.
def crash_type(report):
    """What kind of crash the report itself says this was, or None when it says nothing."""
    message = (report.get('panic_message') or '').strip()
    if report.get('caller'):
        return 'panic'
    debugger = (report.get('debugger_message') or '').strip()
    if debugger:
        return debugger
    if message.startswith('"') and message.endswith('"'):
        return 'panic'
    return message.split(':')[0].strip() if message else None


LABEL_LINE = re.compile(
    r'^(Debugger message|Memory ID|OS version|Kernel version|KernelCache UUID|iBoot version|'
    r'secure boot\?|Paniclog version|Kernel slide|Kernel text base|Epoch Time|Total cpu_usage|'
    r'Thread task|Panicked task|Panicked thread|socRevision)\b')


def reason(report):
    """The fault the log states, in the log's own words.

    A panic() line carries its message directly. A Debugger message is sometimes the whole
    reason ("WDT timeout") and sometimes only the word "panic", with the real reason on a
    later line; in that case the first line that is not one of the header's own labelled
    fields is the reason, taken verbatim and nothing else.
    """
    def bare(text):
        text = (text or '').strip()
        if len(text) >= 2 and text.startswith('"') and text.endswith('"'):
            text = text[1:-1].strip()
        return text

    for candidate in (report.get('panic_message'), report.get('debugger_message')):
        text = bare(candidate)
        if text and text.lower() != 'panic':
            return text
    for line in (report.get('blob') or '').splitlines():
        text = line.strip()
        if not text or LABEL_LINE.match(text) or text.startswith('\t') or text.startswith('lr:'):
            continue
        if len(text.split()) >= 4:
            return text
    return None


def code(report):
    """The caller address the panic line carries. Absent for a watchdog report."""
    return report.get('caller')


def summarise(report):
    """One row of the list: when, what kind, and the reason the log states."""
    return {'name': report.get('name'), 'date': report.get('date'), 'timestamp': report.get('timestamp'),
            'type': crash_type(report), 'reason': reason(report), 'code': code(report),
            'product': report.get('product'), 'build': report.get('build')}


def listing(reports):
    """Rows grouped the way a technician counts them: identical panics say how many times.

    Two reports are the same when the log's own type and reason match. The first one keeps
    its place in the list and carries the count, so nothing is merged that the logs do not
    say is the same.
    """
    rows, seen = [], {}
    for report in reports:
        row = summarise(report)
        key = (row['type'], row['reason'])
        if key in seen:
            seen[key]['count'] += 1
            seen[key]['names'].append(row['name'])
            continue
        row['count'] = 1
        row['names'] = [row['name']]
        seen[key] = row
        rows.append(row)
    return rows


# A code the dataset knows looks like a bare hex value in the panic text. Addresses and other
# long values are not codes, so only values that the dataset itself indexes are ever reported:
# the dataset decides what a code is, not a pattern of ours.
CODE_PATTERN = re.compile(r'\b0x[0-9a-fA-F]{3,8}\b')
MAX_CODES = 8


def codes(report, product=None):
    """The codes in this report that the reference dataset knows, with the model applied.

    A value the dataset does not index is not reported as a code at all, so an address in a
    backtrace can never be dressed up as a component. Each entry carries the dataset's own
    answer, including the ones that say the code is not covered for this model or that the
    sources disagree about it.
    """
    text = report.get('blob') or ''
    try:
        import panicref
        reference = panicref.Reference()
    except Exception:  # noqa: BLE001 - without the dataset nothing is claimed
        return []
    seen, found = set(), []
    for match in CODE_PATTERN.finditer(text):
        code = match.group(0).lower()
        if code in seen:
            continue
        seen.add(code)
        result = reference.lookup(code, product)
        if result.get('status') == 'not_found':
            continue
        result['text'] = match.group(0)
        found.append(result)
        if len(found) >= MAX_CODES:
            break
    return found
