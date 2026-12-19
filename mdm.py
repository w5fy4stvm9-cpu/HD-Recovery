"""Whether the phone is managed, read from what the phone answers - a read, never a change.

Every call in this module is an `ideviceinfo` query of one lockdown domain, the same read the
rest of the page does. Nothing here writes, removes, bypasses or works around an enrollment, a
supervision flag, a configuration profile or an activation record, and there is deliberately no
code path to one: a technician who wants the device released asks the organization, and the
card says so in one sentence.

What the phone answers, and what each answer rests on:

  * supervision. `com.apple.mobile.chaperone` carries `DeviceIsChaperoned`, which is the
    lockdown answer for "is this phone supervised". libimobiledevice issue 515 ("MDM detect")
    answers the question with exactly that query, and pymobiledevice3 issue 1073 records the
    limit that matters here: the key answers once the phone is set up, not while it sits in
    Setup.app.
  * the organization and the enrollment id. A management profile's own record is not a lockdown
    domain: the profile list is served by the MCInstall service (com.apple.mobile.MCInstall,
    pymobiledevice3's mobile_config service), and this build's engine carries no client for it.
    The two domains that can carry a copy are asked anyway -
    `com.apple.mobile.cloud_configuration` (CloudConfigurationDetails, the record an Apple
    Business Manager enrollment writes on the phone) and `com.apple.mgmt.ExternalId` (the id an
    MDM writes when it enrolls the phone) - and a value is shown only when the phone actually
    answered with it. When neither answers, the row says where the answer lives rather than
    inferring an enrollment from a neighbouring fact.

The distinction the rows keep: a call that failed is not a phone that said no. A failed call is
reported as a failed call, so a cable problem never turns into "not managed" on a customer's
phone.
"""

import plistlib

import core as c
import extensions as x

# The three domains asked. Each is a lockdown GetValue, which is a read.
CHAPERONE = 'com.apple.mobile.chaperone'
CLOUD = 'com.apple.mobile.cloud_configuration'
MGMT = 'com.apple.mgmt.ExternalId'

# The keys each answer is read from, in the order they are looked for.
SUPERVISED_KEYS = ('DeviceIsChaperoned', 'IsSupervised')
ORG_KEYS = ('OrganizationName', 'PayloadOrganization')
ORG_ID_KEYS = ('OrganizationUUID', 'OrganizationID')
ENROLLMENT_KEYS = ('ExternalId', 'EnrollmentID')

# The dictionary a cloud configuration answer keeps its record in.
CLOUD_DETAILS = 'CloudConfigurationDetails'

# Where each answer was read from, as the page names it: the domain, and the key is added to
# the path when a value is taken from it.
SOURCE = {'supervised': 'lockdown/%s' % CHAPERONE,
          'cloud': 'lockdown/%s/%s' % (CLOUD, CLOUD_DETAILS),
          'mgmt': 'lockdown/%s' % MGMT}


def _pairs(text):
    """An answer printed as `key: value` lines, when it is not a property list."""
    out = {}
    for line in (text or '').splitlines():
        if ':' not in line:
            continue
        key, _, value = line.partition(':')
        key = key.strip()
        if key and ' ' not in key and key.isprintable() and not key.startswith(('<', '?')):
            out[key] = value.strip()
    return out


def _domain(root, udid, domain):
    """One lockdown domain as the phone answers it, or the reason it did not answer.

    A non-zero exit is the phone (or the cable) refusing, and it is kept as its own state: the
    caller reports it as a failed call, never as an empty answer that means "nothing here".
    """
    try:
        tool = x.tool(root, 'ideviceinfo')
        rc, out = c.command([tool, '-u', udid, '-q', domain, '-x'], c.env_for(root), 20)
    except (OSError, ValueError) as error:
        return {'state': 'failed', 'values': {}, 'detail': str(error)[:160]}
    text = (out or '').strip()
    if rc != 0:
        return {'state': 'failed', 'values': {}, 'detail': text[:200]}
    # ideviceinfo writes its warnings to the same stream, so the property list is taken from
    # the first XML marker rather than from the first character.
    start = min([at for at in (text.find('<?xml'), text.find('<plist')) if at >= 0] or [0])
    try:
        data = plistlib.loads(text[start:].encode('utf-8'))
    except Exception:  # noqa: BLE001 - a scalar-only answer comes back as key: value lines
        data = _pairs(text)
    return {'state': 'reported', 'values': data if isinstance(data, dict) else {}, 'detail': ''}


