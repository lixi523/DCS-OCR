import copy
import json
import tkinter as tk
from tkinter import ttk

import pytest

from dcs_ocr.config import DEFAULT_CONFIG, default_point_modbus_mapping, save_config
from dcs_ocr.ui import DcsOcrApp


@pytest.fixture(scope="module")
def tk_root():
    root = tk.Tk()
    root.withdraw()
    yield root
    root.destroy()


@pytest.mark.parametrize("kind,table", [
    ("numeric", "holding_register"),
    ("numeric", "input_register"),
])
def test_double_click_editor_saves_parameters_without_changing_existing_addresses(monkeypatch, tmp_path, tk_root, kind, table):
    root = tk_root
    try:
        app = DcsOcrApp.__new__(DcsOcrApp)
        app.root = root
        app.config = copy.deepcopy(DEFAULT_CONFIG)
        mapping = default_point_modbus_mapping(28)
        mapping.update(value_table=table, valid_address=1128, quality_address=2128, age_address=3128)
        point = {"id": 1, "name": "Probe", "type": kind, "region": [10, 0, 10, 10],
                 "modbus": mapping}
        app.config["page"].update(anchor_text="MAIN", anchor_region=[0, 0, 5, 5], points=[point])
        app._build_ui()
        root.update_idletasks()
        errors = []
        monkeypatch.setattr("dcs_ocr.ui.messagebox.showerror", lambda *a, **kw: errors.append(a))
        actions = next(w for w in root.winfo_children() if isinstance(w, ttk.Frame))
        button = next(w for w in actions.winfo_children()
                      if isinstance(w, ttk.Button) and w.cget("text") == "重新框选选中点位")
        button.invoke()
        assert not any(isinstance(w, tk.Toplevel) for w in root.winfo_children())

        app.table.selection_set(app.table.get_children()[0])
        saved_path = tmp_path / "config.json"
        app._save = lambda: save_config(app.config, saved_path)
        app._edit_point()
        dialog = next(w for w in root.winfo_children() if isinstance(w, tk.Toplevel))
        fields = dialog.winfo_children()
        assert not any(isinstance(w, tk.Canvas) for w in fields)
        labels = {w.grid_info()["row"]: w.cget("text") for w in fields if isinstance(w, ttk.Label)}
        assert not any("颜色" in label or "去抖" in label for label in labels.values())
        entries = {labels[w.grid_info()["row"]]: w for w in fields if isinstance(w, ttk.Entry)}
        base = 40001 if table == "holding_register" else 30001
        for label, key in (("数值地址", "value_address"), ("有效状态地址", "valid_address"),
                           ("质量码地址", "quality_address"), ("数据年龄地址", "age_address")):
            assert entries[f"{label}（{base}格式）"].get() == str(base + mapping[key])
        target = entries["缩放倍率"]
        target.delete(0, "end")
        target.insert(0, "10")
        before = copy.deepcopy(mapping)
        next(w for w in fields if isinstance(w, ttk.Button) and w.cget("text") == "应用").invoke()
        assert not errors
        saved = json.loads(saved_path.read_text(encoding="utf-8"))["page"]["points"][0]
        expected = dict(before, scale=10)
        assert saved["modbus"] == expected
        assert not dialog.winfo_exists()
    finally:
        for child in root.winfo_children():
            child.destroy()
