#include "move_control.h"

#include <math.h>
#include <stdio.h>
#include <string.h>

#define START_MS 1798000000000u

static int failures;
#define CHECK(cond) \
    do { if (!(cond)) { printf("FAIL line %d: %s\n", __LINE__, #cond); failures++; } } while (0)

static move_t move;
static move_inputs_t in;
static move_outputs_t out;
static float drift_x, drift_y;   /* wind and current, in metres per second */

/* A simple boat: 0.3 m/s with both motors on, turning when they differ. */
static void run_for(uint32_t seconds)
{
    for (uint32_t i = 0; i < seconds * 10; i++) {
        in.now_ms += 100;
        out = move_update(&move, &in);
        float speed = 0.3f * (float)(out.left + out.right) / 200, radians = in.heading_deg * 0.0174533f;
        in.x_m += (speed * sinf(radians) + (out.anchor_up ? drift_x : 0)) / 10;
        in.y_m += (speed * cosf(radians) + (out.anchor_up ? drift_y : 0)) / 10;
        in.heading_deg = fmodf(in.heading_deg + 20 * (float)(out.left - out.right) / 200 / 10 + 360, 360);
    }
}

static void start(void)
{
    in = (move_inputs_t){.now_ms = START_MS, .position_ok = true, .battery_mv = 13200};
    drift_x = drift_y = 0;
    move_init(&move);
    out = move_update(&move, &in);
}

static void order(uint32_t number, order_kind_t kind, int32_t x_m, int32_t y_m)
{
    order_t next = {.number = number, .expires_ms = in.now_ms + 120000, .kind = kind, .x_m = x_m, .y_m = y_m};
    move_order(&move, &next, &in);
}

static bool still(void) { return out.left == 0 && out.right == 0 && !out.anchor_up; }
static float distance_to(float x, float y) { return hypotf(in.x_m - x, in.y_m - y); }

static void test_reads_orders(void)
{
    order_t read = {0};
    CHECK(order_read("5 1798000060000 GO 120 -300", &read));
    CHECK(read.number == 5 && read.expires_ms == 1798000060000 && read.kind == ORDER_GO);
    CHECK(read.x_m == 120 && read.y_m == -300);
    CHECK(order_read("6 1798000060000 STOP", &read) && read.number == 6 && read.kind == ORDER_STOP);

    const char *wrong[] = {"", "5", "5 1798000060000", "5 1798000060000 DANCE", "5 1798000060000 GO", "5 1798000060000 GO 120",
                           "5 1798000060000 GO 120 -300 7", "5 1798000060000 GO 120 x", "5 1798000060000 STOP now",
                           "0 1798000060000 STOP", "-1 1798000060000 STOP", "99999999999999999999999 1798000060000 STOP",
                           "5 -1 STOP", "5 1798000060000 GO 99999999999 0", "5 1798000060000 GO120 -300", "go to 5"};
    for (size_t i = 0; i < sizeof wrong / sizeof *wrong; i++) {
        order_t untouched = {.number = 42};
        if (order_read(wrong[i], &untouched) || untouched.number != 42) {
            printf("FAIL accepted: \"%s\"\n", wrong[i]);
            failures++;
        }
    }
}

static void test_goes_there_and_stays(void)
{
    const int32_t places[][2] = {{0, 100}, {100, 0}, {0, -100}, {-100, 0}, {60, 60}, {-3, 4}};
    for (size_t i = 0; i < sizeof places / sizeof *places; i++) {
        start();
        run_for(5);
        CHECK(still() && move.result == MOVE_NONE);
        order(1, ORDER_GO, places[i][0], places[i][1]);
        run_for(19);
        CHECK(move.result == MOVE_MOVING && out.anchor_up);
        CHECK(out.left == 0 && out.right == 0);   /* the anchor comes up first */
        run_for(481);
        CHECK(move.result == MOVE_ARRIVED);
        run_for(1);
        CHECK(still() && distance_to((float)places[i][0], (float)places[i][1]) <= 3.1f);
    }
}

static void test_arrives_with_wind_from_the_side(void)
{
    start();
    drift_x = 0.1f;
    order(1, ORDER_GO, 0, 200);
    run_for(1200);
    CHECK(move.result == MOVE_ARRIVED && distance_to(0, 200) <= 3.1f);
}

static void test_stop_and_change_of_mind(void)
{
    start();
    order(1, ORDER_GO, 0, 100);
    run_for(120);
    order(2, ORDER_GO, 0, -50);   /* already under way: no waiting for the anchor */
    run_for(1);
    CHECK(move.result == MOVE_MOVING && move.order.number == 2 && (out.left != 0 || out.right != 0));
    order(3, ORDER_STOP, 0, 0);
    run_for(1);
    CHECK(still() && move.result == MOVE_STOPPED && move.order.number == 3);
}

static void test_ignores_repeats_and_late_orders(void)
{
    start();
    order(7, ORDER_GO, 0, 5);
    run_for(100);
    CHECK(move.result == MOVE_ARRIVED);
    order(7, ORDER_GO, 0, 100);   /* the same one again */
    order(6, ORDER_GO, 0, 100);   /* an older one */
    run_for(1);
    CHECK(still() && move.result == MOVE_ARRIVED && move.order.number == 7);

    order_t late = {.number = 8, .expires_ms = in.now_ms - 1, .kind = ORDER_GO, .x_m = 0, .y_m = 100};
    move_order(&move, &late, &in);
    run_for(1);
    CHECK(still() && move.result == MOVE_EXPIRED && move.order.number == 8);

    order(9, ORDER_GO, 0, 100);
    run_for(60);
    late.number = 10;   /* nobody wants the old place any more, so it does not carry on either */
    move_order(&move, &late, &in);
    run_for(1);
    CHECK(still() && move.result == MOVE_EXPIRED);

    order(11, ORDER_GO, 0, 100);
    run_for(60);
    late.number = 12;
    late.kind = ORDER_STOP;   /* a late stop still stops */
    move_order(&move, &late, &in);
    run_for(1);
    CHECK(still() && move.result == MOVE_STOPPED);
}

static void test_battery(void)
{
    start();
    in.battery_mv = 12199;
    order(1, ORDER_GO, 0, 100);
    run_for(1);
    CHECK(still() && move.result == MOVE_LOW_BATTERY);

    in.battery_mv = 12200;
    order(2, ORDER_GO, 0, 100);
    run_for(60);
    in.battery_mv = 12000;   /* moving uses some of it */
    run_for(1);
    CHECK(move.result == MOVE_MOVING);
    in.battery_mv = 11999;
    run_for(1);
    CHECK(still() && move.result == MOVE_LOW_BATTERY);
    in.battery_mv = 13200;
    run_for(60);
    CHECK(still());          /* it does not start again by itself */
}

static void test_lost_position(void)
{
    start();
    order(1, ORDER_GO, 0, 100);
    run_for(60);
    in.position_ok = false;
    run_for(9);
    CHECK(out.left == 0 && out.right == 0 && move.result == MOVE_MOVING);
    in.position_ok = true;
    run_for(1);
    CHECK(out.left > 0 && move.result == MOVE_MOVING);
    in.position_ok = false;
    run_for(11);
    CHECK(still() && move.result == MOVE_NO_POSITION);

    order(2, ORDER_GO, 0, 100);
    run_for(11);
    CHECK(still() && move.result == MOVE_NO_POSITION);
}

static void test_gives_up_when_something_holds_it(void)
{
    start();
    order(1, ORDER_GO, 0, 100);
    for (int i = 0; i < 3601; i++) {
        run_for(1);
        in.x_m = in.y_m = 0;
    }
    CHECK(still() && move.result == MOVE_GAVE_UP);
}

int main(void)
{
    test_reads_orders();
    test_goes_there_and_stays();
    test_arrives_with_wind_from_the_side();
    test_stop_and_change_of_mind();
    test_ignores_repeats_and_late_orders();
    test_battery();
    test_lost_position();
    test_gives_up_when_something_holds_it();
    if (failures == 0) {
        printf("All move control tests passed\n");
    }
    return failures != 0;
}
