"""Downloading labels, against a small web server started for the test.

The server imitates each way a provider's link behaves. The browser is the real headless Chromium,
because the browser's behaviour is the part worth testing.
"""

import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import httpx
import pytest
from playwright.sync_api import sync_playwright

from daily_job.download import DownloadError, download_label, download_with_browser, label_downloader

PDF = b"%PDF-1.4\n% a stand-in label\n%%EOF\n"

PAGES = {
    # path: (status, content type, body, extra headers)
    "/label.pdf": (200, "application/pdf", PDF, {}),
    "/page-that-loads-a-pdf": (200, "text/html", b"<script>fetch('/label.pdf')</script><p>Loading</p>", {}),
    "/starts-a-download": (200, "application/octet-stream", PDF, {"Content-Disposition": 'attachment; filename="efl.pdf"'}),
    "/label-as-a-web-page": (200, "text/html", b"<h1>Electricity Facts Label (EFL)</h1><p>Energy Charge 9.5 cents</p>", {}),
    "/some-other-page": (200, "text/html", b"<h1>Welcome to our home page</h1>", {}),
    "/refused": (403, "text/html", b"Forbidden", {}),
}  # fmt: skip


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        status, content_type, body, headers = PAGES.get(self.path, (404, "text/html", b"Not found", {}))
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        for name, value in headers.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


@pytest.fixture(scope="module")
def site():
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        yield browser
        browser.close()


@pytest.fixture
def http():
    with httpx.Client(follow_redirects=True) as client:
        yield client


def test_a_link_that_returns_a_pdf_needs_no_browser(site, http):
    assert download_label(site + "/label.pdf", http, browser=None) == PDF


def test_a_page_that_loads_a_pdf_in_the_background(site, http, browser):
    assert download_label(site + "/page-that-loads-a-pdf", http, browser) == PDF


def test_a_link_that_starts_a_download_in_the_browser(site, browser):
    assert download_with_browser(site + "/starts-a-download", browser) == PDF


def test_a_label_shown_as_a_web_page_is_printed_to_pdf(site, http, browser):
    pdf = download_label(site + "/label-as-a-web-page", http, browser)
    assert pdf.startswith(b"%PDF-")
    assert pdf != PDF


def test_a_web_page_that_is_not_a_label_fails(site, http, browser):
    with pytest.raises(DownloadError, match="not an Electricity Facts Label"):
        download_label(site + "/some-other-page", http, browser)


def test_a_refused_link_fails_without_trying_the_browser(site, http):
    with pytest.raises(DownloadError, match="refused"):
        download_label(site + "/refused", http, browser=None)


def test_a_missing_page_fails(site, http, browser):
    with pytest.raises(DownloadError, match="HTTP 404"):
        download_label(site + "/missing", http, browser)


def test_a_site_that_cannot_be_reached_fails(http, browser):
    with pytest.raises(DownloadError, match="did not load"):
        download_label("http://127.0.0.1:9/label.pdf", http, browser)


def test_label_downloader_gives_one_function_for_the_whole_run(site):
    with label_downloader() as download:
        assert download(site + "/label.pdf") == PDF
        assert download(site + "/page-that-loads-a-pdf") == PDF
