from decimal import Decimal

import pytest

from app.money import (
    MoneyError,
    format_inr,
    line_total_paise,
    qty_label,
    rupees_to_paise,
    units_to_milli,
)


def test_rupees_to_paise_is_exact_and_rounds_half_up():
    assert rupees_to_paise("12.34") == 1234
    assert rupees_to_paise("12.345") == 1235
    assert rupees_to_paise("0.005") == 1
    assert rupees_to_paise(Decimal("999999.99")) == 99999999


def test_negative_money_is_rejected():
    with pytest.raises(MoneyError):
        rupees_to_paise("-1")


def test_quantities_use_integer_milli_units():
    assert units_to_milli(1) == 1000
    assert units_to_milli("2.5") == 2500
    assert units_to_milli("0.001") == 1
    assert units_to_milli("0.0004") == 0


def test_line_total_rounds_half_up_at_the_paise():
    # 9.99 x 1.5 kg = 14.985 rupees -> 1499 paise
    assert line_total_paise(999, 1500) == 1499
    # 0.01 x 0.5 = 0.005 rupees -> 1 paise
    assert line_total_paise(1, 500) == 1
    # 62.00 x 2 kg = 124.00
    assert line_total_paise(6200, 2000) == 12400


def test_format_inr_uses_indian_grouping():
    assert format_inr(0) == "₹0.00"
    assert format_inr(15200) == "₹152.00"
    assert format_inr(12345650) == "₹1,23,456.50"
    assert format_inr(-12345650) == "-₹1,23,456.50"
    assert format_inr(15200, symbol=False) == "Rs 152.00"


def test_qty_label_trims_trailing_zeroes():
    assert qty_label(2000, "kg") == "2 kg"
    assert qty_label(500, "kg") == "0.5 kg"
    assert qty_label(1000, "packet") == "1 packet"
