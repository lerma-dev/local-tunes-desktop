# Local Tunes — Linux Native Desktop App

Módulo dedicado a la versión de escritorio nativa de **Local Tunes** para distribuciones Linux.

## Funcionalidades actuales

- **Interfaz nativa con pywebview:** La UI web de Local Tunes se ejecuta dentro de una ventana GTK/WebKitGTK, sin abrir el navegador del usuario.
- **Biblioteca local persistente (SQLite):**
  - Detecta automáticamente la carpeta de música del usuario (`~/Music`, `~/Música` o `~/Musica`).
  - Importa carpetas personalizadas mediante el selector nativo de carpetas.
  - Cada subcarpeta con audio se muestra como una tarjeta independiente.
  - Soporta `.mp3`, `.m4a`, `.m4b`, `.aac`, `.wav`, `.ogg`, `.oga`, `.opus`, `.flac`, `.wma`, `.aiff`, `.aif`, `.ape`, `.alac` y `.wv`.
- **Metadatos y portadas:** Lee título, artista, álbum y duración con `mutagen`. Extrae portadas embebidas (ID3/APIC, FLAC PICTURE, MP4 `covr`, Ogg `metadata_block_picture`, APEv2 y WMA/ASF) y genera miniaturas JPEG cacheadas.
- **Reproducción local:** Sirve el audio desde el servidor local con soporte de peticiones `Range`, necesario para la reproducción y el avance de pista. Incluye reproductor, favoritos, playlists, ecualizador y visualizador de la interfaz web.
- **Papelera interna:** Las canciones eliminadas se mueven a una papelera propia con manifiesto persistente. Permite restaurar, borrar definitivamente, vaciar y enviar archivos a la papelera del sistema (vía `gio trash`, con `send2trash` como respaldo). Los elementos con más de 30 días se envían automáticamente a la papelera del sistema.
- **Carpetas ocultas:** Las carpetas quitadas de la biblioteca se recuerdan para que el escaneo automático no vuelva a agregarlas. Se pueden restaurar o eliminar del registro sin tocar los archivos.
- **Segundo plano y bandeja del sistema:** Opción «Mantener en segundo plano» con icono de bandeja (`pystray`) y menú para mostrar/ocultar la ventana, controlar la reproducción y salir. La preferencia se guarda en `settings.json`.
- **Integración con el sistema:** Abre URLs externas en el navegador y carpetas en el gestor de archivos con `xdg-open`.
- **Persistencia de la UI:** `private_mode=False` con `storage_path` propio y puerto fijo para conservar IndexedDB (biblioteca, favoritos, playlists) entre ejecuciones.
- **Modo desarrollo/producción:** `python main.py` arranca con `debug=True`; al ejecutarse empaquetado con PyInstaller/AppImage (`sys.frozen`), `debug=False` y sin DevTools.

## Stack Tecnológico

- **Lenguaje:** Python 3
- **Interfaz nativa:** `pywebview` (backend GTK/WebKitGTK)
- **Servidor local:** Flask en `127.0.0.1:34562`
- **Base de datos:** SQLite
- **Metadatos/portadas:** `mutagen` + `Pillow`
- **Bandeja del sistema:** `pystray`
- **Empaquetado y distribución:** PyInstaller + **AppImage**, publicado como asset del release con el tag `linux-vX.Y.Z`.

## Dependencias del sistema (Linux)

`pywebview` necesita GTK, WebKitGTK y PyGObject instalados en el sistema; no se instalan con `pip`.

### Ubuntu / Debian

```bash
sudo apt update
sudo apt install -y \
  python3 python3-venv python3-pip \
  python3-gi python3-gi-cairo \
  gir1.2-gtk-3.0 \
  gir1.2-webkit2-4.1 libwebkit2gtk-4.1-0 \
  gir1.2-ayatanaappindicator3-0.1 \
  libglib2.0-bin xdg-utils \
  gstreamer1.0-plugins-base gstreamer1.0-plugins-good gstreamer1.0-libav
```

Notas:

- En distribuciones más antiguas, los paquetes de WebKitGTK pueden llamarse `gir1.2-webkit2-4.0` y `libwebkit2gtk-4.0-0`.
- `gir1.2-ayatanaappindicator3-0.1` (o `gir1.2-appindicator3-0.1` según la distro) es necesario para el icono de la bandeja del sistema.
- `libglib2.0-bin` aporta el comando `gio`, usado por la papelera; `xdg-utils` aporta `xdg-open`.
- Los plugins de GStreamer permiten que WebKitGTK reproduzca formatos como MP3/AAC/FLAC.
- En Fedora, Arch u otras distribuciones, instala los paquetes equivalentes de `python3-gobject`, GTK 3, WebKitGTK 4.1/4.0, AppIndicator/Ayatana y GStreamer.

### Entorno Python

```bash
cd linux
python3 -m venv --system-site-packages .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

Se usa `--system-site-packages` para que el entorno virtual pueda importar `gi` (PyGObject) instalado por el sistema.

## Ejecución en desarrollo

```bash
cd linux
source .venv/bin/activate
python main.py
```

Al ejecutarse con `python main.py` la app usa `debug=True` (DevTools disponibles para desarrollo).

Datos en desarrollo:

- Base de datos y miniaturas: `linux/data/`
- Configuración: `linux/data/settings.json`
- Papelera interna: `linux/data/papelera/`
- Almacenamiento de la webview: `linux/data/webview/`

## Datos en producción (AppImage)

Cuando la app se ejecuta empaquetada con PyInstaller (`sys.frozen = True`), `debug` es `False` y los datos se guardan en:

- `$XDG_DATA_HOME/local-tunes` o, por defecto, `~/.local/share/local-tunes`

Archivos generados:

- `library.db`
- `settings.json`
- `thumbnails/`
- `papelera/`
- `webview/`

## Pendientes antes de lanzar `linux-v1.0.0`

- Empaquetado con PyInstaller (incluir `app/` e `icons/`, excluir `data/` y `.venv/`) y armado del AppImage con `appimagetool`.
- Definir si el AppImage incluye GTK/WebKitGTK o si se documentan como dependencias del sistema, y probarlo en una distribución limpia.
- Documentar la ejecución en distribuciones sin `libfuse2` (`./LocalTunes-*.AppImage --appimage-extract-and-run`).
- Validar el acceso al servidor local `127.0.0.1:34562` y el manejo de puerto ocupado/instancia única.
- Completar el flujo `.github/workflows/linux-release.yml` para compilar y publicar los tags `linux-v*` (sin marcar el release como `latest`).

---
*Estado actual: funcionalmente integrado y en fase de empaquetado para Linux (v1.0.0).*
