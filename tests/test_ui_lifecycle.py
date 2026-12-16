import queue

import pytest

from dcs_ocr.ui import DcsOcrApp


class FakeRoot:
    def __init__(self):
        self.calls = []
        self.scheduled = []

    def iconify(self):
        self.calls.append("iconify")

    def withdraw(self):
        self.calls.append("withdraw")

    def deiconify(self):
        self.calls.append("deiconify")

    def lift(self):
        self.calls.append("lift")

    def after(self, delay, callback, *args):
        self.scheduled.append((delay, callback, args))

    def after_idle(self, callback, *args):
        self.calls.append("after_idle")
        callback(*args)

    def destroy(self):
        self.calls.append("destroy")


@pytest.mark.parametrize("purpose", ["anchor", "numeric"])
def test_region_selection_minimizes_and_delays_capture(purpose):
    app = DcsOcrApp.__new__(DcsOcrApp)
    app.root = FakeRoot()
    app._select_region(purpose)

    assert app.root.calls == ["iconify"]
    delay, callback, args = app.root.scheduled[0]
    assert delay >= 100
    assert callback.__name__ == "_capture_region"
    assert args == (purpose,)


def test_general_frame_capture_keeps_desktop_mode(monkeypatch):
    app = DcsOcrApp.__new__(DcsOcrApp)
    app.mode_var = type("Var", (), {"get": lambda _self: "desktop"})()

    class Capture:
        def capture_desktop(self):
            return "desktop-frame"

    monkeypatch.setattr("dcs_ocr.ui.WindowsCapture", Capture)

    assert app._get_frame() == "desktop-frame"


def test_region_capture_error_restores_main_window(monkeypatch):
    app = DcsOcrApp.__new__(DcsOcrApp)
    app.root = FakeRoot()
    monkeypatch.setattr(app, "_get_region_frame", lambda: (_ for _ in ()).throw(RuntimeError("capture failed")), raising=False)
    errors = []
    monkeypatch.setattr("dcs_ocr.ui.messagebox.showerror", lambda *args, **kwargs: errors.append(args))

    app._capture_region("numeric")

    assert app.root.calls == ["deiconify", "lift"]
    assert errors and "capture failed" in errors[0][1]


def test_region_capture_uses_unique_window_even_when_desktop_mode(monkeypatch):
    app = DcsOcrApp.__new__(DcsOcrApp)
    app.root = FakeRoot()
    app.mode_var = type("Var", (), {"get": lambda _self: "desktop"})()
    app.window_var = type("Var", (), {"get": lambda _self: "DCS"})()
    events = []

    class Capture:
        def windows(self):
            return [type("Window", (), {"title": "DCS - Main", "handle": 42})()]

        def capture_window(self, handle):
            events.append(("window", handle))
            return "frame"

        def capture_desktop(self):
            events.append("desktop")
            return "desktop-frame"

    monkeypatch.setattr("dcs_ocr.ui.WindowsCapture", Capture)
    monkeypatch.setattr(app, "_restore_window", lambda: events.append("restore"))
    monkeypatch.setattr(app, "_show_frame", lambda frame, purpose: events.append(("show", frame, purpose)))

    app._capture_region("numeric")

    assert events == [("window", 42), "restore", ("show", "frame", "numeric")]


