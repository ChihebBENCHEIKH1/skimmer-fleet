/* Throws random text at order_read(), the only code on the device that reads what somebody else sent.
 * clang learns from each try which text gets further, so it finds its way to valid orders by itself.
 * An order that is accepted must be sensible, mean the same when it is written down again, and never
 * ask more of the motors than they can do. Run it with: make fuzz */
#include "move_control.h"

#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define MUST(condition) do { if (!(condition)) { fprintf(stderr, "Broken: %s\n", #condition); abort(); } } while (0)

static void drive(const order_t *order)
{
    move_t move;
    move_inputs_t in = {.now_ms = order->expires_ms, .position_ok = true, .battery_mv = 13000};
    move_init(&move);
    move_order(&move, order, &in);
    MUST(move.result == (order->kind == ORDER_GO ? MOVE_MOVING : MOVE_STOPPED));
    for (int second = 0; second < 30; second++) {
        move_outputs_t out = move_update(&move, &in);
        MUST(abs(out.left) <= 100 && abs(out.right) <= 100);
        MUST(order->kind == ORDER_GO || (out.left == 0 && out.right == 0));
        in.now_ms += 1000;
    }
}

int LLVMFuzzerTestOneInput(const uint8_t *data, size_t size);

int LLVMFuzzerTestOneInput(const uint8_t *data, size_t size)
{
    char *text = malloc(size + 1);   /* exactly as long as the text, so reading one byte too far is noticed */
    char written[80];
    order_t order, again;
    if (text == NULL) {
        return 0;
    }
    memcpy(text, data, size);
    text[size] = '\0';
    if (order_read(text, &order)) {
        MUST(order.number >= 1 && abs(order.x_m) <= 10000 && abs(order.y_m) <= 10000);
        int length = snprintf(written, sizeof written, "%" PRIu32 " %" PRIu64, order.number, order.expires_ms);
        if (order.kind == ORDER_GO) {
            snprintf(written + length, sizeof written - (size_t)length, " GO %" PRId32 " %" PRId32, order.x_m, order.y_m);
        } else {
            snprintf(written + length, sizeof written - (size_t)length, " STOP");
        }
        MUST(order_read(written, &again));
        MUST(again.number == order.number && again.expires_ms == order.expires_ms && again.kind == order.kind);
        MUST(again.x_m == order.x_m && again.y_m == order.y_m);
        drive(&order);
    }
    free(text);
    return 0;
}
