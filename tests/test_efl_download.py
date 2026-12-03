import pytest
import requests

from models import ValidationValues
from pipeline import efl_download
from pipeline.efl_download import download_efls
from pipeline.ptc import PtcPlan

PDF = b"%PDF-1.7 fake label"


def plan(url: str) -> PtcPlan:
    return PtcPlan(
        provider_name="REP", plan_name=url, utility="ONCOR ELECTRIC DELIVERY COMPANY",
        term_months=12, renewable_percentage=None, efl_url=url, export_prices=ValidationValues(),
    )


class FakeResponse:
    def __init__(self, status: int, content: bytes, content_type: str = "application/pdf"):
        self.status_code = status
        self.content = content
        self.headers = {"Content-Type": content_type}

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"{self.status_code}", response=self)


class FakeSession:
    """Returns queued responses (or raises queued exceptions) per URL, in order."""

    def __init__(self, responses: dict[str, list]):
        self.responses = responses
        self.calls: dict[str, int] = {}

    def get(self, url, **kwargs):
        self.calls[url] = self.calls.get(url, 0) + 1
        result = self.responses[url].pop(0)
        if isinstance(result, Exception):
            raise result
        return result


@pytest.fixture(autouse=True)
def browser(monkeypatch):
    """Stands in for the headless browser. By default the page has no label on it; a test can
    set `browser.pages[url]` to the PDF the browser would get. `browser.opened` lists the URLs
    it was asked to open."""

    class FakeBrowser:
        pages: dict[str, bytes] = {}
        opened: list[str] = []
        blank_first: dict[str, int] = {}  # url -> how many times the page comes up blank first

        def pdf_from_page(self, url: str) -> bytes:
            self.opened.append(url)
            if url not in self.pages or self.opened.count(url) <= self.blank_first.get(url, 0):
                raise RuntimeError("no label on the page\nCall log:\n  - a long browser trace")
            return self.pages[url]

    fake = FakeBrowser()
    fake.pages, fake.opened, fake.blank_first = {}, [], {}
    monkeypatch.setattr(efl_download, "pdf_from_page", fake.pdf_from_page)
    return fake


def no_sleep(monkeypatch):
    monkeypatch.setattr(efl_download.time, "sleep", lambda _: None)


def test_success():
    session = FakeSession({"a": [FakeResponse(200, PDF)]})
    downloaded, failures = download_efls([plan("a")], session=session)
    assert downloaded[0].pdf == PDF
    assert failures == []


def test_link_to_a_web_page_is_opened_in_the_browser(browser):
    # Octopus, Express, Veteran and TriEagle link to a page that shows the label, not to a PDF.
    browser.pages["a"] = PDF
    session = FakeSession({"a": [FakeResponse(200, b"<html>viewer</html>", "text/html")]})
    downloaded, failures = download_efls([plan("a")], session=session)
    assert downloaded[0].pdf == PDF
    assert failures == []
    assert browser.opened == ["a"]


def test_page_that_comes_up_blank_once_is_opened_a_second_time(browser, monkeypatch):
    no_sleep(monkeypatch)
    browser.pages["a"], browser.blank_first["a"] = PDF, 1
    session = FakeSession({"a": [FakeResponse(200, b"<html>viewer</html>", "text/html")]})
    downloaded, failures = download_efls([plan("a")], session=session)
    assert downloaded[0].pdf == PDF and failures == []
    assert browser.opened == ["a", "a"]


def test_web_page_with_no_label_is_a_failure_that_names_both_attempts(browser, monkeypatch):
    no_sleep(monkeypatch)
    session = FakeSession({"a": [FakeResponse(200, b"<html>viewer</html>", "text/html")]})
    downloaded, failures = download_efls([plan("a")], session=session)
    assert downloaded == []
    assert browser.opened == ["a", "a"]  # tried twice, no more
    assert failures[0].step == "download"
    assert failures[0].reasons == [
        "NotAPdfError: response is not a PDF (Content-Type: text/html); "
        "opening it in a browser also failed: RuntimeError: no label on the page"
    ]


def test_browser_is_not_used_when_the_plain_download_works_or_fails_another_way(browser, monkeypatch):
    no_sleep(monkeypatch)
    session = FakeSession({
        "ok": [FakeResponse(200, PDF)], "gone": [FakeResponse(404, b"")],
        "slow": [requests.Timeout("timed out"), requests.Timeout("timed out")],
    })
    downloaded, failures = download_efls([plan("ok"), plan("gone"), plan("slow")], session=session)
    assert len(downloaded) == 1 and len(failures) == 2
    assert browser.opened == []


def test_one_failure_does_not_stop_the_rest():
    session = FakeSession({"a": [FakeResponse(404, b"")], "b": [FakeResponse(200, PDF)]})
    downloaded, failures = download_efls([plan("a"), plan("b")], session=session)
    assert [d.plan.efl_url for d in downloaded] == ["b"]
    assert [f.plan.efl_url for f in failures] == ["a"]


def test_retries_once_on_timeout(monkeypatch):
    no_sleep(monkeypatch)
    session = FakeSession({"a": [requests.Timeout(), FakeResponse(200, PDF)]})
    downloaded, _ = download_efls([plan("a")], session=session)
    assert len(downloaded) == 1
    assert session.calls["a"] == 2


def test_retries_once_on_server_error_then_gives_up(monkeypatch):
    no_sleep(monkeypatch)
    session = FakeSession({"a": [FakeResponse(503, b""), FakeResponse(503, b"")]})
    _, failures = download_efls([plan("a")], session=session)
    assert len(failures) == 1
    assert session.calls["a"] == 2


def test_no_retry_on_404():
    session = FakeSession({"a": [FakeResponse(404, b"")]})
    download_efls([plan("a")], session=session)
    assert session.calls["a"] == 1


def test_saves_pdfs_when_asked(tmp_path):
    session = FakeSession({"a": [FakeResponse(200, PDF)]})
    download_efls([plan("a")], session=session, save_dir=tmp_path / "efls")
    assert (tmp_path / "efls" / "0000.pdf").read_bytes() == PDF


def test_old_tls_handshake_is_retried_with_the_legacy_setting(monkeypatch):
    # webs.amigoenergy.com and webs.taraenergy.com fail this way with current OpenSSL.
    error = requests.exceptions.SSLError("[SSL: UNSAFE_LEGACY_RENEGOTIATION_DISABLED] unsafe legacy renegotiation disabled")
    legacy = FakeSession({"a": [FakeResponse(200, PDF)]})
    monkeypatch.setattr(efl_download, "_legacy_tls_session", lambda: legacy)

    downloaded, failures = download_efls([plan("a")], session=FakeSession({"a": [error]}))

    assert downloaded[0].pdf == PDF
    assert legacy.calls == {"a": 1}


def test_other_tls_errors_are_not_retried_with_the_legacy_setting(monkeypatch):
    no_sleep(monkeypatch)
    error = requests.exceptions.SSLError("certificate verify failed: self-signed certificate")
    legacy = FakeSession({"a": [FakeResponse(200, PDF)]})
    monkeypatch.setattr(efl_download, "_legacy_tls_session", lambda: legacy)

    downloaded, failures = download_efls([plan("a")], session=FakeSession({"a": [error, error]}))

    assert downloaded == []
    assert legacy.calls == {}
    assert "certificate verify failed" in failures[0].reasons[0]
