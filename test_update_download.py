"""The downloader continues a broken transfer instead of starting over.

This is the case the update page is designed for: a link that drops in the middle of an 18 MB
installer. Every test here talks to a real socket, because what is being tested is what the
server said and what the client did with it: a 206 that starts where the file ends, a 200 that
ignores the range, a 416, and a body that stops short of its stated length.
"""
import hashlib
import http.server
import tempfile
import threading
import unittest
from pathlib import Path

import extensions as x

BODY = bytes(range(256)) * 4096  # 1 MiB


class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'
    body = BODY
    honour_range = True
    cut_after = None
    requests = []

    def log_message(self, *args):
        pass

    def do_GET(self):
        cls = type(self)
        start = 0
        span = self.headers.get('Range')
        cls.requests.append(span)
        if span and cls.honour_range:
            start = int(span.split('=')[1].split('-')[0])
            if start >= len(cls.body):
                self.send_response(416)
                self.send_header('Content-Range', 'bytes */%d' % len(cls.body))
                self.send_header('Content-Length', '0')
                self.end_headers()
                return
            payload = cls.body[start:]
            self.send_response(206)
            self.send_header('Content-Range', 'bytes %d-%d/%d' % (start, len(cls.body) - 1, len(cls.body)))
        else:
            payload = cls.body
            self.send_response(200)
        self.send_header('Content-Length', str(len(payload)))
        self.end_headers()
        if cls.cut_after is not None:
            self.wfile.write(payload[:cls.cut_after])
            self.wfile.flush()
            self.close_connection = True
            try:
                self.connection.close()
            except OSError:
                pass
            return
        try:
            self.wfile.write(payload)
        except (BrokenPipeError, ConnectionResetError):
            # The client hung up, which is the point of more than one test here.
            pass


class Base(unittest.TestCase):
    def setUp(self):
        Handler.body = BODY
        Handler.honour_range = True
        Handler.cut_after = None
        Handler.requests = []
        self.server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.server.shutdown)
        self.addCleanup(self.server.server_close)
        self.url = 'http://127.0.0.1:%d/HDRecovery_Setup.exe' % self.server.server_address[1]
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.part = Path(self.tmp.name) / 'HDRecovery_Setup.exe.part'


class TestDownloadTo(Base):
    def test_a_whole_file_arrives_and_hashes_to_what_it_is(self):
        seen = []
        got = x.download_to(self.url, self.part, 4 * 1024 * 1024, report=lambda *a, **k: seen.append((a, k)))
        self.assertEqual(got['bytes'], len(BODY))
        self.assertEqual(got['resumed_from'], 0)
        self.assertEqual(got['sha256'], hashlib.sha256(BODY).hexdigest())
        self.assertEqual(self.part.read_bytes(), BODY)
        self.assertEqual(seen[-1][0][1], len(BODY))
        self.assertEqual(seen[-1][0][2], len(BODY))

    def test_a_transfer_that_breaks_keeps_what_arrived_and_says_so(self):
        Handler.cut_after = 400 * 1024
        with self.assertRaises(x.DownloadError):
            x.download_to(self.url, self.part, 4 * 1024 * 1024)
        self.assertEqual(len(self.part.read_bytes()), 400 * 1024)

    def test_the_next_attempt_asks_for_the_rest_and_the_file_ends_complete(self):
        Handler.cut_after = 400 * 1024
        with self.assertRaises(x.DownloadError):
            x.download_to(self.url, self.part, 4 * 1024 * 1024)
        Handler.cut_after = None
        got = x.download_to(self.url, self.part, 4 * 1024 * 1024)
        self.assertEqual(Handler.requests[0], None)
        self.assertEqual(Handler.requests[1], 'bytes=%d-' % (400 * 1024))
        self.assertEqual(got['resumed_from'], 400 * 1024)
        self.assertEqual(got['bytes'], len(BODY))
        self.assertEqual(self.part.read_bytes(), BODY)
        self.assertEqual(got['sha256'], hashlib.sha256(BODY).hexdigest())

    def test_a_server_that_ignores_the_range_is_taken_at_its_word(self):
        # A 200 means the whole body is coming, so the part is replaced rather than spliced.
        self.part.write_bytes(b'x' * 400)
        Handler.honour_range = False
        got = x.download_to(self.url, self.part, 4 * 1024 * 1024)
        self.assertEqual(got['resumed_from'], 0)
        self.assertEqual(self.part.read_bytes(), BODY)

    def test_a_part_longer_than_the_file_starts_over_instead_of_failing(self):
        self.part.write_bytes(b'x' * (len(BODY) + 10))
        got = x.download_to(self.url, self.part, 4 * 1024 * 1024)
        self.assertEqual(got['bytes'], len(BODY))
        self.assertEqual(self.part.read_bytes(), BODY)

    def test_a_server_that_stops_short_of_its_stated_length_is_a_failure_not_a_file(self):
        # No reset and no exception: the body simply ends. The stated length is what catches it.
        class Quiet(Handler):
            def do_GET(self):
                self.send_response(200)
                self.send_header('Content-Length', str(len(BODY)))
                self.end_headers()
                self.wfile.write(BODY[:1000])
                self.close_connection = True
                try:
                    self.connection.close()
                except OSError:
                    pass
        self.server.RequestHandlerClass = Quiet
        with self.assertRaises(x.DownloadError):
            x.download_to(self.url, self.part, 4 * 1024 * 1024)
        self.assertEqual(len(self.part.read_bytes()), 1000)

    def test_a_body_over_the_limit_is_refused_and_nothing_is_left_behind(self):
        with self.assertRaises(ValueError):
            x.download_to(self.url, self.part, 1024)
        self.assertFalse(self.part.exists())


if __name__ == '__main__':
    unittest.main()
