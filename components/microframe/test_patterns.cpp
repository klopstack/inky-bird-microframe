/*
 * test_patterns.cpp — see test_patterns.h.
 *
 * Licence: AGPL-3.0-or-later (original work of this repo).
 */
#include "test_patterns.h"

#include <string.h>

/* Palette order identical to the baseline: CODES = [0, 1, 2, 3, 5, 6] —
 * scripts/preflight/preflight.py L55; base
 * el133.h L26-33 enumerates the same six Spectra 6 codes (4 unused). */
static const uint8_t BAND_CODES[6] = {0, 1, 2, 3, 5, 6};

void stripes_row(int prow, int half, uint8_t out[EL133_ROW_BYTES], void *ctx)
{
    (void)half;
    (void)ctx;

    /* Portrait row i <=> landscape column i (mapping provenance:
     * test_patterns.h header). Band index by the baseline's integer
     * division semantics: bw = 1600/6 = 266, last band to the edge
     * => min(i/266, 5). */
    int band = prow / 266;
    if (band > 5) band = 5;

    uint8_t code = BAND_CODES[band];
    uint8_t pk   = (uint8_t)((code << 4) | code);   /* both nibbles = code */
    memset(out, pk, EL133_ROW_BYTES);
}

void solid_row(int prow, int half, uint8_t out[EL133_ROW_BYTES], void *ctx)
{
    (void)prow;
    (void)half;
    uint8_t code = *(const int *)ctx & 0x0F;
    memset(out, (uint8_t)((code << 4) | code), EL133_ROW_BYTES);
}
