"""The combined per-device report: one document, four sections, every section says whether it was read.

The document is HTML with fixed A4 pages, because that is what the WebView2 the app already has
prints. Nothing here writes a PDF itself: `save` writes the HTML beside the session, and the app
hands it to the WebView2 window to print with the approved file name.

The rule the whole document is built on: a section that was not read says so in words. It is not
an empty box, and it is not left out. `not-read` and `unavailable` are two different sentences,
because "we did not read it in this session" and "this phone cannot be read this way" are
different answers for the technician holding the phone.
"""
import html
from pathlib import Path

SECTIONS = (
    ('device', 'بطاقة الجهاز', 'اللي التليفون قاله عن نفسه: الطراز، الرقم التسلسلي، الإصدار، والبطارية.'),
    ('env', 'سجل بيئة iBoot', 'اللي البووت لودر بيقوله عن نفسه في وضع الريكفري: المتغيرات كلها زي ما طبعها، '
                               'وبطاقة الجهاز اللي بيطبعها (CPID وBDID وECID والسيريال).'),
    ('panic', 'تقرير البانيك', 'آخر تقرير انهيار قريناه من الجهاز، واللي المرجع بيقوله عن كوده.'),
    ('fuse', 'قراءات الفيوزات', 'الفيوزات المقروءة من dump، وكل قيمة بمصدرها.'),
    ('flash', 'سجل الفلاشة', 'سجل التفليش زي ما اتكتب، بأرقام السطور.'),
)
STATE_WORDS = {'read': 'متقرأ', 'not-read': 'مش متقرأ', 'unavailable': 'مش متاح'}
FOREIGN_WORD = 'من جهاز تاني'
WHY = {
    'device': 'بطاقة الجهاز مش متقرأة في الجلسة دي: مفيش قراءة من التليفون محفوظة معاها.',
    'env': 'سجل بيئة iBoot مش متقرأ في الجلسة دي: مفيش قراءة للبيئة من التليفون محفوظة معاها.',
    'panic': 'تقرير البانيك مش متقرأ في الجلسة دي: مفيش ملف بانيك مرفوع معاها.',
    'fuse': 'قراءات الفيوزات مش متقرأة في الجلسة دي: مفيش dump مرفوع معاها.',
    'flash': 'سجل الفلاشة مش متقرأ في الجلسة دي: مفيش سجل مرفوع معاها.',
}
WHY_UNAVAILABLE = {
    'device': 'بطاقة الجهاز مش متاحة للجهاز ده: الطريقة اللي بتقراها مش شغالة عليه.',
    'env': 'سجل بيئة iBoot مش متاح للجهاز ده: قرايته محتاجة التليفون في وضع الريكفري.',
    'panic': 'تقرير البانيك مش متاح للجهاز ده.',
    'fuse': 'قراءات الفيوزات مش متاحة للجهاز ده: الطريقة اللي بتقرأها مش شغالة عليه.',
    'flash': 'سجل الفلاشة مش متاح للجهاز ده.',
}
# Why the iBoot environment section has no table in this session. The report prints one of
# these under the section's own heading, because "not read" alone leaves the technician
# guessing which of these happened.
ENV_WHY = {
    'normal_mode': 'القراءة اتعملت والتليفون في الوضع العادي: بيئة iBoot بتتقرأ في وضع الريكفري.',
    'dfu_mode': 'القراءة اتعملت والتليفون في وضع DFU: ال DFU بيرد على طلبات DFU مش على أوامر iBoot، '
                'فمحتاج التليفون في وضع الريكفري.',
    'not_connected': 'مفيش تليفون متوصل وقت القراءة.',
    'no_engine': 'المحرّك مش متجهّز: أداة وحدة التحكم مش موجودة، فمفيش قراءة.',
    'tool_missing': 'في المحرّك مفيش iboot_console.exe، فمفيش قراءة.',
    'no_reply': 'التليفون مردّش على الطلب في المدة المحددة، فالبيئة مش متقرأة.',
    'send_failed': 'القراءة ما كملتش: الأمر ما وصلش للتليفون.',
    'open_failed': 'القراءة ما كملتش: جلسة USB ما اتفتحتش.',
    'tool_failed': 'القراءة ما كملتش: أداة وحدة التحكم ما اشتغلتش.',
    'tool_usage': 'القراءة ما كملتش: أداة وحدة التحكم ردّت بخطأ في الاستخدام.',
}
MISMATCH = {
    'chip': 'الملف ده جاي من جهاز تاني: فيه CPID {theirs}، والجهاز اللي في البطاقة ({product}) بيقول {ours}. '
            'القسم ده متقرأ من جهاز مختلف ومش بيتحسب للجهاز ده.',
    'product': 'الملف ده جاي من جهاز تاني: مكتوب فيه {theirs}، والبطاقة بتقول {ours}. '
               'القسم ده متقرأ من جهاز مختلف ومش بيتحسب للجهاز ده.',
    'serial': 'الملف ده جاي من جهاز تاني: السيريال فيه {theirs}، والبطاقة بتقول {ours}.',
    'board': 'الملف ده بيقول بوردة {theirs}، والجهاز اللي في البطاقة ({product}) المتوقع ليه {ours}. '
             'الفرق ده مش دليل قاطع إنه جهاز تاني، بس القسم ده بيتقرأ وهو معلّم.',
    'build': 'الملف ده من بناء {theirs}، والجهاز حالياً على {ours}. ممكن يكون نفس الجهاز قبل تحديث، '
             'بس القسم ده معلّم لحد ما يتأكد.',
}
MISMATCH_HEAD = 'أقسام جاية من جهاز تاني:'
NO_ROW = ('الجهاز ده ({product}) مالوش صف في جدول المراجع بتاعنا، فمقدرناش نطابق الشريحة ولا البوردة: '
          'دي مش موافقة، دي مقارنة ماتعملتش.')
