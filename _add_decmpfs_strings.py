"""Add the decmpfs refusal sentences to the catalogue, in every language the app offers.

Same rule as the rest of the app: the Russian sentence is the key, every declared language
carries a value, and a sentence missing a translation fails the build. Running twice changes
nothing.
"""
import json
from pathlib import Path

CATALOG = Path(__file__).resolve().parent / 'translations.json'

STRINGS = {
    'файл сжат LZVN (decmpfs): распаковщика для него в этой сборке нет': {
        'en': 'the file is LZVN compressed (decmpfs): this build has no decoder for it',
        'zh': '文件使用 LZVN 压缩（decmpfs）：此版本没有对应的解压器',
        'ar': 'الملف مضغوط بـ LZVN (decmpfs): لا يوجد في هذه النسخة مُفكِّك ضغط له',
        'es': 'el archivo está comprimido con LZVN (decmpfs): esta compilación no tiene decodificador',
        'pt': 'o arquivo está comprimido com LZVN (decmpfs): esta compilação não tem decodificador',
        'vi': 'tệp được nén bằng LZVN (decmpfs): bản dựng này không có bộ giải nén cho nó'},
    'файл сжат LZFSE (decmpfs): распаковщика для него в этой сборке нет': {
        'en': 'the file is LZFSE compressed (decmpfs): this build has no decoder for it',
        'zh': '文件使用 LZFSE 压缩（decmpfs）：此版本没有对应的解压器',
        'ar': 'الملف مضغوط بـ LZFSE (decmpfs): لا يوجد في هذه النسخة مُفكِّك ضغط له',
        'es': 'el archivo está comprimido con LZFSE (decmpfs): esta compilación no tiene decodificador',
        'pt': 'o arquivo está comprimido com LZFSE (decmpfs): esta compilação não tem decodificador',
        'vi': 'tệp được nén bằng LZFSE (decmpfs): bản dựng này không có bộ giải nén cho nó'},
    'файл сжат LZBITMAP (decmpfs): распаковщика для него в этой сборке нет': {
        'en': 'the file is LZBITMAP compressed (decmpfs): this build has no decoder for it',
        'zh': '文件使用 LZBITMAP 压缩（decmpfs）：此版本没有对应的解压器',
        'ar': 'الملف مضغوط بـ LZBITMAP (decmpfs): لا يوجد في هذه النسخة مُفكِّك ضغط له',
        'es': 'el archivo está comprimido con LZBITMAP (decmpfs): esta compilación no tiene decodificador',
        'pt': 'o arquivo está comprimido com LZBITMAP (decmpfs): esta compilação não tem decodificador',
        'vi': 'tệp được nén bằng LZBITMAP (decmpfs): bản dựng này không có bộ giải nén cho nó'},
    'файл лежит в хранилище дедупликации (decmpfs type 5): распаковщика для него в этой сборке нет': {
        'en': 'the file lives in the dedup store (decmpfs type 5): this build has no reader for it',
        'zh': '文件存放在去重存储中（decmpfs 类型 5）：此版本没有对应的读取器',
        'ar': 'الملف موجود في مخزن إزالة التكرار (decmpfs type 5): لا يوجد في هذه النسخة قارئ له',
        'es': 'el archivo está en el almacén de deduplicación (decmpfs tipo 5): esta compilación no tiene lector',
        'pt': 'o arquivo está no armazenamento de deduplicação (decmpfs tipo 5): esta compilação não tem leitor',
        'vi': 'tệp nằm trong kho chống trùng lặp (decmpfs type 5): bản dựng này không có bộ đọc cho nó'},
    'Сжатые системой файлы распакованы в образе: их содержимое то же, место на образе больше.': {
        'en': 'The files the system compressed are expanded in the image: the contents are the same, the image takes more room.',
        'zh': '系统压缩过的文件在镜像中已展开：内容不变，镜像占用更大。',
        'ar': 'الملفات التي ضغطها النظام فُكّ ضغطها في الصورة: المحتوى نفسه، والصورة تأخذ مساحة أكبر.',
        'es': 'Los archivos que el sistema comprimió se expanden en la imagen: el contenido es el mismo y la imagen ocupa más espacio.',
        'pt': 'Os arquivos que o sistema comprimiu são expandidos na imagem: o conteúdo é o mesmo e a imagem ocupa mais espaço.',
        'vi': 'Các tệp hệ thống đã nén được giải nén trong ảnh: nội dung vẫn vậy, ảnh chiếm nhiều chỗ hơn.'},
}


def main():
    catalog = json.loads(CATALOG.read_text(encoding='utf-8'))
    strings = catalog['strings']
    added = 0
    for text, values in STRINGS.items():
        entry = strings.setdefault(text, {})
        for language, value in values.items():
            if language not in entry:
                entry[language] = value
                added += 1
        entry.setdefault('ru', text)
    CATALOG.write_text(json.dumps(catalog, ensure_ascii=False, indent=1, sort_keys=True) + '\n',
                       encoding='utf-8')
    print(f'{added} translations added, {len(strings)} strings in the catalogue')


if __name__ == '__main__':
    main()
