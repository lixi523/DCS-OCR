from __future__ import annotations

import socketserver
import struct
import threading

from .snapshot import SnapshotStore


class ModbusProtocolError(Exception):
    def __init__(self, code: int):
        self.code = code


def _pack_bits(values: list[bool]) -> bytes:
    packed = bytearray((len(values) + 7) // 8)
    for index, value in enumerate(values):
        if value:
            packed[index // 8] |= 1 << (index % 8)
    return bytes(packed)


def process_pdu(pdu: bytes, unit_id: int, configured_unit_id: int, store: SnapshotStore) -> bytes:
    if not pdu:
        raise ModbusProtocolError(3)
    function = pdu[0]
    if unit_id not in (configured_unit_id, 0):
        raise ModbusProtocolError(11)
    if function in (1, 2, 3, 4):
        if len(pdu) != 5:
            raise ModbusProtocolError(3)
        address, quantity = struct.unpack(">HH", pdu[1:5])
        maximum = 2000 if function in (1, 2) else 125
        if quantity == 0 or quantity > maximum or address + quantity > 65536:
            raise ModbusProtocolError(3)
        table = {1: "coils", 2: "discrete_inputs", 3: "holding_registers", 4: "input_registers"}[function]
        values = store.read(table, address, quantity)
        if function in (1, 2):
            data = _pack_bits([bool(value) for value in values])
        else:
            data = b"".join(struct.pack(">H", int(value) & 0xFFFF) for value in values)
        return bytes((function, len(data))) + data
    if function in (5, 6, 15, 16, 22, 23):
        # 只读网关不实现写功能，统一返回 Modbus 异常码 1（非法功能）。
        raise ModbusProtocolError(1)
    raise ModbusProtocolError(1)


def process_adu(adu: bytes, configured_unit_id: int, store: SnapshotStore) -> bytes:
    if len(adu) < 8:
        raise ValueError("Modbus TCP ADU is shorter than the minimum frame")
    transaction_id, protocol_id, length = struct.unpack(">HHH", adu[:6])
    unit_id = adu[6]
    if protocol_id != 0 or length != len(adu) - 6:
        raise ValueError("Invalid Modbus TCP header")
    try:
        pdu = process_pdu(adu[7:], unit_id, configured_unit_id, store)
    except ModbusProtocolError as exc:
        function = adu[7] if len(adu) > 7 else 0
        pdu = bytes((function | 0x80, exc.code))
    response_length = len(pdu) + 1
    return struct.pack(">HHHB", transaction_id, 0, response_length, unit_id) + pdu


class _ThreadedServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self, address, handler, store, unit_id):
        self.store = store
        self.unit_id = unit_id
        super().__init__(address, handler)


class _ModbusHandler(socketserver.BaseRequestHandler):
    def handle(self):
        while True:
            header = self._receive(7)
            if header is None:
                return
            length = struct.unpack(">H", header[4:6])[0]
            if length < 2 or length > 254:
                return
            body = self._receive(length - 1)
            if body is None:
                return
            server: _ThreadedServer = self.server
            try:
                response = process_adu(header + body, server.unit_id, server.store)
                self.request.sendall(response)
            except (OSError, ValueError):
                return

    def _receive(self, size: int):
        chunks = bytearray()
        while len(chunks) < size:
            block = self.request.recv(size - len(chunks))
            if not block:
                return None
            chunks.extend(block)
        return bytes(chunks)


class ModbusTcpServer:
    def __init__(self, host: str, port: int, unit_id: int, store: SnapshotStore):
        self._server = _ThreadedServer((host, port), _ModbusHandler, store, unit_id)
        self._thread: threading.Thread | None = None

    @property
    def address(self) -> tuple[str, int]:
        return self._server.server_address

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._thread = threading.Thread(target=self._server.serve_forever, name="modbus-tcp", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        if self._thread and self._thread.is_alive():
            self._server.shutdown()
            self._thread.join(timeout=3)
        self._server.server_close()
