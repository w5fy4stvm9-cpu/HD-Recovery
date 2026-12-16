"""Read one `soc --properties` dump: group what is in it, and judge none of it.

A technician pastes the output of `soc --properties` from the phone, and this says what the
dump contains. It answers for one chip only, model 8030, and it says so instead of decoding a
dump it cannot vouch for.

Two rules decide the whole design:

- Nothing here is a pass or a fail. Every row is a reading. The single exception is
  production-mode, whose two values mean what they mean: 1 is a production-fused chip, 0 is a
  prototype.
- Nothing here compares the pasted dump against any other unit. A reference dump we hold is one
  phone's readings, not a specification, so the module carries no values from it at all, and
  test_fuseread.py fails the build if any of them appear in this file.

A key we do not know is shown under "not in our list" rather than dropped: the field list below
came from one real dump, and a key that is not on it is a fact about our list, not about the
phone.
"""
import re

# The command whose output this reads. Its presence is the strongest signal that a paste is a
# fuse dump, and it is skipped rather than parsed: the line also carries the shell prompt.
COMMAND = 'soc --properties'

# The one model we answer for, and the sentence that says so is in LABELS below.
MODEL = '8030'

KINDS = ('fuse', 'other-model', 'no-model', 'not-fuse', 'empty')

LABELS = {
    'fuse': 'Дамп предохранителей (soc --properties)',
    'other-model': 'Дамп предохранителей другой модели',
    'no-model': 'Дамп без строки model',
    'not-fuse': 'Текст не распознан',
    'empty': 'Пустой текст',
}

# The rows worth reading at the bench, in the order the card shows them: the key as the dump
# spells it, and the label the card prints. Keys, not guesses: these spellings are the ones the
# real dump in tests/fuse_corpus uses.
READ = (
    ('model', 'Модель'),
    ('revision', 'Ревизия чипа'),
    ('fuse-rev', 'Ревизия предохранителей'),
    ('production-mode', 'Режим производства'),
    ('secure-mode', 'Защищённый режим'),
    ('security-epoch', 'Эпоха безопасности'),
    ('dram-memory-vendor', 'Производитель DRAM'),
    ('dram-memory-density', 'Плотность DRAM'),
    ('memctlr-cfg-size', 'Размер по контроллеру памяти'),
)
READ_KEYS = tuple(key for key, _ in READ)

# Calibration and binning numbers. The dump mixes them in with the properties, with no marker,
# so they are matched by family: every leakage-binning value, every IDS binning value, the two
# DRAM revision ids, the bin-cut flag, and the per-line GPIO leakage readings.
NOISE_EXACT = ('dram-memory-revid1', 'dram-memory-revid2', 'bin-cut-info-change-flag')
# 'leakage-bin-fuse' rather than '-io-leakage-bin-fuse': the dump also has
# 'io-leakage-bin-fuse' with no block prefix and 'vdd-dcs-leakage-bin-fuse' with no 'io'.
NOISE_SUFFIXES = ('leakage-bin-fuse', '-ids-bin-fuse')
NOISE_PREFIXES = ('gpio-iol-',)

# Keys we recognise and do not mark either way: they are part of the dump, they are not on the
# list the bench reads, and calling them noise would be a judgement we cannot support.
REST = ('vendor', 'primary-cpu', 'board-id', 'prod-id', 'package-id', 'security-domain0',
        'security-domain1', 'binning-revision', 'efi-memory-size', 'dram-memory-type',
        'dram-memory-io-width', 'memctlr-cfg-channels')
REST_KEYS = tuple(REST)

ALL_KNOWN = frozenset(READ_KEYS + NOISE_EXACT + REST_KEYS)

