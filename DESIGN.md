# Engineering design (conception)

How the floating water cleaner is meant to work, how big each part is, and how each requirement is checked.
It is a concept: the numbers are calculated or tested on a computer, not measured in water.

![Side section and top view](design/drawing.svg)

## Requirements

| # | The device must | How it is checked | Result |
|---|---|---|---|
| 1 | Run on solar power alone from spring to autumn | `design/budget.py` | 99 Wh in, 92 Wh used per day |
| 2 | Last a day without sun | `design/budget.py` | 1.1 days |
| 3 | Float with its floats at most half under water | `design/budget.py` | Carries 7.3 kg, weighs about 7.1 kg with the anchor up |
| 4 | Keep the edge of its rim just under water while the level inside drops | `design/budget.py`, `cad/check.py` | 8 to 20 mm under water. Needs 82 mm of travel, has 145 mm |
| 5 | Pump only when there is trash to collect | C tests | Passes |
| 6 | Stop by itself: bag full, no water, jam, low battery, broken sensor | C tests | Passes |
| 7 | See floating trash and ignore leaves and foam | Test images made in Blender | Catches 64 % of pictures with trash, 1.6 % false alarms |
| 8 | Give the same answer in C as the trained model | C tests | Passes, difference under 0.001 |
| 9 | Let small animals escape | Not checked | 2 min pause after 10 min of pumping, 117 mm between posts |
| 10 | Stay where it is without using energy | `design/budget.py` | An anchor holds it in wind up to about 34 km/h |
| 11 | Reach any place on the lake in one trip | `design/budget.py` | 800 m in 44 min, in calm water |
| 12 | Never carry out a late, repeated or unsafe order | C tests | Passes |
| 13 | Be possible to build: parts fit, nothing is loose, printed parts fit a home printer | `cad/check.py` | Passes, 68 pieces. Nothing has been built yet |

Requirements 1 to 4, 10 and 11 depend on assumed values such as pump power, part weights and how well the anchor holds. They are listed at the top of `design/budget.py`.

## How the parts work together

```mermaid
flowchart LR
  sun([Sun]) --> panels[3 solar panels<br/>40 W]
  panels --> charger[Solar charger]
  charger --> battery[2 batteries<br/>128 Wh]
  battery --> pump[Pump]
  battery --> board[ESP32-S3 board]
  camera[Camera] --> vision[vision.c<br/>is there trash?]
  sensors[Water level<br/>current, voltage] --> control[pump_control.c<br/>may the pump run?]
  vision --> control
  control --> pump
  server([Server]) <--> modem[Mobile modem] <--> move
  gps[GPS and compass] --> move[move_control.c<br/>may it go there?]
  move --> motors[2 motors<br/>and anchor winch]
  battery --> motors
  move -- moving --> control
  subgraph board2 [On the ESP32-S3]
    vision
    control
    move
  end
```

The camera can only **ask** for the pump. `pump_control.c` checks every safety limit first and has the last word.
The server can only **ask** for a move. `move_control.c` decides in the same way.

## When the pump runs

```mermaid
stateDiagram-v2
  direction LR
  [*] --> Waiting
  Waiting --> Running: trash in 2 pictures
  Running --> Waiting: none for 1 min
  Running --> Resting: 10 min on
  Resting --> Waiting: 2 min off
  Running --> LowBattery: under 12.0 V
  LowBattery --> Waiting: above 13.1 V
  Running --> Stopped: bag full, no water, jam
  Stopped --> Waiting: person resets it
```

- **Two pictures in a row:** one picture can be a mistake, so it does not start the pump. Once the pump runs, one is enough to keep it going.
- **Broken sensor:** goes to `Stopped` from every state.
- **Low battery while waiting:** also goes to `LowBattery`.
- **While the device moves:** the pump stays off.
- **Broken camera:** the pump runs 3 minutes after each 30 minutes of waiting.

In the code, `Stopped` is four separate states, so the device can say what is wrong.

## How it sees trash

1. The camera takes a 96 × 96 picture.
2. A small neural network (17,589 numbers, 70 KB) scores a 12 × 12 grid over the picture.
3. Cells over the bin opening are ignored. Otherwise trash already in the bag would keep the pump running.
4. If any other cell scores above the threshold in two pictures in a row, the pump is asked to run.

**Why it is strict:** a false alarm runs the pump for nothing. If the leaf that caused it stays in view, so does the false alarm. The solar panels can only afford 2.7 % of these (`design/budget.py`), so the threshold is set for at most 1 % on the tuning pictures. On new pictures it is 1.6 %. The price is that it misses more trash per picture. Trash that stays in view gets another chance in the next picture.

It needs about 4.2 million multiplications per picture and 216 KB of working memory, so the board needs PSRAM.
Its speed on an ESP32-S3 has not been measured. The design needs only a few pictures a minute.

## Moving and staying in place

A person says where the device should go, and it drives there by itself. The rules are in `firmware/move_control.c`:

