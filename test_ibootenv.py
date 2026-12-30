"""The iBoot environment panel: what it asks for, what it shows, and what it refuses to invent.

The reader is exercised through the same control the page presses - `ibootenv.read` with the
console's own runner stubbed - so the tests cover the path the button takes, not a parser in
isolation. The answer below is the shape iBoot-204 prints for `printenv`, kept verbatim in its
quirks: a leading space on an unmarked line, a `P` on a persistent one, single-quoted values,
and the prompt and the echoed command arriving with the rest of the bytes.

Two rules run through every test here and are asserted directly, because they are the two a
panel like this gets wrong: no value is invented for a variable the phone did not report, and
no byte is decoded into a meaning this program has no source for.
"""
import json
import tempfile
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import core as c
import ibootenv

GETENV = """\
] getenv
 config_board = 'd53gAP'
 loadaddr = '0x80000000'
 boot-command = 'fsboot'
 boot-device = 'nand0'
 boot-partition = '0'
 boot-path = '/System/Library/Caches/com.apple.kernelcaches/kernelcache'
 display-color-space = 'RGB888'
 image-version = '0x2'
 framebuffer = '0xfe00000'
 secure-boot = '0x1'
P auto-boot = 'true'
P boot-args = '-v keepsyms=1 debug=0x2014e'
P bootdelay = '0'
 bootstage = '0x0'
"""

IDENTITY = {'CPID': '0x8030', 'BDID': '0x0C', 'ECID': '0x0016691126F0802E', 'CPRV': '0x11',
            'CPFM': '0x03', 'SCEP': '0x01', 'IBFL': '0x3C', 'SRTG': 'IBOOT-4479.0.0.100.4',
            'NONC': 'aabbccdd' * 8, 'SNON': '11223344', 'SRNM': 'F17ABCDEFGHI',
            'IMEI': '356789012345678', 'PRODUCT': 'iPhone13,2', 'MODEL': 'd53gAP',
            'NAME': 'iPhone 12'}

WHEN = datetime(2026, 12, 30, 9, 41, 12, tzinfo=timezone.utc)


def answer(reply, rc=0, err='STATUS: sent:plain received:yes window:1500'):
    """A runner that gives one answer, and records what it was asked."""
    asked = []

    def runner(tool, args, timeout):
        asked.append(list(args))
        return rc, reply, err

    runner.asked = asked
    return runner


def reading(reply=GETENV, identity=IDENTITY, mode='recovery'):
    return ibootenv.read('/engine', mode=mode, runner=answer(reply), identity=identity)


class WhatIsParsed(unittest.TestCase):
    def test_every_pair_is_read_with_its_value_unquoted(self):
        parsed = ibootenv.parse(GETENV, 'getenv')
        names = [item['name'] for item in parsed['variables']]
        self.assertEqual(names[:3], ['config_board', 'loadaddr', 'boot-command'])
        self.assertIn('boot-args', names)
        values = {item['name']: item['value'] for item in parsed['variables']}
        self.assertEqual(values['boot-args'], '-v keepsyms=1 debug=0x2014e')
        self.assertEqual(values['auto-boot'], 'true')
        self.assertEqual(parsed['unread'], 0)

    def test_the_prompt_and_the_echoed_command_are_not_variables(self):
        names = [item['name'] for item in ibootenv.parse(GETENV, 'getenv')['variables']]
        self.assertNotIn(']', names)
        self.assertNotIn('getenv', names)

    def test_a_persistent_variable_keeps_that_fact(self):
        rows = {item['name']: item for item in ibootenv.parse(GETENV, 'getenv')['variables']}
        self.assertTrue(rows['auto-boot']['persistent'])
        self.assertFalse(rows['config_board']['persistent'])

    def test_the_line_and_the_raw_text_travel_with_every_variable(self):
        """The raw table shows what the bootloader printed, and a copy or a diff names a line."""
        rows = {item['name']: item for item in ibootenv.parse(GETENV, 'getenv')['variables']}
        self.assertEqual(rows['auto-boot']['raw'], "P auto-boot = 'true'")
        self.assertEqual(rows['boot-args']['raw'], "P boot-args = '-v keepsyms=1 debug=0x2014e'")
        self.assertEqual(rows['auto-boot']['line'], 12)
        self.assertEqual(rows['config_board']['line'], 2)

    def test_a_line_that_is_not_a_pair_is_counted_not_hidden(self):
        parsed = ibootenv.parse("] getenv\n?SYNTAX ERROR\n auto-boot = 'true'\n", 'getenv')
        self.assertEqual(len(parsed['variables']), 1)
        self.assertEqual(parsed['unread'], 1)

    def test_a_repeated_name_keeps_the_first_reading(self):
        parsed = ibootenv.parse(" auto-boot = 'true'\n auto-boot = 'false'\n", 'getenv')
        self.assertEqual([item['value'] for item in parsed['variables']], ['true'])


