"""AES, CBC and RFC 3394 key unwrap, in the standard library only.

An encrypted iPhone backup is a folder of AES-encrypted files whose keys are
wrapped in a keybag. Reading one means decrypting, and HD Recovery ships with no
cryptography package, so the small set of primitives it needs live here:

    AES-256 block encryption and decryption
    CBC mode over a byte string
    RFC 3394 key wrap and unwrap
    PKCS#7 padding

The tables are generated from the field arithmetic instead of being typed in, so
there is no chance of a transcribed constant being wrong: the S-box is the
multiplicative inverse in GF(2^8) followed by the affine transform, exactly as
FIPS-197 defines it. test_backupcrypto.py pins the result against the published
FIPS-197 and RFC 3394 vectors.

This module knows nothing about backups, phones or files. It is arithmetic.
"""
import struct

__all__ = ['cbc_decrypt', 'cbc_encrypt', 'key_unwrap', 'key_wrap', 'pkcs7_pad', 'pkcs7_unpad']


def _xtime(value):
    value <<= 1
    return (value ^ 0x1B) & 0xFF if value & 0x100 else value


def _gmul(a, b):
    result = 0
    while b:
        if b & 1:
            result ^= a
        a = _xtime(a)
        b >>= 1
    return result


def _build_tables():
    inverse = [0] * 256
    for a in range(1, 256):
        for b in range(1, 256):
            if _gmul(a, b) == 1:
                inverse[a] = b
                break
    sbox = [0] * 256
    for a in range(256):
        x = inverse[a]
        s = x
        for _ in range(4):
            x = ((x << 1) | (x >> 7)) & 0xFF
            s ^= x
        sbox[a] = s ^ 0x63
    isbox = [0] * 256
    for i, value in enumerate(sbox):
        isbox[value] = i
    # Round tables: the column mix folded into the S-box, so one round is four
    # table lookups and four XORs instead of eight multiplies.
    te = [[0] * 256 for _ in range(4)]
    td = [[0] * 256 for _ in range(4)]
    for i in range(256):
        s = sbox[i]
        w = (_gmul(s, 2) << 24) | (s << 16) | (s << 8) | _gmul(s, 3)
        for k in range(4):
            te[k][i] = ((w >> (8 * k)) | (w << (32 - 8 * k))) & 0xFFFFFFFF
        v = isbox[i]
        u = (_gmul(v, 14) << 24) | (_gmul(v, 9) << 16) | (_gmul(v, 13) << 8) | _gmul(v, 11)
        for k in range(4):
            td[k][i] = ((u >> (8 * k)) | (u << (32 - 8 * k))) & 0xFFFFFFFF
    return sbox, isbox, te, td


SBOX, ISBOX, TE, TD = _build_tables()


def _expand_key(key):
    """AES key schedule for 128, 192 and 256-bit keys."""
    if len(key) not in (16, 24, 32):
        raise ValueError('AES needs a 16, 24 or 32-byte key')
    nk = len(key) // 4
    total = 4 * (nk + 7)
    words = list(struct.unpack('>%dI' % nk, key))
    rcon = 1
    for i in range(nk, total):
        temp = words[i - 1]
        if i % nk == 0:
            temp = ((temp << 8) | (temp >> 24)) & 0xFFFFFFFF
            temp = ((SBOX[(temp >> 24) & 0xFF] << 24) | (SBOX[(temp >> 16) & 0xFF] << 16)
                    | (SBOX[(temp >> 8) & 0xFF] << 8) | SBOX[temp & 0xFF])
            temp ^= rcon << 24
            rcon = _xtime(rcon)
        elif nk > 6 and i % nk == 4:
            temp = ((SBOX[(temp >> 24) & 0xFF] << 24) | (SBOX[(temp >> 16) & 0xFF] << 16)
                    | (SBOX[(temp >> 8) & 0xFF] << 8) | SBOX[temp & 0xFF])
        words.append(words[i - nk] ^ temp)
    return words


