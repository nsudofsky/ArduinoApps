"""Whiteboard drawing robot - UNO Q Linux side.

Listens on MQTT (websockets, ws://test.mosquitto.org:8080) on ME193/q/tasha/cmd:
    /status          -> what it is doing right now (answered at once, no LLM)
    /stop            -> stop the current command (pen up, motors stop), no LLM
    /test            -> draw a 25 mm square in the middle, no LLM (checks the arm)
    /grid            -> a 20 mm square at each of the 6 doodle spots (shows where drawings get bent)
    /center          -> arm servos to 90 (home) and the pen down: the pose to mount the horns in
    /pen up|down     -> lift or lower the pen
    /servo L|R|P deg -> one servo to an angle (L left arm, R right arm, P pen lift), for calibrating
    anything else    -> plain English, e.g.
                        'Type "Hi" on the LED matrix and then send back on topic fred message "I am done"'

Also a web page (arduino:web_ui brick, http://<board>:7000): pick a doodle or type a command;
it goes into the SAME queue as MQTT commands, through the same LLM and check.

Every command goes:  LLM (or the regex baseline) -> plan  ->  plain-code check  ->  run the steps.
Nothing moves unless the check says ok; a refused plan is reported, never half-run.
Replies: whatever topic the command names, plus a log of every result on ME193/q/tasha/reply.
Status: ME193/q/tasha/status (retained), on every change and every 10 s.

PLANNER=regex in the environment switches to Model 0 (no LLM) for comparison.
"""
import json
import math
import os
import queue
import re
import threading
import time

import paho.mqtt.client as mqtt

from arduino.app_utils import *
from arduino.app_bricks.web_ui import WebUI

import geometry
import llm
import regex_parser
from skills import PLACE_WORDS, SIZE, WHERE, _words, check, fill_defaults, vocabulary

NAME = "tasha"
BROKER, PORT = "test.mosquitto.org", 8080          # websockets, as the assignment asks
CMD = f"ME193/q/{NAME}/cmd"
STATUS = f"ME193/q/{NAME}/status"
REPLY = f"ME193/q/{NAME}/reply"
PLANNER = os.environ.get("PLANNER", "llm")
SIMULATE_DRAWING = False      # True: no motors, show the doodle on the matrix and wait instead
SIM_MM_PER_S = 60.0           # pretend pen speed, for how long a simulated drawing takes
PEN_DOWN, PEN_UP = 110.0, 130.0   # pen-lift servo (deg): 110 = lever resting (pen on paper), 130 = lifted (2026-12-07)
DRAW_MM_PER_S = 20.0          # pen speed while drawing
TRAVEL_MM_PER_S = 80.0        # pen speed while lifted

VOCAB = vocabulary()
START = time.time()
status = {"state": "starting", "detail": "", "planner": PLANNER,
          "model": llm.MODEL if PLANNER == "llm" else "regex", "queue": 0,
          "last_command": None, "last_result": None, "last_plan": None, "llm_seconds": None}
status_lock = threading.Lock()
commands = queue.Queue()
stop_flag = threading.Event()
drawn = []                    # what is on the board since the last wipe (no camera, so it's memory)
paper = []                    # the same, as {subject, where, size} for the web page's paper preview
history = []                  # last results, for a web page that opens late
ui = WebUI()


def to_web(name, data):
    try:
        ui.send_message(name, data)
    except Exception as e:
        print("web ui error:", e, flush=True)


# ---------------------------------------------------------------- MQTT

client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"ME193-{NAME}-plotter-{os.getpid()}",
                     transport="websockets")


def send(topic, msg, retain=False):
    client.publish(topic, msg if isinstance(msg, str) else json.dumps(msg), qos=1, retain=retain)
    print(f"-> {topic}: {msg}", flush=True)


def set_status(state=None, **kw):
    with status_lock:
        if state:
            status["state"] = state
        status.update(kw)
        status["queue"] = commands.qsize()
        status["uptime_s"] = int(time.time() - START)
        snapshot = dict(status)
    send(STATUS, snapshot, retain=True)
    to_web("status", snapshot)
    return snapshot


def on_connect(c, userdata, flags, reason_code, properties):
    print(f"MQTT connected ({reason_code}), listening on {CMD}", flush=True)
    c.subscribe(CMD, qos=1)
    for t in watching:                                      # classmates' topics, after a reconnect
        c.subscribe(t, qos=0)


