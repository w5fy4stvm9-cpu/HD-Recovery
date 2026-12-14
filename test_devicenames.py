"""The name shown beside a phone comes from a table with a source, or it is not shown."""
import json, unittest
from pathlib import Path
import devicenames as d
import core as c


class TestTheTable(unittest.TestCase):
    def test_it_says_where_it_came_from_and_when(self):
        doc = d.table()
        self.assertTrue(doc['source'].startswith('https://'))
        self.assertRegex(doc['read_at'], r'^\d{4}-\d{2}-\d{2}$')
        self.assertIn('support.apple.com', doc['cross_check'])
        self.assertTrue(doc['names'])

    def test_a_known_product_type_gets_its_name(self):
        self.assertEqual(d.marketing_name('iPhone13,2'), 'iPhone 12')
        self.assertEqual(d.marketing_name('iPhone14,5'), 'iPhone 13')

    def test_an_unknown_product_type_gets_nothing(self):
        self.assertEqual(d.marketing_name('iPhone99,9'), '')
        self.assertEqual(d.marketing_name(''), '')
        self.assertEqual(d.marketing_name(None), '')

    def test_no_name_is_derived_from_the_pattern(self):
        # A model Apple ships after this table was written must degrade to the identifier.
        for invented in ('iPhone20,1', 'iPhone13,9', 'iPad99,1'):
            self.assertEqual(d.marketing_name(invented), '', invented)
