import { log } from "./utilities.js";
import { renderBoard, renderPlayersOnBoard, highlightValidMoves } from "./renderBoard.js";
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
                    }
                })
                .catch((e) => log(`Failed to fetch players: ${e}`));
        }, 100); // small delay to ensure DOM is updated
        // Attach keyboard handlers for arrow keys
        document.addEventListener('keydown', window._movementKeyHandler);
    };
    ws.onmessage = (event) => {
        const msg = JSON.parse(event.data);
        log(`📨 Received message: ${JSON.stringify(msg)}`);

        if (msg.event === "game_state_update" && msg.game_state?.players) {
            const players = msg.game_state.players;
            log(`📍 Received game_state_update with ${players.length} players: ${JSON.stringify(players)}`);
            window.currentPlayers = players;
            if (msg.game_state.current_turn_id) {
                window.currentTurnId = msg.game_state.current_turn_id;
                renderCurrentTurn(players, window.currentTurnId);
                highlightValidMoves(); // Update valid move highlights
            }
            renderPlayers(players); // Update player list
            renderPlayersOnBoard(players); // Update board
            log(`✅ Rendered ${players.length} players on board`);
        } else if ((msg.event === "turn_update") || (msg.type === "TURN_UPDATE")) {
            const turnId = msg.current_turn_id;
            if (turnId) {
                window.currentTurnId = turnId;
                renderCurrentTurn(window.currentPlayers || [], turnId);
                renderPlayers(window.currentPlayers || []);
                highlightValidMoves(); // Update valid move highlights
            }
        } else if (msg.type === "UPDATE_POSITIONS" && Array.isArray(msg.players)) {
            log(`📍 Received position update for ${msg.players.length} players: ${JSON.stringify(msg.players)}`);
            window.currentPlayers = msg.players;
            renderPlayers(msg.players); // Update player list
            renderPlayersOnBoard(msg.players); // Update board
            log(`✅ Updated positions for ${msg.players.length} players`);
        } else if (msg.type === "PLAYER_MOVED") {
            log(`👣 ${msg.player} moved ${msg.direction}`);
            if (msg.players && Array.isArray(msg.players)) {
                window.currentPlayers = msg.players;
                renderPlayers(msg.players); // Update player list
                renderPlayersOnBoard(msg.players); // Update board
            }
        } else if (msg.type === "GAME_STARTED") {
            log(`🎮 Game started!`);
        } else if (msg.type === "PLAYER_HAND") {
            log(`🖐️ Received your hand: ${msg.hand.join(", ")}`);
            renderPlayerHand(msg.hand);
        } else {
            log(`❓ Unknown message type: ${JSON.stringify(msg)}`);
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
    log("Rendering players list:", players);
    
    // Clear existing content
    playersDiv.innerHTML = "";
    
    if (!players || !players.length) {
        playersDiv.innerHTML = "<div class='player-row'>Waiting for players to join...</div>";
        return;
    }

    // Keep server-provided order (join order from backend)
    const sortedPlayers = players;
    
    for (const p of sortedPlayers) {
        const row = document.createElement('div');
        row.className = 'player-row';
        row.dataset.playerId = p.id;  // Store player ID for potential updates

        // Create color swatch
        const sw = document.createElement('span');
        sw.className = 'player-swatch';
        function colorFromId(id) {
            let h = 0;
            for (let i = 0; i < id.length; i++) { h = (h << 5) - h + id.charCodeAt(i); h |= 0; }
            const hue = Math.abs(h) % 360;
            return `hsl(${hue} 70% 50%)`;
        }
        sw.style.backgroundColor = colorFromId(p.id);
        
        // Create name label with position info
        const label = document.createElement('span');
        label.className = 'player-label';
        
        // Show position if available
        if (p.pos) {
            const posStr = `(${p.pos.r}, ${p.pos.c})`;
            label.textContent = `${p.name || 'Unknown Player'} ${posStr}`;
        } else {
            label.textContent = p.name || 'Unknown Player';
        }

        // Mark whose turn it is
        const isTurn = window.currentTurnId && p.id === window.currentTurnId;
        if (isTurn) {
            const turnBadge = document.createElement('span');
            turnBadge.className = 'turn-badge';
            turnBadge.textContent = (p.id === window.playerId) ? 'Your turn' : 'Turn';
            label.appendChild(turnBadge);
        }

        // Add "You" indicator if this is the current player
        if (p.id === window.playerId) {
            const youBadge = document.createElement('span');
            youBadge.className = 'you-badge';
            youBadge.textContent = ' (You)';
            youBadge.style.color = '#f0d90a';
            youBadge.style.marginLeft = '4px';
            label.appendChild(youBadge);
        }

        // Assemble the row
        row.appendChild(sw);
        row.appendChild(label);
        playersDiv.appendChild(row);
        
        log(`Added player to list: ${p.name}`);
    }
    
    log(`✅ Updated player list with ${players.length} players`);
}

function renderCurrentTurn(players, currentTurnId) {
    const el = document.getElementById("currentTurn");
    if (!el) return;
    const cur = (players || []).find(p => p.id === currentTurnId);
    if (cur) {
        el.textContent = `${cur.name}'s turn`;
    } else if (currentTurnId) {
        el.textContent = `Player's turn`;
    } else {
        el.textContent = `Waiting to start…`;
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

//TODO: implement UI updates for movement
//function updateMovementUI() {
//}