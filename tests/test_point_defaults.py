import copy

import pytest

from dcs_ocr.config import DEFAULT_CONFIG, validate_config
from dcs_ocr.ui import DcsOcrApp

from dcs_ocr.snapshot import encode_registers


def test_new_points_use_float32_defaults_and_full_range(monkeypatch):
    app = DcsOcrApp.__new__(DcsOcrApp)
    app.root = object()
    app.config = copy.deepcopy(DEFAULT_CONFIG)
    app.config["page"].update({"anchor_text": "MAIN", "anchor_region": [0, 0, 10, 10]})
    app._refresh_points = lambda: None
    app._save = lambda: None
    monkeypatch.setattr("dcs_ocr.ui.simpledialog.askstring", lambda *args, **kwargs: "N1")
    prompts = []

    def askfloat(*args, **kwargs):
        prompts.append(kwargs["initialvalue"])
        return kwargs["initialvalue"]

    monkeypatch.setattr("dcs_ocr.ui.simpledialog.askfloat", askfloat)
    app._add_point([20, 20, 10, 10])

    point = app.config["page"]["points"][0]
    assert point["modbus"] == {
        "value_table": "holding_register", "value_address": 20,
        "data_type": "float32", "scale": 1,
        "word_order": "big", "byte_order": "big",
        "valid_address": 1020, "quality_address": 2020, "age_address": 3020,
    }
    assert prompts == [-3.4028234663852886e38, 3.4028234663852886e38, 0.8]
    assert point["minimum"] == -3.4028234663852886e38
    assert point["maximum"] == 3.4028234663852886e38
    validate_config(app.config)


def test_allocator_rejects_conflicts_at_fixed_derived_addresses():
    app = DcsOcrApp.__new__(DcsOcrApp)
    app.config = {"page": {"points": [{
        "id": 1, "type": "numeric", "modbus": {
            "value_table": "holding_register", "value_address": 99,
            "data_type": "float32", "quality_address": 1022,
        },
    }]}}
    with pytest.raises(ValueError, match="固定地址"):
        app._next_point_address()


@pytest.mark.parametrize("value, expected", [
    (3.4028234663852886e38, [0x7f7f, 0xffff]),
    (-3.4028234663852886e38, [0xff7f, 0xffff]),
])
def test_float32_range_endpoints_encode_without_overflow(value, expected):
    assert encode_registers(value, {"data_type": "float32", "scale": 1}) == expected


def test_new_numeric_points_use_id_address_sequence(monkeypatch):
    app = DcsOcrApp.__new__(DcsOcrApp)
    app.root = object()
    app.config = copy.deepcopy(DEFAULT_CONFIG)
    app.config["page"].update({"anchor_text": "MAIN", "anchor_region": [0, 0, 10, 10]})
    app._refresh_points = lambda: None
    app._save = lambda: None
    names = iter(["P1", "P2"])
    monkeypatch.setattr("dcs_ocr.ui.simpledialog.askstring", lambda *args, **kwargs: next(names))
    monkeypatch.setattr("dcs_ocr.ui.simpledialog.askfloat", lambda *args, **kwargs: kwargs["initialvalue"])
    app._add_point([20, 20, 10, 10])
    app._add_point([40, 20, 10, 10])
    points = app.config["page"]["points"]
    assert [p["modbus"]["value_address"] for p in points] == [20, 22]
    assert [p["modbus"]["valid_address"] for p in points] == [1020, 1022]
    assert [p["modbus"]["quality_address"] for p in points] == [2020, 2022]
    assert [p["modbus"]["age_address"] for p in points] == [3020, 3022]
    validate_config(app.config)


