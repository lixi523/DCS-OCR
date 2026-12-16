import copy
import struct

import pytest

from dcs_ocr.config import DEFAULT_CONFIG, default_point_modbus_mapping, validate_config
from dcs_ocr.modbus import process_adu
from dcs_ocr.quality import PointState
from dcs_ocr.snapshot import SnapshotStore, build_snapshot


def config_with_points(points):
    config = copy.deepcopy(DEFAULT_CONFIG)
    config["page"].update({"anchor_text": "MAIN", "anchor_region": [0, 0, 8, 8], "points": points})
    return config


def point(point_id=1, mapping=None):
    return {"id": point_id, "name": f"P{point_id}", "type": "numeric",
            "region": [10, 0, 10, 10],
            "modbus": mapping if mapping is not None else default_point_modbus_mapping(20)}


def make_snapshot(config, states):
    return build_snapshot(config, states, frame_seq=0x12345678, heartbeat=7,
                          current_page_id=1, capture_ok=True, page_match_ok=True,
                          acquisition_ok=True, model_ready=True, cycle_ms=100, publish_epoch=100.0)


def read_words(store, function, wire_address, count):
    pdu = bytes([function]) + struct.pack(">HH", wire_address, count)
    adu = struct.pack(">HHHB", 1, 0, len(pdu) + 1, 1) + pdu
    response = process_adu(adu, 1, store)
    assert response[7:9] == bytes([function, count * 2])
    return list(struct.unpack(f">{count}H", response[9:]))


def test_fc03_40001_globals_and_40021_first_float32_with_legacy_fc04():
    legacy = {"value_table": "input_register", "value_address": 16, "data_type": "scaled_int32",
              "scale": 10, "valid_address": 2048, "quality_address": 4097, "age_address": 8193}
    config = config_with_points([point(), point(2, legacy)])
    before = copy.deepcopy(config)
    validate_config(config)
    assert config == before
    store = SnapshotStore()
    store.replace(make_snapshot(config, {1: PointState(12.5, True, 0), 2: PointState(7.5, True, 0)}))
    assert read_words(store, 3, 0, 1) == [1]  # 40001 = 0000H
    assert read_words(store, 3, 1, 1) == [7]
    assert read_words(store, 3, 2, 2) == [0x1234, 0x5678]
    assert read_words(store, 3, 9, 1) == [2]
    assert read_words(store, 3, 16, 4) == [0, 0, 0, 0]  # reserved 40017-40020
    assert read_words(store, 3, 20, 2) == [0x4148, 0]  # 40021 = 0014H
    assert read_words(store, 3, 1020, 1) == [1]  # 41021
    assert read_words(store, 3, 2020, 1) == [0]  # 42021
    assert read_words(store, 3, 3020, 1) == [65535]  # 43021
    assert read_words(store, 4, 16, 2) == [0, 75]  # legacy FC04 address unchanged
    assert read_words(store, 4, 2048, 1) == [1]


@pytest.mark.parametrize("address", [0, 15, 16, 19])
def test_holding_points_cannot_overlap_first_twenty_registers(address):
    mapping = default_point_modbus_mapping(address)
    with pytest.raises(ValueError, match="reserved"):
        validate_config(config_with_points([point(mapping=mapping)]))


def test_holding_float32_second_word_and_status_collisions_are_rejected():
    first = default_point_modbus_mapping(20)
    second = default_point_modbus_mapping(21)
    with pytest.raises(ValueError, match="Overlapping"):
        validate_config(config_with_points([point(1, first), point(2, second)]))
    second = default_point_modbus_mapping(22)
    second["quality_address"] = first["valid_address"]
    with pytest.raises(ValueError, match="Overlapping"):
        validate_config(config_with_points([point(1, first), point(2, second)]))


def test_fc03_point_does_not_change_existing_fc04_point_at_same_wire_address():
    first = default_point_modbus_mapping(20)
    second = dict(first, value_table="input_register")
    config = config_with_points([point(1, first), point(2, second)])
    validate_config(config)
    snapshot = make_snapshot(config, {1: PointState(1.0, True, 0), 2: PointState(2.0, True, 0)})
    assert snapshot.holding_registers[20] == 0x3f80
    assert snapshot.input_registers[20] == 0x4000


def test_holding_register_write_is_still_rejected():
    store = SnapshotStore()
    pdu = bytes([6]) + struct.pack(">HH", 20, 100)
    adu = struct.pack(">HHHB", 1, 0, len(pdu) + 1, 1) + pdu
    assert process_adu(adu, 1, store)[-2:] == bytes([0x86, 1])


@pytest.mark.parametrize("address, base, expected", [(20, 40001, 40021), (0, 40001, 40001), (16, 30001, 30017)])
def test_reference_address_display(address, base, expected):
    from dcs_ocr.config import format_register_address
    assert format_register_address(address, base) == str(expected)


@pytest.mark.parametrize("entry, expected", [("21", 20), ("40021", 20), ("40001", 0), ("41021", 1020)])
def test_holding_address_input_accepts_ordinal_or_reference(entry, expected):
    from dcs_ocr.config import parse_register_address
    assert parse_register_address(entry, 40001) == expected


@pytest.mark.parametrize("entry", ["0", "-1", "105537", "40021.5"])
def test_holding_address_rejects_invalid_input(entry):
    from dcs_ocr.config import parse_register_address
    with pytest.raises(ValueError):
        parse_register_address(entry, 40001)
