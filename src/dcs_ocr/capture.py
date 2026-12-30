from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes
from dataclasses import dataclass


SM_XVIRTUALSCREEN = 76
SM_YVIRTUALSCREEN = 77
SM_CXVIRTUALSCREEN = 78
SM_CYVIRTUALSCREEN = 79
PW_RENDERFULLCONTENT = 2
SRCCOPY = 0x00CC0020
CAPTUREBLT = 0x40000000


class BitmapInfoHeader(ctypes.Structure):
    _fields_ = [
        ("biSize", wintypes.DWORD),
        ("biWidth", wintypes.LONG),
        ("biHeight", wintypes.LONG),
        ("biPlanes", wintypes.WORD),
        ("biBitCount", wintypes.WORD),
        ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD),
        ("biXPelsPerMeter", wintypes.LONG),
        ("biYPelsPerMeter", wintypes.LONG),
        ("biClrUsed", wintypes.DWORD),
        ("biClrImportant", wintypes.DWORD),
    ]


class BitmapInfo(ctypes.Structure):
    _fields_ = [("bmiHeader", BitmapInfoHeader), ("bmiColors", wintypes.DWORD * 3)]


@dataclass(frozen=True)
class WindowInfo:
    handle: int
    title: str
    rect: tuple[int, int, int, int]


