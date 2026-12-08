# Drawing robot (ME193 final): read this first, it replaces re-exploring

HARDWARE DECISION (2026-12-04): NOT the belt polargraph. User has no stepper drivers that suit NEMA 17
(only a DRV8833) and no encoders, so: a five-bar arm drawing on PAPER with 3x SG90 servos.
- Arms: driven 60 mm, free 80 mm hole to hole but 84 mm elbow-to-PEN-CENTRE (used in geometry.py), shafts 40 mm apart (MEASURED 2026-12-07; 28 was wrong and squashed the drawings).
- Pen lift: the 2 arm servos sit on a tilt plate hinged at the back; the 3rd SG90 pushes it up ~3 mm.
- Servos are Smraza 9g S51 (SG90 clone; yellow=signal, red=+, brown=-). Wiring diagram: cad/wiring.png.
- Wiring: left arm D9, right arm D10, pen lift D6; servos on a 4xAAA pack via a mini breadboard hub, grounds tied to
  UNO Q GND; UNO Q on a USB-C power bank. MPU-6050 on a lower arm: VCC 3.3V, GND, SDA, SCL.
- geometry.py = five-bar IK (2026-12-07). Origin between shafts, x right, y forward; home (90/90) = pen
  at (0, 99). DRAW_AREA x -54..54, y 64..114 (must start past the robot box at ~54 mm: the pen hit it); sizes 23/32/48 mm. No overlaps:
  main.find_room() gives each draw a free spot before anything moves. Location is NOT user-chosen
  (2026-12-07, user's call): the model's `where` is ignored; FREE_ORDER fills the row nearest the base first
  (6 small / 3 medium / 1 large per sheet); web page has no location picker. Refuses when full; the paper memory resets on restart or /clear. Calibration knobs: SIGN, TRIM, HOME in
  geometry.py; PEN_DOWN 110 / PEN_UP 130 (lever) + speeds in main.py; sketch boots pen down. `/test` = 25 mm square at home, no LLM.
  2026-12-07: horns remounted at /center (arms hold 90 for 60 s), SIGN was WRONG: both servos are -1 (bigger angle = clockwise from above; /grid made a ring around home with +1), /test square good on
  USB-cable servo power (AAAs browned out -> violent shaking). First real LLM doodle: "draw a star" ok.
  Motion: Python queues 2 mm "go" moves ~0.4 s ahead; sketch interpolates at 50 Hz, arms detach after 1 s idle.
  MPU-6050 NOT mounted for now. Bigger stepper/whiteboard = "what's next".

A small LLM on the UNO Q drives it. Commands come in over MQTT
(`ws://test.mosquitto.org:8080`, topic `ME193/q/tasha/cmd`); replies on the topic the command names,
a log on `ME193/q/tasha/reply`, status (retained) on `ME193/q/tasha/status`.
Rules for the user's write-ups and run commands: see ../../HANDOFF.md ("How Tasha likes to work").

## Pipeline (python/)
command -> `llm.py` (or `regex_parser.py`) -> plan (JSON list of skills) -> `skills.check()` -> `main.py run()`
- `skills.py`: THE skill list. Grammar (GBNF), checker and baseline all derive from it. Vocabulary =
  the files in `python/drawings/` (made by `laptop/get_drawings.py` + `laptop/picks.json`).
- `llm.py`: calls Arduino's LLM brick server directly (`http://llamacpp-models-runner:9999/v1/chat/completions`,
  OpenAI style) with `grammar`, `cache_prompt`, `logprobs`. `subject_confidence()` = probability of the
  draw-subject token. The LLM picks WHAT, never coordinates.
