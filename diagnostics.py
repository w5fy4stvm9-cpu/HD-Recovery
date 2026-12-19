"""The device checks the diagnostics page runs, and what each one can actually establish.

A check that cannot be established says so with its reason and does not produce a result.
Nothing here invents a verdict: the rows are what was read, and the page says plainly that
the list is a reference rather than a judgement about the phone.

Two rules decide every row here. A row says "normal" only when the numbers behind that
word were actually read: a charge percentage on its own is not a battery report, so the
battery row stands on the capacity the battery holds when full against the capacity it was
designed for, and names the numbers it did not get one by one.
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

# The component rows, and where each serial comes from: the node answer, and the key inside it.
# The camera nodes name their own positions (Front, Back, BackSuperWide, BackTelephoto), so the
# row asks for the position rather than assuming which cameras a model has.
NODE_PARTS = (
    ('display', 'display', 'panel'),
    ('front_camera', 'cameras', 'Front'),
    ('rear_camera', 'cameras', 'Back'),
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

    The health of a battery is the capacity it holds when full against the capacity it was
    designed for. That ratio is what this row stands on; charge, temperature and the two
    capacities are shown beside it when the phone reported them, and the row names the ones
    it did not instead of failing as a whole for the sake of one. The ratio is a capacity
    ratio: it is not the number Settings calls Maximum Capacity, which is not in this entry.
    """
    values = (gauge or {}).get('values') or {}
    charge = fields.get('battery')
    design = values.get('design_capacity')
    full = values.get('full_charge_capacity')
    ratio = values.get('capacity_ratio')
    if ratio is None:
        ratio = gauge_ratio(design, full)
    temperature = values.get('temperature')
    read = {
        'charge': charge,
        'design_capacity': design,
        'full_charge_capacity': full,
        'capacity_ratio': ratio,
        'max_capacity_percent': values.get('max_capacity_percent'),
        'temperature': temperature,
        'temperature_celsius': (None if temperature is None else
                                (round(temperature / 100.0, 2)
                                 if values.get('temperature_unit') == 'celsius_hundredths' else None)),
        'source': values.get('source', ''),
        'layout': values.get('layout', ''),
    }
    missing = [name for name, value in (('charge', charge), ('design_capacity', design),
                                        ('full_charge_capacity', full),
                                        ('temperature', temperature)) if value in (None, '')]
    read['missing'] = missing
    if ratio is not None:
        # The ratio is the measurement. Anything else the entry did not carry is named, not
        # turned into a missing row: a phone without a temperature still has a battery.
        return {'state': 'ok', 'value': read, 'reason': None, 'missing': missing}
    if any(read[name] not in (None, '') for name in ('charge', 'design_capacity',
                                                     'full_charge_capacity', 'temperature')):
        # Something was read: the row shows it and says which numbers are missing, rather than
        # turning the whole row into one sentence that covers none of them.
        return {'state': 'partial', 'value': read, 'reason': 'battery_numbers_missing',
                'missing': missing}
    return {'state': 'not_run', 'value': read, 'reason': 'no_battery_reading',
            'missing': missing}


def gauge_ratio(design, full):
    """The capacity ratio, computed here when a saved answer did not carry one."""
    if not design or not full:
        return None
    try:
        return int(round(int(full) * 100.0 / int(design)))
    except (TypeError, ValueError, ZeroDivisionError):
        return None


def check_statistics(gauge=None):
    """What the phone's own counters say: charge cycles, and the live power figures."""
    values = (gauge or {}).get('values') or {}
    # The row names the key it read, because two tools can print two different cycle counts for
    # one phone: which field each of them reads is the only way to settle that.
    read = {'cycle_count': values.get('cycle_count'),
            'cycle_source': ((gauge or {}).get('keys') or {}).get('cycle_count', ''),
            'voltage': values.get('voltage'),
            'amperage': values.get('amperage'),
            'source': values.get('source', '')}
    if read['cycle_count'] is None:
        return {'state': 'not_run', 'value': read, 'reason': 'no_cycle_count'}
    return {'state': 'ok', 'value': read, 'reason': None}


def check_part(answer, key):
    """One component row, answered by the serial the phone reports for it.

    The serial is the measurement, and it comes from a single IORegistry entry, which is the
    route that still answers on iOS 17.4 and later. A node that does not answer is absent for
    that generation, and the row names the nodes it asked; a node that answered without the
    key is a phone that does not report this part. Neither is "the part is missing".
    """
    state = (answer or {}).get('state') or 'not_read'
    values = (answer or {}).get('values') or {}
    serial = values.get(key)
    if serial:
        return {'state': 'ok', 'value': {'serial': serial, 'key': key, 'node': (answer or {}).get('node', '')},
                'reason': None}
    if state == 'refused':
        return {'state': 'not_run', 'value': None, 'reason': 'relay_deprecated'}
    if state == 'failed':
        return {'state': 'not_run', 'value': None, 'reason': 'relay_failed',
                'detail': (answer or {}).get('reason', '')}
    if state == 'absent':
        tried = (answer or {}).get('tried') or []
        return {'state': 'not_run', 'value': None, 'reason': 'node_absent',
                'tried': tried, 'kind': (answer or {}).get('reason', ''),
                'detail': (answer or {}).get('detail', '')}
    if state == 'reported':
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


def run_all(fields, panic_list, nodes=None, gauge=None):
    """Run every check once and return them in the page's order.

    The node answers and the battery read are passed in rather than taken here: they need the
    phone and the engine, and this module stays a description of what each row means.
    """
    out = []
    nodes = nodes or {}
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
            source, key = {cid: (source, key) for cid, source, key in NODE_PARTS}[cid]
            result = check_part(nodes.get(source), key)
        out.append({'id': cid, 'group': group, **result})
    return out
