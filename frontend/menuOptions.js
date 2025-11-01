import { log } from "./utilities.js";
import { renderBoard, renderPlayersOnBoard } from "./renderBoard.js";
import { GameCommand } from "./enums.js";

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
    joinGameHelper(gameId, playerName);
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
    joinGameHelper(data.game_id, playerName);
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
        alert(data["error"]);
        return;
    }
    startBtn.disabled = false;
    // Use the UUID returned by the server as the player identifier for the websocket
    const playerId = data.player_id;
    const ws = new WebSocket(`ws://${location.host}/ws/${gameId}/${playerId}`);

    // expose connection and playerName globally so index.html's startBtn handler can access them
    window.ws = ws;
    window.playerName = playerName;
    window.playerId = playerId;
    window.gameId = gameId;

    ws.onopen = () => {
        status.textContent = `Connected to game ${gameId}`;
        log("WebSocket connected.");

        // First show game area
        log("Making game area visible...");
        gameArea.style.display = "flex";
        
        // Immediately check if players div exists
        const playersDiv = document.getElementById("players");
        log(playersDiv ? "Players div found immediately" : "Players div not found immediately");
        
        // Give DOM time to update before accessing elements
        setTimeout(() => {
            log("Rendering board...");
            renderBoard();
            
            // Double check players div exists
            const playersDivAfterDelay = document.getElementById("players");
            log(playersDivAfterDelay ? "Players div found after delay" : "Players div still not found after delay");
            
            // Fetch current player list and render it
            log("Fetching players...");
            fetch(`/game/${gameId}/players`)
                .then((r) => r.json())
                .then((players) => {
                    if (players && Array.isArray(players)) {
                        log(`Found ${players.length} players to render`);
                        // cache players for incremental updates
                        window.currentPlayers = players;
                        
                        // Final check for players div
                        const finalPlayersDiv = document.getElementById("players");
                        if (!finalPlayersDiv) {
                            log("⚠️ Critical: Players div not found after all attempts");
                            // List all elements with ID to help debug
                            const allElements = document.querySelectorAll("[id]");
                            log("Found elements with IDs: " + Array.from(allElements).map(el => el.id).join(", "));
                            return;
                        }
                        
                        log("Rendering players...");
                        renderPlayers(players);
                        // render on-board markers if pos available
                        try { 
                            log("Rendering players on board...");
                            renderPlayersOnBoard(players); 
                        } catch (e) { 
                            log(`Error rendering on board: ${e}`);
                        }
                        // ensure movement UI reflects current steps (likely zero)
                        updateMovementUI();
                    }
                })
                .catch((e) => log(`Failed to fetch players: ${e}`));
        }, 100); // small delay to ensure DOM is updated
        // Attach keyboard handlers for arrow keys
        window._movementKeyHandler = (ev) => {
            if (!window || !window.ws) return;
            if (ev.key === 'ArrowUp') movePlayer('up');
            if (ev.key === 'ArrowDown') movePlayer('down');
            if (ev.key === 'ArrowLeft') movePlayer('left');
            if (ev.key === 'ArrowRight') movePlayer('right');
        };
        document.addEventListener('keydown', window._movementKeyHandler);
    };
    ws.onmessage = (event) => {
        const msg = JSON.parse(event.data);

        if (msg.event === "game_state_update" && msg.game_state?.players) {
            const players = msg.game_state.players;
            log(`📍 Received game_state_update with ${players.length} players`);
            window.currentPlayers = players;
            renderPlayersOnBoard(players);
        } else if (msg.type === "UPDATE_POSITIONS" && Array.isArray(msg.players)) {
            window.currentPlayers = msg.players;
            renderPlayersOnBoard(msg.players);
        } else if (msg.type === "PLAYER_MOVED") {
            log(`👣 ${msg.player} moved ${msg.direction}`);
            if (msg.players && Array.isArray(msg.players)) {
                window.currentPlayers = msg.players;
                renderPlayersOnBoard(msg.players);
            }
        } else if (msg.type === "ROLL_RESULT") {
            log(`🎲 ${msg.player} rolled a ${msg.value}`);
        } else if (msg.type === "GAME_STARTED") {
            log(`🎮 Game started!`);
        } else if (msg.type === "PLAYER_HAND") {
            log(`🖐️ Received your hand: ${msg.hand.join(", ")}`);
            renderPlayerHand(msg.hand);
        } else {
            log(`📨 Unknown message: ${JSON.stringify(msg)}`);
        }
        };

    ws.onclose = () => {
        status.textContent = "Disconnected";
        log("🔌 WebSocket closed.");
        gameArea.style.display = "none";
        if (window._movementKeyHandler) {
            document.removeEventListener('keydown', window._movementKeyHandler);
            window._movementKeyHandler = null;
        }
    };
}

