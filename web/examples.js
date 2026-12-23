// Ready-made puzzles and piece shapes. tests/test_web_grid.py solves every one.

export const PRESETS = {
  "Single square": "1", "Domino": "2",
  "I tromino": "3", "L tromino": "1.2",
  "I tetromino": "4", "O tetromino": "2.2", "T tetromino": "3.-1,1",
  "S tetromino": "-1,2.2", "L tetromino": "1.1.2",
  "F pentomino": "-1,2.2.-1,1", "I pentomino": "5", "L pentomino": "1.1.1.2",
  "N pentomino": "-1,1.2.1.1", "P pentomino": "2.2.1", "T pentomino": "3.-1,1.-1,1",
  "U pentomino": "1,-1,1.3", "V pentomino": "1.1.3", "W pentomino": "1.2.-1,2",
  "X pentomino": "-1,1.3.-1,1", "Y pentomino": "-1,1.2.-1,1.-1,1",
  "Z pentomino": "2.-1,1.-1,2",
};

const PENTOMINOES = Object.entries(PRESETS)
  .filter(([name]) => name.endsWith("pentomino")).map(([, text]) => text);

export const EXAMPLES = {
  numberlink: [
    ["5 × 5, one answer", "B,A,2,C.1,B,A,C,E.1,F,3.1,E,1,D,1.3,F,D"],
    ["7 × 7 with walls", "B,6.3,E,1,C,1.1,D,1,-1,1,E,D.1,B,1,-1,3.3,C,1,A,1.1,-1,A,4.7"],
    ["More than one answer", "A,2,B.4.A,2,B"],
    ["No answer", "A,3,B.5.A,3,B"],
    ["12 × 12", "12.C,1,B,C,G,1,F,4,G.6,E,1,L,3.12.1,F,3,B,1,O,1,A,L,1.1,I,3,O,6.6,J,4,H."
      + "D,2,D,2,N,5.N,2,J,6,H,1.I,6,A,4.M,6,K,4.9,M,K,E"],
  ],
  tiling: [
    ["Tetrominoes around holes",
      "-b '\\-1,4.6.6.6.1,-1,4.1,-1,4' -p '4' '1.1.2' '2.2' '2.2' '2.2' '-1,2.2' '-1,2.2' "
      + "'-1,2.2' --rotate"],
    ["Twelve pentominoes, 10 × 6",
      `-b '10.10.10.10.10.10' -p ${PENTOMINOES.map((p) => `'${p}'`).join(" ")} --rotate --reflect`],
    ["No answer", "-b '4.4' -p '3.-1,1' '3.-1,1' --rotate"],
  ],
};
