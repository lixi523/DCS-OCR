from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any


DEFAULT_CONFIG: dict[str, Any] = {
    "schema_version": 1,
    "capture": {
        "mode": "window",
        "window_title": "",
        "interval_ms": 1000,
        "max_publish_delay_ms": 2000,
        "stale_timeout_ms": 5000,
    },
    "page": {"id": 1, "name": "main", "anchor_text": "", "anchor_region": None, "anchor_min_confidence": 0.6, "points": []},
    "modbus": {"enabled": False, "host": "127.0.0.1", "port": 1502, "unit_id": 1, "address_mapping_version": 1},
    "recognition": {"model_name": "PP-OCRv6_medium_rec", "model_dir": "models/PP-OCRv6_medium_rec"},
}
GLOBAL_REGISTER_COUNT = 16
GLOBAL_HOLDING_REGISTER_COUNT = 20
FLOAT32_MAX = 3.4028234663852886e38
DEFAULT_POINT_ADDRESS = 20
POINT_ADDRESS_STRIDE = 2
REFERENCE_REGISTER_BASE = 40001
INPUT_REGISTER_REFERENCE_BASE = 30001


def format_register_address(address: int, base: int = REFERENCE_REGISTER_BASE) -> str:
    address = int(address)
    if not 0 <= address <= 65535:
        raise ValueError("Modbus address must be between 0 and 65535")
    return str(int(base) + address)


def parse_register_address(value: str | int, base: int = REFERENCE_REGISTER_BASE) -> int:
    text = str(value).strip()
    if not text or not text.isdigit():
        raise ValueError("Modbus address must be an integer")
    address = int(text)
    reference = int(base)
    if reference <= address <= reference + 65535:
        return address - reference
    if 1 <= address <= 65536:
        return address - 1
    raise ValueError("Modbus address must be between 0 and 65535 or a valid reference address")


def point_address_for_id(point_id: int) -> int:
    point_id = int(point_id)
    address = DEFAULT_POINT_ADDRESS + POINT_ADDRESS_STRIDE * (point_id - 1)
    if point_id < 1 or address + 3000 > 65535:
        raise ValueError("Point ID exceeds the fixed Modbus address range")
    return address


def default_point_modbus_mapping(value_address: int) -> dict[str, Any]:
    return {
        "value_table": "holding_register",
        "value_address": value_address,
        "data_type": "float32",
        "scale": 1,
        "word_order": "big",
        "byte_order": "big",
        "valid_address": value_address + 1000,
        "quality_address": value_address + 2000,
        "age_address": value_address + 3000,
    }


def app_directory() -> Path:
    """Return the writable directory beside the executable or project root."""
    import sys

    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[2]


def resource_directory() -> Path:
    """Return the read-only bundle root for embedded models and assets."""
    import sys

    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)
    return app_directory()


def config_path() -> Path:
    return app_directory() / "config" / "config.json"


def _rect(value: Any, name: str) -> list[int]:
    if not isinstance(value, (list, tuple)) or len(value) != 4:
        raise ValueError(f"{name} must be [x, y, width, height]")
    rect = [int(part) for part in value]
    if rect[0] < 0 or rect[1] < 0 or rect[2] <= 0 or rect[3] <= 0:
        raise ValueError(f"{name} must have non-negative origin and positive size")
    return rect


def validate_config(config: dict[str, Any]) -> dict[str, Any]:
    if config.get("schema_version") != 1:
        raise ValueError("Unsupported configuration schema_version")
    capture = config.get("capture", {})
    if capture.get("mode") not in ("window", "desktop"):
        raise ValueError("capture.mode must be 'window' or 'desktop'")
    for key in ("interval_ms", "max_publish_delay_ms", "stale_timeout_ms"):
        capture[key] = int(capture.get(key, 0))
        if capture[key] <= 0:
            raise ValueError(f"capture.{key} must be positive")

    page = config.get("page", {})
    if not str(page.get("name", "")).strip():
        raise ValueError("page.name is required")
    page["id"] = int(page.get("id", 0))
    if not 1 <= page["id"] <= 65535:
        raise ValueError("page.id must be between 1 and 65535")
    anchor_text = str(page.get("anchor_text", "")).strip()
    anchor_region = page.get("anchor_region")
    if bool(anchor_text) != (anchor_region is not None):
        raise ValueError("anchor_text and anchor_region must be configured together")
    if page.get("points") and not anchor_text:
        raise ValueError("Configure a visible page anchor before adding live points")
    if anchor_region is not None:
        page["anchor_region"] = _rect(anchor_region, "page.anchor_region")
    page["anchor_min_confidence"] = float(page.get("anchor_min_confidence", 0.6))
    if not 0 <= page["anchor_min_confidence"] <= 1:
        raise ValueError("page.anchor_min_confidence must be between 0 and 1")

    seen_ids: set[int] = set()
    seen_names: set[str] = set()
    for point in page.get("points", []):
        point["id"] = int(point["id"])
        point_id = point["id"]
        name = str(point["name"]).strip()
        point["name"] = name
        if point_id <= 0 or point_id in seen_ids:
            raise ValueError(f"Point id must be unique and positive: {point_id}")
        if not name or name in seen_names:
            raise ValueError(f"Point name must be unique and non-empty: {name!r}")
        seen_ids.add(point_id)
        seen_names.add(name)
        point["region"] = _rect(point.get("region"), f"point {name}.region")
        if point.get("type") != "numeric":
            raise ValueError(f"Unsupported point type for {name}")
        if point.get("decimal_separator", ".") not in (".", ","):
            raise ValueError(f"decimal_separator must be '.' or ',' for {name}")
        minimum = float(point.get("minimum", float("-inf")))
        maximum = float(point.get("maximum", float("inf")))
        min_confidence = float(point.get("min_confidence", 0.8))
        if "minimum" in point:
            point["minimum"] = minimum
        if "maximum" in point:
            point["maximum"] = maximum
        if "min_confidence" in point:
            point["min_confidence"] = min_confidence
        if minimum > maximum:
            raise ValueError(f"Invalid numeric range for {name}")
        if not 0 <= min_confidence <= 1:
            raise ValueError(f"min_confidence must be between 0 and 1 for {name}")
        mapping = point.get("modbus", {})
        point["modbus"] = mapping
        for key in ("value_address", "valid_address", "quality_address", "age_address"):
            if key in mapping and mapping[key] is not None:
                mapping[key] = int(mapping[key])
        if "scale" in mapping:
            mapping["scale"] = float(mapping["scale"])
        if mapping.get("value_table", "input_register") not in ("holding_register", "input_register"):
            raise ValueError(f"Numeric point {name} must use holding_register or input_register")
        if mapping.get("data_type", "scaled_int32") not in (
            "int16", "uint16", "int32", "uint32", "scaled_int16", "scaled_int32", "float32"
        ):
            raise ValueError(f"Unsupported Modbus data type for {name}")
        if mapping.get("byte_order", "big") not in ("big", "little"):
            raise ValueError(f"byte_order must be 'big' or 'little' for {name}")
        if mapping.get("word_order", "big") not in ("big", "little"):
            raise ValueError(f"word_order must be 'big' or 'little' for {name}")

    modbus = config.get("modbus", {})
    modbus["port"] = int(modbus.get("port", 1502))
    modbus["unit_id"] = int(modbus.get("unit_id", 1))
    if not 1 <= modbus["port"] <= 65535:
        raise ValueError("modbus.port must be between 1 and 65535")
    if not 0 <= modbus["unit_id"] <= 255:
        raise ValueError("modbus.unit_id must be between 0 and 255")
    _validate_register_map(page.get("points", []))
    return config


