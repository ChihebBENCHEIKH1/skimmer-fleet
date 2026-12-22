/* Finds floating trash in a small camera picture. Plain C, no libraries. */
#ifndef VISION_H
#define VISION_H

#include <stdbool.h>
#include <stdint.h>

#define VISION_SIZE 96  /* picture width and height, in pixels */
#define VISION_GRID 12  /* the picture is scored in 12 x 12 cells */
#define VISION_CELLS (VISION_GRID * VISION_GRID)

/* rgb: rows from the top, 3 bytes per pixel. A higher score means more likely trash.
 * Uses fixed buffers, so call it from one task only. */
void vision_run(const uint8_t rgb[VISION_SIZE * VISION_SIZE * 3], float scores[VISION_CELLS]);

/* True when any cell outside the bag looks like trash. pump_control needs to know
 * how many pictures in a row said so. */
bool vision_trash_seen(const float scores[VISION_CELLS]);

#endif
