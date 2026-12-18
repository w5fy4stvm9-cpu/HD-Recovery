"""The Apple driver step in the installer: what it may download, and what it must refuse.

These tests read the two files that make the step, drivers/Install-AppleDrivers.ps1 and
HDRecovery.iss, and pin the decisions that a wrong edit would silently undo:

* a package that is not the pinned one is never installed, and a package that lost the
  DFU or recovery device IDs is never installed either;
* nothing is downloaded from anywhere except Apple's own server and Microsoft's
  catalogue, and Apple's bootstrapper is never executed;
* a failure puts the machine back the way it was, and the installer keeps working when
  the driver step is refused, skipped or offline;
* the installer stays a per-user install: the driver step is the only elevated part.

The Windows behaviour itself is not exercised here: this suite runs on Linux, and the
real check is the one written down in WINDOWS_VALIDATION.md.
"""
import re
import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parent
SCRIPT = (BASE / 'drivers' / 'Install-AppleDrivers.ps1').read_text(encoding='utf-8')
SETUP = (BASE / 'HDRecovery.iss').read_text(encoding='utf-8')

# The packages as they were read on 2026-12-18: version, architecture, and the hash of the
# exact file the catalogue served that day.
PACKAGES = {
    'AMD64': ('538.0.0.0', '8ae3b3001e3733f24ef0178f149c6534f94e57d16e8a0d75647ab979e03151ca'),
    'ARM64': ('552.0.0.0', '87952a285e8c33fc19d55702b43a75e6e0df515d9e6f03a16e5de0f63b643ff6'),
}


def _urls(text):
    return set(re.findall(r'https?://[^\s\'"<>()]+', text))


class TestWhatMayBeDownloaded(unittest.TestCase):
    def test_only_apple_and_the_microsoft_catalogue_are_contacted(self):
        hosts = {re.sub(r'^https?://([^/]+).*$', r'\1', url) for url in _urls(SCRIPT)}
        self.assertEqual(hosts, {'www.apple.com', 'catalog.s.download.windowsupdate.com'}, hosts)

    def test_each_driver_package_is_pinned_by_hash_and_version(self):
        for architecture, (version, digest) in PACKAGES.items():
            self.assertIn(version, SCRIPT, architecture)
            self.assertIn(digest, SCRIPT, architecture)
            self.assertRegex(digest, r'^[0-9a-f]{64}$')
            # The version and the hash have to sit in the same package block, or a
            # reordering edit could pair one architecture's hash with the other's version.
            block = re.search(
                r"Architecture\s*=\s*'" + architecture + r"'.*?\}", SCRIPT, re.S)
            self.assertIsNotNone(block, architecture)
            self.assertIn(version, block.group(0), architecture)
            self.assertIn(digest, block.group(0), architecture)

    def test_a_download_with_a_pinned_hash_is_checked_against_it(self):
        self.assertIn('Get-FileHash', SCRIPT)
        self.assertIn("if ($got -ne $ExpectSha256)", SCRIPT)
        self.assertIn('does not match the pinned hash', SCRIPT)

    def test_the_itunes_package_is_never_executed(self):
        # The cabinet is read out of the file instead of running Apple's launcher, so the
        # only program this script starts is msiexec.
        started = re.findall(r'Start-Process\s+-FilePath\s+([^\n]+)', SCRIPT)
        self.assertTrue(started, started)
        for target in started:
            self.assertIn('msiexec', target, target)
        self.assertNotRegex(SCRIPT, r'Start-Process[^\n]*iTunes64Setup')
        self.assertNotRegex(SCRIPT, r'&\s*\$setup\b')


