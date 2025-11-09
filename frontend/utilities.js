export function log(message) {
    const logDiv = document.getElementById("log");
    if (!logDiv) {
        alert("Expected 'log' HTMLElement");
        return;
    }
    const p = document.createElement("div");
    p.textContent = message;
    logDiv.appendChild(p);
    logDiv.scrollTop = logDiv.scrollHeight;
}

export function titleCase(str) {
    if (!str || typeof str !== 'string') return str;
    return str.split(/\s+/).map(w => w.charAt(0).toUpperCase() + w.slice(1)).join(' ');
}
