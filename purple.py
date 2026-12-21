"""Purple mode: the half of the route this program drives, and the place where it stops.

His route, in his words: the phone goes into DFU, is connected with a DCSD cable or any cable
that carries UART, and a press puts it in purple mode; from there SysCfg is read and written,
Wi-Fi is done, and the software is erased and restored, all without lifting the NAND.

His correction, which this file follows: purple mode has nothing to do with checkm8. The images
are Apple-signed, and a DFU bootrom takes an Apple-signed stage 1 for its own board, so a phone
that was never pwned is the normal case, not an exception. The exploit words belong to the
Arduino page and are not used here.

What this module does is the upload: stage 1 runs, stage 2 runs, the boot-args are set, the Diags
image is sent and booted. That is the sequence `boot.sh` in his usbliter8-diag folder runs, and
this module runs the same steps with a result for each one and the reason when one fails. Stage 1
and stage 2 come from the folder when it has them and from the matching IPSW when it does not;
the Diags image only ever comes from the folder.

The images are his and they stay his. Nothing here is bundled with the program, nothing here
downloads an image, and the page reads only the folder he chooses. A board with no image in
that folder is a row that says so, never a row that disappears: the absence is the answer.

What is grounded, and what is not:

  * The board table is `device_ids.json`, which this program already ships: Apple's own CPID
    and board IDs out of its signed IPSWs. It starts at iPhone8,1, so the A7 and A8 iPhones in
    his folder are not in it; those three boards carry their chip from the public CHIP tag
    table and say so, and the board name is the one the phone prints in DFU.
  * The file names are his: `iBSS.<board>.img4`, `iBEC.<board>.img4` or `iBoot.<board>.img4`,
    `diag.<board>.img4` in the Purple folder, and `ibss.raw` with `diag.img4` in the
    usbliter8-diag tree. A board matches a name when the board's own name starts with the
    token in the file, longest token first, so `N71m` wins over `N71` for N71MAP.
  * The IM4P type inside the file is read before it is sent. A file that calls itself `ibss`
    is not sent as a Diags image, and a file that calls itself something else is not sent as
    stage 1. A file that names no type at all is sent, and the step says so.
  * The IPSW is read for one thing only: the `iBSS` and `iBEC` members its own identity for
    this board names. Nothing is checked against Apple's signing server: a signed file does not
    stop being signed because Apple stopped handing it out, and this route does not ask.
"""
import json
import plistlib
import re
import time
import zipfile
from pathlib import Path

import core
import devicenames
import devicetable

# The chips this page's table carries: the A9 to A13 phones Apple's own file lists, plus the
# three A7/A8 boards his folder carries. The chip is shown as information; nothing in the route
# depends on it.
PURPLE_CHIPS = ('0x8960', '0x7000', '0x7001', '0x8000', '0x8003', '0x8010', '0x8011',
                '0x8015', '0x8020', '0x8027', '0x8030')

# Three boards the folder carries and Apple's file in this build does not. The chip comes from
# the CHIP tag table (0x8960 A7, 0x7000 A8); the board name is the one the phone prints. This
# build does not turn either into a model name, because the model is not what the row is for.
EXTRA = (
    {'board': 'n51ap', 'chip': '0x8960', 'product': 'iPhone6,1'},
    {'board': 'n56ap', 'chip': '0x7000', 'product': 'iPhone7,1'},
    {'board': 'n61ap', 'chip': '0x7000', 'product': 'iPhone7,2'},
)

# The iPads, by the name a technician uses. Two sources, kept apart:
#
#   * the names from ipsw.info's iPad list (fetched 19 Dec 2026), each beside its board;
#   * the five his folder carries that the list does not name, from him (19 Dec 2026), with the
#     model numbers he gave. The folder's own payloads agree: iBSS.J71S says `iBootStage1 for
#     ipad6f` (the iPad6,x family) and iBoot.J71B says `iBoot for ipad7b` (iPad7,x), while
#     iBSS.J120 and iBSS.J207 carry the same A10X build, iBoot-3406.60.10, both dated 2017.
#     His NAND sheet has no A9/A10/A10X generation at all, so it is not evidence here and is
#     not used as any.
#
# The J71S/J71T split has its own source, his (19 Dec 2026), and it is why the letter is in the
# board code: A9 is the one generation built on two processes, S8000 by Samsung at 14 nm and
# S8003 by TSMC at 16 nm. In the iPad 5th Gen Apple put the letter in the board code itself -
# J71sAP/J71tAP for Wi-Fi, J72sAP/J72tAP for cellular - so iBSS, DeviceTree and kernelcache are
# steered to the right die definitions inside one shared IPSW. The same split appears as N71 /
# N71m on the iPhone 6s and N66 / N66m on the 6s Plus. That is why j71s and j71t are two boards
# here and never one device, and why a board whose code carries the letter says which die it is.
#
# A board no source names would carry an empty name and be marked uncertain; after these five
# there is none in his folder.
IPADS = (
    {'board': 'j71', 'name': 'iPad Air (WiFi)'},
    {'board': 'j72', 'name': 'iPad Air (Cellular)'},
    {'board': 'j73', 'name': 'iPad Air (China)'},
    {'board': 'j71s', 'name': 'iPad 5th Gen (2017)', 'models': 'iPad6,11 / iPad6,12',
     'chip': '0x8000', 'chip_name': 'A9', 'die': 'Samsung S8000 (14 nm)'},
    {'board': 'j71t', 'name': 'iPad 5th Gen (2017)', 'models': 'iPad6,11 / iPad6,12',
     'chip': '0x8003', 'chip_name': 'A9', 'die': 'TSMC S8003 (16 nm)'},
    {'board': 'j71b', 'name': 'iPad 6th Gen (2018)', 'models': 'iPad7,5 / iPad7,6',
     'chip': '0x8010', 'chip_name': 'A10 Fusion'},
    {'board': 'j81', 'name': 'iPad Air 2 (WiFi)'},
    {'board': 'j82', 'name': 'iPad Air 2 (Cellular)'},
    {'board': 'j85', 'name': 'iPad mini 2 (WiFi)'},
    {'board': 'j86', 'name': 'iPad mini 2 (Cellular)'},
    {'board': 'j87', 'name': 'iPad mini 2 (China)'},
    {'board': 'j96', 'name': 'iPad mini 4 (WiFi)'},
    {'board': 'j97', 'name': 'iPad mini 4 (Cellular)'},
    {'board': 'j99a', 'name': 'iPad Pro 12.9-inch (Cellular)'},
    {'board': 'j120', 'name': 'iPad Pro 12.9-inch 2nd Gen (2017)', 'models': 'iPad7,1 / iPad7,2',
     'chip': '0x8011', 'chip_name': 'A10X Fusion'},
    {'board': 'j127', 'name': 'iPad Pro 9.7-inch (WiFi)'},
    {'board': 'j128', 'name': 'iPad Pro 9.7-inch (Cellular)'},
    {'board': 'j171', 'name': 'iPad 8 (WiFi)'},
    {'board': 'j172', 'name': 'iPad 8 (Cellular)'},
    {'board': 'j207', 'name': 'iPad Pro 10.5-inch (2017)', 'models': 'iPad7,3 / iPad7,4',
     'chip': '0x8011', 'chip_name': 'A10X Fusion'},
)