- `skills.check()`: whitelist, lengths, own-topic block, grounding (drawn thing / IMU value / reply topic
  must be in the command's words), confidence < CONFIDENT (0.85) on a translated word -> refuse.
  `fill_defaults()` runs first: placement/size only if the user said one.
- `main.py`: MQTT (websockets), `/status` `/stop` `/clear` handled without LLM, one-at-a-time queue,
  warm-up call at start (fills the KV cache), IMU from Bridge notify "imu". `SIMULATE_DRAWING = False`:
  draw() lifts, travels, lowers, traces 1 mm steps via Bridge `arm`/`pen`, returns home.
- Web page (`arduino:web_ui`, `assets/` index.html/app.js/app.css, http://<board>:7000; over USB
  `adb forward tcp:7000 tcp:7000`): doodle gallery + place/size -> sentence, free text, live status,
  plan log, paper preview. It feeds the SAME queue as MQTT (`incoming(text, source)` in main.py).
- `geometry.py`: placement in mm, safe zone, five-bar servo angles, 1 mm segments, 13x8 matrix preview.
- `sketch/sketch.ino`: `show_text` (5x7 font, scrolls), `show_picture`, `show_icon`; MPU-6050 at 50 Hz
  (+-500 deg/s, +-2 g). Servo lib: `arm(l10, r10)`, `pen(d10)` in tenths of a degree; 90/90/90 at boot.

## Board facts
- Deploy: `cd ~/AIRobotics/ArduinoApps && python3 tools/deploy.py polargraph` (stops other apps, e.g. finger_lock).
- `app.yaml` brick `arduino:llm` model `llamacpp:Qwen3.5-0.8B-Q4_0`. GGUFs in
  `/var/lib/arduino-app-cli/models/llamacpp/unsloth/` (Qwen3.5-0.8B 507 MB, gemma-3-1b 722 MB). Router mode,
  one model loaded at a time; choose per request with `"model"`.
- From the laptop: `adb forward tcp:9999 tcp:9999` then `http://127.0.0.1:9999` (app must be running).
- Board: 4x A53-class @2 GHz, 3.6 GB RAM (brick limited to 2.5 GB), root disk ~1.6 GB free.

## Laptop tools (laptop/)
- `send.py "<command>"` / `send.py /status`: talk to the robot like Fred will.
- `run_eval.py [--planners regex qwen gemma qwen-nogrammar] [--report]`: 61-command test set in
  `eval_set.py`, results in `eval_results/*.jsonl` (resumes; delete a file to rerun that planner).

## Measured so far (2026-12-03, on the board)
- Cold prompt 706 tokens: 61 s. With prompt cache: ~2 s. Generation ~4.5 tok/s -> 7-25 s per command.
- Confidence: kitty->cat 0.999, automobile->car 0.988, rose->flower 0.87, portrait->cat 0.05, moon->sun 0.03.
  Known confident near-misses: puppy->cat 0.81, truck->car 0.74.
- Eval (61 cmds, `run_eval.py --report` re-scores saved plans with the current checker, no board needed):
  regex 70% (synonyms 0/12), Qwen3.5-0.8B 90% (3 wrong actions, 22/22 refusals, 11.5 s/cmd),
  Gemma 3 1B 57% (15 wrong actions), Qwen without grammar 93% (grammar = a guarantee, not accuracy).
  Raw Qwen was 51%: it copied placement/size from the examples -> `fill_defaults()` (center/medium unless
  the user said a place/size word) fixed it. Confidence cutoff applies only to translated words, 0.85.
  CAVEAT: cutoff + fill_defaults were tuned on this same test set; a fresh held-out set is needed for honest numbers.
  Remaining Qwen misses: ignores "big"/"little" (3x), "ME193 on matrix" refused, "sedan"/"smiley" refused.
- Yes/no and multiple-choice "verify" calls were tried and dropped (0.8B: biased to no / none; gemma: always yes).

## Vocabulary (2026-12-07): 20 doodles
Original 10 + umbrella, apple, snowman, mushroom, ice cream, envelope, lightning, rainbow, airplane, candle
(hand-picked in laptop/picks.json; "heart" isn't a Quick Draw category). Spot checks: plane->airplane 0.91,
umbrella ok, cupcake refused (0.15), dog refused, thunderbolt refused by the model itself.
Checker change: the confidence cutoff is skipped when the subject's words are all in `asked`
("ice cream cone" -> ice cream). Saved eval plans are from the 10-word vocabulary: rerun qwen for 20-word numbers.

## Return info without the MPU (2026-12-08)
read_imu now also takes `pen` (pen position in mm from the shafts' midpoint + up/down) and `angles` (both arm
servo angles). Both are COMMANDED values (no encoders). Placeholders {pen} {angles}; grounding accepts
"angle"/"angles". Added one few-shot example ("where is the pen? send the arm angles too, on topic fred"), so the
prompt differs from the one the saved eval used. Tested over MQTT: "what angle are your arms at? tell me on topic
fred" -> "arm angles left 90 deg, right 90 deg". Board Wi-Fi: Tufts_Robot (iPhone hotspot saved as backup).

## Next (in order)
1. Write a held-out test set (new commands) and rerun qwen on it for honest numbers; optional 50-category run.
2. Build the SG90 arm (user CADs it). Then: five-bar IK in geometry.py, Servo code in sketch (move_to(aL, aR),
   pen(up)), servo-centering test, per-servo calibration; replace SIMULATE_DRAWING.
3. Measurements: square error (mm) across the paper, servo slop via the IMU on the arm, yaw drift,
   end-to-end test set on the real robot.
5. Notion write-up + two stop-motion movies (user makes the movies).
