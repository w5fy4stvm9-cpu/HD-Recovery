"""The minisign signature format, Ed25519, as the official minisign writes it.

Sources read for this file (not recalled):

  * https://jedisct1.github.io/minisign/ - the usage block and the algorithm.
  * https://signing.go.phpboyscout.uk/reference/file-formats/ - the four-line
    layout, the 74-byte signature body and the global-signature boundary.
  * the shipped minisign 2.0.1 binary's own usage text (`minisign` with no
    arguments), and files that binary produced, checked one by one.

Every statement below was checked against files minisign 2.0.1 wrote, not
inferred. test_minisign.py repeats those checks and cross-checks this module
against the official tool whenever it is on PATH.

The format:

  A signature file is four lines.
    1  untrusted comment: <anything>
    2  base64 of 74 bytes: "ED" or "Ed" | key id (8) | signature (64)
    3  trusted comment: <text>
    4  base64 of the global signature (64 bytes)

  "ED" (prehashed, what this module writes and what 2.0.1 writes by default
  for an Ed25519 key) signs the BLAKE2b-512 digest of the file.
  "Ed" (the -l legacy format) signs the file's bytes directly. Both are read
  here, because an older release may carry the legacy tag.

  The global signature is Ed25519 over the 64 signature bytes followed by the
  trusted-comment text that follows "trusted comment: ", with no prefix and no
  trailing newline.

  A public key file is two lines; the tag is "Ed" even though the signatures
  made with it carry "ED".

  A secret key file is two lines; the body is 158 bytes:
  sig_alg(2) kdf_alg(2) chk_alg(2) salt(32) opslimit(8) memlimit(8)
  key id(8) seed(32) public key(32) checksum(32).
  An unencrypted key (minisign -G -W, the only form that can sign with no
  terminal) has kdf_alg 0x0000 and a zero salt.

This module does not reproduce minisign's own 32-byte secret-key checksum:
the sources read do not define how it is derived, and guessing it would be
worse than not having it. Instead read_secret_key() checks the stored public
key against the one the seed produces, which catches a corrupted or truncated
key file with the same certainty.
"""

import base64
import binascii
import hashlib
import os

import _ed25519

TAG_PREHASHED = b"ED"
TAG_LEGACY = b"Ed"
PUBLIC_TAG = b"Ed"
SIGNATURE_BODY_LEN = 74
GLOBAL_SIGNATURE_LEN = 64
SECRET_KEY_BODY_LEN = 158
LEGACY_MAX_BYTES = 64 * 1024 * 1024
CHUNK = 1024 * 1024


class MinisignError(Exception):
    """A signature, key or file that cannot be trusted, with the reason."""


