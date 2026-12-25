"""Optional Playwright check with a simulated port. No hardware or account."""
from pathlib import Path
import os
import threading
from unittest.mock import patch

from playwright.sync_api import sync_playwright, expect

import installer


def check(page, url):
    errors, requests = [], []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.on("request", lambda req: requests.append((req.url, req.post_data)))
    page.add_init_script("""
        const serialTest = {
          writes: [],
          incoming(text) { this.stream.enqueue(new TextEncoder().encode(text)); },
          async requestPort() {
            const self = this;
            return { async open() {}, async close() {},
                     readable: new ReadableStream({start(c){self.stream = c;}}),
                     writable: new WritableStream({write(d){self.writes.push(Array.from(d));}}) };
          }
        };
        Object.defineProperty(navigator, "serial", {value:serialTest});
    """)
    page.goto(url)
    select = page.locator
    page.set_default_timeout(5000)
    select("#fire").click()
    expect(select("#simState")).to_have_text("REPLIED")
    expect(select("#screen")).to_contain_text("14 knots")
    select("#route").select_option("Direct")
    select("#fire").click()
    expect(select("#simState")).to_have_text("ACCEPTED")
    expect(select("#activity")).to_contain_text("Mock chat")
    select("#scenario").select_option("fail")
    select("#fire").click()
    expect(select("#simState")).to_have_text("FAILED")
    select("#reset").click()
    select("#scenario").select_option("timeout")
    select("#fire").click()
    expect(select("#simState")).to_have_text("TIMED OUT")
    select("#resumeSim").click()
    expect(select("#simState")).to_have_text("REPLIED")
    select("#route").select_option("Offline")
    select("#question").fill("Desk testing")
    select("#fire").click()
    expect(select("#screen")).to_have_text("Echo: Desk testing")
    select('[data-prompt="3"]').click()
    expect(select("#watt")).to_have_text("Off")
    for scene, expected in [("warm","Amber 40%"), ("cool","White 90%"), ("off","Off")]:
        select("#scene").select_option(scene)
        select("#fire").click()
        expect(select("#watt")).to_have_text(expected)
    assert not any("/api/" in u for u, _ in requests)
    select('[data-page="install"]').click()
    expect(select("#tools")).to_contain_text("Arduino CLI")
    select("#port").select_option("COM6")
    select("#upload").click()
    select("#decline").click()
    expect(select("#installStatus")).to_contain_text("Cancelled")
    assert not any("/api/upload" in u for u, _ in requests)
    select('[data-page="usb"]').click()
    select("#mode").select_option("TwoWay")
    count = len(requests)

    def incoming(text):
        page.evaluate("text => navigator.serial.incoming(text)", text)

    def writes():
        return [bytes(b) for b in page.evaluate("navigator.serial.writes")]

    def setup():
        # Synthetic, deliberately unusable values and a dummy public CA.
        for field, text in {"ssid": "local", "password": "mock", "token": "synthetic",
                            "endpoint": "https://example.invalid"}.items():
            select("#" + field).fill(text)
        select("#ca").set_input_files({"name": "sample.pem", "mimeType": "text/plain",
                                      "buffer": b"-----BEGIN CERTIFICATE-----\nQUJD\n-----END CERTIFICATE-----\n"})
        select("#connect").click()
        select("#approve").click()
        expect(select("#connected")).to_have_text("Connecting")

    setup()
    incoming("BotLink/1 Direct READY\r\n")
    expect(select("#usbStatus")).to_contain_text("Wrong sketch")
    assert not writes()
    select("#startup").select_option("save")
    setup()
    incoming("BotLink/1 TwoWay SAVED\r\nBotLink/1 TwoWay SAVED\r\n")
    incoming("partial READY\nBotLink/1 TwoWay REA")
    page.wait_for_function("navigator.serial.writes.length === 1")
    assert writes() == [b"!"]
    incoming("DY\r\nBotLink/1 TwoWay READY\r\n")
    page.wait_for_function("navigator.serial.writes.length === 2")
    assert writes()[1].startswith(b"BL2R\x00\x05local\x00\x04mock")
    incoming("BotLink/1 OK\r\n")
    expect(select("#connected")).to_have_text("Connected")
    for cmd in ["/cancel", "/resume " + "a" * 32]:
        select("#line").fill(cmd)
        select("#send").click()
        assert writes()[-1] == cmd.encode() + b"\n"
    select("#disconnect").click()
    expect(select("#connected")).to_have_text("Disconnected")
    assert not errors, errors
    assert len(requests) == count, "Unexpected HTTP request during USB session"
    for width in (375, 1280):
        page.set_viewport_size({"width": width, "height": 850})
        for tab in ("sim", "install", "usb"):
            select('[data-page="' + tab + '"]').click()
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def offline(browser):
    for w in [375,1320]:
        page=browser.new_page(viewport={'width':w,'height':850},offline=True)
        calls=[]; errors=[]
        page.on('request',lambda req:calls.append(req.url))
        page.on('pageerror',lambda ex:errors.append(str(ex)))
        page.on('console',lambda msg:errors.append(msg.text) if msg.type=='error' else None)
        page.goto((Path(__file__).resolve().parents[1] / 'GrokNRoll-Simulator.html').resolve().as_uri())
        loc=page.locator
        expect(loc('#bulbControls')).to_be_visible()
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        for scene,text in [('warm','Amber 40%'),('cool','White 90%'),('off','Off')]:
            loc('#scene').select_option(scene)
            loc('#fire').click()
            expect(loc('#simState')).to_have_text('REPLIED')
            expect(loc('#watt')).to_have_text(text)
        loc('#scenario').select_option('timeout')
        loc('#fire').click()
        expect(loc('#simState')).to_have_text('TIMED OUT')
        loc('#resumeSim').click()
        expect(loc('#simState')).to_have_text('REPLIED')
        assert len(calls)==1 and calls[0].startswith('file:') and not errors,(calls,errors)
        print('Offline HTML',w,'zero external requests, 3 scenes and late callback passed')
        page.close()


if __name__ == "__main__":
    with installer.Local() as server, sync_playwright() as browser_api, \
            patch("installer.cli", return_value="mock"), \
            patch("installer.ports", return_value={"COM6": ("mock",)}), \
            patch("installer.build", side_effect=AssertionError("No physical operations")):
        threading.Thread(target=server.serve_forever, daemon=True).start()
        browser = browser_api.chromium.launch(executable_path=os.getenv("CHROMIUM"))
        try:
            offline(browser)
            check(browser.new_page(), server.origin + "/")
            print("Passed simulator, upload cancellation, mocked Web Serial and layout checks.")
        finally:
            browser.close()
            server.shutdown()
