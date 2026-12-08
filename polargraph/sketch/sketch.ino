// Drawing robot - UNO Q MCU side: LED matrix, 3 servos (five-bar arm + pen lift), IMU.
//
// Python (main.py) calls these over Bridge:
//   show_text(text)     text on the 13x8 matrix: still if it fits, otherwise scrolling
//   show_picture(bits)  104 chars of '0'/'1', row by row: a tiny preview of the doodle
//   show_icon(i)        0 thinking (animated dots), 1 check, 2 X, 3 ?, 4 blank
//   arm(l10, r10)       left/right arm servos, in TENTHS of a degree (900 = 90.0)
//   pen(d10)            pen-lift servo, tenths of a degree (arm/pen jump at once, for calibrating)
//   go(l10, r10, ms)    queue: slide both arm servos to new angles over ms (smooth drawing)
//   lift_to(p10, ms)    queue: move the pen servo over ms     halt() empty the queue   pending() moves left
// Servos (S51 / SG90): left arm D9, right arm D10, pen lift D6, powered from the AAA pack.
// They go to 90 / 90 at power-up: the pose the horns were mounted in.
// and this sketch sends the IMU to Python 50 times a second:
//   Bridge.notify("imu", ax, ay, az, gx, gy, gz)   raw MPU-6050 counts
//
// MPU-6050 code is the same as the step counter's. Wiring (GY-521 board):
// VCC -> 3.3V, GND -> GND, SDA -> SDA, SCL -> SCL. It rides on the pen holder.
#include <Arduino_RouterBridge.h>
#include <Arduino_LED_Matrix.h>
#include <Wire.h>
#include <Servo.h>

const unsigned long SAMPLE_MS = 20;      // 50 Hz
const bool USE_IMU = false;              // MPU-6050 not mounted yet: do not poll I2C (it would stall the servos)

// ---------------------------------------------------------------- servos
// Smooth motion: Python queues short moves ("go" = slide both arm servos to new angles over ms,
// "lift" = move the pen servo over ms) and the loop below slides the servos between them,
// so the arm glides instead of stepping. arm()/pen() jump at once and empty the queue (calibration).
Servo armL, armR, lift;

float us(float d10) {                    // tenths of a degree -> pulse (544..2400 us, like Servo.write)
  d10 = constrain(d10, 0.0f, 1800.0f);
  return 544.0f + d10 * (2400.0f - 544.0f) / 1800.0f;
}

struct Move { int16_t l, r, p; uint16_t ms; };   // targets in tenths of a degree; -1 = keep
const int QN = 128;
Move q[QN];
volatile int qHead = 0, qTail = 0;       // run q[qHead], add at q[qTail]
float curL = 900, curR = 900, curP = 1100;     // boot pose: arms home, pen DOWN (110 deg; must match PEN_DOWN in main.py)
float fromL, fromR, fromP;
bool moving = false;
unsigned long moveStart = 0;

int lastL = -1, lastR = -1, lastP = -1;  // last pulses sent: only re-send a pulse that changed

// Arm servos are switched OFF (no pulse) after IDLE_OFF_MS without motion: cheap servos buzz while
// holding still, and the arms lie flat so they don't need holding. Any new move switches them back on.
const unsigned long IDLE_OFF_MS = 1000;
bool armsOn = false;
unsigned long lastBusy = 0;

void armsPower(bool on) {
  if (on == armsOn) return;
  if (on) { armL.attach(9); armR.attach(10); lastL = lastR = -1; }
  else { armL.detach(); armR.detach(); }
  armsOn = on;
}

void writeAll() {
  lastBusy = millis();
  armsPower(true);
  int l = (int)us(curL), r = (int)us(curR), p = (int)us(curP);
  if (l != lastL) { armL.writeMicroseconds(l); lastL = l; }
  if (r != lastR) { armR.writeMicroseconds(r); lastR = r; }
  if (p != lastP) { lift.writeMicroseconds(p); lastP = p; }
}

