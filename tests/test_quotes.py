import io

import pytest
from pypdf import PdfReader, PdfWriter

from models import (
    AutoPayRule, BillCredit, BillCreditTier, EnergyChargeTier, ExtractedPlan, MinUsageFee,
    ProcessingFee, ProcessingFeeType, TDUValuesSource, TermWideTransaction, ValidationValues,
)
from pipeline.quotes import check_quotes, numbers_in, pdf_text, quote_on_label

LABEL = """
Electricity Facts Label (EFL). Energy Charge 15.5¢ per kWh. Base Charge $0.00 per billing cycle.
Oncor Delivery Charges: $4.06 per billing cycle and 6.8673¢ per kWh, passed through without markup.
A $125.00 bill credit applies when usage is at least 1,000 kWh in a billing cycle.
Minimum Usage Fee: $4.99 for billing cycles with usage less than 400 kWh.
Average price per kWh: 500 kWh 23.2¢, 1,000 kWh 10.3¢, 2,000 kWh 16.5¢. Contract term 12 months.
Early termination fee $150. This is a fixed rate product. See Terms of Service for more details.
"""
CREDIT_QUOTE = "A $125.00 bill credit applies when usage is at least 1,000 kWh in a billing cycle."
MIN_FEE_QUOTE = "Minimum Usage Fee: $4.99 for billing cycles with usage less than 400 kWh."


def plan(**rules) -> ExtractedPlan:
    return ExtractedPlan(
        base_charge_dollars=0.0, tdu_values_source=TDUValuesSource.OMITTED,
        energy_charge_tiers=[EnergyChargeTier(from_kwh=0, rate_cents=15.5)],
        printed_prices=ValidationValues(), **rules,
    )


def credit(kwh: int, dollars: float, quote: str | None) -> BillCredit:
    return BillCredit(additive=True, bill_credit_tiers=[
        BillCreditTier(from_kwh=kwh, cred_amt_dollars=dollars, source_quote=quote)])


def test_numbers_in_reads_commas_dollars_and_percents():
    assert numbers_in("$125.00 when usage is at least 1,000 kWh, or 2% of .5") == {125.0, 1000.0, 2.0, 0.5}


def test_quote_found_despite_spacing_and_punctuation():
    assert quote_on_label("a $125.00 bill credit applies  when usage is at least 1,000 kWh", LABEL)


def test_quote_found_when_the_pdf_text_is_in_a_different_order():
    # Table cells often come out of the PDF in another order than a person reads them.
    assert quote_on_label("usage less than 400 kWh: Minimum Usage Fee $4.99", LABEL)


def test_quote_not_found_when_its_number_is_not_on_the_label():
    assert not quote_on_label("A $150.00 bill credit applies when usage is at least 800 kWh", LABEL)


def test_quote_not_found_when_its_words_are_not_on_the_label():
    assert not quote_on_label("Credit card processing surcharge of 12 percent per transaction", LABEL)


def test_plan_with_no_checked_rules_has_no_problems_even_if_the_pdf_is_unreadable():
    assert check_quotes(plan(), "") == []


def test_rules_backed_by_the_label_pass():
    p = plan(bill_credit=credit(1000, 125.0, CREDIT_QUOTE),
             min_usage_fee=MinUsageFee(up_to_kwh=400, fee_dollars=4.99, source_quote=MIN_FEE_QUOTE))
    assert check_quotes(p, LABEL) == []


@pytest.mark.parametrize("wording, from_kwh", [
    ("when usage exceeds 999 kWh", 1000),          # normalised to an inclusive minimum
    ("when usage is greater than 1,000 kWh", 1001),
])
def test_threshold_one_above_the_printed_number_is_accepted(wording, from_kwh):
    quote = f"A $100 bill credit applies {wording}"
    assert check_quotes(plan(bill_credit=credit(from_kwh, 100.0, quote)), quote + " " + LABEL) == []