class WhatTheReadAsksFor(unittest.TestCase):
    def test_the_whole_set_is_asked_for_by_command_not_by_list_of_names(self):
        runner = answer(GETENV)
        got = ibootenv.read('/engine', mode='recovery', runner=runner)
        self.assertEqual(got['state'], 'ok')
        self.assertEqual(got['method'], 'whole')
        self.assertEqual(got['command'], 'getenv')
        self.assertEqual(len(runner.asked), 1)
        self.assertEqual(runner.asked[0][1], 'getenv')

    def test_a_failed_whole_set_falls_back_only_to_names_the_phone_printed(self):
        printed = "] getenv\n auto-boot\n boot-args\n boot-command\n"
        asked = []

        def runner(tool, args, timeout):
            asked.append(args[1])
            if args[1] in ('getenv', 'printenv'):
                return 0, printed, 'STATUS: received:yes'
            return 0, 'true\n', 'STATUS: received:yes'

        got = ibootenv.read('/engine', mode='recovery', runner=runner)
        self.assertEqual(got['state'], 'ok')
        self.assertEqual(got['method'], 'names')
        self.assertEqual(got['names_source'], '')
        self.assertEqual(sorted(asked[2:]), ['getenv auto-boot', 'getenv boot-args',
                                             'getenv boot-command'])
        self.assertEqual({item['name'] for item in got['variables']},
                         {'auto-boot', 'boot-args', 'boot-command'})

    def test_a_name_the_phone_never_printed_is_never_asked_for(self):
        # The answer lists two names. boot-args is the one this program knows about and the
        # phone did not name, so it must never be asked for: that would be the guessed list
        # this read exists to avoid.
        printed = "] getenv\n auto-boot\n boot-command\n"
        asked = []

        def runner(tool, args, timeout):
            asked.append(args[1])
            if args[1] in ('getenv', 'printenv'):
                return 0, printed, 'STATUS: received:yes'
            return 0, 'fsboot\n', 'STATUS: received:yes'

        got = ibootenv.read('/engine', mode='recovery', runner=runner)
        self.assertNotIn('getenv boot-args', asked)
        self.assertIn('getenv auto-boot', asked)
        self.assertEqual([item['name'] for item in got['variables']],
                         ['auto-boot', 'boot-command'])

    def test_a_refused_whole_set_asks_the_published_whitelist_and_says_so(self):
        """A12+ commercial recovery: the whole set is refused, so the sourced names are asked."""
        asked = []

        def runner(tool, args, timeout):
            asked.append(args[1])
            if args[1] in ('getenv', 'printenv'):
                return 0, 'getenv: not allowed\n', 'STATUS: received:yes'
            if args[1] == 'getenv auto-boot':
                return 0, 'true\n', 'STATUS: received:yes'
            return 0, 'false\n', 'STATUS: received:yes'

        got = ibootenv.read('/engine', mode='recovery', runner=runner)
        self.assertEqual(got['state'], 'ok')
        self.assertEqual(got['method'], 'names')
        self.assertEqual(got['names_source'], ibootenv.WHITELIST_SOURCE)
        self.assertIn('getenv auto-boot', asked)
        # Every name asked for comes from the published table, and only those.
        self.assertTrue({name.split(' ', 1)[1] for name in asked[2:]} <= set(ibootenv.WHITELIST))
        self.assertEqual([item['name'] for item in got['variables']], ['auto-boot'])

    def test_a_refusal_with_no_answer_at_all_is_its_own_state(self):
        runner = answer('getenv: not allowed\n')
        got = ibootenv.read('/engine', mode='recovery', runner=runner, identity=IDENTITY)
        self.assertEqual(got['state'], 'restricted')
        self.assertEqual(got['said'], 'getenv: not allowed')
        panel = ibootenv.panel(got)
        self.assertEqual(panel['sentence']['key'],
                         'Телефон отказал в чтении среды: на релизной сборке iBoot среда ограничена списком, '
                         'и в коммерческом Recovery остаётся только опрос опознания.')
        # The identity the tool already answered is still on the panel.
        self.assertEqual([row['key'] for row in panel['identity']][:2], ['CPID', 'BDID'])

    def test_a_refusal_that_names_the_command_is_not_a_value(self):
        def runner(tool, args, timeout):
            if args[1] in ('getenv', 'printenv'):
                return 0, '] getenv\n auto-boot\n boot-args\n', 'STATUS: received:yes'
            return 0, 'getenv: not allowed\n', 'STATUS: received:yes'

        got = ibootenv.read('/engine', mode='recovery', runner=runner, identity=IDENTITY)
        self.assertEqual(got['state'], 'empty')
        self.assertEqual(got['variables'], [])

    def test_a_multi_word_value_is_kept_because_boot_args_is_one(self):
        def runner(tool, args, timeout):
            if args[1] in ('getenv', 'printenv'):
                return 0, '] getenv\n boot-args\n', 'STATUS: received:yes'
            return 0, '-v keepsyms=1 debug=0x2014e\n', 'STATUS: received:yes'

        got = ibootenv.read('/engine', mode='recovery', runner=runner, identity=IDENTITY)
        self.assertEqual([item['value'] for item in got['variables']],
                         ['-v keepsyms=1 debug=0x2014e'])

    def test_a_phone_that_says_nothing_is_not_an_empty_environment(self):
        runner = answer('', err='STATUS: sent:plain received:no window:1500')
        got = ibootenv.read('/engine', mode='recovery', runner=runner)
        self.assertEqual(got['state'], 'failed')
        self.assertEqual(got['reason'], 'no_reply')
        said = ibootenv.sentence(got)
        self.assertEqual(said['key'], 'Телефон ничего не прислал за {ms} мс.')
        self.assertEqual(said['fields']['ms'], ibootenv.DRAIN_MS)

    def test_a_send_that_failed_names_its_reason(self):
        got = ibootenv.read('/engine', mode='recovery', runner=answer('', rc=3))
        self.assertEqual(got['state'], 'failed')
        self.assertEqual(got['reason'], 'send_failed')
        self.assertEqual(ibootenv.sentence(got)['key'],
                         'Среда не прочитана: команда не ушла в телефон.')


