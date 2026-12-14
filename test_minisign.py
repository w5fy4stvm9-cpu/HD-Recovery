"""Tests for minisign.py, against the format and against the official tool.

The cross-check tests run the real minisign binary when it is on PATH and
skip otherwise; CI installs it, so on CI nothing is skipped.
"""

import hashlib
import os
import shutil
import subprocess
import tempfile
import unittest

import _ed25519
import minisign

SEED = bytes(range(32))
KEY_ID = bytes.fromhex("0011223344556677")
TRUSTED = "hd-recovery test 2026-12-14"


def make_key():
    return minisign.SecretKey(KEY_ID, SEED, _ed25519.public_key(SEED))


def make_public():
    return minisign.PublicKey(KEY_ID, _ed25519.public_key(SEED))


class PublicKeyFormat(unittest.TestCase):
    def test_body_is_42_bytes_with_Ed_tag(self):
        text = make_public().to_text()
        lines = text.splitlines()
        self.assertEqual(len(lines), 2)
        self.assertTrue(lines[0].startswith("untrusted comment: minisign public key "))
        body = minisign._b64decode(lines[1], "body")
        self.assertEqual(len(body), 42)
        self.assertEqual(body[:2], b"Ed")
        self.assertEqual(body[2:10], KEY_ID)
        self.assertEqual(body[10:], _ed25519.public_key(SEED))

    def test_comment_shows_the_key_id_reversed(self):
        # minisign prints the eight key id bytes in reverse order
        text = make_public().to_text()
        self.assertIn(minisign.short_id(KEY_ID), text)
        self.assertEqual(minisign.short_id(bytes.fromhex("19cbe2272d1e9ec3")),
                         "C39E1E2D27E2CB19")

    def test_round_trip(self):
        parsed = minisign.PublicKey.from_text(make_public().to_text())
        self.assertEqual(parsed.key_id, KEY_ID)
        self.assertEqual(parsed.key, _ed25519.public_key(SEED))

    def test_wrong_tag_is_refused(self):
        body = b"XX" + KEY_ID + _ed25519.public_key(SEED)
        text = "untrusted comment: x\n%s\n" % minisign._b64encode(body)
        with self.assertRaises(minisign.MinisignError) as ctx:
            minisign.PublicKey.from_text(text)
        self.assertIn("expected", str(ctx.exception))


class SecretKeyFormat(unittest.TestCase):
    def _write(self, directory, kdf_alg=b"\x00\x00", seed=SEED):
        pub = _ed25519.public_key(seed)
        body = (b"Ed" + kdf_alg + b"B2" + b"\x00" * 32 + b"\x00" * 8 + b"\x00" * 8
                + KEY_ID + seed + pub + b"\x00" * 32)
        path = os.path.join(directory, "test.key")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("untrusted comment: minisign encrypted secret key\n%s\n"
                         % minisign._b64encode(body))
        return path

    def test_reads_an_unencrypted_key(self):
        with tempfile.TemporaryDirectory() as directory:
            path = self._write(directory)
            key = minisign.read_secret_key(path)
        self.assertEqual(key.key_id, KEY_ID)
        self.assertEqual(key.seed, SEED)
        self.assertEqual(key.key, _ed25519.public_key(SEED))

    def test_refuses_a_passphrase_protected_key(self):
        with tempfile.TemporaryDirectory() as directory:
            path = self._write(directory, kdf_alg=b"Sc")
            with self.assertRaises(minisign.MinisignError) as ctx:
                minisign.read_secret_key(path)
        self.assertIn("passphrase-protected", str(ctx.exception))

    def test_refuses_a_corrupt_key(self):
        with tempfile.TemporaryDirectory() as directory:
            # a key file whose stored public key does not match its seed
            body = (b"Ed" + b"\x00\x00" + b"B2" + b"\x00" * 48
                    + KEY_ID + SEED + _ed25519.public_key(bytes(range(1, 33)))
                    + b"\x00" * 32)
            path = os.path.join(directory, "broken.key")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("untrusted comment: minisign encrypted secret key\n%s\n"
                             % minisign._b64encode(body))
            with self.assertRaises(minisign.MinisignError) as ctx:
                minisign.read_secret_key(path)
        self.assertIn("corrupt", str(ctx.exception))


