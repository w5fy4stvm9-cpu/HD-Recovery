import unittest

import diagnostics


class TheChecks(unittest.TestCase):
    def test_a_check_that_cannot_run_says_why_instead_of_passing(self):
        rows = diagnostics.run_all({}, [])
        display = [r for r in rows if r['id'] == 'display'][0]
        self.assertEqual(display['state'], 'not_run')
        self.assertEqual(display['reason'], 'relay_not_wired')

    def test_missing_identity_is_named_rather_than_reported_as_normal(self):
        row = diagnostics.check_basic({'product': 'iPhone13,2'})
        self.assertEqual(row['state'], 'not_run')
        self.assertIn('serial', row['missing'])

    def test_a_read_that_happened_is_reported_with_its_value(self):
        row = diagnostics.check_storage({'storage_total': '64000000000', 'storage_free': '1000000000'})
        self.assertEqual(row['state'], 'ok')
        self.assertEqual(row['value']['total'], '64000000000')

    def test_the_order_is_the_page_order(self):
        self.assertEqual([r['id'] for r in diagnostics.run_all({}, [])],
                         ['basic', 'storage', 'battery', 'usage_logs', 'display', 'front_camera', 'rear_camera', 'face_id'])
