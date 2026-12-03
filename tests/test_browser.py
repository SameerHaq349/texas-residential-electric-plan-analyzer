"""The real headless browser against pages served from this machine: no network needed.

Needs the one-time setup `playwright install chromium`.
"""

import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from pipeline.browser import NoLabelOnPageError, pdf_from_page
from pipeline.quotes import pdf_text
from tests.test_quotes import text_pdf

LABEL_PDF = text_pdf("Electricity Facts Label fetched by the page")
LABEL_TEXT = "Electricity Facts Label. Energy Charge 5.3117 cents per kWh. " + "Base Charge 0 dollars per month. " * 10

PAGES: dict[str, tuple[str, bytes]] = {
    # Like Octopus: the page is the label.
    "/label": ("text/html", f"<html><body><h1>EFL</h1><p>{LABEL_TEXT}</p></body></html>".encode()),
    # Like Express, Veteran and TriEagle: the page fetches the PDF with JavaScript.
    "/viewer": ("text/html", b"<html><body><script>fetch('/label.pdf').then(r => r.blob())</script></body></html>"),
    "/label.pdf": ("application/pdf", LABEL_PDF),
    "/blank": ("text/html", b"<html><body></body></html>"),
}


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        content_type, body = PAGES.get(self.path, ("text/plain", b""))
        self.send_response(200 if self.path in PAGES else 404)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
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


def test_page_that_is_the_label_is_printed_to_pdf(site):
    pdf = pdf_from_page(site + "/label")
    assert pdf.startswith(b"%PDF")
    assert "Energy Charge 5.3117 cents per kWh" in " ".join(pdf_text(pdf).split())


def test_pdf_that_the_page_loads_is_taken_as_it_is(site):
    assert pdf_from_page(site + "/viewer") == LABEL_PDF


def test_page_with_nothing_on_it_is_not_a_label(site):
    with pytest.raises(NoLabelOnPageError, match="almost no text"):
        pdf_from_page(site + "/blank")
