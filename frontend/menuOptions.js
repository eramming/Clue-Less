import { log } from "./utilities.js"
import { renderBoard } from "./renderBoard.js"

export async function joinGame() {
    const startBtn = document.getElementById("startBtn");
    const status = document.getElementById("status");
    const gameArea = document.getElementById("gameArea");
    const gameIdInput = document.getElementById("gameId");
    const playerNameInput = document.getElementById("playerName");

    if (!startBtn || !status || !gameArea || !gameIdInput || !playerNameInput) {
        alert("Expected ['startBtn', 'status', 'gameArea', 'gameId', 'playerName'] HTMLElements");
        return;
    }
    const playerName = playerNameInput.value.trim();
    const gameId = gameIdInput.value.trim();
    if (!playerName || !gameId) {
        alert("Enter both Game ID and Player Name.");
        return;
    }

    log(`Joining game ${gameId} as ${playerName}...`);

    const res = await fetch(`/game/${gameId}/join?player_name=${playerName}`, { method: "POST" });

    if (!res.ok) {
        const err = await res.json();
        log(`❌ Failed: ${err.detail}`);
        return;
    }

    const data = await res.json();
    log(`✅ ${JSON.stringify(data)}`);
    startBtn.disabled = false;

    const ws = new WebSocket(`ws://${location.host}/ws/${gameId}/${playerName}`);

    ws.onopen = () => {
    status.textContent = `Connected to game ${gameId}`;
    log("WebSocket connected.");

    // Now show game area and render board
    gameArea.style.display = "flex";
    
    renderBoard();
    };

    ws.onmessage = (event) => {
    const msg = JSON.parse(event.data);
    log(`📨 ${JSON.stringify(msg)}`);
    };

    ws.onclose = () => {
    status.textContent = "Disconnected";
    log("🔌 WebSocket closed.");
    gameArea.style.display = "none";
    };
}

// export async function createGame(playerName) {

// }