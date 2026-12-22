/* Obeys orders to go to a place, with one motor on the left and one on the right.
 * No hardware calls, so it is testable on a PC. On the ESP32, a loop calls
 * move_update() about ten times a second and copies the result to the motors
 * and the anchor winch.
 *
 * The server can only ask. The device refuses what is late, repeated or unsafe. */
#ifndef MOVE_CONTROL_H
#define MOVE_CONTROL_H

#include <stdbool.h>
#include <stdint.h>

typedef enum { ORDER_GO, ORDER_STOP } order_kind_t;

typedef struct {
    uint32_t number;       /* counts up, so a repeated order is recognised */
    uint64_t expires_ms;   /* Unix time. Only for ORDER_GO: stopping late does no harm */
    order_kind_t kind;
    int32_t x_m, y_m;      /* metres east and north of the middle of the lake */
} order_t;

typedef enum {
    MOVE_NONE,             /* no order yet */
    MOVE_MOVING,
    MOVE_ARRIVED,
    MOVE_STOPPED,
    MOVE_EXPIRED,          /* the order came too late */
    MOVE_LOW_BATTERY,
    MOVE_NO_POSITION,
    MOVE_GAVE_UP           /* too long on the way: something holds the device */
} move_result_t;

typedef struct {
    uint64_t now_ms;       /* Unix time, from the GPS */
    bool position_ok;
    float x_m, y_m;
    float heading_deg;     /* from the compass: 0 = north, 90 = east */
    int32_t battery_mv;
} move_inputs_t;

typedef struct {
    int32_t left, right;   /* percent, negative = backwards */
    bool anchor_up;
} move_outputs_t;

/* Keep it in flash: a device that restarts must not carry out an old order again. */
typedef struct {
    order_t order;         /* the newest one */
    move_result_t result;
    uint64_t since_ms;
    uint64_t anchor_up_ms; /* when the anchor is off the ground */
    uint64_t position_ok_ms;
} move_t;

void move_init(move_t *move);
bool order_read(const char *text, order_t *order);  /* "5 1798000060000 GO 120 -300" or "6 1798000060000 STOP" */
void move_order(move_t *move, const order_t *order, const move_inputs_t *in);
move_outputs_t move_update(move_t *move, const move_inputs_t *in);

#endif
