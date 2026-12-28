"""Exercise the isolated training accounts on this machine. No operational records."""

import csv
import io
import sys
from datetime import datetime, timedelta
from pathlib import Path
from shutil import which
from zoneinfo import ZoneInfo

from playwright.sync_api import sync_playwright

root = f"http://127.0.0.1:{int(sys.argv[1])}/"
base = root + "demo/"
axe = (
    Path(__file__).resolve().parents[2]
    / ".local/assurance/node_modules/axe-core/axe.min.js"
).read_text()
failures = []


def check(page):
    assert "17025" not in page.locator("body").inner_text()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), page.url
    page.evaluate(axe)
    issues = page.evaluate(
        """async()=> (await axe.run(document,{runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa']}})).violations.map(v=>[v.id,v.nodes.slice(0,3).map(n=>n.target)])"""
    )
    if issues:
        failures.append((page.url, issues))


def check_audit(page, label, landing):
    url = base + "audit-trail/"
    assert (
        page.locator("[data-section=audit_trail]")
        .first.get_attribute("href")
        .endswith("audit-trail/")
    )
    page.goto(url)
    assert page.locator("h1").inner_text() == "Audit Trail"
    assert page.locator(".auditItem").count() > 0
    check(page)
    page.locator(".auditTabs").get_by_text("Integrity alerts").click()
    assert page.locator(".auditList .empty").count() == 1
    if label in ("Supervisor", "Analyst"):
        page.locator(".auditTabs").get_by_text("Result history").click()
        assert page.locator(".auditList .empty").count() == 1
    else:
        assert page.request.get(url + "?tab=results").status == 403
    page.goto(url + "?start=2099-01-01")
    assert page.locator(".auditFilters .errorlist").count() == 1
    page.goto(base + landing)


def check_quality_reviews(page, label, landing):
    url = base + "quality-reviews/"
    assert (
        page.locator("[data-section=iso_register]")
        .first.get_attribute("href")
        .endswith("quality-reviews/")
    )
    page.goto(base + "iso-17025/?clause=7.11")
    page.wait_for_url(url + "?topic=7.11")
    assert page.locator(".isoRow h2").inner_text() == "Data and systems"
    page.goto(url)
    assert page.locator("h1").inner_text() == "Quality Reviews"
    assert page.locator(".isoRow").count() == (1 if label == "ICT" else 29)
    check(page)
    if label == "ICT":
        assert page.request.get(url + "?topic=7.3").status == 403
    else:
        page.select_option("[name=section]", "7")
        page.click(".catalogueSearch button")
        assert page.locator(".isoRow").count() == 11
    with page.expect_download() as event:
        page.get_by_text("Download checklist").click()
    assert event.value.path().read_bytes().startswith(b"PK")
    assert event.value.suggested_filename == "Quality-Reviews.xlsx"
    page.get_by_role("link", name="View topic · Data and systems").click()
    check(page)
    if label in ("Supervisor", "ICT"):
        page.click(".isoAssessment button")
        page.wait_for_selector("#errors")
        check(page)
    else:
        assert page.locator(".isoAssessment").count() == 0
    if label == "Analyst":
        page.goto(url + "?topic=7.6")
        page.locator('.isoRow a[href$="work-analysis/"]').click()
        page.wait_for_selector("#id_uncertainty")
        page.locator(".isoLinks").get_by_text("Measurement uncertainty").click()
        page.wait_for_url(url + "?topic=7.6")
    page.goto(base + landing)


