import unittest

import flashfix

SPACE_LOG = (
    'Software payload version: 24B156\n'
    'requested restore behavior: Update\n'
    'Size of Cryptex1,SystemOS is 5892 MB\n'
    'SpaceNeededForRestore: 6251 MB ContainerFreeSpace: 6942 MB\n'
    'Transfer: Failed preallocation of 6178209792 bytes for /mnt9/cryptex1/current/os.dmg: error\n'
    'Transfer: Failed preallocation due to space.\n'
)


class TheCaseThePatchExistsFor(unittest.TestCase):
    def test_a_preallocation_space_failure_opens_the_write_path(self):
        result = flashfix.diagnose(SPACE_LOG)
        self.assertTrue(result['write_allowed'])
        self.assertEqual(result['case'], 'preallocation')
        self.assertTrue(any('Failed preallocation due to space' in line for line in result['evidence']))

    def test_the_numbers_are_read_from_the_log_not_invented(self):
        result = flashfix.diagnose(SPACE_LOG)
        self.assertEqual((result['needed_mb'], result['free_mb']), (6251, 6942))


class EverythingThatMustNotWrite(unittest.TestCase):
    def test_the_error_number_alone_is_not_a_diagnosis(self):
        result = flashfix.diagnose('CHECKPOINT FAILURE: install_splat (error 1110)')
        self.assertFalse(result['write_allowed'])
        self.assertEqual(result['reason'], 'code_only_no_preallocation')

    def test_a_failure_before_preallocation_does_not_run_the_patch(self):
        result = flashfix.diagnose('Sending iBSS\nERROR: unable to connect to device: error 1110\n')
        self.assertFalse(result['write_allowed'])

    def test_another_target_means_the_patch_was_not_written_for_it(self):
        log = ('Transfer: Failed preallocation of 100 bytes for /mnt9/other.img: error\n'
               'Transfer: Failed preallocation due to space.\n')
        result = flashfix.diagnose(log)
        self.assertFalse(result['write_allowed'])
        self.assertEqual(result['reason'], 'different_target')

    def test_numbers_that_show_room_are_reported_as_a_disagreement_not_picked_between(self):
        # The fixture is the real shape: the tool estimated enough space, then failed to
        # preallocate. The failure line decides the case; the contradiction is carried beside it.
        result = flashfix.diagnose(SPACE_LOG)
        self.assertTrue(result['write_allowed'])
        self.assertTrue(result['numbers_contradict'])
        self.assertEqual((result['needed_mb'], result['free_mb']), (6251, 6942))

    def test_an_empty_log_writes_nothing(self):
        self.assertFalse(flashfix.diagnose('')['write_allowed'])


class TheCodeReading(unittest.TestCase):
    def test_both_recorded_causes_come_back_rather_than_one(self):
        r = flashfix.code_reading('1110')
        self.assertTrue(r['found'])
        self.assertEqual(len(r['readings']), 2)
        classes = {x['class'] for x in r['readings']}
        self.assertEqual(classes, {'software', 'hardware'})

    def test_the_trap_is_carried_so_the_interface_can_push_back_on_it(self):
        r = flashfix.code_reading('1110')
        traps = [x['do_not'] for x in r['readings'] if x['do_not']]
        self.assertTrue(any('NAND' in t for t in traps))
        self.assertIn('NAND', r['do_not_assume'])

    def test_an_unknown_code_is_reported_as_not_recorded(self):
        self.assertFalse(flashfix.code_reading('9999')['found'])
