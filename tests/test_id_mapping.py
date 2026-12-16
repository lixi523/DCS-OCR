import copy
import json
import struct

import pytest

from dcs_ocr import config as cfg
from dcs_ocr.ui import DcsOcrApp, HELP_TEXT
from dcs_ocr.quality import PointState
from dcs_ocr.snapshot import SnapshotStore, build_snapshot
from test_holding_addresses import read_words


def legacy_config():
    data = copy.deepcopy(cfg.DEFAULT_CONFIG)
    data['modbus'].pop('address_mapping_version', None)
    data['page'].update(anchor_text='MAIN', anchor_region=[0, 0, 5, 5])
    data['page']['points'] = [
        dict(id=1, name='N1', type='numeric', region=[10, 0, 10, 10],
             modbus=dict(value_table='input_register', value_address=16, data_type='scaled_int32',
                         scale=10, word_order='little', byte_order='big', valid_address=2048)),
        dict(id=3, name='N3', type='numeric', region=[30, 0, 10, 10],
             modbus=dict(value_table='input_register', value_address=28, data_type='float32', scale=1)),
    ]
    return data


@pytest.mark.parametrize('point_id,address', [(1, 20), (2, 22), (7, 32)])
def test_address_is_based_on_id(point_id, address):
    assert cfg.point_address_for_id(point_id) == address


@pytest.mark.parametrize('point_id', [0, -1, 31259])
def test_id_address_rejects_out_of_range(point_id):
    with pytest.raises(ValueError):
        cfg.point_address_for_id(point_id)


def test_load_migrates_once_with_exact_durable_backup_and_preserves_numeric_format(tmp_path):
    path = tmp_path / 'config.json'
    original = legacy_config()
    raw = json.dumps(original, ensure_ascii=False, indent=4).encode('utf-8')
    path.write_bytes(raw)
    result = cfg.load_config(path)
    assert result['modbus']['address_mapping_version'] == 1
    points = result['page']['points']
    for point, address in zip(points, [20, 24]):
        mapping = point['modbus']
        assert mapping['value_table'] == 'holding_register'
        assert [mapping[k] for k in ('value_address','valid_address','quality_address','age_address')] == [address, address+1000, address+2000, address+3000]
    assert points[0]['modbus']['data_type'] == 'scaled_int32'
    assert points[0]['modbus']['scale'] == 10
    assert points[0]['modbus']['word_order'] == 'little'
    assert points[1]['modbus']['data_type'] == 'float32'
    assert points[1]['modbus']['scale'] == 1
    for before, after in zip(original['page']['points'], points):
        assert {k:v for k,v in before.items() if k != 'modbus'} == {k:v for k,v in after.items() if k != 'modbus'}
    backup = path.with_suffix('.json.pre-id-fc03.bak')
    assert backup.read_bytes() == raw
    first_bytes = path.read_bytes()
    assert cfg.load_config(path) == result
    assert path.read_bytes() == first_bytes
    points[0]['modbus']['value_address'] = 100
    cfg.save_config(result, path)
    assert cfg.load_config(path)['page']['points'][0]['modbus']['value_address'] == 100
    assert backup.read_bytes() == raw

    store = SnapshotStore()
    store.replace(build_snapshot(result, {1:PointState(12.5, True, 0), 3:PointState(1.0, True, 0)},
                  frame_seq=1, heartbeat=2, current_page_id=1, capture_ok=True, page_match_ok=True,
                  acquisition_ok=True, model_ready=True, cycle_ms=100))
    assert read_words(store, 3, 100, 2) == [125, 0]
    assert struct.unpack('>f', struct.pack('>HH', *read_words(store, 3, 24, 2)))[0] == 1.0


@pytest.mark.parametrize('bad_id', [501, 31259])
def test_invalid_migration_does_not_change_file(tmp_path, bad_id):
    data = legacy_config()
    # ID501 value overlaps ID1 valid; oversized ID exceeds age address space.
    data['page']['points'][1]['id'] = bad_id
    path = tmp_path / 'config.json'
    raw = json.dumps(data).encode()
    path.write_bytes(raw)
    with pytest.raises(ValueError):
        cfg.load_config(path)
    assert path.read_bytes() == raw
    assert not path.with_suffix('.json.pre-id-fc03.bak').exists()


