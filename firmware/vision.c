#include "vision.h"

#include <stddef.h>

#include "vision_weights.h"

/* The largest layer is the picture itself. 2 x 108 KB: put these in PSRAM on the ESP32-S3. */
#define BUFFER_SIZE (VISION_SIZE * VISION_SIZE * 3)

static float buffer_a[BUFFER_SIZE];
static float buffer_b[BUFFER_SIZE];

/* One convolution. Pixels are stored row by row, with all channels of a pixel together. */
static int convolve(const float *in, float *out, int size, int layer)
{
    const int inputs = VISION_LAYER[layer].inputs;
    const int outputs = VISION_LAYER[layer].outputs;
    const int kernel = VISION_LAYER[layer].kernel;
    const int stride = VISION_LAYER[layer].stride;
    const bool last = layer == VISION_LAYERS - 1;
    const int border = kernel / 2;
    const int new_size = (size + stride - 1) / stride;

    for (int y = 0; y < new_size; y++) {
        for (int x = 0; x < new_size; x++) {
            const float *weight = VISION_LAYER[layer].weight;
            for (int o = 0; o < outputs; o++) {
                float sum = VISION_LAYER[layer].bias[o];
                for (int ky = 0; ky < kernel; ky++) {
                    for (int kx = 0; kx < kernel; kx++, weight += inputs) {
                        const int from_y = y * stride + ky - border;
                        const int from_x = x * stride + kx - border;
                        if (from_y < 0 || from_y >= size || from_x < 0 || from_x >= size) {
                            continue; /* outside the picture counts as zero */
                        }
                        const float *pixel = in + (from_y * size + from_x) * inputs;
                        for (int i = 0; i < inputs; i++) {
                            sum += pixel[i] * weight[i];
                        }
                    }
                }
                *out++ = (sum > 0.0f || last) ? sum : 0.0f;
            }
        }
    }
    return new_size;
}

void vision_run(const uint8_t rgb[VISION_SIZE * VISION_SIZE * 3], float scores[VISION_CELLS])
{
    float *in = buffer_a;
    float *out = buffer_b;
    int size = VISION_SIZE;

    for (size_t i = 0; i < BUFFER_SIZE; i++) {
        in[i] = (float)rgb[i] / 255.0f - 0.5f;
    }
    for (int layer = 0; layer < VISION_LAYERS; layer++) {
        size = convolve(in, out, size, layer);
        float *swap = in;
        in = out;
        out = swap;
    }
    for (size_t i = 0; i < VISION_CELLS; i++) {
        /* Trash already in the bag must not keep the pump running. */
        scores[i] = VISION_IGNORE[i] ? -99.0f : in[i];
    }
}

bool vision_trash_seen(const float scores[VISION_CELLS])
{
    for (size_t i = 0; i < VISION_CELLS; i++) {
        if (scores[i] > VISION_THRESHOLD) {
            return true;
        }
    }
    return false;
}
