"""The whole thing in a real browser: the built React page, served by the API, against the
throwaway test database.

Needs the page built first: `npm run build` in frontend/.
"""

import os
import socket
import threading
import time

import psycopg
import pytest
import uvicorn
from playwright.sync_api import sync_playwright

from api import UI_DIR, create_app
from pipeline.store import replace_plans
from tests.test_ranking import stored
from tests.test_usage import YEAR, smt, xlsx

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL not set")

SCRIPT_NAME = "<script>window.hacked = true</script>"


@pytest.fixture(scope="module")
def site():
    assert (UI_DIR / "index.html").is_file(), "Build the page first: run `npm run build` in frontend/"
    with psycopg.connect(URL) as conn:
        conn.execute("TRUNCATE plans, extraction_failures")
        conn.commit()
        replace_plans(conn, [
            stored("Cheap 12", rate_cents=9.0), stored("Dear 12", rate_cents=14.0),
            stored("Short 3", rate_cents=8.0, term=3), stored(SCRIPT_NAME, rate_cents=20.0),
        ], [])

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(create_app(URL, ui_dir=UI_DIR), host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    while not server.started:
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    thread.join()


@pytest.fixture
def page(site):
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page()
        page.problems = []  # anything the browser itself complains about
        page.on("pageerror", lambda e: page.problems.append(str(e)))
        page.on("console", lambda m: page.problems.append(m.text) if m.type == "error" else None)
        page.goto(site)
        yield page
        browser.close()


def submit(page, usage_file, start="2027-01-01", months="12"):
    page.set_input_files("#usage", usage_file)
    page.fill("#start", start)
    page.fill("#months", months)
    page.click("button[type=submit]")


def test_upload_rank_and_read_the_result(page, tmp_path):
    usage = tmp_path / "Smart_Meter_Texas_Export.csv"  # an Excel workbook under a .csv name, like the real export
    usage.write_bytes(xlsx())
    page.wait_for_selector("text=4 plans checked against their Electricity Facts Labels")

    with page.expect_request("**/api/rank") as sent:
        submit(page, usage)
    page.wait_for_selector("text=Plans ranked by what you would pay")

    assert sent.value.method == "POST"
    assert "multipart/form-data" in sent.value.headers["content-type"]
    assert "12 bills from Jan 1, 2027, using 13,495 kWh" in page.inner_text("body")

    rows = page.locator("table").first.locator(":scope > tbody > tr")
    assert rows.count() == 3
    cheapest = rows.nth(0).inner_text()
    # 13,495 kWh in the sample year: 12 x $4.06 + 13,495 x (9 + 6.8673)¢
    assert "Cheap 12" in cheapest and "$2,190.01" in cheapest and "cheapest" in cheapest
    assert "Dear 12" in rows.nth(1).inner_text() and "+$674.75" in rows.nth(1).inner_text()

    # A plan name from the public export that looks like HTML is shown, not run.
    assert SCRIPT_NAME in rows.nth(2).inner_text()
    assert page.evaluate("window.hacked") is None

    rows.nth(0).locator("summary").click()
    details = rows.nth(0).locator("details").inner_text()
    assert "Jan 20 to Feb 17, 2026" in details and "1,105" in details
    assert "Energy charge: 9¢ per kWh" in details

    assert "Plans shorter than 12 months" in page.inner_text("body")
    assert page.problems == []


def test_a_file_that_is_not_a_usage_export_is_explained_on_the_form(page, tmp_path):
    usage = tmp_path / "usage.csv"
    usage.write_text(smt(YEAR[:11]))
    submit(page, usage)
    page.wait_for_selector("[role=alert]")
    assert "The file has 11 billing periods; 12 are needed" in page.inner_text("[role=alert]")
    assert page.is_visible("text=Rank plans")


def test_going_back_keeps_the_file_and_allows_a_new_timeframe(page, tmp_path):
    usage = tmp_path / "usage.xlsx"
    usage.write_bytes(xlsx())
    submit(page, usage)
    page.wait_for_selector("text=Plans ranked by what you would pay")
    page.click("text=Change usage or timeframe")
    assert page.is_visible("text=Using usage.xlsx")
    page.fill("#months", "3")
    page.click("button[type=submit]")
    page.wait_for_selector("text=3 bills from Jan 1, 2027")
    assert page.locator("table").first.locator(":scope > tbody > tr").count() == 4  # the 3-month plan now qualifies
