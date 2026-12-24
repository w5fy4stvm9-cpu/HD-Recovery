"""Whether an IMEI is registered, asked of a service, and what that answer is worth.

WHY THIS IS NOT IN THE DISTRIBUTED BUILD (his decision, 24 December 2026)

This branch keeps the work; nothing merges it into main, and no build he distributes or
teaches from carries it. The reasons are his, and they are the bar for shipping it:

  1. An IMEI is a unique device identifier. Sending it to an outside service needs a clear
     policy and the user's explicit consent, and neither exists yet.
  2. The NTRA service's behaviour is unverified — above all its errors, what happens when
     the trial counter runs out, and how its answers change over time.
  3. A student must not read the service's answer as a final verdict on the device, or on
     the legality of using it.
  4. The settings-file split is the right architecture; the feature is simply not to be
     rushed out.

Before it ships, all three of these have to be true: a written policy with a consent step
in front of the request; a verified record of the service's failure, exhaustion and change
behaviour; and wording on every row that cannot be read as a verdict. One press, one
request, is the ceiling and it does not move: there is no automatic connection of any kind
on this branch.

The service's own reply is kept verbatim — the exact bytes in their own file, and the reply
itself in its own row above every label this program puts beside it. Where our label and the
service's own word can disagree, the word is what is visible.

One service is configured in this build, and it is the only one that can be proven:

  Telephony (تليفوني), NTRA's Egyptian IMEI registration service, through the address its
  own Android app uses:
      POST https://api-citizens-prod-imei.gs-ef.com/ceirimeicheck/api/v1/imei/check
      {"imeiNumber": ["<15 digits>"]}   Content-Type: application/json   User-Agent: NTRA
  No key, no account, no login, no captcha.

What is proven, and by what:
  * The address, the method and the body: two independent third-party reversals of the
    Android app (Dec 2024, Jan 2025), and the app's own store screenshots agree on the four
    facts a technician wants — model, registration status, device status, amount due.
  * That it needs nothing from the technician: no key, no account. That is why the service
    entry below carries no credential and `needs_key` is false.

What is not proven, and is said as such on the card rather than filled in:
  * That it answers today. It timed out from every address outside Egypt that was tried
    (twelve countries) while telephony.gov.eg itself loaded, so the host very probably
    answers Egyptian addresses only. When nothing comes back this module says «no answer»,
    never «not registered».
  * The word it uses for an unregistered phone. The only published raw answer is a
    registered one (status "REGISTERED"). The app's screen shows مسجل / غير مسجل, but the
    second word is in no published sample, so VERDICTS maps only the words that are proven
    and every other word comes back as «unrecognised», printed beside it unchanged.
  * The trial counter. The published sample carries numberOfTrialsLeft (8 remaining). What
    it counts — the line, the address, the IMEI — and when it resets is not documented, so
    the card prints the number and never promises how many checks are left.
  * What it costs. The lookup itself costs nothing; the `amount` in the answer is the
    registration fee the service reports for that device, not a charge for asking. The
    terms (telephony.gov.eg/terms-conditions) allow the service for customs purposes,
    forbid disrupting it, and let NTRA suspend a caller without notice. A blocked caller is
    the technician's own line, which is why this module asks only when he presses the
    button, once per press, and never on a page load.

A second service is a record in `imei-services.json`, not a change here: its address, its
headers, its body template, the names it answers its fields in, the words it uses for each
verdict, and the countries it covers. Nothing in this module knows the word «Telephony»
except the one entry in DEFAULT_SERVICES.
"""

import json
import re
import socket
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

# Where the answers already received are kept, and where a second service is configured.
FILENAME = 'imei-check.json'
SETTINGS = 'imei-services.json'

# Ten seconds is what the app itself allows. A second attempt is never made: the service
# counts trials per caller, and a retry spends one on the same question.
TIMEOUT = 10

# Where the service's own reply is kept, byte for byte, beside the store: one file per
# service and IMEI, so what it said can be read again without this program's labels on it.
RAW_DIR = 'imei-answers'

IMEI = re.compile(r'^\d{15}$')

