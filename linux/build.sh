#!/usr/bin/env bash
set -euo pipefail

# Plantilla de compilación para Linux.
# Genera:
#   dist/LocalTunes/                     (--onedir listo para usar)
#   dist/LocalTunes-linux-<arch>.tar.gz  (paquete limpio para instalar por curl/tar)
#
# Uso:
#   ./build.sh
#   KEEP_GTK_ASSETS=1 ./build.sh    # conserva iconos/temas de GTK empaquetados

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

APP_NAME="local-tunes"
ARCH="$(uname -m)"
DIST_DIR="$SCRIPT_DIR/dist"
BUILD_DIR="$SCRIPT_DIR/build"
WORK_DIR="$BUILD_DIR/work"
SPEC_DIR="$BUILD_DIR/spec"
KEEP_GTK_ASSETS="${KEEP_GTK_ASSETS:-0}"

# Buscar PyInstaller en el venv del proyecto o en el PATH.
PYINSTALLER="${PYINSTALLER:-}"
if [ -z "$PYINSTALLER" ]; then
  if [ -x "$SCRIPT_DIR/.venv/bin/pyinstaller" ]; then
    PYINSTALLER="$SCRIPT_DIR/.venv/bin/pyinstaller"
  elif command -v pyinstaller >/dev/null 2>&1; then
    PYINSTALLER="$(command -v pyinstaller)"
  else
    echo "Error: no se encontró pyinstaller. Activa .venv o instala PyInstaller." >&2
    exit 1
  fi
fi

# Buscar el directorio de typelibs de GI según la arquitectura/distro.
TYPELIB_DIR="${GI_TYPELIB_DIR:-}"
if [ -z "$TYPELIB_DIR" ]; then
  for candidate in \
    "/usr/lib/${ARCH}-linux-gnu/girepository-1.0" \
    "/usr/lib64/girepository-1.0" \
    "/usr/lib/girepository-1.0" \
    "/usr/lib/${ARCH}-linux-gnu/girepository-2.0" \
    "/usr/lib64/girepository-2.0"; do
    if [ -d "$candidate" ]; then
      TYPELIB_DIR="$candidate"
      break
    fi
  done
fi

if [ -z "$TYPELIB_DIR" ] || [ ! -d "$TYPELIB_DIR" ]; then
  echo "Error: no se encontró el directorio de typelibs de GI." >&2
  echo "Instala gir1.2-webkit2-4.1, gir1.2-gtk-3.0, etc. o define GI_TYPELIB_DIR." >&2
  exit 1
fi

if [ -f "$TYPELIB_DIR/WebKit2-4.1.typelib" ] &&
  [ -f "$TYPELIB_DIR/JavaScriptCore-4.1.typelib" ] &&
  [ -f "$TYPELIB_DIR/Soup-3.0.typelib" ]; then
  TYPELIBS=(WebKit2-4.1 JavaScriptCore-4.1 Soup-3.0)
elif [ -f "$TYPELIB_DIR/WebKit2-4.0.typelib" ] &&
  [ -f "$TYPELIB_DIR/JavaScriptCore-4.0.typelib" ] &&
  [ -f "$TYPELIB_DIR/Soup-2.4.typelib" ]; then
  TYPELIBS=(WebKit2-4.0 JavaScriptCore-4.0 Soup-2.4)
else
  echo "Error: faltan typelibs de WebKitGTK/Soup en $TYPELIB_DIR." >&2
  exit 1
fi

EXTRA_DATA=()
for typelib in "${TYPELIBS[@]}"; do
  EXTRA_DATA+=(--add-data "$TYPELIB_DIR/${typelib}.typelib:gi_typelibs")
done

echo "[build] Limpiando salidas anteriores..."
rm -rf "$DIST_DIR" "$BUILD_DIR"
mkdir -p "$DIST_DIR" "$WORK_DIR" "$SPEC_DIR"

echo "[build] Compilando con PyInstaller (--onedir)..."
"$PYINSTALLER" --noconfirm --clean --onedir --name "$APP_NAME" \
  --distpath "$DIST_DIR" \
  --workpath "$WORK_DIR" \
  --specpath "$SPEC_DIR" \
  --add-data "$SCRIPT_DIR/app:app" \
  --add-data "$SCRIPT_DIR/icons:icons" \
  --collect-submodules webview \
  --collect-submodules pystray \
  --hidden-import gi.repository.Gtk \
  --hidden-import gi.repository.Gdk \
  --hidden-import gi.repository.Gio \
  --hidden-import gi.repository.GLib \
  --hidden-import gi.repository.WebKit2 \
  --hidden-import gi.repository.Soup \
  --hidden-import gi.repository.JavaScriptCore \
  --hidden-import gi.repository.AyatanaAppIndicator3 \
  "${EXTRA_DATA[@]}" \
  "$SCRIPT_DIR/main.py"

BUNDLE_DIR="$DIST_DIR/$APP_NAME"
if [ ! -x "$BUNDLE_DIR/$APP_NAME" ]; then
  echo "Error: no se generó el ejecutable $BUNDLE_DIR/$APP_NAME" >&2
  exit 1
fi

# El hook de PyInstaller para Gtk copia todos los iconos/temas del sistema
# (~1.6 GB). La app no los necesita; GTK usará los del sistema.
if [ "$KEEP_GTK_ASSETS" != "1" ]; then
  rm -rf "$BUNDLE_DIR/_internal/share/icons" "$BUNDLE_DIR/_internal/share/themes"
fi

# PyInstaller copia el stack GTK/WebKit/GLib/X11/red del runner. Al anteponer
# _internal a LD_LIBRARY_PATH, esas versiones tapan las del sistema y rompen
# los typelibs de WebKitGTK en distros más nuevas (GLib 2.72 vs 2.80).
# Tampoco conviene empaquetar libstdc++/libgcc/OpenSSL/sqlite: Mesa y LLVM del
# sistema necesitan sus propias versiones (GLIBCXX/GLIBC más nuevas) y un
# libstdc++ viejo rompe EGL y deja la ventana en blanco.
# Conservamos solo lo propio de Python/Pillow; el resto lo aporta el sistema.
echo "[build] Eliminando librerías del sistema del bundle..."
for lib in "$BUNDLE_DIR"/_internal/lib*.so*; do
  [ -e "$lib" ] || continue
  case "$(basename "$lib")" in
    libpython3.*|libmpdec.so.*|libyaml-0.so.*|\
    libjpeg-*|liblcms2-*|libopenjp2-*|libsharpyuv-*|libtiff-*|\
    libwebp-*|libwebpdemux-*|libwebpmux-*|libXau-????????.so*|\
    libxcb-????????.so*)
      ;;
    *)
      rm -f "$lib"
      ;;
  esac
done

# Módulos GIO y loaders de gdk-pixbuf del runner: usar los del sistema.
rm -rf "$BUNDLE_DIR/_internal/gio_modules" \
       "$BUNDLE_DIR/_internal/lib/gdk-pixbuf"

echo "[build] Creando tar.gz..."
TARBALL="$DIST_DIR/LocalTunes-${ARCH}.tar.gz"
tar -czf "$TARBALL" -C "$DIST_DIR" "$APP_NAME"
echo "  $TARBALL"

echo "[build] Listo. Resultados en: $DIST_DIR"
