#include "move_control.h"

#include <math.h>
#include <stdlib.h>
#include <string.h>

/* Starting values: replace them with measurements from a real device.
 * design/budget.py checks MOVE_START_MV against the longest trip. */
#define MOVE_START_MV      12200
#define MOVE_STOP_MV       12000     /* same as the pump */
#define ANCHOR_MS          20000u    /* time to pull it off the ground */
#define ARRIVED_M          3.0f      /* a GPS is not more exact than this */
#define BLIND_MS           10000u    /* without a position */
#define GIVE_UP_MS         3600000u  /* the longest trip takes about 45 min */
#define FARTHEST_M         10000
#define TURN_ON_SPOT_DEG   45.0f     /* pointing further away than this: turn first */
#define TURN_PERCENT       50

#define DEGREES            57.29578f

void move_init(move_t *move)
{
    *move = (move_t){.result = MOVE_NONE};
}

static bool read_integer(const char **text, int64_t low, int64_t high, int64_t *value)
{
    char *end;
    *value = strtoll(*text, &end, 10);   /* too large becomes the largest value, which is over every limit here */
    bool ok = end != *text && *value >= low && *value <= high;
    *text = end;
    return ok;
}

bool order_read(const char *text, order_t *order)
{
    int64_t number, expires_ms, x_m = 0, y_m = 0;
    order_kind_t kind = ORDER_STOP;

    if (!read_integer(&text, 1, UINT32_MAX, &number) || !read_integer(&text, 0, INT64_MAX - 1, &expires_ms)) {
        return false;
    }
    if (strncmp(text, " GO ", 4) == 0) {
        text += 4;
        kind = ORDER_GO;
        if (!read_integer(&text, -FARTHEST_M, FARTHEST_M, &x_m) || !read_integer(&text, -FARTHEST_M, FARTHEST_M, &y_m)) {
            return false;
        }
    } else if (strncmp(text, " STOP", 5) == 0) {
        text += 5;
    } else {
        return false;
    }
    if (*text != '\0') {
        return false;
    }
    *order = (order_t){.number = (uint32_t)number, .expires_ms = (uint64_t)expires_ms, .kind = kind,
                       .x_m = (int32_t)x_m, .y_m = (int32_t)y_m};
    return true;
}

/* The newest order always ends the one before, even when it is refused: nobody wants the old place any more. */
void move_order(move_t *move, const order_t *order, const move_inputs_t *in)
{
    if (order->number <= move->order.number) {
        return;   /* a repeat, or older than what it already knows */
    }
    bool under_way = move->result == MOVE_MOVING;
    move->order = *order;

    if (order->kind == ORDER_STOP) {
        move->result = MOVE_STOPPED;
    } else if (in->now_ms > order->expires_ms) {
        move->result = MOVE_EXPIRED;
    } else if (in->battery_mv < MOVE_START_MV) {
        move->result = MOVE_LOW_BATTERY;
    } else {
        move->result = MOVE_MOVING;
        move->since_ms = in->now_ms;
        move->position_ok_ms = in->now_ms;
        if (!under_way) {
            move->anchor_up_ms = in->now_ms + ANCHOR_MS;
        }
    }
}

static int32_t slower(float off_course)
{
    return 100 - (int32_t)lroundf(100 * off_course / TURN_ON_SPOT_DEG);
}

static move_outputs_t steer(float east, float north, float heading_deg)
{
    move_outputs_t out = {.left = 100, .right = 100, .anchor_up = true};
    float to_the_right = remainderf(atan2f(east, north) * DEGREES - heading_deg, 360);

    if (to_the_right > TURN_ON_SPOT_DEG) {
        out.left = TURN_PERCENT;
        out.right = -TURN_PERCENT;
    } else if (to_the_right < -TURN_ON_SPOT_DEG) {
        out.left = -TURN_PERCENT;
        out.right = TURN_PERCENT;
    } else if (to_the_right > 0) {
        out.right = slower(to_the_right);
    } else {
        out.left = slower(-to_the_right);
    }
    return out;
}

move_outputs_t move_update(move_t *move, const move_inputs_t *in)
{
    const move_outputs_t anchored = {0}, wait = {.anchor_up = true};
    if (move->result != MOVE_MOVING) {
        return anchored;
    }
    if (in->position_ok) {
        move->position_ok_ms = in->now_ms;
    }
    float east = (float)move->order.x_m - in->x_m, north = (float)move->order.y_m - in->y_m;

    if (in->battery_mv < MOVE_STOP_MV) {
        move->result = MOVE_LOW_BATTERY;
    } else if (in->now_ms - move->position_ok_ms > BLIND_MS) {
        move->result = MOVE_NO_POSITION;
    } else if (in->now_ms - move->since_ms >= GIVE_UP_MS) {
        move->result = MOVE_GAVE_UP;
    } else if (in->position_ok && hypotf(east, north) <= ARRIVED_M) {
        move->result = MOVE_ARRIVED;
    } else if (in->position_ok && in->now_ms >= move->anchor_up_ms) {
        return steer(east, north, in->heading_deg);
    } else {
        return wait;
    }
    return anchored;
}
