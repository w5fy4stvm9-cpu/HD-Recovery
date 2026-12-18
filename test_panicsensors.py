"""The panic layers: an iBoot number is never read as a sensor code, and a contradiction is not answered."""
import unittest

import i18n


def setUpModule():
    """The note the table hands the page is read in the chosen language, so fix it here."""
    i18n.set_language('en')


def tearDownModule():
    i18n.set_language('ru')

import panicsensors


class TestRouting(unittest.TestCase):
    def test_a_sensor_array_line_gives_its_bitmask(self):
        routed = panicsensors.route('SMC PANIC - ASSERTION FAILED: SMC BSC failure sensor array : 0x0 0x600000')
        self.assertEqual(routed['sensor'], [6291456])
        self.assertEqual(routed['iboot'], [])

    def test_the_placeholder_zero_is_dropped(self):
        routed = panicsensors.route('sensor array : 0x0 0x0 0x800000')
        self.assertEqual(routed['sensor'], [8388608])

    def test_a_decimal_sensor_array_is_still_the_sensor_layer(self):
        routed = panicsensors.route('sensor array: 0 6291456')
        self.assertEqual(routed['sensor'], [6291456])

    def test_an_iboot_numeric_panic_is_its_own_layer(self):
        routed = panicsensors.route('iBoot Panic :190')
        self.assertEqual(routed['iboot'], [190])
        self.assertEqual(routed['sensor'], [])

    def test_an_iboot_number_is_never_looked_up_as_a_sensor_code(self):
        answer = panicsensors.analyse('iBoot Panic :190', 'iPhone18,1')
        self.assertEqual(answer['sensor'], [])
        self.assertEqual(len(answer['iboot']), 1)
        self.assertIn('not sensor codes', answer['iboot'][0]['note'])

    def test_a_log_with_both_layers_answers_each_one_separately(self):
        answer = panicsensors.analyse('iBoot Panic :190\nSMC PANIC sensor array : 0x0 0x600000', 'iPhone18,1')
        self.assertEqual([item['decimal'] for item in answer['sensor']], [6291456])
        self.assertEqual([item['value'] for item in answer['iboot']], [190])

    def test_named_sensors_are_routed_to_the_keyword_table(self):
        routed = panicsensors.route('Missing sensor(s): mic1, prs0')
        self.assertEqual(routed['named'], ['mic1', 'prs0'])
        self.assertEqual(routed['sensor'], [])


class TestLookup(unittest.TestCase):
    def test_the_series_decides_what_a_code_means(self):
        seventeen = panicsensors.lookup(0x600000, '17 Series')
        self.assertEqual(seventeen['state'], 'ready')
        self.assertEqual(seventeen['series'][0]['component'], 'Tail flex cable')
        self.assertEqual(seventeen['series'][0]['confidence'], 'High')
        eighteen = panicsensors.lookup(0x600000, 'iPhone 18 & Duo')
        self.assertEqual(eighteen['state'], 'ready')
        self.assertIn('Barometer', eighteen['series'][0]['component'])

    def test_a_product_type_resolves_to_its_series(self):
        self.assertEqual(panicsensors.series_for('iPhone18,1'), '17 Series')
        self.assertEqual(panicsensors.series_for('iPhone17,1'), '16 Pro')
        self.assertEqual(panicsensors.series_for('nothing here'), '')

    def test_a_code_the_workbook_gives_twice_is_not_answered(self):
        answer = panicsensors.lookup(0x800000)
        self.assertEqual(answer['state'], 'contested')
        self.assertEqual(len(answer['reference']), 2)
        self.assertEqual({item['component'] for item in answer['reference']},
                         {'IR Camera / Dot Projector', 'Audio DSP & Codec'})

    def test_the_same_part_written_twice_is_not_a_contradiction(self):
        """A case difference or a trailing word must not manufacture a contradiction."""
        for code in (0x20, 0x40, 0x41, 0xA1):
            answer = panicsensors.lookup(code)
            self.assertEqual(answer['state'], 'ready', (hex(code), answer['contested']))
            self.assertTrue(answer['series'], hex(code))

    def test_a_real_contradiction_still_shows_both_readings(self):
        answer = panicsensors.lookup(0x200000)
        self.assertEqual(answer['state'], 'contested')
        self.assertEqual(len({item['component'] for item in answer['reference']}), 2)

    def test_normalising_a_reading_does_not_hide_a_different_part(self):
        self.assertTrue(panicsensors.same_part('Charging circuit / PMIC path', 'Charging Circuit / PMIC'))
        self.assertTrue(panicsensors.same_part('Battery data', 'Battery Data (+ Extra Line)'))
        self.assertFalse(panicsensors.same_part('Wireless Charging Flex', 'IR Camera / Dot Projector'))
        self.assertFalse(panicsensors.same_part('Tail flex cable', 'Wireless charging flex'))

    def test_an_unmapped_upper_bit_shows_no_component(self):
        answer = panicsensors.lookup(0x1000000)
        self.assertEqual(answer['state'], 'unmapped')
        self.assertEqual(answer['series'], [])

    def test_a_code_outside_the_table_says_unknown(self):
        self.assertEqual(panicsensors.lookup(0x12345678)['state'], 'unknown')

    def test_the_model_dependent_row_is_a_caution_not_an_answer(self):
        answer = panicsensors.lookup(0x600000, '16 Series')
        self.assertEqual(answer['state'], 'ready')
        self.assertTrue(answer['notes'])
        self.assertEqual(answer['notes'][0]['series'], 'MODEL-DEPENDENT')


