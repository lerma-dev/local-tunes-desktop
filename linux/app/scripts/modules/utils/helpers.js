// --- UTILIDADES ---

export function applyMarqueeIfNeeded(element) {
    if (!element) return;
    const container = element.parentElement;
    element.classList.remove('animate-marquee');
    if (element.scrollWidth > container.clientWidth) {
        element.classList.add('animate-marquee');
    }
}

export function escapeJS(str) {
    return str.replace(/'/g, "\\'");
}

// Miniatura de portada o icono por defecto para las listas de canciones.
export function albumArtMarkup(song) {
    const url = song?.thumbnail_url;
    if (!url) {
        return `<l-icon name="musical-note"></l-icon>`;
    }

    return `<img class="album-art-img" src="${url}" alt="" loading="lazy" decoding="async" onerror="this.style.display='none';if(this.nextElementSibling)this.nextElementSibling.style.display=''"><l-icon name="musical-note" style="display:none"></l-icon>`;
}

// Restaura la portada (o el icono) cuando una canción deja de sonar.
export function restoreIdleArt(placeholder) {
    if (!placeholder) return;
    placeholder.innerHTML = albumArtMarkup({
        thumbnail_url: placeholder.dataset.thumb || null,
    });
}

export function formatTime(s) {
    const m = Math.floor(s / 60);
    const sc = Math.floor(s % 60);
    return `${m}:${sc < 10 ? '0' : ''}${sc}`;
}