class TheCommandsThatRan(unittest.TestCase):
    def test_every_command_that_ran_is_carried_as_the_engine_built_it(self):
        got = ibootenv.read('/engine', mode='recovery', runner=answer(GETENV), identity=IDENTITY,
                            identity_argv=['C:\\engine\\deps\\bin\\irecovery.exe', '-q'])
        self.assertEqual(len(got['commands']), 2)
        self.assertEqual(got['commands'][0][-1], '-q')
        self.assertEqual(got['commands'][1][1:], ['-c', 'getenv', '-t', str(ibootenv.DRAIN_MS)])

    def test_a_read_that_never_ran_carries_no_command(self):
        got = ibootenv.read('/engine', mode='booted', runner=answer(GETENV))
        self.assertEqual(got['commands'], [])

    def test_the_fallback_lists_the_names_it_asked_for_in_order(self):
        def runner(tool, args, timeout):
            if args[1] in ('getenv', 'printenv'):
                return 0, '] getenv\n auto-boot\n boot-command\n', 'STATUS: received:yes'
            return 0, 'fsboot\n', 'STATUS: received:yes'

        got = ibootenv.read('/engine', mode='recovery', runner=runner)
        asked = [argv[2] for argv in got['commands'] if argv[1] == '-c']
        self.assertEqual(asked[:2], ['getenv', 'printenv'])
        self.assertIn('getenv auto-boot', asked)