def _b64decode(text, what):
    try:
        return base64.b64decode(text, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise MinisignError("%s is not valid base64: %s" % (what, exc))


def _b64encode(raw):
    return base64.b64encode(raw).decode("ascii")


def _lines(path):
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as handle:
            return [line for line in handle.read().splitlines() if line.strip()]
    except OSError as exc:
        raise MinisignError("cannot read %s: %s" % (path, exc))


def short_id(key_id):
    """The key id as minisign prints it in its comment line (reversed hex)."""
    return bytes(reversed(key_id)).hex().upper()


def digest_file(path):
    """BLAKE2b-512 of the file, streamed."""
    hasher = hashlib.blake2b(digest_size=64)
    try:
        with open(path, "rb") as handle:
            while True:
                block = handle.read(CHUNK)
                if not block:
                    break
                hasher.update(block)
    except OSError as exc:
        raise MinisignError("cannot read %s: %s" % (path, exc))
    return hasher.digest()


class PublicKey:
    def __init__(self, key_id, key, tag=PUBLIC_TAG):
        self.key_id = key_id
        self.key = key
        self.tag = tag

    @classmethod
    def from_text(cls, text, source="public key"):
        lines = [line for line in text.splitlines() if line.strip()]
        if len(lines) < 2:
            raise MinisignError("%s must have a comment line and a key line" % source)
        body = _b64decode(lines[1].strip(), "%s body" % source)
        if len(body) != 42:
            raise MinisignError(
                "%s body is %d bytes, a public key is 42" % (source, len(body)))
        if body[:2] != PUBLIC_TAG:
            raise MinisignError(
                "%s has algorithm %r, expected %r" % (source, body[:2], PUBLIC_TAG))
        return cls(body[2:10], body[10:42])

    @classmethod
    def from_file(cls, path):
        lines = _lines(path)
        return cls.from_text("\n".join(lines), "public key %s" % path)

    def to_text(self):
        body = self.tag + self.key_id + self.key
        return ("untrusted comment: minisign public key %s\n%s\n"
                % (short_id(self.key_id), _b64encode(body)))


class SecretKey:
    def __init__(self, key_id, seed, key):
        self.key_id = key_id
        self.seed = seed
        self.key = key


def read_secret_key(path):
    """Read an unencrypted minisign Ed25519 secret key file."""
    lines = _lines(path)
    if len(lines) < 2:
        raise MinisignError("secret key %s must have a comment line and a key line" % path)
    body = _b64decode(lines[1].strip(), "secret key body")
    if len(body) != SECRET_KEY_BODY_LEN:
        raise MinisignError(
            "secret key body is %d bytes, expected %d" % (len(body), SECRET_KEY_BODY_LEN))
    sig_alg, kdf_alg = body[0:2], body[2:4]
    if sig_alg != PUBLIC_TAG:
        raise MinisignError(
            "secret key algorithm is %r, not Ed25519 (%r); generate one with "
            "minisign -G -E" % (sig_alg, PUBLIC_TAG))
    if kdf_alg != b"\x00\x00":
        raise MinisignError(
            "this secret key is passphrase-protected (kdf %r) and minisign has "
            "no way to take a passphrase without a terminal; the build signs "
            "with an unencrypted key (minisign -G -E -W)" % (kdf_alg,))
    key_id, seed, key = body[54:62], body[62:94], body[94:126]
    if _ed25519.public_key(seed) != key:
        raise MinisignError(
            "secret key %s is corrupt: the stored public key does not match the seed" % path)
    return SecretKey(key_id, seed, key)


class Signature:
    def __init__(self, tag, key_id, signature, trusted_comment, global_signature,
                 untrusted_comment="signature from minisign secret key"):
        self.tag = tag
        self.key_id = key_id
        self.signature = signature
        self.trusted_comment = trusted_comment
        self.global_signature = global_signature
        self.untrusted_comment = untrusted_comment
        self.subject = "the file"

    @classmethod
    def from_text(cls, text, source="signature"):
        lines = [line for line in text.splitlines() if line.strip()]
        if len(lines) != 4:
            raise MinisignError(
                "%s has %d non-empty lines, a minisign signature has 4"
                % (source, len(lines)))
        body = _b64decode(lines[1].strip(), "%s body" % source)
        if len(body) != SIGNATURE_BODY_LEN:
            raise MinisignError(
                "%s body is %d bytes, expected %d"
                % (source, len(body), SIGNATURE_BODY_LEN))
        tag = body[:2]
        if tag not in (TAG_PREHASHED, TAG_LEGACY):
            raise MinisignError(
                "%s uses algorithm %r, this build reads %r and %r"
                % (source, tag, TAG_PREHASHED, TAG_LEGACY))
        prefix = "trusted comment: "
        if not lines[2].startswith(prefix):
            raise MinisignError(
                "%s line 3 must start with %r, it starts with %r"
                % (source, prefix, lines[2][:32]))
        global_signature = _b64decode(lines[3].strip(), "%s global signature" % source)
        if len(global_signature) != GLOBAL_SIGNATURE_LEN:
            raise MinisignError(
                "%s global signature is %d bytes, expected %d"
                % (source, len(global_signature), GLOBAL_SIGNATURE_LEN))
        return cls(tag, body[2:10], body[10:74], lines[2][len(prefix):],
                   global_signature, lines[0])

    @classmethod
    def from_file(cls, path):
        return cls.from_text("\n".join(_lines(path)), "signature %s" % path)

    def to_text(self):
        body = self.tag + self.key_id + self.signature
        return ("untrusted comment: %s\n%s\ntrusted comment: %s\n%s\n"
                % (self.untrusted_comment, _b64encode(body), self.trusted_comment,
                   _b64encode(self.global_signature)))


def signature_path_for(path):
    return str(path) + ".minisig"


def sign_file(path, secret_key, trusted_comment, untrusted_comment=None):
    """Sign a file the way minisign 2.0.1 does: prehashed "ED" plus a global signature."""
    if not trusted_comment:
        raise MinisignError("a trusted comment is required; it is part of what is signed")
    if "\n" in trusted_comment or "\r" in trusted_comment:
        raise MinisignError("the trusted comment cannot contain a newline")
    signature = _ed25519.sign(secret_key.seed, digest_file(path))
    global_signature = _ed25519.sign(
        secret_key.seed, signature + trusted_comment.encode("utf-8"))
    kwargs = {}
    if untrusted_comment is not None:
        kwargs["untrusted_comment"] = untrusted_comment
    return Signature(TAG_PREHASHED, secret_key.key_id, signature, trusted_comment,
                     global_signature, **kwargs)


def _legacy_payload(path):
    try:
        size = os.path.getsize(path)
    except OSError as exc:
        raise MinisignError("cannot read %s: %s" % (path, exc))
    if size > LEGACY_MAX_BYTES:
        raise MinisignError(
            "%s is %d bytes; a legacy (\"Ed\") signature covers the whole file, "
            "so it is only read up to %d bytes" % (path, size, LEGACY_MAX_BYTES))
    with open(path, "rb") as handle:
        return handle.read()


def _verify_payload(payload, public_key, signature):
    if signature.key_id != public_key.key_id:
        raise MinisignError(
            "signed with key %s, this build trusts %s"
            % (short_id(signature.key_id), short_id(public_key.key_id)))
    comment = signature.trusted_comment.encode("utf-8")
    if not _ed25519.verify(public_key.key, signature.signature + comment,
                           signature.global_signature):
        raise MinisignError(
            "the trusted comment is not covered by the signature, so the file "
            "was signed by someone else or the comment was changed")
    if not _ed25519.verify(public_key.key, payload, signature.signature):
        raise MinisignError("%s does not match its signature" % signature.subject)
    return True


def verify_file(path, public_key, signature):
    """Raise MinisignError unless signature is valid for path under public_key."""
    if signature.tag == TAG_PREHASHED:
        payload = digest_file(path)
    else:
        payload = _legacy_payload(path)
    signature.subject = path
    return _verify_payload(payload, public_key, signature)


def verify_bytes(data, public_key, signature, subject="the data"):
    """verify_file for content already in memory."""
    if signature.tag == TAG_PREHASHED:
        payload = hashlib.blake2b(data, digest_size=64).digest()
    else:
        payload = data
    signature.subject = subject
    return _verify_payload(payload, public_key, signature)


def verify(path, public_key_path, signature_file=None):
    """Convenience: verify path against a public key file, raising on any doubt."""
    public_key = PublicKey.from_file(public_key_path)
    signature = Signature.from_file(signature_file or signature_path_for(path))
    verify_file(path, public_key, signature)
    return signature
