"""
Acceso a la biblioteca persistente (SQLite).

- La carpeta de música del usuario (~/Music, ~/Música o ~/Musica) se detecta
  automáticamente. Cada subcarpeta con audio se registra como tarjeta propia
  con is_default = 1.
- Las carpetas que el usuario agrega manualmente desde el botón se registran
  con is_default = 0 (salvo que estén dentro de la carpeta de música personal).
"""
from __future__ import annotations

import os
import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import src.paths as paths
import src.scanner as scanner
import src.thumbnails as thumbnails

DB_PATH = paths.DB_PATH

_conn_lock = threading.RLock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS folders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    path TEXT NOT NULL UNIQUE COLLATE NOCASE,
    is_default INTEGER NOT NULL DEFAULT 0,
    added_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS songs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    folder_id INTEGER NOT NULL,
    path TEXT NOT NULL,
    title TEXT NOT NULL,
    artist TEXT NOT NULL DEFAULT 'Artista Desconocido',
    album TEXT NOT NULL DEFAULT '',
    duration REAL NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (folder_id) REFERENCES folders(id) ON DELETE CASCADE,
    UNIQUE (folder_id, path)
);

CREATE INDEX IF NOT EXISTS idx_songs_folder ON songs(folder_id);
CREATE INDEX IF NOT EXISTS idx_songs_title ON songs(title COLLATE NOCASE);

-- Carpetas que el usuario quitó de la biblioteca. Se conservan para que el
-- escaneo automático de Música no las vuelva a agregar.
CREATE TABLE IF NOT EXISTS hidden_folders (
    path TEXT PRIMARY KEY COLLATE NOCASE
);

