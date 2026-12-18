"""Papelera propia de la app.

Los archivos eliminados no se borran: se mueven a ``PAPELERA_STORAGE`` y se
registran en ``manifest.json`` para poder restaurarlos.

Cada registro guarda ``recicle_bin_show``:

- ``true``  -> el archivo está en la papelera interna y se muestra en la app.
- ``false`` -> el archivo ya se envió a la papelera del sistema. El registro se
  conserva como "lápida" para que, si el usuario lo restaura desde el sistema y
  lo vuelve a eliminar en la app, se reactive en lugar de fallar con una ruta
  que ya no existe.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import src.paths as paths

TRASH_DIR = paths.PAPELERA_STORAGE
MANIFEST_NAME = "manifest.json"
MAX_DAYS = 30

_lock = threading.RLock()


def _ensure_dir() -> None:
    TRASH_DIR.mkdir(parents=True, exist_ok=True)


def _manifest_path() -> Path:
    return TRASH_DIR / MANIFEST_NAME


def _read_manifest() -> list[dict[str, Any]]:
    try:
        data = json.loads(_manifest_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []

    items = data.get("items") if isinstance(data, dict) else data
    if not isinstance(items, list):
        return []

    return [
        item
        for item in items
        if isinstance(item, dict) and item.get("id") and item.get("name")
    ]


def _write_manifest(items: list[dict[str, Any]]) -> bool:
    try:
        _ensure_dir()
        tmp_path = _manifest_path().with_suffix(".tmp")
        tmp_path.write_text(
            json.dumps({"items": items}, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        os.replace(tmp_path, _manifest_path())
        return True
    except OSError:
        return False


def _exists(path: Path) -> bool:
    """True si la entrada existe, incluso si es un enlace simbólico roto."""
    return os.path.lexists(path)


def _safe_trash_path(item_id: str) -> Path | None:
    """Resuelve un id dentro de la papelera y evita rutas fuera de ella.

    No se resuelve el último componente a propósito: una canción puede ser un
    enlace simbólico y ``resolve()`` la convertiría en su destino real, fuera
    de la papelera.
    """
    if not item_id or Path(item_id).name != item_id or item_id in {".", ".."}:
        return None

    try:
        root = Path(os.path.realpath(TRASH_DIR))
        candidate = root / item_id
    except OSError:
        return None

    return candidate if candidate.parent == root else None


def _same_path(first: Any, second: Any) -> bool:
    if not first or not second:
        return False
    return os.path.normpath(str(first)) == os.path.normpath(str(second))


def _unique_name(file_name: str) -> str:
    name = Path(file_name).name or "archivo"
    stem = Path(name).stem
    suffix = Path(name).suffix
    candidate = name
    counter = 2

    while _exists(TRASH_DIR / candidate):
        candidate = f"{stem} ({counter}){suffix}"
        counter += 1

    return candidate


def _append_suffix(path: Path, suffix: str) -> Path:
    candidate = path.with_name(f"{path.stem}{suffix}{path.suffix}")
    counter = 2

    while candidate.exists():
        candidate = path.with_name(f"{path.stem}{suffix} ({counter}){path.suffix}")
        counter += 1

    return candidate


def _days_left(deleted_at: Any) -> int:
    try:
        moment = datetime.fromisoformat(str(deleted_at))
    except (TypeError, ValueError):
        return MAX_DAYS

    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)

    elapsed = (datetime.now(timezone.utc) - moment.astimezone(timezone.utc)).total_seconds()
    return max(0, MAX_DAYS - int(elapsed // 86400))


def _send_to_system_trash(path: Path) -> bool:
    """Envía un archivo a la papelera del sistema. No borra si falla."""
    if not _exists(path):
        return False

    try:
        result = subprocess.run(
            ["gio", "trash", str(path)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=30,
        )
        if result.returncode == 0 and not path.exists():
            return True
    except (OSError, subprocess.SubprocessError):
        pass

    try:
        from send2trash import send2trash

        send2trash(str(path))
        return not path.exists()
    except Exception:
        return False


def _item_is_visible(item: dict[str, Any]) -> bool:
    return bool(item.get("recicle_bin_show", True))


def move_to_trash(source_path: str | os.PathLike[str]) -> dict[str, Any] | None:
    """Mueve un archivo a la papelera interna y devuelve su registro."""
    source = Path(source_path).expanduser()

    try:
        if not source.is_file() and not source.is_symlink():
            return None
    except OSError:
        return None

    original_path = str(source.absolute())

    with _lock:
        try:
            _ensure_dir()
            stored_name = _unique_name(source.name)
            destination = TRASH_DIR / stored_name
            shutil.move(str(source), str(destination))
        except OSError:
            return None

        item = {
            "id": stored_name,
            "name": source.name,
            "original_path": original_path,
            "deleted_at": datetime.now(timezone.utc).isoformat(),
            "size": destination.stat().st_size if destination.exists() else 0,
            "recicle_bin_show": True,
        }

        items = _read_manifest()

        # Si existe una "lápida" de este mismo archivo (enviado antes a la
        # papelera del sistema), se reactiva en vez de duplicar el registro.
        reactivated = False
        for index, previous in enumerate(items):
            if not _same_path(previous.get("original_path"), original_path):
                continue

            previous_file = _safe_trash_path(previous["id"])
            if _item_is_visible(previous) and previous_file and _exists(previous_file):
                continue

            items[index] = item
            reactivated = True
            break

        if not reactivated:
            items.append(item)

        # Si no se puede registrar, se devuelve el archivo a su sitio.
        if not _write_manifest(items):
            try:
                shutil.move(str(destination), str(source))
            except OSError:
                pass
            return None

    return item


def list_trash() -> list[dict[str, Any]]:
    """
    Lista los archivos que están en la papelera interna.

    Los registros con ``recicle_bin_show = false`` ya fueron enviados a la
    papelera del sistema, así que no se muestran aquí.
    """
    with _lock:
        _ensure_dir()
        manifest = _read_manifest()
        visible: list[dict[str, Any]] = []
        known_ids: set[str] = set()
        manifest_changed = False
        kept: list[dict[str, Any]] = []

        for item in manifest:
            known_ids.add(item["id"])
            path = _safe_trash_path(item["id"])
            if path is None or not _exists(path):
                # Si el archivo ya no está y aún se mostraba, se conserva como
                # lápida para detectar una futura restauración del sistema.
                if _item_is_visible(item):
                    item["recicle_bin_show"] = False
                    manifest_changed = True
                kept.append(item)
                continue

            # Si el archivo volvió a aparecer en la papelera interna (por
            # ejemplo, el usuario lo restauró desde la papelera del sistema,
            # que lo devuelve a esta carpeta), se reactiva el registro.
            if not _item_is_visible(item):
                item["recicle_bin_show"] = True
                manifest_changed = True

            kept.append(item)

            try:
                size = path.stat().st_size
            except OSError:
                size = 0

            visible.append(
                {
                    "id": item["id"],
                    "name": item.get("name") or item["id"],
                    "original_path": item.get("original_path") or "",
                    "deleted_at": item.get("deleted_at") or "",
                    "size": size,
                    "days_left": _days_left(item.get("deleted_at")),
                    "recicle_bin_show": True,
                }
            )

        if manifest_changed:
            _write_manifest(kept)

        # Archivos que están en la carpeta pero no en el manifiesto.
        try:
            for path in TRASH_DIR.iterdir():
                if (
                    not _exists(path)
                    or path.is_dir()
                    or path.name == MANIFEST_NAME
                ):
                    continue
                if path.name.endswith(".tmp") or path.name in known_ids:
                    continue

                try:
                    stat = path.stat()
                except OSError:
                    continue

                deleted_at = datetime.fromtimestamp(
                    stat.st_mtime, tz=timezone.utc
                ).isoformat()
                visible.append(
                    {
                        "id": path.name,
                        "name": path.name,
                        "original_path": "",
                        "deleted_at": deleted_at,
                        "size": stat.st_size,
                        "days_left": _days_left(deleted_at),
                        "recicle_bin_show": True,
                    }
                )
        except OSError:
            pass

        visible.sort(key=lambda item: item.get("deleted_at", ""), reverse=True)
        return visible


def restore(item_id: str) -> dict[str, Any]:
    """Devuelve un archivo de la papelera interna a su ubicación original."""
    with _lock:
        source = _safe_trash_path(item_id)
        if source is None or not _exists(source):
            return {
                "ok": False,
                "message": "El archivo ya no está en la papelera interna.",
                "restored_path": "",
            }

        items = _read_manifest()
        item = next((entry for entry in items if entry["id"] == item_id), None)

        original = (item or {}).get("original_path") or ""
        if not original:
            return {
                "ok": False,
                "message": "No se conoce la ubicación original.",
                "restored_path": "",
            }

        destination = Path(original).expanduser()
        try:
            destination.parent.mkdir(parents=True, exist_ok=True)
        except OSError:
            return {
                "ok": False,
                "message": "No se pudo crear la carpeta de destino.",
                "restored_path": "",
            }

        if destination.exists():
            destination = _append_suffix(destination, " (restaurado)")

        try:
            shutil.move(str(source), str(destination))
        except OSError:
            return {
                "ok": False,
                "message": "No se pudo restaurar la canción.",
                "restored_path": "",
            }

        _write_manifest([entry for entry in items if entry["id"] != item_id])
        return {"ok": True, "message": "", "restored_path": str(destination)}


def send_to_system_trash(item_id: str) -> dict[str, Any]:
    """Mueve un archivo de la papelera interna a la papelera del sistema."""
    with _lock:
        source = _safe_trash_path(item_id)
        if source is None or not _exists(source):
            return {
                "ok": False,
                "message": "El archivo ya no está en la papelera interna.",
                "system_trash": False,
            }

        items = _read_manifest()
        item = next((entry for entry in items if entry["id"] == item_id), None)

        if not _send_to_system_trash(source):
            return {
                "ok": False,
                "message": "No se pudo enviar a la papelera del sistema.",
                "system_trash": False,
            }

        if item is not None:
            item["recicle_bin_show"] = False
            _write_manifest(items)

        return {
            "ok": True,
            "message": "",
            "system_trash": True,
            "name": (item or {}).get("name") or item_id,
        }


def delete_permanently(item_id: str) -> dict[str, Any]:
    """Borra un archivo de la papelera interna sin pasar por la del sistema."""
    with _lock:
        source = _safe_trash_path(item_id)
        if source is None:
            return {
                "ok": False,
                "message": "Identificador de papelera no válido.",
            }

        items = _read_manifest()
        item = next((entry for entry in items if entry["id"] == item_id), None)

        if _exists(source):
            try:
                source.unlink()
            except OSError:
                return {
                    "ok": False,
                    "message": "No se pudo borrar el archivo.",
                }

        _write_manifest([entry for entry in items if entry["id"] != item_id])
        return {
            "ok": True,
            "message": "",
            "name": (item or {}).get("name") or item_id,
        }


def empty() -> dict[str, Any]:
    """Envía todo el contenido visible de la papelera a la del sistema."""
    with _lock:
        _ensure_dir()
        items = _read_manifest()
        sent = 0
        failed = 0

        for item in items:
            if not _item_is_visible(item):
                continue

            path = _safe_trash_path(item["id"])
            if path is None or not _exists(path):
                item["recicle_bin_show"] = False
                continue

            if _send_to_system_trash(path):
                item["recicle_bin_show"] = False
                sent += 1
            else:
                failed += 1

        _write_manifest(items)
        return {"ok": True, "count": sent, "failed": failed}


def purge_expired() -> int:
    """Envía a la papelera del sistema los archivos con más de MAX_DAYS."""
    with _lock:
        items = _read_manifest()
        removed = 0

        for item in items:
            if not _item_is_visible(item):
                continue

            path = _safe_trash_path(item["id"])
            if path is None or not _exists(path):
                item["recicle_bin_show"] = False
                continue

            if _days_left(item.get("deleted_at")) > 0:
                continue

            if _send_to_system_trash(path):
                item["recicle_bin_show"] = False
                removed += 1

        _write_manifest(items)
        return removed
