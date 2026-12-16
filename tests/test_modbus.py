import struct
import socket

import pytest

from dcs_ocr.modbus import ModbusTcpServer, process_adu
from dcs_ocr.snapshot import ModbusSnapshot, SnapshotStore, encode_registers


def request(transaction, unit, function, address, quantity):
    pdu = bytes((function,)) + struct.pack(">HH", address, quantity)
    return struct.pack(">HHHB", transaction, 0, len(pdu) + 1, unit) + pdu


def test_read_input_register_response():
    store = SnapshotStore()
    store.replace(ModbusSnapshot(input_registers={16: 0x1234, 17: 0xABCD}))
    response = process_adu(request(7, 1, 4, 16, 2), 1, store)
    assert response == struct.pack(">HHHBBBH", 7, 0, 7, 1, 4, 4, 0x1234) + struct.pack(">H", 0xABCD)


def test_read_discrete_inputs_are_lsb_first():
    store = SnapshotStore()
    store.replace(ModbusSnapshot(discrete_inputs={8: True, 9: False, 10: True}))
    response = process_adu(request(1, 1, 2, 8, 3), 1, store)
    assert response[-2:] == bytes((1, 5))


def test_write_function_is_rejected():
    store = SnapshotStore()
    pdu = bytes((6,)) + struct.pack(">HH", 16, 1)
    adu = struct.pack(">HHHB", 2, 0, len(pdu) + 1, 1) + pdu
    assert process_adu(adu, 1, store)[-2:] == bytes((0x86, 1))


def test_invalid_quantity_returns_exception():
    store = SnapshotStore()
    response = process_adu(request(2, 1, 4, 0, 0), 1, store)
    assert response[-2:] == bytes((0x84, 3))


def test_tcp_server_serves_a_read_request():
    store = SnapshotStore()
    store.replace(ModbusSnapshot(input_registers={16: 321}))
    server = ModbusTcpServer("127.0.0.1", 0, 1, store)
    server.start()
    try:
        with socket.create_connection(server.address, timeout=2) as client:
            client.sendall(request(9, 1, 4, 16, 1))
            header = client.recv(7)
            response_length = struct.unpack(">H", header[4:6])[0]
            body = client.recv(response_length - 1)
        assert header[:4] == struct.pack(">HH", 9, 0)
        assert body == bytes((4, 2)) + struct.pack(">H", 321)
    finally:
        server.stop()


@pytest.mark.parametrize(
    ("mapping", "value", "expected"),
    [
        ({"data_type": "scaled_int32", "scale": 10, "word_order": "big"}, 12.3, [0, 123]),
        ({"data_type": "scaled_int32", "scale": 10, "word_order": "little"}, 12.3, [123, 0]),
        ({"data_type": "int16", "byte_order": "little"}, 0x1234, [0x3412]),
        ({"data_type": "int32", "byte_order": "little", "word_order": "big"}, 0x12345678, [0x3412, 0x7856]),
        ({"data_type": "int16"}, -2, [65534]),
    ],
)
def test_register_encoding(mapping, value, expected):
    assert encode_registers(value, mapping) == expected
