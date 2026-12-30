"""Apple TSS signing check, run before a restore starts.

One narrow question, asked of Apple itself: does Apple still sign this exact
build for this exact device, right now? The IPSW.me row is a cached opinion;
the signing server is the authority that idevicerestore will talk to a minute
later, and it is the one that decides whether the restore can finish.

The request follows the libauthinstall convention used by idevicerestore,
tsschecker and pymobiledevice3 (all MIT). Nothing is written to the device and
no ticket is kept: the check only asks Apple whether it would issue one. The
only data sent is what the signing server requires - the device ECID, the board
and chip IDs from the IPSW's own BuildManifest, and random nonces for this
single request.
"""
import os, plistlib, urllib.parse, urllib.request, uuid
from i18n import t
from dataclasses import dataclass
from datetime import datetime, timezone

TSS_URL = 'https://gs.apple.com/TSS/controller?action=2'
CLIENT_VERSION = 'libauthinstall-1104.0.9'
# The fuse byte the phone prints in its own descriptor (irecovery -q, CPFM).
# The two bits are named the way pymobiledevice3 names them (irecv.py:49-50):
# bit 0 is the security fuse, bit 1 the production fuse. A retail phone reports
# 0x03. Only the production bit drives anything here, and it drives one thing:
# a chip without it is development fused, which a production signing request
# does not describe. The security bit is left alone, because no source says
# what a production-fused, insecure chip would need, and guessing there would
# be guessing inside the signing gate.
CPFM_PRODUCTION = 1 << 1

def fuse_kind(cpfm):
    """production, development, or unknown when the phone reported no fuse byte."""
    if not isinstance(cpfm, int):
        return 'unknown'
    return 'production' if cpfm & CPFM_PRODUCTION else 'development'
# Components that belong to the baseband, Secure Enclave or Cryptex1 tickets.
# Sending them in the AP ticket request makes Apple reject the whole request.
SKIP_COMPONENTS = ('BasebandFirmware', 'SE,UpdatePayload', 'BaseSystem', 'Diags', 'Ap,ExclaveOS')
AP_KEYS = ('ApNonce', 'ApProductionMode', 'ApSecurityMode', 'Ap,OSEnvironment', 'Ap,OSLongVersion',
           'ApSepNonce', 'Ap,SDKPlatform', 'PearlCertificationRootPub', 'NeRDEpoch', 'ApSikaFuse',
           'Ap,SikaFuse', 'Ap,OSReleaseType', 'Ap,ProductType', 'Ap,Target', 'Ap,TargetType',
           'AllowNeRDBoot', 'Ap,ProductMarketingVersion', 'Ap,Timestamp')


@dataclass(frozen=True)
class Signing:
    signed: bool
    status: int
    message: str
    version: str
    build: str
    product: str
    board: str
    ticket_bytes: int = 0
    checked_at: str = ''
    fuse: str = ''

    @property
    def label(self):
        return f'{self.version} · {self.build}' if self.version else self.build

    def describe(self):
        if self.signed:
            return t('Apple подписывает {label} для {product}.',label=self.label,product=self.product)
        return t('Apple не подписывает {label} для {product}: {message}',label=self.label,product=self.product,message=self.message)


def _number(value):
    if isinstance(value, str) and value.lower().startswith('0x'):
        return int(value, 16)
    return value


def identity(manifest, board):
    """The Update build identity for this board, or a clear error."""
    board = str(board).lower()
    for item in manifest.get('BuildIdentities', []):
        info = item.get('Info', {})
        if (str(info.get('DeviceClass', '')).lower() == board
                and str(info.get('RestoreBehavior', '')).lower() == 'update'
                and info.get('Variant') == 'Customer Upgrade Install (IPSW)'):
            return item
    raise ValueError(t('В BuildManifest нет идентичности Update для этой платы. Подпись проверить нельзя.'))


def _apply_rules(entry, parameters, rules):
    for rule in rules or []:
        fulfilled = True
        for key, value in (rule.get('Conditions') or {}).items():
            if key in ('ApRawProductionMode', 'ApCurrentProductionMode'):
                actual = parameters.get('ApProductionMode')
            elif key == 'ApRawSecurityMode':
                actual = parameters.get('ApSecurityMode')
            elif key == 'ApRequiresImage4':
                actual = parameters.get('ApSupportsImg4')
            elif key == 'ApDemotionPolicyOverride':
                actual = parameters.get('DemotionPolicy')
            elif key == 'ApInRomDFU':
                actual = parameters.get('ApInRomDFU')
            else:
                actual = None
            if actual != value:
                fulfilled = False
                break
        if fulfilled:
            for action, flag in (rule.get('Actions') or {}).items():
                if isinstance(flag, bool):
                    entry[action] = flag
    return entry


