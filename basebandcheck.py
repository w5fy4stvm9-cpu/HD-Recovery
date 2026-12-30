"""The baseband check before a restore: readings, then the catalogue's ranges, then nothing else.

Idea 4. It reads the phone and the workbook and changes nothing: it cannot start, stop or
signal a restore, and it never says the baseband is dead. A cable can tell a partition that
answers from a key that did not; it cannot tell a dead modem from a key this iOS does not
print, so the card says which one it saw and leaves the decision to the technician.

Three rules, and where each lives here:

- **Not available is not faulty.** `ideviceinfo` answers over a trusted, unlocked link, so in
  Recovery or DFU the keys do not come back. The card then says the keys are not available in
  this mode - and, when a reading was taken in Normal mode earlier in the same session, shows
  that reading with the time it was taken. A key that did not answer is never a fault.
- **Every possibility, side by side.** When a restore has stopped on -1 or 4013, the card shows
  the catalogue's rows for both codes: every range, each with its own confidence word and its
  "do not assume". Nothing is chosen, ranked or collapsed into one answer.
- **The button stays live.** Nothing here disables anything. The warning is a conditional
  sentence above the technician's button, and the button is his.
"""
import errorcodes

MODE_NORMAL = 'normal'

# The keys this card reads, in the order it shows them: the four baseband keys, then the SIM and
# the identity keys that a phone with no baseband section still answers.
KEYS = (
    ('BasebandVersion', 'baseband_version'),
    ('BasebandStatus', 'baseband_status'),
    ('BasebandSerialNumber', 'baseband_serial'),
    ('BasebandChipID', 'baseband_chip'),
    ('InternationalMobileEquipmentIdentity', 'imei'),
    ('IntegratedCircuitCardIdentity', 'sim_iccid'),
    ('SIMStatus', 'sim_status'),
)

# The codes whose ranges are shown together, and the reason they are shown together: a restore
# that stops on one of them is not evidence for a single part, and the workbook says so in its
# own words on each row.
CODES = ('-1', '4013')


def _row(key, value='', state='did-not-answer', source=''):
    return {'key': key, 'value': value, 'state': state, 'source': source}


def readings(record):
    """One line per key, from the single ideviceinfo answer the radios card already made.

    `record` is `radiosrecord.record(root)`. Nothing is called here: the values are read out of
    that answer, so this card costs the phone nothing. A key that did not come back is a line
    that says so, with its own name, never a missing part.
    """
    fields = {row['key']: row for row in (record or {}).get('fields') or []}
    if not fields:
        return []
    # The radios card publishes its values as '<field>=<value>', the field name it uses itself.
    published = {}
    for item in ((fields.get('baseband') or {}).get('extra') or {}).get('published') or []:
        name, _, value = str(item).partition('=')
        if value:
            published[name] = value
    sim = ((fields.get('sim_state') or {}).get('extra') or {})
    for item in sim.get('published') or []:
        name, _, value = str(item).partition('=')
        if value:
            published.setdefault(name, value)
    out = []
    for key, field in KEYS:
        value = published.get(field, '')
        if value:
            out.append(_row(key, value, 'read', 'lockdown/%s' % key))
        else:
            out.append(_row(key))
    return out


def last_reading(previous, when):
    """A reading taken in Normal mode earlier, kept with the time it was taken.

    A card that shows an old answer as if it were this phone now is worse than one that says
    the keys are not available, so the time travels with it and the page prints it.
    """
    if not previous:
        return None
    return {'taken_at': str(when or ''), 'readings': list(previous)}


def ranges(text='-1 4013', language=None):
    """The catalogue's own rows for the codes, every range kept, nothing chosen."""
    answer = errorcodes.lookup(' '.join(CODES), language)
    out = []
    for entry in answer.get('codes') or []:
        out.append({'code': entry['code'],
                    'blocking': entry['blocking'],
                    'domains': entry['domains'],
                    'source': entry['source']})
    return out


def card(record=None, mode=MODE_NORMAL, previous=None, taken_at='', language=None,
         stopped=None):
    """The card: readings, and - only when a restore has stopped on one of the codes - ranges.

    `stopped` is the code a restore stopped on, as the log named it, or None. The alert exists
    only then: before a restore there is nothing to warn about, and a warning shown before
    anything has failed would read as a verdict on a phone that has not been touched.
    """
    answer = {'mode': mode,
              'readings': [],
              'mode_note': '',
              'last': None,
              'ranges': [],
              'alert': None}
    if mode == MODE_NORMAL:
        answer['readings'] = readings(record)
    else:
        # Recovery or DFU: the lockdown keys are not available in this mode, which is a fact
        # about the mode and not a fault. The last Normal reading travels with its time.
        answer['mode_note'] = 'keys-not-available-in-this-mode'
        answer['last'] = last_reading(previous, taken_at)
    code = str(stopped or '').strip()
    if code in CODES:
        answer['ranges'] = ranges(language=language)
        answer['alert'] = {'code': code, 'codes': list(CODES)}
    return answer