class TheNonceChange(unittest.TestCase):
    def doc(self, value, when='2026-12-30T07:30:04+02:00'):
        return {'generated': {'local': when}, 'device': {'nonces': {'ap': {'value': value}}}}

    def test_a_difference_is_a_fact_with_the_time_of_the_earlier_read(self):
        change = ibootenv.nonce_change(self.doc('aa' * 32), self.doc('bb' * 32), 'x.json')
        self.assertEqual(change['state'], 'differs')
        self.assertEqual(change['previous_at'], '2026-12-30T07:30:04+02:00')
        self.assertEqual(change['file'], 'x.json')

    def test_the_same_value_is_not_reported_as_a_change(self):
        change = ibootenv.nonce_change(self.doc('aa' * 32), self.doc('AA' * 32))
        self.assertEqual(change['state'], 'same')

    def test_a_first_read_has_nothing_to_compare_with(self):
        self.assertEqual(ibootenv.nonce_change({}, self.doc('aa' * 32))['state'], 'none')

    def test_the_line_never_carries_a_verdict(self):
        change = ibootenv.nonce_change(self.doc('aa' * 32), self.doc('bb' * 32))
        text = json.dumps(change).lower()
        for word in ('random', 'rng', 'fail', 'healthy', 'nvram', 'good', 'bad'):
            self.assertNotIn(word, text)


