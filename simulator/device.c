#include "device.h"

#include <math.h>
#include <stdio.h>
#include <stdlib.h>

/* The device itself: same values as design/budget.py */
#define BATTERY_WH        128.0
#define EMPTY_MV          11500     /* the voltage falls in a straight line, which is simpler than a real battery */
#define FULL_MV           13600
#define PUMP_W            30.0
#define BOARD_W           0.4
#define SOLAR_WH_PER_DAY  99.0
#define MOTORS_W          14.0      /* both on full power */
#define METRES_PER_S      0.3
#define TURN_DEG_PER_S    20.0      /* one motor forwards and one backwards, on full power */

/* The world around it: guesses that make a lively fleet */
#define HOUR_S            3600u
#define DAY_S             (24u * HOUR_S)
#define MESSAGE_EVERY_S   30u
#define PICTURE_EVERY_S   15u
#define TRASH_EVERY_S     (25u * 60u)      /* average, by day */
#define BAG_FULL_AFTER_S  (200.0 * 60.0)   /* of pumping */
#define JAM_EVERY_S       (40u * HOUR_S)   /* of pumping */
#define SENSOR_EVERY_S    (2000u * HOUR_S)
#define OFFLINE_EVERY_S   (30u * HOUR_S)
#define RESTART_EVERY_S   (100u * HOUR_S)
#define PIER_NEAR_M       30.0
#define PIER_VISIT_S      300u             /* how often someone looks at the devices there */

static const double PI = 3.14159265358979;

static uint32_t next_random(device_t *device)
{
    device->random ^= device->random << 13;
    device->random ^= device->random >> 17;
    device->random ^= device->random << 5;
    return device->random;
}

static uint32_t between(device_t *device, uint32_t low, uint32_t high)
{
    return low + next_random(device) % (high - low + 1);
}

static bool once_every(device_t *device, uint32_t seconds)
{
    return next_random(device) % seconds == 0;
}

void device_restart(device_t *device)
{
    device->boot = next_random(device) & 0xffff;
    device->seq = 0;
    device->has_last = false;
    pump_init(&device->pump, (uint32_t)device->now_ms);
}

void device_init(device_t *device, int number, int x_m, int y_m, uint64_t start_ms, uint32_t seed)
{
    *device = (device_t){.number = number, .x_m = x_m, .y_m = y_m, .now_ms = start_ms,
                         .random = seed * 2654435761u | 1u};
    device->battery_wh = BATTERY_WH * between(device, 50, 100) / 100;
    device->clear_sky = between(device, 20, 140) / 100.0;
    device->bag = between(device, 0, 80) / 100.0;
    device_restart(device);
}

void device_renew(device_t *device)
{
    device->bag = 0;
    device->battery_wh = BATTERY_WH;
}

/* Part of the day's sun that arrives in this second: none from 18:00 to 06:00. */
static double sunlight(uint32_t second_of_day)
{
    double height = sin(2 * PI * ((double)second_of_day / DAY_S - 0.25));
    return height > 0 ? height * PI / DAY_S : 0;
}

static void change_world(device_t *device, uint32_t second, bool daylight)
{
    bool pumping = device->pump.state == PUMP_RUNNING;

    if (second == 0) {
        device->clear_sky = between(device, 20, 140) / 100.0;
    }
    if (device->trash_left_s > 0) {
        device->trash_left_s--;
    } else if (daylight && once_every(device, TRASH_EVERY_S)) {
        device->trash_left_s = between(device, 120, 600);
    }
    if (second % PICTURE_EVERY_S == 0) {
        /* The camera has no light of its own, so it sees nothing at night. */
        device->trash_pictures = daylight && device->trash_left_s > 0 ? device->trash_pictures + 1 : 0;
    }
    if (pumping) {
        device->bag = fmin(1.0, device->bag + 1 / BAG_FULL_AFTER_S);
        device->jammed = device->jammed || once_every(device, JAM_EVERY_S);
    }
    device->sensor_broken = device->sensor_broken || once_every(device, SENSOR_EVERY_S);
}

static void look_after(device_t *device)
{
    device->bag = 0;
    device->jammed = false;
    device->sensor_broken = false;
    device->repair_in_s = 0;
    if (device->pump.state >= PUMP_BAG_FULL) {
        pump_reset(&device->pump, (uint32_t)device->now_ms);
    }
}

