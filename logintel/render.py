"""The only way a claim becomes a line on screen.

One function, one shape. The row it returns carries the claim's kind, and the interface
draws the kind's badge from that field - not from a class name the caller picked, and not
from where the line sits in a list. A reading and a hypothesis cannot swap places by
editing a template, because the template never sees the sentence: it sees a kind and the
fields that kind is allowed to carry.

The renderer refuses anything that is not a Claim, so a dict built by hand cannot be slipped
in beside them.
"""
from . import claim as _claim


def rows(claims, language=None):
    """The lines for the screen: kind, sentence, and the fields that kind carries."""
    import i18n
    code = language or i18n.get_language()
    out = []
    for item in claims:
        if not isinstance(item, _claim.Claim):
            raise _claim.ClaimError('only a Claim reaches the screen, and this is %r'
                                    % (type(item).__name__,))
        if item.kind not in _claim.KINDS:
            raise _claim.ClaimError('a claim is one of %s, and this one is %r'
                                    % (', '.join(_claim.KINDS), item.kind))
        # The key and its values travel with the sentence, so a card painted after the
        # technician switched language is painted in the language he switched to. A finished
        # sentence with nothing left to say which language it was made in is the fault the
        # catalogue's `said` exists to prevent.
        # A value can itself be a catalogue key - a target name the workbook wrote in its own
        # language, the source's confidence word - and then the sentence is built with it in
        # the language on screen, the same way the interface paints it. The row keeps the raw
        # values so a card repainted after a language switch is built from the source's words,
        # not from the last language's.
        catalog = i18n.catalog()
        data = item.data()
        shown = {name: (catalog.t(value, code) if value in catalog.strings else value)
                 for name, value in data.items()}
        row = {'kind': item.kind, 'id': item.id(), 'key': item.key, 'values': data,
               'text': catalog.t(item.key, code, **shown)}
        if item.kind == _claim.READING:
            row['quote'] = item.quote
            row['where'] = item.where
        elif item.kind == _claim.LINK:
            row.update({'table': item.table, 'rule': item.rule, 'target': item.target,
                        'target_kind': item.target_kind, 'source_label': item.source_label,
                        'confidence': item.confidence})
        else:
            row.update({'rests_on': list(item.rests_on), 'verification': item.verification,
                        'kills': item.kills})
        out.append(row)
    return out


def kinds(claims):
    """How many of each kind, so a card can say what it is made of."""
    counts = {kind: 0 for kind in _claim.KINDS}
    for item in claims:
        counts[item.kind] = counts.get(item.kind, 0) + 1
    return counts
