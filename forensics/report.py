"""The report: one HTML file, self-contained, with the manifest inside it.

The document is written to be printed or attached as it is. No stylesheet is fetched, no script
runs, no image is loaded: everything it needs is in the file, so a reader on another machine
sees what the technician saw.

The first thing under the title is the plain sentence the operator needs and the reader must be
able to trust: what was collected, what was not, and what this tool never collects at all. It is
built from the evidence set, not written by hand, so it cannot say a section was read when the
section says it was not. A section that was not read prints the reason in the value column - a
locked phone, an untrusted computer, a phone in recovery mode, a missing tool - because an empty
cell reads as a zero and a zero is a reading.

The manifest is embedded twice over: as a table a person can read, and as the manifest's own
JSON, so the file carries its own evidence list. The manifest's hash is printed inside the
document; the document's own hash is written beside it in report.html.sha256, because a file
cannot contain the hash of itself.
"""
import hashlib
import html
from pathlib import Path

import forensics.model as model

# ---------------------------------------------------------------------------------------
# The words. `en` is the default and `ar` is the second language; every key exists in both,
# and test_forensics fails the build when one is missing from either.
# ---------------------------------------------------------------------------------------
TEXT = {
    'en': {
        'title': 'Forensic evidence snapshot',
        'subtitle': 'HD Recovery · read-only collection from a device or a local backup',
        'case': 'Case reference',
        'operator': 'Operator',
        'organisation': 'Organisation',
        'generated': 'Generated',
        'collected_between': 'Collection window',
        'device_line': 'Device',
        'tool': 'Tool',
        'tool_version': 'Version',
        'format': 'Snapshot format',
        'python': 'Runtime',
        'engine': 'Engine revision',
        'headline_collected': 'Collected in this snapshot',
        'headline_not_collected': 'Not collected in this snapshot',
        'headline_never': 'Never collected by this tool',
        'headline_partial': 'This snapshot is PARTIAL',
        'nothing_collected': 'nothing',
        'not_collected_none': 'nothing in scope was left unread',
        'partial_reason': 'Collection stopped: {reason}. Every section marked below as not collected was not read.',
        'ownership': 'Ownership confirmed by the operator',
        'ownership_at': 'Confirmed at {when}',
        'statement': 'Statement',
        'section': 'Section',
        'field': 'Item',
        'value': 'Value',
        'source': 'Source',
        'state': 'State',
        'detail': 'Note',
        'state_collected': 'collected',
        'state_not_collected': 'not collected',
        'state_not_available': 'not available',
        'state_out_of_scope': 'out of scope',
        'apps_count': 'Applications listed',
        'apps_reported': 'The tool reported {total} applications.',
        'no_rows': 'The read answered and carried no rows: that is a result, not a blank.',
        'artifacts': 'Artefacts and hashes',
        'artifacts_intro': 'Every file this snapshot wrote, with the SHA-256 of the bytes on disk. '
                           'Recompute a line with sha256sum (or Get-FileHash -Algorithm SHA256 on '
                           'Windows) and compare it with the value here.',
        'artifact': 'File',
        'artifact_kind': 'Kind',
        'artifact_size': 'Bytes',
        'artifact_hash': 'SHA-256',
        'artifact_when': 'Written',
        'manifest_hash': 'The manifest itself hashes to',
        'manifest_sidecar': 'manifest.json.sha256 holds that line; report.html.sha256 holds this '
                            'document\'s own hash.',
        'manifest_json': 'The manifest, as written',
        'notes': 'Notes',
        'timeline': 'Timeline of files',
        'timeline_intro': 'A timeline of files, not of messages or events. It orders the artefacts '
                          'this snapshot wrote and the times the backup records. It holds no '
                          'message, call, contact or photo: this build does not read their content.',
        'timeline_time': 'Time',
        'timeline_clock': 'Clock',
        'timeline_what': 'What',
        'timeline_source': 'Artefact',
        'timeline_file': 'The same timeline is written beside this document as timeline.json, and '
                         'is listed in the manifest like every other file.',
        'clock_collection': "this tool's clock",
        'clock_file_time': 'the backup file time',
        'clock_backup_record': 'the backup record time',
        'event_collection-start': 'collection started',
        'event_collection-finish': 'collection finished',
        'event_artifact': 'file written',
        'event_backup-file': 'file in the backup',
        'event_backup-written': 'the backup says it was written',
        'content_off': 'Content parsing (messages, calls, contacts, photos) is not part of this '
                       'build.',
        'scope_intro': 'This snapshot is a read of the device as it was at the moment of collection. '
                       'It is not a backup and it does not extract content.',
        'scope_intro_backup': 'This snapshot reads the device and the backup as they were at the '
                              'moment of collection. The files listed under the backup are copies '
                              'of what it held, hashed as they were read.',
        'footer': 'HD Recovery · forensic evidence snapshot · format {format}',
        'page': 'Page',
        'of': 'of',
    },
    'ar': {
        'title': 'لقطة أدلة فنية',
        'subtitle': 'HD Recovery · قراءة فقط من جهاز أو نسخة احتياطية محلية',
        'case': 'رقم القضية',
        'operator': 'الفني',
        'organisation': 'الجهة',
        'generated': 'تاريخ الإنشاء',
        'collected_between': 'مدة الجمع',
        'device_line': 'الجهاز',
        'tool': 'الأداة',
        'tool_version': 'الإصدار',
        'format': 'إصدار اللقطة',
        'python': 'بيئة التشغيل',
        'engine': 'مراجعة المحرك',
        'headline_collected': 'تم جمعه في هذه اللقطة',
        'headline_not_collected': 'لم يُجمع في هذه اللقطة',
        'headline_never': 'لا تجمعه هذه الأداة أبداً',
        'headline_partial': 'هذه اللقطة غير مكتملة',
        'nothing_collected': 'لا شيء',
        'not_collected_none': 'لم يبقَ بند داخل النطاق بدون قراءة',
        'partial_reason': 'توقف الجمع: {reason}. كل قسم معلَّم أدناه بأنه غير مقروء لم يُقرأ.',
        'ownership': 'أكّد الفني ملكية الجهاز',
        'ownership_at': 'تم التأكيد في {when}',
        'statement': 'الإقرار',
        'section': 'القسم',
        'field': 'البند',
        'value': 'القيمة',
        'source': 'المصدر',
        'state': 'الحالة',
        'detail': 'ملاحظة',
        'state_collected': 'مقروء',
        'state_not_collected': 'غير مقروء',
        'state_not_available': 'غير متاح',
        'state_out_of_scope': 'خارج النطاق',
        'apps_count': 'عدد التطبيقات المقروءة',
        'apps_reported': 'الأداة ذكرت {total} تطبيقاً.',
        'no_rows': 'القراءة تمت ولم تحمل صفوفاً: هذه نتيجة، وليست خانة فارغة.',
        'artifacts': 'الملفات والبصمات',
        'artifacts_intro': 'كل ملف كتبته هذه اللقطة، مع بصمة SHA-256 للبايتات الموجودة على القرص. '
                           'أعد حساب أي سطر وطابقه بالقيمة هنا.',
        'artifact': 'الملف',
        'artifact_kind': 'النوع',
        'artifact_size': 'الحجم',
        'artifact_hash': 'SHA-256',
        'artifact_when': 'وقت الكتابة',
        'manifest_hash': 'بصمة ملف الحصر نفسه',
        'manifest_sidecar': 'ملف manifest.json.sha256 يحمل هذا السطر، وملف report.html.sha256 يحمل '
                            'بصمة هذا المستند نفسه.',
        'manifest_json': 'ملف الحصر كما كُتب',
        'notes': 'ملاحظات',
        'timeline': 'خط زمني للملفات',
        'timeline_intro': 'خط زمني للملفات، لا للرسائل ولا للأحداث. يرتب الملفات التي كتبتها هذه '
                          'اللقطة والأوقات التي تسجّلها النسخة الاحتياطية. لا يحمل رسالة ولا مكالمة '
                          'ولا جهة اتصال ولا صورة: هذا البناء لا يقرأ محتواها.',
        'timeline_time': 'الوقت',
        'timeline_clock': 'الساعة',
        'timeline_what': 'الحدث',
        'timeline_source': 'الملف',
        'timeline_file': 'نفس الخط الزمني مكتوب بجوار هذا المستند في ملف timeline.json، ومذكور في '
                         'الحصر زي أي ملف تاني.',
        'clock_collection': 'ساعة الأداة',
        'clock_file_time': 'وقت ملف من النسخة الاحتياطية',
        'clock_backup_record': 'الوقت اللي النسخة بتقول إنها اتكتبت فيه',
        'event_collection-start': 'بدأ الجمع',
        'event_collection-finish': 'انتهى الجمع',
        'event_artifact': 'ملف اتكتب',
        'event_backup-file': 'ملف داخل النسخة',
        'event_backup-written': 'النسخة بتقول إنها اتكتبت',
        'content_off': 'قراءة المحتوى (رسائل، مكالمات، جهات اتصال، صور) مش جزء من البناء ده.',
        'scope_intro': 'هذه اللقطة قراءة للجهاز في لحظة الجمع. ليست نسخة احتياطية ولا تستخرج محتوى.',
        'scope_intro_backup': 'هذه اللقطة تقرأ الجهاز والنسخة الاحتياطية كما كانا في لحظة الجمع. '
                              'الملفات المذكورة تحت النسخة هي صور لما كانت تحمله، ببصماتها كما قُرئت.',
        'footer': 'HD Recovery · لقطة أدلة فنية · إصدار {format}',
        'page': 'صفحة',
        'of': 'من',
    },
}

