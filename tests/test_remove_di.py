import copy
import json
import struct

import pytest

from dcs_ocr import config as cfg
from dcs_ocr.modbus import process_adu
from dcs_ocr.quality import PointState
from dcs_ocr.snapshot import SnapshotStore, build_snapshot, encode_registers
from dcs_ocr.ui import HELP_TEXT


def mixed_config(marked=True):
    config = copy.deepcopy(cfg.DEFAULT_CONFIG)
    if not marked:
        config['modbus'].pop('address_mapping_version', None)
    config['page'].update(anchor_text='MAIN', anchor_region=[0, 0, 8, 8])
    config['page']['points'] = [
        dict(id=2, name='N2', type='numeric', region=[10, 0, 8, 8], minimum=-100, maximum=100,
             modbus=dict(cfg.default_point_modbus_mapping(100), scale=10, word_order='little')),
        dict(id=3, name='OldDI', type='color_state', region=[20, 0, 8, 8],
             on_color='#00ff00', off_color='#808080',
             modbus=dict(value_table='discrete_input', value_address=8)),
        dict(id=7, name='N7', type='numeric', region=[30, 0, 8, 8],
             modbus=dict(value_table='input_register', value_address=50, data_type='scaled_int32', scale=10)),
    ]
    return config


@pytest.mark.parametrize('marked', [True, False])
def test_load_removes_di_with_exact_backup_and_preserves_all_numeric_fields(tmp_path, marked):
    config = mixed_config(marked)
    expected = [copy.deepcopy(p) for p in config['page']['points'] if p['type'] == 'numeric']
    path = tmp_path / 'config.json'
    raw = json.dumps(config, ensure_ascii=False, indent=4).encode('utf-8')
    path.write_bytes(raw)
    old_backup = path.with_suffix('.json.bak')
    old_backup.write_bytes(b'previous backup')
    loaded = cfg.load_config(path)
    assert loaded['page']['points'] == expected
    assert loaded['capture'] == config['capture']
    assert loaded['recognition'] == config['recognition']
    backup = path.with_suffix('.json.pre-remove-di.bak')
    assert backup.read_bytes() == raw
    first = path.read_bytes()
    assert cfg.load_config(path) == loaded
    assert path.read_bytes() == first
    assert loaded['page']['points'] == expected
    # Regular saves must not rotate away the dedicated removal backup.
    cfg.save_config(loaded, path)
    assert backup.read_bytes() == raw


def test_load_removes_all_di_points(tmp_path):
    config = mixed_config()
    config['page']['points'] = [config['page']['points'][1]]
    path = tmp_path / 'config.json'
    path.write_text(json.dumps(config))
    assert cfg.load_config(path)['page']['points'] == []


def test_numeric_only_config_is_untouched(tmp_path):
    config = mixed_config()
    config['page']['points'] = [config['page']['points'][0]]
    path = tmp_path / 'config.json'
    raw = json.dumps(config).encode()
    path.write_bytes(raw)
    assert cfg.load_config(path) == config
    assert path.read_bytes() == raw
    assert not path.with_suffix('.json.pre-remove-di.bak').exists()


def test_failed_di_removal_keeps_original_and_backup(tmp_path, monkeypatch):
    path = tmp_path / 'config.json'
    raw = json.dumps(mixed_config()).encode()
    path.write_bytes(raw)
    def fail_replace(*_args):
        raise OSError('replace failed')
    monkeypatch.setattr(cfg.os, 'replace', fail_replace)
    with pytest.raises(OSError, match='replace failed'):
        cfg.load_config(path)
    assert path.read_bytes() == raw
    assert path.with_suffix('.json.pre-remove-di.bak').read_bytes() == raw


def test_invalid_remaining_numeric_config_is_not_saved(tmp_path):
    config = mixed_config()
    config['page']['points'][0]['region'] = [0, 0, 0, 1]
    path = tmp_path / 'config.json'
    raw = json.dumps(config).encode()
    path.write_bytes(raw)
    with pytest.raises(ValueError):
        cfg.load_config(path)
    assert path.read_bytes() == raw


def test_validate_rejects_di_points():
    with pytest.raises(ValueError, match='Unsupported point type'):
        cfg.validate_config(mixed_config())


def test_help_has_no_di_controls_and_keeps_global_register_table():
    for word in ('DI', '吸管', 'ON/OFF', '去抖', '颜色'):
        assert word not in HELP_TEXT
    for address in range(40001, 40021):
        assert str(address) in HELP_TEXT


def test_numeric_snapshot_and_global_discrete_status_survive_removal(tmp_path):
    path = tmp_path / 'config.json'
    path.write_text(json.dumps(mixed_config()))
    config = cfg.load_config(path)
    store = SnapshotStore()
    store.replace(build_snapshot(config, {2: PointState(12.5, True, 0), 7: PointState(7.5, True, 0)},
                  frame_seq=1, heartbeat=7, current_page_id=1, capture_ok=True,
                  page_match_ok=True, acquisition_ok=True, model_ready=True, cycle_ms=100))
    assert store.read('holding_registers', 100, 2) == encode_registers(12.5, config['page']['points'][0]['modbus'])
    assert store.read('input_registers', 50, 2) == [0, 75]
    assert store.read('holding_registers', 9, 1) == [2]
    assert store.read('discrete_inputs', 8, 1) == [False]
    pdu = bytes([2]) + struct.pack('>HH', 0, 8)
    adu = struct.pack('>HHHB', 1, 0, len(pdu) + 1, 1) + pdu
    assert process_adu(adu, 1, store)[7:] == bytes([2, 1, 15])


def test_repeated_di_import_keeps_each_original_backup(tmp_path):
    path = tmp_path / 'config.json'
    first = json.dumps(mixed_config()).encode()
    path.write_bytes(first)
    cfg.load_config(path)
    second_config = mixed_config()
    second_config['page']['points'][1]['name'] = 'AnotherDI'
    second = json.dumps(second_config).encode()
    path.write_bytes(second)
    cfg.load_config(path)
    originals = {p.read_bytes() for p in tmp_path.glob('config.json.pre-remove-di.bak*')}
    assert {first, second} <= originals
