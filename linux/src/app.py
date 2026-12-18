import threading
import webview
import src.server as server
import src.api as api_module
import src.app_indicator as app_indicator
import src.paths as paths

HOST = "127.0.0.1"
PORT = 34562
api = api_module.Api()

def start_server_in_background() -> None:
  thread = threading.Thread(
    target=server.run_server,
    kwargs={"host": HOST, "port": PORT},
    daemon=True,
  )
  thread.start()


def create_window() -> None:
  paths.DATA_DIR.mkdir(parents=True, exist_ok=True)
  start_server_in_background()

  # Registra ~/Music como carpeta por defecto y escanea las rutas guardadas.
  api._start()

  # MinimumSize = new Size(500, 650);
  window = webview.create_window(
    "Local Tunes",
    f"http://{HOST}:{PORT}",
    width=1124,
    height=650,
    min_size=(500, 650),
    resizable=True,
    js_api=api
  )
  api._attach_window(window)

  # El segundo plano es opcional y está desactivado por defecto.
  # Cerrar la ventana solo la oculta si el usuario activó la bandeja.
  app_indicator.attach_window(window)
  window.events.closing += app_indicator.on_closing
  if app_indicator.is_background_enabled():
    app_indicator.start_tray()

  webview.start(
    debug=not paths.is_production(),
    gui="gtk",
    private_mode=False,
    storage_path=str(paths.WEBVIEW_STORAGE),
    icon=str(paths.WINDOW_ICON),
  )