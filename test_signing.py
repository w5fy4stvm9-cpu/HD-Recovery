"""Tests for the release key set: what a release may change and what it may not."""

import json
import os
import shutil
import tempfile
import unittest

import _ed25519
import minisign
import signing

SUMS = b"deadbeef  HDRecovery.exe\ncafebabe  HDRecovery_Setup.exe\n"
COMMENT = "hd-recovery release test"


def make_key(byte):
    seed = bytes([byte]) * 32
    key_id = bytes([byte]) * 8
    return minisign.SecretKey(key_id, seed, _ed25519.public_key(seed))


def public_of(secret):
    return minisign.PublicKey(secret.key_id, secret.key)


def sign_bytes(data, secret, comment=COMMENT):
    signature = _ed25519.sign(secret.seed, __import__("hashlib").blake2b(
        data, digest_size=64).digest())
    global_signature = _ed25519.sign(secret.seed, signature + comment.encode())
    return minisign.Signature(b"ED", secret.key_id, signature, comment, global_signature)


class EmbeddedKeys(unittest.TestCase):
    def test_the_embedded_primary_is_the_release_key(self):
        key_set = signing.embedded_key_set()
        self.assertEqual(key_set.primary.key_id.hex(), "19cbe2272d1e9ec3")
        self.assertEqual(key_set.primary.tag, b"Ed")

    def test_the_embedded_set_is_a_primary_and_a_standby(self):
        key_set = signing.embedded_key_set()
        self.assertEqual(key_set.primary.key_id.hex(), "19cbe2272d1e9ec3")
        self.assertEqual(key_set.standby.key_id.hex(), "c0d32e470dd77e5f")
        self.assertNotEqual(key_set.primary.key_id, key_set.standby.key_id)
        self.assertTrue(signing.require_complete_key_set(key_set))

    def test_an_incomplete_set_still_fails_loudly(self):
        key_set = signing.KeySet(signing.embedded_key_set().primary, None)
        with self.assertRaises(signing.SigningError) as ctx:
            signing.require_complete_key_set(key_set)
        self.assertIn("standby", str(ctx.exception))


class VerifyManifest(unittest.TestCase):
    def setUp(self):
        self.primary = make_key(1)
        self.standby = make_key(2)
        self.key_set = signing.KeySet(public_of(self.primary), public_of(self.standby))

    def test_primary_signed_release_verifies(self):
        role, key = signing.verify_manifest(SUMS, sign_bytes(SUMS, self.primary), self.key_set)
        self.assertEqual(role, signing.PRIMARY)
        self.assertEqual(key.key_id, self.primary.key_id)

    def test_standby_signed_release_verifies(self):
        role, key = signing.verify_manifest(SUMS, sign_bytes(SUMS, self.standby), self.key_set)
        self.assertEqual(role, signing.STANDBY)

    def test_a_stranger_key_is_refused_and_both_roles_are_named(self):
        with self.assertRaises(signing.SigningError) as ctx:
            signing.verify_manifest(SUMS, sign_bytes(SUMS, make_key(9)), self.key_set)
        message = str(ctx.exception)
        self.assertIn("primary", message)
        self.assertIn("standby", message)

    def test_changed_sums_are_refused(self):
        signature = sign_bytes(SUMS, self.primary)
        with self.assertRaises(signing.SigningError):
            signing.verify_manifest(SUMS + b"0000  evil.exe\n", signature, self.key_set)