class WhatThePanelShows(unittest.TestCase):
    def test_the_summary_pins_the_key_variables_before_the_full_table(self):
        panel = ibootenv.panel(reading())
        pinned = [row['name'] for row in panel['summary']['pinned']]
        self.assertEqual(pinned, ['auto-boot', 'boot-args', 'bootstage'])
        labels = [row['label'] for row in panel['summary']['pinned']]
        self.assertEqual(labels, ['Автозагрузка', 'Аргументы загрузки', 'Последний этап загрузки'])

    def test_the_full_table_carries_every_variable_as_printed(self):
        panel = ibootenv.panel(reading())
        parsed = ibootenv.parse(GETENV, 'getenv')['variables']
        self.assertEqual([row['name'] for row in panel['rows']], [item['name'] for item in parsed])
        self.assertEqual(panel['rows'][0]['raw'], parsed[0]['raw'])
        self.assertEqual(panel['count'], len(parsed))

    def test_auto_boot_false_is_a_warning_and_never_a_fault(self):
        panel = ibootenv.panel(reading(GETENV.replace("auto-boot = 'true'", "auto-boot = 'false'")))
        row = panel['summary']['pinned'][0]
        self.assertEqual(row['flag'], 'warning')
        self.assertEqual(panel['summary']['counts'], {'note': 2, 'warning': 1})
        flags = {item['flag'] for item in panel['summary']['pinned']}
        self.assertTrue(flags <= set(ibootenv.FLAGS))

    def test_a_value_that_carries_err_or_panic_is_pinned_by_its_own_text(self):
        panel = ibootenv.panel(reading(GETENV + " usb-error = '0x0'\n"))
        pinned = {row['name']: row for row in panel['summary']['pinned']}
        self.assertEqual(pinned['usb-error']['rule'], 'text-flag')
        self.assertEqual(pinned['usb-error']['flag'], 'warning')

    def test_a_radio_name_the_phone_reports_is_pinned_by_what_the_name_says(self):
        # The name here is a stand-in: the rule matches the words in the name, and the code
        # carries no list of radio variable names to match it against.
        panel = ibootenv.panel(reading(GETENV + " radio-error = '0x56'\n"))
        pinned = {row['name']: row for row in panel['summary']['pinned']}
        self.assertEqual(pinned['radio-error']['rule'], 'radio')
        self.assertEqual(pinned['radio-error']['flag'], 'warning')

    def test_a_breadcrumb_is_pinned_without_being_called_an_error(self):
        panel = ibootenv.panel(reading(GETENV + " boot-breadcrumbs = '0x1f'\n"))
        pinned = {row['name']: row for row in panel['summary']['pinned']}
        self.assertEqual(pinned['boot-breadcrumbs']['rule'], 'breadcrumb')
        self.assertEqual(pinned['boot-breadcrumbs']['flag'], 'note')

    def test_a_variable_the_phone_did_not_report_has_no_row_at_all(self):
        panel = ibootenv.panel(reading())
        names = [row['name'] for row in panel['rows']]
        self.assertNotIn('radio-error', names)
        self.assertNotIn('breadcrumbs', names)
        # Absent, not blank: every row that is drawn carries a value the phone printed.
        self.assertTrue(all(row['value'] for row in panel['rows']))

    def test_no_identity_row_is_drawn_for_a_key_the_tool_did_not_print(self):
        panel = ibootenv.panel(reading(identity={'CPID': '0x8030', 'SDOM': 'N/A',
                                                 'SRTG': 'N/A', 'SRNM': 'F17ABCDEFGHI'}))
        self.assertEqual([row['key'] for row in panel['identity']], ['CPID', 'SRNM'])

    def test_the_identity_the_bootloader_printed_is_shown_whole(self):
        panel = ibootenv.panel(reading())
        keys = [row['key'] for row in panel['identity']]
        for key in ('CPID', 'BDID', 'ECID', 'CPRV', 'CPFM', 'SCEP', 'IBFL', 'SRTG',
                    'NONC', 'SNON', 'SRNM'):
            self.assertIn(key, keys)
        self.assertEqual(keys[-1], 'SRNM')
        self.assertNotIn('IMEI', keys)

    def test_a_nonce_is_checked_for_zeros_and_for_being_whole(self):
        panel = ibootenv.panel(reading(identity={**IDENTITY, 'NONC': '00' * 32,
                                                 'SNON': '11223'}))
        checks = {row['id']: row for row in panel['checks']}
        self.assertEqual(checks['ap-nonce']['state'], 'zero')
        self.assertTrue(checks['ap-nonce']['detail']['all_zero'])
        self.assertEqual(checks['sep-nonce']['state'], 'malformed')

    def test_a_nonce_the_tool_did_not_print_is_missing_not_blank(self):
        panel = ibootenv.panel(reading(identity={'CPID': '0x8030', 'NONC': 'N/A'}))
        checks = {row['id']: row for row in panel['checks']}
        self.assertEqual(checks['ap-nonce']['state'], 'missing')
        self.assertEqual(checks['sep-nonce']['state'], 'missing')

    def test_a_count_and_the_method_travel_with_the_rows(self):
        panel = ibootenv.panel(reading())
        self.assertEqual(panel['sentence']['key'], 'Прочитано с телефона: переменных {n}.')
        self.assertEqual(panel['sentence']['fields']['n'], panel['count'])
        self.assertEqual(panel['method_key'],
                         'Телефон назвал переменные сам: список имён программа не задаёт.')

    def test_the_fallback_says_that_values_were_asked_for_one_by_one(self):
        printed = "] getenv\n auto-boot\n"

        def runner(tool, args, timeout):
            if args[1] in ('getenv', 'printenv'):
                return 0, printed, 'STATUS: received:yes'
            return 0, 'true\n', 'STATUS: received:yes'

        panel = ibootenv.panel(ibootenv.read('/engine', mode='recovery', runner=runner))
        self.assertEqual(panel['method_key'],
                         'Среду целиком телефон не прислал: значения запрошены по именам, которые он назвал ({n}).')
        self.assertEqual(panel['method_fields']['n'], 1)

    def test_the_whitelist_method_names_the_source_of_the_list(self):
        def runner(tool, args, timeout):
            if args[1] in ('getenv', 'printenv'):
                return 0, 'getenv: not allowed\n', 'STATUS: received:yes'
            return (0, 'true\n', 'STATUS: received:yes') if args[1] == 'getenv auto-boot' else (0, 'false\n', 'STATUS: received:yes')

        panel = ibootenv.panel(ibootenv.read('/engine', mode='recovery', runner=runner))
        self.assertEqual(panel['method_key'],
                         'Среду целиком телефон не отдал: значения запрошены по именам из опубликованного списка ({source}).')
        self.assertEqual(panel['method_fields']['source'], ibootenv.WHITELIST_SOURCE)