IMAGE = re.compile(r'^(iBSS|iBEC|iBoot|diag)\.([A-Za-z0-9]+)\.img4$', re.IGNORECASE)
RAW_IBSS = 'ibss.raw'
RAW_DIAG = 'diag.img4'

# What a step expects the file to call itself, and what a file that names nothing is called.
TYPE_FOR = {'ibss': ('ibss',), 'stage2': ('ibec', 'ibot'), 'diag': ('diag',)}

# Upload windows. A 6 MB Diags image over USB 2 takes a few seconds; the window is the point
# where a cable that has stopped moving is called stopped rather than waited on forever.
UPLOAD_SECONDS = 240
COMMAND_SECONDS = 30
RECOVERY_SECONDS = 25.0
AFTER_SECONDS = 4.0


def _read_json(path):
    try:
        return json.loads(Path(path).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}


def im4p_type(path):
    """The four-character type an IMG4 file names itself with, or '' when it names none.

    The file starts with a DER sequence holding `IM4P` and then the type: `ibss` for stage 1,
    `ibec` for stage 2, `diag` for the Diags image. One file in his folder carries `none`,
    which is a real answer: the file does not say what it is, and a step that reads it says so
    instead of pretending the name on disk is a type.
    """
    try:
        with open(path, 'rb') as handle:
            head = handle.read(128)
    except OSError:
        return ''
    at = head.find(b'IM4P')
    if at < 0:
        return ''
    # The type follows the tag inside a DER octet string: `IM4P`, two tag bytes, then four
    # printable characters. Reading the first four bytes after the tag reads the tag itself.
    found = re.search(rb'[ -~]{4}', head[at + 4:at + 40])
    return found.group(0).decode('ascii') if found else ''


def ipsw_images(path, board):
    """The iBSS and iBEC a board's own identity names inside an IPSW, and the version they came from.

    The board is matched on `Info.DeviceClass`, which is the same word the phone prints as
    MODEL in DFU, so a manifest for another board is refused rather than used. Nothing is
    written here; the members are only located.

    A DFU bootrom takes an Apple-signed stage 1 for its own board, and a signed file does not
    stop being signed when Apple stops handing it out, so an older IPSW is usable for these two
    files. The board has to match: another board's iBSS is a different program for different
    hardware, not a signing question.
    """
    p = Path(str(path or ''))
    if not p.is_file() or p.suffix.lower() != '.ipsw':
        return {'ok': False, 'reason': 'not-an-ipsw'}
    try:
        with zipfile.ZipFile(p) as archive:
            entry = archive.getinfo('BuildManifest.plist')
            if entry.file_size > 32 * 1024 * 1024:
                return {'ok': False, 'reason': 'not-an-ipsw'}
            manifest = plistlib.loads(archive.read(entry))
    except (KeyError, OSError, zipfile.BadZipFile, plistlib.InvalidFileException, ValueError):
        return {'ok': False, 'reason': 'not-an-ipsw'}
    wanted = str(board or '').lower()
    if not wanted:
        return {'ok': False, 'reason': 'no-board'}
    # A board code is the start of the identity's own class: his folder names j71s, Apple's
    # manifest carries j71sap. The exact class wins when both are present, and j71s never
    # matches j71tap, which is the other die of the same iPad.
    matches = []
    for identity in manifest.get('BuildIdentities') or []:
        info = identity.get('Info') or {}
        device_class = str(info.get('DeviceClass', '')).lower()
        if device_class == wanted:
            matches.insert(0, identity)
        elif device_class.startswith(wanted):
            matches.append(identity)
    seen = bool(matches)
    for identity in matches:
        info = identity.get('Info') or {}
        entries = identity.get('Manifest') or {}
        members = {}
        for key, kind in (('iBSS', 'ibss'), ('iBEC', 'stage2')):
            member = str(((entries.get(key) or {}).get('Info') or {}).get('Path') or '')
            if member:
                members[kind] = member
        if not members:
            continue
        return {'ok': True, 'reason': '', 'members': members, 'path': str(p),
                'version': str(manifest.get('ProductVersion') or ''),
                'build': str(manifest.get('ProductBuildVersion') or ''),
                'product': str(info.get('ProductType') or '')}
    return {'ok': False, 'reason': 'no-ibss-in-ipsw' if seen else 'no-board-in-ipsw',
            'board': wanted}


