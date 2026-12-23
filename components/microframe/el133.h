/*
 * el133.h — Pimoroni Inky Impression 13.3" (EL133UF1 / Spectra 6) driver.
 * ESP32-S3 port; see el133.c and NOTICE.md.
 *
 * Carried from the base text (reference/el133-pico-driver/include/el133.h,
 * dmellok, AGPL-3.0, commit 8a1691c): the panel is LANDSCAPE-native
 * 1600x1200. Its two controllers do NOT split the frame left/right
 * directly: they scan a 1200x1600 PORTRAIT frame split at column 600
 * (left half -> CS0, right half -> CS1), 300 bytes x 1600 rows each.
 *
 * Licence: AGPL-3.0-or-later.
 */
#pragma once

#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* Landscape-native geometry. Frames are packed 4bpp (2 px/byte, high nibble
 * = even column), 800 bytes/row, 1200 rows.
 * (base L16-20; pack layout per inky `show()` L332-354 and the shared
 * frame-buffer contract, docs/architecture.md) */
#define EL133_W            1600
#define EL133_H            1200
#define EL133_FRAME_BYTES  (EL133_W * EL133_H / 2)   /* 960000 */

#define EL133_ROW_BYTES    300    /* one portrait row, one controller (600 px / 2) */
#define EL133_PROWS        1600   /* portrait rows each controller scans */
#define EL133_HALF_BYTES   (EL133_ROW_BYTES * EL133_PROWS)   /* 480000 */

/* Spectra 6 palette: the panel's 4-bit colour codes (code 4 is unused).
 * (base L26-33; inky `show()` remap `[0, 1, 2, 3, 5, 6]` L397-398) */
enum {
    EL133_BLACK  = 0x0,
    EL133_WHITE  = 0x1,
    EL133_YELLOW = 0x2,
    EL133_RED    = 0x3,
    EL133_BLUE   = 0x5,
    EL133_GREEN  = 0x6,
};

/* Fill one 300-byte portrait row for one controller.
 *   prow : portrait row, 0..1599
 *   half : 0 = left half  (CS0, portrait columns 0..599)
 *          1 = right half (CS1, portrait columns 600..1199)
 * out[k] packs columns (base+2k, base+2k+1); the high nibble is the even
 * column. (base L35-41) */
typedef void (*el133_row_fn)(int prow, int half, uint8_t out[EL133_ROW_BYTES], void *ctx);

/* Reset + init the panel, stream a procedural pattern via the row
 * generator, and refresh. Blocks for the full refresh (panel repaint
 * ~20 s; total wall time incl. settles). (base L43-45)
 * Returns 1 when BUSY confirmed the refresh, 0 on timeout. */
int el133_show_pattern(el133_row_fn fn, void *ctx);

/* Rotate + split a landscape 1600x1200 packed-4bpp frame (960,000 B) and
 * refresh. (base L47-49; mapping per base el133.c `frame_row` L101-117,
 * which matches the arbiter's rot90(-1) + split-at-600 + 4bpp pairing,
 * inky `show()` L332-354) */
void el133_show_frame(const uint8_t *frame);

/* Stream two PRE-PACKED controller halves directly — the station packer
 * contract: the controller's 960,000-B blob is [left 480,000 B | right
 * 480,000 B], already rotated/split/packed (docs/architecture.md "Frame
 * buffer format"; packer parity proven by the golden tests). Halves map
 * left -> CS0, right -> CS1, exactly as inky `_update` (buf_a->CS0,
 * buf_b->CS1, inky L306-322) and as the base text streams them
 * (el133.c L89-95). This is the path the production image loop uses;
 * no on-device rotation is needed. Returns as el133_show_pattern. */
int el133_show_halves(const uint8_t *left, const uint8_t *right);

#ifdef __cplusplus
}
#endif
