import os
import sys
from pathlib import Path

APP_ID = "local-tunes"

def is_production() -> bool:
    """True cuando se ejecuta desde un ejecutable empaquetado con PyInstaller."""
    return bool(getattr(sys, "frozen", False))

def resource_path(rel: str) -> Path:
    # En PyInstaller, _MEIPASS es la carpeta de recursos extraídos.
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return base / rel

def app_data_dir() -> Path:
    """
    Carpeta de datos escribibles.

    - Desarrollo: linux/data
    - Producción: ~/.local/share/local-tunes (o $XDG_DATA_HOME/local-tunes)
    """
    if is_production():
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
        path = base / APP_ID
    else:
        path = Path(__file__).resolve().parent.parent / "data"

    path.mkdir(parents=True, exist_ok=True)
    return path


DATA_DIR = app_data_dir()

DB_PATH = Path(os.environ.get("LOCAL_TUNES_DB", DATA_DIR / "library.db"))
SETTINGS_PATH = Path(os.environ.get("LOCAL_TUNES_SETTINGS", DATA_DIR / "settings.json"))
WEBVIEW_STORAGE = DATA_DIR / "webview"
THUMBAILS_STORAGE = DATA_DIR / "thumbnails"
PAPELERA_STORAGE = DATA_DIR / "papelera"

WEB_ASSETS_DIR = resource_path("app")
WINDOW_ICON = resource_path("icons/l-tunes.png")
TRAY_ICON = resource_path("icons/l-tunes.png")