"""Turn his iPhone_Diagnostic_Communication_Layer workbook into the SysCfg map the page reads.

The workbook is the source of the page: `SysCfg_Component_Map` holds the twenty-one keys with
their documented meaning, type, likely UI field, evidence status and caveat, and this script
writes `data/syscfg_map.json` from it. Nothing here invents a capability, and the workbook's
own rules travel with the data so the page can print them rather than paraphrase them:

  * `Evidence_Rules` is the rule list: a visible number is not a Panic code, a button is not
    write capability, identity is not pairing, pairing is not authentication;
  * `Purple_Mode_Evidence` carries the Allowed Wording and the Do Not Say columns, which bind
    every line the page shows;
  * `Capability_Matrix` is the component grid, and a `?` there is carried as unknown, never as
    a yes or a no.

The Russian and Arabic columns of the per-key text are written here, beside the file's own
English, because the page is read in those two languages; the workbook's wording is kept for
the phrases it binds (see `allowed_wording` and `do_not_say` in the output).

Run: python3 tools/build_syscfg_map.py
"""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

try:
    import pandas as pd
except ImportError:                                     # the shipped data is already built
    pd = None

BASE = Path(__file__).resolve().parent.parent
SOURCE = BASE / 'tools' / 'nand_source' / 'iPhone_Diagnostic_Communication_Layer_v5_PURPLE_DIAG.xlsx'
OUT = BASE / 'data' / 'syscfg_map.json'

# The per-key text in the two languages the page is read in. The key is the SysCfg key; the
# English comes from the workbook itself and is never overridden here.
TEXT = {
    'SrNm': ('سيريال الجهاز', 'Серийный номер устройства',
             'وجود المفتاح مش دليل إن الأداة بتقراه مباشرة',
             'Наличие ключа не доказывает, что инструмент читает его напрямую'),
    'MLB#': ('سيريال اللوحة الأم', 'Серийный номер основной платы',
             'مصدر القيمة في الواجهة لسه محتاج تتبع', 'Источник значения в интерфейсе ещё требует трассировки'),
    'Batt': ('سيريال البطارية', 'Серийный номер аккумулятора',
             'السيريال مش دليل توثيق', 'Серийный номер не доказывает аутентификацию'),
    'BCMS': ('سيريال كاميرا الخلفية', 'Серийный номер тыловой камеры',
             'ممكن يختلف جيل الكاميرا', 'Поколение камеры может отличаться'),
    'BCMB': ('بيانات بورد كاميرا الخلفية', 'Данные платы тыловой камеры',
             'بيانات البورد مش بالضرورة بيانات ربط', 'Данные платы не обязательно данные сопряжения'),
    'FCMS': ('سيريال كاميرا الأمامية', 'Серийный номер фронтальной камеры',
             'مش زي توثيق Face ID', 'Не равно аутентификации Face ID'),
    'FCMB': ('بيانات بورد كاميرا الأمامية', 'Данные платы фронтальной камеры',
             'بيانات البورد مش بالضرورة بيانات ربط', 'Данные платы не обязательно данные сопряжения'),
    'LCM#': ('سيريال الشاشة', 'Серийный номер дисплея',
             'ما تفترضش طريقة الترميز', 'Не предполагайте точную кодировку'),
    'MtSN': ('سيريال اللمس المتعدد', 'Серийный номер мультитача',
             'هوية اللمس ممكن تختلف عن هوية الشاشة', 'Идентичность тача может отличаться от дисплея'),
    'BMac': ('عنوان بلوتوث', 'MAC-адрес Bluetooth',
             'عنوان MAC مش ربط ولا توثيق', 'MAC-адрес не сопряжение и не аутентификация'),
    'WMac': ('عنوان واي فاي', 'MAC-адрес Wi-Fi',
             'عنوان MAC مش ربط ولا توثيق', 'MAC-адрес не сопряжение и не аутентификация'),
    'EMac': ('عنوان إيثرنت', 'MAC-адрес Ethernet',
             'ممكن ما يظهرش في واجهة تليفون معين', 'Может не иметь смысла в интерфейсе конкретного iPhone'),
    'CGSp': ('نوع الزجاج', 'Тип стекла',
             'بيانات تكوين، مش ربط أمني في حد ذاتها', 'Данные конфигурации, а не сопряжение'),
    'CLCG': ('لون الزجاج', 'Цвет стекла', 'شكل وتكوين', 'Внешний вид и конфигурация'),
    'CLHS': ('لون الهيكل', 'Цвет корпуса', 'شكل وتكوين', 'Внешний вид и конфигурация'),
    'Regn': ('كود المنطقة', 'Код региона', 'المنطقة بيانات تكوين', 'Регион — данные конфигурации'),
    'Mod#': ('رقم الطراز', 'Номер модели', 'مش كود Panic', 'Не код паники'),
    'RMd#': ('رقم الطراز التنظيمي', 'Нормативный номер модели', 'مش كود Panic', 'Не код паники'),
    'NSrN': ('سيريال Touch ID', 'Серийный номер Touch ID',
             'XR فيه Face ID، فالمفتاح ممكن يكون مش موجود أو مالوش لازمة',
             'В XR Face ID, поэтому ключа может не быть или он не нужен'),
    'NvSn': ('سيريال SandDollar', 'Серийный номер SandDollar',
             'وجوده بيعتمد على جيل الجهاز', 'Наличие зависит от поколения устройства'),
}