int queued() { return (qTail - qHead + QN) % QN + (moving ? 1 : 0); }

int push(int l, int r, int p, int ms) {
  int next = (qTail + 1) % QN;
  if (next == qHead) return -1;          // full: Python should have waited
  q[qTail] = {(int16_t)l, (int16_t)r, (int16_t)p, (uint16_t)constrain(ms, 1, 60000)};
  qTail = next;
  return queued();
}

int go(int l10, int r10, int ms) { return push(l10, r10, -1, ms); }
int lift_to(int p10, int ms) { return push(-1, -1, p10, ms); }
int halt() { qHead = qTail; moving = false; return 0; }
int pending() { return queued(); }

void arm(int l10, int r10) { halt(); curL = l10; curR = r10; writeAll(); }
void pen(int d10) { halt(); curP = d10; writeAll(); }

unsigned long lastWrite = 0;

void runMotion() {
  unsigned long now = millis();
  if (now - lastWrite < 20) return;      // servos read a new pulse every 20 ms: update at that rate
  lastWrite = now;
  if (!moving && qHead == qTail) {       // nothing to do: after a moment, let the arm servos rest
    if (armsOn && now - lastBusy > IDLE_OFF_MS) armsPower(false);
    return;
  }
  if (!moving) {
    if (qHead == qTail) return;
    fromL = curL; fromR = curR; fromP = curP;
    moveStart = now;
    moving = true;
  }
  Move &m = q[qHead];
  float t = min(1.0f, (now - moveStart) / (float)m.ms);
  if (m.l >= 0) curL = fromL + (m.l - fromL) * t;
  if (m.r >= 0) curR = fromR + (m.r - fromR) * t;
  if (m.p >= 0) curP = fromP + (m.p - fromP) * t;
  writeAll();
  if (t >= 1.0f) { qHead = (qHead + 1) % QN; moving = false; }
}

// ---------------------------------------------------------------- MPU-6050
uint8_t mpuAddr = 0x68;
bool mpuOK = false;

bool mpuWrite(uint8_t reg, uint8_t val) {
  Wire.beginTransmission(mpuAddr);
  Wire.write(reg);
  Wire.write(val);
  return Wire.endTransmission() == 0;
}

bool mpuBegin() {
  const uint8_t addrs[2] = {0x68, 0x69};
  for (int k = 0; k < 2; k++) {
    mpuAddr = addrs[k];
    if (mpuWrite(0x6B, 0x01)) {          // wake up, clock from gyro X
      delay(50);
      mpuWrite(0x1A, 0x03);              // 44 Hz low-pass filter
      mpuWrite(0x19, 0x13);              // 50 Hz samples
      mpuWrite(0x1B, 0x08);              // gyro +-500 deg/s (65.5 counts per deg/s): the pen holder turns slowly
      mpuWrite(0x1C, 0x00);              // accel +-2 g (16384 counts per g): we only need tilt
      return true;
    }
  }
  return false;
}

bool mpuRead(int16_t v[6]) {
  Wire.beginTransmission(mpuAddr);
  Wire.write(0x3B);
  if (Wire.endTransmission(false) != 0) return false;
  if (Wire.requestFrom(mpuAddr, (uint8_t)14) != 14) return false;
  uint8_t b[14];
  for (int i = 0; i < 14; i++) b[i] = Wire.read();
  for (int i = 0; i < 3; i++) v[i] = (int16_t)(b[2 * i] << 8 | b[2 * i + 1]);
  for (int i = 0; i < 3; i++) v[3 + i] = (int16_t)(b[8 + 2 * i] << 8 | b[9 + 2 * i]);
  return true;
}

// ---------------------------------------------------------------- LED matrix
const int COLS = 13, ROWS = 8;
const bool MIRROR_X = true;              // same as the other apps on this board
const bool MIRROR_Y = false;
Arduino_LED_Matrix matrix;
uint8_t frame[COLS * ROWS];