class WhatTheWrongModeSays(unittest.TestCase):
    def test_normal_mode_is_one_sentence_and_no_rows(self):
        got = ibootenv.read('/engine', mode='booted', runner=answer(GETENV))
        self.assertEqual(got['state'], 'blocked')
        self.assertEqual(got['reason'], 'normal_mode')
        panel = ibootenv.panel(got)
        self.assertEqual(panel['sentence']['key'],
                         'Телефон в обычном режиме: среду iBoot читают в Recovery.')
        self.assertEqual(panel['rows'], [])
        self.assertEqual(panel['count'], 0)

    def test_a_phone_in_dfu_is_told_what_dfu_cannot_do(self):
        got = ibootenv.read('/engine', mode='dfu', runner=answer(GETENV))
        self.assertEqual(got['reason'], 'dfu_mode')
        self.assertEqual(ibootenv.sentence(got)['key'],
                         'В DFU телефон отвечает на запросы DFU, а не на команды iBoot. Нужен Recovery.')

    def test_nothing_is_sent_to_a_phone_in_the_wrong_mode(self):
        runner = answer(GETENV)
        ibootenv.read('/engine', mode='booted', runner=runner)
        self.assertEqual(runner.asked, [])

    def test_an_absent_phone_and_an_unprepared_engine_have_their_own_sentences(self):
        self.assertEqual(ibootenv.sentence({'state': 'blocked', 'reason': 'not_connected'})['key'],
                         'Телефон не подключён: среду iBoot читают в Recovery.')
        self.assertEqual(ibootenv.sentence({'state': 'blocked', 'reason': 'no_engine'})['key'],
                         'Движок не подготовлен: инструмента консоли нет.')


class TheReportDocument(unittest.TestCase):
    def doc(self, got=None):
        return ibootenv.document(got or reading(), WHEN)

    def test_the_document_carries_the_schema_identity_environment_and_a_timestamp(self):
        doc = self.doc()
        self.assertEqual(doc['schema'], 'iboot-report/1')
        self.assertEqual(doc['generated']['utc'], '2026-12-30T09:41:12Z')
        self.assertEqual(doc['device']['product'], 'iPhone13,2')
        self.assertEqual([row['key'] for row in doc['device']['identity']][:2], ['CPID', 'BDID'])
        self.assertEqual(doc['environment']['state'], 'ok')
        self.assertEqual(doc['environment']['count'], len(doc['environment']['variables']))
        self.assertEqual(doc['source']['identity'], 'irecovery -q')

    def test_a_pinned_row_is_a_flag_and_never_a_fault(self):
        doc = self.doc(reading(GETENV.replace("auto-boot = 'true'", "auto-boot = 'false'")))
        for row in doc['summary']['pinned']:
            self.assertIn(row['flag'], ('note', 'warning'))
        self.assertNotIn('fault', json.dumps(doc['summary']).lower())

    def test_ibfl_and_cpfm_travel_as_hex_and_get_no_meaning(self):
        """The one thing he is explicit about: a guess costs him bench time."""
        doc = self.doc()
        text = json.dumps(doc, ensure_ascii=False)
        for name in ('IBFL', 'CPFM'):
            self.assertIn('"%s"' % name, text)
        labelled = {row['name'] for row in doc['labels']['sourced']}
        self.assertNotIn('IBFL', labelled)
        self.assertNotIn('CPFM', labelled)
        # No bit of either byte is named anywhere in the document.
        for word in ('fuse', 'production', 'security', 'jtag', 'development'):
            self.assertNotIn(word, text.lower())

    def test_a_label_is_printed_only_where_a_source_states_the_meaning(self):
        doc = self.doc(reading(GETENV + " made-up-name = '1'\n"))
        labelled = {row['name']: row for row in doc['labels']['sourced']}
        self.assertNotIn('made-up-name', labelled)
        for row in doc['labels']['sourced']:
            self.assertTrue(row['source'])

    def test_the_refusal_keeps_the_phones_own_line(self):
        doc = self.doc(ibootenv.read('/engine', mode='recovery', runner=answer('getenv: not allowed\n')))
        self.assertEqual(doc['environment']['state'], 'restricted')
        self.assertEqual(doc['environment']['said'], 'getenv: not allowed')


