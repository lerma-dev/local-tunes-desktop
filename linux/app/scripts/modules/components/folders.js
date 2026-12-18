// app/scripts/modules/components/folders.js
import { state } from "../utils/state.js";
import { showDetailView } from "../ui/views.js";
import { applyMarqueeIfNeeded } from "../utils/helpers.js";
import { showModal } from "./modal.js";
import { removeFolderFromNative } from "../db/libraryDB.js";

const detectedFoldersDiv = document.getElementById("detected-folders");
const loadingOverlay = document.getElementById("loading-overlay");

export function renderFolders() {
  detectedFoldersDiv.innerHTML = "";
  const folderKeys = Object.keys(state.library);
  const Titles = [];

  if (folderKeys.length === 0) {
    detectedFoldersDiv.innerHTML = `
      <p style="grid-column: 1/-1; text-align: center; opacity: 0.5; padding: 20px;">
        No hay carpetas.
      </p>
  `;
    loadingOverlay.style.display = "none";
    return;
  }

  folderKeys.forEach((name) => {
    const card = document.createElement("div");
    card.className = "folder-card-grid marquee-container";
    card.innerHTML = `
      <button class="delete-folder-btn" title="Quitar de la biblioteca">
        <l-icon name="eye-off-outline"></l-icon>
      </button>
      <div style="font-size:2rem;"><l-icon name="folder-open"></l-icon></div>
      <div class="f-name-wrapper">
        <div class="f-name marquee-text"></div>
      </div>
      <div class="f-count">${state.library[name].length} canciones</div>
    `;

    card.querySelector(".f-name").textContent = name;
    card.title = state.folders[name]?.path || name;
    card.querySelector(".delete-folder-btn").addEventListener("click", (event) => {
      deleteFolder(name, event);
    });

    card.onclick = () => showDetailView(name);
    detectedFoldersDiv.appendChild(card);
    Titles.push(card.querySelector(".marquee-text"));
  });

  requestAnimationFrame(() => {
    setTimeout(() => {
      loadingOverlay.style.display = "none";
    }, 300);
    Titles.forEach((el) => applyMarqueeIfNeeded(el));
  });
}

export async function deleteFolder(folderName, event) {
  event.stopPropagation();

  showModal({
    title: "Ocultar Carpeta",
    message: `¿Quieres ocultar "${folderName}" de la biblioteca? Sus canciones seguirán en tu dispositivo y podrás restaurarla después.`,
    buttons: [
      {
        text: "Confirmar",
        action: async () => {
          await removeFolderFromNative(folderName);
        },
      },
      {
        text: "Cancelar",
        action: null,
      },
    ],
  });
}

// Exponer globalmente para uso en onclick HTML
window.deleteFolder = deleteFolder;
