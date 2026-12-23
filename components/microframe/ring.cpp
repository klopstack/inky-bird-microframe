/*
 * ring.cpp — raw flash plate store. AGPL-3.0-or-later; original work.
 *
 * A plate is 960,000 bytes; four 4 KiB-aligned slots fit the frames partition.
 * Raw slots are memory-mapped, so a plate streams from flash to the panel
 * without a RAM buffer.
 */
#include "ring.h"

#include "esp_partition.h"
#include "nvs.h"
#include "esphome/components/sha256/sha256.h"
#include "esphome/core/log.h"

#include "el133.h"

static const size_t SLOT_BYTES = 0xEB000;   /* 960,000 rounded up to 4 KiB */
static_assert(SLOT_BYTES >= FRAME_BYTES && SLOT_BYTES % 4096 == 0, "slot size");
static_assert(FRAME_BYTES == EL133_FRAME_BYTES, "frame size");

static const char *const TAG = "microframe.ring";

RingIndex g_ring;
static const esp_partition_t *s_part;

/* Own NVS namespace, written at once: the worker task calls this, and power may
 * fail at any point during a refresh. */
bool ring_save(void)
{
    nvs_handle_t nvs;
    if (nvs_open("mf-ring", NVS_READWRITE, &nvs) != ESP_OK) return false;
    bool ok = nvs_set_blob(nvs, "index", &g_ring, sizeof g_ring) == ESP_OK && nvs_commit(nvs) == ESP_OK;
    nvs_close(nvs);
    if (!ok) ESP_LOGE(TAG, "Index not saved");
    return ok;
}

bool ring_begin(void)
{
    nvs_handle_t nvs;
    size_t got = 0;
    if (nvs_open("mf-ring", NVS_READONLY, &nvs) == ESP_OK) {
        got = sizeof g_ring;
        if (nvs_get_blob(nvs, "index", &g_ring, &got) != ESP_OK) got = 0;
        nvs_close(nvs);
    }
    if (got != sizeof g_ring || !ring_valid(g_ring)) ring_reset(g_ring);

    s_part = esp_partition_find_first(ESP_PARTITION_TYPE_DATA, (esp_partition_subtype_t)0x40, "frames");
    if (!s_part || s_part->size < RING_SLOTS * SLOT_BYTES) {
        ESP_LOGE(TAG, "Partition 'frames' missing: flash once over USB");
        s_part = nullptr;
        return false;
    }
    return true;
}

bool ring_write_begin(int slot)
{
    if (!s_part) return false;
    ring_drop(g_ring, slot);
    if (!ring_save()) return false;         /* never leave a stale valid entry */
    return esp_partition_erase_range(s_part, slot * SLOT_BYTES, SLOT_BYTES) == ESP_OK;
}

bool ring_write(int slot, size_t offset, const uint8_t *data, size_t len)
{
    if (!s_part || offset > FRAME_BYTES || len > FRAME_BYTES - offset) return false;
    return esp_partition_write(s_part, slot * SLOT_BYTES + offset, data, len) == ESP_OK;
}

/* Map a slot; returns its bytes when they hash to `sha`, else nullptr. */
static const uint8_t *map_verified(int slot, const uint8_t sha[32], esp_partition_mmap_handle_t *handle)
{
    const void *data = nullptr;
    if (!s_part || esp_partition_mmap(s_part, slot * SLOT_BYTES, FRAME_BYTES,
                                      ESP_PARTITION_MMAP_DATA, &data, handle) != ESP_OK) {
        ESP_LOGE(TAG, "Cannot map plate");
        return nullptr;
    }
    esphome::sha256::SHA256 hasher;
    hasher.init();
    hasher.add((const uint8_t *)data, FRAME_BYTES);
    hasher.calculate();
    if (hasher.equals_bytes(sha))
        return (const uint8_t *)data;
    esp_partition_munmap(*handle);
    ESP_LOGE(TAG, "Slot %d checksum mismatch", slot);
    return nullptr;
}

bool ring_commit(int slot, const uint8_t sha[32], const char *title)
{
    esp_partition_mmap_handle_t handle;
    if (!map_verified(slot, sha, &handle)) return false;
    esp_partition_munmap(handle);
    ring_put(g_ring, slot, sha, title);
    return ring_save();
}

bool ring_render(int slot)
{
    esp_partition_mmap_handle_t handle;
    const uint8_t *frame = map_verified(slot, g_ring.slots[slot].sha, &handle);
    if (!frame) {
        ring_drop(g_ring, slot);
        ring_save();
        return false;
    }
    /* Unknown until BUSY confirms, so power loss mid-refresh is not reported
     * to the controller as a displayed plate. */
    g_ring.shown = -1;
    ring_save();
    bool ok = el133_show_halves(frame, frame + EL133_HALF_BYTES) != 0;
    esp_partition_munmap(handle);
    if (ok) {
        g_ring.shown = slot;
        ring_save();
    }
    return ok;
}
