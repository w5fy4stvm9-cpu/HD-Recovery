"""The report file name: the pattern exactly as approved, and what happens when a field is not
safe, not there, or would collide with another report."""
from datetime import datetime
import unittest

import reportname


class TestPattern(unittest.TestCase):
    def test_the_approved_example_comes_out_exactly(self):
        name = reportname.build('iPhone 13', 'A1B2C3D4E5F6', datetime(2026, 12, 17, 8, 15))
        self.assertEqual(name, 'iPhone-13_A1B2C3D4E5F6_2026-12-17_0815.pdf')

    def test_a_longer_marketing_name_keeps_its_words(self):
        name = reportname.build('iPhone 14 Pro Max', 'F2LX9K3QP7C1', datetime(2026, 1, 2, 23, 5))
        self.assertEqual(name, 'iPhone-14-Pro-Max_F2LX9K3QP7C1_2026-01-02_2305.pdf')

    def test_the_model_comes_first_and_the_full_serial_is_in_the_name(self):
        name = reportname.build('iPhone 13', 'A1B2C3D4E5F6', datetime(2026, 12, 17, 8, 15))
        self.assertEqual(name.split('_')[0], 'iPhone-13')
        self.assertIn('A1B2C3D4E5F6', name)

    def test_two_reports_for_one_phone_on_one_day_do_not_collide(self):
        early = reportname.build('iPhone 13', 'A1B2C3D4E5F6', datetime(2026, 12, 17, 8, 15))
        late = reportname.build('iPhone 13', 'A1B2C3D4E5F6', datetime(2026, 12, 17, 14, 42))
        self.assertNotEqual(early, late)

    def test_the_extension_is_pdf(self):
        self.assertTrue(reportname.build('iPhone 13', 'X', datetime(2026, 12, 17, 8, 15)).endswith('.pdf'))


class TestUnsafeText(unittest.TestCase):
    def test_characters_a_file_system_refuses_are_replaced(self):
        name = reportname.build('iPhone/13:Pro*?', 'A1B2/C3\\D4', datetime(2026, 12, 17, 8, 15))
        self.assertEqual(name, 'iPhone-13-Pro_A1B2-C3-D4_2026-12-17_0815.pdf')

    def test_a_trailing_dot_or_space_is_not_left_on_a_part(self):
        self.assertEqual(reportname.safe_part('iPhone 13. '), 'iPhone-13')

    def test_a_name_windows_reserves_is_not_used_as_a_file(self):
        self.assertEqual(reportname.safe_part('CON'), '_CON')
        self.assertEqual(reportname.safe_part('com1'), '_com1')

    def test_a_missing_field_says_unknown_in_its_own_place(self):
        name = reportname.build('', '', datetime(2026, 12, 17, 8, 15))
        self.assertEqual(name, 'unknown_unknown_2026-12-17_0815.pdf')

    def test_a_very_long_model_name_is_shortened_but_the_serial_and_time_stay(self):
        name = reportname.build('iPhone ' * 40, 'A1B2C3D4E5F6', datetime(2026, 12, 17, 8, 15))
        self.assertLessEqual(len(name), reportname.MAX_NAME)
        self.assertIn('_A1B2C3D4E5F6_2026-12-17_0815.pdf', name)


class TestFromDevice(unittest.TestCase):
    def test_the_marketing_name_is_used_not_the_product_type(self):
        device = {'ProductType': 'iPhone14,2', 'SerialNumber': 'A1B2C3D4E5F6'}
        name = reportname.from_device(device, datetime(2026, 12, 17, 8, 15))
        self.assertEqual(name, 'iPhone-13-Pro_A1B2C3D4E5F6_2026-12-17_0815.pdf')
        self.assertNotIn('iPhone14', name)

    def test_an_unknown_product_type_is_not_given_a_name(self):
        device = {'ProductType': 'iPhone99,9', 'SerialNumber': 'A1B2C3D4E5F6'}
        name = reportname.from_device(device, datetime(2026, 12, 17, 8, 15))
        self.assertEqual(name, 'unknown_A1B2C3D4E5F6_2026-12-17_0815.pdf')

    def test_the_header_carries_the_full_serial_and_the_same_file_name(self):
        device = {'ProductType': 'iPhone14,2', 'SerialNumber': 'A1B2C3D4E5F6'}
        head = reportname.identity(device, datetime(2026, 12, 17, 8, 15))
        self.assertEqual(head['serial'], 'A1B2C3D4E5F6')
        self.assertEqual(head['model'], 'iPhone 13 Pro')
        self.assertEqual(head['when'], '2026-12-17 08:15')
        self.assertEqual(head['file'], 'iPhone-13-Pro_A1B2C3D4E5F6_2026-12-17_0815.pdf')


if __name__ == '__main__':
    unittest.main()