```mermaid
stateDiagram-v2
  direction LR
  [*] --> Anchored
  Anchored --> AnchorUp: order to go
  AnchorUp --> Driving: after 20 s
  Driving --> Anchored: within 3 m, or told to stop
  Driving --> Anchored: battery, position or time runs out
```

| Rule | Limit | Why |
|---|---|---|
| The order is too late | 2 min after it was sent | Nobody wants it any more. An order to stop is always obeyed |
| The order is a repeat, or older than the last one | By its number | A message can arrive twice |
| Battery too low to start | Under 12.2 V | It must still arrive |
| Battery too low to go on | Under 12.0 V | The same limit as the pump |
| Position lost | 10 s | It would drive blind |
| Too long on the way | 1 hour | Something holds it |

**Steering.** One motor sits under each battery float. Both together push it forward, one faster than the other turns it. It needs no rudder. Each propeller has a ring against weed, fish and fingers.

**Why it needs an anchor.** The first version had nothing that kept it in place. By a rough estimate, a wind of 18 km/h would push it about 500 m in an hour. Holding still with the motors would take about 40 Wh a day, and the sun leaves only about 7. So a 1 kg anchor holds it, and a small winch lifts it before a trip.

- The winch sits dry in the box on the camera float. The rope runs down through the float, so the winch needs no seal under water.
- With the anchor up, the device leans about 3 degrees to that side.
- It needs about 1 m of water or more.

**How far it can go.** At 0.3 m/s, a slow walk, both motors need about 14 W. The longest trip on the simulated lake takes 11 Wh, and the battery ends at 12.03 V. That is close to the 12.0 V limit, and only counts for calm water: against wind the device may stop on the way and drop its anchor. The spare sun of a day is enough for about 520 m, so the longest trip also takes some of the next day's. This is for moving to a better place now and then, not for driving around after trash.

## Why the rim floats separately

Pumping lowers the water inside the bin. The bin then weighs less and rises, by about 0.8 cm for each cm of drop.
A rim fixed to the bin would come out of the water and stop collecting.
So the rim is a separate part that slides in the bin and follows the surface.

It is a thin plastic ring that hangs from three small foam floats:

- **Why floats that stand out of the water:** something completely under water has no height where it stops. It goes up or it sinks. The floats cross the surface, so they sink exactly as deep as the weight needs.
- **Why not one ring of foam:** that was the first design. It had about 4 kg too much lift and would have jumped out of the bin.
- **Why the ring is thin:** when the pump runs, the water inside stands lower than outside, and that pushes down on the ring. A thin wall gives it less to push on. The edge goes from 8 mm under water at the start to 20 mm with a full bag.
- **Why it has a seal:** the 3 mm gap it slides in would let in 1.3 litres a second, more than the pump moves.

The [engineering model](cad/README.md) showed all of this. The picture looked right the whole time.

## Wiring

```mermaid
flowchart LR
  p1[Panel 1] & p2[Panel 2] & p3[Panel 3] --> ch[Charger for LiFePO4<br/>5 A or more]
  ch <--> ba[Battery A + fuse] & bb[Battery B + fuse]
  ch --> sw[Main switch + 7.5 A fuse]
  sw --> meter[Current and voltage meter]
  meter --> pump[Pump 12 V]
  pump --> mos[MOSFET] --> gnd[Ground]
  sw --> buck[12 V to 5 V converter] --> esp[ESP32-S3 camera board]
  sw --> drive[3 motor drivers] --> motors[Left motor, right motor,<br/>anchor winch]
  esp -- direction and speed --> drive
  gps[GPS and compass] --> esp
  buck --> modem[Mobile modem] <--> esp
  esp -- pump on/off --> mos
  meter -- I2C --> esp
  level[Water level sensor] -- analog --> esp
  reset[Reset magnet switch] --> esp
  esp --> led[Status light]
```

- The panels are wired in parallel, so shade on one does not stop the others.
- The MOSFET needs a pull-down resistor, so the pump stays off while the board starts.
- The pump needs a diode across it to absorb the voltage spike when it stops.
- The fuse is above the 5 A jam limit, so the software reacts first and the fuse is the backup.
- The level sensor can be wrong by 5 % of its range, about 51 mm of water. That is as large as the 50 mm dry limit, so its raw value is not safe to use. Two corrections are needed: calibrate it once with the bin empty and full, then compare it before each pump start with the full level (about 510 mm), which is known because the pump is off.
- The level sensor needs 5 V and gives up to 4.9 V, too much for the ESP32. Two resistors bring it under 3.3 V.
- The winch needs a switch that says when the anchor is up. Until then the code waits a fixed 20 seconds.
- The compass goes on the camera mast, away from the motors, because their magnets disturb it.
- The reset switch works with a magnet through the box, so there is no hole to seal.

## Parts

Example parts. Check the datasheets and prices before buying.