// Classic 5x7 font, ASCII 32-126. One byte per column, bit 0 = top row.
const uint8_t FONT[95][5] = {
  {0x00,0x00,0x00,0x00,0x00},{0x00,0x00,0x5F,0x00,0x00},{0x00,0x07,0x00,0x07,0x00},{0x14,0x7F,0x14,0x7F,0x14},
  {0x24,0x2A,0x7F,0x2A,0x12},{0x23,0x13,0x08,0x64,0x62},{0x36,0x49,0x56,0x20,0x50},{0x00,0x08,0x07,0x03,0x00},
  {0x00,0x1C,0x22,0x41,0x00},{0x00,0x41,0x22,0x1C,0x00},{0x2A,0x1C,0x7F,0x1C,0x2A},{0x08,0x08,0x3E,0x08,0x08},
  {0x00,0x80,0x70,0x30,0x00},{0x08,0x08,0x08,0x08,0x08},{0x00,0x00,0x60,0x60,0x00},{0x20,0x10,0x08,0x04,0x02},
  {0x3E,0x51,0x49,0x45,0x3E},{0x00,0x42,0x7F,0x40,0x00},{0x72,0x49,0x49,0x49,0x46},{0x21,0x41,0x49,0x4D,0x33},
  {0x18,0x14,0x12,0x7F,0x10},{0x27,0x45,0x45,0x45,0x39},{0x3C,0x4A,0x49,0x49,0x31},{0x41,0x21,0x11,0x09,0x07},
  {0x36,0x49,0x49,0x49,0x36},{0x46,0x49,0x49,0x29,0x1E},{0x00,0x00,0x14,0x00,0x00},{0x00,0x40,0x34,0x00,0x00},
  {0x00,0x08,0x14,0x22,0x41},{0x14,0x14,0x14,0x14,0x14},{0x00,0x41,0x22,0x14,0x08},{0x02,0x01,0x59,0x09,0x06},
  {0x3E,0x41,0x5D,0x59,0x4E},{0x7C,0x12,0x11,0x12,0x7C},{0x7F,0x49,0x49,0x49,0x36},{0x3E,0x41,0x41,0x41,0x22},
  {0x7F,0x41,0x41,0x41,0x3E},{0x7F,0x49,0x49,0x49,0x41},{0x7F,0x09,0x09,0x09,0x01},{0x3E,0x41,0x41,0x51,0x73},
  {0x7F,0x08,0x08,0x08,0x7F},{0x00,0x41,0x7F,0x41,0x00},{0x20,0x40,0x41,0x3F,0x01},{0x7F,0x08,0x14,0x22,0x41},
  {0x7F,0x40,0x40,0x40,0x40},{0x7F,0x02,0x1C,0x02,0x7F},{0x7F,0x04,0x08,0x10,0x7F},{0x3E,0x41,0x41,0x41,0x3E},
  {0x7F,0x09,0x09,0x09,0x06},{0x3E,0x41,0x51,0x21,0x5E},{0x7F,0x09,0x19,0x29,0x46},{0x26,0x49,0x49,0x49,0x32},
  {0x03,0x01,0x7F,0x01,0x03},{0x3F,0x40,0x40,0x40,0x3F},{0x1F,0x20,0x40,0x20,0x1F},{0x3F,0x40,0x38,0x40,0x3F},
  {0x63,0x14,0x08,0x14,0x63},{0x03,0x04,0x78,0x04,0x03},{0x61,0x59,0x49,0x4D,0x43},{0x00,0x7F,0x41,0x41,0x41},
  {0x02,0x04,0x08,0x10,0x20},{0x00,0x41,0x41,0x41,0x7F},{0x04,0x02,0x01,0x02,0x04},{0x40,0x40,0x40,0x40,0x40},
  {0x00,0x03,0x07,0x08,0x00},{0x20,0x54,0x54,0x78,0x40},{0x7F,0x28,0x44,0x44,0x38},{0x38,0x44,0x44,0x44,0x28},
  {0x38,0x44,0x44,0x28,0x7F},{0x38,0x54,0x54,0x54,0x18},{0x00,0x08,0x7E,0x09,0x02},{0x18,0xA4,0xA4,0x9C,0x78},
  {0x7F,0x08,0x04,0x04,0x78},{0x00,0x44,0x7D,0x40,0x00},{0x20,0x40,0x40,0x3D,0x00},{0x7F,0x10,0x28,0x44,0x00},
  {0x00,0x41,0x7F,0x40,0x00},{0x7C,0x04,0x78,0x04,0x78},{0x7C,0x08,0x04,0x04,0x78},{0x38,0x44,0x44,0x44,0x38},
  {0xFC,0x18,0x24,0x24,0x18},{0x18,0x24,0x24,0x18,0xFC},{0x7C,0x08,0x04,0x04,0x08},{0x48,0x54,0x54,0x54,0x24},
  {0x04,0x04,0x3F,0x44,0x24},{0x3C,0x40,0x40,0x20,0x7C},{0x1C,0x20,0x40,0x20,0x1C},{0x3C,0x40,0x30,0x40,0x3C},
  {0x44,0x28,0x10,0x28,0x44},{0x4C,0x90,0x90,0x90,0x7C},{0x44,0x64,0x54,0x4C,0x44},{0x00,0x08,0x36,0x41,0x00},
  {0x00,0x00,0x77,0x00,0x00},{0x00,0x41,0x36,0x08,0x00},{0x02,0x01,0x02,0x04,0x02},
};

