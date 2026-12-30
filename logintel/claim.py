"""One line, one kind: a reading, a link, or a hypothesis.

The rule the whole family is built on is that a technician must be able to tell what the
program saw from what the program thinks. A rule kept by care is broken by the next edit,
so it is kept by shape here instead:

  * every line is a Claim, and a Claim's kind is one of three;
  * the sentence is never typed at the call site - it is a frame from the catalogue, and
    the caller supplies data (the log's text, a rule id, a target name), never prose;
  * each kind has one constructor, and each constructor refuses the kind when the fields
    that make it true are missing.

What each kind is, in the terms the technician reads:

  reading     the log or the device said this. Carries the text verbatim and where it was
              read from (a file and a line, or the key the phone answered with).
  link        this line maps to this IC, rail or path, because of a row in a table that
              names its source. Carries the table, the rule, the target and the source's
              own confidence word - never a number of ours.
  hypothesis  this is what we think it means. Carries the readings it rests on, the step
              that would confirm it, and what would kill it. There is no field for a
              probability, so one cannot be written.

The frames are keys in translations.json like every other sentence in the app, so a line
cannot reach the screen in one language and stop there.
"""
import hashlib
from dataclasses import dataclass, field

READING = 'reading'
LINK = 'link'
HYPOTHESIS = 'hypothesis'
KINDS = (READING, LINK, HYPOTHESIS)

# What a link can point at. 'needs_schematic' is a target the source itself stops at: the
# reference names the bus and says the part needs a schematic, and that is the whole answer.
TARGET_KINDS = ('ic', 'rail', 'path', 'signal', 'domain', 'vendor', 'needs_schematic')

# The frames. Russian source text, because that is the catalogue's key language; the values
# are data and are filled in by the constructor, never by the caller.
# A frame carries the place, not the log's text: the quote is rendered as its own block,
# left to right, because a log line inside an Arabic sentence is unreadable and a technician
# comparing it to the file must see it as the file prints it.
READING_FRAME = 'Строка {where}:'
# A reading can be a count rather than a quoted line: a report that says "149 processes" is the
# file's own number, and it belongs to the same kind as a quoted log line. The frame names what
# was counted, so a number never arrives on the screen without saying what it is a number of.
READING_COUNT_FRAME = 'Показание: {what} — {value}'
# The line a technician reads: the code, what it maps to, and - when the source has one - how
# sure the source says it is. The table's file name and the row id are not on the line: they
# are how we got there, not what he needs to see, and a repository path on a reading line
# reads like a fault code. The Claim still carries them, so the interface can put them in a
# tooltip or a detail panel.
#
# The slot at the end carries ONE judgement, which is why there are two frames. The sheets put
# three different things in the same column - a certainty, where the row came from, and what
# kind of row it is - and a provenance word like "источник" ("source") sitting where a
# certainty belongs would be read as one. A row whose word is not a certainty gets the plain
# frame, and its word travels with the claim to the tooltip with the file name and the id.
LINK_FRAME = 'Связь: {subject} → {target} · {confidence}'
LINK_FRAME_PLAIN = 'Связь: {subject} → {target}'
HYPOTHESIS_FRAME = 'Гипотеза: {claim}. Проверит: {verification}. Отменит: {kills}.'

SENTENCES = {READING_FRAME: READING, READING_COUNT_FRAME: READING, LINK_FRAME: LINK,
             LINK_FRAME_PLAIN: LINK, HYPOTHESIS_FRAME: HYPOTHESIS}

# The fields each frame needs, so a frame can never be rendered with a hole in it.
FIELDS = {READING_FRAME: ('where',),
          READING_COUNT_FRAME: ('what', 'value'),
          LINK_FRAME: ('subject', 'target', 'confidence'),
          LINK_FRAME_PLAIN: ('subject', 'target'),
          HYPOTHESIS_FRAME: ('claim', 'verification', 'kills')}


class ClaimError(ValueError):
    """A claim this build refuses to make."""


@dataclass(frozen=True)
class Claim:
    """One line, with the kind it was built as and the evidence behind it."""
    kind: str
    key: str
    values: tuple = ()            # ((name, value), ...) sorted, so the claim is hashable
    quote: str = ''
    where: str = ''
    table: str = ''
    rule: str = ''
    target: str = ''
    target_kind: str = ''
    source_label: str = ''
    confidence: str = ''
    rests_on: tuple = ()          # the ids of the claims this one stands on
    verification: str = ''
    kills: str = ''

    def id(self):
        """A short, stable id: the same claim built twice has the same id."""
        seed = '|'.join((self.kind, self.key, repr(self.values), self.quote, self.where,
                         self.rule, self.target))
        return hashlib.sha1(seed.encode('utf-8')).hexdigest()[:12]

    def data(self):
        return dict(self.values)


def _key(key, kind):
    if not str(key or '').strip():
        raise ClaimError('a claim carries a sentence key, and this one is empty')
    if key not in SENTENCES:
        raise ClaimError('this sentence is not one this package may use: %r' % (key,))
    if SENTENCES[key] != kind:
        raise ClaimError('%r is registered as a %s, not a %s' % (key, SENTENCES[key], kind))
    return key


