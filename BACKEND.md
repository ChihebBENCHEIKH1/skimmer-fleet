# Fleet backend

One page shows a whole fleet of water cleaners: where they are, how full they are and which one needs a person. It can also send one to another place.
The devices are simulated, but they run the real code from `firmware/` that controls the pump and the motors.

**Status:** it works, on one computer. The message queue and the database are classes in memory, not real servers.

![The page with 100 simulated devices](renders/fleet.png)

## Start it

You need Java 21, a C compiler and `make`.

```bash
cd backend
OPERATOR_PASSWORD=demo ./gradlew bootRun
```

Open http://127.0.0.1:8080. Everyone can look. To change something, log in as `operator` with the password from the command. Stop it with Ctrl+C. Nothing is kept after that.

For 1,000 devices, add `--args='--fleet.devices=1000'`. The page is drawn for about 100, so with 1,000 the marks overlap.

## How it fits together

```mermaid
flowchart LR
  sim[Simulator in C<br/>up to 1,000 devices] -- lines of text --> mq[Message queue<br/>in memory]
  subgraph service [Kotlin service]
    mq --> intake[Intake] --> store[(Store<br/>in memory)]
    timer[Offline check<br/>every second] --> store
    api[API] --> store
    api --> orders[Orders] --> store
  end
  api -- live updates --> page[Web page]
  page -- clicks --> api
  orders -- go, stop --> sim
```

| Job | Choice | Why |
|---|---|---|
| Server | Kotlin, Java 21, Spring Boot 4.2 | The most used by Kotlin backend developers, and new next to Ktor |
| Simulated devices | C | They run the same `pump_control.c` and `move_control.c` as the real device |
| Page | Plain HTML, CSS and JavaScript | One page needs no framework and no build |
| Live updates | Server-sent events | They only go from server to page. A click is a normal request |
| Measurements | Micrometer, in Prometheus format | Standard with Spring Boot |

Time runs 60 times faster than real time, so a full day passes in 24 minutes.

**Why not Rust or Go?** At 1,000 devices this server uses less than a third of one processor core, so a faster language would change nothing a user can see. Kotlin fits the jobs this project is meant for. On the device, C fits the camera driver and Espressif's tools. Rust would be the better choice for a new part that reads untrusted data on the device.

## What is real and what is replaced

| Part | Now | In a real system | To change it |
|---|---|---|---|
| Message queue | `InMemoryMessageQueue` | RabbitMQ with MQTT | Write one class for `MessageQueue`, use it in `FleetConfiguration.queue()` |
| Database | `InMemoryFleetStore` | PostgreSQL | Write one class for `FleetStore`, use it in `FleetConfiguration.store()` |
| Connection of the devices | The server starts the C program, reads its output and writes the orders to its input | Each device connects over MQTT with its own login | Write one class for `DeviceLink`. Comes with RabbitMQ |

Both classes follow the rules of the real thing, so the code around them already handles the hard cases:

- **Queue:** a message leaves it only after it is confirmed. If the reader dies, its messages come back. A message that fails 5 times is put aside.
- **Store:** each function is one transaction. A message is saved once, however often it arrives. A device has at most one open alert of each kind.

## Messages from a device

Every 30 seconds, and at once when the pump state or the answer to an order changes, on the topic `devices/<id>/telemetry`:

```json
{"boot": "7f3a", "seq": 1042, "measured_at": 1798000000000,
 "state": "RUNNING", "level_mm": 450, "current_ma": 2500, "battery_mv": 13200, "trash_pictures": 2,
 "x_m": 120, "y_m": -300, "order": 5, "order_result": "ARRIVED"}
```

`boot` changes at each restart and `seq` counts up, so together with the device and the time they identify a message.

