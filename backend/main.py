from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from AppManager import AppManager
from fastapi.staticfiles import StaticFiles
from pathlib import Path
from typing import List
from Player import Player
from logging import Logger, getLogger, INFO, basicConfig
import uuid, argparse, uvicorn
from Suspects import Suspects
from Weapon import Weapon
from LiveClueGame import LiveClueGame


basicConfig(
    level=INFO,  # root level
)
LOG: Logger = getLogger(__name__)
LOG.setLevel(INFO)

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"
state: AppManager = AppManager()
app = FastAPI()
app.add_middleware(
    CORSMiddleware, 
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)
# Serve static frontend assets from absolute path to avoid cwd issues
app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")


@app.get("/")
def read_root():
    return FileResponse(FRONTEND_DIR / "index.html")

""" @app.get("/favicon.ico")
def favicon():
    return FileResponse(FRONTEND_DIR / "favicon.ico") """

@app.post("/game")
def create_party():
    game_id = str(uuid.uuid4())
    state.create_game(game_id)
    return {"game_id": game_id}

@app.post("/game/{game_id}/start/")
def start_game(game_id: str):
    game = state.get_game(game_id)
    if not game:
        return {"error": "Game not found"}

    # Initialize the game: generate solution and deal cards if not already done
    try:
        if not game.is_initialized():
            game.initialize()
            LOG.info(f"Game {game_id} initialized successfully")
        else:
            LOG.info(f"Game {game_id} already initialized")
        return {"status": "started", "game_id": game_id}
    except Exception as e:
        LOG.error(f"Failed to start game {game_id}: {e}")
        return {"error": f"Failed to start game: {str(e)}"}

@app.post("/game/{game_id}/join")
async def join_game(game_id: str, player_name: str):
    game = state.get_game(game_id)
    if not game: 
        return {"error": "Game not found"}
    
    LOG.info(f"Adding player {player_name} to game {game_id}")
    player_id = state.add_player(game_id, player_name)
    if not player_id:
        LOG.error("Attempted to add player when game was full.")
        return {"error": "Game is full. Player not added."}
    LOG.info(f"Joining game with player_id: {player_id}")
    
    # Get updated player list with positions
    players_out = []
    for p in game.get_players():
        LOG.info(f"Player in game {game_id}: {p.id} - {p.name}")
        entry = {"id": p.id, "name": p.name}
        # Check if board exists and has player locations
        if hasattr(game, "board") and game.board and hasattr(game.board, "p_locs"):
            if p.id in game.board.p_locs:
                r, c = game.board.p_locs[p.id]
                entry["pos"] = {"r": int(r), "c": int(c)}
                LOG.info(f"Player {p.name} position: ({r}, {c})")
            else:
                LOG.warning(f"No position found for player {p.name}")
        players_out.append(entry)
    
    LOG.info(f"Prepared player update: {players_out}")
    
    # Broadcast new player joined to all connected clients
    if hasattr(game, "conn_manager"):
        try:
            update_message = {
                "event": "game_state_update",
                "game_state": {"players": players_out}
            }
            # If turns are tracked, include current turn for new joins to sync UI
            try:
                cur_turn_id = getattr(game, "get_current_turn_id", lambda: None)()
                if cur_turn_id:
                    update_message["game_state"]["current_turn_id"] = cur_turn_id
            except Exception:
                pass
            LOG.info(f"Broadcasting update: {update_message}")
            await game.conn_manager.broadcast(update_message)
            # Broadcast notification that player joined
            await game.conn_manager.broadcast({
                "event": "game_notification",
                "message": f"👋 {player_name} joined the game",
                "type": "player_join",
                "player_name": player_name
            })
            LOG.info("Broadcast completed")
        except Exception as e:
            LOG.error(f"Failed to broadcast join update: {e}")
            LOG.exception(e)  # This will log the full stack trace
    else:
        LOG.warning(f"Game {game_id} has no conn_manager, cannot broadcast update")
    
    return {"player_id": player_id}


@app.get("/game/{game_id}/players")
def list_players(game_id: str):
    """Return a minimal list of players for the given game_id.

    Response: [{"id": <uuid>, "name": <player name>}, ...]
    """
    game = state.get_game(game_id)
    if not game:
        return {"error": "Game not found"}
    players = game.get_players()
    out = []
    for p in players:
        entry = {"id": p.id, "name": p.name}
        # If the game has an initialized board, include position info
        board = getattr(game, "board", None)
        if board and hasattr(board, "p_locs") and p.id in board.p_locs:
            r, c = board.p_locs[p.id]
            entry["pos"] = {"r": int(r), "c": int(c)}
        out.append(entry)
    return out


