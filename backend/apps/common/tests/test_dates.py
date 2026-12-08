from datetime import date

from apps.common.dates import add_business_days, business_days_between, is_business_day

FRIDAY = date(2026, 11, 6)
SATURDAY = date(2026, 11, 7)
MONDAY = date(2026, 11, 9)
TUESDAY = date(2026, 11, 10)


def test_weekend_is_not_a_business_day():
    assert is_business_day(FRIDAY) and not is_business_day(SATURDAY)


def test_friday_plus_one_business_day_is_monday():
    assert add_business_days(FRIDAY, 1) == MONDAY
    assert add_business_days(SATURDAY, 1) == MONDAY


def test_business_days_between_skips_the_weekend():
    assert business_days_between(FRIDAY, TUESDAY) == 2
    assert business_days_between(FRIDAY, SATURDAY) == 0
    assert business_days_between(TUESDAY, TUESDAY) == 0