MAX_ROWS = 14
MAX_LINES = 26
ARABIC = '٠١٢٣٤٥٦٧٨٩'


def _num(n):
    return ''.join(ARABIC[int(d)] for d in str(n))


def _chunks(items, size):
    return [items[i:i + size] for i in range(0, len(items), size)] or [[]]


def _pages(session):
    """The document's pages: each section starts its own page, and long content continues."""
    out = []
    for key, title, hint in SECTIONS:
        record = (session.get('artifacts') or {}).get(key) or {'state': 'not-read'}
        state = record.get('state') or 'not-read'
        if state != 'read':
            out.append({'key': key, 'title': title, 'hint': hint, 'state': state,
                        'kind': 'state', 'record': record, 'first': True})
            continue
        if record.get('rows'):
            for index, part in enumerate(_chunks(record['rows'], MAX_ROWS)):
                out.append({'key': key, 'title': title, 'hint': hint, 'state': state,
                            'kind': 'rows', 'record': record, 'part': part, 'first': index == 0})
        if record.get('lines'):
            for index, part in enumerate(_chunks(record['lines'], MAX_LINES)):
                out.append({'key': key, 'title': title, 'hint': hint, 'state': state,
                            'kind': 'lines', 'record': record, 'part': part, 'first': index == 0})
        if not record.get('rows') and not record.get('lines'):
            out.append({'key': key, 'title': title, 'hint': hint, 'state': state,
                        'kind': 'empty', 'record': record, 'first': True})
    return out