PRAGMA user_version = 4;
"""


def _connect() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


@contextmanager
def _connection():
    """Conexión corta y segura entre hilos."""
    with _conn_lock:
        conn = _connect()
        try:
            with conn:
                yield conn
        finally:
            conn.close()


def init_db() -> None:
    with _connection() as conn:
        conn.executescript(SCHEMA)


def normalize_path(path: str | os.PathLike[str]) -> str:
    """Devuelve una ruta absoluta y sin barra final."""
    return str(Path(path).expanduser().resolve())


def default_music_path() -> Path | None:
    """Carpeta de música del usuario según el idioma del escritorio."""
    home = Path.home()
    for name in ("Music", "Música", "Musica"):
        candidate = home / name
        if candidate.is_dir():
            return candidate
    return None


def is_inside_default_music(path: str | os.PathLike[str]) -> bool:
    default = default_music_path()
    if default is None:
        return False
    try:
        Path(path).expanduser().resolve().relative_to(default.resolve())
        return True
    except (ValueError, OSError):
        return False


def add_folder(
    path: str | os.PathLike[str],
    is_default: bool = False,
    restore_hidden: bool = False,
) -> dict[str, Any]:
    """
    Registra una carpeta con audio.

    restore_hidden=True vuelve a mostrar una carpeta que el usuario había
    quitado (por ejemplo, al importar de nuevo su carpeta padre).
    """
    normalized = normalize_path(path)
    with _connection() as conn:
        restored = False
        if restore_hidden:
            cur = conn.execute(
                "DELETE FROM hidden_folders WHERE path = ?",
                (normalized,),
            )
            restored = cur.rowcount > 0
        else:
            hidden = conn.execute(
                "SELECT 1 FROM hidden_folders WHERE path = ?",
                (normalized,),
            ).fetchone()
            if hidden:
                return {
                    "id": None,
                    "path": normalized,
                    "is_default": 0,
                    "added_at": None,
                    "changed": False,
                }

        cur = conn.execute(
            "INSERT OR IGNORE INTO folders (path, is_default) VALUES (?, ?)",
            (normalized, 1 if is_default else 0),
        )
        inserted = cur.rowcount > 0

        if is_default:
            conn.execute(
                "UPDATE folders SET is_default = 1 WHERE path = ?",
                (normalized,),
            )

        row = conn.execute(
            "SELECT id, path, is_default, added_at FROM folders WHERE path = ?",
            (normalized,),
        ).fetchone()

    record = dict(row)
    record["changed"] = inserted or restored
    return record


def get_folder_records() -> list[dict[str, Any]]:
    with _connection() as conn:
        rows = conn.execute(
            "SELECT id, path, is_default, added_at FROM folders "
            "ORDER BY is_default DESC, path COLLATE NOCASE",
        ).fetchall()
    return [dict(row) for row in rows]


def get_hidden_folders() -> set[str]:
    with _connection() as conn:
        rows = conn.execute("SELECT path FROM hidden_folders").fetchall()
    return {row["path"] for row in rows}


def get_hidden_folder_records() -> list[dict[str, Any]]:
    """Carpetas ocultas con datos útiles para el gestor de Ajustes."""
    with _connection() as conn:
        rows = conn.execute(
            "SELECT path FROM hidden_folders ORDER BY path COLLATE NOCASE",
        ).fetchall()

    records: list[dict[str, Any]] = []
    for row in rows:
        path = row["path"]
        records.append(
            {
                "path": path,
                "name": Path(path).name or path,
                "exists": Path(path).is_dir(),
                "is_default": is_inside_default_music(path),
            }
        )
    return records


def unhide_folder(path: str | os.PathLike[str]) -> bool:
    """Quita una carpeta de hidden_folders para que pueda volver a mostrarse."""
    normalized = normalize_path(path)
    with _connection() as conn:
        cur = conn.execute(
            "DELETE FROM hidden_folders WHERE path = ?",
            (normalized,),
        )
    return cur.rowcount > 0


def remove_folder(path: str | os.PathLike[str]) -> bool:
    normalized = normalize_path(path)
    with _connection() as conn:
        cur = conn.execute("DELETE FROM folders WHERE path = ?", (normalized,))
        removed = cur.rowcount > 0
        conn.execute(
            "INSERT OR IGNORE INTO hidden_folders (path) VALUES (?)",
            (normalized,),
        )
    return removed


def delete_folders_under(root: str | os.PathLike[str]) -> int:
    """
    Quita las carpetas automáticas (is_default = 1) que estén dentro de root.

    Se usa cuando la carpeta Música del sistema se queda sin audio, para que
    desaparezcan sus tarjetas sin marcarlas como ocultas.
    """
    normalized = normalize_path(root)
    prefix = normalized.rstrip(os.sep) + os.sep

    with _connection() as conn:
        rows = conn.execute(
            "SELECT path FROM folders WHERE is_default = 1",
        ).fetchall()
        targets = [
            row["path"]
            for row in rows
            if row["path"] == normalized or row["path"].startswith(prefix)
        ]
        if not targets:
            return 0

        conn.executemany(
            "DELETE FROM folders WHERE path = ? AND is_default = 1",
            [(target,) for target in targets],
        )
    return len(targets)


def clear_folders() -> None:
    with _connection() as conn:
        conn.execute("DELETE FROM folders")
        conn.execute("DELETE FROM hidden_folders")


def expand_folders() -> None:
    """
    Reemplaza carpetas padre por las subcarpetas que realmente tienen audio.

    Cada carpeta con archivos de audio directos se muestra como una tarjeta
    independiente; una carpeta que solo tiene música en subcarpetas no se
    muestra por sí misma.
    """
    folders = get_folder_records()
    if not folders:
        return

    folder_paths = {folder["path"] for folder in folders}
    hidden = get_hidden_folders()
    to_add: set[str] = set()
    to_remove: set[str] = set()

    for folder in folders:
        path = folder["path"]
        if not Path(path).is_dir():
            continue

        # Las carpetas hijas ya se cubren al escanear su carpeta raíz.
        if _has_registered_ancestor(path, folder_paths):
            continue

        music_folders = scanner.find_music_folders(path)
        if not music_folders:
            continue

        if not scanner.has_direct_audio(path):
            to_remove.add(path)

        for music_folder in music_folders:
            if music_folder not in hidden:
                to_add.add(music_folder)

    if not to_add and not to_remove:
        return

    with _connection() as conn:
        if to_remove:
            conn.executemany(
                "DELETE FROM folders WHERE path = ?",
                [(path,) for path in to_remove],
            )
        if to_add:
            conn.executemany(
                "INSERT OR IGNORE INTO folders (path) VALUES (?)",
                [(path,) for path in to_add],
            )


def _has_registered_ancestor(path: str, folders: set[str]) -> bool:
    parent = Path(path).parent
    while True:
        if str(parent) in folders:
            return True
        if parent == parent.parent:
            return False
        parent = parent.parent


def replace_folder_songs(folder_id: int, songs: list[dict[str, Any]]) -> None:
    """
    Guarda las canciones de una carpeta.

    Se conserva el id de las canciones que siguen existiendo para no romper
    una reproducción en curso cuando el usuario refresca la biblioteca.
    """
    with _connection() as conn:
        existing = {
            row["path"]: row["id"]
            for row in conn.execute(
                "SELECT id, path FROM songs WHERE folder_id = ?",
                (folder_id,),
            ).fetchall()
        }

        seen: set[str] = set()
        for song in songs:
            song_path = song["path"]
            seen.add(song_path)
            values = (
                song["title"],
                song["artist"],
                song.get("album", ""),
                song.get("duration", 0),
                folder_id,
                song_path,
            )
            if song_path in existing:
                conn.execute(
                    "UPDATE songs SET title = ?, artist = ?, album = ?, duration = ? "
                    "WHERE folder_id = ? AND path = ?",
                    values,
                )
            else:
                conn.execute(
                    "INSERT INTO songs (title, artist, album, duration, folder_id, path) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    values,
                )

        missing_ids = [
            (song_id,)
            for song_path, song_id in existing.items()
            if song_path not in seen
        ]
        if missing_ids:
            conn.executemany("DELETE FROM songs WHERE id = ?", missing_ids)


def get_song(song_id: int) -> dict[str, Any] | None:
    with _connection() as conn:
        row = conn.execute(
            "SELECT id, folder_id, path, title, artist FROM songs WHERE id = ?",
            (song_id,),
        ).fetchone()
    return dict(row) if row else None


def delete_song(song_id: int) -> dict[str, Any] | None:
    """Quita una canción de la base de datos y devuelve su registro."""
    with _connection() as conn:
        row = conn.execute(
            "SELECT id, folder_id, path, title, artist FROM songs WHERE id = ?",
            (song_id,),
        ).fetchone()
        if row is None:
            return None
        conn.execute("DELETE FROM songs WHERE id = ?", (song_id,))
    return dict(row)


def get_library_payload() -> dict[str, Any]:
    """Estructura que consume el frontend (carpetas + canciones)."""
    with _connection() as conn:
        folders = conn.execute(
            "SELECT id, path, is_default FROM folders "
            "ORDER BY is_default DESC, path COLLATE NOCASE",
        ).fetchall()

        result: list[dict[str, Any]] = []
        for folder in folders:
            rows = conn.execute(
                "SELECT id, path, title, artist, album, duration "
                "FROM songs WHERE folder_id = ? "
                "ORDER BY title COLLATE NOCASE, artist COLLATE NOCASE",
                (folder["id"],),
            ).fetchall()

            # Las carpetas sin audio directo no se muestran como tarjeta: sus
            # subcarpetas con música ya aparecen por separado.
            if not rows:
                continue

            songs = []
            for row in rows:
                song = dict(row)
                song["url"] = f"/media/{song['id']}"
                song["folderPath"] = folder["path"]
                song["thumbnail_url"] = (
                    f"/thumbnail/{song['id']}"
                    if thumbnails.has_thumbnail(song["path"])
                    else None
                )
                songs.append(song)

            result.append(
                {
                    "id": folder["id"],
                    "path": folder["path"],
                    "name": Path(folder["path"]).name or folder["path"],
                    "is_default": bool(folder["is_default"]),
                    "songs": songs,
                }
            )

    return {"folders": result}
