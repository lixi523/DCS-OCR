from __future__ import annotations

from pathlib import Path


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
        self._model = TextRecognition(model_name=self.model_name, model_dir=str(self.model_dir), device="cpu")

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
