"""Browser testing on non-operational pages only. No submission of staff data."""

import sys
from pathlib import Path
from shutil import which

from playwright.sync_api import sync_playwright

root = Path(__file__).resolve().parents[2]
axe = (root / ".local/assurance/node_modules/axe-core/axe.min.js").read_text()
stage = "http://127.0.0.1:9030"
tour = "http://127.0.0.1:3000"
failures = []
with sync_playwright() as runner:
    browser = runner.chromium.launch(
        executable_path=which("chromium") if "--system" in sys.argv else None
    )
    if "--engines" in sys.argv:
        for engine in (runner.firefox, runner.webkit):
            with engine.launch() as other:
                client = other.new_page(color_scheme="light")
                client.set_default_timeout(15000)
                client.on("pageerror", lambda error: failures.append(str(error)))
                client.goto(tour + "/")
                client.click('[data-section="staff"]')
                client.wait_for_selector(".qaGuide")
                client.click("#themeToggle")
                client.wait_for_selector('html[data-theme="dark"]')
                client.goto(stage + "/sign-in/")
                client.wait_for_selector(".signin")
                assert client.is_visible('input[type="password"]')
                print(engine.name, "preview and sign-in checks passed", flush=True)
    for device in ["Desktop Chrome", "iPhone 13", "iPad Mini", "Pixel 7"]:
        spec = dict(runner.devices[device])
        spec.pop("default_browser_type", None)
        context = browser.new_context(**spec, color_scheme="light")
        page = context.new_page()
        page.set_default_timeout(15000)
        page.on("pageerror", lambda error: failures.append(str(error)))
        for path in [
            "/",
            "/#new",
            "/#samples/received",
            "/#help",
            "/#staff",
            "/sign-in/",
            "/privacy/",
            "/missing/",
        ]:
            response = page.goto(stage + path)
            assert response is None or response.status == (
                404 if path == "/missing/" else 200
            )
            page.wait_for_function(
                "document.querySelector('main h1') && document.fonts.status === 'loaded'"
            )
            if "#" in path:
                page.wait_for_selector("#page h1")
            assert page.evaluate(
                "document.documentElement.scrollWidth <= innerWidth"
            ), (device, path)
            toggle = page.locator("#themeToggle")
            for palette in ("dark", "light"):
                toggle.click()
                assert page.locator("html").get_attribute("data-theme") == palette
                assert page.evaluate(
                    "document.documentElement.scrollWidth <= innerWidth"
                )
                page.evaluate(axe)
                issues = page.evaluate(
                    """async()=> (await axe.run(document,{runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa']}})).violations.map(v=>[v.id,v.nodes.slice(0,3).map(n=>n.target)])"""
                )
                if issues:
                    failures.append((device, path, palette, issues))
        print(device, "layout and axe checks complete", flush=True)
        context.close()
    page = browser.new_page(color_scheme="light")
    session = page.context.new_cdp_session(page)
    session.send("Network.enable")
    session.send(
        "Network.emulateNetworkConditions",
        {
            "offline": False,
            "latency": 400,
            "downloadThroughput": 500000 / 8,
            "uploadThroughput": 128000 / 8,
        },
    )
    response = page.goto(tour + "/")
    assert response.status == 200 and response.headers["content-encoding"] == "gzip"
    page.wait_for_selector("#overview")
    timing = page.evaluate(
        "()=>{const n=performance.getEntriesByType('navigation')[0];return [n.encodedBodySize,n.domContentLoadedEventEnd]}"
    )
    print(
        "Cold preview bytes and DOMContentLoaded ms at 500 kbps / 400 ms",
        timing,
        flush=True,
    )
    assert 0 < timing[0] < 160000 and 0 < timing[1] < 15000
    page.locator("#themeToggle").focus()
    page.keyboard.press("Enter")
    page.reload()
    page.wait_for_selector('html[data-theme="dark"]')
    page.click('[data-act="preferences"]')
    assert page.input_value("#themeChoice") == "dark"
    page.select_option("#themeChoice", "system")
    page.wait_for_selector('html[data-theme="light"]')
    page.emulate_media(color_scheme="dark")
    page.wait_for_selector('html[data-theme="dark"]')
    page.keyboard.press("Escape")
    page.click("[data-act=privacy]")
    assert page.is_visible("#modal-body")
    page.keyboard.press("Escape")
    page.click(".hero .primary")
    page.wait_for_selector("#next")
    page.goto(tour + "/#staff")
    assert page.locator(".qaProfile:visible").count() == 11
    page.select_option("#qaGrade", "5")
    assert page.locator(".qaProfile:visible").count() == 2
    page.select_option("#qaTrack", "A")
    assert (
        page.locator(".qaProfile:visible button").get_attribute("data-proposal")
        == "analyse"
    )
    page.select_option("#qaGrade", "3")
    assert page.is_visible("#qaEmpty")
    page.click("#clearQA")
    page.emulate_media(media="print")
    assert page.locator(".qaProfile .printRows:visible").count() == 11
    page.emulate_media(media="screen")
    page.click('[data-track="A"] [data-grade="5"] button')
    assert page.is_visible("#qaSelection")
    assert (
        page.locator("input:focus").get_attribute("aria-label")
        == "Analyst primary rows"
    )
    # Exercise input validation with a numeric boundary only, without a staff record.
    analyst = page.get_by_label("Analyst primary rows", exact=True)
    reviewer = page.get_by_label("Technical reviewer deputy rows", exact=True)
    analyst.fill("0")
    assert analyst.get_attribute("aria-invalid") == "true"
    analyst.fill("99999")
    page.click('[aria-controls="qaGuide"]')
    page.click('[data-track="B"] [data-grade="5"] button')
    assert (
        page.locator("input:focus").get_attribute("aria-label")
        == "Supervisor primary rows"
    )
    assert analyst.input_value() == "99999"
    reviewer.fill(analyst.input_value())
    assert "independent" in page.inner_text("#warning-review")
    deputy = page.get_by_label("Analyst deputy rows", exact=True)
    deputy.fill(analyst.input_value())
    assert deputy.get_attribute("aria-invalid") == "true"
    deputy.clear()
    page.emulate_media(media="print")
    assert page.locator('[data-role="analyse"] .printRows').first.is_visible()
    page.emulate_media(media="screen")
    page.goto(tour + "/#overview")
    page.wait_for_selector(".planning", state="detached")
    page.goto(tour + "/#staff")
    assert not analyst.input_value() and not reviewer.input_value()
    page.goto(stage + "/sign-in/")
    page.click(".signin .primary")
    page.wait_for_selector("#errors")
    assert page.evaluate("document.activeElement.id") == "errors"
    print("Slow-network preview and blank login response passed")
    browser.close()
if failures:
    raise SystemExit(str(failures))
