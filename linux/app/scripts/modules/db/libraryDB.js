// Puente entre la biblioteca nativa (Python + SQLite) y la UI.
import { state } from "../utils/state.js";
import {
  getLibrary,
  refreshLibrary,
  pickFolder,
  removeFolder,
  clearLibrary,
  deleteSong,
  waitForNativeApi,
} from "../core/linux.core.js";
import { agregarToast } from "../components/toast.js";

const LOADING_TEXT = "Escaneando tu biblioteca...";

function setLoading(visible, text = LOADING_TEXT) {
  const overlay = document.getElementById("loading-overlay");
  if (!overlay) return;
  const label = overlay.querySelector("p");
  if (label) label.textContent = text;
  overlay.style.display = visible ? "flex" : "none";
}

export function applyLibraryPayload(payload) {
  if (!payload || payload.ok === false) return false;

  const folders = Array.isArray(payload.folders) ? payload.folders : [];
  const library = {};
  const folderMeta = {};
  const usedNames = new Set();

  for (const folder of folders) {
    const baseName = folder.name || folder.path;
    let name = baseName;
    let suffix = 2;
    while (usedNames.has(name.toLowerCase())) {
      name = `${baseName} (${suffix})`;
      suffix += 1;
    }
    usedNames.add(name.toLowerCase());

    folderMeta[name] = {
      id: folder.id,
      path: folder.path,
      name,
      is_default: Boolean(folder.is_default),
    };

    library[name] = (folder.songs || []).map((song) => ({
      ...song,
      folderName: name,
      folderPath: folder.path,
    }));
  }

  state.library = library;
  state.folders = folderMeta;
  return true;
}

function songCount() {
  return Object.values(state.library).reduce(
    (total, songs) => total + songs.length,
    0,
  );
}

async function refreshCurrentView() {
  const detailView = document.getElementById("view-detail");
  if (detailView && detailView.style.display !== "none") {
    const title = document.getElementById("current-folder-title")?.textContent;
    const { showDetailView, showMainView } = await import("../ui/views.js");
    if (title && state.library[title]) {
      showDetailView(title);
    } else {
      showMainView();
    }
  }

  const allSongsView = document.getElementById("view-all-songs");
  if (allSongsView && allSongsView.style.display !== "none") {
    const { renderAllSongs } = await import("../components/all-songs.js");
    renderAllSongs();
  }

  const favoritesView = document.getElementById("view-songs-favs");
  if (favoritesView && favoritesView.style.display !== "none") {
    const { renderFavorites } = await import("../components/favorites.js");
    renderFavorites();
  }

  const playlistsView = document.getElementById("view-playlist");
  if (playlistsView && playlistsView.style.display !== "none") {
    const { renderAllPlaylists } = await import("../components/playlists.js");
    renderAllPlaylists();
  }
}

async function applyAndRender(payload) {
  if (!applyLibraryPayload(payload)) return false;

  const { renderFolders } = await import("../components/folders.js");
  renderFolders();
  await refreshCurrentView();
  return true;
}

// Aplica un payload nativo (por ejemplo, tras restaurar una carpeta oculta).
export async function applyNativePayload(payload) {
  if (!payload || payload.ok === false) return false;
  return applyAndRender(payload);
}

// --- Carga inicial y respaldo para navegador ---
async function loadFromIndexedDB() {
  const { openDB, storeName } = await import("./database.js");
  const db = await openDB();
  const tx = db.transaction(storeName, "readonly");
  const request = tx.objectStore(storeName).get("current_lib");

  await new Promise((resolve) => {
    request.onsuccess = () => {
      if (request.result) state.library = request.result.data;
      resolve();
    };
    request.onerror = () => resolve();
  });

  const { renderFolders } = await import("../components/folders.js");
  renderFolders();
}

export async function loadFromDatabase() {
  setLoading(true);

  try {
    const nativeApi = await waitForNativeApi(4000);
    if (!nativeApi) {
      await loadFromIndexedDB();
      return;
    }

    const payload = await getLibrary();
    if (payload?.ok === false) {
      await applyAndRender({ folders: [] });
      agregarToast({
        tipo: "Error",
        titulo: "No se pudo cargar la biblioteca",
        descripcion: payload.error || "Error desconocido.",
        autoClose: false,
      });
      return;
    }

    await applyAndRender(payload);
  } finally {
    setLoading(false);
  }
}