@pytest.mark.parametrize("titles", [[], ["DCS A", "DCS B"]])
def test_region_capture_rejects_non_unique_window_and_restores(monkeypatch, titles):
    app = DcsOcrApp.__new__(DcsOcrApp)
    app.root = FakeRoot()
    app.mode_var = type("Var", (), {"get": lambda _self: "desktop"})()
    app.window_var = type("Var", (), {"get": lambda _self: "DCS"})()
    events = []

    class Capture:
        def windows(self):
            return [type("Window", (), {"title": title, "handle": i})()
                    for i, title in enumerate(titles)]

        def capture_window(self, _handle):
            events.append("capture")
            return "frame"

        def capture_desktop(self):
            events.append("desktop")
            return "desktop-frame"

    monkeypatch.setattr("dcs_ocr.ui.WindowsCapture", Capture)
    monkeypatch.setattr(app, "_restore_window", lambda: events.append("restore"))
    monkeypatch.setattr(app, "_show_frame", lambda *_args: events.append("show"))
    monkeypatch.setattr("dcs_ocr.ui.messagebox.showerror", lambda *_args, **_kwargs: events.append("error"))

    app._capture_region("anchor")

    assert events == ["restore", "error"]


def test_region_finish_restores_before_opening_configuration():
    app = DcsOcrApp.__new__(DcsOcrApp)
    app.root = FakeRoot()
    order = []
    dialog = type("Dialog", (), {"destroy": lambda _self: order.append("destroy")})()
    app.root.deiconify = lambda: order.append("restore")
    app._continue_region_setup = lambda purpose, rect: order.append((purpose, rect))

    app._finish_region_selection(dialog, "anchor", [1, 2, 3, 4])

    assert order == ["destroy", "restore", ("anchor", [1, 2, 3, 4])]


def test_reselect_selected_point_region_requires_selection_and_passes_point_id():
    app = DcsOcrApp.__new__(DcsOcrApp)
    calls = []

    class Table:
        selected = ()

        def selection(self):
            return self.selected

        def item(self, _item, _key):
            return (7, "P7")

    app.table = Table()
    app._select_region = lambda purpose: calls.append(purpose)

    app._reselect_selected_point_region()
    assert calls == []

    app.table.selected = ("row7",)
    app._reselect_selected_point_region()
    assert calls == [("point_region", 7)]


def test_reselected_region_only_updates_existing_point_region():
    app = DcsOcrApp.__new__(DcsOcrApp)
    point = {"id": 7, "name": "P7", "type": "numeric", "region": [1, 2, 3, 4],
             "minimum": -10, "maximum": 10,
             "modbus": {"value_table": "holding_register", "value_address": 40}}
    app.config = {"page": {"points": [point]}}
    app.root = FakeRoot()
    app._save_calls = 0
    app._refresh_calls = 0
    app._save = lambda: setattr(app, "_save_calls", app._save_calls + 1)
    app._refresh_points = lambda: setattr(app, "_refresh_calls", app._refresh_calls + 1)
    before = {key: value.copy() if isinstance(value, dict) else value[:] if isinstance(value, list) else value
              for key, value in point.items()}

    app._continue_region_setup(("point_region", 7), [10, 20, 30, 40])

    assert point["region"] == [10, 20, 30, 40]
    assert {key: value for key, value in point.items() if key != "region"} == {
        key: value for key, value in before.items() if key != "region"
    }
    assert app._save_calls == app._refresh_calls == 1


def test_reselected_region_does_not_add_point_if_target_disappeared():
    app = DcsOcrApp.__new__(DcsOcrApp)
    app.config = {"page": {"points": []}}
    app._add_calls = []
    app._add_point = lambda *args: app._add_calls.append(args)
    app._continue_region_setup(("point_region", 999), [10, 20, 30, 40])
    assert app.config["page"]["points"] == []
    assert app._add_calls == []


    app = DcsOcrApp.__new__(DcsOcrApp)
    app.root = FakeRoot()
    order = []
    dialog = type("Dialog", (), {"destroy": lambda _self: order.append("destroy")})()
    app.root.deiconify = lambda: order.append("restore")

    app._cancel_region_selection(dialog)

    assert order == ["destroy", "restore"]


def test_hide_to_tray_keeps_window_visible_when_tray_setup_failed(monkeypatch):
    app = DcsOcrApp.__new__(DcsOcrApp)
    app.root = FakeRoot()
    app._tray_controller = None
    app._tray_error = "icon failed"
    errors = []
    monkeypatch.setattr("dcs_ocr.ui.messagebox.showerror", lambda *args, **kwargs: errors.append(args))

    app._hide_to_tray()

    assert app.root.calls == []
    assert errors and "icon failed" in errors[0][1]