/* Someone comes by one to four hours after the device has stopped, or soon when it is at the pier. */
static void repair(device_t *device)
{
    bool at_pier = device->move.result != MOVE_MOVING
        && hypot(device->x_m - PIER_X_M, device->y_m - PIER_Y_M) <= PIER_NEAR_M;
    device->at_pier_s = at_pier ? device->at_pier_s + 1 : 0;

    if (at_pier && device->at_pier_s % PIER_VISIT_S == 0) {
        look_after(device);
    } else if (device->pump.state < PUMP_BAG_FULL) {
        return;
    } else if (device->repair_in_s == 0) {
        device->repair_in_s = between(device, HOUR_S, 4 * HOUR_S);
    } else if (--device->repair_in_s == 0) {
        look_after(device);
    }
}

static message_t measure(const device_t *device)
{
    bool pumping = device->pump.state == PUMP_RUNNING;
    message_t now = {
        .boot = device->boot,
        .seq = device->seq + 1,
        .measured_ms = device->now_ms,
        .state = device->pump.state,
        .level_mm = pumping ? 460 - (int32_t)lround(90 * device->bag) : 510,
        .current_ma = !pumping ? 0 : device->jammed ? 7000 : 2500,
        .battery_mv = EMPTY_MV + (int32_t)lround((FULL_MV - EMPTY_MV) * device->battery_wh / BATTERY_WH),
        .trash_pictures = device->trash_pictures,
        .x_m = (int32_t)lround(device->x_m),
        .y_m = (int32_t)lround(device->y_m),
        .order = device->move.order.number,
        .order_result = device->move.result,
    };
    return now;
}

/* The bag slows the water down, so a full bag shows as a low level while pumping. */
static void run_pump(device_t *device)
{
    message_t now = measure(device);
    pump_inputs_t in = {
        .now_ms = (uint32_t)device->now_ms,
        .sensors_ok = !device->sensor_broken,
        .camera_ok = true,
        .moving = device->move.result == MOVE_MOVING,
        .trash_pictures = now.trash_pictures,
        .level_mm = now.level_mm,
        .current_ma = now.current_ma,
        .battery_mv = now.battery_mv,
    };
    pump_update(&device->pump, &in);
}

static move_inputs_t move_inputs(const device_t *device)
{
    return (move_inputs_t){
        .now_ms = device->now_ms,
        .position_ok = true,
        .x_m = (float)device->x_m,
        .y_m = (float)device->y_m,
        .heading_deg = (float)device->heading_deg,
        .battery_mv = measure(device).battery_mv,
    };
}

/* Calm water: there is no wind or current here. */
static void run_motors(device_t *device)
{
    move_inputs_t in = move_inputs(device);
    move_outputs_t out = move_update(&device->move, &in);
    double metres = METRES_PER_S * (out.left + out.right) / 200, radians = device->heading_deg * PI / 180;

    device->x_m += metres * sin(radians);
    device->y_m += metres * cos(radians);
    device->heading_deg = fmod(device->heading_deg + TURN_DEG_PER_S * (out.left - out.right) / 200 + 360, 360);
    device->motor_share = (abs(out.left) + abs(out.right)) / 200.0;
}

static void use_energy(device_t *device, uint32_t second)
{
    double used = (BOARD_W + (device->pump.state == PUMP_RUNNING ? PUMP_W : 0) + MOTORS_W * device->motor_share) / HOUR_S;
    double made = SOLAR_WH_PER_DAY * device->clear_sky * sunlight(second);
    device->battery_wh = fmax(0, fmin(BATTERY_WH, device->battery_wh + made - used));
}

static void store(device_t *device, const message_t *message)
{
    if (device->stored_count == STORED_MAX) {
        for (int i = 1; i < STORED_MAX; i++) {
            device->stored[i - 1] = device->stored[i];
        }
        device->stored_count--;
    }
    device->stored[device->stored_count++] = *message;
}

static void obey(device_t *device, const order_t *order)
{
    move_inputs_t in = move_inputs(device);
    move_order(&device->move, order, &in);
}