| Part | Specification | Example |
|---|---|---|
| Solar panels | 3 flexible panels, 34 × 22 cm, about 13 W each | Made for 12 V systems |
| Charger | LiFePO4 mode, 5 A or more | Small MPPT charger |
| Batteries | 2 × 12.8 V 5 Ah LiFePO4 with protection circuit | One in each front float box |
| Pump | 12 V, 30 W, 3,000 L/h, submersible | Bilge pump |
| Board and camera | ESP32-S3 with camera and 8 MB PSRAM | OV2640 camera |
| Current and voltage meter | 0 to 8 A, 0 to 20 V, I2C | INA226 with a 10 mΩ, 1 W resistor (reads up to 8.1 A) |
| Water level sensor | 0 to 10 kPa (100 cm of water), with an air tube | MPX5010, output divided down to 3.3 V |
| Pump switch | Logic-level MOSFET, 30 V, 20 A or more | |
| Two motors | 12 V, 7 W each, waterproof, with propeller and ring | Small underwater thrusters, run slowly |
| Anchor and winch | 1 kg folding or mushroom anchor, thin rope, 12 V gear motor | |
| Motor drivers | 3 H-bridges, 12 V, forwards and backwards | |
| Position | GPS receiver with compass | As used for small drones |
| Connection | Modem for the mobile network, because Wi-Fi does not reach far on a lake | LTE-M, where it is available |
| Floats | Closed-cell foam, coated | |
| Rim | Thin plastic ring (HDPE), three foam floats, rubber seal | |
| Bin, guard, arms | Plastic bin (HDPE), aluminium tube | |
| Brackets, boxes, motor rings | 6 kinds, 17 pieces, printed in ASA, which stands sun and water | [parts.csv](cad/parts.csv) has every size |
| Bag | Reusable net | |

## What can fail

| Failure | What the device does | Still open |
|---|---|---|
| Bag full | Water inside drops under 38 cm for 5 s: stops and waits for a person | Limit must be measured |
| No water | Level under 5 cm: stops at once | Needs the level sensor corrections described under wiring |
| Rim sticks in the bin | No water flows in, so the level drops and it stops as if the bag were full | A person comes and finds an empty bag. The bathtub test must show that the ring slides freely |
| Pump jammed | Over 5 A for 0.5 s: stops | Limit depends on the pump |
| Battery low | Stops under 12.0 V, restarts above 13.1 V | |
| Level, current or battery sensor broken | Stops | Code must detect a loose wire |
| Camera broken or dirty | Runs 3 min after each 30 min of waiting | A dirty lens is not detected yet |
| Trash not seen | Stays off until it is seen in a later picture | Real photos needed |
| Night | The camera has no light, so it sees nothing and the pump stays off | Trash that arrives at night waits until morning |
| Board restarts after a stop | Forgets the stop and tries again, until the same limit stops it | The stop should be stored |
| Leaf taken for trash | One picture: nothing. Two in a row: runs until 1 min after the last one | Real photos needed: over 2.7 %, solar is not enough |
| Connection lost | Works on alone, and finishes a trip it has started | Sends its last messages later |
| Position lost while moving | Stops after 10 s and drops the anchor | |
| Battery low while moving | Stops and drops the anchor where it is | Someone must fetch it, or it waits for sun |
| Weed in a propeller | Gives up after 1 hour | The motors have no jam limit yet |
| Anchor drags or its rope breaks | Nothing yet | The server should compare its place with the last one and raise an alert |
| ESP32 program stuck | Nothing yet | Needs the ESP32 watchdog, with the pump and the motors off after a restart |

## Main choices

| Choice | Instead of | Reason |
|---|---|---|
| Small vision network | A language model (LLM) | One yes/no answer, no internet, very little power |
| ESP32-S3 | Raspberry Pi | Uses far less power, which solar has to supply |
| C on the device | Rust | The camera driver and Espressif's main tools are in C. Rust would be a good second choice |
| Two motors | One motor and a rudder | It can turn on the spot, and no rudder can jam |
| Anchor | Motors that hold it in place | Uses no energy while it stays |
| "Go to this place" | Driving by hand | It works with a slow or broken connection |
| Pump on demand | Pump always on | 92 Wh a day instead of 610 Wh |
| Thin rim on three small floats | One ring of foam | It stops at the right height, the foam ring did not |
| Engineering model in Python | SolidWorks by hand | Every change can be checked by itself, and SolidWorks reads the result |
| Three floats | Fixed to a dock | Works anywhere on calm water and resists tilting |
| Training images from Blender | Only real photos | Free, labelled automatically, and shows the camera's exact view |

## Battery voltage is only a rough gauge

The simulator lets the voltage fall in a straight line from 13.6 V full to 11.5 V empty. In that line, 12.2 V means about 33 % left.
A real LiFePO4 battery keeps almost the same voltage until it is nearly empty, so these limits would come too late.
A real device should count the current that goes in and out of the battery. The meter then has to sit at the battery, not only in front of the pump.

The order of the next steps is in [PLAN.md](PLAN.md).
