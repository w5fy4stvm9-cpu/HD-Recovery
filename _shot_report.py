"""A sample session rendered to PDF through Chromium, the engine WebView2 runs. Not app code.

The fuse artifact is deliberately from another phone (CPID 0x8030 on an iPhone14,2), so the
rendered document shows the guard: the page names both numbers and the first page lists it."""
from datetime import datetime
from pathlib import Path
from playwright.sync_api import sync_playwright
import report, session

WHEN = datetime(2026, 12, 17, 8, 15)
DEVICE = {'ProductType': 'iPhone14,2', 'SerialNumber': 'A1B2C3D4E5F6', 'BuildVersion': '22D82',
          'model': 'iPhone 13 Pro', 'serial': 'A1B2C3D4E5F6'}
ARTS = {
    'device': session.artifact('read', source='lockdown, read 2026-12-17 08:12', rows=[
        ('الطراز', 'iPhone 13 Pro'), ('المعرّف', 'iPhone14,2'), ('الشريحة', 'A15 Bionic (T8110)'),
        ('iOS', '18.3.1'), ('السيريال', 'A1B2C3D4E5F6'), ('المساحة الكلية', '128 GB'), ('المساحة الفاضية', '41.2 GB'),
        ('البطارية', '87%'), ('دورات البطارية', '412'), ('حالة التنشيط', 'Activated')]),
    'panic': session.artifact('read', source='panic-full-2026-12-17-061422.ips',
                              device={'product': 'iPhone14,2', 'build': '22B83'}, rows=[
        ('السبب', 'watchdog timeout: no successful checkins from thermalmonitord'),
        ('الكود', '0x0000000000000000'), ('الطبقة', 'kernel'), ('ملف المصدر', 'thermalmonitord.c'),
        ('المرجع', 'المرجع مالقاش سجل للكود ده: مفيش سبب بيتقال.')]),
    'fuse': session.artifact('read', source='soc-properties-8030.txt', device={'model': '8030'}, rows=[
        ('CPID', '0x8030'), ('المعالج', 'A13 Bionic'), ('SRTG', 'iBoot-11881.0.154.0.1'),
        ('CPFM', '0x03 (production fuse)'), ('ECID', '0x00A1B2C3D4E5F607')]),
    'flash': session.artifact('read', source='restore.log, 2026-12-17 07:58', lines=[
        'iBoot version: iBoot-11881.0.154.0.1',
        'Checking for restore mode...',
        'Sending iBSS (0000) 0x1a2b3c...',
        'ASR Sent 0 of 131072 bytes',
        'ERROR: Unable to send iBSS: connection reset',
        'Restore failed with error 2006']),
}
folder = Path('/tmp/report-demo/session')
data = session.create(folder, DEVICE, ARTS, WHEN)
html_path = report.save(data, folder)
out = '/downloads/report-demo.pdf'
with sync_playwright() as pw:
    b = pw.chromium.launch(headless=True, args=['--no-sandbox'], executable_path='/usr/bin/google-chrome')
    p = b.new_context(viewport={'width': 1240, 'height': 1754}, device_scale_factor=2).new_page()
    p.goto('file://' + html_path)
    p.wait_for_timeout(300)
    p.pdf(path=out, format='A4', print_background=True,
          margin={'top': '0', 'bottom': '0', 'left': '0', 'right': '0'})
    b.close()
import subprocess
for n in (1, 2, 3, 4):
    subprocess.run(['pdftoppm', '-f', str(n), '-l', str(n), '-r', '110', '-png', out,
                    '/downloads/report-demo-p%d' % n], check=True)
print('session', data['id'], '|', data['file'], '| html', html_path, '| pdf', out)
