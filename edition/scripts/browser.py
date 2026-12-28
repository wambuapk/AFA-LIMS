"""Optional development smoke test with Python Playwright and local Chromium."""

import sys
from pathlib import Path
from shutil import which

from playwright.sync_api import sync_playwright

source = Path(sys.argv[1]).resolve()
base = sys.argv[2] if len(sys.argv) > 2 else None
with sync_playwright() as engine:
    browser = engine.chromium.launch(
        executable_path=which("chromium") if "--bundled" not in sys.argv else None
    )
    page = browser.new_page(offline=True)
    page.set_default_timeout(8000)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on(
        "response",
        lambda response: (
            print(response.status, response.url[:90])
            if response.status >= 400
            else None
        ),
    )
    page.on(
        "console",
        lambda msg: errors.append(msg.text[:140]) if msg.type == "error" else None,
    )
    page.set_content(source.read_text())
    page.evaluate("document.fonts.ready")

    def fits():
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth"), (
            page.url
        )

    def visit(route):
        page.evaluate("key=>location.hash=key", route)
        page.wait_for_function("key => location.hash==='#'+key", arg=route)
        page.wait_for_timeout(55)
        fits()

    assert page.locator(".hero h1").inner_text() == "Laboratory Overview"
    assert page.locator(".journey h2").inner_text() == "Laboratory Workflow"

    # The offline banner must decode from the document, without a server.
    page.locator(".hero").evaluate(
        """async hero => {
            const css = getComputedStyle(hero, "::before").backgroundImage;
            if (!css.startsWith('url("data:image/')) throw Error("Missing embedded banner");
            const image = new Image();
            image.src = css.slice(5, -2);
            await image.decode();
        }"""
    )
    for w in [1440, 1090, 785, 683, 390, 320]:
        page.set_viewport_size({"width": w, "height": 930})
        fits()
        assert page.locator("header .location, .hero h1, .metric").evaluate_all(
            "items => items.every(item => item.scrollWidth <= item.clientWidth + 1)"
        ), w
        assert page.locator("[data-value]").all_text_contents() == ["0"] * 4
        if w <= 785:
            page.click(".mobile")
            page.wait_for_selector("#sidebar.open")
            page.keyboard.press("Escape")
            assert page.is_hidden("#sidebar")
    print("Offline dashboard and responsive navigation passed")
    page.click(".hero a")
    page.wait_for_selector("#next")
    assert page.locator(".steps span").first.inner_text().endswith("Sampling")
    assert "Test request" not in page.inner_text("#page")
    page.click("#next")
    assert "Nothing has been saved" in page.inner_text("#page")
    page.click("#prev")
    page.click(".formfoot a")
    page.wait_for_selector("#find")
    page.select_option("#urgency", label="Urgent")
    assert page.is_visible("text=No matching records")
    page.click("#resetSearch")
    for route in [
        "receive",
        "checks/reports",
        "checks/disposal",
        "checks/inventory",
        "checks/analysis",
        "checks/audit",
        "checks/equipment",
        "checks/documents",
        "checks/quality",
    ]:
        visit(route)
        page.locator(".tick").first.click()
        assert page.locator("progress").get_attribute("value") == "1"
        page.click("#resetChecks")
        assert page.locator("progress").get_attribute("value") == "0"
    for route in [
        "requests",
        "samples",
        "analysis",
        "reports",
        "quality",
        "equipment",
        "inventory",
        "documents",
        "audit",
    ]:
        visit(route)
        for href in page.locator("#page .tabs a").evaluate_all(
            "arr=>arr.map(a=>a.hash.slice(1))"
        ):
            visit(href)
            assert page.locator("#page .tabs [aria-current]").count() == 1
    for route in ["scan", "journey", "journey/6", "capa", "help", "overview"]:
        visit(route)
    page.click("[data-act=filter]")
    page.select_option("[name=priority]", "urgent")
    page.select_option("[name=queue]", "today")
    page.click("#criteria .primary")
    page.click("#resetPriority")
    assert page.is_visible("text=Nothing due today")
    page.keyboard.press("Control+k")
    page.fill("#term", "Reports")
    page.keyboard.press("Enter")
    page.wait_for_selector("#find")
    visit("overview")
    page.set_viewport_size({"width": 1366, "height": 900})
    for action in ["preferences", "notifications", "location", "about"]:
        page.locator("[data-act=" + action + "]").first.click()
        assert page.is_visible("dialog")
        page.keyboard.press("Escape")
    assert not errors, errors
    print("Offline forms, all register tabs, checks, search, dialogs and filter passed")
    if base:
        page.context.set_offline(False)
        page.goto(base)
        page.wait_for_selector("[data-mode=tour]")
        page.click(".hero .primary")
        page.wait_for_selector("#next")
        page.click("a[href='/sign-in/']")
        page.wait_for_selector("#id_token")
        for w in [1366, 785, 390, 320]:
            page.set_viewport_size({"width": w, "height": 900})
            fits()
        page.click(".signin .primary")
        page.wait_for_selector("#errors")
        assert page.evaluate("document.activeElement.id") == "errors"
        page.context.set_offline(True)
        page.wait_for_selector("#network")
        assert not errors, errors
        print(
            "Hosted preview, login, linked blank form errors and offline warning passed"
        )
    browser.close()
