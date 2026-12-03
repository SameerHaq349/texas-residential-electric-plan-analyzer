"""Checks the rules that the price check (step 5) cannot see.

The price check recomputes the label's printed prices at 500 / 1,000 / 2,000 kWh. Bill credits
(their threshold), minimum usage fees, processing fees, autopay rules and one-time amounts can be
wrong or invented without moving those three numbers. For each of those rules this module checks
that:

  1. the rule has a source_quote,
  2. the quote is really on the label (in the PDF's text), and
  3. the rule's numbers appear in the quote.

No LLM involved. A problem here flags the plan; it does not fail it (see validate.py).

Still not covered: a rule that is on the label but was not extracted at all, and a one-time amount
whose claim_required flag is wrong. The eval set (evals/) is the check for those.
"""

import io
import logging
import re

from pypdf import PdfReader

from models import ExtractedPlan

log = logging.getLogger(__name__)

MIN_READABLE_CHARS = 200   # less text than this means the PDF is a scan; quotes can't be checked
MIN_WORD_OVERLAP = 0.8     # when the quote isn't found whole (tables, garbled text)

NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?|\.\d+")
WORD = re.compile(r"[a-z]{3,}")


def pdf_text(pdf: bytes) -> str:
    """All the text pypdf can read from the PDF. Empty if it can't be read."""
    try:
        return "\n".join(page.extract_text() or "" for page in PdfReader(io.BytesIO(pdf)).pages)
    except Exception as e:
        log.warning("Could not read PDF text: %s", e)
        return ""


def numbers_in(text: str) -> set[float]:
    """Every number in the text: "1,000" -> 1000.0, "$4.99" -> 4.99, "2%" -> 2.0."""
    found: set[float] = set()
    for match in NUMBER.findall(text):
        try:
            found.add(float(match.replace(",", "")))
        except ValueError:
            pass
    return found


def _squash(text: str) -> str:
    """Lowercase letters and digits only, so spacing and punctuation differences don't matter."""
    return re.sub(r"[^a-z0-9]", "", text.lower())


def quote_on_label(quote: str, label_text: str) -> bool:
    """True if the quote is on the label.

    First tries the whole quote, ignoring spacing and punctuation. PDF text often comes out in a
    different order (tables) or with letters missing, so it falls back to: every number in the
    quote is on the label, and most of the quote's words are.
    """
    if _squash(quote) in _squash(label_text):
        return True
    if not numbers_in(quote) <= numbers_in(label_text):
        return False
    quote_words = set(WORD.findall(quote.lower()))
    if not quote_words:
        return True
    label_words = set(WORD.findall(label_text.lower()))
    return len(quote_words & label_words) / len(quote_words) >= MIN_WORD_OVERLAP


def _has(numbers: set[float], *accepted: float) -> bool:
    return any(abs(n - a) < 1e-6 for n in numbers for a in accepted)


def check_quotes(plan: ExtractedPlan, label_text: str) -> list[str]:
    """Returns the problems found; empty means every checked rule is backed by the label."""
    # (what the rule is, its quote, the values that must be in the quote)
    # A threshold n may be printed as n - 1: "exceeds 999" -> 1000, "greater than 1,000" -> 1001,
    # "399 kWh or less" -> up_to_kwh 400.
    rules: list[tuple[str, str | None, list[tuple[float, ...]]]] = []

    if plan.bill_credit is not None:
        for t in plan.bill_credit.bill_credit_tiers:
            rules.append((
                f"${t.cred_amt_dollars:g} bill credit at {t.from_kwh} kWh", t.source_quote,
                [(t.from_kwh, t.from_kwh - 1), (t.cred_amt_dollars,)],
            ))
    if plan.min_usage_fee is not None:
        f = plan.min_usage_fee
        rules.append((
            f"${f.fee_dollars:g} minimum usage fee below {f.up_to_kwh} kWh", f.source_quote,
            [(f.up_to_kwh, f.up_to_kwh - 1), (f.fee_dollars,)],
        ))
    if plan.processing_fee is not None:
        f = plan.processing_fee
        rules.append((f"processing fee of {f.value:g} ({f.type.value})", f.source_quote, [(f.value,)]))
    for r in plan.autopay_rules:
        rules.append((f"autopay amount of ${r.bill_impact:g}", r.source_quote, [(abs(r.bill_impact),)]))
    for t in plan.term_wide_transaction:
        rules.append((f"one-time amount of ${t.amount_dollars:g}", t.source_quote, [(abs(t.amount_dollars),)]))

    if not rules:
        return []

    readable = len(_squash(label_text)) >= MIN_READABLE_CHARS
    problems: list[str] = []
    if not readable:
        problems.append("PDF text not readable; quotes could not be checked against the label")

    for what, quote, values in rules:
        if not quote or not quote.strip():
            problems.append(f"{what}: no source quote")
            continue
        if readable and not quote_on_label(quote, label_text):
            problems.append(f"{what}: quote not found on the label: {quote!r}")
        quoted = numbers_in(quote)
        for accepted in values:
            if not _has(quoted, *accepted):
                problems.append(f"{what}: {accepted[0]:g} is not in its quote: {quote!r}")

    return problems
