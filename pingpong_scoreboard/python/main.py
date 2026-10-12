# Ping-pong scoreboard - UNO Q Linux side (deploy with Cmd+Shift+B -> Run on UNO Q)
#
# The laptop game (pingpong/play.py) publishes its state about 10 times a second on
# ME193/Rogers/Tasha/game:
#   {"state": "PLAYING", "x": 0.42, "y": 0.80, "paddle": 0.40, "streak": 3, "record": 7}
# x, y, paddle are 0..1 across the game window. This app draws it on the LED matrix:
#   PLAYING              -> ball dot + 3-LED paddle on the bottom row (mini Pong)
#   MISSED               -> big X
#   READY / WAIT_START   -> current streak (or record) as a number
#   no messages for 3 s  -> blank
from arduino.app_utils import *
import paho.mqtt.client as mqtt
import json, time, threading

BROKER = "test.mosquitto.org"
PORT = 1883
TOPIC = "ME193/Rogers/Tasha/game"      # must match GAME_TOPIC in play.py
CLIENT_ID = "ME193-Tasha-scoreboard"

COLS, ROWS = 13, 8
FLIP_X = True       # ball/paddle left-right (digits are handled by MIRROR_X in the sketch)
FLIP_Y = False      # set True if the ball comes from the wrong end
TIMEOUT = 3.0       # no update for this long -> blank the matrix

latest = None       # (message dict, time received)
lock = threading.Lock()


def on_connect(client, userdata, flags, reason_code, properties):
    print(f"MQTT connected ({reason_code}), subscribing to {TOPIC}")
    client.subscribe(TOPIC)


def on_message(client, userdata, msg):
    global latest
    try:
        d = json.loads(msg.payload)
        with lock:
            latest = (d, time.time())
    except Exception as e:
        print("Bad message:", msg.payload, e)


client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=CLIENT_ID)
client.on_connect = on_connect
client.on_message = on_message
client.connect(BROKER, PORT, keepalive=30)
client.loop_start()


def to_col(x):
    x = min(max(x, 0.0), 1.0)
    return round((1 - x if FLIP_X else x) * (COLS - 1))


def to_row(y):
    y = min(max(y, 0.0), 1.0)
    return round((1 - y if FLIP_Y else y) * (ROWS - 1))


last_drawn = None
shown_test = False


def loop():
    global last_drawn, shown_test
    if not shown_test:                    # orientation check: should read "12" normally
        print("test pattern: 12")
        Bridge.call("number", 12)
        time.sleep(3)
        shown_test = True
    with lock:
        cur = latest

    if cur is None or time.time() - cur[1] > TIMEOUT:
        screen = ("clear",)
    else:
        d = cur[0]
        state = d.get("state")
        if state == "PLAYING":
            paddle = -1 if d.get("paddle") is None else to_col(d["paddle"])
            screen = ("pong", to_col(d["x"]), to_row(d["y"]), paddle)
        elif state == "MISSED":
            screen = ("xmark",)
        elif state == "READY":
            screen = ("number", int(d.get("record", 0)))     # between rallies: best streak so far
        else:
            screen = ("number", 0)

    if screen != last_drawn:              # only talk to the MCU when the picture changes
        if last_drawn is None or screen[0] != last_drawn[0]:
            print("showing", *screen)     # log mode changes, not every ball move
        Bridge.call(*screen)
        last_drawn = screen

    time.sleep(0.03)


App.run(user_loop=loop)