# ---------------------------------------------------------------- talking to classmates' robots
# The web page can send a command to ME193/q/<name>/cmd. We then listen on ME193/q/<name>/# (their
# status and replies) and on any topic named in the message ("... on topic tasha"), and pass whatever
# arrives to the page. This is the user typing, not the LLM: nothing here goes through the planner.
NAME_OK = re.compile(r"^[A-Za-z0-9_\-]{1,30}$")
watching = set()


def watch(topic):
    if topic not in watching and len(watching) < 40:
        watching.add(topic)
        client.subscribe(topic, qos=0)


def friend_send(sid, data):
    name = str((data or {}).get("name", "")).strip()
    text = str((data or {}).get("text", "")).strip()[:300]
    if not NAME_OK.match(name) or not text:
        to_web("friend_msg", {"topic": "", "text": "Type a name (letters, numbers, - or _) and a message.", "error": True})
        return
    watch(f"ME193/q/{name}/#")
    m = re.search(r"\btopic\s+[\"']?([\w/\-]{1,60})", text, re.I)
    if m:
        watch(m.group(1))
    send(f"ME193/q/{name}/cmd", text)
    to_web("friend_msg", {"topic": f"ME193/q/{name}/cmd", "text": text, "mine": True})


def on_message(c, userdata, msg):
    if msg.topic != CMD:                                    # something from a classmate's robot
        if msg.topic.endswith("/cmd"):                      # commands TO them (incl. our own echo): skip
            return
        to_web("friend_msg", {"topic": msg.topic, "text": msg.payload.decode(errors="replace")[:600]})
        return
    incoming(msg.payload.decode(errors="replace"), "mqtt")


def incoming(text, source):
    """One way in for both MQTT and the web page."""
    text = text.strip()[:300]
    print(f"<- ({source}) {text}", flush=True)
    if not text:
        return
    word = text.lower().split()[0]
    if word in ("/status", "status"):
        snapshot = set_status()
        send(REPLY, f"running: {snapshot['state']} {snapshot['detail']}".strip() + f" | queue {snapshot['queue']}"
             f" | planner {snapshot['model']} | last: {snapshot['last_command']!r} -> {snapshot['last_result']!r}"
             f" | up {snapshot['uptime_s']} s")
    elif word in ("/stop", "stop"):
        stop_flag.set()
        while not commands.empty():
            commands.get_nowait()
        send(REPLY, "stopped")
    elif word in ("/center", "/pen", "/servo"):
        calibrate(text)
    elif word == "/clear":                                  # someone put in a new sheet of paper
        drawn.clear()
        paper.clear()
        to_web("paper", paper)
        send(REPLY, "ok, the paper is clear")
    else:
        commands.put(text)
        to_web("queued", {"command": text, "source": source})
        set_status()


client.on_connect = on_connect
client.on_message = on_message


# ---------------------------------------------------------------- IMU (MPU-6050 on the pen holder)

GYRO_SCALE = 65.5             # counts per deg/s (+-500 deg/s range in the sketch)
imu = {"yaw": 0.0, "tilt": None, "bias": 0.0, "n": 0, "last": None, "t": 0.0}


def on_imu(ax, ay, az, gx, gy, gz):
    """yaw = the pen holder's rotation in the board's plane, integrated from the gyro (it drifts:
    the MPU-6050 has no compass). tilt = how far the holder leans away from the board, from gravity."""
    now = time.time()
    rate = gz / GYRO_SCALE
    if imu["n"] < 100:                                     # first 2 s: learn the gyro's offset
        imu["bias"] += (rate - imu["bias"]) / (imu["n"] + 1)
    elif imu["last"]:
        imu["yaw"] += (rate - imu["bias"]) * (now - imu["last"])
    imu["n"] += 1
    imu["last"] = now
    imu["tilt"] = math.degrees(math.atan2(az, math.hypot(ax, ay)))


Bridge.provide("imu", on_imu)


def read_value(what):
    """Text for a read_imu value. pen / angles come from what the arm was last told (no encoders)."""
    if what == "pen":
        return f"({pos[0]:.0f}, {pos[1]:.0f}) mm from the middle of the servos, {'down' if pen_is_down else 'up'}"
    if what == "angles":
        sl, sr = geometry.servo_angles(*pos)
        return f"left {sl:.0f} deg, right {sr:.0f} deg"
    v = read_imu(what)
    return "unknown (no IMU connected)" if v is None else f"{v} deg"


def read_imu(what):
    if imu["last"] is None or time.time() - imu["last"] > 1:
        return None                                        # no IMU answering
    return round(imu[what], 1)


# ---------------------------------------------------------------- skills

