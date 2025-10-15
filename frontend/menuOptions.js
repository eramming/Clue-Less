import { log } from "./utilities.js"
import { renderBoard } from "./renderBoard.js"

export async function joinGame() {
    const gameIdInput = document.getElementById("gameId");
    const playerNameInput = document.getElementById("jPlayerName");
    if (!gameIdInput || !playerNameInput) {
        alert("Expected ['gameId', 'jPlayerName'] HTMLElements");
        return;
    }
    const playerName = playerNameInput.value.trim();
    const gameId = gameIdInput.value.trim();
    if (!playerName || !gameId) {
        alert("Enter both Game ID and Player Name.");
        return;
    }
    joinGameHelper(gameId, playerName)
}

export async function createGame() {
    const playerNameInput = document.getElementById("cPlayerName");
    if (!playerNameInput) {
        alert("Expected ['cPlayerName'] HTMLElements");
        return;
    }
    const playerName = playerNameInput.value.trim();
    if (!playerName) {
        alert("Enter Player Name.");
        return;
    }

    log(`Creating game as ${playerName}...`);
    const res = await fetch(`/game`, { method: "POST" });

    if (!res.ok) {
        const err = await res.json();
        log(`❌ Failed: ${err.detail}`);
        return;
    }

    const data = await res.json();
    log(`✅ ${JSON.stringify(data)}`);
    joinGameHelper(data.game_id, playerName)
}

async function joinGameHelper(gameId, playerName) {
    const startBtn = document.getElementById("startBtn");
    const status = document.getElementById("status");
    const gameArea = document.getElementById("gameArea");
    if (!startBtn || !status || !gameArea) {
        alert("Expected ['startBtn', 'status', 'gameArea'] HTMLElements");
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
    if ("error" in data) {
        alert(data["error"])
        return;
    }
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