def _values(key, values):
    given = dict(values or ())
    missing = [name for name in FIELDS[key] if not str(given.get(name, '')).strip()]
    if missing:
        raise ClaimError('this sentence needs %s and they are empty: %s'
                         % (', '.join(FIELDS[key]), ', '.join(missing)))
    return tuple(sorted((str(name), str(value)) for name, value in given.items()))


def reading(quote, where, values=None):
    """The log or the device said this. No quote, no reading; no place, no reading."""
    key = READING_FRAME
    quote = str(quote or '').strip()
    where = str(where or '').strip()
    if not quote:
        raise ClaimError('a reading carries the text that was read, and this one is empty')
    if not where:
        raise ClaimError('a reading carries where it was read from, and this one is empty')
    data = {'where': where}
    data.update(dict(values or ()))
    return Claim(kind=READING, key=key, values=_values(key, data), quote=quote, where=where)


def count(what, value, where):
    """The file said this number: how many, of what, and where in the file it stands.

    `what` is a catalogue key, so the count is named in the language on screen; `value` is the
    file's own number, already formatted by the caller; `where` is the path inside the file, so
    a technician can open it and see the same figure.
    """
    key = READING_COUNT_FRAME
    what = str(what or '').strip()
    value = str(value if value is not None else '').strip()
    where = str(where or '').strip()
    if not what:
        raise ClaimError('a count names what it counted, and this one is empty')
    if not value:
        raise ClaimError('a count carries the number it read, and this one is empty')
    if not where:
        raise ClaimError('a count says where in the file it stands, and this one is empty')
    data = {'what': what, 'value': value}
    return Claim(kind=READING, key=key, values=_values(key, data), quote=value, where=where)


def link(subject, target, target_kind, table, rule, source_label, confidence='', rests_on=()):
    """This line maps to this target because of a row that names its source.

    The row must exist in the table and must be one the table itself marks as sourced: a
    row whose source is empty is not a link, whatever else it says. The claims it rests on
    must include at least one reading, because a link with nothing read under it is a guess
    wearing a table's clothes.

    `source_label` is the source's own word about the row, whatever kind of word it is, and
    it travels with the claim for the tooltip. `confidence` is that word only when it is a
    certainty - the caller passes it from the row's own `label_kind`, never from a guess -
    and then it is the one judgement on the line. A word that says where the row came from
    is not a certainty and does not go on the line.
    """
    from . import links as _links
    subject = str(subject or '').strip()
    target = str(target or '').strip()
    rule = str(rule or '').strip()
    source_label = str(source_label or '').strip()
    confidence = str(confidence or '').strip()
    if target_kind not in TARGET_KINDS:
        raise ClaimError('a link points at one of %s, not %r' % (', '.join(TARGET_KINDS), target_kind))
    if not subject:
        raise ClaimError('a link names the text it matched, and this one is empty')
    if not rule:
        raise ClaimError('a link names the rule it came from, and this one is empty')
    if not source_label:
        raise ClaimError('a link carries the source\'s own word about the row, and this one is empty')
    if confidence and confidence != source_label:
        raise ClaimError('a link\'s confidence is the source\'s own word, not %r beside %r'
                         % (confidence, source_label))
    row = _links.table().verify(table, rule)
    if not row.get('source_ref', {}).get('file'):
        raise ClaimError('rule %s has no source file, so it cannot be a link' % (rule,))
    if not any(getattr(item, 'kind', '') == READING for item in rests_on):
        raise ClaimError('a link stands on at least one reading, and this one stands on none')
    key = LINK_FRAME if confidence else LINK_FRAME_PLAIN
    data = {'subject': subject, 'target': target}
    if confidence:
        data['confidence'] = confidence
    return Claim(kind=LINK, key=key, values=_values(key, data), table=table, rule=rule,
                 target=target, target_kind=target_kind, source_label=source_label,
                 confidence=confidence, rests_on=tuple(item.id() for item in rests_on))


def hypothesis(statement_key, statement_values, rests_on, verification, kills):
    """This is what we think it means, with what would confirm it and what would kill it.

    `statement_key` is a sentence from the catalogue (never prose typed here), and the
    values it takes are data. A hypothesis with no reading under it, or with no verification
    step, is refused: that is the shape of an opinion, not of a reading with a next test.
    """
    key = HYPOTHESIS_FRAME
    verification = str(verification or '').strip()
    kills = str(kills or '').strip()
    if not verification:
        raise ClaimError('a hypothesis carries the step that would confirm it, and this one is empty')
    if not kills:
        raise ClaimError('a hypothesis carries what would kill it, and this one is empty')
    if not any(getattr(item, 'kind', '') == READING for item in rests_on):
        raise ClaimError('a hypothesis stands on at least one reading, and this one stands on none')
    if statement_key not in SENTENCES and not str(statement_key or '').strip():
        raise ClaimError('a hypothesis carries a sentence key, and this one is empty')
    claim_text = _statement(statement_key, statement_values)
    data = {'claim': claim_text, 'verification': verification, 'kills': kills}
    return Claim(kind=HYPOTHESIS, key=key, values=_values(key, data),
                 rests_on=tuple(item.id() for item in rests_on),
                 verification=verification, kills=kills)


def _statement(key, values):
    """The hypothesis's own sentence, translated, so the frame has something to carry."""
    import i18n
    if key not in i18n.catalog().strings:
        raise ClaimError('the hypothesis sentence is not in the catalogue: %r' % (key,))
    return i18n.t(key, **dict(values or {}))
