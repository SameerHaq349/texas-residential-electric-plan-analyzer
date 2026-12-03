"""Step 2's fallback: get a label whose link is a web page, not a PDF.

Some providers link to a page that shows the label (Octopus) or that fetches the PDF with
JavaScript and displays it (Express, Veteran, TriEagle). A plain download of those links returns
HTML. This opens the link in a headless browser, as a visitor would, and takes the label from it.

One-time setup after installing requirements: `playwright install chromium`.
"""

import logging

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import Response, sync_playwright
from playwright.sync_api import TimeoutError as PlaywrightTimeout

from pipeline.quotes import MIN_READABLE_CHARS, pdf_text

log = logging.getLogger(__name__)

PAGE_TIMEOUT_MS = 60_000


class NoLabelOnPageError(Exception):
    pass


def pdf_from_page(url: str) -> bytes:
    """The label as a PDF, taken from the web page at `url`.

    1. If the page itself loads a PDF, that PDF is the label.
    2. Otherwise the page is the label: print it to PDF, as "Print > Save as PDF" would.

    Raises if the page gives neither. A printed page with almost no text on it (a page that never
    finished loading, or an empty viewer) is not a label and must not reach extraction.
    """
    loaded: list[bytes] = []

    def keep_if_pdf(response: Response) -> None:
        if "pdf" not in response.headers.get("content-type", "").lower():
            return
        try:
            body = response.body()
        except PlaywrightError:
            return  # e.g. the in-memory copy a page makes of a PDF it has already fetched
        if body.startswith(b"%PDF"):
            loaded.append(body)

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = browser.new_page()
            page.on("response", keep_if_pdf)
            try:
                page.goto(url, wait_until="networkidle", timeout=PAGE_TIMEOUT_MS)
            except PlaywrightTimeout:
                # Some pages never go quiet (chat widgets, trackers). Use what has loaded.
                log.warning("Page still busy after %ds: %s", PAGE_TIMEOUT_MS // 1000, url)
            if loaded:
                return loaded[0]
            printed = page.pdf(print_background=True)
        finally:
            browser.close()

    if len(pdf_text(printed).strip()) < MIN_READABLE_CHARS:
        raise NoLabelOnPageError("the page loaded no PDF and has almost no text when printed")
    return printed
