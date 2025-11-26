import { log, titleCase } from "./utilities.js";
import { renderBoard, renderPlayersOnBoard, highlightValidMoves } from "./renderBoard.js";
import { GameCommand, Room, Weapon, Suspect } from "./enums.js";
// --- Accusation Panel Initialization & Turn Gating ---
function initAccusationPanel() {
    const susSel = document.getElementById('accuseSuspectSelect');
    const wpnSel = document.getElementById('accuseWeaponSelect');
    const roomSel = document.getElementById('accuseRoomSelect');
    const accuseBtn = document.getElementById('accuseBtn');
    if (!susSel || !wpnSel || !roomSel || !accuseBtn) return;
    // Clear existing (keep placeholder at index 0)
    const reset = (sel) => {
        while (sel.options.length > 1) sel.remove(1);
    };
    reset(susSel); reset(wpnSel); reset(roomSel);
    const suspectsVals = Object.values(Suspect || {});
    const weaponVals = Object.values(Weapon || {});
    const roomVals = Object.values(Room || {});
    suspectsVals.forEach(v => { const o=document.createElement('option'); o.value=v; o.textContent=v; susSel.appendChild(o); });
    weaponVals.forEach(v => { const o=document.createElement('option'); o.value=v; o.textContent=titleCase(v); wpnSel.appendChild(o); });
    roomVals.forEach(v => { const o=document.createElement('option'); o.value=v; o.textContent=titleCase(v); roomSel.appendChild(o); });
    log('[Accuse] Populating accusation selects. source sizes:', suspectsVals.length, weaponVals.length, roomVals.length, ' -> option counts:', susSel.options.length, wpnSel.options.length, roomSel.options.length);
    accuseBtn.onclick = () => {
        const suspect = susSel.value, weapon = wpnSel.value, room = roomSel.value;
        if (!suspect || !weapon || !room) { alert('Select suspect, weapon, and room'); return; }
        const modal = document.getElementById('accusationConfirmModal');
        const summary = document.getElementById('accuseSummary');
        const confirmBtn = document.getElementById('confirmAccuseBtn');
        const cancelBtn = document.getElementById('cancelAccuseConfirm');
        const closeBtn = document.getElementById('closeAccuseConfirm');
        if (!modal || !summary || !confirmBtn) return;
    summary.innerHTML = `<strong>Suspect:</strong> ${suspect}<br/><strong>Weapon:</strong> ${titleCase(weapon)}<br/><strong>Room:</strong> ${titleCase(room)}`;
        modal.style.display = 'flex';
        const hide = () => modal.style.display = 'none';
        cancelBtn && (cancelBtn.onclick = hide);
        closeBtn && (closeBtn.onclick = hide);
        confirmBtn.onclick = () => {
            hide();
            if (window.ws && window.ws.readyState === WebSocket.OPEN) {
                window.ws.send(JSON.stringify({ command: GameCommand.ACCUSE, payload: { suspect, weapon, room } }));
                log(`⚖️ Accusation sent: ${suspect}, ${weapon}, ${room}`);
            } else {
                alert('Not connected');
            }
        };
    };
}

function updateAccusationTurnState() {
    const panel = document.getElementById('accusationPanel');
    const btn = document.getElementById('accuseBtn');
    const hint = document.getElementById('accusationPanelHint');
    if (!panel || !btn || !hint) return;
    panel.style.display = 'block';
    const playerId = window.playerId; const cur = window.currentTurnId;
    const disabled = !playerId || playerId !== cur;
    btn.disabled = disabled; btn.style.opacity = disabled ? '0.5' : '1';
    hint.textContent = disabled ? 'Available on your turn.' : 'Make an accusation if you think you know the solution.';
    hint.style.color = disabled ? '#888' : '#f0d90a';
    log('[Accuse] Turn state updated. disabled=', disabled);
}
// Populate accusation selects as soon as DOM is ready too (defensive against timing issues)
if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', () => {
        initAccusationPanel();
        updateAccusationTurnState();
    });
} else {
    // DOM already ready
    initAccusationPanel();
    updateAccusationTurnState();
}
import { initializeSuggestionModal, checkAndShowSuggestionOption, handleDisprovePrivate } from "./suggestions.js";

