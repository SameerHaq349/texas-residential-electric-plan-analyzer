"""Reading the shopper's Smart Meter Texas report."""

import pytest

from api.usage import UsageFileError, read_usage_file
from daily_job.ptc import ONCOR
from models import BillingPeriod
from tests.usage_report import HEADER, OTHER_METER, PERIODS, report


def test_the_report_gives_the_utility_and_twelve_periods_in_date_order():
    utility, periods = read_usage_file(report(list(reversed(PERIODS))))  # newest first in the file
    assert utility == ONCOR
    assert periods == PERIODS


def test_a_meter_that_is_not_oncors_is_refused_and_the_message_says_oncor_only():
    with pytest.raises(UsageFileError, match="only covers homes served by Oncor"):
        read_usage_file(report(meter=OTHER_METER))


def test_a_file_that_is_not_the_report_is_refused():
    renamed_column = report(header=HEADER.replace("ESIID", "Meter"))
    for data in (b"", b"just some text", b"a,b,c\r\n1,2,3\r\n", b"\xff\xfe\x00\x00", renamed_column):
        with pytest.raises(UsageFileError, match="not a Smart Meter Texas"):
            read_usage_file(data)


def test_the_report_must_have_twelve_periods_back_to_back():
    with pytest.raises(UsageFileError, match="This one has 11"):
        read_usage_file(report(PERIODS[:11]))
    with pytest.raises(UsageFileError, match="This one has 13"):
        extra = BillingPeriod(start=PERIODS[-1].end, end=PERIODS[-1].end.replace(month=12), usage_kwh=700)
        read_usage_file(report(PERIODS + [extra]))
    with pytest.raises(UsageFileError, match="a gap or an overlap"):
        moved = PERIODS[5].model_copy(update={"start": PERIODS[5].start.replace(day=8)})
        read_usage_file(report(PERIODS[:5] + [moved] + PERIODS[6:]))


def test_two_meters_in_one_file_are_refused():
    both = report(PERIODS[:6]) + report(PERIODS[6:], meter="10443720007654321").split(b"\r\n", 1)[1]
    with pytest.raises(UsageFileError, match="more than one meter"):
        read_usage_file(both)


def test_a_value_that_cannot_be_read_is_refused():
    with pytest.raises(UsageFileError, match="cannot be read"):
        read_usage_file(report().replace(b"700.000", b"n/a"))
