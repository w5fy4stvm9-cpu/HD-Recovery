"""The badge may only appear for a release whose checksums are signed by a key we ship."""

import io
import json
import os
import shutil
import tempfile
import unittest
from unittest.mock import patch

import _ed25519
import extensions as x
import minisign
import signing

SUMS = "68ab501bcf7232fc88ae40408a33870eb51c2e5506693eea7d3eaa1cf05b9082  HDRecovery.exe\n"
COMMENT = "hd-recovery v9.9.9 2026-12-14T10:04:18Z"
REPO = "w5fy4stvm9-cpu/HD-Recovery"


def make_key(byte):
    seed = bytes([byte]) * 32
    return minisign.SecretKey(bytes([byte]) * 8, seed, _ed25519.public_key(seed))


def public_of(secret):
    return minisign.PublicKey(secret.key_id, secret.key)


def sign_bytes(data, secret, comment=COMMENT):
    signature = _ed25519.sign(secret.seed, __import__("hashlib").blake2b(data, digest_size=64).digest())
    global_signature = _ed25519.sign(secret.seed, signature + comment.encode())
    return minisign.Signature(b"ED", secret.key_id, signature, comment, global_signature)


class Response:
    def __init__(self, body):
        self.body = body
        self.headers = {}

    def read(self, *a):
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def release_row(tag, prerelease=False):
    return {'tag_name': tag, 'draft': False, 'prerelease': prerelease, 'published_at': '2026-12-14T00:00:00Z',
            'assets': [{'name': n, 'state': 'uploaded', 'size': 1}
                       for n in ('HDRecovery_Setup.exe', 'SHA256SUMS.txt')]}


class UpdateCheck(unittest.TestCase):
    def setUp(self):
        self.primary = make_key(1)
        self.standby = make_key(2)
        self.stranger = make_key(3)
        self.directory = tempfile.mkdtemp()
        self.key_set_path = os.path.join(self.directory, 'release-keys.json')
        signing.save_key_set(self.key_set_path,
                             signing.KeySet(public_of(self.primary), public_of(self.standby)))

    def tearDown(self):
        shutil.rmtree(self.directory, ignore_errors=True)

    def run_check(self, tag='v99.0.0', signer=None, sums=SUMS, signature_text=None, rows=None, fail_sums=False):
        """One update check against a router that answers by URL, counting what was asked."""
        asked = []

        def fake_urlopen(request, *a, **k):
            url = getattr(request, 'full_url', str(request))
            asked.append(url)
            if 'api.github.com' in url:
                return Response(json.dumps(rows if rows is not None else [release_row(tag)]).encode())
            if fail_sums:
                raise OSError('offline')
            if url.endswith('SHA256SUMS.txt'):
                return Response(sums.encode())
            if url.endswith('.minisig'):
                text = signature_text if signature_text is not None else \
                    sign_bytes(sums.encode(), signer or self.primary).to_text()
                return Response(text.encode())
            raise AssertionError('unexpected url ' + url)

        with patch('urllib.request.urlopen', side_effect=fake_urlopen):
            return x.update_check(REPO, self.key_set_path), asked

    def test_a_signed_newer_release_advertises_itself(self):
        result, asked = self.run_check()
        self.assertTrue(result['newer'])
        self.assertTrue(result['verified'])
        self.assertEqual(result['signed_by'], 'primary')
        self.assertEqual(result['page'], 'https://github.com/' + REPO + '/releases/tag/v99.0.0')
        self.assertEqual(len(asked), 3, asked)

    def test_a_standby_signed_release_advertises_and_names_its_signer(self):
        result, _ = self.run_check(signer=self.standby)
        self.assertTrue(result['newer'])
        self.assertTrue(result['verified'])
        self.assertEqual(result['signed_by'], 'standby')

    def test_an_unsigned_release_cannot_advertise_itself(self):
        result, _ = self.run_check(signer=self.stranger)
        self.assertFalse(result['newer'])
        self.assertFalse(result['verified'])
        self.assertEqual(result['status'], 'unverified_release')
        self.assertIsNone(result['signed_by'])
        self.assertTrue(result['note'], 'the page needs a sentence to show')

    def test_tampered_checksums_are_refused(self):
        good = sign_bytes(SUMS.encode(), self.primary).to_text()
        result, _ = self.run_check(sums=SUMS + "0000  evil.exe\n", signature_text=good)
        self.assertFalse(result['newer'])
        self.assertEqual(result['status'], 'unverified_release')

    def test_a_missing_signature_is_a_silent_no(self):
        result, _ = self.run_check(fail_sums=True)
        self.assertFalse(result['newer'])
        self.assertEqual(result['status'], 'unverified_release')
        self.assertTrue(result.get('verify_error'))

    def test_an_up_to_date_install_fetches_nothing_else(self):
        result, asked = self.run_check(tag='v0.0.1')
        self.assertFalse(result['newer'])
        self.assertEqual(len(asked), 1, 'only the release listing should be fetched when nothing is newer')
        self.assertNotIn('verified', result)

    def test_the_page_url_is_the_tag_it_found(self):
        result, _ = self.run_check(tag='v99.1.2', rows=[release_row('v99.1.2')])
        self.assertTrue(result['newer'])
        self.assertTrue(result['page'].endswith('/releases/tag/v99.1.2'))