CSS = """
@page { size: A4; margin: 0 }
* { box-sizing: border-box }
body { margin:0; font-family:'Noto Sans Arabic','Segoe UI',sans-serif; color:#141220; background:#fff;
       font-size:11pt; line-height:1.7 }
.page { width:210mm; height:297mm; padding:18mm 16mm 14mm; position:relative; page-break-after:always;
        display:flex; flex-direction:column }
.page:last-child { page-break-after:auto }
.top { display:flex; justify-content:space-between; align-items:flex-start; border-bottom:1.4pt solid #6b3fbf;
       padding-bottom:4mm; margin-bottom:7mm }
.brand { font-size:17pt; font-weight:700 }
.brand small { display:block; font-size:9pt; font-weight:400; color:#6a6380; margin-top:1mm }
.meta { text-align:left; font-size:9pt; color:#4a4460; line-height:1.7 }
.meta b { color:#141220; font-weight:600 }
h2 { font-size:14pt; margin:0 0 1.5mm; font-weight:700 }
.hint { font-size:9.6pt; color:#4a4460; margin:0 0 4mm }
.state { display:inline-block; font-size:9pt; padding:.8mm 3mm; border-radius:99px; font-weight:600;
         vertical-align:middle; margin-inline-start:3mm }
.read { background:#e9f5ef; color:#1d6b46; border:1px solid #bfe0cf }
.unread { background:#f4f2f8; color:#6a6380; border:1px dashed #b9b1c9 }
.unavailable { background:#fdf2f3; color:#8c2230; border:1px solid #f2c9cd }
table { width:100%; border-collapse:collapse; margin:1mm 0 0 }
th, td { text-align:right; padding:1.8mm 1mm; border-bottom:.6pt solid #e6e2ee; font-size:10pt; vertical-align:top }
th { color:#6a6380; font-weight:600; font-size:9pt }
td.v { font-variant-numeric:tabular-nums; font-weight:600; word-break:break-word }
.foreign-pill { background:#fdf2f3; color:#8c2230; border:1px solid #c8324a }
.foreign { margin:0 0 3mm; padding:2.6mm 4mm; background:#fdf2f3; border-right:2.6pt solid #c8324a;
           color:#8c2230; font-size:9.6pt; font-weight:600 }
.why { margin-top:3mm; padding:3mm 4mm; background:#faf8fd; border-right:2.6pt solid #6b3fbf;
       font-size:10pt; color:#2a2440 }
pre { margin:0; font-family:'DejaVu Sans Mono',monospace; font-size:8.6pt; line-height:1.55;
      white-space:pre-wrap; word-break:break-word; background:#faf8fd; border:1px solid #ece8f4;
      border-radius:2mm; padding:3mm; direction:ltr; text-align:left }
.note { margin-top:3mm; font-size:9.2pt; color:#4a4460 }
.foot { margin-top:auto; border-top:.8pt solid #e6e2ee; padding-top:3mm; display:flex;
        justify-content:space-between; font-size:8.6pt; color:#7a7390 }
"""


