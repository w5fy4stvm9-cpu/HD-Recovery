"""The ranking says what the evidence supports, and refuses to say more."""
import unittest
import panicrank as r


def reader(**extra):
    base = {'state': 'ok', 'blob': '', 'reason': '', 'product': 'iPhone13,2',
            'fields': {'os_version': '27.2'}, 'verdict': {}, 'code': ''}
    base.update(extra)
    return base


class Ranking(unittest.TestCase):
    def test_no_report_ranks_nothing(self):
        view = r.rank({'state': 'failed'}, {})
        self.assertEqual(view['state'], 'no-report')
        self.assertEqual(view['rows'], [])

    def test_storage_is_ranked_when_the_report_and_the_phone_agree(self):
        view = r.rank(reader(reason='panic: ENOSPC: no space left'), {
            'product': 'iPhone13,2', 'os_version': '27.2',
            'disk_text': 'TotalDataAvailable: 300000000\nTotalDataCapacity: 128000000000', 'gauge': {}})
        self.assertEqual(view['rows'][0]['id'], 'storage')
        self.assertTrue(any('ENOSPC' in line for line in view['rows'][0]['evidence']))

    def test_a_full_phone_without_the_report_saying_so_ranks_lower(self):
        view = r.rank(reader(reason='panic: something else entirely'), {
            'product': 'iPhone13,2', 'os_version': '27.2',
            'disk_text': 'TotalDataAvailable: 300000000\nTotalDataCapacity: 128000000000', 'gauge': {}})
        ids = [row['id'] for row in view['rows']]
        self.assertIn('storage', ids)
        self.assertLess(view['rows'][0]['weight'], 5)

    def test_another_phones_readings_are_not_used_as_evidence(self):
        view = r.rank(reader(reason='panic: ENOSPC'), {
            'product': 'iPhone15,3', 'os_version': '27.2',
            'disk_text': 'TotalDataAvailable: 300000000\nTotalDataCapacity: 128000000000', 'gauge': {}})
        checks = {check['id']: check['state'] for check in view['checks']}
        self.assertEqual(checks.get('other-phone'), 'warn')
        # The report's own words still count, but the other phone's numbers are not evidence:
        # the row exists only if the report mentions storage, and it carries no free-space figure.
        storage = [row for row in view['rows'] if row['id'] == 'storage']
        self.assertEqual(len(storage), 1)
        for line in storage[0]['evidence']:
            self.assertNotIn('GB', line)

    def test_no_row_names_a_part_or_a_verdict(self):
        view = r.rank(reader(reason='panic: ENOSPC'), {'product': 'iPhone13,2', 'os_version': '27.2',
                                                       'disk_text': '', 'gauge': {}})
        for row in view['rows']:
            for line in row['evidence'] + [row['title'], row['action'] or '']:
                for word in ('неисправ', 'замените', 'сломан'):
                    self.assertNotIn(word, line.lower())

    def test_nothing_matched_says_so(self):
        view = r.rank(reader(reason='panic: quiet'), {'product': 'iPhone13,2', 'os_version': '27.2'})
        self.assertEqual(view['state'], 'nothing')
        self.assertTrue(view['note'])


if __name__ == '__main__':
    unittest.main()