# Reason codes -> the sentence a reader gets instead of a blank cell.
REASONS = {
    'en': {
        'device-absent': 'no device answered on USB',
        'multiple-devices': 'more than one device answered on USB',
        'device-locked': 'the device was locked, so it did not answer',
        'untrusted': 'the device has not trusted this computer',
        'wrong-mode': 'this read needs the device booted; it was in recovery or DFU',
        'tool-missing': 'the engine payload does not carry the tool this read needs',
        'tool-failed': 'the tool ran and returned an error',
        'key-not-returned': 'the device answered and did not carry this key',
        'disconnected': 'the device stopped answering during collection',
        'timeout': 'the read timed out',
        'refused': 'the device refused the read',
        'not-in-this-stage': 'not built yet: this belongs to a later stage of the module',
        'out-of-scope': 'outside what this tool collects',
        'backup-not-found': 'no local backup in that folder',
        'backup-unreadable': 'the backup could not be read',
        'backup-incomplete': 'the backup was never finished: copy it again before reading it',
        'backup-newer-version': 'the backup comes from a newer iOS than this build knows',
        'backup-encrypted-no-password': 'the backup is encrypted and no password was given',
        'backup-wrong-password': 'the password did not unlock the backup',
        'backup-manifest-mismatch': 'the index lists files that are not in the folder',
        'file-absent': 'the index lists this file and it is not in the folder',
        'file-unreadable': 'the file could not be decrypted or read',
        'file-too-large': 'the file is larger than this stage reads in one piece',
        'not-in-this-run': 'this run read a backup, not a device',
    },
    'ar': {
        'device-absent': 'لا يوجد جهاز استجاب على USB',
        'multiple-devices': 'أكثر من جهاز استجاب على USB',
        'device-locked': 'الجهاز كان مقفولاً فلم يجب',
        'untrusted': 'الجهاز لم يثق بهذا الكمبيوتر',
        'wrong-mode': 'هذه القراءة تحتاج الجهاز في الوضع العادي؛ كان في ريكفري أو DFU',
        'tool-missing': 'حزمة المحرك لا تحتوي الأداة التي تحتاجها هذه القراءة',
        'tool-failed': 'الأداة عملت وأرجعت خطأ',
        'key-not-returned': 'الجهاز أجاب ولم يحمل هذا المفتاح',
        'disconnected': 'الجهاز توقف عن الإجابة أثناء الجمع',
        'timeout': 'انتهت مدة القراءة',
        'refused': 'الجهاز رفض القراءة',
        'not-in-this-stage': 'غير مبني بعد: هذا يخص مرحلة لاحقة من الموديول',
        'out-of-scope': 'خارج ما تجمعه هذه الأداة',
        'backup-not-found': 'لا توجد نسخة احتياطية محلية في هذا المجلد',
        'backup-unreadable': 'لم نتمكن من قراءة النسخة الاحتياطية',
        'backup-incomplete': 'النسخة الاحتياطية لم تكتمل: انسخها مرة أخرى قبل قراءتها',
        'backup-newer-version': 'النسخة من إصدار iOS أحدث من اللي يعرفه هذا البناء',
        'backup-encrypted-no-password': 'النسخة مشفّرة ولم تُعطَ كلمة سر',
        'backup-wrong-password': 'كلمة السر لم تفتح النسخة',
        'backup-manifest-mismatch': 'الفهرس يذكر ملفات غير موجودة في المجلد',
        'file-absent': 'الفهرس يذكر هذا الملف وهو غير موجود في المجلد',
        'file-unreadable': 'لم نتمكن من فك تشفير الملف أو قراءته',
        'file-too-large': 'حجم الملف أكبر مما تقرأه هذه المرحلة مرة واحدة',
        'not-in-this-run': 'هذه الجولة قرأت نسخة احتياطية، لا جهازاً',
    },
}