class SignAndVerify(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.mkdtemp()
        self.path = os.path.join(self.directory, "SHA256SUMS.txt")
        with open(self.path, "w", encoding="utf-8") as handle:
            handle.write("deadbeef  HDRecovery-setup.exe\n")

    def tearDown(self):
        shutil.rmtree(self.directory, ignore_errors=True)

    def test_round_trip_and_shape(self):
        signature = minisign.sign_file(self.path, make_key(), TRUSTED)
        lines = signature.to_text().splitlines()
        self.assertEqual(len(lines), 4)
        self.assertTrue(lines[0].startswith("untrusted comment: "))
        self.assertEqual(lines[2], "trusted comment: " + TRUSTED)
        body = minisign._b64decode(lines[1], "body")
        self.assertEqual(len(body), 74)
        self.assertEqual(body[:2], b"ED")
        self.assertEqual(body[2:10], KEY_ID)
        self.assertTrue(minisign.verify_file(self.path, make_public(), signature))

    def test_prehashed_signature_covers_the_blake2b_digest(self):
        signature = minisign.sign_file(self.path, make_key(), TRUSTED)
        with open(self.path, "rb") as handle:
            digest = hashlib.blake2b(handle.read(), digest_size=64).digest()
        self.assertTrue(_ed25519.verify(_ed25519.public_key(SEED), digest,
                                        signature.signature))

    def test_legacy_Ed_tag_is_accepted(self):
        with open(self.path, "rb") as handle:
            raw = handle.read()
        signature = _ed25519.sign(SEED, raw)
        global_signature = _ed25519.sign(SEED, signature + TRUSTED.encode())
        legacy = minisign.Signature(b"Ed", KEY_ID, signature, TRUSTED, global_signature)
        self.assertTrue(minisign.verify_file(self.path, make_public(), legacy))
        # and the same bytes in the file are not what a prehashed signature covers
        prehashed = minisign.Signature(b"ED", KEY_ID, signature, TRUSTED, global_signature)
        with self.assertRaises(minisign.MinisignError):
            minisign.verify_file(self.path, make_public(), prehashed)

    def test_tampered_file_is_refused(self):
        signature = minisign.sign_file(self.path, make_key(), TRUSTED)
        with open(self.path, "a", encoding="utf-8") as handle:
            handle.write("extra\n")
        with self.assertRaises(minisign.MinisignError) as ctx:
            minisign.verify_file(self.path, make_public(), signature)
        self.assertIn("does not match its signature", str(ctx.exception))

    def test_changed_trusted_comment_is_refused(self):
        signature = minisign.sign_file(self.path, make_key(), TRUSTED)
        signature.trusted_comment = TRUSTED + " (edited)"
        with self.assertRaises(minisign.MinisignError) as ctx:
            minisign.verify_file(self.path, make_public(), signature)
        self.assertIn("not covered by the signature", str(ctx.exception))

    def test_trailing_newline_in_the_comment_boundary_is_refused(self):
        signature = minisign.sign_file(self.path, make_key(), TRUSTED)
        signature.trusted_comment = TRUSTED + "\n"
        with self.assertRaises(minisign.MinisignError):
            minisign.verify_file(self.path, make_public(), signature)

    def test_prefix_in_the_comment_boundary_is_refused(self):
        signature = minisign.sign_file(self.path, make_key(), TRUSTED)
        signature.trusted_comment = "trusted comment: " + TRUSTED
        with self.assertRaises(minisign.MinisignError):
            minisign.verify_file(self.path, make_public(), signature)

    def test_a_different_key_is_refused(self):
        signature = minisign.sign_file(self.path, make_key(), TRUSTED)
        other = minisign.PublicKey(bytes.fromhex("8899aabbccddeeff"),
                                   _ed25519.public_key(bytes(range(1, 33))))
        with self.assertRaises(minisign.MinisignError) as ctx:
            minisign.verify_file(self.path, other, signature)
        self.assertIn("signed with key", str(ctx.exception))

    def test_a_newline_in_the_trusted_comment_cannot_be_signed(self):
        with self.assertRaises(minisign.MinisignError):
            minisign.sign_file(self.path, make_key(), "one\ntwo")

    def test_signature_must_have_four_lines(self):
        text = minisign.sign_file(self.path, make_key(), TRUSTED).to_text()
        with self.assertRaises(minisign.MinisignError) as ctx:
            minisign.Signature.from_text("\n".join(text.splitlines()[:3]))
        self.assertIn("4", str(ctx.exception))

    def test_unknown_algorithm_is_refused(self):
        text = minisign.sign_file(self.path, make_key(), TRUSTED).to_text()
        lines = text.splitlines()
        body = minisign._b64decode(lines[1], "body")
        lines[1] = minisign._b64encode(b"ZZ" + body[2:])
        with self.assertRaises(minisign.MinisignError) as ctx:
            minisign.Signature.from_text("\n".join(lines))
        self.assertIn("ZZ", str(ctx.exception))


@unittest.skipUnless(shutil.which("minisign"), "the official minisign is not on PATH")
class OfficialTool(unittest.TestCase):
    """Cross-checks against the real minisign binary."""

    def setUp(self):
        self.directory = tempfile.mkdtemp()
        self.key = os.path.join(self.directory, "test.key")
        self.pub = os.path.join(self.directory, "test.pub")
        subprocess.run(["minisign", "-G", "-E", "-W", "-f", "-p", self.pub, "-s", self.key],
                       check=True, stdin=subprocess.DEVNULL,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.path = os.path.join(self.directory, "SHA256SUMS.txt")
        with open(self.path, "w", encoding="utf-8") as handle:
            handle.write("deadbeef  HDRecovery-setup.exe\n")

    def tearDown(self):
        shutil.rmtree(self.directory, ignore_errors=True)

    def test_our_signature_verifies_with_the_official_tool(self):
        signature = minisign.sign_file(self.path, minisign.read_secret_key(self.key), TRUSTED)
        sig_path = minisign.signature_path_for(self.path)
        with open(sig_path, "w", encoding="utf-8") as handle:
            handle.write(signature.to_text())
        result = subprocess.run(["minisign", "-V", "-m", self.path, "-p", self.pub,
                                 "-x", sig_path],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_signatures_are_not_byte_identical_because_the_tool_randomises(self):
        # minisign does not derive the nonce the deterministic RFC 8032 way, so
        # two signatures over the same file differ; what must hold is that each
        # tool accepts the other's signature, which the tests below check.
        key = minisign.read_secret_key(self.key)
        ours = minisign.sign_file(self.path, key, TRUSTED).to_text()
        subprocess.run(["minisign", "-S", "-s", self.key, "-m", self.path, "-t", TRUSTED],
                       check=True, stdin=subprocess.DEVNULL,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        with open(minisign.signature_path_for(self.path), encoding="utf-8") as handle:
            theirs = handle.read()
        self.assertNotEqual(ours.strip().splitlines()[1], theirs.strip().splitlines()[1])
        self.assertEqual(ours.strip().splitlines()[2], theirs.strip().splitlines()[2])

    def test_official_prehashed_signature_verifies_with_our_code(self):
        subprocess.run(["minisign", "-S", "-s", self.key, "-m", self.path, "-t", TRUSTED],
                       check=True, stdin=subprocess.DEVNULL,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        signature = minisign.Signature.from_file(minisign.signature_path_for(self.path))
        self.assertEqual(signature.tag, b"ED")
        self.assertTrue(minisign.verify_file(
            self.path, minisign.PublicKey.from_file(self.pub), signature))

    def test_official_legacy_signature_verifies_with_our_code(self):
        subprocess.run(["minisign", "-S", "-l", "-s", self.key, "-m", self.path, "-t", TRUSTED],
                       check=True, stdin=subprocess.DEVNULL,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        signature = minisign.Signature.from_file(minisign.signature_path_for(self.path))
        self.assertEqual(signature.tag, b"Ed")
        self.assertTrue(minisign.verify_file(
            self.path, minisign.PublicKey.from_file(self.pub), signature))

    def test_our_public_key_file_is_the_one_the_tool_writes(self):
        theirs = minisign.PublicKey.from_file(self.pub)
        ours = minisign.PublicKey.from_text(theirs.to_text())
        self.assertEqual(ours.key_id, theirs.key_id)
        self.assertEqual(ours.key, theirs.key)
        with open(self.pub, encoding="utf-8") as handle:
            written = handle.read().strip().splitlines()[0]
        self.assertEqual(ours.to_text().strip().splitlines()[0], written)


if __name__ == "__main__":
    unittest.main()
