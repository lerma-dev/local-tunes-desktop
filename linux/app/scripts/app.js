// app/scripts/app.js
import "./icons.js";
import { loadViews } from "./modules/ui/loader.js";
import { loadFavorites } from "./modules/components/favorites.js";
import {
  loadFromDatabase,
  importFolderFromNative,
  refreshLibraryFromNative,
  clearLibraryFromNative,
} from "./modules/db/libraryDB.js";
import { initSidebar } from "./modules/ui/sidebar.js";
import { initTabBar } from "./modules/ui/tab-bar.js";
import { applyStoredTheme } from "./modules/utils/theme.js";
import { showModal } from "./modules/components/modal.js";

applyStoredTheme();

(async () => {
  await loadViews();

  const { initPlayer, togglePlay, playNext, playPrev, mode } =
    await import("./modules/components/player.js");
  const { initFavorites } = await import("./modules/components/favorites.js");
  const { initAllSongs } = await import("./modules/components/all-songs.js");
  const { initVisualizerVar } =
    await import("./modules/components/visualizer.js");
  const { initToast, eliminarToast, agregarToast } =
    await import("./modules/components/toast.js");
  const { initSongContextMenu } =
    await import("./modules/ui/song-context-menu.js");
  const { initSettings } = await import("./modules/components/settings.js");

  await import("./modules/ui/views.js");
  await import("./modules/ui/modals.js");
  await import("./modules/ui/song-context-menu.js");
  await import("./modules/components/playlists.js");

  initPlayer();
  initFavorites();
  initAllSongs();
  initVisualizerVar();
  initSettings();
  initSongContextMenu();
  // toast
  initToast();
  eliminarToast();
  // Sidebar desktop
  initSidebar();
  initTabBar();

  document
    .getElementById("import-folder-btn")
    ?.addEventListener("click", importFolderFromNative);

  document
    .getElementById("refresh-library-btn")
    ?.addEventListener("click", refreshLibraryFromNative);

  // También permite refrescar sin perder la vista actual.
  document.getElementById("clear-db-btn")?.addEventListener("click", () => {
    showModal({
      title: "¿Estás seguro de que quieres eliminar todo? ",
      message: `Esta acción no se puede deshacer.`,
      buttons: [
        {
          text: "Confirmar",
          action: clearLibraryFromNative,
        },
        {
          text: "Cancelar",
          action: null,
        },
      ],
    });
  });

  // Favoritos (IndexedDB) y biblioteca nativa (SQLite + escaneo)
  await loadFavorites();
  await loadFromDatabase();

  // Exponer funciones

  window.togglePlay = togglePlay;
  window.playNext = playNext;
  window.playPrev = playPrev;
  window.mode = mode;
  window.agregarToast = agregarToast;
  window.eliminarToast = eliminarToast;
})();
