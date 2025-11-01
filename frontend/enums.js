// This needs to reflect `backend/enums.py
export const GameCommand = Object.freeze({
  MOVE: "MOVE",
  SUGGEST: "SUGGEST",
  ACCUSE: "ACCUSE",
  END_TURN: "END_TURN",
  CHAT: "CHAT",
  START: "START",
  ROLL: "ROLL"
});

// This needs to reflect `backend/Room.py
export const Room = Object.freeze({
    BALLROOM: "ballroom",
    BILLIARD_ROOM: "billiard room",
    CONSERVATORY: "conservatory",
    DINING_ROOM: "dining room",
    HALL: "hall",
    KITCHEN: "kitchen",
    LIBRARY: "library",
    LOUNGE: "lounge",
    STUDY: "study"
});

// This needs to reflect `backend/Weapon.py
export const Weapon = Object.freeze({
  CANDLESTICK: "candlestick",
  DAGGER: "dagger",
  PIPE: "pipe",
  REVOLVER: "revolver",
  ROPE: "rope",
  WRENCH: "wrench"
});