@app.get("/game/{game_id}/valid_moves/{player_id}")
def get_valid_moves(game_id: str, player_id: str):
    """Return valid moves for a player."""
    game = state.get_game(game_id)
    if not game:
        return {"error": "Game not found"}
    
    # Check if it's the player's turn
    current_turn_id = getattr(game, "get_current_turn_id", lambda: None)()
    if current_turn_id != player_id:
        return {"valid_moves": [], "reason": "Not your turn"}
    
    # Get valid moves
    try:
        valid_moves = game.get_valid_moves(player_id)
        return {
            "valid_moves": [{"r": int(r), "c": int(c)} for r, c in valid_moves],
            "current_position": {"r": int(game.board.p_locs[player_id][0]), "c": int(game.board.p_locs[player_id][1])} if player_id in game.board.p_locs else None
        }
    except Exception as e:
        LOG.error(f"Error getting valid moves for {player_id}: {e}")
        return {"error": str(e)}



async def broadcast_locations(players: List[Player], game: LiveClueGame, game_id: str) -> None:
    players_out: List = []
    for p in players:
        entry = {"id": p.id, "name": p.name}
        if hasattr(game, "board") and game.board is not None:
            if hasattr(game.board, "p_locs") and p.id in game.board.p_locs:
                r, c = game.board.p_locs[p.id]
                entry["pos"] = {"r": int(r), "c": int(c)}
            else:
                LOG.warning(f"No position found for {p.name} in p_locs")
        else:
            LOG.warning(f"No board initialized yet for game {game_id}")
        players_out.append(entry)
    
    # Send current state to the new player
    state_update = {
        "event": "game_state_update",
        "game_state": {"players": players_out}
    }
    # Include current turn if the game tracks it
    try:
        cur_turn_id = getattr(game, "get_current_turn_id", lambda: None)()
        if cur_turn_id:
            state_update["game_state"]["current_turn_id"] = cur_turn_id
    except Exception:
        pass
    # Broadcast to all connected players (including the new one)
    await game.conn_manager.broadcast(state_update)
    LOG.info("Broadcasted update to all players")

async def deal_hand(game: LiveClueGame, player_id: str, websocket: WebSocket) -> None:
    hand = game.get_hand(player_id)
    card_names = [c.value for c in hand]
    try:
        await websocket.send_json({
            "type": "PLAYER_HAND",
            "hand": card_names
        })
        LOG.info(f"Sent PLAYER_HAND to {player_id}: {card_names}")
    except Exception as e:
        LOG.error(f"Failed to send hand to player: {e}")

async def handle_start(game: LiveClueGame, game_id: str) -> None:
    game.solution = game._generate_rand_soln()
    game._deal_cards()
    
    await state.broadcast(game_id, {"type": "GAME_STARTED"})
    # Broadcast notification that game started
    await state.broadcast(game_id, {
        "event": "game_notification",
        "message": "🎮 Game started! First player's turn begins.",
        "type": "game_start"
    })
    # Initialize turn pointer and notify all clients
    try:
        setattr(game, "current_turn_index", 0)
        players = game.get_players()
        order = [{"id": p.id, "name": p.name} for p in players]
        current_id = order[0]["id"] if order else None
        current_name = order[0]["name"] if order else "Player"
        payload = {"event": "turn_update", "current_turn_id": current_id, "order": order}
        await state.broadcast(game_id, payload)
        # Notify whose turn it is
        await state.broadcast(game_id, {
            "event": "game_notification",
            "message": f"🎯 It's {current_name}'s turn",
            "type": "turn_start"
        })
    except Exception as e:
        LOG.error(f"Failed to broadcast initial turn: {e}")
 