def _inv_mix_word(word):
    """InvMixColumns on one 32-bit column, used to build the inverse cipher keys."""
    a0, a1, a2, a3 = (word >> 24) & 0xFF, (word >> 16) & 0xFF, (word >> 8) & 0xFF, word & 0xFF
    b0 = _gmul(a0, 14) ^ _gmul(a1, 11) ^ _gmul(a2, 13) ^ _gmul(a3, 9)
    b1 = _gmul(a0, 9) ^ _gmul(a1, 14) ^ _gmul(a2, 11) ^ _gmul(a3, 13)
    b2 = _gmul(a0, 13) ^ _gmul(a1, 9) ^ _gmul(a2, 14) ^ _gmul(a3, 11)
    b3 = _gmul(a0, 11) ^ _gmul(a1, 13) ^ _gmul(a2, 9) ^ _gmul(a3, 14)
    return (b0 << 24) | (b1 << 16) | (b2 << 8) | b3


def _decrypt_schedule(encryption_keys):
    """The equivalent inverse cipher: the middle round keys are InvMixColumns'd
    once here instead of on every block."""
    return encryption_keys[:4] + [_inv_mix_word(w) for w in encryption_keys[4:-4]] + encryption_keys[-4:]


def _rounds(round_keys):
    return len(round_keys) // 4 - 1


def encrypt_block(round_keys, block):
    nr = _rounds(round_keys)
    s0, s1, s2, s3 = struct.unpack('>4I', block)
    s0 ^= round_keys[0]
    s1 ^= round_keys[1]
    s2 ^= round_keys[2]
    s3 ^= round_keys[3]
    k = 4
    for _ in range(nr - 1):
        t0 = TE[0][(s0 >> 24) & 0xFF] ^ TE[1][(s1 >> 16) & 0xFF] ^ TE[2][(s2 >> 8) & 0xFF] ^ TE[3][s3 & 0xFF] ^ round_keys[k]
        t1 = TE[0][(s1 >> 24) & 0xFF] ^ TE[1][(s2 >> 16) & 0xFF] ^ TE[2][(s3 >> 8) & 0xFF] ^ TE[3][s0 & 0xFF] ^ round_keys[k + 1]
        t2 = TE[0][(s2 >> 24) & 0xFF] ^ TE[1][(s3 >> 16) & 0xFF] ^ TE[2][(s0 >> 8) & 0xFF] ^ TE[3][s1 & 0xFF] ^ round_keys[k + 2]
        t3 = TE[0][(s3 >> 24) & 0xFF] ^ TE[1][(s0 >> 16) & 0xFF] ^ TE[2][(s1 >> 8) & 0xFF] ^ TE[3][s2 & 0xFF] ^ round_keys[k + 3]
        s0, s1, s2, s3 = t0, t1, t2, t3
        k += 4
    out = []
    for a, b, c, d in ((s0, s1, s2, s3), (s1, s2, s3, s0), (s2, s3, s0, s1), (s3, s0, s1, s2)):
        out.append((SBOX[(a >> 24) & 0xFF] << 24) | (SBOX[(b >> 16) & 0xFF] << 16)
                   | (SBOX[(c >> 8) & 0xFF] << 8) | SBOX[d & 0xFF])
    base = 4 * nr
    return struct.pack('>4I', out[0] ^ round_keys[base], out[1] ^ round_keys[base + 1],
                       out[2] ^ round_keys[base + 2], out[3] ^ round_keys[base + 3])


def decrypt_block(decryption_keys, block):
    """Decrypt one block with a schedule from _decrypt_schedule()."""
    round_keys = decryption_keys
    nr = _rounds(round_keys)
    base = 4 * nr
    s0, s1, s2, s3 = struct.unpack('>4I', block)
    s0 ^= round_keys[base]
    s1 ^= round_keys[base + 1]
    s2 ^= round_keys[base + 2]
    s3 ^= round_keys[base + 3]
    k = base - 4
    for _ in range(nr - 1):
        t0 = TD[0][(s0 >> 24) & 0xFF] ^ TD[1][(s3 >> 16) & 0xFF] ^ TD[2][(s2 >> 8) & 0xFF] ^ TD[3][s1 & 0xFF] ^ round_keys[k]
        t1 = TD[0][(s1 >> 24) & 0xFF] ^ TD[1][(s0 >> 16) & 0xFF] ^ TD[2][(s3 >> 8) & 0xFF] ^ TD[3][s2 & 0xFF] ^ round_keys[k + 1]
        t2 = TD[0][(s2 >> 24) & 0xFF] ^ TD[1][(s1 >> 16) & 0xFF] ^ TD[2][(s0 >> 8) & 0xFF] ^ TD[3][s3 & 0xFF] ^ round_keys[k + 2]
        t3 = TD[0][(s3 >> 24) & 0xFF] ^ TD[1][(s2 >> 16) & 0xFF] ^ TD[2][(s1 >> 8) & 0xFF] ^ TD[3][s0 & 0xFF] ^ round_keys[k + 3]
        s0, s1, s2, s3 = t0, t1, t2, t3
        k -= 4
    # The inverse cipher keeps the same rotation the round function uses.
    out = []
    for a, b, c, d in ((s0, s3, s2, s1), (s1, s0, s3, s2), (s2, s1, s0, s3), (s3, s2, s1, s0)):
        out.append((ISBOX[(a >> 24) & 0xFF] << 24) | (ISBOX[(b >> 16) & 0xFF] << 16)
                   | (ISBOX[(c >> 8) & 0xFF] << 8) | ISBOX[d & 0xFF])
    return struct.pack('>4I', out[0] ^ round_keys[0], out[1] ^ round_keys[1],
                       out[2] ^ round_keys[2], out[3] ^ round_keys[3])