def stage_images(row, ipsw_path, dest, prefer_ipsw=False):
    """Stage 1 and stage 2 for a board: the folder's own files, then the IPSW's for what is missing.

    The Diags image is never taken from an IPSW, because it is not in one: it comes from the
    folder or the run cannot start. An extracted file is written under the program's own data
    folder, never into the folder he chose and never into the repository, and its IM4P type is
    read back before it is used.
    """
    files = dict((row or {}).get('files') or {})
    need = [kind for kind in ('ibss', 'stage2') if not files.get(kind)]
    if prefer_ipsw:
        # A borrowed diag comes from an old factory build, so its stage 1 is taken from the old
        # end of what is available even when the folder carries one. The caller says why.
        need = ['ibss', 'stage2']
    if not need:
        return {'ok': True, 'reason': '', 'files': files,
                'source': {'kind': 'folder', 'version': '', 'build': '', 'members': {}}}
    if not ipsw_path:
        return {'ok': False, 'reason': 'no-ibss' if 'ibss' in need else 'no-stage2'}
    found = ipsw_images(ipsw_path, (row or {}).get('board', ''))
    if not found.get('ok'):
        return {'ok': False, 'reason': found.get('reason', 'no-board-in-ipsw'),
                'board': found.get('board', '')}
    taken = {}
    for kind in need:
        member = found['members'].get(kind)
        if not member:
            return {'ok': False, 'reason': 'no-ibss-in-ipsw' if kind == 'ibss' else 'no-ibec-in-ipsw'}
        try:
            with zipfile.ZipFile(found['path']) as archive:
                data = archive.read(member)
        except (KeyError, OSError, zipfile.BadZipFile, ValueError):
            return {'ok': False, 'reason': 'extract-failed'}
        if len(data) > 8 * 1024 * 1024:
            return {'ok': False, 'reason': 'too-large'}
        target = Path(dest) / (str((row or {}).get('board', 'board')) + '-' + kind + '.im4p')
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        except OSError:
            return {'ok': False, 'reason': 'extract-failed'}
        kind_found = im4p_type(target)
        allowed = ('ibss',) if kind == 'ibss' else ('ibec', 'ibot')
        if kind_found and kind_found not in allowed:
            return {'ok': False, 'reason': 'not-ibss' if kind == 'ibss' else 'not-ibec',
                    'found': kind_found}
        suffix = ' · iOS %s (%s)' % (found['version'], found['build']) if found['version'] else ''
        files[kind] = {'name': member + suffix, 'path': str(target), 'type': kind_found}
        taken[kind] = member
    return {'ok': True, 'reason': '', 'files': files,
            'source': {'kind': 'ipsw', 'version': found['version'], 'build': found['build'],
                       'members': taken, 'product': found.get('product', '')}}


# The diag a board may borrow when its own is not in the folder, and why. His rules (19 Dec
# 2026): D101 takes D10's diag (same T8010, the modem differs, Qualcomm against Intel); D20 and
# D21 take the D2X diag (same T8015 family); N66m and N71m take N66's and N71's; N69 takes
# N69u's. A borrowed diag is never a match: the row carries its own word, the reason, and
# "not tested", and with the fallback switched off the program refuses instead.
# The two A9 dies, by the CPID the bootrom prints. His source for the J71S/J71T split says the
# letter is the die, and ipsw.me's own device data (which reads Apple's board identities) gives
# the number for each board: N71AP 0x8000 / N71mAP 0x8003, N66AP 0x8000 / N66mAP 0x8003,
# N69AP 0x8003 / N69uAP 0x8000, J71sAP 0x8000 / J71tAP 0x8003 (fetched 19 Dec 2026). The
# `m`/`u` letter is not a rule on its own: on the 6s it marks the TSMC die, on the SE it marks
# the Samsung one, so the table is by board and never by pattern.
A9_DIES = {
    'n71ap': ('0x8000', 's8000'),
    'n71map': ('0x8003', 's8003'),
    'n66ap': ('0x8000', 's8000'),
    'n66map': ('0x8003', 's8003'),
    'n69ap': ('0x8003', 's8003'),
    'n69uap': ('0x8000', 's8000'),
    'j71s': ('0x8000', 's8000'),
    'j71t': ('0x8003', 's8003'),
}
A9_DIE_SOURCE = 'ipsw.me device data (CPID per board identity), fetched 19 Dec 2026'

# The Diags image a board may borrow, in the order it may borrow it: die match first, then the
# same board, then the rest of the generation. Each entry is (donor, reason). The first donor
# that has a diag in the folder wins; the row says which one and why, and stays "not tested".
#
# The order is by the CPIDs above, not by the letters: N69 is the S8003 part, so its die matches
# are N71m and N66m, and N69u is the same board with the other die. That is the reverse of the
# chain as it first read, and it is reported as a correction rather than applied quietly.
FALLBACK_DIAG = {
    'd101': (('d10', 'same-soc-different-modem'),),
    'd20': (('d2x', 'same-soc'),),
    'd21': (('d2x', 'same-soc'),),
    'n71m': (('n66m', 'same-die'), ('n71', 'same-board-different-die')),
    'n66m': (('n71m', 'same-die'), ('n66', 'same-board-different-die')),
    'n69': (('n71m', 'same-die'), ('n66m', 'same-die'),
            ('n69u', 'same-board-different-die'),
            ('n71', 'same-generation-other-die'), ('n66', 'same-generation-other-die')),
}

# The reason a borrowed diag carries, as a catalogue key so the page can read it in any language.
WHY_TEXT = {
    'same-soc-different-modem': 'тот же чип, другой модем',
    'same-soc': 'то же семейство чипа',
    'same-board-different-die': 'та же плата, другой кристалл',
    'same-board': 'та же плата',
    'same-die': 'тот же кристалл A9',
    'same-generation-other-die': 'то же поколение, другой кристалл',
}

# What a diagnostics payload says about itself when it is not wrapped as `diag`: the A12/A13
# images in his usbliter8-diag tree are 4CC `ibec` with a factory banner inside, so a plain
# four-character read calls them stage 2. These are the banner words that decide otherwise.
DIAG_BANNER = ('hwte', 'sustaining', 'diag.release', 'apple diagnostics')


