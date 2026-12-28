"""Run against the empty, local development instance from a Playwright environment."""

from shutil import which

from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=which("chromium"))
    page = browser.new_page()
    page.set_default_timeout(6000)
    for width in [1366, 683, 390, 320]:
        page.set_viewport_size({"width": width, "height": 900})
        assert page.goto("http://127.0.0.1:9000/").ok
        assert page.evaluate("document.body.scrollWidth <= innerWidth")
        assert page.get_by_role("heading", name="Staff sign in").is_visible()
        for label in ["Username", "Password", "Authenticator code"]:
            assert page.get_by_label(label).is_visible()
        page.keyboard.press("Tab")
        assert page.locator(":focus").inner_text() == "Skip to content"
        assert page.evaluate(
            "getComputedStyle(document.activeElement).outlineStyle=='solid'"
        )
        page.keyboard.press("Enter")
        page.keyboard.press("Tab")
        assert page.locator(":focus").get_attribute("name") == "username"
        page.keyboard.press("Tab")
        assert page.locator(":focus").get_attribute("name") == "password"
        page.keyboard.press("Tab")
        assert page.locator(":focus").get_attribute("name") == "token"
        page.keyboard.press("Enter")
        page.wait_for_selector("#errors")
        assert page.locator(":focus").get_attribute("id") == "errors"
        assert page.get_by_role("alert").first.is_visible()
        print(width, "keyboard, labels, error summary, overflow OK")
    page.set_viewport_size({"width": 1366, "height": 900})
    page.goto("http://127.0.0.1:9000/")
    page.evaluate("document.documentElement.style.zoom='200%'")
    page.wait_for_timeout(100)
    assert page.evaluate("document.body.scrollWidth <= innerWidth")
    page.evaluate("document.documentElement.style.zoom=''")
    page.context.set_offline(True)
    page.get_by_role("button", name="Sign in").click()
    assert page.locator("#network").is_visible()
    browser.close()


def luminance(value):
    channels = [int(value[i : i + 2], 16) / 255 for i in (0, 2, 4)]
    r, g, b = [
        x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in channels
    ]
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


for dark, light, threshold in [
    ("152e28", "f3f8f5", 4.5),
    ("50645d", "ffffff", 4.5),
    ("086443", "ffffff", 4.5),
    ("104c3d", "d1eade", 4.5),
    ("972825", "ffffff", 4.5),
    ("758880", "ffffff", 3),
    ("215ca8", "ffffff", 3),
]:
    assert (luminance(light) + 0.05) / (luminance(dark) + 0.05) >= threshold
print("Zoom, offline warning and selected palette contrast OK")
