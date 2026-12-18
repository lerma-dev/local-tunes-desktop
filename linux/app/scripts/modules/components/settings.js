// scripts/modules/components/settings.js
import { state } from "../utils/state.js";
import { setTheme, getStoredTheme } from "../utils/theme.js";
import { setMode, getStoredMode, syncModeIcon } from "../utils/mode.js";
import { openExternal, getBackgroundMode, setBackgroundMode, waitForNativeApi, getTrash, restoreTrashItem, sendTrashItemToSystem, deleteTrashItem, emptyTrash, getHiddenFolders, restoreHiddenFolder, forgetHiddenFolder } from "../core/linux.core.js";
import { applyNativePayload } from "../db/libraryDB.js";
import {
  exportBackup,
  importBackup,
  checkBackupReminder,
  checkVersionChange,
} from "../utils/backup.js";
import { initVersionApp } from "../utils/version_app.js";
import { agregarToast } from "./toast.js";
import { showModal } from "./modal.js";
let settingsInitialized = false;
let lockedScrollTop = 0;
let hideSectionTimeout = null;
// Debe coincidir con la transición más larga del panel (.settings-panel: 0.38s)
const CLOSE_ANIM_MS = 400;

function lockBodyScroll() {
  const appEl = document.getElementById("app");
  if (!appEl) return;
  lockedScrollTop = appEl.scrollTop;
  appEl.classList.add('no-scroll');
}

function unlockBodyScroll() {
  const appEl = document.getElementById("app");
  if (!appEl) return;
  appEl.classList.remove('no-scroll');
  appEl.scrollTop = lockedScrollTop;
}

function showSettingsSection() {
  const section = document.getElementById("settings_section");
  if (!section) return;
  if (hideSectionTimeout) {
    clearTimeout(hideSectionTimeout);
    hideSectionTimeout = null;
  }
  section.style.display = "block";
}

function hideSettingsSectionAfterAnim() {
  const section = document.getElementById("settings_section");
  if (!section) return;
  if (hideSectionTimeout) clearTimeout(hideSectionTimeout);
  hideSectionTimeout = setTimeout(() => {
    section.style.display = "none";
    hideSectionTimeout = null;
  }, CLOSE_ANIM_MS);
}

function openSettings() {
  showSettingsSection();
  document.getElementById("settings-panel").classList.add("is-open");
  document.getElementById("settings-overlay").classList.add("is-open");
  // Bloquea el scroll del fondo
  lockBodyScroll();
}
export function openSettingsHandler() {
  showSettingsSection();
  document.getElementById("settings-panel").classList.add("is-open");
  document.getElementById("settings-overlay").classList.add("is-open");
  lockBodyScroll();
  checkBackupReminder();
  checkVersionChange();
}

// --------------------------------------------------------------- Papelera ---
function escapeHtml(value) {
  return String(value ?? "").replace(
    /[&<>"']/g,
    (ch) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[
        ch
      ]),
  );
}

function trashDaysLabel(days) {
  const count = Number(days ?? 0);
  if (count <= 0) {
    return "Se enviará a la papelera del sistema";
  }
  return `Se envía a la papelera del sistema en ${count} día${
    count === 1 ? "" : "s"
  }`;
}

async function openTrashModal() {
  const nativeApi = await waitForNativeApi(4000);
  if (!nativeApi || typeof nativeApi.get_trash !== "function") {
    agregarToast({
      tipo: "Info",
      titulo: "Papelera",
      descripcion: "Solo está disponible en la app de escritorio.",
      autoClose: true,
    });
    return;
  }

  const detail = await getTrash();
  if (detail?.ok === false) {
    agregarToast({
      tipo: "Error",
      titulo: "No se pudo abrir la Papelera",
      descripcion: detail.error || "Error desconocido.",
      autoClose: false,
    });
    return;
  }

  renderTrashModal(detail || {});
}