@app.websocket("/ws/{game_id}/{player_id}")
async def websocket_endpoint(websocket: WebSocket, game_id: str, player_id: str):
    await websocket.accept()
    LOG.info(f"Player {player_id} connected to game {game_id}")
    game = state.get_game(game_id)
    if not game:
        await websocket.close(code=4000)
        return

    state.connect_player(game_id, player_id, websocket)
    await broadcast_locations(game.get_players(), game, game_id)
    await deal_hand(game, player_id, websocket)

    try:
        while True:
            msg = await websocket.receive_json()
            command = msg.get("command")
            payload = msg.get("payload", {})

            LOG.info(f"Received {command} from player {player_id}")

            if command == "START":
                LOG.info("Game start signal received")
                
                # Deal cards if not already dealt
                if not hasattr(game, "solution") or game.solution is None:
                    LOG.info("Generating solution and dealing cards")
                    game.solution = game._generate_rand_soln()
                    game._deal_cards()
                    LOG.info("Cards dealt and hands sent to players")
                
                await state.broadcast(game_id, {"type": "GAME_STARTED"})
                # Broadcast notification that game started
                await state.broadcast(game_id, {
                    "event": "game_notification",
                    "message": "🎮 Game started! First player's turn begins.",
                    "type": "game_start"
                })
                # Initialize turn pointer and notify all clients
                try:
                    setattr(game, "current_turn_index", 0)
                    players = game.get_players()
                    order = [{"id": p.id, "name": p.name} for p in players]
                    current_id = order[0]["id"] if order else None
                    current_name = order[0]["name"] if order else "Player"
                    payload = {"event": "turn_update", "current_turn_id": current_id, "order": order}
                    await state.broadcast(game_id, payload)
                    # Notify whose turn it is
                    await state.broadcast(game_id, {
                        "event": "game_notification",
                        "message": f"🎯 It's {current_name}'s turn",
                        "type": "turn_start"
                    })
                except Exception as e:
                    LOG.error(f"Failed to broadcast initial turn: {e}")

            elif command == "CHAT":
                text = payload.get("text", "")
                await state.broadcast(game_id, {
                    "type": "CHAT",
                    "player": player_id,
                    "text": text
                })
            
            elif command == "SUGGEST":
                # Handle suggestion
                try:
                    # If game is over, block suggestions
                    if getattr(game, "is_over", False):
                        await websocket.send_json({
                            "event": "suggest_error",
                            "error": "Game is over"
                        })
                        continue
                    # Verify it's this player's turn
                    current_turn_id = game.get_current_turn_id()
                    if current_turn_id != player_id:
                        LOG.warning(f"Player {player_id} tried to suggest but it's {current_turn_id}'s turn")
                        await websocket.send_json({
                            "event": "suggest_error",
                            "error": "Not your turn"
                        })
                        continue
                    
                    # Get suspect and weapon from payload
                    suspect_value = payload.get("suspect")
                    weapon_value = payload.get("weapon")
                    
                    if not suspect_value or not weapon_value:
                        await websocket.send_json({
                            "event": "suggest_error",
                            "error": "Missing suspect or weapon"
                        })
                        continue
                    
                    # Convert strings to enum values
                    try:
                        suspect = Suspects(suspect_value)
                        weapon = Weapon(weapon_value)
                    except ValueError as e:
                        await websocket.send_json({
                            "event": "suggest_error",
                            "error": f"Invalid suspect or weapon: {e}"
                        })
                        continue
                    
                    # Get player name
                    player_name = "Player"
                    for p in game.get_players():
                        if p.id == player_id:
                            player_name = p.name
                            break
                    
                    # Make the suggestion
                    result = game.make_suggestion(player_id, suspect, weapon)
                    
                    if "error" in result:
                        await websocket.send_json({
                            "event": "suggest_error",
                            "error": result["error"]
                        })
                        continue
                    
                    # Broadcast suggestion to all players
                    await state.broadcast(game_id, {
                        "event": "game_notification",
                        "message": f"🔍 {player_name} suggests: {result['suggestion']['suspect']} in the {result['suggestion']['room']} with the {result['suggestion']['weapon']}",
                        "type": "suggestion",
                        "player_name": player_name,
                        "suggestion": result["suggestion"]
                    })
                    
                    # If suspect was moved, broadcast that
                    if result.get("suspect_moved"):
                        await state.broadcast(game_id, {
                            "event": "game_notification",
                            "message": f"👤 {result['suspect_player_name']} was moved to the {result['suggestion']['room']}",
                            "type": "suspect_moved"
                        })
                        
                        # Update all players' board state
                        players_out = []
                        for p in game.get_players():
                            entry = {"id": p.id, "name": p.name}
                            if p.id in game.board.p_locs:
                                r, c = game.board.p_locs[p.id]
                                entry["pos"] = {"r": int(r), "c": int(c)}
                            players_out.append(entry)
                        
                        await state.broadcast(game_id, {
                            "event": "game_state_update",
                            "game_state": {"players": players_out}
                        })
                    
                    # Handle disprove result
                    disprove = result.get("disprove", {})
                    if disprove.get("disproved"):
                        # Send private message to suggesting player with card details
                        await websocket.send_json({
                            "event": "disprove_private",
                            "disprover_name": disprove["disprover_name"],
                            "card_type": disprove["card_type"],
                            "card_value": disprove["card_value"]
                        })
                        
                        # Broadcast to all players (without card details)
                        await state.broadcast(game_id, {
                            "event": "game_notification",
                            "message": f"❌ {disprove['disprover_name']} disproved the suggestion",
                            "type": "disprove",
                            "disprover_name": disprove["disprover_name"]
                        })
                    else:
                        # No one could disprove
                        await state.broadcast(game_id, {
                            "event": "game_notification",
                            "message": f"✅ No one could disprove the suggestion!",
                            "type": "no_disprove"
                        })
                    
                    LOG.info(f"Suggestion processed for {player_name}")
                    
                except Exception as e:
                    LOG.error(f"SUGGEST handling failed: {e}")
                    import traceback
                    traceback.print_exc()
                    await websocket.send_json({
                        "event": "suggest_error",
                        "error": str(e)
                    })
            
            elif command == "DISPROVE":
                # TODO: Implement disprove logic
                # When a player disproves, broadcast (hidden card details to suggesting player only):
                # await state.broadcast(game_id, {
                #     "event": "game_notification",
                #     "message": f"❌ {disprover_name} disproved the suggestion",
                #     "type": "disprove",
                #     "disprover_name": disprover_name
                # })
                # If no one can disprove:
                # await state.broadcast(game_id, {
                #     "event": "game_notification",
                #     "message": f"✅ No one could disprove the suggestion!",
                #     "type": "no_disprove"
                # })
                LOG.warning("DISPROVE command not yet implemented")
            
            elif command == "ACCUSE":
                try:
                    # If game is over, block accusations
                    if getattr(game, "is_over", False):
                        await websocket.send_json({"event": "accuse_error", "error": "Game is over"})
                        continue
                    # Verify turn
                    current_turn_id = game.get_current_turn_id()
                    if current_turn_id != player_id:
                        await websocket.send_json({"event": "accuse_error", "error": "Not your turn"})
                        continue

                    # Parse accusation
                    suspect = payload.get("suspect")
                    weapon = payload.get("weapon")
                    room = payload.get("room")
                    if not suspect or not weapon or not room:
                        await websocket.send_json({"event": "accuse_error", "error": "Missing suspect, weapon, or room"})
                        continue

                    # Resolve player name
                    player_name = next((p.name for p in game.get_players() if p.id == player_id), "Player")

                    # Announce accusation
                    accusation_msg = f"⚖️ {player_name} accuses: {suspect} with the {weapon} in the {room}"
                    await state.broadcast(game_id, {
                        "event": "game_notification",
                        "message": accusation_msg,
                        "type": "accusation",
                        "player_name": player_name
                    })

                    # Compare with solution
                    sol = getattr(game, 'solution', None)
                    if sol and sol.suspects.value == suspect and sol.weapon.value == weapon and sol.room.value == room:
                        # Correct accusation -> game over
                        # Set game over flag on game instance
                        try:
                            setattr(game, "is_over", True)
                        except Exception:
                            pass
                        payload = {
                            "event": "game_notification",
                            "message": f"🏆 {player_name} made a correct accusation and wins!",
                            "type": "win",
                            "winner": player_name,
                            "solution": {"room": sol.room.value, "weapon": sol.weapon.value, "suspect": sol.suspects.value}
                        }
                        await state.broadcast(game_id, payload)
                        # Dedicated GAME_OVER event for frontend modal handling
                        await state.broadcast(game_id, {
                            "event": "GAME_OVER",
                            "winner": player_name,
                            "solution": {"room": sol.room.value, "weapon": sol.weapon.value, "suspect": sol.suspects.value}
                        })
                    else:
                        # Wrong accusation -> disqualify player and advance turn
                        # Mark disqualified on Player object if present
                        for p in game.get_players():
                            if p.id == player_id and hasattr(p, 'is_disqualified'):
                                p.is_disqualified = True
                                break
                        await state.broadcast(game_id, {
                            "event": "game_notification",
                            "message": f"❌ {player_name}'s accusation was wrong. They are disqualified.",
                            "type": "disqualified",
                            "player_name": player_name
                        })
                        # Advance turn to next non-disqualified player
                        try:
                            # Increment turn index on game
                            if hasattr(game, 'current_turn_index'):
                                game.current_turn_index = (game.current_turn_index + 1) % len(game.get_players())
                            # Skip disqualified players
                            for _ in range(len(game.get_players())):
                                cur_id = game.get_current_turn_id()
                                cur_player = next((p for p in game.get_players() if p.id == cur_id), None)
                                if cur_player and getattr(cur_player, 'is_disqualified', False):
                                    game.current_turn_index = (game.current_turn_index + 1) % len(game.get_players())
                                else:
                                    break
                            # Broadcast new turn
                            order = [{"id": p.id, "name": p.name} for p in game.get_players()]
                            current_id = game.get_current_turn_id()
                            await state.broadcast(game_id, {"event": "turn_update", "current_turn_id": current_id, "order": order})
                        except Exception as e:
                            LOG.error(f"Failed to advance turn after wrong accusation: {e}")
                except Exception as e:
                    LOG.error(f"ACCUSE handling failed: {e}")
                    await websocket.send_json({"event": "accuse_error", "error": str(e)})
            
            elif command == "MOVE":
                # Handle player movement
                try:
                    # If game is over, block any further actions
                    if getattr(game, "is_over", False):
                        await websocket.send_json({"event": "move_error", "error": "Game is over"})
                        continue
                    # Verify it's this player's turn
                    current_turn_id = game.get_current_turn_id()
                    if current_turn_id != player_id:
                        LOG.warning(f"Player {player_id} tried to move but it's {current_turn_id}'s turn")
                        await websocket.send_json({
                            "event": "move_error",
                            "error": "Not your turn"
                        })
                        continue
                    
                    # Get target position from payload
                    target_r = payload.get("r")
                    target_c = payload.get("c")
                    if target_r is None or target_c is None:
                        LOG.warning(f"Invalid MOVE payload from {player_id}: {payload}")
                        await websocket.send_json({
                            "event": "move_error",
                            "error": "Missing target coordinates"
                        })
                        continue
                    
                    target_pos = (int(target_r), int(target_c))
                    
                    # Get valid moves for this player
                    valid_moves = game.get_valid_moves(player_id)
                    if target_pos not in valid_moves:
                        LOG.warning(f"Invalid move from {player_id}: {target_pos} not in {valid_moves}")
                        await websocket.send_json({
                            "event": "move_error",
                            "error": f"Invalid move. Valid moves: {valid_moves}"
                        })
                        continue
                    
                    # Execute the move
                    if game.move_player(player_id, target_pos):
                        LOG.info(f"Player {player_id} moved to {target_pos}")
                        
                        # Get player name for notification
                        player_name = "Player"
                        for p in game.get_players():
                            if p.id == player_id:
                                player_name = p.name
                                break
                        
                        # Get updated player positions
                        players_out = []
                        for p in game.get_players():
                            entry = {"id": p.id, "name": p.name}
                            if p.id in game.board.p_locs:
                                r, c = game.board.p_locs[p.id]
                                entry["pos"] = {"r": int(r), "c": int(c)}
                            players_out.append(entry)
                        
                        # Broadcast move notification to all players
                        await state.broadcast(game_id, {
                            "event": "game_notification",
                            "message": f"🚶 {player_name} moved to position ({target_pos[0]}, {target_pos[1]})",
                            "type": "move",
                            "player_id": player_id,
                            "player_name": player_name,
                            "position": {"r": int(target_pos[0]), "c": int(target_pos[1])}
                        })
                        
                        # Broadcast updated positions to all players
                        await state.broadcast(game_id, {
                            "event": "game_state_update",
                            "game_state": {"players": players_out}
                        })
                        
                        # Auto-advance turn after successful move
                        players = game.get_players()
                        if players:
                            cur_idx = getattr(game, "current_turn_index", 0)
                            cur_idx = (cur_idx + 1) % len(players)
                            setattr(game, "current_turn_index", cur_idx)
                            order = [{"id": p.id, "name": p.name} for p in players]
                            current_id = players[cur_idx].id
                            next_player_name = players[cur_idx].name
                            turn_payload = {"event": "turn_update", "current_turn_id": current_id, "order": order}
                            await state.broadcast(game_id, turn_payload)
                            # Notify turn change
                            await state.broadcast(game_id, {
                                "event": "game_notification",
                                "message": f"🎯 It's {next_player_name}'s turn",
                                "type": "turn_change"
                            })
                            LOG.info(f"Turn advanced to {current_id}")
                    else:
                        await websocket.send_json({
                            "event": "move_error",
                            "error": "Move failed"
                        })
                except Exception as e:
                    LOG.error(f"MOVE handling failed: {e}")
                    await websocket.send_json({
                        "event": "move_error",
                        "error": str(e)
                    })
            
            elif command == "END_TURN":
                # advance to next player's turn following join order
                try:
                    # If game is over, ignore
                    if getattr(game, "is_over", False):
                        continue
                    players = game.get_players()
                    if players:
                        cur_idx = getattr(game, "current_turn_index", 0)
                        cur_idx = (cur_idx + 1) % len(players)
                        setattr(game, "current_turn_index", cur_idx)
                        order = [{"id": p.id, "name": p.name} for p in players]
                        current_id = players[cur_idx].id
                        payload = {"event": "turn_update", "current_turn_id": current_id, "order": order}
                        await state.broadcast(game_id, payload)
                except Exception as e:
                    LOG.error(f"END_TURN handling failed: {e}")

    except WebSocketDisconnect:
        LOG.info(f"Player {player_id} disconnected")
        state.disconnect_player(game_id, player_id)
        # Broadcast updated players list and a leave notification
        try:
            # Remove player object from game players list and board tracking
            try:
                if hasattr(game, 'players'):
                    game.players = [p for p in game.players if p.id != player_id]
                if hasattr(game, 'board') and game.board and hasattr(game.board, 'p_locs'):
                    if player_id in game.board.p_locs:
                        del game.board.p_locs[player_id]
                # Also remove from any room/passages occupancy if present
                if hasattr(game, 'board') and game.board and hasattr(game.board, 'board'):
                    try:
                        grid = game.board.board
                        for r in range(getattr(game.board, 'board_height', 0)):
                            for c in range(getattr(game.board, 'board_width', 0)):
                                space = grid[r, c]
                                # Passageway has single player attr
                                if hasattr(space, 'player') and getattr(space, 'player') is not None and getattr(space.player, 'id', None) == player_id:
                                    space.player = None
                                # RoomSpace holds list of players
                                if hasattr(space, 'players') and isinstance(space.players, list):
                                    space.players = [p for p in space.players if getattr(p, 'id', None) != player_id]
                    except Exception:
                        pass
                # Adjust current turn index if necessary
                try:
                    if hasattr(game, 'current_turn_index') and game.players:
                        game.current_turn_index %= len(game.players)
                        # If turn belonged to disconnected player, advance to next
                        cur_id = getattr(game, 'get_current_turn_id', lambda: None)()
                        if cur_id is None or all(p.id != cur_id for p in game.players):
                            game.current_turn_index = 0
                except Exception:
                    pass
            except Exception as e:
                LOG.error(f"Failed internal cleanup after disconnect: {e}")
            players_out = []
            for p in game.get_players():
                entry = {"id": p.id, "name": p.name}
                if hasattr(game, "board") and game.board and hasattr(game.board, "p_locs") and p.id in game.board.p_locs:
                    r, c = game.board.p_locs[p.id]
                    entry["pos"] = {"r": int(r), "c": int(c)}
                players_out.append(entry)
            await state.broadcast(game_id, {
                "event": "game_state_update",
                "game_state": {"players": players_out}
            })
            await state.broadcast(game_id, {
                "event": "game_notification",
                "message": f"👋 A player left the game.",
                "type": "player_left"
            })
        except Exception as e:
            LOG.error(f"Failed to broadcast on disconnect: {e}")
    except Exception as e:
        LOG.error(f"Error in WebSocket for {player_id}: {e}")
        state.disconnect_player(game_id, player_id)


@app.get("/internal/broadcasts/{game_id}")
def get_broadcasts(game_id: str):
    """Debug endpoint: return last broadcasts for a game's ConnManager."""
    game = state.get_game(game_id)
    if not game or not hasattr(game, "conn_manager"):
        return {"broadcasts": []}
    return {"broadcasts": game.conn_manager.last_broadcasts}

    
def run (host: str = "127.0.0.1", port: int = 8000, reload: bool = True) -> None:
    uvicorn.run(app, host=host, port=port, reload=reload)
    
if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run Clue-Less Backend")
    parser.add_argument("--host", "-H", default="127.0.0.1", help="Host to Serve on")
    parser.add_argument("--port", "-p", type=int, default=8000, help="Port to Serve on")
    parser.add_argument("--no-reload", action="store_true", help="Disable auto-reload")
    args = parser.parse_args()
    run(host=args.host, port=args.port, reload= not args.no_reload)
    
