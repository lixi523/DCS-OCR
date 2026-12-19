from __future__ import annotations

import math
import struct
import threading
import time
from dataclasses import dataclass, field

from .quality import PointState
from .config import GLOBAL_HOLDING_REGISTER_COUNT, GLOBAL_REGISTER_COUNT


GLOBAL_REGISTER_BASE = 0
GLOBAL_DISCRETE_BASE = 0
GLOBAL_DISCRETE_COUNT = 8


@dataclass
class ModbusSnapshot:
    input_registers: dict[int, int] = field(default_factory=dict)
    holding_registers: dict[int, int] = field(default_factory=dict)
    discrete_inputs: dict[int, bool] = field(default_factory=dict)
    coils: dict[int, bool] = field(default_factory=dict)


class SnapshotStore:
    def __init__(self):
        self._lock = threading.RLock()
        self._snapshot = ModbusSnapshot()

    def replace(self, snapshot: ModbusSnapshot) -> None:
        with self._lock:
            self._snapshot = ModbusSnapshot(
                input_registers=dict(snapshot.input_registers),
                holding_registers=dict(snapshot.holding_registers),
                discrete_inputs=dict(snapshot.discrete_inputs),
                coils=dict(snapshot.coils),
            )

    def read(self, table: str, address: int, count: int) -> list[int | bool]:
        if table not in {"input_registers", "holding_registers", "discrete_inputs", "coils"}:
            raise ValueError(f"Unsupported Modbus table: {table}")
        with self._lock:
            values = getattr(self._snapshot, table)
            return [values.get(index, False if table in ("discrete_inputs", "coils") else 0) for index in range(address, address + count)]


def encode_registers(value: float, mapping: dict) -> list[int]:
    data_type = mapping.get("data_type", "scaled_int32")
    if data_type.startswith("scaled_"):
        value = round(value * float(mapping.get("scale", 1)))
        data_type = data_type.removeprefix("scaled_")
    if data_type in ("int16", "uint16"):
        integer = int(round(value))
        low, high = (-32768, 32767) if data_type == "int16" else (0, 65535)
        if not low <= integer <= high:
            raise ValueError("Value exceeds configured 16-bit Modbus type")
        word = integer & 0xFFFF
        if mapping.get("byte_order", "big").lower() == "little":
            word = ((word & 0xFF) << 8) | (word >> 8)
        return [word]
    if data_type in ("int32", "uint32"):
        integer = int(round(value))
        low, high = (-2147483648, 2147483647) if data_type == "int32" else (0, 4294967295)
        if not low <= integer <= high:
            raise ValueError("Value exceeds configured 32-bit Modbus type")
        raw = integer & 0xFFFFFFFF
    elif data_type == "float32":
        if not math.isfinite(value):
            raise ValueError("Modbus float must be finite")
        raw = int.from_bytes(struct.pack(">f", float(value)), "big")
    else:
        raise ValueError(f"Unsupported Modbus type: {data_type}")
    data = raw.to_bytes(4, "big")
    word_bytes = [data[:2], data[2:]]
    if mapping.get("byte_order", "big").lower() == "little":
        word_bytes = [chunk[::-1] for chunk in word_bytes]
    words = [int.from_bytes(chunk, "big") for chunk in word_bytes]
    if mapping.get("word_order", "big").lower() == "little":
        words.reverse()
    return words


def build_snapshot(config: dict, states: dict[int, PointState], *, frame_seq: int, heartbeat: int,
                   current_page_id: int, capture_ok: bool, page_match_ok: bool,
                   acquisition_ok: bool, model_ready: bool, cycle_ms: int,
                   publish_epoch: float | None = None) -> ModbusSnapshot:
    publish_epoch = time.time() if publish_epoch is None else publish_epoch
    registers: dict[int, int] = {
        0: 1,
        1: heartbeat & 0xFFFF,
        2: (frame_seq >> 16) & 0xFFFF,
        3: frame_seq & 0xFFFF,
        4: current_page_id & 0xFFFF,
        5: int(capture_ok) | (int(page_match_ok) << 1) | (int(acquisition_ok) << 2) | (int(model_ready) << 3),
        6: max(0, min(65535, cycle_ms)),
        7: (int(publish_epoch) >> 16) & 0xFFFF,
        8: int(publish_epoch) & 0xFFFF,
        9: len(config["page"].get("points", [])) & 0xFFFF,
    }
    holding_registers = dict(registers)
    for index in range(GLOBAL_HOLDING_REGISTER_COUNT):
        holding_registers.setdefault(index, registers.get(index, 0))
    discrete: dict[int, bool] = {
        0: capture_ok,
        1: page_match_ok,
        2: acquisition_ok,
        3: model_ready,
    }
    for point in config["page"].get("points", []):
        point_id = int(point["id"])
        state = states.get(point_id, PointState(None, False, 1))
        mapping = point.get("modbus", {})
        table = mapping.get("value_table", "input_register")
        address = int(mapping.get("value_address", point_id - 1))
        target_registers = holding_registers if table == "holding_register" else registers
        if table in ("input_register", "holding_register") and state.value is not None:
            try:
                for offset, word in enumerate(encode_registers(float(state.value), mapping)):
                    target_registers[address + offset] = word
            except (ValueError, OverflowError):
                state = PointState(state.value, False, 6, state.last_success_monotonic, state.last_success_epoch)
        quality_address = mapping.get("quality_address")
        if quality_address is not None:
            target_registers[int(quality_address)] = state.quality_code & 0xFFFF
        age_address = mapping.get("age_address")
        if age_address is not None:
            target_registers[int(age_address)] = state.age_seconds() & 0xFFFF
        valid_address = mapping.get("valid_address")
        if valid_address is not None and table in ("input_register", "holding_register"):
            target_registers[int(valid_address)] = int(state.valid)
    return ModbusSnapshot(input_registers=registers, holding_registers=holding_registers, discrete_inputs=discrete)
