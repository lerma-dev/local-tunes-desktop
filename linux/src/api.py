"""Puente entre pywebview (JavaScript) y la biblioteca local (SQLite)."""
from __future__ import annotations

import subprocess
import threading
import traceback
import webbrowser
from functools import wraps
from pathlib import Path
from typing import Any, Callable

import webview

import src.database as db
import src.scanner as scanner
import src.app_indicator as app_indicator
import src.thumbnails as thumbnails
import src.trash as trash

# Tiempo máximo que la UI espera el escaneo inicial antes de mostrar lo que haya.
INITIAL_SCAN_TIMEOUT = 300


def _safe_api(func: Callable[..., Any]) -> Callable[..., Any]:
    @wraps(func)
    def wrapper(self: "Api", *args: Any, **kwargs: Any) -> Any:
        try:
            return func(self, *args, **kwargs)
        except Exception as exc:  # noqa: BLE001 - la UI necesita el mensaje
            traceback.print_exc()
            return {"ok": False, "error": str(exc)}

    return wrapper


class Api:
    def __init__(self) -> None:
        self._window: Any = None
        self._start_lock = threading.Lock()
        self._scan_lock = threading.RLock()
        self._started = False
        self._initial_scan_done = threading.Event()
        self._suppress_default = False

    # ------------------------------------------------------------------
    # Ciclo de vida
    # ------------------------------------------------------------------
    def _attach_window(self, window: Any) -> None:
        self._window = window

    def _start(self) -> None:
        """Inicializa la base y lanza el escaneo de arranque en segundo plano."""
        with self._start_lock:
            if self._started:
                return
            self._started = True

            db.init_db()
            self._ensure_default_folder()

            thread = threading.Thread(
                target=self._run_initial_scan,
                name="library-initial-scan",
                daemon=True,
            )
            thread.start()

    def _run_initial_scan(self) -> None:
        try:
            # Limpia la papelera antes de escanear la biblioteca.
            try:
                trash.purge_expired()
            except Exception:  # noqa: BLE001 - no bloquear el escaneo
                traceback.print_exc()
            self._scan_all()
        except Exception:  # noqa: BLE001
            traceback.print_exc()
        finally:
            self._initial_scan_done.set()

    # ------------------------------------------------------------------
    # Biblioteca
    # ------------------------------------------------------------------
    def _ensure_default_folder(self) -> None:
        if self._suppress_default:
            return

        music = db.default_music_path()
        if music is None:
            return

        if not music.is_dir():
            db.delete_folders_under(music)
            return

        music_folders = scanner.find_music_folders(music)
        if not music_folders:
            # ~/Music existe pero no tiene audio: no debe mostrar tarjetas.
            db.delete_folders_under(music)
            return

        for folder in music_folders:
            db.add_folder(folder, is_default=True)

    def _scan_all(self) -> None:
        with self._scan_lock:
            # Separa carpetas padre en las subcarpetas que tienen música y
            # respeta las carpetas que el usuario quitó.
            db.expand_folders()

            for folder in db.get_folder_records():
                songs = scanner.scan_folder(folder["path"])
                db.replace_folder_songs(folder["id"], songs)

    def _wait_initial_scan(self) -> None:
        self._initial_scan_done.wait(INITIAL_SCAN_TIMEOUT)

    def _response(self, **extra: Any) -> dict[str, Any]:
        payload = db.get_library_payload()
        folders = payload["folders"]
        total = sum(len(folder["songs"]) for folder in folders)
        return {
            "ok": True,
            "folders": folders,
            "total_songs": total,
            "scanning": not self._initial_scan_done.is_set(),
            **extra,
        }

    @_safe_api
    def get_library(self) -> dict[str, Any]:
        self._start()
        self._wait_initial_scan()
        return self._response()

    @_safe_api
    def refresh_library(self) -> dict[str, Any]:
        self._start()
        self._wait_initial_scan()
        self._ensure_default_folder()
        self._scan_all()
        return self._response(refreshed=True)

    @_safe_api
    def pick_folder(self) -> dict[str, Any]:
        self._start()
        self._wait_initial_scan()

        if self._window is None:
            return {"ok": False, "error": "La ventana no está disponible."}

        try:
            selected = self._window.create_file_dialog(
                webview.FileDialog.FOLDER,
                allow_multiple=False,
            )
        except Exception as exc:  # noqa: BLE001
            traceback.print_exc()
            return {"ok": False, "error": f"No se pudo abrir el selector: {exc}"}

        if not selected:
            return self._response(cancelled=True, added=None, added_folders=[])

        path = selected[0] if isinstance(selected, (list, tuple)) else selected
        if not path:
            return self._response(cancelled=True, added=None, added_folders=[])

        selected_path = db.normalize_path(path)

        # Si se elige una carpeta padre, cada subcarpeta con audio se agrega
        # como tarjeta independiente. La carpeta seleccionada también se agrega
        # si tiene audio directo, pero sin incluir el de sus subcarpetas.
        music_folders = scanner.find_music_folders(selected_path)
        targets = music_folders or [selected_path]

        added_folders: list[str] = []
        added_count = 0

        with self._scan_lock:
            for target in targets:
                record = db.add_folder(
                    target,
                    is_default=db.is_inside_default_music(target),
                    restore_hidden=True,
                )
                if not record["id"]:
                    continue

                songs = scanner.scan_folder(record["path"])
                db.replace_folder_songs(record["id"], songs)
                added_count += len(songs)
                if record["changed"]:
                    added_folders.append(record["path"])

        return self._response(
            cancelled=False,
            added=selected_path,
            added_folders=added_folders,
            added_count=added_count,
            target_count=len(targets),
        )

    @_safe_api
    def remove_folder(self, path: str) -> dict[str, Any]:
        self._start()
        self._wait_initial_scan()

        if not path:
            return {"ok": False, "error": "Ruta de carpeta vacía."}

        with self._scan_lock:
            removed = db.remove_folder(path)

        # Si se quitó la carpeta de música del sistema, no volver a agregarla
        # automáticamente hasta que se reinicie la aplicación.
        default = db.default_music_path()
        if default is not None and db.normalize_path(path) == db.normalize_path(default):
            self._suppress_default = True

        return self._response(removed=removed, path=path)

    @_safe_api
    def clear_library(self) -> dict[str, Any]:
        self._start()
        self._wait_initial_scan()

        with self._scan_lock:
            db.clear_folders()

        # No volver a agregar ~/Music hasta reiniciar la aplicación.
        self._suppress_default = True
        return self._response(cleared=True)

    # ------------------------------------------------------------------
    # Canciones y papelera
    # ------------------------------------------------------------------
    @_safe_api
    def delete_song(self, song_id: int) -> dict[str, Any]:
        """Mueve una canción a la papelera interna y la quita de la biblioteca."""
        self._start()
        self._wait_initial_scan()

        song = db.get_song(song_id)
        if song is None:
            return {"ok": False, "error": "La canción ya no existe en la biblioteca."}

        song_path = Path(song["path"])
        trashed = False

        if song_path.is_file():
            item = trash.move_to_trash(song_path)
            if item is None:
                return {
                    "ok": False,
                    "error": "No se pudo mover la canción a la papelera.",
                }
            trashed = True

        with self._scan_lock:
            db.delete_song(song_id)

        thumbnails.remove_thumbnail(song_path)

        return self._response(deleted=song["path"], trashed=trashed)

    @_safe_api
    def get_trash(self) -> dict[str, Any]:
        try:
            trash.purge_expired()
        except Exception:  # noqa: BLE001 - mostrar la papelera aunque falle
            traceback.print_exc()

        return {
            "ok": True,
            "path": str(trash.TRASH_DIR),
            "max_days": trash.MAX_DAYS,
            "items": trash.list_trash(),
        }

    @_safe_api
    def restore_trash_item(self, item_id: str) -> dict[str, Any]:
        self._start()
        self._wait_initial_scan()

        result = trash.restore(str(item_id))
        if not result.get("ok"):
            return result

        with self._scan_lock:
            self._scan_all()

        payload = self._response(restored=result.get("restored_path"))
        payload["message"] = result.get("message", "")
        return payload

    @_safe_api
    def send_trash_item_to_system(self, item_id: str) -> dict[str, Any]:
        return trash.send_to_system_trash(str(item_id))

    @_safe_api
    def delete_trash_item(self, item_id: str) -> dict[str, Any]:
        return trash.delete_permanently(str(item_id))

    @_safe_api
    def empty_trash(self) -> dict[str, Any]:
        return trash.empty()

    # ------------------------------------------------------------------
    # Carpetas ocultas
    # ------------------------------------------------------------------
    @_safe_api
    def get_hidden_folders(self) -> dict[str, Any]:
        return {"ok": True, "items": db.get_hidden_folder_records()}

    @_safe_api
    def restore_hidden_folder(self, path: str) -> dict[str, Any]:
        self._start()
        self._wait_initial_scan()

        normalized = db.normalize_path(path)
        db.unhide_folder(normalized)
        exists = Path(normalized).is_dir()

        with self._scan_lock:
            if exists:
                db.add_folder(
                    normalized,
                    is_default=db.is_inside_default_music(normalized),
                    restore_hidden=True,
                )
            self._scan_all()

        return self._response(restored=normalized, exists=exists)

    @_safe_api
    def forget_hidden_folder(self, path: str) -> dict[str, Any]:
        """Elimina el registro de hidden_folders sin tocar los archivos."""
        self._start()
        self._wait_initial_scan()

        normalized = db.normalize_path(path)
        removed = db.unhide_folder(normalized)
        return self._response(forgotten=normalized, removed=removed)

    # ------------------------------------------------------------------
    # Preferencias del sistema
    # ------------------------------------------------------------------
    @_safe_api
    def get_background_mode(self) -> dict[str, Any]:
        return {"ok": True, "enabled": app_indicator.is_active()}

    @_safe_api
    def set_background_mode(self, enabled: bool) -> dict[str, Any]:
        ok = app_indicator.set_background_enabled(bool(enabled))
        return {
            "ok": ok,
            "enabled": app_indicator.is_active(),
            "error": None
            if ok
            else "No se pudo iniciar el icono de la bandeja del sistema.",
        }

    # ------------------------------------------------------------------
    # Utilidades del sistema
    # ------------------------------------------------------------------
    def open_external(self, url: str) -> None:
        if isinstance(url, str) and url.startswith(("https://", "http://")):
            webbrowser.open(url)

    @_safe_api
    def open_explorer(self, path: str | None = None) -> dict[str, Any]:
        target = Path(path).expanduser() if path else db.default_music_path()
        if target is None or not target.exists():
            target = Path.home()

        try:
            subprocess.Popen(
                ["xdg-open", str(target)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            return {"ok": True, "path": str(target)}
        except FileNotFoundError:
            return {"ok": False, "error": "xdg-open no está disponible."}

    def app_rendered(self) -> None:
        """La UI avisa que terminó de pintar; no hace falta hacer nada."""
        return None
