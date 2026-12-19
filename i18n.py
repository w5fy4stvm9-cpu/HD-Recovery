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
import json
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

    def payload(self):
        """What the interface needs: the strings and the language table."""
        return {'source': self.source, 'languages': self.languages, 'strings': self.strings}


def key_for(text):
    """The catalogue key a sentence came from, in whatever language it was built in.

    A sentence translated before it was stored cannot be translated again later: it is a
    string in one language with nothing left to say which. Anything that keeps a sentence
    for a later render has to keep its key instead, and this is how a caller that was handed
    the sentence can still find it. An exact source-language match wins, so a Russian wording
    is never mapped through another entry's translation.
    """
    if not isinstance(text, str) or not text.strip():
        return None
    text = text.strip()
    if text in _catalog.strings:
        return text
    for key, values in _catalog.strings.items():
        for value in values.values():
            if isinstance(value, str) and value.strip() == text:
                return key
    return None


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