// Helper: read a query param
function getQueryParam(name) {
    const params = new URLSearchParams(window.location.search);
    return params.get(name);
}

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
    // 🔹 Wait for user to pick a character
    const character = await openCharacterSelect(gameId);
    if (!character) {
        alert("You must select a character to join.");
        return;
    }
    joinGameHelper(gameId, playerName, character);
}

async function openCharacterSelect(game_id) {
    return new Promise(async (resolve) => {
        const modal = document.getElementById('characterSelectModal');
        const grid = document.getElementById('characterGrid');
        const cancelBtn = document.getElementById('characterSelectCancelBtn');

        if (!modal || !grid) {
            console.warn("Character selection modal/grid not found in DOM");
            // Fallback: just continue without selection
            resolve(null)
            return;
        }

        // Clear any previous content
        grid.innerHTML = "";
        let available_chars = [];
        try {
            const res = await fetch(`/game/${game_id}/available_characters`);
            const data = await res.json();
            available_chars = data.available_characters || [];
            console.log(`Available Characters: ${JSON.stringify(available_chars)}`);
        } catch (e) {
            console.error("Failed to fetch characters:", e);
            resolve(null);
            return;
        }
        
        available_chars.forEach((character, idx) => {
            const card = document.createElement('div');
            card.className = 'character-card';
            
            // Use your existing color helper if you want consistent colors
            const color = typeof getPlayerColor === 'function'
                ? getPlayerColor(idx)
                : '#444';

            card.style.background = '#333';
            
            const swatch = document.createElement('div');
            swatch.style.width = '40px';
            swatch.style.height = '40px';
            swatch.style.borderRadius = '50%';
            swatch.style.margin = '0 auto';
            swatch.style.backgroundColor = color;

            const nameEl = document.createElement('div');
            nameEl.className = 'character-name';
            nameEl.textContent = character;

            card.appendChild(swatch);
            card.appendChild(nameEl);

            card.addEventListener('click', () => {
                // store globally if you want later
                window.selectedCharacter = character;

                modal.style.display = 'none';
                resolve(character)
            });

            grid.appendChild(card);
        });

        if (cancelBtn) {
            cancelBtn.onclick = () => {
                modal.style.display = 'none';
                // Optionally abort or still continue without selection:
                resolve(null)
            };
        }

        modal.style.display = 'flex';
    });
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

    // Always surface status outside hidden gameArea
    const statusEl = document.getElementById("status");
    if (statusEl) statusEl.textContent = `Creating game as ${playerName}...`;
    log(`Creating game as ${playerName}...`);
    let res;
    try {
        res = await fetch(`/game`, { method: "POST" });
    } catch (e) {
        log(`❌ Network error creating game: ${e}`);
        if (statusEl) statusEl.textContent = `Create failed (network).`;
        return;
    }

    if (!res.ok) {
        const err = await res.json();
        log(`❌ Failed: ${err.detail}`);
        return;
    }

    const data = await res.json();
    if (statusEl) statusEl.textContent = `Game created. Joining...`;
    log(`✅ Created game: ${JSON.stringify(data)}`);

    // 🔹 Wait for user to pick a character
    const character = await openCharacterSelect(data.game_id);
    if (!character) {
        alert("You must select a character to join.");
        return;
    }
    joinGameHelper(data.game_id, playerName, character);
}

