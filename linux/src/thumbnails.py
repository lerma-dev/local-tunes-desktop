"""Miniaturas de portada extraídas de las etiquetas de audio con mutagen."""
from __future__ import annotations

import base64
import hashlib
import io
import os
from pathlib import Path

from mutagen import File as MutagenFile

import src.paths as paths

THUMBNAILS_DIR = paths.THUMBAILS_STORAGE
MAX_SIZE = (512, 512)
JPEG_QUALITY = 85


def _thumbnail_name(song_path: str | os.PathLike[str]) -> str:
    """Nombre estable y único para la miniatura de una canción."""
    normalized = str(Path(song_path).expanduser().resolve())
    digest = hashlib.sha1(normalized.encode("utf-8", "surrogateescape")).hexdigest()
    return f"{digest}.jpg"

def thumbnail_path(song_path: str | os.PathLike[str]) -> Path:
    return THUMBNAILS_DIR / _thumbnail_name(song_path)

def has_thumbnail(song_path: str | os.PathLike[str]) -> bool:
    try:
        return thumbnail_path(song_path).is_file()
    except OSError:
        return False


def remove_thumbnail(song_path: str | os.PathLike[str]) -> None:
    """Elimina la miniatura asociada a una canción."""
    try:
        thumbnail_path(song_path).unlink(missing_ok=True)
    except OSError:
        pass


def _id3_cover(tags) -> bytes | None:
    getall = getattr(tags, "getall", None)
    if getall is None:
        return None

    try:
        frames = getall("APIC")
    except Exception:
        return None

    if not frames:
        return None

    # type 3 = portada frontal; si no hay, se usa la primera imagen.
    front = next((frame for frame in frames if getattr(frame, "type", None) == 3), frames[0])
    data = getattr(front, "data", None)
    return bytes(data) if data else None


def _mp4_cover(tags) -> bytes | None:
    try:
        covers = tags.get("covr")
    except Exception:
        return None
    if not covers:
        return None
    try:
        return bytes(covers[0])
    except (TypeError, ValueError):
        return None


def _flac_cover(audio) -> bytes | None:
    pictures = getattr(audio, "pictures", None)
    if not pictures:
        return None
    data = getattr(pictures[0], "data", None)
    return bytes(data) if data else None


def _ogg_cover(tags) -> bytes | None:
    try:
        blocks = tags.get("metadata_block_picture")
    except Exception:
        return None

    if not blocks:
        return None

    if isinstance(blocks, (str, bytes)):
        blocks = [blocks]

    try:
        from mutagen.flac import Picture
    except Exception:
        return None

    for block in blocks:
        try:
            raw = block.encode("ascii") if isinstance(block, str) else block
            picture = Picture(base64.b64decode(raw))
        except Exception:
            continue
        if picture.data:
            return bytes(picture.data)
    return None


def _ape_cover(tags) -> bytes | None:
    try:
        value = tags.get("Cover Art (Front)")
    except Exception:
        return None
    if not value:
        return None

    data = value.encode("latin-1") if isinstance(value, str) else bytes(value)
    # APEv2 guarda "nombre_archivo\0datos_binarios".
    marker = data.find(b"\x00")
    if marker != -1:
        data = data[marker + 1:]
    return data or None


def _asf_cover(tags) -> bytes | None:
    try:
        value = tags.get("WM/Picture")
    except Exception:
        return None
    if value is None:
        return None

    value = getattr(value, "value", value)
    if not isinstance(value, bytes) or len(value) < 6:
        return None

    # Formato WM/Picture: tipo (1), tamaño (4 LE), MIME y descripción UTF-16LE
    # terminados en NUL, y luego los datos de la imagen.
    rest = value[5:]

    def skip_utf16_string(buf: bytes) -> bytes | None:
        index = 0
        while index + 1 < len(buf):
            if buf[index] == 0 and buf[index + 1] == 0:
                return buf[index + 2:]
            index += 2
        return None

    rest = skip_utf16_string(rest)
    if rest is None:
        return None
    rest = skip_utf16_string(rest)
    return rest or None


def _extract_cover(path: Path) -> bytes | None:
    try:
        audio = MutagenFile(str(path))
    except Exception:
        return None

    if audio is None:
        return None

    tags = getattr(audio, "tags", None)
    if tags is None:
        return None

    # ID3 (MP3): APIC es el formato más común.
    cover = _id3_cover(tags)
    if cover:
        return cover

    # FLAC: bloque PICTURE.
    cover = _flac_cover(audio)
    if cover:
        return cover

    # MP4/M4A: átomo covr.
    cover = _mp4_cover(tags)
    if cover:
        return cover

    # Ogg Vorbis/Opus: metadata_block_picture en base64.
    cover = _ogg_cover(tags)
    if cover:
        return cover

    # APEv2.
    cover = _ape_cover(tags)
    if cover:
        return cover

    # WMA/ASF.
    return _asf_cover(tags)


def _save_thumbnail(data: bytes, destination: Path) -> bool:
    try:
        from PIL import Image

        with Image.open(io.BytesIO(data)) as image:
            image = image.convert("RGB")
            image.thumbnail(MAX_SIZE, Image.LANCZOS)

            THUMBNAILS_DIR.mkdir(parents=True, exist_ok=True)
            tmp_path = destination.with_suffix(destination.suffix + ".tmp")
            image.save(
                tmp_path,
                format="JPEG",
                quality=JPEG_QUALITY,
                optimize=True,
            )
        os.replace(tmp_path, destination)
        return True
    except Exception:
        try:
            destination.with_suffix(destination.suffix + ".tmp").unlink(missing_ok=True)
        except OSError:
            pass
        return False


def ensure_thumbnail(song_path: str | os.PathLike[str]) -> bool:
    """
    Genera la miniatura si la canción tiene portada y aún no existe.

    Si la miniatura ya es más reciente que el archivo de audio, no se vuelve
    a leer el archivo. Devuelve True solo si hay una miniatura disponible.
    """
    source = Path(song_path)

    try:
        destination = thumbnail_path(source)
    except OSError:
        return False

    try:
        if destination.is_file() and destination.stat().st_mtime >= source.stat().st_mtime:
            return True
    except OSError:
        return False

    cover = _extract_cover(source)
    if not cover:
        try:
            destination.unlink(missing_ok=True)
        except OSError:
            pass
        return False

    return _save_thumbnail(cover, destination)