def check_notifications(page, label, landing):
    bell = page.locator("#notificationBell[data-unread]")
    bell.wait_for()
    count_url = root.rstrip("/") + bell.get_attribute("data-count-url")
    count = page.request.get(count_url)
    assert count.status == 200 and "no-store" in count.headers["cache-control"]
    assert "afa_tour=" not in count.headers.get("set-cookie", "")
    total = int(bell.get_attribute("data-unread"))
    assert total > 0 and count.json() == {"unread": total}
    assert page.request.get(count_url.split("?")[0] + "?context=0").status == 403
    bell.click()
    page.wait_for_selector("#inboxTotal")
    assert page.locator(".inboxItem.newItem").count() == total
    check(page)
    ready = page.locator(".inboxItem", has_text="report ready")
    if label == "ICT":
        assert not ready.count()
        page.locator(".inboxItem", has_text="Staff access expires").first.locator(
            "[value=open]"
        ).click()
        page.wait_for_url(base + "ict/#access-*")
    else:
        assert "Staff access expires" not in page.locator("main").inner_text()
        ready.first.locator("[value=open]").click()
        page.wait_for_selector(".activityReport")
    bell.click()
    assert page.locator("#inboxTotal").get_attribute("data-unread") == str(total - 1)
    page.locator(".newItem [value=read]").first.click()
    assert page.request.get(count_url).json() == {"unread": total - 2}
    if total > 2:
        page.click("button[value=all]")
    page.click('a[href="?tab=unread"]')
    page.get_by_text("All caught up", exact=True).wait_for()
    assert page.locator(".bellBadge").is_hidden()
    check(page)
    page.click('a[href="?tab=attention"]')
    assert page.locator(".newItem").count() == 0
    page.goto(base + landing)
    assert bell.get_attribute("data-unread") == "0"


def check_registers(page, label):
    if label not in ("Analyst", "Supervisor"):
        for key in ("equipment/", "equipment/download/", "all/download/"):
            assert page.request.get(base + "forms/" + key).status == 403
        for key in (
            "",
            "samples/",
            "equipment/",
            "stock/",
            "movements/",
            "calibration/",
            "documents/",
            "equipment/new/",
        ):
            assert page.request.get(base + "registers/" + key).status == 403
        return
    if label == "Analyst":
        page.click('[data-act="menu"]')
        page.locator('.rail [data-section="samples"]').click()
        page.wait_for_url(base + "registers/samples/")
        check(page)
    for key in (
        "equipment",
        "calibration",
        "stock",
        "movements",
        "documents",
        "register_guide",
    ):
        if page.locator('[data-act="menu"]').is_visible():
            page.click('[data-act="menu"]')
        page.locator('.rail [data-section="' + key + '"]').click()
        check(page)
        if key == "register_guide":
            assert (
                page.locator(".registerGuide").first.locator(":scope > div").count()
                == 21
            )
            assert page.request.get(base + "registers/references/").status == 403
            page.locator('a[href$="/forms/references/"]').click()
            assert page.locator("#id_source option").count() == 23
            assert page.locator("#id_source").is_enabled()
            check(page)
            continue
        page.wait_for_selector(".catalogueSearch")
        if key == "stock":
            page.select_option("select[name=category]", "low")
            page.click(".catalogueSearch button")
            page.wait_for_selector("text=No matching records")
        page.click(".entryLink")
        page.wait_for_selector(".draftForm .primary")
        assert page.locator(".draftForm fieldset").is_enabled()
        check(page)
        assert page.request.post(page.url).status in (403, 405)
        page.click(".draftForm .primary")
        page.wait_for_selector("#errors")
        assert page.locator(".draftRow").count() == 0
    if label == "Supervisor":
        assert page.request.get(base + "registers/samples/").status == 403


