#include "device.h"

#include <math.h>
#include <stdio.h>
#include <string.h>

#define START_MS 1798000000000u   /* 23 December 2026, 04:26 UTC */
#define HOUR 3600
#define DAY (24 * HOUR)
#define MANY 20000

static int failures;
#define CHECK(ok) ((ok) ? (void)0 : (void)(failures++, printf("FAIL line %d: %s\n", __LINE__, #ok)))

typedef struct { message_t list[MANY]; int count; } inbox_t;
static inbox_t inbox;

static void receive(void *context, int number, const message_t *message)
{
    inbox_t *box = context;
    (void)number;
    if (box->count < MANY) {
        box->list[box->count] = *message;
    }
    box->count++;
}

static void run(device_t *device, int seconds)
{
    for (int i = 0; i < seconds; i++) {
        device_step(device, receive, &inbox);
    }
}

static message_t newest(void)
{
    return inbox.count > 0 ? inbox.list[inbox.count - 1] : (message_t){0};
}

static device_t new_device(uint32_t seed)
{
    device_t device;
    device_init(&device, 1, 100, -50, START_MS, seed);
    inbox.count = 0;
    return device;
}

static void test_sends_every_30_seconds(void)
{
    device_t device = new_device(7);
    run(&device, 600);
    CHECK(inbox.count >= 20);
    for (int i = 0; i < inbox.count; i++) {
        CHECK(inbox.list[i].seq == (uint32_t)i + 1);
        CHECK(inbox.list[i].boot == inbox.list[0].boot);
        CHECK(i == 0 || inbox.list[i].measured_ms - inbox.list[i - 1].measured_ms <= 30000);
    }
}

static void test_reports_a_new_state_at_once(void)
{
    device_t device = new_device(7);
    run(&device, 1);
    device.sensor_broken = true;
    inbox.count = 0;
    run(&device, 1);
    CHECK(inbox.count == 1);
    CHECK(inbox.list[0].state == PUMP_SENSOR_FAULT);
}

static void test_lost_connection_repeats_and_catches_up(void)
{
    device_t device = new_device(7);
    run(&device, 120);
    CHECK(inbox.count > 0);
    if (inbox.count == 0) {
        return;
    }
    message_t last = inbox.list[inbox.count - 1];

    device.offline_left_s = 300;
    inbox.count = 0;
    run(&device, 299);
    CHECK(inbox.count == 0);
    run(&device, 1);
    CHECK(inbox.count >= 10);
    CHECK(inbox.list[0].seq == last.seq && inbox.list[0].measured_ms == last.measured_ms);
    for (int i = 1; i < inbox.count; i++) {
        CHECK(inbox.list[i].seq == last.seq + (uint32_t)i);
    }
}

static void test_long_loss_keeps_the_newest_messages(void)
{
    device_t device = new_device(7);
    run(&device, 60);
    device.offline_left_s = 2 * HOUR;
    inbox.count = 0;
    run(&device, 2 * HOUR);
    CHECK(inbox.count == 1 + STORED_MAX);
    CHECK(inbox.count > 0 && inbox.list[inbox.count - 1].seq == device.seq);
}

static void test_three_days_look_like_the_design(void)
{
    enum { DEVICES = 60 };
    static device_t devices[DEVICES];
    bool seen[PUMP_SENSOR_FAULT + 1] = {false};
    long running = 0, low = 0;
    int restarts = 0, repairs = 0;

    for (int d = 0; d < DEVICES; d++) {
        device_init(&devices[d], d + 1, 0, 0, START_MS, 1000u + (uint32_t)d);
    }
    for (int second = 0; second < 3 * DAY; second++) {
        for (int d = 0; d < DEVICES; d++) {
            device_t *device = &devices[d];
            uint32_t boot = device->boot;
            pump_state_t before = device->pump.state;
            inbox.count = 0;
            device_step(device, receive, &inbox);
            seen[device->pump.state] = true;
            running += device->pump.state == PUMP_RUNNING;
            low += device->pump.state == PUMP_LOW_BATTERY;
            restarts += boot != device->boot;
            repairs += before >= PUMP_BAG_FULL && device->pump.state < PUMP_BAG_FULL;
            if (device->battery_wh < 0 || device->battery_wh > 128) {
                CHECK(!"battery is between empty and full");
                return;
            }
        }
    }
    double total = 3.0 * DAY * DEVICES;
    printf("Three days, %d devices: pump on %.1f %%, low battery %.1f %%, %d repairs, %d restarts\n",
           DEVICES, 100 * (double)running / total, 100 * (double)low / total, repairs, restarts);
    CHECK((double)running / total > 0.05 && (double)running / total < 0.15);
    CHECK((double)low / total < 0.15);
    CHECK(repairs > 0 && restarts > 0);
    CHECK(seen[PUMP_WAITING] && seen[PUMP_RUNNING] && seen[PUMP_RESTING] && seen[PUMP_LOW_BATTERY]);
    CHECK(seen[PUMP_BAG_FULL] && seen[PUMP_JAMMED] && seen[PUMP_SENSOR_FAULT]);
}

static order_t go(uint32_t number, const device_t *device, int32_t x_m, int32_t y_m)
{
    return (order_t){.number = number, .expires_ms = device->now_ms + 120000, .kind = ORDER_GO, .x_m = x_m, .y_m = y_m};
}

