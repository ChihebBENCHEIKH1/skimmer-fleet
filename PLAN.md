# Plan

The concept is finished: 3D model, engineering parts, drawing, calculations, tested C code, a trained vision model, and a server that watches and moves a simulated fleet.
The steps below go from the concept to a real device. Each one answers the biggest open question first.

| Step | What to do | Done when |
|---|---|---|
| 1. Real photos | Take 200 or more photos of floating trash, leaves and empty water from about 50 cm above the surface. Test the model on them, then train it again with part of them. | On photos it never saw, it has at most 2 % false alarms and still catches at least 70 % of photos with trash. More false alarms would drain the battery. Include many photos with trash close to the bin, where the model is weakest today |
| 2. Bathtub test of the rim | Bucket, thin ring on three floats with a rubber seal, small 12 V pump. No electronics. | The ring slides without sticking, its edge stays under water from pump off to full bag, and most of the water comes over the edge and not past the seal |
| 3. Board on the desk | Run `vision.c` and `pump_control.c` on the ESP32-S3 with a lamp instead of the pump. | Speed and power are measured and entered in `design/budget.py`. The level sensor, once calibrated, is within 10 mm in a bucket |
| 4. Solar on the balcony | One panel, charger and battery for a week, with a resistor as the load. | Real energy per day is known |
| 5. Motors and anchor in a pool | Two motors, GPS, compass and winch on a floating board, on a rope the whole time. | It reaches a place 50 m away within 3 m, and the anchor holds. Real power and speed are entered in `design/budget.py` |
| 6. Full device in a calm pond | Someone stays next to it the whole time. Ask the owner of the water first. | It collects 10 test objects in a row and stops with a full bag |

Steps 1 and 2 are cheap and can change the design, so do them before buying the rest.

## Software that needs no hardware

| Step | What to do | Done when |
|---|---|---|
| A. Fleet backend: **done** | Simulated devices send their state to a server with alerts and a live page. Queue and database are in memory, see [BACKEND.md](BACKEND.md) | The page shows 100 live devices, and killing the intake loses no message |
| B. Fill level and moving: **done** | The page shows how full each bag is, sends a box to another place, and adds new boxes. The box itself decides whether it can go | A late or repeated order never moves a box, and every order has a result |
| C. Drift alert | The server compares the place of an anchored box with the last one | A box that drifts more than 20 m opens an alert |
| D. Real queue and database | RabbitMQ and PostgreSQL behind the two interfaces that exist now | The same tests pass, and killing the whole server loses no message |
| E. Public demo | The simulated fleet on a small rented server, with HTTPS | Anyone can open the page and crash the intake |
| F. Security checks: **done** | Every change is scanned, and the running server is attacked, see [SECURITY.md](SECURITY.md) | Holes planted on purpose stop the merge |
| G. Device test bench | The C code runs on an emulated ESP32-S3 and talks to the real queue. The emulator has no Wi-Fi and no sensors, so those stay simulated | A push that breaks the device code is stopped before anyone touches a board |
| H. Safe updates | Signed new versions go to a few boxes first | An update that makes them worse stops by itself |
| I. Engineering model: **done** | Every part with its real walls, holes and gaps, as files that SolidWorks can open, see [cad/README.md](cad/README.md) | A part that does not fit, or that nothing holds, stops the merge |

These steps do not depend on the ones above. G needs D, and H needs G. The open ones are optional.
Driving by hand could come after step 5. The motors must then stop after 2 seconds without a new command.

## Open questions

- **Waves:** the edge of the rim is only about 10 mm under water, so small waves change the flow.
- **Wildlife:** the guard and the pauses are ideas, not proven protection. Do not leave the device alone until this is checked.
- **Winter:** there is less sun, so the pump would run less.
- **Watchdog:** if the program gets stuck, nothing stops the pump or the motors yet.
- **Is moving worth it?** In a rough test on an invented lake (`design/moving_test.py`), choosing good places gave most of the gain. Moving helped when the wind kept its direction for days, and did worse than staying when it changed every 6 hours.
- **Rules on the water:** a device that drives by itself may need a permit. Ask before step 6.
- **Patents:** similar marina devices are patented in some countries. Check before selling anything.
