/*
 * test_patterns.h — bring-up patterns for the EL133UF1 driver.
 *
 * Part of the microframe firmware (AGPL-3.0-or-later; see NOTICE.md).
 * Original work of this repo — not derived from the base text.
 */
#pragma once

#include "el133.h"

/* Six-colour band stripes — the parity reference against the preflight
 * baseline photo (scripts/preflight/, RESULT.md). Generated DIRECTLY in
 * portrait row space, so the row callback computes a single palette code
 * per row and both controller halves share it.
 *
 * Geometric provenance: the preflight baseline
 * (scripts/preflight/preflight.py `test_pattern` L161-184) paints six
 * LANDSCAPE-vertical bands of the palette codes in order, band width
 * bw = 1600/6 = 266 px (integer divide, L166), last band extended to the
 * edge (L179). Under the arbiter transform (rot90(-1), inky `show()`
 * L332-354) portrait pixel (i,j) maps to landscape column i, so portrait
 * row i carries band min(i/266, 5). Solid fills quantise deterministically
 * to their palette entry under inky's internal dither (L361-399), so the
 * on-panel result equals flat-code rows — which is what this generator
 * emits (300 packed bytes = code|(code<<4)).
 *
 * Intentional difference vs the baseline: the band NUMERALS are not
 * reproduced (bitmap-font territory); the bands themselves carry the
 * parity. See NOTICE / concordance "open facts". */
void stripes_row(int prow, int half, uint8_t out[EL133_ROW_BYTES], void *ctx);

/* Single palette colour everywhere — the cheapest possible sanity
 * pattern (whole frame one code). `ctx` must be a pointer to an `int`
 * holding the palette code (0..6, 4 unused). */
void solid_row(int prow, int half, uint8_t out[EL133_ROW_BYTES], void *ctx);
