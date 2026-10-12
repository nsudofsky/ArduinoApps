// Ping-pong scoreboard - UNO Q MCU side: draws on the 13x8 LED matrix.
// Python (main.py) calls these over Bridge:
//   pong(ball_col, ball_row, paddle_col)   ball dot + 3-LED paddle on the bottom row (-1 = hide)
//   number(n)                              streak as 1-2 digits (99 max)
//   xmark()                                big X after a miss
//   clear()
#include <Arduino_RouterBridge.h>
#include <Arduino_LED_Matrix.h>

const int COLS = 13, ROWS = 8;

// How the matrix is mounted relative to how you look at it. A backwards "3"
// (looks like an E) means MIRROR_X should flip; upside-down digits mean MIRROR_Y.
const bool MIRROR_X = true;
const bool MIRROR_Y = false;
Arduino_LED_Matrix matrix;
uint8_t frame[COLS * ROWS];

// 3x5 digits, one byte per row, low 3 bits = pixels (left = 0b100)
const uint8_t DIGITS[10][5] = {
  {7,5,5,5,7}, {2,6,2,2,7}, {7,1,7,4,7}, {7,1,7,1,7}, {5,5,7,1,1},
  {7,4,7,1,7}, {7,4,7,5,7}, {7,1,1,1,1}, {7,5,7,5,7}, {7,5,7,1,7},
};

void setPixel(int col, int row, uint8_t level = 255) {
  if (col < 0 || col >= COLS || row < 0 || row >= ROWS) return;
  if (MIRROR_X) col = COLS - 1 - col;
  if (MIRROR_Y) row = ROWS - 1 - row;
  frame[row * COLS + col] = level;
}

void drawDigit(int d, int col0, int row0) {
  for (int r = 0; r < 5; r++)
    for (int c = 0; c < 3; c++)
      if (DIGITS[d][r] & (4 >> c)) setPixel(col0 + c, row0 + r);
}

void clear() {
  memset(frame, 0, sizeof(frame));
  matrix.draw(frame);
}

void pong(int ballCol, int ballRow, int paddleCol) {
  memset(frame, 0, sizeof(frame));
  if (paddleCol >= 0)
    for (int c = paddleCol - 1; c <= paddleCol + 1; c++) setPixel(c, ROWS - 1, 120);   // dimmer paddle
  setPixel(ballCol, ballRow);                                                            // bright ball
  matrix.draw(frame);
}

void number(int n) {
  memset(frame, 0, sizeof(frame));
  n = constrain(n, 0, 99);
  if (n < 10) {
    drawDigit(n, 5, 1);
  } else {
    drawDigit(n / 10, 3, 1);
    drawDigit(n % 10, 7, 1);
  }
  matrix.draw(frame);
}

void xmark() {
  memset(frame, 0, sizeof(frame));
  for (int i = 0; i < ROWS; i++) {
    setPixel(2 + i, i);
    setPixel(9 - i, i);
  }
  matrix.draw(frame);
}

void setup() {
  matrix.begin();
  matrix.setGrayscaleBits(8);
  clear();

  Bridge.begin();
  Bridge.provide("pong", pong);
  Bridge.provide("number", number);
  Bridge.provide("xmark", xmark);
  Bridge.provide("clear", clear);
}

void loop() {
}
