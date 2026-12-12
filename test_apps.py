"""The Apps page reads the phone; it never changes it.

One call to ideviceinstaller answers with the installed apps and their disk
usage. These tests pin the invocation, the parsing and the statement that the
result carries, so the page cannot quietly become something that writes to a
customer's phone.
"""
import plistlib, unittest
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
