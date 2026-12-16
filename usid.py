"""A USID that is not the one expected: the documented swap, or nothing this module can judge.

The four default USIDs a BGSX24M2U16 answers on come in two pairs (master sheet «14 - REGS 1C
24 2B + USID», from Table 9 of the datasheet): 0x0B with 0x09, and 0x0A with 0x08. Which member
of a pair a part answers on depends on the USID_SEL pin and on whether the part swapped its
SCLK and SDATA behaviour at power-up: if SCLK sits above the input-high threshold when the part
powers up, the device sees a start condition on SCLK and swaps the two (Infineon TR1273,
sections 1.2 and 2, Figure 3). Infineon asks for a pull-down on SCLK, 20-200 kOhm depending on
the number of slaves, for exactly this reason.

So a part answering 0x09 where 0x0B was expected is reporting its swap partner: a bench hazard
to recognise, not a wrong part and not a fault. It points at the SCLK line state at power-up,
which is where the check goes.

What the sources do not give, and what this module therefore does not say:

- the pairs and the mechanism are documented; that a measured partner USID means the line was
  floating is the mechanism applied to a reading, not a measurement of the board. The sentence
  says to check the line instead of asserting what it did;
- the table covers two pairs only. A USID outside them and not equal to the expected one is
  outside what these sources describe, so the module says that rather than naming a cause.

Nothing here is wired to a screen: the USID is read over the RFFE link, and that link does not
exist yet. The pairs and the sentences are ready for the day it does.
"""
import re

# (member, member) as Table 9 gives them. The order inside a pair carries no meaning: which one
# a part answers on depends on USID_SEL and on whether it swapped at power-up.
PAIRS = ((0x0B, 0x09), (0x0A, 0x08))

SOURCE = ('BGSX24M2U16 datasheet Table 9 (Default MIPI USID selection) for the pairs; '
          'Infineon TR1273 sections 1.2 and 2, Figure 3, for the mechanism')

LABELS = {
    'match': 'USID совпал с ожидаемым: {read}.',
    'swapped': 'Устройство ответило на {read}, а ожидался {expected}. Это партнёр по перестановке, '
               'пара {pair}, а не другая деталь: если SCLK в момент включения стоит выше порога '
               'входа, устройство видит старт на SCLK и меняет местами поведение SCLK и SDATA. '
               'Проверьте линию SCLK (pull-down 20-200 кОм) до того, как признать деталь неисправной.',
    'other': 'Устройство ответило на {read}, ожидался {expected}, и это не партнёр по '
             'перестановке. Таблица описывает только пары 0x0B / 0x09 и 0x0A / 0x08; что '
             'означает этот ответ, эти источники не описывают, поэтому причину мы не называем.',
    'limits': 'Пары и механизм взяты из datasheet и TR1273. То, что на линии SCLK был высокий '
              'уровень, — это механизм, применённый к вашему измерению, а не измерение вашей платы.',
}


def parse_usid(value):
    """A USID as an int 0..0xF, or None. Only hex spellings: a bare decimal 11 is not 0x0B."""
    if isinstance(value, int):
        return value if 0 <= value <= 0xF else None
    raw = re.sub(r'\s+', '', str(value or '')).lower()
    if not raw:
        return None
    prefixed = raw.startswith('0x')
    if prefixed:
        raw = raw[2:]
    if not re.fullmatch(r'[0-9a-f]{1,2}', raw):
        return None
    if not prefixed and re.fullmatch(r'\d{1,2}', raw):
        return None  # a bare decimal is a different number; USID is written in hex
    number = int(raw, 16)
    return number if 0 <= number <= 0xF else None


def pair_of(usid):
    """The pair a USID belongs to, as two ints, or () when the table does not cover it."""
    number = parse_usid(usid)
    for a, b in PAIRS:
        if number in (a, b):
            return (a, b)
    return ()


def partner(usid):
    """The other member of the pair, or None when the USID is outside the table."""
    number = parse_usid(usid)
    for a, b in PAIRS:
        if number == a:
            return b
        if number == b:
            return a
    return None


def judge(expected, read):
    """What a USID read against an expected part's USID means, and what it does not prove."""
    exp = parse_usid(expected)
    got = parse_usid(read)
    if exp is None or got is None:
        return {'ok': False, 'error': 'not-a-usid', 'expected': expected, 'read': read,
                'sentences': [], 'source': SOURCE}
    exp_text = '0x%02X' % exp
    got_text = '0x%02X' % got
    if exp == got:
        kind, sentences = 'match', [LABELS['match'].format(read=got_text)]
    elif partner(exp) == got:
        a, b = pair_of(exp)
        kind = 'swapped'
        sentences = [LABELS['swapped'].format(read=got_text, expected=exp_text,
                                              pair='0x%02X / 0x%02X' % (a, b))]
    else:
        kind = 'other'
        sentences = [LABELS['other'].format(read=got_text, expected=exp_text)]
    # The mechanism is documented; the reading of his board is not, and the card says so.
    sentences.append(LABELS['limits'])
    return {'ok': True, 'expected': exp_text, 'read': got_text, 'kind': kind,
            'partner': ('0x%02X' % partner(exp)) if partner(exp) is not None else '',
            'pair': ['0x%02X' % n for n in pair_of(exp)], 'sentences': sentences,
            'source': SOURCE}
