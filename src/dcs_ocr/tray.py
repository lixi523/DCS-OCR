from __future__ import annotations

import queue
import sys


WM_LBUTTONDBLCLK = 0x0203


def _activate_on_double_click(icon, message: int, *, single_click_message: int, double_click_message: int) -> bool:
    if message == double_click_message:
        icon()
        return True
    return message == single_click_message


class TrayController:
    def __init__(self, commands: queue.Queue[str], *, pystray_module=None):
        self.commands = commands
        self._pystray = pystray_module
        self._custom_pystray = pystray_module is not None
        self._icon = None

    def start(self) -> None:
        if self._pystray is None:
            import pystray

            self._pystray = pystray
        from PIL import Image, ImageDraw

        image = Image.new("RGB", (64, 64), "#238b95")
        draw = ImageDraw.Draw(image)
        draw.rounded_rectangle((8, 8, 56, 56), radius=10, fill="#14545c")
        draw.text((17, 23), "OCR", fill="white")
        menu = self._pystray.Menu(
            self._pystray.MenuItem("显示窗口", self._show, default=True),
            self._pystray.MenuItem("退出", self._exit),
        )
        self._icon = self._create_icon(image, menu)
        self._icon.run_detached()

    def _create_icon(self, image, menu):
        if self._custom_pystray or sys.platform != "win32":
            return self._pystray.Icon("DCS-OCR", image, "DCS-OCR", menu=menu)

        from pystray import _win32
        from pystray._util import win32

        class DoubleClickIcon(_win32.Icon):
            def _on_notify(self, wparam, lparam):
                handled = _activate_on_double_click(
                    self,
                    lparam,
                    single_click_message=win32.WM_LBUTTONUP,
                    double_click_message=WM_LBUTTONDBLCLK,
                )
                if not handled:
                    super()._on_notify(wparam, lparam)

        return DoubleClickIcon("DCS-OCR", image, "DCS-OCR", menu=menu)

    def stop(self) -> None:
        if self._icon is not None:
            self._icon.stop()
            self._icon = None

    def _show(self, _icon, _item) -> None:
        self.commands.put("show")

    def _exit(self, _icon, _item) -> None:
        self.commands.put("exit")