const char* ICONS[4][ROWS] = {
  {".............", ".............", ".............", ".............",   // 0 thinking (dots drawn in loop)
   ".............", ".............", ".............", "............."},
  {".............", "...........#.", "..........#..", ".........#...",   // 1 check
   ".#.....#.#...", "..#...#.#....", "...#.#.......", "....#........"},
  {"..#.......#..", "...#.....#...", "....#...#....", ".....#.#.....",   // 2 X
   "......#......", ".....#.#.....", "....#...#....", "...#.....#..."},
  {".....###.....", "....#...#....", "........#....", ".......#.....",   // 3 ?
   "......#......", "......#......", ".............", "......#......"},
};

const int MAX_COLS = 6 * 40 + 13;        // 40 characters, 6 columns each, plus a gap
uint8_t textCols[MAX_COLS];              // the whole text rendered as columns of bits
int textLen = 0;
int scrollPos = 0;
volatile int mode = 2;                   // 0 text, 1 picture, 2 icon
volatile int iconNow = 4;                // 4 = blank
volatile bool dirty = true;
char pictureBits[COLS * ROWS + 1];

void setPixel(int col, int row) {
  if (col < 0 || col >= COLS || row < 0 || row >= ROWS) return;
  if (MIRROR_X) col = COLS - 1 - col;
  if (MIRROR_Y) row = ROWS - 1 - row;
  frame[row * COLS + col] = 255;
}

void drawTextAt(int offset) {            // columns offset..offset+12 of the rendered text
  memset(frame, 0, sizeof(frame));
  for (int c = 0; c < COLS; c++) {
    int k = offset + c;
    if (k < 0 || k >= textLen) continue;
    for (int r = 0; r < ROWS; r++)
      if (textCols[k] & (1 << r)) setPixel(c, r);
  }
  matrix.draw(frame);
}

void show_text(String text) {
  textLen = 0;
  for (unsigned int i = 0; i < text.length() && textLen + 6 <= MAX_COLS; i++) {
    char ch = text[i];
    if (ch < 32 || ch > 126) ch = '?';
    for (int c = 0; c < 5; c++) textCols[textLen++] = FONT[ch - 32][c];
    textCols[textLen++] = 0;
  }
  if (textLen > 0) textLen--;            // no gap after the last letter
  scrollPos = textLen <= COLS ? -(COLS - textLen) / 2 : -COLS;   // centered if it fits
  mode = 0;
  dirty = true;
}

