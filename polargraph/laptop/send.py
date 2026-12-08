"""Send the robot a command over MQTT (websockets, like Fred will) and print what comes back.

    .venv/bin/python ArduinoApps/polargraph/laptop/send.py "write Hi on the LED matrix and then tell me on topic fred that you are done"
    .venv/bin/python ArduinoApps/polargraph/laptop/send.py /status
    .venv/bin/python ArduinoApps/polargraph/laptop/send.py           (just listen)

It listens on the reply, status and any extra topics (--also fred) until --wait seconds pass.
"""
import argparse
import os
import time

import paho.mqtt.client as mqtt

ap = argparse.ArgumentParser()
ap.add_argument("command", nargs="?")
ap.add_argument("--name", default="tasha")
ap.add_argument("--also", nargs="*", default=["fred", "tasha"], help="extra topics to listen on")
ap.add_argument("--wait", type=float, default=90)
args = ap.parse_args()

base = f"ME193/q/{args.name}"
topics = [f"{base}/reply", f"{base}/status", *args.also]
start = time.time()


def on_connect(c, userdata, flags, rc, props):
    for t in topics:
        c.subscribe(t)
    if args.command:
        c.publish(f"{base}/cmd", args.command, qos=1)
        print(f"[{0:5.1f}s] sent -> {base}/cmd: {args.command}")


def on_message(c, userdata, msg):
    if msg.retain and msg.topic.endswith("/status") and args.command and args.command != "/status":
        return                                             # skip the old retained status
    print(f"[{time.time() - start:5.1f}s] {msg.topic}: {msg.payload.decode(errors='replace')}")


c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"ME193-{args.name}-laptop-{os.getpid()}",
                transport="websockets")
c.on_connect, c.on_message = on_connect, on_message
c.connect("test.mosquitto.org", 8080)
c.loop_start()
try:
    time.sleep(args.wait)
except KeyboardInterrupt:
    pass
