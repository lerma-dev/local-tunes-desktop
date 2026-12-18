export const initVersionApp = () => {
  const appVersion = localStorage.getItem("AppVersion") ?? "0.0.0"; 
  const tag_version = document.getElementById("version_app");

  // Función interna para actualizar el texto
  const updateDisplay = (version) => {
    let appChannel = "Desktop";

    if (tag_version) {
      tag_version.textContent = `Local Tunes v${version} ${appChannel}`;
    }
  };
  updateDisplay(appVersion);
};