bridge_times = []                # seconds per Bridge call, for /test timing


def bridge(*args):
    t = time.time()
    try:
        Bridge.call(*args, timeout=2)
    except Exception as e:
        print("bridge error:", args[0], e, flush=True)
    bridge_times.append(time.time() - t)


# ---------------------------------------------------------------- the arm
# Python cuts lines into short straight moves and queues them on the MCU ("go" / "lift_to");
# the sketch slides the servos smoothly between them. We stay at most LOOKAHEAD seconds ahead.

pos = list(geometry.home_xy())   # where the pen is (mm); the sketch starts at 90 / 90 = home
LOOKAHEAD = 0.4                  # seconds of motion queued on the MCU ahead of time
STEP_MM = 2.0                    # straight-line pieces (the arm isn't linear, so keep them short)
SETTLE_S = 0.35                  # pause so the servos catch up before the pen goes down or up
queued_until = 0.0               # when the last queued move will finish (time.time())


def queue(name, *args, seconds):
    """Queue one move on the MCU, waiting first if we're already LOOKAHEAD seconds ahead."""
    global queued_until
    while queued_until - time.time() > LOOKAHEAD:
        if stop_flag.is_set():
            halt()
            raise RuntimeError("stopped")
        time.sleep(0.01)
    bridge(name, *args)
    queued_until = max(queued_until, time.time()) + seconds


def finish():
    """Wait until everything queued has been done."""
    while time.time() < queued_until:
        if stop_flag.is_set():
            halt()
            raise RuntimeError("stopped")
        time.sleep(0.02)


def halt():
    global queued_until, pen_is_down
    bridge("halt")
    bridge("pen", int(PEN_UP * 10))
    pen_is_down = False
    queued_until = 0.0


def wait(seconds):
    sl, sr = geometry.servo_angles(*pos)
    queue("go", int(round(sl * 10)), int(round(sr * 10)), int(seconds * 1000), seconds=seconds)


pen_is_down = True               # the sketch boots with the pen down


def pen(up):
    global pen_is_down
    pen_is_down = not up
    # Before lowering, the pen is in the air: wait the full SETTLE_S so the arm arrives. Before lifting,
    # the pen is on the paper and a Sharpie blots if it sits still: wait only briefly.
    wait(SETTLE_S if not up else 0.12)
    queue("lift_to", int(round((PEN_UP if up else PEN_DOWN) * 10)), 150, seconds=0.15)
    if up:
        wait(0.1)                                    # off the paper before travelling


def glide(points, speed):
    for x, y in points:
        sl, sr = geometry.servo_angles(x, y)
        dt = max(0.02, math.dist(pos, (x, y)) / speed)
        queue("go", int(round(sl * 10)), int(round(sr * 10)), int(dt * 1000), seconds=dt)
        pos[:] = [x, y]


def trace(strokes):
    """Draw strokes (mm): lift, travel to each stroke's start, lower, follow it, lift."""
    pen(True)
    for stroke in geometry.segments(strokes, step=STEP_MM):
        glide(geometry.segments([[tuple(pos), stroke[0]]], step=STEP_MM)[0][1:], TRAVEL_MM_PER_S)
        pen(False)
        glide(stroke[1:], DRAW_MM_PER_S)
        pen(True)
    finish()


def go_home():
    pen(True)
    glide(geometry.segments([[tuple(pos), geometry.home_xy()]], step=STEP_MM)[0][1:], TRAVEL_MM_PER_S)
    finish()


def test_square(side=25.0):
    cx, cy = geometry.home_xy()
    h = side / 2
    trace([[(cx - h, cy - h), (cx + h, cy - h), (cx + h, cy + h), (cx - h, cy + h), (cx - h, cy - h)]])
    go_home()


def test_grid(side=20.0):
    """A side-mm square centred on each of the 6 doodle spots, to see where the drawing gets bent."""
    for w in ("bottom", "bottom_left", "bottom_right", "top", "top_left", "top_right"):
        left, top, s = geometry.box(w, "small")
        cx, cy, h = left + s / 2, top - s / 2, side / 2
        trace([[(cx - h, cy - h), (cx + h, cy - h), (cx + h, cy + h), (cx - h, cy + h), (cx - h, cy - h)]])
    go_home()


