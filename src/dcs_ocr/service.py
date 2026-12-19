from __future__ import annotations

import logging
import queue
import threading
import time
from pathlib import Path

from .capture import WindowsCapture
from .config import resource_directory
from .quality import PointState, check_numeric, parse_numeric_text, update_point_state
from .recognition import TextRecognizer
from .snapshot import SnapshotStore, build_snapshot, encode_registers

logger = logging.getLogger(__name__)

EVENT_QUEUE_SIZE = 64


class RegionOutOfBounds(ValueError):
    pass


class AcquisitionService:
    def __init__(self, config: dict, app_dir: Path, store: SnapshotStore | None = None):
        self.config = config
        self.app_dir = app_dir
        self.store = store or SnapshotStore()
        self.events: queue.Queue = queue.Queue(maxsize=EVENT_QUEUE_SIZE)
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._recognizer: TextRecognizer | None = None
        self._capture: WindowsCapture | None = None
        self._states: dict[int, PointState] = {}
        self._frame_seq = 0
        self._heartbeat = 0
        self._last_ocr_error: str | None = None
        # Per-region OCR cache: key -> (image signature, text, score).
        # A hit means the current frame's ROI pixels are byte-identical to the
        # pixels that produced the cached OCR result, so recognition can be skipped.
        self._ocr_cache: dict[tuple, tuple[tuple, str, float]] = {}

    def _emit(self, event: dict) -> None:
        try:
            self.events.put_nowait(event)
        except queue.Full:
            try:
                self.events.get_nowait()
            except queue.Empty:
                pass
            try:
                self.events.put_nowait(event)
            except queue.Full:
                pass

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._ocr_cache.clear()
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="dcs-acquisition", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=30)
            if self._thread.is_alive():
                logger.error("采集线程未能在超时内退出，可能存在阻塞")

    def _run(self) -> None:
        try:
            try:
                self._capture = WindowsCapture()
            except Exception as exc:
                self._emit({"type": "fatal", "message": str(exc)})
                return
            recognition = self.config.get("recognition", {})
            model_dir = Path(recognition.get("model_dir", "models/PP-OCRv6_medium_rec"))
            if not model_dir.is_absolute():
                model_dir = resource_directory() / model_dir
            self._recognizer = TextRecognizer(recognition.get("model_name", "PP-OCRv6_medium_rec"), model_dir)
            interval = int(self.config["capture"]["interval_ms"]) / 1000
            while not self._stop.is_set():
                started = time.monotonic()
                try:
                    self._acquire(started)
                except Exception as exc:
                    logger.exception("Acquisition cycle failed")
                    self._fail_cycle(3, started, str(exc))
                elapsed = time.monotonic() - started
                self._stop.wait(max(0.0, interval - elapsed))
        finally:
            if self._recognizer:
                self._recognizer.close()
                self._recognizer = None

    def _acquire(self, started: float) -> None:
        import numpy as np

        timings = {
            "capture_ms": 0,
            "crop_ms": 0,
            "ocr_ms": 0,
            "publish_ms": 0,
            "ocr_images": 0,
            "ocr_cache_hits": 0,
        }
        capture_started = time.monotonic()
        capture_cfg = self.config["capture"]
        if capture_cfg["mode"] == "desktop":
            frame = self._capture.capture_desktop()
            title = "desktop"
        else:
            title_filter = capture_cfg.get("window_title", "").strip().casefold()
            candidates = [window for window in self._capture.windows() if title_filter in window.title.casefold()]
            if len(candidates) != 1:
                titles = ", ".join(window.title for window in candidates[:5]) or "（无）"
                raise RuntimeError(f"窗口标题匹配到 {len(candidates)} 个窗口，请调整窗口标题配置。候选：{titles}")
            selected = candidates[0]
            frame = self._capture.capture_window(selected.handle)
            title = selected.title
        timings["capture_ms"] = int((time.monotonic() - capture_started) * 1000)
        if not isinstance(frame, np.ndarray) or frame.ndim != 3 or frame.size == 0:
            raise RuntimeError("截图为空或格式无效")
        sample_monotonic = time.monotonic()
        sample_epoch = time.time()
        self._frame_seq += 1
        page = self.config["page"]
        points = page.get("points", [])
        regions = []
        region_keys: list[tuple] = []
        point_region_indices: dict[int, int] = {}
        anchor_index = None
        crop_started = time.monotonic()
        try:
            anchor_region = page.get("anchor_region")
            if anchor_region is not None:
                anchor_index = len(regions)
                regions.append(self._crop(frame, anchor_region))
                region_keys.append(("anchor",))
            for point in points:
                point_id = int(point["id"])
                point_region_indices[point_id] = len(regions)
                regions.append(self._crop(frame, point["region"]))
                region_keys.append(("point", point_id))
        except RegionOutOfBounds:
            timings["crop_ms"] = int((time.monotonic() - crop_started) * 1000)
            self._invalidate_points(8)
            self._publish(started, True, False, False, bool(self._recognizer and self._recognizer.ready), title,
                          "ROI 超出截图范围，请重新校准", timings)
            return
        timings["crop_ms"] = int((time.monotonic() - crop_started) * 1000)

        recognizer = self._recognizer
        model_ready = False
        recognized: dict[int, tuple[str, float]] = {}
        ocr_started = time.monotonic()
        pending_indices: list[int] = []
        pending_images = []
        pending_keys: list[tuple[tuple, tuple]] = []
        new_cache: dict[tuple, tuple[tuple, str, float]] = {}
        for index, image in enumerate(regions):
            key = region_keys[index]
            signature = (tuple(image.shape), image.tobytes())
            cached = self._ocr_cache.get(key)
            if cached is not None and cached[0] == signature:
                recognized[index] = (cached[1], cached[2])
                new_cache[key] = cached
            else:
                pending_indices.append(index)
                pending_images.append(image)
                pending_keys.append((key, signature))
        if pending_images:
            try:
                outputs = recognizer.recognize_many(pending_images)
                if self._stop.is_set():
                    return
                model_ready = recognizer.ready
                for index, (key, signature), output in zip(pending_indices, pending_keys, outputs):
                    recognized[index] = output
                    new_cache[key] = (signature, output[0], output[1])
                self._last_ocr_error = None
            except Exception as exc:
                error = str(exc)
                if error != self._last_ocr_error:
                    logger.exception("OCR initialization or inference failed")
                    self._emit({"type": "warning", "message": f"OCR 不可用：{exc}"})
                    self._last_ocr_error = error
        else:
            model_ready = bool(recognizer and recognizer.ready)
        self._ocr_cache = new_cache
        timings["ocr_ms"] = int((time.monotonic() - ocr_started) * 1000)
        timings["ocr_images"] = len(pending_images)
        timings["ocr_cache_hits"] = len(regions) - len(pending_images)

        page_match = True
        expected_anchor = page.get("anchor_text", "").strip()
        if expected_anchor:
            anchor_text, anchor_score = recognized.get(anchor_index, ("", 0.0))
            compact = lambda value: "".join(value.casefold().split())
            page_match = compact(expected_anchor) == compact(anchor_text) and anchor_score >= float(page.get("anchor_min_confidence", 0.6))
        if not page_match:
            self._invalidate_points(4)
            self._publish(started, True, False, False, model_ready, title, "目标画面未确认", timings)
            return

        now = time.monotonic()
        for point in points:
            point_id = int(point["id"])
            try:
                text, score = recognized.get(point_region_indices[point_id], ("", 0.0))
                value = parse_numeric_text(text, point.get("decimal_separator", "."))
                valid, code = check_numeric(value, point, score)
                if valid:
                    try:
                        encode_registers(value, point.get("modbus", {}))
                    except (ValueError, OverflowError):
                        valid, code = False, 6
                if valid and self._is_stale(now, started):
                    valid, code = False, 7
                self._states[point_id] = update_point_state(
                    self._states.get(point_id), value, valid, code,
                    now_monotonic=sample_monotonic, now_epoch=sample_epoch,
                )
            except RegionOutOfBounds as exc:
                logger.info("Point %s ROI invalid: %s", point.get("name", point_id), exc)
                self._states[point_id] = update_point_state(
                    self._states.get(point_id), None, False, 8,
                    now_monotonic=sample_monotonic, now_epoch=sample_epoch,
                )
            except (ValueError, KeyError, IndexError) as exc:
                logger.info("Point %s rejected: %s", point.get("name", point_id), exc)
                self._states[point_id] = update_point_state(
                    self._states.get(point_id), None, False, 6,
                    now_monotonic=sample_monotonic, now_epoch=sample_epoch,
                )

        max_delay = int(self.config["capture"].get("max_publish_delay_ms", 0)) / 1000
        late = max_delay > 0 and time.monotonic() - started > max_delay
        if late:
            self._invalidate_points(7)

        required_states = [self._states.get(int(point["id"])) for point in points if point.get("required", True)]
        acquisition_ok = bool(required_states) and all(state is not None and state.valid for state in required_states)
        self._publish(started, True, True, acquisition_ok, model_ready, title,
                      "超过允许发布延迟" if late else "采集完成", timings)

    @staticmethod
    def _crop(frame, rect):
        x, y, width, height = (int(value) for value in rect)
        if x + width > frame.shape[1] or y + height > frame.shape[0]:
            raise RegionOutOfBounds("ROI 超出当前截图范围")
        return frame[y : y + height, x : x + width].copy()

    def _is_stale(self, now: float, started: float) -> bool:
        maximum = int(self.config["capture"].get("max_publish_delay_ms", 0)) / 1000
        return maximum > 0 and now - started > maximum

    def _invalidate_points(self, code: int) -> None:
        for point in self.config["page"].get("points", []):
            point_id = int(point["id"])
            self._states[point_id] = update_point_state(self._states.get(point_id), None, False, code)

    def _fail_cycle(self, code: int, started: float, message: str,
                    timings: dict | None = None) -> None:
        self._invalidate_points(code)
        self._publish(started, False, False, False, bool(self._recognizer and self._recognizer.ready), "", message, timings)

    def _publish(self, started: float, capture_ok: bool, page_match_ok: bool,
                 acquisition_ok: bool, model_ready: bool, title: str, message: str,
                 timings: dict | None = None) -> None:
        if self._stop.is_set():
            return
        timings = timings if timings is not None else {}
        publish_started = time.monotonic()
        self._heartbeat += 1
        elapsed_ms = int((publish_started - started) * 1000)
        cfg = self.config["capture"]
        now = time.monotonic()
        stale_after = int(cfg.get("stale_timeout_ms", 0)) / 1000
        for point in self.config["page"].get("points", []):
            point_id = int(point["id"])
            state = self._states.get(point_id, PointState(None, False, 1))
            if state.valid and state.last_success_monotonic is not None and now - state.last_success_monotonic > stale_after:
                self._states[point_id] = PointState(state.value, False, 7, state.last_success_monotonic, state.last_success_epoch)
        snapshot = build_snapshot(
            self.config,
            self._states,
            frame_seq=self._frame_seq,
            heartbeat=self._heartbeat,
            current_page_id=int(self.config["page"]["id"]) if page_match_ok else 0,
            capture_ok=capture_ok,
            page_match_ok=page_match_ok,
            acquisition_ok=acquisition_ok,
            model_ready=model_ready,
            cycle_ms=elapsed_ms,
        )
        self.store.replace(snapshot)
        timings["publish_ms"] = int((time.monotonic() - publish_started) * 1000)
        self._emit({
            "type": "status",
            "frame_seq": self._frame_seq,
            "heartbeat": self._heartbeat,
            "capture_ok": capture_ok,
            "page_match_ok": page_match_ok,
            "acquisition_ok": acquisition_ok,
            "model_ready": model_ready,
            "page_title": title,
            "elapsed_ms": elapsed_ms,
            "capture_ms": int(timings.get("capture_ms", 0)),
            "crop_ms": int(timings.get("crop_ms", 0)),
            "ocr_ms": int(timings.get("ocr_ms", 0)),
            "publish_ms": int(timings.get("publish_ms", 0)),
            "ocr_images": int(timings.get("ocr_images", 0)),
            "ocr_cache_hits": int(timings.get("ocr_cache_hits", 0)),
            "message": message,
            "states": dict(self._states),
        })
        logger.debug(
            "Cycle timing: elapsed=%dms capture=%dms crop=%dms ocr=%dms publish=%dms "
            "ocr_images=%d cache_hits=%d",
            elapsed_ms, timings.get("capture_ms", 0), timings.get("crop_ms", 0),
            timings.get("ocr_ms", 0), timings.get("publish_ms", 0),
            timings.get("ocr_images", 0), timings.get("ocr_cache_hits", 0),
        )
