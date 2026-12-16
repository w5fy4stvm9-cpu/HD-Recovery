import json
from pathlib import Path

LANGS = ('ru', 'en', 'zh', 'ar', 'es', 'pt', 'vi')

# Russian source string -> the other six. The source column is the key itself.
NEW = {
 'Версия iOS': ('iOS version', 'iOS 版本', 'إصدار iOS', 'Versión de iOS', 'Versão do iOS', 'Phiên bản iOS'),
 'Сборка': ('Build', '构建版本', 'البنية', 'Compilación', 'Compilação', 'Bản dựng'),
 'Модель': ('Model', '型号', 'الطراز', 'Modelo', 'Modelo', 'Mẫu máy'),
 'Серийный номер': ('Serial number', '序列号', 'الرقم التسلسلي', 'Número de serie', 'Número de série', 'Số sê-ri'),
 'Не измерено': ('Not measured', '未测量', 'لم يُقس', 'No medido', 'Não medido', 'Chưa đo'),
 'Норма': ('Normal', '正常', 'طبيعي', 'Normal', 'Normal', 'Bình thường'),
 'Мало места': ('Low space', '空间不足', 'مساحة منخفضة', 'Poco espacio', 'Pouco espaço', 'Thiếu dung lượng'),
 'Сообщено телефоном': ('Reported by the phone', '手机已报告', 'أبلغ عنه الهاتف', 'Informado por el teléfono', 'Informado pelo telefone', 'Điện thoại đã báo'),
 'Не измеряется': ('Cannot be measured', '无法测量', 'لا يمكن قياسه', 'No se puede medir', 'Não pode ser medido', 'Không thể đo'),
 'Записал мастер': ('Recorded by the technician', '由技师记录', 'سجّله الفني', 'Registrado por el técnico', 'Registrado pelo técnico', 'Kỹ thuật viên ghi lại'),
 'Свободно': ('Free', '可用', 'متاح', 'Libre', 'Livre', 'Còn trống'),
 'Всего': ('Total', '总计', 'الإجمالي', 'Total', 'Total', 'Tổng'),
 'Заряд': ('Charge', '电量', 'الشحن', 'Carga', 'Carga', 'Mức pin'),
 'Ёмкость по проекту': ('Design capacity', '设计容量', 'السعة التصميمية', 'Capacidad de diseño', 'Capacidade de projeto', 'Dung lượng thiết kế'),
 'Максимальная ёмкость': ('Current max capacity', '当前最大容量', 'أقصى سعة حالية', 'Capacidad máxima actual', 'Capacidade máxima atual', 'Dung lượng tối đa hiện tại'),
 'Температура': ('Temperature', '温度', 'درجة الحرارة', 'Temperatura', 'Temperatura', 'Nhiệt độ'),
 'сырое значение': ('raw value', '原始值', 'القيمة الخام', 'valor bruto', 'valor bruto', 'giá trị thô'),
 'единицу телефон не называет': ('the phone does not state a unit', '手机未说明单位', 'الهاتف لا يذكر الوحدة', 'el teléfono no indica unidad', 'o telefone não indica unidade', 'điện thoại không nêu đơn vị'),
 'Отчёты о сбоях': ('Crash reports', '崩溃报告', 'تقارير الأعطال', 'Informes de fallos', 'Relatórios de falhas', 'Báo cáo sự cố'),
 'Число циклов': ('Charge cycles', '充电循环次数', 'عدد دورات الشحن', 'Ciclos de carga', 'Ciclos de carga', 'Số chu kỳ sạc'),
 'Напряжение': ('Voltage', '电压', 'الجهد', 'Voltaje', 'Tensão', 'Điện áp'),
 'Мгновенный ток': ('Instant current', '瞬时电流', 'التيار اللحظي', 'Corriente instantánea', 'Corrente instantânea', 'Dòng tức thời'),
 'Серийный номер панели': ('Panel serial number', '屏幕序列号', 'الرقم التسلسلي للشاشة', 'Número de serie del panel', 'Número de série do painel', 'Số sê-ri màn hình'),
 'Серийный номер модуля': ('Module serial number', '模组序列号', 'الرقم التسلسلي للوحدة', 'Número de serie del módulo', 'Número de série do módulo', 'Số sê-ri mô-đun'),
 'Основные сведения': ('Basic information', '基本信息', 'معلومات أساسية', 'Información básica', 'Informações básicas', 'Thông tin cơ bản'),
 'Состояние платы': ('Motherboard status', '主板状态', 'حالة اللوحة', 'Estado de la placa', 'Estado da placa', 'Trạng thái bo mạch'),
 'Накопитель': ('Storage', '存储', 'التخزين', 'Almacenamiento', 'Armazenamento', 'Bộ nhớ'),
 'Экран': ('Display', '屏幕', 'الشاشة', 'Pantalla', 'Tela', 'Màn hình'),
 'Аккумулятор': ('Battery', '电池', 'البطارية', 'Batería', 'Bateria', 'Pin'),
 'Журналы использования': ('Usage logs', '使用日志', 'سجلات الاستخدام', 'Registros de uso', 'Registros de uso', 'Nhật ký sử dụng'),
 'Пользователь': ('User', '用户', 'المستخدم', 'Usuario', 'Usuário', 'Người dùng'),
 'Статистика': ('Statistics', '统计', 'الإحصاءات', 'Estadísticas', 'Estatísticas', 'Thống kê'),
 'Прочее': ('Other', '其他', 'أخرى', 'Otros', 'Outros', 'Khác'),
 'Фронтальная камера': ('Front camera', '前置摄像头', 'الكاميرا الأمامية', 'Cámara frontal', 'Câmera frontal', 'Camera trước'),
 'Основная камера': ('Rear camera', '后置摄像头', 'الكاميرا الخلفية', 'Cámara trasera', 'Câmera traseira', 'Camera sau'),
 'Заводские значения': ('Factory values', '出厂值', 'القيم المصنعية', 'Valores de fábrica', 'Valores de fábrica', 'Giá trị nhà máy'),
 'Объём': ('Capacity', '容量', 'السعة', 'Capacidad', 'Capacidade', 'Dung lượng'),
 'Состояние аккумулятора': ('Battery status', '电池状态', 'حالة البطارية', 'Estado de la batería', 'Estado da bateria', 'Trạng thái pin'),
 'Данные пользователя': ('User data', '用户数据', 'بيانات المستخدم', 'Datos del usuario', 'Dados do usuário', 'Dữ liệu người dùng'),
 'Счётчики телефона': ('Phone counters', '手机计数器', 'عدّادات الهاتف', 'Contadores del teléfono', 'Contadores do telefone', 'Bộ đếm của máy'),
 'Телефон отказал во всём запросе MobileGestalt: iOS 17.4 и новее отвечает MobileGestaltDeprecated на любой ключ.': (
   'The phone refused the whole MobileGestalt request: iOS 17.4 and later answer MobileGestaltDeprecated to every key.',
   '手机拒绝了整个 MobileGestalt 请求：iOS 17.4 及更高版本对任何键都回答 MobileGestaltDeprecated。',
   'رفض الهاتف طلب MobileGestalt بأكمله: iOS 17.4 والأحدث يردّ MobileGestaltDeprecated على أي مفتاح.',
   'El teléfono rechazó toda la petición MobileGestalt: iOS 17.4 y posteriores responden MobileGestaltDeprecated a cualquier clave.',
   'O telefone recusou toda a solicitação MobileGestalt: iOS 17.4 e posteriores respondem MobileGestaltDeprecated a qualquer chave.',
   'Điện thoại từ chối toàn bộ yêu cầu MobileGestalt: iOS 17.4 trở lên trả lời MobileGestaltDeprecated cho mọi khóa.'),
 'Телефон ответил и не включил этот ключ.': (
   'The phone answered and did not include this key.',
   '手机已回应，但没有包含这个键。',
   'أجاب الهاتف ولم يتضمن هذا المفتاح.',
   'El teléfono respondió y no incluyó esta clave.',
   'O telefone respondeu e não incluiu esta chave.',
   'Điện thoại đã trả lời và không kèm khóa này.'),
 'Запрос не выполнился: {detail}': (
   'The request did not complete: {detail}',
   '请求未完成：{detail}',
   'لم يكتمل الطلب: {detail}',
   'La solicitud no se completó: {detail}',
   'A solicitação não foi concluída: {detail}',
   'Yêu cầu không hoàn tất: {detail}'),
 'Телефон для этой строки не читался.': (
   'No phone was read for this row.',
   '此项目未读取手机。',
   'لم تتم قراءة هاتف لهذا السطر.',
   'No se leyó ningún teléfono para esta fila.',
   'Nenhum telefone foi lido para esta linha.',
   'Chưa đọc điện thoại cho dòng này.'),
 'Телефон не сообщил: {list}.': (
   'The phone did not report: {list}.',
   '手机未报告：{list}。',
   'لم يبلّغ الهاتف عن: {list}.',
   'El teléfono no informó: {list}.',
   'O telefone não informou: {list}.',
   'Điện thoại không báo: {list}.'),
 'Телефон не сообщил число циклов.': (
   'The phone did not report its charge cycle count.',
   '手机未报告充电循环次数。',
   'لم يبلّغ الهاتف عن عدد دورات الشحن.',
   'El teléfono no informó sus ciclos de carga.',
   'O telefone não informou os ciclos de carga.',
   'Điện thoại không báo số chu kỳ sạc.'),
 'У релея диагностики нет домена пользовательских данных. Аккаунты и контакты читаются из локальной копии в разделе «Локальная копия».': (
   'The diagnostics relay has no user-data domain. Accounts and contacts are read from a local backup on the Local copy page.',
   '诊断服务没有用户数据域。账户和联系人从「本地备份」页面的本地备份读取。',
   'لا يوجد في مرحّل التشخيص نطاق لبيانات المستخدم. تُقرأ الحسابات وجهات الاتصال من نسخة محلية في صفحة «النسخة المحلية».',
   'El servicio de diagnóstico no tiene dominio de datos de usuario. Las cuentas y los contactos se leen de una copia local en la página Copia local.',
   'O serviço de diagnóstico não tem domínio de dados do usuário. Contas e contatos são lidos de um backup local na página Cópia local.',
   'Dịch vụ chẩn đoán không có miền dữ liệu người dùng. Tài khoản và danh bạ được đọc từ bản sao lưu cục bộ ở trang Sao lưu cục bộ.'),
 'Телефон не сообщил свои идентификаторы.': (
   'The phone did not report its identity.',
   '手机未报告其标识。',
   'لم يبلّغ الهاتف عن هويته.',
   'El teléfono no informó su identidad.',
   'O telefone não informou sua identidade.',
   'Điện thoại không báo thông tin nhận dạng.'),
 'Серийный номер платы читается на странице деталей, здесь он не читается.': (
   'The mainboard serial is read on the parts page; it is not read here.',
   '主板序列号在零件页面读取，此处不读取。',
   'يُقرأ الرقم التسلسلي للوحة في صفحة القطع، ولا يُقرأ هنا.',
   'El número de serie de la placa se lee en la página de piezas; aquí no se lee.',
   'O número de série da placa é lido na página de peças; aqui não é lido.',
   'Số sê-ri bo mạch được đọc ở trang linh kiện; ở đây không đọc.'),
 'Телефон не сообщил объём накопителя.': (
   'The phone did not report its storage size.',
   '手机未报告存储容量。',
   'لم يبلّغ الهاتف عن سعة التخزين.',
   'El teléfono no informó el tamaño de su almacenamiento.',
   'O telefone não informou o tamanho do armazenamento.',
   'Điện thoại không báo dung lượng bộ nhớ.'),
 'Телефон не сообщил данные аккумулятора.': (
   'The phone did not report battery data.',
   '手机未报告电池数据。',
   'لم يبلّغ الهاتف عن بيانات البطارية.',
   'El teléfono no informó datos de la batería.',
   'O telefone não informou dados da bateria.',
   'Điện thoại không báo dữ liệu pin.'),
 'Результат записывает мастер: эта программа его не измеряет и не выводит сама.': (
   'The technician records the result: this program does not measure it and does not produce it.',
   '结果由技师记录：本程序不测量也不自行给出结果。',
   'يسجّل الفني النتيجة: هذا البرنامج لا يقيسها ولا يصدرها.',
   'El técnico registra el resultado: este programa no lo mide ni lo produce.',
   'O técnico registra o resultado: este programa não o mede nem o produz.',
   'Kỹ thuật viên ghi kết quả: chương trình này không đo và không tự đưa ra kết quả.'),
 'По кабелю недоступно': (
   'Not available over the cable',
   '无法通过数据线读取',
   'غير متاح عبر الكابل',
   'No disponible por cable',
   'Não disponível pelo cabo',
   'Không đọc được qua cáp'),
 'Заводское значение хранится на NAND (SysCfg): его читают программатором или из дампа, по кабелю оно недоступно.': (
   'The factory value lives on the NAND (SysCfg): it is read with a programmer or from a dump, and is not available over the cable.',
   '出厂值存放在 NAND（SysCfg）中：需用编程器或从转储读取，无法通过数据线获取。',
   'القيمة المصنعية مخزّنة على NAND (SysCfg): تُقرأ ببرمجة مباشرة أو من نسخة مستخرجة، وغير متاحة عبر الكابل.',
   'El valor de fábrica está en la NAND (SysCfg): se lee con un programador o de un volcado, y no está disponible por cable.',
   'O valor de fábrica fica na NAND (SysCfg): é lido com um gravador ou de um dump, e não está disponível pelo cabo.',
   'Giá trị nhà máy nằm trên NAND (SysCfg): phải đọc bằng máy nạp hoặc từ bản dump, không đọc được qua cáp.'),
 'заряд': ('charge', '电量', 'الشحن', 'carga', 'carga', 'mức pin'),
 'ёмкость по проекту': ('design capacity', '设计容量', 'السعة التصميمية', 'capacidad de diseño', 'capacidade de projeto', 'dung lượng thiết kế'),
 'максимальную ёмкость': ('current max capacity', '当前最大容量', 'أقصى سعة حالية', 'capacidad máxima actual', 'capacidade máxima atual', 'dung lượng tối đa hiện tại'),
 'температуру': ('temperature', '温度', 'درجة الحرارة', 'temperatura', 'temperatura', 'nhiệt độ'),
}

path = Path('/tmp/hdrec/translations.json')
data = json.loads(path.read_text(encoding='utf-8'))
strings = data['strings']
added, kept = [], []
for key, values in NEW.items():
    if key in strings:
        kept.append(key)
        continue
    entry = {'ru': key}
    entry.update(dict(zip(LANGS[1:], values)))
    strings[key] = entry
    added.append(key)
path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
print('added', len(added), 'already present', len(kept))
print('added keys:', added)
print('kept keys:', kept)
