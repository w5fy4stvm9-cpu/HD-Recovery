"""Render the details page itself (data-view="devicefull") for the report.

Playwright renders it on the build machine; the fixture lives in _page_fixture.py so the same
phone can be drawn by any renderer.
"""
from playwright.sync_api import sync_playwright
from app import ui_html
import details
import i18n
from _page_fixture import FIELDS, NODES, BATTERY, PARTS

SHOW = ("Array.from(document.querySelectorAll('.page')).forEach(e=>{e.hidden=(e.dataset.view!=='devicefull')});")

with sync_playwright() as pw:
    browser = pw.chromium.launch(headless=True, args=['--no-sandbox'],
                                 executable_path='/usr/bin/google-chrome')
    for code in ('ar', 'en'):
        i18n.set_language(code)
        payload = details.build(fields=FIELDS, model_name='iPhone 12', chip='A14',
                                battery=BATTERY, parts=PARTS,
                                udid='d1a6370eb3de48d687eaca244846923d88620000', nodes=NODES)
        for width, tag in ((1400, 'wide'), (1050, 'min')):
            ctx = browser.new_context(viewport={'width': width, 'height': 1200},
                                      device_scale_factor=1, bypass_csp=True)
            page = ctx.new_page()
            page.set_content(ui_html())
            page.evaluate("window.pywebview={api:{state:()=>null}};"
                          "window.dispatchEvent(new Event('pywebviewready'))")
            page.wait_for_timeout(200)
            page.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
            page.evaluate("(c)=>{setLanguage(c)}", code)
            page.evaluate(SHOW)
            page.evaluate("(r)=>{renderDetailsPage(r)}", payload)
            page.wait_for_timeout(250)
            overflow = page.evaluate(
                "()=>{const bad=[];for(const el of document.querySelectorAll('[data-view=devicefull] *'))"
                "{const r=el.getBoundingClientRect();if(r.width>0&&r.right>window.innerWidth+1)"
                "bad.push((el.className||el.tagName)+':'+Math.round(r.right))}return bad.slice(0,6)}")
            rows = page.evaluate(
                "()=>Array.from(document.querySelectorAll('[data-details-groups] .detail-row'))"
                ".map(f=>f.innerText.replace(/\\s+/g,' ').trim())")
            print('==', code, tag, 'overflow:', overflow)
            for row in rows:
                print('   ', row)
            page.locator('[data-view=devicefull] .card').first.screenshot(
                path='/downloads/details-page-%s-%s.png' % (code, tag))
            ctx.close()
    browser.close()