def request(ident, ecid, apnonce, sepnonce, request_id=None, production=True, security=True):
    """Build the TSS request dictionary for one build identity."""
    parameters = {'ApECID': int(ecid), 'ApNonce': apnonce, 'ApSepNonce': sepnonce,
                  'ApProductionMode': bool(production), 'ApSecurityMode': bool(security), 'ApSupportsImg4': True}
    for key, value in ident.items():
        if key != 'Info':
            parameters[key] = _number(value)
    info = ident.get('Info', {})
    if 'RequiresUIDMode' in info:
        parameters['RequiresUIDMode'] = info['RequiresUIDMode']
    body = {'@HostPlatformInfo': 'mac', '@VersionInfo': CLIENT_VERSION,
            '@UUID': (request_id or str(uuid.uuid4())).upper()}
    for key in ('ApECID', 'UniqueBuildID', 'ApChipID', 'ApBoardID', 'ApSecurityDomain'):
        if key in parameters:
            body[key] = parameters[key]
    for name, entry in (ident.get('Manifest') or {}).items():
        meta = entry.get('Info')
        if name in SKIP_COMPONENTS or name.startswith('Cryptex1,') or meta is None:
            continue
        if 'RestoreRequestRules' not in meta or meta.get('IsFTAB'):
            continue
        node = {k: v for k, v in entry.items() if k != 'Info'}
        _apply_rules(node, parameters, meta.get('RestoreRequestRules'))
        if entry.get('Trusted') and entry.get('Digest') is None:
            node['Digest'] = b''
        body[name] = node
    for key in AP_KEYS:
        if key in parameters:
            body['SepNonce' if key == 'ApSepNonce' else key] = parameters[key]
    if 'NeRDEpoch' in parameters:
        body['PermitNeRDPivot'] = b''
    if 'UID_MODE' in parameters:
        body['UID_MODE'] = parameters['UID_MODE']
    if parameters.get('RequiresUIDMode'):
        body['UID_MODE'] = False
        body['Ap,SikaFuse'] = 0
    body['@ApImg4Ticket'] = True
    body['@BBTicket'] = True
    for key in info.get('RequestManifestProperties') or []:
        value = ident.get(key, info.get(key))
        if value is not None and key not in body:
            body[key] = value
    return body


def parse_response(text):
    """Apple answers as an urlencoded form: STATUS, MESSAGE, REQUEST_STRING."""
    fields = {}
    for part in text.split('&'):
        key, sep, value = part.partition('=')
        if sep:
            fields[key] = value
    try:
        status = int(fields.get('STATUS', ''))
    except ValueError:
        raise ValueError(t('Ответ Apple TSS не разобран. Подпись не подтверждена.'))
    message = urllib.parse.unquote(fields.get('MESSAGE', ''))
    ticket = b''
    if status == 0 and fields.get('REQUEST_STRING'):
        try:
            blob = plistlib.loads(urllib.parse.unquote(fields['REQUEST_STRING']).encode('utf-8'))
            ticket = blob.get('ApImg4Ticket') or b''
        except (ValueError, plistlib.InvalidFileException):
            ticket = b''
    return status, message, ticket


def check(manifest, device, timeout=45, opener=None, apnonce=None, sepnonce=None, request_id=None):
    """Ask Apple whether it signs this build for this device. Never touches the device."""
    fuse = fuse_kind(getattr(device, 'cpfm', None))
    if fuse == 'development':
        # Stopped here, before any request is built or sent: the phone's own
        # descriptor says the production fuse is not set, and Apple checks the
        # fuse state before it signs (theapplewiki.com/wiki/Security_Fusings).
        # Declaring production mode for that chip would be a claim we cannot
        # support, so the answer is a named state with the byte that produced it.
        raise ValueError(t('Плата сообщает CPFM: {cpfm}, то есть бит production не установлен и чип development-фузированный. Apple сверяет подпись с состоянием предохранителей, и объявлять производственный режим для такого чипа нельзя. Запрос к Apple не отправлен.',
                           cpfm='0x%02x' % getattr(device, 'cpfm')))
    ident = identity(manifest, getattr(device, 'board', ''))
    body = request(ident,
                   getattr(device, 'ecid', 0),
                   apnonce if apnonce is not None else _random(32),
                   sepnonce if sepnonce is not None else _random(20),
                   request_id,
                   production=True, security=True)
    payload = plistlib.dumps(body, fmt=plistlib.FMT_XML)
    try:
        # The same two routes the catalogue takes: a proxy that cannot resolve the name
        # must not turn a signing check into a refusal on a machine that is online.
        import core as _core
        raw = _core.open_url(TSS_URL, headers={'Content-Type': 'text/xml; charset="utf-8"',
                                               'User-Agent': 'InetURL/1.0', 'Cache-Control': 'no-cache'},
                             timeout=timeout, data=payload, opener=opener)[0].decode('utf-8', 'replace')
    except Exception as error:
        raise ValueError(t('Не удалось связаться с Apple TSS: {error}. Без подтверждения подписи запуск заблокирован.',
                           error=str(error)[:200]))
    status, message, ticket = parse_response(raw)
    return Signing(signed=bool(status == 0 and ticket), status=status, message=message or t('без сообщения'),
                   version=str(manifest.get('ProductVersion', '')), build=str(manifest.get('ProductBuildVersion', '')),
                   product=str(getattr(device, 'product', '')), board=str(getattr(device, 'board', '')),
                   ticket_bytes=len(ticket), checked_at=datetime.now(timezone.utc).isoformat(timespec='seconds'),
                   fuse=fuse)


def require(manifest, device, timeout=45, opener=None):
    """The gate: raise a clear error unless Apple signs this build for this device now."""
    result = check(manifest, device, timeout=timeout, opener=opener)
    if not result.signed:
        raise ValueError(t('{summary} Восстановление заблокировано: Apple не выдаст билет, и прошивка остановится на проверке подписи.',
                           summary=result.describe()))
    return result


def _random(size):
    return os.urandom(size)