class WindowsCapture:
    """Capture a desktop rectangle or a window using Win32 GDI/PrintWindow."""

    def __init__(self):
        if sys.platform != "win32":
            raise RuntimeError("DCS-OCR screen capture is supported on Windows only")
        self.user32 = ctypes.WinDLL("user32", use_last_error=True)
        self.gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
        self.user32.GetDC.argtypes = [wintypes.HWND]
        self.user32.GetDC.restype = wintypes.HDC
        self.user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
        self.user32.ReleaseDC.restype = ctypes.c_int
        self.user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
        self.user32.GetWindowRect.restype = wintypes.BOOL
        self.user32.IsWindowVisible.argtypes = [wintypes.HWND]
        self.user32.IsWindowVisible.restype = wintypes.BOOL
        self.user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
        self.user32.GetWindowTextLengthW.restype = ctypes.c_int
        self.user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        self.user32.GetWindowTextW.restype = ctypes.c_int
        self.user32.GetSystemMetrics.argtypes = [ctypes.c_int]
        self.user32.GetSystemMetrics.restype = ctypes.c_int
        self.user32.PrintWindow.argtypes = [wintypes.HWND, wintypes.HDC, wintypes.UINT]
        self.user32.PrintWindow.restype = wintypes.BOOL
        self.user32.EnumWindows.argtypes = [ctypes.c_void_p, wintypes.LPARAM]
        self.user32.EnumWindows.restype = wintypes.BOOL
        self.gdi32.CreateCompatibleDC.argtypes = [wintypes.HDC]
        self.gdi32.CreateCompatibleDC.restype = wintypes.HDC
        self.gdi32.CreateCompatibleBitmap.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int]
        self.gdi32.CreateCompatibleBitmap.restype = wintypes.HBITMAP
        self.gdi32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
        self.gdi32.SelectObject.restype = wintypes.HGDIOBJ
        self.gdi32.BitBlt.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                     wintypes.HDC, ctypes.c_int, ctypes.c_int, wintypes.DWORD]
        self.gdi32.BitBlt.restype = wintypes.BOOL
        self.gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
        self.gdi32.DeleteObject.restype = wintypes.BOOL
        self.gdi32.DeleteDC.argtypes = [wintypes.HDC]
        self.gdi32.DeleteDC.restype = wintypes.BOOL
        self.gdi32.GetDIBits.argtypes = [wintypes.HDC, wintypes.HBITMAP, wintypes.UINT, wintypes.UINT,
                                         ctypes.c_void_p, ctypes.c_void_p, wintypes.UINT]
        self.gdi32.GetDIBits.restype = ctypes.c_int

    def windows(self) -> list[WindowInfo]:
        found: list[WindowInfo] = []
        callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

        def visit(hwnd, _):
            if not self.user32.IsWindowVisible(hwnd):
                return True
            length = self.user32.GetWindowTextLengthW(hwnd)
            if length <= 0:
                return True
            title = ctypes.create_unicode_buffer(length + 1)
            self.user32.GetWindowTextW(hwnd, title, length + 1)
            rect = wintypes.RECT()
            if self.user32.GetWindowRect(hwnd, ctypes.byref(rect)):
                width = rect.right - rect.left
                height = rect.bottom - rect.top
                if width > 0 and height > 0:
                    found.append(WindowInfo(int(hwnd), title.value, (rect.left, rect.top, width, height)))
            return True

        callback = callback_type(visit)
        self.user32.EnumWindows(callback, 0)
        return found

    def capture_window(self, handle: int):
        rect = wintypes.RECT()
        if not self.user32.GetWindowRect(wintypes.HWND(handle), ctypes.byref(rect)):
            raise OSError("GetWindowRect failed")
        return self._capture(rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top, handle)

    def capture_desktop(self):
        left = self.user32.GetSystemMetrics(SM_XVIRTUALSCREEN)
        top = self.user32.GetSystemMetrics(SM_YVIRTUALSCREEN)
        width = self.user32.GetSystemMetrics(SM_CXVIRTUALSCREEN)
        height = self.user32.GetSystemMetrics(SM_CYVIRTUALSCREEN)
        return self._capture(left, top, width, height, None)

    def _capture(self, left: int, top: int, width: int, height: int, handle: int | None):
        if width <= 0 or height <= 0:
            raise ValueError("Capture rectangle has no area")
        screen_dc = self.user32.GetDC(None)
        if not screen_dc:
            raise OSError("GetDC failed")
        memory_dc = None
        bitmap = None
        previous = None
        try:
            memory_dc = self.gdi32.CreateCompatibleDC(screen_dc)
            if not memory_dc:
                raise OSError(self._api_failure("CreateCompatibleDC"))
            bitmap = self.gdi32.CreateCompatibleBitmap(screen_dc, width, height)
            if not bitmap:
                raise OSError(self._api_failure("CreateCompatibleBitmap"))
            previous = self.gdi32.SelectObject(memory_dc, bitmap)
            self._blit(memory_dc, screen_dc, left, top, width, height, handle)
            self.gdi32.SelectObject(memory_dc, previous)
            return self._bitmap_to_rgb(memory_dc, bitmap, width, height)
        finally:
            if memory_dc and previous:
                self.gdi32.SelectObject(memory_dc, previous)
            if bitmap:
                self.gdi32.DeleteObject(bitmap)
            if memory_dc:
                self.gdi32.DeleteDC(memory_dc)
            self.user32.ReleaseDC(None, screen_dc)

    def _blit(self, memory_dc, screen_dc, left: int, top: int, width: int, height: int, handle: int | None):
        attempts = []
        if handle is not None:
            hwnd = wintypes.HWND(handle)
            attempts.append(("PrintWindow(PW_RENDERFULLCONTENT)",
                             lambda: self.user32.PrintWindow(hwnd, memory_dc, PW_RENDERFULLCONTENT)))
            attempts.append(("PrintWindow(0)", lambda: self.user32.PrintWindow(hwnd, memory_dc, 0)))
        attempts.append(("BitBlt(SRCCOPY|CAPTUREBLT)",
                         lambda: self.gdi32.BitBlt(memory_dc, 0, 0, width, height, screen_dc, left, top,
                                                   SRCCOPY | CAPTUREBLT)))
        attempts.append(("BitBlt(SRCCOPY)",
                         lambda: self.gdi32.BitBlt(memory_dc, 0, 0, width, height, screen_dc, left, top, SRCCOPY)))
        failures = []
        for name, call in attempts:
            ctypes.set_last_error(0)
            if call():
                return
            failures.append(self._api_failure(name))
        raise OSError(f"截图 API 未返回图像（{width}x{height}）：" + "；".join(failures))

    @staticmethod
    def _api_failure(api: str) -> str:
        code = ctypes.get_last_error()
        if not code:
            return f"{api} 失败（Win32 错误码 0）"
        try:
            text = ctypes.FormatError(code).strip()
        except Exception:
            text = ""
        return f"{api} 失败（Win32 错误码 {code}{'：' + text if text else ''}）"

    def _bitmap_to_rgb(self, memory_dc, bitmap, width: int, height: int):
        import numpy as np

        info = BitmapInfo()
        info.bmiHeader.biSize = ctypes.sizeof(BitmapInfoHeader)
        info.bmiHeader.biWidth = width
        info.bmiHeader.biHeight = -height
        info.bmiHeader.biPlanes = 1
        info.bmiHeader.biBitCount = 32
        info.bmiHeader.biCompression = 0
        buffer = ctypes.create_string_buffer(width * height * 4)
        lines = self.gdi32.GetDIBits(
            memory_dc,
            bitmap,
            0,
            height,
            buffer,
            ctypes.byref(info),
            0,
        )
        if lines != height:
            raise OSError(self._api_failure("GetDIBits"))
        bgra = np.frombuffer(buffer, dtype=np.uint8).reshape((height, width, 4))
        return bgra[:, :, [2, 1, 0]].copy()
