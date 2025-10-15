import { Room } from "./enums.js"

export function renderBoard() {
    const boardDiv = document.getElementById("board");
    if (!boardDiv) {
        alert("Expected 'board' HTMLElement");
        return;
    }
    boardDiv.innerHTML = "";
    for (const name of Object.values(Room)) {
        const cell = document.createElement("div");
        cell.className = "cell";
        cell.textContent = name;
        boardDiv.appendChild(cell);
    }
}