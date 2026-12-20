"""One catalogue for every string a technician can read.

`translations.json` holds the languages the app offers and the strings for
each of them. The key of every string is its Russian source text, which is
also what the Russian interface shows; every other declared language must
carry a value for every key, and `test_localization.py` fails the build when
one does not.

Adding a language is a data change: append it to `languages`, fill its values
in `strings`, and the interface shows the new language button, switches the
direction from the data, and stores the choice like any other.
"""
import json, re
from pathlib import Path

BASE = Path(__file__).resolve().parent
CATALOG = BASE / 'translations.json'


class Catalog:
    def __init__(self, path=None):
        raw = json.loads(Path(path or CATALOG).read_text(encoding='utf-8'))
        self.source = str(raw['source_language'])
        self.languages = list(raw['languages'])
        self.strings = dict(raw['strings'])
        for entry in self.languages:
            entry.setdefault('dir', 'ltr')
            entry.setdefault('short', str(entry['code']).upper())
            entry.setdefault('lang', entry['code'])
        self.codes = [entry['code'] for entry in self.languages]

    def meta(self, code):
        for entry in self.languages:
            if entry['code'] == code:
                return entry
        return None

    def missing(self):
        """(language, key) for every value a declared language does not carry."""
        gaps = []
        for entry in self.languages:
            code = entry['code']
            if code == self.source:
                continue
            for key, values in self.strings.items():
                if not str(values.get(code, '')).strip():
                    gaps.append((code, key))
        return gaps

    def t(self, text, language=None, **fields):
        values = self.strings.get(text)
        code = language or self.source
        out = None
        if values:
            out = values.get(code) or values.get(self.source) or text
        else:
            out = text
        if fields:
            try:
                out = out.format(**fields)
            except (KeyError, IndexError, ValueError):
                pass
        return out

    def payload(self, language=None):
        """What the interface needs: the strings and the language table.

        With `language`, the strings carry that language alone, keyed the way the page reads
        them: `dictionary[key][language]`. The whole catalogue is about 880,000 characters and
        the page that carried it grew past what one WebView2 call can draw, so the page carries
        the language it opens in and the app writes it again when the technician switches.
        """
        strings = self.strings
        if language:
            strings = {key: {language: (values.get(language) or key)}
                       for key, values in self.strings.items()}
        return {'source': self.source, 'language': language or self.source,
                'languages': self.languages, 'strings': strings}


def _template_fields(template, text):
    """The values a sentence carries, when it is this template with its placeholders filled.

    The program substitutes a value into a catalogue sentence before anyone sees it, so the
    stored string is not equal to the entry: it is the entry with `{name}` replaced. Matching
    the template with each placeholder as a capture is what recovers the key and the values,
    and it is done with a full match on both ends so an unrelated sentence cannot slip in.
    """
    parts = re.split(r'(\{\w+\})', template)
    if len(parts) == 1:
        return None
    pattern, names = '', []
    for index, part in enumerate(parts):
        if part.startswith('{') and part.endswith('}') and len(part) > 2:
            names.append(part[1:-1])
            pattern += '(.+?)'
        else:
            pattern += re.escape(part)
    match = re.fullmatch(pattern, text, re.S)
    if not match:
        return None
    return dict(zip(names, match.groups()))


def said(text):
    """A sentence with the key and values it came from, for anything cached and repainted.

    A reading is taken once and shown for as long as the window lives, so a sentence kept as
    plain text freezes the language it was read in. The key and its values are what let the
    page paint it again in whatever language is on screen.
    """
    key, fields = key_for(str(text or ''))
    return {'text': str(text or ''), 'key': key, 'fields': fields}


def key_for(text):
    """(key, fields) for a sentence the catalogue produced, in any language it produced it.

    A sentence translated before it was stored cannot be translated again later: it is a
    string in one language with nothing left to say which. Anything that keeps a sentence for
    a later render has to keep its key and the values it carried, and this is how a caller that
    was handed the finished sentence finds them. An exact source-language match wins; after
    that, a template with its placeholders filled is matched, so a sentence built three layers
    down in core still comes back as its key.
    """
    if not isinstance(text, str) or not text.strip():
        return None, {}
    text = text.strip()
    if text in _catalog.strings:
        return text, {}
    best = None
    for key, values in _catalog.strings.items():
        # The source sentence is the key itself, and it is not repeated in the translations,
        # so it has to be tried as well: a template built in the source language is the one
        # that arrives most often, straight out of the core.
        for value in (key, *values.values()):
            if not isinstance(value, str):
                continue
            if '{' not in value:
                # A sentence with no values in it: the translation is the whole sentence.
                if value.strip() == text:
                    return key, {}
                continue
            fields = _template_fields(value, text)
            if fields is None:
                continue
            # The most specific template wins: the one whose fixed text is longest.
            literal = len(re.sub(r'\{\w+\}', '', value))
            if best is None or literal > best[0]:
                best = (literal, key, fields)
    if best:
        return best[1], best[2]
    return None, {}


_catalog = Catalog()
_language = _catalog.source


def catalog():
    return _catalog


def set_language(code):
    global _language
    if code in _catalog.codes:
        _language = code
        return True
    return False


def get_language():
    return _language


def direction(code=None):
    entry = _catalog.meta(code or _language)
    return (entry or {}).get('dir', 'ltr')


def t(text, **fields):
    """Translate one source string into the language the technician chose."""
    return _catalog.t(text, _language, **fields)