function renderTrashModal(detail) {
  const items = Array.isArray(detail.items) ? detail.items : [];
  const path = detail.path || "";
  const maxDays = detail.max_days ?? 30;

  const rows = items
    .map((item) => {
      const id = escapeHtml(item.id);
      const name = escapeHtml(item.name);
      const original = escapeHtml(
        item.original_path || "Ubicación desconocida",
      );
      const days = Number(item.days_left ?? maxDays);

      return `
      <div class="trash-item">
        <div class="trash-item__info">
          <div class="trash-item__name">${name}</div>
          <div class="trash-item__path" title="${original}">${original}</div>
          <div class="trash-item__days">${trashDaysLabel(days)}</div>
        </div>
        <div class="trash-item__actions">
          <button type="button" class="trash-item__restore" data-trash-restore="${id}">Restaurar</button>
          <button type="button" class="trash-item__system" data-trash-system="${id}">Mandar a la papelera del sistema</button>
          <button type="button" class="trash-item__delete" data-trash-delete="${id}">Borrar definitivamente</button>
        </div>
      </div>`;
    })
    .join("");

  const listHTML = items.length
    ? `<div class="trash-list">${rows}</div>`
    : `<p class="trash-empty">La Papelera está vacía.</p>`;

  const buttons = [{ text: "Cerrar", action: null }];

  if (items.length) {
    buttons.unshift({
      text: "Enviar todo al sistema",
      className: "confirm-btn--danger",
      action: async () => {
        const result = await emptyTrash();
        if (result?.ok === false) {
          agregarToast({
            tipo: "Error",
            titulo: "No se pudo vaciar la Papelera",
            descripcion: result.error || "Error desconocido.",
            autoClose: false,
          });
          return;
        }

        agregarToast({
          tipo: "Exito",
          titulo: "Papelera",
          descripcion: `${result.count ?? 0} archivo${
            (result.count ?? 0) === 1 ? "" : "s"
          } enviado${
            (result.count ?? 0) === 1 ? "" : "s"
          } a la papelera del sistema.`,
          autoClose: true,
        });
        setTimeout(openTrashModal, 0);
      },
    });
  }

  showModal({
    title: "Papelera",
    message: `
      <p class="trash-hint">
        Las canciones eliminadas se guardan aquí y se envían a la papelera
        del sistema después de <strong>${maxDays} días</strong>.
      </p>
      <div class="trash-path">
        <span>Ubicación</span>
        <code>${escapeHtml(path)}</code>
      </div>
      ${listHTML}
    `,
    buttons,
  });

  const container = document.getElementById("content-modal");

  container.querySelectorAll("[data-trash-restore]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      btn.disabled = true;
      const result = await restoreTrashItem(btn.dataset.trashRestore);

      if (result?.ok === false) {
        agregarToast({
          tipo: "Error",
          titulo: "No se pudo restaurar",
          descripcion: result.message || result.error || "Error desconocido.",
          autoClose: false,
        });
        btn.disabled = false;
        return;
      }

      await applyNativePayload(result);
      agregarToast({
        tipo: "Exito",
        titulo: "Canción restaurada",
        descripcion: result.restored
          ? `Devuelta a ${result.restored}.`
          : "Devuelta a su carpeta original.",
        autoClose: true,
      });
      openTrashModal();
    });
  });

  container.querySelectorAll("[data-trash-system]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      btn.disabled = true;
      const result = await sendTrashItemToSystem(btn.dataset.trashSystem);

      if (result?.ok === false) {
        agregarToast({
          tipo: "Error",
          titulo: "No se pudo enviar a la papelera del sistema",
          descripcion: result.message || result.error || "Error desconocido.",
          autoClose: false,
        });
        btn.disabled = false;
        return;
      }

      agregarToast({
        tipo: "Exito",
        titulo: "Enviada a la papelera del sistema",
        descripcion:
          "Puedes recuperarla desde la papelera de tu escritorio.",
        autoClose: true,
      });
      openTrashModal();
    });
  });

  container.querySelectorAll("[data-trash-delete]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const item = items.find((entry) => entry.id === btn.dataset.trashDelete);
      const name = escapeHtml(item?.name || "este archivo");

      showModal({
        title: "Borrar definitivamente",
        message: `
          <p>
            ¿Borrar <strong>${name}</strong> para siempre?
            Esta acción no se puede deshacer.
          </p>
        `,
        buttons: [
          {
            text: "Borrar definitivamente",
            className: "confirm-btn--danger",
            action: async () => {
              const result = await deleteTrashItem(btn.dataset.trashDelete);
              if (result?.ok === false) {
                agregarToast({
                  tipo: "Error",
                  titulo: "No se pudo borrar",
                  descripcion:
                    result.message || result.error || "Error desconocido.",
                  autoClose: false,
                });
              } else {
                agregarToast({
                  tipo: "Exito",
                  titulo: "Archivo borrado",
                  descripcion: "Se eliminó definitivamente.",
                  autoClose: true,
                });
              }
              setTimeout(openTrashModal, 0);
            },
          },
          {
            text: "Cancelar",
            action: () => setTimeout(openTrashModal, 0),
          },
        ],
      });
    });
  });
}

