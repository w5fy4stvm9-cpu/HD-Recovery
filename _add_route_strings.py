"""Add the route's strings to the catalogue, in every language the app offers.

The app's rule is that the Russian source text is the key and every other declared language
carries a value, so a new sentence without its translations fails the build. This script is the
one place those sentences were added, and running it twice changes nothing.
"""
import json
from pathlib import Path

CATALOG = Path(__file__).resolve().parent / 'translations.json'

STRINGS = {
    'Запуск эксплойта': {
        'en': 'Run the exploit', 'zh': '运行漏洞利用', 'ar': 'تشغيل الاستغلال',
        'es': 'Ejecutar el exploit', 'pt': 'Executar o exploit', 'vi': 'Chạy khai thác'},
    'Проверка, что загрузчик открыт': {
        'en': 'Check that the bootloader is open', 'zh': '检查引导程序是否已打开',
        'ar': 'التحقق من أن محمّل الإقلاع مفتوح',
        'es': 'Comprobar que el gestor de arranque está abierto',
        'pt': 'Verificar que o gerenciador de inicialização está aberto',
        'vi': 'Kiểm tra bộ nạp khởi động đã mở'},
    'Отправка файла': {
        'en': 'Send the file', 'zh': '发送文件', 'ar': 'إرسال الملف',
        'es': 'Enviar el archivo', 'pt': 'Enviar o arquivo', 'vi': 'Gửi tệp'},
    'Команда iBoot': {
        'en': 'iBoot command', 'zh': 'iBoot 命令', 'ar': 'أمر iBoot',
        'es': 'Comando de iBoot', 'pt': 'Comando do iBoot', 'vi': 'Lệnh iBoot'},
    'Пауза': {
        'en': 'Wait', 'zh': '暂停', 'ar': 'انتظار', 'es': 'Espera', 'pt': 'Espera', 'vi': 'Chờ'},
    'Устройство объявило: {marker}': {
        'en': 'The device announced: {marker}', 'zh': '设备声明：{marker}',
        'ar': 'الجهاز أعلن: {marker}', 'es': 'El dispositivo anunció: {marker}',
        'pt': 'O dispositivo anunciou: {marker}', 'vi': 'Thiết bị thông báo: {marker}'},
    'Устройство не объявило об открытии загрузчика после эксплойта: {why}': {
        'en': 'The device did not announce an open bootloader after the exploit: {why}',
        'zh': '漏洞利用后设备未声明引导程序已打开：{why}',
        'ar': 'الجهاز لم يعلن فتح محمّل الإقلاع بعد الاستغلال: {why}',
        'es': 'El dispositivo no anunció un gestor de arranque abierto tras el exploit: {why}',
        'pt': 'O dispositivo não anunciou um gerenciador de inicialização aberto após o exploit: {why}',
        'vi': 'Thiết bị không thông báo bộ nạp khởi động đã mở sau khi khai thác: {why}'},
    'Для этого маршрута телефон должен быть в DFU (чёрный экран), а он в режиме {mode}.': {
        'en': 'This route needs the phone in DFU (black screen); it is in {mode}.',
        'zh': '此路径需要手机处于 DFU（黑屏），当前为 {mode}。',
        'ar': 'هذا المسار يحتاج الهاتف في وضع DFU (شاشة سوداء)، وهو الآن في وضع {mode}.',
        'es': 'Esta ruta necesita el teléfono en DFU (pantalla negra); está en {mode}.',
        'pt': 'Esta rota precisa do telefone em DFU (tela preta); ele está em {mode}.',
        'vi': 'Đường này cần điện thoại ở DFU (màn hình đen); máy đang ở {mode}.'},
    'Этого чипа нет в маршруте: {cpid}.': {
        'en': 'This chip is not in the route: {cpid}.', 'zh': '此芯片不在此路径中：{cpid}。',
        'ar': 'هذه الشريحة ليست في المسار: {cpid}.', 'es': 'Este chip no está en la ruta: {cpid}.',
        'pt': 'Este chip não está na rota: {cpid}.', 'vi': 'Chip này không thuộc đường này: {cpid}.'},
    '{chip} требует плату: USB-стек этого чипа не открывается драйвером компьютера.': {
        'en': "{chip} needs a board: the computer's driver cannot open this chip's USB stack.",
        'zh': '{chip} 需要一块板：电脑驱动无法打开该芯片的 USB 栈。',
        'ar': '{chip} يحتاج لوحة: تعريف الكمبيوتر لا يستطيع فتح USB هذه الشريحة.',
        'es': '{chip} necesita una placa: el controlador del ordenador no puede abrir el USB de este chip.',
        'pt': '{chip} precisa de uma placa: o driver do computador não abre o USB deste chip.',
        'vi': '{chip} cần một bo mạch: trình điều khiển máy tính không mở được USB của chip này.'},
    '{chip} не открывается checkm8: нужна плата RP2350, это отдельное решение.': {
        'en': '{chip} is not opened by checkm8: it needs an RP2350 board, which is a separate decision.',
        'zh': '{chip} 无法用 checkm8 打开：需要 RP2350 板，这是另一个决定。',
        'ar': '{chip} لا يُفتح بـcheckm8: يحتاج لوحة RP2350، وهذا قرار منفصل.',
        'es': '{chip} no lo abre checkm8: necesita una placa RP2350, que es otra decisión.',
        'pt': '{chip} não é aberto pelo checkm8: precisa de uma placa RP2350, que é outra decisão.',
        'vi': '{chip} không được checkm8 mở: cần bo RP2350, đó là quyết định riêng.'},
    'Чип {cpid} неизвестен: маршрут не может сказать, открывается он или нет.': {
        'en': 'Chip {cpid} is unknown: the route cannot say whether it opens or not.',
        'zh': '芯片 {cpid} 未知：此路径无法判断它能否被打开。',
        'ar': 'الشريحة {cpid} غير معروفة: المسار لا يستطيع أن يقول إن كانت تُفتح أم لا.',
        'es': 'El chip {cpid} es desconocido: la ruta no puede decir si se abre o no.',
        'pt': 'O chip {cpid} é desconhecido: a rota não pode dizer se abre ou não.',
        'vi': 'Chip {cpid} chưa biết: đường này không thể nói nó có mở được hay không.'},
    'Не хватает файлов: {names}.': {
        'en': 'Missing files: {names}.', 'zh': '缺少文件：{names}。', 'ar': 'ملفات ناقصة: {names}.',
        'es': 'Faltan archivos: {names}.', 'pt': 'Faltam arquivos: {names}.', 'vi': 'Thiếu tệp: {names}.'},
    '{name}: ожидался {wanted}, а в файле {found}.': {
        'en': '{name}: expected {wanted}, the file is {found}.', 'zh': '{name}：期望 {wanted}，文件是 {found}。',
        'ar': '{name}: المتوقع {wanted}، والملف {found}.', 'es': '{name}: se esperaba {wanted} y el archivo es {found}.',
        'pt': '{name}: esperado {wanted}, o arquivo é {found}.', 'vi': '{name}: cần {wanted}, tệp là {found}.'},
    '{name}: в файле нет типа IMG4, это не образ загрузки.': {
        'en': '{name}: the file declares no IMG4 type, so it is not a boot image.',
        'zh': '{name}：文件没有 IMG4 类型，不是引导镜像。',
        'ar': '{name}: الملف بلا نوع IMG4، فهو ليس صورة إقلاع.',
        'es': '{name}: el archivo no declara tipo IMG4, no es una imagen de arranque.',
        'pt': '{name}: o arquivo não declara tipo IMG4, não é uma imagem de inicialização.',
        'vi': '{name}: tệp không có kiểu IMG4, đây không phải ảnh khởi động.'},
    'Шаг {n} не выполнен: {why}': {
        'en': 'Step {n} failed: {why}', 'zh': '第 {n} 步失败：{why}', 'ar': 'الخطوة {n} لم تُنفّذ: {why}',
        'es': 'El paso {n} falló: {why}', 'pt': 'A etapa {n} falhou: {why}', 'vi': 'Bước {n} thất bại: {why}'},
    'Все шаги выполнены.': {
        'en': 'Every step ran.', 'zh': '所有步骤已完成。', 'ar': 'كل الخطوات نُفّذت.',
        'es': 'Se ejecutaron todos los pasos.', 'pt': 'Todas as etapas foram executadas.',
        'vi': 'Mọi bước đã chạy.'},
    'Эксплойт запускается с компьютера; A5 и A6 в этот маршрут не входят.': {
        'en': 'The exploit runs from the computer; A5 and A6 are not part of this route.',
        'zh': '漏洞利用从电脑运行；A5 和 A6 不在此路径内。',
        'ar': 'الاستغلال يعمل من الكمبيوتر؛ A5 وA6 ليسا في هذا المسار.',
        'es': 'El exploit se ejecuta desde el ordenador; A5 y A6 no forman parte de esta ruta.',
        'pt': 'O exploit roda do computador; A5 e A6 não fazem parte desta rota.',
        'vi': 'Khai thác chạy từ máy tính; A5 và A6 không thuộc đường này.'},
    'Драйвер DFU-устройства должен быть WinUSB или libusbK, иначе эксплойт не откроет устройство.': {
        'en': 'The DFU device must be bound to WinUSB or libusbK, or the exploit cannot open it.',
        'zh': 'DFU 设备必须绑定 WinUSB 或 libusbK，否则漏洞利用无法打开它。',
        'ar': 'يجب ربط جهاز DFU بـWinUSB أو libusbK، وإلا لن يفتحه الاستغلال.',
        'es': 'El dispositivo DFU debe usar WinUSB o libusbK, o el exploit no podrá abrirlo.',
        'pt': 'O dispositivo DFU precisa estar em WinUSB ou libusbK, senão o exploit não o abre.',
        'vi': 'Thiết bị DFU phải dùng WinUSB hoặc libusbK, nếu không khai thác không mở được.'},
    'Порт USB 2.0: на порту только USB 3 эксплойт часто не успевает.': {
        'en': 'A USB 2.0 port: on a USB 3-only port the exploit often misses its window.',
        'zh': 'USB 2.0 端口：在只有 USB 3 的端口上，漏洞利用常常来不及。',
        'ar': 'منفذ USB 2.0: على منفذ USB 3 فقط غالباً لا يلحق الاستغلال.',
        'es': 'Un puerto USB 2.0: en un puerto solo USB 3 el exploit suele llegar tarde.',
        'pt': 'Uma porta USB 2.0: numa porta só USB 3 o exploit costuma perder a janela.',
        'vi': 'Cổng USB 2.0: trên cổng chỉ có USB 3, khai thác thường không kịp.'},
    'Подпись не проверяется, потому что загрузчик открыт; манифест перенесён из тикета как есть.': {
        'en': 'The signature is not checked because the bootloader is open; the manifest is carried from the ticket as it is.',
        'zh': '因为引导程序已打开，签名不被检查；清单从票据原样带入。',
        'ar': 'التوقيع لا يُفحص لأن محمّل الإقلاع مفتوح؛ والمانيفست يُنقل من التذكرة كما هو.',
        'es': 'La firma no se comprueba porque el gestor de arranque está abierto; el manifiesto se toma del ticket tal cual.',
        'pt': 'A assinatura não é verificada porque o gerenciador de inicialização está aberto; o manifesto vem do ticket como está.',
        'vi': 'Chữ ký không được kiểm vì bộ nạp khởi động đã mở; manifest được lấy nguyên từ ticket.'},
    'Сборка требует телефон в DFU: ключ для iBSS и iBEC есть только у него.': {
        'en': 'The build needs the phone in DFU: only it holds the key for iBSS and iBEC.',
        'zh': '构建需要手机处于 DFU：只有手机才有 iBSS 和 iBEC 的密钥。',
        'ar': 'البناء يحتاج الهاتف في DFU: مفتاح iBSS وiBEC موجود فيه وحده.',
        'es': 'La compilación necesita el teléfono en DFU: solo él tiene la clave de iBSS e iBEC.',
        'pt': 'A montagem precisa do telefone em DFU: só ele tem a chave do iBSS e do iBEC.',
        'vi': 'Bản dựng cần điện thoại ở DFU: chỉ máy mới có khóa cho iBSS và iBEC.'},
    'Набор патчей привязан к чипу и сборке; новый iOS требует нового набора и проверки на телефоне.': {
        'en': 'A patch set belongs to one chip and one build; a new iOS needs a new set and a check on a phone.',
        'zh': '补丁集对应特定芯片和特定构建；新的 iOS 需要新的补丁集并在手机上验证。',
        'ar': 'مجموعة التصحيحات مرتبطة بشريحة وبناء معيّنين؛ وiOS جديد يحتاج مجموعة جديدة وتجربة على هاتف.',
        'es': 'Un conjunto de parches es de un chip y una compilación; un iOS nuevo necesita otro conjunto y una prueba en un teléfono.',
        'pt': 'Um conjunto de patches pertence a um chip e uma compilação; um iOS novo exige outro conjunto e teste num telefone.',
        'vi': 'Bộ bản vá gắn với một chip và một bản dựng; iOS mới cần bộ mới và kiểm tra trên máy thật.'},
    'Без базового образа в образе только полезная нагрузка: файловая система верная, но загружаться телефону в ней не с чего.': {
        'en': 'Without a base image the image holds only the payload: the file system is valid, but there is nothing in it for a phone to boot.',
        'zh': '没有基础镜像时，镜像里只有负载：文件系统有效，但手机没有可引导的内容。',
        'ar': 'بدون صورة أساس لا يحمل الملف إلا الحمولة: نظام الملفات سليم، لكن لا شيء فيه يُقلع منه الهاتف.',
        'es': 'Sin imagen base, la imagen solo lleva la carga: el sistema de archivos es válido, pero el teléfono no tiene de dónde arrancar.',
        'pt': 'Sem imagem base, a imagem leva só o payload: o sistema de arquivos é válido, mas o telefone não tem de onde inicializar.',
        'vi': 'Không có ảnh gốc, ảnh chỉ chứa phần bổ sung: hệ thống tệp hợp lệ nhưng điện thoại không có gì để khởi động.'},
    'В базовом образе есть то, что эта сборка не переносит; список в поле unsupported.': {
        'en': 'The base image holds things this build does not carry; the list is in the unsupported field.',
        'zh': '基础镜像里有此构建不携带的内容；清单在 unsupported 字段。',
        'ar': 'في الصورة الأساس أشياء لا ينقلها هذا البناء؛ القائمة في الحقل unsupported.',
        'es': 'La imagen base contiene cosas que esta compilación no traslada; la lista está en el campo unsupported.',
        'pt': 'A imagem base tem coisas que esta montagem não leva; a lista está no campo unsupported.',
        'vi': 'Ảnh gốc có những thứ bản dựng này không mang theo; danh sách ở trường unsupported.'},
    'iBSS и iBEC зашифрованы ключом, который есть только у телефона: подключите телефон в DFU, откройте загрузчик и повторите сборку.': {
        'en': 'iBSS and iBEC are encrypted with a key only the phone holds: connect it in DFU, open the bootloader and build again.',
        'zh': 'iBSS 和 iBEC 用只有手机持有的密钥加密：请将手机接入 DFU、打开引导程序后重新构建。',
        'ar': 'iBSS وiBEC مشفّران بمفتاح لا يوجد إلا في الهاتف: صل الهاتف في DFU وافتح محمّل الإقلاع ثم أعد البناء.',
        'es': 'iBSS e iBEC están cifrados con una clave que solo tiene el teléfono: conéctalo en DFU, abre el gestor de arranque y vuelve a compilar.',
        'pt': 'iBSS e iBEC são cifrados com uma chave que só o telefone tem: conecte-o em DFU, abra o gerenciador de inicialização e monte de novo.',
        'vi': 'iBSS và iBEC được mã hóa bằng khóa chỉ máy mới có: cắm máy ở DFU, mở bộ nạp khởi động rồi dựng lại.'},
    'Нет набора патчей для этой сборки и нет установленного патчера: без патча подписи iBSS не примет iBEC.': {
        'en': 'There is no patch set for this build and no installed patcher: without the signature patch iBSS will not accept iBEC.',
        'zh': '此构建没有补丁集，也没有已安装的补丁工具：不打签名补丁，iBSS 不会接受 iBEC。',
        'ar': 'لا توجد مجموعة تصحيحات لهذا البناء ولا باتشر مثبّت: بدون تصحيح التوقيع لن يقبل iBSS الـiBEC.',
        'es': 'No hay conjunto de parches para esta compilación ni parcheador instalado: sin el parche de firma, iBSS no aceptará iBEC.',
        'pt': 'Não há conjunto de patches para esta compilação nem patcher instalado: sem o patch de assinatura, o iBSS não aceita o iBEC.',
        'vi': 'Không có bộ bản vá cho bản dựng này và không có công cụ vá: thiếu bản vá chữ ký, iBSS sẽ không nhận iBEC.'},
    'Образ не HFS+: с iOS 16.1 рамдиск стал APFS, и записать такой образ эта сборка не умеет. Возьмите образ 16.0 или раньше.': {
        'en': 'The image is not HFS+: from iOS 16.1 the ramdisk is APFS, and this build cannot write one. Use a 16.0 image or earlier.',
        'zh': '镜像不是 HFS+：从 iOS 16.1 起 ramdisk 是 APFS，此构建无法写入。请使用 16.0 或更早的镜像。',
        'ar': 'الصورة ليست HFS+: من iOS 16.1 صار الرام ديسك APFS، وهذا البناء لا يكتبه. استخدم صورة 16.0 أو أقدم.',
        'es': 'La imagen no es HFS+: desde iOS 16.1 el ramdisk es APFS y esta compilación no sabe escribirlo. Use una imagen 16.0 o anterior.',
        'pt': 'A imagem não é HFS+: desde o iOS 16.1 o ramdisk é APFS e esta montagem não sabe gravá-lo. Use uma imagem 16.0 ou anterior.',
        'vi': 'Ảnh không phải HFS+: từ iOS 16.1 ramdisk là APFS và bản dựng này không ghi được. Dùng ảnh 16.0 hoặc cũ hơn.'},
    'файл сжат системой (decmpfs): этот сборщик такие файлы не распаковывает': {
        'en': 'the file is compressed by the system (decmpfs): this builder does not decompress those',
        'zh': '文件被系统压缩（decmpfs）：此构建器不解压这类文件',
        'ar': 'الملف مضغوط بالنظام (decmpfs): هذا الباني لا يفكّ ضغط هذه الملفات',
        'es': 'el archivo está comprimido por el sistema (decmpfs): este constructor no los descomprime',
        'pt': 'o arquivo é comprimido pelo sistema (decmpfs): este construtor não descompacta esses',
        'vi': 'tệp bị hệ thống nén (decmpfs): công cụ này không giải nén loại đó'},
    'жёсткая ссылка: сборщик не воспроизводит общие inode': {
        'en': 'hard link: the builder does not reproduce shared inodes',
        'zh': '硬链接：构建器不复现共享 inode',
        'ar': 'رابط صلب: الباني لا يعيد إنتاج inode مشترك',
        'es': 'enlace duro: el constructor no reproduce inodos compartidos',
        'pt': 'link físico: o construtor não reproduz inodes compartilhados',
        'vi': 'liên kết cứng: công cụ không tái tạo inode dùng chung'},
    'файл разложен больше чем на восемь экстентов': {
        'en': 'the file is spread over more than eight extents',
        'zh': '文件分布在超过八个区段上',
        'ar': 'الملف موزّع على أكثر من ثمانية امتدادات',
        'es': 'el archivo está repartido en más de ocho extensiones',
        'pt': 'o arquivo está espalhado por mais de oito extensões',
        'vi': 'tệp trải trên hơn tám extent'},
    'атрибут не встроен в дерево атрибутов': {
        'en': 'an attribute is not stored inline in the attributes tree',
        'zh': '属性未内联存储在属性树中',
        'ar': 'سمة غير مخزّنة داخل شجرة السمات',
        'es': 'un atributo no está almacenado en línea en el árbol de atributos',
        'pt': 'um atributo não está embutido na árvore de atributos',
        'vi': 'một thuộc tính không được lưu nội tuyến trong cây thuộc tính'},
    'в образе нет каталога HFS+': {
        'en': 'the image carries no HFS+ catalog', 'zh': '镜像里没有 HFS+ 目录',
        'ar': 'لا يوجد كتالوج HFS+ في الصورة', 'es': 'la imagen no tiene catálogo HFS+',
        'pt': 'a imagem não tem catálogo HFS+', 'vi': 'ảnh không có catalog HFS+'},
    'это не том HFS+': {
        'en': 'this is not an HFS+ volume', 'zh': '这不是 HFS+ 卷', 'ar': 'هذا ليس مجلد HFS+',
        'es': 'esto no es un volumen HFS+', 'pt': 'este não é um volume HFS+', 'vi': 'đây không phải ổ HFS+'},
    'дерево не помещается в заданный размер': {
        'en': 'the tree does not fit in the size given', 'zh': '目录树放不进指定大小',
        'ar': 'الشجرة لا تتسع في الحجم المطلوب', 'es': 'el árbol no cabe en el tamaño indicado',
        'pt': 'a árvore não cabe no tamanho indicado', 'vi': 'cây không vừa với kích thước đã cho'},
    'это не образ UDIF: в конце нет подписи koly': {
        'en': 'this is not a UDIF image: there is no koly signature at the end',
        'zh': '这不是 UDIF 镜像：末尾没有 koly 签名',
        'ar': 'هذه ليست صورة UDIF: لا توجد بصمة koly في النهاية',
        'es': 'esto no es una imagen UDIF: no hay firma koly al final',
        'pt': 'esta não é uma imagem UDIF: não há assinatura koly no fim',
        'vi': 'đây không phải ảnh UDIF: không có chữ ký koly ở cuối'},
    'образ сжат LZFSE, а распаковщика для него в этой сборке нет': {
        'en': 'the image is LZFSE compressed and this build has no decompressor for it',
        'zh': '镜像是 LZFSE 压缩的，此构建没有对应的解压器',
        'ar': 'الصورة مضغوطة بـLZFSE وليس في هذا البناء فاكّ ضغط لها',
        'es': 'la imagen está comprimida con LZFSE y esta compilación no tiene descompresor',
        'pt': 'a imagem está comprimida com LZFSE e esta montagem não tem descompressor',
        'vi': 'ảnh nén bằng LZFSE và bản dựng này không có bộ giải nén'},
    'образ сжат ADC, а распаковщика для него в этой сборке нет': {
        'en': 'the image is ADC compressed and this build has no decompressor for it',
        'zh': '镜像是 ADC 压缩的，此构建没有对应的解压器',
        'ar': 'الصورة مضغوطة بـADC وليس في هذا البناء فاكّ ضغط لها',
        'es': 'la imagen está comprimida con ADC y esta compilación no tiene descompresor',
        'pt': 'a imagem está comprimida com ADC e esta montagem não tem descompressor',
        'vi': 'ảnh nén bằng ADC và bản dựng này không có bộ giải nén'},
    'в образе неизвестный тип блока {kind}': {
        'en': 'the image carries an unknown block type {kind}', 'zh': '镜像里有未知的块类型 {kind}',
        'ar': 'في الصورة نوع كتلة غير معروف {kind}', 'es': 'la imagen lleva un tipo de bloque desconocido {kind}',
        'pt': 'a imagem traz um tipo de bloco desconhecido {kind}', 'vi': 'ảnh có kiểu khối chưa biết {kind}'},
    'в ресурсной вилке образа нет таблицы блоков': {
        'en': 'the resource fork carries no block table', 'zh': '资源分支里没有块表',
        'ar': 'لا توجد جدول كتل في فرع الموارد', 'es': 'el resource fork no lleva tabla de bloques',
        'pt': 'o resource fork não traz tabela de blocos', 'vi': 'resource fork không có bảng khối'},
    'образ обрывается на блоке данных': {
        'en': 'the image stops in the middle of a data block', 'zh': '镜像在数据块中途中断',
        'ar': 'الصورة تنقطع في منتصف كتلة بيانات', 'es': 'la imagen se corta en medio de un bloque de datos',
        'pt': 'a imagem termina no meio de um bloco de dados', 'vi': 'ảnh dừng giữa một khối dữ liệu'},
    'Маршрут: pwn, загрузка, сборка': {
        'en': 'Route: pwn, boot, build', 'zh': '路径：pwn、启动、构建',
        'ar': 'المسار: pwn، الإقلاع، البناء', 'es': 'Ruta: pwn, arranque, compilación',
        'pt': 'Rota: pwn, boot, montagem', 'vi': 'Đường: pwn, khởi động, dựng'},
    'A7–A11 с компьютера, без платы. A12/A13 — отдельное решение.': {
        'en': 'A7–A11 from the computer, no board. A12/A13 is a separate decision.',
        'zh': 'A7–A11 从电脑完成，无需板卡。A12/A13 是另一个决定。',
        'ar': 'A7–A11 من الكمبيوتر بدون لوحة. A12/A13 قرار منفصل.',
        'es': 'A7–A11 desde el ordenador, sin placa. A12/A13 es otra decisión.',
        'pt': 'A7–A11 pelo computador, sem placa. A12/A13 é outra decisão.',
        'vi': 'A7–A11 từ máy tính, không cần bo. A12/A13 là quyết định riêng.'},
    'Папка с цепочкой': {
        'en': 'Bootchain folder', 'zh': '引导链文件夹', 'ar': 'مجلد سلسلة الإقلاع',
        'es': 'Carpeta de la cadena', 'pt': 'Pasta da cadeia', 'vi': 'Thư mục chuỗi khởi động'},
    'Показать шаги': {
        'en': 'Show the steps', 'zh': '显示步骤', 'ar': 'إظهار الخطوات',
        'es': 'Mostrar los pasos', 'pt': 'Mostrar as etapas', 'vi': 'Hiện các bước'},
    'Загрузить рамдиск': {
        'en': 'Boot the ramdisk', 'zh': '启动 ramdisk', 'ar': 'إقلاع الرام ديسك',
        'es': 'Arrancar el ramdisk', 'pt': 'Inicializar o ramdisk', 'vi': 'Khởi động ramdisk'},
    'Билет (shsh или IM4M)': {
        'en': 'Ticket (shsh or IM4M)', 'zh': '票据（shsh 或 IM4M）', 'ar': 'تذكرة (shsh أو IM4M)',
        'es': 'Ticket (shsh o IM4M)', 'pt': 'Ticket (shsh ou IM4M)', 'vi': 'Ticket (shsh hoặc IM4M)'},
    'Собрать цепочку из IPSW': {
        'en': 'Build the chain from the IPSW', 'zh': '从 IPSW 构建引导链',
        'ar': 'بناء السلسلة من IPSW', 'es': 'Compilar la cadena desde el IPSW',
        'pt': 'Montar a cadeia a partir do IPSW', 'vi': 'Dựng chuỗi từ IPSW'},
    'Папка с полезной нагрузкой': {
        'en': 'Payload folder', 'zh': '负载文件夹', 'ar': 'مجلد الحمولة',
        'es': 'Carpeta de la carga', 'pt': 'Pasta do payload', 'vi': 'Thư mục phần bổ sung'},
    'Базовый образ': {
        'en': 'Base image', 'zh': '基础镜像', 'ar': 'الصورة الأساس',
        'es': 'Imagen base', 'pt': 'Imagem base', 'vi': 'Ảnh gốc'},
    'Собрать рамдиск': {
        'en': 'Build the ramdisk', 'zh': '构建 ramdisk', 'ar': 'بناء الرام ديسك',
        'es': 'Compilar el ramdisk', 'pt': 'Montar o ramdisk', 'vi': 'Dựng ramdisk'},
    'Шагов: {n}': {
        'en': 'Steps: {n}', 'zh': '步骤：{n}', 'ar': 'الخطوات: {n}',
        'es': 'Pasos: {n}', 'pt': 'Etapas: {n}', 'vi': 'Số bước: {n}'},
    'Выполнено шагов: {n}': {
        'en': 'Steps done: {n}', 'zh': '已完成步骤：{n}', 'ar': 'الخطوات المنفّذة: {n}',
        'es': 'Pasos ejecutados: {n}', 'pt': 'Etapas feitas: {n}', 'vi': 'Số bước đã chạy: {n}'},
    'Собрано: {n} файлов в {dir}': {
        'en': 'Built: {n} files in {dir}', 'zh': '已构建：{dir} 中的 {n} 个文件',
        'ar': 'تم البناء: {n} ملفات في {dir}', 'es': 'Compilado: {n} archivos en {dir}',
        'pt': 'Montado: {n} arquivos em {dir}', 'vi': 'Đã dựng: {n} tệp trong {dir}'},
    'Образ собран: {bytes} байт, файлов в нём {entries}': {
        'en': 'Image built: {bytes} bytes, {entries} entries in it',
        'zh': '镜像已构建：{bytes} 字节，其中 {entries} 项',
        'ar': 'تم بناء الصورة: {bytes} بايت، وفيها {entries} عنصراً',
        'es': 'Imagen creada: {bytes} bytes y {entries} entradas',
        'pt': 'Imagem criada: {bytes} bytes e {entries} entradas',
        'vi': 'Đã tạo ảnh: {bytes} byte, {entries} mục'},
}


def main():
    data = json.loads(CATALOG.read_text(encoding='utf-8'))
    languages = [entry['code'] for entry in data['languages']]
    added = 0
    for text, values in STRINGS.items():
        if text in data['strings']:
            continue
        entry = {'ru': text}
        for code in languages:
            if code == 'ru':
                continue
            entry[code] = values[code]
        data['strings'][text] = entry
        added += 1
    CATALOG.write_text(json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True),
                       encoding='utf-8')
    print('added %d strings, catalogue now %d' % (added, len(data['strings'])))


if __name__ == '__main__':
    main()