def cbc_encrypt(key, data, iv=b'\x00' * 16):
    """AES-CBC encrypt; the caller pads. `data` must be a whole number of blocks."""
    if len(data) % 16:
        raise ValueError('CBC input must be a whole number of 16-byte blocks')
    round_keys = _expand_key(key)
    previous = iv
    out = bytearray()
    for offset in range(0, len(data), 16):
        block = bytes(a ^ b for a, b in zip(data[offset:offset + 16], previous))
        previous = encrypt_block(round_keys, block)
        out += previous
    return bytes(out)


def cbc_decrypt(key, data, iv=b'\x00' * 16):
    """AES-CBC decrypt without removing padding."""
    if len(data) % 16:
        raise ValueError('CBC input must be a whole number of 16-byte blocks')
    round_keys = _decrypt_schedule(_expand_key(key))
    previous = iv
    out = bytearray()
    for offset in range(0, len(data), 16):
        block = data[offset:offset + 16]
        plain = decrypt_block(round_keys, block)
        out += bytes(a ^ b for a, b in zip(plain, previous))
        previous = block
    return bytes(out)


def pkcs7_pad(data, block=16):
    n = block - (len(data) % block)
    return data + bytes([n]) * n


def pkcs7_unpad(data, block=16):
    if not data:
        raise ValueError('nothing to unpad')
    n = data[-1]
    if n == 0 or n > block or n > len(data) or data[-n:] != bytes([n]) * n:
        raise ValueError('invalid padding')
    return data[:-n]


def key_wrap(kek, key):
    """RFC 3394 key wrap."""
    if len(kek) not in (16, 24, 32):
        raise ValueError('key wrap needs a 16, 24 or 32-byte key encryption key')
    if len(key) % 8 or len(key) < 16:
        raise ValueError('key wrap needs a key of at least 16 bytes in 8-byte steps')
    round_keys = _expand_key(kek)
    n = len(key) // 8
    a = 0xA6A6A6A6A6A6A6A6
    r = [key[i * 8:(i + 1) * 8] for i in range(n)]
    for j in range(6):
        for i in range(n):
            b = encrypt_block(round_keys, struct.pack('>Q', a) + r[i])
            a = struct.unpack('>Q', b[:8])[0] ^ (n * j + i + 1)
            r[i] = b[8:]
    return struct.pack('>Q', a) + b''.join(r)


def key_unwrap(kek, wrapped):
    """RFC 3394 key unwrap. Raises ValueError when the integrity check fails,
    which is how a wrong backup password shows up."""
    if len(kek) not in (16, 24, 32):
        raise ValueError('key unwrap needs a 16, 24 or 32-byte key encryption key')
    if len(wrapped) % 8 or len(wrapped) < 24:
        raise ValueError('key unwrap needs at least 24 bytes in 8-byte steps')
    round_keys = _decrypt_schedule(_expand_key(kek))
    n = len(wrapped) // 8 - 1
    a = struct.unpack('>Q', wrapped[:8])[0]
    r = [wrapped[8 + i * 8:16 + i * 8] for i in range(n)]
    for j in range(5, -1, -1):
        for i in range(n - 1, -1, -1):
            t = struct.pack('>Q', a ^ (n * j + i + 1)) + r[i]
            b = decrypt_block(round_keys, t)
            a = struct.unpack('>Q', b[:8])[0]
            r[i] = b[8:]
    if a != 0xA6A6A6A6A6A6A6A6:
        raise ValueError('key unwrap integrity check failed')
    return b''.join(r)
