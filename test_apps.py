"""The Apps page reads the phone; it never changes it.

One call to ideviceinstaller answers with the installed apps and their disk
usage. These tests pin the invocation, the parsing and the statement that the
result carries, so the page cannot quietly become something that writes to a
customer's phone.
"""
import plistlib, tempfile, unittest
from pathlib import Path
from unittest.mock import patch, Mock
import core as c
import extensions as x
from app import Studio

ROWS=[{'CFBundleIdentifier':'com.example.big','CFBundleDisplayName':'Big Game','CFBundleShortVersionString':'2.1',
       'StaticDiskUsage':10000000000,'DynamicDiskUsage':2000000000,'ApplicationType':'User'},
      {'CFBundleIdentifier':'com.apple.mobilesafari','CFBundleDisplayName':'Safari','CFBundleShortVersionString':'17.5.1',
       'StaticDiskUsage':50000000,'DynamicDiskUsage':0,'ApplicationType':'System'},
      {'CFBundleIdentifier':'com.example.small','CFBundleName':'Small',
       'StaticDiskUsage':1000,'DynamicDiskUsage':500,'ApplicationType':'User'}]


def answer(rows):
    return plistlib.dumps(rows).decode('utf-8')


class TestAppRows(unittest.TestCase):
    def test_the_biggest_app_comes_first(self):
        apps=x.app_rows(answer(ROWS))
        self.assertEqual([a['bundle'] for a in apps],['com.example.big','com.apple.mobilesafari','com.example.small'])
        self.assertEqual(apps[0]['total'],12000000000)
        self.assertEqual(apps[0]['static'],10000000000)

    def test_a_system_app_is_marked_and_a_user_app_is_not(self):
        apps={a['bundle']:a for a in x.app_rows(answer(ROWS))}
        self.assertTrue(apps['com.apple.mobilesafari']['system'])
        self.assertFalse(apps['com.example.big']['system'])

    def test_the_name_falls_back_from_display_name_to_bundle_name(self):
        apps={a['bundle']:a for a in x.app_rows(answer(ROWS))}
        self.assertEqual(apps['com.example.small']['name'],'Small')
        self.assertEqual(apps['com.example.big']['name'],'Big Game')

    def test_a_usage_figure_the_phone_did_not_report_is_zero_not_a_guess(self):
        apps=x.app_rows(answer([{'CFBundleIdentifier':'com.example.quiet','StaticDiskUsage':'unknown'}]))
        self.assertEqual(apps[0]['total'],0)
        apps=x.app_rows(answer([{'CFBundleIdentifier':'com.example.quiet','StaticDiskUsage':-5}]))
        self.assertEqual(apps[0]['total'],0)

    def test_a_row_without_an_identifier_is_dropped(self):
        apps=x.app_rows(answer([{'CFBundleDisplayName':'Nameless'},'not a dict',{'CFBundleIdentifier':'com.example.ok'}]))
        self.assertEqual([a['bundle'] for a in apps],['com.example.ok'])

    def test_an_answer_that_is_not_a_plist_is_refused(self):
        with self.assertRaises(ValueError):x.app_rows('No device found.')

    def test_noise_before_the_plist_is_ignored(self):
        apps=x.app_rows('WARNING: something happened\n'+answer(ROWS))
        self.assertEqual(len(apps),3)


class TestAppInventory(unittest.TestCase):
    def inventory(self,rows=None):
        with patch.object(x,'normal_id',return_value='a'*40), patch.object(x,'run',return_value=answer(rows or ROWS)) as run:
            return x.app_inventory('/engine'), run.call_args.args[2]

    def test_the_command_asks_the_phone_for_the_usage_attributes(self):
        result,args=self.inventory()
        self.assertEqual(args[:5],['list','--all','--xml','-u','a'*40])
        for attribute in ('CFBundleIdentifier','CFBundleDisplayName','StaticDiskUsage','DynamicDiskUsage','ApplicationType'):
            self.assertIn(attribute,args)
        self.assertEqual((result['count'],result['user_count'],result['system_count']),(3,2,1))
        self.assertEqual(result['total'],12050001500)
        self.assertEqual(result['user_total'],12000001500)

    def test_the_command_can_only_list(self):
        _,args=self.inventory()
        for word in ('install','upgrade','uninstall','remove','archive'):
            self.assertNotIn(word,args)

    def test_the_result_carries_the_statement_that_nothing_changed(self):
        result,_=self.inventory()
        self.assertTrue(result['note'])
        self.assertEqual(result['apps'][0]['bundle'],'com.example.big')


