#define STB_IMAGE_IMPLEMENTATION
#include "stb_image.h"

#include <stdlib.h>

#include "extra.h"
#include "filter.h"
#include "sample_image.h"

static int luma(const unsigned char *p) {
    return (299 * p[0] + 587 * p[1] + 114 * p[2]) / 1000;
}

int helper(void) {
    int w = 0;
    int h = 0;
    int n = 0;
    unsigned char *img = stbi_load_from_memory(sample_png, sample_png_len, &w, &h, &n, 3);
    int edges = 0;

    if (img == NULL || w < 3 || h < 3) {
        stbi_image_free(img);
        return -1;
    }

    for (int y = 1; y + 1 < h; y++) {
        for (int x = 1; x + 1 < w; x++) {
            const unsigned char *c = img + ((size_t)y * (size_t)w + (size_t)x) * 3;
            int gx = -luma(c - w * 3 - 3) - 2 * luma(c - w * 3) - luma(c - w * 3 + 3)
                     + luma(c + w * 3 - 3) + 2 * luma(c + w * 3) + luma(c + w * 3 + 3);
            int gy = -luma(c - w * 3 - 3) - 2 * luma(c - 3) - luma(c + w * 3 - 3)
                     + luma(c - w * 3 + 3) + 2 * luma(c + 3) + luma(c + w * 3 + 3);
            int mag = (gx < 0 ? -gx : gx) + (gy < 0 ? -gy : gy);

            if (mag / EDGE_DIVISOR >= EDGE_THRESHOLD) {
                edges++;
            }
        }
    }

    stbi_image_free(img);
    return edges;
}
