/* Checks that the C model gives the same scores as the trained PyTorch model. */
#include <math.h>
#include <stdio.h>
#include <time.h>

#include "vision.h"

#define LARGEST_ERROR 0.001f

int main(void)
{
    static uint8_t rgb[VISION_SIZE * VISION_SIZE * 3];
    float expected[VISION_CELLS], scores[VISION_CELLS];
    float worst = 0.0f;
    int pictures = 0, with_trash = 0;

    FILE *file = fopen("vision_samples.bin", "rb");
    if (!file) {
        puts("FAILED: vision_samples.bin is missing, run vision/train.py");
        return 1;
    }
    const clock_t start = clock();
    while (fread(rgb, sizeof rgb, 1, file) == 1 && fread(expected, sizeof expected, 1, file) == 1) {
        vision_run(rgb, scores);
        for (int i = 0; i < VISION_CELLS; i++) {
            worst = fmaxf(worst, fabsf(scores[i] - expected[i]));
        }
        if (vision_trash_seen(scores) != vision_trash_seen(expected)) {
            printf("FAILED: picture %d gives another answer in C\n", pictures);
            return 1;
        }
        with_trash += vision_trash_seen(scores);
        pictures++;
    }
    fclose(file);

    const double ms = 1000.0 * (double)(clock() - start) / CLOCKS_PER_SEC / (pictures ? pictures : 1);
    printf("Vision: %d pictures, trash in %d, largest difference %.6f, %.1f ms each on this computer\n",
           pictures, with_trash, (double)worst, ms);
    if (pictures == 0 || with_trash == 0 || with_trash == pictures || !(worst < LARGEST_ERROR)) {
        puts("FAILED: the C model does not match the trained model");
        return 1;
    }
    puts("All vision tests passed");
    return 0;
}
