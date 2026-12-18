from pathlib import Path
from flask import Flask, abort, send_file, send_from_directory

import src.database as db
import src.paths as paths
import src.thumbnails as thumbnails

WEB_ASSETS_DIR = paths.WEB_ASSETS_DIR

def create_app() -> Flask:
  app = Flask(__name__)

  @app.get("/")
  def index():
    return send_from_directory(WEB_ASSETS_DIR, "index.html")

  @app.get("/media/<int:song_id>")
  def media(song_id: int):
    song = db.get_song(song_id)
    if song is None:
      abort(404)

    file_path = Path(song["path"])
    if not file_path.is_file():
      abort(404)

    # conditional=True habilita las peticiones Range, necesarias para el <audio>.
    return send_file(file_path, conditional=True)

  @app.get("/thumbnail/<int:song_id>")
  def thumbnail(song_id: int):
    song = db.get_song(song_id)
    if song is None:
      abort(404)

    thumb_path = thumbnails.thumbnail_path(song["path"])
    if not thumb_path.is_file():
      abort(404)

    return send_file(
      thumb_path,
      mimetype="image/jpeg",
      conditional=True,
      max_age=86400,
    )

  @app.get("/<path:rel_path>")
  def serve_static(rel_path: str):
    safe_path = (WEB_ASSETS_DIR / rel_path).resolve()
    if not safe_path.is_relative_to(WEB_ASSETS_DIR.resolve()) or not safe_path.is_file():
      return {"error": "Not Found"}, 404
    return send_from_directory(safe_path.parent, safe_path.name)

  return app


def run_server(host: str = "127.0.0.1", port: int = 34562) -> None:
  app = create_app()
  app.run(host=host, port=port, use_reloader=False)