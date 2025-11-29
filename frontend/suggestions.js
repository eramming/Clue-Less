// Handle suggestion UI and logic
// Use namespace import to avoid hard failures if a named export is missing in some builds
import * as Enums from "./enums.js";
import { highlightValidMoves } from "./renderBoard.js";
import { log, titleCase } from "./utilities.js";

// Room position mapping (matches backend Board.py ROOM_LOCS)
const ROOM_POSITIONS = {
    "0,0": "study",
    "0,2": "hall",
    "0,4": "lounge",
    "2,0": "library",
    "2,2": "billiard room",
    "2,4": "dining room",
    "4,0": "conservatory",
    "4,2": "ballroom",
    "4,4": "kitchen"
};

export function initializeSuggestionModal() {
    // Always re-initialize to avoid stale/invalid options
    window.__suggestionInitDone = false;
    const modal = document.getElementById("suggestionModal");
    const suspectSelect = document.getElementById("suspectSelect");
    const weaponSelect = document.getElementById("weaponSelect");
    const submitBtn = document.getElementById("submitSuggestion");
    const cancelBtn = document.getElementById("cancelSuggestion");
    // Persistent panel elements
    const panel = document.getElementById("suggestionPanel");
    const pSus = document.getElementById("panelSuspectSelect");
    const pWpn = document.getElementById("panelWeaponSelect");
    const pBtn = document.getElementById("panelSuggestBtn");
    const endTurnBtn = document.getElementById("panelSuggestEndTurnBtn");
    const pRoom = document.getElementById("suggestionPanelRoom");

    // Helper to clear and keep placeholder (first option with empty value)
    function resetSelect(sel) {
        if (!sel) return;
        // Always keep a single placeholder
        sel.innerHTML = '';
        const placeholder = document.createElement('option');
        placeholder.value = '';
        const isSuspect = sel.id && sel.id.toLowerCase().includes('suspect');
        placeholder.textContent = isSuspect ? '-- Select Suspect --' : '-- Select Weapon --';
        sel.appendChild(placeholder);
    }

    // Helper to add a fresh option element
    function addOption(sel, value, label) {
        if (!sel) return;
        const opt = document.createElement('option');
        opt.value = value;
        opt.textContent = label;
        sel.appendChild(opt);
    }

    // Build suspects from enums with a safe fallback
    const suspectsEnum = Enums.Suspect && typeof Enums.Suspect === 'object' ? Enums.Suspect : {};
    const suspects = Object.values(suspectsEnum);
    if (!suspects.length) {
        suspects.push(
            "Miss Scarlett",
            "Colonel Mustard",
            "Mrs. White",
            "Professor Plum",
            "Mrs. Peacock",
            "Mr. Green"
        );
        log("⚠️ Suspects enum missing; using fallback list");
    }

    // Build weapons from enums with a safe fallback
    const weaponsEnum = Enums.Weapon && typeof Enums.Weapon === 'object' ? Enums.Weapon : {};
    const weapons = Object.values(weaponsEnum);
    if (!weapons.length) {
        // Keep fallback aligned with current game configuration (no knife)
        weapons.push("candlestick", "pipe", "revolver", "rope", "wrench");
        log("⚠️ Weapon enum missing; using fallback list");
    }

    // Always reset selects before populating (prevents duplicates and stale values)
    resetSelect(suspectSelect);
    resetSelect(weaponSelect);
    resetSelect(pSus);
    resetSelect(pWpn);

    // Populate suspect dropdowns
    suspects.forEach((name) => {
        addOption(suspectSelect, name, name);
        addOption(pSus, name, name);
    });

    // Populate weapon dropdowns (title-case for label)
    weapons.forEach((value) => {
        const label = titleCase(value);
        addOption(weaponSelect, value, label);
        addOption(pWpn, value, label);
    });

    // Wire modal actions if present
    if (cancelBtn && modal && suspectSelect && weaponSelect) {
        cancelBtn.onclick = () => {
            modal.style.display = "none";
            suspectSelect.value = "";
            weaponSelect.value = "";
        };
    }

    if (submitBtn && modal && suspectSelect && weaponSelect) {
        submitBtn.onclick = () => {
            const suspect = suspectSelect.value;
            const weapon = weaponSelect.value;
            // Defensive: only allow valid enums (extra hard filter)
            if (!suspect || !weapon) {
                alert("Please select both a suspect and a weapon");
                return;
            }
            if (!suspects.includes(suspect)) {
                alert("Invalid suspect selected. Please reload the page.");
                console.warn("Blocked invalid suspect:", suspect, suspects);
                return;
            }
            if (!weapons.includes(weapon)) {
                alert("Invalid weapon selected. Please reload the page.");
                console.warn("Blocked invalid weapon:", weapon, weapons);
                return;
            }
            if (window.ws && window.ws.readyState === WebSocket.OPEN) {
                window.ws.send(JSON.stringify({ command: "SUGGEST", payload: { suspect, weapon } }));
                log(`🔍 Making suggestion: ${suspect} with ${weapon}`);
                
                modal.style.display = "none";
                suspectSelect.value = "";
                weaponSelect.value = "";
            } else {
                alert("Not connected to game");
            }
        };
    }

    // Persistent panel behavior
    if (pBtn && pSus && pWpn) {
        pBtn.onclick = () => {
            const suspect = pSus.value;
            const weapon = pWpn.value;
            if (!suspect || !weapon) {
                alert("Please select both a suspect and a weapon");
                return;
            }
            if (!suspects.includes(suspect)) {
                alert("Invalid suspect selected. Please reload the page.");
                console.warn("Blocked invalid suspect:", suspect, suspects);
                return;
            }
            if (!weapons.includes(weapon)) {
                alert("Invalid weapon selected. Please reload the page.");
                console.warn("Blocked invalid weapon:", weapon, weapons);
                return;
            }
            if (window.ws && window.ws.readyState === WebSocket.OPEN) {
                window.ws.send(JSON.stringify({ command: "SUGGEST", payload: { suspect, weapon } }));
                log(`🔍 Making suggestion: ${suspect} with ${weapon}`);
            } else {
                alert("Not connected to game");
            }
        };
    }
    // Persistent panel behavior
    if (endTurnBtn) {
        endTurnBtn.onclick = () => {
            if (window.ws && window.ws.readyState === WebSocket.OPEN) {
                window.ws.send(JSON.stringify({ command: "END_TURN" }));
                log(`🔍 Turn ended.`);
            } else {
                alert("Not connected to game");
            }
        };
    }

    // Mark as initialized (but always allow re-init)
    window.__suggestionInitDone = true;
}