| Problem | What happens |
|---|---|
| Same message twice | The second one is skipped |
| Old message arrives late | Goes into the history, but does not change the current state |
| Two messages of one device close together | One worker handles them in the order they came |
| Intake down | Messages wait in the queue |
| Device loses its connection | It keeps its last 100 messages and sends them later |
| Unreadable message, unknown device, or a time in the future | Put aside, so it does not block the others |
| A number never arrives | Counted as missing, and shown on the page |

## Orders to a device

A person says where to go, and the device drives there by itself. The order goes to the topic `devices/<id>/commands` as one line: number, time until it is valid, and what to do.

```
5 1798000060000 GO 120 -300
6 1798000060000 STOP
```

The server writes the order down **before** it sends it. If it dies in between, the order is on record and simply gets no answer.
The device has the last word, because only it knows its battery and its place:

| Result | Meaning |
|---|---|
| `MOVING`, `ARRIVED`, `STOPPED` | It obeys, it is there, it stopped because someone said so |
| `EXPIRED` | The order came more than 2 minutes after it was sent, so it did not move |
| `LOW_BATTERY` | Under 12.2 V before the start, or under 12.0 V on the way |
| `NO_POSITION`, `GAVE_UP` | It lost its position for 10 seconds, or it was on the way for an hour |
| `REPLACED` | A newer order came first |

| Problem | What happens |
|---|---|
| Same order twice, or an older one after a newer one | The device ignores it, because the number is not higher |
| Device is offline | The order waits. When it arrives too late, the device says so and stays |
| An order to stop arrives late | It still stops. Stopping is always safe |
| The answer is lost | Every message repeats the last answer, so the next one brings it |
| A place on land | The server refuses it |

**A new box** gets its number from the server, starts at the chosen place and sends its first message at once.

## How full the bag is

There is no sensor for this. A fuller bag slows the water, so the level in the bin drops while the pump runs: 460 mm with an empty bag, 380 mm when the bag is full. The server turns this into a percentage and lists the fullest boxes first.

- It needs two messages in a row with the pump running, so one strange reading changes nothing.
- It moves in steps of 10 and stops at 90 %. Only the device's own "bag full" makes it 100 %.
- After someone empties the bag and presses reset, it is 0 %. A restart keeps the last value.
- If someone empties a bag that was not full, the old value stays until the pump runs again.
- On a real device, the level sensor must be calibrated first.

## Alerts

| Alert | Opens | Closes |
|---|---|---|
| Bag full, pump jammed, no water, sensor broken, low battery | The device reports that state | The device reports another state |
| No connection | Nothing heard for 90 seconds | Next message |

An operator can accept an alert to say "I am on it".
Silence does not count while the intake is down, or every restart would report the whole fleet as offline.

## API

| Call | Who |
|---|---|
| `GET /api/devices`, `GET /api/devices/{id}` | Everyone |
| `GET /api/devices/{id}/history?from=&to=` | Everyone. The last 24 hours, at most 300 points |
| `GET /api/alerts?open=true` | Everyone |
| `GET /api/devices/{id}/orders` | Everyone. The newest first |
| `GET /api/numbers`, `GET /api/live` | Everyone |
| `POST /api/devices` | Operator. Adds a box: `{"xMetres": 50, "yMetres": 60}`. At most 1,000 |
| `POST /api/devices/{id}/orders` | Operator. `{"kind": "GO", "place": {"xMetres": 120, "yMetres": -300}}`, or the kind `PIER` or `STOP` without a place |
| `POST /api/alerts/{id}/accept` | Operator |
| `POST /api/demo/crash` | Operator. Kills the intake for 5 seconds |
| `POST /api/demo/cut/{id}` | Operator. Cuts the connection of one device for 10 minutes on the lake |

The server only accepts connections from the same computer. The password comes from the environment, never from the code.
After 5 wrong passwords, an address has to wait one minute (status 429). [SECURITY.md](SECURITY.md) has the rest.

[api.yaml](backend/api.yaml) describes the same calls in the OpenAPI format. A test fails when it does not match the server.

## Measured