async function joinGameHelper(gameId, playerName, character) {
    const status = document.getElementById("status");
    const gameArea = document.getElementById("gameArea");
    if (!status || !gameArea) {
        alert("Expected ['status', 'gameArea'] HTMLElements");
        return;
    }

    log(`Joining game ${gameId} with name ${playerName} as character ${character}...`);

    let res;
    try {
        res = await fetch(`/game/${gameId}/join?player_name=${playerName}&character=${encodeURIComponent(character)}`,
                          { method: "POST" });
    } catch (e) {
        log(`❌ Network error joining game: ${e}`);
        status.textContent = "Join failed (network).";
        return;
    }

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
    // Use the UUID returned by the server as the player identifier for the websocket
    const playerId = data.player_id;
    // Allow overriding host via ?wsHost=host:port for remote players; default to current location.host
    const overrideHost = getQueryParam('wsHost');
    const targetHost = overrideHost || location.host;
    // Build websocket URL with fallback logic: try wss on https, then fallback to ws if it fails (common on localhost without TLS)
    const basePath = `/ws/${gameId}/${playerId}`;
    const preferSecure = (location.protocol === 'https:');
    let attemptedFallback = false;
    let currentScheme = preferSecure ? 'wss' : 'ws';
    let wsUrl = `${currentScheme}://${targetHost}${basePath}`;
    log(`🔌 Connecting websocket: ${wsUrl}`);
    let ws;
    try {
        ws = new WebSocket(wsUrl);
    } catch (e) {
        log(`❌ Failed to create WebSocket: ${e}`);
        status.textContent = "WebSocket failed to initialize.";
        return;
    }

    // expose connection and playerName globally so index.html's startBtn handler can access them
    window.ws = ws;
    window.playerName = playerName;
    window.playerId = playerId;
    window.gameId = gameId;

    // Make game area visible earlier so logs are seen
    gameArea.style.display = "flex";
    ws.onopen = () => {
        status.textContent = `Connected to game ${gameId}`;
        // Populate copy-friendly Game ID UI
        const idInput = document.getElementById("gameIdDisplay");
        const copyContainer = document.getElementById("gameIdCopyContainer");
        const copyBtn = document.getElementById("copyGameIdBtn");
        if (idInput) {
            idInput.value = gameId;
        }
        if (copyContainer) {
            copyContainer.style.display = 'flex';
        }
        const exitBtn = document.getElementById('exitBtn');
        if (exitBtn) exitBtn.style.display = 'inline-block';
        if (copyBtn && idInput) {
            copyBtn.onclick = async () => {
                try {
                    await navigator.clipboard.writeText(idInput.value);
                    const prev = copyBtn.textContent;
                    copyBtn.textContent = 'Copied!';
                    setTimeout(() => copyBtn.textContent = prev, 1200);
                } catch (e) {
                    log(`⚠️ Copy failed: ${e}`);
                }
            };
        }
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
                            highlightValidMoves();
                        } catch (e) { 
                            log(`Error rendering on board: ${e}`);
                        }
                    }
                })
                .catch((e) => log(`Failed to fetch players: ${e}`));
        }, 100); // small delay to ensure DOM is updated
        // Attach keyboard handlers for arrow keys
        document.addEventListener('keydown', window._movementKeyHandler);
        
    // Initialize suggestion & accusation UI after websocket opens
    initializeSuggestionModal();
    initAccusationPanel();
    updateAccusationTurnState();
    };
    ws.onmessage = (event) => {
        const msg = JSON.parse(event.data);
        log(`📨 Received message: ${JSON.stringify(msg)}`);

        if (msg.event === "game_notification") {
            // Display game notifications prominently
            displayGameNotification(msg.message, msg.type);
        } else if (msg.event === "disprove_private") {
            // Private disprove message for suggesting player
            handleDisprovePrivate(msg.disprover_name, msg.card_type, msg.card_value);
        } else if (msg.event === "game_state_update" && msg.game_state?.players) {
            const players = msg.game_state.players;
            log(`📍 Received game_state_update with ${players.length} players: ${JSON.stringify(players)}`);
            window.currentPlayers = players;
            if (msg.game_state && msg.game_state.current_turn_id !== undefined && msg.game_state.current_turn_id !== null) {
                window.currentTurnId = msg.game_state.current_turn_id;
                renderCurrentTurn(players, window.currentTurnId);
                highlightValidMoves(); // Update valid move highlights
            }
            renderPlayers(players); // Update player list
            renderPlayersOnBoard(players); // Update board
            checkAndShowSuggestionOption(); // Check if player can make suggestion
            log(`✅ Rendered ${players.length} players on board`);
        } else if ((msg.event === "turn_update") || (msg.type === "TURN_UPDATE")) {
            const turnId = msg.current_turn_id;
            if (turnId !== undefined && turnId !== null) {
                window.currentTurnId = turnId;
                renderCurrentTurn(window.currentPlayers || [], turnId);
                renderPlayers(window.currentPlayers || []);
                checkAndShowSuggestionOption(); // Check if player can make suggestion
                highlightValidMoves(); // Update valid move highlights
                updateAccusationTurnState();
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
            updateAccusationTurnState();
        } else if (msg.type === "PLAYER_HAND") {
            log(`🖐️ Received your hand: ${msg.hand.join(", ")}`);
            renderPlayerHand(msg.hand);
            // Debug: Log the solution to browser console
            if (msg.solution) {
                console.log("🔍 DEBUG - Solution:", msg.solution);
                console.log(`   Room: ${msg.solution.room}`);
                console.log(`   Weapon: ${msg.solution.weapon}`);
                console.log(`   Suspect: ${msg.solution.suspect}`);
            }
            updateAccusationTurnState();
        } else if (msg.event === 'GAME_OVER') {
            log(`🏁 Game Over! Winner: ${msg.winner}`);
            // Show modal
            const modal = document.getElementById('gameOverModal');
            const winnerEl = document.getElementById('gameOverWinner');
            const solEl = document.getElementById('gameOverSolution');
            const closeBtn = document.getElementById('gameOverCloseBtn');
            if (winnerEl) winnerEl.textContent = `Winner: ${msg.winner}`;
            if (solEl && msg.solution) solEl.textContent = `Solution: ${msg.solution.suspect} with the ${titleCase(msg.solution.weapon)} in the ${titleCase(msg.solution.room)}`;
            if (modal) modal.style.display = 'flex';
            if (closeBtn) closeBtn.onclick = () => { try { exitGame(); } catch (e) { modal.style.display = 'none'; } };
            // Disable interactive controls
            try {
                document.querySelectorAll('#accuseBtn, #panelSuggestBtn, #panelSuspectSelect, #panelWeaponSelect').forEach(el => {
                    if (el) el.disabled = true;
                });
            } catch (e) {}
        } else {
            log(`❓ Unknown message type: ${JSON.stringify(msg)}`);
        }
        };

    ws.onerror = (e) => {
        const msg = (e && e.message) ? e.message : String(e);
        log(`❌ WebSocket error on ${currentScheme.toUpperCase()}: ${msg}`);
        // Helpful hint when using loopback host
        const hostName = (targetHost || '').split(':')[0];
        if (hostName === '127.0.0.1' || hostName === 'localhost') {
            log("ℹ️ You're connecting to a loopback host. Remote players won't be able to connect. Share your LAN IP or add ?wsHost=<server-ip:port> to the URL.");
        }
        // Fallback: if we tried wss first and haven't fallen back yet, try ws once (useful when backend has no TLS like dev on localhost)
        if (!attemptedFallback && currentScheme === 'wss') {
            attemptedFallback = true;
            try {
                const prevOnOpen = ws.onopen;
                const prevOnMessage = ws.onmessage;
                const prevOnError = ws.onerror;
                const prevOnClose = ws.onclose;
                currentScheme = 'ws';
                const fallbackUrl = `${currentScheme}://${targetHost}${basePath}`;
                log(`↩️ Retrying websocket with insecure scheme: ${fallbackUrl}`);
                const newSocket = new WebSocket(fallbackUrl);
                // Rebind handlers to the new socket using saved references
                newSocket.onopen = prevOnOpen;
                newSocket.onmessage = prevOnMessage;
                newSocket.onerror = prevOnError;
                newSocket.onclose = prevOnClose;
                // Replace global reference
                ws = newSocket;
                window.ws = newSocket;
                // Ensure UI shows connection attempt
                gameArea.style.display = "flex";
                status.textContent = `Connecting to game ${gameId}...`;
                return; // exit early, new handlers will take over
            } catch (err) {
                log(`❌ WebSocket fallback failed: ${err}`);
            }
        }
        status.textContent = "WebSocket error.";
    };
    ws.onclose = () => {
        status.textContent = "Disconnected";
        log("🔌 WebSocket closed.");
        gameArea.style.display = "none";
        // Hide copy UI
        const copyContainer = document.getElementById("gameIdCopyContainer");
        const idInput = document.getElementById("gameIdDisplay");
        if (copyContainer) copyContainer.style.display = 'none';
        if (idInput) idInput.value = '';
        if (window._movementKeyHandler) {
            document.removeEventListener('keydown', window._movementKeyHandler);
            window._movementKeyHandler = null;
        }
    };

    // Helper to rebind handlers when falling back
    function bindWsHandlers() { /* no-op retained for backward compat */ }
}