def draw(subject, where, size):
    strokes = geometry.place(subject, where, size)
    if not geometry.inside(strokes):
        raise RuntimeError(f"{subject} at {where} would leave the safe drawing zone")
    bridge("show_picture", geometry.matrix_bits(subject))
    if SIMULATE_DRAWING:
        t_end = time.time() + min(8.0, geometry.path_length(strokes) / SIM_MM_PER_S)
        while time.time() < t_end:
            if stop_flag.is_set():
                raise RuntimeError("stopped")
            time.sleep(0.1)
    else:
        trace(strokes)
        go_home()
    drawn.append(f"{size} {subject} {where.replace('_', ' ')}")
    paper.append({"subject": subject, "where": where, "size": size, "box": geometry.box(where, size)})
    to_web("paper", paper)


def run(steps):
    """Run a checked plan in order. Returns what happened, for the reply."""
    results = {"drawn": "nothing", "yaw": "unknown", "tilt": "unknown", "pen": "unknown", "angles": "unknown"}
    done = []
    for i, step in enumerate(steps, 1):
        if stop_flag.is_set():
            raise RuntimeError("stopped")
        name = step["skill"]
        set_status("running", detail=f"step {i} of {len(steps)}: {name}")
        if name == "show_matrix":
            bridge("show_text", step["text"])
            done.append(f"showed {step['text']!r}")
        elif name == "draw":
            draw(step["subject"], step["where"], step["size"])
            results["drawn"] = ", ".join(drawn[-sum(s['skill'] == 'draw' for s in steps[:i]):])
            done.append(f"drew a {step['subject']}")
        elif name == "read_imu":
            results[step["what"]] = read_value(step["what"])
            done.append(f"{step['what']} {results[step['what']]}")
        elif name == "home":
            if not SIMULATE_DRAWING:
                go_home()
            done.append("went home" + (" (simulated)" if SIMULATE_DRAWING else ""))
        elif name == "publish":
            for what in ("yaw", "tilt", "pen", "angles"):   # report fresh values even if not read first
                if "{" + what + "}" in step["msg"] and results[what] == "unknown":
                    results[what] = read_value(what)
            send(step["topic"], step["msg"].format_map(results))
            done.append(f"replied on {step['topic']}")
    return "; ".join(done)


def find_room(steps, command):
    """Give every draw step a spot that doesn't overlap the other doodles, BEFORE anything moves
    (a plan is never half-run). The robot chooses: nearest the base first (geometry.FREE_ORDER);
    any location the model wrote is ignored. Returns None, or why it can't."""
    taken = [p["box"] for p in paper]
    user_placed = False
    for st in steps:
        if st.get("skill") != "draw":
            continue
        tries = [st["where"]] if user_placed else geometry.FREE_ORDER
        spot = next((w for w in tries if not any(geometry.overlaps(geometry.box(w, st["size"]), t) for t in taken)), None)
        if spot is None:
            if user_placed:
                return f"the {st['where'].replace('_', ' ')} of the paper is already drawn on"
            return f"there's no room left for a {st['size']} {st['subject']} (send /clear after a new sheet)"
        st["where"] = spot
        taken.append(geometry.box(spot, st["size"]))
    return None


def refuse(steps, reason):
    """Nothing physical runs. Tell the user why, on the log topic and on any topic they asked for."""
    bridge("show_icon", 3)
    for s in steps or []:
        if s.get("skill") == "publish":
            send(s["topic"], f"Sorry, I can't do that: {reason}")
    return f"refused: {reason}"


def calibrate(command):
    """/center, /pen up|down, /servo L|R|P deg: run at once (not queued behind the LLM)."""
    setup = command.lower().split()
    try:
        if setup[0] == "/center":
            global pen_is_down
            bridge("pen", int(PEN_DOWN * 10))
            pen_is_down = True
            bridge("arm", 900, 900)
            bridge("go", 900, 900, 60000)            # keep the arm servos ON (holding 90) for 60 s
            pos[:] = list(geometry.home_xy())
            result = f"arms holding 90 (home) for 60 s, pen down ({PEN_DOWN:g})"
        elif setup[0] == "/pen":
            pen(setup[1] == "up")
            result = f"pen {setup[1]}"
        else:
            which, deg = setup[1].upper(), max(0.0, min(180.0, float(setup[2])))
            if which == "P":
                bridge("pen", int(deg * 10))
            else:
                sl, sr = geometry.servo_angles(*pos)
                sl, sr = (deg, sr) if which == "L" else (sl, deg)
                bridge("arm", int(sl * 10), int(sr * 10))
            result = f"servo {which} at {deg:g}"
    except (IndexError, ValueError) as e:
        result = f"usage: /center, /pen up|down, /servo L|R|P <degrees> ({e})"
    send(REPLY, result)
    to_web("result", {"command": command, "plan": None, "result": result})


