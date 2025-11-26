// Board rendering: render a 5x5 grid and provide helpers to place players by (r,c)
const BOARD_ROWS = 5;
const BOARD_COLS = 5;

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

export function renderBoard() {
    const boardDiv = document.getElementById("board");
    if (!boardDiv) {
        alert("Expected 'board' HTMLElement");
        return;
    }
    boardDiv.innerHTML = "";
    boardDiv.style.display = "grid";
    boardDiv.style.gridTemplateColumns = `repeat(${BOARD_COLS}, 100px)`;
    boardDiv.style.gridTemplateRows = `repeat(${BOARD_ROWS}, 100px)`;

    for (let r = 0; r < BOARD_ROWS; r++) {
        for (let c = 0; c < BOARD_COLS; c++) {
            const cell = document.createElement("div");
            cell.className = "cell";
            cell.dataset.r = r;
            cell.dataset.c = c;

            const isDeadspace = ((r % 2 === 1) && (c % 2 === 1));
            if (isDeadspace) {
                cell.classList.add("dead");
            }
            else {
                cell.addEventListener('click', () => handleCellClick(r, c));
                
                const isRoom = ((r % 2 === 0) && (c % 2 === 0))
                if (isRoom) {
                    const roomMap = {
                        '0,0': 'Study',
                        '0,2': 'Hall',
                        '0,4': 'Lounge',
                        '2,0': 'Library',
                        '2,2': 'Billiard',
                        '2,4': 'Dining',
                        '4,0': 'Conservatory',
                        '4,2': 'Ballroom',
                        '4,4': 'Kitchen'
                    };
                    const pos = `${r},${c}`;
                    if (pos in roomMap) {
                        const roomLabel = document.createElement('div');
                        roomLabel.className = 'room-label';
                        roomLabel.textContent = roomMap[pos];
                        cell.appendChild(roomLabel);
                    }
                }
            }
            boardDiv.appendChild(cell);
        }
    }
}

async function handleCellClick(r, c) {
    const playerId = window.playerId;
    const gameId = window.gameId;
    const ws = window.ws;
    
    if (!playerId || !gameId || !ws || ws.readyState !== WebSocket.OPEN) {
        console.log("Not connected to game");
        return;
    }
    
    // Check if it's this player's turn
    if (window.currentTurnId !== playerId) {
        console.log(`Not your turn. Turn: ${window.currentTurnId}`);
        return;
    }
    
    // Check if this cell is a valid move
    const validMoves = window.validMoves || [];
    const isValid = validMoves.some(move => move.r === r && move.c === c);
    
    if (!isValid) {
        console.log(`Cell (${r}, ${c}) is not a valid move`);
        return;
    }
    
    // Send move command
    console.log(`Attempting to move to (${r}, ${c})`);
    ws.send(JSON.stringify({
        command: "MOVE",
        payload: { r, c }
    }));
}

export async function highlightValidMoves() {
    const playerId = window.playerId;
    const gameId = window.gameId;
    
    if (!playerId || !gameId) {
        return;
    }
    
    // Clear previous highlights
    document.querySelectorAll('.cell.valid-move').forEach(cell => {
        cell.classList.remove('valid-move');
    });
    
    // Only highlight if it's this player's turn
    if (window.currentTurnId !== playerId) {
        window.validMoves = [];
        return;
    }
    
    try {
        const res = await fetch(`/game/${gameId}/valid_moves/${playerId}`);
        const data = await res.json();
        
        if (data.valid_moves && Array.isArray(data.valid_moves)) {
            window.validMoves = data.valid_moves;
            
            // Highlight each valid move cell
            for (const move of data.valid_moves) {
                const cell = document.querySelector(`.cell[data-r="${move.r}"][data-c="${move.c}"]`);
                if (cell) {
                    cell.classList.add('valid-move');
                }
            }
            
            console.log(`Highlighted ${data.valid_moves.length} valid moves`);
        } else {
            window.validMoves = [];
        }
    } catch (e) {
        console.error(`Failed to fetch valid moves: ${e}`);
        window.validMoves = [];
    }
}

export function renderPlayersOnBoard(players) {
  const board = document.getElementById("board");
  if (!board) {
    console.error("Board element not found!");
    return;
  }

  // Clear existing players
  board.querySelectorAll(".player").forEach(el => el.remove());

  console.log(`Rendering ${players.length} players on board:`, players);

  // Normalize positions if backend sent { pos: { r, c } } instead of top-level x/y
  for (const p of players) {
    if (
      p &&
      p.pos &&
      typeof p.pos.r === "number" &&
      typeof p.pos.c === "number"
    ) {
      p.x = p.pos.c;
      p.y = p.pos.r;
    }
  }
  
  if (board.children.length === 0) {
    console.warn("Board empty, re-rendering...");
    renderBoard();
  }


  for (let i = 0; i < players.length; i++) {
    const p = players[i];
    // Skip if coordinates are still missing after normalization
    if (typeof p.x !== "number" || typeof p.y !== "number") {
      console.warn(`Skipping player ${p.name} - missing coordinates`, p);
      continue;
    }
    // Calculate cell index: row * columns + col
    const index = p.y * BOARD_COLS + p.x;
    console.log(`Player ${p.name} at (x:${p.x}, y:${p.y}) -> cell index ${index}`);
    // Guard against out-of-range indices
    if (!Number.isFinite(index) || index < 0 || index >= board.children.length) {
      console.warn(`Index max allowed: ${board.children.length} - 1 ??`)
      console.warn(`Index out of range for ${p.name}: ${index}`);
      continue;
    }
    const cell = board.children[index];
    if (!cell) {
      console.warn(`Cell not found at index ${index} for player ${p.name}`);
      continue;
    }

    const el = document.createElement("div");
    el.className = "player visible";
    el.textContent = p.name[0].toUpperCase();
    
    // Use player index for consistent, unique color
    const color = getPlayerColor(i);
    el.style.backgroundColor = color;
    el.title = p.name;
    
    cell.appendChild(el);
  }
}

export function clearBoardPlayers() {
    const boardDiv = document.getElementById("board");
    if (!boardDiv) return;
    boardDiv.querySelectorAll('.cell .player').forEach(el => el.remove());
}