"""The ranking names what it rested on, never a part to replace, and never a part it does not have."""
import unittest
import i18n
import likelycause as L


def facts(**kw):
    base = {'state': 'ok', 'battery': {}, 'storage': {}, 'charge': {}, 'activation': {}}
    base.update(kw)
    return base


def watchdog(codes=None):
    return {'state': 'ok', 'format': 'ios', 'crash_type': 'WDT timeout',
            'verdict': {'kind': 'watchdog', 'seconds': 180, 'evidence': 'no checkin'},
            'codes': codes or []}


class TestThePhoneRecord(unittest.TestCase):
    def test_a_watchdog_names_no_part_and_says_so(self):
        rows = L.rank(panic=watchdog())['rows']
        first = rows[0]
        self.assertEqual(first['kind'], 'record')
        self.assertIn('сторожевому таймеру', first['key'])
        self.assertNotIn('{component}', first['key'])
        self.assertTrue(any('Часть по такой записи не называется' in (r['caveat'] or '') for r in rows))

    def test_an_empty_code_list_is_not_a_clean_bill_of_health(self):
        rows = L.rank(panic=watchdog())['rows']
        self.assertTrue(any(r['key'] == 'В записи паники нет кода, который знает справочник.' for r in rows))

    def test_a_resolved_code_carries_the_source_word(self):
        panic = watchdog([{'status': 'resolved', 'text': '0x1234', 'component': 'PMIC',
                           'verbatim': True, 'meaning': 'm', 'action': 'a'}])
        row = [r for r in L.rank(panic=panic)['rows'] if r['fields'].get('code') == '0x1234'][0]
        self.assertEqual(row['fields']['component'], 'PMIC')
        self.assertEqual(row['strength'], 'confirmed')

    def test_a_conflict_shows_both_sides_and_does_not_pick_one(self):
        panic = watchdog([{'status': 'conflict', 'text': '0x22',
                           'sides': [{'value': 'A'}, {'value': 'B'}]}])
        row = [r for r in L.rank(panic=panic)['rows'] if r['fields'].get('code') == '0x22'][0]
        self.assertEqual(row['fields']['sides'], 'A · B')
        self.assertIn('не выбираем сторону', row['key'])

    def test_an_uncovered_model_names_contexts_and_attaches_none(self):
        panic = watchdog([{'status': 'unmapped_for_model', 'text': '0x33', 'contexts': ['iPhone 8']}])
        row = [r for r in L.rank(panic=panic)['rows'] if r['fields'].get('code') == '0x33'][0]
        self.assertEqual(row['fields']['contexts'], 'iPhone 8')
        self.assertIn('не покрывает', row['key'])

    def test_a_file_that_is_not_a_panic_says_so(self):
        rows = L.rank(panic={'state': 'ok', 'format': 'neither'})['rows']
        self.assertTrue(any('не паника' in r['key'] for r in rows))


class TestMeasurements(unittest.TestCase):
    def test_a_full_disk_is_a_measurement_that_can_explain_a_restart(self):
        rows = L.rank(facts=facts(storage={'band': 'critical', 'free_bytes': 150_000_000}))['rows']
        row = rows[0]
        self.assertEqual(row['kind'], 'measurement')
        self.assertEqual(row['strength'], 'confirmed')
        self.assertIn('200 MB', row['caveat'])

    def test_a_low_disk_is_possible_not_confirmed_and_not_a_candidate(self):
        out = L.rank(facts=facts(storage={'band': 'low', 'free_bytes': 900_000_000}))
        row = [r for r in out['rows'] if r['kind'] == 'measurement'][0]
        self.assertEqual(row['strength'], 'possible')
        self.assertFalse(row['explains'], 'between 200 MB and 1 GB is worth a row, not a verdict')
        self.assertFalse(out['has_lead'])

    def test_no_charge_is_a_measurement_and_a_small_current_is_context(self):
        none = [r for r in L.rank(facts=facts(charge={'band': 'none', 'ma': 40}))['rows']
                if r['kind'] != 'unknown'][0]
        self.assertEqual(none['kind'], 'measurement')
        low = [r for r in L.rank(facts=facts(charge={'band': 'low', 'ma': 300}))['rows']
               if r['kind'] != 'unknown'][0]
        self.assertEqual(low['kind'], 'context')

    def test_health_and_activation_are_context_only(self):
        rows = L.rank(facts=facts(battery={'health_percent': 82},
                                  activation={'state': 'Unactivated'}))['rows']
        self.assertEqual([r['kind'] for r in rows if r['kind'] != 'unknown'], ['context', 'context'])


