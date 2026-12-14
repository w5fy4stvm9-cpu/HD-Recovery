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
    'kernelcache_uuid': r'^KernelCache UUID: (.*)$',
    'iboot_version': r'^iBoot version: (.*)$',
    'paniclog_version': r'^Paniclog version: (.*)$',
    'kernel_slide': r'^Kernel slide: (.*)$',
    'kernel_text_base': r'^Kernel text base: (.*)$',
    'secure_boot': r'^secure boot\?: (.*)$',
}
PANICKED_TASK = re.compile(r'^Panicked task (0x[0-9a-fA-F]+): (\d+) pages, (\d+) threads: pid (\d+): (.+)$', re.M)
PANICKED_THREAD = re.compile(r'^Panicked thread: (0x[0-9a-fA-F]+), backtrace: (0x[0-9a-fA-F]+), tid: (\d+)$', re.M)
KEXT_BLOCK = re.compile(r'^Kernel Extensions in backtrace:\n((?:[ \t]+.*\n)+)', re.M)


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
    fields = {name: (re.search(pattern, blob, re.M).group(1).strip() if re.search(pattern, blob, re.M) else None)
              for name, pattern in LABELLED.items()}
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


def read(path):
    """Read one panic report from disk. Read only; nothing is written anywhere."""
    text = Path(path).read_text(encoding='utf-8', errors='replace')
    result = read_text(text)
    result['path'] = str(path)
    result['name'] = Path(path).name
    return result
