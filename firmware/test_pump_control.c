#include "pump_control.h"

#include <stdio.h>

static int failures;
#define CHECK(cond) \
    do { if (!(cond)) { printf("FAIL line %d: %s\n", __LINE__, #cond); failures++; } } while (0)

static pump_t pump;
static pump_inputs_t in;

/* Advance the clock in 100 ms steps, as the ESP32 loop would. */
static bool run_for(uint32_t ms)
{
    bool on = false;
    for (uint32_t t = 0; t < ms; t += 100) {
        in.now_ms += 100;
        on = pump_update(&pump, &in);
    }
    return on;
}

/* Healthy device with trash in view, so the pump is running. */
static void start(uint32_t clock)
{
    in = (pump_inputs_t){.now_ms = clock, .sensors_ok = true, .camera_ok = true, .trash_pictures = 2,
                         .level_mm = 450, .current_ma = 2500, .battery_mv = 13200};
    pump_init(&pump, clock);
    CHECK(run_for(100));
}

static void test_camera(void)
{
    start(0); /* stops 1 min after the last sighting, starts on the next one */
    in.trash_pictures = 0;
    CHECK(run_for(59900));
    CHECK(!run_for(100) && pump.state == PUMP_WAITING);
    CHECK(!run_for(3600000));
    in.trash_pictures = 1; /* one picture can be a mistake: wait for a second one */
    CHECK(!run_for(60000));
    in.trash_pictures = 2;
    CHECK(run_for(100));
    in.trash_pictures = 1; /* once running, one is enough to keep going */
    CHECK(run_for(120000));

    start(0); /* camera broken: a short run every half hour, whatever it last said */
    in.camera_ok = false;
    CHECK(run_for(179900));
    CHECK(!run_for(100) && pump.state == PUMP_WAITING);
    CHECK(!run_for(1799900));
    CHECK(run_for(100));

    start(0); /* the camera cannot restart a pump that was stopped for safety */
    in.current_ma = 8000;
    CHECK(!run_for(600) && pump.state == PUMP_JAMMED);
    in.current_ma = 2500;
    CHECK(!run_for(600000));
}

static void test_moving(void)
{
    start(0); /* the motors need the battery, and a moving device collects nothing */
    in.moving = true;
    CHECK(!run_for(100) && pump.state == PUMP_WAITING);
    CHECK(!run_for(600000));
    in.moving = false;
    CHECK(run_for(100));

    start(0); /* a broken camera does not start the pump on the way either */
    in.camera_ok = false;
    in.moving = true;
    CHECK(!run_for(2400000));

    start(0); /* moving hides no problem */
    in.level_mm = 20;
    in.moving = true;
    CHECK(!run_for(100) && pump.state == PUMP_DRY);
}

static void test_safety(void)
{
    start(0); /* trash always in view: 10 min on, 2 min off, on again */
    CHECK(run_for(599900));
    CHECK(!run_for(100) && pump.state == PUMP_RESTING);
    CHECK(run_for(120100));

    start(0); /* full bag: the level stays low for 5 s, then the pump stays off */
    in.level_mm = 370;
    CHECK(run_for(4800));
    in.level_mm = 450;
    CHECK(run_for(1000)); /* a short dip is ignored */
    in.level_mm = 370;
    CHECK(!run_for(5000) && pump.state == PUMP_BAG_FULL);
    in.level_mm = 450;
    CHECK(!run_for(600000));
    pump_reset(&pump, in.now_ms);
    CHECK(run_for(100));

    start(0); /* no water: stops at once */
    in.level_mm = 20;
    CHECK(!run_for(100) && pump.state == PUMP_DRY);

    start(0); /* a start-up peak is allowed, a jam is not */
    in.current_ma = 8000;
    CHECK(run_for(300));
    in.current_ma = 2500;
    CHECK(run_for(1000));
    in.current_ma = 8000;
    CHECK(!run_for(500) && pump.state == PUMP_JAMMED);

    start(0); /* battery: stops low, needs a real recharge to resume */
    in.battery_mv = 11900;
    CHECK(!run_for(100) && pump.state == PUMP_LOW_BATTERY);
    in.battery_mv = 12600;
    CHECK(!run_for(600000));
    in.battery_mv = 13200;
    CHECK(run_for(200));

    start(0); /* low battery while waiting: trash does not start the pump */
    in.trash_pictures = 0;
    CHECK(!run_for(60000));
    in.trash_pictures = 2;
    in.battery_mv = 11900;
    CHECK(!run_for(1000) && pump.state == PUMP_LOW_BATTERY);

    start(0); /* broken sensor: stops at once and stays off */
    in.sensors_ok = false;
    CHECK(!run_for(100) && pump.state == PUMP_SENSOR_FAULT);
    in.sensors_ok = true;
    CHECK(!run_for(600000));

    start(UINT32_MAX - 150000u); /* the clock wraps while running */
    CHECK(run_for(300000));
}

int main(void)
{
    test_camera();
    test_moving();
    test_safety();
    puts(failures ? "FAILED" : "All pump tests passed");
    return failures != 0;
}