GENERATION_FAR_YEARS = 3


def image_generation(path):
    """The build a Diags or iBSS payload names for itself, and the date it was built.

    The payloads carry a factory banner: `factory_n71_pvt N71Casaval17C315aa ... 2015/08/14`
    on a diag, `iBoot-3406.50.244` on an iBSS. Nothing here maps that to a public iOS version,
    because a `casaval` build number is not one and a guessed mapping would be worse than the
    two numbers themselves. What is compared later is the build string and the date, both read
    from the file.
    """
    try:
        with open(path, 'rb') as handle:
            head = handle.read(262144)
    except OSError:
        return {'ok': False, 'reason': 'unreadable', 'tag': '', 'build': '', 'date': ''}
    return generation_from_bytes(head)


def generation_from_bytes(head):
    """The same reading, for a member read straight out of an IPSW."""
    text = (head or b'').decode('latin-1', 'replace')
    build = ''
    found = re.search(r'iBoot-([0-9][0-9A-Za-z.~-]*)', text)
    if found:
        build = 'iBoot-' + found.group(1)
    tag = ''
    found = re.search(r'(?i)((?:[a-z0-9_]+casaval[a-z0-9_]*)|(?:casaval_[a-z0-9_]+))', text)
    if found:
        tag = found.group(1)
    date = ''
    found = re.search(r'(20[0-9]{2})/([01][0-9])/([0-3][0-9])', text)
    if found:
        date = '%s-%s-%s' % (found.group(1), found.group(2), found.group(3))
    return {'ok': bool(tag or build or date), 'reason': '' if (tag or build or date) else 'no-banner',
            'tag': tag, 'build': build, 'date': date}


def ipsw_stage1_generation(path, board):
    """The build and date the IPSW's own iBSS prints, read from the member without extracting it."""
    found = ipsw_images(path, board)
    if not found.get('ok'):
        return {'ok': False, 'reason': found.get('reason', 'no-board-in-ipsw'),
                'tag': '', 'build': '', 'date': ''}
    member = (found.get('members') or {}).get('ibss')
    if not member:
        return {'ok': False, 'reason': 'no-ibss-in-ipsw', 'tag': '', 'build': '', 'date': ''}
    try:
        with zipfile.ZipFile(found['path']) as archive:
            with archive.open(member) as handle:
                head = handle.read(262144)
    except (KeyError, OSError, zipfile.BadZipFile, ValueError):
        return {'ok': False, 'reason': 'extract-failed', 'tag': '', 'build': '', 'date': ''}
    reading = generation_from_bytes(head)
    reading['version'] = found.get('version', '')
    reading['ipsw_build'] = found.get('build', '')
    return reading


def generation_gap(diag, stage1):
    """How far apart the borrowed diag and the stage 1 that will boot it are, and whether to warn.

    The measure is the build date both payloads print, which is a fact in the file. A payload
    with no date cannot be measured, and the page says that rather than guessing a distance.
    """
    def year(value):
        try:
            return int(str(value or '')[:4])
        except ValueError:
            return 0

    left, right = year((diag or {}).get('date')), year((stage1 or {}).get('date'))
    if not left or not right:
        return {'known': False, 'years': 0, 'far': False}
    years = abs(right - left)
    return {'known': True, 'years': years, 'far': years >= GENERATION_FAR_YEARS}


def oldest_ipsw(board, paths):
    """The oldest IPSW among those the program has been pointed at that carries this board.

    A borrowed diag from an old factory build can reject a DeviceTree or a memory map from a
    much newer iBSS, so the old end of what is available is the safer end. `available` here
    means exactly what it says: the IPSWs chosen for this board so far, newest or oldest, and
    the answer says how many were compared, so the page can state it instead of implying a
    library this program does not have.
    """
    usable = []
    for path in paths or []:
        found = ipsw_images(path, board)
        if not found.get('ok'):
            continue
        usable.append({'path': str(path), 'version': found.get('version', ''),
                       'build': found.get('build', '')})
    if not usable:
        return {'ok': False, 'reason': 'no-ipsw-for-board', 'count': 0}

    def key(entry):
        parts = []
        for piece in str(entry['version'] or '').split('.'):
            parts.append(int(piece) if piece.isdigit() else 0)
        while len(parts) < 3:
            parts.append(0)
        return tuple(parts)

    usable.sort(key=key)
    best = usable[0]
    return {'ok': True, 'reason': '', 'path': best['path'], 'version': best['version'],
            'build': best['build'], 'count': len(usable),
            'reason_key': 'oldest-of-many' if len(usable) > 1 else 'only-one'}


def classify(path):
    """(kind, why) for one image, from its own type string and its build banner.

    The 4CC alone is not enough: the A12/A13 diags carry `ibec` and would be sent as stage 2,
    which is the wrong program in the wrong slot. So the banner is read too, and `why` says
    which piece decided: `fourcc`, `banner`, `fourcc+banner`, or `none` when the file names
    nothing and the name on disk is all there is.
    """
    try:
        with open(path, 'rb') as handle:
            head = handle.read(8192)
    except OSError:
        return ('unknown', 'none')
    fourcc = im4p_type(path).lower()
    text = head.lower()
    if fourcc == 'diag':
        return ('diag', 'fourcc')
    if fourcc == 'ibss' or b'ibootstage1' in text:
        return ('ibss', 'fourcc' if fourcc == 'ibss' else 'banner')
    if any(marker.encode() in text for marker in DIAG_BANNER):
        return ('diag', 'banner')
    if fourcc in ('ibec', 'ibot') or b'ibootstage2' in text or b'iboot for ' in text:
        return ('stage2', 'fourcc+banner' if b'ibootstage2' in text else 'fourcc')
    return ('unknown', 'none')


