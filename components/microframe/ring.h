/* ring.h — plates stored in raw flash slots, index in NVS. AGPL-3.0-or-later. */
#pragma once

#include "ring_logic.h"
#include <stddef.h>

#define FRAME_BYTES 960000u

extern RingIndex g_ring;

bool ring_begin(void);                      /* false: no usable frames partition */
bool ring_save(void);
/* Invalidate and erase a slot, append data in order, then publish it once the
 * bytes read back from flash match `sha`. */
bool ring_write_begin(int slot);
bool ring_write(int slot, size_t offset, const uint8_t *data, size_t len);
bool ring_commit(int slot, const uint8_t sha[32], const char *title);
/* Verify and draw a slot. Drops a corrupt slot. True once BUSY confirmed it. */
bool ring_render(int slot);