class TestThePageIsWired(unittest.TestCase):
    def setUp(self):
        self.s=Studio()

    def test_the_utility_runs_without_asking_for_a_confirmation(self):
        self.s._window=Mock(); self.s._window.create_confirmation_dialog.return_value=False
        with patch.object(self.s,'_job',return_value={'ok':True}) as job:
            self.assertTrue(self.s.utility('apps')['ok'])
        self.s._window.create_confirmation_dialog.assert_not_called()
        job.assert_called_once()

    def test_the_utility_is_not_offered_to_a_running_job(self):
        self.s._busy=True
        self.assertFalse(self.s.utility('apps')['ok'])

    def test_the_page_is_read_only_and_offers_only_the_list(self):
        html=(c.BASE/'ui.html').read_text(encoding='utf-8')
        self.assertIn('data-page="apps"',html)
        self.assertIn('data-utility="apps"',html)
        self.assertIn("apps:'read'",html)


if __name__=='__main__':unittest.main()


class TheEnginePayloadOnThisMachine(unittest.TestCase):
    """A folder that answers the version check can still be missing a tool the build spawns.

    That is what reached the technician: 1.13.0's payload carried no idevicesyslog.exe, the
    engine it left behind answers the same `--version` as the current payload, and nothing
    ever replaced it. Preparing the engine downloads the payload again when a tool is
    missing; a folder the technician chose is named, never overwritten.
    """

    TOOLS = ('idevicerestore', 'irecovery', 'iboot_console', 'ideviceinfo', 'idevice_id',
             'idevicecrashreport', 'idevicediagnostics', 'ideviceenterrecovery',
             'idevicebackup2', 'idevicesyslog')

    def _payload(self, repo, dest, progress=None, sums_text=None, omit='idevicesyslog'):
        """Unpack a payload into dest, leaving one tool out, the way 1.13.0 did."""
        binary = Path(dest) / 'deps' / 'bin'
        binary.mkdir(parents=True, exist_ok=True)
        written = 0
        for name in self.TOOLS:
            if name == omit:
                continue
            (binary / (name + '.exe')).write_bytes(b'x')
            written += 1
        return written

    def test_the_payload_is_downloaded_again_when_a_tool_is_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp)
            with patch.object(c, 'DATA', data), \
                    patch.object(c, 'check_engine', return_value='idevicerestore 60192e9'), \
                    patch.object(x, 'verified_latest_sums', return_value=('sums', 'primary')), \
                    patch.object(x, 'engine_payload', side_effect=self._payload) as fetch:
                studio = Studio()
                studio._paths['engine'] = str(data / 'engine')
                studio._setup()
                self.assertTrue(fetch.called, 'a payload short a tool was left alone')
                self.assertEqual(fetch.call_count, 1)
                logged = ' '.join(studio.state()['lines'] and
                                  [line.get('text', '') for line in studio.state()['lines']] or [])
                self.assertIn('idevicesyslog', logged)

    def test_a_folder_the_technician_chose_is_named_not_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp)
            chosen = data / 'their-engine'
            self._payload('', chosen)
            with patch.object(c, 'DATA', data), \
                    patch.object(c, 'check_engine', return_value='idevicerestore 60192e9'), \
                    patch.object(x, 'engine_payload') as fetch:
                studio = Studio()
                studio._paths['engine'] = str(chosen)
                studio._setup()
                self.assertFalse(fetch.called, 'a folder the technician chose was replaced')
