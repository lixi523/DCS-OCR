import json

import pytest

from dcs_ocr.config import (
    DEFAULT_CONFIG,
    FLOAT32_MAX,
    default_point_modbus_mapping,
    load_config,
    save_config,
    validate_config,
)


def test_default_config_is_valid_and_independent():
    first = json.loads(json.dumps(DEFAULT_CONFIG))
    second = json.loads(json.dumps(DEFAULT_CONFIG))
    validate_config(first)
    first["page"]["name"] = "changed"
    assert second["page"]["name"] == "main"


def test_default_publish_delay_allows_normal_ocr_cycle():
    assert DEFAULT_CONFIG["capture"]["max_publish_delay_ms"] == 2000


def test_live_points_require_page_anchor():
    config = json.loads(json.dumps(DEFAULT_CONFIG))
    config["page"]["points"] = [{"id": 1, "name": "P1", "type": "numeric", "region": [1, 1, 10, 10]}]
    with pytest.raises(ValueError, match="page anchor"):
        validate_config(config)


def test_new_point_modbus_defaults_use_float32_and_offset_addresses():
    first = default_point_modbus_mapping(20)
    second = default_point_modbus_mapping(22)

    assert first == {
        "value_table": "holding_register",
        "value_address": 20,
        "data_type": "float32",
        "scale": 1,
        "word_order": "big",
        "byte_order": "big",
        "valid_address": 1020,
        "quality_address": 2020,
        "age_address": 3020,
    }
    assert second["value_address"] == 22
    assert second["valid_address"] == 1022
    assert second["quality_address"] == 2022
    assert second["age_address"] == 3022
    assert FLOAT32_MAX == pytest.approx(3.4028234663852886e38)


def test_config_rejects_duplicate_modbus_addresses():
    config = json.loads(json.dumps(DEFAULT_CONFIG))
    config["page"].update({"anchor_text": "MAIN", "anchor_region": [0, 0, 20, 10]})
    config["page"]["points"] = [
        {"id": 1, "name": "A", "type": "numeric", "region": [20, 0, 20, 10], "modbus": {"value_table": "input_register", "value_address": 16, "data_type": "int16"}},
        {"id": 2, "name": "B", "type": "numeric", "region": [40, 0, 20, 10], "modbus": {"value_table": "input_register", "value_address": 16, "data_type": "int16"}},
    ]
    with pytest.raises(ValueError, match="Overlapping"):
        validate_config(config)


def test_save_and_load_config_with_backup(tmp_path):
    path = tmp_path / "config" / "config.json"
    config = json.loads(json.dumps(DEFAULT_CONFIG))
    save_config(config, path)
    config["page"]["name"] = "changed"
    save_config(config, path)
    assert load_config(path)["page"]["name"] == "changed"
    assert path.with_suffix(".json.bak").exists()
