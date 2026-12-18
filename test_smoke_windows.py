"""The smoke path itself: it must skip on Linux and never claim more than it checked."""

import os
import unittest

import smoke_windows


class Smoke(unittest.TestCase):
    def test_it_skips_where_the_calls_do_not_exist(self):
        if os.name == 'nt':
            self.skipTest('this assertion is about the Linux side')
        self.assertEqual(smoke_windows.main(), 0)

    def test_the_port_it_probes_cannot_be_a_real_one(self):
        number = int(smoke_windows.IMPOSSIBLE_PORT[3:])
        self.assertGreaterEqual(number, 200, 'a low COM number could exist on a real machine')
