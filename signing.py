"""The release keys this build trusts, and what a signed release must carry.

A release is trusted when its SHA256SUMS.txt verifies against a key embedded
here, because the sums file is what names the hash of every published asset.
Two Ed25519 public keys are embedded: a primary and a standby.

Rotation, as decided and not negotiable at runtime: a release that verifies
against the STANDBY key must itself carry a new key set (a new primary and a
new standby) signed by that standby. The app verifies the new set and then
replaces its whole key set, never appends to it. A release that verifies
against the primary never changes the key set, so an old release replayed
later cannot hand out new keys.

Until the standby pair exists, EMBEDDED_STANDBY_TEXT is empty and
require_complete_key_set() fails, so the publish job cannot ship a release
that claims a standby it does not have.
"""

import json
from pathlib import Path

import minisign

EMBEDDED_PRIMARY_TEXT = (
    "untrusted comment: minisign public key C39E1E2D27E2CB19\n"
    "RWQZy+InLR6ew8bFltFpxeTip7TAShHDAcy5IeoHlnJtR3S+BC+N3gcS\n"
)

# The standby half of the set. Its private key is deliberately NOT in CI: it
# exists only in the vault and in an encrypted archive, so a compromise of the
# build environment cannot hand over both halves and the rotation guard keeps
# its meaning. Rotating therefore needs a person to restore it, by design.
EMBEDDED_STANDBY_TEXT = (
    "untrusted comment: minisign public key 5F7ED70D472ED3C0\n"
    "RWTA0y5HDdd+XzOdLjly0yYwXRQcEhmslb7PIjvGO38VpB6+9R6EToR0\n"
)

PRIMARY = "primary"
STANDBY = "standby"


class SigningError(Exception):
    """A key set or a signed release that cannot be trusted, with the reason."""


class KeySet:
    def __init__(self, primary, standby=None):
        self.primary = primary
        self.standby = standby

    @property
    def complete(self):
        return self.primary is not None and self.standby is not None

    def keys(self):
        for role, key in ((PRIMARY, self.primary), (STANDBY, self.standby)):
            if key is not None:
                yield role, key

    def by_role(self, role):
        key = self.primary if role == PRIMARY else self.standby
        if key is None:
            raise SigningError("this build has no %s key" % role)
        return key

    def to_json(self):
        return {"primary": self.primary.to_text() if self.primary else None,
                "standby": self.standby.to_text() if self.standby else None}

    @classmethod
    def from_json(cls, data):
        def load(text, role):
            if not text:
                return None
            try:
                return minisign.PublicKey.from_text(text, "%s key" % role)
            except minisign.MinisignError as exc:
                raise SigningError(str(exc))
        if not isinstance(data, dict):
            raise SigningError("a stored key set must be an object")
        return cls(load(data.get("primary"), PRIMARY), load(data.get("standby"), STANDBY))


def embedded_key_set():
    def load(text, role):
        if not text:
            return None
        try:
            return minisign.PublicKey.from_text(text, "%s key" % role)
        except minisign.MinisignError as exc:
            raise SigningError(str(exc))
    return KeySet(load(EMBEDDED_PRIMARY_TEXT, PRIMARY), load(EMBEDDED_STANDBY_TEXT, STANDBY))


def require_complete_key_set(key_set):
    """Raise unless both a primary and a standby key are present."""
    missing = []
    for role in (PRIMARY, STANDBY):
        if (key_set.primary if role == PRIMARY else key_set.standby) is None:
            missing.append(role)
    if missing:
        raise SigningError(
            "this build has no %s key: a signed release needs a primary and a "
            "standby, so the standby pair must be generated before publishing"
            % " and ".join(missing))
    return True


def verify_manifest(sums_bytes, signature, key_set, subject="SHA256SUMS.txt"):
    """Verify a release's sums file. Returns (role, key) or raises SigningError."""
    failures = []
    for role, key in key_set.keys():
        try:
            minisign.verify_bytes(sums_bytes, key, signature, subject)
            return role, key
        except minisign.MinisignError as exc:
            failures.append("%s: %s" % (role, exc))
    if not failures:
        raise SigningError("this build has no release keys to verify against")
    raise SigningError("%s is not signed by any key this build trusts (%s)"
                       % (subject, "; ".join(failures)))


def parse_key_set_text(text, source="key set"):
    """Read a key set asset: a primary block, then a standby block."""
    lines = [line for line in text.splitlines() if line.strip()]
    if len(lines) != 4:
        raise SigningError(
            "%s must be four lines (two public keys), it has %d non-empty lines"
            % (source, len(lines)))
    try:
        primary = minisign.PublicKey.from_text("\n".join(lines[:2]), "primary key")
        standby = minisign.PublicKey.from_text("\n".join(lines[2:]), "standby key")
    except minisign.MinisignError as exc:
        raise SigningError(str(exc))
    if primary.key_id == standby.key_id:
        raise SigningError("%s names the same key twice" % source)
    return KeySet(primary, standby)


def check_release(sums_bytes, signature, key_set, key_set_asset=None,
                  key_set_signature=None):
    """Verify a release and decide what happens to the key set.

    Returns (role, key, new_key_set) where new_key_set is None when nothing
    changes. A standby-signed release without a valid new key set is refused:
    the standby only exists to rotate, so a standby-signed release that carries
    no rotation is either a mistake or a replay.
    """
    role, key = verify_manifest(sums_bytes, signature, key_set)
    if role == PRIMARY:
        return role, key, None
    if key_set_asset is None or key_set_signature is None:
        raise SigningError(
            "this release is signed by the standby key but carries no new key "
            "set, so it cannot rotate and must not be trusted")
    try:
        minisign.verify_bytes(key_set_asset, key_set.by_role(STANDBY),
                              key_set_signature, "the new key set")
    except minisign.MinisignError as exc:
        raise SigningError("the new key set is not signed by the standby key: %s" % exc)
    new_set = parse_key_set_text(key_set_asset.decode("utf-8", "replace"))
    if new_set.primary.key_id == key.key_id:
        raise SigningError(
            "the new key set keeps the old standby as its primary; a rotation "
            "needs a new primary and a new standby")
    if new_set.standby.key_id == key.key_id:
        raise SigningError(
            "the new key set reuses the old standby; a rotation needs a new standby")
    return role, key, new_set


def load_key_set(path, fallback=None):
    """Read the adopted key set from disk, or return the embedded one."""
    path = Path(path)
    if not path.is_file():
        return fallback if fallback is not None else embedded_key_set()
    try:
        return KeySet.from_json(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, ValueError) as exc:
        raise SigningError("cannot read the stored key set %s: %s" % (path, exc))


def save_key_set(path, key_set):
    """Replace the stored key set wholesale. Never merges with what was there."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(key_set.to_json(), indent=2, sort_keys=True),
                         encoding="utf-8")
    temporary.replace(path)
    return path
