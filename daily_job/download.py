"""Daily job, part 3: get each label (EFL) as a PDF.

Most links return the PDF directly. The rest are web pages, so they are opened in a headless
browser, which takes the label in whichever of these ways the page offers it:

1. the page loads a PDF in the background (Express, Veteran, TriEagle);
2. the page starts a file download (Tara, Amigo);
3. the page shows the label as a web page with no PDF at all (Octopus), so the page is printed to PDF.

The plain download names this project as the client. Several provider sites refuse the default
Python client name, and this form ("Mozilla/5.0" followed by who we are) is the usual one.

A failed download is tried once more, because timeouts, server errors and pages that print before
their content arrives are often gone on a second try. A link the site answers with a client error
(HTTP 4xx: refused, not found) is not tried again. A label that still cannot be had is a download
failure, and the plan goes to the review table.
"""

import time

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

import httpx
from playwright.sync_api import Browser, sync_playwright
from playwright.sync_api import Error as BrowserError

USER_AGENT = "Mozilla/5.0 (texas-residential-electric-plan-analyzer)"
DIRECT_TIMEOUT_SECONDS = 30
RETRY_DELAY_SECONDS = 2
BROWSER_TIMEOUT_MS = 45_000
QUIET_TIMEOUT_MS = 15_000


class DownloadError(Exception):
    """The label could not be downloaded. The message says why, in plain words.

    `try_again` is False when a second try cannot help: the site answered with a client error."""

    def __init__(self, message: str, try_again: bool = True):
        super().__init__(message)
        self.try_again = try_again


def is_pdf(body: bytes) -> bool:
    return b"%PDF-" in body[:1024]


def download_label(url: str, http: httpx.Client, browser: Browser) -> bytes:
    """The label behind `url` as PDF bytes. Raises DownloadError when it cannot be had."""
    try:
        return download_once(url, http, browser)
    except DownloadError as error:
        if not error.try_again:
            raise
    time.sleep(RETRY_DELAY_SECONDS)
    return download_once(url, http, browser)


def download_once(url: str, http: httpx.Client, browser: Browser) -> bytes:
    try:
        response = http.get(url)
    except httpx.HTTPError:
        # Could not connect the plain way (two sites use old encryption settings). Try the browser.
        return download_with_browser(url, browser)
    if is_pdf(response.content):
        return response.content
    if 400 <= response.status_code < 500:
        raise DownloadError(f"the site answered HTTP {response.status_code}", try_again=False)
    return download_with_browser(url, browser)


def download_with_browser(url: str, browser: Browser) -> bytes:
    context = browser.new_context(accept_downloads=True)
    try:
        page = context.new_page()
        pdf_responses = []
        downloads = []
        page.on("response", lambda r: pdf_responses.append(r) if "pdf" in r.headers.get("content-type", "") else None)
        page.on("download", lambda download: downloads.append(download))

        main_response = None
        try:
            main_response = page.goto(url, wait_until="load", timeout=BROWSER_TIMEOUT_MS)
        except BrowserError as error:
            if "Download is starting" not in str(error):
                raise DownloadError(f"the page did not load: {str(error).splitlines()[0]}") from error
            if not downloads:
                downloads.append(page.wait_for_event("download", timeout=BROWSER_TIMEOUT_MS))
        else:
            # Give the page time to fetch the PDF. Some pages never go quiet; use what has arrived.
            try:
                page.wait_for_load_state("networkidle", timeout=QUIET_TIMEOUT_MS)
            except BrowserError:
                pass

        # 1. A PDF the page loaded in the background.
        for response in pdf_responses:
            try:
                body = response.body()
            except BrowserError:
                continue  # the browser handed this one to its downloader; it is picked up below
            if is_pdf(body):
                return body

        # 2. A file the page downloaded.
        for download in downloads:
            body = Path(download.path()).read_bytes()
            if is_pdf(body):
                return body

        # 3. The label shown as a web page: print it to PDF.
        if main_response is None or not main_response.ok:
            status = main_response.status if main_response else 0
            raise DownloadError(f"the site answered HTTP {status or 'nothing'}", try_again=not 400 <= status < 500)
        if "electricity facts label" not in page.inner_text("body").lower():
            raise DownloadError("the link opens a web page that is not an Electricity Facts Label")
        return page.pdf(format="Letter", print_background=True)
    except BrowserError as error:
        raise DownloadError(f"the browser failed: {str(error).splitlines()[0]}") from error
    finally:
        context.close()


@contextmanager
def label_downloader() -> Iterator[Callable[[str], bytes]]:
    """Gives a function that downloads one label. One HTTP client and one browser serve the whole run."""
    http = httpx.Client(timeout=DIRECT_TIMEOUT_SECONDS, follow_redirects=True, headers={"User-Agent": USER_AGENT})
    with http, sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            yield lambda url: download_label(url, http, browser)
        finally:
            browser.close()