def _word(value):
    """A yes or no as the phone stated it, or '' when the value is neither."""
    if isinstance(value, bool):
        return 'true' if value else 'false'
    text = str(value or '').strip().lower()
    return text if text in ('true', 'false', 'yes', 'no', '1', '0') else ''


def _text(value):
    """One published string, trimmed, or '' when the value is not one."""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        value = str(value)
    if not isinstance(value, str):
        return ''
    return value.strip()[:120]


class Probe:
    """One phone's management answers, each domain asked once per page."""

    def __init__(self, root, udid):
        self.root = root
        self.udid = udid
        self._answers = {}

    def domain(self, name):
        if name not in self._answers:
            self._answers[name] = _domain(self.root, self.udid, name)
        return self._answers[name]

    def values(self, name):
        return dict(self.domain(name).get('values') or {})

    def details(self):
        """The cloud configuration record, which a prepared phone keeps as a nested dictionary."""
        values = self.values(CLOUD)
        inner = values.get(CLOUD_DETAILS)
        return dict(inner) if isinstance(inner, dict) else {}

    def _found(self, keys, sources):
        """The first of `keys` that a source answered with, and the source that carried it."""
        for source, values in sources:
            for key in keys:
                value = _text(values.get(key))
                if value:
                    return value, '%s/%s' % (source, key)
        return '', ''

    def supervised(self):
        word = _word(self.values(CHAPERONE).get(SUPERVISED_KEYS[0]))
        if word:
            return {'state': 'read', 'value': word,
                    'source': '%s/%s' % (SOURCE['supervised'], SUPERVISED_KEYS[0])}
        if _word(self.details().get(SUPERVISED_KEYS[1])):
            return {'state': 'read', 'value': _word(self.details().get(SUPERVISED_KEYS[1])),
                    'source': '%s/%s' % (SOURCE['cloud'], SUPERVISED_KEYS[1])}
        answer = self.domain(CHAPERONE)
        if answer.get('state') == 'failed':
            return {'state': 'failed', 'value': '', 'source': SOURCE['supervised'],
                    'detail': answer.get('detail', '')}
        return {'state': 'absent', 'value': '', 'source': SOURCE['supervised'], 'detail': ''}

    def organization(self):
        value, source = self._found(ORG_KEYS, [(SOURCE['cloud'], self.details()),
                                               (SOURCE['mgmt'], self.values(MGMT)),
                                               (SOURCE['supervised'], self.values(CHAPERONE))])
        if value:
            return {'state': 'read', 'value': value, 'source': source}
        return {'state': 'absent', 'value': '', 'source': SOURCE['cloud'], 'detail': ''}

    def organization_id(self):
        value, source = self._found(ORG_ID_KEYS, [(SOURCE['cloud'], self.details()),
                                                  (SOURCE['mgmt'], self.values(MGMT))])
        if value:
            return {'state': 'read', 'value': value, 'source': source}
        return {'state': 'absent', 'value': '', 'source': SOURCE['cloud'], 'detail': ''}

    def enrollment_id(self):
        value, source = self._found(ENROLLMENT_KEYS, [(SOURCE['mgmt'], self.values(MGMT)),
                                                      (SOURCE['cloud'], self.details())])
        if value:
            return {'state': 'read', 'value': value, 'source': source}
        return {'state': 'absent', 'value': '', 'source': SOURCE['mgmt'], 'detail': ''}


def read(root, udid=''):
    """Every management fact this build reads, each with the answer it came from.

    The udid is passed in because the page already holds it; a page that has none asks for it
    once, and a phone that is not there leaves every row with its own reason.
    """
    if not udid:
        try:
            udid = x.normal_id(root)
        except (ValueError, OSError):
            return {'supervised': {'state': 'failed', 'value': '', 'source': SOURCE['supervised'],
                                   'detail': 'no device'},
                    'organization': {'state': 'absent', 'value': '', 'source': SOURCE['cloud'],
                                     'detail': ''},
                    'organization_id': {'state': 'absent', 'value': '', 'source': SOURCE['cloud'],
                                        'detail': ''},
                    'enrollment_id': {'state': 'absent', 'value': '', 'source': SOURCE['mgmt'],
                                      'detail': ''}}
    probe = Probe(root, udid)
    return {'supervised': probe.supervised(), 'organization': probe.organization(),
            'organization_id': probe.organization_id(),
            'enrollment_id': probe.enrollment_id()}