function renderPlayers(players) {
    const playersDiv = document.getElementById("players");
    if (!playersDiv) {
        console.error("Players div not found!");
        return;
    }
    console.log("Rendering players:", players); // Debug log
    playersDiv.innerHTML = "";
    if (!players || !players.length) {
        playersDiv.innerHTML = "<div class='player-row'>No players yet</div>";
        return;
    }
    for (const p of players) {
        const row = document.createElement('div');
        row.className = 'player-row';

        const sw = document.createElement('span');
        sw.className = 'player-swatch';
        // deterministic color from id
        function colorFromId(id) {
            let h = 0;
            for (let i = 0; i < id.length; i++) { h = (h << 5) - h + id.charCodeAt(i); h |= 0; }
            const hue = Math.abs(h) % 360;
            return `hsl(${hue} 70% 50%)`;
        }
        sw.style.backgroundColor = colorFromId(p.id);
        sw.title = p.name;

        const label = document.createElement('span');
        label.textContent = p.name || 'Unknown Player';
        label.className = 'player-label';

        row.appendChild(sw);
        row.appendChild(label);
        playersDiv.appendChild(row);
        console.log("Added player:", p.name); // Debug log
    }
}

function renderPlayerHand(hand) {
    let handDiv = document.getElementById("playerHand");
    if (!handDiv) {
        handDiv = document.createElement("div");
        handDiv.id = "playerHand";
        handDiv.style.marginTop = "10px";
        handDiv.style.background = "#222";
        handDiv.style.padding = "8px";
        handDiv.style.borderRadius = "6px";
        handDiv.style.color = "#f0d90a";
        handDiv.style.textAlign = "center";
        document.getElementById("gameArea").appendChild(handDiv);
    }
    const cardsDiv = document.getElementById("handCards");
    if (!cardsDiv) return;
    
    cardsDiv.innerHTML = hand.map(c => `
    <span style="margin:4px;display:inline-block;">${c}</span>
    `).join("");
}

// Roll a random dice and notify backend
export function rollDice() {
    const ws = window.ws;
    const gameId = window.gameId;
    const playerName = window.playerName;
    const diceDisplay = document.getElementById("diceValue");

    if (!ws || ws.readyState !== WebSocket.OPEN) {
        log("⚠️ You must join before rolling dice.");
        return;
    }

    const roll = Math.floor(Math.random() * 6) + 1;
    diceDisplay.textContent = roll;

    ws.send(JSON.stringify({
        command: GameCommand.ROLL,
        payload: { player: playerName, value: roll }
    }));

    log(`🎲 ${playerName} rolled a ${roll}`);
    return roll;
}

export function movePlayer(direction) {
    const ws = window.ws;
    const gameId = window.gameId;
    const playerName = window.playerName;

    if (!ws || ws.readyState !== WebSocket.OPEN) {
        log("⚠️ You must join before moving.");
        return;
    }

    ws.send(JSON.stringify({
        command: GameCommand.MOVE,
        payload: { player: playerName, direction: direction }
    }));

    log(`🚶 ${playerName} moved ${direction}`);
}

function updateMovementUI() {
    const dv = document.getElementById('diceValue');
    const diceBtn = document.getElementById('diceBtn');
    const upBtn = document.getElementById('upBtn');
    const downBtn = document.getElementById('downBtn');
    const leftBtn = document.getElementById('leftBtn');
    const rightBtn = document.getElementById('rightBtn');
    const steps = window.remainingSteps || 0;
    
    if (dv) dv.textContent = String(steps);
    if (diceBtn) diceBtn.disabled = false; // always allow rolling
    
    const enabled = steps > 0;
    if (upBtn) upBtn.disabled = !enabled;
    if (downBtn) downBtn.disabled = !enabled;
    if (leftBtn) leftBtn.disabled = !enabled;
    if (rightBtn) rightBtn.disabled = !enabled;
}