# 🎵 Local Tunes Desktop

Aplicación de escritorio de Local Tunes, un reproductor de música personal, rápido y privado. Toda tu colección musical vive en tu equipo: nada se sube a la nube.

Este repositorio es el contenedor nativo multiplataforma de Local Tunes. La interfaz web se desarrolla en el proyecto base (https://github.com/lerma-dev/local-tunes); cada cliente de escritorio incluye su propia copia empaquetada de esa interfaz (por ejemplo, `windows/web_assets` o `linux/app`) y le añade capacidades nativas del sistema operativo: reproducción en segundo plano, controles de bandeja del sistema, papelera nativa y selector de carpetas.

---
## 📥 Descargas

### Windows

- **Instalador:** https://github.com/lerma-dev/local-tunes-desktop/releases/latest/download/LocalTunes-setup.exe
- Windows puede mostrar una advertencia de SmartScreen porque el instalador aún no está firmado. Pulsa "Más información" y luego "Ejecutar de todas formas".
- Para actualizar, descarga e instala la versión nueva encima: se conserva tu biblioteca.

### Linux

Los releases de Linux usan tags `linux-vX.Y.Z` (por ejemplo, `linux-v1.0.2`) y **no se marcan como "latest"**; descarga los assets desde su release correspondiente:

- Release actual: https://github.com/lerma-dev/local-tunes-desktop/releases/tag/linux-v1.0.2

#### Instalación recomendada (x86_64)

Instala Local Tunes en el sistema y crea el acceso en el menú de aplicaciones:

```bash
curl -fsSL https://lerma-dev.github.io/apps/local-tunes/install.sh | bash
```

El script instala las dependencias necesarias (WebKitGTK 4.1, plugins de GStreamer, `xdg-utils` y GLib) según la distribución, descarga `LocalTunes-x86_64.tar.gz` y configura el lanzador. Actualmente solo admite la arquitectura `x86_64`.

#### AppImage (portable)

Disponible para `x86_64` y `aarch64` en el release:

- `LocalTunes-x86_64.AppImage`
- `LocalTunes-aarch64.AppImage`

Hazlo ejecutable y ejecútalo directamente. Si tu distribución no tiene `libfuse2`, ejecútalo con:

```bash
chmod +x LocalTunes-*.AppImage
./LocalTunes-*.AppImage --appimage-extract-and-run
```

#### Paquetes `.tar.gz`

- `LocalTunes-x86_64.tar.gz`
- `LocalTunes-aarch64.tar.gz`

Se publican como alternativa manual al instalador. Las dependencias del sistema y los pasos de ejecución detallados están en [linux/README.md](linux/README.md).


---
## 🏗️ Arquitectura del Monorepo

Para garantizar un desarrollo limpio e independiente según el sistema operativo, este proyecto está organizado en módulos específicos:

```
local-tunes-desktop/
├── .github/workflows/   # Flujos de CI/CD para compilación y lanzamientos automáticos
├── linux/               # Cliente nativo para Linux (Python 3 + pywebview + GTK/WebKitGTK)
│   ├── AppDir/          # Plantilla para empaquetar el AppImage
│   ├── app/             # Interfaz web empaquetada dentro de la aplicación
│   ├── icons/           # Iconos de ventana y bandeja del sistema
│   ├── src/             # Backend: biblioteca SQLite, escaneo, servidor local y API nativa
│   └── build.sh         # Empaquetado con PyInstaller (tar.gz y base del AppImage)
├── windows/             # Cliente nativo para Windows (C# .NET 9 + Windows Forms + WebView2)
│   └── web_assets/      # Interfaz web empaquetada dentro de la aplicación
├── LICENSE.md           # Licencia y términos de contribución
├── README.md            # Documentación general del monorepo
```

---
## 💻 Estado por Plataforma

- Windows: 🟢 Estable / Producción (C# · .NET 9 · Windows Forms · WebView2 · Inno Setup)
- Linux: 🟢 v1.0.0 (Python 3 · pywebview · GTK/WebKitGTK · PyInstaller/AppImage · x86_64 y aarch64)

---
## ✨ Características Principales

- Biblioteca Local: Importa tus carpetas de música (`.mp3`, `.flac`, `.wav`, `.ogg`, `.opus`, `.m4a`, etc.), por ejemplo desde `C:\Users\<Usuario>\Music` o `/home/<usuario>/Music`. El escaneo nativo detecta automáticamente `~/Music`, `~/Música` o `~/Musica` y también permite importar carpetas personalizadas.
- Acceso Inmediato & Privacidad Total: Tu biblioteca vive en tu equipo; ningún dato ni archivo se sube a la nube.
- Integración Nativa: Reproducción continua en segundo plano, controles de bandeja del sistema (System Tray) y barra de título personalizable.
- Visualizador y Playlists: Interfaz reactiva con visualización en tiempo real al ritmo de la música y gestión de listas de reproducción con respaldo de datos.
- Papelera y organización: Papelera interna con restauración y envío a la papelera del sistema, además de gestión de carpetas ocultas.
- Funciona sin conexión: La interfaz viaja dentro de la aplicación, sin depender de internet ni de servidores. Cada versión nueva del instalador reemplaza a la anterior en Windows; en Linux se instala desde el release correspondiente mediante el script oficial o el AppImage.

---
## 🛠️ Desarrollo por Plataforma

Para trabajar en el código de un sistema operativo específico, dirígete a su carpeta correspondiente y consulta su documentación interna.

### Windows (windows/)

1. Requisitos: [.NET 9 SDK](https://dotnet.microsoft.com/download/dotnet/9.0) y Visual Studio 2022 / VS Code.
2. Navega al módulo:

   ```
   cd windows/
   ```

3. Ejecución en Debug (no necesita ningún servidor):

   ```
   dotnet run -c Debug --project localtunes.csproj
   ```

   La interfaz se carga desde la copia de `web_assets` de la carpeta de salida mediante un host virtual de WebView2, así que cada cambio en `web_assets` requiere recompilar. Para ver los cambios al instante con Live Server, consulta el comentario de la zona `#if DEBUG` en `Form1.cs`.

4. Compilación en Release (ejemplo para x64):

   ```
   dotnet publish localtunes.csproj -c Release -r win-x64 --self-contained true -p:PublishSingleFile=true -o build/v1.0.0/win-x64
   ```

5. Instalador (opcional, requiere [Inno Setup 6](https://jrsoftware.org/isinfo.php)): publica primero `win-x64` y `win-x86` en `build/v<versión>/` y luego, desde `windows/`:

   ```
   ISCC.exe /DMyAppVersion=1.0.0 setup.iss
   ```

   El instalador se genera en `windows/build/installer/LocalTunes-setup.exe`.

### Linux (linux/)

1. Requisitos del sistema: Python 3, GTK 3, WebKitGTK 4.1/4.0, PyGObject (`python3-gi`), AppIndicator/Ayatana para la bandeja, `gio`, `xdg-utils` y plugins de GStreamer para la reproducción de audio. El comando de instalación para Ubuntu/Debian y las notas para otras distribuciones están en [linux/README.md](linux/README.md).

2. Navega al módulo y crea el entorno virtual usando los paquetes del sistema para `gi`:

   ```
   cd linux/
   python3 -m venv --system-site-packages .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```

3. Ejecución en desarrollo:

   ```
   python main.py
   ```

   Con `python main.py` se usa `debug=True` (DevTools disponibles). Al ejecutarse empaquetado con PyInstaller/AppImage (`sys.frozen = True`), `debug=False` y no se habilitan DevTools.

4. Empaquetado: `./build.sh` genera `dist/local-tunes/` con PyInstaller y `dist/LocalTunes-<arch>.tar.gz`. El flujo `.github/workflows/linux-release.yml` compila `x86_64` y `aarch64` y arma el AppImage con `appimagetool` a partir de esa misma salida. El detalle de dependencias y rutas de datos está en [linux/README.md](linux/README.md).

---
## 🏷️ Tags y Versionado de Releases

Dado que las compilaciones para cada sistema operativo evolucionan a su propio ritmo:

- Los tags de producción usan prefijos según la plataforma (por ejemplo, `win-v1.0.0` o `linux-v1.0.0`).
- El tag de Windows debe coincidir con la versión de `windows/localtunes.csproj`, y el tag de Linux con `linux/app/version.json`: el flujo de GitHub Actions falla si no coinciden.
- Linux publica `LocalTunes-x86_64` y `LocalTunes-aarch64` en formato `.tar.gz` y `.AppImage` desde `.github/workflows/linux-release.yml`.
- Solo el release de Windows se marca como "latest" (el enlace de descarga de arriba depende de eso). Los releases de otras plataformas no deben marcarse como latest.
- Los releases y tags los crea únicamente el propietario del repositorio mediante los flujos automatizados de GitHub Actions.

---
## 🤝 Contribuir

Las contribuciones son bienvenidas únicamente a través de Pull Requests:

1. Haz un fork del repositorio y crea una rama temática (ejemplo: `fix/windows-tray` o `feat/linux-scanner`).
2. Realiza tus cambios dentro de la subcarpeta del sistema correspondiente (`windows/` o `linux/`).
3. Abre un Pull Request dirigido a la rama `main` de este repositorio describiendo tus mejoras.

---
## 📄 Licencia

Copyright © 2026 Héctor Lerma (lerma-dev). Todos los derechos reservados.

El código se comparte públicamente con fines de aprendizaje, estudio y recepción de contribuciones mediante Pull Request. Prohibida su comercialización, redistribución o republicación no autorizada de instaladores. Consulta [LICENSE.md](LICENSE.md) para más detalles.

---
## 🌐 Enlaces

- Proyecto Web base: https://github.com/lerma-dev/local-tunes
- Portal Oficial: https://lerma-dev.vercel.app
