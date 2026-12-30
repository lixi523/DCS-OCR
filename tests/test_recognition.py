import os
import sys
from pathlib import Path

import pytest

from dcs_ocr.recognition import ascii_model_directory


def test_ascii_model_directory_is_returned_unchanged(tmp_path):
    model_dir = tmp_path / "models" / "PP-OCRv6_small_rec"
    model_dir.mkdir(parents=True)
    assert ascii_model_directory(model_dir) == model_dir


@pytest.mark.skipif(sys.platform != "win32", reason="Windows-only Paddle path workaround")
def test_unicode_model_directory_is_mapped_to_ascii_alias(tmp_path):
    model_dir = tmp_path / "力控软件测试" / "PP-OCRv6_small_rec"
    model_dir.mkdir(parents=True)
    (model_dir / "inference.json").write_text("{}", encoding="utf-8")

    alias = ascii_model_directory(model_dir)
    try:
        assert str(alias).isascii()
        assert alias.is_dir()
        assert (alias / "inference.json").read_text(encoding="utf-8") == "{}"
        assert os.path.samefile(alias, model_dir)
        assert ascii_model_directory(model_dir) == alias
    finally:
        if os.path.lexists(alias) and not os.path.samefile(alias, Path(os.getcwd())):
            os.rmdir(alias)