def test_empty_legacy_config_records_migration(tmp_path):
    data = legacy_config()
    data['page']['points'] = []
    path = tmp_path / 'config.json'
    path.write_text(json.dumps(data))
    assert cfg.load_config(path)['modbus']['address_mapping_version'] == 1


def test_allocator_uses_max_id_not_first_free_slot():
    app = DcsOcrApp.__new__(DcsOcrApp)
    app.config = {'page': {'points': [dict(id=7, type='numeric', modbus=cfg.default_point_modbus_mapping(500))]}}
    assert app._next_point_address() == 34


def test_fixed_address_conflict_reports_without_adding_point(monkeypatch):
    app = DcsOcrApp.__new__(DcsOcrApp)
    app.root = object()
    app.config = legacy_config()
    app.config['page']['points'] = [dict(id=1, name='N1', type='numeric', region=[0,0,2,2],
                                        modbus=cfg.default_point_modbus_mapping(22))]
    before = copy.deepcopy(app.config)
    errors = []
    monkeypatch.setattr('dcs_ocr.ui.simpledialog.askstring', lambda *a, **kw: 'N2')
    monkeypatch.setattr('dcs_ocr.ui.simpledialog.askfloat', lambda *a, **kw: kw['initialvalue'])
    monkeypatch.setattr('dcs_ocr.ui.messagebox.showerror', lambda *a, **kw: errors.append(a))
    app._refresh_points = lambda: None
    app._save = lambda: True
    app._add_point([10,10,2,2])
    assert errors
    assert app.config == before


def test_help_lists_all_global_registers_and_fixed_id_defaults():
    for phrase in ('ID1 = 40021', 'ID2 = 40023', 'bit0', 'bit3'):
        assert phrase in HELP_TEXT
    for address in range(40001, 40021):
        assert str(address) in HELP_TEXT
    for phrase in ('映射版本', '心跳', 'FrameSeq', 'Unix', '40020'):
        assert phrase in HELP_TEXT


def test_global_help_table_matches_fc03_words():
    data = copy.deepcopy(cfg.DEFAULT_CONFIG)
    store = SnapshotStore()
    store.replace(build_snapshot(data, {}, frame_seq=0x12345678, heartbeat=9,
                  current_page_id=2, capture_ok=True, page_match_ok=False,
                  acquisition_ok=False, model_ready=True, cycle_ms=1234,
                  publish_epoch=0x67891234))
    assert read_words(store, 3, 0, 20) == [
        1, 9, 0x1234, 0x5678, 2, 9, 1234, 0x6789, 0x1234, 0,
        0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
    ]
    for offset, row in enumerate(HELP_TEXT.split('引用地址 | 协议地址 |')[1].splitlines()[1:21]):
        assert row.startswith(f'{40001 + offset} | {offset} |')


def test_failed_atomic_migration_keeps_original_and_recoverable_backup(monkeypatch, tmp_path):
    path = tmp_path / 'config.json'
    raw = json.dumps(legacy_config()).encode()
    path.write_bytes(raw)
    def fail_replace(*_args):
        raise OSError('replace failed')
    monkeypatch.setattr(cfg.os, 'replace', fail_replace)
    with pytest.raises(OSError, match='replace failed'):
        cfg.load_config(path)
    assert path.read_bytes() == raw
    assert path.with_suffix('.json.pre-id-fc03.bak').read_bytes() == raw


def test_implicit_numeric_encoding_survives_migration(tmp_path):
    data = legacy_config()
    del data['page']['points'][0]['modbus']['data_type']
    path = tmp_path / 'config.json'
    path.write_text(json.dumps(data))
    migrated = cfg.load_config(path)
    mapping = migrated['page']['points'][0]['modbus']
    assert mapping['data_type'] == 'scaled_int32'
    assert mapping['scale'] == 10
    assert mapping['word_order'] == 'little'
