"""Escaneo de carpetas y lectura de metadatos con mutagen."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from mutagen import File as MutagenFile

import src.thumbnails as thumbnails

AUDIO_EXTENSIONS = {
    ".mp3",
    ".m4a",
    ".m4b",
    ".aac",
    ".wav",
    ".ogg",
    ".oga",
    ".opus",
    ".flac",
    ".wma",
    ".aiff",
    ".aif",
    ".ape",
    ".alac",
    ".wv",
}


def _first_tag(tags: Any, key: str) -> str:
    if not tags:
        return ""
    value = tags.get(key)
    if isinstance(value, (list, tuple)):
        value = value[0] if value else ""
    return str(value).strip() if value else ""


def _read_metadata(path: Path) -> tuple[str, str, str, float]:
    title = artist = album = ""
    duration = 0.0

    try:
        audio = MutagenFile(str(path), easy=True)
        if audio is not None:
            tags = audio.tags or {}
            title = _first_tag(tags, "title")
            artist = _first_tag(tags, "artist")
            album = _first_tag(tags, "album")
            info = getattr(audio, "info", None)
            if info is not None:
                duration = float(getattr(info, "length", 0) or 0)
    except Exception:
        # Un archivo con etiquetas dañadas no debe detener el escaneo.
        pass

    stem = path.stem
    if not title:
        parts = [part.strip() for part in stem.split(" - ", 1)]
        if len(parts) == 2 and parts[0] and parts[1]:
            artist = artist or parts[0]
            title = parts[1]
        else:
            title = stem

    if not artist:
        artist = "Artista Desconocido"

    return title.strip(), artist.strip(), album.strip(), duration


def is_audio_file(path: Path) -> bool:
    return path.suffix.lower() in AUDIO_EXTENSIONS and not path.name.startswith(".")


def _direct_audio_files(folder: Path) -> list[Path]:
    try:
        return [
            path
            for path in folder.iterdir()
            if is_audio_file(path) and path.is_file()
        ]
    except OSError:
        return []


def has_direct_audio(folder: str | os.PathLike[str]) -> bool:
    """True si la carpeta contiene al menos un archivo de audio directo."""
    return bool(_direct_audio_files(Path(folder)))


def find_music_folders(root: str | os.PathLike[str]) -> list[str]:
    """
    Devuelve todas las carpetas que contienen audio directamente.

    Sirve para respetar la organización del usuario: cada subcarpeta con música
    se muestra como una tarjeta propia en lugar de aplanarse en la carpeta padre.
    """
    base = Path(root)
    if not base.is_dir():
        return []

    folders: list[str] = []

    for current_root, dirnames, filenames in os.walk(base):
        # No entrar en carpetas ocultas (.git, .cache, etc.).
        dirnames[:] = [name for name in dirnames if not name.startswith(".")]

        if any(
            not name.startswith(".") and Path(name).suffix.lower() in AUDIO_EXTENSIONS
            for name in filenames
        ):
            folders.append(current_root)

    folders.sort(key=str.casefold)
    return folders


def scan_folder(folder: str | os.PathLike[str]) -> list[dict[str, Any]]:
    """
    Devuelve las canciones que están directamente en una carpeta.

    Las subcarpetas se muestran como tarjetas independientes, así que no se
    recorren aquí.
    """
    root = Path(folder)
    if not root.is_dir():
        return []

    songs: list[dict[str, Any]] = []

    try:
        entries = list(root.iterdir())
    except OSError:
        return []

    for path in entries:
        if not is_audio_file(path):
            continue

        try:
            if not path.is_file():
                continue
            title, artist, album, duration = _read_metadata(path)
            # Guarda la portada embebida (si existe) para mostrarla en la UI.
            thumbnails.ensure_thumbnail(path)
            songs.append(
                {
                    "path": str(path),
                    "title": title,
                    "artist": artist,
                    "album": album,
                    "duration": duration,
                }
            )
        except OSError:
            continue

    songs.sort(
        key=lambda song: (
            song["title"].casefold(),
            song["artist"].casefold(),
            song["path"].casefold(),
        )
    )
    return songs