# Field labels, by the key a collector puts on a Field.
LABELS = {
    'en': {
        'device.model': 'Model identifier (ProductType)',
        'device.model_number': 'Model number',
        'device.marketing_name': 'Model name (local table)',
        'device.serial': 'Serial number',
        'device.udid': 'Device UDID',
        'device.ecid': 'ECID',
        'device.ios_version': 'iOS version',
        'device.build': 'iOS build',
        'device.board': 'Board (HardwareModel)',
        'device.name': 'Device name',
        'device.class': 'Device class',
        'device.cpu_arch': 'CPU architecture',
        'device.mode': 'Connection mode',
        'pairing.paired': 'Pairing record valid on this computer',
        'applications.bundle': 'Bundle identifier',
        'applications.version': 'Version',
        'applications.name': 'Name',
        'applications.count': 'Applications read',
        'storage.total_data_capacity': 'Total data capacity',
        'storage.total_data_available': 'Available data space',
        'storage.total_disk_capacity': 'Total disk capacity',
        'storage.amount_data_available': 'Available disk space',
        'battery.battery_current_capacity': 'Charge level (%)',
        'battery.battery_is_charging': 'Charging',
        'battery.external_connected': 'External power connected',
        'battery.external_charge_capable': 'External charge capable',
        'battery.fully_charged': 'Fully charged',
        'battery.cycle_count': 'Cycle count',
        'battery.design_capacity': 'Design capacity',
        'battery.full_charge_capacity': 'Full charge capacity',
        'battery.capacity_ratio': 'Full charge / design capacity',
        'battery.temperature': 'Temperature (raw)',
        'battery.serial': 'Battery serial',
        'backup.folder': 'Backup folder',
        'backup.device': 'Device the backup came from',
        'backup.last_backup': 'Backup written',
        'backup.encrypted': 'Encrypted',
        'backup.snapshot_state': 'Backup state (Status.plist)',
        'backup.listed': 'Files listed in the index',
        'backup.extracted': 'Files pulled out',
        'backup.index_in_memory': 'Index decrypted in memory (never on disk)',
        'backup.domain': 'Domain',
        'backup.path': 'Path in the backup',
        'backup.bytes': 'Bytes',
        'backup.sha256': 'SHA-256',
        'backup.recorded_at': 'وقت الملف داخل النسخة',
        'backup.recorded_at': 'File time in the backup',
    },
    'ar': {
        'device.model': 'معرّف الطراز (ProductType)',
        'device.model_number': 'رقم الطراز',
        'device.marketing_name': 'اسم الطراز (جدول محلي)',
        'device.serial': 'الرقم التسلسلي',
        'device.udid': 'UDID',
        'device.ecid': 'ECID',
        'device.ios_version': 'إصدار iOS',
        'device.build': 'بناء iOS',
        'device.board': 'البوردة (HardwareModel)',
        'device.name': 'اسم الجهاز',
        'device.class': 'فئة الجهاز',
        'device.cpu_arch': 'معمارية المعالج',
        'device.mode': 'وضع الاتصال',
        'pairing.paired': 'سجل الاقتران صالح على هذا الكمبيوتر',
        'applications.bundle': 'معرّف الحزمة',
        'applications.version': 'الإصدار',
        'applications.name': 'الاسم',
        'applications.count': 'عدد التطبيقات المقروءة',
        'storage.total_data_capacity': 'إجمالي سعة البيانات',
        'storage.total_data_available': 'المساحة المتاحة للبيانات',
        'storage.total_disk_capacity': 'إجمالي سعة القرص',
        'storage.amount_data_available': 'المساحة المتاحة على القرص',
        'battery.battery_current_capacity': 'نسبة الشحن (%)',
        'battery.battery_is_charging': 'جارٍ الشحن',
        'battery.external_connected': 'متصل بمصدر طاقة',
        'battery.external_charge_capable': 'يقبل الشحن الخارجي',
        'battery.fully_charged': 'الشحن مكتمل',
        'battery.cycle_count': 'عدد دورات الشحن',
        'battery.design_capacity': 'السعة التصميمية',
        'battery.full_charge_capacity': 'سعة الشحن الكامل',
        'battery.capacity_ratio': 'السعة الكاملة / التصميمية',
        'battery.temperature': 'درجة الحرارة (رقم خام)',
        'battery.serial': 'سيريال البطارية',
        'backup.folder': 'مجلد النسخة الاحتياطية',
        'backup.device': 'الجهاز اللي جت منه النسخة',
        'backup.last_backup': 'وقت كتابة النسخة',
        'backup.encrypted': 'مشفّرة',
        'backup.snapshot_state': 'حالة النسخة (Status.plist)',
        'backup.listed': 'ملفات مذكورة في الفهرس',
        'backup.extracted': 'ملفات مسحوبة',
        'backup.index_in_memory': 'فهرس مفكوك في الذاكرة (بدون كتابة على القرص)',
        'backup.domain': 'النطاق',
        'backup.path': 'المسار في النسخة',
        'backup.bytes': 'الحجم',
        'backup.sha256': 'SHA-256',
        'backup.recorded_at': 'وقت الملف داخل النسخة',
        'backup.recorded_at': 'File time in the backup',
    },
}