def handle(command):
    global queued_until
    stop_flag.clear()
    bridge("halt")                                          # cancel a /center hold: start from a clean queue
    queued_until = 0.0
    if command == "/grid":                                  # distortion check, no LLM
        set_status("running", detail="test grid", last_command=command)
        try:
            test_grid()
            result = "test grid done (6 squares, 20 mm, at the 6 doodle spots)"
        except Exception as e:
            result = f"grid stopped: {e}"
        set_status("idle", detail="", last_result=result)
        send(REPLY, result)
        to_web("result", {"command": command, "plan": None, "result": result})
        return
    if command == "/test":                                  # arm check, no LLM
        set_status("running", detail="test square", last_command=command)
        try:
            bridge_times.clear()
            t0 = time.time()
            test_square()
            bt = sorted(bridge_times)
            result = (f"test square done in {time.time() - t0:.1f} s; {len(bt)} bridge calls, "
                      f"median {bt[len(bt) // 2] * 1000:.0f} ms, max {bt[-1] * 1000:.0f} ms")
        except Exception as e:
            result = f"test stopped: {e}"
        set_status("idle", detail="", last_result=result)
        send(REPLY, result)
        to_web("result", {"command": command, "plan": None, "result": result})
        return
    set_status("thinking", detail="", last_command=command)
    bridge("show_icon", 0)
    t0 = time.time()
    info = {}
    try:
        if PLANNER == "llm":
            steps, info = llm.plan(command, VOCAB)
        else:
            steps = regex_parser.parse(command, VOCAB)
    except Exception as e:
        result = f"error: the language model didn't answer ({e})"
        bridge("show_icon", 2)
        set_status("idle", detail="", last_result=result)
        send(REPLY, result)
        to_web("result", {"command": command, "plan": None, "result": result})
        return
    think = round(time.time() - t0, 1)
    print(f"plan ({think} s): {json.dumps(steps)}  confidence {info.get('confidence')}", flush=True)

    fill_defaults(steps, command)
    cannot = next((s for s in steps or [] if s.get("skill") == "cannot_do"), None)
    ok, why = check(steps, VOCAB, own_topics=(CMD, STATUS, REPLY), command=command,
                    confidence=info.get("confidence"))
    if steps is None:
        result = refuse([], "I couldn't make a plan")
    elif cannot:
        result = refuse(steps, cannot["reason"])
    elif not ok:
        result = refuse(steps, why)
    elif (full := find_room(steps, command)):
        result = refuse(steps, full)
    else:
        try:
            result = run(steps)
            if not any(s["skill"] == "show_matrix" for s in steps):
                bridge("show_icon", 1)                       # check mark, unless text was asked for
        except Exception as e:
            result = f"stopped partway: {e}"
            bridge("show_icon", 2)
    set_status("idle", detail="", last_result=result, last_plan=steps, llm_seconds=think)
    out = {"command": command, "plan": steps, "result": result, "think_s": think,
           "confidence": info.get("confidence")}
    send(REPLY, out)
    history.append(out)
    del history[:-20]
    to_web("result", out)


# ---------------------------------------------------------------- web page

def on_hello(sid, data):
    """A page just opened: send it everything it needs to draw itself."""
    to_web("hello", {"gallery": {w: geometry.load(w) for w in VOCAB}, "where": WHERE, "size": SIZE,
                     "paper": paper, "history": history, "status": dict(status)})


ui.on_message("hello", on_hello)
ui.on_message("command", lambda sid, data: incoming(str((data or {}).get("text", "")), "web"))
ui.on_message("stop", lambda sid, data: incoming("/stop", "web"))
ui.on_message("clear", lambda sid, data: incoming("/clear", "web"))
ui.on_message("friend_send", friend_send)


# ---------------------------------------------------------------- start up

def worker():
    if PLANNER == "llm":                                    # fill the KV cache with the fixed prompt
        set_status("warming up", detail="loading the language model (about a minute)")
        bridge("show_icon", 0)
        while True:
            try:
                llm.plan("show hi on the LED matrix", VOCAB)
                break
            except Exception as e:
                print("LLM not ready yet:", e, flush=True)
                time.sleep(5)
    bridge("show_text", "ready")
    set_status("idle", detail="")
    while True:
        handle(commands.get())


def heartbeat():
    while True:
        time.sleep(10)
        set_status()


client.connect(BROKER, PORT, keepalive=30)
client.loop_start()
threading.Thread(target=worker, daemon=True).start()
threading.Thread(target=heartbeat, daemon=True).start()
App.run()
