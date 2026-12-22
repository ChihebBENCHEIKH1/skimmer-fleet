/* One simulated water cleaner: sun, battery, trash, breakdowns and trips.
 * The decisions are the real ones, from ../firmware. */
#ifndef DEVICE_H
#define DEVICE_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "move_control.h"
#include "pump_control.h"

#define STORED_MAX 100   /* messages kept while there is no connection */
#define MESSAGE_TEXT 384 /* longest message as text */
#define PIER_X_M 0       /* same place as in backend/.../model/Lake.kt */
#define PIER_Y_M (-385)
#define ORDERS_MAX 8     /* orders that wait for the connection, as a message broker does */

typedef struct {
    uint32_t boot;       /* changes at every restart */
    uint32_t seq;        /* counts up from 1 after every restart */
    uint64_t measured_ms;
    pump_state_t state;
    int32_t level_mm;
    int32_t current_ma;
    int32_t battery_mv;
    uint32_t trash_pictures;
    int32_t x_m, y_m;    /* metres east and north of the middle of the lake */
    uint32_t order;      /* the newest order it knows, 0 = none */
    move_result_t order_result;
} message_t;

typedef void (*send_fn)(void *context, int number, const message_t *message);

typedef struct {
    int number;
    uint64_t now_ms;
    uint32_t random;
    uint32_t boot;
    uint32_t seq;
    pump_t pump;
    move_t move;
    double x_m, y_m, heading_deg;
    double motor_share;        /* 1 = both motors on full power */
    uint32_t told_order;       /* what the last message said about the order */
    move_result_t told_result;
    uint32_t at_pier_s;
    double battery_wh;
    double clear_sky;          /* today's sun compared with an average day */
    double bag;                /* 0 = empty, 1 = full */
    uint32_t trash_left_s;     /* how long the trash stays in view */
    uint32_t trash_pictures;
    bool jammed;
    bool sensor_broken;
    uint32_t repair_in_s;
    uint32_t offline_left_s;
    bool has_last;
    message_t last;
    message_t stored[STORED_MAX];
    int stored_count;
    order_t orders[ORDERS_MAX];
    int order_count;
} device_t;

void device_init(device_t *device, int number, int x_m, int y_m, uint64_t start_ms, uint32_t seed);
void device_order(device_t *device, const order_t *order);
void device_restart(device_t *device);
void device_renew(device_t *device);   /* fresh from the workshop: empty bag, full battery */
void device_step(device_t *device, send_fn send, void *context); /* one second passes */
int device_format(char *text, size_t size, int number, const message_t *message);

#endif