def check_work(page, label):
    if label in ("Director", "ICT"):
        assert page.request.get(base + "registers/disposal/").status == 403
        assert page.request.get(base + "work/").status == 403
        return
    page.goto(base + "registers/disposal/")
    assert page.locator("h1").inner_text() == "Sample disposal"
    assert page.locator("body").get_attribute("data-mode") == "staff"
    assert page.locator("script[src$='explore.js']").count() == 0
    assert page.locator("#id_period-days").get_attribute("min") == "1"
    check(page)
    page.click("button[value=rule]")
    page.wait_for_selector("#period-errors")
    check(page)
    page.goto(base + "work/")
    check(page)
    links = page.locator(".stageCards a").evaluate_all(
        "(nodes)=>nodes.map(node=>node.href)"
    )
    assert len(links) == 9
    assert links[-1].endswith("/work-disposal/")
    assert links[0].endswith("/work-sampling/") and links[1].endswith("/work-receipt/")
    assert page.request.get(base + "forms/work-request/").status == 404
    for link in links:
        page.goto(link)
        page.wait_for_selector(".draftForm fieldset:enabled")
        assert page.locator("h1").inner_text()
        check(page)
    page.get_by_text("Start sampling", exact=True).click()
    assert page.url.endswith("/work/?case=new")
    assert page.locator("h1").inner_text() == "Sampling"
    assert page.locator("#id_identifier").is_enabled()
    assert page.locator("#id_collected").get_attribute("max")
    assert page.locator("#id_service").is_enabled()
    assert page.locator("#id_reference").count() == 0
    assert page.locator(".workProgress li").count() == 7
    assert "Receipt" in page.locator(".workProgress li").nth(1).inner_text()
    check(page)
    page.click(".practiceForm .primary")
    page.wait_for_selector("#errors")
    assert page.url.endswith("/work/?case=new")
    assert page.locator(".workCase").count() == 0
    assert page.request.get(base + "work/?case=unknown").status == 404
    page.goto(base + "work/")


