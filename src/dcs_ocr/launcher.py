from __future__ import annotations

import os
from pathlib import Path
import sys


_dll_directory_handles = []


def configure_frozen_dll_search() -> None:
    """Make DLLs bundled in nested PyInstaller directories discoverable."""
    if not getattr(sys, "frozen", False) or not hasattr(os, "add_dll_directory"):
        return
    internal_directory = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    directories = {internal_directory}
    directories.update(path.parent for path in internal_directory.rglob("*.dll"))
    path_entries = [str(path) for path in sorted(directories)]
    for path in path_entries:
        try:
            _dll_directory_handles.append(os.add_dll_directory(path))
        except OSError:
            continue
    os.environ["PATH"] = os.pathsep.join(path_entries + [os.environ.get("PATH", "")])


configure_frozen_dll_search()

from dcs_ocr.__main__ import configure_logging
from dcs_ocr.ui import main


def run():
    configure_logging()
    main()


if __name__ == "__main__":
    run()