def _validate_register_map(points: list[dict[str, Any]]) -> None:
    occupied: dict[tuple[str, int], str] = {}
    for point in points:
        mapping = point.get("modbus", {})
        table = mapping.get("value_table", "input_register")
        address = int(mapping.get("value_address", point["id"] - 1))
        reserved = GLOBAL_HOLDING_REGISTER_COUNT if table == "holding_register" else GLOBAL_REGISTER_COUNT
        if address < reserved:
            raise ValueError(f"Point {point['name']} overlaps reserved global Modbus addresses")
        width = 1
        if table in ("input_register", "holding_register") and mapping.get("data_type", "scaled_int32") in ("int32", "uint32", "scaled_int32", "float32"):
            width = 2
        for current in range(address, address + width):
            key = (table, current)
            if current < 0 or current > 65535 or key in occupied:
                raise ValueError(f"Overlapping or invalid Modbus address for {point['name']}: {current}")
            occupied[key] = point["name"]
        for suffix in ("valid_address", "quality_address", "age_address"):
            extra = mapping.get(suffix)
            if extra is not None:
                extra_table = table
                minimum_address = GLOBAL_HOLDING_REGISTER_COUNT if extra_table == "holding_register" else GLOBAL_REGISTER_COUNT
                key = (extra_table, int(extra))
                if key in occupied or not minimum_address <= key[1] <= 65535:
                    raise ValueError(f"Overlapping or invalid {suffix} for {point['name']}")
                occupied[key] = point["name"]


def load_config(path: Path | None = None) -> dict[str, Any]:
    target = path or config_path()
    if not target.exists():
        return json.loads(json.dumps(DEFAULT_CONFIG))
    raw = target.read_bytes()
    config = json.loads(raw.decode("utf-8"))
    backup_suffix = None
    points = config.get("page", {}).get("points", [])
    if any(point.get("type") == "color_state" for point in points):
        config["page"]["points"] = [point for point in points if point.get("type") != "color_state"]
        # Removing obsolete points must not renumber or remap the remaining numeric points.
        config.setdefault("modbus", {})["address_mapping_version"] = 1
        backup_suffix = ".pre-remove-di.bak"
    elif config.get("modbus", {}).get("address_mapping_version", 0) < 1:
        for point in config["page"].get("points", []):
            address = point_address_for_id(point["id"])
            mapping = point.setdefault("modbus", {})
            # Preserve the legacy encoder's implicit numeric format as well.
            mapping.setdefault("data_type", "scaled_int32")
            mapping.update(value_table="holding_register", value_address=address,
                           valid_address=address + 1000, quality_address=address + 2000,
                           age_address=address + 3000)
        config.setdefault("modbus", {})["address_mapping_version"] = 1
        backup_suffix = ".pre-id-fc03.bak"
    if backup_suffix is not None:
        validate_config(config)
        backup = target.with_suffix(target.suffix + backup_suffix)
        if backup_suffix == ".pre-remove-di.bak":
            index = 1
            while backup.exists() and backup.read_bytes() != raw:
                backup = target.with_suffix(target.suffix + backup_suffix + f".{index}")
                index += 1
        if not backup.exists():
            with backup.open("xb") as stream:
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
        save_config(config, target)
    return validate_config(config)


def save_config(config: dict[str, Any], path: Path | None = None) -> Path:
    validated = validate_config(config)
    target = path or config_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix(target.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8") as stream:
        json.dump(validated, stream, ensure_ascii=False, indent=2)
        stream.flush()
        os.fsync(stream.fileno())
    if target.exists():
        backup = target.with_suffix(target.suffix + ".bak")
        backup.write_bytes(target.read_bytes())
    os.replace(temporary, target)
    return target