class Rotation(unittest.TestCase):
    def setUp(self):
        self.primary = make_key(1)
        self.standby = make_key(2)
        self.key_set = signing.KeySet(public_of(self.primary), public_of(self.standby))
        self.new_primary = make_key(3)
        self.new_standby = make_key(4)

    def asset(self, primary=None, standby=None):
        primary = primary or self.new_primary
        standby = standby or self.new_standby
        return (public_of(primary).to_text() + public_of(standby).to_text()).encode()

    def test_a_primary_signed_release_changes_nothing(self):
        role, _, new_set = signing.check_release(
            SUMS, sign_bytes(SUMS, self.primary), self.key_set)
        self.assertEqual(role, signing.PRIMARY)
        self.assertIsNone(new_set)

    def test_a_standby_signed_release_without_a_key_set_is_refused(self):
        with self.assertRaises(signing.SigningError) as ctx:
            signing.check_release(SUMS, sign_bytes(SUMS, self.standby), self.key_set)
        self.assertIn("carries no new key set", str(ctx.exception))

    def test_a_standby_signed_release_with_a_signed_key_set_rotates(self):
        asset = self.asset()
        role, key, new_set = signing.check_release(
            SUMS, sign_bytes(SUMS, self.standby), self.key_set,
            asset, sign_bytes(asset, self.standby))
        self.assertEqual(role, signing.STANDBY)
        self.assertEqual(new_set.primary.key_id, self.new_primary.key_id)
        self.assertEqual(new_set.standby.key_id, self.new_standby.key_id)
        # wholesale replacement: the old standby is gone, not appended
        self.assertNotIn(self.standby.key_id,
                         [k.key_id for _, k in new_set.keys()])

    def test_a_key_set_signed_by_the_primary_is_refused(self):
        asset = self.asset()
        with self.assertRaises(signing.SigningError) as ctx:
            signing.check_release(SUMS, sign_bytes(SUMS, self.standby), self.key_set,
                                  asset, sign_bytes(asset, self.primary))
        self.assertIn("not signed by the standby", str(ctx.exception))

    def test_a_key_set_that_reuses_the_old_standby_is_refused(self):
        asset = self.asset(standby=self.standby)
        with self.assertRaises(signing.SigningError) as ctx:
            signing.check_release(SUMS, sign_bytes(SUMS, self.standby), self.key_set,
                                  asset, sign_bytes(asset, self.standby))
        self.assertIn("reuses the old standby", str(ctx.exception))

    def test_a_key_set_that_promotes_the_old_standby_is_refused(self):
        asset = self.asset(primary=self.standby)
        with self.assertRaises(signing.SigningError) as ctx:
            signing.check_release(SUMS, sign_bytes(SUMS, self.standby), self.key_set,
                                  asset, sign_bytes(asset, self.standby))
        self.assertIn("old standby as its primary", str(ctx.exception))

    def test_an_unsigned_key_set_is_refused(self):
        asset = self.asset()
        with self.assertRaises(signing.SigningError):
            signing.check_release(SUMS, sign_bytes(SUMS, self.standby), self.key_set,
                                  asset, sign_bytes(asset, make_key(9)))


class KeySetText(unittest.TestCase):
    def test_four_lines_are_two_keys(self):
        primary, standby = make_key(1), make_key(2)
        text = public_of(primary).to_text() + public_of(standby).to_text()
        parsed = signing.parse_key_set_text(text)
        self.assertEqual(parsed.primary.key_id, primary.key_id)
        self.assertEqual(parsed.standby.key_id, standby.key_id)

    def test_the_same_key_twice_is_refused(self):
        text = public_of(make_key(1)).to_text() * 2
        with self.assertRaises(signing.SigningError) as ctx:
            signing.parse_key_set_text(text)
        self.assertIn("same key twice", str(ctx.exception))

    def test_the_wrong_number_of_lines_is_refused(self):
        with self.assertRaises(signing.SigningError) as ctx:
            signing.parse_key_set_text(public_of(make_key(1)).to_text())
        self.assertIn("four lines", str(ctx.exception))


class Storage(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.mkdtemp()
        self.path = os.path.join(self.directory, "release-keys.json")

    def tearDown(self):
        shutil.rmtree(self.directory, ignore_errors=True)

    def test_absent_file_falls_back_to_the_embedded_set(self):
        key_set = signing.load_key_set(self.path)
        self.assertEqual(key_set.primary.key_id.hex(), "19cbe2272d1e9ec3")

    def test_saving_replaces_the_whole_set(self):
        first = signing.KeySet(public_of(make_key(1)), public_of(make_key(2)))
        signing.save_key_set(self.path, first)
        second = signing.KeySet(public_of(make_key(3)), public_of(make_key(4)))
        signing.save_key_set(self.path, second)
        loaded = signing.load_key_set(self.path)
        self.assertEqual([k.key_id for _, k in loaded.keys()],
                         [make_key(3).key_id, make_key(4).key_id])
        stored = json.loads(open(self.path, encoding="utf-8").read())
        self.assertEqual(sorted(stored), ["primary", "standby"])

    def test_a_broken_stored_set_fails_loudly(self):
        with open(self.path, "w", encoding="utf-8") as handle:
            handle.write('{"primary": "not a key", "standby": null}')
        with self.assertRaises(signing.SigningError):
            signing.load_key_set(self.path)


if __name__ == "__main__":
    unittest.main()