| | 100 devices | 1,000 devices |
|---|---|---|
| Messages saved each second | 205 | 2,057 |
| Most messages waiting | 6 | 58 |
| Processor cores used | 0.15 | 0.17 |
| Memory | 323 MB | 481 MB |
| Slowest answer of `/api/numbers` | 18 ms | 21 ms |
| Messages missing or refused | 0 | 0 |

Then the intake was killed for 5 seconds, three times with 100 devices and twice with 1,000:

| | 100 devices | 1,000 devices |
|---|---|---|
| Messages piled up | 1,022 to 1,055 | 10,307 to 10,342 |
| Back to normal after the restart | under 0.1 s | under 0.1 s |
| Messages missing | 0 | 0 |

Last, every device got an order to go to a random place, and the intake was killed while they were on their way:

| | 100 devices | 1,000 devices |
|---|---|---|
| Orders sent | 100 | 1,000 |
| Arrived | 99 | 1,000 |
| Came too late, because the device was offline | 1 | 0 |
| Orders without a result | 0 | 0 |

Measured on 22 December 2026 on a laptop (Intel i7-13700H, limited to 28 W) with other programs running. Devices, server and measuring script shared it.

**What these numbers do not say:** nothing goes over a network or to a disk, so a real queue and database will be slower. The crash stops the part that saves messages, not the whole program: after a full restart, everything in memory is gone.

## Tests

```bash
make -C firmware test           # pump, motors and vision
make -C simulator test          # three days of 60 devices
cd backend && ./gradlew test    # 78 tests
```

The biggest one starts the real C program with 100 devices for 12 simulated hours and crashes the intake again and again. All of its more than 140,000 messages must be in the store exactly once.

**A bug that only the running system showed:** a device that was offline first sends the messages it stored. The "no connection" alert was closed with the time of the oldest one, so it ended before it began. Each alert now has its own time, and a test covers it.

**A bug that only GitHub's computers showed:** the same tests passed once and failed the next time. Two workers saved messages side by side, so a newer message could be saved before an older one, and the older one no longer opened its alert.
No message was lost, so every count looked right. But with 100 devices and one short problem on each, a crash lost 27 of the 100 alerts on average, and 92 at worst. Now one worker does the job at the same speed, and a test makes the first message slow on purpose.

## Known limits

- **Everything is in memory.** A restart starts from zero.
- **Database down for long:** a message is tried 5 times within a few seconds and then put aside. A real system should stop reading and wait.
- **A message that has to be tried again** can be handled after a newer one of the same device. It is in the history, but opens no alert.
- **One worker saves everything.** To use more, the queue must give each device to only one of them. RabbitMQ can do this with a consistent hash exchange.
- **No login for each device** until MQTT is used.
- **Calm water only.** The simulated lake has no wind and no current, so nothing drifts and every trip takes the shortest way.
- **Boxes ignore each other.** Several can lie on the same spot at the pier.
- **The battery is simpler than a real one.** [DESIGN.md](DESIGN.md) says why its voltage is only a rough gauge.
- **The drawing of one box** shows the anchor under a side float, so that you can see it. It really hangs under the camera float.
- **One copy of the server.** Two copies need the real queue and database.

## Ideas for later

- **Drift alert:** an anchored box that is no longer where it was needs a person.
- **Driving by hand,** only from close by. The motors then stop after 2 seconds without a new command.
- **Choosing places by itself?** Not yet. [PLAN.md](PLAN.md) has the rough test behind this.

## Later: a real queue and database

- RabbitMQ with its MQTT plugin and PostgreSQL, tested with Testcontainers. This needs Docker, on this computer or on GitHub.
- One table row for each message, unique on device, `boot`, `seq` and time. 100 devices make about 290,000 rows a day, so one partition a day and hourly averages for older data.
- First thing to try: 1,000 connections from one C program, and one topic for each login.

## Left out on purpose

User sign-up, mobile app, Kafka, Kubernetes, microservices, and machine learning on the server.

## Not online

There is no live demo. It would need a small rented server.
