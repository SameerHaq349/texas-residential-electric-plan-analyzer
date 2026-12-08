"""Downloading labels, against a small web server started for the test.

The server imitates each way a provider's link behaves. The browser is the real headless Chromium,
because the browser's behaviour is the part worth testing.
"""

import threading
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

import daily_job.download
from daily_job.download import USER_AGENT, DownloadError, label_downloader

PDF = b"%PDF-1.4\n% a stand-in label\n%%EOF\n"
ATTACHMENT = {"Content-Disposition": 'attachment; filename="efl.pdf"'}

PAGES = {
    # path: (status, content type, body, extra headers)
    "/label.pdf": (200, "application/pdf", PDF, {}),
    "/page-that-loads-a-pdf": (200, "text/html", b"<script>fetch('/label.pdf')</script><p>Loading</p>", {}),
    "/only-a-browser-can-connect": (200, "application/octet-stream", PDF, ATTACHMENT),
    "/label-as-a-web-page": (200, "text/html", b"<h1>Electricity Facts Label (EFL)</h1><p>Energy Charge 9.5</p>", {}),
    "/some-other-page": (200, "text/html", b"<h1>Welcome to our home page</h1>", {}),
    "/refused": (403, "text/html", b"Forbidden", {}),
}
hits = Counter()
client_names = {}  # path -> the User-Agent of the last request for it


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        hits[self.path] += 1
        client_names[self.path] = self.headers.get("User-Agent", "")
        if self.path == "/fails-the-first-time" and hits[self.path] == 1:
            self.send_error(503)
            return
        if self.path == "/fails-the-first-time":
            self.path = "/label.pdf"
        if self.path == "/only-a-browser-can-connect" and "python-httpx" in self.headers.get("User-Agent", ""):
            self.connection.close()  # like the two sites whose encryption settings the plain download rejects
            return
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


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch):
    monkeypatch.setattr(daily_job.download, "RETRY_DELAY_SECONDS", 0)


@pytest.fixture(scope="module")
def download():
    with label_downloader() as download:
        yield download


def test_a_link_that_returns_a_pdf(site, download):
    assert download(site + "/label.pdf") == PDF


def test_the_plain_download_names_this_project(site, download):
    download(site + "/label.pdf")
    assert client_names["/label.pdf"] == USER_AGENT
    assert "texas-residential-electric-plan-analyzer" in USER_AGENT


def test_a_download_that_fails_once_is_tried_again(site, download):
    assert download(site + "/fails-the-first-time") == PDF


def test_a_page_that_loads_a_pdf_in_the_background(site, download):
    assert download(site + "/page-that-loads-a-pdf") == PDF


def test_a_link_only_the_browser_can_open_which_starts_a_download(site, download):
    assert download(site + "/only-a-browser-can-connect") == PDF


def test_a_label_shown_as_a_web_page_is_printed_to_pdf(site, download):
    pdf = download(site + "/label-as-a-web-page")
    assert pdf.startswith(b"%PDF-")
    assert pdf != PDF


def test_a_web_page_that_is_not_a_label_fails(site, download):
    with pytest.raises(DownloadError, match="not an Electricity Facts Label"):
        download(site + "/some-other-page")


def test_a_refused_link_fails_and_is_not_tried_again(site, download):
    with pytest.raises(DownloadError, match="HTTP 403"):
        download(site + "/refused")
    assert hits["/refused"] == 1


def test_a_missing_page_fails_and_is_not_tried_again(site, download):
    with pytest.raises(DownloadError, match="HTTP 404"):
        download(site + "/missing")
    assert hits["/missing"] == 1


def test_a_site_that_cannot_be_reached_fails(download):
    with pytest.raises(DownloadError, match="did not load"):
        download("http://127.0.0.1:9/label.pdf")
