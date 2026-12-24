# Skimmer Fleet

[![Tests](https://github.com/ChihebBENCHEIKH1/skimmer-fleet/actions/workflows/tests.yml/badge.svg)](https://github.com/ChihebBENCHEIKH1/skimmer-fleet/actions/workflows/tests.yml) [![Security](https://github.com/ChihebBENCHEIKH1/skimmer-fleet/actions/workflows/security.yml/badge.svg)](SECURITY.md)

**Solar water cleaners that spot trash, and a server that watches and moves them.**

A floating bin that collects trash from calm water. It runs on solar power, and a small camera starts the pump only when it sees trash.

This is a **concept**: 3D model, engineering parts, calculations, tested C code, a trained vision model and a server that watches and moves a fleet of simulated devices. No physical unit has been built.

[![Concept render](renders/hero.png)](https://chihebbencheikh1.github.io/skimmer-fleet/)

[Turn it in 3D and take it apart](https://chihebbencheikh1.github.io/skimmer-fleet/) · [Watch the animation](renders/animation.mp4)

## How it works

1. Three solar panels charge a battery.
2. The camera looks at the water a few times a minute. A small neural network checks each picture for trash.
3. When it sees trash in two pictures in a row, the pump pulls water down through the bin and the trash comes with it.
4. A net bag keeps the trash. The water leaves at the bottom.
5. The pump stops when no trash has been seen for a minute. It also stops for a full bag, no water, a jam, a low battery or a broken sensor.
6. An anchor holds the device. Someone can send it to another place, and it drives there on two small motors.

![Cutaway](renders/cutaway.png)

## Why the camera matters

| | Pump nearly always on | Pump only for trash |
|---|---|---|
| Energy per day | 610 Wh | 92 Wh |
| Solar panel needed | 249 W | 38 W |

The device has room for 40 W of panels. Without the camera, solar power would not be enough.
These numbers assume trash is in view 10 % of the time and 3.5 hours of full sun a day, so spring to autumn. They include the pump time lost to the false alarms measured below.

## What the camera sees

![Detections on test pictures](renders/camera-view.png)

Orange squares are the model's own answers on the first twelve test pictures. A white corner marks trash it missed.

| New pictures from Blender | Same kinds of trash as in training | Kinds it never saw (cups, cartons) |
|---|---|---|
| Pictures tested | 993 | 300 |
| Pictures with trash that it caught | 64 % | 77 % |
| Pictures without trash that fooled it | 1.6 % | 2.0 % |

It is strict on purpose. A leaf that fools the camera wastes battery, and solar power can only afford 2.7 % false alarms.
Missed trash is less serious, because the camera looks again a few times a minute.

**Weak spot:** it finds 30 % of the pieces close to the bin, against 54 % of those further away. Close pieces are often cut off by the edge of the picture or half hidden by a float, and the training set has fewer of them.

The model has 17,589 numbers and runs in plain C without libraries.

**Limit:** it was trained and tested only on pictures made in Blender. Real photos will be harder, and it has not run on an ESP32 yet.

## Watching a whole fleet

![The fleet page with 100 simulated devices](renders/fleet.png)

A Kotlin server follows 100 simulated devices. Each one runs the same C code as the real device would, with its own battery, sun, trash and bad connection. On the page you can:

- **See** where each one is, whether it answers, its battery and about how full its bag is.
- **Find** the ones that need a person, and the bags to empty next.
- **Move** a device: choose it, press **Move it** and click a place on the lake. It decides itself whether its battery is good enough.
- **Break things:** kill the part that saves messages, or cut the connection of one device, and watch what happens.

| Measured on one laptop | 100 devices | 1,000 devices |
|---|---|---|
| Messages saved each second | 205 | 2,057 |
| Messages lost when the intake is killed for 5 seconds | 0 | 0 |
| Back to normal after the restart | under 0.1 s | under 0.1 s |
| Orders to move that never got a result | 0 of 100 | 0 of 1,000 |

**Limit:** the message queue and the database are in memory, so these numbers say nothing about a real database. [BACKEND.md](BACKEND.md) explains what is replaced and how to change it.

An order to move that arrives more than 2 minutes after it was sent is not carried out, and a repeated one never moves a device twice. An order to stop always works.

![One box and the app side by side](renders/box-preview.png)

`design/box-preview.html` shows one box and the app side by side, without starting anything. It is a separate demo: its rules are a JavaScript copy of the C ones.

## Attacked on every change

Before a change is merged, the pipeline looks for holes in the code and the libraries, starts the server and attacks it as a logged-in operator.
The attack must prove that it got in: with a wrong password the scanner also says "nothing found", so the check then fails.

[SECURITY.md](SECURITY.md) shows what it found, how it was tested with holes planted on purpose, and what is still open.

## Engineered part by part

![The engineering model](renders/engineering.png)

A second model is made to be built. It has 68 pieces with real walls, screw holes, seals and bent tubes. It is saved as STEP, the format that SolidWorks and similar programs open: [skimmer.step](cad/skimmer.step).
It is written in Python, so every change is checked before it is merged: do the parts fit, is everything held, can it be printed, does it float upright?

**It proved the first design wrong.** The foam ring that lets the water in had about 4 kg too much lift and would have jumped out of the bin. Now a thin ring hangs from three small floats.

![Cut through the middle](renders/section.png)

[cad/README.md](cad/README.md) shows the parts, what else it found, the checks and a workshop drawing.

**Limit:** nothing has been printed yet, and the file was opened again by a script, not in SolidWorks itself.

## Design

![Dimensions](design/drawing.svg)
![Exploded view](renders/exploded.png)

[DESIGN.md](DESIGN.md) has the requirements, wiring, parts, calculations and failure cases.

## Try it

```bash
make -C firmware test      # pump, motors and vision, in C
make -C simulator test     # 60 devices for three simulated days
python3 design/budget.py   # power, weight and floating
python3 design/drawing.py  # dimensioned drawing
```

To see the fleet, start the server and open http://127.0.0.1:8080. It needs Java 21, a C compiler and `make`.

```bash
cd backend
./gradlew test                            # 78 tests
OPERATOR_PASSWORD=demo ./gradlew bootRun
```

[TUTORIAL.md](TUTORIAL.md) shows how to build the 3D model in Blender and train the vision model.

| Folder | Content |
|---|---|
| `model/` | 3D model, written as a Blender script |
| `vision/` | Makes the training pictures, trains and shows the model |
| `firmware/` | Pump control, moving and vision in C, with tests |
| `simulator/` | Many devices in one C program, running the firmware's code |
| `backend/` | Kotlin server and web page for the fleet |
| `security/` | The attack on the running server |
| `cad/` | Engineering model: parts, checks and workshop drawing |
| `design/` | Calculations and drawing |
| `docs/` | The 3D page. Its model comes from `model/export_web.py` |

## Still to prove

Real photos, waves, wind, wildlife safety and real energy use. [PLAN.md](PLAN.md) has the tests, in order.

## Licence

[MIT](LICENSE).

Inspired by marina trash skimmers such as Seabin. Not affiliated with Seabin.
