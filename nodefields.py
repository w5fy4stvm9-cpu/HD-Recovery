"""The rows the details page used to point at, read from the entries that carry them.

Nine rows said "lives in an IORegistry node this build does not read". That sentence was the
program admitting it had not looked, and it was wrong in both directions: two of those values
are not in a node at all, and several are published where the same relay can read them.

What each read rests on:

  * the NAND's cell width. `idevicediagnostics ioregentry ASPStorage` is the entry
    libimobiledevice's own usage line names for the storage controller ("AppleARMPMUCharger,
    ASPStorage, ..."), and issue 263 carries the answer to "do you know how to read the type
    of NAND, such as MLC or TLC": try ASPStorage. The entry states it as
    default-bits-per-cell, and 1 = SLC, 2 = MLC, 3 = TLC is the mapping the jailbroken IOKit
    browser reads on that same entry (techgravy.net, 2014-11-14: root > N61AP > AppleARMPE >
    arm-io > AppleT7000IO > ans > AppleA7IOPV1 > AppleCSI > asp > ASPStorage).
  * a component serial. Every serial a camera node publishes ends in SerialNumString, and the
    part is the word the phone chose at the front of the key (issue 1623: a camera node's
    plist carrying BackSuperWideCameraModuleSerialNumString with a real value beside its
    Expected booleans). So a serial is taken only from a key that ends that way and names the
    part, never from a key that merely looks similar. The IR camera and the dot projector sit
    in the same node and both say "FrontIR", so the projector is claimed first and the words
    that name it are excluded from the camera's own row.
  * the Wi-Fi module. AppleBCMWLANCore is the Wi-Fi controller entry (issue 862 lists it among
    the registry keys of a Mac of the same generation). No public source names the keys it
    carries, so this row asks it for the two names that mean "which module is this" and
    prints whatever comes back with the key it came from. It is the only probe here whose key
    names are not confirmed by a source; the row names them when it fails.
  * what the cable cannot give at all. The Wi-Fi serial number is factory data: a repair guide
    for the 12 and later states that it cannot be obtained by connecting the phone to
    programming software and is read by taking the NAND off and reading it in a programmer
    (rewa.tech, 2025-02-19). libimobiledevice issue 1278 has the same answer from the other
    side: com.apple.mobile.internal SysCfgData, and "12 and above does not have these data".
    A row for such a value says where it lives instead of claiming a node it never asked.

A node that does not answer is reported with the names that were tried, and that is a
different sentence from a node that answered without the key.
"""

import plistlib

import iornodes

# The entries asked once per page gather. Each one is read a single time and every row that
# needs it reads the same answer, because five processes for one page is a page that feels
# broken on a slow cable.
NODES = ('ASPStorage', 'AppleBCMWLANCore', 'AppleSPU', 'ApplePearlSEPDriver',
         'AppleMultitouchDevice', 'AppleEmbeddedTouchEEPROMDriver')

# The NAND's cell width, as ASPStorage states it.
CELL_NODE = 'ASPStorage'
CELL_KEY = 'default-bits-per-cell'
CELL_TYPES = {1: 'SLC', 2: 'MLC', 3: 'TLC', 4: 'QLC'}

# The shape of a serial key in a component node, and the suffix that rules out the boolean the
# same node keeps beside it (BackSuperWideCameraModuleSerialNumStringExpected).
SERIAL_SUFFIX = 'SerialNumString'
EXPECTED_SUFFIX = 'Expected'

# The Wi-Fi controller entry and the two key names that mean "which module".
WIFI_NODE = 'AppleBCMWLANCore'
WIFI_MODULE_KEYS = ('ModuleInfo', 'ModuleName')

# field -> the words a key must carry, and the words that take it away from this row.
SERIAL_WORDS = {
    'dot_matrix': (('StructuredLight', 'Projector'), ()),
    'front_ir': (('FrontIR',), ('StructuredLight', 'Projector')),
    'proximity': (('Proximity',), ()),
    'ambient': (('Ambient',), ()),
    'cover': (('Coverglass', 'CoverGlass'), ()),
    'vibrator': (('Vibrator', 'Haptic'), ()),
    'wifi_serial': (('WiFiSerial', 'WLANSerial'), ()),
}

# The fields whose value is factory data on the NAND when no entry names it.
NAND_ONLY = ('wifi_serial',)


