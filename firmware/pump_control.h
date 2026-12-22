/* Decides when the pump may run. No hardware calls, so it is testable on a PC.
 * On the ESP32, a loop reads the sensors, calls pump_update() about every
 * 100 ms and copies the result to the pump's MOSFET pin.
 *
 * The camera can only ask for the pump. Every safety stop comes first. */
#ifndef PUMP_CONTROL_H
#define PUMP_CONTROL_H

#include <stdbool.h>
#include <stdint.h>

typedef enum {
    PUMP_WAITING,      /* no trash in view: saves the battery */
    PUMP_RUNNING,
    PUMP_RESTING,      /* regular pause so trapped animals can swim out */
    PUMP_LOW_BATTERY,  /* restarts by itself once the sun has recharged it */
    PUMP_BAG_FULL,     /* the states from here on need pump_reset() */
    PUMP_DRY,
    PUMP_JAMMED,
    PUMP_SENSOR_FAULT
} pump_state_t;

typedef struct {
    uint32_t now_ms;
    bool sensors_ok;     /* level, current and battery readings are valid */
    bool camera_ok;      /* a recent picture was analysed */
    bool moving;         /* on its way to another place: the pump stays off */
    uint32_t trash_pictures; /* pictures in a row where vision_trash_seen() was true */
    int32_t level_mm;    /* water above the bin floor, about 510 when full.
                          * Must be calibrated: the raw sensor error is as
                          * large as the dry limit (see DESIGN.md) */
    int32_t current_ma;
    int32_t battery_mv;
} pump_inputs_t;

typedef struct {
    pump_state_t state;
    uint32_t state_since_ms;
    uint32_t level_ok_ms;
    uint32_t current_ok_ms;
    uint32_t trash_seen_ms;
} pump_t;

void pump_init(pump_t *pump, uint32_t now_ms);
bool pump_update(pump_t *pump, const pump_inputs_t *in); /* true = pump on */
void pump_reset(pump_t *pump, uint32_t now_ms);          /* after a person has checked it */

#endif
