# Drawing Robot: a tiny language model that draws (ME193 final)

An Arduino UNO Q drives a little five-bar arm (three 9 g servos and a Sharpie) that draws
Google Quick, Draw! doodles on paper. A small language model (Qwen3.5-0.8B) runs **on the board**
and turns plain English into a plan of skills. Plain code checks every plan before anything moves.

Talk to it over MQTT (`ws://test.mosquitto.org:8080`, topic `ME193/q/tasha/cmd`):

```
Type "Hi" on the LED matrix and then send back on MQTT on topic fred message "I am done"
draw a kitty and a sun, then tell me on topic fred what you drew
where is the pen? send the arm angles too on topic fred
draw a dragon            -> refused: it only draws what it knows
/status   /stop   /clear  /test  /grid
```

You can also use the web page on the board (`http://<board-ip>:7000`). It has a doodle gallery, a free-text box,
a live log of what the model planned and how sure it was, a paper preview, and a card for messaging
classmates' robots.

## How it works
`command -> language model (python/llm.py) -> JSON plan -> plain-code check (python/skills.py) -> run (python/main.py)`

- **The model decides what to do, never how.** It picks skills: draw, show text on the LED matrix, read a value, reply on MQTT, or refuse.
  Coordinates and servo angles come from plain math (`python/geometry.py`, five-bar inverse kinematics).
- **Safety:**
  - A grammar forces valid JSON.
  - The checker allows only known skills.
  - Anything drawn, read or replied to must appear in the user's own words.
  - A guessed word below 85% confidence is refused.
  - Doodles never overlap.
  - A refused plan never half-runs.
- **Vocabulary:** 20 Quick, Draw! categories, one hand-picked doodle each (`python/drawings/`, `laptop/picks.json`).
- **Sketch** (`sketch/sketch.ino`): the STM32 side.
  - Drives the LED matrix.
  - Moves the servos smoothly from a queue of short moves.

## Model comparison (61-command test set, `laptop/run_eval.py`)
| planner | correct | correct refusals | wrong actions |
|---|---|---|---|
| regex baseline (no model) | 70% | 21/22 | 5 |
| Qwen3.5-0.8B (chosen) | 90% | 22/22 | 3 |
| Gemma 3 1B | 59% | 20/22 | 15 |

Measured with the earlier 10-doodle vocabulary. The test set was also used for tuning, so these numbers are optimistic.

## Folders
- `python/`: the board's Linux side: MQTT, the model, the checker, geometry.
- `sketch/`: the board's STM32 side.
- `assets/`: the web page.
- `laptop/`: test tools and the doodle picker.
- `cad/`: arm and wiring drawings.

## CAD
The arm's 3D model is on Onshape: [Drawing Robot arm](https://cad.onshape.com/documents/dc6721c72054602677e573bc/w/89baf199f51120cdc66921cb/e/83e01dee83a3628d5bc23e61)

Project notes and calibration: `CLAUDE.md`.