# The services this build asks. One entry, and it is the one that can be proven. Everything
# a second service would need is a key here, so adding one is a settings change.
DEFAULT_SERVICES = {
    'eg-telephony': {
        'label': 'Telephony (تليفوني) — NTRA',
        'operator': 'NTRA, Egypt',
        'documented': False,
        'countries': ['EG'],
        'url': 'https://api-citizens-prod-imei.gs-ef.com/ceirimeicheck/api/v1/imei/check',
        'method': 'POST',
        'auth': '',
        'headers': {'Content-Type': 'application/json', 'Accept': 'application/json',
                    'User-Agent': 'NTRA'},
        'body': {'imeiNumber': ['{imei}']},
        'timeout': TIMEOUT,
        # The names this service answers in, as published. A second service maps its own.
        'fields': {'status': 'status', 'device': 'active', 'model': 'model',
                   'maker': 'manufacturerName', 'amount': 'amount',
                   'imei': 'deviceImeiNumber', 'trials': 'numberOfTrialsLeft'},
        # Only the words that are proven. «UNREGISTERED» is not here because no published
        # answer shows it: guessing it would make an unrecognised word read as a verdict.
        'verdicts': {'REGISTERED': 'registered'},
        'page': 'https://telephony.gov.eg/',
        'source': ['https://gist.github.com/elsayed85/651b714b71111ea25afc38164b46264b',
                   'https://r0ttenbeef.github.io/Analysis-of-Telephony-Egyptian-IMEI-Fees-Checker-Application/'],
        'cost': 'Проверка ничего не стоит. Сумма в ответе — пошлина за регистрацию, которую служба называет для этого аппарата.',
    },
}

# The three answers a row can carry, as catalogue keys. «unknown» is an answer too: it says
# the service spoke and this program does not know what the word means.
VERDICT_LABELS = {
    'registered': 'Зарегистрирован',
    'unregistered': 'Не зарегистрирован',
    'unknown': 'Не распознано',
}

# Why there is no verdict, as catalogue keys. A closed set: each one is about where the
# answer stopped, not about this phone.
REASONS = {
    'no_imei': 'IMEI не прочитан с телефона: проверять нечего.',
    'bad_imei': 'Это не 15 цифр IMEI: служба такой номер не примет.',
    'no_service': 'Такой службы нет в настройках: проверять нечем.',
    'no_answer': 'Служба не ответила: ни ответа, ни ошибки.',
    'timeout': 'Служба не ответила: время вышло. Из стран, кроме Египта, она не отвечает вовсе.',
    'refused_number': 'Служба отклонила номер как неверный.',
    'unknown_model': 'Служба не знает такой модели.',
    'blocked': 'Служба заблокировала это подключение.',
    'unknown_word': 'Служба ответила словом, которого программа не знает.',
    'not_json': 'Служба ответила не тем, что программа умеет читать.',
    'no_fields': 'В ответе службы нет ни одного поля, которое программа знает.',
    'trials_spent': 'Служба говорит, что попыток не осталось.',
}

# What the card says under the button, as catalogue keys.
STATE = {
    'asked': 'Спрашиваю службу…',
    'done': 'Служба ответила.',
    'failed': 'Ответа нет.',
    'cached': 'Этот ответ получен {at} и сохранён. Кнопка спрашивает службу заново.',
    'never': 'Служба ещё не спрашивалась по этому номеру.',
    'trials_spent': 'Служба говорит, что попыток не осталось: кнопка больше не спрашивает.',
}


def _stamp(now=None):
    """The moment, in the machine's own time, as the store keeps it."""
    return (now or datetime.now(timezone.utc)).astimezone().isoformat(timespec='seconds')


def _shown(value):
    """A stored stamp as the page prints it: 2026-12-24 22:40, in the machine's own time."""
    text = str(value or '').strip()
    if not text:
        return ''
    try:
        return datetime.fromisoformat(text).astimezone().strftime('%Y-%m-%d %H:%M')
    except ValueError:
        return text


def raw_path(path, service, imei):
    """Where the service's reply for this service and number is kept, byte for byte."""
    return Path(path).parent / RAW_DIR / ('%s-%s.txt' % (service, imei))


