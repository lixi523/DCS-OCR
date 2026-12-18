import queue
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


def _make_cached_config():
    import copy

    config = copy.deepcopy(DEFAULT_CONFIG)
    config["capture"]["max_publish_delay_ms"] = 5000
    config["page"].update({"anchor_text": "MAIN", "anchor_region": [0, 0, 8, 8]})
    config["page"]["points"] = [
        {
            "id": point_id, "name": f"P{point_id}", "type": "numeric",
            "region": [8 * point_id, 0, 8, 8],
            "minimum": 0, "maximum": 100, "min_confidence": 0.8,
            "modbus": {
                "value_table": "holding_register", "value_address": 20 + 2 * (point_id - 1),
                "data_type": "float32", "scale": 1,
            },
        }
        for point_id in (1, 2)
    ]
    validate_config(config)
    return config


class GrayValueRecognizer:
    """Fake recognizer keyed by the solid gray value of each synthetic ROI."""

    ready = True

    def __init__(self, mapping):
        self.mapping = mapping
        self.calls = []

    def recognize_many(self, images):
        values = [int(round(float(image.mean()))) for image in images]
        self.calls.append(values)
        return [(self.mapping[value], 0.99) for value in values]


class FailingFirstRecognizer(GrayValueRecognizer):
    def recognize_many(self, images):
        if not self.calls:
            self.calls.append(["failed"])
            raise RuntimeError("synthetic OCR failure")
        return super().recognize_many(images)


class MutableFrameSource:
    def __init__(self, frame):
        self.frame = frame

    def capture_window(self, _handle):
        return self.frame

    def windows(self):
        return [type("Window", (), {"title": "DCS Main", "handle": 1})()]


def _make_gray_frame(anchor=10, first=20, second=30):
    frame = np.zeros((8, 24, 3), dtype=np.uint8)
    frame[:, 0:8, :] = anchor
    frame[:, 8:16, :] = first
    frame[:, 16:24, :] = second
    return frame


def _drain_status_events(service):
    events = []
    while True:
        try:
            events.append(service.events.get_nowait())
        except queue.Empty:
            break
    return [event for event in events if event.get("type") == "status"]


def _prepare_cached_service(recognizer):
    config = _make_cached_config()
    service = AcquisitionService(config, app_dir=None)
    service._recognizer = recognizer
    service._capture = MutableFrameSource(_make_gray_frame())
    service.config["capture"]["window_title"] = "DCS"
    return service


def test_unchanged_regions_skip_ocr_and_reuse_results():
    recognizer = GrayValueRecognizer({10: "MAIN", 20: "12.5", 30: "3.0"})
    service = _prepare_cached_service(recognizer)

    service._acquire(time.monotonic())
    first_event = _drain_status_events(service)[-1]

    assert recognizer.calls == [[10, 20, 30]]
    assert first_event["ocr_images"] == 3
    assert first_event["ocr_cache_hits"] == 0
    for key in ("capture_ms", "crop_ms", "ocr_ms", "publish_ms"):
        assert isinstance(first_event[key], int) and first_event[key] >= 0
    assert service._states[1].value == 12.5
    assert service._states[2].value == 3.0

    service._acquire(time.monotonic())
    second_event = _drain_status_events(service)[-1]

    assert recognizer.calls == [[10, 20, 30]]
    assert second_event["ocr_images"] == 0
    assert second_event["ocr_cache_hits"] == 3
    assert second_event["page_match_ok"] is True
    assert service._states[1].valid is True
    assert service._states[1].value == 12.5
    assert service._states[2].valid is True
    assert service._states[2].value == 3.0


def test_only_changed_point_is_sent_to_ocr():
    recognizer = GrayValueRecognizer({10: "MAIN", 20: "12.5", 30: "3.0", 40: "4.0"})
    service = _prepare_cached_service(recognizer)
    service._acquire(time.monotonic())

    service._capture.frame = _make_gray_frame(second=40)
    service._acquire(time.monotonic())
    event = _drain_status_events(service)[-1]

    assert recognizer.calls == [[10, 20, 30], [40]]
    assert event["ocr_images"] == 1
    assert event["ocr_cache_hits"] == 2
    assert service._states[1].value == 12.5
    assert service._states[1].valid is True
    assert service._states[2].value == 4.0
    assert service._states[2].valid is True


def test_changed_anchor_revalidates_page_and_mismatch_invalidates_points():
    recognizer = GrayValueRecognizer({10: "MAIN", 20: "12.5", 30: "3.0", 50: "OTHER"})
    service = _prepare_cached_service(recognizer)
    service._acquire(time.monotonic())

    service._capture.frame = _make_gray_frame(anchor=50)
    service._acquire(time.monotonic())
    mismatch_event = _drain_status_events(service)[-1]

    assert recognizer.calls == [[10, 20, 30], [50]]
    assert mismatch_event["page_match_ok"] is False
    assert mismatch_event["ocr_images"] == 1
    assert mismatch_event["ocr_cache_hits"] == 2
    assert service._states[1].valid is False
    assert service._states[1].quality_code == 4
    assert service._states[2].valid is False
    assert service._states[2].quality_code == 4

    service._capture.frame = _make_gray_frame()
    service._acquire(time.monotonic())
    restored_event = _drain_status_events(service)[-1]

    assert recognizer.calls == [[10, 20, 30], [50], [10]]
    assert restored_event["page_match_ok"] is True
    assert restored_event["ocr_images"] == 1
    assert restored_event["ocr_cache_hits"] == 2
    assert service._states[1].valid is True
    assert service._states[1].value == 12.5
    assert service._states[2].valid is True
    assert service._states[2].value == 3.0


def test_ocr_failure_is_retried_and_not_cached():
    recognizer = FailingFirstRecognizer({10: "MAIN", 20: "12.5", 30: "3.0"})
    service = _prepare_cached_service(recognizer)

    service._acquire(time.monotonic())
    failed_event = _drain_status_events(service)[-1]
    assert failed_event["model_ready"] is False
    assert failed_event["page_match_ok"] is False
    assert service._states[1].valid is False

    service._acquire(time.monotonic())
    recovered_event = _drain_status_events(service)[-1]
    assert recognizer.calls == [["failed"], [10, 20, 30]]
    assert recovered_event["model_ready"] is True
    assert recovered_event["page_match_ok"] is True
    assert recovered_event["ocr_images"] == 3
    assert recovered_event["ocr_cache_hits"] == 0
    assert service._states[1].value == 12.5
    assert service._states[1].valid is True
    assert service._states[2].value == 3.0
    assert service._states[2].valid is True


def test_event_queue_is_bounded_and_drops_oldest():
    service = AcquisitionService({}, app_dir=None)
    limit = service.events.maxsize
    assert limit > 0

    for frame_seq in range(limit + 5):
        service._emit({"type": "status", "frame_seq": frame_seq})

    events = []
    while True:
        try:
            events.append(service.events.get_nowait())
        except queue.Empty:
            break

    assert len(events) == limit
    assert events[0]["frame_seq"] == 5
    assert events[-1]["frame_seq"] == limit + 4
