"""The board pane: the schematic the user loads, and a marker per part row.

No schematic art ships with the app. Apple's board drawings are Apple's, and shipping them inside an
application that is distributed is a rights problem; a drawing of our own would be wrong for every
model we did not draw. So the pane holds the user's own file, and it works for any board.

Two files, both the user's:

  * the picture - png, jpg, webp or bmp;
  * a small JSON beside it with the same name, saying where each part sits on that picture.

The JSON is the only thing that can put a marker on a spot:

    {"image": "board.png", "points": {"display": [0.42, 0.31], "battery": [0.55, 0.70]}}

Coordinates are fractions of the picture's width and height, so one file survives being shown at any
size. A part that the file does not place gets no marker and its row says so: a marker dropped at a
guessed spot would point a technician at the wrong component, which is worse than no marker.
"""
import base64
import json
from pathlib import Path

# The parts the check-parts table has rows for, so a marker can only ever name a row that exists.
PARTS = ('display', 'battery', 'rear_camera', 'front_camera', 'main_board',
         'modem', 'sim', 'wifi', 'bluetooth')

MIME = {'.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg',
        '.webp': 'image/webp', '.bmp': 'image/bmp'}

MAX_BYTES = 12 * 1024 * 1024

NOTES = ('no-schematic', 'no-sidecar', 'sidecar-unreadable', 'image-not-found', 'too-large')


def point(x, y):
    """A click turned into a stored point, or None when it is not a spot on the picture."""
    try:
        fx, fy = float(x), float(y)
    except (TypeError, ValueError):
        return None
    if not (0.0 <= fx <= 1.0 and 0.0 <= fy <= 1.0):
        return None
    return [fx, fy]


def key(name, size):
    """What the clicked positions are stored under: the picture's name and its byte size.

    The same drawing saved at a different size is a different file, so positions made on one are
    never silently applied to the other - the technician would be looking at markers on the wrong
    spot and would have no way to tell.
    """
    return '%s:%s' % (str(name).lower(), int(size))


class Store:
    """The positions the technician clicked, kept so the next run on the same picture has them."""

    def __init__(self, path):
        self.path = Path(path)

    def _all(self):
        try:
            data = json.loads(self.path.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            return {}
        return data if isinstance(data, dict) else {}

    def _write(self, data):
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding='utf-8')
        except OSError:
            return False
        return True

    def get(self, key):
        """The stored points for this picture, or None when nothing was ever stored for it.

        None and {} are different answers: {} means the technician cleared them, so a sidecar that
        happens to sit beside the picture must not quietly put them back.
        """
        entry = self._all().get(key)
        if not isinstance(entry, dict):
            return None
        out = {}
        for part, value in entry.items():
            if part not in PARTS or not isinstance(value, (list, tuple)) or len(value) != 2:
                continue
            spot = point(value[0], value[1])
            if spot:
                out[part] = spot
        return out

    def put(self, key, part, x, y):
        if part not in PARTS:
            return None
        spot = point(x, y)
        if spot is None:
            return None
        data = self._all()
        entry = data.get(key)
        entry = dict(entry) if isinstance(entry, dict) else {}
        entry[part] = spot
        data[key] = entry
        return self.get(key) if self._write(data) else None

    def clear(self, key):
        data = self._all()
        data[key] = {}
        return {} if self._write(data) else None


def sidecar_for(image_path):
    """The JSON that belongs to a picture: same name, .json."""
    return Path(image_path).with_suffix('.json')


def _image_for(js_path, data):
    """The picture a sidecar points at: the name inside it, else the same name with an image suffix."""
    named = str((data or {}).get('image') or '').strip()
    if named:
        candidate = (Path(js_path).parent / named)
        if candidate.is_file():
            return candidate
        return None
    for suffix in MIME:
        candidate = Path(js_path).with_suffix(suffix)
        if candidate.is_file():
            return candidate
    return None


def read_points(data):
    """Every point the sidecar places, and every entry it cannot place, with the reason.

    A point outside the picture, a part name that has no row, or a coordinate that is not two
    numbers is rejected here rather than clamped or rounded into a marker that looks right.
    """
    points = {}
    rejected = []
    raw = (data or {}).get('points')
    if not isinstance(raw, dict):
        return points, rejected
    for part, value in raw.items():
        if part not in PARTS:
            rejected.append({'part': str(part), 'why': 'unknown-part'})
            continue
        if not isinstance(value, (list, tuple)) or len(value) != 2:
            rejected.append({'part': part, 'why': 'not-a-point'})
            continue
        try:
            x, y = float(value[0]), float(value[1])
        except (TypeError, ValueError):
            rejected.append({'part': part, 'why': 'not-a-point'})
            continue
        if not (0.0 <= x <= 1.0 and 0.0 <= y <= 1.0):
            rejected.append({'part': part, 'why': 'out-of-picture'})
            continue
        points[part] = [x, y]
    return points, rejected


def load(path, store=None):
    """Read the file the user picked: the picture, its points, and what could not be placed.

    Clicked positions come first: they are this technician's own on this exact picture. A JSON
    beside the picture is the fallback for a file that already carries one.
    """
    path = Path(path)
    data = {}
    note = ''
    if path.suffix.lower() == '.json':
        js_path = path
        try:
            data = json.loads(js_path.read_text(encoding='utf-8'))
        except (OSError, ValueError) as error:
            return {'ok': False, 'error': 'sidecar-unreadable', 'detail': str(error)[:200]}
        image = _image_for(js_path, data)
        if image is None:
            return {'ok': False, 'error': 'image-not-found'}
    else:
        image = path
        js_path = sidecar_for(image)
        if js_path.is_file():
            try:
                data = json.loads(js_path.read_text(encoding='utf-8'))
            except (OSError, ValueError):
                note = 'sidecar-unreadable'
        else:
            note = 'no-sidecar'

    suffix = image.suffix.lower()
    if suffix not in MIME:
        return {'ok': False, 'error': 'not-an-image'}
    try:
        size = image.stat().st_size
    except OSError as error:
        return {'ok': False, 'error': 'image-not-found', 'detail': str(error)[:200]}
    if size > MAX_BYTES:
        return {'ok': False, 'error': 'too-large', 'size': size}
    try:
        blob = image.read_bytes()
    except OSError as error:
        return {'ok': False, 'error': 'image-not-found', 'detail': str(error)[:200]}

    sidecar_points, rejected = read_points(data)
    stored = store.get(key(image.name, size)) if store is not None else None
    if stored is not None:
        points, source = stored, 'clicked'
    elif sidecar_points:
        points, source = sidecar_points, 'sidecar'
    else:
        points, source = {}, 'none'
    return {'ok': True,
            'image': 'data:%s;base64,%s' % (MIME[suffix], base64.b64encode(blob).decode('ascii')),
            'name': image.name,
            'size': size,
            'key': key(image.name, size),
            'points': points,
            'source': source,
            'rejected': rejected,
            'note': note}


def markers(rows, points):
    """One entry per row: where its marker goes, or that the loaded file does not place it."""
    out = []
    for row in rows or []:
        part = row.get('part')
        point = (points or {}).get(part)
        if point:
            out.append({'part': part, 'x': point[0], 'y': point[1], 'placed': True})
        else:
            out.append({'part': part, 'placed': False})
    return out
