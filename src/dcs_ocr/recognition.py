from __future__ import annotations

import hashlib
import os
import sys
from pathlib import Path


def _short_path(path: Path) -> Path | None:
    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.GetShortPathNameW.argtypes = [wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.DWORD]
    kernel32.GetShortPathNameW.restype = wintypes.DWORD
    buffer = ctypes.create_unicode_buffer(32768)
    length = kernel32.GetShortPathNameW(str(path), buffer, len(buffer))
    if not length or length >= len(buffer):
        return None
    short = Path(buffer.value)
    if str(short).isascii() and short.is_dir():
        return short
    return None


def _junction_path(model_dir: Path) -> Path:
    import _winapi
    import tempfile

    digest = hashlib.sha1(str(model_dir).casefold().encode("utf-8")).hexdigest()[:8]
    prefix = model_dir.name if model_dir.name.isascii() else "model"
    name = f"{prefix}-{digest}"
    candidates = []
    program_data = os.environ.get("ProgramData")
    if program_data:
        candidates.append(Path(program_data) / "DCS-OCR" / "models")
    public = os.environ.get("PUBLIC")
    if public:
        candidates.append(Path(public) / "DCS-OCR" / "models")
    temp = Path(tempfile.gettempdir())
    if str(temp).isascii():
        candidates.append(temp / "DCS-OCR" / "models")
    failures = []
    for base in candidates:
        if not str(base).isascii():
            continue
        link = base / name
        try:
            base.mkdir(parents=True, exist_ok=True)
            if os.path.lexists(link):
                if link.is_dir() and os.path.samefile(link, model_dir):
                    return link
                os.rmdir(link)
            _winapi.CreateJunction(str(model_dir), str(link))
            return link
        except OSError as exc:
            failures.append(f"{link}: {exc}")
    raise RuntimeError(
        "OCR 模型路径包含非 ASCII 字符，Paddle 无法读取，且未能创建 ASCII 访问路径："
        + "；".join(failures)
        + "。请将发布包移动到纯英文路径（如 D:\\DCS-OCR）后重试。"
    )


def ascii_model_directory(model_dir: Path) -> Path:
    """Return an ASCII-only path to the model directory for Paddle inference.

    Paddle's C++ inference loader cannot open model files whose path contains
    non-ASCII characters on Windows, so a Unicode path is mapped to an ASCII
    alias (8.3 short path if enabled, otherwise a directory junction).
    """
    if str(model_dir).isascii() or sys.platform != "win32":
        return model_dir
    short = _short_path(model_dir)
    if short is not None:
        return short
    return _junction_path(model_dir)


class TextRecognizer:
    def __init__(self, model_name: str, model_dir: Path):
        self.model_name = model_name
        self.model_dir = model_dir
        self._model = None

    @property
    def ready(self) -> bool:
        return self._model is not None

    def load(self) -> None:
        if self._model is not None:
            return
        if not self.model_dir.is_dir() or not any(self.model_dir.iterdir()):
            raise FileNotFoundError(
                f"本地 OCR 模型不存在或为空：{self.model_dir}。请先将模型文件放入发布包 models 目录。"
            )
        try:
            from paddleocr import TextRecognition
        except ImportError as exc:
            raise RuntimeError("未安装 PaddleOCR。请使用发布包或按 docs/开发与打包.md 准备环境。") from exc
        self._model = TextRecognition(
            model_name=self.model_name, model_dir=str(ascii_model_directory(self.model_dir)), device="cpu"
        )

    def recognize_many(self, images: list):
        self.load()
        import cv2

        bgr_images = [cv2.cvtColor(image, cv2.COLOR_RGB2BGR) for image in images]
        output = self._model.predict(input=bgr_images, batch_size=max(1, len(bgr_images)))
        result = []
        for item in output:
            nested = item.get("res", {}) if isinstance(item, dict) else {}
            text = item.get("rec_text", nested.get("rec_text", "")) if isinstance(item, dict) else ""
            score = item.get("rec_score", nested.get("rec_score", 0.0)) if isinstance(item, dict) else 0.0
            result.append((str(text), float(score)))
        if len(result) != len(images):
            raise RuntimeError(f"OCR returned {len(result)} results for {len(images)} input regions")
        return result

    def close(self) -> None:
        if self._model is not None:
            self._model.close()
            self._model = None
