from __future__ import annotations

import math
import re
import time
from dataclasses import dataclass


NUMBER_PATTERN = re.compile(r"[+-]?(?:\d+(?:[.,]\d*)?|[.,]\d+)")


@dataclass(frozen=True)
class PointState:
    value: float | bool | None
    valid: bool
    quality_code: int
    last_success_monotonic: float | None = None
    last_success_epoch: float | None = None

    def age_seconds(self, now: float | None = None) -> int:
        if self.last_success_monotonic is None:
            return 65535
        current = time.monotonic() if now is None else now
        return max(0, min(65534, int(current - self.last_success_monotonic)))


def parse_numeric_text(text: str, decimal_separator: str = ".") -> float:
    if decimal_separator not in (".", ","):
        raise ValueError("decimal_separator must be '.' or ','")
    normalized = text.replace("\u2212", "-").replace("\u2013", "-")
    matches = NUMBER_PATTERN.findall(normalized)
    if len(matches) != 1:
        raise ValueError("OCR result must contain exactly one numeric value")
    token = matches[0]
    thousands_separator = "," if decimal_separator == "." else "."
    if thousands_separator in token:
        raise ValueError("OCR number contains an unexpected separator")
    if decimal_separator == ",":
        token = token.replace(",", ".")
    value = float(token)
    if not math.isfinite(value):
        raise ValueError("Numeric value must be finite")
    return value


def check_numeric(value: float, point: dict, score: float) -> tuple[bool, int]:
    if score < float(point.get("min_confidence", 0.8)):
        return False, 5
    if value < float(point.get("minimum", float("-inf"))) or value > float(point.get("maximum", float("inf"))):
        return False, 6
    return True, 0


def update_point_state(
    previous: PointState | None,
    value: float | bool | None,
    valid: bool,
    quality_code: int,
    *,
    now_monotonic: float | None = None,
    now_epoch: float | None = None,
) -> PointState:
    now_monotonic = time.monotonic() if now_monotonic is None else now_monotonic
    now_epoch = time.time() if now_epoch is None else now_epoch
    if valid:
        return PointState(value, True, 0, now_monotonic, now_epoch)
    return PointState(
        previous.value if previous else None,
        False,
        quality_code,
        previous.last_success_monotonic if previous else None,
        previous.last_success_epoch if previous else None,
    )