def boards():
    """Every board this page can show, with the chip Apple's own file gives it.

    Apple's rows first, one per board class, because a phone in DFU prints its board class as
    MODEL and that is what the row is matched on. The three A7/A8 boards his folder carries
    follow, marked with the source of their chip. A board with no payload in the folder is a
    row here all the same: the page says there is nothing for it, which is the useful answer.
    """
    rows, seen = [], set()
    for row in devicetable.rows():
        if row.get('chip') not in PURPLE_CHIPS:
            continue
        for name in row.get('device_class') or []:
            key = str(name).lower()
            if not key or key in seen:
                continue
            seen.add(key)
            chip = row.get('chip', '')
            source = row.get('chip_name_source', '')
            if key in A9_DIES:
                # Apple's file in this build gives every A9 board the same CPID. The die is what
                # the chain below is ordered by, so the verified number wins and says where it
                # came from.
                chip = A9_DIES[key][0]
                source = A9_DIE_SOURCE
            rows.append({'board': key, 'chip': chip,
                         'chip_name': row.get('chip_name', ''),
                         'chip_source': source,
                         'product': row.get('product_type', ''),
                         'model': devicenames.marketing_name(row.get('product_type', '')),
                         'source': 'device_ids.json'})
    for row in EXTRA:
        if row['board'] in seen:
            continue
        seen.add(row['board'])
        named = devicetable.chip_name(row['chip']) or {}
        rows.append({'board': row['board'], 'chip': row['chip'],
                     'chip_name': named.get('name', ''), 'chip_source': named.get('source', ''),
                     'product': row.get('product', ''),
                     'model': devicenames.marketing_name(row.get('product', '')),
                     'source': 'chip tag table'})
    rows.sort(key=lambda r: (r['chip'], r['board']))
    return rows


def scan(folder):
    """What a folder holds, grouped by the board token in each file's name.

    Nothing is read but the directory entries and the first bytes of each image. A file whose
    name this build cannot place is kept in `unmatched` and shown, because a file that is in
    the folder and in no row is exactly the thing a technician would otherwise hunt for.
    """
    root = Path(str(folder or ''))
    if not root.is_dir():
        return {'ok': False, 'reason': 'no-folder', 'folder': str(root), 'payloads': {},
                'files': 0, 'unmatched': []}
    payloads, unmatched, count = {}, [], 0
    for path in sorted(root.rglob('*')):
        if not path.is_file() or path.name.startswith('._'):
            continue
        count += 1
        name = path.name
        match = IMAGE.match(name)
        if match:
            token = match.group(2).upper()
            named = 'ibss' if match.group(1).lower() == 'ibss' else \
                'diag' if match.group(1).lower() == 'diag' else 'stage2'
        elif name.lower() in (RAW_IBSS, RAW_DIAG):
            token = path.parent.name.upper()
            named = 'raw' if name.lower() == RAW_IBSS else 'diag'
        else:
            continue
        if not token:
            unmatched.append(name)
            continue
        kind, why = named, 'none'
        if named != 'raw':
            found, why = classify(path)
            # The file's own content wins over its name: a diag wrapped as ibec is a diag.
            if found in ('ibss', 'stage2', 'diag'):
                kind = found
        entry = payloads.setdefault(token, {})
        # Two files of one kind for one token: the first in name order wins, and the other is
        # named in `unmatched` rather than silently replacing it.
        if kind in entry:
            unmatched.append(name)
            continue
        entry[kind] = {'name': name, 'path': str(path), 'type': im4p_type(path),
                       'kind': kind, 'why': why, 'named': named}
    return {'ok': True, 'reason': '', 'folder': str(root), 'payloads': payloads,
            'files': count, 'unmatched': sorted(unmatched)}


def payload_for(board_name, payloads):
    """(files, token) for a board, longest matching token first, or ({}, '') when none does."""
    name = str(board_name or '').upper()
    if not name:
        return {}, ''
    best = ''
    for token in payloads:
        if name.startswith(token) and len(token) > len(best):
            best = token
    return (payloads.get(best) or {}), best


def row_state(row, files):
    """What the folder holds for one board, and the sentence key that says it.

    `kind` is what the set is, not what the board is: `img4` is the Purple folder's set, which
    this program drives with irecovery; `raw` is the usbliter8-diag set, whose stage 1 is sent
    by usbliter8ctl and not by this program; `none` is no file for this board at all.
    """
    if not files:
        return {'kind': 'none', 'complete': False, 'files': {},
                'status_key': 'В этой папке нет образов для этой платы.', 'status_fields': {}}
    kind = 'raw' if 'raw' in files else 'img4'
    if kind == 'raw':
        names = ', '.join(entry['name'] for entry in files.values())
        return {'kind': 'raw', 'complete': bool(files.get('raw') and files.get('diag')),
                'files': files,
                'status_key': 'Набор для другого загрузчика: {files}. В нём ibss.raw, а не IMG4, и это приложение его не отправляет.',
                'status_fields': {'files': names}}
    have = [label for label, key in (('iBSS', 'ibss'), ('iBEC', 'stage2'), ('diag', 'diag'))
            if key in files]
    missing = [label for label, key in (('iBSS', 'ibss'), ('iBEC/iBoot', 'stage2'), ('diag', 'diag'))
               if key not in files]
    complete = 'ibss' in files and 'diag' in files
    if complete:
        return {'kind': 'img4', 'complete': True, 'files': files,
                'status_key': 'Набор полный: {files}.', 'status_fields': {'files': ', '.join(have)}}
    return {'kind': 'img4', 'complete': False, 'files': files,
            'status_key': 'В папке нет: {missing}. Загрузку начать нельзя.',
            'status_fields': {'missing': ', '.join(missing)}}


