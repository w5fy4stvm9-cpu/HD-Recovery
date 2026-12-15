"""The device checks the diagnostics page runs, and what each one can actually establish.

A check that cannot be established says so with its reason and does not produce a result.
Nothing here invents a verdict: the rows are what was read, and the page says plainly that
the list is a reference rather than a judgement about the phone.
"""

# The order the page shows, in the order the reference tool lists them.
CHECKS = (
    ('basic', 'basic'),
    ('storage', 'storage'),
    ('battery', 'battery'),
    ('usage_logs', 'usage_logs'),
    ('display', 'display'),
    ('front_camera', 'front_camera'),
    ('rear_camera', 'rear_camera'),
    ('face_id', 'face_id'),
)

# What a check needs before it can say anything. The ones that need the component records
# through the diagnostics relay are not wired yet, and they say that rather than showing a
# green row they did not earn.
NEEDS_RELAY = ('display', 'front_camera', 'rear_camera', 'face_id')


def plan():
    return [{'id': cid, 'state': 'pending', 'value': None, 'reason': None} for cid, _ in CHECKS]


def check_storage(fields):
    total = fields.get('storage_total')
    free = fields.get('storage_free')
    if not total or not free:
        return {'state': 'not_run', 'value': None, 'reason': 'no_storage_reading'}
    return {'state': 'ok', 'value': {'total': total, 'free': free}, 'reason': None}


def check_battery(fields):
    charge = fields.get('battery')
    if not charge:
        return {'state': 'not_run', 'value': None, 'reason': 'no_battery_reading'}
    return {'state': 'ok', 'value': {'charge': charge}, 'reason': None}


def check_basic(fields):
    needed = ('product', 'version', 'build', 'serial')
    missing = [k for k in needed if not fields.get(k)]
    if missing:
        return {'state': 'not_run', 'value': None, 'reason': 'missing_identity', 'missing': missing}
    return {'state': 'ok', 'value': {k: fields.get(k) for k in needed}, 'reason': None}


def check_usage_logs(panic_list):
    count = len(panic_list or [])
    return {'state': 'ok', 'value': {'reports': count}, 'reason': None}


def check_relay(ident):
    return {'state': 'not_run', 'value': None, 'reason': 'relay_not_wired'}


def run_all(fields, panic_list):
    """Run every check once and return them in the page's order."""
    out = []
    for cid, _ in CHECKS:
        if cid == 'basic':
            result = check_basic(fields)
        elif cid == 'storage':
            result = check_storage(fields)
        elif cid == 'battery':
            result = check_battery(fields)
        elif cid == 'usage_logs':
            result = check_usage_logs(panic_list)
        else:
            result = check_relay(cid)
        out.append({'id': cid, **result})
    return out
