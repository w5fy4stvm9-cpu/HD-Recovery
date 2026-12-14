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


class TestThePhonesAShopSees(unittest.TestCase):
    """The table has to name the phones that actually come in, not only the current lineup."""

    def test_the_older_iphones_are_named(self):
        self.assertTrue(d.marketing_name('iPhone9,1').startswith('iPhone 7'))
        self.assertTrue(d.marketing_name('iPhone10,1').startswith('iPhone 8'))
        self.assertTrue(d.marketing_name('iPhone10,3').startswith('iPhone X'))
        self.assertEqual(d.marketing_name('iPhone11,8'), 'iPhone XR')
        self.assertEqual(d.marketing_name('iPhone12,1'), 'iPhone 11')

    def test_the_table_covers_phones_and_tablets(self):
        self.assertGreater(len(d.table()['names']), 250)
        self.assertTrue(d.marketing_name('iPad13,18'))


class TestTheBuilder(unittest.TestCase):
    def test_it_takes_identifier_and_name_and_skips_incomplete_rows(self):
        import importlib.util
        from pathlib import Path
        spec = importlib.util.spec_from_file_location('builder', Path('tools/build_device_names.py'))
        module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
        out = module.rows([{'identifier': 'iPhone13,2', 'name': 'iPhone 12'},
                           {'identifier': 'iPhone14,5', 'name': 'iPhone 13'},
                           {'identifier': '', 'name': 'nothing'},
                           {'identifier': 'iPhone15,2'}])
        self.assertEqual(out, {'iPhone13,2': 'iPhone 12', 'iPhone14,5': 'iPhone 13'})