def devices(rows):
    """The device-name picker: one entry per device a technician names, phones then iPads.

    A phone comes from Apple's own rows, so its name is the one `device_names.json` carries for
    that ProductType and its board is the class the phone prints. An iPad comes from the list
    below; when its board has no row in the table it is still listed, marked unsupported, so a
    technician holding that device learns why nothing can be chosen for it instead of finding
    it missing. A board the folder names and no source names is listed with no name at all.
    """
    out, seen = [], set()
    by_product = {}
    for row in rows:
        product = row.get('product') or ''
        if not product:
            continue
        by_product.setdefault(product, []).append(row)
    for product, group in by_product.items():
        first = group[0]
        key = 'phone:' + product
        if key in seen:
            continue
        seen.add(key)
        # `iPhone 6s+` is the source's spelling of `iPhone 6s Plus`; a trailing regional
        # qualifier is kept, because it names a different model, not a different style.
        out.append({'key': key, 'kind': 'phone',
                    'name': (first.get('model') or product).replace('+', ' Plus'),
                    'product': product, 'boards': [row['board'] for row in group],
                    'board': first['board'], 'chip': first.get('chip', ''),
                    'chip_name': first.get('chip_name', ''), 'models': '', 'die': '',
                    'supported': True, 'uncertain': False})
    boards_in_table = {row['board'] for row in rows}
    named = {entry['board']: entry for entry in IPADS}
    for board in sorted(boards_in_table | set(named)):
        if not board.startswith('j'):
            continue
        key = 'ipad:' + board
        if key in seen:
            continue
        seen.add(key)
        entry = named.get(board) or {}
        out.append({'key': key, 'kind': 'ipad', 'name': entry.get('name', ''),
                    'models': entry.get('models', ''),
                    'product': '', 'boards': [board], 'board': board,
                    'chip': entry.get('chip', ''), 'chip_name': entry.get('chip_name', ''),
                    'die': entry.get('die', ''),
                    'supported': board in boards_in_table,
                    'uncertain': not entry.get('name')})
    out.sort(key=lambda entry: (entry['kind'] != 'phone', entry['name'] or entry['board']))
    return out


def table(folder, payloads=None, allow_fallback=True):
    """The page's rows: every board, the files it has, what the set is, and the route it needs."""
    found = payloads if payloads is not None else scan(folder)
    rows, placed = [], set()
    for board in boards():
        files, token = payload_for(board['board'], found.get('payloads') or {})
        if token:
            placed.add(token)
        state = row_state(board, files)
        borrowed = None
        if allow_fallback and not files.get('diag') and token.lower() in FALLBACK_DIAG:
            for source, why in FALLBACK_DIAG[token.lower()]:
                donor = (found.get('payloads') or {}).get(source.upper()) or {}
                if not donor.get('diag'):
                    continue
                borrowed = dict(donor['diag'])
                borrowed['borrowed_from'] = source
                borrowed['borrowed_why'] = why
                files = {**files, 'diag': borrowed}
                state = row_state(board, files)
                state['fallback'] = True
                state['diag_from'] = source
                state['diag_why'] = why
                state['diag_generation'] = image_generation(borrowed.get('path', ''))
                state['status_key'] = 'Diag взят у {source}: {why}. На телефоне не проверено.'
                state['status_fields'] = {'source': source, 'why': why}
                break
        rows.append({**board, **state, 'token': token})
    # A token no row matched: his folder carries iPad images this build's Apple table does not
    # list. It is a row of its own, named by the file, with no chip claimed for it.
    for token, files in sorted((found.get('payloads') or {}).items()):
        if token in placed:
            continue
        state = row_state({'board': token.lower(), 'chip': ''}, files)
        rows.append({'board': token.lower(), 'chip': '', 'chip_name': '', 'chip_source': '',
                     'product': '', 'model': '', 'source': 'file name',
                     **state, 'token': token})
    order = {'img4': 0, 'raw': 1, 'none': 2}
    rows.sort(key=lambda r: (not r['complete'], order[r['kind']], r['chip'], r['board']))
    return rows


# The way out of purple mode when the phone no longer answers irecovery, by the board it is.
# Only the combinations that are certain are here: a board that is not listed gets no line at
# all rather than a generic "hold power" that may be the wrong buttons. A10X and A8X are iPads,
# and every iPad in this range has a Home button.
def manual_exit(board, chip):
    """The button combination for this board, or '' when none is recorded for it."""
    board = str(board or '').lower()
    chip = str(chip or '').lower()
    if board.startswith('j'):
        return 'power-home' if chip in ('0x8960', '0x7000', '0x7001', '0x8000', '0x8003',
                                        '0x8010', '0x8011') else ''
    if chip in ('0x8960', '0x7000', '0x8000', '0x8003'):
        return 'power-home'
    if chip == '0x8010':
        return 'power-volume-down'
    if chip == '0x8015':
        return 'volume-up-down-side'
    return ''


def exit_plan(reading, record, row):
    """The steps out of purple mode, and what each one is allowed to claim.

    `record` is what this program wrote into NVRAM for this phone, kept on disk rather than in
    memory because exit has to work in a later run too. irecovery cannot read boot-args back,
    so a phone this program never touched is left alone and the page says so.

    Nothing here claims the phone is out of purple because a command returned 0: the last step
    reads the phone again, and the verdict separates "the reboot was acknowledged" from "the
    phone is back in normal mode", which only the phone's own answer can establish.
    """
    if not reading or not reading.get('ok'):
        return {'ok': False, 'reason': 'absent'}
    same_phone = bool(record) and str(record.get('ecid', '')).lower() == str(reading.get('ecid', '')).lower()
    steps = [{'key': 'read'}]
    if same_phone:
        steps.append({'key': 'bootargs', 'commands': [
            ['-c', 'setenvnp boot-args'], ['-c', 'saveenv']], 'timeout': COMMAND_SECONDS})
    else:
        steps.append({'key': 'bootargs', 'skip': 'untouched'})
    steps += [{'key': 'autoboot', 'commands': [
        ['-c', 'setenv auto-boot true'], ['-c', 'saveenv']], 'timeout': COMMAND_SECONDS},
        {'key': 'reboot', 'commands': [['-c', 'reboot']], 'timeout': COMMAND_SECONDS},
        {'key': 'after', 'wait': AFTER_SECONDS}]
    return {'ok': True, 'reason': '', 'steps': steps, 'same_phone': same_phone}


