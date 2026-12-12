"""The expanded backup reader: one type at a time, and what it says when a file is absent."""
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

import backupdata
import backupdata_types as types
import core as c
from test_backupdata import build_backup


def add_rows(root, domain, relative_path, files):
    """Put extra databases into a backup the test builder already made."""
    root = Path(root)
    index = sqlite3.connect(root / 'Manifest.db')
    for name, maker in files:
        target = Path(tempfile.mkdtemp()) / name
        connection = sqlite3.connect(target)
        maker(connection)
        connection.commit()
        connection.close()
        file_id = __import__('os').urandom(20).hex()
        (root / file_id[:2]).mkdir(exist_ok=True)
        (root / file_id[:2] / file_id).write_bytes(target.read_bytes())
        blob = plist_record(len(target.read_bytes()), relative_path)
        index.execute('INSERT INTO Files VALUES (?,?,?,?,?)',
                      (file_id, domain, relative_path, 1, blob))
    index.commit()
    index.close()


def plist_record(size, relative_path):
    import plistlib
    objects = ['$null', {'Size': size, 'ProtectionClass': 4, 'RelativePath': relative_path, 'Flags': 1}]
    return plistlib.dumps({'$version': 100000, '$archiver': 'NSKeyedArchiver',
                           '$top': {'root': plistlib.UID(1)}, '$objects': objects},
                          fmt=plistlib.FMT_BINARY)


def make_sms(connection):
    connection.executescript('''
        CREATE TABLE handle (ROWID INTEGER PRIMARY KEY, id TEXT);
        CREATE TABLE message (ROWID INTEGER PRIMARY KEY, guid TEXT, text TEXT,
            handle_id INTEGER, date INTEGER, is_from_me INTEGER, attributedBody BLOB);
        INSERT INTO handle VALUES (1, '+201000000001');
        INSERT INTO message VALUES (1, 'g1', 'hello there', 1, 700000000000000000, 0, NULL);
        INSERT INTO message VALUES (2, 'g2', NULL, 1, 700000000000000001, 1, x'0102');
    ''')


def make_calls(connection):
    connection.executescript('''
        CREATE TABLE ZCALLRECORD (Z_PK INTEGER PRIMARY KEY, ZADDRESS TEXT, ZDATE REAL,
            ZDURATION REAL, ZORIGINATED INTEGER, ZANSWERED INTEGER, ZCALLTYPE INTEGER);
        INSERT INTO ZCALLRECORD VALUES (1, '+201000000001', 700000000.0, 42, 0, 1, 1);
    ''')


def make_safari(connection):
    connection.executescript('''
        CREATE TABLE history_items (Z_PK INTEGER PRIMARY KEY, url TEXT);
        CREATE TABLE history_visits (Z_PK INTEGER PRIMARY KEY, history_item INTEGER,
            visit_time REAL, title TEXT);
        INSERT INTO history_items VALUES (1, 'https://example.com/');
        INSERT INTO history_visits VALUES (1, 1, 700000000.0, 'Example');
    ''')


def make_calendar(connection):
    connection.executescript('''
        CREATE TABLE Calendar (Z_PK INTEGER PRIMARY KEY, title TEXT);
        CREATE TABLE CalendarItem (Z_PK INTEGER PRIMARY KEY, summary TEXT, start_date REAL,
            end_date REAL, all_day INTEGER, calendar_id INTEGER);
        INSERT INTO Calendar VALUES (1, 'Home');
        INSERT INTO CalendarItem VALUES (1, 'Dentist', 700000000.0, 700003600.0, 0, 1);
    ''')


def make_notes(connection):
    connection.executescript('''
        CREATE TABLE ZICCLOUDSYNCINGOBJECT (Z_PK INTEGER PRIMARY KEY, ZTITLE1 TEXT,
            ZSNIPPET TEXT, ZCREATIONDATE1 REAL);
        CREATE TABLE ZICNOTEDATA (Z_PK INTEGER PRIMARY KEY, ZNOTE INTEGER, ZDATA BLOB);
        INSERT INTO ZICCLOUDSYNCINGOBJECT VALUES (1, 'Shopping', 'milk', 700000000.0);
        INSERT INTO ZICNOTEDATA VALUES (1, 1, NULL);
    ''')