// Carpetas ocultas 
async function openHiddenFoldersModal() {
  const nativeApi = await waitForNativeApi(4000);
  if (!nativeApi || typeof nativeApi.get_hidden_folders !== "function") {
    agregarToast({
      tipo: "Info",
      titulo: "Carpetas ocultas",
      descripcion: "Solo está disponible en la app de escritorio.",
      autoClose: true,
    });
    return;
  }

  const result = await getHiddenFolders();
  if (result?.ok === false) {
    agregarToast({
      tipo: "Error",
      titulo: "No se pudieron leer las carpetas ocultas",
      descripcion: result.error || "Error desconocido.",
      autoClose: false,
    });
    return;
  }

  renderHiddenFoldersModal(Array.isArray(result.items) ? result.items : []);
}

function renderHiddenFoldersModal(items) {
  const rows = items
    .map((item) => {
      const path = escapeHtml(item.path);
      const name = escapeHtml(item.name || item.path);
      const status = item.exists
        ? item.is_default
          ? "Dentro de tu música"
          : "Carpeta importada"
        : "La carpeta ya no existe en el disco";

      return `
      <div class="trash-item">
        <div class="trash-item__info">
          <div class="trash-item__name">${name}</div>
          <div class="trash-item__path" title="${path}">${path}</div>
          <div class="trash-item__days">${status}</div>
        </div>
        <div class="trash-item__actions">
          <button type="button" class="trash-item__restore" data-hidden-restore="${path}">Restaurar</button>
          <button type="button" class="trash-item__delete" data-hidden-forget="${path}">Eliminar de la DB</button>
        </div>
      </div>`;
    })
    .join("");

  const listHTML = items.length
    ? `<div class="trash-list">${rows}</div>`
    : `<p class="trash-empty">No hay carpetas ocultas.</p>`;

  showModal({
    title: "Carpetas ocultas",
    message: `
      <p class="trash-hint">
        Restaurar la devuelve a tu biblioteca; quitarla no borra tus archivos.
        Si está en <code>~/Music</code> o <code>~/Música</code>, volverá a aparecer al refrescar o abrir la app.
      </p>
      ${listHTML}
    `,
    buttons: [{ text: "Cerrar", action: null }],
  });

  const container = document.getElementById("content-modal");

  container.querySelectorAll("[data-hidden-restore]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      btn.disabled = true;
      const result = await restoreHiddenFolder(btn.dataset.hiddenRestore);

      if (result?.ok === false) {
        agregarToast({
          tipo: "Error",
          titulo: "No se pudo restaurar la carpeta",
          descripcion: result.error || "Error desconocido.",
          autoClose: false,
        });
        btn.disabled = false;
        return;
      }

      await applyNativePayload(result);
      agregarToast({
        tipo: result.exists === false ? "Info" : "Exito",
        titulo:
          result.exists === false
            ? "Carpeta no encontrada"
            : "Carpeta restaurada",
        descripcion:
          result.exists === false
            ? "La carpeta ya no existe en el disco; se quitó de las ocultas."
            : "Volvió a mostrarse en la biblioteca.",
        autoClose: true,
      });
      openHiddenFoldersModal();
    });
  });

  container.querySelectorAll("[data-hidden-forget]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const path = btn.dataset.hiddenForget;
      const item = items.find((entry) => entry.path === path);
      const name = escapeHtml(item?.name || path);

      showModal({
        title: "Eliminar de la base de datos",
        message: `
          <p>
            Se eliminará el registro de <strong>${name}</strong> en
            <code>hidden_folders</code>. La carpeta y sus archivos no se
            borran.
          </p>
          <p style="font-size:0.82em; opacity:0.75;">
            Si está dentro de tu carpeta de música, el escaneo automático
            podría volver a mostrarla al refrescar.
          </p>
        `,
        buttons: [
          {
            text: "Eliminar de la DB",
            className: "confirm-btn--danger",
            action: async () => {
              const result = await forgetHiddenFolder(path);
              if (result?.ok === false) {
                agregarToast({
                  tipo: "Error",
                  titulo: "No se pudo eliminar el registro",
                  descripcion: result.error || "Error desconocido.",
                  autoClose: false,
                });
              } else {
                agregarToast({
                  tipo: "Exito",
                  titulo: "Registro eliminado",
                  descripcion: "La carpeta ya no está marcada como oculta.",
                  autoClose: true,
                });
              }
              setTimeout(openHiddenFoldersModal, 0);
            },
          },
          {
            text: "Cancelar",
            action: () => setTimeout(openHiddenFoldersModal, 0),
          },
        ],
      });
    });
  });
}

