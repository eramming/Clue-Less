// Handle game moves and turn logic
export function isValidMove(fromPos, toPos) {
    // Check if moving to adjacent cell (not diagonally)
    const rowDiff = Math.abs(fromPos.r - toPos.r);
    const colDiff = Math.abs(fromPos.c - toPos.c);
    
    // Valid move is exactly one step horizontally or vertically
    return (rowDiff === 1 && colDiff === 0) || (rowDiff === 0 && colDiff === 1);
}

export function getValidMoves(playerPos, boardSize) {
    const moves = [];
    const {r, c} = playerPos;
    
    // Check all four directions
    const directions = [
        {r: -1, c: 0}, // up
        {r: 1, c: 0},  // down
        {r: 0, c: -1}, // left
        {r: 0, c: 1}   // right
    ];
    
    for (const dir of directions) {
        const newR = r + dir.r;
        const newC = c + dir.c;
        
        // Check bounds
        if (newR >= 0 && newR < boardSize.rows && 
            newC >= 0 && newC < boardSize.cols) {
            moves.push({r: newR, c: newC});
        }
    }
    
    return moves;
}

export function getDirectionName(fromPos, toPos) {
    if (fromPos.r > toPos.r) return "up";
    if (fromPos.r < toPos.r) return "down";
    if (fromPos.c > toPos.c) return "left";
    if (fromPos.c < toPos.c) return "right";
    return "";
}