class TestThinEvidence(unittest.TestCase):
    def test_nothing_in_hand_names_the_next_measurement_first(self):
        out = L.rank()
        self.assertEqual(out['supported'], 0)
        self.assertTrue(all(r['kind'] == 'unknown' for r in out['rows']))
        self.assertEqual(len(out['rows']), 3)

    def test_a_gap_is_named_even_when_something_is_in_hand(self):
        rows = L.rank(panic=watchdog())['rows']
        self.assertEqual(rows[-1]['kind'], 'unknown')
        self.assertTrue(any('Нужны факты' in r['key'] for r in rows))

    def test_the_rule_is_one_sentence(self):
        self.assertLess(len(L.RULE), 220)
        self.assertTrue(L.RULE.endswith('.'))


class TestEveryStringIsInTheCatalogue(unittest.TestCase):
    def test_all_keys_and_caveats_are_translated(self):
        catalog = i18n.catalog()
        out = L.rank(panic=watchdog([{'status': 'resolved', 'text': '0x1', 'component': 'C'},
                                     {'status': 'conflict', 'text': '0x2', 'sides': [{'value': 'A'}]},
                                     {'status': 'unmapped_for_model', 'text': '0x3', 'contexts': ['X']}]),
                     facts=facts(storage={'band': 'critical', 'free_bytes': 1},
                                 charge={'band': 'none', 'ma': 1}, battery={'health_percent': 80},
                                 activation={'state': 'Unactivated'}))
        keys = {out['rule']}
        for row in out['rows']:
            keys.add(row['key'])
            if row['caveat']:
                keys.add(row['caveat'])
        self.assertEqual(sorted(k for k in keys if k not in catalog.strings), [])
        self.assertEqual(sorted((k, code) for k in keys for code in catalog.codes[1:]
                                if not str(catalog.strings[k].get(code, '')).strip()), [])


if __name__ == '__main__':
    unittest.main()


class TestNoFactGoesUnmentioned(unittest.TestCase):
    """Every fact the facts layer carries has a row, so a field cannot vanish silently.

    The charge current went missing once because it sits inside the battery block and the row
    read it from the top level: the card showed nothing and said nothing.
    """

    def test_every_measured_fact_reaches_a_row(self):
        import devicefacts
        f = {'state': 'ok', **devicefacts.facts(
            identity={'ProductType': 'iPhone9,2', 'ActivationState': 'Unactivated'},
            battery_fields={'amperage': 60, 'design_capacity': 2691, 'full_charge_capacity': 1980},
            storage_free=140_000_000, storage_total=64_000_000_000)}
        keys = {r['key'] for r in L.rank(facts=f)['rows']}
        self.assertIn('Зарядки нет совсем: телефон не берёт ток.', keys)
        self.assertIn('Мало свободного места: {free} MB свободно.', keys)
        self.assertIn('Здоровье аккумулятора {p} %.', keys)
        self.assertIn('Телефон не активирован.', keys)

    def test_the_charge_row_is_read_from_where_the_facts_layer_puts_it(self):
        f = {'state': 'ok', 'battery': {'charge': {'ma': 300, 'band': 'low'}},
             'storage': {}, 'activation': {}}
        row = [r for r in L.rank(facts=f)['rows'] if r['key'] == 'Ток заряда {ma} mA.']
        self.assertEqual(len(row), 1)
        self.assertFalse(row[0]['explains'])


class TestTheOrderFollowsWhatCanExplainIt(unittest.TestCase):
    def test_a_watchdog_does_not_outrank_a_disk_that_can_explain_the_restart(self):
        out = L.rank(panic=watchdog(),
                     facts=facts(storage={'band': 'critical', 'free_bytes': 140_000_000}))
        self.assertTrue(out['has_lead'])
        self.assertIn('Мало свободного места', out['lead']['key'])
        self.assertEqual(out['rows'][0]['key'], out['lead']['key'])

    def test_exactly_one_row_is_the_one_the_heading_names(self):
        out = L.rank(panic=watchdog(),
                     facts=facts(storage={'band': 'critical', 'free_bytes': 140_000_000},
                                 charge={'band': 'none', 'ma': 40}))
        leads = [r for r in out['rows'] if r.get('is_lead')]
        self.assertEqual(len(leads), 1)
        self.assertIs(leads[0], out['lead'])
        self.assertTrue(any(r['explains'] and not r.get('is_lead') for r in out['rows']),
                        'a second real fault stays on the card, tagged as another possibility')

    def test_a_record_that_names_nothing_comes_after_a_measurement(self):
        out = L.rank(panic=watchdog())
        self.assertFalse(out['has_lead'], 'a watchdog names no part, so there is no candidate')

    def test_a_resolved_code_is_the_candidate(self):
        out = L.rank(panic=watchdog([{'status': 'resolved', 'text': '0x1234',
                                      'component': 'PMIC', 'verbatim': True}]))
        self.assertTrue(out['has_lead'])
        self.assertIn('PMIC', out['lead']['fields']['component'])
