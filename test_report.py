"""The report document: four sections, and what each one says when it was not read."""
import re
import unittest
from datetime import datetime

import report, session

DEVICE = {'ProductType': 'iPhone14,2', 'SerialNumber': 'A1B2C3D4E5F6', 'model': 'iPhone 13 Pro',
          'serial': 'A1B2C3D4E5F6'}
WHEN = datetime(2026, 12, 17, 8, 15)


def build(artifacts):
    return session.create('/tmp/report-test-session', DEVICE, artifacts, WHEN)


class TestSections(unittest.TestCase):
    def test_the_document_holds_the_four_sections(self):
        doc = report.document(build({}))
        for _key, title, _hint in report.SECTIONS:
            self.assertIn(title, doc)

    def test_the_full_serial_and_the_file_name_are_on_the_first_page(self):
        doc = report.document(build({}))
        self.assertIn('A1B2C3D4E5F6', doc)
        self.assertIn('iPhone-13-Pro_A1B2C3D4E5F6_2026-12-17_0815.pdf', doc)

    def test_a_section_that_was_not_read_says_so_and_has_no_table(self):
        doc = report.document(build({'device': session.artifact('read', rows=[('الطراز', 'iPhone 13 Pro')])}))
        self.assertIn(report.WHY['fuse'], doc)
        self.assertIn(report.STATE_WORDS['not-read'], doc)
        # the fuse section contributes no table: only the device section does
        self.assertEqual(doc.count('<table>'), 1)

    def test_unavailable_and_not_read_are_different_sentences(self):
        doc = report.document(build({'fuse': session.artifact('unavailable')}))
        self.assertIn(report.WHY_UNAVAILABLE['fuse'], doc)
        self.assertIn(report.STATE_WORDS['unavailable'], doc)
        self.assertNotIn(report.WHY['fuse'], doc)

    def test_every_page_is_numbered_and_the_total_is_right(self):
        doc = report.document(build({}))
        total = len(report.SECTIONS)
        self.assertEqual(doc.count('class="page"'), total)
        self.assertIn('صفحة %s من %s' % (report._num(1), report._num(total)), doc)
        self.assertIn('صفحة %s من %s' % (report._num(total), report._num(total)), doc)

    def test_a_read_section_prints_its_rows_and_its_source(self):
        doc = report.document(build({'fuse': session.artifact('read', source='dump.txt',
                                                             rows=[('CPID', '0x8030')])}))
        self.assertIn('0x8030', doc)
        self.assertIn('dump.txt', doc)
        self.assertIn(report.STATE_WORDS['read'], doc)

    def test_a_long_log_continues_on_another_page_instead_of_being_cut(self):
        lines = ['line %d' % n for n in range(1, report.MAX_LINES * 2 + 5)]
        doc = report.document(build({'flash': session.artifact('read', lines=lines)}))
        self.assertIn('line 1', doc)
        self.assertIn('line %d' % (report.MAX_LINES * 2 + 4), doc)
        self.assertIn('تكملة', doc)

    def test_text_from_the_phone_is_escaped_not_run(self):
        doc = report.document(build({'panic': session.artifact('read', rows=[('<script>x</script>', 'y')])}))
        self.assertNotIn('<script>x</script>', doc)
        self.assertIn('&lt;script&gt;', doc)

    def test_a_read_section_with_nothing_in_it_says_so_instead_of_showing_nothing(self):
        doc = report.document(build({'flash': session.artifact('read')}))
        self.assertIn('مفيش فيه صف واحد', doc)


class TestOnePhoneOnly(unittest.TestCase):
    def test_a_section_from_another_phone_is_flagged_on_its_page_and_listed_on_the_first(self):
        doc = report.document(build({'fuse': session.artifact('read', device={'cpid': '0x8030'})}))
        self.assertIn('0x8030', doc)
        self.assertIn('0x8110', doc)
        self.assertIn('جهاز تاني', doc)
        self.assertIn(report.MISMATCH_HEAD, doc)

    def test_a_flagged_section_carries_a_red_pill_and_not_the_green_one(self):
        doc = report.document(build({'device': session.artifact('read', rows=[('الطراز', 'iPhone 13 Pro')]),
                                     'fuse': session.artifact('read', device={'model': '8030'})}))
        self.assertIn('<span class="state foreign-pill">%s</span>' % report.FOREIGN_WORD, doc)
        self.assertEqual(doc.count('class="state foreign-pill"'), 1)
        # the section that really was read from this phone keeps the green pill
        self.assertIn('<span class="state read">%s</span>' % report.STATE_WORDS['read'], doc)

    def test_a_report_about_one_phone_carries_no_such_flag(self):
        doc = report.document(build({'fuse': session.artifact('read', device={'cpid': '0x8110'})}))
        self.assertNotIn(report.MISMATCH_HEAD, doc)
        self.assertNotIn('class="foreign"', doc)


if __name__ == '__main__':
    unittest.main()
