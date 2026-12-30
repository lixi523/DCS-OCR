import ctypes

import pytest

from dcs_ocr.capture import WindowsCapture


class FakeDll:
    def __init__(self, **results):
        self.results = results
        self.calls = []

    def __getattr__(self, name):
        def call(*args):
            self.calls.append(name)
            if name in self.results:
                return self.results[name](*args) if callable(self.results[name]) else self.results[name]
            return 1
        return call


def make_capture(user32=None, gdi32=None):
    capture = object.__new__(WindowsCapture)
    capture.user32 = user32 or FakeDll()
    capture.gdi32 = gdi32 or FakeDll(GetDIBits=lambda *_args: 10)
    capture._bitmap_to_rgb = lambda _dc, _bitmap, width, height: (width, height)
    return capture


def test_window_capture_falls_back_to_screen_bitblt_when_printwindow_fails():
    user32 = FakeDll(GetDC=1, PrintWindow=0)
    gdi32 = FakeDll(BitBlt=1, GetDIBits=lambda *_args: 10)
    capture = make_capture(user32=user32, gdi32=gdi32)

    assert capture._capture(0, 0, 20, 10, handle=123) == (20, 10)
    assert user32.calls.count("PrintWindow") == 2
    assert gdi32.calls.count("BitBlt") == 1


def test_capture_reports_each_failed_api_with_win32_error_code():
    def fail(*_args):
        ctypes.set_last_error(5)
        return 0

    user32 = FakeDll(GetDC=1, PrintWindow=fail)
    gdi32 = FakeDll(BitBlt=fail)
    capture = make_capture(user32=user32, gdi32=gdi32)

    with pytest.raises(OSError) as excinfo:
        capture._capture(0, 0, 20, 10, handle=123)
    message = str(excinfo.value)
    assert "20x10" in message
    assert "PrintWindow(PW_RENDERFULLCONTENT)" in message
    assert "BitBlt(SRCCOPY|CAPTUREBLT)" in message
    assert "BitBlt(SRCCOPY)" in message
    assert "Win32 错误码 5" in message


def test_desktop_capture_retries_bitblt_without_captureblt():
    gdi32 = FakeDll(BitBlt=lambda *_args: 0 if _args[-1] & 0x40000000 else 1,
                    GetDIBits=lambda *_args: 10)
    capture = make_capture(gdi32=gdi32)

    assert capture._capture(0, 0, 20, 10, handle=None) == (20, 10)
    assert gdi32.calls.count("BitBlt") == 2
