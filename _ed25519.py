"""Vendored Ed25519, written out from RFC 8032 section 5.1.

Source read for this file: RFC 8032, "Edwards-Curve Digital Signature
Algorithm (EdDSA)", https://www.rfc-editor.org/rfc/rfc8032/ - the curve and
point arithmetic in 5.1.3, the encoding in 5.1.2, signing in 5.1.6,
verification in 5.1.7, and the test vectors in 7.1 that this file is checked
against in test_ed25519.py.

It is an independent pure-Python transcription of the RFC's equations, not
copied from another library, so it carries no third-party licence. It is
deliberately slow and constant-time-free: it signs release files in CI and
verifies downloads, and it never touches an attacker-controlled secret.

One deviation, stated so nobody has to guess: verify() uses the cofactorless
equation [S]B = R + [k]A, as libsodium's crypto_sign_verify_detached does,
rather than the RFC's cofactored [8][S]B = [8]R + [8][k]A. The cofactorless
check is the stricter of the two and accepts every RFC 8032 test vector.
"""

import hashlib

P = 2 ** 255 - 19
L = 2 ** 252 + 27742317777372353535851937790883648493
_D = -121665 * pow(121666, P - 2, P) % P
_I = pow(2, (P - 1) // 4, P)


def _recover_x(y, sign):
    if y >= P:
        return None
    x2 = (y * y - 1) * pow(_D * y * y + 1, P - 2, P) % P
    if x2 == 0:
        return None if sign else 0
    x = pow(x2, (P + 3) // 8, P)
    if (x * x - x2) % P != 0:
        x = x * _I % P
    if (x * x - x2) % P != 0:
        return None
    if (x & 1) != sign:
        x = P - x
    return x


_GY = 4 * pow(5, P - 2, P) % P
_GX = _recover_x(_GY, 0)
_G = (_GX, _GY, 1, _GX * _GY % P)
_ZERO = (0, 1, 1, 0)


def _add(p, q):
    a = (p[1] - p[0]) * (q[1] - q[0]) % P
    b = (p[1] + p[0]) * (q[1] + q[0]) % P
    c = p[3] * q[3] * 2 * _D % P
    d = p[2] * q[2] * 2 % P
    e, f, g, h = b - a, d - c, d + c, b + a
    return (e * f % P, g * h % P, f * g % P, e * h % P)


def _mul(s, p):
    q = _ZERO
    while s > 0:
        if s & 1:
            q = _add(q, p)
        p = _add(p, p)
        s >>= 1
    return q


def _equal(p, q):
    return ((p[0] * q[2] - q[0] * p[2]) % P == 0
            and (p[1] * q[2] - q[1] * p[2]) % P == 0)


def _encode(p):
    zi = pow(p[2], P - 2, P)
    x = p[0] * zi % P
    y = p[1] * zi % P
    return (y | ((x & 1) << 255)).to_bytes(32, "little")


def _decode(b):
    if len(b) != 32:
        return None
    v = int.from_bytes(b, "little")
    sign = v >> 255
    y = v & ((1 << 255) - 1)
    x = _recover_x(y, sign)
    if x is None:
        return None
    return (x, y, 1, x * y % P)


def _clamp(h32):
    a = bytearray(h32)
    a[0] &= 248
    a[31] &= 127
    a[31] |= 64
    return bytes(a)


def _h(m):
    return hashlib.sha512(m).digest()


def public_key(seed):
    """32-byte private seed -> 32-byte public key (RFC 8032 5.1.5)."""
    if len(seed) != 32:
        raise ValueError("an Ed25519 seed is 32 bytes, got %d" % len(seed))
    h = _h(seed)
    a = int.from_bytes(_clamp(h[:32]), "little")
    return _encode(_mul(a, _G))


def sign(seed, msg):
    """Sign msg with a 32-byte seed; returns the 64-byte signature."""
    if len(seed) != 32:
        raise ValueError("an Ed25519 seed is 32 bytes, got %d" % len(seed))
    h = _h(seed)
    a = int.from_bytes(_clamp(h[:32]), "little")
    prefix = h[32:]
    pub = _encode(_mul(a, _G))
    r = int.from_bytes(_h(prefix + msg), "little") % L
    r_enc = _encode(_mul(r, _G))
    k = int.from_bytes(_h(r_enc + pub + msg), "little") % L
    s = (r + k * a) % L
    return r_enc + s.to_bytes(32, "little")


def verify(pub, msg, sig):
    """True when sig is a valid Ed25519 signature of msg under pub."""
    if len(sig) != 64 or len(pub) != 32:
        return False
    a_point = _decode(pub)
    if a_point is None:
        return False
    r_point = _decode(sig[:32])
    if r_point is None:
        return False
    s = int.from_bytes(sig[32:], "little")
    if s >= L:
        return False
    k = int.from_bytes(_h(sig[:32] + pub + msg), "little") % L
    return _equal(_mul(s, _G), _add(r_point, _mul(k, a_point)))