def test_wrong_credit_threshold_is_flagged():
    # The price check passes this one: 600 and 1,000 give the same prices at 500 / 1,000 / 2,000.
    problems = check_quotes(plan(bill_credit=credit(600, 125.0, CREDIT_QUOTE)), LABEL)
    assert len(problems) == 1 and "600 is not in its quote" in problems[0]


def test_invented_processing_fee_is_flagged():
    fee = ProcessingFee(type=ProcessingFeeType.PERCENT, value=2.0,
                        source_quote="Credit Card Processing Fee: 2% per transaction")
    problems = check_quotes(plan(processing_fee=fee), LABEL)
    assert len(problems) == 1 and "quote not found on the label" in problems[0]


def test_invented_claim_required_credit_is_flagged():
    t = TermWideTransaction(amount_dollars=-100.0, months_passed=0, claim_required=True,
                            source_quote="Receive a $100 reward when you redeem your welcome offer")
    problems = check_quotes(plan(term_wide_transaction=[t]), LABEL)
    assert len(problems) == 1 and "quote not found on the label" in problems[0]


def test_one_time_amount_that_differs_from_its_quote_is_flagged():
    quote = "One-time bundle fee of $49.99 charged on your first bill"
    t = TermWideTransaction(amount_dollars=99.98, months_passed=0, claim_required=False,
                            label_spread_months=24, source_quote=quote)
    problems = check_quotes(plan(term_wide_transaction=[t]), quote + " " + LABEL)
    assert len(problems) == 1 and "99.98 is not in its quote" in problems[0]


def test_autopay_rule_checks_the_amount_without_its_sign():
    quote = "$5.00 autopay discount per billing cycle"
    rule = AutoPayRule(autopay_enabled=True, bill_impact=-5.0, source_quote=quote)
    assert check_quotes(plan(autopay_rules=[rule]), quote + " " + LABEL) == []


def test_rule_without_a_quote_is_flagged():
    problems = check_quotes(plan(bill_credit=credit(1000, 125.0, None)), LABEL)
    assert len(problems) == 1 and "no source quote" in problems[0]


def test_unreadable_pdf_is_flagged_when_there_are_rules_to_check():
    problems = check_quotes(plan(bill_credit=credit(1000, 125.0, CREDIT_QUOTE)), "")
    assert problems == ["PDF text not readable; quotes could not be checked against the label"]


def test_pdf_text_of_something_that_is_not_a_pdf_is_empty():
    assert pdf_text(b"not a pdf") == ""


def text_pdf(text: str) -> bytes:
    """A real one-page PDF with `text` on it (plain letters, digits and spaces only)."""
    stream = f"BT /F1 10 Tf 40 740 Td ({text}) Tj ET".encode()
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n%s\nendstream" % (len(stream), stream),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    pdf, offsets = b"%PDF-1.4\n", []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(pdf))
        pdf += b"%d 0 obj\n%s\nendobj\n" % (number, body)
    xref = len(pdf)
    pdf += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    pdf += b"".join(b"%010d 00000 n \n" % offset for offset in offsets)
    pdf += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, xref)
    return pdf


def test_pdf_text_reads_a_pdf():
    assert "Energy Charge 15 cents per kWh" in pdf_text(text_pdf("Energy Charge 15 cents per kWh"))


def test_pdf_text_reads_an_encrypted_pdf():
    # Direct Energy's labels are AES-encrypted with an empty password: they open for anyone, but
    # only if the cryptography package is installed.
    writer = PdfWriter(clone_from=PdfReader(io.BytesIO(text_pdf("Autopay credit of 5 dollars per bill"))))
    writer.encrypt(user_password="", owner_password="owner", algorithm="AES-256")
    out = io.BytesIO()
    writer.write(out)
    assert b"/Encrypt" in out.getvalue()
    assert "Autopay credit of 5 dollars per bill" in pdf_text(out.getvalue())
