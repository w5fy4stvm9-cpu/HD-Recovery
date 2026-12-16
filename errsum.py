"""ERR_SUM at 0x24, decoded: which bit said what, and what it does not prove.

The bits and their wording come from the corrected master (sheet «14 - REGS 1C 24 2B + USID»),
which took them from the part's datasheet. The register is read-only and comes out of reset at 0.

What this module refuses to do: turn an error bit into "the part is faulty". The datasheet
defines eight bits; it does not say what a set bit proves. So the decode separates two kinds of
error, and says plainly that the separation is our reading of the bit meanings:

- a parity error is the shape of a signal-integrity problem: the frame arrived damaged, which a
  marginal rig, a long probe, a bad ground or a loaded line produces;
- a command-length, address or broadcast error is the shape of the reader's own traffic being
  wrong, which is the tool's business and not the part's.

Both readings point away from the part. Neither is proof of anything, and the module says so in
the sentence it returns rather than in a comment only.

Nothing here is wired to a screen: the register is read over the RFFE link, and that link does
not exist yet. The table and the sentences are ready for the day it does.
"""

REGISTER = '0x24'
NAME = 'ERR_SUM'

# (bit, field, datasheet wording, what kind of trouble the bit describes)
# kind: 'signal' is the wire and the rig, 'command' is the traffic the reader sent, 'reserved'
# is a bit the datasheet does not define.
BITS = (
    (7, 'RESERVED', 'Reserved for future use.', 'reserved'),
    (6, 'COMMAND_FRAME_PARITY_ERR', 'Command sequence received with parity error - discard command.', 'signal'),
    (5, 'COMMAND_LENGTH_ERR', 'Command length error.', 'command'),
    (4, 'ADDRESS_FRAME_PARITY_ERR', 'Address frame with parity error.', 'signal'),
    (3, 'DATA_FRAME_PARITY_ERR', 'Data frame with parity error.', 'signal'),
    (2, 'READ_UNUSED_REG', 'Read command to an invalid address.', 'command'),
    (1, 'WRITE_UNUSED_REG', 'Write command to an invalid address.', 'command'),
    (0, 'BID_GID_ERR', 'Read command with a BROADCAST_ID or GROUP_ID.', 'command'),
)

LABELS = {
    'head': 'ERR_SUM (регистр 0x24)',
    'clear': 'В ERR_SUM ничего не записано: все восемь битов в нуле.',
    'signal': 'В регистре ошибки чётности кадра: так выглядит повреждённая передача, то есть линия, щуп, земля или нагрузка на линии. Это не признак неисправной детали.',
    'command': 'В регистре ошибки самой команды: длина, адрес или обращение по broadcast. Это ошибка того, кто читает, а не детали.',
    'both': 'В регистре оба вида: и ошибки чётности, и ошибки команды. Оба говорят о том, кто читает, и ни один не доказывает, что деталь неисправна.',
    'reserved': 'Поднят бит, который datasheet называет резервным. Что он значит, не сказано, поэтому мы его не толкуем.',
    'limits': 'Datasheet описывает каждый бит по отдельности, но не говорит, как регистр очищается. Это наш разбор значений битов, а не текст datasheet.',
}


def decode(value):
    """One byte of ERR_SUM as bits, or a register value that is not one byte."""
    if isinstance(value, str):
        raw = value.strip().lower().replace('0x', '')
        try:
            number = int(raw, 16)
        except ValueError:
            return {'ok': False, 'error': 'not-hex', 'value': value}
    else:
        number = int(value)
    if number < 0 or number > 0xFF:
        return {'ok': False, 'error': 'not-a-byte', 'value': value}
    set_bits = [{'bit': bit, 'field': field, 'meaning': meaning, 'kind': kind}
                for bit, field, meaning, kind in BITS if number & (1 << bit)]
    kinds = {b['kind'] for b in set_bits}
    if not set_bits:
        reading = 'clear'
    elif 'signal' in kinds and 'command' in kinds:
        reading = 'both'
    elif 'signal' in kinds:
        reading = 'signal'
    else:
        reading = 'command'
    out = {'ok': True, 'register': REGISTER, 'name': NAME, 'value': '0x%02X' % number,
           'bits': set_bits, 'reading': reading, 'sentences': [LABELS[reading]],
           'reserved': any(b['kind'] == 'reserved' for b in set_bits)}
    if out['reserved']:
        out['sentences'].append(LABELS['reserved'])
    # The separation above is our reading of the bit meanings, and the card says so every time.
    out['sentences'].append(LABELS['limits'])
    return out