// --- Acciones de la biblioteca ---
export async function importFolderFromNative() {
  const existed = new Set(
    Object.values(state.folders).map((folder) => folder.path),
  );

  setLoading(true, "Importando carpeta...");
  const payload = await pickFolder();
  setLoading(false);

  if (payload?.cancelled) return payload;

  if (payload?.ok === false) {
    agregarToast({
      tipo: "Error",
      titulo: "No se pudo importar",
      descripcion: payload.error || "Error desconocido.",
      autoClose: false,
    });
    return payload;
  }

  await applyAndRender(payload);

  const addedFolders = Array.isArray(payload.added_folders)
    ? payload.added_folders
    : [];
  const newFolders = addedFolders.filter((path) => !existed.has(path));
  const count = payload.added_count ?? 0;

  if (newFolders.length > 0) {
    agregarToast({
      tipo: "Exito",
      titulo:
        newFolders.length === 1
          ? "Carpeta agregada"
          : `${newFolders.length} carpetas agregadas`,
      descripcion: `${count} canción${count === 1 ? "" : "es"} detectada${
        count === 1 ? "" : "s"
      }.`,
      autoClose: true,
    });
  } else if (addedFolders.length > 0) {
    agregarToast({
      tipo: "Info",
      titulo: "Carpetas restauradas",
      descripcion: "Se volvieron a mostrar en la biblioteca.",
      autoClose: true,
    });
  } else {
    agregarToast({
      tipo: "Info",
      titulo: "Carpeta ya importada",
      descripcion: "Se volvieron a escanear sus canciones.",
      autoClose: true,
    });
  }

  return payload;
}

export async function refreshLibraryFromNative() {
  setLoading(true, "Actualizando biblioteca...");
  const payload = await refreshLibrary();
  setLoading(false);

  if (payload?.ok === false) {
    agregarToast({
      tipo: "Error",
      titulo: "No se pudo actualizar",
      descripcion: payload.error || "Error desconocido.",
      autoClose: false,
    });
    return payload;
  }

  await applyAndRender(payload);

  agregarToast({
    tipo: "Exito",
    titulo: "Biblioteca actualizada",
    descripcion: `${payload.total_songs ?? songCount()} canciones en total.`,
    autoClose: true,
  });

  return payload;
}

export async function deleteSongFromNative(song) {
  const songId = song?.id;
  if (songId == null) {
    return { ok: false, error: "No se pudo identificar la canción." };
  }

  setLoading(true, "Moviendo a la papelera...");
  const payload = await deleteSong(songId);
  setLoading(false);

  if (payload?.ok === false) {
    agregarToast({
      tipo: "Error",
      titulo: "No se pudo eliminar",
      descripcion: payload.error || "Error desconocido.",
      autoClose: false,
    });
    return payload;
  }

  await applyAndRender(payload);

  agregarToast({
    tipo: "Exito",
    titulo: "Canción eliminada",
    descripcion: payload.trashed
      ? "Se movió a la Papelera. Puedes restaurarla en Ajustes."
      : "El archivo ya no existía; se quitó de la biblioteca.",
    autoClose: true,
  });

  return payload;
}

export async function removeFolderFromNative(folderName) {
  const folder = state.folders[folderName];
  if (!folder) return { ok: false, error: "Carpeta no encontrada." };

  setLoading(true, "Quitando carpeta...");
  const payload = await removeFolder(folder.path);
  setLoading(false);

  if (payload?.ok === false) {
    agregarToast({
      tipo: "Error",
      titulo: "No se pudo quitar la carpeta",
      descripcion: payload.error || "Error desconocido.",
      autoClose: false,
    });
    return payload;
  }

  await applyAndRender(payload);

  agregarToast({
    tipo: "Exito",
    titulo: "Carpeta eliminada",
    descripcion: `"${folderName}" se quitó de la biblioteca.`,
    autoClose: true,
  });

  return payload;
}

export async function clearLibraryFromNative() {
  setLoading(true, "Eliminando biblioteca...");
  const payload = await clearLibrary();
  setLoading(false);

  if (payload?.ok === false) {
    agregarToast({
      tipo: "Error",
      titulo: "No se pudo eliminar",
      descripcion: payload.error || "Error desconocido.",
      autoClose: false,
    });
    return payload;
  }

  await applyAndRender(payload);

  agregarToast({
    tipo: "Exito",
    titulo: "Biblioteca eliminada",
    descripcion: "Las carpetas se quitaron de la biblioteca.",
    autoClose: true,
  });

  return payload;
}