SECTIONS = {
    'en': {'device': 'Device identity', 'pairing': 'Pairing state',
           'applications': 'Installed applications', 'storage': 'Storage',
           'battery': 'Battery and charging', 'backup': 'Local backup'},
    'ar': {'device': 'هوية الجهاز', 'pairing': 'حالة الاقتران',
           'applications': 'التطبيقات المثبتة', 'storage': 'التخزين',
           'battery': 'البطارية والشحن', 'backup': 'نسخة احتياطية محلية'},
}

OUT_OF_SCOPE = {
    'en': ('messages, call history and voicemail', 'photos, videos and other media',
           'contacts, calendars and notes', 'keychain items, passwords and account credentials',
           'iCloud or App Store account state',
           'activation state, SIM lock state and carrier records',
           'network traffic and location history'),
    'ar': ('الرسائل وسجل المكالمات والبريد الصوتي', 'الصور والفيديو والوسائط الأخرى',
           'جهات الاتصال والتقويم والملاحظات',
           'عناصر الكيشتين وكلمات المرور وبيانات حسابات',
           'حالة حساب iCloud أو App Store',
           'حالة التنشيط وقفل الشريحة وسجلات المشغّل',
           'حركة الشبكة وسجل المواقع'),
}

CSS = """
@page { size: A4; margin: 16mm 14mm }
* { box-sizing: border-box }
body { margin:0; background:#fff; color:#15131f; font-family:'Segoe UI','Noto Sans Arabic',
       'DejaVu Sans',sans-serif; font-size:10.5pt; line-height:1.6 }
.wrap { max-width: 190mm; margin: 0 auto; padding: 6mm 0 10mm }
h1 { font-size:20pt; margin:0 0 2mm; font-weight:700 }
.sub { color:#5a5470; font-size:10pt; margin:0 0 6mm }
h2 { font-size:13pt; margin:9mm 0 2mm; padding-bottom:1.4mm; border-bottom:1.2pt solid #6b3fbf }
h3 { font-size:11pt; margin:6mm 0 1.5mm }
table { width:100%; border-collapse:collapse; margin:2mm 0 0 }
th, td { padding:1.5mm 1.6mm; border-bottom:.6pt solid #e6e2ee; vertical-align:top; text-align:start }
th { background:#f7f5fb; color:#4a4460; font-weight:600; font-size:9pt }
td.mono, .mono { font-family:'DejaVu Sans Mono',monospace; font-size:8.4pt; overflow-wrap:anywhere;
                 direction:ltr; text-align:left }
.meta { display:grid; grid-template-columns:38mm 1fr; gap:.8mm 3mm; margin:0 0 4mm; font-size:9.6pt }
.meta dt { color:#5a5470 } .meta dd { margin:0; font-weight:600 }
.headline { border:1.2pt solid #6b3fbf; border-radius:2mm; padding:4mm 5mm; margin:0 0 4mm;
            background:#faf8fd }
.headline .row { display:grid; grid-template-columns:44mm 1fr; gap:2mm; padding:.9mm 0 }
.headline .k { color:#4a4460; font-weight:600; font-size:9.4pt }
.headline .v { font-weight:600 }
.partial { border:1.2pt solid #c8324a; background:#fdf2f3; color:#8c2230; border-radius:2mm;
           padding:3mm 4mm; margin:0 0 4mm; font-weight:600 }
.scope { border-inline-start:2.6pt solid #b9b1c9; padding:1mm 0 1mm 4mm; margin:3mm 0;
         color:#4a4460; font-size:9.6pt }
.pill { display:inline-block; font-size:8.4pt; padding:.3mm 2.2mm; border-radius:99px;
        font-weight:600; border:1px solid }
.pill-collected { background:#e9f5ef; color:#1d6b46; border-color:#bfe0cf }
.pill-not { background:#f4f2f8; color:#6a6380; border-color:#b9b1c9; border-style:dashed }
.pill-na { background:#fdf2f3; color:#8c2230; border-color:#f2c9cd }
.missing { color:#8c2230 }
.note { color:#5a5470; font-size:9pt }
.statement { font-size:9.6pt; margin:0 0 2mm; padding:2mm 3mm; background:#faf8fd;
             border-inline-start:2.2pt solid #6b3fbf }
pre { background:#faf8fd; border:1px solid #ece8f4; border-radius:2mm; padding:3mm;
      font-family:'DejaVu Sans Mono',monospace; font-size:8pt; line-height:1.45;
      white-space:pre-wrap; word-break:break-word; direction:ltr; text-align:left }
.foot { margin-top:8mm; border-top:.8pt solid #e6e2ee; padding-top:2.5mm; color:#7a7390;
        font-size:8.6pt; display:flex; justify-content:space-between }
ul { margin:1mm 0 2mm; padding-inline-start:6mm }
"""


