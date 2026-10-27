# Gait Trainer

An UNO Q + MPU-6050 in a pouch on the ankle that tells **standing, walking, running and biking**
(real biking or lying on your back air-biking) apart, with two models and no neural nets:

| | Model 1: one peak | Model 2: all IMU |
|---|---|---|
| Input | peak acceleration along **one** direction in the last 2.5 s | 40 numbers from **all 6** channels (ax ay az gx gy gz): averages (= leg tilt), wobble, peaks, impact sharpness, rhythm |
| Model | activities sorted on a number line, 3 thresholds | decision tree (≤ 3 levels of yes/no questions), written from scratch in numpy |
| Picks its settings by | trying all 6 directions (+x, -x, ...) and keeping the best on held-out data | picking the question that best separates the activities at every split (Gini) |

Every 0.5 s both models look at the last 2.5 s of data. The matrix shows one of them as an animated icon,
and the phone page shows both live.

## Wiring (GY-521 MPU-6050 board)

| MPU-6050 | UNO Q |
|---|---|
| VCC | 3.3V |
| GND | GND |
| SDA | SDA (header pin next to AREF) |
| SCL | SCL |

Power the UNO Q from a USB-C power bank. A big **X** on the matrix means the MPU-6050 isn't answering.
It retries every second, so you can fix the wires while it's running.

## Run

```
cd ~/AIRobotics/ArduinoApps
python3 tools/deploy.py gait_trainer
```

Then open `http://<board-ip>:7000` on your phone. The phone has to be on the same Wi-Fi as the board.

## Record → train → wear

1. Strap the pouch on the **same spot, same way up** every time (mark the pouch with an arrow).
2. On the phone pick an activity, type who's wearing it, press **Record**. You get 5 s (beeps) to get going,
   then it records for 45 s. The first and last 2 s are thrown away.
3. Do every activity at least twice (more is better, and different speeds help). For biking, record real biking
   *and* lying-down air-biking, both labeled "biking".
4. Press **Train both models**. It shows how well each model does on data it didn't train on. With 2+ people
   recorded, it tests on a person the model has never seen, which is exactly the peer test.
5. Tap Model 1 or Model 2 at the top of the page to choose which one drives the LED matrix.

Bad take? Delete it from the Recordings list and retrain.

## Pictures for the write-up

```
cd ~/AIRobotics/ArduinoApps
python3 gait_trainer/laptop/pull_data.py
~/AIRobotics/.venv/bin/python gait_trainer/laptop/analyze.py
```

The PNGs land in `laptop/figures/`: raw signals, model 1 number line, model 1 direction comparison,
model 2 tree, both confusion matrices, and a 2-D map of the tree's top two questions.

## Files

- `sketch/sketch.ino`: reads the MPU-6050 at 50 Hz (±16 g, ±2000 °/s), sends samples to Python, and draws animated icons
- `python/gait.py`: features, both models, cross-validation (also used by the laptop scripts)
- `python/main.py`: live loop, recording, training, web page messages
- `assets/`: phone web page (live number line + live decision-tree path)
- `laptop/`: pull data off the board and make figures