def test_default_point_address_allocator_uses_two_register_slots_for_every_type():
    app = DcsOcrApp.__new__(DcsOcrApp)
    app.config = {"page": {"points": []}}

    assert app._next_point_address() == 20
    app.config["page"]["points"].append({
        "id": 1,
        "name": "N1",
        "type": "numeric",
        "modbus": {
            "value_table": "holding_register",
            "value_address": 20,
            "data_type": "float32",
            "valid_address": 1020,
            "quality_address": 2020,
            "age_address": 3020,
        },
    })
    assert app._next_point_address() == 22


def test_build_ui_includes_help_button(monkeypatch):
    from dcs_ocr import ui

    created = []

    class BuildRoot:
        def columnconfigure(self, *_args, **_kwargs):
            pass

        def rowconfigure(self, *_args, **_kwargs):
            pass

        def title(self, *_args):
            pass

        def geometry(self, *_args):
            pass

        def minsize(self, *_args):
            pass

    class FakeWidget:
        def __init__(self, *_args, **kwargs):
            self.kwargs = kwargs
            self.items = {}
            self.bindings = {}
            created.append(self)

        def grid(self, **_kwargs):
            pass

        def pack(self, **_kwargs):
            pass

        def columnconfigure(self, *_args, **_kwargs):
            pass

        def heading(self, *_args, **_kwargs):
            pass

        def column(self, *_args, **_kwargs):
            pass

        def bind(self, event, callback):
            self.bindings[event] = callback

        def insert(self, *_args, **_kwargs):
            pass

        def configure(self, **_kwargs):
            pass

    monkeypatch.setattr(ui.ttk, "Frame", FakeWidget)
    monkeypatch.setattr(ui.ttk, "LabelFrame", FakeWidget)
    monkeypatch.setattr(ui.ttk, "Label", FakeWidget)
    monkeypatch.setattr(ui.ttk, "Combobox", FakeWidget)
    monkeypatch.setattr(ui.ttk, "Entry", FakeWidget)
    monkeypatch.setattr(ui.ttk, "Button", FakeWidget)
    monkeypatch.setattr(ui.ttk, "Checkbutton", FakeWidget)
    monkeypatch.setattr(ui.ttk, "Treeview", FakeWidget)
    monkeypatch.setattr(ui.tk, "Text", FakeWidget)
    monkeypatch.setattr(ui.tk, "StringVar", lambda **kwargs: type("Var", (), {"set": lambda *_: None, "get": lambda *_: ""})())
    monkeypatch.setattr(ui.tk, "BooleanVar", lambda **kwargs: type("Var", (), {"set": lambda *_: None, "get": lambda *_: False})())
    monkeypatch.setattr(app := DcsOcrApp.__new__(DcsOcrApp), "_refresh_points", lambda: None)
    app.root = BuildRoot()
    app._build_ui()

    assert not any(widget.kwargs.get("text") == "添加 DI 点" for widget in created)
    assert any(widget.kwargs.get("text") == "使用帮助" and widget.kwargs.get("command") == app._show_help for widget in created)
    action_labels = [widget.kwargs.get("text") for widget in created]
    assert action_labels.index("使用帮助") + 1 == action_labels.index("截图预览")
    edit_button = next((widget for widget in created if widget.kwargs.get("text") == "重新框选选中点位"), None)
    assert edit_button is not None
    assert edit_button.kwargs["command"] == app._reselect_selected_point_region
    assert app.table.bindings["<Double-1>"] == app._edit_point


