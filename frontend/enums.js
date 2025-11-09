// This needs to reflect `backend/enums.py
export const GameCommand = Object.freeze({
  MOVE: "MOVE",
  SUGGEST: "SUGGEST",
  ACCUSE: "ACCUSE",
  END_TURN: "END_TURN",
  CHAT: "CHAT",
  START: "START"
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

// This needs to reflect `backend/Suspects.py
export const Suspects = Object.freeze({
  MISS_SCARLETT: "Miss Scarlett",
  COLONEL_MUSTARD: "Colonel Mustard",
  MRS_WHITE: "Mrs. White",
  PROFESSOR_PLUM: "Professor Plum",
  MRS_PEACOCK: "Mrs. Peacock",
  MR_GREEN: "Mr. Green"
});
