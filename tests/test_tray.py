import queue

from dcs_ocr.tray import TrayController, WM_LBUTTONDBLCLK, _activate_on_double_click


def test_windows_double_click_message_value():
    assert WM_LBUTTONDBLCLK == 0x0203


def test_windows_tray_activation_requires_double_click():
    activations = []
    icon = lambda: activations.append("show")

    assert _activate_on_double_click(icon, 1, single_click_message=1, double_click_message=2) is True
    assert activations == []
    assert _activate_on_double_click(icon, 2, single_click_message=1, double_click_message=2) is True
    assert activations == ["show"]
    assert _activate_on_double_click(icon, 3, single_click_message=1, double_click_message=2) is False


class FakeMenuItem:
    def __init__(self, text, action, default=False):
        self.text = text
        self.action = action
        self.default = default


class FakeMenu:
    def __init__(self, *items):
        self.items = items


class FakeIcon:
    def __init__(self, *args, **kwargs):
        self.args = args
        self.kwargs = kwargs
        self.started = False
        self.stopped = False

    def run_detached(self):
        self.started = True

    def stop(self):
        self.stopped = True


class FakePystray:
    MenuItem = FakeMenuItem
    Menu = FakeMenu

    def __init__(self):
        self.icon = None

    def Icon(self, *args, **kwargs):
        self.icon = FakeIcon(*args, **kwargs)
        return self.icon


def test_tray_commands_and_icon_lifecycle():
    commands = queue.Queue()
    pystray = FakePystray()
    tray = TrayController(commands, pystray_module=pystray)

    tray.start()

    assert pystray.icon.started is True
    menu_items = pystray.icon.kwargs["menu"].items
    assert [item.text for item in menu_items] == ["显示窗口", "退出"]
    assert menu_items[0].default is True
    menu_items[0].action(None, None)
    menu_items[1].action(None, None)
    assert [commands.get_nowait(), commands.get_nowait()] == ["show", "exit"]

    tray.stop()
    assert pystray.icon.stopped is True