class TestWhatMustBeRefused(unittest.TestCase):
    def test_the_dfu_and_recovery_ids_are_required_before_the_driver_is_added(self):
        for marker in ('USB\\VID_05ac&PID_1227', 'USB\\VID_05ac&PID_1280',
                       'USB\\VID_05ac&PID_1281', 'Include=winusb.inf'):
            self.assertIn(marker, SCRIPT, marker)
        markers = re.search(r'\$RequiredInfMarkers\s*=\s*@\((.*?)\)', SCRIPT, re.S)
        self.assertIsNotNone(markers)
        missing_check = SCRIPT.index('$missing.Count -gt 0')
        add_driver = SCRIPT.index('/add-driver')
        self.assertLess(missing_check, add_driver, 'the INF is checked before it is added')

    def test_an_inf_of_another_version_is_refused(self):
        self.assertIn('the expanded INF is version', SCRIPT)

    def test_it_refuses_to_run_without_administrator_rights(self):
        self.assertIn('Test-Administrator', SCRIPT)
        main = SCRIPT.index("Set-Stage 'checking this machine'")
        refused = SCRIPT.index('administrator rights are required', main)
        first_step = SCRIPT.index('Install-AppleMobileDeviceService -Work', main)
        self.assertLess(refused, first_step, 'rights are checked before any step runs')
        self.assertIn('exit $exitCode', SCRIPT)

    def test_a_failure_undoes_what_the_run_changed(self):
        self.assertIn('function Undo-Changes', SCRIPT)
        self.assertIn('/delete-driver', SCRIPT)
        self.assertIn('/uninstall /force', SCRIPT)
        self.assertIn("'/x'", SCRIPT)
        # Undo is called from the failure path, not only declared.
        catch = SCRIPT.index('} catch {')
        undo = SCRIPT.index('Undo-Changes -PnpUtil', catch)
        self.assertLess(catch, undo)

    def test_nothing_is_evaluated_as_code(self):
        for bad in ('Invoke-Expression', 'iex ', 'iex('):
            self.assertNotIn(bad, SCRIPT, bad)


class TestWhatTheInstallerDoesWithIt(unittest.TestCase):
    def test_the_script_is_shipped_and_the_step_can_be_declined(self):
        self.assertIn('Source: "drivers\\Install-AppleDrivers.ps1"', SETUP)
        self.assertIn('Name: "appledrivers"', SETUP)
        self.assertIn('{cm:DriversTask}', SETUP)
        task = re.search(r'Name:\s*"appledrivers";[^\n]*', SETUP).group(0)
        self.assertNotIn('unchecked', task, 'the driver step is offered by default')

    def test_the_driver_step_is_the_only_elevated_part(self):
        self.assertIn('PrivilegesRequired=lowest', SETUP)
        self.assertIn("ShellExec('runas'", SETUP)
        self.assertIn('ewWaitUntilTerminated', SETUP)

    def test_a_refusal_or_a_failure_does_not_break_the_install(self):
        # Nothing about the driver step may abort the installation: no Abort, no
        # MsgBox that stops it, and the status is reported, not raised.
        step = SETUP[SETUP.index('procedure InstallAppleDrivers'):SETUP.index('procedure CurStepChanged')]
        self.assertNotIn('Abort', step)
        self.assertNotIn('RaiseException', step)
        for message in ('DriversDone', 'DriversSkipped', 'DriversFailed'):
            self.assertIn("CustomMessage('" + message + "')", step, message)

    def test_every_step_reaches_the_setup_log(self):
        self.assertGreaterEqual(len(re.findall(r"Log\('Apple drivers:", SETUP)), 4)

    def test_the_result_file_is_read_back_and_shown(self):
        self.assertIn('function ReadResultValue', SETUP)
        self.assertIn("ReadResultValue(ResultFile, 'code')", SETUP)
        self.assertIn('WizardForm.FinishedLabel.Caption', SETUP)

    def test_the_step_runs_after_the_files_are_in_place(self):
        self.assertIn('if CurStep = ssPostInstall then', SETUP)
        self.assertIn("WizardIsTaskSelected('appledrivers')", SETUP)


class TestTheDocumentsMatchTheCode(unittest.TestCase):
    """A checklist that claims more than the code does is worse than no checklist."""

    def test_the_validation_page_does_not_claim_the_driver_item_is_closed(self):
        text = (BASE / 'WINDOWS_VALIDATION.md').read_text(encoding='utf-8')
        line = [l for l in text.splitlines() if 'Confirm Apple drivers working' in l]
        self.assertTrue(line, 'the item disappeared from the checklist')
        self.assertTrue(line[0].strip().startswith('- [ ]'), line[0])

    def test_the_build_page_no_longer_says_the_drivers_are_never_installed(self):
        text = (BASE / 'BUILDING.md').read_text(encoding='utf-8')
        self.assertNotIn('Apple USB drivers and the separate MSYS2-based restore engine are not bundled',
                         text)
        self.assertIn('Install-AppleDrivers.ps1', text)


if __name__ == '__main__':
    unittest.main()
