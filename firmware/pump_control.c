#include "pump_control.h"

/* Starting values: replace them with measurements from a real pump and bin.
 * design/budget.py checks BLOCKED_* against how far the rim can move. */
#define DRY_LEVEL_MM       50
#define BLOCKED_LEVEL_MM   380
#define BLOCKED_AFTER_MS   5000u
#define JAM_CURRENT_MA     5000
#define JAM_AFTER_MS       500u      /* longer than the start-up current peak */
#define BATTERY_STOP_MV    12000     /* 12.8 V LiFePO4 battery */
#define BATTERY_RESUME_MV  13100
#define RUN_MS             600000u   /* at most 10 min on */
#define REST_MS            120000u   /* then 2 min off */
#define START_PICTURES     2         /* one picture alone can be a mistake */
#define TRASH_HOLD_MS      60000u    /* keep going 1 min after the last sighting */
#define BLIND_WAIT_MS      1800000u  /* camera broken: 3 min every 33 min */
#define BLIND_RUN_MS       180000u

static void enter(pump_t *pump, pump_state_t state, uint32_t now_ms)
{
    pump->state = state;
    pump->state_since_ms = now_ms;
    pump->level_ok_ms = now_ms;
    pump->current_ok_ms = now_ms;
    pump->trash_seen_ms = now_ms;
}

void pump_init(pump_t *pump, uint32_t now_ms)
{
    enter(pump, PUMP_WAITING, now_ms);
}

void pump_reset(pump_t *pump, uint32_t now_ms)
{
    enter(pump, PUMP_WAITING, now_ms);
}

static bool still_useful(pump_t *pump, const pump_inputs_t *in)
{
    if (!in->camera_ok) {
        return in->now_ms - pump->state_since_ms < BLIND_RUN_MS;
    }
    if (in->trash_pictures > 0) {
        pump->trash_seen_ms = in->now_ms;
    }
    return in->now_ms - pump->trash_seen_ms < TRASH_HOLD_MS;
}

static void check_running(pump_t *pump, const pump_inputs_t *in)
{
    if (in->level_mm >= BLOCKED_LEVEL_MM) {
        pump->level_ok_ms = in->now_ms;
    }
    if (in->current_ma <= JAM_CURRENT_MA) {
        pump->current_ok_ms = in->now_ms;
    }

    /* Unsigned subtraction stays correct when the clock wraps after 49 days. */
    if (in->level_mm < DRY_LEVEL_MM) {
        enter(pump, PUMP_DRY, in->now_ms);
    } else if (in->now_ms - pump->current_ok_ms >= JAM_AFTER_MS) {
        enter(pump, PUMP_JAMMED, in->now_ms);
    } else if (in->now_ms - pump->level_ok_ms >= BLOCKED_AFTER_MS) {
        /* The pump empties the bin faster than water gets through the bag. */
        enter(pump, PUMP_BAG_FULL, in->now_ms);
    } else if (in->battery_mv < BATTERY_STOP_MV) {
        enter(pump, PUMP_LOW_BATTERY, in->now_ms);
    } else if (in->moving) {
        enter(pump, PUMP_WAITING, in->now_ms);
    } else if (in->now_ms - pump->state_since_ms >= RUN_MS) {
        enter(pump, PUMP_RESTING, in->now_ms);
    } else if (!still_useful(pump, in)) {
        enter(pump, PUMP_WAITING, in->now_ms);
    }
}

static void check_waiting(pump_t *pump, const pump_inputs_t *in)
{
    bool wanted = in->camera_ok ? in->trash_pictures >= START_PICTURES
                                : in->now_ms - pump->state_since_ms >= BLIND_WAIT_MS;

    if (in->battery_mv < BATTERY_STOP_MV) {
        enter(pump, PUMP_LOW_BATTERY, in->now_ms);
    } else if (wanted && !in->moving) {
        enter(pump, PUMP_RUNNING, in->now_ms);
    }
}

bool pump_update(pump_t *pump, const pump_inputs_t *in)
{
    if (pump->state < PUMP_BAG_FULL && !in->sensors_ok) {
        enter(pump, PUMP_SENSOR_FAULT, in->now_ms);
    }

    switch (pump->state) {
    case PUMP_WAITING:
        check_waiting(pump, in);
        break;
    case PUMP_RUNNING:
        check_running(pump, in);
        break;
    case PUMP_RESTING:
        if (in->now_ms - pump->state_since_ms >= REST_MS) {
            enter(pump, PUMP_WAITING, in->now_ms);
        }
        break;
    case PUMP_LOW_BATTERY:
        if (in->battery_mv >= BATTERY_RESUME_MV) {
            enter(pump, PUMP_WAITING, in->now_ms);
        }
        break;
    default:
        break; /* stopped until pump_reset() */
    }
    return pump->state == PUMP_RUNNING;
}
