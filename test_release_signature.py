"""Tests for the signed-release path: the checksums are only trusted when signed."""

import hashlib
import os
import tempfile
import unittest
from pathlib import Path

import _ed25519
import extensions as x
import minisign
import signing
import verify_release

SUMS = "deadbeef  HDRecovery.exe\ncafebabe  HDRecovery_Setup.exe\n"
COMMENT = "hd-recovery release test"


def make_key(byte):
    seed = bytes([byte]) * 32
    return minisign.SecretKey(bytes([byte]) * 8, seed, _ed25519.public_key(seed))


def public_of(secret):
    return minisign.PublicKey(secret.key_id, secret.key)


def sign_bytes(data, secret, comment=COMMENT):
    signature = _ed25519.sign(secret.seed, hashlib.blake2b(data, digest_size=64).digest())
    global_signature = _ed25519.sign(secret.seed, signature + comment.encode())
    return minisign.Signature(b"ED", secret.key_id, signature, comment, global_signature)


class SumsUrl(unittest.TestCase):
    """release_sums used a name that only existed inside another function."""

    def test_it_asks_the_official_repository_for_the_tag(self):
        import urllib.request
        seen = {}

        class Reply:
            def __init__(self, body):
                self.body = body

            def read(self, *a):
                return self.body

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        original = urllib.request.urlopen
        urllib.request.urlopen = lambda req, timeout=0: seen.setdefault(
            "url", req.full_url) and Reply(b"deadbeef  HDRecovery.exe\n")
        try:
            self.assertIn("HDRecovery.exe", x.release_sums("v1.2.3"))
        finally:
            urllib.request.urlopen = original
        self.assertEqual(seen["url"],
                         "https://github.com/w5fy4stvm9-cpu/HD-Recovery/releases/download/"
                         "v1.2.3/SHA256SUMS.txt")


class VerifiedSums(unittest.TestCase):
    def setUp(self):
        self.primary = make_key(1)
        self.standby = make_key(2)
        self.key_set = signing.KeySet(public_of(self.primary), public_of(self.standby))
        self.directory = tempfile.mkdtemp()
        self.key_set_path = os.path.join(self.directory, "release-keys.json")
        signing.save_key_set(self.key_set_path, self.key_set)

    def tearDown(self):
        import shutil
        shutil.rmtree(self.directory, ignore_errors=True)

    def test_a_signed_checksum_file_reports_its_signer(self):
        text, role = x.verified_sums(SUMS, sign_bytes(SUMS.encode(), self.primary).to_text(),
                                     self.key_set_path)
        self.assertEqual(text, SUMS)
        self.assertEqual(role, signing.PRIMARY)

    def test_an_unsigned_change_is_refused(self):
        signature = sign_bytes(SUMS.encode(), self.primary).to_text()
        with self.assertRaises(ValueError) as ctx:
            x.verified_sums(SUMS + "0000  evil.exe\n", signature, self.key_set_path)
        self.assertIn("does not match its signature", str(ctx.exception))

    def test_a_stranger_key_is_refused(self):
        with self.assertRaises(ValueError) as ctx:
            x.verified_sums(SUMS, sign_bytes(SUMS.encode(), make_key(9)).to_text(),
                            self.key_set_path)
        self.assertIn("primary", str(ctx.exception))

    def test_the_two_fetches_are_wired_together(self):
        calls = {}
        original_sums, original_signature = x.release_sums, x.release_sums_signature
        x.release_sums = lambda tag: calls.setdefault("sums", tag) and SUMS
        x.release_sums_signature = lambda tag: sign_bytes(SUMS.encode(), self.primary).to_text()
        try:
            text, role = x.verified_release_sums("v1.2.3", self.key_set_path)
        finally:
            x.release_sums, x.release_sums_signature = original_sums, original_signature
        self.assertEqual(calls["sums"], "v1.2.3")
        self.assertEqual(role, signing.PRIMARY)


class VerifyReleaseScript(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.mkdtemp()
        self.path = Path(self.directory) / "SHA256SUMS.txt"
        self.path.write_text(SUMS, encoding="utf-8")

    def tearDown(self):
        import shutil
        shutil.rmtree(self.directory, ignore_errors=True)

    def test_it_refuses_a_file_signed_by_another_key(self):
        signature = sign_bytes(SUMS.encode(), make_key(7))
        Path(str(self.path) + ".minisig").write_text(signature.to_text(), encoding="utf-8")
        self.assertEqual(verify_release.main([str(self.path)]), 1)

    def test_it_refuses_a_missing_signature(self):
        self.assertEqual(verify_release.main([str(self.path)]), 1)

    def test_no_arguments_prints_usage(self):
        self.assertEqual(verify_release.main([]), 2)

    def test_the_key_set_gate_passes_with_both_embedded_keys(self):
        # the gate only refuses when a key is missing; with both present it gets
        # past the gate and fails later, on the signature of this test file
        self.assertEqual(verify_release.main([str(self.path), "--require-key-set"]), 1)
        signing.require_complete_key_set(signing.embedded_key_set())


if __name__ == "__main__":
    unittest.main()