class Snapshots(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)

    def test_a_snapshot_is_written_under_the_phones_ecid(self):
        doc = ibootenv.document(reading(), WHEN)
        path = Path(ibootenv.save_snapshot(self.folder, doc, WHEN))
        self.assertEqual(path.parent.name, '0016691126F0802E')
        self.assertEqual(json.loads(path.read_text(encoding='utf-8'))['schema'], 'iboot-report/1')

    def test_only_the_newest_fifty_are_kept(self):
        doc = ibootenv.document(reading(), WHEN)
        for minute in range(55):
            ibootenv.save_snapshot(self.folder, doc, WHEN.replace(minute=minute))
        kept = sorted((self.folder / 'iboot' / '0016691126F0802E').glob('*.json'))
        self.assertEqual(len(kept), ibootenv.SNAPSHOT_KEEP)

    def test_the_previous_snapshot_is_the_one_before_this_read(self):
        first = ibootenv.document(reading(), WHEN)
        ibootenv.save_snapshot(self.folder, first, WHEN)
        second = ibootenv.document(reading(), WHEN.replace(minute=50))
        name, earlier = ibootenv.previous_snapshot(self.folder, second, '20261230-095012.json')
        self.assertEqual(name, '20261230-094112.json')
        self.assertEqual(earlier['environment']['count'], first['environment']['count'])

    def test_the_diff_names_the_file_it_compared_and_only_the_values_that_moved(self):
        first = ibootenv.document(reading(), WHEN)
        second = ibootenv.document(reading(GETENV.replace("boot-args = '-v keepsyms=1 debug=0x2014e'",
                                                         "boot-args = '-v'")), WHEN)
        change = ibootenv.diff(second, first, '20261230-094112.json')
        self.assertEqual(change['against']['file'], '20261230-094112.json')
        self.assertEqual([row['name'] for row in change['changed']], ['boot-args'])
        self.assertEqual(change['changed'][0]['before'], '-v keepsyms=1 debug=0x2014e')
        self.assertEqual(change['changed'][0]['after'], '-v')
        self.assertEqual(change['added'], [])
        self.assertEqual(change['removed'], [])

    def test_the_panel_marks_the_row_that_changed_and_keeps_the_earlier_value(self):
        first = ibootenv.document(reading(), WHEN)
        second_reading = reading(GETENV.replace("boot-args = '-v keepsyms=1 debug=0x2014e'",
                                                "boot-args = '-v'"))
        change = ibootenv.diff(ibootenv.document(second_reading, WHEN), first, 'x.json')
        panel = ibootenv.panel(second_reading, change)
        row = {row['name']: row for row in panel['rows']}['boot-args']
        self.assertEqual(row['change'], 'changed')
        self.assertEqual(row['before'], '-v keepsyms=1 debug=0x2014e')
        self.assertEqual({row['change'] for row in panel['rows'] if row['name'] != 'boot-args'}, {''})


class TextReport(unittest.TestCase):
    def doc(self):
        return ibootenv.document(reading(GETENV + " boot-breadcrumbs = '0x1f'\n"), WHEN)

    def test_the_arabic_report_is_right_to_left_and_keeps_latin_runs_isolated(self):
        text = ibootenv.text_report(self.doc(), language='ar')
        self.assertTrue(text.startswith('\ufeff'))
        self.assertIn('\u2066', text)
        self.assertIn("P auto-boot = 'true'", text)

    def test_the_report_follows_the_language_it_is_given(self):
        self.assertIn('Device identity', ibootenv.text_report(self.doc(), language='en'))
        self.assertIn('هوية الجهاز', ibootenv.text_report(self.doc(), language='ar'))
        self.assertFalse(ibootenv.text_report(self.doc(), language='en').startswith('\ufeff'))

    def test_the_report_carries_identity_summary_and_every_variable(self):
        text = ibootenv.text_report(self.doc(), language='en')
        self.assertIn('CPID', text)
        self.assertIn('auto-boot', text)
        self.assertIn('boot-breadcrumbs', text)
        self.assertIn('AP NONC', text)