// Generate unique, distinct colors for each player based on their index
function getPlayerColor(index) {
    // Predefined distinct colors for up to 6 players (classic Clue player count)
    const distinctColors = [
        '#e74c3c', // Red (Miss Scarlet)
        '#3498db', // Blue (Mrs. Peacock)
        '#2ecc71', // Green (Mr. Green)
        '#9b59b6', // Purple (Professor Plum)
        '#f39c12', // Orange (Colonel Mustard)
        '#ecf0f1', // White (Mrs. White)
    ];
    
    // If more than 6 players, generate evenly spaced hues
    if (index < distinctColors.length) {
        return distinctColors[index];
    } else {
        // Generate evenly spaced hues around the color wheel
        const hue = (index * 360 / 12) % 360; // Divide circle into 12 segments
        return `hsl(${hue}, 70%, 55%)`;
    }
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
    
    for (let i = 0; i < sortedPlayers.length; i++) {
        const p = sortedPlayers[i];
        const row = document.createElement('div');
        row.className = 'player-row';
        row.dataset.playerId = p.id;  // Store player ID for potential updates

        // Create color swatch with unique color based on player index
        const sw = document.createElement('span');
        sw.className = 'player-swatch';
        
        // Assign unique color based on player index (not ID hash)
        sw.style.backgroundColor = getPlayerColor(i);
        
        // Create name label with position info
        const label = document.createElement('span');
        label.className = 'player-label';
        
        // Show position if available
        if (p.pos) {
            const posStr = `(${p.pos.c}, ${p.pos.r})`;
            label.textContent = `${p.name || 'Unknown Player'} ${posStr}`;
        } else {
            label.textContent = p.name || 'Unknown Player';
        }

        // Mark whose turn it is
        const isTurn = window.currentTurnId !== null && window.currentTurnId !== undefined && p.id === window.currentTurnId;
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

function displayGameNotification(message, type = "info") {
    const logDiv = document.getElementById("log");
    if (!logDiv) return;
    
    const entry = document.createElement("div");
    entry.style.padding = "6px 10px";
    entry.style.marginBottom = "4px";
    entry.style.borderLeft = "3px solid";
    entry.style.borderRadius = "4px";
    entry.style.animation = "fadeIn 0.3s ease-in";
    
    // Style based on notification type
    switch(type) {
        case "move":
            entry.style.borderColor = "#7fc241";
            entry.style.backgroundColor = "#2a3a1a";
            break;
        case "turn_start":
        case "turn_change":
            entry.style.borderColor = "#f0d90a";
            entry.style.backgroundColor = "#3a3a1a";
            break;
        case "game_start":
            entry.style.borderColor = "#4a9eff";
            entry.style.backgroundColor = "#1a2a3a";
            break;
        case "player_join":
            entry.style.borderColor = "#9a6eff";
            entry.style.backgroundColor = "#2a1a3a";
            break;
        case "suggestion":
            entry.style.borderColor = "#ff9a4a";
            entry.style.backgroundColor = "#3a2a1a";
            break;
        case "disprove":
            entry.style.borderColor = "#ff4a4a";
            entry.style.backgroundColor = "#3a1a1a";
            break;
        default:
            entry.style.borderColor = "#888";
            entry.style.backgroundColor = "#222";
    }
    
    entry.textContent = message;
    logDiv.appendChild(entry);
    
    // Auto-scroll to bottom
    logDiv.scrollTop = logDiv.scrollHeight;
    
    // Keep log manageable (max 100 entries)
    while (logDiv.children.length > 100) {
        logDiv.removeChild(logDiv.firstChild);
    }
}


export function renderPlayerHand(hand) {
    const handPanel = document.getElementById("handPanel");
    const roomList = document.getElementById("handRoomList");
    const weaponList = document.getElementById("handWeaponList");
    const suspectList = document.getElementById("handSuspectList");
    if (!handPanel || !roomList || !weaponList || !suspectList) {
        console.warn("Hand panel or lists not found in DOM");
        return;
    }
    // Show the hand panel
    handPanel.style.display = "block";
    roomList.innerHTML = "";
    weaponList.innerHTML = "";
    suspectList.innerHTML = "";
    const roomVals = Object.values(Room);
    const weaponVals = Object.values(Weapon);
    const suspectVals = Object.values(Suspect);
    
    hand.forEach(card => {
        if (roomVals.includes(card)) {
            const li = document.createElement("li");
            li.textContent = titleCase(card);
            roomList.appendChild(li);
        } else if (weaponVals.includes(card)) {
            const li = document.createElement("li");
            li.textContent = titleCase(card);
            weaponList.appendChild(li);
        } else if (suspectVals.includes(card)) {
            const li = document.createElement("li");
            li.textContent = card;
            suspectList.appendChild(li);
        }
    });
    // If no cards, show a placeholder
    if (!roomList.children.length) {
        const li = document.createElement("li");
        li.textContent = "(none)";
        li.style.color = "#666";
        roomList.appendChild(li);
    }
    if (!weaponList.children.length) {
        const li = document.createElement("li");
        li.textContent = "(none)";
        li.style.color = "#666";
        weaponList.appendChild(li);
    }
    if (!suspectList.children.length) {
        const li = document.createElement("li");
        li.textContent = "(none)";
        li.style.color = "#666";
        suspectList.appendChild(li);
    }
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

export function exitGame() {
    try {
        const ws = window.ws;
        if (ws && ws.readyState === WebSocket.OPEN) {
            ws.close();
        }
    } catch (e) { log('Error closing websocket: ' + e); }
    // Reset UI to initial state
    const gom = document.getElementById('gameOverModal');
    if (gom) gom.style.display = 'none';
    const gameArea = document.getElementById('gameArea');
    if (gameArea) gameArea.style.display = 'none';
    const joinControls = document.getElementById('joinControls');
    const createControls = document.getElementById('createControls');
    if (joinControls) joinControls.style.display = 'flex';
    if (createControls) createControls.style.display = 'flex';
    const exitBtn = document.getElementById('exitBtn');
    if (exitBtn) exitBtn.style.display = 'none';
    // Clear game-specific globals
    window.ws = null;
    window.playerId = null;
    window.playerName = null;
    window.gameId = null;
    window.currentPlayers = [];
    window.currentTurnId = null;
    log('Exited game. UI reset to main screen.');
}

//TODO: implement UI updates for movement
//function updateMovementUI() {
//}