/* Healthy, connected and with a charged battery, so that only the order decides. */
static device_t ready_device(void)
{
    device_t device = new_device(7);
    run(&device, 60);
    device.battery_wh = 100;
    device.bag = 0.5;
    inbox.count = 0;
    return device;
}

static void test_goes_where_it_is_sent(void)
{
    device_t device = ready_device();
    double before = device.battery_wh;
    order_t order = go(5, &device, 100, 50);
    device_order(&device, &order);
    run(&device, 1);
    CHECK(inbox.count == 1);   /* it answers at once */
    CHECK(inbox.list[0].order == 5 && inbox.list[0].order_result == MOVE_MOVING);
    CHECK(inbox.list[0].x_m == 100 && inbox.list[0].y_m == -50);

    device.clear_sky = 0;
    device.trash_left_s = 600;
    int seconds = 0;
    while (device.move.result == MOVE_MOVING && seconds < HOUR) {
        run(&device, 1);
        CHECK(device.pump.state != PUMP_RUNNING);
        seconds++;
    }
    message_t last = newest();
    CHECK(last.order == 5 && last.order_result == MOVE_ARRIVED);
    CHECK(hypot(last.x_m - 100, last.y_m - 50) <= 4);
    CHECK(seconds > 300 && seconds < 420);   /* 100 m at 0.3 m/s, plus the anchor and the turn */
    CHECK(before - device.battery_wh > 1.0 && before - device.battery_wh < 1.8);
}

static void test_orders_wait_for_the_connection(void)
{
    device_t device = ready_device();
    device.offline_left_s = 60;
    order_t order = go(5, &device, 100, 50);
    device_order(&device, &order);
    run(&device, 59);
    CHECK(device.move.result == MOVE_NONE && inbox.count == 0);
    run(&device, 2);
    CHECK(device.move.result == MOVE_MOVING);   /* in time */

    device.offline_left_s = 300;
    order = go(6, &device, 0, 0);
    device_order(&device, &order);
    run(&device, 302);
    CHECK(device.move.result == MOVE_EXPIRED && device.move.order.number == 6);   /* too late */
    CHECK(newest().order == 6 && newest().order_result == MOVE_EXPIRED);

    device.offline_left_s = 10;
    for (uint32_t i = 0; i < 2 * ORDERS_MAX; i++) {
        order = go(7 + i, &device, 0, (int32_t)i);
        device_order(&device, &order);
    }
    run(&device, 12);
    CHECK(device.move.order.number == 6 + 2 * ORDERS_MAX);   /* the newest one is never lost */
}

static void test_people_at_the_pier_empty_the_bag(void)
{
    device_t device = new_device(7);
    device.x_m = PIER_X_M;
    device.y_m = PIER_Y_M;
    device.bag = 1;
    device.pump.state = PUMP_BAG_FULL;
    run(&device, 299);
    CHECK(device.pump.state == PUMP_BAG_FULL);
    run(&device, 2);
    CHECK(device.pump.state < PUMP_BAG_FULL && device.bag < 0.01);
}

static void test_restart_does_not_forget_the_order(void)
{
    device_t device = ready_device();
    order_t order = go(5, &device, 100, -48);
    device_order(&device, &order);
    run(&device, 60);
    CHECK(device.move.result == MOVE_ARRIVED);
    device_restart(&device);
    order.x_m = 0;
    device_order(&device, &order);
    run(&device, 1);
    CHECK(device.move.result == MOVE_ARRIVED);
}

static void test_format(void)
{
    message_t message = {.boot = 0x7f3a, .seq = 1042, .measured_ms = START_MS, .state = PUMP_BAG_FULL,
                         .level_mm = 370, .current_ma = 2500, .battery_mv = 13200, .trash_pictures = 2,
                         .x_m = 120, .y_m = -300, .order = 5, .order_result = MOVE_LOW_BATTERY};
    char text[MESSAGE_TEXT];
    device_format(text, sizeof text, 7, &message);
    CHECK(strcmp(text, "devices/wc-0007/telemetry {\"boot\":\"7f3a\",\"seq\":1042,\"measured_at\":1798000000000,"
                       "\"state\":\"BAG_FULL\",\"level_mm\":370,\"current_ma\":2500,\"battery_mv\":13200,"
                       "\"trash_pictures\":2,\"x_m\":120,\"y_m\":-300,\"order\":5,\"order_result\":\"LOW_BATTERY\"}") == 0);

    message = (message_t){.boot = 0xffff, .seq = UINT32_MAX, .measured_ms = UINT64_MAX, .state = PUMP_SENSOR_FAULT,
                          .level_mm = INT32_MIN, .current_ma = INT32_MIN, .battery_mv = INT32_MIN,
                          .trash_pictures = UINT32_MAX, .x_m = INT32_MIN, .y_m = INT32_MIN, .order = UINT32_MAX,
                          .order_result = MOVE_NO_POSITION};
    CHECK(device_format(text, sizeof text, 1000, &message) < MESSAGE_TEXT);
}

int main(void)
{
    test_sends_every_30_seconds();
    test_reports_a_new_state_at_once();
    test_lost_connection_repeats_and_catches_up();
    test_long_loss_keeps_the_newest_messages();
    test_three_days_look_like_the_design();
    test_goes_where_it_is_sent();
    test_orders_wait_for_the_connection();
    test_people_at_the_pier_empty_the_bag();
    test_restart_does_not_forget_the_order();
    test_format();
    if (failures == 0) {
        printf("All simulator tests passed\n");
    }
    return failures != 0;
}