def _t(language, key, **fields):
    table = TEXT.get(language) or TEXT['en']
    text = table.get(key) or TEXT['en'].get(key, key)
    if fields:
        try:
            text = text.format(**fields)
        except (KeyError, IndexError, ValueError):
            pass
    return text


def _label(language, key):
    table = LABELS.get(language) or LABELS['en']
    return table.get(key) or LABELS['en'].get(key) or key


def _reason(language, code):
    table = REASONS.get(language) or REASONS['en']
    return table.get(code) or REASONS['en'].get(code) or code


def _section_title(language, key):
    table = SECTIONS.get(language) or SECTIONS['en']
    return table.get(key) or SECTIONS['en'].get(key) or key


def state_word(language, state):
    return {'collected': _t(language, 'state_collected'),
            'not-available': _t(language, 'state_not_available'),
            'out-of-scope': _t(language, 'state_out_of_scope')}.get(
                state, _t(language, 'state_not_collected'))


def _pill(language, state):
    css = {'collected': 'pill-collected', 'not-available': 'pill-na',
           'out-of-scope': 'pill-not'}.get(state, 'pill-not')
    return '<span class="pill %s">%s</span>' % (css, html.escape(state_word(language, state)))


def _e(value):
    return html.escape('' if value is None else str(value))


