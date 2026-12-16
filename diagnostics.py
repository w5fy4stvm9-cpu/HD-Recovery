"""The device checks the diagnostics page runs, and what each one can actually establish.

A check that cannot be established says so with its reason and does not produce a result.
Nothing here invents a verdict: the rows are what was read, and the page says plainly that
the list is a reference rather than a judgement about the phone.

Two rules decide every row here. A row says "normal" only when the numbers behind that
word were actually read: a charge percentage on its own is not a battery report, so the
battery row carries the cycle count, the capacity the battery was designed for against the
capacity it holds when full, and its temperature, and stays "not measured" without them.
And a component row is answered by the relay that reads component serials; a phone that
refuses the request is described per version, never as a phone whose part is missing.
"""

# The order the page shows, in the order the reference tool groups them.
CHECKS = (
    ('basic', ''),
    ('storage', 'storage'),
    ('display', 'display'),
    ('battery', 'battery'),
    ('usage_logs', 'usage_logs'),
    ('user', 'user'),
    ('statistics', 'statistics'),
    ('front_camera', 'other'),
    ('rear_camera', 'other'),
)

# The component rows and the MobileGestalt key that answers each one. The key names are
# the published spellings, the same ones parts.py asks for, so one wrong spelling cannot
# live in two places.
RELAY_PARTS = (
    ('display', 'screen', 'PanelSerialNumber'),
    ('front_camera', 'front_camera', 'FrontFacingCameraModuleSerialNumber'),
    ('rear_camera', 'rear_camera', 'RearFacingCameraModuleSerialNumber'),
)


def plan():
    return [{'id': cid, 'group': group, 'state': 'pending', 'value': None, 'reason': None}
            for cid, group in CHECKS]


def check_storage(fields):
    total = fields.get('storage_total')
    free = fields.get('storage_free')
    if not total or not free:
        return {'state': 'not_run', 'value': None, 'reason': 'no_storage_reading'}
    return {'state': 'ok', 'value': {'total': total, 'free': free}, 'reason': None}


def check_battery(fields, gauge=None):
    """The battery row, and the numbers a word like "normal" would have to rest on.

    Charge, design capacity, current maximum capacity and temperature all have to be read
    for the row to say anything about the battery's state. Without them the row keeps the
    values it did get and says which numbers are missing, so a green row is never a guess.
    """
    values = (gauge or {}).get('values') or {}
    charge = fields.get('battery')
    design = values.get('design_capacity')
    full = values.get('full_charge_capacity')
    temperature = values.get('temperature')
    read = {
        'charge': charge,
        'design_capacity': design,
        'full_charge_capacity': full,
        'temperature': temperature,
        'temperature_celsius': (None if temperature is None else
                                (round(temperature / 100.0, 2)
                                 if values.get('temperature_unit') == 'celsius_hundredths' else None)),
        'source': values.get('source', ''),
    }
    missing = [name for name, value in (('charge', charge), ('design_capacity', design),
                                        ('full_charge_capacity', full),
                                        ('temperature', temperature)) if value in (None, '')]
    if missing:
        return {'state': 'not_run', 'value': read, 'reason': 'battery_numbers_missing',
                'missing': missing}
    return {'state': 'ok', 'value': read, 'reason': None}


def check_statistics(gauge=None):
    """What the phone's own counters say: charge cycles, and the live power figures."""
    values = (gauge or {}).get('values') or {}
    read = {'cycle_count': values.get('cycle_count'),
            'voltage': values.get('voltage'),
            'amperage': values.get('amperage'),
            'source': values.get('source', '')}
    if read['cycle_count'] is None:
        return {'state': 'not_run', 'value': read, 'reason': 'no_cycle_count'}
    return {'state': 'ok', 'value': read, 'reason': None}


def check_part(answer, key):
    """One component row, answered by the serial the phone reports for it.

    The serial is the measurement. A phone that refused the whole request (iOS 17.4 and
    later answers MobileGestaltDeprecated to every key) is described that way, and a phone
    that answered without this key is described that way too: neither is "the part is
    missing", and neither is a failed reading of our own.
    """
    state = (answer or {}).get('state') or 'not_read'
    values = (answer or {}).get('values') or {}
    serial = values.get(key)
    if serial:
        return {'state': 'ok', 'value': {'serial': serial, 'key': key}, 'reason': None}
    if state == 'refused':
        return {'state': 'not_run', 'value': None, 'reason': 'relay_deprecated'}
    if state == 'failed':
        return {'state': 'not_run', 'value': None, 'reason': 'relay_failed',
                'detail': (answer or {}).get('reason', '')}
    if state in ('reported', 'empty'):
        return {'state': 'not_run', 'value': None, 'reason': 'key_not_reported'}
    return {'state': 'not_run', 'value': None, 'reason': 'no_device'}


def check_user():
    """The user group, stated rather than left out.

    The diagnostics relay has no domain that carries the user's data, so this row says so
    and names where the app does read accounts and contacts: the local backup.
    """
    return {'state': 'not_run', 'value': None, 'reason': 'no_user_domain'}


def check_basic(fields):
    needed = ('product', 'version', 'build', 'serial')
    missing = [k for k in needed if not fields.get(k)]
    if missing:
        return {'state': 'not_run', 'value': None, 'reason': 'missing_identity', 'missing': missing}
    return {'state': 'ok', 'value': {k: fields.get(k) for k in needed}, 'reason': None}


def check_usage_logs(panic_list):
    count = len(panic_list or [])
    return {'state': 'ok', 'value': {'reports': count}, 'reason': None}


def run_all(fields, panic_list, parts_answer=None, gauge=None):
    """Run every check once and return them in the page's order.

    The relay answer and the battery read are passed in rather than taken here: they need
    the phone and the engine, and this module stays a description of what each row means.
    """
    out = []
    by_key = {cid: key for cid, _part, key in RELAY_PARTS}
    for cid, group in CHECKS:
        if cid == 'basic':
            result = check_basic(fields)
        elif cid == 'storage':
            result = check_storage(fields)
        elif cid == 'battery':
            result = check_battery(fields, gauge)
        elif cid == 'usage_logs':
            result = check_usage_logs(panic_list)
        elif cid == 'user':
            result = check_user()
        elif cid == 'statistics':
            result = check_statistics(gauge)
        else:
            result = check_part(parts_answer, by_key[cid])
        out.append({'id': cid, 'group': group, **result})
    return out
