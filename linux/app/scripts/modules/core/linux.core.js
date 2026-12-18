// Puente con la API de Python expuesta por pywebview (js_api).
let apiReadyPromise = null;

function getNativeApi() {
  return window.pywebview?.api ?? null;
}

export function hasNativeApi() {
  return Boolean(getNativeApi());
}

export function waitForNativeApi(timeoutMs = 8000) {
  const api = getNativeApi();
  if (api) return Promise.resolve(api);
  if (apiReadyPromise) return apiReadyPromise;

  apiReadyPromise = new Promise((resolve) => {
    let done = false;

    const finish = () => {
      if (done) return;
      done = true;
      clearTimeout(timer);
      window.removeEventListener("pywebviewready", onReady);
      resolve(getNativeApi());
    };

    const onReady = () => setTimeout(finish, 0);
    const timer = setTimeout(finish, timeoutMs);

    window.addEventListener("pywebviewready", onReady, { once: true });
  }).then((api) => {
    // Si el bridge todavía no existe, permitir reintentar en la próxima llamada.
    if (!api) apiReadyPromise = null;
    return api;
  });

  return apiReadyPromise;
}

async function invoke(method, ...args) {
  const api = await waitForNativeApi();
  if (!api || typeof api[method] !== "function") {
    return { ok: false, error: `API nativa no disponible: ${method}` };
  }

  try {
    const result = await api[method](...args);
    return result ?? { ok: true };
  } catch (err) {
    console.error(`Error llamando a ${method}:`, err);
    return { ok: false, error: err?.message || String(err) };
  }
}

// --- Biblioteca ---
export function getLibrary() {
  return invoke("get_library");
}

export function refreshLibrary() {
  return invoke("refresh_library");
}

export function pickFolder() {
  return invoke("pick_folder");
}

export function removeFolder(path) {
  return invoke("remove_folder", path);
}

export function clearLibrary() {
  return invoke("clear_library");
}

// --- Canciones y papelera ---
export function deleteSong(songId) {
  return invoke("delete_song", songId);
}

export function getTrash() {
  return invoke("get_trash");
}

export function restoreTrashItem(itemId) {
  return invoke("restore_trash_item", itemId);
}

export function sendTrashItemToSystem(itemId) {
  return invoke("send_trash_item_to_system", itemId);
}

export function deleteTrashItem(itemId) {
  return invoke("delete_trash_item", itemId);
}

export function emptyTrash() {
  return invoke("empty_trash");
}

// --- Carpetas ocultas ---
export function getHiddenFolders() {
  return invoke("get_hidden_folders");
}

export function restoreHiddenFolder(path) {
  return invoke("restore_hidden_folder", path);
}

export function forgetHiddenFolder(path) {
  return invoke("forget_hidden_folder", path);
}

// --- Preferencias ---
export function getBackgroundMode() {
  return invoke("get_background_mode");
}

export function setBackgroundMode(enabled) {
  return invoke("set_background_mode", Boolean(enabled));
}

export function nativeFolder() {
  return pickFolder();
}

// --- Utilidades del sistema ---
export function openExternal(url) {
  const api = getNativeApi();
  if (api?.open_external) {
    api.open_external(url);
  } else {
    window.open(url, "_blank", "noopener,noreferrer");
  }
}

export function openExplorer(path) {
  return invoke("open_explorer", path);
}