export function initSettings() {
  const panel = document.getElementById("settings-panel");
  const overlay = document.getElementById("settings-overlay");
  const closeBtn = document.getElementById("settings-close-btn");
  const libraryBtn = document.getElementById("btn_settings_library");
  const aboutMeBtn = document.getElementById("btn_settings_aboutMe");
  const BuyMeAcoffee = document.getElementById("buymeacoffee");
  const portalBtn = document.getElementById("portal-btn");

  window.abrirAjustes = openSettingsHandler;

  initVersionApp();

  if (settingsInitialized) return;
  settingsInitialized = true;

  const sidebarBtn = document.getElementById("setting-btn-sidebar");
  if (sidebarBtn) {
    sidebarBtn.removeEventListener("click", openSettingsHandler);
    sidebarBtn.addEventListener("click", (e) => {
      e.stopImmediatePropagation();
      openSettingsHandler();
    });
  }

  // -- Boton de biblioteca
  libraryBtn.addEventListener("click", () => {
    agregarToast({
      tipo: "Info",
      titulo: "¿Problemas para compartir?",
      descripcion: "La función de compartir archivos en Windows funciona mejor en Microsoft Edge. Si usas otro navegador, usa el botón de importar en la pantalla principal.",
      autoClose: true,
    });
  });

  // -- Boton de portal
  portalBtn.addEventListener("click", () => {
    openExternal("https://lerma-dev.vercel.app");
  });

  // -- Apóyame
  BuyMeAcoffee.addEventListener("click", () => {
    showModal({
      title: `
        <div style="display: flex; align-items: center; justify-content: center; gap: 8px;">
          <span>Invítame un café</span>
        </div>
      `,
      message: `
        <p style="margin-top: 8px; font-size: 0.95em; line-height: 1.5; opacity: 0.9;">
          Local Tunes es y seguirá siendo gratis, local y sin anuncios.
        </p>
        <p style="margin-top: 10px; font-size: 0.88em; line-height: 1.5; opacity: 0.78;">
          No estás obligado a nada, pero si te gusta el proyecto y quieres echarme una mano,
          cualquier aporte se agradece muchísimo. ¡Gracias por escuchar!
        </p>
      `,
      buttons: [
        {
          text: "Apoyar",
          action: () => {
            openExternal("https://buymeacoffee.com/debugappwe4");
          }
        },
        {
          text: "Ahora no",
          action: null
        }
      ]
    });
  });

  // -- Boton de acerca de 
  aboutMeBtn.addEventListener("click", () => {
    const version = localStorage.getItem("AppVersion") || "0.0.0";
    showModal({
      title: `
      <div style="text-align: center; display: flex; align-item: center; justify-content: center; gap:4px;">
        <img src='./assets/icons/favicon.svg' alt="icono" style='width: 30px; height: 30px;'>
        Acerca de Local Tunes
      </div>
      `,
      message: `
        <p style="margin-top: 10px; font-size: 0.9em; opacity: 0.8;">
          © 2026 Hector Lerma. Todos los derechos reservados.
        </p>
        <p style="margin-top: 15px; font-size: 0.85em;">
          Software de propiedad intelectual de Hector Lerma. 
          Uso permitido únicamente para fines de estudio personal y aprendizaje.
        </p>
      `,
      buttons: [
        {
          text: "Cerrar",
          action: null
        }
      ]
    });
  });

  // --- Botón de móvil ---
  const mobileBtn = document.getElementById("settings-btn");
  if (mobileBtn) {
    mobileBtn.removeEventListener("click", openSettingsHandler);
    mobileBtn.addEventListener("click", (e) => {
      e.stopImmediatePropagation();
      openSettingsHandler();
    });
  }

  // --- Cierre y Teclas ---
  function closeSettings() {
    panel.classList.remove("is-open");
    overlay.classList.remove("is-open");
    unlockBodyScroll();
    hideSettingsSectionAfterAnim();
  }
  window.closeSettingsPanel = closeSettings;

  closeBtn.addEventListener("click", closeSettings);
  overlay.addEventListener("click", closeSettings);

  document.addEventListener("keydown", (e) => {
    if (e.altKey && e.key.toLowerCase() === "s") {
      e.preventDefault();
      openSettings();  
    }
    if (e.key === "Escape") {
      closeSettings();
    }
  });

  // --- Toggle: Tema (usa theme.js para leer/guardar) ---
  const toggleTheme = document.getElementById("toggle-theme");
  const themeIcon = document.getElementById("theme-icon");

  const isDarkOnLoad = getStoredTheme() !== "light";
  toggleTheme.checked = isDarkOnLoad;
  themeIcon.setAttribute("name", isDarkOnLoad ? "mode-dark" : "mode-ligth");

  toggleTheme.addEventListener("change", () => {
    const isDark = toggleTheme.checked;
    setTheme(isDark ? "dark" : "light");
    themeIcon.setAttribute("name", isDark ? "mode-dark" : "mode-ligth");
  });

  // --- Toggle: Mantener en segundo plano (bandeja del sistema) ---
  const backgroundRow = document.getElementById("setting-background");
  const toggleBackground = document.getElementById("toggle-background");

  if (backgroundRow && toggleBackground) {
    toggleBackground.addEventListener("change", async () => {
      const desired = toggleBackground.checked;
      toggleBackground.disabled = true;

      const result = await setBackgroundMode(desired);
      toggleBackground.disabled = false;

      if (result?.ok === false) {
        toggleBackground.checked = !desired;
        agregarToast({
          tipo: "Error",
          titulo: "No se pudo cambiar el segundo plano",
          descripcion:
            result.error ||
            "No se pudo iniciar el icono de la bandeja del sistema.",
          autoClose: false,
        });
        return;
      }

      toggleBackground.checked = Boolean(result?.enabled);

      agregarToast({
        tipo: desired ? "Exito" : "Info",
        titulo: desired
          ? "Segundo plano activado"
          : "Segundo plano desactivado",
        descripcion: desired
          ? "La app seguirá abierta en la bandeja al cerrar."
          : "La app se cerrará al pulsar la X.",
        autoClose: true,
      });
    });

    (async () => {
      const nativeApi = await waitForNativeApi(4000);
      if (!nativeApi || typeof nativeApi.get_background_mode !== "function") {
        backgroundRow.style.display = "none";
        return;
      }

      const result = await getBackgroundMode();
      if (result?.ok !== false) {
        toggleBackground.checked = Boolean(result?.enabled);
      }
    })();
  }

  // --- Papelera y carpetas ocultas ---
  const trashBtn = document.getElementById("papelera-btn");
  const hiddenFoldersBtn = document.getElementById("hidden-folders-btn");

  if (trashBtn) {
    trashBtn.addEventListener("click", openTrashModal);
  }
  if (hiddenFoldersBtn) {
    hiddenFoldersBtn.addEventListener("click", openHiddenFoldersModal);
  }

  (async () => {
    const nativeApi = await waitForNativeApi(4000);
    if (nativeApi) return;
    if (trashBtn) trashBtn.style.display = "none";
    if (hiddenFoldersBtn) hiddenFoldersBtn.style.display = "none";
  })();


  state.playMode = getStoredMode();
  syncModeIcon();


  // --- Respaldo: Dropdown custom ---
  const backupRow = document.getElementById("backup-row");
  const backupDropdown = document.getElementById("backup-dropdown");
  const importFileInput = document.getElementById("import-file-input");

  function openBackupDropdown() {
    backupRow.classList.add("is-open");
    backupDropdown.classList.add("is-open");
    backupDropdown.setAttribute("aria-hidden", "false");
  }

  function closeBackupDropdown() {
    backupRow.classList.remove("is-open");
    backupDropdown.classList.remove("is-open");
    backupDropdown.setAttribute("aria-hidden", "true");
  }

  backupRow.addEventListener("click", (e) => {
    if (e.target.closest(".backup-option")) return;
    backupDropdown.classList.contains("is-open")
      ? closeBackupDropdown()
      : openBackupDropdown();
  });

  backupDropdown.querySelectorAll(".backup-option").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const action = btn.dataset.action;
      closeBackupDropdown();
      if (action === "export") {
        await exportBackup();
      } else if (action === "import") {
        importFileInput.click();
      }
    });
  });

  importFileInput.addEventListener("change", async () => {
    const file = importFileInput.files[0];
    if (!file) return;
    await importBackup(file);
    importFileInput.value = "";
  });

  document.addEventListener("click", (e) => {
    if (!backupRow.contains(e.target)) closeBackupDropdown();
  });

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") closeBackupDropdown();
  });

  // --- Toggle: Aleatorio ---
  const toggleShuffle = document.getElementById("toggle-shuffle");
  toggleShuffle.checked = state.playMode === "shuffle";

  toggleShuffle.addEventListener("change", () => {
    const icon = document.getElementById("mode-icon");
    if (toggleShuffle.checked) {
      state.playMode = "shuffle";
      if (toggleRepeat.checked) toggleRepeat.checked = false;
      if (icon) icon.setAttribute("name", "shuffle");
    } else {
      state.playMode = "list";
      if (icon) icon.setAttribute("name", "repeat");
    }
    setMode(state.playMode);
    syncModeIcon();
  });

  // --- Toggle: Repetir ---
  const toggleRepeat = document.getElementById("toggle-repeat");
  toggleRepeat.checked = state.playMode === "repeat-one";

  toggleRepeat.addEventListener("change", () => {
    const icon = document.getElementById("mode-icon");
    if (toggleRepeat.checked) {
      state.playMode = "repeat-one";
      if (toggleShuffle.checked) toggleShuffle.checked = false;
      if (icon) icon.setAttribute("name", "repeat-one");
    } else {
      state.playMode = "list";
      if (icon) icon.setAttribute("name", "repeat");
    }
    setMode(state.playMode);
    syncModeIcon();
  });

  // --- Botón Ecualizador en Ajustes ---
  const eqRow = [...document.querySelectorAll(".settings-row")].find(
    (row) =>
      row.querySelector(".settings-row__label")?.textContent.trim() ===
      "Ecualizador",
  );
  if (eqRow) {
    eqRow.addEventListener("click", () => {
      closeSettings();
      setTimeout(() => {
        import("./equalizer-ui.js").then(({ toggleEQPanel }) =>
          toggleEQPanel(),
        );
      }, 350);
    });
  }
}