def _typed(text):
    """Every key in one entry with the value the phone gave it, whatever its type.

    `iornodes.parse` keeps the strings, because a serial is a string. A cell width is a
    number, so this walk keeps numbers too, and a boolean is dropped: no row here is a flag.
    """
    try:
        data = plistlib.loads((text or '').encode('utf-8'))
    except Exception:  # noqa: BLE001 - an unreadable answer is no answer
        return {}
    found = {}

    def walk(node):
        if isinstance(node, dict):
            for key, value in node.items():
                if isinstance(value, bool):
                    continue
                if key not in found and isinstance(value, (str, int, float)) and value != '':
                    found[str(key)] = value
                walk(value)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    walk(data)
    return found


def _read(value, source):
    return {'state': 'read', 'value': str(value).strip(), 'source': source,
            'tried': [], 'reason': ''}


def _absent(tried, reason):
    return {'state': 'absent', 'value': '', 'source': '', 'tried': list(tried), 'reason': reason}


class Probe:
    """One phone's entries, read once, and the fields they carry.

    Nothing here is measured and nothing is inferred from a neighbouring key: a row either
    carries the value an entry published, with that entry and key beside it, or the reason no
    entry named it.
    """

    def __init__(self, root):
        self.root = root
        self._entries = {}
        self._camera = None
        self._sources = None

    def entry(self, node):
        if node not in self._entries:
            try:
                answer = iornodes.entry(self.root, node)
            except Exception as error:  # noqa: BLE001 - no device or no engine is a state
                answer = {'state': 'absent', 'node': node, 'values': {}, 'reason': 'failed',
                          'detail': str(error)[:120], 'raw': ''}
            self._entries[node] = answer
        return self._entries[node]

    def typed(self, node):
        answer = self.entry(node)
        if answer.get('state') != 'reported':
            return {}
        return _typed(answer.get('raw') or '')

    def camera(self):
        if self._camera is None:
            try:
                self._camera = iornodes.cameras(self.root)
            except Exception as error:  # noqa: BLE001
                self._camera = {'state': 'absent', 'node': '', 'values': {}, 'tried': [],
                                'reason': 'failed', 'detail': str(error)[:120], 'raw': ''}
        return self._camera

    def sources(self):
        """Every entry that answered, as (node, {key: value}), camera node first.

        The camera node is the one that answered out of the eighteen names iornodes asks, and
        it is read once more for its typed keys: the camera helper keeps the positions it
        parsed, and a serial key that is not one of those positions would be lost.
        """
        if self._sources is None:
            pairs = []
            camera = self.camera()
            if camera.get('state') == 'reported':
                values = _typed(camera.get('raw') or '')
                if values:
                    pairs.append((camera.get('node') or '', values))
            for node in NODES:
                values = self.typed(node)
                if values:
                    pairs.append((node, values))
            self._sources = pairs
        return self._sources

    def storage_type(self):
        """The NAND's cell width, or why no entry named it."""
        source = '%s/%s' % (CELL_NODE, CELL_KEY)
        bits = self.typed(CELL_NODE).get(CELL_KEY)
        if isinstance(bits, int):
            return _read(CELL_TYPES.get(bits, bits), source)
        if self.entry(CELL_NODE).get('state') == 'reported':
            return _absent([source], 'not_in_nodes')
        return _absent([source], 'nand_syscfg')

    def wifi_module(self):
        """Which Wi-Fi module the phone carries, if the controller entry names it."""
        tried = ['%s/%s' % (WIFI_NODE, key) for key in WIFI_MODULE_KEYS]
        values = self.typed(WIFI_NODE)
        for key in WIFI_MODULE_KEYS:
            value = values.get(key)
            if isinstance(value, str) and value.strip():
                return _read(value, '%s/%s' % (WIFI_NODE, key))
        return _absent(tried, 'not_in_nodes')

    def serial(self, field):
        """One part's serial, from the first key that ends in SerialNumString and names it."""
        words, avoid = SERIAL_WORDS[field]
        tried = []
        for node, values in self.sources():
            tried.append(node)
            for key, value in values.items():
                name = str(key)
                if not name.endswith(SERIAL_SUFFIX) or name.endswith(EXPECTED_SUFFIX):
                    continue
                lowered = name.lower()
                if any(word.lower() in lowered for word in avoid):
                    continue
                if not any(word.lower() in lowered for word in words):
                    continue
                if isinstance(value, str) and value.strip():
                    return _read(value, '%s/%s' % (node, name))
        return _absent(tried, 'nand_syscfg' if field in NAND_ONLY else 'not_in_nodes')


def read(root):
    """Every field this module reads, each with its value and the entry it came from."""
    probe = Probe(root)
    out = {'storage_type': probe.storage_type(), 'wifi_module': probe.wifi_module()}
    for field in SERIAL_WORDS:
        out[field] = probe.serial(field)
    return out
