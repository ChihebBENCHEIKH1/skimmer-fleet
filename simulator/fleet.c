/* Simulates a fleet and prints every message on its own line: topic, then JSON.
 *
 *   ./fleet START_MS SPEED SECONDS
 *
 * SPEED is simulated seconds per real second, 0 = as fast as possible.
 * SECONDS is how much time to simulate, 0 = until stopped.
 *
 * It reads one command per line:
 *
 *   add NUMBER X Y                 a device at this place, in metres from the middle of the lake
 *   begin                          the time starts. Later devices are new: empty bag, full battery
 *   cut NUMBER SECONDS             this device loses its connection
 *   devices/wc-0001/commands ...   an order, see ../firmware/move_control.h */
#include "device.h"

#include <poll.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

#define MOST_DEVICES 1000

typedef struct {
    device_t *devices[MOST_DEVICES + 1];   /* by number, from 1 */
    int highest;
    uint64_t now_ms;
    bool begun;
    bool input_open;
} fleet_t;

static void print_message(void *context, int number, const message_t *message)
{
    char text[MESSAGE_TEXT];
    (void)context;
    device_format(text, sizeof text, number, message);
    puts(text);
}

static device_t *find(const fleet_t *fleet, int number)
{
    return number >= 1 && number <= MOST_DEVICES ? fleet->devices[number] : NULL;
}

static bool add(fleet_t *fleet, int number, int x_m, int y_m)
{
    if (number < 1 || number > MOST_DEVICES || fleet->devices[number] != NULL) {
        return false;
    }
    device_t *device = malloc(sizeof *device);
    if (device == NULL) {
        return false;
    }
    device_init(device, number, x_m, y_m, fleet->now_ms, (uint32_t)number);
    if (fleet->begun) {
        device_renew(device);
    }
    fleet->devices[number] = device;
    fleet->highest = number > fleet->highest ? number : fleet->highest;
    return true;
}

static bool carry_out(fleet_t *fleet, const char *line)
{
    int number, a, b, end = 0;
    order_t order;

    if (strcmp(line, "begin") == 0) {
        fleet->begun = true;
        return true;
    }
    if (sscanf(line, "add %5d %6d %6d%n", &number, &a, &b, &end) == 3 && line[end] == '\0') {
        return add(fleet, number, a, b);
    }
    end = 0;
    if (sscanf(line, "cut %5d %6d%n", &number, &a, &end) == 2 && line[end] == '\0' && find(fleet, number) && a > 0) {
        find(fleet, number)->offline_left_s = (uint32_t)a;
        return true;
    }
    end = 0;
    if (sscanf(line, "devices/wc-%5d/commands %n", &number, &end) == 1 && end > 0 && find(fleet, number)
        && order_read(line + end, &order)) {
        device_order(find(fleet, number), &order);
        return true;
    }
    return false;
}

/* Carries out every complete line that has arrived. Waits for one only when there is nothing else to do. */
static void read_input(fleet_t *fleet, bool wait)
{
    static char text[4096];
    static size_t length;
    struct pollfd input = {.fd = STDIN_FILENO, .events = POLLIN};

    while (fleet->input_open && poll(&input, 1, wait ? -1 : 0) > 0) {
        ssize_t count = read(STDIN_FILENO, text + length, sizeof text - length);
        if (count <= 0) {
            fleet->input_open = false;
            return;
        }
        length += (size_t)count;
        char *line = text, *end;
        while ((end = memchr(line, '\n', length - (size_t)(line - text))) != NULL) {
            *end = '\0';
            if (!carry_out(fleet, line)) {
                fprintf(stderr, "Not carried out: %s\n", line);
            }
            line = end + 1;
        }
        length -= (size_t)(line - text);
        memmove(text, line, length);
        if (length == sizeof text) {
            fprintf(stderr, "Line too long\n");
            length = 0;
        }
        if (wait) {
            return;
        }
    }
}

static double real_seconds(void)
{
    struct timespec now;
    clock_gettime(CLOCK_MONOTONIC, &now);
    return (double)now.tv_sec + (double)now.tv_nsec / 1e9;
}

static bool read_number(const char *text, unsigned long long high, unsigned long long *value)
{
    char *end;
    *value = strtoull(text, &end, 10);
    return end != text && *end == '\0' && text[0] != '-' && *value <= high;
}

int main(int argc, char **argv)
{
    static fleet_t fleet = {.input_open = true};
    unsigned long long start_ms, speed, seconds;
    if (argc != 4 || !read_number(argv[1], 1ull << 62, &start_ms) || !read_number(argv[2], 3600, &speed)
        || !read_number(argv[3], 1ull << 40, &seconds)) {
        fprintf(stderr, "Usage: fleet START_MS SPEED(0-3600) SECONDS\n");
        return 2;
    }
    fleet.now_ms = start_ms;
    while (!fleet.begun && fleet.input_open) {
        read_input(&fleet, true);
    }
    fleet.begun = true;

    double begin = real_seconds();
    unsigned long long done = 0;
    while (seconds == 0 || done < seconds) {
        read_input(&fleet, false);
        unsigned long long due = speed == 0 ? done + 60 : (unsigned long long)((real_seconds() - begin) * (double)speed);
        for (; done < due && (seconds == 0 || done < seconds); done++) {
            fleet.now_ms += 1000;
            for (int number = 1; number <= fleet.highest; number++) {
                if (fleet.devices[number] != NULL) {
                    device_step(fleet.devices[number], print_message, NULL);
                }
            }
        }
        if (fflush(stdout) != 0) {
            break;   /* nobody is listening any more */
        }
        if (speed > 0) {
            nanosleep(&(struct timespec){.tv_nsec = 20 * 1000 * 1000}, NULL);
        }
    }
    for (int number = 1; number <= fleet.highest; number++) {
        free(fleet.devices[number]);
    }
    return 0;
}