/* While the device is away the broker keeps its orders, but only the newest ones. */
void device_order(device_t *device, const order_t *order)
{
    if (device->offline_left_s == 0) {
        obey(device, order);
        return;
    }
    if (device->order_count == ORDERS_MAX) {
        for (int i = 1; i < ORDERS_MAX; i++) {
            device->orders[i - 1] = device->orders[i];
        }
        device->order_count--;
    }
    device->orders[device->order_count++] = *order;
}

/* The device cannot know whether its last message before the loss arrived, so it repeats it. */
static void reconnect(device_t *device, send_fn send, void *context)
{
    if (device->has_last) {
        send(context, device->number, &device->last);
    }
    for (int i = 0; i < device->stored_count; i++) {
        send(context, device->number, &device->stored[i]);
        device->last = device->stored[i];
        device->has_last = true;
    }
    device->stored_count = 0;
    for (int i = 0; i < device->order_count; i++) {
        obey(device, &device->orders[i]);
    }
    device->order_count = 0;
}

void device_step(device_t *device, send_fn send, void *context)
{
    device->now_ms += 1000;
    uint32_t second = (uint32_t)(device->now_ms / 1000 % DAY_S);
    pump_state_t before = device->pump.state;

    change_world(device, second, sunlight(second) > 0);
    repair(device);
    run_motors(device);
    run_pump(device);
    use_energy(device, second);

    bool was_offline = device->offline_left_s > 0;
    message_t message = measure(device);
    bool news = device->seq == 0 || device->pump.state != before || message.order != device->told_order
        || message.order_result != device->told_result;
    if (news || second % MESSAGE_EVERY_S == (uint32_t)device->number % MESSAGE_EVERY_S) {
        device->seq = message.seq;
        device->told_order = message.order;
        device->told_result = message.order_result;
        if (was_offline) {
            store(device, &message);
        } else {
            send(context, device->number, &message);
            device->last = message;
            device->has_last = true;
        }
    }

    if (was_offline) {
        if (--device->offline_left_s == 0) {
            reconnect(device, send, context);
        }
    } else if (once_every(device, OFFLINE_EVERY_S)) {
        device->offline_left_s = between(device, 120, 1200);
    } else if (once_every(device, RESTART_EVERY_S)) {
        device_restart(device);
    }
}

static const char *state_name(pump_state_t state)
{
    switch (state) {
    case PUMP_WAITING: return "WAITING";
    case PUMP_RUNNING: return "RUNNING";
    case PUMP_RESTING: return "RESTING";
    case PUMP_LOW_BATTERY: return "LOW_BATTERY";
    case PUMP_BAG_FULL: return "BAG_FULL";
    case PUMP_DRY: return "DRY";
    case PUMP_JAMMED: return "JAMMED";
    case PUMP_SENSOR_FAULT: return "SENSOR_FAULT";
    }
    return "UNKNOWN";
}

static const char *result_name(move_result_t result)
{
    switch (result) {
    case MOVE_NONE: return "NONE";
    case MOVE_MOVING: return "MOVING";
    case MOVE_ARRIVED: return "ARRIVED";
    case MOVE_STOPPED: return "STOPPED";
    case MOVE_EXPIRED: return "EXPIRED";
    case MOVE_LOW_BATTERY: return "LOW_BATTERY";
    case MOVE_NO_POSITION: return "NO_POSITION";
    case MOVE_GAVE_UP: return "GAVE_UP";
    }
    return "UNKNOWN";
}

int device_format(char *text, size_t size, int number, const message_t *message)
{
    return snprintf(text, size,
                    "devices/wc-%04d/telemetry {\"boot\":\"%04x\",\"seq\":%u,\"measured_at\":%llu,"
                    "\"state\":\"%s\",\"level_mm\":%d,\"current_ma\":%d,\"battery_mv\":%d,\"trash_pictures\":%u,"
                    "\"x_m\":%d,\"y_m\":%d,\"order\":%u,\"order_result\":\"%s\"}",
                    number, (unsigned)message->boot, (unsigned)message->seq, (unsigned long long)message->measured_ms,
                    state_name(message->state), (int)message->level_mm, (int)message->current_ma,
                    (int)message->battery_mv, (unsigned)message->trash_pictures,
                    (int)message->x_m, (int)message->y_m, (unsigned)message->order, result_name(message->order_result));
}