class TheControlInTheApp(unittest.TestCase):
    """The button's own method: what it stores, what it writes to the log, what it saves."""

    def studio(self):
        import app as A
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        with patch.object(c, 'DATA', Path(tmp.name)):
            studio = A.Studio()
        studio._data = Path(tmp.name)
        return studio

    def test_the_read_is_kept_where_the_page_and_the_report_both_look(self):
        import app as A
        studio = self.studio()
        payload = reading()
        with patch.object(A.c, 'attached_state', lambda root, timeout=20: ('recovery', '')), \
                patch.object(A.x, 'recovery_details', lambda root: {'state': 'ok', 'fields': IDENTITY}), \
                patch.object(A.ibootenv, 'read', lambda root, mode=None, runner=None, identity=None, **_: payload), \
                patch.object(A.c, 'DATA', studio._data):
            got = studio.iboot_env()
        self.assertTrue(got['ok'])
        panel = studio.state()['iboot_env']
        self.assertEqual(panel['state'], 'ok')
        self.assertEqual([row['name'] for row in panel['rows']][:2], ['config_board', 'loadaddr'])
        self.assertEqual([row['key'] for row in panel['identity']][:2], ['CPID', 'BDID'])
        self.assertEqual(panel['summary']['counts']['warning'], 0)

    def test_a_successful_read_is_saved_as_a_snapshot_and_the_next_read_diffs_against_it(self):
        import app as A
        studio = self.studio()
        first = reading()
        second = reading(GETENV.replace("auto-boot = 'true'", "auto-boot = 'false'"))
        for payload in (first, second):
            with patch.object(A.c, 'attached_state', lambda root, timeout=20: ('recovery', '')), \
                    patch.object(A.x, 'recovery_details', lambda root: {'state': 'ok', 'fields': IDENTITY}), \
                    patch.object(A.ibootenv, 'read', lambda root, mode=None, runner=None, identity=None, payload=payload, **_: payload), \
                    patch.object(A.c, 'DATA', studio._data):
                studio.iboot_env()
                # Two reads a second apart: the snapshot name carries the second, and the
                # second read must find the first one to compare against.
                time.sleep(1.05)
        snapshots = list((studio._data / 'iboot' / '0016691126F0802E').glob('*.json'))
        self.assertEqual(len(snapshots), 2)
        panel = studio.state()['iboot_env']
        row = {row['name']: row for row in panel['rows']}['auto-boot']
        self.assertEqual(row['change'], 'changed')
        self.assertEqual(row['before'], 'true')

    def test_a_read_that_did_not_happen_says_why_in_the_log(self):
        import app as A
        studio = self.studio()
        blocked = {'state': 'blocked', 'reason': 'normal_mode', 'mode': 'booted', 'command': '',
                   'method': 'none', 'variables': [], 'identity': [], 'asked': 0,
                   'drain_ms': 1500, 'unread': 0, 'said': '', 'names_source': '', 'fields': {}}
        with patch.object(A.c, 'attached_state', lambda root, timeout=20: ('booted', '')), \
                patch.object(A.ibootenv, 'read', lambda root, mode=None, runner=None, identity=None, **_: blocked), \
                patch.object(A.c, 'DATA', studio._data):
            studio.iboot_env()
        # The line is stored as its catalogue key, so a language switch re-reads it; the
        # sentence it shows now depends on the language this machine starts in.
        lines = studio.state()['lines']
        self.assertTrue(any(line.get('key') == 'Телефон в обычном режиме: среду iBoot читают в Recovery.'
                            for line in lines), lines)


if __name__ == '__main__':
    unittest.main()