with sync_playwright() as p:
    browser = p.chromium.launch(
        executable_path=which("chromium") if "--system" in sys.argv else None
    )
    for label, landing, width in [
        ("Analyst", "home/", 390),
        ("Director", "insights/", 1280),
        ("Supervisor", "home/", 768),
        ("ICT", "ict/", 360),
    ]:
        page = browser.new_page(viewport={"width": width, "height": 900})
        page.set_default_timeout(6000)
        page.on("pageerror", lambda e: failures.append(str(e)))
        if label == "Director":
            page.goto(root)
            page.get_by_role("link", name="Demo sign in").click()
            page.wait_for_url(base)
        else:
            page.goto(base)
        check(page)
        page.locator(".demoChoice", has_text=label).click()
        page.click(".demoLogin .primary")
        page.wait_for_url(base + landing)
        check(page)
        page.click("#themeToggle")
        check(page)
        check_notifications(page, label, landing)
        check_audit(page, label, landing)
        check_quality_reviews(page, label, landing)
        if label in ("Analyst", "Supervisor"):
            assert page.locator(".journey h2").inner_text() == "Laboratory Workflow"
            assert (
                page.locator(".stages a").last.inner_text().strip() == "Sample disposal"
            )
            page.locator(".stages a").last.click()
            page.wait_for_url(base + "workflow/#sample-disposal")
            assert (
                page.locator(".labFlow li")
                .last.inner_text()
                .startswith("7. Sample disposal")
            )
            page.go_back()
            assert page.locator(".stages a").count() == 7
            assert page.locator(".stages a").nth(1).inner_text().strip() == "Receipt"
            assert page.locator(".stages a").first.inner_text().strip() == "Sampling"
            page.locator(".stages a", has_text="Analysis").click()
            page.wait_for_url(base + "workflow/#analysis")
            assert page.locator(".labFlow li").count() == 7
            stage = "Analysis" if label == "Analyst" else "Acceptance"
            assert stage in page.locator(".ownStep h2").inner_text()
            check(page)
            if label == "Analyst":
                page.locator(".ownStep a").click()
                page.wait_for_url(base + "worksheets/")
                page.click('[data-act="menu"]')
                page.locator('.rail [data-section="home"]').click()
                page.wait_for_url(base + "home/")
                heading = page.locator("h1")
                assert heading.is_visible()
                assert heading.inner_text() == "Analyst Overview"
        else:
            assert page.request.get(base + "workflow/").status == 403
        check_work(page, label)
        check_registers(page, label)
        if label == "ICT":
            assert page.request.get(base + "insights/?format=csv").status == 403
            assert page.request.get(base + "scheduled/?report=1").status == 403
            page.get_by_role("button", name="Retry missing reports").click()
            page.get_by_text("Created 0 missing reports.", exact=False).wait_for()
        else:
            assert page.request.get(base + "ict/").status == 403
            page.goto(base + "insights/")
            check(page)
            today = datetime.now(ZoneInfo("Africa/Nairobi")).date()
            for field in ("start", "end"):
                assert page.get_attribute("#id_" + field, "max") == today.isoformat()
                assert (
                    page.request.get(
                        base
                        + "insights/?"
                        + field
                        + "="
                        + str(today + timedelta(days=1))
                    ).status
                    == 400
                )
            assert page.locator(".biGrid .biLine").count() == 15
            page.click(".metricPicker summary")
            check(page)
            page.click("#clearMetrics")
            assert page.locator(".biFilter .primary").is_disabled()
            page.check("input[name=metric][value=issued]")
            page.click(".biFilter .primary")
            assert page.locator(".biGrid .biLine").count() == 1
            assert (
                page.locator(".biGrid .biLine span").inner_text()
                == "Certificates issued"
            )
            page.click(".metricPicker summary")
            page.check("input[name=metric][value=received]")
            page.click(".biFilter .primary")
            labels = ["Samples received", "Certificates issued"]
            assert page.locator(".biGrid .biLine span").all_text_contents() == labels
            assert page.locator("input[name=metric]:checked").count() == 2
            link = page.locator(".biTitle a", has_text="CSV").evaluate("a => a.href")
            response = page.request.get(link)
            assert response.status == 200
            rows = list(csv.reader(io.StringIO(response.body().decode())))
            assert [row[-2] for row in rows[1:3]] == labels
            assert rows[4] == ["Period", *labels]
            page.click(".metricPicker summary")
            page.click("#selectMetrics")
            page.click(".biFilter .primary")
            assert page.locator(".biGrid .biLine").count() == 15
            assert (
                page.request.get(base + "insights/?start=bad&format=csv").status == 400
            )
            assert (
                page.request.get(base + "insights/?format=pdf")
                .body()
                .startswith(b"%PDF")
            )
            page.goto(base + "scheduled/")
            check(page)
            assert page.locator("tbody tr:visible").count() >= 6
            page.select_option("select[name=kind]", "annual")
            page.click(".tools button")
            assert page.locator("tbody tr:visible").count() >= 1
            page.locator(".viewReport").first.click()
            page.wait_for_selector(".activityReport")
            assert page.locator("h1").inner_text() == "Annual activity report"
            assert page.locator(".reportMeasures .biLine").count() in (14, 15)
            assert "No eligible records" in page.locator(".reportMeasures").inner_text()
            check(page)
            page.click("#themeToggle")
            check(page)
            assert (
                page.request.get(page.url.replace("kind=annual", "kind=daily")).status
                == 404
            )
            for ext in ("csv", "pdf"):
                with page.expect_download() as event:
                    page.locator(
                        ".activityReport .actions a", has_text=ext.upper()
                    ).click()
                body = event.value.path().read_bytes()
                if ext == "pdf":
                    assert body.startswith(b"%PDF")
                else:
                    assert b"@afa.go.ke" not in body
                    rows = list(csv.reader(io.StringIO(body.decode())))
                    assert len(rows) > 10 and rows[1][0] == "DEMO ONLY"
            page.get_by_text("Back to scheduled reports").click()
            assert page.input_value("select[name=kind]") == "annual"
            for ext in ("csv", "pdf"):
                with page.expect_download():
                    page.locator("td a", has_text=ext.upper()).first.click()
        page.click(".signout button")
        page.wait_for_url(base)
        assert page.request.get(base + landing, max_redirects=0).status == 302
        print(label, "role, layout and session checks passed", flush=True)
        page.close()
    browser.close()
if failures:
    raise SystemExit(str(failures))