def test_help_window_is_scrollable_read_only_non_modal_and_reused(monkeypatch):
    from dcs_ocr import ui

    app = DcsOcrApp.__new__(DcsOcrApp)
    app.root = FakeRoot()
    app._help_window = None
    windows = []
    frames = []
    texts = []
    scrollbars = []
    buttons = []

    class FakeWidget:
        def __init__(self, *args, **kwargs):
            self.args = args
            self.kwargs = kwargs
            self.calls = []
            self.protocols = {}

        def title(self, value):
            self.calls.append(("title", value))

        def transient(self, parent):
            self.calls.append(("transient", parent))

        def protocol(self, name, callback):
            self.protocols[name] = callback

        def geometry(self, value):
            self.calls.append(("geometry", value))

        def winfo_exists(self):
            return True

        def yview(self, *args):
            self.calls.append(("yview", args))

        def set(self, *args):
            self.calls.append(("set", args))

        def pack(self, **kwargs):
            self.calls.append(("pack", kwargs))

        def insert(self, index, value):
            self.calls.append(("insert", index, value))

        def configure(self, **kwargs):
            self.calls.append(("configure", kwargs))

        def deiconify(self):
            self.calls.append(("deiconify",))

        def lift(self):
            self.calls.append(("lift",))

        def destroy(self):
            self.calls.append(("destroy",))

    def make_window(parent):
        window = FakeWidget(parent)
        windows.append(window)
        return window

    def make_text(parent, **kwargs):
        text = FakeWidget(parent, **kwargs)
        texts.append(text)
        return text

    def make_scrollbar(parent, **kwargs):
        scrollbar = FakeWidget(parent, **kwargs)
        scrollbars.append(scrollbar)
        return scrollbar

    def make_button(parent, **kwargs):
        button = FakeWidget(parent, **kwargs)
        buttons.append(button)
        return button

    monkeypatch.setattr(ui.tk, "Toplevel", make_window)
    monkeypatch.setattr(ui.tk, "Frame", lambda parent: frames.append(FakeWidget(parent)) or frames[-1])
    monkeypatch.setattr(ui.tk, "Text", make_text)
    monkeypatch.setattr(ui.ttk, "Scrollbar", make_scrollbar)
    monkeypatch.setattr(ui.ttk, "Button", make_button)

    app._show_help()

    assert len(windows) == len(frames) == len(texts) == len(scrollbars) == len(buttons) == 1
    assert ("title", "DCS-OCR 使用教程") in windows[0].calls
    assert ("transient", app.root) in windows[0].calls
    assert "grab_set" not in dir(windows[0])
    assert ("configure", {"state": "disabled"}) in texts[0].calls
    content = next(call[2] for call in texts[0].calls if call[0] == "insert")
    for phrase in ("首次配置", "锚点", "重新框选选中点位", "质量码", "40021", "FC03"):
        assert phrase in content
    assert buttons[0].kwargs["text"] == "关闭"
    assert buttons[0].kwargs["command"]
    assert ("configure", {"command": texts[0].yview}) in scrollbars[0].calls

    app._show_help()
    assert len(windows) == 1
    assert ("deiconify",) in windows[0].calls
    assert ("lift",) in windows[0].calls

    windows[0].protocols["WM_DELETE_WINDOW"]()
    assert app._help_window is None
    assert ("destroy",) in windows[0].calls


def test_close_hides_and_exit_command_stops_application():
    app = DcsOcrApp.__new__(DcsOcrApp)
    app.root = FakeRoot()
    app._tray_commands = queue.Queue()
    app._tray_controller = object()
    stopped = []
    app._stop = lambda: stopped.append(True)
    app._tray_controller = type("Tray", (), {"stop": lambda _self: stopped.append("tray")})()

    app._hide_to_tray()
    app._tray_commands.put("show")
    app._tray_commands.put("exit")
    app._process_tray_commands()

    assert app.root.calls == ["withdraw", "deiconify", "lift", "destroy"]
    assert stopped == [True, "tray"]