# Sentences the card prints. Catalogue keys, so every language carries them.
SENTENCES = {
    'other-model': 'Это дамп модели {model}. Мы отвечаем только по 8030, поэтому строк не показываем.',
    'no-model': 'В дампе нет строки model, поэтому мы не можем сказать, к какому чипу он относится.',
    'no-comparison': 'Мы не сравниваем эти значения с другим аппаратом: это показания одного телефона, а не эталон.',
    'sizes': 'Дамп даёт два разных размера памяти: плотность DRAM и размер по контроллеру памяти. Мы показываем оба и не выбираем один.',
    'noise': 'Шум: калибровочные и binning-значения. О состоянии телефона они не говорят.',
    'production-1': '1: чип прошёл производственное прошивание предохранителей.',
    'production-0': '0: это прототип, предохранители не прошиты.',
    'production-other': 'Значение не 0 и не 1, поэтому мы его не толкуем.',
    'head-read': 'Что стоит читать',
    'head-noise': 'Шум',
    'head-rest': 'Остальное из дампа',
    'head-unknown': 'Не в нашем списке',
}

# A line that is a property: `key: value`, and also `key:value` with no space, which the real
# dump has (`prod-id:1`). A line without a colon is not a property.
_PROPERTY = re.compile(r'^([A-Za-z][A-Za-z0-9._-]*)\s*:\s*(.*)$')


def _pairs(text):
    """(key, value) for every property line, with the command line skipped and values trimmed.

    The trim is not tidiness: the real dump writes `fuse-rev: 12 ` and `prod-id:1 `, and a
    trailing space compared as part of the value would make two identical dumps look different.
    """
    rows, saw_command = [], False
    for raw in str(text or '').splitlines():
        line = raw.strip()
        if not line:
            continue
        if COMMAND in line:
            saw_command = True
            continue
        match = _PROPERTY.match(line)
        if match is None:
            continue
        rows.append((match.group(1).strip().lower(), match.group(2).strip()))
    return rows, saw_command


def _is_noise(key):
    if key in NOISE_EXACT:
        return True
    if key.endswith(NOISE_SUFFIXES):
        return True
    return key.startswith(NOISE_PREFIXES)


def looks_like(text):
    """True when this text is a fuse dump, by the command line or by enough known keys.

    A technician may copy only the property lines, without the prompt line, so the command is
    the best signal rather than the only one. Three known keys is enough to tell a dump from a
    panic log; one known key is not, because any text can contain the word `revision`.
    """
    rows, saw_command = _pairs(text)
    if saw_command:
        return True
    return sum(1 for key, _ in rows if key in ALL_KNOWN) >= 3


def read(text):
    """The dump, grouped, or the reason it is not answered."""
    raw = str(text or '')
    if not raw.strip():
        return {'kind': 'empty', 'label': LABELS['empty']}
    rows, saw_command = _pairs(raw)
    if not saw_command and not looks_like(raw):
        return {'kind': 'not-fuse', 'label': LABELS['not-fuse']}
    values = {}
    for key, value in rows:
        # First spelling wins: a dump that repeats a key is not something to average or to
        # prefer the last of, and the card shows the one the tool printed first.
        values.setdefault(key, value)
    model = values.get('model')
    if model is None:
        return {'kind': 'no-model', 'label': LABELS['no-model'], 'sentence': SENTENCES['no-model']}
    if model != MODEL:
        return {'kind': 'other-model', 'label': LABELS['other-model'], 'model': model,
                'sentence': SENTENCES['other-model']}
    read_rows = []
    for key, label in READ:
        if key not in values:
            continue
        row = {'key': key, 'label': label, 'value': values[key]}
        if key == 'production-mode':
            row['note'] = (SENTENCES['production-1'] if values[key] == '1' else
                           SENTENCES['production-0'] if values[key] == '0' else
                           SENTENCES['production-other'])
        read_rows.append(row)
    noise = [{'key': key, 'value': value} for key, value in rows if _is_noise(key)]
    rest = [{'key': key, 'value': value} for key, value in rows
            if key in REST_KEYS and key not in READ_KEYS]
    unknown = [{'key': key, 'value': value} for key, value in rows
               if key not in ALL_KNOWN and not _is_noise(key)]
    return {'kind': 'fuse', 'label': LABELS['fuse'], 'model': model,
            'read': read_rows, 'noise': noise, 'rest': rest, 'unknown': unknown,
            'counts': {'read': len(read_rows), 'noise': len(noise), 'rest': len(rest),
                       'unknown': len(unknown)},
            # Both sizes present is the case where the card has to say why it shows two.
            'sizes': 'dram-memory-density' in values and 'memctlr-cfg-size' in values}
