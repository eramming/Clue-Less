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