export function checkAndShowSuggestionOption() {
    // Check if it's this player's turn and they're in a room
    const playerId = window.playerId;
    const currentTurnId = window.currentTurnId;
    const players = window.currentPlayers || [];
    
    if (!playerId || currentTurnId !== playerId) {
        // Not this player's turn
        hideSuggestionButton();
        setSuggestionPanel(false);
        return;
    }
    
    // Find this player's position
    const player = players.find(p => p.id === playerId);
    if (!player || !player.pos) {
        hideSuggestionButton();
        setSuggestionPanel(false);
        return;
    }
    
    const { r, c } = player.pos;
    const posKey = `${r},${c}`;
    
    // Check if player is in a room
    const isInRoom = (r % 2 === 0) && (c % 2 === 0);
    
    if (isInRoom && ROOM_POSITIONS[posKey]) {
        const roomName = ROOM_POSITIONS[posKey];
        showSuggestionButton(roomName);
        setSuggestionPanel(true, roomName);
    } else {
        hideSuggestionButton();
        setSuggestionPanel(false);
    }
}

function showSuggestionButton(roomName) {
    let btn = document.getElementById("makeSuggestionBtn");
    if (!btn) {
        // Create button if it doesn't exist
        btn = document.createElement("button");
        btn.id = "makeSuggestionBtn";
        btn.textContent = "Make Suggestion";
        btn.style.cssText = `
            position: fixed;
            bottom: 20px;
            right: 20px;
            padding: 12px 24px;
            background: #f0d90a;
            color: #1b1b1b;
            border: none;
            border-radius: 8px;
            font-size: 16px;
            font-weight: 600;
            cursor: pointer;
            box-shadow: 0 4px 12px rgba(240, 217, 10, 0.4);
            transition: 0.2s;
            z-index: 999;
        `;
        
        btn.onmouseover = () => {
            btn.style.transform = "translateY(-2px)";
            btn.style.boxShadow = "0 6px 16px rgba(240, 217, 10, 0.6)";
        };
        
        btn.onmouseout = () => {
            btn.style.transform = "translateY(0)";
            btn.style.boxShadow = "0 4px 12px rgba(240, 217, 10, 0.4)";
        };
        
        btn.onclick = () => {
            const modal = document.getElementById("suggestionModal");
            const roomText = document.getElementById("suggestionRoomText");
            if (modal && roomText) {
                roomText.textContent = `You are in the ${titleCase(roomName)}`;
                modal.style.display = "flex";
            }
        };
        
        document.body.appendChild(btn);
    }
    
    btn.style.display = "block";
}