def _bdi(value, direction='ltr'):
    """A value that is its own run: a timestamp, a hash or an identifier in an RTL sentence.

    Without the isolate, "2026-12-30T03:00:00+02:00" is laid out as a right-to-left sentence and
    a reader sees the seconds at one end and the year at the other.
    """
    return '<bdi dir="%s">%s</bdi>' % (direction, _e(value))


def summary(evidence, language='en'):
    """The plain sentences at the top: collected, not collected, never collected.

    Built from the sections, so the headline cannot disagree with the tables under it.
    """
    collected = []
    missing = []
    for section in evidence.order():
        title = _section_title(language, section.key)
        if section.state == model.COLLECTED:
            count = len(section.collected_fields())
            if section.table is not None:
                count = max(count, len(section.table.rows))
            collected.append('%s (%d)' % (title, count) if count else title)
        else:
            missing.append('%s: %s' % (title, _reason(language, section.reason or 'not-collected')))
    return {'collected': collected, 'missing': missing}


def _headline(evidence, language):
    parts = []
    facts = summary(evidence, language)
    collected = ('; '.join(facts['collected'])) or _t(language, 'nothing_collected')
    missing = ('; '.join(facts['missing'])) or _t(language, 'not_collected_none')
    parts.append('<div class="headline">')
    parts.append('<div class="row"><div class="k">%s</div><div class="v">%s</div></div>'
                 % (_e(_t(language, 'headline_collected')), _e(collected)))
    parts.append('<div class="row"><div class="k">%s</div><div class="v">%s</div></div>'
                 % (_e(_t(language, 'headline_not_collected')), _e(missing)))
    parts.append('<div class="row"><div class="k">%s</div><div class="v">%s</div></div>'
                 % (_e(_t(language, 'headline_never')), _e(', '.join(OUT_OF_SCOPE[language]))))
    parts.append('</div>')
    return ''.join(parts)


def _meta(evidence, language):
    device = evidence.device or {}
    # Each part is escaped here and joined, because the whole line is printed as markup: the
    # rows that carry a timestamp carry a <bdi> with them.
    device_line = ' · '.join(_e(part) for part in (
        str(device.get('model') or ''), str(device.get('serial') or ''),
        ('mode: %s' % device.get('mode')) if device.get('mode') else '') if part)
    rows = ((_t(language, 'case'), evidence.operator.case),
            (_t(language, 'operator'), evidence.operator.name),
            (_t(language, 'organisation'), evidence.operator.organisation),
            (_t(language, 'device_line'), device_line),
            (_t(language, 'collected_between'), '%s → %s' % (_bdi(evidence.started_at),
                                                             _bdi(evidence.finished_at))),
            (_t(language, 'generated'), _bdi(evidence.finished_at or evidence.started_at)),
            (_t(language, 'tool'), '%s %s' % (evidence.tool.get('name', ''),
                                              evidence.tool.get('version', ''))),
            (_t(language, 'format'), _bdi(evidence.tool.get('format', ''))),
            (_t(language, 'engine'), str(evidence.tool.get('engine_commit', '') or '—')),
            (_t(language, 'python'), '%s · %s' % (evidence.tool.get('python', ''),
                                                  evidence.tool.get('platform', ''))))
    out = ['<dl class="meta">']
    for key, value in rows:
        out.append('<dt>%s</dt><dd>%s</dd>' % (_e(key), value if value else '—'))
    out.append('</dl>')
    return ''.join(out)