class TestSurveyAndExport(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name) / 'backup'
        build_backup(self.root, encrypted=False)
        add_rows(self.root, 'HomeDomain', 'Library/SMS/sms.db', [('sms.db', make_sms)])
        add_rows(self.root, 'HomeDomain', 'Library/CallHistoryDB/CallHistory.storedata',
                 [('CallHistory.storedata', make_calls)])
        add_rows(self.root, 'HomeDomain', 'Library/Safari/History.db', [('History.db', make_safari)])
        add_rows(self.root, 'HomeDomain', 'Library/Calendar/Calendar.sqlitedb',
                 [('Calendar.sqlitedb', make_calendar)])
        add_rows(self.root, types.NOTES, 'NoteStore.sqlite', [('NoteStore.sqlite', make_notes)])

    def tearDown(self):
        self._tmp.cleanup()

    def test_the_survey_counts_every_type_and_names_the_missing_ones(self):
        backup = backupdata.Backup(self.root)
        try:
            report = types.survey(backup)
        finally:
            backup.close()
        states = {item['key']: item['state'] for item in report}
        self.assertEqual(states['accounts'], 'ready')
        self.assertEqual(states['contacts'], 'ready')
        self.assertEqual(states['sms'], 'ready')
        self.assertEqual(states['calls'], 'ready')
        self.assertEqual(states['safari'], 'ready')
        self.assertEqual(states['calendar'], 'ready')
        self.assertEqual(states['notes'], 'ready')
        self.assertEqual(states['photos'], 'missing')
        self.assertEqual(states['whatsapp'], 'missing')
        sms = [item for item in report if item['key'] == 'sms'][0]
        self.assertEqual(sms['items'], 2)
        self.assertGreater(sms['bytes'], 0)
        whatsapp = [item for item in report if item['key'] == 'whatsapp'][0]
        self.assertEqual(whatsapp['missing'][0]['file'], 'ChatStorage.sqlite')

    def test_an_export_writes_one_folder_per_type(self):
        backup = backupdata.Backup(self.root)
        try:
            answers = [types.export_type(backup, key, Path(self._tmp.name) / 'job')
                       for key in ('sms', 'calls', 'calendar')]
        finally:
            backup.close()
        for answer in answers:
            self.assertEqual(answer['state'], 'ready', answer)
            self.assertTrue((Path(answer['folder']) / (answer['key'] + '.json')).is_file())
        sms = json.loads((Path(self._tmp.name) / 'job' / 'sms' / 'sms.json').read_text(encoding='utf-8'))
        self.assertEqual(len(sms), 2)
        self.assertEqual(sms[0]['text'], 'hello there')
        self.assertTrue(sms[1]['body_in_attributed_body'])
        calls = json.loads((Path(self._tmp.name) / 'job' / 'calls' / 'calls.json').read_text(encoding='utf-8'))
        self.assertEqual(calls[0]['address'], '+201000000001')
        self.assertEqual(calls[0]['duration'], 42)

    def test_a_type_that_is_not_in_the_backup_says_which_file(self):
        backup = backupdata.Backup(self.root)
        try:
            answer = types.export_type(backup, 'whatsapp', Path(self._tmp.name) / 'job')
        finally:
            backup.close()
        self.assertEqual(answer['state'], 'missing')
        self.assertEqual(answer['missing'][0]['file'], 'ChatStorage.sqlite')
        self.assertFalse((Path(self._tmp.name) / 'job' / 'whatsapp' / 'whatsapp.json').exists())

    def test_an_encrypted_backup_needs_the_password_before_any_type_is_read(self):
        locked = Path(self._tmp.name) / 'locked'
        build_backup(locked, encrypted=True)
        backup = backupdata.Backup(locked)
        try:
            self.assertFalse(backup.unlock('wrong'))
            with self.assertRaises(ValueError):
                types.survey(backup)
        finally:
            backup.close()

    def test_the_readers_refuse_a_database_without_their_table(self):
        connection = sqlite3.connect(':memory:')
        connection.execute('CREATE TABLE something_else (a)')
        rows, missing = types.READERS['sms'](connection)
        self.assertEqual(rows, [])
        self.assertEqual(missing, ['message'])
        rows, missing = types.READERS['calendar'](connection)
        self.assertEqual(missing, ['CalendarItem'])
        connection.close()


class TestReadOnly(unittest.TestCase):
    def test_the_types_module_cannot_reach_the_restore_path(self):
        source = (c.BASE / 'backupdata_types.py').read_text(encoding='utf-8')
        for name in ('launch_restore', 'standard_plan', 'revalidate', 'subprocess'):
            self.assertNotIn(name, source)


if __name__ == '__main__':
    unittest.main(verbosity=2)