def exit_run(root, steps, emit, runner=None, clock=time):
    """Run the exit steps and report each one, with the phone's own answer as the last word."""
    run_cmd = runner or _run
    exe, env = _tool(root), core.env_for(root)

    def say(step, state, reason='', fields=None):
        emit('step', {'key': step.get('key', ''), 'state': state,
                      'reason': reason, 'fields': fields or {}})

    acknowledged = False
    for step in steps:
        key = step.get('key')
        if key == 'read':
            say(step, 'ok')
            continue
        if step.get('skip'):
            say(step, 'skipped', step['skip'])
            continue
        if key == 'after':
            clock.sleep(float(step.get('wait', AFTER_SECONDS)))
            try:
                rc, out = run_cmd([exe, '-q'], env, COMMAND_SECONDS)
            except (OSError, ValueError):
                rc, out = 1, ''
            mode = re.search(r'(?m)^MODE:\s*([^\r\n]+)', out or '')
            if rc == 0 and mode:
                say(step, 'warn', 'still-in-mode', {'mode': mode.group(1).strip()})
            else:
                say(step, 'ok', 'not-confirmed')
            continue
        failed = ''
        for command in step.get('commands') or []:
            try:
                rc, out = run_cmd([exe] + list(command), env, step.get('timeout', COMMAND_SECONDS))
            except (OSError, ValueError) as error:
                rc, out = 1, str(error)
            if rc != 0:
                failed = (out or '').strip()[:200]
                break
        if failed:
            say(step, 'fail', 'command-failed', {'detail': failed})
            if key == 'reboot':
                return {'ok': False, 'reason': 'no-reboot', 'acknowledged': False}
            continue
        if key == 'reboot':
            acknowledged = True
        say(step, 'ok')
    return {'ok': True, 'reason': '', 'acknowledged': acknowledged}


def _tool(root):
    return str(Path(root) / 'deps/bin/irecovery.exe')


def _run(args, env, timeout):
    return core.command(args, env, timeout)


def read_device(root, runner=None):
    """What the phone in DFU says about itself, read with irecovery and nothing else.

    DFU is the only mode this page starts from, and the mode is the word the bootloader
    printed, never a guess from a USB PID. A phone that answers in another mode is reported
    with that mode's name, so the page can say which one it is instead of "not found".
    """
    run = runner or _run
    exe = _tool(root)
    if not Path(exe).is_file():
        return {'ok': False, 'reason': 'no-engine'}
    try:
        rc, out = run([exe, '-q'], core.env_for(root), COMMAND_SECONDS)
    except (OSError, ValueError):
        return {'ok': False, 'reason': 'read-failed'}
    fields = {key: value.strip() for key, value in
              re.findall(r'(?m)^([A-Z]+):[ \t]*([^\r\n]*)$', out or '')}
    if rc != 0 or not fields:
        return {'ok': False, 'reason': 'absent'}
    return {'ok': True, 'reason': '', 'mode': fields.get('MODE', ''),
            'board': fields.get('MODEL', ''), 'product': fields.get('PRODUCT', ''),
            'cpid': fields.get('CPID', ''), 'bdid': fields.get('BDID', ''),
            'ecid': fields.get('ECID', '')}


def plan(row, reading, allow_bootargs=True, files=None):
    """The steps for this board, or the refusal that says why there are none.

    Every refusal names the thing that is missing and what to do about it, and none of them is a
    pwn: the images are Apple-signed for the board, so a phone that was never exploited is the
    normal case on this page. What is refused is a phone that is not in DFU, a phone that is not
    this board, and a folder with no stage 1 or no diag for it.
    """
    if not reading or not reading.get('ok'):
        return {'ok': False, 'reason': reading.get('reason', 'absent') if reading else 'absent'}
    if str(reading.get('mode', '')).upper() != 'DFU':
        return {'ok': False, 'reason': 'not-dfu', 'mode': reading.get('mode', '')}
    if not row:
        return {'ok': False, 'reason': 'no-board'}
    # A board class and its BDID twin (d20ap and d201ap) are one phone, and the payload is
    # named for the shorter of the two. The reading matches the row when it starts with the
    # row's own token, so a phone that prints the twin is not called a different phone.
    device = str(reading.get('board') or '').upper()
    token = str(row.get('token') or '').upper()
    if device and row.get('board') and device != str(row['board']).upper() and \
            not (token and device.startswith(token)):
        return {'ok': False, 'reason': 'board-mismatch',
                'board': row['board'], 'device': reading['board']}
    files = files if files is not None else (row.get('files') or {})
    if row.get('kind') == 'raw':
        return {'ok': False, 'reason': 'raw-set'}
    stage1 = files.get('ibss')
    if not stage1:
        return {'ok': False, 'reason': 'no-ibss'}
    if not files.get('diag'):
        return {'ok': False, 'reason': 'no-diag'}
    steps = [{'key': 'ibss', 'file': stage1, 'args': ['-f', stage1['path']],
              'expect': 'ibss', 'timeout': UPLOAD_SECONDS},
             {'key': 'recovery', 'wait': RECOVERY_SECONDS}]
    if files.get('stage2'):
        steps += [{'key': 'stage2', 'file': files['stage2'],
                   'args': ['-f', files['stage2']['path']], 'expect': 'stage2',
                   'timeout': UPLOAD_SECONDS},
                  {'key': 'recovery2', 'wait': RECOVERY_SECONDS}]
    if allow_bootargs:
        # The token here is usbserial=enable, and it is not confirmed. The Apple Wiki
        # (theapplewiki.com/wiki/DCSD_Cable) documents the boot argument as usbserial=enabled,
        # with a d, and says it exists on A10 and newer; this route writes it on A5, where that
        # page says nothing. The value stays as it is until someone reads it back on a real A5
        # at the bench: set it, reboot, and see whether the serial port comes up. Until then it
        # is unverified, and the label the technician sees is this same string, so the two
        # cannot drift apart silently.
        steps += [{'key': 'bootargs', 'commands': [
            ['-c', 'setenvnp boot-args usbserial=enable'], ['-c', 'saveenv']],
            'timeout': COMMAND_SECONDS}]
    diag_step = {'key': 'diag', 'file': files['diag'], 'args': ['-f', files['diag']['path']],
                 'expect': 'diag', 'timeout': UPLOAD_SECONDS}
    if files['diag'].get('borrowed_from'):
        diag_step['source'] = {'kind': 'fallback', 'from': files['diag']['borrowed_from'],
                               'why': files['diag'].get('borrowed_why', '')}
    steps += [diag_step,
              {'key': 'go', 'args': ['-c', 'go'], 'timeout': COMMAND_SECONDS},
              {'key': 'after', 'wait': AFTER_SECONDS}]
    return {'ok': True, 'reason': '', 'steps': steps}