TYPE_TEXT = {
    'String': ('نص', 'Строка'),
    'Data': ('بيانات', 'Данные'),
    'Data??': ('بيانات (النوع غير مؤكد)', 'Данные (тип не подтверждён)'),
    'Hex-encoded string': ('نص سداسي', 'Строка в hex'),
}

STATUS_TEXT = {
    'Direct documented mapping': ('مطابقة موثقة مباشرة', 'Прямое документированное соответствие'),
    'Documented but type marked uncertain': ('موثق والنوع غير مؤكد', 'Документировано, тип не подтверждён'),
}


# The UI field a key corresponds to, in the two languages the page is read in. The English
# comes from the workbook.
FIELD_TEXT = {
    'Serial Number / Device': ('سيريال الجهاز', 'Серийный номер устройства'),
    'Logicboard': ('اللوحة الأم', 'Основная плата'),
    'Battery': ('البطارية', 'Аккумулятор'),
    'Back Camera': ('كاميرا الخلفية', 'Тыловая камера'),
    'Front Camera': ('كاميرا الأمامية', 'Фронтальная камера'),
    'Display': ('الشاشة', 'Дисплей'),
    'Multitouch': ('اللمس', 'Мультитач'),
    'Bluetooth': ('بلوتوث', 'Bluetooth'),
    'Wi-Fi': ('واي فاي', 'Wi-Fi'),
    'Ethernet / board': ('إيثرنت / اللوحة', 'Ethernet / плата'),
    'Coverglass': ('الزجاج', 'Стекло'),
    'Housing': ('الهيكل', 'Корпус'),
    'Region': ('المنطقة', 'Регион'),
    'Model': ('الطراز', 'Модель'),
    'Regulatory Model': ('الطراز التنظيمي', 'Нормативная модель'),
    'Touch ID on supported devices': ('Touch ID على الأجهزة اللي بتدعمه', 'Touch ID на поддерживаемых'),
    'SandDollar': ('SandDollar', 'SandDollar'),
}

def text(value):
    value = '' if value is None else str(value).strip()
    return None if value in ('', 'nan', 'None') else value


def sheet(frame, header_row=0):
    """The rows of a sheet as dicts keyed by its header row."""
    head = [text(v) or '' for v in frame.iloc[header_row].tolist()]
    rows = []
    for index in range(header_row + 1, len(frame)):
        cells = [text(v) for v in frame.iloc[index].tolist()]
        if not any(cells):
            continue
        rows.append({head[i] if i < len(head) else str(i): cells[i]
                     for i in range(len(cells)) if i < len(head) and head[i]})
    return rows