def load(path):
    """The answers already received, or an empty store.

    A file that cannot be read is not a store with an answer in it: an unreadable record
    would otherwise read as «registered» or as a first visit, and both would be a lie.
    """
    try:
        data = json.loads(Path(path).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def save(path, data):
    """Write the store whole, through a temporary file, so a failure cannot truncate it."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True), encoding='utf-8')
    tmp.replace(path)


def _merge(base, extra):
    """The default entry with the settings entry laid over it, one level of dictionaries."""
    out = dict(base or {})
    for key, value in (extra or {}).items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            merged = dict(out[key])
            merged.update(value)
            out[key] = merged
        else:
            out[key] = value
    return out


def services(path=None):
    """Every service this build can ask, defaults and the settings file together.

    `active` is the one a check asks when none is named. A settings file may override any
    field of a default entry, or add an entry of its own; it cannot remove the default,
    because a build with no service at all would have a button that can only fail.
    """
    data = load(path) if path else {}
    items = {key: dict(value) for key, value in DEFAULT_SERVICES.items()}
    for key, value in (data.get('services') or {}).items():
        if not isinstance(value, dict):
            continue
        items[str(key)] = _merge(items.get(str(key), {}), value)
    active = str(data.get('active') or '').strip() or next(iter(items), '')
    if active not in items:
        active = next(iter(items), '')
    # Whether the service wants a credential is a fact about the entry, not a promise: an
    # entry with an `auth` header needs a key or a token, and this one has none.
    for item in items.values():
        item['needs_key'] = bool(item.get('auth'))
    return {'active': active, 'items': items, 'settings': str(path or '')}


def countries(path=None):
    """The countries the configured services cover, in the order they were declared.

    This is exactly what the services declare: today that is Egypt and nothing else. No
    country is added to reach a number someone mentioned.
    """
    seen = []
    for item in services(path)['items'].values():
        for code in (item.get('countries') or []):
            code = str(code or '').strip().upper()
            if code and code not in seen:
                seen.append(code)
    return seen


def _spec(service_id, path=None):
    table = services(path)
    key = str(service_id or '').strip() or table['active']
    return key, table['items'].get(key)


def _fill(template, imei):
    """The body template with the IMEI in it, whatever depth the service wants it at."""
    if isinstance(template, dict):
        return {key: _fill(value, imei) for key, value in template.items()}
    if isinstance(template, list):
        return [_fill(value, imei) for value in template]
    if isinstance(template, str):
        return template.replace('{imei}', imei)
    return template


def _post(url, headers, body, timeout):
    """One request, one attempt. Returns the status and the text; raises on no answer."""
    request = urllib.request.Request(url, data=body, headers=dict(headers or {}), method='POST')
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return int(getattr(response, 'status', 200)), response.read(256 * 1024).decode('utf-8', 'replace')


def _answer(spec, text):
    """The object the service answered with, and the fields this program can read.

    The published answer is a flat object. A service that wraps it in one envelope is
    tolerated by looking one level down, which is a guess about shape and nothing else:
    a field name is only used when it is found.
    """
    try:
        body = json.loads(text)
    except (ValueError, TypeError):
        return None, {}
    if not isinstance(body, dict):
        return None, {}
    wanted = [name for name in (spec.get('fields') or {}).values() if name]
    candidates = [body] + [value for value in body.values() if isinstance(value, dict)]
    for candidate in candidates:
        if any(name in candidate for name in wanted):
            return body, candidate
    return body, {}


def _value(fields, spec, name):
    key = (spec.get('fields') or {}).get(name)
    if not key:
        return ''
    value = fields.get(key)
    if value is None:
        return ''
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)[:200]
    return str(value)


def parse(spec, imei, status, text, now=None):
    """What one answer means, with the word the service used kept beside the verdict."""
    result = {'service': '', 'imei': str(imei or ''), 'at': _stamp(now), 'http': int(status or 0),
              'state': 'unknown', 'verdict': '', 'word': '', 'reason': '', 'fields': {},
              'raw': str(text or ''), 'trials': None, 'trials_spent': False,
              'cost': str(spec.get('cost') or ''),
              'label': str(spec.get('label') or ''), 'page': str(spec.get('page') or ''),
              'documented': bool(spec.get('documented')),
              'countries': list(spec.get('countries') or [])}
    if status == 400:
        result.update(state='refused', reason='refused_number')
        return result
    if status == 403:
        result.update(state='refused', reason='blocked')
        return result
    if status == 404:
        result.update(state='refused', reason='unknown_model')
        return result
    if status != 200:
        result.update(state='refused', reason='no_answer')
        return result
    body, fields = _answer(spec, text)
    if body is None:
        result.update(state='unknown', reason='not_json')
        return result
    word = _value(fields, spec, 'status')
    result['word'] = word
    if not fields:
        result.update(state='unknown', reason='no_fields')
        return result
    trials = fields.get((spec.get('fields') or {}).get('trials') or '')
    try:
        result['trials'] = int(trials)
    except (TypeError, ValueError):
        result['trials'] = None
    result['fields'] = {
        'model': _value(fields, spec, 'model'),
        'device': _value(fields, spec, 'device'),
        'maker': _value(fields, spec, 'maker'),
        'amount': _value(fields, spec, 'amount'),
        'imei': _value(fields, spec, 'imei'),
    }
    verdict = (spec.get('verdicts') or {}).get(str(word).strip().upper(), '')
    if verdict:
        result.update(state='answer', verdict=str(verdict), reason='')
    else:
        # The word is kept and printed; the verdict is not invented from it.
        result.update(state='unknown', verdict='', reason='unknown_word')
    if result['trials'] == 0:
        result['trials_spent'] = True
    return result


def silent(spec, imei, reason, detail='', now=None):
    """The answer when nothing came back: the state, never a verdict."""
    return {'service': '', 'imei': str(imei or ''), 'at': _stamp(now), 'http': 0,
            'state': 'silent', 'verdict': '', 'word': '', 'reason': reason, 'fields': {},
            'raw': str(detail or ''), 'trials': None, 'trials_spent': False,
            'cost': str(spec.get('cost') or ''),
            'label': str(spec.get('label') or ''), 'page': str(spec.get('page') or ''),
            'documented': bool(spec.get('documented')),
            'countries': list(spec.get('countries') or [])}


def skipped(reason, spec=None, imei='', now=None):
    """The answer before anything was asked, and why nothing was asked."""
    spec = spec or {}
    return {'service': '', 'imei': str(imei or ''), 'at': _stamp(now), 'http': 0,
            'state': 'skipped', 'verdict': '', 'word': '', 'reason': reason, 'fields': {},
            'raw': '', 'trials': None, 'trials_spent': False,
            'cost': str(spec.get('cost') or ''),
            'label': str(spec.get('label') or ''), 'page': str(spec.get('page') or ''),
            'documented': bool(spec.get('documented')),
            'countries': list(spec.get('countries') or [])}


def cached(imei, service=None, path=None, settings_path=None):
    """The answer already received for this number, or None. Never asks anything."""
    key, spec = _spec(service, settings_path)
    if not spec:
        return None
    store = load(path) if path else {}
    entry = ((store.get(key) or {}).get(str(imei or '').strip()) or None)
    if not isinstance(entry, dict):
        return None
    result = dict(entry)
    result['cached'] = True
    result['service'] = key
    result['label'] = str(spec.get('label') or '')
    result['cost'] = str(spec.get('cost') or '')
    result['page'] = str(spec.get('page') or '')
    result['countries'] = list(spec.get('countries') or [])
    result.setdefault('raw_path', '')
    return result


def check(imei, service=None, path=None, settings_path=None, now=None, force=True, post=None):
    """Ask the configured service about one IMEI, or return the answer already held.

    `force=False` never touches the network: it is what every page render uses, so opening
    the card, re-rendering it and pressing a status button never spend a trial. Only the
    technician's own press sets `force=True`, and that press is exactly one request.

    `post` exists so the tests can answer without a network: it takes (url, headers, body,
    timeout) and returns (status, text), or raises the way urllib raises.
    """
    imei = str(imei or '').strip()
    key, spec = _spec(service, settings_path)
    if not spec:
        return skipped('no_service', {}, imei, now)
    if not force:
        return cached(imei, key, path, settings_path)
    if not IMEI.match(imei):
        return skipped('no_imei' if not imei else 'bad_imei', spec, imei, now)
    body = json.dumps(_fill(spec.get('body') or {'imeiNumber': ['{imei}']}, imei)).encode('utf-8')
    timeout = int(spec.get('timeout') or TIMEOUT)
    sender = post or _post
    try:
        status, text = sender(spec.get('url'), spec.get('headers') or {}, body, timeout)
    except urllib.error.HTTPError as error:  # the service answered, with an error
        try:
            text = error.read(256 * 1024).decode('utf-8', 'replace')
        except Exception:  # noqa: BLE001 - a body that cannot be read is not an answer
            text = ''
        result = parse(spec, imei, int(getattr(error, 'code', 0) or 0), text, now)
    except (socket.timeout, TimeoutError):
        result = silent(spec, imei, 'timeout', '', now)
    except urllib.error.URLError as error:
        if isinstance(getattr(error, 'reason', None), (socket.timeout, TimeoutError)):
            result = silent(spec, imei, 'timeout', '', now)
        else:
            result = silent(spec, imei, 'no_answer', str(getattr(error, 'reason', '') or error), now)
    except OSError as error:
        result = silent(spec, imei, 'no_answer', str(error), now)
    else:
        result = parse(spec, imei, status, text, now)
    result['service'] = key
    result['label'] = str(spec.get('label') or '')
    result['cost'] = str(spec.get('cost') or '')
    result['page'] = str(spec.get('page') or '')
    result['countries'] = list(spec.get('countries') or [])
    if result.get('trials') == 0:
        result['trials_spent'] = True
    # The reply as it came, byte for byte, in a file of its own. Not re-serialised, not
    # trimmed, and never rewritten by a label: when this program's word and the service's
    # word can disagree, this file is what settles it.
    if path and str(result.get('raw') or ''):
        answer_file = raw_path(path, key, imei)
        try:
            answer_file.parent.mkdir(parents=True, exist_ok=True)
            answer_file.write_text(str(result.get('raw') or ''), encoding='utf-8', newline='')
            result['raw_path'] = str(answer_file)
        except OSError:
            result['raw_path'] = ''
    if path:
        store = load(path)
        store.setdefault(key, {})[imei] = {field: result.get(field) for field in
                                           ('at', 'http', 'state', 'verdict', 'word', 'reason',
                                            'fields', 'raw', 'raw_path', 'trials', 'imei')}
        try:
            save(path, store)
        except OSError:
            result['saved'] = False
    return result