function hideSuggestionButton() {
    const btn = document.getElementById("makeSuggestionBtn");
    if (btn) {
        btn.style.display = "none";
    }
}

function setSuggestionPanel(enabled, roomName) {
    const panel = document.getElementById("suggestionPanel");
    const pBtn = document.getElementById("panelSuggestBtn");
    const endTurnBtn = document.getElementById("panelSuggestEndTurnBtn");
    const pRoom = document.getElementById("suggestionPanelRoom");
    if (!panel) return;
    // Panel is always visible once game area shows; disabled when not allowed
    panel.style.display = "block";
    if (typeof roomName === 'string' && pRoom) {
        pRoom.textContent = `You are in the ${titleCase(roomName)}`;
        pRoom.style.color = "#f0d90a";
    }
    if (pBtn) {
        pBtn.disabled = !enabled;
        pBtn.style.opacity = enabled ? "1" : "0.5";
        pBtn.title = enabled ? "Make a suggestion" : "Available only on your turn while in a room";
    }
    if (endTurnBtn) {
        endTurnBtn.disabled = !enabled;
        endTurnBtn.style.opacity = enabled ? "1" : "0.5";
        endTurnBtn.title = enabled ? "Make a suggestion" : "Choose to end turn without suggesting";
    }
    if (!enabled && pRoom) {
        pRoom.textContent = "Enter a room to suggest";
        pRoom.style.color = "#aaa";
    }
}

export function handleDisprovePrivate(disproverName, cardType, cardValue) {
    // Show private message to the suggesting player
    log(`🔒 ${disproverName} showed you the ${cardType}: ${cardValue}`);
    
    // Could also show a modal or special notification
    const notification = document.createElement("div");
    notification.style.cssText = `
        position: fixed;
        top: 20px;
        left: 50%;
        transform: translateX(-50%);
        background: #2a2a2a;
        border: 2px solid #f0d90a;
        border-radius: 8px;
        padding: 16px 24px;
        color: #f0d90a;
        font-size: 16px;
        font-weight: 600;
        box-shadow: 0 4px 12px rgba(0, 0, 0, 0.5);
        z-index: 9999;
        animation: slideDown 0.3s ease-out;
    `;
    notification.textContent = `🔒 ${disproverName} showed you: ${titleCase(cardValue)}`;
    
    document.body.appendChild(notification);
    
    // Remove after 5 seconds
    setTimeout(() => {
        notification.style.animation = "slideUp 0.3s ease-in";
        setTimeout(() => notification.remove(), 300);
    }, 5000);
}