def _fields_table(section, language):
    out = ['<table><tr><th style="width:38%%">%s</th><th>%s</th><th style="width:26%%">%s</th></tr>'
           % (_e(_t(language, 'field')), _e(_t(language, 'value')), _e(_t(language, 'source')))]
    for field_ in section.fields:
        if field_.collected():
            cell = '<bdi dir="auto">%s</bdi>' % _e(field_.value)
            if field_.detail:
                cell += '<div class="note">%s</div>' % _e(field_.detail)
        else:
            cell = ('<span class="missing">%s</span>'
                    % _e(_reason(language, field_.reason or 'not-collected')))
        out.append('<tr><td>%s</td><td>%s</td><td class="mono">%s</td></tr>'
                   % (_e(_label(language, field_.label)), cell, _e(field_.source)))
    out.append('</table>')
    return ''.join(out)


def _apps_table(section, language):
    table = section.table
    out = []
    if table is not None and table.rows:
        out.append('<table><tr><th>%s</th><th style="width:20%%">%s</th><th style="width:26%%">%s</th></tr>'
                   % (_e(_label(language, 'applications.bundle')),
                      _e(_label(language, 'applications.version')),
                      _e(_label(language, 'applications.name'))))
        for row in table.rows:
            out.append('<tr><td class="mono">%s</td><td class="mono">%s</td><td>%s</td></tr>'
                       % (_e(row[0]), _e(row[1] if len(row) > 1 else ''),
                          _e(row[2] if len(row) > 2 else '')))
        out.append('</table>')
        if table.reported_total is not None:
            out.append('<p class="note">%s</p>'
                       % _e(_t(language, 'apps_reported', total=table.reported_total)))
    elif section.state == model.COLLECTED:
        out.append('<p class="note">%s</p>' % _e(_t(language, 'no_rows')))
    return ''.join(out)


def _backup_table(section, language):
    """The pulled files. A row with no hash carries its reason, translated, not a bare code."""
    table = section.table
    out = ['<table><tr><th style="width:14%%">%s</th><th>%s</th><th style="width:10%%">%s</th>'
           '<th style="width:26%%">%s</th><th style="width:15%%">%s</th></tr>'
           % (_e(_label(language, 'backup.domain')), _e(_label(language, 'backup.path')),
              _e(_label(language, 'backup.bytes')), _e(_label(language, 'backup.sha256')),
              _e(_label(language, 'backup.recorded_at')))]
    for row in table.rows:
        last = row[3] if len(row) > 3 else ''
        cell = ('<span class="mono">%s</span>' % _e(last) if len(str(last)) == 64
                else '<span class="missing">%s</span>' % _e(_reason(language, str(last))))
        when = row[4] if len(row) > 4 else ''
        out.append('<tr><td class="mono">%s</td><td class="mono">%s</td><td class="mono">%s</td>'
                   '<td>%s</td><td class="mono">%s</td></tr>'
                   % (_e(row[0]), _e(row[1]), _e(row[2]), cell, _bdi(when) if when else ''))
    out.append('</table>')
    return ''.join(out)


def _section_block(section, language):
    out = ['<h2>%s %s</h2>' % (_e(_section_title(language, section.key)),
                               _pill(language, section.state))]
    if section.state != model.COLLECTED:
        out.append('<p class="missing">%s</p>'
                   % _e(_reason(language, section.reason or 'not-collected')))
    if section.fields:
        out.append(_fields_table(section, language))
    if section.key == 'applications':
        out.append(_apps_table(section, language))
    if section.key == 'backup' and section.table is not None and section.table.rows:
        out.append(_backup_table(section, language))
    for note in section.notes:
        out.append('<p class="note">%s</p>' % _e(note))
    return ''.join(out)


def _timeline_block(timeline, language):
    """The timeline as a table, with the sentence that says what it is and is not."""
    out = ['<h2>%s</h2>' % _e(_t(language, 'timeline')),
           '<p class="note">%s</p>' % _e(_t(language, 'timeline_intro'))]
    if not timeline.events:
        out.append('<p class="missing">%s</p>' % _e(_t(language, 'no_rows')))
        return ''.join(out)
    out.append('<table style="table-layout:fixed"><tr><th style="width:28%%">%s</th>'
               '<th style="width:18%%">%s</th><th>%s</th><th style="width:16%%">%s</th></tr>'
               % (_e(_t(language, 'timeline_time')), _e(_t(language, 'timeline_clock')),
                  _e(_t(language, 'timeline_what')), _e(_t(language, 'timeline_source'))))
    for event in timeline.events:
        what = _t(language, 'event_' + event.kind)
        if event.summary:
            what = '%s · %s' % (what, event.summary)
        out.append('<tr><td class="mono" style="font-size:7.4pt;white-space:nowrap">%s</td><td>%s</td><td>%s</td>'
                   '<td class="mono">%s</td></tr>'
                   % (_bdi(event.at), _e(_t(language, 'clock_' + event.clock.replace('-', '_'))),
                      _e(what), _e(event.artifact or event.section)))
    out.append('</table>')
    out.append('<p class="note">%s</p>' % _e(_t(language, 'timeline_file')))
    out.append('<p class="note">%s</p>' % _e(_t(language, 'content_off')))
    for note in timeline.notes:
        out.append('<p class="note">%s</p>' % _e(note))
    return ''.join(out)


