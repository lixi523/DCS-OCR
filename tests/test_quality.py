import pytest

from dcs_ocr.quality import PointState, check_numeric, parse_numeric_text, update_point_state


@pytest.mark.parametrize(("text", "separator", "expected"), [("125.6 ℃", ".", 125.6), ("−2.5", ".", -2.5), ("值 0,75 MPa", ",", 0.75)])
def test_parse_numeric_text(text, separator, expected):
    assert parse_numeric_text(text, separator) == expected


def test_parse_numeric_rejects_multiple_values():
    with pytest.raises(ValueError):
        parse_numeric_text("12.3 / 14.5")
    with pytest.raises(ValueError):
        parse_numeric_text("1,234")


def test_numeric_quality_checks_confidence_and_range():
    point = {"minimum": 0, "maximum": 100, "min_confidence": 0.8}
    assert check_numeric(50, point, 0.9) == (True, 0)
    assert check_numeric(50, point, 0.2) == (False, 5)
    assert check_numeric(150, point, 0.9) == (False, 6)


def test_invalid_read_preserves_last_value_but_invalidates_state():
    previous = PointState(14.2, True, 0, 10.0, 100.0)
    current = update_point_state(previous, None, False, 5, now_monotonic=11.0, now_epoch=101.0)
    assert current.value == 14.2
    assert current.valid is False
    assert current.quality_code == 5
    assert current.age_seconds(13.0) == 3



