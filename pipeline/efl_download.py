"""Step 2 of the daily job: download each plan's EFL PDF."""

import logging
import ssl
import time
from pathlib import Path

import requests
from pydantic import BaseModel
from requests.adapters import HTTPAdapter

from pipeline.browser import pdf_from_page
from pipeline.failures import PlanFailure
from pipeline.ptc import PtcPlan

log = logging.getLogger(__name__)

# Some provider sites reject the default python-requests user agent.
HEADERS = {"User-Agent": "Mozilla/5.0 (texas-residential-electric-plan-analyzer)"}
TIMEOUT_SECONDS = 30
ATTEMPTS = 2  # one retry, for timeouts and server errors only
RETRY_DELAY_SECONDS = 2


class DownloadedEfl(BaseModel):
    plan: PtcPlan
    pdf: bytes


class NotAPdfError(Exception):
    pass


LEGACY_TLS_ERROR = "UNSAFE_LEGACY_RENEGOTIATION_DISABLED"


class _LegacyTlsAdapter(HTTPAdapter):
    """Lets us talk to servers that only support the old TLS renegotiation handshake, which
    current OpenSSL refuses by default (webs.amigoenergy.com, webs.taraenergy.com). The server's
    certificate is still verified."""

    def init_poolmanager(self, *args, **kwargs):
        context = ssl.create_default_context()
        context.options |= ssl.OP_LEGACY_SERVER_CONNECT
        kwargs["ssl_context"] = context
        return super().init_poolmanager(*args, **kwargs)


def _legacy_tls_session() -> requests.Session:
    session = requests.Session()
    session.mount("https://", _LegacyTlsAdapter())
    return session


def _get(session: requests.Session, url: str) -> requests.Response:
    try:
        return session.get(url, headers=HEADERS, timeout=TIMEOUT_SECONDS)
    except requests.exceptions.SSLError as e:
        if LEGACY_TLS_ERROR not in str(e):
            raise
        # Only for a server that failed in exactly this way; everything else stays strict.
        return _legacy_tls_session().get(url, headers=HEADERS, timeout=TIMEOUT_SECONDS)


def fetch_pdf(session: requests.Session, url: str) -> bytes:
    """Download one EFL. Raises if it fails or the response isn't a PDF."""
    for attempt in range(1, ATTEMPTS + 1):
        try:
            response = _get(session, url)
            response.raise_for_status()
            break
        except (requests.Timeout, requests.ConnectionError) as e:
            retryable = True
            error: Exception = e
        except requests.HTTPError as e:
            retryable = e.response is not None and e.response.status_code >= 500
            error = e
        if not retryable or attempt == ATTEMPTS:
            raise error
        time.sleep(RETRY_DELAY_SECONDS)

    # Don't trust the URL or the Content-Type: some links lead to an HTML viewer page.
    if not response.content.startswith(b"%PDF"):
        content_type = response.headers.get("Content-Type", "unknown")
        raise NotAPdfError(f"response is not a PDF (Content-Type: {content_type})")
    return response.content


def fetch_label(session: requests.Session, url: str) -> bytes:
    """One label as a PDF: a plain download, or through a browser when the link is a web page."""
    try:
        return fetch_pdf(session, url)
    except NotAPdfError as not_a_pdf:
        # A page occasionally prints blank because its content had not arrived yet, so the
        # browser gets the same single retry as the plain download.
        for attempt in range(1, ATTEMPTS + 1):
            try:
                return pdf_from_page(url)
            except Exception as e:
                if attempt == ATTEMPTS:
                    first_line = (str(e).splitlines() or [""])[0]  # browser errors carry a long call log
                    raise NotAPdfError(
                        f"{not_a_pdf}; opening it in a browser also failed: {type(e).__name__}: {first_line}"
                    ) from e
                time.sleep(RETRY_DELAY_SECONDS)
        raise AssertionError("unreachable")


def download_efls(
    plans: list[PtcPlan],
    session: requests.Session | None = None,
    save_dir: Path | None = None,
) -> tuple[list[DownloadedEfl], list[PlanFailure]]:
    """Download every plan's EFL. A failure for one plan never stops the others.

    save_dir: optionally write each PDF to disk so failures can be inspected later.
    """
    session = session or requests.Session()
    downloaded: list[DownloadedEfl] = []
    failures: list[PlanFailure] = []

    if save_dir:
        save_dir.mkdir(parents=True, exist_ok=True)

    for i, plan in enumerate(plans):
        try:
            pdf = fetch_label(session, plan.efl_url)
        except Exception as e:
            log.warning("EFL download failed for %s / %s: %s", plan.provider_name, plan.plan_name, e)
            failures.append(PlanFailure(plan=plan, step="download", reasons=[f"{type(e).__name__}: {e}"]))
            continue

        downloaded.append(DownloadedEfl(plan=plan, pdf=pdf))
        if save_dir:
            (save_dir / f"{i:04d}.pdf").write_bytes(pdf)

    log.info("EFL downloads: %d succeeded, %d failed", len(downloaded), len(failures))
    return downloaded, failures
