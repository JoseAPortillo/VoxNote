"""Application entry point.

Run from the project root with:  .venv\\Scripts\\python -m app.main
"""

import os
import sys
import traceback
from datetime import datetime
from pathlib import Path

# torchcodec (usado por PyAnnote) necesita las DLL compartidas de FFmpeg en
# el PATH. Scoop las instala bajo apps/ffmpeg-shared/current/bin; si el proceso
# no las heredó (terminal abierta antes de instalarlas), las añadimos aquí.
_SCOOP_FFMPEG = os.path.expanduser(
    r"~\scoop\apps\ffmpeg-shared\current\bin"
)
if (
    os.path.isdir(_SCOOP_FFMPEG)
    and "ffmpeg-shared" not in os.environ.get("PATH", "")
):
    os.environ["PATH"] = _SCOOP_FFMPEG + os.pathsep + os.environ.get("PATH", "")

from PySide6.QtWidgets import QApplication

from app.ui.app_icon import apply_app_icon, apply_app_user_model_id
from app.ui.main_window import MainWindow
from app.ui.theme import apply_theme, load_dark_setting


def _install_error_log() -> None:
    """Keep unhandled errors on disk: ``pythonw`` has no console to show them."""
    previous = sys.excepthook

    def report(exc_type, exc, tb) -> None:
        try:
            from app.core.config import DATA_DIR

            log = Path(DATA_DIR) / "errors.log"
            log.parent.mkdir(parents=True, exist_ok=True)
            stamp = datetime.now().isoformat(timespec="seconds")
            text = "".join(traceback.format_exception(exc_type, exc, tb))
            with log.open("a", encoding="utf-8") as handle:
                handle.write(f"\n[{stamp}]\n{text}")
        except Exception:  # noqa: BLE001 - logging must never mask the error
            pass
        previous(exc_type, exc, tb)

    sys.excepthook = report


def main() -> int:
    _install_error_log()
    # Before the QApplication exists: the shell files the taskbar entry when the
    # first window appears, and it resolves that entry from the app identity.
    apply_app_user_model_id()
    app = QApplication(sys.argv)
    app.setApplicationName("VoxNote")
    app.setOrganizationName("VoxNote")
    apply_app_icon(app)
    apply_theme(app, load_dark_setting())
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())