def build(path=SOURCE):
    book = pd.ExcelFile(path)
    keys = []
    for row in sheet(pd.read_excel(book, sheet_name='SysCfg_Component_Map', header=None)):
        key = row.get('SysCfg Key')
        if not key:
            continue
        ar, ru, ar_caveat, ru_caveat = TEXT.get(key, ('', '', '', ''))
        kind = row.get('Type') or ''
        status = row.get('Evidence Status') or ''
        keys.append({
            'key': key,
            'meaning': row.get('Documented Meaning'),
            'meaning_ar': ar or None,
            'meaning_ru': ru or None,
            'type': kind,
            'type_ar': TYPE_TEXT.get(kind, ('', ''))[0] or None,
            'type_ru': TYPE_TEXT.get(kind, ('', ''))[1] or None,
            'field': row.get('Likely UI Field / Component'),
            'field_ar': FIELD_TEXT.get(row.get('Likely UI Field / Component') or '', ('', ''))[0] or None,
            'field_ru': FIELD_TEXT.get(row.get('Likely UI Field / Component') or '', ('', ''))[1] or None,
            'status': status,
            'status_ar': STATUS_TEXT.get(status, ('', ''))[0] or None,
            'status_ru': STATUS_TEXT.get(status, ('', ''))[1] or None,
            'caveat': row.get('Important Caveat'),
            'caveat_ar': ar_caveat or None,
            'caveat_ru': ru_caveat or None,
        })

    rules = [{'rule': row.get('Rule'), 'decision': row.get('Decision')}
             for row in sheet(pd.read_excel(book, sheet_name='Evidence_Rules', header=None))]

    capability = []
    for row in sheet(pd.read_excel(book, sheet_name='Capability_Matrix', header=None)):
        component = row.get('Component')
        if not component:
            continue
        capability.append({
            'component': component,
            'identity': row.get('Identity Read'),
            'raw': row.get('Raw Data Read'),
            'calibration': row.get('Calibration Read'),
            'auth': row.get('Auth Status'),
            'pairing': row.get('Pairing Status'),
            'write': row.get('Write Capability'),
            'test': row.get('Diagnostic Test'),
        })

    allowed, forbidden = [], []
    for row in sheet(pd.read_excel(book, sheet_name='Purple_Mode_Evidence', header=None)):
        if row.get('Allowed Wording'):
            allowed.append({'claim': row.get('Claim'), 'wording': row.get('Allowed Wording')})
        if row.get('Do Not Say'):
            forbidden.append({'claim': row.get('Claim'), 'phrase': row.get('Do Not Say')})

    boot = []
    for row in sheet(pd.read_excel(book, sheet_name='Purple_Diag_Boot_Evidence', header=None)):
        if row.get('Field'):
            boot.append({'field': row.get('Field'), 'value': row.get('Value'),
                         'status': row.get('Status')})

    return {
        'meta': {
            'schema': 'syscfg-map/1',
            'source_file': SOURCE.name,
            'source_sheet': 'SysCfg_Component_Map',
            'generated': datetime.now(timezone.utc).astimezone().isoformat(timespec='seconds'),
            'key_count': len(keys),
            'uncertain_types': [row['key'] for row in keys if '??' in (row['type'] or '')],
            # The boundary the workbook itself states: one device, and it says so in
            # Purple_Mode_Evidence. Nothing on the page may widen it.
            'evidence_device': 'iPhone12,1 / CPID 8030',
            'excluded': 'A12/A13 BETA',
            'notes': [
                'Identity is not authentication; a serial is not pairing.',
                'A button is not write capability, and a ? is not a yes or a no.',
                'The boot evidence is one device and is not generalised to others.',
            ],
        },
        'keys': keys,
        'rules': rules,
        'capability': capability,
        'allowed_wording': allowed,
        'do_not_say': forbidden,
        'boot_evidence': boot,
    }


def main():
    if pd is None:
        print('pandas is needed to rebuild the map from the workbook', file=sys.stderr)
        return 2
    if not SOURCE.is_file():
        print('the workbook is missing: ' + str(SOURCE), file=sys.stderr)
        return 2
    data = build()
    OUT.write_text(json.dumps(data, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    print('keys %d  rules %d  capability %d  boot %d' % (
        data['meta']['key_count'], len(data['rules']), len(data['capability']),
        len(data['boot_evidence'])))
    print('uncertain types: ' + ', '.join(data['meta']['uncertain_types']))
    print('written ' + str(OUT) + '  ' + str(OUT.stat().st_size) + ' bytes')
    return 0


if __name__ == '__main__':
    sys.exit(main())