def document(session):
    """The report as one HTML document, ready for the WebView2 to print."""
    session = session or {}
    device = session.get('device') or {}
    pages = _pages(session)
    total = len(pages)
    model = str(device.get('model') or device.get('Model') or '—')
    serial = str(device.get('serial') or device.get('SerialNumber') or '—')
    created = str(session.get('created') or '')
    name = str(session.get('file') or '')
    foreign = [title for key, title, _hint in SECTIONS
               if ((session.get('artifacts') or {}).get(key) or {}).get('mismatch')]
    body = []
    for index, page in enumerate(pages, start=1):
        word = STATE_WORDS.get(page['state'], STATE_WORDS['not-read'])
        css_class = {'read': 'read', 'not-read': 'unread'}.get(page['state'], 'unavailable')
        # A section whose artifact came from another phone is not "read" as far as this report
        # is concerned: the pill has to agree with the banner under it.
        if (page.get('record') or {}).get('mismatches'):
            word, css_class = FOREIGN_WORD, 'foreign-pill'
        parts = ['<div class="page">']
        if page['first']:
            parts.append(
                '<div class="top"><div class="brand">HD Recovery<small>تقرير جهاز</small></div>'
                '<div class="meta"><b>%s</b><br>الرقم التسلسلي: <b>%s</b><br>%s<br>%s</div></div>'
                % (html.escape(model), html.escape(serial), html.escape(created), html.escape(name)))
            parts.append('<h2>%s<span class="state %s">%s</span></h2>'
                         % (html.escape(page['title']), css_class, word))
            parts.append('<p class="hint">%s</p>' % html.escape(page['hint']))
            unchecked = [title for key, title, _hint in SECTIONS
                         if ((session.get('artifacts') or {}).get(key) or {}).get('unchecked')]
            if unchecked and index == 1:
                parts.append('<div class="note">%s</div>' % html.escape(
                    NO_ROW.replace('{product}', str(session.get('device', {}).get('ProductType') or ''))))
            if foreign and index == 1:
                parts.append('<div class="foreign">%s %s</div>'
                             % (html.escape(MISMATCH_HEAD), html.escape('، '.join(foreign))))
        else:
            parts.append('<h2>%s (تكملة)<span class="state %s">%s</span></h2>'
                         % (html.escape(page['title']), css_class, word))
        record = page.get('record') or {}
        for mismatch in (record.get('mismatches') or ([record['mismatch']] if record.get('mismatch') else [])):
            sentence = MISMATCH.get(mismatch.get('kind'), MISMATCH['product'])
            parts.append('<div class="foreign">%s</div>' % html.escape(
                sentence.replace('{theirs}', str(mismatch.get('theirs', '')))
                        .replace('{ours}', str(mismatch.get('ours', '')))
                        .replace('{product}', str(mismatch.get('product', '')))))
        if False:
            sentence = MISMATCH.get(mismatch.get('kind'), MISMATCH['product'])
            parts.append('<div class="foreign">%s</div>' % html.escape(
                sentence.replace('{theirs}', str(mismatch.get('theirs', '')))
                        .replace('{ours}', str(mismatch.get('ours', '')))
                        .replace('{product}', str(mismatch.get('product', '')))))
        if page['kind'] == 'state':
            sentence = (WHY_UNAVAILABLE if page['state'] == 'unavailable' else WHY).get(page['key'], WHY['device'])
            parts.append('<div class="why">%s</div>' % html.escape(sentence))
            if record.get('note'):
                parts.append('<p class="note">%s</p>' % html.escape(str(record['note'])))
        elif page['kind'] == 'empty':
            parts.append('<div class="why">%s</div>'
                         % html.escape('القسم ده اتقرأ، ومفيش فيه صف واحد: ده نتيجة، مش خانة فاضية.'))
        elif page['kind'] == 'rows':
            parts.append('<table><tr><th>البند</th><th>القيمة</th></tr>')
            for row in page['part']:
                label, value = (list(row) + ['', ''])[:2]
                # Each value is its own bdi: a number and a Latin unit inside an Arabic cell
                # were laid out right-to-left and read as "GB 128" instead of "128 GB".
                parts.append('<tr><td>%s</td><td class="v"><bdi dir="auto">%s</bdi></td></tr>'
                             % (html.escape(str(label)), html.escape(str(value))))
            parts.append('</table>')
        elif page['kind'] == 'lines':
            parts.append('<pre>%s</pre>' % html.escape('\n'.join(str(line) for line in page['part'])))
        if record.get('source'):
            parts.append('<p class="note">المصدر: %s</p>' % html.escape(str(record['source'])))
        parts.append('<div class="foot"><span>HD Recovery · %s</span><span>صفحة %s من %s</span></div>'
                     % (html.escape(serial), _num(index), _num(total)))
        parts.append('</div>')
        body.append(''.join(parts))
    return ('<!doctype html><html dir="rtl" lang="ar"><head><meta charset="utf-8">'
            '<title>%s</title><style>%s</style></head><body>%s</body></html>'
            % (html.escape(name or 'HD Recovery'), CSS, ''.join(body)))


def save(session, folder=None):
    """Write the document beside the session and return where it went.

    The PDF is not written here: the app hands this file to the WebView2 it already runs, and
    prints it with the name in `session['file']`.
    """
    folder = Path(folder) if folder else Path('.')
    target = folder / 'report.html'
    target.write_text(document(session), encoding='utf-8')
    return str(target)
