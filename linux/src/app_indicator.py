"""Icono de bandeja (AppIndicator) y preferencia de segundo plano."""
from __future__ import annotations

import json
import os
import threading
from pathlib import Path
from typing import Any, Callable

import pystray
from PIL import Image

import src.paths as paths

SETTINGS_PATH = paths.SETTINGS_PATH
DEFAULT_ICON_PATH = paths.TRAY_ICON

window: Any = None
tray_icon: Any = None
_enabled = False
_quitting = False
_settings_lock = threading.Lock()


# ----------------------------------------------------------------------
# Preferencia persistente
# ----------------------------------------------------------------------
def _load_settings() -> dict[str, Any]:
    try:
        data = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}

def is_background_enabled() -> bool:
    """Preferencia guardada: si la app debe quedarse en la bandeja."""
    return bool(_load_settings().get("background_mode", False))

def _save_background_enabled(enabled: bool) -> None:
    with _settings_lock:
        settings = _load_settings()
        settings["background_mode"] = bool(enabled)

        try:
            SETTINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
            tmp_path = SETTINGS_PATH.with_suffix(SETTINGS_PATH.suffix + ".tmp")
            tmp_path.write_text(
                json.dumps(settings, indent=2, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
            tmp_path.replace(SETTINGS_PATH)
        except OSError as exc:
            print(f"[tray] No se pudo guardar la preferencia: {exc}")


def is_active() -> bool:
    """True si la bandeja está activa ahora mismo."""
    return _enabled and tray_icon is not None

# Ventana y reproducción
def attach_window(win: Any) -> None:
    """Registra la ventana de pywebview que controla la bandeja."""
    global window
    window = win

def _call_js(expression: str) -> None:
    """
    Ejecuta JavaScript expuesto por la UI.

    evaluate_js bloquea esperando el callback de WebKit, por eso se llama
    desde un hilo aparte y no desde el hilo principal de GTK.
    """
    win = window
    if win is None:
        return

    def run() -> None:
        try:
            win.evaluate_js(expression)
        except Exception as exc:  # noqa: BLE001 - la bandeja no debe romper la app
            print(f"[tray] No se pudo ejecutar {expression}: {exc}")

    threading.Thread(target=run, daemon=True).start()


def _schedule_on_main(func: Callable[..., Any], *args: Any) -> Any:
    """Ejecuta una operación de GTK/AppIndicator en el hilo principal."""
    if threading.current_thread() is threading.main_thread():
        return func(*args)

    try:
        import gi

        gi.require_version("GLib", "2.0")
        from gi.repository import GLib
    except Exception:  # noqa: BLE001 - sin GLib se intenta directo
        return func(*args)

    done = threading.Event()
    result: dict[str, Any] = {}

    def run() -> bool:
        try:
            result["value"] = func(*args)
        except BaseException as exc:  # noqa: BLE001
            result["error"] = exc
        finally:
            done.set()
        return False

    GLib.idle_add(run)

    if not done.wait(10):
        raise TimeoutError("La bandeja no respondió a tiempo.")

    if "error" in result:
        raise result["error"]
    return result.get("value")


# ----------------------------------------------------------------------
# Menú
# ----------------------------------------------------------------------
def show_window() -> None:
    if window is not None:
        window.show()

def hide_window() -> None:
    if window is not None:
        window.hide()

def toggle_play() -> None:
    _call_js("window.togglePlay && window.togglePlay()")

def next_music() -> None:
    _call_js("window.playNext && window.playNext()")

def back_music() -> None:
    _call_js("window.playPrev && window.playPrev()")

def quit_app() -> None:
    global _quitting
    _quitting = True
    _dispose_tray()

    if window is not None:
        window.destroy()


def on_closing() -> bool:
    """
    Si el segundo plano está activo, cierra a la bandeja.
    Si está desactivado (por defecto), la app se cierra normalmente.
    """
    if _quitting or not is_active():
        return True

    if window is not None:
        window.hide()
    return False


# ----------------------------------------------------------------------
# Arranque / parada
# ----------------------------------------------------------------------
def start_tray(icon_path: str | os.PathLike[str] | None = None) -> bool:
    """
    Inicia el icono de bandeja dentro del GLib loop de pywebview.

    Es idempotente: si ya está activo, no crea otro icono. Si antes se
    desactivó el segundo plano, reutiliza la misma instancia de pystray en
    lugar de registrar un AppIndicator nuevo con el mismo nombre.
    """
    global tray_icon, _enabled

    if is_active():
        return True

    if tray_icon is not None:
        try:
            tray_icon.visible = True
        except Exception as exc:  # noqa: BLE001
            print(f"[tray] No se pudo volver a mostrar el icono de bandeja: {exc}")
            _dispose_tray()
        else:
            _enabled = True
            return True

    path = Path(icon_path) if icon_path is not None else DEFAULT_ICON_PATH

    try:
        image = Image.open(path)
        image.load()
    except Exception as exc:  # noqa: BLE001
        print(f"[tray] No se pudo cargar el icono {path}: {exc}")
        _enabled = False
        return False

    menu = pystray.Menu(
        pystray.MenuItem("Mostrar Local Tunes", show_window, default=True),
        pystray.MenuItem("Ocultar ventana", hide_window),
        pystray.MenuItem("Play/Pause", toggle_play),
        pystray.MenuItem("Siguiente", next_music),
        pystray.MenuItem("Anterior", back_music),
        pystray.MenuItem("Salir", quit_app),
    )

    try:
        icon = pystray.Icon("local_tunes", image, "Local Tunes", menu)
        icon.run_detached()
    except Exception as exc:  # noqa: BLE001
        print(f"[tray] No se pudo iniciar el icono de bandeja: {exc}")
        _enabled = False
        return False

    tray_icon = icon
    _enabled = True
    return True


def stop_tray() -> None:
    """
    Oculta el icono de bandeja sin destruirlo.

    pystray no elimina el AppIndicator de D-Bus al llamar a stop(), así que
    recrearlo con el mismo id impide que vuelva a aparecer. Se conserva la
    instancia oculta y se vuelve a mostrar al reactivar el segundo plano.
    """
    global _enabled

    _enabled = False
    icon = tray_icon

    if icon is None:
        return

    try:
        icon.visible = False
    except Exception:
        pass


def _dispose_tray() -> None:
    """Destruye el icono de bandeja; se usa solo al salir de la aplicación."""
    global tray_icon, _enabled

    _enabled = False
    icon = tray_icon
    tray_icon = None

    if icon is None:
        return

    try:
        icon.visible = False
    except Exception:
        pass

    try:
        icon.stop()
    except Exception:
        pass


def set_background_enabled(enabled: bool) -> bool:
    """
    Activa o desactiva el segundo plano y guarda la preferencia.

    Se llama desde la API de pywebview (hilo aparte), por eso las
    operaciones de bandeja se envían al hilo principal de GTK.
    """
    enabled = bool(enabled)

    if enabled:
        try:
            started = bool(_schedule_on_main(start_tray))
        except Exception as exc:  # noqa: BLE001
            print(f"[tray] No se pudo activar el segundo plano: {exc}")
            started = False

        if not started:
            return False
    else:
        try:
            _schedule_on_main(stop_tray)
        except Exception as exc:  # noqa: BLE001
            print(f"[tray] No se pudo desactivar el segundo plano: {exc}")

    _save_background_enabled(enabled)
    return True
