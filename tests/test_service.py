import time

import numpy as np

from dcs_ocr.config import DEFAULT_CONFIG, validate_config
from dcs_ocr.service import AcquisitionService


class FakeRecognizer:
    ready = True

    def recognize_many(self, images):
        return [("MAIN", 0.99), ("12.5", 0.98)]


def test_one_frame_updates_numeric_and_global_status():
    import copy

    config = copy.deepcopy(DEFAULT_CONFIG)
    config["capture"]["max_publish_delay_ms"] = 5000
    config["page"].update({"anchor_text": "MAIN", "anchor_region": [0, 0, 8, 8]})
    config["page"]["points"] = [
        {
            "id": 1, "name": "TI_1", "type": "numeric", "region": [8, 0, 8, 8],
            "minimum": 0, "maximum": 100, "min_confidence": 0.8,
            "modbus": {"value_table": "input_register", "value_address": 16,
                       "data_type": "scaled_int32", "scale": 10, "valid_address": 2049,
                       "quality_address": 4097, "age_address": 8193},
        },
    ]
    validate_config(config)
    service = AcquisitionService(config, app_dir=None)
    service._recognizer = FakeRecognizer()
    frame = np.zeros((8, 24, 3), dtype=np.uint8)

    class FrameSource:
        def capture_window(self, _handle):
            return frame

        def windows(self):
            return [type("Window", (), {"title": "DCS Main", "handle": 1})()]

    service._capture = FrameSource()
    service.config["capture"]["window_title"] = "DCS"
    service._acquire(time.monotonic())

    assert service._states[1].value == 12.5
    assert service._states[1].valid is True
    assert service.store.read("input_registers", 16, 2) == [0, 125]
    assert service.store.read("discrete_inputs", 0, 4) == [True, True, True, True]
    assert service.store.read("discrete_inputs", 8, 1) == [False]