void show_picture(String bits) {
  for (int i = 0; i < COLS * ROWS; i++) pictureBits[i] = i < (int)bits.length() ? bits[i] : '0';
  mode = 1;
  dirty = true;
}

void show_icon(int i) {
  if (i < 0 || i > 4) return;
  iconNow = i;
  mode = 2;
  dirty = true;
}

void drawPicture() {
  memset(frame, 0, sizeof(frame));
  for (int r = 0; r < ROWS; r++)
    for (int c = 0; c < COLS; c++)
      if (pictureBits[r * COLS + c] == '1') setPixel(c, r);
  matrix.draw(frame);
}

int dots = 0;
void drawIcon() {
  memset(frame, 0, sizeof(frame));
  if (iconNow == 0) {                    // thinking: three dots filling up
    for (int d = 0; d <= dots; d++) { setPixel(2 + 4 * d, 3); setPixel(3 + 4 * d, 3); setPixel(2 + 4 * d, 4); setPixel(3 + 4 * d, 4); }
    dots = (dots + 1) % 3;
  } else if (iconNow < 4) {
    for (int r = 0; r < ROWS; r++)
      for (int c = 0; c < COLS; c++)
        if (ICONS[iconNow][r][c] == '#') setPixel(c, r);
  }
  matrix.draw(frame);
}

// ---------------------------------------------------------------- main
void setup() {
  matrix.begin();
  matrix.setGrayscaleBits(8);
  Wire.begin();
  Wire.setClock(400000);
  mpuOK = USE_IMU && mpuBegin();

  lift.attach(6);
  writeAll();

  Bridge.begin();
  Bridge.provide("arm", arm);
  Bridge.provide("pen", pen);
  Bridge.provide("go", go);
  Bridge.provide("lift_to", lift_to);
  Bridge.provide("halt", halt);
  Bridge.provide("pending", pending);
  Bridge.provide("show_text", show_text);
  Bridge.provide("show_picture", show_picture);
  Bridge.provide("show_icon", show_icon);
}

unsigned long nextSample = 0, nextFrame = 0, nextRetry = 0;
int zeroCount = 0;

void loop() {
  runMotion();
  unsigned long now = millis();

  if (mpuOK && (long)(now - nextSample) >= 0) {
    nextSample += SAMPLE_MS;
    if ((long)(now - nextSample) > 100) nextSample = now + SAMPLE_MS;
    int16_t v[6];
    if (mpuRead(v)) {
      bool zero = !(v[0] | v[1] | v[2] | v[3] | v[4] | v[5]);
      zeroCount = zero ? zeroCount + 1 : 0;
      if (zeroCount > 25) { mpuOK = false; zeroCount = 0; }
      Bridge.notify("imu", (int)v[0], (int)v[1], (int)v[2], (int)v[3], (int)v[4], (int)v[5]);
    } else {
      mpuOK = false;
    }
  } else if (USE_IMU && !mpuOK && now >= nextRetry) {   // no IMU plugged in yet: keep trying, quietly
    mpuOK = mpuBegin();
    nextRetry = now + 2000;
  }

  if (dirty || now >= nextFrame) {
    if (mode == 0) {
      drawTextAt(scrollPos);
      if (textLen > COLS) {                // scroll, then start again from the right
        scrollPos++;
        if (scrollPos > textLen) scrollPos = -COLS;
      }
      nextFrame = now + 90;
    } else if (mode == 1) {
      drawPicture();
      nextFrame = now + 1000;
    } else {
      drawIcon();
      nextFrame = now + 350;
    }
    dirty = false;
  }
}