def _type_problem(step):
    """(kind, wanted, found) when the file contradicts the step, else None.

    A file that names no type is not a contradiction: it is sent, and the step reports that
    the file did not say what it is. A file that names another type is a contradiction and
    is not sent at all.
    """
    entry = step.get('file') or {}
    expect = step.get('expect')
    if not expect:
        return None
    found = str(entry.get('type') or '').lower()
    if not found or found == 'none':
        return ('unnamed', '/'.join(TYPE_FOR[expect]), found)
    if found not in TYPE_FOR[expect]:
        return ('mismatch', '/'.join(TYPE_FOR[expect]), found)
    return None


def run(root, plan_steps, emit, should_stop=None, runner=None, clock=time):
    """Run the steps, reporting each one's own result, and stop at the first that fails.

    The emit callback gets ('step', {...}) with the step's key and state, and the reason and
    values when it failed. A step that cannot be done is a failure of that step, never a
    silent skip: the page has one line per step and every line ends with an answer.
    """
    run_cmd = runner or _run
    stop = should_stop or (lambda: False)
    exe, env = _tool(root), core.env_for(root)

    def say(step, state, reason='', fields=None):
        emit('step', {'key': step.get('key', ''), 'state': state,
                      'reason': reason, 'fields': fields or {},
                      'file': (step.get('file') or {}).get('name', ''),
                      'source': step.get('source') or {}})

    def wait_for_recovery(seconds):
        deadline = clock.time() + float(seconds)
        while clock.time() < deadline:
            if stop():
                return 'cancelled', ''
            try:
                rc, out = run_cmd([exe, '-q'], env, COMMAND_SECONDS)
            except (OSError, ValueError):
                rc, out = 1, ''
            mode = re.search(r'(?m)^MODE:\s*([^\r\n]+)', out or '')
            if rc == 0 and mode and mode.group(1).strip().lower() in ('recovery', 'restore'):
                return 'ok', mode.group(1).strip()
            clock.sleep(0.5)
        return 'timeout', ''

    for step in plan_steps:
        if stop():
            say(step, 'fail', 'cancelled')
            return {'ok': False, 'reason': 'cancelled'}
        say(step, 'running')
        key = step.get('key')
        if key in ('recovery', 'recovery2', 'after'):
            if key == 'after':
                clock.sleep(float(step.get('wait', AFTER_SECONDS)))
                try:
                    rc, out = run_cmd([exe, '-q'], env, COMMAND_SECONDS)
                except (OSError, ValueError):
                    rc, out = 1, ''
                mode = re.search(r'(?m)^MODE:\s*([^\r\n]+)', out or '')
                if rc == 0 and mode:
                    say(step, 'warn', 'still-in-mode', {'mode': mode.group(1).strip()})
                    return {'ok': True, 'reason': 'still-in-mode'}
                say(step, 'ok')
                continue
            state, mode = wait_for_recovery(step.get('wait', RECOVERY_SECONDS))
            if state == 'ok':
                say(step, 'ok', '', {'mode': mode})
            elif state == 'cancelled':
                say(step, 'fail', 'cancelled')
                return {'ok': False, 'reason': 'cancelled'}
            else:
                say(step, 'fail', 'no-recovery', {'seconds': int(step.get('wait', 0))})
                return {'ok': False, 'reason': 'no-recovery'}
            continue
        problem = _type_problem(step)
        if problem and problem[0] == 'mismatch':
            say(step, 'fail', 'type-mismatch',
                {'file': (step.get('file') or {}).get('name', ''), 'want': problem[1],
                 'found': problem[2]})
            return {'ok': False, 'reason': 'type-mismatch'}
        note = 'type-unnamed' if problem else ''
        note_fields = {'file': (step.get('file') or {}).get('name', '')} if problem else {}
        if step.get('commands'):
            failed = ''
            for command in step['commands']:
                try:
                    rc, out = run_cmd([exe] + list(command), env, step.get('timeout', COMMAND_SECONDS))
                except (OSError, ValueError) as error:
                    rc, out = 1, str(error)
                if rc != 0:
                    failed = (out or '').strip()[:200]
                    break
            if failed:
                say(step, 'warn', 'command-failed', {'detail': failed})
            else:
                say(step, 'ok')
            continue
        try:
            rc, out = run_cmd([exe] + list(step.get('args') or []), env,
                              step.get('timeout', UPLOAD_SECONDS))
        except (OSError, ValueError) as error:
            say(step, 'fail', 'upload-failed', {'rc': '', 'detail': str(error)[:200]})
            return {'ok': False, 'reason': 'upload-failed'}
        if rc != 0:
            say(step, 'fail', 'upload-failed',
                {'rc': rc, 'detail': (out or '').strip()[:200]})
            return {'ok': False, 'reason': 'upload-failed'}
        say(step, 'ok', note, note_fields)
    return {'ok': True, 'reason': ''}