def _artifacts_block(evidence, language, manifest_sha):
    out = ['<h2>%s</h2>' % _e(_t(language, 'artifacts')),
           '<p class="note">%s</p>' % _e(_t(language, 'artifacts_intro')),
           '<table><tr><th>%s</th><th style="width:11%%">%s</th><th style="width:10%%">%s</th>'
           '<th style="width:34%%">%s</th><th style="width:13%%">%s</th></tr>'
           % (_e(_t(language, 'artifact')), _e(_t(language, 'artifact_kind')),
              _e(_t(language, 'artifact_size')), _e(_t(language, 'artifact_hash')),
              _e(_t(language, 'artifact_when')))]
    for artifact in evidence.artifacts:
        out.append('<tr><td class="mono">%s</td><td>%s</td><td class="mono">%s</td>'
                   '<td class="mono">%s</td><td class="mono">%s</td></tr>'
                   % (_e(artifact.path), _e(artifact.kind), _e('{:,}'.format(artifact.byte_size)),
                      _e(artifact.sha256), _bdi(artifact.collected_at)))
    out.append('</table>')
    if manifest_sha:
        out.append('<p class="note">%s <span class="mono">%s</span></p>'
                   % (_e(_t(language, 'manifest_hash')), _e(manifest_sha)))
    out.append('<p class="note">%s</p>' % _e(_t(language, 'manifest_sidecar')))
    return ''.join(out)


def document(evidence, language='en', manifest=None, manifest_sha='', manifest_text='',
             timeline=None):
    """The whole report as one HTML string."""
    language = language if language in TEXT else 'en'
    direction = 'rtl' if language == 'ar' else 'ltr'
    parts = ['<!doctype html><html dir="%s" lang="%s"><head><meta charset="utf-8">'
             '<title>%s</title><style>%s</style></head><body><div class="wrap">'
             % (direction, language, _e(_t(language, 'title')), CSS)]
    parts.append('<h1>%s</h1><p class="sub">%s</p>' % (_e(_t(language, 'title')),
                                                       _e(_t(language, 'subtitle'))))
    if evidence.status != 'complete':
        parts.append('<div class="partial">%s — %s</div>'
                     % (_e(_t(language, 'headline_partial')),
                        _e(_t(language, 'partial_reason',
                              reason=_reason(language, evidence.status_reason or 'tool-failed')))))
    parts.append(_headline(evidence, language))
    parts.append(_meta(evidence, language))
    if evidence.operator.confirmed():
        parts.append('<h2>%s</h2><p class="note">%s</p><p class="statement">%s</p>'
                     % (_e(_t(language, 'ownership')),
                        _t(language, 'ownership_at',
                           when=_bdi(evidence.operator.confirmed_at)),
                        _bdi(evidence.operator.statement, 'auto')))
    for section in evidence.order():
        parts.append(_section_block(section, language))
    has_backup = any(section.key == 'backup' and section.state == model.COLLECTED
                     for section in evidence.sections)
    parts.append('<div class="scope">%s</div>'
                 % _e(_t(language, 'scope_intro_backup' if has_backup else 'scope_intro')))
    if timeline is not None:
        parts.append(_timeline_block(timeline, language))
    parts.append(_artifacts_block(evidence, language, manifest_sha))
    if manifest_text:
        parts.append('<h2>%s</h2><pre>%s</pre>' % (_e(_t(language, 'manifest_json')),
                                                   _e(manifest_text)))
    if evidence.notes:
        parts.append('<h2>%s</h2><ul>%s</ul>'
                     % (_e(_t(language, 'notes')),
                        ''.join('<li>%s</li>' % _e(note) for note in evidence.notes)))
    parts.append('<div class="foot"><span>%s</span><span>%s %s</span></div>'
                 % (_e(_t(language, 'footer', format=evidence.tool.get('format', ''))),
                    _e(_t(language, 'device_line')), _e(evidence.device.get('serial', '') or '—')))
    parts.append('</div></body></html>')
    return ''.join(parts)


def write(evidence, folder, language='en', manifest=None, manifest_sha='', manifest_text='',
          timeline=None):
    """Write `report.html` beside the evidence and hash it. Returns (path, sha256, bytes)."""
    folder = Path(folder)
    target = folder / 'report.html'
    data = document(evidence, language=language, manifest=manifest, manifest_sha=manifest_sha,
                    manifest_text=manifest_text, timeline=timeline).encode('utf-8')
    target.write_bytes(data)
    digest = hashlib.sha256(data).hexdigest()
    (folder / 'report.html.sha256').write_text('%s  report.html\n' % digest, encoding='utf-8')
    return str(target), digest, len(data)