class TestKeyword(unittest.TestCase):
    def test_a_named_sensor_points_at_a_part(self):
        item = panicsensors.keyword('mic1')
        self.assertIn('Charging Port', item['part'])

    def test_thermalmonitord_is_contested_between_the_two_workbooks(self):
        item = panicsensors.contested('thermalmonitord')
        self.assertEqual(len(item['readings']), 2)
        self.assertEqual({reading['source'] for reading in item['readings']}, {'panic', 'rffe'})
        answer = panicsensors.analyse('no successful checkins from thermalmonitord', '')
        self.assertEqual(len(answer['contested']), 1)
        self.assertEqual(answer['named'], [])


class TestData(unittest.TestCase):
    def test_every_row_carries_its_series_and_a_known_label(self):
        for row in panicsensors.data()['rows']:
            self.assertTrue(row['series'], row)
            self.assertIn(row['confidence'], ('High', 'Medium', 'Reference', 'unclassified'), row)

    def test_the_18_and_duo_rows_are_present_and_labelled(self):
        rows = [row for row in panicsensors.data()['rows'] if row['series'] == 'iPhone 18 & Duo']
        self.assertTrue(rows)
        self.assertTrue(all(row['component'] for row in rows))
        self.assertTrue(all(row['confidence'] == 'unclassified' for row in rows))

    def test_an_unmapped_bit_still_carries_what_the_workbook_says(self):
        """The workbook lists the upper Duo bits without naming a component. The card must
        still show the guidance that row carries, or the tool is thinner than its source."""
        unmapped = panicsensors.data()['unmapped']
        self.assertTrue(unmapped)
        for row in unmapped:
            answer = panicsensors.lookup(row['decimal'])
            self.assertEqual(answer['state'], 'unmapped', row['code'])
            self.assertTrue(answer['unmapped']['action'], row['code'])
            self.assertEqual(answer['unmapped']['action'], row['action'], row['code'])

    def test_a_model_outside_the_map_gets_no_part(self):
        """A ProductType the workbook has never seen must not inherit another series' part.
        The answer names the code and says the model is unknown; it names no component."""
        answer = panicsensors.analyse('SMC PANIC - ASSERTION FAILED: SMC BSC failure sensor array : 0x0 0x600000',
                                      'iPhone19,1')
        self.assertTrue(answer['model_unknown'])
        self.assertEqual(answer['series'], '')
        card = answer['sensor'][0]
        self.assertEqual(card['state'], 'model-unknown')
        self.assertEqual(card['series'], [])
        self.assertFalse(card['contested'])
        known = panicsensors.analyse('SMC PANIC - ASSERTION FAILED: SMC BSC failure sensor array : 0x0 0x600000',
                                     'iPhone18,1')
        self.assertFalse(known['model_unknown'])
        self.assertTrue(known['sensor'][0]['series'])

    def test_the_module_cannot_reach_the_restore_path(self):
        from pathlib import Path
        source = Path(panicsensors.__file__).read_text(encoding='utf-8')
        for name in ('launch_restore', 'standard_plan', 'subprocess', 'revalidate'):
            self.assertNotIn(name, source)


if __name__ == '__main__':
    unittest.main(verbosity=2)
