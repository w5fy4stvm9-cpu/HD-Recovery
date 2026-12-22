"""The one GPL-2.0 program in the payload has to be shipped the way its licence says.

The December audit found deps/bin/ideviceinstaller.exe inside the published engine while
THIRD_PARTY_NOTICES.txt said it was not shipped. These checks keep the two from drifting apart
again: the notice names it as shipped, the licence text travels with it, the source archive is
built from the pinned revision, and it is published and checksummed with the release.
"""
import re
import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parent
PIN = '1762d5f12fc590b48877aac644ba3bccb72f33f9'
ASSET = 'ideviceinstaller-1.2.0-source.zip'


class GplSource(unittest.TestCase):

    def test_the_notice_says_the_binary_ships(self):
        text = (BASE / 'THIRD_PARTY_NOTICES.txt').read_text(encoding='utf-8')
        self.assertIn('shipped: ideviceinstaller', text)
        self.assertNotIn('not shipped: ideviceinstaller', text)
        self.assertIn(PIN, text)
        self.assertIn(ASSET, text)
        self.assertIn('GPL-2.0', text)

    def test_the_licence_text_is_the_real_one(self):
        text = (BASE / 'LICENSES' / 'GPL-2.0.txt').read_text(encoding='utf-8')
        self.assertIn('GNU GENERAL PUBLIC LICENSE', text)
        self.assertIn('Version 2, June 1991', text)
        self.assertIn('END OF TERMS AND CONDITIONS', text)

    def test_the_payload_carries_the_licence_and_the_source_note(self):
        workflow = (BASE / '.github/workflows/engine.yml').read_text(encoding='utf-8')
        self.assertIn('deps/GPL-2.0.txt', workflow)
        self.assertIn('deps/SOURCE-FOR-GPL-TOOL.txt', workflow)
        self.assertTrue((BASE / 'LICENSES' / 'SOURCE-FOR-GPL-TOOL.txt').is_file())

    def test_the_release_publishes_the_source_at_the_pinned_revision(self):
        workflow = (BASE / '.github/workflows/build.yml').read_text(encoding='utf-8')
        self.assertIn(ASSET, workflow)
        self.assertIn(PIN, workflow)
        # The checkout is refused unless it is at the revision the binary was built from.
        self.assertIn('rev-parse HEAD', workflow)
        checked = re.search(r'\$checked = @\(([^)]*)\)', workflow).group(1)
        self.assertIn(ASSET, checked, 'the source archive is not checksummed')
        assets = workflow.split('$assets = @(', 1)[1]
        self.assertIn(ASSET, assets, 'the source archive is not published')

    def test_the_installer_ships_the_licence_text(self):
        iss = (BASE / 'HDRecovery.iss').read_text(encoding='utf-8')
        self.assertIn('third-party-licenses', iss)
        script = (BASE / 'collect_licenses.py').read_text(encoding='utf-8')
        self.assertIn("Path('LICENSES')", script)

    def test_no_page_claims_the_tool_is_absent_from_this_build(self):
        for name in ('app.py', 'ui.html'):
            text = (BASE / name).read_text(encoding='utf-8')
            self.assertNotIn('не входит в эту сборку', text, name)


if __name__ == '__main__':
    unittest.main()
